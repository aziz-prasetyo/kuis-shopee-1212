"""Pure-Python deterministic math word-problem verifier (< 2ms, $0 LLM cost)."""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class MathVerificationResult:
    """Structured result of deterministic math verification."""

    archetype: str
    formula: str
    value: float
    matched_letter: str
    matched_option: str
    summary: str


def _parse_id_number(raw: str) -> float | None:
    """Parse Indonesian/English numeric literals including dot thousands & comma decimals."""
    s = re.sub(r"[^\d.,\-]", "", (raw or "").strip())
    if not s:
        return None
    # e.g. 12.000 or 1.250.000 -> thousands separator dots
    if re.fullmatch(r"-?\d{1,3}(?:\.\d{3})+", s):
        s = s.replace(".", "")
    elif "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        parts = s.split(",")
        if len(parts) == 2 and len(parts[1]) == 3 and len(parts[0]) <= 3:
            s = s.replace(",", "")
        else:
            s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _fmt_num(val: float) -> str:
    if abs(val - round(val)) < 1e-6:
        return str(int(round(val)))
    return f"{val:.4f}".rstrip("0").rstrip(".")


def _unit_scale_meters(unit: str) -> float:
    u = (unit or "").strip().lower()
    if u in ("km", "kilometer"):
        return 1000.0
    if u in ("cm", "sentimeter", "centimeter"):
        return 0.01
    return 1.0


def _solve_fencepost(q: str) -> tuple[str, float] | None:
    ql = q.lower()
    if not re.search(r"\b(?:setiap|tiap|jarak)\b", ql):
        return None
    if not re.search(r"\b(?:sepanjang|panjang|keliling|melingkar|sekeliling|jalan|taman|pagar|tiang|pohon|lampu)\b", ql):
        return None

    m_total = re.search(
        r"(?:sepanjang|panjang(?:nya)?|keliling(?:nya)?|sekeliling)\s+(?:jalan|taman|pagar|lingkaran|lintasan|ruas|)\s*(\d+(?:[.,]\d+)?)\s*(km|kilometer|m|meter|cm|sentimeter)?\b",
        ql,
    )
    m_step = re.search(
        r"(?:setiap|tiap|berjarak|jarak(?:nya)?)\s+(?:jarak\s+)?(\d+(?:[.,]\d+)?)\s*(km|kilometer|m|meter|cm|sentimeter)?\b",
        ql,
    )
    if not m_total or not m_step:
        return None

    total_raw = _parse_id_number(m_total.group(1))
    step_raw = _parse_id_number(m_step.group(1))
    if total_raw is None or step_raw is None or step_raw <= 0:
        return None

    total_m = total_raw * _unit_scale_meters(m_total.group(2) or m_step.group(2) or "m")
    step_m = step_raw * _unit_scale_meters(m_step.group(2) or m_total.group(2) or "m")
    if step_m <= 0 or total_m < step_m:
        return None

    intervals = total_m / step_m
    if abs(intervals - round(intervals)) > 1e-4:
        return None
    n_int = int(round(intervals))

    if re.search(r"\b(?:melingkar|sekeliling|keliling|lingkaran|tertutup)\b", ql):
        return f"{_fmt_num(total_m)} / {_fmt_num(step_m)}", float(n_int)
    if re.search(r"\b(?:tanpa\s+(?:kedua\s+)?ujung|tidak\s+termasuk\s+(?:kedua\s+)?ujung)\b", ql):
        return f"{_fmt_num(total_m)} / {_fmt_num(step_m)} - 1", float(max(0, n_int - 1))
    if re.search(
        r"\b(?:termasuk\s+(?:kedua\s+)?ujung|kedua\s+ujung|dari\s+ujung\s+ke\s+ujung|awal\s+(?:sampai|hingga)\s+akhir|di\s+kedua\s+ujung)\b",
        ql,
    ):
        return f"{_fmt_num(total_m)} / {_fmt_num(step_m)} + 1", float(n_int + 1)
    # Default standard Indonesian tree/lamp-post fencepost along a straight line
    return f"{_fmt_num(total_m)} / {_fmt_num(step_m)} + 1", float(n_int + 1)


