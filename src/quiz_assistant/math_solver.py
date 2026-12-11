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


def _solve_missing_average(q: str) -> tuple[str, float] | None:
    """Missing value from a mean: missing = mean * N - sum(known values)."""
    ql = q.lower()
    m_mean = re.search(r"rata(?:-)?rata[^.]{0,40}?\b(?:adalah|sebesar|=)\s*(\d+(?:[.,]\d+)?)", ql) or re.search(
        r"rata(?:-)?rata\\s+(\\d+(?:[.,]\\d+)?)", ql
    )
    if not m_mean:
        return None
    mean = _parse_id_number(m_mean.group(1))
    if mean is None:
        return None
    m_count = re.search(r"(?:dari|sebanyak|total)\s+(\d+)\s*(?:angka|data|nilai|ujian|test|mata pelajaran|pelajaran)?", ql)
    nums = []
    for tok in re.findall(r"\d+(?:[.,]\d+)?", ql):
        v = _parse_id_number(tok)
        if v is not None:
            nums.append(v)
    if m_count:
        n_total = _parse_id_number(m_count.group(1))
        if n_total is None or n_total < 2:
            return None
        known = [v for v in nums if v != mean]
        # Drop the count token itself when it appears as a bare integer equal to N.
        if known and float(n_total) in known:
            known.remove(float(n_total))
        if len(known) != int(n_total) - 1:
            return None
        missing = mean * float(n_total) - sum(known)
        return f"{_fmt_num(mean)} * {_fmt_num(float(n_total))} - ({' + '.join(_fmt_num(v) for v in known)})", missing
    # No explicit count: exactly N-1 known values plus the mean itself implies N = len(known)+1.
    known = [v for v in nums if v != mean]
    if len(known) >= 2 and nums.count(mean) == 1:
        n_total = len(known) + 1
        missing = mean * n_total - sum(known)
        return f"{_fmt_num(mean)} * {n_total} - ({' + '.join(_fmt_num(v) for v in known)})", missing
    return None


def _solve_buy_get_free(q: str) -> tuple[str, float] | None:
    """Buy-X-get-Y-free pricing: pay only for paid units in each (X+Y) group."""
    ql = q.lower()
    m_bg = re.search(r"beli\s+(\d+)\s+gratis\s+(\d+)", ql)
    if not m_bg:
        return None
    buy_x = _parse_id_number(m_bg.group(1))
    free_y = _parse_id_number(m_bg.group(2))
    m_price = re.search(r"(?:harga|seharga|rp\.?\s*|per\s+\w+\s+)?(\d+(?:[.,]\d+)?)\s*(ribu|rb|juta|jt)?\b", ql)
    m_need = re.search(r"(?:butuh|perlu|sebanyak|ingin\s+membeli|membeli|mengambil)\s+(\d+)", ql)
    if buy_x is None or free_y is None or not m_need:
        return None
    need = _parse_id_number(m_need.group(1))
    if need is None or need <= 0 or buy_x <= 0:
        return None
    # Price: prefer an explicit Rp/harga amount; otherwise the first bare number that is not X/Y/need.
    price = None
    m_rp = re.search(r"(?:rp\.?\s*|harga\s+|seharga\s+)(\d+(?:[.,]\d+)?)\s*(ribu|rb|juta|jt)?", ql)
    if m_rp:
        price = _parse_id_number(m_rp.group(1))
        mult_s = m_rp.group(2) or ""
        if price is not None:
            if mult_s in ("ribu", "rb"):
                price *= 1000.0
            elif mult_s in ("juta", "jt"):
                price *= 1_000_000.0
    if price is None or price <= 0:
        return None
    group = buy_x + free_y
    full_groups, rem = divmod(int(need), int(group))
    paid = full_groups * buy_x + min(rem, buy_x)
    total = paid * price
    return f"ceil groups: {_fmt_num(float(need))} items, {_fmt_num(buy_x)}+{_fmt_num(free_y)} per group -> {_fmt_num(float(paid))} paid * {_fmt_num(price)}", total



