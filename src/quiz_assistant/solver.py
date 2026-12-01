"""Model-agnostic quiz solver with OCR pre-search, streaming Zero-ERR rescue, and calibration."""

from __future__ import annotations

import base64
import io
import re
import threading
import time
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from typing import Any

from PIL import Image

from .config import (
    BACKUP_MODEL,
    CACHE_TTL_SEC,
    DEEP_CUTOFF_SEC,
    DEFAULT_PROFILE,
    DEFAULT_SEARCH_MODE,
    EMERGENCY_FAILOVER_FAST_LANE_SEC,
    ENSEMBLE_CUTOFF_SEC,
    FAILOVER_MIN_REMAINING_SEC,
    HEDGE_RESCUE_MAX_TOKENS,
    HEDGE_TRIGGER_SEC,
    PRIMARY_HOLD_BUFFER_SEC,
    PRIMARY_MODEL,
    VISION_MAX_LONG_EDGE,
    VISION_MIN_LONG_EDGE,
    VISION_MIN_WIDTH,
    WEB_SEARCH_TIMEOUT_SEC,
    get_model_spec,
    get_profile,
    normalize_search_mode,
    resolve_profile_key,
    resolve_time_aware_model,
)
from .ocr_guard import (
    classify_card_risk,
    compute_visual_cache_key,
    detect_lang_profile,
    detect_tts_lang,
    extract_high_contrast_text,
    extract_ocr_options,
    extract_ocr_question_and_options,
    extract_presearch_queries,
    extract_structured_card_ocr,
    has_tesseract,
    normalize_vision_jpeg,
    question_has_embedded_graphic,
    run_local_ocr_guard,
    should_presearch,
)
from .prompts import TIER_SCORE_MAP, build_text_quiz_user_prompt

