"""Kuis Shopee 12.12 live quiz assistant powered by SumoPod Multi-Model AI."""

__version__ = "8.0.0"

from .config import (
    BACKUP_MODEL,
    DEFAULT_PROFILE,
    DEFAULT_SEARCH_MODE,
    MODEL_PROFILES,
    MODEL_SPECS,
    PRIMARY_MODEL,
    SEARCH_MODES,
    SUMOPOD_BASE_URL,
    SUMOPOD_USER_INFO_URL,
    get_model_spec,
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
    "MODEL_SPECS",
    "PRIMARY_MODEL",
    "SEARCH_MODES",
    "SUMOPOD_BASE_URL",
    "SUMOPOD_USER_INFO_URL",
    "get_model_spec",
    "get_profile",
    "is_colab",
    "load_api_key",
]
