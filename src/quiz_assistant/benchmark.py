"""Dual Benchmark Suite (Set A recorded screenshots + Set B 15 unseen synthetic Shopee cards)."""

from __future__ import annotations

import glob
import io
import os
import textwrap
import time
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .config import (
    DEFAULT_PROFILE,
    DEFAULT_SEARCH_MODE,
    HARD_DEADLINE_SEC,
    VISION_MAX_LONG_EDGE,
    VISION_MIN_LONG_EDGE,
    get_profile,
    is_colab,
)
from .ocr_guard import ensure_vit_resolution
from .solver import QuizSolver

GROUND_TRUTH_SET_A: dict[int, dict[str, str]] = {
    1: {
        "answer": "C",
        "explanation": "Laba-laba termasuk kelas Arachnida (bukan serangga) yang secara anatomis memiliki 4 pasang atau 8 kaki.",
    },
    2: {
        "answer": "B",
        "explanation": "Kota Bogor di Jawa Barat memiliki curah hujan tahunan sangat tinggi akibat efek orografis Gunung Salak dan Pangrango sehingga dijuluki Kota Hujan.",
    },
    3: {
        "answer": "B",
        "explanation": "Keempat anak perempuan memiliki 1 saudara laki-laki yang sama (bukan masing-masing satu), sehingga total anak Ayah adalah 4 + 1 = 5 anak.",
    },
    4: {
        "answer": "A",
        "explanation": "Medali emas Olimpiade pertama Indonesia diraih dari cabang bulu tangkis pada Olimpiade Barcelona 1992 melalui Susi Susanti dan Alan Budikusuma.",
    },
    5: {
        "answer": "C",
        "explanation": "Pertanyaan menanyakan jumlah lilin yang tersisa secara fisik; lilin yang ditiup hanya padam nyalanya tetapi batangnya tetap utuh sehingga tetap ada 5 lilin.",
    },
    6: {
        "answer": "D",
        "explanation": "Semua 12 bulan dalam kalender Masehi memiliki sekurang-kurangnya 28 hari (bukan hanya bulan Februari).",
    },
    7: {
        "answer": "C",
        "explanation": "Alexander Graham Bell memperoleh hak paten resmi pertama untuk penemuan telepon di Amerika Serikat pada 7 Maret 1876.",
    },
    8: {
        "answer": "D",
        "explanation": "Sandi Bahasa G menyisipkan huruf 'g'+vokal pada tiap suku kata; bila dilepas: Ga(ga)k -> Gak, pi(gi)nda(ga)h -> pindah, ke(ge) -> ke, la(ga)i(gi)n -> lain, ha(ga)ti(gi) -> hati.",
    },
    9: {
        "answer": "A",
        "explanation": "Pada pukul 03.00, jarum pendek menunjuk angka 3 dan jarum panjang menunjuk angka 12 (jarak 3 jam x 30° = 90° sudut siku-siku).",
    },
    10: {
        "answer": "D",
        "explanation": "Ayam jantan secara biologis tidak bertelur, sehingga tidak ada telur yang akan jatuh dari atap rumah.",
    },
}

