"""SumoPod AI OpenAI-SDK + httpx client with isolated capabilities and bounded tool-call loop."""

from __future__ import annotations

import base64
import io
import json
import re
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from typing import Any

import httpx
import openai
from openai import OpenAI

from .config import (
    ALL_KNOWN_MODELS,
    CIRCUIT_BREAKER_COOLDOWN_SEC,
    CONNECT_TIMEOUT_SEC,
    DEFAULT_THINKING_MIN_MAX_TOKENS,
    FORCE_IPV4,
    HARD_DEADLINE_SEC,
    KEEPALIVE_EXPIRY_SEC,
    MODEL_RUNTIME_FALLBACKS,
    NIGHT_TURBO_MODEL,
    RATE_LIMIT_COOLDOWN_SEC,
    SUMOPOD_BASE_URL,
    SUMOPOD_USER_INFO_URL,
    TOOL_LOOP_MIN_REMAINING_SEC,
    TRUNCATION_RETRY_MIN_REMAINING_SEC,
    WEB_SEARCH_TIMEOUT_SEC,
    get_model_spec,
    is_default_thinking_model,
    model_supports_thinking,
    model_supports_vision,
    resolve_force_ipv4,
)
from .ocr_guard import extract_high_contrast_text
from .prompts import (
    PUNCHLINE_TYPE_ENUM,
    QUESTION_TYPE_ENUM,
    RESPONSE_FORMAT_JSON_OBJECT,
    RESPONSE_FORMAT_JSON_SCHEMA,
    RESPONSE_FORMAT_PRESOLVE_JSON_SCHEMA,
    RESPONSE_FORMAT_WORDPLAY_SEEDS_JSON_SCHEMA,
    TIER_SCORE_MAP,
    USER_VISION_PROMPT,
    WEB_SEARCH_TOOL,
    _normalize_riddle_mode,
    build_ocr_fallback_user_prompt,
    build_presolve_system_prompt,
    build_presolve_user_prompt,
    build_riddle_lateral_system_prompt,
    build_system_prompt,
    build_math_vision_presolve_user_prompt,
    build_vision_presolve_user_prompt,
    build_vision_user_prompt,
    build_wordplay_seeds_system_prompt,
    build_wordplay_seeds_user_prompt,
)
from .web_search import NO_RESULTS_JSON, format_source_diag
from .web_search import web_search as run_web_search

STATE_LOCK = threading.Lock()


@dataclass
class ModelCapabilities:
    """Isolated capability flags per model ID (degraded independently on HTTP 400)."""

    json_schema: bool = True
    json_object: bool = True
    vision: bool = True
    thinking: bool = True
    thinking_budget: bool = True
    temperature: bool = True
    top_p: bool = True
    seed: bool = True
    reasoning_effort: bool = True
    search: bool = True
    tool_choice_forced: bool = True
    stream_options: bool = True
    default_max_tokens: int = 1536
    min_max_tokens: int = 0
    disabled: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _default_caps_for_model(model_id: str) -> ModelCapabilities:
    spec = get_model_spec(model_id)
    default_seed = not str(model_id or "").strip().lower().startswith("gemini/")
    return ModelCapabilities(
        json_schema=bool(spec.get("supports_json_schema", True)),
        json_object=bool(spec.get("supports_json_object", True)),
        vision=model_supports_vision(model_id),
        thinking=bool(spec.get("supports_thinking_extra_body", False)),
        temperature=bool(spec.get("supports_temperature", True)),
        top_p=bool(spec.get("supports_top_p", True)),
        seed=bool(spec.get("supports_seed", default_seed)),
        reasoning_effort=bool(spec.get("supports_reasoning_effort", True)),
        default_max_tokens=int(spec.get("default_max_tokens", 1536)),
        min_max_tokens=int(spec.get("min_max_tokens", 0) or 0),
    )


@dataclass
class ModelRuntimeState:
    """Runtime health, latency EMA, and circuit-breaker cooldown per model ID."""

    cooldown_until: float = 0.0
    consecutive_503: int = 0
    ema_ms: float = 1500.0
    call_times: deque[float] = field(default_factory=deque)
    session_calls: int = 0
    failovers_from: int = 0
    failovers_to: int = 0
    hedges_from: int = 0
    hedges_to: int = 0
    last_error: str = ""


MODEL_CAPS: dict[str, ModelCapabilities] = {
    m: _default_caps_for_model(m) for m in ALL_KNOWN_MODELS
}
MODEL_STATE: dict[str, ModelRuntimeState] = {
    m: ModelRuntimeState() for m in ALL_KNOWN_MODELS
}


def get_model_caps(model_id: str) -> ModelCapabilities:
    """Return a copy of the isolated ModelCapabilities for model_id."""
    with STATE_LOCK:
        caps = MODEL_CAPS.get(model_id)
        if caps is None:
            caps = _default_caps_for_model(model_id)
            MODEL_CAPS[model_id] = caps
        return ModelCapabilities(**asdict(caps))


def reset_model_caps(model_id: str | None = None) -> None:
    """Reset capability flags and runtime cooldowns for one or all models."""
    with STATE_LOCK:
        targets = [model_id] if model_id else list(set(MODEL_CAPS.keys()) | set(ALL_KNOWN_MODELS))
        for m in targets:
            MODEL_CAPS[m] = _default_caps_for_model(m)
            MODEL_STATE[m] = ModelRuntimeState()


def get_model_state_snapshot(model_id: str) -> dict[str, Any]:
    """Return thread-safe runtime metrics for a model."""
    now = time.time()
    spec = get_model_spec(model_id)
    with STATE_LOCK:
        st = MODEL_STATE.setdefault(model_id, ModelRuntimeState())
        while st.call_times and (now - st.call_times[0]) > 60.0:
            st.call_times.popleft()
        caps = MODEL_CAPS.get(model_id)
        if caps is None:
            caps = _default_caps_for_model(model_id)
            MODEL_CAPS[model_id] = caps
        return {
            "model": model_id,
            "short": spec.get("short", model_id[:20]),
            "total": st.session_calls,
            "rpm": len(st.call_times),
            "ema_ms": int(round(st.ema_ms)),
            "cooldown_sec": max(0.0, round(st.cooldown_until - now, 1)),
            "consecutive_503": st.consecutive_503,
            "failovers_from": st.failovers_from,
            "failovers_to": st.failovers_to,
            "hedges_from": st.hedges_from,
            "hedges_to": st.hedges_to,
            "caps": caps.to_dict(),
        }


def is_model_in_cooldown(model_id: str) -> tuple[bool, float]:
    """Return (in_cooldown, remaining_seconds) for model_id."""
    now = time.time()
    with STATE_LOCK:
        st = MODEL_STATE.setdefault(model_id, ModelRuntimeState())
        rem = st.cooldown_until - now
        if rem > 0:
            return True, rem
        return False, 0.0


def record_call_start(model_id: str) -> None:
    """Increment per-minute and session counters when dispatching an API call."""
    now = time.time()
    with STATE_LOCK:
        st = MODEL_STATE.setdefault(model_id, ModelRuntimeState())
        while st.call_times and (now - st.call_times[0]) > 60.0:
            st.call_times.popleft()
        st.call_times.append(now)
        st.session_calls += 1


def record_success(model_id: str, elapsed_ms: float) -> None:
    """Reset consecutive 503 counter and update latency EMA."""
    with STATE_LOCK:
        st = MODEL_STATE.setdefault(model_id, ModelRuntimeState())
        st.consecutive_503 = 0
        st.cooldown_until = 0.0
        st.last_error = ""
        st.ema_ms = 0.65 * st.ema_ms + 0.35 * elapsed_ms


def record_transient_error(
    model_id: str,
    status_code: int | None = None,
    error_msg: str = "",
) -> bool:
    """Record 429/502/503/connection failure; return True if 90s circuit breaker tripped."""
    now = time.time()
    tripped = False
    with STATE_LOCK:
        st = MODEL_STATE.setdefault(model_id, ModelRuntimeState())
        st.last_error = error_msg[:160]
        if status_code == 429:
            st.cooldown_until = max(st.cooldown_until, now + RATE_LIMIT_COOLDOWN_SEC)
        elif status_code in (503, 502) or status_code is None:
            st.consecutive_503 += 1
            if st.consecutive_503 >= 2:
                st.cooldown_until = max(st.cooldown_until, now + CIRCUIT_BREAKER_COOLDOWN_SEC)
                tripped = True
    return tripped


def record_failover(from_model: str, to_model: str) -> None:
    """Track failover counters across primary and backup models."""
    with STATE_LOCK:
        MODEL_STATE.setdefault(from_model, ModelRuntimeState()).failovers_from += 1
        MODEL_STATE.setdefault(to_model, ModelRuntimeState()).failovers_to += 1


def record_hedge(from_model: str, to_model: str) -> None:
    """Track adaptive hedge launches (parallel backup call on primary stall)."""
    with STATE_LOCK:
        MODEL_STATE.setdefault(from_model, ModelRuntimeState()).hedges_from += 1
        MODEL_STATE.setdefault(to_model, ModelRuntimeState()).hedges_to += 1


class CallProgress:
    """Thread-safe phase marker, stream handle, and partial buffer for Zero-ERR rescue."""

    def __init__(self, model_id: str = "") -> None:
        self._lock = threading.Lock()
        self.phase = "turn1"  # "turn1" | "search" | "turn2"
        self.model_id = model_id
        self.content_buf = ""
        self.reasoning_buf = ""
        self.content_bytes = 0
        self.reasoning_bytes = 0
        self.bytes_received = 0
        self.finish_reason = ""
        self._stream: Any = None
        self._aborted = False

    def set_stream(self, stream_obj: Any) -> None:
        close_now = False
        with self._lock:
            if self._aborted:
                close_now = True
            else:
                self._stream = stream_obj
        if close_now and stream_obj is not None:
            close_fn = getattr(stream_obj, "close", None)
            if callable(close_fn):
                try:
                    close_fn()
                except Exception:
                    pass

    def clear_stream(self) -> None:
        with self._lock:
            self._stream = None

    def abort_stream(self) -> None:
        stream_obj = None
        with self._lock:
            self._aborted = True
            stream_obj = self._stream
            self._stream = None
        if stream_obj is not None:
            close_fn = getattr(stream_obj, "close", None)
            if callable(close_fn):
                try:
                    close_fn()
                except Exception:
                    pass

    def set_turn(self, phase: str, model_id: str | None = None, reset_content: bool = False) -> None:
        with self._lock:
            self.phase = phase
            if model_id:
                self.model_id = model_id
            if reset_content:
                self.content_buf = ""
                self.finish_reason = ""

    def append_content(self, text: str) -> None:
        if not text:
            return
        n_b = len(text.encode("utf-8", errors="ignore"))
        with self._lock:
            self.content_buf += text
            self.content_bytes += n_b
            self.bytes_received += n_b

    def append_reasoning(self, text: str) -> None:
        if not text:
            return
        n_b = len(text.encode("utf-8", errors="ignore"))
        with self._lock:
            self.reasoning_buf += text
            self.reasoning_bytes += n_b
            self.bytes_received += n_b

    def set_finish_reason(self, reason: str) -> None:
        if not reason:
            return
        with self._lock:
            self.finish_reason = reason

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "phase": self.phase,
                "model_id": self.model_id,
                "content_buf": self.content_buf,
                "reasoning_buf": self.reasoning_buf,
                "content_bytes": self.content_bytes,
                "reasoning_bytes": self.reasoning_bytes,
                "bytes_received": self.bytes_received,
                "finish_reason": self.finish_reason,
            }


def degrade_model_caps_on_400(
    model_id: str,
    error_text: str,
    used_features: dict[str, bool],
) -> tuple[bool, str]:
    """Degrade ONLY model_id's capabilities on HTTP 400. Return (can_retry, degraded_feature)."""
    low = (error_text or "").lower()

    keyword_order: list[tuple[str, tuple[str, ...]]] = [
        (
            "vision",
            (
                "image",
                "vision",
                "image_url",
                "multimodal",
                "input_image",
                "only supports text",
                "text only",
                "expected string",
                "content must be a string",
                "does not support image",
                "media",
            ),
        ),
        ("stream_options", ("stream_options", "include_usage")),
        ("seed", ("seed", "deterministic")),
        ("top_p", ("top_p", "top-p", "nucleus")),
        ("tool_choice_forced", ("tool_choice", "forced")),
        ("search", ("tools", "tool", "function", "web_search")),
        ("json_schema", ("json_schema", "schema", "strict")),
        ("json_object", ("json_object", "response_format", "response_mime_type")),
        ("temperature", ("temperature", "only the default (1) value is supported", "unsupported_value")),
        ("thinking_budget", ("thinking_budget", "enable_thinking", "budget_tokens")),
        ("reasoning_effort", ("reasoning_effort", "effort", "reasoning")),
        ("thinking", ("thinking", "extra_body")),
    ]

    with STATE_LOCK:
        caps = MODEL_CAPS.get(model_id)
        if caps is None:
            caps = _default_caps_for_model(model_id)
            MODEL_CAPS[model_id] = caps

        for feat, hints in keyword_order:
            if used_features.get(feat) and getattr(caps, feat) and any(h in low for h in hints):
                if feat == "vision" and str(model_id or "").strip().lower().startswith("claude-"):
                    return False, "vision"
                setattr(caps, feat, False)
                return True, feat

        fallback_ladder = (
            "stream_options",
            "seed",
            "top_p",
            "tool_choice_forced",
            "search",
            "json_schema",
            "json_object",
            "temperature",
            "thinking_budget",
            "reasoning_effort",
            "thinking",
            "vision",
        )
        for feat in fallback_ladder:
            if used_features.get(feat) and getattr(caps, feat):
                if feat == "vision" and str(model_id or "").strip().lower().startswith("claude-"):
                    return False, "vision"
                setattr(caps, feat, False)
                return True, feat

        caps.disabled = True
        return False, "disabled"


def extract_status_code(exc: BaseException) -> int | None:
    """Extract HTTP status code from OpenAI or httpx exceptions."""
    code = getattr(exc, "status_code", None)
    if isinstance(code, int):
        return code
    resp = getattr(exc, "response", None)
    if resp is not None:
        rc = getattr(resp, "status_code", None)
        if isinstance(rc, int):
            return rc
    return None


def is_transient_error(exc: BaseException) -> bool:
    """Return True if exc is transient (503/502/429 or fast connect/timeout error)."""
    code = extract_status_code(exc)
    if code in (429, 502, 503):
        return True
    transient_types = (
        openai.APIConnectionError,
        openai.APITimeoutError,
        httpx.ConnectError,
        httpx.ConnectTimeout,
        httpx.ReadTimeout,
        httpx.RemoteProtocolError,
    )
    return isinstance(exc, transient_types)


def _as_dict(obj: Any) -> dict[str, Any]:
    if obj is None:
        return {}
    if isinstance(obj, dict):
        return obj
    dump = getattr(obj, "model_dump", None)
    if callable(dump):
        try:
            dumped = dump()
            if isinstance(dumped, dict):
                return dumped
        except Exception:
            pass
    return {}


def _get_field(obj: Any, key: str, default: Any = None) -> Any:
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    val = getattr(obj, key, None)
    if val is not None:
        return val
    extra = getattr(obj, "model_extra", None)
    if isinstance(extra, dict) and key in extra:
        return extra[key]
    dumped = _as_dict(obj)
    return dumped.get(key, default)


def _normalize_tool_calls(raw_calls: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_calls, list):
        return []
    out: list[dict[str, Any]] = []
    for idx, tc in enumerate(raw_calls):
        tc_id = str(_get_field(tc, "id", f"call_{idx}") or f"call_{idx}")
        tc_type = str(_get_field(tc, "type", "function") or "function")
        fn = _get_field(tc, "function")
        fn_name = str(_get_field(fn, "name", "") or "")
        fn_args = _get_field(fn, "arguments", "")
        if not isinstance(fn_args, str):
            fn_args = json.dumps(fn_args)
        if fn_name:
            out.append(
                {
                    "id": tc_id,
                    "type": tc_type,
                    "function": {"name": fn_name, "arguments": fn_args},
                }
            )
    return out


