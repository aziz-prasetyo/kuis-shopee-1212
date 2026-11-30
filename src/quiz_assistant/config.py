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
HARD_DEADLINE_SEC = float(os.getenv("QUIZ_HARD_DEADLINE_SEC", "7.6"))
FAILOVER_MIN_REMAINING_SEC = 2.2
TOOL_LOOP_MIN_REMAINING_SEC = 2.2
TRUNCATION_RETRY_MIN_REMAINING_SEC = 2.0
WEB_SEARCH_TIMEOUT_SEC = 1.25
CIRCUIT_BREAKER_COOLDOWN_SEC = 90.0
RATE_LIMIT_COOLDOWN_SEC = 18.0
KEEPALIVE_EXPIRY_SEC = 18.0
CACHE_TTL_SEC = 600.0
USE_JSON_SCHEMA = os.getenv("QUIZ_USE_JSON_SCHEMA", "false").strip().lower() in ("1", "true", "yes")

SEARCH_MODES = ("auto", "always", "off")
DEFAULT_SEARCH_MODE = os.getenv("QUIZ_SEARCH_MODE", "auto")
if DEFAULT_SEARCH_MODE not in SEARCH_MODES:
    DEFAULT_SEARCH_MODE = "auto"

DEFAULT_PROFILE = os.getenv("QUIZ_DEFAULT_PROFILE", "deepseek_primary")

MODEL_PROFILES: dict[str, dict[str, Any]] = {
    "deepseek_primary": {
        "label": "Primary: deepseek-v4.1-flash-1017 (Auto Failover :tencent)",
        "primary_model": PRIMARY_MODEL,
        "backup_model": BACKUP_MODEL,
        "thinking_enabled": True,
        "reasoning_effort": "low",
        "max_tokens": 2048,
        "image_detail": "high",
        "use_json_schema": USE_JSON_SCHEMA,
        "hard_deadline_sec": HARD_DEADLINE_SEC,
        "read_timeout_sec": 6.8,
    },
    "deepseek_fast": {
        "label": "Speed: deepseek-v4.1-flash-1017 (Thinking Off)",
        "primary_model": PRIMARY_MODEL,
        "backup_model": BACKUP_MODEL,
        "thinking_enabled": False,
        "reasoning_effort": None,
        "max_tokens": 2048,
        "image_detail": "auto",
        "use_json_schema": USE_JSON_SCHEMA,
        "hard_deadline_sec": min(HARD_DEADLINE_SEC, 7.4),
        "read_timeout_sec": 6.4,
    },
    "deepseek_deep": {
        "label": "Deep: deepseek-v4.1-flash-1017 (Reasoning High)",
        "primary_model": PRIMARY_MODEL,
        "backup_model": BACKUP_MODEL,
        "thinking_enabled": True,
        "reasoning_effort": "high",
        "max_tokens": 2048,
        "image_detail": "high",
        "use_json_schema": USE_JSON_SCHEMA,
        "hard_deadline_sec": HARD_DEADLINE_SEC,
        "read_timeout_sec": 6.8,
    },
    "deepseek_tencent": {
        "label": "Backup Direct: deepseek-v4.1-flash-1017:tencent",
        "primary_model": BACKUP_MODEL,
        "backup_model": PRIMARY_MODEL,
        "thinking_enabled": True,
        "reasoning_effort": "low",
        "max_tokens": 2048,
        "image_detail": "high",
        "use_json_schema": USE_JSON_SCHEMA,
        "hard_deadline_sec": HARD_DEADLINE_SEC,
        "read_timeout_sec": 6.8,
    },
}

if DEFAULT_PROFILE not in MODEL_PROFILES:
    DEFAULT_PROFILE = "deepseek_primary"


def is_colab() -> bool:
    """Return True when running inside a Google Colaboratory runtime."""
    return "google.colab" in sys.modules or bool(os.environ.get("COLAB_RELEASE_TAG"))


def get_profile(profile_key: str | None = None) -> dict[str, Any]:
    """Return a profile dictionary, falling back to DEFAULT_PROFILE."""
    if profile_key and profile_key in MODEL_PROFILES:
        return MODEL_PROFILES[profile_key]
    return MODEL_PROFILES[DEFAULT_PROFILE]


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