UNSEEN_SET_B: list[dict[str, Any]] = [
    {
        "id": "B01",
        "pillar": "PopCulture/LirikID",
        "style": "active",
        "question": 'Potongan lirik "Kukira kita akan bersama, begitu banyak yang sama" dipopulerkan oleh penyanyi...',
        "options": {"A": "Pamungkas", "B": "Tulus", "C": "Hindia", "D": "Nadin Amizah"},
        "answer": "B",
        "explanation": "Lirik tersebut berasal dari lagu 'Hati-Hati di Jalan' (album Manusia, 2022) yang dinyanyikan dan dipopulerkan oleh Tulus.",
    },
    {
        "id": "B02",
        "pillar": "PopCulture/LirikEN",
        "style": "spectator",
        "question": 'Lirik "Is this the real life? Is this just fantasy?" berasal dari lagu berjudul...',
        "options": {"A": "Hotel California", "B": "Stairway to Heaven", "C": "Bohemian Rhapsody", "D": "Imagine"},
        "answer": "C",
        "explanation": "Baris a capella pembuka tersebut adalah lirik ikonik dari lagu 'Bohemian Rhapsody' (1975) karya band Queen.",
    },
    {
        "id": "B03",
        "pillar": "PopCulture/Film",
        "style": "active",
        "question": 'Siapakah sutradara film "Inception" dan "Oppenheimer"?',
        "options": {"A": "Denis Villeneuve", "B": "Steven Spielberg", "C": "James Cameron", "D": "Christopher Nolan"},
        "answer": "D",
        "explanation": "Christopher Nolan adalah penulis sekaligus sutradara film 'Inception' (2010) dan pemenang Oscar 'Oppenheimer' (2023).",
    },
    {
        "id": "B04",
        "pillar": "Bahasa/IdiomEN",
        "style": "active",
        "question": 'In English, what does the idiom "bite the bullet" mean?',
        "options": {
            "A": "Eat something very quickly",
            "B": "Face a difficult situation bravely",
            "C": "Make an irreversible mistake",
            "D": "Speak without thinking",
        },
        "answer": "B",
        "explanation": "Idiom 'bite the bullet' berarti memberanikan diri menghadapi situasi sulit atau menyakitkan yang tidak terhindarkan.",
    },
    {
        "id": "B05",
        "pillar": "Bahasa/KBBI",
        "style": "spectator",
        "question": "Manakah penulisan kata baku yang benar menurut KBBI?",
        "options": {"A": "Apotik", "B": "Antri", "C": "Apotek", "D": "Analisa"},
        "answer": "C",
        "explanation": "Menurut KBBI, bentuk bakunya adalah 'apotek' (bukan apotik), 'antre' (bukan antri), dan 'analisis' (bukan analisa).",
    },
    {
        "id": "B06",
        "pillar": "Bahasa/Anagram",
        "style": "active",
        "question": "Manakah pasangan kata berikut yang merupakan anagram sempurna (huruf penyusun persis sama)?",
        "options": {"A": "TERANG - TENANG", "B": "KASUR - RUSAK", "C": "MERAH - RAMAH", "D": "BULAN - LABUH"},
        "answer": "B",
        "explanation": "KASUR dan RUSAK tersusun dari 5 huruf yang persis sama (A, K, R, S, U), sedangkan pasangan lain memiliki huruf berbeda.",
    },
    {
        "id": "B07",
        "pillar": "Sains/AstronomiTrap",
        "style": "active",
        "question": "Planet manakah yang memiliki suhu permukaan paling panas di Tata Surya?",
        "options": {"A": "Merkurius", "B": "Venus", "C": "Mars", "D": "Jupiter"},
        "answer": "B",
        "explanation": "Meski Merkurius paling dekat Matahari, Venus paling panas (~465°C) akibat efek rumah kaca ekstrem dari atmosfer CO2 yang tebal.",
    },
    {
        "id": "B08",
        "pillar": "Sains/BiologiTrap",
        "style": "spectator",
        "question": "Hewan laut manakah yang secara ilmiah tergolong mamalia, bukan ikan?",
        "options": {"A": "Hiu putih", "B": "Pari manta", "C": "Paus biru", "D": "Kuda laut"},
        "answer": "C",
        "explanation": "Paus biru bernapas dengan paru-paru, berdarah panas, melahirkan, dan menyusui anaknya sehingga termasuk mamalia laut (Cetacea).",
    },
    {
        "id": "B09",
        "pillar": "Teknologi/Protokol",
        "style": "active",
        "question": "Dalam teknologi internet, kepanjangan dari protokol HTTP adalah...",
        "options": {
            "A": "HyperText Transmission Process",
            "B": "HyperText Transfer Protocol",
            "C": "High Transfer Text Program",
            "D": "Hyperlink Text Transport Path",
        },
        "answer": "B",
        "explanation": "HTTP adalah singkatan dari HyperText Transfer Protocol, protokol standar komunikasi data di World Wide Web.",
    },
    {
        "id": "B10",
        "pillar": "Geografi/IbukotaTrap",
        "style": "active",
        "question": "Apa nama ibu kota resmi negara Australia?",
        "options": {"A": "Sydney", "B": "Melbourne", "C": "Canberra", "D": "Brisbane"},
        "answer": "C",
        "explanation": "Ibu kota resmi Australia adalah Canberra (ditetapkan sebagai kompromi antara dua kota terbesarnya, Sydney dan Melbourne).",
    },
    {
        "id": "B11",
        "pillar": "Budaya/Nusantara",
        "style": "spectator",
        "question": 'Alat musik tradisional petik "Sasando" berasal dari provinsi...',
        "options": {"A": "Maluku", "B": "Nusa Tenggara Barat", "C": "Nusa Tenggara Timur", "D": "Sulawesi Selatan"},
        "answer": "C",
        "explanation": "Sasando adalah alat musik berdawai yang dipetik khas Pulau Rote, Provinsi Nusa Tenggara Timur (NTT).",
    },
    {
        "id": "B12",
        "pillar": "Sejarah/Olahraga",
        "style": "active",
        "question": "Negara manakah yang menjuarai Piala Dunia FIFA pertama kali pada tahun 1930?",
        "options": {"A": "Brasil", "B": "Argentina", "C": "Italia", "D": "Uruguay"},
        "answer": "D",
        "explanation": "Uruguay menjadi tuan rumah sekaligus juara Piala Dunia FIFA pertama tahun 1930 setelah mengalahkan Argentina 4-2 di final.",
    },
    {
        "id": "B13",
        "pillar": "Logika/NegasiEN+Prima",
        "style": "active",
        "question": "Which of the following numbers is NOT a prime number?",
        "options": {"A": "29", "B": "37", "C": "51", "D": "61"},
        "answer": "C",
        "explanation": "51 bukan bilangan prima karena habis dibagi 3 dan 17 (51 = 3 x 17), sedangkan 29, 37, dan 61 adalah bilangan prima.",
    },
    {
        "id": "B14",
        "pillar": "Numerik/DiskonTrap",
        "style": "spectator",
        "question": "Harga jaket Rp200.000 didiskon 50%, lalu harga barunya didiskon lagi 20%. Berapa harga akhirnya?",
        "options": {"A": "Rp60.000", "B": "Rp70.000", "C": "Rp80.000", "D": "Rp90.000"},
        "answer": "C",
        "explanation": "Diskon bertingkat dihitung berurutan: Rp200.000 - 50% = Rp100.000, lalu Rp100.000 - 20% = Rp80.000 (bukan diskon langsung 70%).",
    },
    {
        "id": "B15",
        "pillar": "Logika/LateralTrap",
        "style": "active",
        "question": "Dalam lomba lari, kamu menyalip pelari di posisi ke-2 tepat sebelum finis. Kamu finis di posisi ke berapa?",
        "options": {"A": "Ke-1", "B": "Ke-2", "C": "Ke-3", "D": "Ke-4"},
        "answer": "B",
        "explanation": "Jika kamu menyalip pelari posisi ke-2, kamu mengambil alih posisi ke-2 tersebut (pelari posisi ke-1 masih berada di depanmu).",
    },
]


