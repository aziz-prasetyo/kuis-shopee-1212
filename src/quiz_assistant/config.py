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
    "gemini/gemini-3.8-flash": {
        "short": "gemini-3.8-flash",
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": "low",
        "est_in_per_1m": 0.30,
        "est_out_per_1m": 2.50,
    },
    "gpt-6-luna": {
        "short": "gpt-6-luna",
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": "low",
        "est_in_per_1m": 0.25,
        "est_out_per_1m": 2.00,
    },
    "claude-haiku-5-5": {
        "short": "claude-haiku-5-5",
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": "low",
        "est_in_per_1m": 0.80,
        "est_out_per_1m": 4.00,
    },
    "gemini/gemini-3.5-flash-lite": {
        "short": "gemini-3.5-flash-lite",
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": "low",
        "est_in_per_1m": 0.10,
        "est_out_per_1m": 0.40,
    },
    "deepseek-v4.1-flash-1017": {
        "short": "v4.1-flash",
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": True,
        "default_reasoning_effort": "low",
        "est_in_per_1m": 0.15,
        "est_out_per_1m": 0.60,
    },
    "deepseek-v4.1-flash-1017:tencent": {
        "short": "tencent",
        "supports_reasoning_effort": True,
        "supports_thinking_extra_body": True,
        "default_reasoning_effort": "low",
        "est_in_per_1m": 0.15,
        "est_out_per_1m": 0.60,
    },
    "gpt-4.1-mini": {
        "short": "gpt-4.1-mini",
        "supports_reasoning_effort": False,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": None,
        "est_in_per_1m": 0.40,
        "est_out_per_1m": 1.60,
    },
    "gpt-4.1": {
        "short": "gpt-4.1",
        "supports_reasoning_effort": False,
        "supports_thinking_extra_body": False,
        "default_reasoning_effort": None,
        "est_in_per_1m": 2.00,
        "est_out_per_1m": 8.00,
    },
}


def get_model_spec(model_id: str) -> dict[str, Any]:
    """Return capability & pricing metadata for model_id, using safe family heuristics if custom."""
    if model_id in MODEL_SPECS:
        return dict(MODEL_SPECS[model_id])
    low = (model_id or "").lower()
    is_deepseek = "deepseek" in low
    is_non_reasoning = any(x in low for x in ("gpt-4.1", "gpt-4o"))
    short = model_id.split("/")[-1] if model_id else "model"
    return {
        "short": short[:24],
        "supports_reasoning_effort": not is_non_reasoning,
        "supports_thinking_extra_body": is_deepseek,
        "default_reasoning_effort": None if is_non_reasoning else "low",
        "est_in_per_1m": 0.30,
        "est_out_per_1m": 1.50,
    }


ALL_KNOWN_MODELS = tuple(MODEL_SPECS.keys())

CONNECT_TIMEOUT_SEC = 1.2
HARD_DEADLINE_SEC = float(os.getenv("QUIZ_HARD_DEADLINE_SEC", "7.9"))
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
VISION_MIN_LONG_EDGE = 544
VISION_MAX_LONG_EDGE = 1280
USE_JSON_SCHEMA = os.getenv("QUIZ_USE_JSON_SCHEMA", "false").strip().lower() in ("1", "true", "yes")

SEARCH_MODES = ("auto", "always", "off")
DEFAULT_SEARCH_MODE = os.getenv("QUIZ_SEARCH_MODE", "off").strip().lower()
if DEFAULT_SEARCH_MODE not in SEARCH_MODES:
    DEFAULT_SEARCH_MODE = "off"

PROFILE_ALIASES: dict[str, str] = {
    "auto_low_search": "gemini_pro",
    "deepseek_primary": "deepseek_legacy",
    "deep_no_search": "deepseek_legacy",
    "deepseek_deep": "deepseek_legacy",
    "deepseek_fast": "gemini_lite",
    "deepseek_tencent": "deepseek_legacy",
}

DEFAULT_PROFILE = os.getenv("QUIZ_DEFAULT_PROFILE", "gemini_pro")
if DEFAULT_PROFILE in PROFILE_ALIASES:
    DEFAULT_PROFILE = PROFILE_ALIASES[DEFAULT_PROFILE]

MODEL_PROFILES: dict[str, dict[str, Any]] = {
    "gemini_pro": {
        "label": "Gemini 3.8 Flash (Default Primary + GPT-4.1-mini Rescue)",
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
        "read_timeout_sec": 7.55,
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
        "read_timeout_sec": 7.55,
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
        "read_timeout_sec": 7.55,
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
        "read_timeout_sec": 7.55,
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
        "read_timeout_sec": 7.55,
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
        "read_timeout_sec": 7.55,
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
        "read_timeout_sec": 7.55,
    },
}

if DEFAULT_PROFILE not in MODEL_PROFILES:
    DEFAULT_PROFILE = "gemini_pro"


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
