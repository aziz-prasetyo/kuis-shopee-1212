"""Zero-quota local OCR guard (PersistentTesseract), visual dHash, and language detection."""

from __future__ import annotations

import atexit
from concurrent.futures import ThreadPoolExecutor
import ctypes
import ctypes.util
from dataclasses import dataclass, field
from difflib import SequenceMatcher
import hashlib
import io
import math
import os
import queue
import re
import shutil
import subprocess
import threading
import time
from typing import Any, Literal

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

SPECTATOR_HINTS = (
    "hanya pemain aktif",
    "hanya untuk pemain aktif",
    "pemain aktif",
    "mode penonton",
    "kamu salah",
    "terlambat jawab",
    "tonton kuis",
    "tonton sampai akhir",
    "spectator mode",
    "active players only",
)

SPECTATOR_BANNER_RE = re.compile(
    r"(?:"
    r"han[yv]a\s+(?:untuk\s+)?pemain\s+aktif(?:\s+yang\s+bisa\s+men[ji]awab)?"
    r"|pemain\s+aktif.*men[ji]awab"
    r"|mode\s+penonton"
    r"|kamu\s+salah"
    r"|terlambat\s+jawab"
    r"|tonton\s+kuis"
    r"|tonton\s+sampai\s+akhir"
    r"|spectator\s+mode"
    r"|active\s+players\s+only"
    r")",
    re.I,
)

NON_QUIZ_HINTS = (
    "dimulai dalam",
    "kuis dimulai",
    "mulai dalam",
    "sudah dipasang",
    "mode latihan selesai",
    "total hadiah koin",
    "hadiah koin berlimpah",
    "menunggu kuis",
    "menunggu pemain",
    "bersiap-siap",
    "selamat kamu",
    "kamu belum menang",
    "jawabanmu salah",
    "jawabanmu benar",
    "kamu tereliminasi",
    "klaim koin",
    "hasil akhir kuis",
    "total pemenang",
    "practice mode finished",
    "starting in",
    "waiting for quiz",
)

_STRONG_NON_QUIZ_HINTS = tuple(h for h in NON_QUIZ_HINTS if h != "bersiap-siap")

READY_PHASE_CUE_RE = re.compile(
    r"(?:siap[\s-]*siap(?:\s+pilih\s+jawaban)?|pilih\s+jawaban|get\s*ready|bersiap|tunggu|segera\s*mulai|menunggu\s*pilihan)",
    re.I,
)

_QUIZ_CARD_CHROME_RE = re.compile(
    r"(?:(?:de?t)?ik\s+tersisa|siap[\s-]*siap|pilih\s+jawaban|get\s*ready|"
    r"soal\s+\d+\s*/\s*\d+|pemain\s+saat\s+ini|potensi\s+koin(?:mu)?|"
    r"han[yv]a\s+(?:untuk\s+)?pemain\s+aktif|mode\s+penonton)",
    re.I,
)

_CARD_BOILERPLATE_RE = re.compile(
    r"(?:"
    r"\b(?:de?t)?ik\s+tersisa\b"
    r"|\bsiap[\s-]*siap(?:\s+pilih\s+jawaban)?\b"
    r"|\bbersiap[\s-]*siap\b"
    r"|\bget\s*ready\b"
    r"|\bpilih\s+jawaban\b"
    r"|\bsoal\s+\d+\s*/\s*\d+\b"
    r"|\bpemain\s+saat\s+ini(?:\s+[\d.,]+)?\b"
    r"|\bpotensi\s+koin(?:mu)?(?:\s+[\d.,]+)?\b"
    r"|\bhan[yv]a\s+(?:untuk\s+)?pemain\s+aktif[^\n]*"
    r"|\bmode\s+penonton[^\n]*"
    r"|\bkamu\s+salah[^\n]*"
    r"|\bterlambat\s+jawab[^\n]*"
    r"|\btonton\s+kuis[^\n]*"
    r"|\btonton\s+sampai\s+akhir[^\n]*"
    r"|\bmenunggu\s+pilihan\b"
    r"|\bsegera\s*mulai\b"
    r")",
    re.I,
)

_SELECTED_BADGE_RE = re.compile(
    r"(?:\s*[|\-\u2014\u2013\(\[]*\s*\bjawabanmu\b(?!\s+(?:benar|salah)\b)[\]\)]*)",
    re.I,
)


def _strip_selected_badge_text(text: str) -> str:
    """Strip blue-selection badge label ('Jawabanmu') from option text without stripping Benar/Salah reveal phrases."""
    if not text:
        return ""
    cleaned = _SELECTED_BADGE_RE.sub(" ", text)
    return normalize_ocr_whitespace(cleaned).strip(" \t\r\n.,;:-|()[]")


def _strip_repeated_option_badge(letter: str, text: str) -> str:
    """Strip repeated leading option badge / OCR badge glyphs without dropping real Indonesian option words."""
    ltr = str(letter or "").strip().upper()[:1]
    s = (text or "").strip()
    if ltr not in ("A", "B", "C", "D") or not s:
        return s
    # Clean stray circular badge OCR noise like "©) aaa Text" or "® Text"
    s_glyph = re.sub(r"^\s*[©®@\(\[]+[)\]]*\s*(?:[a-dA-D]{2,3}\s+)?", "", s).strip()
    if s_glyph and re.search(r"[A-Za-z0-9]", s_glyph):
        s = s_glyph
    m = re.match(rf"^\s*(?:{ltr}{{1,3}}|{ltr}[\.\)\:\-])\s+", s, flags=re.I)
    if m:
        rem = s[m.end():].strip()
        if len(rem) >= 1 and re.search(r"[A-Za-z0-9]", rem):
            return rem
    return s


def _detect_leading_option_badge(text: str) -> tuple[str, str]:
    """Return (badge_letter, stripped_body) if text begins with an option badge prefix."""
    s = (text or "").strip()
    if not s:
        return "", ""
    m_punct = re.match(r"^\s*([A-Da-d])[\.\)\:\-]\s+(.+)$", s)
    if m_punct:
        return m_punct.group(1).upper(), m_punct.group(2).strip()
    m_bare = re.match(r"^\s*(Cc|cc|[A-Da-d]{2}|[B-D]|[A-D])\s+(.+)$", s)
    if m_bare:
        raw_b = m_bare.group(1)
        body = m_bare.group(2).strip()
        # Treat lowercase 'a'/'c' only when repeated ('aa'/'cc'), preserve single English 'a'/'A' article unless uppercase B/C/D or explicit match
        if raw_b in ("B", "C", "D", "Cc", "cc") or (len(raw_b) >= 2 and raw_b[0].upper() in ("A", "B", "C", "D")):
            return raw_b[0].upper(), body
    return "", s


def has_valid_four_options(options: dict[str, str] | None) -> bool:
    """Integrity gate: require 4 non-empty distinct options A-D without foreign badge shifts or dead noise."""
    if not isinstance(options, dict):
        return False
    norm_vals: set[str] = set()
    bodies: list[str] = []
    for k in ("A", "B", "C", "D"):
        v = str(options.get(k) or "").strip()
        if not v or not re.search(r"[A-Za-z0-9]", v):
            return False
        badge_ltr, body = _detect_leading_option_badge(v)
        # Reject shifted foreign badge (e.g. opts['A'] = 'B <text>' or opts['C'] = 'D <text>')
        if badge_ltr and badge_ltr != k:
            return False
        norm = re.sub(r"[^a-z0-9]+", "", body.lower())
        if not norm:
            return False
        norm_vals.add(norm)
        bodies.append(body)
    if len(norm_vals) != 4:
        return False
    # Reject lowercase-only repetitive dead-zone garbage (e.g. 'ee', 'mn', 'ee an aan') when siblings are longer text
    long_sibs = sum(1 for b in bodies if len(b) >= 4)
    if long_sibs >= 2:
        for b in bodies:
            b_clean = re.sub(r"[^A-Za-z]+", "", b)
            if b.islower() and len(b_clean) >= 2 and len(b_clean) <= 6 and not re.search(r"\d", b):
                toks = b.split()
                if all((len(set(t)) == 1 and len(t) >= 2) for t in toks) or (len(b_clean) == 2 and not re.search(r"[aiueo]", b_clean)):
                    return False
    return True


_PRE_QUIZ_LOBBY_RE = re.compile(
    r"(?:\b(?:sesi|kuis)\s+(?:akan\s+)?dimulai\s+dalam\b"
    r"|\btotal\s+hadiah\s+sesi\s+berikutnya\b"
    r"|\bmain\s+kuis\s+tiap\b"
    r"|\bmenunggu\s+kuis\s+dimulai\b)",
    re.I,
)
_POST_QUIZ_ENDED_RE = re.compile(
    r"(?:\bkuis\s+(?:telah\s+)?(?:selesai|berakhir)\b"
    r"|\bselamat[!.,]?\s+kamu\s+(?:memenangkan|menang|mendapatkan)\b"
    r"|\btotal\s+koin\s+yang\s+kamu\s+dapatkan\b"
    r"|\bhasil\s+akhir\s+kuis\b"
    r"|\bsampai\s+jumpa\s+di\s+sesi\b"
    r"|\bmasing[\s-]*masing\b"
    r"|\bpemenang\s+mendapatkan\b"
    r"|\bkamu\s+salah\s+jawab\s+di\s+soal\b"
    r"|\bsesi\s+kuis\s+berikutnya\b"
    r"|\bvoucher\s+belanja\b)",
    re.I,
)


def classify_non_quiz_screen(full_text: str) -> Literal["PRE_QUIZ_LOBBY", "POST_QUIZ_ENDED", ""]:
    """Distinguish Pre-Quiz Lobby countdown screens and Post-Quiz Summary screens without leakage."""
    txt = normalize_ocr_whitespace(full_text or "")
    if not txt:
        return ""
    _, opts = extract_ocr_question_and_options(full_text or "")
    if len(opts) >= 2:
        return ""
    if _PRE_QUIZ_LOBBY_RE.search(txt) and not re.search(r"\bsoal\s+\d+\s*/\s*\d+\b", txt, re.I):
        return "PRE_QUIZ_LOBBY"
    if _POST_QUIZ_ENDED_RE.search(txt) or (
        re.search(r"\btotal\s+hadiah\b", txt, re.I)
        and not re.search(r"\bdimulai\s+dalam\b", txt, re.I)
    ):
        return "POST_QUIZ_ENDED"
    return ""


def detect_post_quiz_summary_visual(img_or_bytes: Image.Image | bytes) -> bool:
    """Detect Post-Quiz blue summary card + coin graphic + bottom blue CTA when no tall white quiz card exists."""
    try:
        if isinstance(img_or_bytes, Image.Image):
            rgb = img_or_bytes if img_or_bytes.mode == "RGB" else img_or_bytes.convert("RGB")
        else:
            with Image.open(io.BytesIO(img_or_bytes)) as _im:
                rgb = _im.convert("RGB")
        vp_rgb, _, _ = crop_to_active_phone_viewport(rgb)
        w, h = vp_rgb.size
        if w < 100 or h < int(w * 1.25):
            return False
        det = detect_white_card_bbox(vp_rgb)
        if det.get("found"):
            return False
        arr = np.asarray(vp_rgb, dtype=np.int16)
        r = arr[:, :, 0]
        g = arr[:, :, 1]
        b = arr[:, :, 2]
        is_blue = (b > (r + 45)) & (b > 120)
        is_gold = (r > 180) & (g > 140) & (b < 90)
        card_y0, card_y1 = int(h * 0.20), max(int(h * 0.20) + 1, int(h * 0.38))
        card_x0, card_x1 = int(w * 0.08), max(int(w * 0.08) + 1, int(w * 0.92))
        blue_card_ratio = float(is_blue[card_y0:card_y1, card_x0:card_x1].mean())
        gold_px = int(is_gold[card_y0:card_y1, int(w * 0.30) : max(int(w * 0.30) + 1, int(w * 0.70))].sum())
        btn_y0, btn_y1 = int(h * 0.51), max(int(h * 0.51) + 1, int(h * 0.60))
        btn_x0, btn_x1 = int(w * 0.12), max(int(w * 0.12) + 1, int(w * 0.88))
        blue_btn_ratio = float(is_blue[btn_y0:btn_y1, btn_x0:btn_x1].mean())
        return bool(blue_card_ratio >= 0.55 and gold_px >= 4 and blue_btn_ratio >= 0.40)
    except Exception:
        return False


ANSWER_REVEAL_TEXT_RE = re.compile(
    r"(?:\bjawabanmu\s+(?:benar|salah)\b|\bsoal\s+berikutnya\s+dalam\b|\bhasil\s+akhir\s+dalam\b)",
    re.I,
)

MIN_OCR_CROP_W = 16
MIN_OCR_CROP_H = 12
SAFE_OCR_BORDER_PX = 8


def is_valid_ocr_crop(img: Image.Image | np.ndarray | None) -> bool:
    """Return True when crop meets minimum dimensions before invoking Tesseract."""
    if img is None:
        return False
    if isinstance(img, np.ndarray):
        return bool(img.ndim >= 2 and img.shape[1] >= MIN_OCR_CROP_W and img.shape[0] >= MIN_OCR_CROP_H)
    return bool(img.width >= MIN_OCR_CROP_W and img.height >= MIN_OCR_CROP_H)


def _pad_white_border(gray: np.ndarray, pad: int) -> np.ndarray:
    """Pad grayscale uint8 crop with an N-pixel solid white (255) border."""
    if pad <= 0:
        return np.ascontiguousarray(gray, dtype=np.uint8)
    try:
        import cv2  # type: ignore[import-not-found]

        return np.ascontiguousarray(
            cv2.copyMakeBorder(gray, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=255),
            dtype=np.uint8,
        )
    except Exception:
        return np.ascontiguousarray(np.pad(gray, pad_width=pad, mode="constant", constant_values=255), dtype=np.uint8)