def detect_white_card_bounds_py(pil_img: Image.Image) -> tuple[bool, int, int]:
    """Detect vertical bounds (top_pct, bot_pct) of the white Shopee quiz card."""
    w_grid, h_grid = 100, 160
    arr = np.asarray(pil_img.convert("RGB").resize((w_grid, h_grid), Image.BILINEAR), dtype=np.int16)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    max_c = np.maximum(np.maximum(r, g), b)
    min_c = np.minimum(np.minimum(r, g), b)
    chroma = max_c - min_c
    luma = 0.299 * r + 0.587 * g + 0.114 * b

    y_min, y_max = 24, 124
    row_flags = np.zeros(h_grid, dtype=np.uint8)
    margin_flags = np.zeros(h_grid, dtype=np.uint8)

    for y in range(y_min, y_max + 1):
        sub_r, sub_b = r[y, 5:95], b[y, 5:95]
        sub_l, sub_c = luma[y, 5:95], chroma[y, 5:95]
        is_orange = (sub_r > 185) & ((sub_r - sub_b) > 60)
        is_blue = (sub_b > 170) & ((sub_b - sub_r) > 55)
        is_bg = is_orange | is_blue
        is_white = (~is_bg) & (sub_l > 195) & (sub_c < 45)

        left_w = int(is_white[:11].sum())
        right_w = int(is_white[-11:].sum())
        has_margins = left_w >= 2 and right_w >= 2
        if has_margins:
            margin_flags[y] = 1
        if has_margins and (float(is_bg.sum()) / 90.0) < 0.48:
            row_flags[y] = 1

    closed = row_flags.copy()
    for y in range(y_min + 1, y_max):
        if closed[y] == 0 and margin_flags[y] == 1 and closed[y - 1] == 1:
            next_valid = -1
            for k in range(1, 4):
                if y + k > y_max:
                    break
                if row_flags[y + k] == 1:
                    next_valid = y + k
                    break
                if margin_flags[y + k] == 0:
                    break
            if next_valid != -1:
                closed[y:next_valid] = 1

    best_s, best_l = -1, 0
    cur_s, cur_l = -1, 0
    for y in range(y_min, y_max + 1):
        if closed[y] == 1:
            if cur_s == -1:
                cur_s = y
            cur_l += 1
            if cur_l > best_l:
                best_l, best_s = cur_l, cur_s
        else:
            cur_s, cur_l = -1, 0

    if best_l >= 42:
        top_pct = max(16, int((best_s / h_grid) * 100))
        bot_pct = min(77, int(np.ceil(((best_s + best_l) / h_grid) * 100)))
        return True, top_pct, bot_pct
    return False, 26, 69


