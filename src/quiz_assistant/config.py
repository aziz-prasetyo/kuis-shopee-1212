"""Configuration, model profiles, and SumoPod API key resolution."""

from __future__ import annotations

import os
import sys
from getpass import getpass
from typing import Any

from dotenv import load_dotenv

SUMOPOD_BASE_URL = os.getenv("SUMOPOD_BASE_URL", "https://ai.sumopod.com/v1").rstrip("/")
SUMOPOD_USER_INFO_URL = os.getenv("SUMOPOD_USER_INFO_URL", "https://ai.sumopod.com/v2/user/info")

PRIMARY_MODEL = "deepseek-v4.1-flash-1017"
BACKUP_MODEL = "deepseek-v4.1-flash-1017:tencent"
ALL_KNOWN_MODELS = (PRIMARY_MODEL, BACKUP_MODEL)

CONNECT_TIMEOUT_SEC = 1.2
HARD_DEADLINE_SEC = float(os.getenv("QUIZ_HARD_DEADLINE_SEC", "7.9"))
FAILOVER_MIN_REMAINING_SEC = 2.2
EMERGENCY_FAILOVER_FAST_LANE_SEC = 2.6
HEDGE_TRIGGER_SEC = 4.3
PRIMARY_HOLD_BUFFER_SEC = 0.35
HEDGE_RESCUE_MAX_TOKENS = 384
TOOL_LOOP_MIN_REMAINING_SEC = 2.2
TRUNCATION_RETRY_MIN_REMAINING_SEC = 2.0
WEB_SEARCH_TIMEOUT_SEC = 1.1
CIRCUIT_BREAKER_COOLDOWN_SEC = 90.0
RATE_LIMIT_COOLDOWN_SEC = 18.0
KEEPALIVE_EXPIRY_SEC = 18.0
CACHE_TTL_SEC = 600.0
VISION_MIN_LONG_EDGE = 544
VISION_MAX_LONG_EDGE = 1280
USE_JSON_SCHEMA = os.getenv("QUIZ_USE_JSON_SCHEMA", "false").strip().lower() in ("1", "true", "yes")

SEARCH_MODES = ("auto", "always", "off")
DEFAULT_SEARCH_MODE = os.getenv("QUIZ_SEARCH_MODE", "auto")
if DEFAULT_SEARCH_MODE not in SEARCH_MODES:
    DEFAULT_SEARCH_MODE = "auto"

PROFILE_ALIASES: dict[str, str] = {
    "deepseek_primary": "auto_low_search",
    "deepseek_deep": "deep_no_search",
}

DEFAULT_PROFILE = os.getenv("QUIZ_DEFAULT_PROFILE", "auto_low_search")
if DEFAULT_PROFILE in PROFILE_ALIASES:
    DEFAULT_PROFILE = PROFILE_ALIASES[DEFAULT_PROFILE]

MODEL_PROFILES: dict[str, dict[str, Any]] = {
    "auto_low_search": {
        "label": "Auto Low-Effort: v4.1-flash (T1+T2: low, search on demand)",
        "primary_model": PRIMARY_MODEL,
        "backup_model": BACKUP_MODEL,
        "thinking_enabled": True,
        "reasoning_effort": "low",
        "max_tokens": 1536,
        "turn2_thinking_enabled": True,
        "turn2_reasoning_effort": "low",
        "turn2_max_tokens": 512,
        "image_detail": "high",
        "use_json_schema": USE_JSON_SCHEMA,
        "hard_deadline_sec": HARD_DEADLINE_SEC,
        "read_timeout_sec": 7.2,
    },
    "deep_no_search": {
        "label": "Deep Logic: v4.1-flash (Reasoning High, No Search)",
        "primary_model": PRIMARY_MODEL,
        "backup_model": BACKUP_MODEL,
        "thinking_enabled": True,
        "reasoning_effort": "high",
        "max_tokens": 2048,
        "turn2_thinking_enabled": True,
        "turn2_reasoning_effort": "high",
        "turn2_max_tokens": 512,
        "force_search_mode": "off",
        "image_detail": "high",
        "use_json_schema": USE_JSON_SCHEMA,
        "hard_deadline_sec": HARD_DEADLINE_SEC,
        "read_timeout_sec": 7.2,
    },
    "deepseek_fast": {
        "label": "Speed: v4.1-flash (Thinking Off / effort=none)",
        "primary_model": PRIMARY_MODEL,
        "backup_model": BACKUP_MODEL,
        "thinking_enabled": False,
        "reasoning_effort": "none",
        "max_tokens": 1024,
        "turn2_thinking_enabled": False,
        "turn2_reasoning_effort": "none",
        "turn2_max_tokens": 512,
        "image_detail": "auto",
        "use_json_schema": USE_JSON_SCHEMA,
        "hard_deadline_sec": min(HARD_DEADLINE_SEC, 7.6),
        "read_timeout_sec": 6.6,
    },
    "deepseek_tencent": {
        "label": "Backup Direct: v4.1-flash:tencent (low effort both turns)",
        "primary_model": BACKUP_MODEL,
        "backup_model": PRIMARY_MODEL,
        "thinking_enabled": True,
        "reasoning_effort": "low",
        "max_tokens": 1536,
        "turn2_thinking_enabled": True,
        "turn2_reasoning_effort": "low",
        "turn2_max_tokens": 512,
        "image_detail": "high",
        "use_json_schema": USE_JSON_SCHEMA,
        "hard_deadline_sec": HARD_DEADLINE_SEC,
        "read_timeout_sec": 7.2,
    },
}

if DEFAULT_PROFILE not in MODEL_PROFILES:
    DEFAULT_PROFILE = "auto_low_search"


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
    return val if val in SEARCH_MODES else "auto"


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