def _clean_foreground_specks(gray: np.ndarray, fg_mask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Remove isolated 1px noise specks (<1 dark 8-neighbor) while keeping character strokes intact."""
    p = np.pad(fg_mask.astype(np.uint8), 1, mode="constant", constant_values=0)
    nbrs = (
        p[:-2, :-2] + p[:-2, 1:-1] + p[:-2, 2:]
        + p[1:-1, :-2] + p[1:-1, 2:]
        + p[2:, :-2] + p[2:, 1:-1] + p[2:, 2:]
    )
    isolated = fg_mask & (nbrs == 0)
    if not isolated.any():
        return gray, fg_mask
    cleaned = gray.copy()
    cleaned[isolated] = 255
    return cleaned, (fg_mask & (~isolated))


def _safe_ocr_crop(
    img: Image.Image | np.ndarray | None,
    border: int = SAFE_OCR_BORDER_PX,
) -> np.ndarray | None:
    """Shave border hairlines, reject blank/tiny-bbox crops (<0.25% ink or <14x10 fg), and pad 8px white."""
    if img is None:
        return None
    if isinstance(img, np.ndarray):
        arr = img
        if arr.ndim == 3:
            if arr.shape[2] >= 3:
                arr = (
                    0.299 * arr[:, :, 0].astype(np.float32)
                    + 0.587 * arr[:, :, 1].astype(np.float32)
                    + 0.114 * arr[:, :, 2].astype(np.float32)
                ).astype(np.uint8)
            elif arr.shape[2] == 1:
                arr = arr[:, :, 0]
            else:
                return None
        elif arr.ndim != 2:
            return None
        gray = np.asarray(arr, dtype=np.uint8)
    else:
        if not is_valid_ocr_crop(img):
            return None
        im_l = img if img.mode == "L" else img.convert("L")
        gray = np.asarray(im_l, dtype=np.uint8)

    if gray.ndim != 2 or gray.shape[1] < MIN_OCR_CROP_W or gray.shape[0] < MIN_OCR_CROP_H:
        return None

    # Shave a 4px inset margin from all 4 sides on larger crops to strip hairline card/button border slivers
    gh, gw = gray.shape
    if gh > 20 and gw > 24:
        gray = gray[4:-4, 4:-4]
    if gray.shape[1] < MIN_OCR_CROP_W or gray.shape[0] < MIN_OCR_CROP_H:
        return None
    if (int(gray.max()) - int(gray.min())) < 8 or float(gray.std()) < 1.0:
        return None

    # Skip blank white regions (<0.25% dark foreground pixels <180) before touching Tesseract
    fg_mask = gray < 180
    if float(fg_mask.mean()) < 0.0025:
        return None

    gray, fg_mask = _clean_foreground_specks(gray, fg_mask)
    if float(fg_mask.mean()) < 0.0025:
        return None

    ys, xs = np.where(fg_mask)
    if ys.size == 0 or xs.size == 0:
        return None
    fg_w = int(xs.max()) - int(xs.min()) + 1
    fg_h = int(ys.max()) - int(ys.min()) + 1
    active_cols = int(fg_mask.any(axis=0).sum())
    if fg_w < 14 or fg_h < 10 or active_cols < 4:
        return None

    return _pad_white_border(gray, max(0, int(border)))

OPTION_DEPENDENT_QUESTION_RE = re.compile(
    r"\b(?:"
    r"manakah"
    r"|mana\s+yang"
    r"|berikut(?:\s+ini)?"
    r"|di\s+bawah\s+ini"
    r"|pilihan\s+di\s+atas"
    r"|kecuali"
    r"|yang\s+bukan"
    r"|which\s+of\s+the\s+following"
    r"|following"
    r")\b",
    re.I,
)

_OPT_DEP_SPELLING_RE = re.compile(
    r"\b(?:penulisan|ejaan|penggunaan)\s+(?:kata\s+)?(?:baku|tidak\s+baku|yang\s+(?:benar|tepat|baku|salah))\b",
    re.I,
)
_OPT_DEP_STATEMENT_RE = re.compile(
    r"\b(?:kata\s+(?:baku|tidak\s+baku)|pernyataan|kalimat|pilihan|opsi|pasangan|urutan)\s+"
    r"yang\s+(?:benar|tepat|salah|sesuai|tidak\s+sesuai|efektif|baku)\b",
    re.I,
)
_OPT_DEP_SEMANTIC_UNSPEC_RE = re.compile(
    r"^(?:sinonim|antonim|arti|makna)\s+yang\s+(?:benar|tepat)\s+(?:adalah|yaitu)\b",
    re.I,
)
_OPT_DEP_SUFFIX_ONLY_RE = re.compile(
    r"^.{0,35}\byang\s+(?:benar|tepat|salah|paling\s+tepat|paling\s+benar)\s+(?:adalah|yaitu)\b",
    re.I,
)

EN_CUES = {
    "what", "which", "who", "whom", "whose", "where", "when", "why", "how",
    "the", "is", "are", "was", "were", "does", "do", "did", "has", "have",
    "had", "can", "could", "would", "should", "will", "not", "except",
    "following", "called", "known", "means", "meaning", "opposite", "synonym",
    "antonym", "capital", "largest", "smallest", "fastest", "first", "many",
    "much", "there", "their", "this", "that", "these", "those", "from",
    "with", "between", "into", "about", "after", "before", "under", "over",
    "true", "false", "correct", "sentence", "word", "verb", "noun", "plural",
    "you", "your", "youre", "dont", "cant", "wont", "never", "gonna", "love",
    "heart", "song", "lyrics", "quote", "world", "life", "time", "night",
    "light", "star", "stars", "sky", "fire", "rain", "dream", "baby", "just",
    "like", "make", "take", "give", "break", "come", "back", "down", "away",
    "prime", "number", "numbers", "idiom", "difficult", "situation", "bravely",
}

ID_CUES = {
    "apa", "apakah", "siapa", "siapakah", "dimana", "kapan", "mengapa",
    "kenapa", "bagaimana", "berapa", "manakah", "yang", "adalah", "ialah",
    "merupakan", "disebut", "berikut", "kecuali", "bukan", "tidak", "pada",
    "untuk", "dengan", "dari", "dalam", "terbesar", "terkecil", "tertinggi",
    "terpanjang", "pertama", "ibukota", "negara", "kota", "alat", "hewan",
    "tumbuhan", "sebuah", "antara", "oleh", "sebagai", "memiliki", "menjadi",
    "berarti", "sinonim", "antonim", "lawan", "kata", "bahasa", "indonesia",
    "lanjutan", "lirik", "lagu", "kutipan", "istilah", "arti", "makna",
    "penyanyi", "judul", "film", "peribahasa", "kepanjangan", "singkatan",
    "harga", "diskon", "posisi", "lomba", "provinsi", "planet", "baku",
}


class PersistentTesseract:
    """Wrapper libtesseract in-memory khusus guard 0-kuota (<75ms, 0 subprocess)."""

    def __init__(self, lang: str) -> None:
        self.lib = None
        self.handle = None
        self.lock = threading.Lock()
        self.ready = False
        self._closed = False
        self._current_psm = 6

        os.environ.setdefault("OMP_THREAD_LIMIT", "1")
        candidates = [
            ctypes.util.find_library("tesseract"),
            "/usr/lib/x86_64-linux-gnu/libtesseract.so.5",
            "/usr/lib/x86_64-linux-gnu/libtesseract.so.4",
            "/usr/lib/aarch64-linux-gnu/libtesseract.so.5",
            "/usr/lib/aarch64-linux-gnu/libtesseract.so.4",
        ]
        lib = None
        for path in candidates:
            if not path:
                continue
            try:
                lib = ctypes.CDLL(path)
                break
            except OSError:
                continue

        if lib is None:
            return

        try:
            lib.TessBaseAPICreate.restype = ctypes.c_void_p
            lib.TessBaseAPIInit3.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p]
            lib.TessBaseAPIInit3.restype = ctypes.c_int
            lib.TessBaseAPISetPageSegMode.argtypes = [ctypes.c_void_p, ctypes.c_int]
            lib.TessBaseAPISetVariable.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p]
            lib.TessBaseAPISetVariable.restype = ctypes.c_int
            lib.TessBaseAPISetImage.argtypes = [
                ctypes.c_void_p,
                ctypes.c_void_p,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_int,
            ]
            lib.TessBaseAPIGetUTF8Text.argtypes = [ctypes.c_void_p]
            lib.TessBaseAPIGetUTF8Text.restype = ctypes.c_void_p
            lib.TessDeleteText.argtypes = [ctypes.c_void_p]
            lib.TessBaseAPIClear.argtypes = [ctypes.c_void_p]
            if hasattr(lib, "TessBaseAPIEnd"):
                lib.TessBaseAPIEnd.argtypes = [ctypes.c_void_p]
            if hasattr(lib, "TessBaseAPIDelete"):
                lib.TessBaseAPIDelete.argtypes = [ctypes.c_void_p]
            if hasattr(lib, "TessBaseAPISetSourceResolution"):
                lib.TessBaseAPISetSourceResolution.argtypes = [ctypes.c_void_p, ctypes.c_int]

            handle = lib.TessBaseAPICreate()
            if not handle:
                return
            rc = lib.TessBaseAPIInit3(handle, None, lang.encode("utf-8"))
            if rc != 0:
                if hasattr(lib, "TessBaseAPIDelete"):
                    lib.TessBaseAPIDelete(handle)
                return

            lib.TessBaseAPISetPageSegMode(handle, 6)
            lib.TessBaseAPISetVariable(handle, b"tessedit_do_invert", b"0")
            lib.TessBaseAPISetVariable(handle, b"user_defined_dpi", b"150")
            lib.TessBaseAPISetVariable(handle, b"preserve_interword_spaces", b"1")

            self.lib = lib
            self.handle = handle
            atexit.register(self.close)
            if self._self_test():
                self.ready = True
        except Exception:
            self.ready = False

    def _self_test(self) -> bool:
        img = Image.new("L", (280, 60), color=255)
        draw = ImageDraw.Draw(img)
        font = None
        for fpath in (
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ):
            if os.path.exists(fpath):
                try:
                    font = ImageFont.truetype(fpath, 26)
                    break
                except Exception:
                    pass
        if font is None:
            arr = np.ascontiguousarray(np.asarray(img, dtype=np.uint8))
            _ = self.recognize(arr)
            return True
        draw.text((16, 14), "Shopee Quiz 123", fill=0, font=font)
        arr = np.ascontiguousarray(np.asarray(img, dtype=np.uint8))
        out = self.recognize(arr).lower()
        return ("shopee" in out) or ("quiz" in out) or ("123" in out)

    def recognize(self, gray_u8: np.ndarray, psm: int = 6, already_safe: bool = False) -> str:
        if already_safe:
            arr = np.ascontiguousarray(gray_u8, dtype=np.uint8)
            if arr.ndim < 2 or arr.shape[1] < MIN_OCR_CROP_W or arr.shape[0] < MIN_OCR_CROP_H:
                return ""
        else:
            safe = _safe_ocr_crop(gray_u8)
            if safe is None:
                return ""
            arr = safe
        h, w = arr.shape
        with self.lock:
            if self._closed or not self.handle or not self.lib:
                return ""
            target_psm = int(psm)
            if target_psm != self._current_psm:
                self.lib.TessBaseAPISetPageSegMode(self.handle, target_psm)
                self._current_psm = target_psm
            self.lib.TessBaseAPISetImage(self.handle, arr.ctypes.data, w, h, 1, w)
            if hasattr(self.lib, "TessBaseAPISetSourceResolution"):
                self.lib.TessBaseAPISetSourceResolution(self.handle, 150)
            ptr = self.lib.TessBaseAPIGetUTF8Text(self.handle)
            text = ""
            if ptr:
                text = ctypes.string_at(ptr).decode("utf-8", errors="ignore")
                self.lib.TessDeleteText(ptr)
            self.lib.TessBaseAPIClear(self.handle)
            return text

    def close(self) -> None:
        """Release native libtesseract handle cleanly to prevent ObjectCache exit warnings."""
        with self.lock:
            if self._closed:
                return
            self._closed = True
            self.ready = False
            handle = self.handle
            lib = self.lib
            self.handle = None
            if handle and lib:
                try:
                    if hasattr(lib, "TessBaseAPIEnd"):
                        lib.TessBaseAPIEnd(handle)
                except Exception:
                    pass
                try:
                    if hasattr(lib, "TessBaseAPIDelete"):
                        lib.TessBaseAPIDelete(handle)
                except Exception:
                    pass


class OCRGuardEngine:
    """Lazy-initialized bilingual OCR engine (pooled in-memory libtesseract + subprocess fallback)."""

    def __init__(self) -> None:
        self._init_lock = threading.Lock()
        self._initialized = False
        self.available = False
        self.lang = "eng"
        self.fast_ocr: PersistentTesseract | None = None
        self._pool_lock = threading.Lock()
        self._worker_pool: queue.Queue[PersistentTesseract] = queue.Queue()
        self._pool_workers: list[PersistentTesseract] = []
        self._pool_size = 5
        self._batch_executor = ThreadPoolExecutor(max_workers=2)

    def ensure_initialized(self) -> None:
        if self._initialized:
            return
        with self._init_lock:
            if self._initialized:
                return
            self._init_internal()
            self._initialized = True

    def _init_internal(self) -> None:
        if shutil.which("tesseract") is None:
            self.available = False
            return

        langs: set[str] = set()
        try:
            out = subprocess.check_output(
                ["tesseract", "--list-langs"],
                stderr=subprocess.DEVNULL,
                timeout=3.0,
            ).decode(errors="ignore")
            langs = {ln.strip() for ln in out.splitlines() if ln.strip()}
        except Exception:
            langs = set()

        if "eng" in langs and "ind" in langs:
            self.lang = "eng+ind"
        elif "ind" in langs:
            self.lang = "ind"
        else:
            self.lang = "eng"

        self.available = True
        fast = PersistentTesseract(self.lang)
        if fast.ready:
            self.fast_ocr = fast
            self._pool_workers.append(fast)
            self._worker_pool.put(fast)

    def _ensure_pool(self, desired: int) -> bool:
        """Lazily populate up to desired (max 5) in-memory libtesseract workers for parallel OCR."""
        target = min(self._pool_size, max(1, int(desired)))
        if len(self._pool_workers) >= target:
            return bool(self._pool_workers)
        with self._pool_lock:
            while len(self._pool_workers) < target:
                w = PersistentTesseract(self.lang)
                if not w.ready:
                    w.close()
                    break
                self._pool_workers.append(w)
                self._worker_pool.put(w)
        return bool(self._pool_workers)

    def _recognize_cli(
        self,
        im_gray: Image.Image | np.ndarray,
        timeout: float = 2.0,
        psm: int = 6,
        already_safe: bool = False,
    ) -> str:
        if already_safe:
            pil_in = im_gray if isinstance(im_gray, Image.Image) else Image.fromarray(im_gray, mode="L")
        else:
            safe = _safe_ocr_crop(im_gray)
            if safe is None:
                return ""
            pil_in = Image.fromarray(safe, mode="L")
        buf = io.BytesIO()
        pil_in.save(buf, format="PNG", compress_level=0)
        env = dict(os.environ)
        env["OMP_THREAD_LIMIT"] = "1"
        proc = subprocess.run(
            [
                "tesseract",
                "stdin",
                "stdout",
                "--psm",
                str(int(psm)),
                "--oem",
                "3",
                "-l",
                self.lang,
                "-c",
                "preserve_interword_spaces=1",
                "-c",
                "tessedit_do_invert=0",
            ],
            input=buf.getvalue(),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=env,
            timeout=timeout,
        )
        return proc.stdout.decode("utf-8", errors="ignore")

    def recognize_image(self, im_gray: Image.Image | np.ndarray, timeout: float = 1.4, psm: int = 6) -> str:
        safe = _safe_ocr_crop(im_gray)
        if safe is None:
            return ""
        self.ensure_initialized()
        if not self.available:
            return ""
        if self.fast_ocr is not None:
            return self.fast_ocr.recognize(safe, psm=psm, already_safe=True)
        return self._recognize_cli(safe, timeout=timeout, psm=psm, already_safe=True)

    def recognize_batch(self, tasks: list[tuple[Image.Image, int]], timeout: float = 2.5) -> list[str]:
        """Run OCR concurrently using persistent dual-worker pool for ultra-low guard latency."""
        self.ensure_initialized()
        if not self.available or not tasks:
            return [""] * len(tasks)
        n_workers = min(2, len(tasks))
        use_pool = (self.fast_ocr is not None) and self._ensure_pool(n_workers)

        def _run_one(item: tuple[Image.Image, int]) -> str:
            im_gray, psm = item
            safe = _safe_ocr_crop(im_gray)
            if safe is None:
                return ""
            if use_pool:
                worker = self._worker_pool.get(timeout=timeout)
                try:
                    return worker.recognize(safe, psm=psm, already_safe=True)
                finally:
                    self._worker_pool.put(worker)
            return self._recognize_cli(safe, timeout=timeout, psm=psm, already_safe=True)

        futs = [self._batch_executor.submit(_run_one, t) for t in tasks]
        return [f.result(timeout=timeout + 0.5) for f in futs]


_OCR_ENGINE = OCRGuardEngine()


def get_ocr_engine() -> OCRGuardEngine:
    """Return the shared lazy-initialized OCRGuardEngine."""
    _OCR_ENGINE.ensure_initialized()
    return _OCR_ENGINE


def has_tesseract() -> bool:
    """Return True if local Tesseract OCR is available."""
    return get_ocr_engine().available


def classify_ocr_text(raw_text: str) -> tuple[int, bool, bool]:
    """Classify OCR text into (compact_len, is_spectator, is_non_quiz)."""
    raw_lower = (raw_text or "").lower()
    is_spectator = any(h in raw_lower for h in SPECTATOR_HINTS)
    is_non_quiz = any(h in raw_lower for h in NON_QUIZ_HINTS)
    compact_len = len(re.sub(r"\s+", " ", raw_text or "").strip())
    return compact_len, is_spectator, is_non_quiz


PRESEARCH_KEYWORDS = (
    "lirik",
    "lyrics",
    "lagu",
    "song",
    "penyanyi",
    "singer",
    "band",
    "album",
    "judul",
    "film",
    "sutradara",
    "pencipta",
    "dipopulerkan",
    "kutipan",
    "peribahasa",
    "idiom",
    "kepanjangan",
)

_PRESEARCH_KW_RE = re.compile(
    r"\b(?:" + "|".join(re.escape(k) for k in PRESEARCH_KEYWORDS) + r")\b",
    re.I,
)
_PRESEARCH_LYRIC_ONLY_RE = re.compile(
    r"\b(?:lirik|lyrics|lagu|song|penyanyi|singer|band|album|dipopulerkan|pencipta)\b",
    re.I,
)
_DBL_QUOTE_SPAN_RE = re.compile(r'["\u201c]([^"\u201c\u201d\n]{10,180})["\u201d]')
_SGL_QUOTE_SPAN_RE = re.compile(
    r"(?<![A-Za-z0-9])['\u2018]([^'\u2018\u2019\n]{10,180})['\u2019](?![A-Za-z0-9])"
)
_UI_NOISE_LINE_RE = re.compile(
    r"(?:(?:de?t)?ik\s+tersisa|han[yv]a\s+(?:untuk\s+)?pemain\s+aktif|pemain\s+aktif.*men[ji]awab|"
    r"mode penonton|kamu salah|terlambat jawab|tonton kuis|tonton sampai akhir|"
    r"soal\s+\d+\s*/\s*\d+|pemain saat ini|potensi|kuis shopee|sm-a\d+|koin\s*:)",
    re.I,
)
_PROGRESS_BAR_NOISE_RE = re.compile(r"(?:^[\W_1lI\s]{3,}$|[-—–_=~]{4,})")
_OPTION_LINE_RE = re.compile(r"^(?:[A-Da-d][\.\)\:\-]|(?:[A-D]{2}|[B-D]|Cc|c|A))\s+\S+")


def _clean_ocr_lines(raw_text: str) -> str:
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in (raw_text or "").splitlines()]
    return "\n".join(ln for ln in lines if ln)


def normalize_ocr_whitespace(text: str) -> str:
    """Collapse multi-line OCR whitespace and join hyphenated line wraps without altering spaced dashes."""
    collapsed = re.sub(r"\s+", " ", text or "").strip()
    return re.sub(r"(\w)-\s+(\w)", r"\1-\2", collapsed)


def strip_card_boilerplate(text: str) -> str:
    """Remove Shopee card chrome (timers, ready cues, counts, spectator notices, ellipses) before validation."""
    kept: list[str] = []
    for raw_ln in (text or "").splitlines():
        ln = re.sub(r"\s+", " ", raw_ln).strip()
        if not ln:
            continue
        cleaned_ln = _CARD_BOILERPLATE_RE.sub(" ", ln)
        cleaned_ln = SPECTATOR_BANNER_RE.sub(" ", cleaned_ln)
        cleaned_ln = re.sub(r"(?:\.{2,}|…+)", " ", cleaned_ln)
        cleaned_ln = re.sub(r"\s+", " ", cleaned_ln).strip(" \t\r\n.,;:-\u2014\u2013|()[]")
        # Strip leading 1-2 digit timer number left before boilerplate or uppercase question text
        cleaned_ln = re.sub(r"^\d{1,2}\s+(?=[A-Z\u00C0-\u00DF])", "", cleaned_ln).strip()
        cleaned_ln = re.sub(r"\s+\d{1,2}$", "", cleaned_ln).strip() if not re.search(r"[A-Za-z]{2,}", cleaned_ln) else cleaned_ln
        if not cleaned_ln:
            continue
        if re.fullmatch(r"[\W_\d\s]{1,6}", cleaned_ln) and len(re.findall(r"[A-Za-z\u00C0-\u00FF]{2,}", cleaned_ln)) == 0:
            continue
        if len(re.findall(r"[A-Za-z\u00C0-\u00FF]{2,}", cleaned_ln)) == 0 and not re.search(r"\d+\s*[x×\*\/\+\-\:÷=]\s*\d+", cleaned_ln):
            continue
        kept.append(cleaned_ln)
    return normalize_ocr_whitespace(" ".join(kept))


def strip_spectator_banner_text(text: str) -> str:
    """Remove Spectator Mode lock/status notices before finalizing Block-1 question or Block-2 options."""
    kept: list[str] = []
    for raw_ln in (text or "").splitlines():
        ln = re.sub(r"\s+", " ", raw_ln).strip()
        if not ln:
            continue
        cleaned_ln = SPECTATOR_BANNER_RE.sub("", ln)
        cleaned_ln = re.sub(r"^[\s\-\u2014\u2013:|]+|[\s\-\u2014\u2013:|]+$", "", cleaned_ln).strip()
        if not cleaned_ln:
            continue
        if len(re.sub(r"[\W_]+", "", cleaned_ln)) < 1:
            continue
        kept.append(cleaned_ln)
    return normalize_ocr_whitespace(" ".join(kept))


def is_option_dependent_question(question_text: str) -> bool:
    """Return True if a question structurally requires reading options A-D before answering."""
    cleaned = strip_spectator_banner_text(question_text or "")
    norm = normalize_ocr_whitespace(re.sub(r"^(?:q\s*:|soal\s*\d+\s*/\s*\d+\s*[:\-]?)\s*", "", cleaned, flags=re.I))
    if not norm:
        return False
    if OPTION_DEPENDENT_QUESTION_RE.search(norm):
        return True
    if _OPT_DEP_SPELLING_RE.search(norm) or _OPT_DEP_STATEMENT_RE.search(norm):
        return True
    if _OPT_DEP_SEMANTIC_UNSPEC_RE.search(norm) and not re.search(r"['\"“”‘’]", norm):
        return True
    if _OPT_DEP_SUFFIX_ONLY_RE.search(norm) and not re.search(r"['\"“”‘’]", norm):
        return True
    return False


def _strip_ready_phase_multiline(text: str) -> tuple[str, list[str]]:
    """Separate standalone ready-phase placeholder lines from question text without dropping real '?' lines."""
    kept: list[str] = []
    ready_lines: list[str] = []
    for raw_ln in (text or "").splitlines():
        ln = re.sub(r"\s+", " ", raw_ln).strip()
        if not ln:
            continue
        if "?" in ln:
            q_idx = ln.rfind("?")
            head = ln[: q_idx + 1].strip()
            tail = ln[q_idx + 1 :].strip(" \t\r\n!.:-")
            if tail and READY_PHASE_CUE_RE.search(tail) and not tail.endswith("?"):
                ready_lines.append(tail)
                if head:
                    kept.append(head)
                continue
            kept.append(ln)
            continue
        if READY_PHASE_CUE_RE.search(ln) and len(ln) <= 64:
            ready_lines.append(ln)
            continue
        kept.append(ln)
    return "\n".join(kept), ready_lines


def strip_ready_phase_lines(text: str) -> str:
    """Remove standalone Block-2 ready-phase placeholder cues while keeping real question text intact."""
    kept_multiline, _ = _strip_ready_phase_multiline(text)
    return normalize_ocr_whitespace(kept_multiline)


def strip_ocr_ui_chrome(raw_text: str) -> str:
    """Remove timer, progress-bar noise, spectator lock banner, player/coin counts, and standalone timer digits."""
    kept: list[str] = []
    for raw_ln in (raw_text or "").splitlines():
        ln = re.sub(r"\s+", " ", raw_ln).strip()
        if not ln:
            continue
        if _UI_NOISE_LINE_RE.search(ln):
            continue
        if _OPTION_LINE_RE.match(ln):
            kept.append(ln)
            continue
        if _PROGRESS_BAR_NOISE_RE.search(ln):
            continue
        if re.fullmatch(r"\d{1,2}", ln):
            continue
        alpha = re.sub(r"[\W_]+", "", ln)
        if len(alpha) <= 2:
            continue
        kept.append(ln)
    return "\n".join(kept)


def extract_quoted_spans(text: str) -> list[str]:
    """Extract clean quoted substrings >= 10 chars (handling multi-line OCR wraps)."""
    normalized = re.sub(r"\s+", " ", text or "").strip()
    spans: list[str] = []
    seen: set[str] = set()
    for pat in (_DBL_QUOTE_SPAN_RE, _SGL_QUOTE_SPAN_RE):
        for m in pat.finditer(normalized):
            cand = re.sub(r"\s+", " ", m.group(1)).strip(" \t\r\n.,;:!?\"'“”‘’")
            if len(cand) >= 10 and cand.lower() not in seen:
                seen.add(cand.lower())
                spans.append(cand)
    return spans


def should_presearch(ocr_text: str) -> bool:
    """Zero-leakage detector: trigger 1-turn pre-search on quotes >= 10 chars, media/fact cues, or platform/icon trivia."""
    txt = (ocr_text or "").strip()
    if not txt:
        return False
    if extract_quoted_spans(txt):
        return True
    return bool(_PRESEARCH_KW_RE.search(txt) or _NICHE_LOCAL_TRIVIA_RE.search(txt))


def extract_ocr_options(ocr_text: str) -> list[str]:
    """Extract visible A-D candidate option texts from OCR lines (handling badge artifacts like 'AA')."""
    options: list[str] = []
    seen: set[str] = set()
    for raw_ln in (ocr_text or "").splitlines():
        ln = re.sub(r"\s+", " ", raw_ln).strip()
        if not ln or _UI_NOISE_LINE_RE.search(ln):
            continue
        m = re.match(r"^(?:([A-Da-d])[\.\)\:\-]|([A-D]{2}|[B-D]|Cc|c|A))\s+(.+)$", ln)
        if not m:
            continue
        body = (m.group(3) or "").strip(" \t\r\n.,;:")
        if 1 <= len(body) <= 80 and body.lower() not in seen:
            seen.add(body.lower())
            options.append(body)
    return options


RISK_KEYWORDS = (
    "lirik",
    "lyrics",
    "lagu",
    "song",
    "penyanyi",
    "singer",
    "band",
    "album",
    "dipopulerkan",
    "judul",
    "film",
    "sutradara",
    "pencipta",
    "kutipan",
    "terjemahkan",
    "sandi",
    "kode",
    "kbbi",
    "kata baku",
    "tidak baku",
    "ejaan",
    "peribahasa",
    "idiom",
    "sinonim",
    "antonim",
    "tradisional",
    "nusantara",
    "olimpiade",
    "indonesia",
    "ri",
)

_LYRIC_POP_CUE_RE = re.compile(
    r"\b(?:lirik|lagu|penyanyi|band|album|dipopulerkan|dinyanyikan|vokalis)\b",
    re.I,
)
_CIPHER_DECODE_CUE_RE = re.compile(
    r"\b(?:terjemahkan|sandi|dekode|kode\s+rahasia|enkripsi|ubah\s+kata|sisipan)\b",
    re.I,
)
_RISK_KW_RE = re.compile(
    r"\b(?:"
    + "|".join(r"\s+".join(re.escape(part) for part in k.split()) for k in RISK_KEYWORDS)
    + r")\b",
    re.I,
)
_RIDDLE_STATE_CUE_RE = re.compile(
    r"\b(?:"
    r"berapa\b[^?\n]{0,40}\btersisa"
    r"|masih\s+tersisa"
    r"|menyala\b[^?\n]{0,40}\bmati"
    r")\b",
    re.I,
)
_RIDDLE_PUN_CUE_RE = re.compile(
    r"\b(?:"
    r"apa\s+yang\s+dikatakan"
    r"|apa\s+bedanya"
    r"|kenapa\b[^?\n]{0,40}\bselalu"
    r"|paling\s+(?:rendah\s+hati|sombong|sabar|setia|lucu|nakal|malas|jujur|baper|galau|takut|berani|pintar|ramah|pemalu|bahagia|sedih)"
    r"|tebak(?:an)?"
    r"|plesetan"
    r"|teka[\s-]+teki"
    r")\b",
    re.I,
)
_RIDDLE_JOKE_CATEGORY_RE = re.compile(
    r"\b(?:pekerjaan|profesi|cabang\s+olahraga|olahraga|hewan|binatang|buah|sayur|"
    r"benda|barang|makanan|minuman|kota|negara|kendaraan|alat|lagu|huruf)\s+apa\s+yang\b",
    re.I,
)
_RIDDLE_JOKE_TRAIT_RE = re.compile(
    r"\bapa\s+yang\s+(?:suka|sering|selalu|tidak\s+pernah|paling\s+"
    r"(?:berat|ringan|jauh|dekat|lama|cepat|tinggi|rendah|panjang|pendek|"
    r"besar|kecil|tajam|manis|pahit|panas|dingin|mahal|murah|kuat|sabar|"
    r"malas|rajin|pintar|bodoh|lucu|aneh))\b",
    re.I,
)
_RIDDLE_JOKE_WHY_RE = re.compile(
    r"\b(?:kenapa|mengapa)\s+.{3,45}\b(?:selalu|tidak\s+pernah|suka)\b",
    re.I,
)
_RIDDLE_JOKE_START_RE = re.compile(
    r"^(?:pekerjaan|profesi|cabang\s+olahraga|olahraga|hewan|binatang|buah|sayur|"
    r"benda|barang|makanan|minuman|kota|negara|kendaraan|alat|huruf)\s+yang\s+"
    r"(?:selalu|sering|suka|tidak\s+pernah|paling\s+"
    r"(?:berat|ringan|jauh|dekat|siap|lama|cepat|tinggi|rendah|"
    r"besar|kecil|manis|pahit|kuat|sabar|malas|rajin|lucu|aneh))\b",
    re.I,
)
_STRING_COUNT_PUZZLE_RE = re.compile(
    r"(?:\bberapa\s+(?:banyak\s+)?(?:jumlah\s+)?(?:huruf|abjad|angka|vokal|konsonan|suku\s+kata|karakter|kata)\b"
    r"|\bhuruf\s+(?:apa|keberapa|vokal|konsonan)\b"
    r"|\b(?:dibalik|kebalikan\s+(?:kata|huruf)|anagram|palindrom|susun\s+ulang\s+huruf)\b)",
    re.I,
)
_TRICK_LOGIC_RE = re.compile(
    r"(?:\b(?:tiap|setiap)\s+[A-Za-z\u00C0-\u00FF]{2,24}\s+(?:ada|memiliki|melihat|berhadapan|di\s+depan|di\s+belakang)\b"
    r"|\bmenyalip\s+(?:posisi|urutan|juara)\b"
    r"|\bditulis\s+dari\s+(?:jumlah|urutan)\s+(?:terbanyak|terbesar|terkecil|tersedikit)\b"
    r"|\b(?:anak|adik|kakak)\s+dari\b[^?\n]{0,30}\b(?:bukan|siapa)\b"
    r"|\bberapa\s+(?:kali|banyak)\b[^?\n]{0,35}\b(?:saling\s+berjabat|bersalaman|berpapasan|melewati)\b)",
    re.I,
)
_NICHE_LOCAL_TRIVIA_RE = re.compile(
    r"(?:\b(?:ikon|logo|maskot|fitur|halaman|bagian|menu|misi|tab|tombol|slogan|tagline|singkatan|kepanjangan|julukan|tema\s+resmi)\b"
    r"|\bsebelum\s+(?:berbentuk|bernama|diganti|berubah|resmi)\b"
    r"|\bpertama\s+kali\s+(?:mengudara|dirilis|diluncurkan|diresmikan|dibuka|diperkenalkan)\b)",
    re.I,
)
_SCIENTIFIC_OR_HISTORICAL_RE = re.compile(
    r"\b(?:ilmiah|fisika|kimia|biologi|gravitasi|atmosfer|fotosintesis|evolusi|"
    r"planet|tata\s+surya|matahari|bumi|orbit|sejarah|perang|kemerdekaan|"
    r"abad|tahun\s+\d{4}|presiden|kerajaan|ekonomi|inflasi|konstitusi|undang[\s-]+undang)\b",
    re.I,
)


def detect_riddle_joke(question_text: str) -> str | None:
    """Return 'riddle_joke:<cue>' on general Indonesian joke/tebak-tebakan question templates."""
    flat = re.sub(r"\s+", " ", strip_spectator_banner_text(question_text or "")).strip()
    if not flat:
        return None
    flat_clean = re.sub(r"^(?:q\s*[:\-]?\s*|\d{1,2}\s+)", "", flat, flags=re.I).strip()
    m_cat = _RIDDLE_JOKE_CATEGORY_RE.search(flat_clean)
    if m_cat:
        cue = re.sub(r"\s+", " ", m_cat.group(0).lower()).strip()[:24]
        return f"riddle_joke:{cue}"
    m_start = _RIDDLE_JOKE_START_RE.search(flat_clean)
    if m_start:
        cue = re.sub(r"\s+", " ", m_start.group(0).lower()).strip()[:24]
        return f"riddle_joke:{cue}"
    if _SCIENTIFIC_OR_HISTORICAL_RE.search(flat_clean):
        return None
    m_trait = _RIDDLE_JOKE_TRAIT_RE.search(flat_clean)
    if m_trait:
        cue = re.sub(r"\s+", " ", m_trait.group(0).lower()).strip()[:24]
        return f"riddle_joke:{cue}"
    word_count = len(re.findall(r"[A-Za-z\u00C0-\u00FF0-9]+", flat_clean))
    if word_count <= 14:
        m_why = _RIDDLE_JOKE_WHY_RE.search(flat_clean)
        if m_why:
            cue = re.sub(r"\s+", " ", m_why.group(0).lower()).strip()[:24]
            return f"riddle_joke:{cue}"
    return None


def is_joke_riddle(risk_reason: str, question_text: str = "") -> bool:
    """Return True if card is classified or structurally shaped as a joke/wordplay riddle."""
    low = str(risk_reason or "").strip().lower()
    if low.startswith(("riddle_joke:", "riddle_pun:", "riddle:")):
        return True
    return bool(detect_riddle_joke(question_text))
_TRIVIAL_BARE_ARITH_RE = re.compile(
    r"^(?:q\s*:\s*)?(?:berapa(?:\s+hasil(?:\s+dari)?)?|hasil(?:\s+dari)?)\s*\d+(?:[.,]\d+)?\s*[x×\*\/\+\-\:÷]\s*\d+(?:[.,]\d+)?\s*\??$",
    re.I,
)
_MATH_WORD_CUE_RE = re.compile(
    r"(?:\b(?:berapa|total|jumlah|sisa|harga|diskon|persen|lembar|setiap|jarak|ujung|kecepatan|waktu|luas|keliling|rata[\s-]+rata|perbandingan|lebih\s+(?:banyak|sedikit))\b|%)",
    re.I,
)
_CLOCK_TIME_RE = re.compile(
    r"(?:\b(?:pukul|jam)\s+\d{1,2}[.:]\d{2}\b|\b\d{1,2}[.:]\d{2}\s*(?:wib|wita|wit|am|pm)\b|\b\d{1,2}:\d{2}\b)",
    re.I,
)
_STANDALONE_YEAR_RE = re.compile(
    r"(?<!rp\s)(?<!rp)\b(?:1[5-9]\d{2}|20\d{2})\b(?!\s*(?:km|m|cm|mm|kg|gram|g|liter|l|jam|menit|detik|tahun|bulan|hari|minggu|buah|orang|butir|ekor|lembar|batang|titik|tiang|pohon|kali|%))",
    re.I,
)
_NUM_TOKEN_RE = re.compile(r"\b\d+(?:[.,]\d+)?\b")


def _detect_math_word_risk(question_text: str) -> str | None:
    """Return 'math_word:<cue>' when a question has >=2 distinct numeric tokens and a quantitative cue."""
    flat = re.sub(r"\s+", " ", question_text or "").strip()
    if not flat or _TRIVIAL_BARE_ARITH_RE.match(flat):
        return None
    flat = re.sub(r"^\s*(?:q\s*:\s*)?\d{1,2}\s+(?=[A-Z\u00C0-\u00DF])", "", flat)
    m_cue = _MATH_WORD_CUE_RE.search(flat)
    if not m_cue:
        return None
    cleaned = _CLOCK_TIME_RE.sub(" ", flat)
    cleaned = _STANDALONE_YEAR_RE.sub(" ", cleaned)
    cleaned = re.sub(r"\brp\.?\s*", " ", cleaned, flags=re.I)
    nums = _NUM_TOKEN_RE.findall(cleaned)
    if len(set(nums)) < 2:
        return None
    raw_cue = re.sub(r"\s+", " ", m_cue.group(0).lower()).strip()[:24]
    cue = "persen" if raw_cue == "%" else raw_cue
    return f"math_word:{cue}"


def question_has_embedded_graphic(
    raw_card_rgb: Image.Image,
    question_box: tuple[int, int, int, int] | None,
) -> bool:
    """Return True if >2.5% of question_box area contains saturated colored pixels (flags/artwork/logos)."""
    if question_box is None or raw_card_rgb is None:
        return False
    x1, y1, x2, y2 = question_box
    w, h = raw_card_rgb.size
    cx1, cy1 = max(0, int(x1)), max(0, int(y1))
    cx2, cy2 = min(w, int(x2)), min(h, int(y2))
    if cx2 <= cx1 or cy2 <= cy1:
        return False
    rgb = raw_card_rgb if raw_card_rgb.mode == "RGB" else raw_card_rgb.convert("RGB")
    arr = np.asarray(rgb.crop((cx1, cy1, cx2, cy2)), dtype=np.int16)
    if arr.size == 0:
        return False
    chroma = arr.max(axis=2) - arr.min(axis=2)
    return float((chroma > 45).mean()) > 0.025


@dataclass
class StructuredCardOCR:
    """Structured 2-block OCR output inside CARD-BOX (QUESTION_BOX + OPTION_BOXES[A..D])."""

    question: str = ""
    options: dict[str, str] = field(default_factory=dict)
    question_box: tuple[int, int, int, int] | None = None
    option_boxes: dict[str, tuple[int, int, int, int]] = field(default_factory=dict)
    option_text_boxes: dict[str, tuple[int, int, int, int]] = field(default_factory=dict)
    excluded_boxes: list[tuple[int, int, int, int]] = field(default_factory=list)
    clean_text: str = ""
    is_spectator: bool = False
    is_non_quiz: bool = False
    structured: bool = False
    ocr_ms: int = 0
    mode: str = "ACTIVE"
    card_bbox: tuple[int, int, int, int] | None = None
    raw_text: str = ""
    session_phase: str = ""


def classify_card_risk(
    ocr_text: str,
    structured: StructuredCardOCR | None = None,
) -> tuple[bool, str]:
    """Zero-leakage heuristic classifying a quiz card as high-risk (Deep concurrency) vs standard.

    Triggers True ONLY on general structural cues:
    1) Quoted substrings >= 10 chars,
    2) General pop-culture / quote / cipher / Indonesian language-precision / local-trivia keywords, or
    3) Near-miss option/line pairs (>= 12 chars, SequenceMatcher >= 0.78).
    """
    if structured is not None and structured.structured:
        q_clean = re.sub(r"\s+", " ", structured.question or "").strip()
        opt_bodies = [
            re.sub(r"\s+", " ", str(structured.options.get(k) or "")).strip().lower()
            for k in ("A", "B", "C", "D")
            if structured.options.get(k)
        ]
        combined_clean = "\n".join([q_clean] + [structured.options[k] for k in ("A", "B", "C", "D") if structured.options.get(k)]).strip()
        if not combined_clean:
            return False, "standard"
        m_ciph = _CIPHER_DECODE_CUE_RE.search(re.sub(r"\s+", " ", q_clean).strip())
        if m_ciph:
            cue = re.sub(r"\s+", " ", m_ciph.group(0).lower()).strip()[:24]
            return True, f"cipher_decode:{cue}"
        m_lyr = _LYRIC_POP_CUE_RE.search(re.sub(r"\s+", " ", q_clean).strip())
        if m_lyr and not _RIDDLE_JOKE_CATEGORY_RE.search(q_clean):
            cue = re.sub(r"\s+", " ", m_lyr.group(0).lower()).strip()[:24]
            return True, f"lyric_pop:{cue}"
        m_str = _STRING_COUNT_PUZZLE_RE.search(q_clean)
        if m_str:
            cue = re.sub(r"\s+", " ", m_str.group(0).lower()).strip()[:24]
            return True, f"string_count_puzzle:{cue}"
        m_pun = _RIDDLE_PUN_CUE_RE.search(q_clean)
        if m_pun:
            cue = re.sub(r"\s+", " ", m_pun.group(0).lower()).strip()[:24]
            return True, f"riddle_pun:{cue}"
        m_state = _RIDDLE_STATE_CUE_RE.search(q_clean)
        if m_state:
            cue = re.sub(r"\s+", " ", m_state.group(0).lower()).strip()[:24]
            return True, f"riddle_state:{cue}"
        joke_tag = detect_riddle_joke(q_clean)
        if joke_tag:
            return True, joke_tag
        m_trick = _TRICK_LOGIC_RE.search(q_clean)
        if m_trick:
            cue = re.sub(r"\s+", " ", m_trick.group(0).lower()).strip()[:24]
            return True, f"trick_logic:{cue}"
        if extract_quoted_spans(combined_clean):
            return True, "quoted-text"
        m_niche = _NICHE_LOCAL_TRIVIA_RE.search(q_clean)
        if m_niche:
            cue = re.sub(r"\s+", " ", m_niche.group(0).lower()).strip()[:24]
            return True, f"niche_local_trivia:{cue}"
        m_kw = _RISK_KW_RE.search(re.sub(r"\s+", " ", combined_clean).strip())
        if m_kw:
            kw_label = re.sub(r"\s+", " ", m_kw.group(0).lower()).strip()
            return True, f"keyword:{kw_label}"
        cands = [c for c in opt_bodies if len(c) >= 12]
        for i in range(len(cands)):
            for j in range(i + 1, len(cands)):
                if cands[i] == cands[j]:
                    continue
                ratio = SequenceMatcher(None, cands[i], cands[j]).ratio()
                if ratio >= 0.78:
                    return True, f"near-miss:{ratio:.2f}"
        math_tag = _detect_math_word_risk(q_clean)
        if math_tag:
            return True, math_tag
        return False, "standard"

    cleaned = _clean_ocr_lines(ocr_text)
    if not cleaned:
        return False, "standard"

    flat_cleaned = re.sub(r"\s+", " ", cleaned).strip()
    q_only_lines = [
        ln for ln in cleaned.splitlines()
        if not re.match(r"^\s*[A-D]\s*[\.\)\:\-]\s*", ln, re.I)
    ]
    q_only_flat = re.sub(r"\s+", " ", " ".join(q_only_lines)).strip() or flat_cleaned
    m_ciph = _CIPHER_DECODE_CUE_RE.search(flat_cleaned)
    if m_ciph:
        cue = re.sub(r"\s+", " ", m_ciph.group(0).lower()).strip()[:24]
        return True, f"cipher_decode:{cue}"
    m_lyr = _LYRIC_POP_CUE_RE.search(flat_cleaned)
    if m_lyr and not _RIDDLE_JOKE_CATEGORY_RE.search(q_only_flat):
        cue = re.sub(r"\s+", " ", m_lyr.group(0).lower()).strip()[:24]
        return True, f"lyric_pop:{cue}"
    m_str = _STRING_COUNT_PUZZLE_RE.search(q_only_flat)
    if m_str:
        cue = re.sub(r"\s+", " ", m_str.group(0).lower()).strip()[:24]
        return True, f"string_count_puzzle:{cue}"

    m_pun = _RIDDLE_PUN_CUE_RE.search(q_only_flat)
    if m_pun:
        cue = re.sub(r"\s+", " ", m_pun.group(0).lower()).strip()[:24]
        return True, f"riddle_pun:{cue}"
    m_state = _RIDDLE_STATE_CUE_RE.search(q_only_flat)
    if m_state:
        cue = re.sub(r"\s+", " ", m_state.group(0).lower()).strip()[:24]
        return True, f"riddle_state:{cue}"
    joke_tag = detect_riddle_joke(q_only_flat)
    if joke_tag:
        return True, joke_tag
    m_trick = _TRICK_LOGIC_RE.search(q_only_flat)
    if m_trick:
        cue = re.sub(r"\s+", " ", m_trick.group(0).lower()).strip()[:24]
        return True, f"trick_logic:{cue}"

    if extract_quoted_spans(cleaned):
        return True, "quoted-text"

    m_niche = _NICHE_LOCAL_TRIVIA_RE.search(q_only_flat)
    if m_niche:
        cue = re.sub(r"\s+", " ", m_niche.group(0).lower()).strip()[:24]
        return True, f"niche_local_trivia:{cue}"

    m_kw = _RISK_KW_RE.search(flat_cleaned)
    if m_kw:
        kw_label = re.sub(r"\s+", " ", m_kw.group(0).lower()).strip()
        return True, f"keyword:{kw_label}"

    # Check near-miss similarity across extracted option texts and non-UI lines >= 12 chars
    opt_bodies = [re.sub(r"\s+", " ", o).strip().lower() for o in extract_ocr_options(cleaned)]
    raw_lines = [
        re.sub(r"\s+", " ", ln).strip().lower()
        for ln in cleaned.splitlines()
        if not _UI_NOISE_LINE_RE.search(ln)
    ]
    for pool in (opt_bodies, raw_lines):
        candidates = [c for c in pool if len(c) >= 12]
        for i in range(len(candidates)):
            for j in range(i + 1, len(candidates)):
                if candidates[i] == candidates[j]:
                    continue
                ratio = SequenceMatcher(None, candidates[i], candidates[j]).ratio()
                if ratio >= 0.78:
                    return True, f"near-miss:{ratio:.2f}"

    math_tag = _detect_math_word_risk(" ".join(q_only_lines))
    if math_tag:
        return True, math_tag

    return False, "standard"


def extract_ocr_question_and_options(ocr_text: str) -> tuple[str, dict[str, str]]:
    """Extract question text and A-D option dictionary locally from OCR output."""
    cleaned = _clean_ocr_lines(ocr_text)
    if not cleaned:
        return "", {}

    options: dict[str, str] = {}
    q_lines: list[str] = []
    for ln in cleaned.splitlines():
        if _UI_NOISE_LINE_RE.search(ln):
            continue
        m = re.match(r"^(?:[©®@\(\[]*[)\]]*\s*)?(?:([A-Da-d])[\.\)\:\-]|([A-D]{2}|[B-D]|Cc|c|A))\s+(.+)$", ln)
        if m:
            ltr_raw = m.group(1) or m.group(2) or ""
            ltr = ltr_raw.upper()[:1]
            body = _strip_repeated_option_badge(ltr, _strip_selected_badge_text(m.group(3)))
            if ltr in ("A", "B", "C", "D") and body and ltr not in options:
                options[ltr] = body
                continue
        ln_q = re.sub(r"^Q:\s*", "", ln).strip()
        ln_q = re.sub(r"^\s*(?:[©®@\(\[]+[)\]]*\s*(?:[a-z]{2,3}\s+)?|\d{1,2}\s+(?=[A-Za-z]))", "", ln_q).strip()
        if len(ln_q) <= 2 or re.fullmatch(r"\d{1,2}", ln_q):
            continue
        q_lines.append(ln_q)

    question = normalize_ocr_whitespace(" ".join(q_lines))
    return question, options


def extract_presearch_queries(ocr_text: str) -> tuple[str, str]:
    """Return (general_query, lrclib_quoted_query) stripped of Shopee UI framing and A-D options."""
    cleaned = _clean_ocr_lines(ocr_text)
    if not cleaned:
        return "", ""

    quotes = extract_quoted_spans(cleaned)
    lrclib_query = max(quotes, key=len) if quotes else ""

    q_lines: list[str] = []
    for ln in cleaned.splitlines():
        if _UI_NOISE_LINE_RE.search(ln):
            continue
        if _OPTION_LINE_RE.match(ln):
            continue
        ln_q = re.sub(r"^Q:\s*", "", ln).strip()
        if len(ln_q) <= 2:
            continue
        q_lines.append(ln_q)

    question_core = re.sub(r"\s+", " ", " ".join(q_lines)).strip()
    if not question_core:
        question_core = re.sub(r"\s+", " ", re.sub(r"^Q:\s*", "", cleaned, flags=re.M)).strip()

    if lrclib_query and _PRESEARCH_LYRIC_ONLY_RE.search(cleaned):
        general_query = lrclib_query[:140]
    elif lrclib_query:
        general_query = (f"{lrclib_query} {question_core}" if len(lrclib_query) < 28 else lrclib_query)[:140]
    else:
        general_query = question_core[:140]

    return general_query.strip(), lrclib_query.strip()


def detect_active_phone_viewport(
    img_or_bytes: Image.Image | bytes,
) -> tuple[tuple[int, int, int, int], bool]:
    """Detect tight active non-black phone viewport (vx, vy, vw, vh) removing black sidebars/letterboxes."""
    if isinstance(img_or_bytes, Image.Image):
        rgb = img_or_bytes if img_or_bytes.mode == "RGB" else img_or_bytes.convert("RGB")
    else:
        with Image.open(io.BytesIO(img_or_bytes)) as _im:
            rgb = _im.convert("RGB")
    w, h = rgb.size
    if w < 32 or h < 32:
        return (0, 0, w, h), False

    arr = np.asarray(rgb, dtype=np.uint8)
    sx = max(1, w // 240)
    sy = max(1, h // 240)
    sub = arr[::sy, ::sx]
    sub_f = sub.astype(np.float32, copy=False)
    luma = 0.299 * sub_f[:, :, 0] + 0.587 * sub_f[:, :, 1] + 0.114 * sub_f[:, :, 2]
    non_black = (luma > 16.0) | (sub.max(axis=2) > 22)

    col_active = (luma.mean(axis=0) > 14.0) | (non_black.mean(axis=0) > 0.06)
    row_active = (luma.mean(axis=1) > 14.0) | (non_black.mean(axis=1) > 0.06)
    cx = np.where(col_active)[0]
    ry = np.where(row_active)[0]
    if cx.size == 0 or ry.size == 0:
        return (0, 0, w, h), False

    vx1 = max(0, int(cx[0]) * sx)
    vx2 = min(w, (int(cx[-1]) + 1) * sx)
    vy1 = max(0, int(ry[0]) * sy)
    vy2 = min(h, (int(ry[-1]) + 1) * sy)

    def _is_active_col(px_x: int) -> bool:
        col = arr[:, px_x]
        cf = col.astype(np.float32, copy=False)
        cl = 0.299 * cf[:, 0] + 0.587 * cf[:, 1] + 0.114 * cf[:, 2]
        return bool(cl.mean() > 14.0 or ((cl > 16.0) | (col.max(axis=1) > 22)).mean() > 0.06)

    def _is_active_row(px_y: int) -> bool:
        row = arr[px_y, vx1:vx2]
        if row.size == 0:
            return False
        rf = row.astype(np.float32, copy=False)
        rl = 0.299 * rf[:, 0] + 0.587 * rf[:, 1] + 0.114 * rf[:, 2]
        return bool(rl.mean() > 14.0 or ((rl > 16.0) | (row.max(axis=1) > 22)).mean() > 0.06)

    for px_x in range(max(0, vx1 - sx), min(vx2, vx1 + sx + 1)):
        if _is_active_col(px_x):
            vx1 = px_x
            break
    for px_x in range(min(w - 1, vx2 + sx), max(vx1, vx2 - sx - 1) - 1, -1):
        if _is_active_col(px_x):
            vx2 = px_x + 1
            break
    for px_y in range(max(0, vy1 - sy), min(vy2, vy1 + sy + 1)):
        if _is_active_row(px_y):
            vy1 = px_y
            break
    for px_y in range(min(h - 1, vy2 + sy), max(vy1, vy2 - sy - 1) - 1, -1):
        if _is_active_row(px_y):
            vy2 = px_y + 1
            break

    vw = vx2 - vx1
    vh = vy2 - vy1
    if vw <= 0 or vh <= 0 or (vw * vh) < int(0.15 * w * h):
        return (0, 0, w, h), False

    # Strip bright monochrome Windows window title bar sitting immediately above dark Android status bar
    title_trimmed = False
    top_cap = min(64, max(20, int(vh * 0.085)))
    if vh >= 120 and vw >= 80 and (vy1 + top_cap + 10) < vy2:
        top_band = arr[vy1 : vy1 + top_cap, vx1:vx2].astype(np.float32, copy=False)
        tb_luma = 0.299 * top_band[:, :, 0] + 0.587 * top_band[:, :, 1] + 0.114 * top_band[:, :, 2]
        tb_chroma = top_band.max(axis=2) - top_band.min(axis=2)
        row_mean_luma = tb_luma.mean(axis=1)
        row_mean_chroma = tb_chroma.mean(axis=1)
        row_dark_frac = (tb_luma < 55.0).mean(axis=1)
        is_bright_chrome = (row_mean_luma >= 180.0) & (row_mean_chroma <= 28.0)

        # Allow 0..2px thin top window border, then contiguous bright bar (min ~12-18px scaled) followed by dark Android status bar
        min_bar_px = max(12, min(22, int(round(18.0 * (vh / 960.0)))))
        bar_start = -1
        bar_end = -1
        for ry_i in range(0, min(6, len(is_bright_chrome))):
            if is_bright_chrome[ry_i]:
                bar_start = ry_i
                break
        if bar_start >= 0:
            cur_end = bar_start
            while cur_end < len(is_bright_chrome) and is_bright_chrome[cur_end]:
                cur_end += 1
            bar_h = cur_end - bar_start
            if min_bar_px <= bar_h <= 58:
                # Inspect up to 16 rows immediately below bright bar for dark horizontal Android status bar (mean luma < 55 across >=75%)
                sb_start = cur_end
                sb_end = min(len(row_dark_frac), sb_start + max(8, int(vh * 0.035)))
                dark_sb_rows = int(((row_mean_luma[sb_start:sb_end] < 55.0) & (row_dark_frac[sb_start:sb_end] >= 0.75)).sum())
                if dark_sb_rows >= 3:
                    vy1 += cur_end
                    vh = vy2 - vy1
                    title_trimmed = True

    if vx1 <= 2 and vy1 <= 2 and vx2 >= (w - 2) and vy2 >= (h - 2) and not title_trimmed:
        return (0, 0, w, h), False
    return (vx1, vy1, vw, vh), True


def crop_to_active_phone_viewport(
    pil_img: Image.Image,
) -> tuple[Image.Image, tuple[int, int, int, int], bool]:
    """Crop PIL RGB image to its active non-black phone viewport (vx, vy, vw, vh)."""
    rgb = pil_img if pil_img.mode == "RGB" else pil_img.convert("RGB")
    (vx, vy, vw, vh), trimmed = detect_active_phone_viewport(rgb)
    if not trimmed:
        return rgb, (vx, vy, vw, vh), False
    return rgb.crop((vx, vy, vx + vw, vy + vh)), (vx, vy, vw, vh), True


def detect_white_card_bbox(pil_img: Image.Image) -> dict[str, Any]:
    """Deterministic white-card bounding-box detector (<15ms, Pillow + NumPy) immune to black bars."""
    raw_rgb = pil_img if pil_img.mode == "RGB" else pil_img.convert("RGB")
    rgb, (vp_x, vp_y, _, _), vp_trimmed = crop_to_active_phone_viewport(raw_rgb)
    w, h = rgb.size
    if w < 80 or h < 120:
        ow, oh = raw_rgb.size
        return {
            "found": False,
            "bbox": (0, 0, ow, oh),
            "top_pct": 0,
            "bot_pct": 100,
            "mode": "ACTIVE",
            "p5_luma": 0.0,
            "tag": "FULL",
            "viewport_trimmed": vp_trimmed,
        }

    arr = np.asarray(rgb, dtype=np.uint8)
    step = 2 if (w >= 240 and h >= 480) else 1
    sub_all = arr[::step, ::step]
    sh, sw = sub_all.shape[:2]

    y1_s = max(0, int(sh * 0.18))
    y2_s = min(sh, int(sh * 0.82))
    band = sub_all[y1_s:y2_s, :]
    if band.size == 0:
        bx1, by1, bx2, by2 = int(w * 0.04), int(h * 0.26), int(w * 0.96), int(h * 0.69)
        return {
            "found": False,
            "bbox": (bx1, by1, bx2, by2),
            "top_pct": 26,
            "bot_pct": 69,
            "mode": "ACTIVE",
            "p5_luma": 0.0,
            "tag": "FALLBACK(26-69%)",
        }

    mn = band.min(axis=2)
    mx = band.max(axis=2)
    is_w = (mn >= 218) & ((mx - mn) <= 32)

    cx1_s = max(0, int(sw * 0.12))
    cx2_s = min(sw, int(sw * 0.88))
    cov = is_w[:, cx1_s:cx2_s].mean(axis=1)
    core = cov >= 0.68

    # Side margins keep internal card rows (question text, blue progress bar, lock banner, green/red reveal rows)
    # contiguous, while true orange outer background rejection (g_c > 80) blocks false bridges outside the card.
    lm = is_w[:, int(sw * 0.06) : max(int(sw * 0.06) + 1, int(sw * 0.10))].mean(axis=1) >= 0.50
    rm = is_w[:, int(sw * 0.90) : max(int(sw * 0.90) + 1, int(sw * 0.94))].mean(axis=1) >= 0.50
    r_c = band[:, cx1_s:cx2_s, 0].astype(np.int16)
    g_c = band[:, cx1_s:cx2_s, 1].astype(np.int16)
    b_c = band[:, cx1_s:cx2_s, 2].astype(np.int16)
    is_orange = (r_c > 180) & (g_c > 80) & ((r_c - b_c) > 55)
    not_orange = is_orange.mean(axis=1) < 0.25
    in_card = core | (lm & rm & not_orange)

    closed = in_card.copy()
    for i in range(1, len(closed) - 1):
        if (not closed[i]) and closed[i - 1] and closed[i + 1]:
            closed[i] = True

    spans: list[tuple[int, int]] = []
    cur: int | None = None
    for idx, flag in enumerate(closed):
        if flag and cur is None:
            cur = idx
        elif (not flag) and cur is not None:
            if float(core[cur:idx].mean()) >= 0.35:
                spans.append((cur, idx))
            cur = None
    if cur is not None and float(core[cur:].mean()) >= 0.35:
        spans.append((cur, len(closed)))

    valid = [
        (a + y1_s, b + y1_s, (b - a) / float(sh))
        for a, b in spans
        if 0.27 <= ((b - a) / float(sh)) <= 0.56
    ]
    if valid:
        sy1_s, sy2_s, _ = max(valid, key=lambda x: x[2])
        span_w = is_w[sy1_s - y1_s : sy2_s - y1_s, :]
        col_cov = span_w.mean(axis=0)
        xs = np.where(col_cov >= 0.50)[0]
        x1 = max(0, int(xs[0]) * step - 4) if xs.size else int(w * 0.04)
        x2 = min(w, (int(xs[-1]) + 1) * step + 4) if xs.size else int(w * 0.96)
        if (x2 - x1) >= int(w * 0.76):
            y1 = max(0, sy1_s * step - 4)
            y2 = min(h, sy2_s * step + 4)
            ch = max(1, y2 - y1)
            cw = max(1, x2 - x1)
            opt_patch = arr[
                y1 + int(ch * 0.42) : max(y1 + int(ch * 0.42) + 1, y2 - int(ch * 0.03)),
                x1 + int(cw * 0.06) : max(x1 + int(cw * 0.06) + 1, x2 - int(cw * 0.06)),
            ]
            p5, dark_cnt = _measure_patch_dark_p5(opt_patch)
            # Multi-signal Active vs Spectator check above the white quiz card (y = 11%..21%)
            upper_stats = sub_all[max(0, int(sh * 0.11)) : max(1, int(sh * 0.21)), cx1_s:cx2_s].astype(np.int16)
            upper_blue_ratio = 0.0
            if upper_stats.size > 0:
                ub = (upper_stats[:, :, 2] > (upper_stats[:, :, 0] + 45)) & (upper_stats[:, :, 2] > 120)
                upper_blue_ratio = float(ub.mean())
            upper_s = sub_all[max(0, int(sh * 0.06)) : max(1, sy1_s - 2), cx1_s:cx2_s]
            upper_white_cnt = 0
            if upper_s.size > 0:
                u_mn = upper_s.min(axis=2)
                u_mx = upper_s.max(axis=2)
                u_row = ((u_mn >= 220) & ((u_mx - u_mn) <= 30)).mean(axis=1) >= 0.65
                in_u = False
                for uf in u_row:
                    if uf and not in_u:
                        upper_white_cnt += 1
                        in_u = True
                    elif not uf:
                        in_u = False
            is_spec_upper = (upper_blue_ratio < 0.12) and (upper_white_cnt >= 2) and (sy1_s >= int(sh * 0.28))
            mode = "SPECTATOR" if ((dark_cnt >= 30 and p5 > 65.0) or is_spec_upper) else "ACTIVE"
            top_pct = max(0, int(round((y1 / float(h)) * 100.0)))
            bot_pct = min(100, int(round((y2 / float(h)) * 100.0)))
            return {
                "found": True,
                "bbox": (x1 + vp_x, y1 + vp_y, x2 + vp_x, y2 + vp_y),
                "top_pct": top_pct,
                "bot_pct": bot_pct,
                "mode": mode,
                "upper_stacked_cards": upper_white_cnt,
                "upper_blue_ratio": round(upper_blue_ratio, 3),
                "p5_luma": round(p5, 1),
                "tag": f"CARD-BOX({top_pct}-{bot_pct}%) mode={mode}",
            }

    bx1, by1, bx2, by2 = int(w * 0.04), int(h * 0.26), int(w * 0.96), int(h * 0.69)
    opt_patch = arr[
        by1 + int((by2 - by1) * 0.42) : max(by1 + 1, by2 - int((by2 - by1) * 0.03)),
        bx1 + int((bx2 - bx1) * 0.06) : max(bx1 + 1, bx2 - int((bx2 - bx1) * 0.06)),
    ]
    p5, dark_cnt = _measure_patch_dark_p5(opt_patch)
    mode = "SPECTATOR" if (dark_cnt >= 30 and p5 > 65.0) else "ACTIVE"
    return {
        "found": False,
        "bbox": (bx1 + vp_x, by1 + vp_y, bx2 + vp_x, by2 + vp_y),
        "top_pct": 26,
        "bot_pct": 69,
        "mode": mode,
        "p5_luma": round(p5, 1),
        "tag": f"FALLBACK(26-69%) mode={mode}",
    }


def _measure_patch_dark_p5(rgb_or_gray_arr: np.ndarray) -> tuple[float, int]:
    """Compute 5th-percentile dark-pixel luminance (<200) to distinguish gray Spectator ink."""
    if rgb_or_gray_arr.size == 0:
        return 255.0, 0
    if rgb_or_gray_arr.ndim == 3:
        arr = rgb_or_gray_arr.astype(np.float32, copy=False)
        luma = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    else:
        luma = rgb_or_gray_arr.astype(np.float32, copy=False)
    dark = luma[luma < 200.0]
    if dark.size == 0:
        return 255.0, 0
    return float(np.percentile(dark, 5)), int(dark.size)


def measure_card_dark_p5(pil_img: Image.Image) -> tuple[float, int]:
    """Measure dark-ink 5th-percentile luminance inside the options region (lower 58%) of a cropped card."""
    rgb = pil_img if pil_img.mode in ("RGB", "L") else pil_img.convert("RGB")
    arr = np.asarray(rgb)
    h, w = arr.shape[:2]
    patch = arr[int(h * 0.42) : max(int(h * 0.42) + 1, int(h * 0.97)), int(w * 0.06) : max(int(w * 0.06) + 1, int(w * 0.94))]
    return _measure_patch_dark_p5(patch)


def _stretch_card_levels_arr(arr: np.ndarray, p5: float) -> np.ndarray:
    """Auto-levels black/white stretch mapping dim Spectator gray ink to crisp charcoal on pure 255 white."""
    bp = max(0.0, min(155.0, float(p5) - 4.0))
    wp = 232.0
    stretched = np.clip((arr.astype(np.float32) - bp) / max(1.0, wp - bp), 0.0, 1.0) * 235.0 + 20.0
    return np.clip(stretched, 0.0, 255.0).astype(np.uint8)


def enhance_card_for_vision(
    pil_img: Image.Image,
    force_spectator: bool | None = None,
) -> tuple[Image.Image, bool, float]:
    """Apply contrast stretch + subtle UnsharpMask only when card text is dim (Spectator Mode)."""
    rgb = pil_img if pil_img.mode == "RGB" else pil_img.convert("RGB")
    p5, dark_cnt = measure_card_dark_p5(rgb)
    is_low_contrast = (
        bool(force_spectator)
        if force_spectator is not None
        else (dark_cnt >= 30 and 65.0 < p5 < 210.0)
    )
    if not is_low_contrast:
        return rgb, False, p5

    stretched = Image.fromarray(_stretch_card_levels_arr(np.asarray(rgb, dtype=np.uint8), p5), mode="RGB")
    sharpened = stretched.filter(ImageFilter.UnsharpMask(radius=0.8, percent=80, threshold=3))
    return sharpened, True, p5


def _prepare_spectator_ocr_gray(gray_arr: np.ndarray, p5: float) -> np.ndarray:
    """Apply a gentler Spectator tone curve and suppress option-box borders for local Tesseract OCR."""
    gh, _ = gray_arr.shape
    bp = max(0.0, min(145.0, float(p5) - 12.0))
    wp = 228.0
    stretched = np.clip((gray_arr.astype(np.float32) - bp) / max(1.0, wp - bp), 0.0, 1.0) * 235.0 + 20.0
    out = np.clip(stretched, 0.0, 255.0).astype(np.uint8)

    y0 = int(gh * 0.36)
    sub = out[y0:, :]
    sh, sw = sub.shape
    if sh > 8 and sw > 20:
        pad = max(3, int(round(gh * 0.008)))
        h_border = (sub[:, int(sw * 0.08) : int(sw * 0.92)] < 225).mean(axis=1) > 0.55
        for r in np.where(h_border)[0]:
            sub[max(0, r - pad) : min(sh, r + pad + 1), :] = 255

        edge_cols = list(range(0, int(sw * 0.10))) + list(range(int(sw * 0.90), sw))
        v_cols = [cx for cx in edge_cols if (sub[:, cx] < 225).mean() > 0.25]
        for cx in v_cols:
            sub[:, max(0, cx - pad) : min(sw, cx + pad + 1)] = 255
    return out


def _prepare_ocr_grayscale(pil_img: Image.Image) -> tuple[Image.Image, float, int]:
    """Crop portrait UI chrome if present, prepare Spectator or Active gray image, mask timer, upscale 2x."""
    rgb = pil_img if pil_img.mode == "RGB" else pil_img.convert("RGB")
    w, h = rgb.size
    if h > int(w * 1.45):
        info = detect_white_card_bbox(rgb)
        rgb = rgb.crop(info["bbox"])
        p5 = float(info["p5_luma"])
        cw_r, ch_r = rgb.size
        opt_patch = np.asarray(rgb)[
            int(ch_r * 0.42) : max(int(ch_r * 0.42) + 1, int(ch_r * 0.97)),
            int(cw_r * 0.06) : max(int(cw_r * 0.06) + 1, int(cw_r * 0.94)),
        ]
        p5, dark_cnt = _measure_patch_dark_p5(opt_patch)
    else:
        p5, dark_cnt = measure_card_dark_p5(rgb)

    gray = rgb.convert("L")
    gray_arr = np.asarray(gray, dtype=np.uint8).copy()
    is_low_contrast = dark_cnt >= 30 and 65.0 < p5 < 210.0
    if is_low_contrast:
        gray_arr = _prepare_spectator_ocr_gray(gray_arr, p5)
    else:
        gray_arr = np.asarray(ImageOps.autocontrast(Image.fromarray(gray_arr, mode="L"), cutoff=1), dtype=np.uint8).copy()

    gh, gw = gray_arr.shape
    # Mask top-left circular countdown timer so Tesseract never reads it into question text
    gray_arr[: max(1, int(gh * 0.16)), : max(1, int(gw * 0.24))] = 255
    pre_im = Image.fromarray(gray_arr, mode="L")
    scale = min(2.0, 900.0 / max(1, gh))
    if abs(scale - 1.0) > 0.05:
        pre_im = pre_im.resize(
            (max(1, int(round(gw * scale))), max(1, int(round(gh * scale)))),
            Image.LANCZOS,
        )
    return pre_im, p5, dark_cnt


def _recognize_with_optional_psm(engine: Any, pre_im: Image.Image, psm: int = 6) -> str:
    """Call engine.recognize_image cleanly while preserving compatibility with test stubs lacking psm."""
    if psm == 6:
        return engine.recognize_image(pre_im)
    try:
        return engine.recognize_image(pre_im, psm=psm)
    except TypeError:
        return ""


def _select_four_consistent_boxes(
    opt_cands: list[tuple[int, int, int, int]],
    card_h: int,
) -> list[tuple[int, int, int, int]] | None:
    """Select 4 vertically consistent option boxes or interpolate from 3 uniform boxes."""
    if len(opt_cands) >= 4:
        cand4 = opt_cands[-4:]
        hs = [b[3] - b[1] for b in cand4]
        if min(hs) > 0 and max(hs) <= min(hs) * 1.45:
            return cand4
    if len(opt_cands) == 3:
        cand3 = opt_cands
        med_h = int(round(np.median([b[3] - b[1] for b in cand3])))
        pitches = [cand3[i + 1][1] - cand3[i][1] for i in range(2)]
        p_min = max(med_h + 2, min(pitches))
        bx1 = int(np.median([b[0] for b in cand3]))
        bx2 = int(np.median([b[2] for b in cand3]))
        if pitches[0] > p_min * 1.55:
            ny1 = cand3[0][1] + p_min
            return [cand3[0], (bx1, ny1, bx2, ny1 + med_h), cand3[1], cand3[2]]
        if pitches[1] > p_min * 1.55:
            ny1 = cand3[1][1] + p_min
            return [cand3[0], cand3[1], (bx1, ny1, bx2, ny1 + med_h), cand3[2]]
        if cand3[0][1] >= int(card_h * 0.36) and (cand3[2][3] >= int(card_h * 0.84) or (cand3[0][1] - p_min) >= int(card_h * 0.20)):
            ny1 = max(int(card_h * 0.20), cand3[0][1] - p_min)
            return [(bx1, ny1, bx2, ny1 + med_h)] + cand3
        if cand3[2][3] + p_min <= int(card_h * 0.98):
            ny1 = cand3[2][1] + p_min
            return cand3 + [(bx1, ny1, bx2, min(card_h - 2, ny1 + med_h))]
        ny1 = max(int(card_h * 0.20), cand3[0][1] - p_min)
        return [(bx1, ny1, bx2, ny1 + med_h)] + cand3
    return None


def _project_option_slots_from_highlight(
    arr: np.ndarray,
    h: int,
    w: int,
    max_top_frac: float = 0.465,
    min_top_frac: float = 0.35,
) -> list[tuple[int, int, int, int]] | None:
    """Reconstruct all 4 A-D slots when a blue/green/red selected/revealed option stands out."""
    r = arr[:, :, 0].astype(np.int16)
    g = arr[:, :, 1].astype(np.int16)
    b = arr[:, :, 2].astype(np.int16)
    is_blue = (b > r + 45) & (b > 130)
    is_green = (g > r + 20) & (g > 85)
    is_red = (r > g + 35) & (r > 165) & (np.abs(g - b) < 40)
    hl = is_blue | is_green | is_red
    y_scan0 = int(h * 0.34)
    y_scan1 = min(h, int(h * 0.975))
    row_cov = hl[y_scan0:y_scan1, int(w * 0.12) : int(w * 0.88)].mean(axis=1) >= 0.35
    runs: list[tuple[int, int]] = []
    cur: int | None = None
    for idx, flg in enumerate(row_cov):
        if flg and cur is None:
            cur = idx
        elif (not flg) and cur is not None:
            if (idx - cur) >= max(8, int(h * 0.055)):
                runs.append((y_scan0 + cur, y_scan0 + idx))
            cur = None
    if cur is not None and (len(row_cov) - cur) >= max(8, int(h * 0.055)):
        runs.append((y_scan0 + cur, y_scan0 + len(row_cov)))
    if not runs:
        return None
    by1, by2 = runs[0]
    row_h = max(int(h * 0.115), min(int(h * 0.135), by2 - by1))
    pitch = max(int(round(h * 0.138)), min(int(round(h * 0.150)), int(round(row_h * 1.15))))
    bx1, bx2 = int(w * 0.05), int(w * 0.95)
    slots_below = max(0, min(3, int(round((int(h * 0.965) - by2) / float(max(12, pitch))))))
    bottom_d = min(int(round(h * 0.975)), max(int(round(h * 0.955)), by2 + slots_below * pitch))
    top_a = max(
        int(round(h * min_top_frac)),
        min(int(round(h * max_top_frac)), bottom_d - 4 * pitch - int(round(h * 0.014))),
    )
    return [(bx1, top_a + i * pitch, bx2, min(h - 2, top_a + i * pitch + row_h)) for i in range(4)]


def detect_option_boxes(
    card_rgb: Image.Image,
) -> tuple[dict[str, tuple[int, int, int, int]], dict[str, tuple[int, int, int, int]]] | tuple[None, None]:
    """Deterministically locate 4 stacked option boxes A-D and isolate borderless text crops."""
    rgb = card_rgb if card_rgb.mode == "RGB" else card_rgb.convert("RGB")
    arr = np.asarray(rgb, dtype=np.uint8)
    h, w = arr.shape[:2]
    if w < 80 or h < 120:
        return None, None
    gray = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]

    y0 = int(h * 0.24)
    y1 = min(h, int(h * 0.99))
    left_strip = gray[y0:y1, int(w * 0.03) : max(int(w * 0.03) + 1, int(w * 0.14))]
    # Also detect faint unselected pale-blue/lavender badge squares in the left column (B > R + 6)
    l_rgb = arr[y0:y1, int(w * 0.03) : max(int(w * 0.03) + 1, int(w * 0.14))].astype(np.int16)
    left_badge_blue = ((l_rgb[:, :, 2] - l_rgb[:, :, 0]) >= 6) & (l_rgb.mean(axis=2) < 248)
    right_strip = gray[y0:y1, int(w * 0.88) : max(int(w * 0.88) + 1, int(w * 0.97))]
    both_edge = ((left_strip.min(axis=1) < 242.0) | left_badge_blue.any(axis=1)) & (right_strip.min(axis=1) < 244.0)

    closed = both_edge.copy()
    for i in range(1, len(closed) - 1):
        if (not closed[i]) and closed[i - 1] and closed[i + 1]:
            closed[i] = True

    raw_bands: list[tuple[int, int]] = []
    cur: int | None = None
    min_run = max(8, int(h * 0.035))
    for idx, flag in enumerate(closed):
        if flag and cur is None:
            cur = idx
        elif (not flag) and cur is not None:
            if (idx - cur) >= min_run:
                raw_bands.append((y0 + cur, y0 + idx))
            cur = None
    if cur is not None and (len(closed) - cur) >= min_run:
        raw_bands.append((y0 + cur, y0 + len(closed)))

    opt_cands: list[tuple[int, int, int, int]] = []
    for by1, by2 in raw_bands:
        bh_pct = (by2 - by1) / float(h)
        if 0.075 <= bh_pct <= 0.165:
            sub = gray[by1:by2, :]
            col_dark = (sub < 242.0).mean(axis=0)
            lxs = np.where(col_dark[int(w * 0.02) : int(w * 0.14)] >= 0.35)[0]
            rxs = np.where(col_dark[int(w * 0.86) : int(w * 0.98)] >= 0.35)[0]
            bx1 = int(w * 0.02) + int(lxs[0]) if lxs.size else int(w * 0.05)
            bx2 = int(w * 0.86) + int(rxs[-1]) + 1 if rxs.size else int(w * 0.95)
            if (bx2 - bx1) >= int(w * 0.72):
                opt_cands.append((bx1, by1, bx2, by2))

    # Secondary fallback via horizontal box-border density across x in [10%, 90%]
    if len(opt_cands) < 3:
        h_mask = (gray[y0:y1, int(w * 0.10) : int(w * 0.90)] < 242.0).mean(axis=1) >= 0.55
        h_rows = np.where(h_mask)[0]
        edges: list[int] = []
        for r in h_rows:
            ry = y0 + int(r)
            if not edges or (ry - edges[-1]) > 4:
                edges.append(ry)
        paired: list[tuple[int, int, int, int]] = []
        i = 0
        while i + 1 < len(edges):
            span = (edges[i + 1] - edges[i]) / float(h)
            if 0.075 <= span <= 0.165:
                paired.append((int(w * 0.05), edges[i], int(w * 0.95), edges[i + 1]))
                i += 2
            else:
                i += 1
        if len(paired) >= len(opt_cands):
            opt_cands = paired

    selected = _select_four_consistent_boxes(opt_cands, h)
    if selected is None:
        selected = _project_option_slots_from_highlight(arr, h, w)
    if selected is None:
        return None, None

    opt_boxes = dict(zip(("A", "B", "C", "D"), selected))
    text_boxes: dict[str, tuple[int, int, int, int]] = {}
    for ltr, (bx1, by1, bx2, by2) in opt_boxes.items():
        bw = max(1, bx2 - bx1)
        bh = max(1, by2 - by1)
        iy1 = min(by2 - 2, by1 + max(3, int(round(bh * 0.13))))
        iy2 = max(iy1 + 4, by2 - max(3, int(round(bh * 0.13))))
        ix1 = min(bx2 - 8, bx1 + max(3, int(round(bw * 0.02))))
        ix2 = max(ix1 + 10, bx2 - max(3, int(round(bw * 0.02))))
        inset_rgb = arr[iy1:iy2, ix1:ix2]
        ih, iw = inset_rgb.shape[:2]
        if iw < 20 or ih < 6:
            text_boxes[ltr] = (ix1, iy1, ix2, iy2)
            continue

        inset_g = 0.299 * inset_rgb[:, :, 0] + 0.587 * inset_rgb[:, :, 1] + 0.114 * inset_rgb[:, :, 2]
        bg_luma = float(np.percentile(inset_g, 85))
        is_blue_badge = (inset_rgb[:, :, 2].astype(np.int16) - inset_rgb[:, :, 0].astype(np.int16)) > 8
        is_ink = (inset_g < (bg_luma - 18.0)) | is_blue_badge

        s_x0 = max(0, int(iw * 0.01))
        s_x1 = min(iw, int(iw * 0.24))
        col_has_ink = is_ink[:, s_x0:s_x1].any(axis=0)
        c_start: int | None = None
        c_end: int | None = None
        gap_lookahead = max(4, int(iw * 0.015))
        for ci in range(len(col_has_ink)):
            if col_has_ink[ci]:
                if c_start is None:
                    c_start = ci
                c_end = ci
            elif c_start is not None:
                if not col_has_ink[ci : min(len(col_has_ink), ci + gap_lookahead)].any():
                    break

        if c_end is not None:
            rel_cut = s_x0 + c_end + 1
            while rel_cut < min(iw - 10, int(iw * 0.26)) and (not is_ink[:, rel_cut].any()):
                rel_cut += 1
            text_x1_rel = max(s_x0 + c_end + 2, rel_cut - 3)
            if text_x1_rel < int(iw * 0.07) or text_x1_rel > int(iw * 0.26):
                text_x1_rel = int(iw * 0.15)
        else:
            text_x1_rel = int(iw * 0.15)

        text_boxes[ltr] = (ix1 + text_x1_rel, iy1, ix2, iy2)

    return opt_boxes, text_boxes


def detect_question_box(
    card_rgb: Image.Image,
    option_boxes: dict[str, tuple[int, int, int, int]],
    is_spectator_hint: bool | None = None,
) -> tuple[tuple[int, int, int, int], list[tuple[int, int, int, int]], bool]:
    """Detect chrome-free QUESTION_BOX using mode-aware MASK TIMER/INFO & MASK PENONTON bounds."""
    rgb = card_rgb if card_rgb.mode == "RGB" else card_rgb.convert("RGB")
    arr = np.asarray(rgb, dtype=np.uint8)
    h, w = arr.shape[:2]
    gray = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    opt_a_y1 = option_boxes["A"][1]
    excluded: list[tuple[int, int, int, int]] = []
    has_lock_banner = False

    # Bottom boundary q_y2: Spectator filled gray lock pill strictly above Option A (never overlapping Option A)
    q_y2 = max(12, opt_a_y1 - 2)
    scan_top = max(int(h * 0.18), opt_a_y1 - int(round(h * 0.095)))
    if opt_a_y1 > scan_top + 6:
        band_g = gray[scan_top:opt_a_y1, int(w * 0.10) : max(int(w * 0.10) + 1, int(w * 0.90))]
        is_banner_row = (band_g <= 246.0).mean(axis=1) >= 0.70
        b_runs: list[tuple[int, int]] = []
        cur: int | None = None
        for i, flg in enumerate(is_banner_row):
            if flg and cur is None:
                cur = i
            elif (not flg) and cur is not None:
                b_runs.append((scan_top + cur, scan_top + i))
                cur = None
        if cur is not None:
            b_runs.append((scan_top + cur, opt_a_y1))
        for by1, by2 in reversed(b_runs):
            bh_pct = (by2 - by1) / float(h)
            med_luma = float(np.median(gray[by1:by2, int(w * 0.10) : int(w * 0.90)]))
            if 0.035 <= bh_pct <= 0.11 and 215.0 <= med_luma <= 246.0:
                spec_bot = min(opt_a_y1 - max(1, int(round(h * 0.004))), by2)
                spec_top = max(
                    opt_a_y1 - int(round(h * 0.088)),
                    min(opt_a_y1 - int(round(h * 0.055)), by1),
                )
                if spec_bot > spec_top + 3:
                    excluded.append((int(w * 0.05), spec_top, int(w * 0.95), spec_bot))
                    has_lock_banner = True
                    q_y2 = max(12, spec_top - 1)
                break

    # Mode-aware Top boundary q_y1:
    # Scan dark text ink (luma < 95, x=5%..92%, excluding timer circle x<22% for y<18%) across y=3%..36%
    # Set mask_timer_bottom_y = min(chrome_bottom_y + 0.008*h, question_first_ink_y - 0.012*h), clamped [0.09*h, 0.195*h]
    start_y = max(3, int(h * 0.03))
    top_scan_limit = min(int(h * 0.25), q_y2 - 8)
    q_y1 = start_y
    r_c = arr[:, :, 0].astype(np.int16)
    g_c = arr[:, :, 1].astype(np.int16)
    b_c = arr[:, :, 2].astype(np.int16)
    is_blue_bar_px = (b_c > (r_c + 35)) & (b_c > 115)
    blue_bar_ratio = is_blue_bar_px[: max(1, top_scan_limit), int(w * 0.18) : int(w * 0.92)].mean(axis=1)
    blue_ring_ratio = is_blue_bar_px[: max(1, top_scan_limit), int(w * 0.04) : int(w * 0.20)].mean(axis=1)
    blue_rows = np.where((blue_bar_ratio >= 0.12) | (blue_ring_ratio >= 0.14))[0]
    spec_mode = bool(is_spectator_hint) if is_spectator_hint is not None else has_lock_banner

    # Locate question_first_ink_y (bold text band height >= 0.022*h, left-aligned x=4%..16%)
    ink_y_min = int(round(h * (0.145 if blue_rows.size > 0 else 0.105)))
    ink_y_max = min(q_y2 - 2, int(round(h * 0.36)))
    question_first_ink_y: int | None = None
    if ink_y_max > ink_y_min + 4:
        q_ink_band = gray[ink_y_min:ink_y_max, int(w * 0.05) : int(w * 0.92)] < 95.0
        # Exclude timer circle (x < 0.22*w) for y < 0.18*h
        excl_cut = max(0, min(q_ink_band.shape[0], int(round(h * 0.18)) - ink_y_min))
        excl_cols = max(0, int(round(w * 0.22)) - int(w * 0.05))
        if excl_cut > 0 and excl_cols > 0:
            q_ink_band[:excl_cut, :excl_cols] = False
        row_has_q_ink = q_ink_band.sum(axis=1) >= max(3, int(round(w * 0.015)))
        min_band_h = max(3, int(round(h * 0.022)))
        q_cur: int | None = None
        for idx, flg in enumerate(row_has_q_ink):
            if flg and q_cur is None:
                q_cur = idx
            elif (not flg) and q_cur is not None:
                if (idx - q_cur) >= min_band_h:
                    question_first_ink_y = ink_y_min + q_cur
                    break
                q_cur = None
        if question_first_ink_y is None and q_cur is not None and (len(row_has_q_ink) - q_cur) >= min_band_h:
            question_first_ink_y = ink_y_min + q_cur

    chrome_bottom_y: int | None = None
    if blue_rows.size > 0:
        chrome_bottom_y = int(blue_rows[-1])
    else:
        pill_limit = min(int(h * 0.18), q_y2 - 10)
        found_gutter = False
        chrome_end = start_y
        if pill_limit > start_y + 4:
            row_has_ink = (gray[:pill_limit, int(w * 0.04) : int(w * 0.96)] < 242.0).mean(axis=1) > 0.008
            in_chrome = False
            blank_run = 0
            min_gutter = max(4, int(h * 0.012))
            for r_i in range(start_y, pill_limit):
                if row_has_ink[r_i]:
                    in_chrome = True
                    blank_run = 0
                    chrome_end = r_i
                elif in_chrome:
                    blank_run += 1
                    if blank_run >= min_gutter:
                        found_gutter = True
                        break
        if found_gutter and chrome_end + 2 < q_y2 - 6:
            has_q_below = bool((gray[chrome_end + 2 : q_y2, int(w * 0.04) : int(w * 0.96)] < 235.0).any())
            if has_q_below:
                chrome_bottom_y = chrome_end + 1

    if chrome_bottom_y is not None:
        raw_mask = chrome_bottom_y + max(2, int(round(h * 0.008)))
        if question_first_ink_y is not None:
            raw_mask = min(raw_mask, question_first_ink_y - max(2, int(round(h * 0.012))))
        mask_bot = min(q_y2 - 8, int(round(h * 0.195)), max(int(round(h * 0.09)), raw_mask))
        if mask_bot > start_y + 3:
            excluded.append((int(w * 0.04), start_y, int(w * 0.96), mask_bot))
            q_y1 = max(start_y, mask_bot + 1)
    elif spec_mode:
        q_y1 = max(start_y, min(q_y2 - 8, int(h * 0.05)))

    qx1, qx2 = int(w * 0.04), int(w * 0.96)
    q_sub = gray[q_y1:q_y2, qx1:qx2]
    if q_sub.size > 0:
        ink_mask = q_sub < 238.0
        ry = np.where(ink_mask.any(axis=1))[0]
        rx = np.where(ink_mask.any(axis=0))[0]
        if ry.size and rx.size:
            pad = 4
            ny1 = max(q_y1, q_y1 + int(ry[0]) - pad)
            ny2 = min(q_y2, q_y1 + int(ry[-1]) + pad + 1)
            nx1 = max(qx1, qx1 + int(rx[0]) - pad)
            nx2 = min(qx2, qx1 + int(rx[-1]) + pad + 1)
            if ny2 > ny1 + 4 and nx2 > nx1 + 8:
                q_y1, q_y2, qx1, qx2 = ny1, ny2, nx1, nx2

    return (qx1, q_y1, qx2, q_y2), excluded, has_lock_banner


def _preprocess_ocr_strip(
    crop_rgb: Image.Image,
    *,
    low_contrast_boost: bool = False,
    is_option: bool = False,
) -> Image.Image:
    """Upscale (2x+ bicubic >=44px on Block-2 options, 3x Lanczos otherwise), adaptive contrast boost, + 14px pad."""
    gray = crop_rgb.convert("L")
    w, h = gray.size
    if is_option:
        scale = max(3 if h < 64 else 2, math.ceil(44.0 / max(1, h)))
        up = gray.resize((max(1, w * scale), max(44, h * scale)), Image.BICUBIC)
    else:
        up = gray.resize((max(1, w * 3), max(1, h * 3)), Image.LANCZOS)
    arr = np.asarray(up, dtype=np.float32)
    arr_min = float(arr.min())
    arr_max = float(arr.max())
    if arr_min >= 225.0 and (arr_max - arr_min) < 18.0:
        u8 = np.full(arr.shape, 255, dtype=np.uint8)
        padded = np.full((u8.shape[0] + 28, u8.shape[1] + 28), 255, dtype=np.uint8)
        padded[14:-14, 14:-14] = u8
        return Image.fromarray(padded, mode="L")
    p5 = float(np.percentile(arr, 5))
    p92 = float(np.percentile(arr, 92))
    is_dim = low_contrast_boost or ((p92 - p5) < 95.0 and p92 > 170.0)
    if is_dim:
        bg_arr = np.asarray(up.filter(ImageFilter.BoxBlur(radius=10)), dtype=np.float32)
        fg_diff = bg_arr - arr
        dim_ink = arr[fg_diff > 6.0]
        bp = float(np.percentile(dim_ink, 8)) if dim_ink.size >= 15 else p5
        wp = max(bp + 14.0, min(252.0, float(np.percentile(arr, 88))))
        norm = np.clip((arr - bp) / max(1.0, wp - bp), 0.0, 1.0)
        u8 = np.clip((norm**1.35) * 242.0 + 13.0, 0.0, 255.0).astype(np.uint8)
        sharp = Image.fromarray(u8, mode="L").filter(
            ImageFilter.UnsharpMask(radius=0.8, percent=85, threshold=2)
        )
        u8 = np.asarray(sharp, dtype=np.uint8)
    else:
        p90 = float(np.percentile(arr, 90))
        ink = arr[arr < (p90 - 15.0)]
        bp = float(np.percentile(ink, 4)) if ink.size >= 15 else float(np.percentile(arr, 2))
        wp = max(bp + 20.0, min(252.0, p90 - 2.0))
        u8 = np.clip((arr - bp) / max(1.0, wp - bp) * 239.0 + 16.0, 0.0, 255.0).astype(np.uint8)
    padded = np.full((u8.shape[0] + 28, u8.shape[1] + 28), 255, dtype=np.uint8)
    padded[14:-14, 14:-14] = u8
    return Image.fromarray(padded, mode="L")


def _needs_multiline_psm(crop_rgb: Image.Image, card_h: int) -> bool:
    """Detect tall multi-line option strips that benefit from PSM 6 instead of PSM 7."""
    _, ch = crop_rgb.size
    if ch <= int(card_h * 0.105):
        return False
    g = np.asarray(crop_rgb.convert("L"), dtype=np.float32)
    bg = float(np.percentile(g, 85))
    row_ink = (g < (bg - 18.0)).mean(axis=1) > 0.015
    bands = 0
    in_b = False
    for flg in row_ink:
        if flg and not in_b:
            bands += 1
            in_b = True
        elif not flg:
            in_b = False
    return bands >= 2


def render_card_zones_overlay(
    card_rgb: Image.Image,
    structured: StructuredCardOCR,
) -> Image.Image:
    """Draw structural OCR zone boxes onto card_rgb copy (green=Q, blue/cyan=A..D, red=excluded chrome)."""
    vis = (card_rgb if card_rgb.mode == "RGB" else card_rgb.convert("RGB")).copy()
    draw = ImageDraw.Draw(vis)
    for ex1, ey1, ex2, ey2 in structured.excluded_boxes:
        draw.rectangle([ex1, ey1, ex2, ey2], outline=(230, 40, 40), width=2)
    if structured.question_box is not None:
        draw.rectangle(structured.question_box, outline=(24, 185, 64), width=2)
    for ltr in ("A", "B", "C", "D"):
        if ltr in structured.option_boxes:
            draw.rectangle(structured.option_boxes[ltr], outline=(32, 108, 240), width=2)
        if ltr in structured.option_text_boxes:
            draw.rectangle(structured.option_text_boxes[ltr], outline=(0, 195, 220), width=2)
    return vis


def extract_structured_card_ocr(
    img_or_bytes: Image.Image | bytes,
    mode_hint: str | None = None,
    card_box_hint: dict[str, Any] | None = None,
) -> StructuredCardOCR:
    """Run deterministic 2-Block Structural Card OCR inside CARD-BOX on raw pre-contrast-stretched RGB."""
    t0 = time.time()
    engine = get_ocr_engine()
    try:
        if isinstance(img_or_bytes, Image.Image):
            src_rgb = img_or_bytes if img_or_bytes.mode == "RGB" else img_or_bytes.convert("RGB")
        else:
            with Image.open(io.BytesIO(img_or_bytes)) as im:
                src_rgb = im.convert("RGB")

        src_rgb, _, _ = crop_to_active_phone_viewport(src_rgb)
        if src_rgb.width > 560:
            nh = max(1, int(round(src_rgb.height * (560.0 / float(src_rgb.width)))))
            src_rgb = src_rgb.resize((560, nh), Image.BILINEAR)
        w, h = src_rgb.size
        card_bbox: tuple[int, int, int, int] = (0, 0, w, h)
        card_mode = str(mode_hint or "").strip().upper()
        hint_spec = bool(isinstance(card_box_hint, dict) and card_box_hint.get("is_spectator"))
        if h > int(w * 1.45):
            det = detect_white_card_bbox(src_rgb)
            if (not det.get("found")) and isinstance(card_box_hint, dict):
                try:
                    cx_f = float(card_box_hint.get("cx", 0.04))
                    cy_f = float(card_box_hint.get("cy", 0.25))
                    cw_f = float(card_box_hint.get("cw", 0.92))
                    ch_f = float(card_box_hint.get("ch", 0.45))
                    if 0.0 <= cx_f < 1.0 and 0.12 <= cy_f < 0.85 and cw_f >= 0.70 and ch_f >= 0.25:
                        card_bbox = (
                            max(0, int(round(cx_f * w))),
                            max(0, int(round(cy_f * h))),
                            min(w, int(round((cx_f + cw_f) * w))),
                            min(h, int(round((cy_f + ch_f) * h))),
                        )
                    else:
                        card_bbox = det["bbox"]
                except Exception:
                    card_bbox = det["bbox"]
            else:
                card_bbox = det["bbox"]
            card_rgb = src_rgb.crop(card_bbox)
            if not card_mode:
                card_mode = "SPECTATOR" if (hint_spec or str(det["mode"]) == "SPECTATOR") else str(det["mode"])
            p5 = float(det["p5_luma"])
            _, dark_cnt = measure_card_dark_p5(card_rgb)
        else:
            card_rgb = src_rgb
            p5, dark_cnt = measure_card_dark_p5(card_rgb)
            if not card_mode:
                card_mode = "SPECTATOR" if (hint_spec or (dark_cnt >= 30 and 65.0 < p5 < 210.0)) else "ACTIVE"

        if not engine.available:
            return StructuredCardOCR(
                is_spectator=(card_mode == "SPECTATOR"),
                ocr_ms=int((time.time() - t0) * 1000),
                mode=card_mode,
                card_bbox=card_bbox,
            )

        cw, ch = card_rgb.size
        opt_boxes, text_boxes = detect_option_boxes(card_rgb)
        if opt_boxes is not None and text_boxes is not None:
            q_box, excluded, has_lock = detect_question_box(
                card_rgb,
                opt_boxes,
                is_spectator_hint=(True if card_mode == "SPECTATOR" else None),
            )
            q_crop = card_rgb.crop(q_box)
            opt_crops = {k: card_rgb.crop(text_boxes[k]) for k in ("A", "B", "C", "D")}
            is_spec_visual = bool(has_lock or card_mode == "SPECTATOR" or (dark_cnt >= 30 and 65.0 < p5 < 210.0))

            b2_x1 = min(b[0] for b in opt_boxes.values())
            b2_y1 = opt_boxes["A"][1]
            b2_x2 = max(b[2] for b in opt_boxes.values())
            b2_y2 = opt_boxes["D"][3]
            b2_crop = card_rgb.crop((b2_x1, b2_y1, b2_x2, b2_y2))

            tasks: list[tuple[Image.Image, int]] = []
            task_slots: list[str] = []
            q_valid = is_valid_ocr_crop(q_crop)
            if q_valid:
                q_pre = _preprocess_ocr_strip(q_crop, low_contrast_boost=is_spec_visual)
                tasks.append((q_pre, 6))
                task_slots.append("Q")
            if is_valid_ocr_crop(b2_crop):
                b2_pre = _preprocess_ocr_strip(b2_crop, low_contrast_boost=is_spec_visual, is_option=True)
                tasks.append((b2_pre, 6))
                task_slots.append("B2")
            raw_outs = engine.recognize_batch(tasks) if tasks else []
            out_by_slot = {slot: (raw_outs[idx] or "") for idx, slot in enumerate(task_slots)}
            raw_q_txt = out_by_slot.get("Q", "")
            raw_b2_txt = out_by_slot.get("B2", "")

            _, opts = extract_ocr_question_and_options(raw_b2_txt)
            # Upward expansion recovery (<50ms): if Option A missing or A==B or <4 distinct options, expand Block-2 upward +12% of card_h
            dup_a_b = bool(
                opts.get("A")
                and opts.get("B")
                and re.sub(r"[^a-z0-9]+", "", str(opts["A"]).lower()) == re.sub(r"[^a-z0-9]+", "", str(opts["B"]).lower())
            )
            if (not opts.get("A")) or dup_a_b or (not has_valid_four_options(opts)):
                retry_y1 = max(int(ch * 0.14), b2_y1 - max(8, int(round(ch * 0.12))))
                if retry_y1 < b2_y1:
                    b2_up_crop = card_rgb.crop((b2_x1, retry_y1, b2_x2, b2_y2))
                    if is_valid_ocr_crop(b2_up_crop):
                        up_pre = _preprocess_ocr_strip(b2_up_crop, low_contrast_boost=is_spec_visual, is_option=True)
                        up_raw = _recognize_with_optional_psm(engine, up_pre, psm=6)
                        if up_raw:
                            _, up_opts = extract_ocr_question_and_options(up_raw)
                            for k_u in ("A", "B", "C", "D"):
                                if up_opts.get(k_u) and (k_u == "A" and (dup_a_b or not opts.get("A")) or not opts.get(k_u)):
                                    opts[k_u] = up_opts[k_u]

            # Targeted parallel re-OCR ONLY on genuinely missing individual option lines
            missing_keys = [
                k for k in ("A", "B", "C", "D")
                if not opts.get(k) or not re.search(r"[A-Za-z0-9]", str(opts.get(k) or ""))
            ]
            if missing_keys:
                miss_tasks: list[tuple[Image.Image, int]] = []
                miss_slots: list[str] = []
                opt_psms: dict[str, int] = {}
                for k in missing_keys:
                    oc = opt_crops[k]
                    if not is_valid_ocr_crop(oc):
                        opt_psms[k] = 7
                        continue
                    psm_k = 6 if _needs_multiline_psm(oc, ch) else 7
                    opt_psms[k] = psm_k
                    miss_tasks.append((_preprocess_ocr_strip(oc, low_contrast_boost=is_spec_visual, is_option=True), psm_k))
                    miss_slots.append(k)
                miss_outs = engine.recognize_batch(miss_tasks) if miss_tasks else []
                for idx_m, k_m in enumerate(miss_slots):
                    raw_k = miss_outs[idx_m] or ""
                    val = _strip_repeated_option_badge(
                        k_m,
                        _strip_selected_badge_text(strip_spectator_banner_text(raw_k) or normalize_ocr_whitespace(raw_k)),
                    )
                    if not val and is_valid_ocr_crop(opt_crops[k_m]):
                        boost_pre = _preprocess_ocr_strip(opt_crops[k_m], low_contrast_boost=True, is_option=True)
                        retry_raw = engine.recognize_image(boost_pre, psm=6 if opt_psms[k_m] != 6 else 7)
                        val = _strip_repeated_option_badge(
                            k_m,
                            _strip_selected_badge_text(strip_spectator_banner_text(retry_raw) or normalize_ocr_whitespace(retry_raw)),
                        )
                    if val:
                        b_ltr, b_body = _detect_leading_option_badge(val)
                        if b_ltr and b_ltr != k_m:
                            # Cross-letter shift detected on single-line retry: bind cleanly to actual badge letter if missing, never poison k_m
                            if not opts.get(b_ltr) and b_body:
                                opts[b_ltr] = b_body
                            opts.setdefault(k_m, "")
                        else:
                            opts[k_m] = val
                    else:
                        opts.setdefault(k_m, "")
            for k in ("A", "B", "C", "D"):
                if k in opts:
                    opts[k] = _strip_repeated_option_badge(k, opts.get(k, ""))
            # Guard: never allow A == B duplicate shift to pass silently as complete 4 options
            if (
                opts.get("A")
                and opts.get("B")
                and re.sub(r"[^a-z0-9]+", "", str(opts["A"]).lower()) == re.sub(r"[^a-z0-9]+", "", str(opts["B"]).lower())
            ):
                opts.pop("A", None)

            raw_opt_txts = [opts.get(k, "") for k in ("A", "B", "C", "D")]
            has_banner_text = bool(
                SPECTATOR_BANNER_RE.search(raw_q_txt)
                or SPECTATOR_BANNER_RE.search(raw_b2_txt)
                or any(SPECTATOR_BANNER_RE.search(t) for t in raw_opt_txts)
            )
            q_txt = strip_spectator_banner_text(raw_q_txt) or normalize_ocr_whitespace(raw_q_txt)
            q_txt = re.sub(r"^\s*(?:[©®@\(\[]+[)\]]*\s*(?:[a-z]{2,3}\s+)?|\d{1,2}\s+(?=[A-Za-z]))", "", q_txt).strip()
            is_spec = bool(is_spec_visual or has_banner_text or hint_spec)
            lines = [f"Q: {q_txt}"] + [f"{k}. {opts[k]}" for k in ("A", "B", "C", "D") if opts.get(k)]
            clean_text = "\n".join(lines).strip()
            _, _, is_non_quiz = classify_ocr_text(clean_text)
            session_phase = classify_non_quiz_screen(f"{raw_q_txt}\n{raw_b2_txt}\n{clean_text}")
            if has_lock or has_banner_text or re.search(r"detik tersisa|hanya .*pemain aktif", q_txt, re.I):
                q_txt = strip_spectator_banner_text(strip_ocr_ui_chrome(q_txt))
                lines = [f"Q: {q_txt}"] + [f"{k}. {opts[k]}" for k in ("A", "B", "C", "D") if opts.get(k)]
                clean_text = "\n".join(lines).strip()

            return StructuredCardOCR(
                question=q_txt,
                options=opts,
                question_box=q_box,
                option_boxes=opt_boxes,
                option_text_boxes=text_boxes,
                excluded_boxes=excluded,
                clean_text=clean_text,
                is_spectator=is_spec,
                is_non_quiz=is_non_quiz,
                structured=True,
                ocr_ms=int((time.time() - t0) * 1000),
                mode=card_mode,
                card_bbox=card_bbox,
                raw_text=clean_text,
                session_phase=session_phase,
            )

        # Graceful fallback for lobby/countdown/non-Shopee/question-only images without 4 option boxes
        if not is_valid_ocr_crop(card_rgb):
            return StructuredCardOCR(
                is_spectator=(card_mode == "SPECTATOR"),
                is_non_quiz=True,
                ocr_ms=int((time.time() - t0) * 1000),
                mode=card_mode,
                card_bbox=card_bbox,
            )
        pre_im, p5_f, dark_f = _prepare_ocr_grayscale(card_rgb)
        raw_text = engine.recognize_image(pre_im)
        _, text_spec, is_non_quiz = classify_ocr_text(raw_text)
        is_spec = bool(text_spec or card_mode == "SPECTATOR" or (dark_f >= 30 and 65.0 < p5_f < 210.0))
        cleaned = strip_ocr_ui_chrome(raw_text)
        if not cleaned and is_non_quiz:
            cleaned = _clean_ocr_lines(raw_text)
        q_fb, opts_fb = extract_ocr_question_and_options(cleaned)
        if len(opts_fb) < 2:
            cleaned_no_ready, _ = _strip_ready_phase_multiline(cleaned)
            q_stripped, opts_stripped = extract_ocr_question_and_options(cleaned_no_ready)
            if opts_stripped:
                opts_fb = opts_stripped
            q_fb = q_stripped or strip_ready_phase_lines(q_fb)
            cleaned = cleaned_no_ready
            if is_non_quiz and len(q_fb) >= 12 and not any(h in raw_text.lower() for h in _STRONG_NON_QUIZ_HINTS):
                is_non_quiz = False
        return StructuredCardOCR(
            question=q_fb,
            options=opts_fb,
            clean_text=cleaned,
            is_spectator=is_spec,
            is_non_quiz=is_non_quiz,
            structured=False,
            ocr_ms=int((time.time() - t0) * 1000),
            mode=card_mode,
            card_bbox=card_bbox,
            raw_text=raw_text,
            session_phase=classify_non_quiz_screen(raw_text),
        )
    except Exception:
        return StructuredCardOCR(
            ocr_ms=int((time.time() - t0) * 1000),
        )


def is_clean_phase1_question_text(text: str) -> bool:
    """Validate Block 1 after strip_card_boilerplate (>=12 non-space chars, >=3 words>=2 letters, >=60% alpha)."""
    cleaned = strip_card_boilerplate(text or "")
    non_space = re.sub(r"\s+", "", cleaned)
    if len(non_space) < 12:
        return False
    words = re.findall(r"[A-Za-z\u00C0-\u00FF]{2,}", cleaned)
    if len(words) < 3:
        return False
    letter_cnt = len(re.findall(r"[A-Za-z\u00C0-\u00FF]", non_space))
    return (letter_cnt / float(len(non_space))) >= 0.60


def _is_math_expr_question_text(text: str) -> bool:
    """Allow short valid arithmetic prompts (e.g. 'Berapa hasil 25 x 4?') with >=2 words + math expression."""
    cleaned = strip_card_boilerplate(text or "")
    non_space = re.sub(r"\s+", "", cleaned)
    if len(non_space) < 12:
        return False
    words = re.findall(r"[A-Za-z\u00C0-\u00FF]{2,}", cleaned)
    if len(words) < 2 or not re.search(r"\d+\s*[x×\*\/\+\-\:÷=]\s*\d+", cleaned):
        return False
    letter_cnt = len(re.findall(r"[A-Za-z\u00C0-\u00FF]", non_space))
    return (letter_cnt / float(len(non_space))) >= 0.60


def is_answer_reveal_visual(card_img: Image.Image | bytes | None = None) -> bool:
    """Fast pixel-only check (<15ms, 0 Tesseract calls) for green/red Block-2 answer reveal highlights."""
    if card_img is None:
        return False
    try:
        if isinstance(card_img, Image.Image):
            rgb = card_img if card_img.mode == "RGB" else card_img.convert("RGB")
        else:
            with Image.open(io.BytesIO(card_img)) as _im:
                rgb = _im.convert("RGB")
        rgb, _, _ = crop_to_active_phone_viewport(rgb)
        w, h = rgb.size
        if w < MIN_OCR_CROP_W or h < MIN_OCR_CROP_H:
            return False
        if h > int(w * 1.45):
            det = detect_white_card_bbox(rgb)
            if not det.get("found"):
                return False
            if det.get("bbox"):
                rgb = rgb.crop(det["bbox"])
        small = np.asarray(rgb.resize((96, 96), Image.BILINEAR), dtype=np.int16)
        r = small[:, :, 0]
        g = small[:, :, 1]
        b = small[:, :, 2]
        ys = np.arange(96)[:, None]
        xs = np.arange(96)[None, :]
        opt_band = (xs >= 4) & (xs < 92) & (ys >= 42) & (ys < 92)
        is_strong_green = (g > 85) & ((g - r) >= 20) & ((g - b) >= 10)
        is_strong_red = (r > 165) & ((r - g) >= 35) & ((r - b) >= 30) & (np.abs(g - b) < 35)
        ratio = float(((is_strong_green | is_strong_red) & opt_band).sum()) / float(max(1, int(opt_band.sum())))
        return ratio >= 0.035
    except Exception:
        return False


def is_answer_reveal_card(
    card_img: Image.Image | bytes | None = None,
    full_text: str = "",
) -> bool:
    """Return True strictly on green/red visual reveal (H/M >= 3.5%) or explicit post-key-reveal phrases."""
    if full_text and classify_non_quiz_screen(full_text):
        return False
    if card_img is not None and is_answer_reveal_visual(card_img):
        return True
    if full_text and ANSWER_REVEAL_TEXT_RE.search(full_text):
        return True
    return False


def count_visual_option_rows(block2_or_card: Image.Image) -> tuple[int, int]:
    """Count (badge_slots, text_quartiles) across 4 vertical option quartiles in Block 2 (ignores orange waiting dots)."""
    try:
        rgb = block2_or_card if block2_or_card.mode == "RGB" else block2_or_card.convert("RGB")
        w, h = rgb.size
        if w < 60 or h < 40:
            return 0, 0
        arr = np.asarray(rgb, dtype=np.int16)
        # If full card portrait/square, slice lower Block-2 option band (36%..96%)
        if h >= int(w * 0.72):
            y0, y1 = int(h * 0.36), int(h * 0.96)
            sub = arr[y0:y1, :, :]
        else:
            sub = arr
        sh, sw = sub.shape[:2]
        if sh < 24 or sw < 40:
            return 0, 0
        r = sub[:, :, 0]
        g = sub[:, :, 1]
        b = sub[:, :, 2]
        mx = np.maximum(np.maximum(r, g), b)
        mn = np.minimum(np.minimum(r, g), b)
        chroma = mx - mn
        luma = 0.299 * r + 0.587 * g + 0.114 * b

        is_orange_dot = (r > 180) & (g > 75) & ((r - b) > 55)
        is_badge = (((b - r) >= 6) & (luma < 248)) | ((chroma < 26) & (luma >= 185) & (luma <= 246)) | ((g > r + 20) & (g > 85)) | ((r > g + 35) & (r > 165))
        is_dark_ink = (luma < 178) & (chroma < 48) & (~is_orange_dot)

        bx0, bx1 = max(0, int(sw * 0.03)), min(sw, int(sw * 0.15))
        tx0, tx1 = max(bx1, int(sw * 0.16)), min(sw, int(sw * 0.88))
        badge_slots = 0
        text_quartiles = 0
        for qi in range(4):
            qy0 = int(sh * (qi / 4.0))
            qy1 = max(qy0 + 1, int(sh * ((qi + 1) / 4.0)))
            if float(is_badge[qy0:qy1, bx0:bx1].mean()) >= 0.08:
                badge_slots += 1
            ink_q = is_dark_ink[qy0:qy1, tx0:tx1]
            pill_q = (luma[qy0:qy1, tx0:tx1] < 228) & (chroma[qy0:qy1, tx0:tx1] < 48) & (~is_orange_dot[qy0:qy1, tx0:tx1])
            has_wide_pill = int(pill_q.any(axis=0).sum()) >= max(12, int((tx1 - tx0) * 0.25))
            if has_wide_pill or (float(ink_q.mean()) >= 0.008 and int(ink_q.any(axis=0).sum()) >= 6):
                text_quartiles += 1
        return badge_slots, text_quartiles
    except Exception:
        return 0, 0


def detect_card_phase(
    ocr_meta: StructuredCardOCR | dict[str, Any] | None,
    card_img: Image.Image | bytes | None = None,
) -> Literal["FULL_CARD", "QUESTION_ONLY", "READY_NO_QUESTION", "NOT_QUIZ"]:
    """Classify quiz frame into FULL_CARD, QUESTION_ONLY, READY_NO_QUESTION, or NOT_QUIZ."""
    raw_text = ""
    clean_text = ""
    question = ""
    options: dict[str, str] = {}
    block2_text = ""
    option_boxes: dict[str, Any] | list[Any] | None = None
    is_non_quiz = False

    if isinstance(ocr_meta, StructuredCardOCR):
        raw_text = ocr_meta.raw_text or ocr_meta.clean_text or ""
        clean_text = ocr_meta.clean_text or ""
        question = ocr_meta.question or ""
        options = dict(ocr_meta.options or {})
        option_boxes = ocr_meta.option_boxes or None
        is_non_quiz = bool(ocr_meta.is_non_quiz)
    elif isinstance(ocr_meta, dict):
        raw_text = str(ocr_meta.get("raw_text") or ocr_meta.get("clean_text") or "")
        clean_text = str(ocr_meta.get("clean_text") or "")
        question = str(ocr_meta.get("question") or "")
        raw_opts = ocr_meta.get("options")
        if isinstance(raw_opts, dict):
            options = {
                str(k).upper(): str(v)
                for k, v in raw_opts.items()
                if str(v or "").strip()
            }
        block2_text = str(ocr_meta.get("block2_text") or "")
        option_boxes = ocr_meta.get("option_boxes") or None
        is_non_quiz = bool(ocr_meta.get("is_non_quiz", False))

    source_text = raw_text or clean_text
    if source_text and (not question or not options):
        ext_src = strip_ocr_ui_chrome(source_text) or _clean_ocr_lines(source_text)
        ext_no_ready, _ = _strip_ready_phase_multiline(ext_src)
        q_ext, opts_ext = extract_ocr_question_and_options(ext_no_ready or ext_src)
        if not options and opts_ext:
            options = opts_ext
        if not question:
            question = q_ext or strip_ready_phase_lines(ext_src)

    # Check Block 2 pill/button contours + 4-quartile visual ink distribution (prevents premature Phase-2 on blank ready cards)
    has_four_option_boxes = bool(option_boxes and len(option_boxes) >= 4)
    vis_badge_slots = 0
    vis_text_quartiles = 0
    if card_img is not None:
        try:
            if isinstance(card_img, Image.Image):
                card_rgb = card_img if card_img.mode == "RGB" else card_img.convert("RGB")
            else:
                with Image.open(io.BytesIO(card_img)) as _im:
                    card_rgb = _im.convert("RGB")
            card_rgb, _, _ = crop_to_active_phone_viewport(card_rgb)
            cw, ch = card_rgb.size
            if cw >= 80 and ch >= 120:
                card_for_b2 = card_rgb
                if ch > int(cw * 1.45):
                    det = detect_white_card_bbox(card_rgb)
                    if det.get("found") and det.get("bbox"):
                        card_for_b2 = card_rgb.crop(det["bbox"])
                vis_badge_slots, vis_text_quartiles = count_visual_option_rows(card_for_b2)
                if not has_four_option_boxes:
                    boxes, _ = detect_option_boxes(card_for_b2)
                    has_four_option_boxes = bool(boxes and len(boxes) >= 4)
        except Exception:
            pass

    n_valid_opts = sum(
        1 for k in ("A", "B", "C", "D") if str(options.get(k) or "").strip()
    ) if any(k in options for k in ("A", "B", "C", "D")) else sum(
        1 for v in options.values() if str(v or "").strip()
    )

    clean_q_raw = strip_ready_phase_lines(question)
    clean_q = strip_card_boilerplate(question)
    alpha_cnt = len(re.sub(r"[^A-Za-z0-9]+", "", clean_q))
    q_words = re.findall(r"[a-z]+", clean_q.lower())
    looks_like_question = (
        ("?" in clean_q_raw)
        or (":" in clean_q_raw)
        or ("..." in clean_q_raw)
        or ("…" in clean_q_raw)
        or bool(re.search(r"\d", clean_q))
        or any((w in ID_CUES or w in EN_CUES) for w in q_words)
        or is_option_dependent_question(clean_q)
        or len(q_words) >= 4
        or len(clean_q) >= 22
    )
    has_valid_q = (len(clean_q) >= 12) and (alpha_cnt >= 8)

    _, ready_lines = _strip_ready_phase_multiline(source_text)
    block2_parts = [block2_text] if block2_text.strip() else []
    block2_parts.extend(ready_lines)
    if not clean_q and source_text:
        block2_parts.append(source_text)
    elif source_text:
        q_norm_low = normalize_ocr_whitespace(clean_q).lower()
        for raw_ln in source_text.splitlines():
            ln_clean = re.sub(r"\s+", " ", raw_ln).strip()
            if not ln_clean or _UI_NOISE_LINE_RE.search(ln_clean):
                continue
            if ln_clean.lower() not in q_norm_low and ln_clean not in ready_lines:
                block2_parts.append(ln_clean)
    block2_candidate = "\n".join(block2_parts)

    combined_lower = f"{source_text}\n{block2_text}\n{question}".lower()
    has_strong_lobby = any(h in combined_lower for h in _STRONG_NON_QUIZ_HINTS)
    has_ready_cue = bool(READY_PHASE_CUE_RE.search(block2_candidate) or READY_PHASE_CUE_RE.search(combined_lower))
    has_quiz_chrome = bool(_QUIZ_CARD_CHROME_RE.search(combined_lower))
    if is_non_quiz and (not has_valid_q or ("bersiap-siap" not in combined_lower and not has_ready_cue)):
        has_strong_lobby = True

    if has_strong_lobby:
        return "NOT_QUIZ"

    q_passes_clean = is_clean_phase1_question_text(clean_q) or _is_math_expr_question_text(clean_q_raw)

    # Strictly classify as QUESTION_ONLY when ready-cues appear OR Block 2 visually lacks >=3 option rows/ink (<3 parsed options)
    if (
        card_img is not None
        and n_valid_opts < 3
        and vis_text_quartiles < 3
        and vis_badge_slots < 3
        and has_valid_q
        and q_passes_clean
    ):
        return "QUESTION_ONLY"

    if n_valid_opts >= 4:
        return "FULL_CARD"

    if n_valid_opts >= 3 and (has_valid_q or len(clean_q) >= 4) and not has_ready_cue:
        return "FULL_CARD"

    if n_valid_opts >= 2 and (has_valid_q or len(clean_q) >= 4) and not has_ready_cue and (card_img is None or vis_text_quartiles >= 3):
        return "FULL_CARD"

    if has_four_option_boxes and (card_img is None or vis_text_quartiles >= 3):
        return "FULL_CARD"

    if has_valid_q and q_passes_clean and (has_ready_cue or (n_valid_opts < 2 and looks_like_question)):
        return "QUESTION_ONLY"

    if (not q_passes_clean) and (has_ready_cue or has_quiz_chrome):
        return "READY_NO_QUESTION"

    return "NOT_QUIZ"


def run_local_ocr_guard(img_bytes: bytes) -> tuple[int, bool, bool, int, str]:
    """Run zero-quota OCR guard and return (compact_len, is_spectator, is_non_quiz, ocr_ms, cleaned_text)."""
    t0 = time.time()
    engine = get_ocr_engine()
    if not engine.available:
        return 0, False, False, 0, ""

    # Preserve compatibility when unit tests monkeypatch get_ocr_engine() with a stub engine lacking recognize_batch
    if hasattr(engine, "recognize_batch"):
        res = extract_structured_card_ocr(img_bytes)
        compact_len = len(re.sub(r"\s+", " ", res.clean_text).strip())
        return compact_len, res.is_spectator, res.is_non_quiz, res.ocr_ms, res.clean_text

    try:
        with Image.open(io.BytesIO(img_bytes)) as src_im:
            raw_rgb = src_im.convert("RGB")
        raw_rgb, _, _ = crop_to_active_phone_viewport(raw_rgb)
        pre_im, p5, dark_cnt = _prepare_ocr_grayscale(raw_rgb)
        raw_text = _recognize_with_optional_psm(engine, pre_im, psm=6)
        _, text_spectator, is_non_quiz = classify_ocr_text(raw_text)
        is_spectator = text_spectator or (dark_cnt >= 30 and 65.0 < p5 < 210.0)
        cleaned_text = strip_ocr_ui_chrome(raw_text)
        if not cleaned_text and is_non_quiz:
            cleaned_text = _clean_ocr_lines(raw_text)
        if is_spectator and (not is_non_quiz) and len(extract_ocr_options(cleaned_text)) < 2:
            alt_raw = _recognize_with_optional_psm(engine, pre_im, psm=4)
            if alt_raw:
                alt_clean = strip_ocr_ui_chrome(alt_raw)
                cur_opts = len(extract_ocr_options(cleaned_text))
                alt_opts = len(extract_ocr_options(alt_clean))
                if (alt_opts > cur_opts) or (alt_opts == cur_opts and len(alt_clean) > len(cleaned_text)):
                    raw_text = alt_raw
                    cleaned_text = alt_clean
        compact_len = len(re.sub(r"\s+", " ", cleaned_text).strip())
        ocr_ms = int((time.time() - t0) * 1000)
        return compact_len, is_spectator, is_non_quiz, ocr_ms, cleaned_text
    except Exception:
        return 0, False, False, int((time.time() - t0) * 1000), ""


def extract_high_contrast_text(img_bytes: bytes) -> str:
    """Extract clean structured or contrast-stretched OCR text for Vision->OCR fallback."""
    engine = get_ocr_engine()
    if not engine.available:
        return ""
    if hasattr(engine, "recognize_batch"):
        res = extract_structured_card_ocr(img_bytes)
        if res.clean_text:
            return res.clean_text
    try:
        with Image.open(io.BytesIO(img_bytes)) as src_im:
            raw_rgb = src_im.convert("RGB")
        raw_rgb, _, _ = crop_to_active_phone_viewport(raw_rgb)
        pre_im, _, _ = _prepare_ocr_grayscale(raw_rgb)
        raw_text = engine.recognize_image(pre_im, timeout=2.0)
        cleaned = strip_ocr_ui_chrome(raw_text)
        return cleaned or _clean_ocr_lines(raw_text)
    except Exception:
        return ""


def compute_visual_cache_key(img_bytes: bytes) -> str:
    """Compute perceptual dHash over the question body inside the active phone viewport."""
    try:
        with Image.open(io.BytesIO(img_bytes)) as _im:
            rgb, _, _ = crop_to_active_phone_viewport(_im.convert("RGB"))
        im = rgb.convert("L")
        w, h = im.size
        body = im.crop((int(w * 0.04), int(h * 0.24), int(w * 0.96), int(h * 0.96)))
        small = np.asarray(body.resize((17, 16), Image.BILINEAR), dtype=np.int16)
        diff = (small[:, 1:] > small[:, :-1]).flatten()
        bits = "".join("1" if b else "0" for b in diff)
        return hashlib.sha1(bits.encode("ascii")).hexdigest()[:16]
    except Exception:
        return hashlib.sha1(img_bytes).hexdigest()[:16]


def detect_lang_profile(text: str) -> str:
    """Detect whether question text is 'en', 'id', or 'mix'."""
    words = re.findall(r"[a-z]+(?:'[a-z]+)?", (text or "").lower())
    clean_words = [w.replace("'", "") for w in words]
    en_score = sum(1 for w in clean_words if w in EN_CUES)
    id_score = sum(1 for w in clean_words if w in ID_CUES)
    if re.search(r"\b[a-z]+'(?:t|s|re|ve|ll|m|d)\b", (text or "").lower()):
        en_score += 2

    if en_score >= 2 and id_score >= 2:
        return "mix"
    if en_score >= 2 and en_score > id_score:
        return "en"
    return "id"


def detect_tts_lang(answer_body: str, question_lang: str) -> str:
    """Detect TTS voice language ('en' or 'id') from the winning answer text."""
    low = (answer_body or "").lower().strip()
    if not low or re.fullmatch(r"[\d\s.,%+\-/:°]+", low):
        return "en" if question_lang == "en" else "id"

    words = re.findall(r"[a-z]+(?:'[a-z]+)?", low)
    if not words:
        return "id"

    clean_words = [w.replace("'", "") for w in words]
    en_s = sum(1 for w in clean_words if w in EN_CUES)
    id_s = sum(1 for w in clean_words if w in ID_CUES)

    if re.search(r"'[tsmd]|'(?:re|ve|ll)\b", low):
        en_s += 2
    if re.search(r"\b(?:the|of|to|and|in|on|for|my|me|it|is|be|we|no|up|out)\b", low):
        en_s += 1
    if re.search(r"(?:tion|sion|ment|ness|ould|ight|tch|wh|th|ph|sh|ck|ee|oo)\b|(?:ing|ed)\b", low):
        en_s += 1
    if re.search(r"(?:nya|kan|lah|kah)\b|\b(?:dan|di|ke|yg|atau|dari|untuk|yang|pada)\b|ng|ny", low):
        id_s += 1

    if en_s > id_s:
        return "en"
    if id_s > en_s:
        return "id"
    return "en" if question_lang == "en" else "id"


def ensure_vit_resolution(
    pil_img: Image.Image,
    min_long_edge: int = 720,
    max_long_edge: int = 1280,
    min_width: int = 0,
) -> Image.Image:
    """Align image dimensions for crisp Vision recognition using Lanczos resampling."""
    w, h = pil_img.size
    long_edge = max(w, h)
    if long_edge <= 0 or w <= 0 or h <= 0:
        return pil_img

    scale = 1.0
    if long_edge < min_long_edge:
        scale = max(scale, min_long_edge / float(long_edge))
    if min_width > 0 and w < min_width:
        scale = max(scale, min_width / float(w))
    if (long_edge * scale) > max_long_edge:
        scale = max_long_edge / float(long_edge)

    if abs(scale - 1.0) > 0.01:
        new_size = (max(1, int(round(w * scale))), max(1, int(round(h * scale))))
        return pil_img.resize(new_size, Image.LANCZOS)
    return pil_img


def encode_vision_card(
    pil_img: Image.Image,
    min_long_edge: int = 720,
    max_long_edge: int = 1280,
    min_width: int = 680,
    enhance_low_contrast: bool = True,
) -> tuple[bytes, dict[str, Any]]:
    """Optionally contrast-stretch Spectator cards, Lanczos-align, and encode 4:4:4 quality-95 JPEG."""
    rgb = pil_img if pil_img.mode == "RGB" else pil_img.convert("RGB")
    enhanced = False
    p5 = 255.0
    if enhance_low_contrast:
        rgb, enhanced, p5 = enhance_card_for_vision(rgb)
    aligned = ensure_vit_resolution(
        rgb,
        min_long_edge=min_long_edge,
        max_long_edge=max_long_edge,
        min_width=min_width,
    )
    buf = io.BytesIO()
    aligned.save(buf, format="JPEG", quality=95, subsampling=0)
    return buf.getvalue(), {
        "enhanced": enhanced,
        "p5_luma": round(p5, 1),
        "size": aligned.size,
    }


def normalize_vision_jpeg(
    img_bytes: bytes,
    min_long_edge: int = 720,
    max_long_edge: int = 1280,
    min_width: int = 680,
    enhance_low_contrast: bool = True,
) -> bytes:
    """Return high-sharpness JPEG bytes aligned to Vision targets without redundant re-encoding."""
    try:
        with Image.open(io.BytesIO(img_bytes)) as im:
            w, h = im.size
            long_edge = max(w, h)
            rgb = im.convert("RGB")
            need_resize = (long_edge < min_long_edge) or (long_edge > max_long_edge) or (min_width > 0 and w < min_width)
            enhanced_im = rgb
            enhanced = False
            if enhance_low_contrast:
                enhanced_im, enhanced, _ = enhance_card_for_vision(rgb)
            if (not need_resize) and (not enhanced):
                return img_bytes
            aligned = ensure_vit_resolution(
                enhanced_im,
                min_long_edge=min_long_edge,
                max_long_edge=max_long_edge,
                min_width=min_width,
            )
            buf = io.BytesIO()
            aligned.save(buf, format="JPEG", quality=95, subsampling=0)
            return buf.getvalue()
    except Exception:
        return img_bytes