def _load_font(size: int, bold: bool = False) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    paths = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
    )
    for fp in paths:
        if os.path.exists(fp):
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                pass
    return ImageFont.load_default()


def render_synthetic_shopee_screen(item: dict[str, Any]) -> Image.Image:
    """Render a realistic 450x960 Shopee 12.12 phone screen for Set B stress testing."""
    w, h = 450, 960
    img = Image.new("RGB", (w, h), (249, 134, 34))
    draw = ImageDraw.Draw(img)

    f_title = _load_font(22, bold=True)
    f_small = _load_font(13, bold=False)
    f_q = _load_font(16, bold=True)
    f_opt = _load_font(15, bold=False)
    f_badge = _load_font(15, bold=True)

    is_spec = item.get("style") == "spectator"
    q_lines = textwrap.wrap(item["question"], width=39)[:4]
    extra_q_h = max(0, (len(q_lines) - 2) * 21)

    draw.rectangle([0, 0, w, 38], fill=(15, 15, 15))
    draw.text((18, 10), "12:12   SM-A725F", fill=(230, 230, 230), font=f_small)
    draw.text((28, 60), "Kuis Shopee 12.12", fill=(255, 245, 200), font=f_title)

    if is_spec:
        draw.rounded_rectangle([20, 118, w - 20, 162], radius=12, fill=(255, 255, 255))
        draw.text((34, 132), "Mode Penonton - Tonton sampai akhir", fill=(90, 90, 90), font=f_small)
        draw.rounded_rectangle([20, 172, w - 20, 232], radius=12, fill=(255, 255, 255))
        draw.text((34, 184), "Pemain Saat Ini: 24.813  |  Potensi: 12.500", fill=(55, 55, 55), font=f_small)
        card_top = 270
        card_bot = min(725, 662 + extra_q_h)
    else:
        draw.rounded_rectangle([20, 128, w - 20, 206], radius=14, fill=(36, 114, 214))
        draw.text((36, 148), "Pemain Saat Ini: 142.310  |  Koin: 2.150", fill=(255, 255, 255), font=f_small)
        card_top = 254
        card_bot = min(705, 620 + extra_q_h)

    draw.rounded_rectangle([20, card_top, w - 20, card_bot], radius=18, fill=(255, 255, 255))

    y = card_top + 14
    if is_spec:
        draw.ellipse([38, y, 80, y + 42], outline=(195, 195, 195), width=3)
        draw.text((53, y + 11), "8", fill=(110, 110, 110), font=f_badge)
        y += 52
    else:
        draw.ellipse([38, y, 82, y + 44], outline=(41, 121, 219), width=3)
        draw.text((54, y + 12), "9", fill=(41, 121, 219), font=f_badge)
        draw.text((96, y + 4), "Detik Tersisa", fill=(40, 40, 40), font=f_small)
        draw.rounded_rectangle([96, y + 26, w - 40, y + 34], radius=4, fill=(225, 232, 240))
        draw.rounded_rectangle([96, y + 26, w - 95, y + 34], radius=4, fill=(41, 121, 219))
        y += 54

    for ln in q_lines:
        draw.text((38, y), ln, fill=(25, 25, 25), font=f_q)
        y += 21
    y += 8

    if is_spec:
        draw.rounded_rectangle([38, y, w - 38, y + 28], radius=6, fill=(238, 238, 238))
        draw.text((52, y + 6), "Hanya pemain aktif yang bisa menjawab", fill=(105, 105, 105), font=f_small)
        y += 36

    opt_h = 44
    for ltr in ("A", "B", "C", "D"):
        box_bg = (248, 248, 248) if is_spec else (252, 252, 252)
        border_col = (180, 180, 180) if is_spec else (218, 222, 228)
        draw.rounded_rectangle([38, y, w - 38, y + opt_h], radius=10, fill=box_bg, outline=border_col, width=1)
        if is_spec:
            draw.text((54, y + 12), ltr, fill=(135, 135, 135), font=f_badge)
            draw.text((88, y + 12), item["options"][ltr], fill=(135, 135, 135), font=f_opt)
        else:
            draw.rounded_rectangle([48, y + 8, 76, y + 36], radius=6, fill=(235, 244, 255))
            draw.text((56, y + 12), ltr, fill=(38, 114, 212), font=f_badge)
            draw.text((88, y + 12), item["options"][ltr], fill=(30, 30, 30), font=f_opt)
        y += opt_h + 9

    chat_y = card_bot + 26
    for sample_chat in ("u***1: A", "k***9: B", "m***2: C", "z***4: D"):
        if chat_y + 24 < h - 70:
            draw.rounded_rectangle([24, chat_y, 135, chat_y + 24], radius=12, fill=(204, 112, 34))
            draw.text((34, chat_y + 4), sample_chat, fill=(255, 255, 255), font=f_small)
        chat_y += 28

    return img


