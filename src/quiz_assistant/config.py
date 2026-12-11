"""Configuration, model profiles, and SumoPod API key resolution."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from getpass import getpass
from typing import Any

from dotenv import load_dotenv

DEFAULT_THINKING_MIN_MAX_TOKENS = 1024
_DEFAULT_THINKING_EXACT_MODELS = frozenset(
    {
        "hy4",
        "hy4-flash",
        "glm-5.3-flash",
        "minimax-m3.1-flash",
        "qwen3.8-flash",
        "qwen4-max",
        "deepseek-v4-pro",
        "mimo-v2.6-pro",
    }
)


def is_default_thinking_model(model_id: str) -> bool:
    """Return True when model_id thinks by default and needs >=1024 max_tokens."""
    low = (model_id or "").strip().lower()
    if not low:
        return False
    tail = low.split("/")[-1]
    for cand in (low, tail):
        if cand in _DEFAULT_THINKING_EXACT_MODELS:
            return True
        if cand.startswith("deepseek-v4.1-flash") or cand.startswith("claude-"):
            return True
    return False


SUMOPOD_BASE_URL = os.getenv("SUMOPOD_BASE_URL", "https://ai.sumopod.com/v1").rstrip("/")
SUMOPOD_USER_INFO_URL = os.getenv("SUMOPOD_USER_INFO_URL", "https://ai.sumopod.com/v2/user/info")

PRIMARY_MODEL = "gpt-6-luna"
BACKUP_MODEL = "claude-haiku-5-5"
NIGHT_TURBO_MODEL = "deepseek-v4.1-flash:night"
DEFAULT_NIGHT_TURBO = os.getenv("QUIZ_NIGHT_TURBO", "0").strip().lower() in ("1", "true", "yes")


def is_night_turbo_window(now_wib: Any = None) -> bool:
    """Return True strictly during 20:00–07:59 WIB (UTC+7); False during 08:00–19:59 WIB."""
    from datetime import datetime, timedelta, timezone

    wib_tz = timezone(timedelta(hours=7))
    if now_wib is None:
        dt = datetime.now(wib_tz)
    elif getattr(now_wib, "tzinfo", None) is None:
        dt = now_wib
    else:
        dt = now_wib.astimezone(wib_tz)
    return bool(dt.hour >= 20 or dt.hour < 8)

MODEL_RUNTIME_FALLBACKS: dict[str, str] = {
    "gpt-6-luna": "gpt-5.6-luna",
    "gemini/gemini-3.8-flash": "gemini/gemini-3.5-flash",
    "claude-haiku-5-5": "gemini/gemini-3.5-flash-lite",
    "gemini/gemini-3.5-flash-lite": "gemini/gemini-3.1-flash-lite",
    "deepseek-v4.1-flash:night": "gpt-6-luna",
}

MODEL_SPECS: dict[str, dict[str, Any]] = {
    "gemini/gemini-3-flash-preview": {
        "short": "gemini-3-flash",
        "vote_label": "G3-Flash",
        "provider": "google",
        "provider_code": "G",
        "supports_vision": True,
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": False,
        "supports_temperature": True,
        "supports_top_p": True,
        "supports_seed": False,
        "default_reasoning_effort": "low",
        "est_in_per_1m": 0.50,
        "est_out_per_1m": 3.00,
    },
    "gemini/gemini-3.1-flash-lite": {
        "short": "g3.1-flash-lite",
        "vote_label": "G3.1L",
        "provider": "google",
        "provider_code": "G",
        "supports_vision": True,
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": False,
        "supports_temperature": True,
        "supports_top_p": True,
        "supports_seed": False,
        "default_reasoning_effort": "low",
        "est_in_per_1m": 0.25,
        "est_out_per_1m": 1.50,
    },
    "gemini/gemini-4-argon": {
        "short": "gemini-4-argon",
        "provider": "google",
        "provider_code": "G",
        "supports_vision": True,
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": False,
        "supports_temperature": True,
        "supports_top_p": True,
        "supports_seed": False,
        "default_reasoning_effort": "low",
        "est_in_per_1m": 0.30,
        "est_out_per_1m": 2.50,
    },
    "gemini/gemini-3.5-flash": {
        "short": "gemini-3.5-flash",
        "vote_label": "G3.5",
        "provider": "google",
        "provider_code": "G",
        "supports_vision": True,
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": False,
        "supports_temperature": True,
        "supports_top_p": True,
        "supports_seed": False,
        "default_reasoning_effort": "low",
        "est_in_per_1m": 0.15,
        "est_out_per_1m": 0.60,
    },
    "gemini/gemini-3.8-flash": {
        "short": "gemini-3.8-flash",
        "vote_label": "G3.8",
        "provider": "google",
        "provider_code": "G",
        "supports_vision": True,
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": False,
        "supports_temperature": True,
        "supports_top_p": True,
        "supports_seed": False,
        "default_reasoning_effort": "low",
        "est_in_per_1m": 0.75,
        "est_out_per_1m": 3.75,
    },
    "gemini/gemini-3.5-flash-lite": {
        "short": "gemini-3.5-flash-lite",
        "vote_label": "G3.5L",
        "provider": "google",
        "provider_code": "G",
        "supports_vision": True,
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": False,
        "supports_temperature": True,
        "supports_top_p": True,
        "supports_seed": False,
        "default_reasoning_effort": "low",
        "est_in_per_1m": 0.30,
        "est_out_per_1m": 2.50,
    },
    "claude-sonnet-5-5": {
        "short": "claude-sonnet-5-5",
        "provider": "anthropic",
        "provider_code": "C",
        "supports_vision": True,
        "supports_json_object": False,
        "supports_json_schema": False,
        "supports_reasoning_effort": False,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": None,
        "default_max_tokens": 1024,
        "min_max_tokens": 1024,
        "est_in_per_1m": 3.00,
        "est_out_per_1m": 15.00,
    },
    "claude-haiku-4-5": {
        "short": "claude-haiku-4-5",
        "provider": "anthropic",
        "provider_code": "C",
        "supports_vision": True,
        "supports_json_object": False,
        "supports_json_schema": False,
        "supports_reasoning_effort": False,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": None,
        "default_max_tokens": 1024,
        "min_max_tokens": 1024,
        "est_in_per_1m": 0.80,
        "est_out_per_1m": 4.00,
    },
    "claude-haiku-5-5": {
        "short": "claude-haiku-5-5",
        "vote_label": "Haiku",
        "provider": "anthropic",
        "provider_code": "C",
        "supports_vision": True,
        "supports_json_object": False,
        "supports_json_schema": False,
        "supports_reasoning_effort": False,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": None,
        "default_max_tokens": 1024,
        "min_max_tokens": 1024,
        "est_in_per_1m": 0.10,
        "est_out_per_1m": 0.50,
    },
    "gpt-5.4": {
        "short": "gpt-5.4",
        "provider": "openai",
        "provider_code": "O",
        "supports_vision": True,
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": False,
        "supports_temperature": True,
        "supports_top_p": True,
        "supports_seed": True,
        "default_reasoning_effort": "none",
        "est_in_per_1m": 2.50,
        "est_out_per_1m": 10.00,
    },
    "gpt-5.4-mini": {
        "short": "gpt-5.4-mini",
        "provider": "openai",
        "provider_code": "O",
        "supports_vision": True,
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": False,
        "supports_temperature": True,
        "supports_top_p": True,
        "supports_seed": True,
        "default_reasoning_effort": "none",
        "est_in_per_1m": 0.30,
        "est_out_per_1m": 1.20,
    },
    "gpt-5.6-luna": {
        "short": "gpt-5.6-luna",
        "vote_label": "Luna",
        "provider": "openai",
        "provider_code": "O",
        "supports_vision": True,
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": False,
        "supports_temperature": True,
        "supports_top_p": True,
        "supports_seed": True,
        "default_reasoning_effort": None,
        "default_max_tokens": 768,
        "est_in_per_1m": 0.20,
        "est_out_per_1m": 1.20,
    },
    "gpt-4o": {
        "short": "gpt-4o",
        "provider": "openai",
        "provider_code": "O",
        "supports_vision": True,
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": False,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": None,
        "est_in_per_1m": 2.50,
        "est_out_per_1m": 10.00,
    },
    "gpt-6-luna": {
        "short": "gpt-6-luna",
        "vote_label": "Luna",
        "provider": "openai",
        "provider_code": "O",
        "supports_vision": True,
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": False,
        "supports_temperature": True,
        "supports_top_p": True,
        "supports_seed": True,
        "default_reasoning_effort": None,
        "default_max_tokens": 768,
        "est_in_per_1m": 0.10,
        "est_out_per_1m": 0.50,
    },
    "gpt-4.1-mini": {
        "short": "gpt-4.1-mini",
        "provider": "openai",
        "provider_code": "O",
        "supports_vision": True,
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": False,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": None,
        "est_in_per_1m": 0.40,
        "est_out_per_1m": 1.60,
    },
    "gpt-4.1": {
        "short": "gpt-4.1",
        "provider": "openai",
        "provider_code": "O",
        "supports_vision": True,
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": False,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": None,
        "est_in_per_1m": 2.00,
        "est_out_per_1m": 8.00,
    },
    "hy4": {
        "short": "hy4",
        "provider": "tencent",
        "provider_code": "H",
        "supports_vision": False,
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": False,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": None,
        "default_max_tokens": 1024,
        "min_max_tokens": 1024,
        "est_in_per_1m": 0.417,
        "est_out_per_1m": 1.25,
    },
    "hy4-flash": {
        "short": "hy4-flash",
        "provider": "tencent",
        "provider_code": "H",
        "supports_vision": False,
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": False,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": None,
        "default_max_tokens": 1024,
        "min_max_tokens": 1024,
        "est_in_per_1m": 0.035,
        "est_out_per_1m": 0.14,
    },
    "deepseek-v4.1-flash-1017": {
        "short": "v4.1-flash",
        "provider": "deepseek",
        "provider_code": "D",
        "supports_vision": False,
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": True,
        "default_reasoning_effort": "low",
        "default_max_tokens": 1024,
        "min_max_tokens": 1024,
        "est_in_per_1m": 0.15,
        "est_out_per_1m": 0.60,
    },
    "deepseek-v4.1-flash:night": {
        "short": "v4.1-night",
        "vote_label": "DS-Night",
        "provider": "deepseek",
        "provider_code": "D",
        "supports_vision": False,
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": True,
        "default_reasoning_effort": "low",
        "default_max_tokens": 1024,
        "min_max_tokens": 1024,
        "est_in_per_1m": 0.15,
        "est_out_per_1m": 0.60,
    },
    "deepseek-v4.1-flash-1017:tencent": {
        "short": "tencent",
        "provider": "deepseek",
        "provider_code": "D",
        "supports_vision": False,
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": True,
        "default_reasoning_effort": "low",
        "default_max_tokens": 1024,
        "min_max_tokens": 1024,
        "est_in_per_1m": 0.15,
        "est_out_per_1m": 0.60,
    },
    "deepseek-v4-pro": {
        "short": "ds-v4-pro",
        "provider": "deepseek",
        "provider_code": "D",
        "supports_vision": False,
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": False,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": None,
        "default_max_tokens": 1024,
        "min_max_tokens": 1024,
        "est_in_per_1m": 0.66,
        "est_out_per_1m": 1.98,
    },
    "qwen4-max": {
        "short": "qwen4-max",
        "vote_label": "Q4",
        "provider": "alibaba",
        "provider_code": "Q",
        "supports_vision": True,
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": None,
        "default_max_tokens": 1024,
        "min_max_tokens": 1024,
        "est_in_per_1m": 0.75,
        "est_out_per_1m": 2.25,
    },
    "qwen3.7-plus": {
        "short": "qwen3.7-plus",
        "provider": "alibaba",
        "provider_code": "Q",
        "supports_vision": True,
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": False,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": None,
        "default_max_tokens": 512,
        "min_max_tokens": 0,
        "est_in_per_1m": 0.32,
        "est_out_per_1m": 1.28,
    },
    "qwen3.8-flash": {
        "short": "qwen3.8-flash",
        "provider": "alibaba",
        "provider_code": "Q",
        "supports_vision": True,
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": False,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": None,
        "default_max_tokens": 1024,
        "min_max_tokens": 1024,
        "est_in_per_1m": 0.15,
        "est_out_per_1m": 0.47,
    },
    "seed-2-0-pro": {
        "short": "seed-2-0-pro",
        "provider": "bytedance",
        "provider_code": "S",
        "supports_vision": True,
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": None,
        "default_max_tokens": 1024,
        "min_max_tokens": 1024,
        "est_in_per_1m": 0.50,
        "est_out_per_1m": 3.00,
    },
    "mimo-v2.6-pro": {
        "short": "mimo-v2.6-pro",
        "provider": "xiaomi",
        "provider_code": "M",
        "supports_vision": False,
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": False,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": None,
        "default_max_tokens": 1024,
        "min_max_tokens": 1024,
        "est_in_per_1m": 0.435,
        "est_out_per_1m": 0.87,
    },
    "MiniMax-M3.1-Flash": {
        "short": "minimax-m3.1-flash",
        "provider": "minimax",
        "provider_code": "X",
        "supports_vision": False,
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": False,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": None,
        "default_max_tokens": 1024,
        "min_max_tokens": 1024,
        "est_in_per_1m": 0.15,
        "est_out_per_1m": 0.60,
    },
    "glm-5.3-flash": {
        "short": "glm-5.3-flash",
        "provider": "zhipu",
        "provider_code": "Z",
        "supports_vision": False,
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": False,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": None,
        "default_max_tokens": 1024,
        "min_max_tokens": 1024,
        "est_in_per_1m": 0.015,
        "est_out_per_1m": 0.25,
    },
    "kimi-k3": {
        "short": "kimi-k3",
        "provider": "moonshot",
        "provider_code": "K",
        "supports_vision": False,
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": None,
        "default_max_tokens": 1024,
        "min_max_tokens": 0,
        "est_in_per_1m": 0.50,
        "est_out_per_1m": 2.00,
    },
}


def get_model_spec(model_id: str) -> dict[str, Any]:
    """Return capability & pricing metadata for model_id with safe provider heuristics."""
    resolved = (model_id or "").strip()
    if resolved in MODEL_SPECS:
        return dict(MODEL_SPECS[resolved])
    low = resolved.lower()
    is_anthropic = ("claude" in low) or ("anthropic" in low)
    is_deepseek = "deepseek" in low
    is_gemini = "gemini" in low
    is_qwen = "qwen" in low
    is_bytedance = ("seed" in low) or ("doubao" in low) or ("bytedance" in low)
    is_moonshot = ("kimi" in low) or ("moonshot" in low)
    is_tencent = low.startswith("hy") or ("hunyuan" in low)
    is_xiaomi = "mimo" in low
    is_minimax = "minimax" in low
    is_zhipu = ("glm" in low) or ("zhipu" in low)
    is_gpt5 = "gpt-5" in low
    is_openai_non_reasoning = any(x in low for x in ("gpt-4.1", "gpt-4o"))
    if is_anthropic:
        provider = "anthropic"
    elif is_deepseek:
        provider = "deepseek"
    elif is_gemini:
        provider = "google"
    elif is_qwen:
        provider = "alibaba"
    elif is_bytedance:
        provider = "bytedance"
    elif is_moonshot:
        provider = "moonshot"
    elif is_tencent:
        provider = "tencent"
    elif is_xiaomi:
        provider = "xiaomi"
    elif is_minimax:
        provider = "minimax"
    elif is_zhipu:
        provider = "zhipu"
    else:
        provider = "openai"
    provider_code = {
        "google": "G",
        "anthropic": "C",
        "deepseek": "D",
        "openai": "O",
        "alibaba": "Q",
        "bytedance": "S",
        "moonshot": "K",
        "tencent": "H",
        "xiaomi": "M",
        "minimax": "X",
        "zhipu": "Z",
    }[provider]
    supports_vision = not (is_deepseek or is_tencent or is_xiaomi or is_minimax or is_zhipu or is_moonshot)
    supports_effort = not (
        is_anthropic or is_openai_non_reasoning or is_tencent or is_xiaomi or is_minimax or is_zhipu
    )
    if not supports_effort:
        default_effort: str | None = None
    elif is_gpt5:
        default_effort = "none"
    elif is_qwen or is_bytedance or is_moonshot:
        default_effort = None
    else:
        default_effort = "low"
    short = resolved.split("/")[-1] if resolved else "model"
    is_thinking_floor = is_default_thinking_model(resolved) or is_anthropic
    default_max_tok = 1024 if (is_thinking_floor or is_moonshot) else (768 if supports_effort else 384)
    min_max_tok = DEFAULT_THINKING_MIN_MAX_TOKENS if is_thinking_floor else 0
    return {
        "short": short[:24],
        "provider": provider,
        "provider_code": provider_code,
        "supports_vision": supports_vision,
        "supports_json_object": not is_anthropic,
        "supports_json_schema": not is_anthropic,
        "supports_reasoning_effort": supports_effort,
        "supports_thinking_extra_body": is_deepseek and ("v4-pro" not in low),
        "default_reasoning_effort": default_effort,
        "default_max_tokens": default_max_tok,
        "min_max_tokens": min_max_tok,
        "est_in_per_1m": 0.30,
        "est_out_per_1m": 1.50,
    }


ALL_KNOWN_MODELS = tuple(MODEL_SPECS.keys())

# Authoritative provider capability matrix (fail-closed gating in sumopod_client / solver).
# vision=False -> never send image payloads; thinking=False -> never send thinking/thinking_budget/reasoning_effort.
MODEL_CAPABILITIES: dict[str, dict[str, bool]] = {
    "gpt-6-luna": {"vision": False, "thinking": False},
    "claude-haiku-5-5": {"vision": True, "thinking": False},
    "claude-sonnet-5-5": {"vision": True, "thinking": False},
    "gemini/gemini-3.8-flash": {"vision": True, "thinking": True},
    "qwen4-max": {"vision": True, "thinking": True},
    "qwen3.8-flash": {"vision": True, "thinking": True},
    "deepseek-v4.1-flash:night": {"vision": False, "thinking": True},
    "gemini/gemini-3.5-flash-lite": {"vision": True, "thinking": False},
    "gemini/gemini-3.1-flash-lite": {"vision": True, "thinking": True},
    "gpt-5.6-luna": {"vision": True, "thinking": False},
}


def model_supports_vision(model_id: str) -> bool:
    """Return the registry vision flag (defaults to spec-level support for unlisted models)."""
    entry = MODEL_CAPABILITIES.get(str(model_id or "").strip())
    if entry is not None:
        return bool(entry["vision"])
    return bool(MODEL_SPECS.get(str(model_id or "").strip(), {}).get("supports_vision", True))


def model_supports_thinking(model_id: str) -> bool:
    """Return the registry thinking flag (unlisted models keep legacy behavior = True)."""
    entry = MODEL_CAPABILITIES.get(str(model_id or "").strip())
    return True if entry is None else bool(entry["thinking"])

def _resolve_hard_deadline_sec(env_key: str, default_val: float = 5.2) -> float:
    """Resolve and clamp hard deadline (seconds) into [4.0, 7.8] (default 5.2)."""
    raw = os.getenv(env_key)
    val = default_val
    if raw is not None and raw.strip():
        try:
            val = float(raw.strip())
        except ValueError:
            val = default_val
    return max(4.0, min(7.8, val))


CONNECT_TIMEOUT_SEC = 2.5
HARD_DEADLINE_SEC = _resolve_hard_deadline_sec("QUIZ_HARD_DEADLINE_SEC", 5.2)
PAY_TO_WIN_HARD_DEADLINE_SEC = _resolve_hard_deadline_sec("QUIZ_PAY_TO_WIN_HARD_DEADLINE_SEC", HARD_DEADLINE_SEC)
ENSEMBLE_CUTOFF_SEC = min(
    max(3.5, float(os.getenv("QUIZ_ENSEMBLE_CUTOFF_SEC", "4.7"))),
    PAY_TO_WIN_HARD_DEADLINE_SEC - 0.25,
)
PRIMARY_HOLD_BUFFER_SEC = 0.25
TOOL_LOOP_MIN_REMAINING_SEC = 2.2
TRUNCATION_RETRY_MIN_REMAINING_SEC = 2.0
WEB_SEARCH_TIMEOUT_SEC = 1.5
CIRCUIT_BREAKER_COOLDOWN_SEC = 90.0
RATE_LIMIT_COOLDOWN_SEC = 18.0
KEEPALIVE_EXPIRY_SEC = 12.0
CACHE_TTL_SEC = 600.0
VISION_MIN_LONG_EDGE = 720
VISION_MAX_LONG_EDGE = 1280
VISION_MIN_WIDTH = 680
USE_JSON_SCHEMA = os.getenv("QUIZ_USE_JSON_SCHEMA", "false").strip().lower() in ("1", "true", "yes")

TRANSITION_SETTLE_MIN_MS = 150
TRANSITION_SETTLE_MAX_MS = 500
DEFAULT_TRANSITION_SETTLE_MS = 220
CAPTURE_POLL_MS = 75
STABLE_CONSECUTIVE_FRAMES = 2


def resolve_transition_settle_ms(raw_value: str | int | float | None = None) -> int:
    """Parse and clamp QUIZ_TRANSITION_SETTLE_MS into [150, 500] ms (default 220)."""
    val = os.getenv("QUIZ_TRANSITION_SETTLE_MS") if raw_value is None else raw_value
    if val is None or str(val).strip() == "":
        return DEFAULT_TRANSITION_SETTLE_MS
    try:
        parsed = int(round(float(str(val).strip())))
    except (TypeError, ValueError):
        return DEFAULT_TRANSITION_SETTLE_MS
    return max(TRANSITION_SETTLE_MIN_MS, min(TRANSITION_SETTLE_MAX_MS, parsed))


TRANSITION_SETTLE_MS = resolve_transition_settle_ms()

OPTION_SETTLE_MIN_MS = 280
OPTION_SETTLE_MAX_MS = 600
DEFAULT_OPTION_SETTLE_MS = 330


def resolve_option_settle_ms(
    raw_value: str | int | float | None = None,
    transition_settle_ms: int | None = None,
) -> int:
    """Parse and clamp QUIZ_OPTION_SETTLE_MS into [280, 600] ms (default max(330, transition_settle_ms + 110))."""
    base_default = (
        max(DEFAULT_OPTION_SETTLE_MS, int(transition_settle_ms) + 110)
        if transition_settle_ms is not None
        else DEFAULT_OPTION_SETTLE_MS
    )
    val = os.getenv("QUIZ_OPTION_SETTLE_MS") if raw_value is None else raw_value
    if val is None or str(val).strip() == "":
        return max(OPTION_SETTLE_MIN_MS, min(OPTION_SETTLE_MAX_MS, base_default))
    try:
        parsed = int(round(float(str(val).strip())))
    except (TypeError, ValueError):
        return max(OPTION_SETTLE_MIN_MS, min(OPTION_SETTLE_MAX_MS, base_default))
    return max(OPTION_SETTLE_MIN_MS, min(OPTION_SETTLE_MAX_MS, parsed))


OPTION_SETTLE_MS = resolve_option_settle_ms(transition_settle_ms=TRANSITION_SETTLE_MS)

SEARCH_MODES = ("auto", "always", "off")
DEFAULT_SEARCH_MODE = os.getenv("QUIZ_SEARCH_MODE", "off").strip().lower()
if DEFAULT_SEARCH_MODE not in SEARCH_MODES:
    DEFAULT_SEARCH_MODE = "off"

DEFAULT_STOP_ON_SPECTATOR = os.getenv("QUIZ_STOP_ON_SPECTATOR", "false").strip().lower() in (
    "1",
    "true",
    "yes",
)

DEFAULT_AUTO_CLICK = os.getenv("QUIZ_AUTO_CLICK", "false").strip().lower() in (
    "1",
    "true",
    "yes",
)
DEFAULT_ADB_SERIAL = os.getenv("QUIZ_ADB_SERIAL", "").strip()
DEFAULT_ADB_PATH = os.getenv("QUIZ_ADB_PATH", "").strip()


def resolve_force_ipv4(raw_value: str | bool | None = None) -> bool:
    """Resolve QUIZ_FORCE_IPV4 (default True on Linux/WSL2; set 0/false/off to disable)."""
    if raw_value is None:
        env_raw = os.getenv("QUIZ_FORCE_IPV4")
        if env_raw is None or env_raw.strip() == "":
            return sys.platform.startswith("linux")
        val = env_raw.strip().lower()
    elif isinstance(raw_value, bool):
        return raw_value
    else:
        val = str(raw_value).strip().lower()
        if not val:
            return sys.platform.startswith("linux")
    if val in ("0", "false", "no", "off"):
        return False
    if val in ("1", "true", "yes", "on"):
        return True
    return sys.platform.startswith("linux")


FORCE_IPV4: bool = resolve_force_ipv4()

VALID_PROFILES = ("eco_smart", "pay_to_win")
DEFAULT_PROFILE = os.getenv("QUIZ_DEFAULT_PROFILE", "eco_smart").strip() or "eco_smart"
if DEFAULT_PROFILE not in VALID_PROFILES:
    DEFAULT_PROFILE = "eco_smart"

MODEL_PROFILES: dict[str, dict[str, Any]] = {
    "eco_smart": {
        "label": "Eco-Smart (Cheap, Fast, & Accurate)",
        "routing": "eco_smart",
        "payload_preference": "text_first",
        "primary_model": "gemini/gemini-3.5-flash-lite",
        "verifier_model": "claude-haiku-5-5",
        "riddle_primary_model": "qwen4-max",
        "riddle_primary_reasoning_effort": None,
        "riddle_primary_thinking_budget": 80,
        "riddle_primary_max_tokens": 360,
        "riddle_dual_cutoff_sec": 4.25,
        "risky_dual_cutoff_sec": 4.8,
        "riddle_verifier_model": "gemini/gemini-3.8-flash",
        "cipher_verifier_model": "gemini/gemini-3.8-flash",
        "lyric_verifier_model": "gemini/gemini-3.8-flash",
        "emoji_verifier_model": "gemini/gemini-3.8-flash",
        "pop_culture_verifier_model": "gemini/gemini-3.8-flash",
        "fast_hedge_model": "gpt-6-luna",
        "wordplay_seeds_model": "gemini/gemini-3.5-flash-lite",
        "wordplay_seeds_max_tokens": 110,
        "wordplay_seeds_timeout_sec": 1.9,
        "fast_backup_model": "gemini/gemini-3.5-flash-lite",
        "fast_backup_trigger_sec": 3.0,
        "fast_backup_max_tokens": 200,
        "joke_hedge_trigger_sec": 3.0,
        "joke_hedge_model": "gpt-6-luna",
        "joke_hedge_reasoning_effort": "low",
        "joke_hedge_max_tokens": 280,
        "vision_fallback_model": "claude-haiku-5-5",
        "vision_secondary_fallback_model": "gemini/gemini-3.8-flash",
        "verifier_vision_fallback": "claude-haiku-5-5",
        "hedge_vision_fallback": "gemini/gemini-3.5-flash-lite",
        "backup_model": "gemini/gemini-3.5-flash-lite",
        "authority_priority": ["primary", "verifier"],
        "primary_reasoning_effort": None,
        "primary_max_tokens": 768,
        "deep_primary_max_tokens": 1024,
        "verifier_reasoning_effort": "low",
        "verifier_max_tokens": 640,
        "riddle_verifier_reasoning_effort": "low",
        "riddle_verifier_thinking_budget": None,
        "riddle_verifier_max_tokens": 360,
        "riddle_joke_verifier_reasoning_effort": "low",
        "riddle_joke_verifier_thinking_budget": None,
        "riddle_joke_verifier_max_tokens": 360,
        "cipher_verifier_reasoning_effort": "low",
        "cipher_verifier_max_tokens": 1024,
        "lyric_verifier_reasoning_effort": "low",
        "lyric_verifier_max_tokens": 1024,
        "hedge_reasoning_effort": None,
        "hedge_max_tokens": 240,
        "vision_fallback_reasoning_effort": "low",
        "vision_fallback_max_tokens": 640,
        "hedge_trigger_sec": 1.60,
        "slow_trickle_hedge_sec": 2.30,
        "presolve_hedge_trigger_sec": 1.60,
        "presolve_slow_trickle_sec": 2.30,
        "presolve_timeout_sec": 2.6,
        "hedge_grace_sec": 0.35,
        "emergency_rescue_model": "gemini/gemini-3.5-flash-lite",
        "emergency_rescue_reasoning_effort": None,
        "emergency_rescue_max_tokens": 200,
        "emergency_rescue_trigger_sec": 3.0,
        "emergency_rescue_timeout_sec": 1.8,
        "risky_emergency_rescue_sec": 3.0,
        "partner_grace_sec": 0.4,
        "escalated_partner_grace_sec": 0.75,
        "risky_partner_cap_sec": 4.8,
        "deep_partner_cap_sec": 4.9,
        "riddle_pun_partner_cap_sec": 4.9,
        "primary_protect_cap_sec": 4.8,
        "deep_primary_protect_cap_sec": 4.9,
        "non_riddle_primary_fast_sec": 2.0,
        "non_riddle_early_release_sec": 3.0,
        "lyric_primary_fast_sec": 2.6,
        "lyric_verifier_cap_sec": 4.8,
        "verify_min_remaining_sec": 2.4,
        "dual_cutoff_sec": 4.7,
        "zero_result_deadline_sec": 5.05,
        "hard_deadline_sec": HARD_DEADLINE_SEC,
        "read_timeout_sec": 5.0,
        "temperature": 0.0,
        "top_p": 1.0,
        "seed": 42,
        "use_json_schema": USE_JSON_SCHEMA,
        "stream": True,
        "image_detail": "high",
    },
    "pay_to_win": {
        "label": "Pay-to-Win (D-Day 3-Vendor: G3.8-Flash + GPT-6-Luna + Qwen4-Max)",
        "routing": "tri_ensemble",
        "payload_preference": "text_first",
        "primary_model": "qwen4-max",
        "backup_model": "gpt-6-luna",
        "flagship_models": ("qwen4-max", "gemini/gemini-3.8-flash"),
        "ensemble_models": [
            {
                "model_id": "qwen4-max",
                "label": "Qwen4-Max",
                "provider": "alibaba",
                "code": "Q4",
                "reasoning_effort": None,
                "max_tokens": 1024,
                "vision_fallback_model": "gemini/gemini-3.5-flash-lite",
                "vision_fallback_label": "G3.5-Lite",
                "vision_fallback_code": "G3.5L",
                "vision_fallback_max_tokens": 512,
                "vision_fallback_reasoning_effort": "low",
                "priority": 1,
            },
            {
                "model_id": "gemini/gemini-3.8-flash",
                "label": "G3.8-Flash",
                "provider": "google",
                "code": "G3.8",
                "reasoning_effort": "low",
                "max_tokens": 1024,
                "priority": 2,
            },
            {
                "model_id": "gpt-6-luna",
                "label": "GPT-6-Luna",
                "provider": "openai",
                "code": "Luna",
                "reasoning_effort": None,
                "max_tokens": 1024,
                "vision_fallback_model": "claude-haiku-5-5",
                "vision_fallback_label": "Haiku-5.5",
                "vision_fallback_code": "Haiku",
                "vision_fallback_max_tokens": 640,
                "priority": 3,
            },
        ],
        "ensemble_provider_priority": ["alibaba", "google", "openai"],
        "ensemble_cutoff_sec": ENSEMBLE_CUTOFF_SEC,
        "riddle_dual_cutoff_sec": 4.25,
        "risky_dual_cutoff_sec": 4.8,
        "zero_result_deadline_sec": 5.05,
        "presolve_timeout_sec": 2.6,
        "wordplay_seeds_model": "gemini/gemini-3.5-flash-lite",
        "wordplay_seeds_max_tokens": 110,
        "wordplay_seeds_timeout_sec": 1.9,
        "factual_2vendor_mode": True,
        "factual_t0_models": ("gemini/gemini-3.5-flash-lite", "gpt-6-luna"),
        "factual_arbiter_model": "gemini/gemini-3.8-flash",
        "joke_hedge_trigger_sec": 3.0,
        "joke_hedge_model": "gpt-6-luna",
        "joke_hedge_reasoning_effort": "low",
        "joke_hedge_max_tokens": 280,
        "arbiter_immediate_risk_prefixes": (
            "emoji_visual_puzzle:",
            "lyric_translation:",
            "lyric_pop:",
            "pop_culture_media:",
            "current_promo_trivia:",
            "niche_local_trivia:",
            "cipher_decode:",
            "riddle_pun:",
            "riddle_state:",
            "riddle_joke:",
            "trick_logic:",
            "exclusion_odd_one_out:",
        ),
        "arbiter_stall_trigger_sec": 2.0,
        "symmetric_stall_backup_sec": 3.0,
        "split_zero_byte_grace_sec": 0.75,
        "split_zero_byte_cap_sec": 4.7,
        "single_zero_byte_release_sec": 4.4,
        "complex_single_zero_byte_release_sec": 4.8,
        "fast_backup_model": "gemini/gemini-3.5-flash-lite",
        "fast_backup_label": "G3.5-Lite",
        "fast_backup_code": "G3.5L",
        "fast_backup_reasoning_effort": None,
        "fast_backup_thinking_budget": 0,
        "fast_backup_max_tokens": 200,
        "fast_backup_trigger_sec": 3.0,
        "thinking_enabled": True,
        "reasoning_effort": "low",
        "max_tokens": 1024,
        "temperature": 0.0,
        "top_p": 1.0,
        "seed": 42,
        "stream": True,
        "image_detail": "high",
        "use_json_schema": USE_JSON_SCHEMA,
        "hard_deadline_sec": PAY_TO_WIN_HARD_DEADLINE_SEC,
        "read_timeout_sec": 5.0,
    },
}
PROFILES = MODEL_PROFILES


def is_colab() -> bool:
    """Return True when running inside a Google Colaboratory runtime."""
    return "google.colab" in sys.modules or bool(os.environ.get("COLAB_RELEASE_TAG"))


def resolve_profile_key(profile_key: str | None = None) -> str:
    """Validate and resolve a quiz profile key into strictly one of MODEL_PROFILES."""
    if profile_key is None or str(profile_key).strip() == "":
        return DEFAULT_PROFILE
    key = str(profile_key).strip()
    if key not in MODEL_PROFILES:
        valid = ", ".join(MODEL_PROFILES.keys())
        raise ValueError(f"Invalid quiz profile: {profile_key!r}. Valid choices only: {valid}")
    return key


def get_profile(profile_key: str | None = None) -> dict[str, Any]:
    """Return a validated profile dictionary (eco_smart or pay_to_win)."""
    return MODEL_PROFILES[resolve_profile_key(profile_key)]


def normalize_search_mode(search_mode: str | None) -> str:
    """Clamp search_mode to one of ('auto', 'always', 'off')."""
    val = (search_mode or DEFAULT_SEARCH_MODE).strip().lower()
    return val if val in SEARCH_MODES else DEFAULT_SEARCH_MODE


def load_api_key(allow_interactive: bool = True) -> str:
    """Resolve SUMOPOD_API_KEY via .env/env -> Colab Secrets -> interactive getpass."""
    load_dotenv(override=False)
    env_key = (os.environ.get("SUMOPOD_API_KEY") or "").strip()
    if env_key:
        return env_key

    try:
        from google.colab import userdata  # type: ignore[import-not-found]

        secret_key = (userdata.get("SUMOPOD_API_KEY") or "").strip()
        if secret_key:
            os.environ["SUMOPOD_API_KEY"] = secret_key
            print("[AUTH] SUMOPOD_API_KEY dimuat dari Colab Secrets.", flush=True)
            return secret_key
    except Exception:
        pass

    if not allow_interactive:
        raise RuntimeError(
            "SUMOPOD_API_KEY not found in environment/.env or Colab Secrets."
        )

    print("[AUTH] SUMOPOD_API_KEY is not set in .env/env/Colab Secrets. Enter it manually:", flush=True)
    entered = getpass("Enter SumoPod API Key: ").strip()
    if not entered:
        raise RuntimeError("SUMOPOD_API_KEY is empty.")
    os.environ["SUMOPOD_API_KEY"] = entered
    return entered


@dataclass(frozen=True)
class LayoutCalibration:
    """Immutable 1080x2400 (9:20) Shopee Kuis 12.12 viewport & sub-block geometry constants."""

    target_width: int = 1080
    target_height: int = 2400
    target_aspect: float = 0.45
    min_aspect: float = 0.38
    max_aspect: float = 0.62
    min_vw: int = 240
    min_vh: int = 560

    # Upper stats & screen-state bands (normalized to Stage-0B pure-app phone viewport)
    active_stats_y0: float = 0.092
    active_stats_y1: float = 0.185
    active_stats_blue_min: float = 0.38
    spectator_blue_max: float = 0.12
    spectator_card_top_min: float = 0.240

    # Card height window (excludes short Ruang Tunggu cards & bottom nav overlay)
    card_scan_y0: float = 0.175
    card_scan_y1: float = 0.840
    card_min_height_frac: float = 0.270
    card_max_height_frac: float = 0.560

    # Post-Quiz Summary (Hasil Akhir) blue card + gold coin + Klaim CTA
    summary_blue_y0: float = 0.215
    summary_blue_y1: float = 0.355
    summary_blue_ratio_min: float = 0.55
    summary_cta_y0: float = 0.525
    summary_cta_y1: float = 0.610
    summary_cta_blue_min: float = 0.40

    # Card-internal vertical bounds (normalized to snapped card height ch)
    active_timer_bottom_ratio: float = 0.176
    spectator_timer_bottom_ratio: float = 0.145
    active_opt_gap_default: float = 0.022
    mask_timer_min: float = 0.085
    mask_timer_max: float = 0.185
    mask_timer_chrome_pad: float = 0.008
    mask_timer_ink_margin: float = 0.012
    question_ink_luma_max: float = 115.0

    # Spectator inner lock pill ("Hanya pemain aktif yang bisa menjawab")
    spec_pill_scan_y0: float = 0.250
    spec_pill_scan_y1: float = 0.440
    spec_pill_min_gap_above_opt: float = 0.004
    spec_pill_height_default: float = 0.075
    spec_pill_top_offset_min: float = 0.110
    spec_pill_top_offset_max: float = 0.055

    # Options A-D grid clamps & pitch
    active_opt_top_min: float = 0.315
    active_opt_top_max: float = 0.400
    active_pitch_default: float = 0.148
    active_pitch_min: float = 0.140
    active_pitch_max: float = 0.155

    spectator_opt_top_min: float = 0.350
    spectator_opt_top_max: float = 0.445
    spectator_pitch_default: float = 0.140
    spectator_pitch_min: float = 0.132
    spectator_pitch_max: float = 0.148

    bottom_d_min: float = 0.945
    bottom_d_max: float = 0.975
    options_gap_pad: float = 0.012


LAYOUT_CALIBRATION = LayoutCalibration()
