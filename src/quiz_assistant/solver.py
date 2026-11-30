"""Single-model quiz solver with OCR guard, dHash cache, fast failover, and calibration."""

from __future__ import annotations

import base64
import threading
import time
from typing import Any

from .config import (
    BACKUP_MODEL,
    CACHE_TTL_SEC,
    DEFAULT_PROFILE,
    EMERGENCY_FAILOVER_FAST_LANE_SEC,
    FAILOVER_MIN_REMAINING_SEC,
    PRIMARY_MODEL,
    VISION_MAX_LONG_EDGE,
    VISION_MIN_LONG_EDGE,
    get_profile,
    normalize_search_mode,
    resolve_profile_key,
)
from .ocr_guard import (
    compute_visual_cache_key,
    detect_lang_profile,
    detect_tts_lang,
    has_tesseract,
    normalize_vision_jpeg,
    run_local_ocr_guard,
)
from .prompts import TIER_SCORE_MAP
from .sumopod_client import (
    SumoPodClient,
    extract_status_code,
    get_model_caps,
    get_model_state_snapshot,
    is_model_in_cooldown,
    is_transient_error,
    record_failover,
    record_transient_error,
)


def compute_calibrated_confidence(
    tier_name: str,
    decision: str,
    search_used: bool = False,
    ocr_fallback: bool = False,
    json_fallback: bool = False,
    truncated_recovery: bool = False,
) -> tuple[int, str]:
    """Calibrate confidence percentage from tier, grounding, and failover/fallback flags."""
    base = TIER_SCORE_MAP.get(tier_name, TIER_SCORE_MAP["HIGH_LOGIC"])
    adj = base
    tags: list[str] = [tier_name]

    if search_used and tier_name in ("VERIFIED_FACT", "HIGH_LOGIC"):
        adj += 2
        tags.append("Web")
    if ocr_fallback:
        adj -= 6
        tags.append("OCR-Fallback")
    if json_fallback:
        adj -= 8
        tags.append("Text-Fallback")
    if truncated_recovery:
        adj -= 12
        tags.append("Truncated-Recovery")
    if "FAILOVER" in decision:
        tags.append("Failover :tencent")

    upper = 76 if truncated_recovery else 98
    conf_pct = max(40, min(upper, int(round(adj))))
    return conf_pct, " | ".join(tags)


def format_options_line(opts: dict[str, str]) -> str:
    """Format A-D options compactly for logs."""
    if not opts:
        return "(tidak terdistilasi)"
    return " | ".join(f"{k}. {opts[k]}" for k in ("A", "B", "C", "D") if k in opts)