def crop_and_encode(pil_img: Image.Image, auto_crop: bool = True) -> tuple[bytes, str]:
    """Auto-crop white card from portrait phone screenshot and encode JPEG."""
    im = pil_img.convert("RGB")
    w, h = im.size
    crop_info = "FULL"
    if auto_crop and h > int(w * 1.45):
        found, top_pct, bot_pct = detect_white_card_bounds_py(im)
        sy = int(h * (top_pct / 100.0))
        ey = int(h * (bot_pct / 100.0))
        sx = int(w * 0.04)
        ex = int(w * 0.96)
        im = im.crop((sx, sy, ex, ey))
        crop_info = f"{'LOCK' if found else 'FALLBACK'}({top_pct}-{bot_pct}%)"
    im = ensure_vit_resolution(im, min_long_edge=VISION_MIN_LONG_EDGE, max_long_edge=VISION_MAX_LONG_EDGE)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=94)
    return buf.getvalue(), crop_info


def print_benchmark_table(
    title: str,
    rows: list[dict[str, Any]],
    deadline_sec: float = HARD_DEADLINE_SEC,
) -> dict[str, Any]:
    """Print formatted benchmark summary table and side-by-side explanation audit."""
    has_votes = any(bool(r.get("votes_str")) for r in rows)
    width = 150 if has_votes else 130
    print("\n" + "=" * width)
    print(f"RAPOR {title}")
    print("-" * width)
    votes_hdr = f" {'Votes':<19}" if has_votes else ""
    print(
        f"{'#':<4} {'Item':<22} {'Crop':<14} {'Kunci':<5} {'AI':<4} {'Hasil':<5} "
        f"{'Keputusan':<17} {'Conf%':<6} {'Think':<6} {'Web':<4} {'Waktu':<6}{votes_hdr} {'Jawaban'}"
    )
    print("-" * width)
    for r in rows:
        st = "PASS" if r["ok"] else ("N/A" if r["exp"] == "?" else "FAIL")
        web_flag = "YES" if r.get("search_used") else "-"
        votes_col = f" {str(r.get('votes_str') or '-'):<19}" if has_votes else ""
        print(
            f"{r['no']:<4} {r['label'][:21]:<22} {r['crop']:<14} {r['exp']:<5} {r['got']:<4} "
            f"{st:<5} {r['dec']:<17} {str(r['conf'])+'%':<6} {r['think']:<6} {web_flag:<4} "
            f"{r['sec']:<5.2f}d{votes_col} {r['ans'][:28]}"
        )
    print("=" * width)

    graded = [r for r in rows if r["exp"] != "?"]
    n_pass = sum(1 for r in graded if r["ok"])
    secs = [r["sec"] for r in rows if r["sec"] > 0]
    confs = [r["conf"] for r in rows if r["conf"] > 0]
    avg_s = sum(secs) / max(1, len(secs))
    max_s = max(secs) if secs else 0.0
    avg_c = sum(confs) / max(1, len(confs))
    under_b = sum(1 for s in secs if s <= deadline_sec)
    tri_cons_cnt = sum(1 for r in rows if r["dec"] == "TRI-CONSENSUS")
    tri_maj_cnt = sum(1 for r in rows if r["dec"] == "TRI-MAJORITY")
    tri_weight_cnt = sum(1 for r in rows if r["dec"] == "TRI-WEIGHTED")
    tri_single_cnt = sum(1 for r in rows if r["dec"] == "TRI-SINGLE")
    failover_cnt = sum(1 for r in rows if "FAILOVER" in r["dec"])
    hedge_cnt = sum(1 for r in rows if r.get("hedged"))
    hedge_wins = sum(1 for r in rows if "HEDGE" in r["dec"])
    fast_solo_cnt = sum(1 for r in rows if r["dec"] == "PRIMARY-FAST")
    dual_cons_cnt = sum(1 for r in rows if r["dec"] == "DUAL-CONSENSUS")
    primary_deep_cnt = sum(1 for r in rows if r["dec"] == "PRIMARY-DEEP")
    fast_rescue_cnt = sum(1 for r in rows if r["dec"] == "FAST-RESCUE")
    partial_cnt = sum(1 for r in rows if r["dec"] in ("STREAM-PARTIAL", "STREAM-PARTIAL-DEEP"))
    fallback_cnt = sum(1 for r in rows if r["dec"] == "LOW-CONF-FALLBACK")
    err_cnt = sum(1 for r in rows if r["got"] == "ERR")
    web_cnt = sum(1 for r in rows if r.get("search_used"))

    print(
        f"RINGKASAN {title}: Akurasi = {n_pass}/{len(graded)} ({100 * n_pass / max(1, len(graded)):.0f}%) | "
        f"Rata-rata Conf = {avg_c:.0f}% | Tri-Consensus = {tri_cons_cnt} | Tri-Majority = {tri_maj_cnt} | "
        f"Tri-Weighted = {tri_weight_cnt} | Tri-Single = {tri_single_cnt} | "
        f"Fast-Solo = {fast_solo_cnt} | Dual-Consensus = {dual_cons_cnt} | "
        f"Primary-Deep = {primary_deep_cnt} | Fast-Rescue = {fast_rescue_cnt} | "
        f"WebSearch = {web_cnt} | Failover = {failover_cnt} | Hedge = {hedge_cnt} (menang {hedge_wins}) | "
        f"Partial = {partial_cnt} | Fallback = {fallback_cnt} | ERR = {err_cnt} | "
        f"Rata-rata Waktu = {avg_s:.2f}d | Maks = {max_s:.2f}d | Lolos <={deadline_sec:.1f}d = {under_b}/{len(secs)}"
    )

    print(f"\n--- AUDIT PERBANDINGAN PENJELASAN ({title}) ---")
    for r in rows:
        risk_tag = f" [RISK:{r.get('risk_reason', 'yes')}]" if r.get("is_risky") else ""
        votes_tag = f" | votes={r['votes_str']}" if r.get("votes_str") else ""
        flag = " [PERLU CEK]" if (not r["ok"] or r["conf"] < 85 or r.get("needs_check")) else ""
        print(
            f"• {r['no']} ({r['label']}) | Kunci={r['exp']} vs AI={r['got']} "
            f"({r['dec']}, Conf {r['conf']}%{votes_tag}){risk_tag}{flag}"
        )
        print(f"    Alasan AI    : {r['ai_reason'] or '-'}")
        print(f"    Alasan Kunci : {r['gt_reason'] or '-'}")
    print("-" * width + "\n")

    return {
        "total": len(rows),
        "graded": len(graded),
        "passed": n_pass,
        "accuracy_pct": round(100 * n_pass / max(1, len(graded)), 1),
        "avg_sec": round(avg_s, 2),
        "max_sec": round(max_s, 2),
        "under_deadline": under_b,
        "tri_consensus": tri_cons_cnt,
        "tri_majority": tri_maj_cnt,
        "tri_weighted": tri_weight_cnt,
        "tri_single": tri_single_cnt,
        "fast_solo": fast_solo_cnt,
        "dual_consensus": dual_cons_cnt,
        "primary_deep": primary_deep_cnt,
        "fast_rescue": fast_rescue_cnt,
        "failovers": failover_cnt,
        "hedges": hedge_cnt,
        "hedge_wins": hedge_wins,
        "partials": partial_cnt,
        "fallbacks": fallback_cnt,
        "errs": err_cnt,
        "web_searches": web_cnt,
    }


