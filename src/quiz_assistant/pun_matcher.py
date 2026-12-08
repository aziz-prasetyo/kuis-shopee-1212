"""Pure-Python cross-lingual (EN -> ID) phonetic pun matcher (< 1ms, $0 LLM cost)."""

from __future__ import annotations

import re

_STOPWORDS: frozenset[str] = frozenset(
    {
        "the",
        "to",
        "of",
        "in",
        "on",
        "at",
        "is",
        "a",
        "an",
        "be",
        "and",
        "or",
        "for",
        "with",
        "from",
        "that",
        "this",
        "are",
        "was",
        "were",
        "has",
        "have",
        "not",
        "but",
        "you",
        "your",
        "who",
        "what",
        "why",
        "how",
        "yang",
        "dan",
        "di",
        "ke",
        "dari",
        "paling",
        "dengan",
        "apa",
        "siapa",
        "mana",
        "itu",
        "ini",
        "atau",
        "tidak",
        "bukan",
        "jangan",
        "ada",
        "bisa",
        "jadi",
        "akan",
        "sudah",
        "belum",
        "sangat",
        "lebih",
        "karena",
        "untuk",
        "pada",
        "dalam",
        "oleh",
        "sebagai",
        "adalah",
        "merupakan",
        "jika",
        "bila",
        "kalau",
        "saat",
        "ketika",
        "suka",
        "selalu",
        "sering",
        "aku",
        "kamu",
        "kau",
        "dia",
        "saya",
        "anda",
        "kita",
        "kami",
        "mereka",
    }
)

_SOFT_VOWEL_PAIRS: frozenset[tuple[str, str]] = frozenset(
    {
        ("o", "u"),
        ("u", "o"),
        ("e", "i"),
        ("i", "e"),
        ("a", "e"),
        ("e", "a"),
    }
)

_SOFT_CONSONANT_PAIRS: frozenset[tuple[str, str]] = frozenset(
    {
        ("p", "b"),
        ("b", "p"),
        ("t", "d"),
        ("d", "t"),
        ("k", "g"),
        ("g", "k"),
        ("f", "v"),
        ("v", "f"),
    }
)


def normalize_en_to_id_phonetic(word: str) -> str:
    """Convert English spelling patterns into Indonesian phonetic spelling."""
    w = re.sub(r"[^a-z]", "", (word or "").strip().lower())
    if not w:
        return ""

    # Preserve Indonesian diphthongs before English vowel rules if already short Indonesian-like
    # Apply English multi-graph -> Indonesian phonetic rules in priority order.
    w = w.replace("igh", "ai")
    w = w.replace("ough", "o")
    w = w.replace("ow", "au")
    w = w.replace("ou", "au")
    w = w.replace("aw", "au")
    w = w.replace("oo", "u")
    w = w.replace("ee", "i")
    w = w.replace("ea", "i")
    # Preserve existing Indonesian "ai" / "oi" while mapping English ay/ey
    w = w.replace("ay", "ei")
    w = w.replace("ey", "i")
    w = w.replace("ph", "f")
    w = w.replace("ck", "k")
    w = w.replace("ch", "c")
    w = w.replace("sh", "s")
    w = w.replace("th", "t")
    w = w.replace("qu", "kw")
    w = w.replace("x", "ks")
    w = re.sub(r"c(?=[aou])", "k", w)
    w = re.sub(r"c(?=[ei])", "s", w)
    w = w.replace("c", "k")
    w = w.replace("y", "i")
    w = w.replace("eu", "e")
    w = w.replace("v", "f")
    w = re.sub(r"tion$", "si", w)
    w = re.sub(r"ive$", "if", w)

    if len(w) > 3 and w.endswith("e") and not w.endswith(("ae", "ie", "oe", "ue")):
        w = w[:-1]

    # Collapse repeated consecutive letters (e.g. ll -> l, ss -> s)
    w = re.sub(r"([a-z])\1+", r"\1", w)
    return w


def _weighted_edit_distance(a: str, b: str) -> float:
    """Compute Levenshtein distance with low cost (0.35) for vowel shifts & consonant voicing."""
    if a == b:
        return 0.0
    la, lb = len(a), len(b)
    if la == 0:
        return float(lb)
    if lb == 0:
        return float(la)

    prev = [float(j) for j in range(lb + 1)]
    for i, ca in enumerate(a, start=1):
        curr = [float(i)] + [0.0] * lb
        for j, cb in enumerate(b, start=1):
            if ca == cb:
                sub_cost = 0.0
            elif (ca, cb) in _SOFT_VOWEL_PAIRS or (ca, cb) in _SOFT_CONSONANT_PAIRS:
                sub_cost = 0.35
            else:
                sub_cost = 1.0
            curr[j] = min(
                prev[j] + 1.0,
                curr[j - 1] + 1.0,
                prev[j - 1] + sub_cost,
            )
        prev = curr
    return prev[lb]


