"""Dual Benchmark Suite (Set A recorded screenshots + Set B 15 unseen synthetic Shopee cards)."""

from __future__ import annotations

import base64
import glob
import io
import json
import os
import re
import textwrap
import time
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .config import (
    DEFAULT_PROFILE,
    DEFAULT_SEARCH_MODE,
    HARD_DEADLINE_SEC,
    VISION_MAX_LONG_EDGE,
    VISION_MIN_LONG_EDGE,
    VISION_MIN_WIDTH,
    get_profile,
    is_colab,
)
from .ocr_guard import (
    StructuredCardOCR,
    classify_card_risk,
    detect_white_card_bbox,
    encode_vision_card,
    extract_ocr_question_and_options,
    extract_structured_card_ocr,
    measure_card_dark_p5,
    render_card_zones_overlay,
    run_local_ocr_guard,
)
from .solver import QuizSolver

_SESSION_IMG_EXTS = {".png", ".jpg", ".jpeg", ".webp"}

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
    info = detect_white_card_bbox(pil_img)
    return bool(info["found"]), int(info["top_pct"]), int(info["bot_pct"])


_FONT_PATH_CACHE: dict[bool, str | None] = {}


def _resolve_sans_font_path(bold: bool = False) -> str | None:
    """Resolve highest-priority Latin geometric/humanist sans-serif TTF font path."""
    if bold in _FONT_PATH_CACHE:
        return _FONT_PATH_CACHE[bold]
    candidates = (
        [
            "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
            "/usr/share/fonts/opentype/noto/NotoSans-Bold.ttf",
            "/usr/share/fonts/truetype/roboto/unhinted/RobotoTTF/Roboto-Bold.ttf",
            "/usr/share/fonts/truetype/roboto/Roboto-Bold.ttf",
            "/usr/share/fonts/truetype/ubuntu/Ubuntu-B.ttf",
            "/usr/share/fonts/truetype/ubuntu/Ubuntu-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
            "/usr/share/fonts/opentype/noto/NotoSans-Regular.ttf",
            "/usr/share/fonts/truetype/roboto/unhinted/RobotoTTF/Roboto-Regular.ttf",
            "/usr/share/fonts/truetype/roboto/Roboto-Regular.ttf",
            "/usr/share/fonts/truetype/ubuntu/Ubuntu-R.ttf",
            "/usr/share/fonts/truetype/ubuntu/Ubuntu-Regular.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
    )
    resolved: str | None = None
    for fp in candidates:
        if os.path.exists(fp):
            resolved = fp
            break
    _FONT_PATH_CACHE[bold] = resolved
    return resolved


def _load_font(size: int, bold: bool = False) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    fp = _resolve_sans_font_path(bold=bold)
    if fp:
        try:
            return ImageFont.truetype(fp, size)
        except Exception:
            pass
    return ImageFont.load_default()


def _render_sunburst_bg(w: int, h: int) -> Image.Image:
    """Render warm Shopee orange-to-yellow diagonal sunburst background via vectorized NumPy."""
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    dx = xx - 0.50
    dy = yy - 0.20
    theta = np.arctan2(dy, dx)
    rays = 0.5 + 0.5 * np.cos(18.0 * theta + 0.35 * dy)
    warmth = np.clip(0.35 * rays + 0.65 * (1.0 - 0.55 * yy), 0.0, 1.0)
    r = np.clip(246.0 + 9.0 * warmth, 236.0, 255.0).astype(np.uint8)
    g = np.clip(114.0 + 62.0 * warmth, 110.0, 184.0).astype(np.uint8)
    b = np.clip(20.0 + 28.0 * warmth, 18.0, 52.0).astype(np.uint8)
    return Image.fromarray(np.stack((r, g, b), axis=2), mode="RGB")


def _wrap_text_px(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont | ImageFont.FreeTypeFont,
    max_width: float,
    max_lines: int = 4,
) -> list[str]:
    """Wrap prose cleanly by measured pixel width so lines stay within card margins."""
    words = (text or "").split()
    if not words:
        return [""]
    lines: list[str] = []
    cur = words[0]
    for word in words[1:]:
        cand = f"{cur} {word}"
        if draw.textlength(cand, font=font) <= max_width:
            cur = cand
        else:
            lines.append(cur)
            cur = word
    lines.append(cur)
    if len(lines) > max_lines:
        kept = lines[: max_lines - 1]
        tail = " ".join(lines[max_lines - 1 :])
        while tail and draw.textlength(tail, font=font) > max_width and " " in tail:
            tail = tail.rsplit(" ", 1)[0]
        kept.append(tail)
        return kept
    return lines


def _draw_padlock_icon(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    size: int,
    color: tuple[int, int, int],
) -> None:
    """Draw a clean vector padlock icon (top shackle arc + rounded lock body)."""
    stroke = max(2, size // 6)
    shackle_w = max(8, int(round(size * 0.62)))
    shackle_h = max(8, int(round(size * 0.56)))
    sx1 = x + (size - shackle_w) // 2
    sx2 = sx1 + shackle_w
    sy1 = y
    sy2 = y + shackle_h
    draw.arc([sx1, sy1, sx2, sy2], start=180, end=0, fill=color, width=stroke)

    body_y1 = y + int(round(size * 0.38))
    body_x1 = x + max(1, int(round(size * 0.12)))
    body_x2 = x + size - max(1, int(round(size * 0.12)))
    body_y2 = y + size
    draw.rounded_rectangle(
        [body_x1, body_y1, body_x2, body_y2],
        radius=max(2, size // 7),
        fill=color,
    )


def render_synthetic_shopee_screen(item: dict[str, Any]) -> Image.Image:
    """Render a high-fidelity 9:20 (540x1200, 2x supersampled) Shopee 12.12 phone screen."""
    out_w, out_h = 540, 1200
    s = 2
    w, h = out_w * s, out_h * s
    img = _render_sunburst_bg(w, h)
    draw = ImageDraw.Draw(img)

    f_header = _load_font(20 * s, bold=True)
    f_badge_12 = _load_font(12 * s, bold=True)
    f_banner = _load_font(12 * s, bold=False)
    f_stat_lbl = _load_font(11 * s, bold=False)
    f_stat_val = _load_font(15 * s, bold=True)
    f_small = _load_font(13 * s, bold=False)
    f_small_bold = _load_font(13 * s, bold=True)
    f_timer = _load_font(22 * s, bold=True)
    f_q = _load_font(18 * s, bold=True)
    f_lock = _load_font(12 * s, bold=True)
    f_opt = _load_font(16 * s, bold=False)
    f_opt_badge = _load_font(16 * s, bold=True)
    f_chat = _load_font(13 * s, bold=False)

    mode_str = str(item.get("mode") or item.get("style") or "active").strip().lower()
    is_spec = mode_str == "spectator"

    id_digits = "".join(ch for ch in str(item.get("id", "1")) if ch.isdigit())
    seed_num = int(id_digits) if id_digits else 1
    soal_idx = ((seed_num - 1) % 10) + 1
    timer_sec = (5 + (seed_num % 5)) if is_spec else (6 + (seed_num % 9))

    # 1. Shared Android status bar + Kuis Shopee header badge
    draw.rectangle([0, 0, w, 36 * s], fill=(16, 16, 16))
    draw.text((18 * s, 10 * s), "12:12   SM-A725F", fill=(235, 235, 235), font=f_small)
    # Signal & battery pills on top-right
    for b_idx in range(4):
        bx = w - (66 - b_idx * 6) * s
        bh = (5 + b_idx * 3) * s
        draw.rectangle([bx, (24 * s) - bh, bx + 4 * s, 24 * s], fill=(230, 230, 230))
    draw.rounded_rectangle([w - 38 * s, 11 * s, w - 16 * s, 24 * s], radius=3 * s, outline=(230, 230, 230), width=2)
    draw.rectangle([w - 36 * s, 13 * s, w - 21 * s, 22 * s], fill=(230, 230, 230))

    draw.text((26 * s, 52 * s), "Kuis Shopee", fill=(255, 252, 240), font=f_header)
    pill_12_x = 152 * s
    draw.rounded_rectangle([pill_12_x, 54 * s, pill_12_x + 48 * s, 78 * s], radius=8 * s, fill=(255, 240, 175))
    draw.text((pill_12_x + 7 * s, 58 * s), "12.12", fill=(214, 72, 16), font=f_badge_12)

    card_x1 = 24 * s
    card_x2 = w - 24 * s
    inner_pad_x = 22 * s
    content_x1 = card_x1 + inner_pad_x
    content_x2 = card_x2 - inner_pad_x
    text_max_w = float(content_x2 - content_x1)

    q_lines = _wrap_text_px(draw, item["question"], f_q, text_max_w, max_lines=4)
    opt_wrap_w = float(content_x2 - (card_x1 + 92 * s) - 10 * s)
    opt_lines_map: dict[str, list[str]] = {
        ltr: _wrap_text_px(draw, str(item["options"][ltr]), f_opt, opt_wrap_w, max_lines=2)
        for ltr in ("A", "B", "C", "D")
    }

    # 2. Mode-specific header banners + Quiz card geometry
    if is_spec:
        # Spectator banner + white stats card + Soal X/10 dashes above card_y=26.5%
        draw.rounded_rectangle([card_x1, 102 * s, card_x2, 148 * s], radius=14 * s, fill=(255, 255, 255))
        spec_msg = "Mode Penonton — Tonton sampai akhir kuis untuk dapat Koin/Voucher"
        msg_w = draw.textlength(spec_msg, font=f_banner)
        draw.text((card_x1 + max(12 * s, int((card_x2 - card_x1 - msg_w) / 2)), 117 * s), spec_msg, fill=(90, 90, 90), font=f_banner)

        draw.rounded_rectangle([card_x1, 160 * s, card_x2, 236 * s], radius=14 * s, fill=(255, 255, 255))
        draw.line([(w // 2, 174 * s), (w // 2, 222 * s)], fill=(230, 230, 230), width=2)
        draw.text((card_x1 + 20 * s, 172 * s), "Pemain Saat Ini", fill=(115, 115, 115), font=f_stat_lbl)
        draw.text((card_x1 + 20 * s, 193 * s), "24.813", fill=(55, 55, 55), font=f_stat_val)
        draw.text((w // 2 + 20 * s, 172 * s), "Potensi Koinmu", fill=(115, 115, 115), font=f_stat_lbl)
        draw.text((w // 2 + 20 * s, 193 * s), "12.500", fill=(55, 55, 55), font=f_stat_val)

        # Clean sunburst gap before main card: Soal X/10 + progress dashes
        soal_y = 256 * s
        card_top = 318 * s  # 26.5% of 1200*2
    else:
        # Active blue stats bar + Soal X/10 dashes above card_y=23.8%
        draw.rounded_rectangle([card_x1, 108 * s, card_x2, 200 * s], radius=16 * s, fill=(37, 111, 214))
        draw.line([(w // 2, 124 * s), (w // 2, 184 * s)], fill=(86, 148, 232), width=2)
        draw.text((card_x1 + 22 * s, 122 * s), "Pemain Saat Ini", fill=(215, 232, 255), font=f_stat_lbl)
        draw.text((card_x1 + 22 * s, 145 * s), "142.310", fill=(255, 255, 255), font=f_stat_val)
        draw.text((w // 2 + 22 * s, 122 * s), "Potensi Koinmu", fill=(215, 232, 255), font=f_stat_lbl)
        draw.text((w // 2 + 22 * s, 145 * s), "2.150", fill=(255, 255, 255), font=f_stat_val)

        soal_y = 218 * s
        card_top = 286 * s  # 23.8% of 1200*2

    # Shared "Soal X/10" label + 10 horizontal progress dashes
    draw.text((card_x1 + 4 * s, soal_y), f"Soal {soal_idx}/10", fill=(255, 255, 255), font=f_small_bold)
    dash_y1 = soal_y + 24 * s
    dash_y2 = dash_y1 + 5 * s
    dash_gap = 6 * s
    dash_w = ((card_x2 - card_x1) - 9 * dash_gap) / 10.0
    for d_i in range(10):
        dx1 = int(round(card_x1 + d_i * (dash_w + dash_gap)))
        dx2 = int(round(dx1 + dash_w))
        d_col = (255, 255, 255) if d_i < soal_idx else (255, 206, 138)
        draw.rounded_rectangle([dx1, dash_y1, dx2, dash_y2], radius=3 * s, fill=d_col)

    # Pre-compute exact card height from wrapped lines so card_bot sits accurately at ~62-69%
    timer_block_h = 72 * s
    q_block_h = len(q_lines) * (25 * s) + 12 * s
    lock_block_h = (36 * s + 14 * s) if is_spec else 0
    opt_gap = (11 * s) if is_spec else (12 * s)
    opt_heights = [max(52 * s if is_spec else 54 * s, 26 * s + len(opt_lines_map[l]) * 21 * s) for l in ("A", "B", "C", "D")]
    total_opts_h = sum(opt_heights) + 3 * opt_gap
    min_card_bot = int(h * (0.67 if is_spec else 0.62))
    natural_card_bot = card_top + 20 * s + timer_block_h + q_block_h + lock_block_h + total_opts_h + 22 * s
    card_bot = min(int(h * (0.70 if is_spec else 0.66)), max(min_card_bot, natural_card_bot))

    draw.rounded_rectangle([card_x1, card_top, card_x2, card_bot], radius=28 * s, fill=(255, 255, 255))

    # 3. Inside Card: Countdown Timer Circle (+ Active Progress Bar)
    y = card_top + 20 * s
    if is_spec:
        tc_d = 56 * s
        draw.ellipse([content_x1, y, content_x1 + tc_d, y + tc_d], outline=(204, 204, 204), width=3 * s)
        t_str = str(timer_sec)
        tb = draw.textbbox((0, 0), t_str, font=f_timer)
        tw, th = tb[2] - tb[0], tb[3] - tb[1]
        draw.text((content_x1 + (tc_d - tw) // 2 - tb[0], y + (tc_d - th) // 2 - tb[1]), t_str, fill=(85, 85, 85), font=f_timer)
        y += timer_block_h
    else:
        tc_d = 58 * s
        draw.ellipse([content_x1, y, content_x1 + tc_d, y + tc_d], outline=(45, 116, 218), width=4 * s)
        t_str = str(timer_sec)
        tb = draw.textbbox((0, 0), t_str, font=f_timer)
        tw, th = tb[2] - tb[0], tb[3] - tb[1]
        draw.text((content_x1 + (tc_d - tw) // 2 - tb[0], y + (tc_d - th) // 2 - tb[1]), t_str, fill=(45, 116, 218), font=f_timer)

        bar_x1 = content_x1 + tc_d + 16 * s
        bar_x2 = content_x2
        draw.text((bar_x1, y + 6 * s), "Detik Tersisa", fill=(74, 74, 74), font=f_small)
        draw.rounded_rectangle([bar_x1, y + 32 * s, bar_x2, y + 42 * s], radius=5 * s, fill=(234, 234, 234))
        fill_frac = min(0.92, max(0.35, timer_sec / 15.0))
        fill_x2 = bar_x1 + int(round((bar_x2 - bar_x1) * fill_frac))
        draw.rounded_rectangle([bar_x1, y + 32 * s, fill_x2, y + 42 * s], radius=5 * s, fill=(45, 116, 218))
        y += timer_block_h

    # 4. Inside Card: Question Text
    q_color = (72, 72, 72) if is_spec else (26, 26, 26)
    for ln in q_lines:
        draw.text((content_x1, y), ln, fill=q_color, font=f_q)
        y += 25 * s
    y += 12 * s

    # 5. Inside Card (Spectator): Lock Banner Pill with Vector Padlock + Bold Text
    if is_spec:
        lock_h = 36 * s
        draw.rounded_rectangle([content_x1, y, content_x2, y + lock_h], radius=8 * s, fill=(238, 238, 238))
        lock_msg = "Hanya pemain aktif yang bisa menjawab"
        icon_sz = 14 * s
        icon_gap = 8 * s
        txt_w = draw.textlength(lock_msg, font=f_lock)
        group_w = icon_sz + icon_gap + txt_w
        gx = content_x1 + int(round(((content_x2 - content_x1) - group_w) / 2.0))
        _draw_padlock_icon(draw, gx, y + (lock_h - icon_sz) // 2, icon_sz, (72, 72, 72))
        tb = draw.textbbox((0, 0), lock_msg, font=f_lock)
        draw.text((gx + icon_sz + icon_gap, y + (lock_h - (tb[3] - tb[1])) // 2 - tb[1]), lock_msg, fill=(72, 72, 72), font=f_lock)
        y += lock_h + 14 * s

    # 6. Inside Card: 4 Option Rows
    for ltr, opt_h in zip(("A", "B", "C", "D"), opt_heights):
        if is_spec:
            box_bg = (246, 246, 246)
            border_col = (184, 184, 184)
        else:
            box_bg = (255, 255, 255)
            border_col = (220, 220, 220)
        draw.rounded_rectangle(
            [content_x1, y, content_x2, y + opt_h],
            radius=12 * s,
            fill=box_bg,
            outline=border_col,
            width=max(2, int(round(1.5 * s))),
        )
        o_lines = opt_lines_map[ltr]
        text_block_h = len(o_lines) * (21 * s)
        text_y0 = y + max(10 * s, (opt_h - text_block_h) // 2)

        if is_spec:
            # Plain unboxed regular-weight gray letter with generous horizontal gap
            draw.text((content_x1 + 18 * s, text_y0), ltr, fill=(110, 110, 110), font=f_opt)
            for idx_l, oln in enumerate(o_lines):
                draw.text((content_x1 + 66 * s, text_y0 + idx_l * (21 * s)), oln, fill=(110, 110, 110), font=f_opt)
        else:
            badge_sz = 34 * s
            bx1 = content_x1 + 12 * s
            by1 = y + (opt_h - badge_sz) // 2
            draw.rounded_rectangle([bx1, by1, bx1 + badge_sz, by1 + badge_sz], radius=8 * s, fill=(235, 243, 255))
            lb = draw.textbbox((0, 0), ltr, font=f_opt_badge)
            lw, lh = lb[2] - lb[0], lb[3] - lb[1]
            draw.text((bx1 + (badge_sz - lw) // 2 - lb[0], by1 + (badge_sz - lh) // 2 - lb[1]), ltr, fill=(45, 116, 218), font=f_opt_badge)
            for idx_l, oln in enumerate(o_lines):
                draw.text((bx1 + badge_sz + 14 * s, text_y0 + idx_l * (21 * s)), oln, fill=(31, 31, 31), font=f_opt)
        y += opt_h + opt_gap

    # 7. Dummy Viewer Live-Chat Pills below card (y > 70%) + bottom input bar
    chat_y = max(card_bot + 26 * s, int(h * 0.72))
    for sample_chat in ("e***7: C", "d***i: A", "k***9: B", "z***4: D"):
        if chat_y + 30 * s < h - 80 * s:
            pw = int(round(draw.textlength(sample_chat, font=f_chat))) + 28 * s
            draw.rounded_rectangle([24 * s, chat_y, 24 * s + pw, chat_y + 30 * s], radius=14 * s, fill=(198, 96, 22))
            draw.text((38 * s, chat_y + 7 * s), sample_chat, fill=(255, 255, 255), font=f_chat)
        chat_y += 38 * s

    # Bottom fake chat input bar & Android nav bar
    draw.rounded_rectangle([24 * s, h - 98 * s, w - 90 * s, h - 62 * s], radius=18 * s, fill=(192, 92, 20))
    draw.text((40 * s, h - 88 * s), "Kirim komentar...", fill=(255, 228, 196), font=f_chat)
    draw.rectangle([0, h - 46 * s, w, h], fill=(18, 18, 18))

    return img.resize((out_w, out_h), Image.LANCZOS)


def _extract_raw_card_and_vision_jpeg(
    pil_img: Image.Image,
    auto_crop: bool = True,
) -> tuple[Image.Image, bytes, str, str]:
    """Return (raw_pre_stretch_card_rgb, vision_jpeg_bytes, crop_tag, card_mode)."""
    im = pil_img.convert("RGB")
    w, h = im.size
    crop_info = "FULL"
    card_mode = ""
    if auto_crop and h > int(w * 1.45):
        det = detect_white_card_bbox(im)
        im = im.crop(det["bbox"])
        crop_info = str(det["tag"])
        card_mode = str(det.get("mode") or "")
    else:
        p5, dark_cnt = measure_card_dark_p5(im)
        card_mode = "SPECTATOR" if (dark_cnt >= 30 and 65.0 < p5 < 210.0) else "ACTIVE"
    encoded, _meta = encode_vision_card(
        im,
        min_long_edge=VISION_MIN_LONG_EDGE,
        max_long_edge=VISION_MAX_LONG_EDGE,
        min_width=VISION_MIN_WIDTH,
        enhance_low_contrast=True,
    )
    return im, encoded, crop_info, card_mode


def crop_and_encode(pil_img: Image.Image, auto_crop: bool = True) -> tuple[bytes, str]:
    """Auto-crop white card from portrait screenshot, enhance Spectator contrast, and encode 4:4:4 JPEG."""
    _, encoded, crop_info, _ = _extract_raw_card_and_vision_jpeg(pil_img, auto_crop=auto_crop)
    return encoded, crop_info


def print_benchmark_table(
    title: str,
    rows: list[dict[str, Any]],
    deadline_sec: float = HARD_DEADLINE_SEC,
    profile_key: str | None = None,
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
    tri_weight_cnt = sum(1 for r in rows if r["dec"] in ("TRI-WEIGHTED", "TRI-PUN-OVERRIDE"))
    tri_single_cnt = sum(1 for r in rows if r["dec"] == "TRI-SINGLE")
    eco_solo_cnt = sum(1 for r in rows if r["dec"] in ("ECO-SOLO", "ECO-SOLO-FAST", "ECO-SOLO-VERIFIED"))
    eco_cons_cnt = sum(1 for r in rows if r["dec"] == "ECO-CONSENSUS")
    eco_ver_cnt = sum(1 for r in rows if r["dec"] in ("ECO-VERIFY", "ECO-PUN-OVERRIDE"))
    eco_single_cnt = sum(1 for r in rows if r["dec"] in ("ECO-SINGLE", "EMERGENCY-RESCUE"))
    hedge_cnt = sum(1 for r in rows if r.get("hedged"))
    hedge_wins = sum(1 for r in rows if "HEDGE" in r["dec"])
    partial_cnt = sum(1 for r in rows if r["dec"] == "STREAM-PARTIAL")
    fallback_cnt = sum(1 for r in rows if r["dec"] == "LOW-CONF-FALLBACK")
    err_cnt = sum(1 for r in rows if r["got"] == "ERR")
    web_cnt = sum(1 for r in rows if r.get("search_used"))
    text_only_cnt = sum(1 for r in rows if str(r.get("payload_mode") or "").upper() == "TEXT-ONLY")
    vision_cnt = sum(1 for r in rows if str(r.get("payload_mode") or "").upper() != "TEXT-ONLY")

    pass_confs = [float(r["conf"]) for r in graded if r["ok"]]
    fail_rows = [r for r in graded if not r["ok"]]
    fail_confs = [float(r["conf"]) for r in fail_rows]
    overconf_fail_cnt = sum(1 for r in fail_rows if float(r.get("conf", 0)) >= 80.0)
    flagged_fail_cnt = sum(1 for r in fail_rows if bool(r.get("needs_check")) or float(r.get("conf", 0)) < 70.0)

    is_eco_summary = (profile_key == "eco_smart") or (
        profile_key != "pay_to_win"
        and (eco_solo_cnt + eco_cons_cnt + eco_ver_cnt + eco_single_cnt) > 0
        and (tri_cons_cnt + tri_maj_cnt + tri_weight_cnt + tri_single_cnt) == 0
    )
    if is_eco_summary:
        route_summary = (
            f"EcoSolo = {eco_solo_cnt} | EcoCons = {eco_cons_cnt} | EcoVer = {eco_ver_cnt} | "
            f"EcoSng = {eco_single_cnt} | Hedge = {hedge_cnt} (menang {hedge_wins})"
        )
    else:
        route_summary = (
            f"TriCons = {tri_cons_cnt} | TriMaj = {tri_maj_cnt} | "
            f"TriWgt = {tri_weight_cnt} | TriSng = {tri_single_cnt}"
        )

    print(
        f"RINGKASAN {title}: Akurasi = {n_pass}/{len(graded)} ({100 * n_pass / max(1, len(graded)):.0f}%) | "
        f"Rata-rata Conf = {avg_c:.0f}% | {route_summary} | "
        f"WebSearch = {web_cnt} | TextOnly = {text_only_cnt} | Vision = {vision_cnt} | "
        f"Part = {partial_cnt} | FB = {fallback_cnt} | ERR = {err_cnt} | "
        f"Rata-rata Waktu = {avg_s:.2f}d | Maks = {max_s:.2f}d | Lolos <={deadline_sec:.1f}d = {under_b}/{len(secs)}"
    )

    print(f"\n--- AUDIT PERBANDINGAN PENJELASAN ({title}) ---")
    for r in rows:
        risk_tag = f" [RISK:{r.get('risk_reason', 'yes')}]" if r.get("is_risky") else ""
        votes_tag = f" | votes={r['votes_str']}" if r.get("votes_str") else ""
        alt_tag = f" | Alt: {r['alt_letter']}" if r.get("alt_letter") else ""
        is_flagged = (not r["ok"]) or (r["conf"] < 85) or bool(r.get("needs_check"))
        flag = f" [PERLU CEK{alt_tag}]" if is_flagged else ""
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
        "sum_sec": round(sum(secs), 4),
        "timed_count": len(secs),
        "avg_conf": round(avg_c, 1),
        "sum_conf": sum(confs),
        "conf_count": len(confs),
        "pass_conf_sum": sum(pass_confs),
        "pass_conf_count": len(pass_confs),
        "fail_conf_sum": sum(fail_confs),
        "fail_conf_count": len(fail_confs),
        "overconf_fail_count": overconf_fail_cnt,
        "flagged_fail_count": flagged_fail_cnt,
        "deadline_sec": deadline_sec,
        "under_deadline": under_b,
        "tri_consensus": tri_cons_cnt,
        "tri_majority": tri_maj_cnt,
        "tri_weighted": tri_weight_cnt,
        "tri_single": tri_single_cnt,
        "eco_solo": eco_solo_cnt,
        "eco_consensus": eco_cons_cnt,
        "eco_verify": eco_ver_cnt,
        "eco_single": eco_single_cnt,
        "hedges": hedge_cnt,
        "hedge_wins": hedge_wins,
        "partials": partial_cnt,
        "fallbacks": fallback_cnt,
        "errs": err_cnt,
        "web_searches": web_cnt,
        "text_only_count": text_only_cnt,
        "vision_count": vision_cnt,
        "card_answers": {str(r["no"]): str(r["got"]) for r in rows},
    }


_DRY_CHROME_LEAK_RE = re.compile(
    r"(?:(?:de?t)?ik\s+tersisa|hanya\s+pemain\s+aktif|pemain\s+aktif|mode\s+penonton|[-—–_=~]{4,})",
    re.I,
)


def _summarize_dry_run_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "total": len(rows),
        "complete_count": sum(1 for r in rows if r.get("ocr_complete")),
        "chrome_leaks": sum(1 for r in rows if r.get("chrome_leak")),
        "sum_ocr_ms": sum(int(r.get("ocr_ms") or 0) for r in rows),
        "dry_run_crops": True,
    }


def _evaluate_items(
    solver: QuizSolver | None,
    items: list[tuple[str, str, Image.Image, str, str]],
    profile_key: str,
    search_mode: str,
    auto_crop: bool,
    delay_sec: float,
    dump_crops_dir: str | Path | None = None,
    dry_run_crops: bool = False,
    section_tag: str = "set",
    force_vision: bool = False,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    dump_path = Path(dump_crops_dir) if dump_crops_dir else None
    zones_path = (dump_path / "zones") if dump_path is not None else None
    if dump_path is not None:
        dump_path.mkdir(parents=True, exist_ok=True)
    if zones_path is not None and (dry_run_crops or solver is None):
        zones_path.mkdir(parents=True, exist_ok=True)
    safe_sec = re.sub(r"[^A-Za-z0-9._-]+", "_", section_tag).strip("_") or "card"

    for idx, (no, label, pil_img, exp, gt_reason) in enumerate(items, start=1):
        raw_card_rgb, img_bytes, crop_tag, card_mode = _extract_raw_card_and_vision_jpeg(pil_img, auto_crop=auto_crop)
        if dump_path is not None:
            (dump_path / f"{safe_sec}_{no}.jpg").write_bytes(img_bytes)

        if dry_run_crops or solver is None:
            with Image.open(io.BytesIO(img_bytes)) as enc_im:
                cw, ch = enc_im.size
            struct: StructuredCardOCR = extract_structured_card_ocr(raw_card_rgb, mode_hint=card_mode)
            if zones_path is not None:
                vis_im = render_card_zones_overlay(raw_card_rgb, struct)
                vis_im.save(zones_path / f"{safe_sec}_{no}_zones.jpg", format="JPEG", quality=92)
            is_risky, risk_reason = classify_card_risk(struct.clean_text, structured=struct)
            q_txt = struct.question or ""
            opts = struct.options or {}
            opts_line = " | ".join(f"{k}. {opts.get(k, '')}" for k in ("A", "B", "C", "D"))
            ocr_complete = bool(q_txt.strip()) and all(bool(str(opts.get(k, "")).strip()) for k in ("A", "B", "C", "D"))
            combined_fields = " ".join([q_txt] + [str(opts.get(k, "")) for k in ("A", "B", "C", "D")])
            chrome_leak = bool(_DRY_CHROME_LEAK_RE.search(combined_fields))
            print(
                f"[DRY-CROP {section_tag} {no}] {crop_tag} | {cw}x{ch} ({len(img_bytes) / 1024:.1f}KB) "
                f"| ocr={struct.ocr_ms}ms spec={struct.is_spectator} risk={risk_reason} | exp={exp}\n"
                f"  Q: {q_txt or '(empty)'}\n"
                f"  Opsi: {opts_line}",
                flush=True,
            )
            rows.append(
                {
                    "no": no,
                    "label": label,
                    "crop": crop_tag,
                    "exp": exp,
                    "got": "-",
                    "ok": False,
                    "dec": "DRY-RUN-CROP",
                    "conf": 0,
                    "needs_check": False,
                    "is_risky": is_risky,
                    "risk_reason": risk_reason,
                    "votes_str": "",
                    "votes": {},
                    "think": 0,
                    "search_used": False,
                    "hedged": False,
                    "sec": 0.0,
                    "ocr_ms": struct.ocr_ms,
                    "ocr_complete": ocr_complete,
                    "chrome_leak": chrome_leak,
                    "ans": f"{cw}x{ch} ({len(img_bytes) / 1024:.1f}KB)",
                    "ai_reason": struct.clean_text,
                    "gt_reason": gt_reason,
                }
            )
            continue

        res, status = solver.solve_card_image(
            img_bytes=img_bytes,
            source="manual",
            profile_key=profile_key,
            search_mode=search_mode,
            stop_on_spectator=False,
            bypass_cache=True,
            raw_card_img=raw_card_rgb,
            force_vision=force_vision,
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
                "payload_mode": str(res.get("payload_mode") or "VISION"),
                "question_type": str(res.get("question_type") or ""),
                "alt_letter": str(res.get("alt_letter") or ""),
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


def has_live_benchmark_data(benchmark_dir: str | Path) -> bool:
    """Return True if benchmark_dir contains loose legacy images or session subfolders with images."""
    base = Path(benchmark_dir)
    if not base.is_dir():
        return False
    if _list_session_images(base):
        return True
    for s_dir in discover_live_sessions(base):
        if _list_session_images(s_dir):
            return True
    return False


def resolve_live_card_path(
    filename: str,
    preferred_session: str = "2026-11-30_1212",
    benchmark_dir: str | Path | None = None,
) -> Path | None:
    """Resolve a live screenshot path across preferred_session, legacy root, or sorted subfolders."""
    roots: list[Path] = []
    if benchmark_dir:
        roots.append(Path(benchmark_dir))
    else:
        for cand in (
            Path("benchmark_soal"),
            Path(__file__).resolve().parents[2] / "benchmark_soal",
            Path("/content/benchmark_soal"),
        ):
            if cand not in roots:
                roots.append(cand)

    for base in roots:
        if not base.is_dir():
            continue
        if preferred_session:
            pref_path = base / preferred_session / filename
            if pref_path.is_file():
                return pref_path
        root_path = base / filename
        if root_path.is_file():
            return root_path
        for child in sorted(base.iterdir(), key=lambda p: p.name):
            if not child.is_dir() or child.name.startswith((".", "__")):
                continue
            cand_path = child / filename
            if cand_path.is_file():
                return cand_path
    return None


def run_set_a(
    solver: QuizSolver | None,
    benchmark_dir: str | None = None,
    profile_key: str = DEFAULT_PROFILE,
    search_mode: str = DEFAULT_SEARCH_MODE,
    auto_crop: bool = True,
    delay_sec: float = 1.5,
    dump_crops_dir: str | Path | None = None,
    dry_run_crops: bool = False,
    force_vision: bool = False,
) -> dict[str, Any] | None:
    """Run Set A benchmark over loose root live quiz screenshots (silent when daily sessions exist)."""
    target_dir = benchmark_dir or ("/content/benchmark_soal" if is_colab() else "benchmark_soal")
    os.makedirs(target_dir, exist_ok=True)
    img_paths = [str(p) for p in _list_session_images(Path(target_dir))]
    sessions = discover_live_sessions(target_dir)
    if not img_paths and sessions:
        return None

    if not img_paths and not sessions and is_colab() and not dry_run_crops:
        print(f"[SET A] Folder {target_dir} kosong. Unggah screenshot rekaman (atau Cancel untuk lewati):", flush=True)
        try:
            from google.colab import files  # type: ignore[import-not-found]

            uploaded = files.upload()
            for fname, data in uploaded.items():
                with open(os.path.join(target_dir, fname), "wb") as f:
                    f.write(data)
            img_paths = [str(p) for p in _list_session_images(Path(target_dir))]
        except Exception as exc:
            print(f"[SET A] Dilewati ({exc}).", flush=True)

    if not img_paths:
        print(f"[SET A] Tidak ada gambar maupun sesi live di {target_dir}; Set A dilewati.", flush=True)
        return None

    items = []
    for idx, p in enumerate(img_paths, start=1):
        gt_obj = GROUND_TRUTH_SET_A.get(idx, {"answer": "?", "explanation": "-"})
        with Image.open(p) as im:
            items.append((f"A{idx:02d}", os.path.basename(p), im.convert("RGB").copy(), gt_obj["answer"], gt_obj["explanation"]))

    rows = _evaluate_items(
        solver,
        items,
        profile_key,
        search_mode,
        auto_crop,
        delay_sec,
        dump_crops_dir=dump_crops_dir,
        dry_run_crops=dry_run_crops,
        section_tag="set_a",
        force_vision=force_vision,
    )
    if dry_run_crops:
        return _summarize_dry_run_rows(rows)
    deadline_sec = float(get_profile(profile_key).get("hard_deadline_sec", HARD_DEADLINE_SEC))
    return print_benchmark_table("SET A — 2026-11-30 (10 SOAL LIVE)", rows, deadline_sec=deadline_sec, profile_key=profile_key)


def default_benchmark_dir() -> str:
    """Return default benchmark_soal directory for local or Colab runtime."""
    return "/content/benchmark_soal" if is_colab() else "benchmark_soal"


def discover_live_sessions(benchmark_dir: str | Path | None = None) -> list[Path]:
    """Discover daily session subfolders inside benchmark_soal/ sorted chronologically."""
    base = Path(benchmark_dir or default_benchmark_dir())
    if not base.is_dir():
        return []
    sessions: list[Path] = []
    for child in sorted(base.iterdir(), key=lambda p: p.name):
        if not child.is_dir() or child.name.startswith((".", "__")):
            continue
        has_manifest = (child / "manifest.json").is_file()
        has_images = any(f.is_file() and f.suffix.lower() in _SESSION_IMG_EXTS for f in child.iterdir())
        if has_manifest or has_images:
            sessions.append(child)
    return sessions


def resolve_session_dir(session_arg: str, benchmark_dir: str | Path | None = None) -> Path:
    """Resolve a session argument as an explicit directory path or a child of benchmark_soal/."""
    raw = Path(session_arg)
    if raw.exists() or os.sep in session_arg:
        return raw
    base = Path(benchmark_dir or default_benchmark_dir())
    return base / session_arg


def _list_session_images(session_dir: Path) -> list[Path]:
    if not session_dir.is_dir():
        return []
    return sorted(
        [p for p in session_dir.iterdir() if p.is_file() and p.suffix.lower() in _SESSION_IMG_EXTS],
        key=lambda p: p.name.lower(),
    )


def init_session_manifest(session_dir: str | Path) -> dict[str, Any]:
    """Scaffold or top up session_dir/manifest.json non-destructively using local OCR topic previews."""
    s_dir = Path(session_dir)
    s_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = s_dir / "manifest.json"

    existing: list[dict[str, Any]] = []
    seen_files: set[str] = set()
    if manifest_path.is_file():
        try:
            loaded = json.loads(manifest_path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                for entry in loaded:
                    if isinstance(entry, dict) and entry.get("file"):
                        fname = str(entry["file"])
                        existing.append(
                            {
                                "file": fname,
                                "answer": str(entry.get("answer") or ""),
                                "topic": str(entry.get("topic") or ""),
                                "reason": str(entry.get("reason") or ""),
                            }
                        )
                        seen_files.add(fname)
        except Exception as exc:
            print(f"[INIT-MANIFEST] WARNING: gagal membaca manifest lama ({exc}); membuat ulang.", flush=True)

    img_files = _list_session_images(s_dir)
    added: list[dict[str, Any]] = []
    for img_path in img_files:
        if img_path.name in seen_files:
            continue
        topic_preview = img_path.stem
        try:
            with Image.open(img_path) as im:
                cropped_bytes, _ = crop_and_encode(im, auto_crop=True)
            _, _, _, _, ocr_text = run_local_ocr_guard(cropped_bytes)
            q_txt, _ = extract_ocr_question_and_options(ocr_text)
            cleaned = " ".join((q_txt or ocr_text or "").split())
            if cleaned:
                topic_preview = cleaned[:64]
        except Exception:
            pass
        entry = {
            "file": img_path.name,
            "answer": "",
            "topic": topic_preview,
            "reason": "",
        }
        added.append(entry)
        seen_files.add(img_path.name)

    merged = existing + added
    manifest_path.write_text(json.dumps(merged, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"[INIT-MANIFEST] {manifest_path}: total={len(merged)} "
        f"(dipertahankan={len(existing)}, baru={len(added)})",
        flush=True,
    )
    return {
        "manifest_path": str(manifest_path),
        "session": s_dir.name,
        "total": len(merged),
        "preserved": len(existing),
        "added": len(added),
        "entries": merged,
    }


def load_live_session_items(
    session_dir: str | Path,
) -> list[tuple[str, str, Image.Image, str, str]]:
    """Load graded screenshots from session_dir/manifest.json, skipping empty answers with a warning."""
    s_dir = Path(session_dir)
    sess_name = s_dir.name
    manifest_path = s_dir / "manifest.json"
    if not manifest_path.is_file():
        print(
            f"[SESSION {sess_name}] WARNING: manifest.json belum ada. "
            f"Jalankan: python scripts/run_benchmark.py --init-manifest {s_dir}",
            flush=True,
        )
        return []

    try:
        raw_entries = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"[SESSION {sess_name}] WARNING: gagal parse manifest.json ({exc}); dilewati.", flush=True)
        return []

    if not isinstance(raw_entries, list):
        print(f"[SESSION {sess_name}] WARNING: format manifest.json harus JSON array; dilewati.", flush=True)
        return []

    items: list[tuple[str, str, Image.Image, str, str]] = []
    for idx, entry in enumerate(raw_entries, start=1):
        if not isinstance(entry, dict):
            continue
        fname = str(entry.get("file") or "").strip()
        if not fname:
            print(f"[SESSION {sess_name}] WARNING: entri #{idx} tidak punya 'file' (dilewati).", flush=True)
            continue
        ans = str(entry.get("answer") or "").strip().upper()
        if not ans:
            print(f"[SESSION {sess_name}] WARNING: skip {fname} — 'answer' masih kosong.", flush=True)
            continue
        if ans not in ("A", "B", "C", "D"):
            print(
                f"[SESSION {sess_name}] WARNING: skip {fname} — 'answer'={ans!r} tidak valid (harus A/B/C/D).",
                flush=True,
            )
            continue
        img_path = s_dir / fname
        if not img_path.is_file():
            print(f"[SESSION {sess_name}] WARNING: skip {fname} — file tidak ditemukan di {s_dir}.", flush=True)
            continue
        topic = str(entry.get("topic") or fname).strip()
        reason = str(entry.get("reason") or "-").strip() or "-"
        with Image.open(img_path) as im:
            items.append((f"L{idx:02d}", topic, im.convert("RGB").copy(), ans, reason))
    return items


def load_live_session_cards(session_dir: str | Path) -> list[dict[str, Any]]:
    """Load session manifest cards encoded as probe-ready dicts for Arbiter-Seat shootouts."""
    s_dir = Path(session_dir)
    tag = s_dir.name[-4:] if len(s_dir.name) >= 4 else s_dir.name
    items = load_live_session_items(s_dir)
    cards: list[dict[str, Any]] = []
    for no, topic, pil_img, expected, _reason in items:
        img_bytes, crop_info = crop_and_encode(pil_img, auto_crop=True)
        cards.append(
            {
                "id": f"{tag}-{no}",
                "expected": expected,
                "desc": topic,
                "source": f"{s_dir.name}/{no} [{crop_info}]",
                "img_bytes": img_bytes,
                "b64_img": base64.b64encode(img_bytes).decode("ascii"),
            }
        )
    return cards


def run_live_session(
    solver: QuizSolver | None,
    session_dir: str | Path,
    profile_key: str = DEFAULT_PROFILE,
    search_mode: str = DEFAULT_SEARCH_MODE,
    auto_crop: bool = True,
    delay_sec: float = 1.5,
    dump_crops_dir: str | Path | None = None,
    dry_run_crops: bool = False,
    force_vision: bool = False,
) -> dict[str, Any] | None:
    """Run benchmark for a single daily live session directory backed by manifest.json."""
    s_dir = Path(session_dir)
    items = load_live_session_items(s_dir)
    if not items and dry_run_crops:
        # In dry-run-crops mode, still inspect unlabelled screenshots so crops & OCR can be checked before labelling!
        raw_imgs = _list_session_images(s_dir)
        items = [
            (f"L{i:02d}", p.name, Image.open(p).convert("RGB"), "?", "-")
            for i, p in enumerate(raw_imgs, start=1)
        ]
    if not items:
        print(f"[SESSION {s_dir.name}] Tidak ada soal terlabel yang siap dijalankan; dilewati.", flush=True)
        return None
    rows = _evaluate_items(
        solver,
        items,
        profile_key,
        search_mode,
        auto_crop,
        delay_sec,
        dump_crops_dir=dump_crops_dir,
        dry_run_crops=dry_run_crops,
        section_tag=s_dir.name,
        force_vision=force_vision,
    )
    if dry_run_crops:
        return _summarize_dry_run_rows(rows)
    deadline_sec = float(get_profile(profile_key).get("hard_deadline_sec", HARD_DEADLINE_SEC))
    return print_benchmark_table(
        f"LIVE SESSION — {s_dir.name} ({len(items)} SOAL)",
        rows,
        deadline_sec=deadline_sec,
        profile_key=profile_key,
    )


def run_live_sessions(
    solver: QuizSolver | None,
    benchmark_dir: str | Path | None = None,
    profile_key: str = DEFAULT_PROFILE,
    search_mode: str = DEFAULT_SEARCH_MODE,
    auto_crop: bool = True,
    delay_sec: float = 1.5,
    dump_crops_dir: str | Path | None = None,
    dry_run_crops: bool = False,
    force_vision: bool = False,
) -> dict[str, dict[str, Any]]:
    """Auto-discover and run all chronological daily sessions under benchmark_dir."""
    sessions = discover_live_sessions(benchmark_dir)
    if not sessions:
        print(
            f"[LIVE-SESSIONS] Tidak ada subfolder sesi harian di {benchmark_dir or default_benchmark_dir()}.",
            flush=True,
        )
        return {}
    results: dict[str, dict[str, Any]] = {}
    for idx, s_dir in enumerate(sessions):
        if idx > 0 and delay_sec > 0 and not dry_run_crops:
            time.sleep(delay_sec)
        res = run_live_session(
            solver,
            session_dir=s_dir,
            profile_key=profile_key,
            search_mode=search_mode,
            auto_crop=auto_crop,
            delay_sec=delay_sec,
            dump_crops_dir=dump_crops_dir,
            dry_run_crops=dry_run_crops,
            force_vision=force_vision,
        )
        if res is not None:
            results[s_dir.name] = res
    return results


def format_cost_summary_line(
    start_balance: float | None,
    end_balance: float | None,
    text_only_count: int,
    vision_count: int,
    total_cards: int | None = None,
) -> str:
    """Format fault-tolerant live spend summary line for GRAND TOTAL REGRESSION SCOREBOARD."""
    n_cards = total_cards if total_cards is not None else (int(text_only_count) + int(vision_count))
    start_s = f"${float(start_balance):.4f}" if start_balance is not None else "N/A"
    end_s = f"${float(end_balance):.4f}" if end_balance is not None else "N/A"
    if start_balance is not None and end_balance is not None:
        spend = max(0.0, float(start_balance) - float(end_balance))
        per_card = (spend / float(n_cards)) if n_cards > 0 else 0.0
        spend_s = f"${spend:.4f} (${per_card:.4f} / card)"
    else:
        spend_s = "N/A"
    return (
        f"Cost Summary: Start={start_s} | End={end_s} | Actual Spend={spend_s} "
        f"| Text-Only={int(text_only_count)}/{n_cards} | Vision={int(vision_count)}/{n_cards}"
    )


def format_calibration_audit_lines(
    pass_conf_sum: float,
    pass_conf_count: int,
    fail_conf_sum: float,
    fail_conf_count: int,
    overconf_fail_count: int,
    flagged_fail_count: int,
) -> tuple[str, str]:
    """Format two-line epistemic confidence calibration audit for GRAND TOTAL SCOREBOARD."""
    if pass_conf_count > 0:
        avg_pass: float | None = pass_conf_sum / float(pass_conf_count)
        pass_s = f"{avg_pass:.1f}%"
    else:
        avg_pass = None
        pass_s = "N/A"

    if fail_conf_count > 0:
        avg_fail: float | None = fail_conf_sum / float(fail_conf_count)
        fail_s = f"{avg_fail:.1f}%"
    else:
        avg_fail = None
        fail_s = "N/A"

    if avg_pass is not None and avg_fail is not None:
        gap = avg_pass - avg_fail
        gap_s = f"{gap:+.1f}%"
    else:
        gap_s = "N/A"

    line1 = f"AvgConf(PASS): {pass_s} | AvgConf(FAIL): {fail_s} | Calibration Gap (PASS-FAIL): {gap_s}"
    line2 = (
        f"Overconfident-FAIL (>=80%): {int(overconf_fail_count)}/{int(fail_conf_count)} "
        f"| Properly-Flagged-FAIL (needs_check=True): {int(flagged_fail_count)}/{int(fail_conf_count)}"
    )
    return line1, line2


def print_grand_total_scoreboard(
    section_summaries: list[tuple[str, dict[str, Any]]],
    deadline_sec: float = HARD_DEADLINE_SEC,
    start_balance: float | None = None,
    end_balance: float | None = None,
    profile_key: str | None = None,
) -> dict[str, Any]:
    """Print aggregate Grand Total Regression Scoreboard across all tested sessions."""
    valid_sections = [(name, sec) for name, sec in section_summaries if isinstance(sec, dict) and sec.get("total")]
    width = 132

    tot_graded = 0
    tot_passed = 0
    tot_timed = 0
    tot_sum_sec = 0.0
    tot_max_sec = 0.0
    tot_sum_conf = 0.0
    tot_conf_cnt = 0
    tot_pass_conf_sum = 0.0
    tot_pass_conf_cnt = 0
    tot_fail_conf_sum = 0.0
    tot_fail_conf_cnt = 0
    tot_overconf_fail = 0
    tot_flagged_fail = 0
    tot_under = 0
    tot_tc = 0
    tot_tm = 0
    tot_tw = 0
    tot_ts = 0
    tot_es = 0
    tot_ec = 0
    tot_ev = 0
    tot_esng = 0
    tot_hdg = 0
    tot_part = 0
    tot_fb = 0
    tot_err = 0
    tot_text_only = 0
    tot_vision = 0

    for _sec_name, s in valid_sections:
        tot_graded += int(s.get("graded", 0))
        tot_passed += int(s.get("passed", 0))
        timed = int(s.get("timed_count", s.get("total", 0)))
        tot_timed += timed
        tot_sum_sec += float(s.get("sum_sec", s.get("avg_sec", 0.0) * timed))
        tot_max_sec = max(tot_max_sec, float(s.get("max_sec", 0.0)))
        conf_cnt = int(s.get("conf_count", s.get("total", 0)))
        tot_conf_cnt += conf_cnt
        tot_sum_conf += float(s.get("sum_conf", s.get("avg_conf", 0.0) * conf_cnt))
        tot_pass_conf_sum += float(s.get("pass_conf_sum", 0.0))
        tot_pass_conf_cnt += int(s.get("pass_conf_count", 0))
        tot_fail_conf_sum += float(s.get("fail_conf_sum", 0.0))
        tot_fail_conf_cnt += int(s.get("fail_conf_count", 0))
        tot_overconf_fail += int(s.get("overconf_fail_count", 0))
        tot_flagged_fail += int(s.get("flagged_fail_count", 0))
        tot_under += int(s.get("under_deadline", 0))
        tot_tc += int(s.get("tri_consensus", 0))
        tot_tm += int(s.get("tri_majority", 0))
        tot_tw += int(s.get("tri_weighted", 0))
        tot_ts += int(s.get("tri_single", 0))
        tot_es += int(s.get("eco_solo", 0))
        tot_ec += int(s.get("eco_consensus", 0))
        tot_ev += int(s.get("eco_verify", 0))
        tot_esng += int(s.get("eco_single", 0))
        tot_hdg += int(s.get("hedge_wins", s.get("hedges", 0)))
        tot_part += int(s.get("partials", 0))
        tot_fb += int(s.get("fallbacks", 0))
        tot_err += int(s.get("errs", 0))
        sec_text_only = int(s.get("text_only_count", 0))
        tot_text_only += sec_text_only
        tot_vision += int(s.get("vision_count", max(0, int(s.get("total", 0)) - sec_text_only)))

    use_eco_cols = (profile_key == "eco_smart") or (
        (tot_es + tot_ec + tot_ev + tot_esng) > 0 and (tot_tc + tot_tm + tot_tw + tot_ts) == 0
    )

    print("\n" + "#" * width)
    print("GRAND TOTAL REGRESSION SCOREBOARD")
    print("-" * width)
    if use_eco_cols:
        print(
            f"{'Session / Suite':<34} {'Pass/Graded':<12} {'Acc%':<7} {'AvgSec':<8} {'MaxSec':<8} "
            f"{f'<= {deadline_sec:.1f}d':<11} {'EcoSolo':<8} {'EcoCons':<8} {'EcoVer':<7} {'EcoSng':<7} {'Hedge':<6} {'Part':<5} {'FB':<4} {'ERR'}"
        )
    else:
        print(
            f"{'Session / Suite':<34} {'Pass/Graded':<12} {'Acc%':<7} {'AvgSec':<8} {'MaxSec':<8} "
            f"{f'<= {deadline_sec:.1f}d':<11} {'TriCons':<8} {'TriMaj':<7} {'TriWgt':<7} {'TriSng':<7} {'Part':<5} {'FB':<4} {'ERR'}"
        )
    print("-" * width)

    for sec_name, s in valid_sections:
        graded = int(s.get("graded", 0))
        passed = int(s.get("passed", 0))
        timed = int(s.get("timed_count", s.get("total", 0)))
        max_sec = float(s.get("max_sec", 0.0))
        under = int(s.get("under_deadline", 0))
        part = int(s.get("partials", 0))
        fb = int(s.get("fallbacks", 0))
        err = int(s.get("errs", 0))
        sec_acc = float(s.get("accuracy_pct", 0.0))
        sec_avg = float(s.get("avg_sec", 0.0))
        if use_eco_cols:
            es = int(s.get("eco_solo", 0))
            ec = int(s.get("eco_consensus", 0))
            ev = int(s.get("eco_verify", 0))
            esng = int(s.get("eco_single", 0))
            hdg = int(s.get("hedge_wins", s.get("hedges", 0)))
            print(
                f"{sec_name[:33]:<34} {f'{passed}/{graded}':<12} {f'{sec_acc:.1f}%':<7} "
                f"{f'{sec_avg:.2f}d':<8} {f'{max_sec:.2f}d':<8} {f'{under}/{timed}':<11} "
                f"{es:<8} {ec:<8} {ev:<7} {esng:<7} {hdg:<6} {part:<5} {fb:<4} {err}"
            )
        else:
            tc = int(s.get("tri_consensus", 0))
            tm = int(s.get("tri_majority", 0))
            tw = int(s.get("tri_weighted", 0))
            ts = int(s.get("tri_single", 0))
            print(
                f"{sec_name[:33]:<34} {f'{passed}/{graded}':<12} {f'{sec_acc:.1f}%':<7} "
                f"{f'{sec_avg:.2f}d':<8} {f'{max_sec:.2f}d':<8} {f'{under}/{timed}':<11} "
                f"{tc:<8} {tm:<7} {tw:<7} {ts:<7} {part:<5} {fb:<4} {err}"
            )

    tot_acc = round(100.0 * tot_passed / max(1, tot_graded), 1)
    tot_avg_sec = round(tot_sum_sec / max(1, tot_timed), 2)
    tot_avg_conf = round(tot_sum_conf / max(1, tot_conf_cnt), 1)
    print("-" * width)
    if use_eco_cols:
        print(
            f"{'GRAND TOTAL':<34} {f'{tot_passed}/{tot_graded}':<12} {f'{tot_acc:.1f}%':<7} "
            f"{f'{tot_avg_sec:.2f}d':<8} {f'{tot_max_sec:.2f}d':<8} {f'{tot_under}/{tot_timed}':<11} "
            f"{tot_es:<8} {tot_ec:<8} {tot_ev:<7} {tot_esng:<7} {tot_hdg:<6} {tot_part:<5} {tot_fb:<4} {tot_err}"
        )
    else:
        print(
            f"{'GRAND TOTAL':<34} {f'{tot_passed}/{tot_graded}':<12} {f'{tot_acc:.1f}%':<7} "
            f"{f'{tot_avg_sec:.2f}d':<8} {f'{tot_max_sec:.2f}d':<8} {f'{tot_under}/{tot_timed}':<11} "
            f"{tot_tc:<8} {tot_tm:<7} {tot_tw:<7} {tot_ts:<7} {tot_part:<5} {tot_fb:<4} {tot_err}"
        )
    print(format_cost_summary_line(start_balance, end_balance, tot_text_only, tot_vision))
    cal_l1, cal_l2 = format_calibration_audit_lines(
        tot_pass_conf_sum,
        tot_pass_conf_cnt,
        tot_fail_conf_sum,
        tot_fail_conf_cnt,
        tot_overconf_fail,
        tot_flagged_fail,
    )
    print("CONFIDENCE CALIBRATION AUDIT:")
    print(f"  {cal_l1}")
    print(f"  {cal_l2}")
    print("#" * width + "\n", flush=True)

    pass_conf_avg = round(tot_pass_conf_sum / tot_pass_conf_cnt, 1) if tot_pass_conf_cnt > 0 else None
    fail_conf_avg = round(tot_fail_conf_sum / tot_fail_conf_cnt, 1) if tot_fail_conf_cnt > 0 else None
    cal_gap = (
        round(pass_conf_avg - fail_conf_avg, 1)
        if (pass_conf_avg is not None and fail_conf_avg is not None)
        else None
    )
    actual_spend = (
        round(max(0.0, float(start_balance) - float(end_balance)), 4)
        if (start_balance is not None and end_balance is not None)
        else None
    )
    return {
        "sessions_count": len(valid_sections),
        "graded": tot_graded,
        "passed": tot_passed,
        "accuracy_pct": tot_acc,
        "avg_sec": tot_avg_sec,
        "max_sec": round(tot_max_sec, 2),
        "avg_conf": tot_avg_conf,
        "pass_conf_avg": pass_conf_avg,
        "fail_conf_avg": fail_conf_avg,
        "calibration_gap": cal_gap,
        "overconfident_fail_count": tot_overconf_fail,
        "flagged_fail_count": tot_flagged_fail,
        "fail_count": tot_fail_conf_cnt,
        "under_deadline": tot_under,
        "timed_count": tot_timed,
        "tri_consensus": tot_tc,
        "tri_majority": tot_tm,
        "tri_weighted": tot_tw,
        "tri_single": tot_ts,
        "eco_solo": tot_es,
        "eco_consensus": tot_ec,
        "eco_verify": tot_ev,
        "eco_single": tot_esng,
        "hedge_wins": tot_hdg,
        "partials": tot_part,
        "fallbacks": tot_fb,
        "errs": tot_err,
        "text_only_count": tot_text_only,
        "vision_count": tot_vision,
        "start_balance": start_balance,
        "end_balance": end_balance,
        "actual_spend": actual_spend,
    }


def run_set_b(
    solver: QuizSolver | None,
    profile_key: str = DEFAULT_PROFILE,
    search_mode: str = DEFAULT_SEARCH_MODE,
    auto_crop: bool = True,
    delay_sec: float = 1.5,
    dump_crops_dir: str | Path | None = None,
    dry_run_crops: bool = False,
    force_vision: bool = False,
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
    rows = _evaluate_items(
        solver,
        items,
        profile_key,
        search_mode,
        auto_crop,
        delay_sec,
        dump_crops_dir=dump_crops_dir,
        dry_run_crops=dry_run_crops,
        section_tag="set_b",
        force_vision=force_vision,
    )
    if dry_run_crops:
        return _summarize_dry_run_rows(rows)
    deadline_sec = float(get_profile(profile_key).get("hard_deadline_sec", HARD_DEADLINE_SEC))
    return print_benchmark_table(
        "SET B — 15 SOAL BARU SINTETIS (UNSEEN 5 PILAR)",
        rows,
        deadline_sec=deadline_sec,
        profile_key=profile_key,
    )


def run_dual_benchmark(
    solver: QuizSolver | None,
    which: str = "all",
    profile_key: str = DEFAULT_PROFILE,
    search_mode: str = DEFAULT_SEARCH_MODE,
    benchmark_dir: str | None = None,
    auto_crop: bool = True,
    delay_sec: float = 1.5,
    smoke_test: bool = True,
    session_name: str | None = None,
    dump_crops_dir: str | Path | None = None,
    dry_run_crops: bool = False,
    force_vision: bool = False,
) -> dict[str, Any]:
    """Warm up pool and run Set A, discovered daily live sessions, Set B, and Grand Total Scoreboard."""
    start_balance: float | None = None
    if not dry_run_crops and solver is not None:
        try:
            ok_w, codes_w, ms_w, bal = solver.client.warmup_pool()
        except Exception as exc:
            ok_w, codes_w, ms_w, bal = False, [type(exc).__name__], 0, None
        if isinstance(bal, dict) and bal.get("balance") is not None:
            start_balance = float(bal["balance"])
        elif hasattr(solver.client, "fetch_balance"):
            try:
                bal_f = solver.client.fetch_balance(timeout=5.0)
                if isinstance(bal_f, dict) and bal_f.get("balance") is not None:
                    bal = bal_f
                    start_balance = float(bal_f["balance"])
            except Exception:
                pass
        bal_str = f"${start_balance:.4f}" if start_balance is not None else "N/A"
        warm_status = "OK" if ok_w else f"WARN ({codes_w})"
        print(f"[BENCHMARK] Warmup TLS: {warm_status} ({ms_w}ms) | Saldo SumoPod: {bal_str}")
        print(f"[BENCHMARK] Profil: {profile_key} | Search Mode: {search_mode} | Set: {session_name or which}\n")
    else:
        bal = None
        print(
            f"[BENCHMARK] DRY-RUN CROP & OCR PREVIEW (0 API calls) | Set: {session_name or which}"
            + (f" | Dump: {dump_crops_dir}" if dump_crops_dir else "")
            + "\n",
            flush=True,
        )

    summary: dict[str, Any] = {"balance": bal, "sessions": {}, "dry_run_crops": bool(dry_run_crops)}
    section_summaries: list[tuple[str, dict[str, Any]]] = []
    deadline_sec = float(get_profile(profile_key).get("hard_deadline_sec", HARD_DEADLINE_SEC))
    target_dir = benchmark_dir or default_benchmark_dir()

    if smoke_test and not dry_run_crops and solver is not None:
        summary["smoke"] = run_smoke_test(solver, profile_key=profile_key, search_mode=search_mode)
        if delay_sec > 0:
            time.sleep(delay_sec)

    if session_name:
        s_dir = resolve_session_dir(session_name, target_dir)
        s_res = run_live_session(
            solver,
            session_dir=s_dir,
            profile_key=profile_key,
            search_mode=search_mode,
            auto_crop=auto_crop,
            delay_sec=delay_sec,
            dump_crops_dir=dump_crops_dir,
            dry_run_crops=dry_run_crops,
            force_vision=force_vision,
        )
        if s_res is not None:
            summary["sessions"][s_dir.name] = s_res
            section_summaries.append((f"Live: {s_dir.name}", s_res))
    else:
        if which in ("a", "live", "both", "all"):
            root_imgs = _list_session_images(Path(target_dir))
            sessions = discover_live_sessions(target_dir)
            if root_imgs:
                set_a_res = run_set_a(
                    solver,
                    benchmark_dir=target_dir,
                    profile_key=profile_key,
                    search_mode=search_mode,
                    auto_crop=auto_crop,
                    delay_sec=delay_sec,
                    dump_crops_dir=dump_crops_dir,
                    dry_run_crops=dry_run_crops,
                    force_vision=force_vision,
                )
                summary["set_a"] = set_a_res
                if set_a_res is not None:
                    section_summaries.append(("Set A (2026-11-30)", set_a_res))
            if sessions:
                live_map = run_live_sessions(
                    solver,
                    benchmark_dir=target_dir,
                    profile_key=profile_key,
                    search_mode=search_mode,
                    auto_crop=auto_crop,
                    delay_sec=delay_sec,
                    dump_crops_dir=dump_crops_dir,
                    dry_run_crops=dry_run_crops,
                    force_vision=force_vision,
                )
                summary["sessions"] = live_map
                for s_name, s_res in live_map.items():
                    section_summaries.append((f"Live: {s_name}", s_res))
            if not root_imgs and not sessions:
                set_a_res = run_set_a(
                    solver,
                    benchmark_dir=target_dir,
                    profile_key=profile_key,
                    search_mode=search_mode,
                    auto_crop=auto_crop,
                    delay_sec=delay_sec,
                    dump_crops_dir=dump_crops_dir,
                    dry_run_crops=dry_run_crops,
                    force_vision=force_vision,
                )
                summary["set_a"] = set_a_res

        if which in ("b", "both", "all"):
            set_b_res = run_set_b(
                solver,
                profile_key=profile_key,
                search_mode=search_mode,
                auto_crop=auto_crop,
                delay_sec=delay_sec,
                dump_crops_dir=dump_crops_dir,
                dry_run_crops=dry_run_crops,
                force_vision=force_vision,
            )
            summary["set_b"] = set_b_res
            if set_b_res is not None:
                section_summaries.append(("Set B (15 Synthetic)", set_b_res))

    if dry_run_crops:
        tot_cards = sum(int(sec.get("total", 0)) for _, sec in section_summaries)
        tot_complete = sum(int(sec.get("complete_count", 0)) for _, sec in section_summaries)
        tot_leaks = sum(int(sec.get("chrome_leaks", 0)) for _, sec in section_summaries)
        tot_ocr_ms = sum(int(sec.get("sum_ocr_ms", 0)) for _, sec in section_summaries)
        avg_ocr_ms = (tot_ocr_ms / float(tot_cards)) if tot_cards > 0 else 0.0
        print(
            f"\nOCR Completeness: {tot_complete}/{tot_cards} cards with non-empty Q + all 4 options A-D "
            f"| Chrome leaks: {tot_leaks} | Avg OCR {avg_ocr_ms:.1f}ms",
            flush=True,
        )
        print(
            f"[DRY-CROP DONE] Inspected {tot_cards} cards across {len(section_summaries)} sections (0 API credits spent)."
            + (f" Saved crops in: {dump_crops_dir}" if dump_crops_dir else ""),
            flush=True,
        )
    elif section_summaries:
        end_balance: float | None = None
        if solver is not None:
            if hasattr(solver.client, "fetch_balance"):
                try:
                    bal_end = solver.client.fetch_balance(timeout=5.0)
                    if isinstance(bal_end, dict) and bal_end.get("balance") is not None:
                        end_balance = float(bal_end["balance"])
                except Exception:
                    pass
            if end_balance is None and hasattr(solver.client, "get_cached_balance"):
                try:
                    cached_end = solver.client.get_cached_balance()
                    if isinstance(cached_end, dict) and cached_end.get("balance") is not None:
                        end_balance = float(cached_end["balance"])
                except Exception:
                    pass
        summary["grand_total"] = print_grand_total_scoreboard(
            section_summaries,
            deadline_sec=deadline_sec,
            start_balance=start_balance,
            end_balance=end_balance,
            profile_key=profile_key,
        )
    return summary


def compute_stability_report(run_summaries: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare per-card letters across repeated benchmark runs and compute Flip Rate."""
    per_card: dict[str, list[str]] = {}
    for run in run_summaries:
        if not isinstance(run, dict):
            continue
        sections: list[tuple[str, dict[str, Any]]] = []
        if isinstance(run.get("set_a"), dict):
            sections.append(("set_a", run["set_a"]))
        for s_name, s_sec in sorted((run.get("sessions") or {}).items()):
            if isinstance(s_sec, dict):
                sections.append((str(s_name), s_sec))
        if isinstance(run.get("set_b"), dict):
            sections.append(("set_b", run["set_b"]))
        for sec_tag, sec in sections:
            for card_no, ans_letter in (sec.get("card_answers") or {}).items():
                cid = f"{sec_tag}/{card_no}" if sec_tag not in ("set_a", "set_b") else str(card_no)
                per_card.setdefault(cid, []).append(str(ans_letter or "").strip().upper())

    flipped_cards: list[tuple[str, list[str]]] = []
    for cid, seq in per_card.items():
        if len(set(seq)) > 1:
            flipped_cards.append((cid, seq))

    total = len(per_card)
    flipped = len(flipped_cards)
    flip_rate_pct = round(100.0 * flipped / max(1, total), 1)
    return {
        "runs": len(run_summaries),
        "total_cards": total,
        "flipped_cards": flipped,
        "flip_rate_pct": flip_rate_pct,
        "flipped_details": flipped_cards,
    }


def print_stability_report(run_summaries: list[dict[str, Any]]) -> dict[str, Any]:
    """Print run-to-run Flip Rate summary across repeated benchmark passes."""
    rep = compute_stability_report(run_summaries)
    runs = rep["runs"]
    total = rep["total_cards"]
    flipped = rep["flipped_cards"]
    pct = rep["flip_rate_pct"]
    print("=" * 132)
    print(
        f"STABILITY CONSISTENCY ({runs} runs): Flip Rate: {flipped}/{total} cards changed letter across runs ({pct:.1f}%)"
    )
    for cid, seq in rep["flipped_details"]:
        print(f"  - {cid}: {' -> '.join(seq)}")
    print("=" * 132)
    return rep