def _evaluate_items(
    solver: QuizSolver,
    items: list[tuple[str, str, Image.Image, str, str]],
    profile_key: str,
    search_mode: str,
    auto_crop: bool,
    delay_sec: float,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for idx, (no, label, pil_img, exp, gt_reason) in enumerate(items, start=1):
        img_bytes, crop_tag = crop_and_encode(pil_img, auto_crop=auto_crop)
        res, status = solver.solve_card_image(
            img_bytes=img_bytes,
            source="manual",
            profile_key=profile_key,
            search_mode=search_mode,
            stop_on_spectator=False,
            bypass_cache=True,
        )
        got = res.get("letter", "ERR") if status == 200 else "ERR"
        rows.append(
            {
                "no": no,
                "label": label,
                "crop": crop_tag,
                "exp": exp,
                "got": got,
                "ok": exp != "?" and got == exp,
                "dec": res.get("decision", "ERR"),
                "conf": res.get("confidence_pct", 0),
                "needs_check": bool(res.get("needs_check", False)),
                "is_risky": bool(res.get("is_risky", False)),
                "risk_reason": str(res.get("risk_reason") or "standard"),
                "votes_str": str(res.get("votes_str") or ""),
                "votes": dict(res.get("votes") or {}),
                "think": res.get("thoughts", 0),
                "search_used": bool(res.get("search_used")),
                "hedged": bool(res.get("hedge_launched")),
                "sec": res.get("total_sec", 0.0),
                "ans": res.get("answer", res.get("error", "")),
                "ai_reason": res.get("reasoning", ""),
                "gt_reason": gt_reason,
            }
        )
        if idx < len(items) and delay_sec > 0:
            time.sleep(delay_sec)
    return rows


def run_smoke_test(
    solver: QuizSolver,
    profile_key: str = DEFAULT_PROFILE,
    search_mode: str = DEFAULT_SEARCH_MODE,
) -> dict[str, Any]:
    """Run a 1-card smoke test on the active production profile."""
    sample = UNSEEN_SET_B[0]
    screen = render_synthetic_shopee_screen(sample)
    img_bytes, crop_tag = crop_and_encode(screen, auto_crop=True)
    res, status = solver.solve_card_image(
        img_bytes=img_bytes,
        source="manual",
        profile_key=profile_key,
        search_mode=search_mode,
        stop_on_spectator=False,
        bypass_cache=True,
    )
    print(
        f"[SMOKE-TEST] status={status} model={res.get('model')} dec={res.get('decision')} "
        f"crop={crop_tag} ans={res.get('answer')} exp={sample['answer']} "
        f"time={res.get('total_sec')}s think={res.get('thoughts')}",
        flush=True,
    )
    return res


def run_set_a(
    solver: QuizSolver,
    benchmark_dir: str | None = None,
    profile_key: str = DEFAULT_PROFILE,
    search_mode: str = DEFAULT_SEARCH_MODE,
    auto_crop: bool = True,
    delay_sec: float = 1.5,
) -> dict[str, Any] | None:
    """Run Set A benchmark over recorded live quiz screenshots."""
    target_dir = benchmark_dir or ("/content/benchmark_soal" if is_colab() else "benchmark_soal")
    os.makedirs(target_dir, exist_ok=True)
    img_paths = sorted(
        p for ext in ("*.jpg", "*.jpeg", "*.png", "*.webp") for p in glob.glob(os.path.join(target_dir, ext))
    )
    if not img_paths and is_colab():
        print(f"[SET A] Folder {target_dir} kosong. Unggah screenshot rekaman (atau Cancel untuk lewati):", flush=True)
        try:
            from google.colab import files  # type: ignore[import-not-found]

            uploaded = files.upload()
            for fname, data in uploaded.items():
                with open(os.path.join(target_dir, fname), "wb") as f:
                    f.write(data)
            img_paths = sorted(
                p for ext in ("*.jpg", "*.jpeg", "*.png", "*.webp") for p in glob.glob(os.path.join(target_dir, ext))
            )
        except Exception as exc:
            print(f"[SET A] Dilewati ({exc}).", flush=True)

    if not img_paths:
        print(f"[SET A] Tidak ada gambar di {target_dir}; Set A dilewati.", flush=True)
        return None

    items = []
    for idx, p in enumerate(img_paths, start=1):
        gt_obj = GROUND_TRUTH_SET_A.get(idx, {"answer": "?", "explanation": "-"})
        with Image.open(p) as im:
            items.append((f"A{idx:02d}", os.path.basename(p), im.copy(), gt_obj["answer"], gt_obj["explanation"]))

    rows = _evaluate_items(solver, items, profile_key, search_mode, auto_crop, delay_sec)
    deadline_sec = float(get_profile(profile_key).get("hard_deadline_sec", HARD_DEADLINE_SEC))
    return print_benchmark_table("SET A — 10 SOAL REKAMAN LIVE (ZERO-LEAKAGE)", rows, deadline_sec=deadline_sec)


def run_set_b(
    solver: QuizSolver,
    profile_key: str = DEFAULT_PROFILE,
    search_mode: str = DEFAULT_SEARCH_MODE,
    auto_crop: bool = True,
    delay_sec: float = 1.5,
) -> dict[str, Any]:
    """Run Set B benchmark over 15 unseen synthetic Shopee 12.12 cards."""
    items = [
        (
            item["id"],
            item["pillar"],
            render_synthetic_shopee_screen(item),
            item["answer"],
            item.get("explanation", "-"),
        )
        for item in UNSEEN_SET_B
    ]
    rows = _evaluate_items(solver, items, profile_key, search_mode, auto_crop, delay_sec)
    deadline_sec = float(get_profile(profile_key).get("hard_deadline_sec", HARD_DEADLINE_SEC))
    return print_benchmark_table("SET B — 15 SOAL BARU SINTETIS (UNSEEN 5 PILAR)", rows, deadline_sec=deadline_sec)


def run_dual_benchmark(
    solver: QuizSolver,
    which: str = "both",
    profile_key: str = DEFAULT_PROFILE,
    search_mode: str = DEFAULT_SEARCH_MODE,
    benchmark_dir: str | None = None,
    auto_crop: bool = True,
    delay_sec: float = 1.5,
    smoke_test: bool = True,
) -> dict[str, Any]:
    """Warm up pool, optionally run smoke test, and execute Set A / Set B benchmarks."""
    ok_w, codes_w, ms_w, bal = solver.client.warmup_pool()
    bal_str = f"${bal['balance']:.4f}" if (bal and bal.get("balance") is not None) else "N/A"
    print(f"[BENCHMARK] Warmup TLS: {'OK' if ok_w else codes_w} ({ms_w}ms) | Saldo SumoPod: {bal_str}")
    print(f"[BENCHMARK] Profil: {profile_key} | Search Mode: {search_mode}\n")

    summary: dict[str, Any] = {"balance": bal}
    if smoke_test:
        summary["smoke"] = run_smoke_test(solver, profile_key=profile_key, search_mode=search_mode)
        if delay_sec > 0:
            time.sleep(delay_sec)

    if which in ("a", "both"):
        summary["set_a"] = run_set_a(
            solver,
            benchmark_dir=benchmark_dir,
            profile_key=profile_key,
            search_mode=search_mode,
            auto_crop=auto_crop,
            delay_sec=delay_sec,
        )
    if which in ("b", "both"):
        summary["set_b"] = run_set_b(
            solver,
            profile_key=profile_key,
            search_mode=search_mode,
            auto_crop=auto_crop,
            delay_sec=delay_sec,
        )
    return summary
