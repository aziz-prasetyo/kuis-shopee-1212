"""Model-agnostic quiz solver with OCR pre-search, streaming Zero-ERR rescue, and calibration."""

from __future__ import annotations

import base64
import re
import threading
import time
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from typing import Any

from .config import (
    BACKUP_MODEL,
    CACHE_TTL_SEC,
    DEFAULT_PROFILE,
    DEFAULT_SEARCH_MODE,
    EMERGENCY_FAILOVER_FAST_LANE_SEC,
    FAILOVER_MIN_REMAINING_SEC,
    HEDGE_RESCUE_MAX_TOKENS,
    HEDGE_TRIGGER_SEC,
    PRIMARY_HOLD_BUFFER_SEC,
    PRIMARY_MODEL,
    VISION_MAX_LONG_EDGE,
    VISION_MIN_LONG_EDGE,
    WEB_SEARCH_TIMEOUT_SEC,
    get_model_spec,
    get_profile,
    normalize_search_mode,
    resolve_profile_key,
)
from .ocr_guard import (
    compute_visual_cache_key,
    detect_lang_profile,
    detect_tts_lang,
    extract_high_contrast_text,
    extract_ocr_options,
    extract_presearch_queries,
    has_tesseract,
    normalize_vision_jpeg,
    run_local_ocr_guard,
    should_presearch,
)
from .prompts import TIER_SCORE_MAP
from .sumopod_client import (
    CallProgress,
    SumoPodClient,
    extract_partial_stream_answer,
    extract_status_code,
    get_model_caps,
    get_model_state_snapshot,
    is_model_in_cooldown,
    is_transient_error,
    record_failover,
    record_hedge,
    record_transient_error,
)
from .web_search import format_source_diag
from .web_search import web_search as run_web_search


def compute_calibrated_confidence(
    tier_name: str,
    decision: str,
    search_used: bool = False,
    ocr_fallback: bool = False,
    json_fallback: bool = False,
    truncated_recovery: bool = False,
    rescue_model_short: str = "",
) -> tuple[int, str]:
    """Calibrate confidence percentage from tier, grounding, and failover/fallback flags."""
    if decision == "LOW-CONF-FALLBACK":
        return 35, "LOW_GUESS | OCR-Last-Resort"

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

    suffix = f" {rescue_model_short}" if rescue_model_short else ""
    if decision == "STREAM-PARTIAL":
        tags.append("Stream-Partial")
        conf_pct = max(35, min(55, int(round(min(adj, 55)))))
        return conf_pct, " | ".join(tags)
    if "HEDGE-RESCUE" in decision:
        tags.append(f"Hedge-Rescue{suffix}")
    elif "HEDGE" in decision:
        tags.append(f"Hedge{suffix}")
    elif "FAILOVER" in decision:
        tags.append(f"Failover{suffix}")

    upper = 76 if truncated_recovery else 98
    if "HEDGE-RESCUE" in decision:
        upper = min(upper, 78)
    conf_pct = max(35 if decision == "STREAM-PARTIAL" else 40, min(upper, int(round(adj))))
    return conf_pct, " | ".join(tags)


