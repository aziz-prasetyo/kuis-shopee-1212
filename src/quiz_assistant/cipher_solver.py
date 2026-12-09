"""Pure-Python deterministic solver for common quiz word/letter ciphers (<5ms)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

_MORSE_MAP: dict[str, str] = {
    ".-": "A", "-...": "B", "-.-.": "C", "-..": "D", ".": "E",
    "..-.": "F", "--.": "G", "....": "H", "..": "I", ".---": "J",
    "-.-": "K", ".-..": "L", "--": "M", "-.": "N", "---": "O",
    ".--.": "P", "--.-": "Q", ".-.": "R", "...": "S", "-": "T",
    "..-": "U", "...-": "V", ".--": "W", "-..-": "X", "-.--": "Y",
    "--..": "Z", "-----": "0", ".----": "1", "..---": "2", "...--": "3",
    "....-": "4", ".....": "5", "-....": "6", "--...": "7", "---..": "8",
    "----.": "9",
}

_CIPHER_CUE_RE = re.compile(
    r"\b(?:caesar|rot[\s\-]*\d+|atbash|morse|sandi|kode|dekode|enkripsi|a1z26|"
    r"dibalik|kebalikan|akrostik|inisial|huruf\s+(?:pertama|awal|terakhir|akhir)|sisipan|"
    r"geser\s+\d+|terjemahkan)\b",
    re.I,
)
_SHIFT_HINT_RE = re.compile(r"(?:caesar|geser|shift|rot)\s*[:\-+]?\s*([+-]?\d{1,2})\b", re.I)
_PAIR_EXAMPLE_RE = re.compile(
    r"([A-Za-z]{2,20})\s*(?:->|→|=|menjadi|jadi|:)\s*([A-Za-z]{2,20})",
    re.I,
)
_TARGET_QUOTE_RE = re.compile(r'["\u201c\u2018\']([A-Za-z0-9\s.\-]{2,80})["\u201d\u2019\']')


@dataclass(frozen=True)
class CipherResult:
    """Deterministic cipher deduction result injected into LLM prompts."""

    method: str
    decoded_candidates: dict[str, str] = field(default_factory=dict)
    verified_letter: str = ""
    verified_answer: str = ""
    summary: str = ""


def caesar_transform(text: str, shift: int) -> str:
    """Shift ASCII letters by `shift` preserving case and non-alpha chars."""
    out: list[str] = []
    for ch in text:
        if "A" <= ch <= "Z":
            out.append(chr(((ord(ch) - 65 + shift) % 26) + 65))
        elif "a" <= ch <= "z":
            out.append(chr(((ord(ch) - 97 + shift) % 26) + 97))
        else:
            out.append(ch)
    return "".join(out)


def atbash_transform(text: str) -> str:
    """Apply Atbash mirror substitution (A<->Z) preserving case."""
    out: list[str] = []
    for ch in text:
        if "A" <= ch <= "Z":
            out.append(chr(90 - (ord(ch) - 65)))
        elif "a" <= ch <= "z":
            out.append(chr(122 - (ord(ch) - 97)))
        else:
            out.append(ch)
    return "".join(out)


def reverse_transform(text: str, *, per_word: bool = False) -> str:
    """Reverse characters of the full string or each space-delimited word."""
    if not per_word:
        return text[::-1]
    return " ".join(tok[::-1] for tok in text.split())


def decode_a1z26(text: str) -> str:
    """Decode space/dash/dot-delimited 1..26 integers into uppercase A-Z letters."""
    tokens = re.findall(r"\b(\d{1,2})\b", text or "")
    if len(tokens) < 2:
        return ""
    nums = [int(t) for t in tokens]
    if not all(1 <= n <= 26 for n in nums):
        return ""
    return "".join(chr(64 + n) for n in nums)


def decode_morse(text: str, *, allow_keyword_bypass: bool = False) -> str:
    """Decode dot-dash Morse tokens into uppercase alphanumeric text."""
    m = re.search(r"([.\-]{1,6}(?:\s+[.\-]{1,6}|(?:\s*/\s*[.\-]{1,6}))+)", text or "")
    if not m:
        return ""
    raw = m.group(1).replace("/", " / ")
    toks = [t for t in raw.split() if t != "/"]
    if not toks:
        return ""
    if not allow_keyword_bypass:
        multi_sym = sum(1 for t in toks if len(t) >= 2)
        has_dash = any("-" in t for t in toks)
        if len(toks) < 3 or multi_sym < 2 or not has_dash:
            return ""
    words: list[str] = []
    cur: list[str] = []
    for tok in raw.split():
        if tok == "/":
            if cur:
                words.append("".join(cur))
                cur = []
            continue
        ch = _MORSE_MAP.get(tok)
        if not ch:
            return ""
        cur.append(ch)
    if cur:
        words.append("".join(cur))
    return " ".join(w for w in words if w)


def extract_acrostic(text: str, *, last_letter: bool = False) -> str:
    """Join initial (or final) alphabetic letters of each token in `text`."""
    words = re.findall(r"[A-Za-z]+", text or "")
    if len(words) < 3:
        return ""
    return "".join((w[-1] if last_letter else w[0]).upper() for w in words)


def deduce_pair_rule(src: str, dst: str) -> tuple[str, int | None]:
    """Deduce uniform Caesar shift, Atbash, or Reverse rule from `src -> dst`."""
    s_clean = re.sub(r"[^A-Za-z]", "", src).upper()
    d_clean = re.sub(r"[^A-Za-z]", "", dst).upper()
    if len(s_clean) < 2 or len(s_clean) != len(d_clean):
        return "", None
    shifts = {(ord(dc) - ord(sc)) % 26 for sc, dc in zip(s_clean, d_clean)}
    if len(shifts) == 1:
        return "caesar", next(iter(shifts))
    if atbash_transform(s_clean) == d_clean:
        return "atbash", None
    if s_clean[::-1] == d_clean:
        return "reverse", None
    return "", None


def _norm_alnum(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def _match_decoded_to_options(decoded: str, options: dict[str, str] | None) -> tuple[str, str]:
    d_norm = _norm_alnum(decoded)
    if not d_norm or not options:
        return "", ""
    hits: list[tuple[str, str]] = []
    for k in ("A", "B", "C", "D"):
        opt = str(options.get(k) or "").strip()
        if not opt:
            continue
        if _norm_alnum(opt) == d_norm:
            hits.append((k, opt))
    if len(hits) == 1:
        return hits[0]
    return "", ""


def solve_cipher_deterministically(
    question_text: str,
    options: dict[str, str] | None = None,
) -> CipherResult | None:
    """Analyze cipher cues purely deterministically and return verified match or candidate decodings."""
    q = (question_text or "").strip()
    if not q or (not _CIPHER_CUE_RE.search(q) and not decode_morse(q) and not _PAIR_EXAMPLE_RE.search(q)):
        return None

    clean_opts = {
        k: str((options or {}).get(k) or "").strip()
        for k in ("A", "B", "C", "D")
        if (options or {}).get(k)
    }
    candidates: dict[str, str] = {}

    # 1. Morse detection
    has_morse_kw = bool(re.search(r"\b(?:morse|sandi|kode)\b", q, re.I))
    morse_out = decode_morse(q, allow_keyword_bypass=has_morse_kw)
    if morse_out:
        candidates["morse"] = morse_out
        ltr, ans = _match_decoded_to_options(morse_out, clean_opts)
        if ltr:
            return CipherResult(
                method="morse",
                decoded_candidates=candidates,
                verified_letter=ltr,
                verified_answer=ans,
                summary=f"[CIPHER_VERIFIED] morse -> '{morse_out}' = {ltr}. {ans}",
            )

    # 2. A1Z26 numeric code detection
    a1_out = decode_a1z26(q)
    if a1_out and "a1z26" in q.lower() or (a1_out and len(re.findall(r"\b\d{1,2}\b", q)) >= 3 and re.search(r"\b(?:kode|sandi|angka|huruf)\b", q, re.I)):
        candidates["a1z26"] = a1_out
        ltr, ans = _match_decoded_to_options(a1_out, clean_opts)
        if ltr:
            return CipherResult(
                method="a1z26",
                decoded_candidates=candidates,
                verified_letter=ltr,
                verified_answer=ans,
                summary=f"[CIPHER_VERIFIED] a1z26 -> '{a1_out}' = {ltr}. {ans}",
            )

    # 3. Extract example pairs (e.g. "BUMI -> CVNJ") and target tokens
    pairs = _PAIR_EXAMPLE_RE.findall(q)
    pair_tokens_norm = {_norm_alnum(p[0]) for p in pairs} | {_norm_alnum(p[1]) for p in pairs}
    targets: list[str] = [m.strip() for m in _TARGET_QUOTE_RE.findall(q) if _norm_alnum(m) not in pair_tokens_norm]
    for tok in re.findall(r"\b([A-Z]{2,20}(?:\s+[A-Z]{2,20})*)\b", q):
        t_clean = tok.strip()
        if t_clean not in targets and _norm_alnum(t_clean) not in pair_tokens_norm:
            targets.append(t_clean)

    # 4. Pair-deduced rule applied directly to targets
    for src_p, dst_p in pairs:
        rule, shift = deduce_pair_rule(src_p, dst_p)
        if not rule:
            continue
        for tgt in targets:
            if rule == "caesar" and shift is not None:
                # Test both forward shift and inverse shift against A-D options
                for dir_name, eff_shift in ((f"pair_caesar(+{shift})", shift), (f"pair_caesar(-{shift})", -shift)):
                    dec = caesar_transform(tgt, eff_shift)
                    candidates[dir_name] = dec
                    ltr, ans = _match_decoded_to_options(dec, clean_opts)
                    if ltr:
                        return CipherResult(
                            method=dir_name,
                            decoded_candidates=candidates,
                            verified_letter=ltr,
                            verified_answer=ans,
                            summary=f"[CIPHER_VERIFIED] {dir_name}('{tgt}') -> '{dec}' = {ltr}. {ans}",
                        )
            elif rule == "atbash":
                dec = atbash_transform(tgt)
                candidates["pair_atbash"] = dec
                ltr, ans = _match_decoded_to_options(dec, clean_opts)
                if ltr:
                    return CipherResult(
                        method="pair_atbash",
                        decoded_candidates=candidates,
                        verified_letter=ltr,
                        verified_answer=ans,
                        summary=f"[CIPHER_VERIFIED] atbash('{tgt}') -> '{dec}' = {ltr}. {ans}",
                    )
            elif rule == "reverse":
                dec = reverse_transform(tgt)
                candidates["pair_reverse"] = dec
                ltr, ans = _match_decoded_to_options(dec, clean_opts)
                if ltr:
                    return CipherResult(
                        method="pair_reverse",
                        decoded_candidates=candidates,
                        verified_letter=ltr,
                        verified_answer=ans,
                        summary=f"[CIPHER_VERIFIED] reverse('{tgt}') -> '{dec}' = {ltr}. {ans}",
                    )

    # 5. Explicit shift (Caesar / ROT) or Atbash / Reverse / Acrostic
    explicit_shift = _SHIFT_HINT_RE.search(q)
    for tgt in targets[:6]:
        if explicit_shift:
            sh = int(explicit_shift.group(1)) % 26
            for label, s_val in ((f"shift(-{sh})", -sh), (f"shift(+{sh})", sh)):
                dec = caesar_transform(tgt, s_val)
                candidates[label] = dec
                ltr, ans = _match_decoded_to_options(dec, clean_opts)
                if ltr:
                    return CipherResult(
                        method=label,
                        decoded_candidates=candidates,
                        verified_letter=ltr,
                        verified_answer=ans,
                        summary=f"[CIPHER_VERIFIED] {label}('{tgt}') -> '{dec}' = {ltr}. {ans}",
                    )
        for label, dec in (
            ("atbash", atbash_transform(tgt)),
            ("reverse", reverse_transform(tgt)),
            ("reverse_words", reverse_transform(tgt, per_word=True)),
            ("rot13", caesar_transform(tgt, 13)),
        ):
            candidates.setdefault(label, dec)
            ltr, ans = _match_decoded_to_options(dec, clean_opts)
            if ltr:
                return CipherResult(
                    method=label,
                    decoded_candidates=candidates,
                    verified_letter=ltr,
                    verified_answer=ans,
                    summary=f"[CIPHER_VERIFIED] {label}('{tgt}') -> '{dec}' = {ltr}. {ans}",
                )
        # Try matching any option forward-encoded or decoded across Caesar 1..25 if explicit cipher context
        if clean_opts and re.search(r"\b(?:caesar|rot|sandi|geser)\b", q, re.I):
            for sh_try in range(1, 26):
                dec = caesar_transform(tgt, -sh_try)
                ltr, ans = _match_decoded_to_options(dec, clean_opts)
                if ltr:
                    lbl = f"caesar(-{sh_try})"
                    candidates[lbl] = dec
                    return CipherResult(
                        method=lbl,
                        decoded_candidates=candidates,
                        verified_letter=ltr,
                        verified_answer=ans,
                        summary=f"[CIPHER_VERIFIED] {lbl}('{tgt}') -> '{dec}' = {ltr}. {ans}",
                    )

    q_low = q.lower()
    is_acro_last = bool(re.search(r"\bhuruf\s+(?:akhir|terakhir)\b", q_low))
    is_acro_first = bool(re.search(r"\b(?:akrostik|inisial|huruf\s+(?:awal|pertama))\b", q_low))
    if is_acro_first or is_acro_last:
        acro_targets = list(_TARGET_QUOTE_RE.findall(q))
        for t_extra in targets[:6]:
            if t_extra not in acro_targets:
                acro_targets.append(t_extra)
        if not acro_targets:
            m_phrase = re.search(r"\b(?:dari|kata|kalimat|frasa)\s+([A-Za-z][A-Za-z\s\-]{4,70})", q, re.I)
            if m_phrase:
                acro_targets.append(m_phrase.group(1).strip())
        for atgt in acro_targets[:6]:
            acro = extract_acrostic(atgt.strip(), last_letter=is_acro_last)
            if acro:
                lbl_a = "acrostic_last" if is_acro_last else "acrostic_first"
                candidates[lbl_a] = acro
                ltr, ans = _match_decoded_to_options(acro, clean_opts)
                if ltr:
                    return CipherResult(
                        method=lbl_a,
                        decoded_candidates=candidates,
                        verified_letter=ltr,
                        verified_answer=ans,
                        summary=f"[CIPHER_VERIFIED] {lbl_a}('{atgt.strip()}') -> '{acro}' = {ltr}. {ans}",
                    )

    if not candidates:
        return None
    compact = "; ".join(f"{k}={v}" for k, v in list(candidates.items())[:5])
    return CipherResult(
        method="multi_hint",
        decoded_candidates=candidates,
        summary=f"[CIPHER_HINTS] {compact}",
    )