def _phonetic_similarity(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    max_len = max(len(a), len(b))
    dist = _weighted_edit_distance(a, b)
    return max(0.0, 1.0 - (dist / float(max_len)))


def _extract_content_tokens(text: str) -> list[str]:
    tokens = re.findall(r"[a-zA-Z]{3,}", text or "")
    out: list[str] = []
    seen: set[str] = set()
    for raw in tokens:
        low = raw.lower()
        if low in _STOPWORDS or low in seen:
            continue
        seen.add(low)
        out.append(low)
    return out


def _iter_option_parts(opt_text: str) -> list[tuple[str, bool]]:
    """Return (raw_part, is_subword) pairs for full words and prefix/suffix substrings (len >= 3)."""
    words = re.findall(r"[a-zA-Z]{3,}", opt_text or "")
    parts: list[tuple[str, bool]] = []
    seen: set[tuple[str, bool]] = set()
    for w in words:
        wl = w.lower()
        if wl in _STOPWORDS:
            continue
        if (wl, False) not in seen:
            seen.add((wl, False))
            parts.append((wl, False))
        n = len(wl)
        if n >= 5:
            for k in range(3, n):
                pref = wl[:k]
                suff = wl[n - k :]
                if pref not in _STOPWORDS and (pref, True) not in seen:
                    seen.add((pref, True))
                    parts.append((pref, True))
                if suff not in _STOPWORDS and (suff, True) not in seen:
                    seen.add((suff, True))
                    parts.append((suff, True))
    return parts


def scan_phonetic_puns(
    idioms: list[str],
    options: dict[str, str],
    question: str = "",
    *,
    min_score: float = 0.84,
) -> dict[str, dict[str, object]]:
    """Scan model-supplied idioms/slang against options A-D using EN->ID phonetic equivalence."""
    del question  # Reserved for future context weighting; keeps signature clean.
    if not idioms or not options:
        return {}

    hits: dict[str, dict[str, object]] = {}
    for letter in ("A", "B", "C", "D"):
        opt_val = str(options.get(letter) or "").strip()
        if not opt_val:
            continue
        opt_parts = _iter_option_parts(opt_val)
        if not opt_parts:
            continue

        best_hit: dict[str, object] | None = None
        best_score = 0.0

        for raw_idiom in idioms:
            idiom_str = str(raw_idiom or "").strip()
            if not idiom_str:
                continue
            for tok in _extract_content_tokens(idiom_str):
                tok_variants = [tok]
                if len(tok) > 4 and tok.endswith("s") and not tok.endswith("ss"):
                    tok_variants.append(tok[:-1])
                elif len(tok) > 5 and tok.endswith("ing"):
                    tok_variants.append(tok[:-3])
                elif len(tok) > 4 and tok.endswith("ed"):
                    tok_variants.append(tok[:-2])
                for tv in tok_variants:
                    tok_phon = normalize_en_to_id_phonetic(tv)
                    if len(tok_phon) < 3:
                        continue
                    for part_raw, is_sub in opt_parts:
                        part_phon = normalize_en_to_id_phonetic(part_raw)
                        raw_sim = _phonetic_similarity(tv, part_raw)
                        phon_sim = _phonetic_similarity(tok_phon, part_phon)
                        phon_vs_raw = _phonetic_similarity(tok_phon, part_raw)
                        score = max(raw_sim, phon_sim, phon_vs_raw)
                        if is_sub and score < 0.88:
                            continue
                        if score < min_score:
                            continue
                        if score > best_score:
                            if is_sub:
                                m_type = "suffix_pun"
                            elif score >= 0.96:
                                m_type = "exact_phonetic"
                            else:
                                m_type = "near_phonetic"
                            best_score = score
                            best_hit = {
                                "score": round(score, 4),
                                "idiom": idiom_str,
                                "token": tv,
                                "option_part": part_raw,
                                "match_type": m_type,
                            }
        if best_hit is not None:
            hits[letter] = best_hit
    return hits


__all__ = [
    "normalize_en_to_id_phonetic",
    "scan_phonetic_puns",
]