def extract_completion_parts(response: Any) -> dict[str, Any]:
    """Defensively extract content, reasoning_content, tool_calls, search metadata, and tokens."""
    choices = _get_field(response, "choices") or []
    choice0 = choices[0] if choices else None
    msg = _get_field(choice0, "message")

    raw_content = _get_field(msg, "content", "")
    if isinstance(raw_content, list):
        parts_txt = []
        for item in raw_content:
            if isinstance(item, str):
                parts_txt.append(item)
            elif isinstance(item, dict) and item.get("text"):
                parts_txt.append(str(item["text"]))
        content = "".join(parts_txt).strip()
    else:
        content = str(raw_content or "").strip()

    reasoning_content = str(_get_field(msg, "reasoning_content", "") or "").strip()
    tool_calls = _normalize_tool_calls(_get_field(msg, "tool_calls"))
    finish_reason = str(_get_field(choice0, "finish_reason", "") or "").strip().lower()

    search_sources: list[dict[str, Any]] = []
    search_used = False
    for container in (msg, choice0, response):
        for key in ("annotations", "citations", "search_results", "web_search"):
            val = _get_field(container, key)
            if not val:
                continue
            if isinstance(val, list) and len(val) > 0:
                search_used = True
                for item in val:
                    if isinstance(item, dict):
                        search_sources.append(item)
                    else:
                        dumped = _as_dict(item)
                        if dumped:
                            search_sources.append(dumped)
            elif isinstance(val, dict) and val:
                search_used = True
                search_sources.append(val)

    usage = _get_field(response, "usage")
    in_tok = int(_get_field(usage, "prompt_tokens", 0) or 0)
    out_tok = int(_get_field(usage, "completion_tokens", 0) or 0)
    details = _get_field(usage, "completion_tokens_details")
    thoughts_tok = int(_get_field(details, "reasoning_tokens", 0) or 0)
    if thoughts_tok == 0 and reasoning_content:
        thoughts_tok = max(1, len(reasoning_content) // 4)

    return {
        "content": content,
        "reasoning_content": reasoning_content,
        "tool_calls": tool_calls,
        "finish_reason": finish_reason,
        "search_used": search_used,
        "search_sources": search_sources,
        "in_tok": in_tok,
        "out_tok": out_tok,
        "thoughts": thoughts_tok,
    }


def _recover_from_reasoning(reasoning_content: str) -> dict[str, Any] | None:
    """Attempt best-effort answer recovery from reasoning_content when output is truncated."""
    text = (reasoning_content or "").strip()
    if not text:
        return None

    # 1. Check for embedded JSON object with a valid letter
    json_matches = list(re.finditer(r"\{[^{}]*\"letter\"\s*:\s*\"[A-Da-d]\"[^{}]*\}", text, flags=re.S))
    if json_matches:
        candidate = parse_quiz_response(json_matches[-1].group(0))
        if candidate.get("letter") in ("A", "B", "C", "D"):
            candidate["truncated_recovery"] = True
            return candidate

    # 2. Scan conclusion phrases near the end of reasoning_content (prefer the latest conclusion)
    tail = text[-1200:]
    patterns = (
        r"(?:jawaban|answer|pilihan|opsi|option|conclusion|therefore|jadi)\s*"
        r"(?:(?:yang|is)\s+(?:benar|tepat|correct)\s*)?(?:adalah|is|:|=|->|=>)?\s*\*?\*?([A-D])\b(?!\s*[-\u2013]\s*[A-D]\b)"
        r"(?:\s*[\.\)\:\-]\s*([^\n\.\*]{1,80}))?",
        r"(?:select|choose|pick|final\s+answer)\s*(?:is|adalah|:)?\s*\*?\*?([A-D])\b(?!\s*[-\u2013]\s*[A-D]\b)"
        r"(?:\s*[\.\)\:\-]\s*([^\n\.\*]{1,80}))?",
        r"\*\*([A-D])(?:\.\s*([^\n\*]{1,60}))?\*\*",
        r"(?:maka|berarti|sehingga|so|thus|hence|ketemu|jawabannya)\s*"
        r"(?:(?:jawaban|opsi|pilihan|option|answer)\s*)?(?:yang\s+(?:benar|tepat|paling\s+tepat)\s*)?"
        r"(?:adalah|is|:|=|->|=>)?\s*\*?\*?([A-D])\b(?!\s*[-\u2013]\s*[A-D]\b)"
        r"(?:\s*[\.\)\:\-]\s*([^\n\.\*]{1,80}))?",
        r"(?:->|=>)\s*\*?\*?([A-D])\b(?!\s*[-\u2013]\s*[A-D]\b)(?:\s*[\.\)\:\-]\s*([^\n\.\*]{1,60}))?",
        r"\b([A-D])\b(?!\s*[-\u2013]\s*[A-D]\b)\s+(?:is\s+correct|adalah\s+(?:jawaban\s+)?(?:yang\s+)?(?:benar|tepat))()",
    )
    best_match: tuple[int, int, str, str] | None = None
    for idx, pat in enumerate(patterns):
        offset = max(0, len(tail) - 800) if idx == 2 else 0
        region = tail[offset:]
        for m in re.finditer(pat, region, flags=re.I):
            end_pos = offset + m.end()
            ltr_raw = m.group(1)
            body_raw = m.group(2) if m.lastindex and m.lastindex >= 2 else ""
            # Tie-break equal end positions by earlier (more explicit) pattern index
            cand_key = (end_pos, -idx)
            if best_match is None or cand_key > (best_match[0], best_match[1]):
                best_match = (end_pos, -idx, ltr_raw, body_raw or "")
    if best_match is not None:
        _, _, ltr_raw, body_raw = best_match
        letter = ltr_raw.upper()
        body = body_raw.strip()
        full = f"{letter}. {body}" if body else letter
        return {
            "question": "",
            "options": {},
            "domain": "",
            "question_type": "",
            "has_alt_interpretation": False,
            "alt_letter": "",
            "reasoning": "Diekstrak dari penalaran (respons terpotong).",
            "confidence_tier": "MODERATE_UNCERTAIN",
            "self_confidence": TIER_SCORE_MAP["MODERATE_UNCERTAIN"],
            "letter": letter,
            "text": body,
            "answer": full,
            "truncated_recovery": True,
        }
    return None


def extract_partial_stream_answer(content_buf: str, reasoning_buf: str) -> dict[str, Any] | None:
    """Best-effort extraction from partial streaming content/reasoning buffers."""
    c_raw = (content_buf or "").strip()
    r_raw = (reasoning_buf or "").strip()
    if not c_raw and not r_raw:
        return None

    candidate: dict[str, Any] | None = None
    if c_raw:
        p = parse_quiz_response(c_raw)
        if p.get("letter") in ("A", "B", "C", "D"):
            candidate = p
        else:
            m_ltr = re.search(r'"letter"\s*:\s*"([A-Da-d])"', c_raw)
            if m_ltr:
                ltr = m_ltr.group(1).upper()
                m_txt = re.search(r'"text"\s*:\s*"((?:[^"\\]|\\.)*)', c_raw)
                body = m_txt.group(1).strip() if m_txt else ""
                m_dom = re.search(r'"domain"\s*:\s*"([A-Z_]+)"', c_raw)
                candidate = {
                    "question": "",
                    "options": {},
                    "domain": m_dom.group(1) if m_dom else "",
                    "reasoning": "",
                    "confidence_tier": "LOW_GUESS",
                    "self_confidence": TIER_SCORE_MAP["LOW_GUESS"],
                    "letter": ltr,
                    "text": body,
                    "answer": f"{ltr}. {body}" if body else ltr,
                }
            else:
                m_rsn = re.search(r'"reasoning"\s*:\s*"((?:[^"\\]|\\.)*)', c_raw)
                if m_rsn and m_rsn.group(1).strip():
                    candidate = _recover_from_reasoning(m_rsn.group(1))
    if candidate is None and r_raw:
        candidate = _recover_from_reasoning(r_raw)
    if candidate is None:
        combined = f"{r_raw}\n{c_raw}".strip()
        m_all = re.findall(
            r"(?:jawaban|answer|opsi|option|pilih|jadi|->|\*\*)\s*[:=\-]?\s*\*?\*?([A-D])\b(?:\.\s*([^\n\.\*]{1,60}))?",
            combined[-1500:],
            flags=re.I,
        )
        if not m_all:
            m_all = re.findall(r"\b([A-D])\s*[\.\)]\s*([^\n]{2,50})", combined[-800:])
        if m_all:
            ltr_raw, body_raw = m_all[-1]
            ltr = ltr_raw.upper()
            body = (body_raw or "").strip()
            candidate = {
                "question": "",
                "options": {},
                "domain": "",
                "reasoning": "",
                "confidence_tier": "LOW_GUESS",
                "self_confidence": TIER_SCORE_MAP["LOW_GUESS"],
                "letter": ltr,
                "text": body,
                "answer": f"{ltr}. {body}" if body else ltr,
            }

    if candidate is None or candidate.get("letter") not in ("A", "B", "C", "D"):
        return None

    candidate["confidence_tier"] = "LOW_GUESS"
    candidate["self_confidence"] = TIER_SCORE_MAP["LOW_GUESS"]
    candidate["reasoning"] = "Time nearly up. Uncertain, must check the screen!"
    candidate["partial_stream"] = True
    candidate.setdefault("question_type", "")
    candidate.setdefault("has_alt_interpretation", False)
    candidate.setdefault("alt_letter", "")
    return candidate


def salvage_stream_buffer_vote(
    content_buf: str,
    reasoning_buf: str = "",
    model_id: str = "",
) -> dict[str, Any] | None:
    """Attempt strict JSON recovery (complete or missing closing brace) from a live stream buffer."""
    c_raw = _strip_markdown_fences(content_buf or "").strip()
    if not c_raw or '"letter"' not in c_raw:
        return None

    candidates: list[str] = [c_raw]
    trimmed = c_raw.rstrip(", \t\r\n")

    depth = 0
    in_str = False
    esc = False
    for ch in trimmed:
        if esc:
            esc = False
        elif ch == "\\" and in_str:
            esc = True
        elif ch == '"':
            in_str = not in_str
        elif not in_str:
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth = max(0, depth - 1)
    if depth > 0 and not in_str:
        candidates.append(trimmed + ("}" * depth))

    seen: set[str] = set()
    for cand in candidates:
        if not cand or cand in seen:
            continue
        seen.add(cand)
        obj = _extract_balanced_json_object(cand)
        if not isinstance(obj, dict):
            continue
        ltr_raw = str(obj.get("letter", "") or "").strip().upper()[:1]
        if ltr_raw not in ("A", "B", "C", "D"):
            continue
        parsed = parse_quiz_response(cand)
        if parsed.get("parsed_json") and parsed.get("letter") in ("A", "B", "C", "D"):
            parsed.update(
                {
                    "model": model_id or "",
                    "thoughts": max(0, len(reasoning_buf or "") // 4),
                    "reasoning_content": reasoning_buf or "",
                    "ocr_fallback": False,
                    "json_fallback": False,
                    "truncated_recovery": False,
                    "search_used": False,
                    "salvaged_buffer": True,
                }
            )
            return parsed
    return None


def salvage_early_buffer_commit(
    content_buf: str,
    reasoning_buf: str = "",
    *,
    model_id: str = "",
    options: dict[str, str] | None = None,
    require_complete_reason: bool = True,
) -> dict[str, Any] | None:
    """Late-stream commit when partial JSON has 'letter' + high 'tier'/'answer' (and complete 'reason' before final 0.35s)."""
    c_raw = _strip_markdown_fences(content_buf or "").strip()
    if not c_raw:
        return None
    m_ltr = re.search(r'"letter"\s*:\s*"([A-Da-d])"', c_raw)
    if not m_ltr:
        return None
    ltr = m_ltr.group(1).upper()
    m_reason = re.search(r'"(?:reason|reasoning)"\s*:\s*"((?:[^"\\]|\\.)*)"', c_raw)
    reason_val = m_reason.group(1).strip() if m_reason else ""
    has_complete_reason = len(reason_val) >= 12
    if require_complete_reason and not has_complete_reason:
        return None
    m_tier = re.search(r'"(?:confidence_tier|tier)"\s*:\s*"([A-Z_]+)"', c_raw)
    tier_val = m_tier.group(1).strip().upper() if m_tier else ""
    tier_ok = tier_val in ("VERIFIED_FACT", "HIGH_LOGIC")
    m_ans = re.search(r'"(?:answer|text)"\s*:\s*"((?:[^"\\]|\\.)*)"', c_raw)
    ans_val = m_ans.group(1).strip() if m_ans else ""
    opt_text = str((options or {}).get(ltr) or "").strip()
    ans_matches_opt = False
    if ans_val and opt_text:
        n_ans = re.sub(r"[^a-z0-9]+", "", ans_val.lower())
        n_opt = re.sub(r"[^a-z0-9]+", "", opt_text.lower())
        ans_matches_opt = bool(n_ans and n_opt and (n_ans == n_opt or n_ans in n_opt or n_opt in n_ans))
    if not (tier_ok or ans_matches_opt or has_complete_reason):
        return None
    parsed = parse_quiz_response(c_raw)
    parsed["letter"] = ltr
    if opt_text:
        parsed["text"] = opt_text
        parsed["answer"] = f"{ltr}. {opt_text}"
    elif ans_val:
        parsed["text"] = ans_val
        parsed["answer"] = f"{ltr}. {ans_val}"
    if has_complete_reason and not str(parsed.get("reasoning") or "").strip():
        parsed["reasoning"] = reason_val
    if "directly matches the question clue" in str(parsed.get("reasoning") or "").lower():
        parsed["reasoning"] = ""
    if tier_val in TIER_SCORE_MAP:
        parsed["confidence_tier"] = tier_val
        parsed["self_confidence"] = TIER_SCORE_MAP[tier_val]
    else:
        parsed["confidence_tier"] = "HIGH_LOGIC" if ans_matches_opt else "MODERATE_UNCERTAIN"
        parsed["self_confidence"] = TIER_SCORE_MAP[parsed["confidence_tier"]]
    parsed.update(
        {
            "model": model_id or "",
            "thoughts": max(0, len(reasoning_buf or "") // 4),
            "reasoning_content": reasoning_buf or "",
            "ocr_fallback": False,
            "json_fallback": False,
            "truncated_recovery": False,
            "search_used": False,
            "salvaged_buffer": True,
            "early_buffer_salvage": True,
        }
    )
    return parsed


def _parse_web_search_query(raw_args: str) -> str:
    txt = (raw_args or "").strip()
    if not txt:
        return ""
    try:
        obj = json.loads(txt)
        if isinstance(obj, dict):
            return str(obj.get("query", "") or "").strip()
    except Exception:
        pass
    m = re.search(r'"query"\s*:\s*"([^"]+)"', txt)
    if m:
        return m.group(1).strip()
    return txt[:120]


def parse_answer_text(raw_text: str) -> tuple[str, str, str]:
    """Parse plain single-line answer like 'B. Tulus' into (letter, body, full)."""
    cleaned = re.sub(r"[*_`#]", "", raw_text or "").strip()
    first_line = next((ln.strip() for ln in cleaned.splitlines() if ln.strip()), "")
    m = re.match(
        r"^(?:(?:Opsi|Option|Answer|Jawaban)\s*[:\-]?\s*)?([A-Da-d])(?:\s*[\.\)\:\-]\s*(.*))?$",
        first_line,
        re.I,
    )
    if m:
        letter = m.group(1).upper()
        body = (m.group(2) or "").strip()
        full = f"{letter}. {body}" if body else letter
        return letter, body, full
    return "", first_line, (first_line or "Unreadable")


def _tier_to_score(tier_raw: Any, default: str = "HIGH_LOGIC") -> tuple[str, int]:
    t = str(tier_raw or "").strip().upper()
    if t in TIER_SCORE_MAP:
        return t, TIER_SCORE_MAP[t]
    return default, TIER_SCORE_MAP[default]


def _strip_markdown_fences(raw_text: str) -> str:
    """Strip Markdown code fences around or inside model JSON responses."""
    raw = (raw_text or "").strip()
    if "```" not in raw:
        return raw
    raw = re.sub(r"```(?:json|JSON)?\s*", "", raw)
    return raw.replace("```", "").strip()


def _extract_balanced_json_object(raw_text: str) -> dict[str, Any] | None:
    """Extract the best valid JSON dict from text with prose/fences/trailing text."""
    text = _strip_markdown_fences(raw_text)
    if not text:
        return None
    try:
        direct = json.loads(text)
        if isinstance(direct, dict):
            return direct
        if isinstance(direct, list):
            for item in direct:
                if isinstance(item, dict):
                    content = item.get("content")
                    if isinstance(content, str) and content.strip():
                        nested = _extract_balanced_json_object(content)
                        if nested is not None:
                            return nested
                    if str(item.get("letter", "")).strip().upper()[:1] in ("A", "B", "C", "D"):
                        return item
    except Exception:
        pass

    candidates: list[dict[str, Any]] = []
    n = len(text)
    i = 0
    while i < n:
        if text[i] != "{":
            i += 1
            continue
        depth = 0
        in_str = False
        escape = False
        j = i
        while j < n:
            ch = text[j]
            if escape:
                escape = False
            elif ch == "\\" and in_str:
                escape = True
            elif ch == '"':
                in_str = not in_str
            elif not in_str:
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        snippet = text[i : j + 1]
                        try:
                            obj = json.loads(snippet)
                            if isinstance(obj, dict):
                                if str(obj.get("letter", "")).strip().upper()[:1] in ("A", "B", "C", "D"):
                                    return obj
                                candidates.append(obj)
                        except Exception:
                            pass
                        break
            j += 1
        i += 1

    return candidates[0] if candidates else None


def _parse_bool_flag(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        return val.strip().lower() in ("true", "1", "yes")
    if isinstance(val, (int, float)):
        return bool(val)
    return False


def _normalize_question_type(raw_qt: Any) -> str:
    qt = str(raw_qt or "").strip().upper()
    if qt == "RIDDLE_PUN_TRAP":
        return "PUN_JOKE_AMBIGUOUS"
    return qt if qt in QUESTION_TYPE_ENUM else ""


def _normalize_punchline_type(raw_pt: Any) -> str:
    pt = str(raw_pt or "").strip().upper()
    return pt if pt in PUNCHLINE_TYPE_ENUM else ""


def _normalize_punchline_strength(raw_ps: Any) -> str:
    val = str(raw_ps or "").strip().upper()
    if val in ("EXACT_CLASSIC_PUN", "PLAUSIBLE_PUN", "STRETCHED_OR_LITERAL"):
        return val
    return ""


def _normalize_alt_letter(raw_alt: Any, main_letter: str) -> str:
    alt = str(raw_alt or "").strip().upper()[:1]
    if alt in ("A", "B", "C", "D") and alt != (main_letter or "").strip().upper():
        return alt
    return ""


def _flatten_reasoning_text(raw_val: Any) -> str:
    """Flatten structured dict/list or stringified JSON containers into clean plain text."""
    if raw_val is None:
        return ""
    if isinstance(raw_val, dict):
        parts = [_flatten_reasoning_text(v) for v in raw_val.values()]
        return " ".join(p for p in parts if p).strip()
    if isinstance(raw_val, (list, tuple)):
        parts = [_flatten_reasoning_text(v) for v in raw_val]
        return " ".join(p for p in parts if p).strip()
    txt = str(raw_val or "").strip()
    if not txt:
        return ""
    if (txt.startswith("{") and txt.endswith("}")) or (txt.startswith("[") and txt.endswith("]")):
        try:
            loaded = json.loads(txt)
            if isinstance(loaded, (dict, list)):
                flattened = _flatten_reasoning_text(loaded)
                if flattened:
                    return flattened
        except Exception:
            pass
    txt = txt.replace('\\"', '"').replace("\\'", "'")
    return re.sub(r"\s+", " ", txt).strip()


def _normalize_phonetic_scan(raw_scan: Any) -> dict[str, str]:
    """Safely normalize optional phonetic_scan dict keyed by A-D."""
    out: dict[str, str] = {}
    if not isinstance(raw_scan, dict):
        return out
    for k, v in raw_scan.items():
        key = str(k or "").strip().upper()[:1]
        if key in ("A", "B", "C", "D"):
            val = _flatten_reasoning_text(v)
            if val:
                out[key] = val[:160]
    return out


def _normalize_idiom_variants(raw_variants: Any) -> list[str]:
    """Safely normalize optional idiom_variants scratchpad list."""
    if isinstance(raw_variants, (list, tuple)):
        return [s for s in (_flatten_reasoning_text(x)[:80] for x in raw_variants[:6]) if s]
    if isinstance(raw_variants, str) and raw_variants.strip():
        return [raw_variants.strip()[:80]]
    return []


def parse_quiz_response(raw_text: str) -> dict[str, Any]:
    """Resiliently parse JSON or plain-text model output into standardized fields."""
    raw = _strip_markdown_fences(raw_text)

    question = ""
    options: dict[str, str] = {}
    domain = ""
    reasoning = ""
    tier_name = "HIGH_LOGIC"
    self_conf = TIER_SCORE_MAP["HIGH_LOGIC"]
    letter = ""
    body = ""
    question_type = ""
    punchline_type = ""
    punchline_strength = ""
    has_alt_interpretation = False
    is_literal_metaphor = False
    alt_letter_raw: Any = ""
    backup_letter_raw: Any = ""
    backup_reason_raw: Any = ""
    idiom_variants: list[str] = []
    trait_id_synonyms: list[str] = []
    option_en_map: dict[str, str] = {}
    pun_direction = ""
    phonetic_scan: dict[str, str] = {}

    parsed_obj = _extract_balanced_json_object(raw)
    if parsed_obj is None and raw.lstrip().startswith("["):
        # Salvage malformed key-value array hallucinations: ["reason", "...", "letter", "D", ...]
        _kv_strings = re.findall(r'"((?:[^"\\]|\\.)*)"', raw)
        if len(_kv_strings) >= 4:
            _kv_dict: dict[str, Any] = {}
            for _ki in range(0, len(_kv_strings) - 1, 2):
                _kk = _kv_strings[_ki].strip()
                if _kk and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", _kk):
                    _kv_dict[_kk] = _kv_strings[_ki + 1]
            if _kv_dict.get("letter"):
                parsed_obj = _kv_dict

    if parsed_obj is not None:
        question = str(parsed_obj.get("question", "") or "").strip()
        raw_opts = parsed_obj.get("options") or {}
        if isinstance(raw_opts, dict):
            for k in ("A", "B", "C", "D"):
                v = str(raw_opts.get(k, "") or "").strip()
                if v:
                    options[k] = v
        domain = str(parsed_obj.get("domain", "") or "").strip()
        raw_rsn = parsed_obj.get("reasoning")
        if raw_rsn in (None, ""):
            raw_rsn = parsed_obj.get("reason", "")
        reasoning = _flatten_reasoning_text(raw_rsn)
        raw_tier = parsed_obj.get("confidence_tier")
        if raw_tier in (None, ""):
            raw_tier = parsed_obj.get("tier") or parsed_obj.get("confidence")
        tier_name, self_conf = _tier_to_score(raw_tier, default="HIGH_LOGIC")
        ltr = str(parsed_obj.get("letter", "") or "").strip().upper()[:1]
        if ltr in ("A", "B", "C", "D"):
            letter = ltr
        raw_body = parsed_obj.get("text")
        if raw_body in (None, ""):
            raw_body = parsed_obj.get("answer", "")
        body = str(raw_body or "").strip()
        if letter in ("A", "B", "C", "D") and body:
            m_pref = re.match(r"^([A-D])\s*[\.\)\:\-]\s*(.+)$", body, re.I)
            if m_pref and m_pref.group(1).upper() == letter and not str(options.get(letter, "")).startswith(body[:2]):
                body = m_pref.group(2).strip()
        question_type = _normalize_question_type(parsed_obj.get("question_type") or parsed_obj.get("type"))
        punchline_type = _normalize_punchline_type(parsed_obj.get("punchline_type"))
        punchline_strength = _normalize_punchline_strength(parsed_obj.get("punchline_strength"))
        has_alt_interpretation = _parse_bool_flag(parsed_obj.get("has_alt_interpretation", False))
        is_literal_metaphor = _parse_bool_flag(parsed_obj.get("is_literal_metaphor", False))
        alt_letter_raw = parsed_obj.get("alt_letter", "")
        backup_letter_raw = parsed_obj.get("backup_letter", "")
        backup_reason_raw = parsed_obj.get("backup_reason") or parsed_obj.get("alt_reason") or ""
        merged_idioms: list[str] = []
        seen_idioms: set[str] = set()
        for src_key in ("idioms", "en_idioms", "en_id_idioms", "idiom_variants", "slang_roots", "slang"):
            for item in _normalize_idiom_variants(parsed_obj.get(src_key)):
                low = item.lower()
                if low not in seen_idioms:
                    seen_idioms.add(low)
                    merged_idioms.append(item)
        idiom_variants = merged_idioms[:8]
        raw_trait_syn = parsed_obj.get("trait_id_synonyms")
        if raw_trait_syn is None:
            raw_trait_syn = parsed_obj.get("id_syn")
        trait_id_synonyms = _normalize_idiom_variants(raw_trait_syn)[:8]
        raw_opt_en = parsed_obj.get("option_en_map")
        if raw_opt_en is None:
            raw_opt_en = parsed_obj.get("en_opts")
        if isinstance(raw_opt_en, dict):
            for k in ("A", "B", "C", "D"):
                ev_o = str(raw_opt_en.get(k) or "").strip()
                if ev_o:
                    option_en_map[k] = ev_o[:64]
        raw_pun_dir = parsed_obj.get("pun_direction")
        if raw_pun_dir in (None, ""):
            raw_pun_dir = parsed_obj.get("pun_dir", "")
        pun_direction = str(raw_pun_dir or "").strip()[:32]
        raw_pun_hits = (
            parsed_obj.get("pun_hits")
            if parsed_obj.get("pun_hits") is not None
            else (
                parsed_obj.get("phonetic_hits")
                if parsed_obj.get("phonetic_hits") is not None
                else parsed_obj.get("phonetic_scan")
            )
        )
        phonetic_scan = _normalize_phonetic_scan(raw_pun_hits)
    else:
        m_ltr = re.search(r'"letter"\s*:\s*"([A-Da-d])"', raw)
        if m_ltr:
            letter = m_ltr.group(1).upper()
            m_txt = re.search(r'"(?:text|answer)"\s*:\s*"((?:[^"\\]|\\.)*)', raw)
            body = m_txt.group(1).strip() if m_txt else ""
            if body:
                m_pref = re.match(r"^([A-D])\s*[\.\)\:\-]\s*(.+)$", body, re.I)
                if m_pref and m_pref.group(1).upper() == letter:
                    body = m_pref.group(2).strip()
            m_dom = re.search(r'"domain"\s*:\s*"([A-Z_]+)"', raw)
            if m_dom:
                domain = m_dom.group(1).strip()
            m_q = re.search(r'"question"\s*:\s*"((?:[^"\\]|\\.)*)', raw)
            if m_q:
                question = m_q.group(1).strip()
            m_r = re.search(r'"(?:reasoning|reason)"\s*:\s*"((?:[^"\\]|\\.)*)', raw)
            if m_r:
                reasoning = _flatten_reasoning_text(m_r.group(1))
            m_t = re.search(r'"(?:confidence_tier|tier)"\s*:\s*"([A-Z_]+)"', raw)
            if m_t:
                tier_name, self_conf = _tier_to_score(m_t.group(1), default="MODERATE_UNCERTAIN")
            m_qt = re.search(r'"question_type"\s*:\s*"([A-Z_]+)"', raw)
            if m_qt:
                question_type = _normalize_question_type(m_qt.group(1))
            m_pt = re.search(r'"punchline_type"\s*:\s*"([A-Z_]+)"', raw)
            if m_pt:
                punchline_type = _normalize_punchline_type(m_pt.group(1))
            m_ps = re.search(r'"punchline_strength"\s*:\s*"([A-Z_]+)"', raw)
            if m_ps:
                punchline_strength = _normalize_punchline_strength(m_ps.group(1))
            m_ha = re.search(r'"has_alt_interpretation"\s*:\s*(true|false|"true"|"false")', raw, flags=re.I)
            if m_ha:
                has_alt_interpretation = _parse_bool_flag(m_ha.group(1).strip('"'))
            m_ilm = re.search(r'"is_literal_metaphor"\s*:\s*(true|false|"true"|"false")', raw, flags=re.I)
            if m_ilm:
                is_literal_metaphor = _parse_bool_flag(m_ilm.group(1).strip('"'))
            m_alt = re.search(r'"alt_letter"\s*:\s*"([A-Da-d])"', raw)
            if m_alt:
                alt_letter_raw = m_alt.group(1)
            m_bkp = re.search(r'"backup_letter"\s*:\s*"([A-Da-d])"', raw)
            if m_bkp:
                backup_letter_raw = m_bkp.group(1)
            m_br = re.search(r'"(?:backup_reason|alt_reason)"\s*:\s*"((?:[^"\\]|\\.)*)', raw)
            if m_br:
                backup_reason_raw = m_br.group(1)
        else:
            letter, body, _ = parse_answer_text(raw)
            tier_name, self_conf = "MODERATE_UNCERTAIN", TIER_SCORE_MAP["MODERATE_UNCERTAIN"]

    alt_letter = _normalize_alt_letter(alt_letter_raw, letter)
    backup_letter = _normalize_alt_letter(backup_letter_raw, letter)
    backup_reason = _flatten_reasoning_text(backup_reason_raw)
    if reasoning and re.fullmatch(r"[A-Da-d][\.\)\:\-]?", reasoning.strip()):
        reasoning = "Response truncated before the full explanation; check the options on screen."
    if letter in options and not body:
        body = options[letter]
    full = f"{letter}. {body}" if (letter and body) else (letter or body or "Unreadable")
    return {
        "question": question,
        "options": options,
        "domain": domain,
        "question_type": question_type,
        "punchline_type": punchline_type,
        "punchline_strength": punchline_strength,
        "has_alt_interpretation": has_alt_interpretation,
        "is_literal_metaphor": is_literal_metaphor,
        "alt_letter": alt_letter,
        "backup_letter": backup_letter,
        "backup_reason": backup_reason,
        "idioms": idiom_variants,
        "trait_id_synonyms": trait_id_synonyms,
        "option_en_map": option_en_map,
        "pun_direction": pun_direction,
        "pun_hits": phonetic_scan,
        "en_idioms": idiom_variants,
        "phonetic_hits": phonetic_scan,
        "idiom_variants": idiom_variants,
        "phonetic_scan": phonetic_scan,
        "reasoning": reasoning,
        "confidence_tier": tier_name,
        "self_confidence": self_conf,
        "letter": letter,
        "text": body,
        "answer": full,
        "parsed_json": parsed_obj is not None,
    }


def _normalize_aliases(raw_aliases: Any, canonical: str = "") -> list[str]:
    """Normalize optional pre-solve aliases list into unique clean short strings."""
    if isinstance(raw_aliases, (list, tuple)):
        candidates = [_flatten_reasoning_text(x)[:80] for x in raw_aliases[:8]]
    elif isinstance(raw_aliases, str) and raw_aliases.strip():
        candidates = [s.strip()[:80] for s in re.split(r"[,;\n]+", raw_aliases)]
    else:
        candidates = []
    out: list[str] = []
    seen = {canonical.strip().lower()} if canonical.strip() else set()
    for item in candidates:
        low = item.lower().strip()
        if item and low not in seen:
            seen.add(low)
            out.append(item)
        if len(out) >= 6:
            break
    return out


def parse_presolve_response(raw_text: str) -> dict[str, Any]:
    """Parse Question-Only pre-solve JSON (with regex recovery for partial output)."""
    raw = _strip_markdown_fences(raw_text)
    canonical_answer = ""
    aliases: list[str] = []
    reasoning = ""
    tier_name = "MODERATE_UNCERTAIN"
    self_conf = TIER_SCORE_MAP["MODERATE_UNCERTAIN"]
    question_type = "FACTUAL"
    option_dependent = False
    en_idioms: list[str] = []
    visual_cue = ""

    parsed_obj = _extract_balanced_json_object(raw)
    if parsed_obj is None and raw.lstrip().startswith("["):
        _kv_strings = re.findall(r'"((?:[^"\\]|\\.)*)"', raw)
        if len(_kv_strings) >= 4:
            _kv_dict: dict[str, Any] = {}
            for _ki in range(0, len(_kv_strings) - 1, 2):
                _kk = _kv_strings[_ki].strip()
                if _kk and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", _kk):
                    _kv_dict[_kk] = _kv_strings[_ki + 1]
            if _kv_dict.get("letter"):
                parsed_obj = _kv_dict
    if parsed_obj is not None:
        canonical_answer = _flatten_reasoning_text(parsed_obj.get("canonical_answer", ""))[:120]
        aliases = _normalize_aliases(parsed_obj.get("aliases"), canonical=canonical_answer)
        reasoning = _flatten_reasoning_text(parsed_obj.get("reasoning", ""))
        raw_tier = parsed_obj.get("confidence_tier")
        if raw_tier in (None, ""):
            raw_tier = parsed_obj.get("tier") or parsed_obj.get("confidence")
        tier_name, self_conf = _tier_to_score(raw_tier, default="HIGH_LOGIC")
        q_raw = _normalize_question_type(parsed_obj.get("question_type"))
        question_type = q_raw or "FACTUAL"
        option_dependent = _parse_bool_flag(parsed_obj.get("option_dependent", False))
        en_idioms = _normalize_idiom_variants(parsed_obj.get("en_idioms"))
        visual_cue = _flatten_reasoning_text(parsed_obj.get("visual_cue", ""))[:240]
    elif raw:
        m_ans = re.search(r'"canonical_answer"\s*:\s*"((?:[^"\\]|\\.)*)', raw)
        if m_ans:
            canonical_answer = _flatten_reasoning_text(m_ans.group(1))[:120]
        m_r = re.search(r'"reasoning"\s*:\s*"((?:[^"\\]|\\.)*)', raw)
        if m_r:
            reasoning = _flatten_reasoning_text(m_r.group(1))
        m_t = re.search(r'"confidence_tier"\s*:\s*"([A-Z_]+)"', raw)
        if m_t:
            tier_name, self_conf = _tier_to_score(m_t.group(1), default="MODERATE_UNCERTAIN")
        m_qt = re.search(r'"question_type"\s*:\s*"([A-Z_]+)"', raw)
        if m_qt:
            question_type = _normalize_question_type(m_qt.group(1)) or "FACTUAL"
        m_od = re.search(r'"option_dependent"\s*:\s*(true|false|"true"|"false")', raw, flags=re.I)
        if m_od:
            option_dependent = _parse_bool_flag(m_od.group(1).strip('"'))
        m_vc = re.search(r'"visual_cue"\s*:\s*"((?:[^"\\]|\\.)*)', raw)
        if m_vc:
            visual_cue = _flatten_reasoning_text(m_vc.group(1))[:240]

    return {
        "canonical_answer": canonical_answer,
        "aliases": aliases,
        "reasoning": reasoning,
        "confidence_tier": tier_name,
        "self_confidence": self_conf,
        "question_type": question_type,
        "option_dependent": option_dependent,
        "en_idioms": en_idioms,
        "visual_cue": visual_cue,
        "parsed_json": parsed_obj is not None,
    }


def _normalize_seed_list(raw_val: Any, *, limit: int = 6, max_len: int = 40) -> list[str]:
    if isinstance(raw_val, (list, tuple)):
        candidates = [_flatten_reasoning_text(x)[:max_len] for x in raw_val[: limit + 2]]
    elif isinstance(raw_val, str) and raw_val.strip():
        candidates = [s.strip()[:max_len] for s in re.split(r"[,;\n]+", raw_val)]
    else:
        candidates = []
    out: list[str] = []
    seen: set[str] = set()
    for item in candidates:
        low = item.lower().strip()
        if item and low not in seen:
            seen.add(low)
            out.append(item)
        if len(out) >= limit:
            break
    return out


def parse_wordplay_seeds_response(raw_text: str) -> dict[str, Any]:
    """Parse compact Phase-1 wordplay cue JSON across unified canonical and legacy keys."""
    raw = _strip_markdown_fences(raw_text)
    parsed_obj = _extract_balanced_json_object(raw)
    trait_id_synonyms: list[str] = []
    slang_roots: list[str] = []
    syllable_puns: list[str] = []
    literal_traits: list[str] = []
    en_idioms: list[str] = []
    related_words: list[str] = []
    polysemy: list[str] = []
    if parsed_obj is not None:
        related_words = _normalize_seed_list(parsed_obj.get("related_words"), limit=16, max_len=36)
        polysemy = _normalize_seed_list(parsed_obj.get("polysemy"), limit=4, max_len=44)
        trait_id_synonyms = _normalize_seed_list(
            parsed_obj.get("trait_id_synonyms"),
            limit=6,
            max_len=36,
        )
        slang_roots = _normalize_seed_list(
            parsed_obj.get("slang_roots") or parsed_obj.get("slang_synonyms"),
            limit=6,
            max_len=36,
        )
        syllable_puns = _normalize_seed_list(
            parsed_obj.get("syllable_puns") or parsed_obj.get("syllable_splits"),
            limit=5,
            max_len=44,
        )
        literal_traits = _normalize_seed_list(parsed_obj.get("literal_traits"), limit=4, max_len=44)
        en_idioms = _normalize_seed_list(parsed_obj.get("en_idioms"), limit=4, max_len=48)
    elif raw:
        for key_names, target_limit, max_c, dest in (
            (("related_words",), 16, 36, related_words),
            (("polysemy",), 4, 44, polysemy),
            (("slang_roots", "slang_synonyms"), 6, 36, slang_roots),
            (("syllable_puns", "syllable_splits"), 5, 44, syllable_puns),
            (("literal_traits",), 4, 44, literal_traits),
            (("en_idioms",), 4, 48, en_idioms),
        ):
            for key_name in key_names:
                m_arr = re.search(rf'"{key_name}"\s*:\s*\[([^\]]*)', raw)
                if m_arr:
                    items = re.findall(r'"((?:[^"\\]|\\.)*)"', m_arr.group(1))
                    dest.extend(_normalize_seed_list(items, limit=target_limit, max_len=max_c))
                    if dest:
                        break
    if related_words and not slang_roots:
        slang_roots = related_words[:6]
    if related_words and not trait_id_synonyms:
        trait_id_synonyms = related_words[:6]
    return {
        "related_words": related_words,
        "polysemy": polysemy,
        "trait_id_synonyms": trait_id_synonyms,
        "slang_roots": slang_roots,
        "syllable_puns": syllable_puns,
        "literal_traits": literal_traits,
        "en_idioms": en_idioms,
        "slang_synonyms": slang_roots,
        "syllable_splits": syllable_puns,
        "parsed_json": parsed_obj is not None,
    }


def _extract_numeric_field(data: dict[str, Any], *keys: str) -> float | None:
    containers = [data]
    for sub in ("user_info", "data", "key_info", "info", "account"):
        nested = data.get(sub)
        if isinstance(nested, dict):
            containers.append(nested)
    for box in containers:
        for k in keys:
            val = box.get(k)
            if val is not None and val != "":
                try:
                    return float(val)
                except (TypeError, ValueError):
                    pass
    return None


def parse_user_info_balance(
    data: dict[str, Any],
    session_start_spend: float | None = None,
) -> dict[str, Any]:
    """Compute balance = max_budget - spend and session_spend from /v2/user/info."""
    max_budget = _extract_numeric_field(data, "max_budget", "budget", "total_budget")
    spend = _extract_numeric_field(data, "spend", "total_spend", "used_budget")
    explicit_balance = _extract_numeric_field(data, "balance", "remaining_balance", "remaining")
    rpm_limit = _extract_numeric_field(data, "rpm_limit", "max_rpm")
    tpm_limit = _extract_numeric_field(data, "tpm_limit", "max_tpm")

    if max_budget is not None and spend is not None:
        balance: float | None = round(max_budget - spend, 6)
    elif explicit_balance is not None:
        balance = round(explicit_balance, 6)
    else:
        balance = None

    if spend is not None and session_start_spend is not None:
        session_spend: float | None = round(max(0.0, spend - session_start_spend), 6)
    else:
        session_spend = 0.0 if spend is not None else None

    return {
        "ok": True,
        "max_budget": max_budget,
        "spend": spend,
        "balance": balance,
        "session_spend": session_spend,
        "rpm_limit": int(rpm_limit) if rpm_limit is not None else None,
        "tpm_limit": int(tpm_limit) if tpm_limit is not None else None,
        "raw": data,
    }


def build_sumopod_http_transport(
    *,
    limits: httpx.Limits,
    force_ipv4: bool | None = None,
) -> httpx.HTTPTransport:
    """Build HTTP/1.1 transport preferring IPv4 outbound sockets on WSL2/Linux to avoid IPv6 stalls."""
    use_ipv4 = FORCE_IPV4 if force_ipv4 is None else resolve_force_ipv4(force_ipv4)
    if use_ipv4:
        try:
            return httpx.HTTPTransport(http2=False, limits=limits, local_address="0.0.0.0")
        except TypeError:
            pass
    return httpx.HTTPTransport(http2=False, limits=limits)


class SoftDeadlineExceeded(TimeoutError):
    """Raised on cooperative SLA cutoff before content; never triggers socket pool destruction."""


class SumoPodClient:
    """Thread-safe SumoPod AI client using official OpenAI SDK + shared httpx keep-alive pool."""

    def __init__(
        self,
        api_key: str,
        base_url: str = SUMOPOD_BASE_URL,
        user_info_url: str = SUMOPOD_USER_INFO_URL,
        http_client: httpx.Client | None = None,
        openai_client: OpenAI | None = None,
        force_ipv4: bool | None = None,
        enable_keepalive_heartbeat: bool = True,
        keepalive_interval_sec: float = 25.0,
        keepalive_idle_sec: float = 22.0,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.user_info_url = user_info_url
        self.force_ipv4: bool = resolve_force_ipv4(force_ipv4) if force_ipv4 is not None else resolve_force_ipv4()
        self._owns_http = http_client is None
        self._custom_openai = openai_client is not None
        self.enable_keepalive_heartbeat = bool(enable_keepalive_heartbeat)
        self.keepalive_interval_sec = max(1.0, float(keepalive_interval_sec))
        self.keepalive_idle_sec = max(1.0, float(keepalive_idle_sec))
        self._last_http_activity_ts = time.time()
        self._last_g35_call_at = 0.0
        self._last_model_call_at: dict[str, float] = {}
        self._last_abort_ts: float = 0.0
        self._event_hook: Any = None
        self._keepalive_stop = threading.Event()
        self._keepalive_thread: threading.Thread | None = None
        self._http_lock = threading.RLock()
        self._pool_recycles = 0
        self._retired_httpx: list[httpx.Client] = []
        self._vendor_pools: dict[str, tuple[httpx.Client, OpenAI]] = {}
        self._zero_byte_failure_models: deque[tuple[str, float]] = deque(maxlen=8)
        if http_client is not None:
            self._http = http_client
            self._client = openai_client or OpenAI(
                api_key=self.api_key,
                base_url=self.base_url,
                http_client=self._http,
                max_retries=0,
            )
        else:
            pooled_http, pooled_openai = self._create_pooled_clients()
            self._http = pooled_http
            self._client = openai_client or pooled_openai
            self._vendor_pools["openai"] = (self._http, self._client)
        self._balance_lock = threading.Lock()
        self._session_start_spend: float | None = None
        self._last_balance: dict[str, Any] | None = None

    @staticmethod
    def _vendor_bucket(model_id: str) -> str:
        low = str(model_id or "").strip().lower()
        if "gemini" in low or "google" in low:
            return "google"
        if "claude" in low or "anthropic" in low:
            return "anthropic"
        if "qwen" in low or "alibaba" in low:
            return "alibaba"
        if "deepseek" in low:
            return "deepseek"
        return "openai"

    def _create_pooled_clients(self) -> tuple[httpx.Client, OpenAI]:
        limits = httpx.Limits(
            max_connections=16,
            max_keepalive_connections=8,
            keepalive_expiry=KEEPALIVE_EXPIRY_SEC,
        )
        transport = build_sumopod_http_transport(limits=limits, force_ipv4=self.force_ipv4)
        pooled_http = httpx.Client(
            transport=transport,
            timeout=httpx.Timeout(
                connect=CONNECT_TIMEOUT_SEC,
                read=max(6.0, float(HARD_DEADLINE_SEC)),
                write=2.0,
                pool=1.5,
            ),
        )
        pooled_openai = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            http_client=pooled_http,
            max_retries=0,
        )
        return pooled_http, pooled_openai

    def _get_pooled_client_for_model(self, model_id: str) -> OpenAI:
        if (not self._owns_http) or self._custom_openai:
            with self._http_lock:
                return self._client
        bucket = self._vendor_bucket(model_id)
        with self._http_lock:
            entry = self._vendor_pools.get(bucket)
            if entry is not None:
                return entry[1]
            new_http, new_openai = self._create_pooled_clients()
            self._vendor_pools[bucket] = (new_http, new_openai)
            return new_openai

    def recycle_pooled_client(
        self,
        expected_client: Any = None,
        reason: str = "",
        model_id: str = "",
        all_vendors: bool = False,
    ) -> bool:
        """Recreate pooled HTTP/1.1 client strictly for the failing vendor (or all on multi-vendor breakdown)."""
        bucket = self._vendor_bucket(model_id) if model_id else "openai"
        with self._http_lock:
            if (not self._owns_http) or self._custom_openai:
                return False
            if all_vendors:
                targets = list(self._vendor_pools.keys()) or ["openai"]
            else:
                cur_pair = self._vendor_pools.get(bucket)
                cur_cli = cur_pair[1] if cur_pair is not None else self._client
                if expected_client is not None and cur_cli is not expected_client and self._client is not expected_client:
                    return False
                targets = [bucket]
            self._pool_recycles += 1
            recycle_num = self._pool_recycles
            for tgt in targets:
                old_pair = self._vendor_pools.get(tgt)
                old_http = old_pair[0] if old_pair is not None else (self._http if tgt == "openai" else None)
                new_http, new_openai = self._create_pooled_clients()
                self._vendor_pools[tgt] = (new_http, new_openai)
                if tgt == "openai":
                    self._http = new_http
                    self._client = new_openai
                if old_http is not None and old_http is not new_http:
                    self._retired_httpx.append(old_http)
            while len(self._retired_httpx) > 6:
                stale = self._retired_httpx.pop(0)
                try:
                    stale.close()
                except Exception:
                    pass
        scope_lbl = "all-vendors" if all_vendors else bucket
        print(
            f"[POOL-RECYCLE:{scope_lbl}] Recreated HTTP/1.1 pool (count={recycle_num}): {reason or 'transport error'}",
            flush=True,
        )
        return True

    def mark_sibling_aborted(self) -> None:
        """Record a mid-stream sibling abort so imminent follow-up calls avoid half-closed sockets."""
        with self._http_lock:
            self._last_abort_ts = time.time()

    def _touch_activity(self) -> None:
        self._last_http_activity_ts = time.time()

    def start_keepalive_heartbeat(self) -> bool:
        """Start daemon keep-alive pool refresher (pings once per interval when idle >= idle_sec)."""
        if (not self.enable_keepalive_heartbeat) or (not self._owns_http) or self._custom_openai:
            return False
        with self._http_lock:
            if self._keepalive_thread is not None and self._keepalive_thread.is_alive():
                return True
            if self._keepalive_stop.is_set():
                self._keepalive_stop.clear()

            def _loop() -> None:
                while not self._keepalive_stop.wait(self.keepalive_interval_sec):
                    idle_dt = time.time() - self._last_http_activity_ts
                    if idle_dt < self.keepalive_idle_sec:
                        continue
                    try:
                        self._touch_activity()
                        self._http.get(
                            self.user_info_url,
                            headers={"Authorization": f"Bearer {self.api_key}"},
                            timeout=httpx.Timeout(connect=CONNECT_TIMEOUT_SEC, read=4.0, write=2.0, pool=1.5),
                        )
                    except Exception:
                        pass

            th = threading.Thread(target=_loop, name="sumopod-keepalive", daemon=True)
            self._keepalive_thread = th
            th.start()
            return True

    def close(self) -> None:
        self._keepalive_stop.set()
        th = getattr(self, "_keepalive_thread", None)
        if th is not None and th.is_alive():
            try:
                th.join(timeout=0.15)
            except Exception:
                pass
        if self._owns_http:
            with self._http_lock:
                pool_clients = [pair[0] for pair in self._vendor_pools.values()]
                self._vendor_pools.clear()
                to_close = list({id(hc): hc for hc in ([self._http] + pool_clients + list(self._retired_httpx))}.values())
                self._retired_httpx.clear()
            for hc in to_close:
                try:
                    hc.close()
                except Exception:
                    pass

    def _build_fresh_openai(self, read_timeout: float) -> tuple[OpenAI, httpx.Client | None]:
        if self._custom_openai:
            return self._client, None
        limits = httpx.Limits(max_connections=2, max_keepalive_connections=0)
        transport = build_sumopod_http_transport(limits=limits, force_ipv4=self.force_ipv4)
        fresh_http = httpx.Client(
            transport=transport,
            headers={"Connection": "close"},
            timeout=httpx.Timeout(
                connect=CONNECT_TIMEOUT_SEC,
                read=max(0.5, read_timeout),
                write=2.0,
                pool=1.5,
            ),
        )
        fresh_openai = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            http_client=fresh_http,
            max_retries=0,
        )
        return fresh_openai, fresh_http

    @staticmethod
    def _encode_anthropic_jpeg_b64(img_bytes: bytes | None, b64_img: str | None) -> str:
        """Convert arbitrary image bytes/b64 into RGB JPEG quality=85 base64 for Anthropic vision."""
        raw = img_bytes
        if not raw and b64_img:
            try:
                raw = base64.b64decode(b64_img)
            except Exception:
                return b64_img or ""
        if not raw:
            return b64_img or ""
        try:
            from PIL import Image
            with Image.open(io.BytesIO(raw)) as im:
                rgb = im.convert("RGB")
                buf = io.BytesIO()
                rgb.save(buf, format="JPEG", quality=85, optimize=True)
                return base64.b64encode(buf.getvalue()).decode("ascii")
        except Exception:
            return b64_img or base64.b64encode(raw).decode("ascii")

    def _build_request_kwargs(
        self,
        model_id: str,
        caps: ModelCapabilities,
        img_bytes: bytes | None,
        b64_img: str | None,
        mime_type: str,
        profile: dict[str, Any],
        search_mode: str,
        read_timeout: float,
        remaining: float,
        allow_tools: bool = True,
        messages_override: list[dict[str, Any]] | None = None,
        ocr_fallback_override: bool | None = None,
        presearch_evidence: str | None = None,
        stream: bool = True,
        text_prompt: str | None = None,
        riddle_mode: str | bool = "",
        wordplay_seeds: dict[str, Any] | str | None = None,
        archetype_tag: str = "",
    ) -> tuple[dict[str, Any], dict[str, bool], bool]:
        if not str(model_id or "").strip():
            raise ValueError("Empty model_id rejected before SumoPod API call")
        clean_text_prompt = (text_prompt or "").strip()
        use_text_first = bool(clean_text_prompt) and (messages_override is None)
        use_vision = (not use_text_first) and bool(b64_img) and caps.vision
        ocr_fallback = ocr_fallback_override if ocr_fallback_override is not None else False
        if profile.get("_arithmetic_vision") and not str(archetype_tag or "").lower().startswith("math_word:"):
            archetype_tag = "math_word:arithmetic_vision"
        spec = get_model_spec(model_id)
        r_kind = _normalize_riddle_mode(riddle_mode)

        want_json_schema = bool(profile.get("use_json_schema", False)) and caps.json_schema
        # Keep JSON prompt instructions enabled even if response_format degrades on HTTP 400.
        json_mode = True
        ev_text = (presearch_evidence or "").strip()
        effective_allow_tools = allow_tools and not bool(ev_text)

        if messages_override is not None:
            messages = messages_override
        else:
            if use_text_first:
                ocr_fallback = False
                user_content: Any = clean_text_prompt
            elif use_vision:
                is_anthropic_model = str(model_id or "").strip().lower().startswith("claude-")
                if is_anthropic_model:
                    jpeg_b64 = self._encode_anthropic_jpeg_b64(img_bytes, b64_img)
                    img_url_obj: dict[str, Any] = {"url": f"data:image/jpeg;base64,{jpeg_b64}"}
                else:
                    img_url_obj = {
                        "url": f"data:{mime_type};base64,{b64_img}",
                        "detail": profile.get("image_detail", "high"),
                    }
                user_content = [
                    {
                        "type": "image_url",
                        "image_url": img_url_obj,
                    },
                    {
                        "type": "text",
                        "text": build_vision_user_prompt(
                            ev_text,
                            riddle_mode=riddle_mode,
                            wordplay_seeds=wordplay_seeds,
                            archetype_tag=archetype_tag,
                            search_mode=("off" if ev_text else search_mode),
                        ),
                    },
                ]
            elif img_bytes is not None:
                ocr_fallback = True
                ocr_text = extract_high_contrast_text(img_bytes)
                user_content = build_ocr_fallback_user_prompt(
                    ocr_text,
                    evidence_text=ev_text,
                    riddle_mode=riddle_mode,
                    wordplay_seeds=wordplay_seeds,
                    archetype_tag=archetype_tag,
                    search_mode=("off" if ev_text else search_mode),
                )
            else:
                user_content = build_vision_user_prompt(
                    ev_text,
                    riddle_mode=riddle_mode,
                    wordplay_seeds=wordplay_seeds,
                    archetype_tag=archetype_tag,
                    search_mode=("off" if ev_text else search_mode),
                )

            if r_kind in ("joke", "pun"):
                sys_prompt = build_riddle_lateral_system_prompt(
                    json_mode=json_mode,
                    ocr_text_mode=ocr_fallback,
                )
            else:
                sys_prompt = build_system_prompt(
                    search_mode="off" if ev_text else search_mode,
                    json_mode=json_mode,
                    ocr_text_mode=ocr_fallback,
                    math_reason_first=str(archetype_tag or "").lower().startswith("math_word:"),
                )
            messages = [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_content},
            ]

        req_max_tokens = int(profile.get("max_tokens", caps.default_max_tokens))
        bypass_floor = bool(profile.get("bypass_thinking_floor", False))
        min_floor = (
            0
            if bypass_floor
            else max(
                caps.min_max_tokens,
                DEFAULT_THINKING_MIN_MAX_TOKENS if is_default_thinking_model(model_id) else 0,
            )
        )
        if min_floor > 0 and req_max_tokens < min_floor:
            req_max_tokens = min_floor

        kwargs: dict[str, Any] = {
            "model": model_id,
            "messages": messages,
            "max_tokens": req_max_tokens,
            "timeout": max(0.8, float(read_timeout)),
        }

        used_features: dict[str, bool] = {
            "vision": use_vision and messages_override is None,
            "json_schema": False,
            "json_object": False,
            "thinking": False,
            "thinking_budget": False,
            "temperature": False,
            "top_p": False,
            "seed": False,
            "reasoning_effort": False,
            "search": False,
            "tool_choice_forced": False,
            "stream_options": False,
        }

        if caps.temperature:
            temp_val = profile.get("temperature", 0.0)
            if temp_val is not None:
                kwargs["temperature"] = float(temp_val)
                used_features["temperature"] = True

        if caps.top_p:
            top_p_val = profile.get("top_p", 1.0)
            if top_p_val is not None:
                kwargs["top_p"] = float(top_p_val)
                used_features["top_p"] = True

        if caps.seed:
            seed_val = profile.get("seed", 42)
            if seed_val is not None:
                kwargs["seed"] = int(seed_val)
                used_features["seed"] = True

        if want_json_schema:
            kwargs["response_format"] = RESPONSE_FORMAT_JSON_SCHEMA
            used_features["json_schema"] = True
        elif caps.json_object:
            kwargs["response_format"] = RESPONSE_FORMAT_JSON_OBJECT
            used_features["json_object"] = True

        extra_body: dict[str, Any] = {}
        thinking_capable = model_supports_thinking(model_id)
        thinking_enabled = bool(profile.get("thinking_enabled", True)) and thinking_capable
        if thinking_capable and spec.get("supports_thinking_extra_body") and caps.thinking:
            extra_body["thinking"] = {"type": "enabled" if thinking_enabled else "disabled"}
            used_features["thinking"] = True

        effort = profile.get("reasoning_effort") if thinking_capable else None
        tb_raw = profile.get("thinking_budget") if thinking_capable else None
        provider = str(spec.get("provider") or "").strip().lower()
        active_thinking_budget = 0

        force_g38_low_effort = (
            "gemini-3.8-flash" in str(model_id or "").lower()
            and str(profile.get("reasoning_effort") or "").strip().lower() == "low"
        )
        if force_g38_low_effort:
            effort = "low"
            tb_raw = None
            extra_body.pop("thinking", None)
            extra_body.pop("thinking_budget", None)
            used_features["thinking"] = False
            used_features["thinking_budget"] = False

        if provider == "alibaba":
            # DashScope rejects reasoning_effort when enable_thinking/thinking_budget is present.
            if tb_raw is not None and caps.thinking_budget and thinking_enabled:
                tb_val = max(0, int(tb_raw))
                extra_body["enable_thinking"] = tb_val > 0
                if tb_val > 0:
                    extra_body["thinking_budget"] = tb_val
                    active_thinking_budget = tb_val
                    used_features["thinking_budget"] = True
                effort = None
            elif (not thinking_enabled) and caps.thinking_budget:
                extra_body["enable_thinking"] = False
                effort = None
            elif effort is not None and str(effort).strip() != "" and caps.thinking_budget:
                eff_low = str(effort).strip().lower()
                if eff_low == "none":
                    extra_body["enable_thinking"] = False
                else:
                    tb_val = {"minimal": 128, "low": 160, "medium": 512, "high": 1024}.get(eff_low, 160)
                    extra_body["enable_thinking"] = True
                    extra_body["thinking_budget"] = tb_val
                    active_thinking_budget = tb_val
                    used_features["thinking_budget"] = True
                effort = None
        elif tb_raw is not None and caps.thinking_budget:
            tb_val = min(128, max(0, int(tb_raw))) if use_vision else max(0, int(tb_raw))
            if "haiku" in str(model_id or "").lower() and tb_val > 0:
                arch_low = str(archetype_tag or "").strip().lower()
                haiku_cap = 96 if "math" in arch_low else 128
                tb_val = min(tb_val, haiku_cap)
            if tb_val == 0 or (not thinking_enabled):
                effort = None
                if provider == "google" and spec.get("supports_reasoning_effort") and caps.reasoning_effort and profile.get("reasoning_effort") is None:
                    effort = "none"
            elif provider == "google":
                active_thinking_budget = tb_val
                extra_body["thinking_budget"] = tb_val
                used_features["thinking_budget"] = True
                effort = None
            elif tb_val > 0 and thinking_enabled:
                active_thinking_budget = tb_val
                extra_body["thinking_budget"] = tb_val
                used_features["thinking_budget"] = True
                effort = None

        if spec.get("supports_reasoning_effort") and caps.reasoning_effort:
            if effort is not None and str(effort).strip() != "" and ("thinking_budget" not in extra_body):
                kwargs["reasoning_effort"] = str(effort).strip()
                used_features["reasoning_effort"] = True

        if "gemini-3.8-flash" in str(model_id or "").lower() and str(effort or "").strip().lower() == "low":
            extra_body.pop("thinking", None)
            extra_body.pop("thinking_budget", None)
            active_thinking_budget = 0
            used_features["thinking"] = False
            used_features["thinking_budget"] = False

        # Strict mutual-exclusion guard: NEVER send reasoning_effort and thinking_budget simultaneously
        if "thinking_budget" in extra_body:
            kwargs.pop("reasoning_effort", None)
            used_features["reasoning_effort"] = False
        elif "reasoning_effort" in kwargs:
            extra_body.pop("thinking_budget", None)
            used_features["thinking_budget"] = False

        # Starvation invariant: SumoPod/LiteLLM counts thinking_tokens + output_tokens inside max_tokens
        is_g38_low_effort = (
            "gemini-3.8-flash" in str(model_id or "").lower()
            and str(kwargs.get("reasoning_effort") or "").strip().lower() == "low"
        )
        if is_g38_low_effort:
            g38_cap = 420 if r_kind in ("joke", "pun", "state") else 280
            kwargs["max_tokens"] = min(int(kwargs["max_tokens"]), g38_cap)
        elif (active_thinking_budget > 0) or (use_vision and provider == "google"):
            floor_min = 512 if ((use_vision and provider == "google") or r_kind in ("joke", "pun") or active_thinking_budget >= 160) else 0
            kwargs["max_tokens"] = max(int(kwargs["max_tokens"]), active_thinking_budget + 320, floor_min)
        if "haiku" in str(model_id or "").lower():
            arch_low = str(archetype_tag or "").strip().lower()
            is_complex_haiku = r_kind in ("joke", "pun", "state") or ("math" in arch_low) or ("riddle" in arch_low)
            kwargs["max_tokens"] = max(int(kwargs["max_tokens"]), 768 if is_complex_haiku else 640)

        if extra_body:
            kwargs["extra_body"] = extra_body
        # Never attach native LLM `tools`, `tool_choice`, or `web_search_options` (handled locally via [WEB_CONTEXT] prompt injection)
        del effective_allow_tools

        if stream:
            kwargs["stream"] = True
            if caps.stream_options:
                kwargs["stream_options"] = {"include_usage": True}
                used_features["stream_options"] = True

        return kwargs, used_features, ocr_fallback

    @staticmethod
    def _collect_stream_parts(
        response: Any,
        deadline: float,
        progress: CallProgress | None = None,
        cancel_event: threading.Event | None = None,
    ) -> dict[str, Any]:
        """Collect content, reasoning_content, tool_calls, and usage from stream or single response."""
        is_stream = hasattr(response, "__iter__") and not isinstance(response, (dict, str, bytes))
        if not is_stream:
            parts = extract_completion_parts(response)
            if progress is not None:
                if parts["reasoning_content"]:
                    progress.append_reasoning(parts["reasoning_content"])
                if parts["content"]:
                    progress.append_content(parts["content"])
                if parts["finish_reason"]:
                    progress.set_finish_reason(parts["finish_reason"])
            return parts

        content_pieces: list[str] = []
        reason_pieces: list[str] = []
        tool_acc: dict[int, dict[str, Any]] = {}
        finish_reason = ""
        search_sources: list[dict[str, Any]] = []
        search_used = False
        in_tok = 0
        out_tok = 0
        thoughts_tok = 0

        if progress is not None:
            progress.set_stream(response)

        try:
            deadline_hit = False
            if cancel_event is not None and cancel_event.is_set():
                iter_resp = iter(())
            elif time.time() >= deadline:
                deadline_hit = True
                iter_resp = iter(())
            else:
                iter_resp = response
            for chunk in iter_resp:
                if cancel_event is not None and cancel_event.is_set():
                    break
                if time.time() >= deadline:
                    deadline_hit = True
                    break
                usage = _get_field(chunk, "usage")
                if usage:
                    in_tok = int(_get_field(usage, "prompt_tokens", in_tok) or in_tok)
                    out_tok = int(_get_field(usage, "completion_tokens", out_tok) or out_tok)
                    details = _get_field(usage, "completion_tokens_details")
                    thoughts_tok = int(_get_field(details, "reasoning_tokens", thoughts_tok) or thoughts_tok)

                choices = _get_field(chunk, "choices") or []
                choice0 = choices[0] if choices else None
                if choice0 is not None:
                    fr = str(_get_field(choice0, "finish_reason", "") or "").strip().lower()
                    if fr:
                        finish_reason = fr
                        if progress is not None:
                            progress.set_finish_reason(fr)

                    delta = _get_field(choice0, "delta") or _get_field(choice0, "message")
                    if delta is not None:
                        raw_c = _get_field(delta, "content", "")
                        if isinstance(raw_c, list):
                            txt_c = "".join(
                                item if isinstance(item, str) else str(item.get("text", ""))
                                for item in raw_c
                                if isinstance(item, (str, dict))
                            )
                        else:
                            txt_c = str(raw_c or "")
                        if txt_c:
                            content_pieces.append(txt_c)
                            if progress is not None:
                                progress.append_content(txt_c)

                        raw_r = _get_field(delta, "reasoning_content", "") or _get_field(delta, "reasoning", "")
                        txt_r = str(raw_r or "")
                        if txt_r:
                            reason_pieces.append(txt_r)
                            if progress is not None:
                                progress.append_reasoning(txt_r)

                        raw_tcs = _get_field(delta, "tool_calls") or []
                        if isinstance(raw_tcs, list):
                            for tc in raw_tcs:
                                idx = int(_get_field(tc, "index", 0) or 0)
                                slot = tool_acc.setdefault(
                                    idx,
                                    {
                                        "id": f"call_{idx}",
                                        "type": "function",
                                        "function": {"name": "", "arguments": ""},
                                    },
                                )
                                tc_id = _get_field(tc, "id")
                                if tc_id:
                                    slot["id"] = str(tc_id)
                                tc_type = _get_field(tc, "type")
                                if tc_type:
                                    slot["type"] = str(tc_type)
                                fn = _get_field(tc, "function")
                                if fn is not None:
                                    fn_name = _get_field(fn, "name")
                                    if fn_name:
                                        slot["function"]["name"] += str(fn_name)
                                    fn_args = _get_field(fn, "arguments")
                                    if fn_args:
                                        slot["function"]["arguments"] += (
                                            fn_args if isinstance(fn_args, str) else json.dumps(fn_args)
                                        )

                for container in (_get_field(choice0, "delta") if choice0 else None, choice0, chunk):
                    if container is None:
                        continue
                    for key in ("annotations", "citations", "search_results", "web_search"):
                        val = _get_field(container, key)
                        if not val:
                            continue
                        if isinstance(val, list) and val:
                            search_used = True
                            for item in val:
                                dumped = item if isinstance(item, dict) else _as_dict(item)
                                if dumped:
                                    search_sources.append(dumped)
                        elif isinstance(val, dict) and val:
                            search_used = True
                            search_sources.append(val)

                if cancel_event is not None and cancel_event.is_set():
                    break
                if time.time() >= deadline:
                    deadline_hit = True
                    break
        finally:
            if progress is not None:
                progress.clear_stream()
            close_fn = getattr(response, "close", None)
            if callable(close_fn):
                try:
                    close_fn()
                except Exception:
                    pass
            raw_resp = getattr(response, "response", None)
            raw_close = getattr(raw_resp, "close", None) if raw_resp is not None else None
            if callable(raw_close):
                try:
                    raw_close()
                except Exception:
                    pass

        content_str = "".join(content_pieces).strip()
        reasoning_str = "".join(reason_pieces).strip()
        if deadline_hit and (not content_str) and not (cancel_event is not None and cancel_event.is_set()):
            rb_n = len(reasoning_str)
            print(f"[SEAT-CUTOFF] Soft deadline reached before content (rbytes={rb_n})", flush=True)
            raise SoftDeadlineExceeded(f"Soft deadline reached before content (rbytes={rb_n})")
        if thoughts_tok == 0 and reasoning_str:
            thoughts_tok = max(1, len(reasoning_str) // 4)
        tool_calls = [
            tool_acc[k]
            for k in sorted(tool_acc.keys())
            if tool_acc[k]["function"]["name"]
        ]

        return {
            "content": content_str,
            "reasoning_content": reasoning_str,
            "tool_calls": tool_calls,
            "finish_reason": finish_reason,
            "search_used": search_used,
            "search_sources": search_sources,
            "in_tok": in_tok,
            "out_tok": out_tok,
            "thoughts": thoughts_tok,
        }

    def _invoke_and_collect(
        self,
        kwargs: dict[str, Any],
        model_id: str,
        fresh_connection: bool,
        read_timeout: float,
        deadline: float,
        progress: CallProgress | None = None,
        cancel_event: threading.Event | None = None,
    ) -> dict[str, Any]:
        if cancel_event is not None and cancel_event.is_set():
            raise TimeoutError(f"Cancelled before calling {model_id}")
        fresh_http: httpx.Client | None = None
        call_kwargs = dict(kwargs)
        if fresh_connection:
            client_to_use, fresh_http = self._build_fresh_openai(read_timeout)
        else:
            client_to_use = self._get_pooled_client_for_model(model_id)
            call_kwargs["timeout"] = max(6.0, float(call_kwargs.get("timeout", read_timeout)))
        bytes_before = progress.snapshot()["bytes_received"] if progress is not None else 0
        record_call_start(model_id)
        try:
            resp = client_to_use.chat.completions.create(**call_kwargs)
            return self._collect_stream_parts(
                resp,
                deadline=deadline,
                progress=progress,
                cancel_event=cancel_event,
            )
        except SoftDeadlineExceeded:
            raise
        except Exception as exc:
            if cancel_event is not None and cancel_event.is_set():
                if not fresh_connection:
                    self.mark_sibling_aborted()
                raise TimeoutError(f"Cancelled in-flight request for {model_id}") from exc
            bytes_delta = (
                progress.snapshot()["bytes_received"] - bytes_before
                if progress is not None
                else 0
            )
            net_errs = (
                httpx.ConnectError,
                httpx.RemoteProtocolError,
                httpx.ReadError,
                getattr(httpx, "SSLError", OSError),
                openai.APIConnectionError,
            )
            timeout_errs = (httpx.ReadTimeout, httpx.ConnectTimeout, openai.APITimeoutError)
            is_net_err = isinstance(exc, net_errs)
            is_timeout_err = isinstance(exc, timeout_errs)
            if is_net_err:
                print(f"[NET-ERROR] {model_id} {type(exc).__name__} bytes={bytes_delta}: {str(exc)[:100]}", flush=True)
            elif is_timeout_err:
                print(f"[UPSTREAM-STALL] {model_id} {type(exc).__name__} bytes={bytes_delta}", flush=True)
            if (not fresh_connection) and bytes_delta == 0:
                if is_net_err:
                    self.recycle_pooled_client(
                        expected_client=client_to_use,
                        model_id=model_id,
                        reason=f"{model_id} {type(exc).__name__} bytes=0",
                        all_vendors=False,
                    )
                elif is_timeout_err:
                    now_f = time.time()
                    multi_vendor_dead = False
                    with self._http_lock:
                        self._zero_byte_failure_models.append((model_id, now_f))
                        recent = [(m, t) for m, t in self._zero_byte_failure_models if (now_f - t) <= 30.0]
                        if len(recent) >= 3 and len({m for m, _ in recent}) >= 2:
                            multi_vendor_dead = True
                            self._zero_byte_failure_models.clear()
                    if multi_vendor_dead:
                        self.recycle_pooled_client(
                            expected_client=client_to_use,
                            model_id=model_id,
                            reason=f"multi-vendor 0-byte timeouts (latest={model_id})",
                            all_vendors=True,
                        )
            raise
        finally:
            if fresh_http is not None:
                try:
                    fresh_http.close()
                except Exception:
                    pass

    def set_event_hook(self, hook: Any) -> None:
        """Register an optional (level, tag, message) callback for live SSE warning forwarding."""
        self._event_hook = hook

    def _emit_client_warn(self, tag: str, message: str) -> None:
        print(f"[{tag}] {message}", flush=True)
        hook = getattr(self, "_event_hook", None)
        if callable(hook):
            try:
                hook("log", {"line": f"[{tag}] {message}", "level": "warn", "tag": tag})
                if tag == "NIGHT-TURBO-FALLBACK":
                    hook("state", {"night_turbo_warning": message})
            except Exception:
                pass

    @staticmethod
    def _fallback_candidate_for(model_id: str, exc: Exception, tried: set[str]) -> str | None:
        status = extract_status_code(exc)
        low = str(exc).lower()
        is_night = model_id == NIGHT_TURBO_MODEL
        unavailable = (
            status in (404, 403)
            or (is_night and (status in (400, 403, 404, 429, 503) or "night" in low or "available" in low or "window" in low))
            or any(k in low for k in ("model_not_found", "does not exist", "unknown model", "unsupported model", "not available"))
        )
        if not unavailable:
            return None
        cand = MODEL_RUNTIME_FALLBACKS.get(model_id)
        if cand and cand not in tried:
            return cand
        return None

    def complete_quiz(
        self,
        model_id: str,
        img_bytes: bytes | None,
        profile: dict[str, Any],
        search_mode: str = "auto",
        hard_deadline: float | None = None,
        fresh_connection: bool = False,
        mime_type: str = "image/jpeg",
        b64_img: str | None = None,
        progress: CallProgress | None = None,
        presearch_evidence: str | None = None,
        presearch_meta: dict[str, Any] | None = None,
        cancel_event: threading.Event | None = None,
        text_prompt: str | None = None,
        fail_on_vision_400: bool = False,
        riddle_mode: str | bool = "",
        wordplay_seeds: dict[str, Any] | str | None = None,
        fresh_socket: bool | None = None,
        archetype_tag: str = "",
    ) -> dict[str, Any]:
        """Invoke SumoPod streaming chat completion with 400 isolation and max-1-round search."""
        if fresh_socket is not None:
            fresh_connection = bool(fresh_socket)
        else:
            last_map = getattr(self, "_last_model_call_at", {})
            last_ts = last_map.get(model_id, 0.0)
            abort_ts = float(getattr(self, "_last_abort_ts", 0.0) or 0.0)
            now_sock = time.time()
            if abort_ts > 0.0 and (now_sock - abort_ts) <= 12.0:
                fresh_connection = True
            elif model_id in ("gemini/gemini-3.5-flash", "gemini/gemini-3.8-flash") and (
                now_sock - getattr(self, "_last_g35_call_at", 0.0)
            ) > 12.0:
                fresh_connection = True
            elif last_ts > 0.0 and (now_sock - last_ts) > 12.0:
                fresh_connection = True
        if model_id in ("gemini/gemini-3.5-flash", "gemini/gemini-3.8-flash"):
            self._last_g35_call_at = time.time()
        if hasattr(self, "_last_model_call_at"):
            self._last_model_call_at[model_id] = time.time()
        if not str(model_id or "").strip():
            raise ValueError("Empty model_id rejected before SumoPod API call")
        clean_text_prompt = (text_prompt or "").strip()
        if (not clean_text_prompt) and b64_img is None and img_bytes is not None:
            b64_img = base64.b64encode(img_bytes).decode("ascii")

        deadline = hard_deadline or (time.time() + float(profile.get("hard_deadline_sec", HARD_DEADLINE_SEC)))
        stream_enabled = bool(profile.get("stream", True))
        max_400_retries = 10
        ev_text = (presearch_evidence or "").strip()
        tried_models: set[str] = {model_id}

        for _ in range(max_400_retries):
            if cancel_event is not None and cancel_event.is_set():
                raise TimeoutError(f"Cancelled {model_id}")
            spec = get_model_spec(model_id)
            caps = get_model_caps(model_id)
            if caps.disabled:
                fb_dis = MODEL_RUNTIME_FALLBACKS.get(model_id)
                if fb_dis and fb_dis not in tried_models and (deadline - time.time()) > 0.9:
                    self._emit_client_warn("MODEL-FALLBACK", f"{model_id} disabled -> fallback ke {fb_dis}")
                    model_id = fb_dis
                    tried_models.add(fb_dis)
                    continue
                raise RuntimeError(f"Model {model_id} disabled after repeated HTTP 400 rejections")

            if progress is not None:
                progress.set_turn("turn1", model_id=model_id, reset_content=True)
            remaining = deadline - time.time()
            if remaining <= 0.35:
                raise TimeoutError(f"Hard deadline reached before calling {model_id}")
            read_to = min(float(profile.get("read_timeout_sec", 7.0)), max(0.8, remaining - 0.05))

            kwargs, used_features, ocr_fallback = self._build_request_kwargs(
                model_id=model_id,
                caps=caps,
                img_bytes=img_bytes,
                b64_img=b64_img,
                mime_type=mime_type,
                profile=profile,
                search_mode=search_mode,
                read_timeout=read_to,
                remaining=remaining,
                allow_tools=True,
                presearch_evidence=ev_text or None,
                stream=stream_enabled,
                text_prompt=clean_text_prompt or None,
                riddle_mode=riddle_mode,
                wordplay_seeds=wordplay_seeds,
                archetype_tag=archetype_tag,
            )

            t0 = time.time()
            try:
                parts = self._invoke_and_collect(
                    kwargs=kwargs,
                    model_id=model_id,
                    fresh_connection=fresh_connection,
                    read_timeout=read_to,
                    deadline=deadline,
                    progress=progress,
                    cancel_event=cancel_event,
                )
            except Exception as exc:
                if cancel_event is not None and cancel_event.is_set():
                    raise TimeoutError(f"Cancelled {model_id}") from exc
                fb_next = self._fallback_candidate_for(model_id, exc, tried_models)
                if fb_next and (deadline - time.time()) > 0.9:
                    tag_fb = "NIGHT-TURBO-FALLBACK" if model_id == NIGHT_TURBO_MODEL else "MODEL-FALLBACK"
                    self._emit_client_warn(tag_fb, f"{model_id} unavailable ({extract_status_code(exc) or type(exc).__name__}) -> falling back to {fb_next}")
                    model_id = fb_next
                    tried_models.add(fb_next)
                    fresh_connection = True
                    continue
                status = extract_status_code(exc)
                if status == 400:
                    can_retry, degraded = degrade_model_caps_on_400(model_id, str(exc), used_features)
                    print(
                        f"[400-DEGRADE] {model_id} disabled '{degraded}' (can_retry={can_retry}): {str(exc)[:120]}",
                        flush=True,
                    )
                    if fail_on_vision_400 and degraded == "vision":
                        raise
                    if can_retry and (deadline - time.time()) > 0.9:
                        continue
                raise

            if cancel_event is not None and cancel_event.is_set():
                raise TimeoutError(f"Cancelled {model_id}")

            dt_turn1 = time.time() - t0
            total_in = parts["in_tok"]
            total_out = parts["out_tok"]
            total_thoughts = parts["thoughts"]
            reasoning_acc = parts["reasoning_content"]
            finish_reason = parts["finish_reason"]
            search_used = parts["search_used"] or bool(ev_text)
            search_sources = list(parts["search_sources"])
            search_query = str((presearch_meta or {}).get("query", "") or "") if ev_text else ""
            search_ms = int((presearch_meta or {}).get("elapsed_ms", 0) or 0) if ev_text else 0
            search_provider = str((presearch_meta or {}).get("provider", "") or "") if ev_text else ""
            search_diag = str((presearch_meta or {}).get("diag", "") or "") if ev_text else ""
            if ev_text and presearch_meta and presearch_meta.get("results"):
                search_sources = list(presearch_meta["results"])
            final_content = parts["content"]
            total_dt = dt_turn1
            turn2_messages_base: list[dict[str, Any]] | None = None

            # Bounded max-1-round client-side web_search tool-call loop
            tool_calls = parts.get("tool_calls") or []
            if tool_calls:
                rem_after_t1 = deadline - time.time()
                if rem_after_t1 < TOOL_LOOP_MIN_REMAINING_SEC:
                    if final_content:
                        candidate = parse_quiz_response(final_content)
                        if candidate.get("letter") in ("A", "B", "C", "D"):
                            record_success(model_id, total_dt * 1000.0)
                            used_rf_early = bool(used_features["json_schema"] or used_features["json_object"])
                            candidate_json_fb = (
                                bool(spec.get("supports_json_object", True)) and not used_rf_early
                            ) or (not bool(candidate.get("parsed_json", True)))
                            candidate.update(
                                {
                                    "model": model_id,
                                    "dt": total_dt,
                                    "thoughts": total_thoughts,
                                    "reasoning_content": reasoning_acc,
                                    "in_tok": total_in,
                                    "out_tok": total_out,
                                    "search_used": False,
                                    "search_sources": [],
                                    "search_query": "",
                                    "search_ms": 0,
                                    "ocr_fallback": ocr_fallback,
                                    "json_fallback": candidate_json_fb,
                                    "fresh_connection": fresh_connection,
                                    "used_vision": used_features["vision"],
                                    "truncated_recovery": False,
                                }
                            )
                            return candidate
                    raise TimeoutError(
                        f"Insufficient remaining budget ({rem_after_t1:.2f}s < {TOOL_LOOP_MIN_REMAINING_SEC:.1f}s) "
                        f"for web_search tool loop on {model_id}"
                    )

                first_tc = next(
                    (tc for tc in tool_calls if tc["function"]["name"] == "web_search"),
                    tool_calls[0],
                )
                search_query = _parse_web_search_query(first_tc["function"]["arguments"])
                search_budget = min(WEB_SEARCH_TIMEOUT_SEC, max(0.5, rem_after_t1 - 1.5))
                if progress is not None:
                    progress.set_turn("search")
                search_res = run_web_search(
                    query=search_query,
                    max_results=3,
                    timeout=search_budget,
                    max_chars=750,
                )
                if progress is not None:
                    progress.set_turn("turn2", reset_content=True)
                search_used = True
                search_sources = search_res.get("results") or []
                search_ms = int(search_res.get("elapsed_ms", 0))
                search_provider = str(search_res.get("provider", "") or "")
                search_diag = format_source_diag(search_res.get("source_diag") or {})

                assistant_msg: dict[str, Any] = {
                    "role": "assistant",
                    "content": parts["content"] or "",
                    "tool_calls": tool_calls,
                }
                if reasoning_acc:
                    assistant_msg["reasoning_content"] = reasoning_acc

                turn2_messages: list[dict[str, Any]] = list(kwargs["messages"]) + [assistant_msg]
                tool_summary = search_res.get("summary") or NO_RESULTS_JSON
                if search_res.get("ok"):
                    tool_payload = (
                        f"{tool_summary}\n\n"
                        "Instruction: Evidence received. Do not deliberate further; emit the Letter-First JSON immediately "
                        "(keys: letter, answer, tier, reason, domain). Do not call any tools."
                    )
                else:
                    tool_payload = tool_summary

                for idx, tc in enumerate(tool_calls):
                    payload_txt = (
                        tool_payload
                        if (tc["id"] == first_tc["id"] or idx == 0)
                        else "Skipped extra tool call to preserve latency budget."
                    )
                    turn2_messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc["id"],
                            "content": payload_txt,
                        }
                    )
                turn2_messages_base = turn2_messages

                rem_for_t2 = deadline - time.time()
                if rem_for_t2 <= 0.4:
                    raise TimeoutError(f"Hard deadline reached after web_search before Turn 2 on {model_id}")
                t2_timeout = max(0.8, rem_for_t2 - 0.15)
                t2_profile = dict(profile)
                t2_profile["thinking_enabled"] = bool(
                    profile.get("turn2_thinking_enabled", profile.get("thinking_enabled", True))
                )
                t2_profile["reasoning_effort"] = profile.get("turn2_reasoning_effort", profile.get("reasoning_effort"))
                t2_profile["max_tokens"] = int(profile.get("turn2_max_tokens", 512))
                t2_kwargs, t2_features, _ = self._build_request_kwargs(
                    model_id=model_id,
                    caps=caps,
                    img_bytes=None,
                    b64_img=None,
                    mime_type=mime_type,
                    profile=t2_profile,
                    search_mode="off",
                    read_timeout=t2_timeout,
                    remaining=rem_for_t2,
                    allow_tools=False,
                    messages_override=turn2_messages,
                    ocr_fallback_override=ocr_fallback,
                    stream=stream_enabled,
                )
                parts2 = self._invoke_and_collect(
                    kwargs=t2_kwargs,
                    model_id=model_id,
                    fresh_connection=fresh_connection,
                    read_timeout=t2_timeout,
                    deadline=deadline,
                    progress=progress,
                    cancel_event=cancel_event,
                )
                total_dt = time.time() - t0
                total_in += parts2["in_tok"]
                total_out += parts2["out_tok"]
                total_thoughts += parts2["thoughts"]
                finish_reason = parts2["finish_reason"]
                if parts2["reasoning_content"]:
                    reasoning_acc = (
                        f"{reasoning_acc}\n{parts2['reasoning_content']}".strip()
                        if reasoning_acc
                        else parts2["reasoning_content"]
                    )
                final_content = parts2["content"]
                used_features["json_schema"] = t2_features["json_schema"]
                used_features["json_object"] = t2_features["json_object"]

            parsed = parse_quiz_response(final_content) if final_content else {"letter": ""}
            truncated_recovery = False
            needs_guard = (
                finish_reason == "length"
                or (not final_content and bool(reasoning_acc))
                or parsed.get("letter") not in ("A", "B", "C", "D")
            )

            if needs_guard and parsed.get("letter") not in ("A", "B", "C", "D"):
                if progress is not None:
                    progress.set_turn("turn2", reset_content=False)
                rem_retry = deadline - time.time()
                if rem_retry >= TRUNCATION_RETRY_MIN_REMAINING_SEC:
                    retry_timeout = max(0.8, rem_retry - 0.15)
                    base_msgs = turn2_messages_base if turn2_messages_base is not None else list(kwargs["messages"])
                    nudge_msgs = list(base_msgs) + [
                        {
                            "role": "user",
                            "content": (
                                "Previous response was truncated or malformed. Output ONLY the valid Letter-First quiz JSON object "
                                "immediately with keys: letter, answer, tier, reason, domain."
                            ),
                        }
                    ]
                    retry_profile = dict(profile)
                    retry_profile["thinking_enabled"] = False
                    retry_profile["reasoning_effort"] = None
                    retry_profile["max_tokens"] = max(2048, int(profile.get("max_tokens", 2048)))
                    retry_kwargs, retry_features, _ = self._build_request_kwargs(
                        model_id=model_id,
                        caps=caps,
                        img_bytes=None,
                        b64_img=None,
                        mime_type=mime_type,
                        profile=retry_profile,
                        search_mode="off",
                        read_timeout=retry_timeout,
                        remaining=rem_retry,
                        allow_tools=False,
                        messages_override=nudge_msgs,
                        ocr_fallback_override=ocr_fallback,
                        stream=stream_enabled,
                    )
                    try:
                        parts_r = self._invoke_and_collect(
                            kwargs=retry_kwargs,
                            model_id=model_id,
                            fresh_connection=fresh_connection,
                            read_timeout=retry_timeout,
                            deadline=deadline,
                            progress=progress,
                            cancel_event=cancel_event,
                        )
                    except Exception:
                        if not reasoning_acc:
                            raise
                        parts_r = {
                            "in_tok": 0,
                            "out_tok": 0,
                            "thoughts": 0,
                            "reasoning_content": "",
                            "content": "",
                        }
                    total_dt = time.time() - t0
                    total_in += parts_r["in_tok"]
                    total_out += parts_r["out_tok"]
                    total_thoughts += parts_r["thoughts"]
                    if parts_r["reasoning_content"]:
                        reasoning_acc = (
                            f"{reasoning_acc}\n{parts_r['reasoning_content']}".strip()
                            if reasoning_acc
                            else parts_r["reasoning_content"]
                        )
                    if parts_r["content"]:
                        final_content = parts_r["content"]
                        parsed = parse_quiz_response(final_content)
                    used_features["json_schema"] = retry_features["json_schema"]
                    used_features["json_object"] = retry_features["json_object"]

                if parsed.get("letter") not in ("A", "B", "C", "D") and reasoning_acc:
                    recovered = extract_partial_stream_answer(final_content, reasoning_acc)
                    if recovered is not None:
                        recovered["truncated_recovery"] = True
                        recovered["partial_stream"] = True
                        recovered["confidence_tier"] = "LOW_GUESS"
                        recovered["self_confidence"] = TIER_SCORE_MAP["LOW_GUESS"]
                        recovered["needs_check"] = True
                        recovered["decision_hint"] = "STREAM-PARTIAL"
                        parsed = recovered
                        truncated_recovery = True

            if parsed.get("letter") not in ("A", "B", "C", "D"):
                if not final_content:
                    raise RuntimeError(f"Empty completion content from {model_id} (finish_reason={finish_reason or 'unknown'})")
                # Salvage a valid letter emitted before a mid-reason truncation instead of discarding the vote.
                _salv_ltr_m = re.search(r'"letter"\s*:\s*"([A-Da-d])"', final_content)
                _salv_ans_m = re.search(r'"(?:answer|text)"\s*:\s*"((?:[^"\\]|\\.)*)"', final_content)
                if _salv_ltr_m:
                    _salv_ltr = _salv_ltr_m.group(1).upper()
                    _salv_body = _flatten_reasoning_text(_salv_ans_m.group(1)) if _salv_ans_m else ""
                    parsed = {
                        "question": "",
                        "options": {},
                        "domain": "",
                        "reasoning": "Partial completion (truncated stream).",
                        "confidence_tier": "LOW_GUESS",
                        "self_confidence": TIER_SCORE_MAP["LOW_GUESS"],
                        "question_type": "",
                        "letter": _salv_ltr,
                        "text": _salv_body,
                        "answer": f"{_salv_ltr}. {_salv_body}" if _salv_body else _salv_ltr,
                        "has_alt_interpretation": False,
                        "alt_letter": "",
                        "backup_letter": "",
                        "backup_reason": "",
                        "needs_check": True,
                        "partial_stream": True,
                        "decision_hint": "STREAM-PARTIAL",
                        "parsed_json": False,
                    }
                    truncated_recovery = True
                    print(f"[PARTIAL-JSON-SALVAGE {model_id}] letter={_salv_ltr}", flush=True)
                else:
                    raise RuntimeError(f"Invalid/unparseable completion from {model_id}: {final_content[:90]}")

            if parsed.get("letter") in ("A", "B", "C", "D") and final_content.count("{") != final_content.count("}"):
                # Stream ended mid-JSON after a valid letter: keep the vote as a flagged partial candidate.
                parsed["partial_stream"] = True
                parsed["decision_hint"] = "STREAM-PARTIAL"
                parsed["needs_check"] = True
                if str(parsed.get("confidence_tier") or "").upper() not in ("MODERATE_UNCERTAIN", "LOW_GUESS"):
                    parsed["confidence_tier"] = "LOW_GUESS"
                    parsed["self_confidence"] = TIER_SCORE_MAP["LOW_GUESS"]
                truncated_recovery = True
                print(f"[PARTIAL-JSON-SALVAGE {model_id}] letter={parsed['letter']}", flush=True)

            record_success(model_id, total_dt * 1000.0)
            used_rf = bool(used_features["json_schema"] or used_features["json_object"])
            json_fallback = (bool(spec.get("supports_json_object", True)) and not used_rf) or (
                not bool(parsed.get("parsed_json", True))
            )
            parsed.update(
                {
                    "model": model_id,
                    "dt": total_dt,
                    "thoughts": total_thoughts,
                    "reasoning_content": reasoning_acc,
                    "in_tok": total_in,
                    "out_tok": total_out,
                    "search_used": search_used,
                    "search_sources": search_sources,
                    "search_query": search_query,
                    "search_ms": search_ms,
                    "search_provider": search_provider,
                    "search_diag": search_diag,
                    "ocr_fallback": ocr_fallback,
                    "json_fallback": json_fallback,
                    "fresh_connection": fresh_connection,
                    "used_vision": used_features["vision"],
                    "truncated_recovery": truncated_recovery,
                }
            )
            return parsed

        raise RuntimeError(f"Exhausted HTTP 400 degradation retries for {model_id}")

    def complete_presolve(
        self,
        model_id: str,
        question_text: str,
        profile: dict[str, Any],
        search_mode: str = "off",
        hard_deadline: float | None = None,
        fresh_connection: bool = False,
        progress: CallProgress | None = None,
        presearch_evidence: str | None = None,
        presearch_meta: dict[str, Any] | None = None,
        cancel_event: threading.Event | None = None,
        riddle_mode: str | bool = "",
        archetype_tag: str = "",
    ) -> dict[str, Any]:
        """Invoke Question-Only speculative pre-solve completion reusing HTTP 400 isolation and cancellation."""
        q_clean = (question_text or "").strip()
        if not q_clean:
            raise ValueError("Empty question_text for complete_presolve")

        deadline = hard_deadline or (time.time() + float(profile.get("hard_deadline_sec", HARD_DEADLINE_SEC)))
        stream_enabled = bool(profile.get("stream", True))
        max_400_retries = 8
        ev_text = (presearch_evidence or "").strip()
        tried_ps: set[str] = {model_id}

        sys_prompt = build_presolve_system_prompt(search_mode=search_mode)
        user_prompt = build_presolve_user_prompt(
            q_clean,
            evidence_text=ev_text,
            riddle_mode=riddle_mode,
            archetype_tag=archetype_tag,
            search_mode=("off" if ev_text else search_mode),
        )
        base_messages = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_prompt},
        ]

        for _ in range(max_400_retries):
            if cancel_event is not None and cancel_event.is_set():
                raise TimeoutError(f"Cancelled presolve {model_id}")
            spec = get_model_spec(model_id)
            caps = get_model_caps(model_id)
            if caps.disabled:
                fb_dis = MODEL_RUNTIME_FALLBACKS.get(model_id)
                if fb_dis and fb_dis not in tried_ps and (deadline - time.time()) > 0.8:
                    self._emit_client_warn("MODEL-FALLBACK", f"Presolve {model_id} disabled -> fallback ke {fb_dis}")
                    model_id = fb_dis
                    tried_ps.add(fb_dis)
                    continue
                raise RuntimeError(f"Model {model_id} disabled after repeated HTTP 400 rejections")

            if progress is not None:
                progress.set_turn("turn1", model_id=model_id, reset_content=True)
            remaining = deadline - time.time()
            if remaining <= 0.35:
                raise TimeoutError(f"Hard deadline reached before presolve {model_id}")
            read_to = min(float(profile.get("read_timeout_sec", 6.5)), max(0.8, remaining - 0.05))

            kwargs, used_features, _ = self._build_request_kwargs(
                model_id=model_id,
                caps=caps,
                img_bytes=None,
                b64_img=None,
                mime_type="image/jpeg",
                profile=profile,
                search_mode="off",
                read_timeout=read_to,
                remaining=remaining,
                allow_tools=False,
                messages_override=base_messages,
                ocr_fallback_override=False,
                presearch_evidence=ev_text or None,
                stream=stream_enabled,
            )
            if used_features.get("json_schema"):
                kwargs["response_format"] = RESPONSE_FORMAT_PRESOLVE_JSON_SCHEMA

            t0 = time.time()
            try:
                parts = self._invoke_and_collect(
                    kwargs=kwargs,
                    model_id=model_id,
                    fresh_connection=fresh_connection,
                    read_timeout=read_to,
                    deadline=deadline,
                    progress=progress,
                    cancel_event=cancel_event,
                )
            except Exception as exc:
                if cancel_event is not None and cancel_event.is_set():
                    raise TimeoutError(f"Cancelled presolve {model_id}") from exc
                fb_ps = self._fallback_candidate_for(model_id, exc, tried_ps)
                if fb_ps and (deadline - time.time()) > 0.8:
                    tag_fb = "NIGHT-TURBO-FALLBACK" if model_id == NIGHT_TURBO_MODEL else "MODEL-FALLBACK"
                    self._emit_client_warn(tag_fb, f"Presolve {model_id} -> fallback ke {fb_ps}")
                    model_id = fb_ps
                    tried_ps.add(fb_ps)
                    fresh_connection = True
                    continue
                status = extract_status_code(exc)
                if status == 400:
                    can_retry, degraded = degrade_model_caps_on_400(model_id, str(exc), used_features)
                    print(
                        f"[PRESOLVE-400-DEGRADE] {model_id} disabled '{degraded}' (can_retry={can_retry})",
                        flush=True,
                    )
                    if can_retry and (deadline - time.time()) > 0.9:
                        continue
                raise

            if cancel_event is not None and cancel_event.is_set():
                raise TimeoutError(f"Cancelled presolve {model_id}")

            total_dt = time.time() - t0
            total_in = parts["in_tok"]
            total_out = parts["out_tok"]
            total_thoughts = parts["thoughts"]
            reasoning_acc = parts["reasoning_content"]
            final_content = parts["content"]
            finish_reason = parts["finish_reason"]

            parsed = parse_presolve_response(final_content)
            truncated_recovery = False
            needs_nudge = (
                finish_reason == "length" or not final_content
            ) and (not parsed.get("canonical_answer") and not parsed.get("option_dependent"))
            if needs_nudge and (deadline - time.time()) >= TRUNCATION_RETRY_MIN_REMAINING_SEC:
                rem_retry = deadline - time.time()
                retry_to = max(0.8, rem_retry - 0.1)
                nudge_msgs = list(base_messages) + [
                    {
                        "role": "user",
                        "content": (
                            "Previous response was truncated. Output ONLY valid JSON immediately with keys: "
                            "canonical_answer, aliases, reasoning, confidence_tier, question_type, option_dependent, en_idioms."
                        ),
                    }
                ]
                retry_prof = {**profile, "thinking_enabled": False, "reasoning_effort": None}
                retry_kwargs, retry_feat, _ = self._build_request_kwargs(
                    model_id=model_id,
                    caps=caps,
                    img_bytes=None,
                    b64_img=None,
                    mime_type="image/jpeg",
                    profile=retry_prof,
                    search_mode="off",
                    read_timeout=retry_to,
                    remaining=rem_retry,
                    allow_tools=False,
                    messages_override=nudge_msgs,
                    ocr_fallback_override=False,
                    stream=stream_enabled,
                )
                if retry_feat.get("json_schema"):
                    retry_kwargs["response_format"] = RESPONSE_FORMAT_PRESOLVE_JSON_SCHEMA
                try:
                    parts_r = self._invoke_and_collect(
                        kwargs=retry_kwargs,
                        model_id=model_id,
                        fresh_connection=fresh_connection,
                        read_timeout=retry_to,
                        deadline=deadline,
                        progress=progress,
                        cancel_event=cancel_event,
                    )
                    total_dt = time.time() - t0
                    total_in += parts_r["in_tok"]
                    total_out += parts_r["out_tok"]
                    total_thoughts += parts_r["thoughts"]
                    if parts_r["content"]:
                        final_content = parts_r["content"]
                        parsed = parse_presolve_response(final_content)
                        used_features["json_schema"] = retry_feat["json_schema"]
                        used_features["json_object"] = retry_feat["json_object"]
                        truncated_recovery = True
                except Exception:
                    pass

            if not parsed.get("canonical_answer") and not parsed.get("option_dependent"):
                raise RuntimeError(
                    f"Empty/unparseable presolve completion from {model_id} (finish_reason={finish_reason or 'unknown'})"
                )

            record_success(model_id, total_dt * 1000.0)
            used_rf = bool(used_features["json_schema"] or used_features["json_object"])
            json_fallback = (bool(spec.get("supports_json_object", True)) and not used_rf) or (
                not bool(parsed.get("parsed_json", True))
            )
            parsed.update(
                {
                    "model": model_id,
                    "dt": total_dt,
                    "thoughts": total_thoughts,
                    "reasoning_content": reasoning_acc,
                    "in_tok": total_in,
                    "out_tok": total_out,
                    "search_used": parts["search_used"] or bool(ev_text),
                    "search_sources": list(presearch_meta["results"])
                    if (ev_text and presearch_meta and presearch_meta.get("results"))
                    else list(parts["search_sources"]),
                    "search_query": str((presearch_meta or {}).get("query", "") or "") if ev_text else "",
                    "search_ms": int((presearch_meta or {}).get("elapsed_ms", 0) or 0) if ev_text else 0,
                    "json_fallback": json_fallback,
                    "fresh_connection": fresh_connection,
                    "truncated_recovery": truncated_recovery,
                }
            )
            return parsed

        raise RuntimeError(f"Exhausted HTTP 400 degradation retries for presolve {model_id}")

    def complete_vision_presolve(
        self,
        model_id: str,
        question_text: str,
        img_bytes: bytes,
        *,
        profile: dict[str, Any],
        hard_deadline: float | None = None,
        progress: CallProgress | None = None,
        cancel_event: threading.Event | None = None,
        prompt_kind: str = "emoji",
    ) -> dict[str, Any]:
        """Fast Phase-1 vision pre-solve on a cropped question block (visual_cue + predicted answer)."""
        if not (img_bytes or b""):
            raise ValueError("Empty img_bytes for complete_vision_presolve")
        deadline = hard_deadline or (time.time() + 2.4)
        b64_img = base64.b64encode(img_bytes).decode("ascii")
        tried: set[str] = {model_id}
        current_model = model_id
        while True:
            if cancel_event is not None and cancel_event.is_set():
                raise TimeoutError(f"Cancelled vision presolve {current_model}")
            caps = get_model_caps(current_model)
            if caps.disabled or not caps.vision:
                fb_dis = MODEL_RUNTIME_FALLBACKS.get(current_model)
                if fb_dis and fb_dis not in tried and (deadline - time.time()) > 0.8 and get_model_caps(fb_dis).vision:
                    current_model = fb_dis
                    tried.add(fb_dis)
                    continue
                raise RuntimeError(f"Model {current_model} has no usable vision capability")
            remaining = deadline - time.time()
            if remaining <= 0.35:
                raise TimeoutError(f"Hard deadline reached before vision presolve {current_model}")
            if current_model.lower().startswith("claude-"):
                jpeg_b64 = self._encode_anthropic_jpeg_b64(img_bytes, b64_img)
                img_url_obj: dict[str, Any] = {"url": f"data:image/jpeg;base64,{jpeg_b64}"}
            else:
                img_url_obj = {"url": f"data:image/jpeg;base64,{b64_img}", "detail": profile.get("image_detail", "high")}
            messages = [
                {"role": "system", "content": build_presolve_system_prompt(search_mode="off")},
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": img_url_obj},
                        {
                            "type": "text",
                            "text": build_math_vision_presolve_user_prompt(question_text)
                            if str(prompt_kind or "").lower() == "math"
                            else build_vision_presolve_user_prompt(question_text),
                        },
                    ],
                },
            ]
            read_to = min(float(profile.get("read_timeout_sec", 2.4)), max(0.8, remaining - 0.05))
            if progress is not None:
                progress.set_turn("turn1", model_id=current_model, reset_content=True)
            kwargs, used_features, _ = self._build_request_kwargs(
                model_id=current_model,
                caps=caps,
                img_bytes=img_bytes,
                b64_img=b64_img,
                mime_type="image/jpeg",
                profile=profile,
                search_mode="off",
                read_timeout=read_to,
                remaining=remaining,
                allow_tools=False,
                messages_override=messages,
                ocr_fallback_override=False,
                stream=bool(profile.get("stream", True)),
            )
            if used_features.get("json_schema"):
                kwargs["response_format"] = RESPONSE_FORMAT_PRESOLVE_JSON_SCHEMA
            t0 = time.time()
            try:
                parts = self._invoke_and_collect(
                    kwargs=kwargs,
                    model_id=current_model,
                    fresh_connection=True,
                    read_timeout=read_to,
                    deadline=deadline,
                    progress=progress,
                    cancel_event=cancel_event,
                )
            except Exception as exc:
                if cancel_event is not None and cancel_event.is_set():
                    raise TimeoutError(f"Cancelled vision presolve {current_model}") from exc
                fb_next = self._fallback_candidate_for(current_model, exc, tried)
                if fb_next and (deadline - time.time()) > 0.8 and get_model_caps(fb_next).vision:
                    self._emit_client_warn("MODEL-FALLBACK", f"Vision presolve {current_model} -> falling back to {fb_next}")
                    current_model = fb_next
                    tried.add(fb_next)
                    continue
                raise
            parsed = parse_presolve_response(parts["content"])
            if not parsed.get("canonical_answer") and not parsed.get("visual_cue"):
                raise RuntimeError(f"Empty/unparseable vision presolve completion from {current_model}")
            parsed.update(
                {
                    "model": current_model,
                    "dt": time.time() - t0,
                    "thoughts": parts["thoughts"],
                    "search_used": False,
                    "json_fallback": not bool(used_features.get("json_schema") or used_features.get("json_object")),
                }
            )
            return parsed

    def complete_wordplay_seeds(
        self,
        model_id: str,
        question_text: str,
        profile: dict[str, Any],
        hard_deadline: float | None = None,
        fresh_connection: bool = True,
        progress: CallProgress | None = None,
        cancel_event: threading.Event | None = None,
        riddle_mode: str | bool = "joke",
    ) -> dict[str, Any]:
        """Ultra-fast non-thinking Phase-1 linguistic seed extraction for jokes/puns (never guesses)."""
        q_clean = (question_text or "").strip()
        if not q_clean:
            raise ValueError("Empty question_text for complete_wordplay_seeds")

        timeout_cap = float(profile.get("read_timeout_sec", 2.4))
        deadline = hard_deadline or (time.time() + timeout_cap)
        stream_enabled = bool(profile.get("stream", False))
        sys_prompt = build_wordplay_seeds_system_prompt()
        user_prompt = build_wordplay_seeds_user_prompt(q_clean, riddle_mode=riddle_mode)
        base_messages = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_prompt},
        ]

        local_effort_override: str | None = profile.get("reasoning_effort", "none")
        tried_seeds: set[str] = {model_id}
        for _ in range(6):
            if cancel_event is not None and cancel_event.is_set():
                raise TimeoutError(f"Cancelled wordplay seeds {model_id}")
            caps = get_model_caps(model_id)
            if caps.disabled:
                fb_s = MODEL_RUNTIME_FALLBACKS.get(model_id)
                if fb_s and fb_s not in tried_seeds and (deadline - time.time()) > 0.5:
                    model_id = fb_s
                    tried_seeds.add(fb_s)
                    continue
                raise RuntimeError(f"Model {model_id} disabled after repeated HTTP 400 rejections")
            if progress is not None:
                progress.set_turn("turn1", model_id=model_id, reset_content=True)
            remaining = deadline - time.time()
            if remaining <= 0.25:
                raise TimeoutError(f"Deadline reached before wordplay seeds {model_id}")
            read_to = min(timeout_cap, max(0.5, remaining - 0.05))
            seed_prof = {
                **profile,
                "thinking_enabled": False,
                "thinking_budget": 0,
                "reasoning_effort": local_effort_override,
                "max_tokens": min(140, int(profile.get("max_tokens", 140))),
                "bypass_thinking_floor": True,
                "use_json_schema": bool(profile.get("use_json_schema", False)),
            }
            kwargs, used_features, _ = self._build_request_kwargs(
                model_id=model_id,
                caps=caps,
                img_bytes=None,
                b64_img=None,
                mime_type="image/jpeg",
                profile=seed_prof,
                search_mode="off",
                read_timeout=read_to,
                remaining=remaining,
                allow_tools=False,
                messages_override=base_messages,
                ocr_fallback_override=False,
                stream=stream_enabled,
            )
            if used_features.get("json_schema"):
                kwargs["response_format"] = RESPONSE_FORMAT_WORDPLAY_SEEDS_JSON_SCHEMA

            t0 = time.time()
            try:
                parts = self._invoke_and_collect(
                    kwargs=kwargs,
                    model_id=model_id,
                    fresh_connection=fresh_connection,
                    read_timeout=read_to,
                    deadline=deadline,
                    progress=progress,
                    cancel_event=cancel_event,
                )
            except Exception as exc:
                if cancel_event is not None and cancel_event.is_set():
                    raise TimeoutError(f"Cancelled wordplay seeds {model_id}") from exc
                fb_s = self._fallback_candidate_for(model_id, exc, tried_seeds)
                if fb_s and (deadline - time.time()) > 0.5:
                    model_id = fb_s
                    tried_seeds.add(fb_s)
                    fresh_connection = True
                    continue
                status = extract_status_code(exc)
                if status == 400:
                    err_low = str(exc).lower()
                    if (
                        local_effort_override == "none"
                        and ("none" in err_low or "reasoning_effort" in err_low or "unsupported_value" in err_low)
                    ):
                        local_effort_override = None
                        if (deadline - time.time()) > 0.6:
                            continue
                    can_retry, degraded = degrade_model_caps_on_400(model_id, str(exc), used_features)
                    print(
                        f"[SEEDS-400-DEGRADE] {model_id} disabled '{degraded}' (can_retry={can_retry})",
                        flush=True,
                    )
                    if can_retry and (deadline - time.time()) > 0.6:
                        continue
                raise

            total_dt = time.time() - t0
            parsed = parse_wordplay_seeds_response(parts["content"])
            record_success(model_id, total_dt * 1000.0)
            parsed.update(
                {
                    "model": model_id,
                    "dt": total_dt,
                    "in_tok": parts["in_tok"],
                    "out_tok": parts["out_tok"],
                    "thoughts": parts["thoughts"],
                }
            )
            return parsed

        raise RuntimeError(f"Exhausted HTTP 400 retries for wordplay seeds {model_id}")

    def fetch_balance(self, timeout: float = 3.0) -> dict[str, Any]:
        """Fetch live balance via GET /v2/user/info (balance = max_budget - spend)."""
        self._touch_activity()
        headers = {"Authorization": f"Bearer {self.api_key}"}
        resp = self._http.get(self.user_info_url, headers=headers, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
        with self._balance_lock:
            parsed = parse_user_info_balance(data, session_start_spend=self._session_start_spend)
            if parsed["spend"] is not None and self._session_start_spend is None:
                self._session_start_spend = float(parsed["spend"])
                parsed["session_spend"] = 0.0
            self._last_balance = parsed
            return parsed

    def get_cached_balance(self) -> dict[str, Any] | None:
        with self._balance_lock:
            return dict(self._last_balance) if self._last_balance else None

    def warmup_pool(self, concurrency: int = 3) -> tuple[bool, list[int | str], int, dict[str, Any] | None]:
        """Warm 3 concurrent HTTP/1.1 TLS keep-alive sockets with 0 LLM tokens and start idle refresher."""
        self._touch_activity()
        self.start_keepalive_heartbeat()
        t0 = time.time()

        def _ping() -> int | str:
            try:
                r = self._http.get(
                    self.user_info_url,
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    timeout=httpx.Timeout(connect=CONNECT_TIMEOUT_SEC, read=5.0, write=2.0, pool=2.0),
                )
            except httpx.TimeoutException:
                return "TO"
            except Exception:
                return 0
            if r.status_code == 200:
                try:
                    data = r.json()
                    with self._balance_lock:
                        parsed = parse_user_info_balance(data, session_start_spend=self._session_start_spend)
                        if parsed["spend"] is not None and self._session_start_spend is None:
                            self._session_start_spend = float(parsed["spend"])
                            parsed["session_spend"] = 0.0
                        self._last_balance = parsed
                except Exception:
                    pass
            return r.status_code

        n_workers = max(1, int(concurrency))
        pool = ThreadPoolExecutor(max_workers=n_workers)
        codes: list[int | str] = []
        try:
            futs = [pool.submit(_ping) for _ in range(n_workers)]
            for f in futs:
                try:
                    codes.append(f.result(timeout=6.0))
                except TimeoutError:
                    codes.append("TO")
                except Exception:
                    codes.append(0)
        finally:
            pool.shutdown(wait=False, cancel_futures=True)

        ms = int((time.time() - t0) * 1000)
        ok = any(isinstance(c, int) and 200 <= c < 500 for c in codes)
        return ok, codes, ms, self.get_cached_balance()