_ID_WORD_DIGITS = {
    "nol": 0, "satu": 1, "dua": 2, "tiga": 3, "empat": 4,
    "lima": 5, "enam": 6, "tujuh": 7, "delapan": 8, "sembilan": 9,
}
_ID_NUMWORDS = set(_ID_WORD_DIGITS) | {
    "sepuluh", "sebelas", "belas", "puluh", "seratus", "ratus", "setengah",
}


def _parse_id_word_number(tokens: list[str], start: int) -> tuple[float | None, int]:
    """Parse an Indonesian number-word span starting at tokens[start]; return (value, next_index)."""
    n = len(tokens)

    def _digit_at(i: int) -> int | None:
        if i < n and tokens[i] in _ID_WORD_DIGITS:
            return _ID_WORD_DIGITS[tokens[i]]
        return None

    def _plain_number_at(i: int) -> tuple[float | None, int]:
        if i < n and re.fullmatch(r"\d+(?:[.,]\d+)?", tokens[i]):
            return _parse_id_number(tokens[i]), i + 1
        return None, i

    val, nxt = _plain_number_at(start)
    if val is not None:
        return val, nxt
    if start >= n:
        return None, start
    tok = tokens[start]
    if tok == "setengah":
        return 0.5, start + 1
    if tok == "sepuluh":
        return 10.0, start + 1
    if tok == "sebelas":
        return 11.0, start + 1
    if tok == "seratus":
        base, j = 100.0, start + 1
        d2 = _digit_at(j)
        if d2 is not None:
            # "seratus lima" / "seratus dua puluh ..." handled by tail parse below.
            tail, j2 = _parse_id_word_number(tokens, j)
            if tail is not None and tail < 100:
                return base + tail, j2
        return base, j
    d = _digit_at(start)
    if d is None:
        return None, start
    j = start + 1
    # X ratus [...]
    if j < n and tokens[j] == "ratus":
        base = float(d * 100)
        j += 1
        if j < n and tokens[j] == "puluh":
            j += 1
            d2 = _digit_at(j)
            if d2 is not None:
                return base + float(d2), j + 1
            return base, j
        tail, j2 = _parse_id_word_number(tokens, j) if j < n else (None, j)
        if tail is not None and tail < 100:
            return base + tail, j2
        return base, j
    # X belas
    if j < n and tokens[j] == "belas":
        return float(10 + d), j + 1
    # X puluh [Y]
    if j < n and tokens[j] == "puluh":
        base = float(d * 10)
        j += 1
        d2 = _digit_at(j)
        if d2 is not None:
            return base + float(d2), j + 1
        return base, j
    return float(d), j


