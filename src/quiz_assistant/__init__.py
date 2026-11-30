"""Kuis Shopee 12.12 live quiz assistant powered by DeepSeek V4.1 Flash via SumoPod AI."""

__version__ = "7.0.0"

from .config import (
    BACKUP_MODEL,
    DEFAULT_PROFILE,
    DEFAULT_SEARCH_MODE,
    MODEL_PROFILES,
    PRIMARY_MODEL,
    SEARCH_MODES,
    SUMOPOD_BASE_URL,
    SUMOPOD_USER_INFO_URL,
    get_profile,
    is_colab,
    load_api_key,
)

__all__ = [
    "__version__",
    "BACKUP_MODEL",
    "DEFAULT_PROFILE",
    "DEFAULT_SEARCH_MODE",
    "MODEL_PROFILES",
    "PRIMARY_MODEL",
    "SEARCH_MODES",
    "SUMOPOD_BASE_URL",
    "SUMOPOD_USER_INFO_URL",
    "get_profile",
    "is_colab",
    "load_api_key",
]