def extract_ocr_last_resort_answer(
    ocr_text: str,
    img_bytes: bytes | None = None,
) -> dict[str, Any]:
    """Tier-4 Zero-ERR last-resort fallback when 0 model bytes arrived before deadline."""
    txt = (ocr_text or "").strip()
    if not txt and img_bytes is not None:
        txt = extract_high_contrast_text(img_bytes)

    options: dict[str, str] = {}
    q_lines: list[str] = []
    for ln in (txt or "").splitlines():
        clean_ln = re.sub(r"\s+", " ", ln).strip()
        if not clean_ln:
            continue
        m_opt = re.match(r"^([A-D])\s*[\.\)\:\-]\s*(.+)$", clean_ln, re.I)
        if m_opt:
            ltr = m_opt.group(1).upper()
            body = m_opt.group(2).strip()
            if ltr not in options and body:
                options[ltr] = body
        else:
            q_lines.append(clean_ln)

    chosen_ltr = "A"
    for candidate in ("A", "B", "C", "D"):
        if candidate in options:
            chosen_ltr = candidate
            break
    chosen_body = options.get(chosen_ltr, "")
    full_ans = f"{chosen_ltr}. {chosen_body}" if chosen_body else chosen_ltr
    return {
        "question": " ".join(q_lines)[:180],
        "options": options,
        "domain": "-",
        "reasoning": "Waktu habis tanpa respons model (fallback OCR — wajib cek layar!)",
        "confidence_tier": "LOW_GUESS",
        "self_confidence": 35,
        "letter": chosen_ltr,
        "text": chosen_body,
        "answer": full_ans,
        "ocr_fallback": True,
        "truncated_recovery": False,
        "search_used": False,
        "thoughts": 0,
    }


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
        presearch_evidence: str | None = None,
        presearch_meta: dict[str, Any] | None = None,
        primary_progress: CallProgress | None = None,
        rescue_progress: CallProgress | None = None,
    ) -> tuple[dict[str, Any] | None, str, bool]:
        """Run primary with Hold-for-Primary Fast-Rescue hedge at t=3.2s and transient failover.

        Returns (result, decision, hedge_launched).
        """
        p_prog = primary_progress or CallProgress(model_id=primary_m)
        r_prog = rescue_progress or CallProgress(model_id=backup_m)
        hedge_at = t_start + float(prof.get("hedge_after_sec", HEDGE_TRIGGER_SEC))
        primary_cutoff = hard_deadline - float(prof.get("primary_hold_buffer_sec", PRIMARY_HOLD_BUFFER_SEC))
        backup_short = get_model_spec(backup_m)["short"]
        suffix = "TENCENT" if ":tencent" in backup_m else backup_short.upper()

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
                presearch_evidence=presearch_evidence,
                presearch_meta=presearch_meta,
            )

        primary_fut = _submit(primary_m, prof, s_mode, False, p_prog)
        pending: dict[Future[dict[str, Any]], tuple[str, str]] = {primary_fut: ("primary", "PRIMARY")}
        state = {"backup_launched": False, "hedge_launched": False}
        rescue_res: dict[str, Any] | None = None
        rescue_dec = "HEDGE-RESCUE"

        def _launch_backup(reason: str) -> bool:
            remaining = hard_deadline - time.time()
            min_rem = 1.0 if reason == "hedge" else FAILOVER_MIN_REMAINING_SEC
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
                b_prof.update(
                    thinking_enabled=False,
                    reasoning_effort=None,
                    max_tokens=int(prof.get("hedge_rescue_max_tokens", HEDGE_RESCUE_MAX_TOKENS)),
                    use_json_schema=False,
                )
                b_mode = "off"
                dec = "HEDGE-RESCUE"
                record_hedge(primary_m, backup_m)
                state["hedge_launched"] = True
                lane_tag = f"fast-rescue {backup_short}"
            else:
                fast_lane = remaining < EMERGENCY_FAILOVER_FAST_LANE_SEC
                b_mode = s_mode
                if fast_lane:
                    b_prof.update(thinking_enabled=False, reasoning_effort=None, max_tokens=512)
                    b_mode = "off"
                dec = f"FAILOVER-{suffix}{'-FAST' if fast_lane else ''}"
                record_failover(primary_m, backup_m)
                lane_tag = "fast-lane" if fast_lane else f"effort={b_prof.get('reasoning_effort')}"

            state["backup_launched"] = True
            print(
                f"[{reason.upper()}] {primary_m} -> {backup_m} (fresh socket, {lane_tag}, "
                f"phase={p_prog.phase}, t={time.time() - t_start:.2f}s, sisa {remaining:.2f}s)",
                flush=True,
            )
            pending[_submit(backup_m, b_prof, b_mode, True, r_prog)] = ("backup", dec)
            return True

        while pending and time.time() < hard_deadline + 0.05:
            now = time.time()
            if not state["backup_launched"] and primary_fut in pending and now >= hedge_at:
                _launch_backup("hedge")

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
                        final_dec = "PRIMARY+WEB" if (presearch_evidence or res.get("search_used")) else dec
                        return res, final_dec, state["hedge_launched"]
                    if dec == "HEDGE-RESCUE" and primary_fut in pending and time.time() < primary_cutoff:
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

        for other in pending:
            other.cancel()
        if pending:
            errors.append(f"hard deadline reached after {time.time() - t_start:.2f}s")

        # Tier 3: Partial Stream Extraction from Primary or Rescue stream buffers
        for snap_src, fallback_mid in ((p_prog.snapshot(), primary_m), (r_prog.snapshot(), backup_m)):
            partial = extract_partial_stream_answer(snap_src["content_buf"], snap_src["reasoning_buf"])
            if partial is not None:
                partial.setdefault("model", snap_src.get("model_id") or fallback_mid)
                partial.setdefault("thoughts", max(0, len(snap_src["reasoning_buf"]) // 4))
                partial.setdefault("search_used", bool(presearch_evidence))
                return partial, "STREAM-PARTIAL", state["hedge_launched"]

        return None, "PRIMARY", state["hedge_launched"]

    def solve_card_image(
        self,
        img_bytes: bytes,
        source: str = "manual",
        profile_key: str | None = None,
        search_mode: str = DEFAULT_SEARCH_MODE,
        stop_on_spectator: bool = True,
        bypass_cache: bool = False,
        mime_type: str = "image/jpeg",
    ) -> tuple[dict[str, Any], int]:
        """Solve a Shopee 12.12 quiz screenshot with proactive pre-search and Zero-ERR fallback."""
        prof_key = resolve_profile_key(profile_key)
        prof = get_profile(prof_key)
        s_mode = prof.get("force_search_mode") or normalize_search_mode(search_mode)

        primary_m = prof["primary_model"]
        backup_m = prof.get("backup_model") or (BACKUP_MODEL if primary_m != BACKUP_MODEL else PRIMARY_MODEL)

        t_start = time.time()
        guard_len, is_spectator, is_non_quiz, ocr_ms, ocr_text = run_local_ocr_guard(img_bytes)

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

        hard_deadline = t_start + float(prof["hard_deadline_sec"])

        # Optional OCR-triggered pre-search with strict option/phrase relevance filtering
        presearch_evidence: str | None = None
        presearch_meta: dict[str, Any] | None = None
        if s_mode != "off" and should_presearch(ocr_text):
            gen_q, lrc_q = extract_presearch_queries(ocr_text)
            cand_opts = extract_ocr_options(ocr_text)
            if gen_q or lrc_q:
                search_budget = min(WEB_SEARCH_TIMEOUT_SEC, max(0.35, hard_deadline - time.time() - 2.2))
                if search_budget >= 0.35:
                    s_res = run_web_search(
                        query=gen_q,
                        max_results=3,
                        timeout=search_budget,
                        max_chars=750,
                        lrclib_query=lrc_q or None,
                        candidate_options=cand_opts or None,
                        exact_phrase=lrc_q or None,
                    )
                    if s_res.get("ok") and s_res.get("summary"):
                        presearch_evidence = str(s_res["summary"])
                        presearch_meta = {
                            "query": lrc_q or gen_q,
                            "elapsed_ms": int(s_res.get("elapsed_ms", 0)),
                            "provider": str(s_res.get("provider", "") or ""),
                            "diag": format_source_diag(s_res.get("source_diag") or {}),
                            "results": s_res.get("results") or [],
                        }
                        print(
                            f"[PRE-SEARCH] q='{presearch_meta['query'][:60]}' win={presearch_meta['provider']} "
                            f"{presearch_meta['elapsed_ms']}ms",
                            flush=True,
                        )

        img_bytes = normalize_vision_jpeg(
            img_bytes,
            min_long_edge=VISION_MIN_LONG_EDGE,
            max_long_edge=VISION_MAX_LONG_EDGE,
        )
        b64_img = base64.b64encode(img_bytes).decode("ascii")
        t_llm_start = time.time()

        in_cd, cd_rem = is_model_in_cooldown(primary_m)
        backup_caps = get_model_caps(backup_m)
        backup_in_cd, _ = is_model_in_cooldown(backup_m)

        result: dict[str, Any] | None = None
        decision = "PRIMARY"
        hedge_launched = False
        errors: list[str] = []
        cooldown_progress = CallProgress(model_id=backup_m)

        if in_cd and backup_m and not backup_caps.disabled and not backup_in_cd:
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
                    progress=cooldown_progress,
                    presearch_evidence=presearch_evidence,
                    presearch_meta=presearch_meta,
                )
            except Exception as exc:
                errors.append(f"{backup_m}: {str(exc)[:110]}")
                snap_cd = cooldown_progress.snapshot()
                partial = extract_partial_stream_answer(snap_cd["content_buf"], snap_cd["reasoning_buf"])
                if partial is not None:
                    partial.setdefault("model", backup_m)
                    result = partial
                    decision = "STREAM-PARTIAL"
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
                presearch_evidence=presearch_evidence,
                presearch_meta=presearch_meta,
            )

        # Tier 4 Zero-ERR guarantee: last-resort OCR fallback if all model paths returned nothing
        if result is None or result.get("letter") not in ("A", "B", "C", "D"):
            result = extract_ocr_last_resort_answer(ocr_text, img_bytes=img_bytes)
            result["model"] = primary_m
            decision = "LOW-CONF-FALLBACK"

        failover_used = decision not in ("PRIMARY", "PRIMARY+WEB")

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
        rescue_short = get_model_spec(result.get("model") or backup_m)["short"]
        conf_pct, conf_detail = compute_calibrated_confidence(
            tier_name=tier_name,
            decision=decision,
            search_used=bool(result.get("search_used")),
            ocr_fallback=bool(result.get("ocr_fallback")),
            json_fallback=bool(result.get("json_fallback")),
            truncated_recovery=bool(result.get("truncated_recovery")),
            rescue_model_short=rescue_short,
        )
        if decision == "HEDGE-RESCUE":
            needs_check = (
                tier_name != "VERIFIED_FACT"
                or conf_pct < 70
                or bool(result.get("truncated_recovery"))
            )
        elif decision in ("STREAM-PARTIAL", "LOW-CONF-FALLBACK"):
            needs_check = True
        else:
            needs_check = (
                conf_pct < 70
                or tier_name in ("MODERATE_UNCERTAIN", "LOW_GUESS")
                or bool(result.get("truncated_recovery"))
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
            "needs_check": needs_check,
            "lang": lang,
            "tts_lang": tts_lang,
            "model": result.get("model") or primary_m,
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

        if decision not in ("STREAM-PARTIAL", "LOW-CONF-FALLBACK"):
            with self._cache_lock:
                self._cache[cache_key] = {
                    "answer": full_ans,
                    "lang": lang,
                    "model": payload_out["model"],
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