def _solve_linear_mixture(q: str) -> tuple[str, float] | None:
    ql = q.lower()
    # Look for total count N, two unit values (Rp or numeric), and total value T
    m_n = re.search(
        r"\b(?:total(?:nya)?|sebanyak|ada|memiliki|membeli|jumlah(?:nya)?)\s+(\d+)\s+"
        r"(?:buah|lembar|keping|koin|ekor|tiket|karcis|kendaraan|botol|kotak|paket|biji|unit|mobil|motor)\b",
        ql,
    )
    if not m_n:
        m_n = re.search(
            r"\b(\d+)\s+(?:lembar|keping|koin|tiket|karcis|kendaraan)\b",
            ql,
        )
    if not m_n:
        return None
    n_total = _parse_id_number(m_n.group(1))
    if n_total is None or n_total <= 1 or abs(n_total - round(n_total)) > 1e-6:
        return None
    n_int = int(round(n_total))

    # Extract currency/unit amounts
    money_matches = re.findall(
        r"(?:rp\.?\s*)(\d+(?:[.,]\d+)?)(?:\s*(ribu|rb|juta|jt))?",
        ql,
    )
    vals: list[float] = []
    for num_s, mult_s in money_matches:
        v = _parse_id_number(num_s)
        if v is None:
            continue
        if mult_s in ("ribu", "rb"):
            v *= 1000.0
        elif mult_s in ("juta", "jt"):
            v *= 1_000_000.0
        vals.append(v)

    # Also support non-Rp systems like wheels (e.g. 2 roda, 4 roda, total 36 roda) or points
    if len(vals) < 3:
        wheel_matches = re.findall(r"(\d+)\s*(?:roda|kaki|poin|skor|kursi|penumpang)\b", ql)
        if len(wheel_matches) >= 3:
            vals = [float(_parse_id_number(x) or 0.0) for x in wheel_matches]

    if len(vals) < 3:
        return None

    # Typically the largest number is total T and the other two are unit values a, b
    sorted_v = sorted(vals)
    t_total = sorted_v[-1]
    a, b = sorted_v[0], sorted_v[1]
    if abs(a - b) < 1e-6 or a <= 0 or b <= 0:
        return None

    # Solve x*a + y*b = T with x + y = N  =>  x = (T - b*N) / (a - b)
    # Since a < b, (b*N - T) / (b - a) = x_small, y_large = N - x_small
    num_x = b * n_int - t_total
    den = b - a
    if den == 0:
        return None
    x_f = num_x / den
    if abs(x_f - round(x_f)) > 1e-4:
        return None
    x_small = int(round(x_f))
    y_large = n_int - x_small
    if x_small < 0 or y_large < 0:
        return None
    if abs((x_small * a + y_large * b) - t_total) > 1e-3:
        return None

    # Determine which variable the question asks for (tail after '?')
    tail = ql.split("?")[-2] if "?" in ql else ql[-100:]
    asks_small = bool(
        re.search(rf"\b{_fmt_num(a)}\b|mobil|motor", tail)
        and (
            re.search(rf"\b{_fmt_num(a)}\b", tail)
            or (a == 2 and "motor" in tail)
            or (a < b and "lebih kecil" in tail)
        )
    )
    asks_large = bool(
        re.search(rf"\b{_fmt_num(b)}\b", tail)
        or (b == 4 and "mobil" in tail)
        or (b > a and "lebih besar" in tail)
    )
    if asks_large and not asks_small:
        return f"({int(t_total)} - {int(a)}*{n_int}) / ({int(b)} - {int(a)})", float(y_large)
    if asks_small and not asks_large:
        return f"({int(b)}*{n_int} - {int(t_total)}) / ({int(b)} - {int(a)})", float(x_small)
    return f"{n_int} items ({int(x_small)}@{int(a)}, {int(y_large)}@{int(b)})", float(y_large)


_WORD_FRAC_MAP: dict[str, float] = {
    "setengah": 0.5,
    "separuh": 0.5,
    "sepertiga": 1.0 / 3.0,
    "seperempat": 0.25,
    "seperlima": 0.2,
}