class QuizSolver:
    """Coordinates zero-quota guards, dHash cache, single-model solve, and fast :tencent failover."""

    def __init__(self, client: SumoPodClient) -> None:
        self.client = client
        self._cache: dict[str, dict[str, Any]] = {}
        self._cache_lock = threading.Lock()

    def clear_cache(self) -> None:
        with self._cache_lock:
            self._cache.clear()

    def get_stats_snapshot(self, profile_key: str | None = None) -> dict[str, Any]:
        prof = get_profile(profile_key or DEFAULT_PROFILE)
        primary_m = prof["primary_model"]
        backup_m = prof.get("backup_model") or BACKUP_MODEL
        return {
            "primary": get_model_state_snapshot(primary_m),
            "backup": get_model_state_snapshot(backup_m),
        }

    def solve_card_image(
        self,
        img_bytes: bytes,
        source: str = "manual",
        profile_key: str | None = None,
        search_mode: str = "auto",
        stop_on_spectator: bool = True,
        bypass_cache: bool = False,
        mime_type: str = "image/jpeg",
    ) -> tuple[dict[str, Any], int]:
        """Solve a Shopee 12.12 quiz screenshot within the 7.6s hard deadline."""
        prof_key = resolve_profile_key(profile_key)
        prof = get_profile(prof_key)
        s_mode = prof.get("force_search_mode") or normalize_search_mode(search_mode)

        primary_m = prof["primary_model"]
        backup_m = prof.get("backup_model") or (BACKUP_MODEL if primary_m == PRIMARY_MODEL else PRIMARY_MODEL)

        t_start = time.time()
        guard_len, is_spectator, is_non_quiz, ocr_ms = run_local_ocr_guard(img_bytes)

        if source == "auto":
            if is_spectator and stop_on_spectator:
                print(f"[SKIP-0KUOTA] Mode Penonton terdeteksi (Guard {ocr_ms}ms)", flush=True)
                return {
                    "ignored": True,
                    "spectator": True,
                    "reason": "Mode Penonton aktif (hemat kuota)",
                    "stats": self.get_stats_snapshot(prof_key),
                }, 200
            if is_non_quiz or (has_tesseract() and guard_len < 12):
                print(f"[SKIP-0KUOTA] Layar Lobby/Non-Soal (Guard {ocr_ms}ms)", flush=True)
                return {
                    "ignored": True,
                    "spectator": False,
                    "reason": "Layar Lobby/Countdown/Transisi",
                    "stats": self.get_stats_snapshot(prof_key),
                }, 200

        cache_key = f"{prof_key}:{s_mode}:{compute_visual_cache_key(img_bytes)}"
        if source == "auto" and not bypass_cache:
            with self._cache_lock:
                cached = self._cache.get(cache_key)
                if cached and (time.time() - cached["ts"]) < CACHE_TTL_SEC:
                    total_dt = time.time() - t_start
                    print(
                        f"[CACHE {cached['lang'].upper()}] {cached['model']} (total {total_dt:.2f}d | Guard {ocr_ms}ms) "
                        f"-> {cached['answer']}",
                        flush=True,
                    )
                    return {
                        **cached["payload"],
                        "decision": "CACHE",
                        "spectator": is_spectator,
                        "ocr_ms": ocr_ms,
                        "llm_ms": 0,
                        "total_sec": round(total_dt, 2),
                        "stats": self.get_stats_snapshot(prof_key),
                    }, 200

        img_bytes = normalize_vision_jpeg(
            img_bytes,
            min_long_edge=VISION_MIN_LONG_EDGE,
            max_long_edge=VISION_MAX_LONG_EDGE,
        )
        b64_img = base64.b64encode(img_bytes).decode("ascii")
        t_llm_start = time.time()
        hard_deadline = t_start + float(prof["hard_deadline_sec"])

        in_cd, cd_rem = is_model_in_cooldown(primary_m)
        backup_caps = get_model_caps(backup_m)
        backup_in_cd, _ = is_model_in_cooldown(backup_m)

        result: dict[str, Any] | None = None
        decision = "PRIMARY"
        failover_used = False
        errors: list[str] = []

        if in_cd and not backup_caps.disabled and not backup_in_cd:
            print(
                f"[CIRCUIT-BREAKER] {primary_m} cooldown ({cd_rem:.1f}s) -> langsung ke {backup_m}",
                flush=True,
            )
            decision = "FAILOVER-COOLDOWN"
            failover_used = True
            try:
                result = self.client.complete_quiz(
                    model_id=backup_m,
                    img_bytes=img_bytes,
                    b64_img=b64_img,
                    profile=prof,
                    search_mode=s_mode,
                    hard_deadline=hard_deadline,
                    fresh_connection=False,
                    mime_type=mime_type,
                )
            except Exception as exc:
                errors.append(f"{backup_m}: {str(exc)[:110]}")
        else:
            try:
                result = self.client.complete_quiz(
                    model_id=primary_m,
                    img_bytes=img_bytes,
                    b64_img=b64_img,
                    profile=prof,
                    search_mode=s_mode,
                    hard_deadline=hard_deadline,
                    fresh_connection=False,
                    mime_type=mime_type,
                )
                decision = "PRIMARY"
            except Exception as exc:
                status = extract_status_code(exc)
                err_msg = f"{primary_m}({status or type(exc).__name__}): {str(exc)[:100]}"
                errors.append(err_msg)
                print(f"[ERR-PRIMARY] {err_msg}", flush=True)

                if is_transient_error(exc):
                    tripped = record_transient_error(primary_m, status_code=status, error_msg=str(exc))
                    if tripped:
                        print(
                            f"[CIRCUIT-BREAKER] {primary_m} repeated transient errors -> 90s cooldown",
                            flush=True,
                        )
                    remaining = hard_deadline - time.time()
                    if (
                        remaining >= FAILOVER_MIN_REMAINING_SEC
                        and backup_m
                        and backup_m != primary_m
                        and not backup_caps.disabled
                    ):
                        record_failover(primary_m, backup_m)
                        failover_used = True
                        failover_prof = dict(prof)
                        failover_search_mode = s_mode
                        fast_lane = remaining < EMERGENCY_FAILOVER_FAST_LANE_SEC
                        if fast_lane:
                            failover_prof["thinking_enabled"] = False
                            failover_prof["reasoning_effort"] = "none"
                            failover_prof["max_tokens"] = 512
                            failover_search_mode = "off"
                            decision = "FAILOVER-TENCENT-FAST" if ":tencent" in backup_m else "FAILOVER-BACKUP-FAST"
                        else:
                            decision = "FAILOVER-TENCENT" if ":tencent" in backup_m else "FAILOVER-BACKUP"
                        print(
                            f"[FAILOVER] {primary_m} -> {backup_m} (fresh socket, "
                            f"{'fast-lane effort=none, ' if fast_lane else ''}sisa {remaining:.2f}s)",
                            flush=True,
                        )
                        try:
                            result = self.client.complete_quiz(
                                model_id=backup_m,
                                img_bytes=img_bytes,
                                b64_img=b64_img,
                                profile=failover_prof,
                                search_mode=failover_search_mode,
                                hard_deadline=hard_deadline,
                                fresh_connection=True,
                                mime_type=mime_type,
                            )
                        except Exception as backup_exc:
                            b_status = extract_status_code(backup_exc)
                            if is_transient_error(backup_exc):
                                record_transient_error(backup_m, status_code=b_status, error_msg=str(backup_exc))
                            errors.append(f"{backup_m}({b_status or type(backup_exc).__name__}): {str(backup_exc)[:100]}")

        if result is None or result.get("letter") not in ("A", "B", "C", "D"):
            return {
                "error": "Gagal menjawab dalam anggaran waktu. " + " | ".join(errors[-2:]),
                "stats": self.get_stats_snapshot(prof_key),
                "balance": self.client.get_cached_balance(),
            }, 500

        question = result.get("question") or ""
        options = result.get("options") or {}
        domain = result.get("domain") or "-"
        reasoning = result.get("reasoning") or ""
        letter = result["letter"]
        body = result.get("text") or ""
        if letter in options and not body:
            body = options[letter]
        full_ans = f"{letter}. {body}" if (letter and body) else (result.get("answer") or letter)

        tier_name = result.get("confidence_tier") or "HIGH_LOGIC"
        conf_pct, conf_detail = compute_calibrated_confidence(
            tier_name=tier_name,
            decision=decision,
            search_used=bool(result.get("search_used")),
            ocr_fallback=bool(result.get("ocr_fallback")),
            json_fallback=bool(result.get("json_fallback")),
            truncated_recovery=bool(result.get("truncated_recovery")),
        )
        lang = detect_lang_profile(f"{question} {format_options_line(options)}")
        tts_lang = detect_tts_lang(body, lang)
        total_dt = time.time() - t_start
        llm_ms = int((time.time() - t_llm_start) * 1000)

        payload_out = {
            "answer": full_ans,
            "letter": letter,
            "text": body,
            "question": question,
            "options": options,
            "domain": domain,
            "reasoning": reasoning,
            "confidence_tier": tier_name,
            "confidence_pct": conf_pct,
            "confidence_detail": conf_detail,
            "lang": lang,
            "tts_lang": tts_lang,
            "model": result["model"],
            "decision": decision,
            "thoughts": int(result.get("thoughts", 0)),
            "search_used": bool(result.get("search_used")),
            "ocr_fallback": bool(result.get("ocr_fallback")),
            "truncated_recovery": bool(result.get("truncated_recovery")),
            "failover_used": failover_used,
            "spectator": is_spectator,
            "ocr_ms": ocr_ms,
            "llm_ms": llm_ms,
            "total_sec": round(total_dt, 2),
        }

        with self._cache_lock:
            self._cache[cache_key] = {
                "answer": full_ans,
                "lang": lang,
                "model": result["model"],
                "payload": payload_out,
                "ts": time.time(),
            }

        web_tag = " + WebSearch" if result.get("search_used") else ""
        ocr_tag = " + OCR-Fallback" if result.get("ocr_fallback") else ""
        print(
            f"[{decision} | Conf {conf_pct}% ({conf_detail}) | {lang.upper()}->TTS:{tts_lang.upper()}] "
            f"{result['model']} (total {total_dt:.2f}d | Guard {ocr_ms}ms + LLM {llm_ms}ms | think={payload_out['thoughts']}{web_tag}{ocr_tag})\n"
            f"  Q ({domain}): {question or '(tidak terekstrak)'}\n"
            f"  Opsi: {format_options_line(options)}\n"
            f"  Alasan: {reasoning or '-'}\n"
            f"  -> JAWABAN: {full_ans}",
            flush=True,
        )

        return {
            **payload_out,
            "stats": self.get_stats_snapshot(prof_key),
            "balance": self.client.get_cached_balance(),
        }, 200
