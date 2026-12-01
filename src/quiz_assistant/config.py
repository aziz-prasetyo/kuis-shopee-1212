"""Configuration, model profiles, and SumoPod API key resolution."""

from __future__ import annotations

import os
import sys
from getpass import getpass
from typing import Any

from dotenv import load_dotenv

SUMOPOD_BASE_URL = os.getenv("SUMOPOD_BASE_URL", "https://ai.sumopod.com/v1").rstrip("/")
SUMOPOD_USER_INFO_URL = os.getenv("SUMOPOD_USER_INFO_URL", "https://ai.sumopod.com/v2/user/info")

PRIMARY_MODEL = "gemini/gemini-3.8-flash"
BACKUP_MODEL = "gpt-4.1-mini"

MODEL_SPECS: dict[str, dict[str, Any]] = {
    "gemini/gemini-3-flash-preview": {
        "short": "gemini-3-flash",
        "provider": "google",
        "provider_code": "G",
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": "low",
        "est_in_per_1m": 0.15,
        "est_out_per_1m": 0.60,
    },
    "gemini/gemini-4-argon": {
        "short": "gemini-4-argon",
        "provider": "google",
        "provider_code": "G",
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": "low",
        "est_in_per_1m": 0.30,
        "est_out_per_1m": 2.50,
    },
    "gemini/gemini-3.5-flash": {
        "short": "gemini-3.5-flash",
        "provider": "google",
        "provider_code": "G",
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": "low",
        "est_in_per_1m": 0.15,
        "est_out_per_1m": 0.60,
    },
    "gemini/gemini-3.8-flash": {
        "short": "gemini-3.8-flash",
        "provider": "google",
        "provider_code": "G",
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": "low",
        "est_in_per_1m": 0.30,
        "est_out_per_1m": 2.50,
    },
    "gemini/gemini-3.5-flash-lite": {
        "short": "gemini-3.5-flash-lite",
        "provider": "google",
        "provider_code": "G",
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": "low",
        "est_in_per_1m": 0.10,
        "est_out_per_1m": 0.40,
    },
    "claude-sonnet-5-5": {
        "short": "claude-sonnet-5-5",
        "provider": "anthropic",
        "provider_code": "C",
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
        "supports_json_object": False,
        "supports_json_schema": False,
        "supports_reasoning_effort": False,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": None,
        "est_in_per_1m": 0.80,
        "est_out_per_1m": 4.00,
    },
    "claude-haiku-5-5": {
        "short": "claude-haiku-5-5",
        "provider": "anthropic",
        "provider_code": "C",
        "supports_json_object": False,
        "supports_json_schema": False,
        "supports_reasoning_effort": False,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": None,
        "est_in_per_1m": 0.80,
        "est_out_per_1m": 4.00,
    },
    "gpt-5.4": {
        "short": "gpt-5.4",
        "provider": "openai",
        "provider_code": "O",
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": "none",
        "est_in_per_1m": 2.50,
        "est_out_per_1m": 10.00,
    },
    "gpt-5.4-mini": {
        "short": "gpt-5.4-mini",
        "provider": "openai",
        "provider_code": "O",
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": "none",
        "est_in_per_1m": 0.30,
        "est_out_per_1m": 1.20,
    },
    "gpt-4o": {
        "short": "gpt-4o",
        "provider": "openai",
        "provider_code": "O",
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
        "provider": "openai",
        "provider_code": "O",
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": "low",
        "est_in_per_1m": 0.25,
        "est_out_per_1m": 2.00,
    },
    "gpt-4.1-mini": {
        "short": "gpt-4.1-mini",
        "provider": "openai",
        "provider_code": "O",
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
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": False,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": None,
        "est_in_per_1m": 2.00,
        "est_out_per_1m": 8.00,
    },
    "deepseek-v4.1-flash-1017": {
        "short": "v4.1-flash",
        "provider": "deepseek",
        "provider_code": "D",
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": True,
        "default_reasoning_effort": "low",
        "est_in_per_1m": 0.15,
        "est_out_per_1m": 0.60,
    },
    "deepseek-v4.1-flash-1017:tencent": {
        "short": "tencent",
        "provider": "deepseek",
        "provider_code": "D",
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": True,
        "default_reasoning_effort": "low",
        "est_in_per_1m": 0.15,
        "est_out_per_1m": 0.60,
    },
    "qwen4-max": {
        "short": "qwen4-max",
        "provider": "alibaba",
        "provider_code": "Q",
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": None,
        "default_max_tokens": 768,
        "min_max_tokens": 0,
        "est_in_per_1m": 0.40,
        "est_out_per_1m": 1.60,
    },
    "seed-2-0-pro": {
        "short": "seed-2-0-pro",
        "provider": "bytedance",
        "provider_code": "S",
        "supports_json_object": True,
        "supports_json_schema": True,
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": None,
        "default_max_tokens": 768,
        "min_max_tokens": 0,
        "est_in_per_1m": 0.40,
        "est_out_per_1m": 1.60,
    },
    "kimi-k3": {
        "short": "kimi-k3",
        "provider": "moonshot",
        "provider_code": "K",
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
    """Return capability & pricing metadata for model_id, using safe family heuristics if custom."""
    if model_id in MODEL_SPECS:
        return dict(MODEL_SPECS[model_id])
    low = (model_id or "").lower()
    is_anthropic = ("claude" in low) or ("anthropic" in low)
    is_deepseek = "deepseek" in low
    is_gemini = "gemini" in low
    is_qwen = "qwen" in low
    is_bytedance = ("seed" in low) or ("doubao" in low) or ("bytedance" in low)
    is_moonshot = ("kimi" in low) or ("moonshot" in low)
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
    }[provider]
    supports_effort = not (is_anthropic or is_openai_non_reasoning)
    if not supports_effort:
        default_effort: str | None = None
    elif is_gpt5:
        default_effort = "none"
    elif is_qwen or is_bytedance or is_moonshot:
        default_effort = None
    else:
        default_effort = "low"
    short = model_id.split("/")[-1] if model_id else "model"
    is_claude_sonnet = is_anthropic and ("sonnet" in low)
    default_max_tok = 1024 if (is_claude_sonnet or is_moonshot) else (768 if supports_effort else 320)
    min_max_tok = 1024 if is_claude_sonnet else 0
    return {
        "short": short[:24],
        "provider": provider,
        "provider_code": provider_code,
        "supports_json_object": not is_anthropic,
        "supports_json_schema": not is_anthropic,
        "supports_reasoning_effort": supports_effort,
        "supports_thinking_extra_body": is_deepseek,
        "default_reasoning_effort": default_effort,
        "default_max_tokens": default_max_tok,
        "min_max_tokens": min_max_tok,
        "est_in_per_1m": 0.30,
        "est_out_per_1m": 1.50,
    }


ALL_KNOWN_MODELS = tuple(MODEL_SPECS.keys())

CONNECT_TIMEOUT_SEC = 1.2
HARD_DEADLINE_SEC = float(os.getenv("QUIZ_HARD_DEADLINE_SEC", "7.4"))
PAY_TO_WIN_HARD_DEADLINE_SEC = float(os.getenv("QUIZ_PAY_TO_WIN_HARD_DEADLINE_SEC", "7.7"))
ENSEMBLE_CUTOFF_SEC = float(os.getenv("QUIZ_ENSEMBLE_CUTOFF_SEC", "6.8"))
DEEP_CUTOFF_SEC = float(os.getenv("QUIZ_DEEP_CUTOFF_SEC", "6.5"))
FAILOVER_MIN_REMAINING_SEC = 2.2
EMERGENCY_FAILOVER_FAST_LANE_SEC = 2.6
HEDGE_TRIGGER_SEC = 3.5
PRIMARY_HOLD_BUFFER_SEC = 0.35
HEDGE_RESCUE_MAX_TOKENS = 512
TOOL_LOOP_MIN_REMAINING_SEC = 2.2
TRUNCATION_RETRY_MIN_REMAINING_SEC = 2.0
WEB_SEARCH_TIMEOUT_SEC = 1.25
CIRCUIT_BREAKER_COOLDOWN_SEC = 90.0
RATE_LIMIT_COOLDOWN_SEC = 18.0
KEEPALIVE_EXPIRY_SEC = 18.0
CACHE_TTL_SEC = 600.0
VISION_MIN_LONG_EDGE = 720
VISION_MAX_LONG_EDGE = 1280
VISION_MIN_WIDTH = 680
USE_JSON_SCHEMA = os.getenv("QUIZ_USE_JSON_SCHEMA", "false").strip().lower() in ("1", "true", "yes")

SEARCH_MODES = ("auto", "always", "off")
DEFAULT_SEARCH_MODE = os.getenv("QUIZ_SEARCH_MODE", "off").strip().lower()
if DEFAULT_SEARCH_MODE not in SEARCH_MODES:
    DEFAULT_SEARCH_MODE = "off"

PROFILE_ALIASES: dict[str, str] = {
    "auto_low_search": "smart_dual",
    "deepseek_primary": "deepseek_legacy",
    "deep_no_search": "deepseek_legacy",
    "deepseek_deep": "deepseek_legacy",
    "deepseek_fast": "gemini_lite",
    "deepseek_tencent": "deepseek_legacy",
}

DEFAULT_PROFILE = os.getenv("QUIZ_DEFAULT_PROFILE", "pay_to_win")
if DEFAULT_PROFILE in PROFILE_ALIASES:
    DEFAULT_PROFILE = PROFILE_ALIASES[DEFAULT_PROFILE]

MODEL_PROFILES: dict[str, dict[str, Any]] = {
    "pay_to_win": {
        "label": "Pay-to-Win Tri-Ensemble (Gemini 4 Argon + 3.5 Flash + GPT-4o)",
        "routing": "tri_ensemble",
        "primary_model": "gemini/gemini-4-argon",
        "backup_model": "gpt-4o",
        "ensemble_models": [
            {
                "model_id": "gemini/gemini-4-argon",
                "label": "G4-Argon",
                "provider": "google",
                "code": "G4",
                "reasoning_effort": "low",
                "max_tokens": 1024,
                "priority": 1,
            },
            {
                "model_id": "gemini/gemini-3.5-flash",
                "label": "G3.5-Flash",
                "provider": "google",
                "code": "G3.5",
                "reasoning_effort": "low",
                "max_tokens": 768,
                "priority": 2,
            },
            {
                "model_id": "gpt-4o",
                "label": "GPT-4o",
                "provider": "openai",
                "code": "4o",
                "reasoning_effort": None,
                "max_tokens": 320,
                "priority": 3,
            },
        ],
        "ensemble_provider_priority": ["google", "openai", "anthropic"],
        "ensemble_cutoff_sec": ENSEMBLE_CUTOFF_SEC,
        "thinking_enabled": True,
        "reasoning_effort": "low",
        "max_tokens": 1024,
        "stream": True,
        "image_detail": "high",
        "use_json_schema": USE_JSON_SCHEMA,
        "hard_deadline_sec": PAY_TO_WIN_HARD_DEADLINE_SEC,
        "read_timeout_sec": 7.5,
    },
    "smart_dual": {
        "label": "Smart-Dual (GPT-4.1-mini Fast + Gemini 3.8 Deep)",
        "routing": "smart_dual",
        "primary_model": "gpt-4.1-mini",
        "deep_model": "gemini/gemini-3.8-flash",
        "fast_hedge_model": "gemini/gemini-3.5-flash-lite",
        "backup_model": "gemini/gemini-3.8-flash",
        "thinking_enabled": False,
        "reasoning_effort": None,
        "max_tokens": 256,
        "fast_max_tokens": 256,
        "deep_max_tokens": 768,
        "deep_thinking_enabled": True,
        "deep_reasoning_effort": "low",
        "turn2_thinking_enabled": False,
        "turn2_reasoning_effort": None,
        "turn2_max_tokens": 256,
        "fast_hedge_after_sec": 3.2,
        "escalate_min_remaining_sec": 4.0,
        "deep_cutoff_sec": DEEP_CUTOFF_SEC,
        "primary_hold_buffer_sec": PRIMARY_HOLD_BUFFER_SEC,
        "stream": True,
        "image_detail": "high",
        "use_json_schema": USE_JSON_SCHEMA,
        "hard_deadline_sec": HARD_DEADLINE_SEC,
        "read_timeout_sec": 7.0,
    },
    "gemini_pro": {
        "label": "Gemini 3.8 Flash (Primary + GPT-4.1-mini Rescue)",
        "primary_model": "gemini/gemini-3.8-flash",
        "backup_model": BACKUP_MODEL,
        "thinking_enabled": True,
        "reasoning_effort": "low",
        "max_tokens": 1536,
        "turn2_thinking_enabled": True,
        "turn2_reasoning_effort": "low",
        "turn2_max_tokens": 512,
        "stream": True,
        "image_detail": "high",
        "use_json_schema": USE_JSON_SCHEMA,
        "hard_deadline_sec": HARD_DEADLINE_SEC,
        "read_timeout_sec": 7.0,
    },
    "gpt41_mini_fast": {
        "label": "GPT-4.1-mini (Ultra-Fast + Gemini Flash-Lite Rescue)",
        "primary_model": "gpt-4.1-mini",
        "backup_model": "gemini/gemini-3.5-flash-lite",
        "thinking_enabled": False,
        "reasoning_effort": None,
        "max_tokens": 512,
        "turn2_thinking_enabled": False,
        "turn2_reasoning_effort": None,
        "turn2_max_tokens": 384,
        "stream": True,
        "image_detail": "high",
        "use_json_schema": USE_JSON_SCHEMA,
        "hard_deadline_sec": HARD_DEADLINE_SEC,
        "read_timeout_sec": 7.0,
    },
    "gpt41_pro": {
        "label": "GPT-4.1 Flagship (Non-Reasoning + GPT-4.1-mini Rescue)",
        "primary_model": "gpt-4.1",
        "backup_model": BACKUP_MODEL,
        "thinking_enabled": False,
        "reasoning_effort": None,
        "max_tokens": 512,
        "turn2_thinking_enabled": False,
        "turn2_reasoning_effort": None,
        "turn2_max_tokens": 384,
        "stream": True,
        "image_detail": "high",
        "use_json_schema": USE_JSON_SCHEMA,
        "hard_deadline_sec": HARD_DEADLINE_SEC,
        "read_timeout_sec": 7.0,
    },
    "gpt6_fast": {
        "label": "GPT-6 Luna (Fast Primary + GPT-4.1-mini Rescue)",
        "primary_model": "gpt-6-luna",
        "backup_model": BACKUP_MODEL,
        "thinking_enabled": True,
        "reasoning_effort": "low",
        "max_tokens": 1536,
        "turn2_thinking_enabled": True,
        "turn2_reasoning_effort": "low",
        "turn2_max_tokens": 512,
        "stream": True,
        "image_detail": "high",
        "use_json_schema": USE_JSON_SCHEMA,
        "hard_deadline_sec": HARD_DEADLINE_SEC,
        "read_timeout_sec": 7.0,
    },
    "haiku_balanced": {
        "label": "Claude Haiku 5.5 (Balanced + GPT-4.1-mini Rescue)",
        "primary_model": "claude-haiku-5-5",
        "backup_model": BACKUP_MODEL,
        "thinking_enabled": True,
        "reasoning_effort": "low",
        "max_tokens": 1536,
        "turn2_thinking_enabled": True,
        "turn2_reasoning_effort": "low",
        "turn2_max_tokens": 512,
        "stream": True,
        "image_detail": "high",
        "use_json_schema": USE_JSON_SCHEMA,
        "hard_deadline_sec": HARD_DEADLINE_SEC,
        "read_timeout_sec": 7.0,
    },
    "gemini_lite": {
        "label": "Gemini 3.5 Flash-Lite (Ultra-Fast + GPT-4.1-mini Rescue)",
        "primary_model": "gemini/gemini-3.5-flash-lite",
        "backup_model": BACKUP_MODEL,
        "thinking_enabled": True,
        "reasoning_effort": "low",
        "max_tokens": 1024,
        "turn2_thinking_enabled": True,
        "turn2_reasoning_effort": "low",
        "turn2_max_tokens": 512,
        "stream": True,
        "image_detail": "high",
        "use_json_schema": USE_JSON_SCHEMA,
        "hard_deadline_sec": HARD_DEADLINE_SEC,
        "read_timeout_sec": 7.0,
    },
    "deepseek_legacy": {
        "label": "DeepSeek V4.1 Flash (Legacy + GPT-4.1-mini Rescue)",
        "primary_model": "deepseek-v4.1-flash-1017",
        "backup_model": BACKUP_MODEL,
        "thinking_enabled": True,
        "reasoning_effort": "low",
        "max_tokens": 1536,
        "turn2_thinking_enabled": True,
        "turn2_reasoning_effort": "low",
        "turn2_max_tokens": 512,
        "stream": True,
        "image_detail": "high",
        "use_json_schema": USE_JSON_SCHEMA,
        "hard_deadline_sec": HARD_DEADLINE_SEC,
        "read_timeout_sec": 7.0,
    },
}

if DEFAULT_PROFILE not in MODEL_PROFILES:
    DEFAULT_PROFILE = "pay_to_win"


def is_colab() -> bool:
    """Return True when running inside a Google Colaboratory runtime."""
    return "google.colab" in sys.modules or bool(os.environ.get("COLAB_RELEASE_TAG"))


def resolve_profile_key(profile_key: str | None = None) -> str:
    """Resolve profile keys and legacy aliases into a valid MODEL_PROFILES key."""
    if not profile_key:
        return DEFAULT_PROFILE
    mapped = PROFILE_ALIASES.get(profile_key, profile_key)
    return mapped if mapped in MODEL_PROFILES else DEFAULT_PROFILE


def get_profile(profile_key: str | None = None) -> dict[str, Any]:
    """Return a profile dictionary, resolving aliases and falling back to DEFAULT_PROFILE."""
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
            "SUMOPOD_API_KEY tidak ditemukan di environment/.env atau Colab Secrets."
        )

    print("[AUTH] SUMOPOD_API_KEY belum aktif di .env/env/Colab Secrets. Masukkan manual:", flush=True)
    entered = getpass("Masukkan SumoPod API Key: ").strip()
    if not entered:
        raise RuntimeError("SUMOPOD_API_KEY kosong.")
    os.environ["SUMOPOD_API_KEY"] = entered
    return entered