def _solve_sequential_fraction(q: str) -> tuple[str, float] | None:
    """Solve sequential fraction-of-remainder or additive fraction word problems."""
    ql = (q or "").lower()
    frac_hits: list[tuple[int, float, str]] = []
    for m_f in re.finditer(r"(\d+)\s*/\s*(\d+)", ql):
        num = float(int(m_f.group(1)))
        den = float(int(m_f.group(2)))
        if den > 0 and 0.0 < num / den < 1.0:
            frac_hits.append((m_f.start(), num / den, f"{int(num)}/{int(den)}"))
    for m_w in re.finditer(r"\b(setengah|separuh|sepertiga|seperempat|seperlima)\b", ql):
        w_val = _WORD_FRAC_MAP[m_w.group(1)]
        frac_hits.append((m_w.start(), w_val, m_w.group(1)))
    if not frac_hits:
        return None
    frac_hits.sort(key=lambda t: t[0])

    ql_no_frac = re.sub(r"\b\d+\s*/\s*\d+\b", " ", ql)
    totals = [
        _parse_id_number(tok)
        for tok in re.findall(r"\b\d+(?:[.,]\d+)*\b", ql_no_frac)
    ]
    totals_clean = [t for t in totals if t is not None and t >= 2.0]
    if not totals_clean:
        return None
    total = totals_clean[0]

    asks_remain = bool(
        re.search(r"\b(?:sisa|sisanya|tersisa|belum|tertinggal|akhir)\b", ql)
    )
    if not asks_remain and len(frac_hits) < 2:
        return None

    has_dari_sisa = bool(re.search(r"\b(?:dari\s+sisa|sisanya)\b", ql))
    if has_dari_sisa:
        rem = total
        factors: list[str] = [_fmt_num(total)]
        for _, f_val, f_lbl in frac_hits:
            rem *= (1.0 - f_val)
            factors.append(f"(1 - {f_lbl})")
        return " * ".join(factors), rem
    frac_sum = sum(f_val for _, f_val, _ in frac_hits)
    if frac_sum >= 1.0:
        return None
    rem = total * (1.0 - frac_sum)
    sum_lbl = " + ".join(lbl for _, _, lbl in frac_hits)
    return f"{_fmt_num(total)} * (1 - ({sum_lbl}))", rem


def _solve_percentage(q: str) -> tuple[str, float] | None:
    ql = q.lower()
    m_pct = re.search(r"(\d+(?:[.,]\d+)?)\s*%", ql)
    if not m_pct:
        return None
    pct = _parse_id_number(m_pct.group(1))
    if pct is None or pct <= 0 or pct >= 100:
        return None
    m_price = re.search(r"(?:rp\.?\s*|harga\s+|seharga\s+)(\d+(?:[.,]\d+)?)(?:\s*(ribu|rb|juta|jt))?", ql)
    if not m_price:
        return None
    price = _parse_id_number(m_price.group(1))
    if price is None or price <= 0:
        return None
    mult_s = m_price.group(2) or ""
    if mult_s in ("ribu", "rb"):
        price *= 1000.0
    elif mult_s in ("juta", "jt"):
        price *= 1_000_000.0

    if re.search(r"\b(?:diskon|potongan|discount|berkurang|turun)\b", ql):
        val = price * (1.0 - pct / 100.0)
        return f"{_fmt_num(price)} * (1 - {_fmt_num(pct)}/100)", val
    if re.search(r"\b(?:pajak|ppn|kenaikan|naik|markup|untung|laba|bunga)\b", ql):
        val = price * (1.0 + pct / 100.0)
        return f"{_fmt_num(price)} * (1 + {_fmt_num(pct)}/100)", val
    return None


