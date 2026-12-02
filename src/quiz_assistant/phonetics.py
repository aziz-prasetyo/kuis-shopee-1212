"""Zero-leakage general English-to-Indonesian bilingual phonetic pun matcher."""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Any

_EN_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "your",
        "from",
        "into",
        "that",
        "this",
        "have",
        "been",
        "are",
        "was",
        "were",
        "will",
        "would",
        "could",
        "should",
        "not",
        "but",
        "out",
        "off",
        "all",
        "can",
        "her",
        "his",
        "its",
        "our",
        "you",
        "they",
        "them",
        "their",
        "one",
        "who",
        "what",
        "when",
        "where",
        "why",
        "how",
        "has",
        "had",
        "does",
        "did",
        "too",
        "very",
    }
)


def normalize_english_to_id_phonetic(word: str) -> str:
    """Apply general English-to-Indonesian grapheme-to-phoneme spelling rules."""
    s = re.sub(r"[^a-z]", "", (word or "").lower())
    if not s:
        return ""
    s = re.sub(r"(?:tion|sion)", "syen", s)
    s = re.sub(r"^kn", "n", s)
    s = re.sub(r"^wr", "r", s)
    s = s.replace("wh", "w")
    s = s.replace("ch", "\x01")
    s = s.replace("ph", "f").replace("sh", "sy").replace("th", "t")
    s = s.replace("ck", "k").replace("qu", "k")
    s = re.sub(r"c(?=[eiy])", "s", s)
    s = s.replace("c", "k")
    s = s.replace("\x01", "c")
    s = s.replace("ough", "au").replace("ow", "au").replace("ou", "au")
    s = s.replace("ee", "i").replace("ea", "i").replace("oo", "u")
    s = s.replace("ai", "ei").replace("ay", "ei").replace("oi", "oi").replace("oy", "oi")
    if len(s) >= 4 and s.endswith("e") and s[-2] not in "aeiou":
        s = s[:-1]
    s = re.sub(r"([a-z])\1+", r"\1", s)
    return s


def _normalize_id_option_word(word: str) -> str:
    """Normalize an Indonesian/option token for phonetic comparison."""
    s = re.sub(r"[^a-z]", "", (word or "").lower())
    if not s:
        return ""
    return re.sub(r"([a-z])\1+", r"\1", s)


def find_bilingual_phonetic_pun_scored(
    en_idioms: list[str],
    options: dict[str, str],
    min_ratio: float = 0.85,
) -> dict[str, dict[str, Any]]:
    """Return best phonetic pun match info per option letter A-D for given English idioms."""
    if not en_idioms or not options:
        return {}

    idiom_entries: list[tuple[str, list[str]]] = []
    for raw_idiom in en_idioms:
        clean_idiom = re.sub(r"\s+", " ", str(raw_idiom or "")).strip()
        if not clean_idiom:
            continue
        words = [
            re.sub(r"[^a-z]", "", tok.lower())
            for tok in re.findall(r"[A-Za-z]+", clean_idiom)
        ]
        words = [w for w in words if len(w) >= 3 and w not in _EN_STOPWORDS]
        if words:
            idiom_entries.append((clean_idiom, words))

    if not idiom_entries:
        return {}

    matches: dict[str, dict[str, Any]] = {}
    for ltr in ("A", "B", "C", "D"):
        opt_text = str(options.get(ltr) or "").strip()
        if not opt_text:
            continue
        opt_tokens = [
            re.sub(r"[^a-z]", "", tok.lower())
            for tok in re.findall(r"[A-Za-z]+", opt_text)
        ]
        opt_tokens = [w for w in opt_tokens if len(w) >= 3]
        best_info: dict[str, Any] | None = None
        for clean_idiom, en_words in idiom_entries:
            is_multiword = len(en_words) >= 2
            for en_raw in en_words:
                en_phon = normalize_english_to_id_phonetic(en_raw)
                if len(en_phon) < 3:
                    continue
                for opt_raw in opt_tokens:
                    if en_raw == opt_raw and not is_multiword:
                        continue
                    opt_norm = _normalize_id_option_word(opt_raw)
                    if len(opt_norm) < 3:
                        continue
                    ratio = 1.0 if en_phon == opt_norm else SequenceMatcher(None, en_phon, opt_norm).ratio()
                    if ratio >= min_ratio and (best_info is None or ratio > float(best_info["score"])):
                        best_info = {
                            "score": round(ratio, 4),
                            "desc": f"{opt_raw} ~ '{en_raw}' (/{en_phon}/) in '{clean_idiom}'",
                            "en_word": en_raw,
                            "phon": en_phon,
                            "opt_word": opt_raw,
                            "idiom": clean_idiom,
                        }
        if best_info is not None:
            matches[ltr] = best_info
    return matches


def find_bilingual_phonetic_pun_matches(
    en_idioms: list[str],
    options: dict[str, str],
    min_ratio: float = 0.85,
) -> dict[str, str]:
    """Return formatted phonetic pun matches keyed by option letter A-D."""
    scored = find_bilingual_phonetic_pun_scored(en_idioms, options, min_ratio=min_ratio)
    return {ltr: str(info["desc"]) for ltr, info in scored.items()}