def _solve_indonesian_word_math(q: str) -> tuple[str, float] | None:
    """Relative/direct Indonesian word-number arithmetic with standard precedence.

    Pattern 1: (turun|kurang|dikurangi|berkurang|lebih kecil) X dari A (dikali|kali|dibagi|bagi) B
               -> (A op B) - X   (mirror naik/tambah/... -> (A op B) + X)
    Pattern 2: A (dikali|kali|dibagi|bagi|ditambah|tambah|dikurangi|kurang) B [(op) C ...]
               evaluated with multiplication/division before addition/subtraction.
    """
    ql = (q or "").lower().strip()
    if not ql:
        return None
    tokens = re.findall(r"[a-z]+|\d+(?:[.,]\d+)?", ql)
    if len(tokens) < 3:
        return None
    dec_words = {"turun", "kurang", "dikurangi", "berkurang"}
    inc_words = {"naik", "tambah", "ditambah", "bertambah"}
    mul_words = {"dikali", "kali"}
    div_words = {"dibagi", "bagi"}

    def _apply_op(op_tok: str, a: float, b: float, lg: list[str]) -> float | None:
        if op_tok in mul_words:
            lg.append(f"{_fmt_num(a)} * {_fmt_num(b)}")
            return a * b
        if op_tok in div_words:
            if b == 0:
                return None
            lg.append(f"{_fmt_num(a)} / {_fmt_num(b)}")
            return a / b
        return None

    # Pattern 1: relative offset from a product/quotient.
    for i, tok in enumerate(tokens):
        is_dec = tok in dec_words or (tok == "lebih" and i + 1 < len(tokens) and tokens[i + 1] == "kecil")
        is_inc = tok in inc_words or (tok == "lebih" and i + 1 < len(tokens) and tokens[i + 1] == "besar")
        if not (is_dec or is_inc):
            continue
        j = i + (2 if tok == "lebih" else 1)
        x_val, j = _parse_id_word_number(tokens, j)
        if x_val is None or j >= len(tokens) or tokens[j] != "dari":
            continue
        a_val, j2 = _parse_id_word_number(tokens, j + 1)
        if a_val is None or j2 >= len(tokens) or tokens[j2] not in (mul_words | div_words):
            continue
        op_tok = tokens[j2]
        b_val, _j3 = _parse_id_word_number(tokens, j2 + 1)
        if b_val is None:
            continue
        lg: list[str] = []
        base = _apply_op(op_tok, a_val, b_val, lg)
        if base is None:
            continue
        if is_dec:
            return f"{lg[0]} - {_fmt_num(x_val)}", base - x_val
        return f"{lg[0]} + {_fmt_num(x_val)}", base + x_val

    # Pattern 2: direct spoken expression with precedence.
    # Strict adjacency: only immediately adjacent <num> <op> <num> token runs count;
    # any foreign token (noun phrase, variable reference) breaks the run so operands
    # never join across intervening words or sentence fragments.
    _add_ops = {"ditambah", "tambah", "dikurangi", "kurang"}
    runs: list[list[tuple]] = []
    cur: list[tuple] = []
    expect_num = True
    i = 0
    while i < len(tokens):
        if expect_num:
            v, j = _parse_id_word_number(tokens, i)
            if v is not None and j > i:
                cur.append(("num", v))
                i = j
                expect_num = False
                continue
        elif tokens[i] in (mul_words | div_words | _add_ops):
            cur.append(("op", tokens[i]))
            i += 1
            expect_num = True
            continue
        if cur:
            runs.append(cur)
            cur = []
        expect_num = True
        i += 1
    if cur:
        runs.append(cur)
    best: list[tuple] = []
    for _run in runs:
        if len(_run) >= 3 and _run[-1][0] == "num" and len(_run) > len(best):
            best = _run
    if len(best) < 3 or best[-1][0] != "num":
        return None
    # Evaluate with */ before +/-
    work = list(best)
    idx = 1
    while idx < len(work) - 1:
        kind, op_tok = work[idx]
        if kind == "op" and op_tok in (mul_words | div_words):
            a2, b2 = work[idx - 1][1], work[idx + 1][1]
            if op_tok in div_words and b2 == 0:
                return None
            merged = a2 * b2 if op_tok in mul_words else a2 / b2
            work = work[: idx - 1] + [("num", merged)] + work[idx + 2 :]
            idx = max(1, idx - 1)
        else:
            idx += 1
    total = work[0][1]
    k = 1
    while k < len(work) - 1:
        op_tok = work[k][1]
        rhs = work[k + 1][1]
        if op_tok in ("ditambah", "tambah"):
            total += rhs
        elif op_tok in ("dikurangi", "kurang"):
            total -= rhs
        else:
            return None
        k += 2
    expr_s = " ".join(_fmt_num(v) if kd == "num" else ("*" if v in mul_words else "/" if v in div_words else "+" if v in ("ditambah", "tambah") else "-") for kd, v in best)
    return expr_s, total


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
        ("missing_average", _solve_missing_average),
        ("buy_get_free", _solve_buy_get_free),
        ("indonesian_word_math", _solve_indonesian_word_math),
        ("rate_time_distance", _solve_rate_time_distance),
        ("geometry", _solve_geometry),
    )
    # Clause-scoped word-math: operands must come from a single sentence/clause, never across boundaries.
    _clauses = [c.strip() for c in re.split(r"[.?!\n;]+", q) if c.strip()] or [q]
    for arch, fn in solvers:
        if arch == "indonesian_word_math":
            res = None
            for _clause in _clauses:
                res = fn(_clause)
                if res is not None:
                    break
        else:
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