def _solve_rate_time_distance(q: str) -> tuple[str, float] | None:
    ql = q.lower()
    m_v = re.search(r"(\d+(?:[.,]\d+)?)\s*(km/jam|km\s*/\s*jam|m/detik|m/s)\b", ql)
    m_t = re.search(r"(\d+(?:[.,]\d+)?)\s*(jam|menit)\b", ql)
    if m_v and m_t and re.search(r"\b(?:jarak|menempuh|tempuh|jauh)\b", ql):
        v = _parse_id_number(m_v.group(1))
        t = _parse_id_number(m_t.group(1))
        if v is None or t is None:
            return None
        if m_t.group(2) == "menit" and "km/jam" in m_v.group(2).replace(" ", ""):
            t_hr = t / 60.0
            return f"{_fmt_num(v)} * ({_fmt_num(t)}/60)", v * t_hr
        return f"{_fmt_num(v)} * {_fmt_num(t)}", v * t
    return None


def _solve_geometry(q: str) -> tuple[str, float] | None:
    ql = q.lower()
    if "persegi panjang" in ql:
        m_p = re.search(r"panjang(?:nya)?\s+(\d+(?:[.,]\d+)?)", ql)
        m_l = re.search(r"lebar(?:nya)?\s+(\d+(?:[.,]\d+)?)", ql)
        if m_p and m_l:
            p = _parse_id_number(m_p.group(1))
            l = _parse_id_number(m_l.group(1))
            if p is not None and l is not None:
                if "keliling" in ql:
                    return f"2 * ({_fmt_num(p)} + {_fmt_num(l)})", 2.0 * (p + l)
                if "luas" in ql:
                    return f"{_fmt_num(p)} * {_fmt_num(l)}", p * l
    elif "persegi" in ql:
        m_s = re.search(r"sisi(?:nya)?\s+(\d+(?:[.,]\d+)?)", ql)
        if m_s:
            s = _parse_id_number(m_s.group(1))
            if s is not None:
                if "keliling" in ql:
                    return f"4 * {_fmt_num(s)}", 4.0 * s
                if "luas" in ql:
                    return f"{_fmt_num(s)}^2", s * s
    return None


def _match_value_to_options(value: float, options: dict[str, str]) -> tuple[str, str]:
    """Match a verified numeric value uniquely against options A-D."""
    matches: list[tuple[str, str]] = []
    for ltr in ("A", "B", "C", "D"):
        opt = str(options.get(ltr) or "").strip()
        if not opt:
            continue
        nums = re.findall(r"\d+(?:[.,]\d+)*", opt)
        for raw_n in nums:
            parsed = _parse_id_number(raw_n)
            if parsed is None:
                continue
            mult = 1.0
            opt_low = opt.lower()
            if "juta" in opt_low or "jt" in opt_low:
                mult = 1_000_000.0
            elif "ribu" in opt_low or "rb" in opt_low:
                mult = 1000.0
            cand = parsed * mult if parsed < 1000 and mult > 1.0 else parsed
            if abs(cand - value) <= max(1e-3, 1e-4 * abs(value)):
                matches.append((ltr, opt))
                break
    if len(matches) == 1:
        return matches[0]
    return "", ""


def solve_math_word_deterministically(
    question: str,
    options: dict[str, str] | None = None,
) -> MathVerificationResult | None:
    """Verify general arithmetic word problems deterministically (< 2ms, $0)."""
    q = (question or "").strip()
    if not q:
        return None
    opts = options or {}

    solvers = (
        ("fencepost", _solve_fencepost),
        ("sequential_fraction", _solve_sequential_fraction),
        ("linear_mixture", _solve_linear_mixture),
        ("percentage", _solve_percentage),
        ("rate_time_distance", _solve_rate_time_distance),
        ("geometry", _solve_geometry),
    )
    for arch, fn in solvers:
        res = fn(q)
        if res is None:
            continue
        formula, val = res
        ltr, opt_txt = _match_value_to_options(val, opts)
        val_s = _fmt_num(val)
        match_part = f", match={ltr}" if ltr else ""
        return MathVerificationResult(
            archetype=arch,
            formula=formula,
            value=val,
            matched_letter=ltr,
            matched_option=opt_txt,
            summary=f"[MATH_VERIFIED: formula={formula}, value={val_s}{match_part}]",
        )
    return None


__all__ = [
    "MathVerificationResult",
    "solve_math_word_deterministically",
]