_DEFAULT_RUN_LOCAL_OCR_GUARD = run_local_ocr_guard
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
    is_risky: bool = False,
    domain: str = "",
) -> tuple[int, str]:
    """Calibrate confidence percentage from tier, routing, risk, and fallback flags."""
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
    if decision == "TRI-CONSENSUS":
        tags.append("Tri-Consensus")
        conf_pct = max(40, min(99, int(round(99 - (6 if ocr_fallback else 0) - (8 if json_fallback else 0)))))
        return conf_pct, " | ".join(tags)
    if decision == "TRI-MAJORITY":
        tags.append("Tri-Majority")
        conf_pct = max(40, min(94, int(round(94 - (6 if ocr_fallback else 0) - (8 if json_fallback else 0)))))
        return conf_pct, " | ".join(tags)
    if decision == "TRI-WEIGHTED":
        tags.append("Tri-Weighted")
        conf_pct = max(40, min(72, int(round(min(adj, 72)))))
        return conf_pct, " | ".join(tags)
    if decision == "TRI-SINGLE":
        tags.append("Tri-Single")
        cap = 85 if tier_name == "VERIFIED_FACT" else 72
        conf_pct = max(40, min(cap, int(round(min(adj, cap)))))
        return conf_pct, " | ".join(tags)
    if decision in ("ECO-CONSENSUS", "DUAL-CONSENSUS"):
        tags.append("Eco-Consensus" if decision == "ECO-CONSENSUS" else "Dual-Consensus")
        conf_pct = max(40, min(99, int(round(99 - (6 if ocr_fallback else 0) - (8 if json_fallback else 0)))))
        return conf_pct, " | ".join(tags)
    if decision == "ECO-VERIFY":
        tags.append(f"Eco-Verify{suffix}")
        raw_v = min(adj, 82)
        if truncated_recovery:
            raw_v -= 8
        conf_pct = max(40, min(82, int(round(raw_v))))
        return conf_pct, " | ".join(tags)
    if decision in ("PRIMARY-FAST", "PRIMARY-DEEP", "ECO-SOLO"):
        label = (
            "Primary-Fast"
            if decision == "PRIMARY-FAST"
            else ("Primary-Deep" if decision == "PRIMARY-DEEP" else "Eco-Solo")
        )
        tags.append(label)
        cap = 94 if tier_name == "VERIFIED_FACT" else 98
        conf_pct = max(40, min(cap, int(round(min(adj, 94 if tier_name == "VERIFIED_FACT" else adj)))))
        return conf_pct, " | ".join(tags)
    if decision == "STREAM-PARTIAL-DEEP":
        tags.append("Stream-Partial-Deep")
        raw_deep = 65 - (6 if ocr_fallback else 0) - (8 if json_fallback else 0)
        return max(40, min(65, int(round(raw_deep)))), " | ".join(tags)
    if decision == "STREAM-PARTIAL":
        tags.append("Stream-Partial")
        conf_pct = max(35, min(55, int(round(min(adj, 55)))))
        return conf_pct, " | ".join(tags)

    if decision == "FAST-RESCUE":
        tags.append(f"Fast-Rescue{suffix}")
    elif "HEDGE-RESCUE" in decision:
        tags.append(f"Hedge-Rescue{suffix}")
    elif "HEDGE" in decision:
        tags.append(f"Hedge{suffix}")
    elif "FAILOVER" in decision:
        tags.append(f"Failover{suffix}")

    upper = 76 if truncated_recovery else 98
    if decision == "FAST-RESCUE" or "HEDGE-RESCUE" in decision:
        risk_cap = 58 if (is_risky or domain == "ARTS_POP_CULTURE") else 78
        if is_risky or domain == "ARTS_POP_CULTURE":
            tags.append("Risk-Capped<=58%")
        upper = min(upper, risk_cap)
    conf_pct = max(40, min(upper, int(round(adj))))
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
        snap: dict[str, Any] = {
            "primary": get_model_state_snapshot(primary_m),
            "backup": get_model_state_snapshot(backup_m),
        }
        ensemble_cfg = prof.get("ensemble_models")
        if isinstance(ensemble_cfg, list) and ensemble_cfg:
            snap["ensemble"] = [
                get_model_state_snapshot(str(m.get("model_id", "")))
                for m in ensemble_cfg
                if m.get("model_id")
            ]
        return snap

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

    def _finish_deep_hold_loop(
        self,
        *,
        fast_m: str,
        deep_m: str,
        fast_fut: Future[dict[str, Any]] | None,
        deep_fut: Future[dict[str, Any]] | None,
        fast_res: dict[str, Any] | None,
        fast_prog: CallProgress,
        deep_prog: CallProgress,
        deep_cutoff: float,
        t_start: float,
        hedge_launched: bool,
        presearch_evidence: str | None,
        errors: list[str],
    ) -> tuple[dict[str, Any] | None, str, bool]:
        """Hold fast_res while giving deep_m until deep_cutoff, enforcing Deep Priority Ladder."""
        pending: dict[Future[dict[str, Any]], str] = {}
        if fast_fut is not None and fast_res is None:
            pending[fast_fut] = "fast"
        if deep_fut is not None:
            pending[deep_fut] = "deep"

        deep_failed = deep_fut is None

        while pending and time.time() < deep_cutoff:
            now = time.time()
            wait_slice = max(0.01, min(0.03, deep_cutoff - now))
            done, _ = wait(list(pending), timeout=wait_slice, return_when=FIRST_COMPLETED)
            if not done:
                continue

            # Process 'fast' before 'deep' so consensus check sees fast_res in the same batch.
            ordered_done = sorted(done, key=lambda f: 0 if pending.get(f) == "fast" else 1)
            for fut in ordered_done:
                role = pending.pop(fut)
                model_id = fast_m if role == "fast" else deep_m
                try:
                    res = fut.result()
                except Exception as exc:
                    status = extract_status_code(exc)
                    errors.append(f"{model_id}({status or type(exc).__name__}): {str(exc)[:100]}")
                    print(f"[ERR-{role.upper()}] {errors[-1]}", flush=True)
                    if is_transient_error(exc):
                        record_transient_error(model_id, status_code=status, error_msg=str(exc))
                    if role == "deep":
                        deep_failed = True
                        if fast_res is not None:
                            for other in pending:
                                other.cancel()
                            return fast_res, "FAST-RESCUE", hedge_launched
                    continue

                if res.get("letter") not in ("A", "B", "C", "D"):
                    if role == "deep":
                        deep_failed = True
                    continue

                if role == "fast":
                    fast_res = res
                    if "deep" in pending.values():
                        print(
                            f"[DUAL-HOLD] {fast_m}={res['letter']} siap di t={time.time() - t_start:.2f}s -> "
                            f"menunggu {deep_m} hingga t={deep_cutoff - t_start:.2f}s...",
                            flush=True,
                        )
                        continue
                    if deep_failed:
                        for other in pending:
                            other.cancel()
                        return fast_res, "FAST-RESCUE", hedge_launched
                else:
                    # role == "deep" succeeded before deep_cutoff!
                    for other in pending:
                        other.cancel()
                    if fast_res is not None:
                        if res["letter"] == fast_res["letter"]:
                            res["paired_model"] = fast_m
                            res["consensus"] = True
                            return res, "DUAL-CONSENSUS", hedge_launched
                        print(
                            f"[DUAL-DISAGREE] {fast_m}={fast_res['letter']} vs {deep_m}={res['letter']} "
                            f"-> pilih PRIMARY-DEEP ({res['letter']})",
                            flush=True,
                        )
                    return res, "PRIMARY-DEEP", hedge_launched

        for other in pending:
            other.cancel()

        # Priority 3: Prefer 3.8-flash partial answer if it already streamed a valid "letter"
        snap_d = deep_prog.snapshot()
        if snap_d["content_buf"] or snap_d["reasoning_buf"]:
            partial_deep = extract_partial_stream_answer(snap_d["content_buf"], snap_d["reasoning_buf"])
            if partial_deep is not None and partial_deep.get("letter") in ("A", "B", "C", "D"):
                partial_deep["model"] = deep_m
                partial_deep["thoughts"] = max(0, len(snap_d["reasoning_buf"]) // 4)
                partial_deep["search_used"] = bool(presearch_evidence)
                return partial_deep, "STREAM-PARTIAL-DEEP", hedge_launched

        # Priority 4: Return held gpt-4.1-mini rescue result
        if fast_res is not None:
            return fast_res, "FAST-RESCUE", hedge_launched

        # Zero-ERR fallback: check fast stream buffer
        snap_f = fast_prog.snapshot()
        if snap_f["content_buf"] or snap_f["reasoning_buf"]:
            partial_fast = extract_partial_stream_answer(snap_f["content_buf"], snap_f["reasoning_buf"])
            if partial_fast is not None and partial_fast.get("letter") in ("A", "B", "C", "D"):
                partial_fast["model"] = fast_m
                partial_fast["search_used"] = bool(presearch_evidence)
                return partial_fast, "STREAM-PARTIAL", hedge_launched

        return None, "PRIMARY", hedge_launched

    def _solve_smart_dual(
        self,
        *,
        img_bytes: bytes,
        b64_img: str,
        prof: dict[str, Any],
        s_mode: str,
        mime_type: str,
        hard_deadline: float,
        t_start: float,
        is_risky: bool,
        risk_reason: str,
        presearch_evidence: str | None,
        presearch_meta: dict[str, Any] | None,
        errors: list[str],
    ) -> tuple[dict[str, Any] | None, str, bool]:
        """Execute Smart-Dual Path A (fast-first) or Path B (concurrent risky dual)."""
        fast_m = prof["primary_model"]
        deep_m = prof.get("deep_model") or "gemini/gemini-3.8-flash"
        hedge_m = prof.get("fast_hedge_model") or "gemini/gemini-3.5-flash-lite"

        deep_cutoff = min(
            t_start + float(prof.get("deep_cutoff_sec", DEEP_CUTOFF_SEC)),
            hard_deadline - float(prof.get("primary_hold_buffer_sec", PRIMARY_HOLD_BUFFER_SEC)),
        )
        fast_hedge_at = t_start + float(prof.get("fast_hedge_after_sec", 3.2))
        escalate_min_rem = float(prof.get("escalate_min_remaining_sec", 4.0))

        fast_prof = {
            **prof,
            "thinking_enabled": False,
            "reasoning_effort": None,
            "max_tokens": int(prof.get("fast_max_tokens", 256)),
            "use_json_schema": False,
            "stream": True,
        }
        deep_prof = {
            **prof,
            "thinking_enabled": bool(prof.get("deep_thinking_enabled", True)),
            "reasoning_effort": prof.get("deep_reasoning_effort", "low"),
            "max_tokens": int(prof.get("deep_max_tokens", 768)),
            "stream": True,
        }
        lite_prof = {
            **prof,
            "thinking_enabled": False,
            "reasoning_effort": "none",
            "max_tokens": int(prof.get("fast_max_tokens", 256)),
            "use_json_schema": False,
            "stream": True,
        }

        fast_prog = CallProgress(model_id=fast_m)
        deep_prog = CallProgress(model_id=deep_m)
        lite_prog = CallProgress(model_id=hedge_m)

        def _submit(model_id: str, p_dict: dict[str, Any], fresh: bool, prog: CallProgress) -> Future[dict[str, Any]]:
            return self._executor.submit(
                self.client.complete_quiz,
                model_id=model_id,
                img_bytes=img_bytes,
                b64_img=b64_img,
                profile=p_dict,
                search_mode=s_mode,
                hard_deadline=hard_deadline,
                fresh_connection=fresh,
                mime_type=mime_type,
                progress=prog,
                presearch_evidence=presearch_evidence,
                presearch_meta=presearch_meta,
            )

        def _usable(mid: str) -> bool:
            in_cd, _ = is_model_in_cooldown(mid)
            return bool(mid) and not get_model_caps(mid).disabled and not in_cd

        # Path B (is_risky == True): Launch fast + deep concurrently at t = 0.0s
        if is_risky:
            fast_fut = _submit(fast_m, fast_prof, False, fast_prog) if _usable(fast_m) else None
            deep_fut = _submit(deep_m, deep_prof, True, deep_prog) if _usable(deep_m) else None
            print(
                f"[SMART-DUAL PATH-B | RISK={risk_reason}] Concurrent: {fast_m} + {deep_m} "
                f"(cutoff={deep_cutoff - t_start:.2f}s)",
                flush=True,
            )
            return self._finish_deep_hold_loop(
                fast_m=fast_m,
                deep_m=deep_m,
                fast_fut=fast_fut,
                deep_fut=deep_fut,
                fast_res=None,
                fast_prog=fast_prog,
                deep_prog=deep_prog,
                deep_cutoff=deep_cutoff,
                t_start=t_start,
                hedge_launched=False,
                presearch_evidence=presearch_evidence,
                errors=errors,
            )

        # Path A (is_risky == False): Launch fast_m alone at t = 0.0s
        fast_fut = _submit(fast_m, fast_prof, False, fast_prog) if _usable(fast_m) else None
        pending: dict[Future[dict[str, Any]], str] = {}
        if fast_fut is not None:
            pending[fast_fut] = "fast"

        lite_res: dict[str, Any] | None = None
        hedge_launched = False

        if fast_fut is None and _usable(deep_m):
            deep_fut = _submit(deep_m, deep_prof, True, deep_prog)
            return self._finish_deep_hold_loop(
                fast_m=fast_m,
                deep_m=deep_m,
                fast_fut=None,
                deep_fut=deep_fut,
                fast_res=None,
                fast_prog=fast_prog,
                deep_prog=deep_prog,
                deep_cutoff=deep_cutoff,
                t_start=t_start,
                hedge_launched=False,
                presearch_evidence=presearch_evidence,
                errors=errors,
            )

        while pending and time.time() < deep_cutoff:
            now = time.time()
            if not hedge_launched and fast_fut in pending and now >= fast_hedge_at and _usable(hedge_m):
                if (hard_deadline - now) >= 1.0:
                    hedge_launched = True
                    record_hedge(fast_m, hedge_m)
                    print(
                        f"[FAST-HEDGE] {fast_m} stall at t={now - t_start:.2f}s -> launching {hedge_m}",
                        flush=True,
                    )
                    pending[_submit(hedge_m, lite_prof, True, lite_prog)] = "lite"

            wait_slice = max(0.01, min(0.03, deep_cutoff - now))
            done, _ = wait(list(pending), timeout=wait_slice, return_when=FIRST_COMPLETED)
            for fut in done:
                role = pending.pop(fut)
                model_id = fast_m if role == "fast" else hedge_m
                try:
                    res = fut.result()
                except Exception as exc:
                    status = extract_status_code(exc)
                    errors.append(f"{model_id}({status or type(exc).__name__}): {str(exc)[:100]}")
                    print(f"[ERR-{role.upper()}] {errors[-1]}", flush=True)
                    if is_transient_error(exc):
                        record_transient_error(model_id, status_code=status, error_msg=str(exc))
                    if role == "fast":
                        if lite_res is not None:
                            for other in pending:
                                other.cancel()
                            return lite_res, "HEDGE-RESCUE", hedge_launched
                        if not hedge_launched and _usable(hedge_m) and (hard_deadline - time.time()) >= 1.2:
                            hedge_launched = True
                            record_hedge(fast_m, hedge_m)
                            pending[_submit(hedge_m, lite_prof, True, lite_prog)] = "lite"
                    continue

                if res.get("letter") not in ("A", "B", "C", "D"):
                    continue

                if role == "lite":
                    if fast_fut in pending and time.time() < deep_cutoff:
                        lite_res = res
                        continue
                    for other in pending:
                        other.cancel()
                    return res, "HEDGE-RESCUE", hedge_launched

                # role == "fast" succeeded cleanly!
                for other in pending:
                    other.cancel()
                tier_f = res.get("confidence_tier") or "HIGH_LOGIC"
                dom_f = res.get("domain") or ""
                if tier_f in ("VERIFIED_FACT", "HIGH_LOGIC") and dom_f != "ARTS_POP_CULTURE":
                    return res, "PRIMARY-FAST", hedge_launched

                rem_budget = hard_deadline - time.time()
                if rem_budget >= escalate_min_rem and _usable(deep_m):
                    print(
                        f"[SMART-DUAL ESCALATE] {fast_m}={res['letter']} ({tier_f}, {dom_f}, sisa {rem_budget:.2f}s) "
                        f"-> {deep_m}",
                        flush=True,
                    )
                    deep_fut = _submit(deep_m, deep_prof, True, deep_prog)
                    return self._finish_deep_hold_loop(
                        fast_m=fast_m,
                        deep_m=deep_m,
                        fast_fut=None,
                        deep_fut=deep_fut,
                        fast_res=res,
                        fast_prog=fast_prog,
                        deep_prog=deep_prog,
                        deep_cutoff=deep_cutoff,
                        t_start=t_start,
                        hedge_launched=hedge_launched,
                        presearch_evidence=presearch_evidence,
                        errors=errors,
                    )
                return res, "PRIMARY-FAST", hedge_launched

        for other in pending:
            other.cancel()
        if lite_res is not None:
            return lite_res, "HEDGE-RESCUE", hedge_launched

        for snap_src, mid in ((fast_prog.snapshot(), fast_m), (lite_prog.snapshot(), hedge_m)):
            if snap_src["content_buf"] or snap_src["reasoning_buf"]:
                partial = extract_partial_stream_answer(snap_src["content_buf"], snap_src["reasoning_buf"])
                if partial is not None and partial.get("letter") in ("A", "B", "C", "D"):
                    partial["model"] = mid
                    partial["search_used"] = bool(presearch_evidence)
                    return partial, "STREAM-PARTIAL", hedge_launched

        return None, "PRIMARY", hedge_launched

    def _solve_tri_ensemble(
        self,
        *,
        img_bytes: bytes,
        b64_img: str,
        prof: dict[str, Any],
        s_mode: str,
        mime_type: str,
        hard_deadline: float,
        t_start: float,
        presearch_evidence: str | None,
        presearch_meta: dict[str, Any] | None,
        errors: list[str],
    ) -> tuple[dict[str, Any] | None, str, bool]:
        """Run Cross-Provider Tri-Ensemble with 2-of-3 early lock and 3rd-model tie-breaker."""
        raw_members = list(prof.get("ensemble_models") or [])
        if not raw_members:
            raw_members = [
                {
                    "model_id": prof.get("primary_model", "gemini/gemini-4-argon"),
                    "label": "G4-Argon",
                    "provider": "google",
                    "code": "G4",
                    "reasoning_effort": prof.get("reasoning_effort", "low"),
                    "max_tokens": int(prof.get("max_tokens", 1024)),
                    "priority": 1,
                }
            ]
        provider_priority = list(prof.get("ensemble_provider_priority") or ["google", "openai", "anthropic"])
        ensemble_cutoff = min(
            t_start + float(prof.get("ensemble_cutoff_sec", ENSEMBLE_CUTOFF_SEC)),
            hard_deadline - 0.15,
        )

        slots: list[dict[str, Any]] = []
        for idx, member in enumerate(raw_members):
            mid = str(member.get("model_id") or "")
            if not mid:
                continue
            spec = get_model_spec(mid)
            provider = str(member.get("provider") or spec.get("provider") or "openai").lower()
            code = str(member.get("code") or spec.get("provider_code") or mid[0].upper())
            label = str(member.get("label") or spec.get("short") or mid)
            effort = member.get("reasoning_effort", spec.get("default_reasoning_effort"))
            default_mtok = int(spec.get("default_max_tokens", 768 if (effort and str(effort).lower() != "none") else 320))
            slots.append(
                {
                    "idx": idx,
                    "model_id": mid,
                    "label": label,
                    "provider": provider,
                    "code": code,
                    "provider_rank": provider_priority.index(provider) if provider in provider_priority else 99,
                    "priority": int(member.get("priority", idx + 1)),
                    "effort": effort,
                    "max_tokens": int(member.get("max_tokens", default_mtok)),
                    "prog": CallProgress(model_id=mid),
                    "cancel_event": threading.Event(),
                }
            )

        if not slots:
            return None, "PRIMARY", False

        slots_by_idx = {s["idx"]: s for s in slots}
        usable_slots = [
            s
            for s in slots
            if not get_model_caps(s["model_id"]).disabled and not is_model_in_cooldown(s["model_id"])[0]
        ]
        if not usable_slots:
            usable_slots = [s for s in slots if not get_model_caps(s["model_id"]).disabled]
        if not usable_slots:
            return None, "PRIMARY", False

        pending: dict[Future[dict[str, Any]], int] = {}
        completed: dict[int, dict[str, Any]] = {}
        failed: dict[int, str] = {}

        for s in usable_slots:
            m_prof = {
                **prof,
                "thinking_enabled": bool(s["effort"] and str(s["effort"]).lower() != "none"),
                "reasoning_effort": s["effort"],
                "max_tokens": s["max_tokens"],
                "stream": True,
                "use_json_schema": False,
            }
            fut = self._executor.submit(
                self.client.complete_quiz,
                model_id=s["model_id"],
                img_bytes=img_bytes,
                b64_img=b64_img,
                profile=m_prof,
                search_mode=s_mode,
                hard_deadline=hard_deadline,
                fresh_connection=False,
                mime_type=mime_type,
                progress=s["prog"],
                presearch_evidence=presearch_evidence,
                presearch_meta=presearch_meta,
                cancel_event=s["cancel_event"],
            )
            pending[fut] = s["idx"]

        launch_desc = " + ".join(f"{s['code']}:{s['label']}" for s in usable_slots)
        print(
            f"[TRI-LAUNCH] {launch_desc} (cutoff={max(0.0, ensemble_cutoff - t_start):.2f}s)",
            flush=True,
        )

        def _priority_key(slot_idx: int, res: dict[str, Any]) -> tuple[int, int, int, int]:
            sl = slots_by_idx[slot_idx]
            tier_score = TIER_SCORE_MAP.get(str(res.get("confidence_tier") or "HIGH_LOGIC"), 89)
            return (sl["priority"], sl["provider_rank"], -tier_score, sl["idx"])

        def _format_votes(extra_partial_votes: dict[int, str] | None = None) -> tuple[dict[str, str], str]:
            v_dict: dict[str, str] = {}
            parts: list[str] = []
            for sl in slots:
                si = sl["idx"]
                if si in completed:
                    val = str(completed[si]["letter"])
                elif extra_partial_votes and si in extra_partial_votes:
                    val = f"{extra_partial_votes[si]}~"
                elif si in failed:
                    val = "X"
                else:
                    val = "-"
                v_dict[sl["code"]] = val
                parts.append(f"{sl['code']}:{val}")
            return v_dict, " ".join(parts)

        def _cancel_pending() -> list[str]:
            cancelled: list[str] = []
            for f_rem, si in list(pending.items()):
                sl = slots_by_idx[si]
                sl["cancel_event"].set()
                sl["prog"].abort_stream()
                f_rem.cancel()
                cancelled.append(sl["model_id"])
            pending.clear()
            return cancelled

        def _find_majority() -> tuple[str | None, list[int]]:
            buckets: dict[str, list[int]] = {}
            for si, res in completed.items():
                ltr = str(res.get("letter") or "")
                if ltr in ("A", "B", "C", "D"):
                    buckets.setdefault(ltr, []).append(si)
            best_ltr: str | None = None
            best_idxs: list[int] = []
            for ltr, idxs in buckets.items():
                if len(idxs) >= 2 and len(idxs) > len(best_idxs):
                    best_ltr = ltr
                    best_idxs = idxs
            if best_ltr is None:
                return None, []
            ordered = sorted(best_idxs, key=lambda si: _priority_key(si, completed[si]))
            return best_ltr, ordered

        def _consume_done(done_futs: set[Future[dict[str, Any]]]) -> None:
            ordered = sorted(
                done_futs,
                key=lambda f: (slots_by_idx[pending[f]]["priority"], slots_by_idx[pending[f]]["provider_rank"], slots_by_idx[pending[f]]["idx"]),
            )
            for fut in ordered:
                si = pending.pop(fut)
                sl = slots_by_idx[si]
                mid = sl["model_id"]
                try:
                    res = fut.result()
                except Exception as exc:
                    status = extract_status_code(exc)
                    msg = f"{mid}({status or type(exc).__name__}): {str(exc)[:100]}"
                    errors.append(msg)
                    failed[si] = msg
                    print(f"[ERR-{sl['code']}] {msg}", flush=True)
                    if is_transient_error(exc) and not sl["cancel_event"].is_set():
                        record_transient_error(mid, status_code=status, error_msg=str(exc))
                    continue

                if res.get("letter") in ("A", "B", "C", "D"):
                    completed[si] = res
                    print(
                        f"[TRI-VOTE {sl['code']}] {mid}={res['letter']} ({res.get('confidence_tier')}, "
                        f"t={time.time() - t_start:.2f}s)",
                        flush=True,
                    )
                else:
                    failed[si] = f"{mid}: invalid answer letter"

        def _finalize_result(
            winner: dict[str, Any],
            decision_name: str,
            cancelled_models: list[str],
            extra_partial_votes: dict[int, str] | None = None,
        ) -> tuple[dict[str, Any], str, bool]:
            v_dict, v_str = _format_votes(extra_partial_votes=extra_partial_votes)
            out = dict(winner)
            out["votes"] = v_dict
            out["votes_str"] = v_str
            out["cancelled_models"] = cancelled_models
            return out, decision_name, False

        # Phase 1: Collect completions up to ensemble_cutoff, locking immediately on 2-of-3 agreement
        # or immediately on TRI-SINGLE when all other models have already errored/failed.
        while pending and time.time() < ensemble_cutoff:
            wait_slice = max(0.01, min(0.03, ensemble_cutoff - time.time()))
            done, _ = wait(list(pending), timeout=wait_slice, return_when=FIRST_COMPLETED)
            if not done:
                continue
            _consume_done(done)
            maj_ltr, maj_idxs = _find_majority()
            if maj_ltr is not None:
                cancelled = _cancel_pending() if pending else []
                win_idx = maj_idxs[0]
                is_consensus = len(maj_idxs) == len(completed)
                dec = "TRI-CONSENSUS" if is_consensus else "TRI-MAJORITY"
                return _finalize_result(completed[win_idx], dec, cancelled)
            if len(completed) == 1 and (not pending or len(failed) >= max(1, len(usable_slots) - 1)):
                cancelled = _cancel_pending() if pending else []
                win_idx = next(iter(completed.keys()))
                return _finalize_result(completed[win_idx], "TRI-SINGLE", cancelled)
            if len(completed) >= 2 and not pending:
                win_idx = min(completed.keys(), key=lambda si: _priority_key(si, completed[si]))
                return _finalize_result(completed[win_idx], "TRI-WEIGHTED", [])

        # Phase 2: If 0 models completed by ensemble_cutoff and requests remain, wait until hard_deadline
        hard_stop = hard_deadline - 0.15
        while pending and len(completed) == 0 and time.time() < hard_stop:
            wait_slice = max(0.01, min(0.03, hard_stop - time.time()))
            done, _ = wait(list(pending), timeout=wait_slice, return_when=FIRST_COMPLETED)
            if done:
                _consume_done(done)

        cancelled = _cancel_pending()

        maj_ltr, maj_idxs = _find_majority()
        if maj_ltr is not None:
            win_idx = maj_idxs[0]
            dec = "TRI-CONSENSUS" if len(maj_idxs) == len(completed) else "TRI-MAJORITY"
            return _finalize_result(completed[win_idx], dec, cancelled)

        if len(completed) >= 2:
            win_idx = min(completed.keys(), key=lambda si: _priority_key(si, completed[si]))
            return _finalize_result(completed[win_idx], "TRI-WEIGHTED", cancelled)

        if len(completed) == 1:
            win_idx = next(iter(completed.keys()))
            return _finalize_result(completed[win_idx], "TRI-SINGLE", cancelled)

        # Zero-ERR fallback: scan all ensemble stream buffers in priority order
        partials: list[tuple[int, dict[str, Any]]] = []
        partial_votes: dict[int, str] = {}
        for sl in sorted(usable_slots, key=lambda x: (x["priority"], x["provider_rank"], x["idx"])):
            snap = sl["prog"].snapshot()
            if snap["content_buf"] or snap["reasoning_buf"]:
                partial = extract_partial_stream_answer(snap["content_buf"], snap["reasoning_buf"])
                if partial is not None and partial.get("letter") in ("A", "B", "C", "D"):
                    partial["model"] = sl["model_id"]
                    partial["thoughts"] = max(0, len(snap["reasoning_buf"]) // 4)
                    partial["search_used"] = bool(presearch_evidence)
                    partials.append((sl["idx"], partial))
                    partial_votes[sl["idx"]] = str(partial["letter"])

        if partials:
            p_counts: dict[str, list[tuple[int, dict[str, Any]]]] = {}
            for si, p_res in partials:
                p_counts.setdefault(str(p_res["letter"]), []).append((si, p_res))
            best_p_group = max(p_counts.values(), key=len)
            chosen_p = best_p_group[0][1] if len(best_p_group) >= 2 else partials[0][1]
            return _finalize_result(chosen_p, "STREAM-PARTIAL", cancelled, extra_partial_votes=partial_votes)

        return None, "PRIMARY", False

    def _solve_eco_smart(
        self,
        *,
        img_bytes: bytes | None,
        b64_img: str | None,
        text_prompt: str | None,
        payload_mode: str,
        prof: dict[str, Any],
        s_mode: str,
        mime_type: str,
        hard_deadline: float,
        t_start: float,
        is_risky: bool,
        risk_reason: str,
        presearch_evidence: str | None,
        presearch_meta: dict[str, Any] | None,
        errors: list[str],
    ) -> tuple[dict[str, Any] | None, str, bool]:
        """Run Eco-Smart Text-First routing (1 call standard, 2 concurrent calls risky)."""
        primary_m = resolve_time_aware_model(prof["primary_model"])
        verifier_m = resolve_time_aware_model(prof.get("verifier_model") or "hy4")
        hedge_m = resolve_time_aware_model(prof.get("fast_hedge_model") or "deepseek-v4.1-flash:auto")
        vision_fb_m = resolve_time_aware_model(prof.get("vision_fallback_model") or "gemini/gemini-3-flash-preview")
        verifier_vis_fb = resolve_time_aware_model(
            prof.get("verifier_vision_fallback") or "gemini/gemini-3.1-flash-lite"
        )
        hedge_vis_fb = resolve_time_aware_model(
            prof.get("hedge_vision_fallback") or "gemini/gemini-3.1-flash-lite"
        )

        if payload_mode == "VISION":
            if not get_model_caps(primary_m).vision:
                primary_m = vision_fb_m
            if not get_model_caps(verifier_m).vision:
                verifier_m = verifier_vis_fb
            if not get_model_caps(hedge_m).vision:
                hedge_m = hedge_vis_fb

        def _usable(mid: str) -> bool:
            in_cd, _ = is_model_in_cooldown(mid)
            return bool(mid) and not get_model_caps(mid).disabled and not in_cd

        def _role_profile(mid: str, effort_key: str, max_tok_key: str, default_tok: int) -> dict[str, Any]:
            spec = get_model_spec(mid)
            effort = prof.get(effort_key, spec.get("default_reasoning_effort"))
            thinking_on = bool(spec.get("supports_thinking_extra_body", False)) and bool(
                prof.get("thinking_enabled", True)
            )
            return {
                **prof,
                "thinking_enabled": thinking_on,
                "reasoning_effort": effort,
                "max_tokens": int(prof.get(max_tok_key, default_tok)),
                "use_json_schema": bool(prof.get("use_json_schema", False)),
                "stream": True,
            }

        primary_prof = _role_profile(primary_m, "primary_reasoning_effort", "primary_max_tokens", 512)
        verifier_prof = _role_profile(verifier_m, "verifier_reasoning_effort", "verifier_max_tokens", 512)
        hedge_prof = _role_profile(hedge_m, "hedge_reasoning_effort", "hedge_max_tokens", 320)

        primary_prog = CallProgress(model_id=primary_m)
        verifier_prog = CallProgress(model_id=verifier_m)
        hedge_prog = CallProgress(model_id=hedge_m)

        def _submit(
            model_id: str,
            r_prof: dict[str, Any],
            fresh: bool,
            prog: CallProgress,
            cancel_ev: threading.Event | None = None,
        ) -> Future[dict[str, Any]]:
            return self._executor.submit(
                self.client.complete_quiz,
                model_id=model_id,
                img_bytes=img_bytes if payload_mode == "VISION" else None,
                b64_img=b64_img if payload_mode == "VISION" else None,
                profile=r_prof,
                search_mode=s_mode,
                hard_deadline=hard_deadline,
                fresh_connection=fresh,
                mime_type=mime_type,
                progress=prog,
                presearch_evidence=presearch_evidence,
                presearch_meta=presearch_meta,
                cancel_event=cancel_ev,
                text_prompt=text_prompt if payload_mode == "TEXT-ONLY" else None,
            )

        def _format_two_votes(
            p_res: dict[str, Any],
            v_res: dict[str, Any],
        ) -> tuple[dict[str, str], str]:
            p_spec = get_model_spec(primary_m)
            v_spec = get_model_spec(verifier_m)
            p_lbl = str(p_spec.get("short") or primary_m)[:10]
            v_lbl = str(v_spec.get("short") or verifier_m)[:10]
            if p_lbl == v_lbl:
                p_lbl = f"{p_lbl[:8]}1"
                v_lbl = f"{v_lbl[:8]}2"
            p_l = str(p_res.get("letter") or "-")
            v_l = str(v_res.get("letter") or "-")
            return {p_lbl: p_l, v_lbl: v_l}, f"{p_lbl}:{p_l} {v_lbl}:{v_l}"

        def _resolve_authority(
            p_res: dict[str, Any],
            v_res: dict[str, Any],
            used_hedge: bool,
        ) -> tuple[dict[str, Any], str, bool]:
            votes_map, votes_str = _format_two_votes(p_res, v_res)
            if p_res.get("letter") == v_res.get("letter"):
                chosen = dict(p_res)
                chosen["votes"] = votes_map
                chosen["votes_str"] = votes_str
                return chosen, "ECO-CONSENSUS", used_hedge
            prio = list(prof.get("authority_priority") or ["primary", "verifier"])
            winner_role = prio[0] if prio else "primary"
            chosen = dict(v_res if winner_role == "verifier" else p_res)
            chosen["votes"] = votes_map
            chosen["votes_str"] = votes_str
            return chosen, "ECO-VERIFY", used_hedge

        dual_cutoff = min(
            t_start + float(prof.get("dual_cutoff_sec", 5.8)),
            hard_deadline - float(prof.get("primary_hold_buffer_sec", PRIMARY_HOLD_BUFFER_SEC)),
        )
        hedge_at = t_start + float(prof.get("hedge_trigger_sec", 2.8))
        verify_min_rem = float(prof.get("verify_min_remaining_sec", 3.0))
        hedge_launched = False

        # Branch A: Risky card -> concurrent Primary + Verifier at t = 0.0s
        if is_risky:
            p_cancel = threading.Event()
            v_cancel = threading.Event()
            p_fut = _submit(primary_m, primary_prof, False, primary_prog, p_cancel) if _usable(primary_m) else None
            use_verifier = _usable(verifier_m) and verifier_m != primary_m
            active_v_model = verifier_m if use_verifier else hedge_m
            v_prof = verifier_prof if use_verifier else hedge_prof
            v_prog = verifier_prog if use_verifier else hedge_prog
            v_fut = (
                _submit(active_v_model, v_prof, True, v_prog, v_cancel)
                if (_usable(active_v_model) and active_v_model != primary_m)
                else None
            )
            pending: dict[Future[dict[str, Any]], str] = {}
            if p_fut is not None:
                pending[p_fut] = "primary"
            if v_fut is not None:
                pending[v_fut] = "verifier"
            print(
                f"[ECO-SMART RISKY | {payload_mode} | {risk_reason}] Concurrent: {primary_m} + {active_v_model} "
                f"(cutoff={max(0.1, dual_cutoff - t_start):.2f}s)",
                flush=True,
            )

            p_res: dict[str, Any] | None = None
            v_res: dict[str, Any] | None = None
            while pending and time.time() < dual_cutoff:
                wait_slice = max(0.01, min(0.03, dual_cutoff - time.time()))
                done, _ = wait(list(pending), timeout=wait_slice, return_when=FIRST_COMPLETED)
                for fut in done:
                    role = pending.pop(fut)
                    mid = primary_m if role == "primary" else active_v_model
                    try:
                        res = fut.result()
                    except Exception as exc:
                        status = extract_status_code(exc)
                        errors.append(f"{mid}({status or type(exc).__name__}): {str(exc)[:100]}")
                        print(f"[ECO-ERR-{role.upper()}] {errors[-1]}", flush=True)
                        if is_transient_error(exc):
                            record_transient_error(mid, status_code=status, error_msg=str(exc))
                        continue
                    if res.get("letter") not in ("A", "B", "C", "D"):
                        continue
                    if role == "primary":
                        p_res = res
                    else:
                        v_res = res
                    if p_res is not None and v_res is not None:
                        return _resolve_authority(p_res, v_res, False)

            for other in pending:
                (p_cancel if pending[other] == "primary" else v_cancel).set()
                other.cancel()
            if p_res is not None:
                return p_res, "ECO-SOLO", False
            if v_res is not None:
                return v_res, "HEDGE-RESCUE", False

            for snap_src, mid in ((primary_prog.snapshot(), primary_m), (v_prog.snapshot(), active_v_model)):
                if snap_src["content_buf"] or snap_src["reasoning_buf"]:
                    partial = extract_partial_stream_answer(snap_src["content_buf"], snap_src["reasoning_buf"])
                    if partial is not None and partial.get("letter") in ("A", "B", "C", "D"):
                        partial["model"] = mid
                        partial["search_used"] = bool(presearch_evidence)
                        return partial, "STREAM-PARTIAL", False
            return None, "PRIMARY", False

        # Branch B: Standard card -> 1 call Primary solo (+ hedge on stall / verify only on uncertain)
        p_cancel = threading.Event()
        h_cancel = threading.Event()
        p_fut = _submit(primary_m, primary_prof, False, primary_prog, p_cancel) if _usable(primary_m) else None
        pending_s: dict[Future[dict[str, Any]], str] = {}
        if p_fut is not None:
            pending_s[p_fut] = "primary"
        elif _usable(hedge_m):
            hedge_launched = True
            pending_s[_submit(hedge_m, hedge_prof, True, hedge_prog, h_cancel)] = "hedge"

        hedge_res: dict[str, Any] | None = None
        while pending_s and time.time() < dual_cutoff:
            now = time.time()
            if (
                not hedge_launched
                and p_fut in pending_s
                and now >= hedge_at
                and _usable(hedge_m)
                and (hard_deadline - now) >= 1.0
            ):
                hedge_launched = True
                record_hedge(primary_m, hedge_m)
                print(
                    f"[ECO-HEDGE] {primary_m} stall at t={now - t_start:.2f}s -> launching {hedge_m}",
                    flush=True,
                )
                pending_s[_submit(hedge_m, hedge_prof, True, hedge_prog, h_cancel)] = "hedge"

            wait_slice = max(0.01, min(0.03, dual_cutoff - now))
            done, _ = wait(list(pending_s), timeout=wait_slice, return_when=FIRST_COMPLETED)
            for fut in done:
                role = pending_s.pop(fut)
                mid = primary_m if role == "primary" else hedge_m
                try:
                    res = fut.result()
                except Exception as exc:
                    status = extract_status_code(exc)
                    errors.append(f"{mid}({status or type(exc).__name__}): {str(exc)[:100]}")
                    print(f"[ECO-ERR-{role.upper()}] {errors[-1]}", flush=True)
                    if is_transient_error(exc):
                        record_transient_error(mid, status_code=status, error_msg=str(exc))
                    if role == "primary":
                        if hedge_res is not None:
                            return hedge_res, "HEDGE-RESCUE", hedge_launched
                        if not hedge_launched and _usable(hedge_m) and (hard_deadline - time.time()) >= 1.2:
                            hedge_launched = True
                            record_hedge(primary_m, hedge_m)
                            pending_s[_submit(hedge_m, hedge_prof, True, hedge_prog, h_cancel)] = "hedge"
                    continue

                if res.get("letter") not in ("A", "B", "C", "D"):
                    continue

                if role == "hedge":
                    if p_fut in pending_s and time.time() < dual_cutoff:
                        hedge_res = res
                        continue
                    return res, "HEDGE-RESCUE", hedge_launched

                # role == "primary" succeeded cleanly!
                h_cancel.set()
                for other in pending_s:
                    other.cancel()

                tier_p = res.get("confidence_tier") or "HIGH_LOGIC"
                if tier_p in ("VERIFIED_FACT", "HIGH_LOGIC"):
                    return res, "ECO-SOLO", hedge_launched

                rem_budget = hard_deadline - time.time()
                if rem_budget >= verify_min_rem and _usable(verifier_m) and verifier_m != primary_m:
                    print(
                        f"[ECO-ESCALATE] {primary_m}={res['letter']} ({tier_p}, sisa {rem_budget:.2f}s) -> {verifier_m}",
                        flush=True,
                    )
                    try:
                        v_res = self.client.complete_quiz(
                            model_id=verifier_m,
                            img_bytes=img_bytes if payload_mode == "VISION" else None,
                            b64_img=b64_img if payload_mode == "VISION" else None,
                            profile=verifier_prof,
                            search_mode=s_mode,
                            hard_deadline=hard_deadline,
                            fresh_connection=True,
                            mime_type=mime_type,
                            progress=verifier_prog,
                            presearch_evidence=presearch_evidence,
                            presearch_meta=presearch_meta,
                            text_prompt=text_prompt if payload_mode == "TEXT-ONLY" else None,
                        )
                        if v_res.get("letter") in ("A", "B", "C", "D"):
                            return _resolve_authority(res, v_res, hedge_launched)
                    except Exception as exc:
                        status = extract_status_code(exc)
                        errors.append(f"{verifier_m}({status or type(exc).__name__}): {str(exc)[:100]}")
                        if is_transient_error(exc):
                            record_transient_error(verifier_m, status_code=status, error_msg=str(exc))
                return res, "ECO-SOLO", hedge_launched

        p_cancel.set()
        h_cancel.set()
        for other in pending_s:
            other.cancel()
        if hedge_res is not None:
            return hedge_res, "HEDGE-RESCUE", hedge_launched

        for snap_src, mid in ((primary_prog.snapshot(), primary_m), (hedge_prog.snapshot(), hedge_m)):
            if snap_src["content_buf"] or snap_src["reasoning_buf"]:
                partial = extract_partial_stream_answer(snap_src["content_buf"], snap_src["reasoning_buf"])
                if partial is not None and partial.get("letter") in ("A", "B", "C", "D"):
                    partial["model"] = mid
                    partial["search_used"] = bool(presearch_evidence)
                    return partial, "STREAM-PARTIAL", hedge_launched

        return None, "PRIMARY", hedge_launched

    def solve_card_image(
        self,
        img_bytes: bytes,
        source: str = "manual",
        profile_key: str | None = None,
        search_mode: str = DEFAULT_SEARCH_MODE,
        stop_on_spectator: bool = True,
        bypass_cache: bool = False,
        mime_type: str = "image/jpeg",
        raw_card_img: Image.Image | None = None,
        force_vision: bool = False,
    ) -> tuple[dict[str, Any], int]:
        """Solve a Shopee 12.12 quiz screenshot with proactive pre-search and Zero-ERR fallback."""
        prof_key = resolve_profile_key(profile_key)
        prof = get_profile(prof_key)
        s_mode = prof.get("force_search_mode") or normalize_search_mode(search_mode)

        primary_m = resolve_time_aware_model(prof["primary_model"])
        backup_m = resolve_time_aware_model(
            prof.get("backup_model") or (BACKUP_MODEL if primary_m != BACKUP_MODEL else PRIMARY_MODEL)
        )

        t_start = time.time()
        raw_rgb_for_graphic: Image.Image | None = raw_card_img
        struct_q_box: tuple[int, int, int, int] | None = None
        has_graphic = False

        if run_local_ocr_guard is _DEFAULT_RUN_LOCAL_OCR_GUARD:
            ocr_src = raw_card_img
            if ocr_src is None and img_bytes:
                try:
                    with Image.open(io.BytesIO(img_bytes)) as _im:
                        ocr_src = _im.convert("RGB")
                except Exception:
                    ocr_src = None
            if ocr_src is not None:
                struct = extract_structured_card_ocr(ocr_src)
                ocr_text = struct.clean_text
                is_spectator = struct.is_spectator
                is_non_quiz = struct.is_non_quiz
                ocr_ms = struct.ocr_ms
                guard_len = len(re.sub(r"\s+", " ", ocr_text).strip())
                is_risky, risk_reason = classify_card_risk(ocr_text, structured=struct)
                ocr_question = struct.question or ""
                ocr_options = dict(struct.options or {})
                struct_q_box = struct.question_box
                raw_rgb_for_graphic = (
                    ocr_src.crop(struct.card_bbox)
                    if (struct.card_bbox is not None and ocr_src.size[1] > int(ocr_src.size[0] * 1.45))
                    else ocr_src
                )
                has_graphic = question_has_embedded_graphic(raw_rgb_for_graphic, struct_q_box)
            else:
                guard_len, is_spectator, is_non_quiz, ocr_ms, ocr_text = 0, False, False, 0, ""
                is_risky, risk_reason = False, "standard"
                ocr_question, ocr_options = "", {}
        else:
            ocr_input_bytes = img_bytes
            if raw_card_img is not None:
                raw_buf = io.BytesIO()
                (raw_card_img if raw_card_img.mode == "RGB" else raw_card_img.convert("RGB")).save(
                    raw_buf, format="PNG", compress_level=0
                )
                ocr_input_bytes = raw_buf.getvalue()
            guard_len, is_spectator, is_non_quiz, ocr_ms, ocr_text = run_local_ocr_guard(ocr_input_bytes)
            is_risky, risk_reason = classify_card_risk(ocr_text)
            ocr_question, ocr_options = extract_ocr_question_and_options(ocr_text)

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

        complete_ocr = bool((ocr_question or "").strip()) and all(
            bool(str((ocr_options or {}).get(k, "")).strip()) for k in ("A", "B", "C", "D")
        )
        want_text_first = (prof.get("payload_preference") == "text_first") and (not force_vision)
        if want_text_first and complete_ocr and (not has_graphic):
            payload_mode = "TEXT-ONLY"
            text_payload: str | None = build_text_quiz_user_prompt(
                ocr_question,
                ocr_options,
                evidence_text=presearch_evidence or "",
            )
            b64_img = ""
        else:
            payload_mode = "VISION"
            text_payload = None
            img_bytes = normalize_vision_jpeg(
                img_bytes,
                min_long_edge=VISION_MIN_LONG_EDGE,
                max_long_edge=VISION_MAX_LONG_EDGE,
                min_width=VISION_MIN_WIDTH,
                enhance_low_contrast=True,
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

        if prof.get("routing") == "eco_smart":
            result, decision, hedge_launched = self._solve_eco_smart(
                img_bytes=img_bytes if payload_mode == "VISION" else None,
                b64_img=b64_img if payload_mode == "VISION" else None,
                text_prompt=text_payload,
                payload_mode=payload_mode,
                prof=prof,
                s_mode=s_mode,
                mime_type=mime_type,
                hard_deadline=hard_deadline,
                t_start=t_start,
                is_risky=is_risky,
                risk_reason=risk_reason,
                presearch_evidence=presearch_evidence,
                presearch_meta=presearch_meta,
                errors=errors,
            )
        elif prof.get("routing") == "tri_ensemble":
            result, decision, hedge_launched = self._solve_tri_ensemble(
                img_bytes=img_bytes,
                b64_img=b64_img,
                prof=prof,
                s_mode=s_mode,
                mime_type=mime_type,
                hard_deadline=hard_deadline,
                t_start=t_start,
                presearch_evidence=presearch_evidence,
                presearch_meta=presearch_meta,
                errors=errors,
            )
        elif prof.get("routing") == "smart_dual":
            result, decision, hedge_launched = self._solve_smart_dual(
                img_bytes=img_bytes,
                b64_img=b64_img,
                prof=prof,
                s_mode=s_mode,
                mime_type=mime_type,
                hard_deadline=hard_deadline,
                t_start=t_start,
                is_risky=is_risky,
                risk_reason=risk_reason,
                presearch_evidence=presearch_evidence,
                presearch_meta=presearch_meta,
                errors=errors,
            )
        elif in_cd and backup_m and not backup_caps.disabled and not backup_in_cd:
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

        failover_used = decision not in (
            "PRIMARY",
            "PRIMARY+WEB",
            "PRIMARY-FAST",
            "PRIMARY-DEEP",
            "DUAL-CONSENSUS",
            "ECO-SOLO",
            "ECO-CONSENSUS",
            "ECO-VERIFY",
            "TRI-CONSENSUS",
            "TRI-MAJORITY",
            "TRI-WEIGHTED",
            "TRI-SINGLE",
        )

        question = result.get("question") or ocr_question or ""
        options = result.get("options") or ocr_options or {}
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
            is_risky=is_risky,
            domain=domain,
        )
        if decision in ("STREAM-PARTIAL-DEEP", "STREAM-PARTIAL", "LOW-CONF-FALLBACK"):
            needs_check = True
        elif decision in ("FAST-RESCUE", "HEDGE-RESCUE"):
            needs_check = (
                is_risky
                or domain == "ARTS_POP_CULTURE"
                or tier_name != "VERIFIED_FACT"
                or conf_pct < 70
                or bool(result.get("truncated_recovery"))
            )
        elif decision in ("DUAL-CONSENSUS", "ECO-CONSENSUS", "TRI-CONSENSUS", "TRI-MAJORITY"):
            needs_check = conf_pct < 70
        elif decision in ("ECO-VERIFY", "TRI-WEIGHTED"):
            needs_check = True
        elif decision == "TRI-SINGLE":
            needs_check = conf_pct < 80 or bool(result.get("truncated_recovery"))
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
            "is_risky": is_risky,
            "risk_reason": risk_reason,
            "lang": lang,
            "tts_lang": tts_lang,
            "model": result.get("model") or primary_m,
            "decision": decision,
            "votes": result.get("votes") or {},
            "votes_str": str(result.get("votes_str") or ""),
            "thoughts": int(result.get("thoughts", 0)),
            "search_used": bool(result.get("search_used")),
            "ocr_fallback": bool(result.get("ocr_fallback")),
            "truncated_recovery": bool(result.get("truncated_recovery")),
            "failover_used": failover_used,
            "hedge_launched": hedge_launched,
            "search_query": result.get("search_query") or "",
            "search_provider": result.get("search_provider") or "",
            "spectator": is_spectator,
            "payload_mode": payload_mode,
            "ocr_ms": ocr_ms,
            "llm_ms": llm_ms,
            "total_sec": round(total_dt, 2),
        }

        if decision not in ("STREAM-PARTIAL-DEEP", "STREAM-PARTIAL", "LOW-CONF-FALLBACK"):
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
        votes_tag = f" | votes={payload_out['votes_str']}" if payload_out["votes_str"] else ""
        print(
            f"[{decision} | {payload_mode} | Conf {conf_pct}% ({conf_detail}) | {lang.upper()}->TTS:{tts_lang.upper()}] "
            f"{result['model']} (total {total_dt:.2f}d | Guard {ocr_ms}ms + LLM {llm_ms}ms | think={payload_out['thoughts']}{web_tag}{ocr_tag}{votes_tag})\n"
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
