"""Single-model quiz solver with OCR guard, dHash cache, fast failover, and calibration."""

from __future__ import annotations

import base64
import threading
import time
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from typing import Any

from .config import (
    BACKUP_MODEL,
    CACHE_TTL_SEC,
    DEFAULT_PROFILE,
    EMERGENCY_FAILOVER_FAST_LANE_SEC,
    FAILOVER_MIN_REMAINING_SEC,
    HEDGE_RESCUE_MAX_TOKENS,
    HEDGE_TRIGGER_SEC,
    PRIMARY_HOLD_BUFFER_SEC,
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
    CallProgress,
    SumoPodClient,
    extract_status_code,
    get_model_caps,
    get_model_state_snapshot,
    is_model_in_cooldown,
    is_transient_error,
    record_failover,
    record_hedge,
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
    if "HEDGE-RESCUE" in decision:
        tags.append("Hedge-Rescue :tencent")
    elif "HEDGE" in decision:
        tags.append("Hedge :tencent")
    elif "FAILOVER" in decision:
        tags.append("Failover :tencent")

    upper = 76 if truncated_recovery else 98
    if "HEDGE-RESCUE" in decision:
        upper = min(upper, 72)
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
        self._executor = ThreadPoolExecutor(max_workers=8, thread_name_prefix="quiz-llm")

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

    def _race_primary_with_backup(
        self,
        *,
        img_bytes: bytes,
        b64_img: str,
        prof: dict[str, Any],
        s_mode: str,
        mime_type: str,
        primary_m: str,
        backup_m: str,
        hard_deadline: float,
        t_start: float,
        errors: list[str],
    ) -> tuple[dict[str, Any] | None, str, bool]:
        """Run primary with Hold-for-Primary Fast-Rescue hedge at t=4.3s and transient failover.

        Returns (result, decision, hedge_launched).
        """
        progress = CallProgress()
        hedge_at = t_start + float(prof.get("hedge_after_sec", HEDGE_TRIGGER_SEC))
        primary_cutoff = hard_deadline - float(prof.get("primary_hold_buffer_sec", PRIMARY_HOLD_BUFFER_SEC))
        suffix = "TENCENT" if ":tencent" in backup_m else "BACKUP"

        def _submit(model_id: str, profile: dict[str, Any], mode: str, fresh: bool, prog: CallProgress | None):
            return self._executor.submit(
                self.client.complete_quiz,
                model_id=model_id,
                img_bytes=img_bytes,
                b64_img=b64_img,
                profile=profile,
                search_mode=mode,
                hard_deadline=hard_deadline,
                fresh_connection=fresh,
                mime_type=mime_type,
                progress=prog,
            )

        primary_fut = _submit(primary_m, prof, s_mode, False, progress)
        pending: dict[Future[dict[str, Any]], tuple[str, str]] = {primary_fut: ("primary", "PRIMARY")}
        state = {"backup_launched": False, "hedge_launched": False}
        rescue_res: dict[str, Any] | None = None
        rescue_dec = "HEDGE-RESCUE"

        def _launch_backup(reason: str) -> bool:
            remaining = hard_deadline - time.time()
            min_rem = 1.2 if reason == "hedge" else FAILOVER_MIN_REMAINING_SEC
            if (
                state["backup_launched"]
                or not backup_m
                or backup_m == primary_m
                or remaining < min_rem
                or get_model_caps(backup_m).disabled
            ):
                return False

            b_prof = dict(prof)
            if reason == "hedge":
                # Fast-Rescue Mode: effort=none, json_object, no tools, 384 max_tokens
                b_prof.update(
                    thinking_enabled=False,
                    reasoning_effort="none",
                    max_tokens=int(prof.get("hedge_rescue_max_tokens", HEDGE_RESCUE_MAX_TOKENS)),
                    use_json_schema=False,
                )
                b_mode = "off"
                dec = "HEDGE-RESCUE"
                record_hedge(primary_m, backup_m)
                state["hedge_launched"] = True
                lane_tag = "fast-rescue effort=none"
            else:
                fast_lane = remaining < EMERGENCY_FAILOVER_FAST_LANE_SEC
                b_mode = s_mode
                if fast_lane:
                    b_prof.update(thinking_enabled=False, reasoning_effort="none", max_tokens=512)
                    b_mode = "off"
                dec = f"FAILOVER-{suffix}{'-FAST' if fast_lane else ''}"
                record_failover(primary_m, backup_m)
                lane_tag = "effort=none fast-lane" if fast_lane else f"effort={b_prof.get('reasoning_effort')}"

            state["backup_launched"] = True
            print(
                f"[{reason.upper()}] {primary_m} -> {backup_m} (fresh socket, {lane_tag}, "
                f"phase={progress.phase}, t={time.time() - t_start:.2f}s, sisa {remaining:.2f}s)",
                flush=True,
            )
            pending[_submit(backup_m, b_prof, b_mode, True, None)] = ("backup", dec)
            return True

        while pending and time.time() < hard_deadline + 0.05:
            now = time.time()
            # Trigger Fast-Rescue hedge at t >= 4.3s regardless of primary phase (even during web_search/turn2)
            if not state["backup_launched"] and primary_fut in pending and now >= hedge_at:
                _launch_backup("hedge")

            # Hold-for-Primary cutoff: if rescue is already ready and Primary hit cutoff, return rescue
            if rescue_res is not None and now >= primary_cutoff:
                for other in pending:
                    other.cancel()
                print(
                    f"[HEDGE-RESCUE-CUTOFF] Primary melebihi cutoff ({primary_cutoff - t_start:.2f}s) -> pakai HEDGE-RESCUE",
                    flush=True,
                )
                return rescue_res, rescue_dec, state["hedge_launched"]

            wait_slice = 0.03
            if rescue_res is not None:
                wait_slice = max(0.01, min(0.03, primary_cutoff - now))

            done, _ = wait(list(pending), timeout=wait_slice, return_when=FIRST_COMPLETED)
            for fut in done:
                role, dec = pending.pop(fut)
                model_id = primary_m if role == "primary" else backup_m
                try:
                    res = fut.result()
                except Exception as exc:
                    status = extract_status_code(exc)
                    errors.append(f"{model_id}({status or type(exc).__name__}): {str(exc)[:100]}")
                    print(f"[ERR-{role.upper()}] {errors[-1]}", flush=True)
                    if is_transient_error(exc):
                        tripped = record_transient_error(model_id, status_code=status, error_msg=str(exc))
                        if tripped and role == "primary":
                            print(
                                f"[CIRCUIT-BREAKER] {primary_m} repeated transient errors -> 90s cooldown",
                                flush=True,
                            )
                    if role == "primary":
                        if rescue_res is not None:
                            for other in pending:
                                other.cancel()
                            return rescue_res, rescue_dec, state["hedge_launched"]
                        if not state["backup_launched"]:
                            if is_transient_error(exc):
                                _launch_backup("failover")
                            elif isinstance(exc, TimeoutError):
                                _launch_backup("hedge")
                    continue

                if res.get("letter") in ("A", "B", "C", "D"):
                    if role == "primary":
                        for other in pending:
                            other.cancel()
                        return res, dec, state["hedge_launched"]
                    if dec == "HEDGE-RESCUE" and primary_fut in pending and time.time() < primary_cutoff:
                        # Hold-for-Primary: store fast rescue while giving Primary until primary_cutoff
                        rescue_res = res
                        rescue_dec = dec
                        print(
                            f"[HEDGE-RESCUE-READY] {backup_m} siap di t={time.time() - t_start:.2f}s -> "
                            f"menunggu Primary hingga t={primary_cutoff - t_start:.2f}s...",
                            flush=True,
                        )
                        continue
                    for other in pending:
                        other.cancel()
                    return res, dec, state["hedge_launched"]
                if role == "primary" and rescue_res is not None:
                    for other in pending:
                        other.cancel()
                    return rescue_res, rescue_dec, state["hedge_launched"]

        if rescue_res is not None:
            for other in pending:
                other.cancel()
            return rescue_res, rescue_dec, state["hedge_launched"]
        if pending:
            errors.append(f"hard deadline reached after {time.time() - t_start:.2f}s")
        return None, "PRIMARY", state["hedge_launched"]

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
        hedge_launched = False
        errors: list[str] = []

        if in_cd and not backup_caps.disabled and not backup_in_cd:
            print(
                f"[CIRCUIT-BREAKER] {primary_m} cooldown ({cd_rem:.1f}s) -> langsung ke {backup_m}",
                flush=True,
            )
            decision = "FAILOVER-COOLDOWN"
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
            result, decision, hedge_launched = self._race_primary_with_backup(
                img_bytes=img_bytes,
                b64_img=b64_img,
                prof=prof,
                s_mode=s_mode,
                mime_type=mime_type,
                primary_m=primary_m,
                backup_m=backup_m,
                hard_deadline=hard_deadline,
                t_start=t_start,
                errors=errors,
            )
        failover_used = decision != "PRIMARY"

        if result is None or result.get("letter") not in ("A", "B", "C", "D"):
            return {
                "error": "Gagal menjawab dalam anggaran waktu. " + " | ".join(errors[-2:]),
                "total_sec": round(time.time() - t_start, 2),
                "hedge_launched": hedge_launched,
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
            "hedge_launched": hedge_launched,
            "search_query": result.get("search_query") or "",
            "search_provider": result.get("search_provider") or "",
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
        if result.get("search_used"):
            print(
                f"[SEARCH] q='{(result.get('search_query') or '')[:80]}' "
                f"win={result.get('search_provider') or 'none'} {int(result.get('search_ms', 0))}ms "
                f"diag=[{result.get('search_diag') or '-'}]",
                flush=True,
            )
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
