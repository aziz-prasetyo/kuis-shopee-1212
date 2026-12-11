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

from .screen_layout import (
    _measure_patch_dark_p5,
    _project_option_slots_from_highlight,
    _select_four_consistent_boxes,
    classify_visual_screen_state,
    count_visual_option_rows,
    crop_to_active_phone_viewport,
    detect_active_phone_viewport,
    detect_option_boxes,
    detect_post_quiz_summary_visual,
    detect_question_box,
    detect_white_card_bbox,
    is_answer_reveal_visual,
)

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
    s = normalize_ocr_whitespace(cleaned).strip(" \t\r\n.,;:|()[]")
    if _SELECTED_BADGE_RE.search(text):
        s = s.rstrip("-").strip()
    return _clean_leading_option_artifacts(s)


def _clean_leading_option_artifacts(text: str) -> str:
    """Strip stray leading border/underline OCR noise while keeping '-' / '+' before digits and non-empty text."""
    s = (text or "").strip()
    if not s:
        return s
    m_signed_num = re.match(r"^(?:[_\s\u2013\u2014|~•·]+)([+-]\d.*)$", s)
    if m_signed_num:
        return m_signed_num.group(1).strip()
    if re.match(r"^[+-]\s*\d", s):
        return s
    stripped = re.sub(r"^[\s_\-\u2013\u2014|~•·]+", "", s).strip()
    return stripped if stripped else s


def _strip_repeated_option_badge(letter: str, text: str) -> str:
    """Strip repeated leading option badge / OCR badge glyphs without dropping real Indonesian option words."""
    ltr = str(letter or "").strip().upper()[:1]
    s = _clean_leading_option_artifacts(text)
    if ltr not in ("A", "B", "C", "D") or not s:
        return s
    # Clean stray circular badge OCR noise like "©) aaa Text" or "® Text"
    s_glyph = re.sub(r"^\s*[©®@\(\[]+[)\]]*\s*(?:[a-dA-D]{2,3}\s+)?", "", s).strip()
    if s_glyph and re.search(r"[A-Za-z0-9]", s_glyph):
        s = _clean_leading_option_artifacts(s_glyph)
    if re.match(r"^[A-Za-z]\.[A-Za-z]\.\s+", s):
        return s  # dot-initial prefix (initials) is real option text, not a badge
    m = re.match(rf"^\s*(?:{ltr}{{1,3}}|{ltr}[\.\)\:\-])\s+", s, flags=re.I)
    if m:
        rem = _clean_leading_option_artifacts(s[m.end():].strip())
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


_SOAL_NUM_RE = re.compile(r"\bsoal\s*(\d{1,2})\s*/\s*\d{1,2}\b", re.I)


def extract_question_number(text: str) -> int | None:
    """Extract current question index N from UI chrome like 'Soal 9/10'."""
    m = _SOAL_NUM_RE.search(text or "")
    if not m:
        return None
    try:
        num = int(m.group(1))
        return num if 1 <= num <= 50 else None
    except (TypeError, ValueError):
        return None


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

    # Skip blank white regions (<0.25% ink AND <140 foreground pixels so 1-char digits in wide option strips survive)
    fg_mask = gray < 180
    if float(fg_mask.mean()) < 0.0025 and int(fg_mask.sum()) < 140:
        return None

    gray, fg_mask = _clean_foreground_specks(gray, fg_mask)
    if float(fg_mask.mean()) < 0.0025 and int(fg_mask.sum()) < 140:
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
    r"(?:\b(?:kata\s+(?:baku|tidak\s+baku)|pernyataan|kalimat|pilihan|opsi|pasangan|urutan)\s+"
    r"yang\s+(?:seluruh\s+)?(?:penulisannya|menggunakan|memakai|mengandung|benar|tepat|salah|sesuai|tidak\s+sesuai|efektif|baku)\b"
    r"|\bmanakah\s+(?:kalimat|pernyataan|pilihan|opsi|kata)\b)",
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
    """In-memory libtesseract wrapper guarding the 0-quota path (<75ms, 0 subprocess)."""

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
_PROGRESS_BAR_NOISE_RE = re.compile(r"(?:^[\W_1lI\s]{3,}$|[-\u2014\u2013_=~]{4,})")
_OPTION_LINE_RE = re.compile(r"^(?:[A-Da-d][\.\)\:\-]|(?:[A-D]{2}|[B-D]|Cc|c|A))\s+\S+")


def _clean_ocr_lines(raw_text: str) -> str:
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in (raw_text or "").splitlines()]
    return "\n".join(ln for ln in lines if ln)


def clean_ocr_edge_artifacts(text: str) -> str:
    """Strip stray leading/trailing OCR border specks and garbage punctuation without altering valid text."""
    s = str(text or "").strip()
    if not s:
        return ""
    # Strip stray leading/trailing punctuation bursts (preserve valid quotes, brackets, signed numbers +-digit, ?, !, ..., …, %, etc.)
    s = re.sub(r"^(?:[,.;:~\u2014\u2013_|\\/`^\u00bb\u2022\u00b7]+|[-+=*](?=[\s,.;:~\-\u2014\u2013_|\\/=+*`^]))\s*", "", s).strip()
    s = re.sub(r"(?<!\.\.)[,;:~\-\u2014\u2013_|\\/=+*`^]+$", "", s).strip()
    # Strip leading/trailing low-signal speck token (e.g. 'e@e', 'eee')
    s = re.sub(r"^(?:[A-Za-z]?@[A-Za-z0-9@]*|([a-z])\1{2,})\s+", "", s).strip()
    s = re.sub(r"\s+(?:[A-Za-z]?@[A-Za-z0-9@]*|([a-z])\1{2,})$", "", s).strip()
    # Strip isolated 1-4 char alphanumeric+dot confetti fragments at the very edges,
    # preserving valid Indonesian words/numbers that make sense in context.
    _valid_edge_words = {
        "dan", "yang", "di", "ke", "dari", "untuk", "pada", "adalah", "ini", "itu",
        "atau", "dengan", "tidak", "bukan", "soal", "apa", "siapa", "kapan", "berapa",
    }
    def _is_garbage_frag(frag: str) -> bool:
        f = frag.strip().lower().strip(".")
        if not f or f in _valid_edge_words:
            return False
        if frag.isdigit():
            return False  # plain numbers can start/end valid questions
        has_digit = any(c.isdigit() for c in f)
        has_letter = any(c.isalpha() for c in f)
        has_dot = "." in frag
        repeated = len(set(f)) == 1 and len(f) >= 2
        single = len(f) == 1
        no_vowel = has_letter and not any(c in "aeiou" for c in f) and len(f) >= 2
        mixed = has_digit and has_letter
        return bool(mixed or has_dot or repeated or single or no_vowel)
    if len(s) >= 12:
        m_lead = re.match(r"^([A-Za-z0-9.]{1,4})\s+(?=\S)", s)
        if m_lead and _is_garbage_frag(m_lead.group(1)):
            s = s[m_lead.end():].strip()
        m_trail = re.search(r"\s+([A-Za-z0-9.]{1,4})$", s)
        if m_trail and _is_garbage_frag(m_trail.group(1)) and len(s[: m_trail.start()].strip()) >= 12:
            s = s[: m_trail.start()].strip()
        # Leading digit-burst / symbol-mixed confetti before a capitalized sentence start
        # (preserves acronyms and numbers that belong to an equation or list).
        m_lead2 = re.match(r"^([A-Za-z0-9][A-Za-z0-9.\-]{0,3})\s+(?=[A-Z\u00c0-\u00de])", s)
        if m_lead2:
            tok2 = m_lead2.group(1)
            plain2 = tok2.strip(".")
            if plain2.isdigit() and len(plain2) >= 2:
                s = s[m_lead2.end() :].strip()
            elif any(c.isdigit() for c in plain2) and not re.fullmatch(r"[A-Z]{2,4}", tok2):
                s = s[m_lead2.end() :].strip()
        # Trailing junk token after terminal punctuation (... ? !).
        m_trail2 = re.search(r"([?!.])\s+([A-Za-z0-9.\-]{1,5})$", s)
        if m_trail2:
            tail2 = m_trail2.group(2)
            if any(c.isdigit() for c in tail2) or (len(tail2) <= 2 and not tail2.isalpha()):
                s = s[: m_trail2.start(1) + 1].strip()
    return s


def normalize_ocr_whitespace(text: str) -> str:
    """Collapse multi-line OCR whitespace and join hyphenated line wraps without altering spaced dashes."""
    collapsed = re.sub(r"\s+", " ", text or "").strip()
    joined = re.sub(r"(\w)-\s+(\w)", r"\1-\2", collapsed)
    return clean_ocr_edge_artifacts(joined)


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
    norm_unquoted = re.sub(r"['\"“”‘’][^'\"“”‘’]{1,80}['\"“”‘’]", " ", norm)
    if OPTION_DEPENDENT_QUESTION_RE.search(norm_unquoted):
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
    return bool(
        _PRESEARCH_KW_RE.search(txt)
        or _CURRENT_PROMO_TRIVIA_RE.search(txt)
        or _NICHE_LOCAL_TRIVIA_RE.search(txt)
        or _LYRIC_TRANSLATION_RE.search(txt)
        or _POP_CULTURE_MEDIA_RE.search(txt)
    )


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

_EMOJI_CHAR_RE = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
_EMOJI_VISUAL_RE = re.compile(
    r"\btebak\s+(?:judul\s+)?(?:film|lagu|kata|hewan|kota|negara|makanan|minuman|tokoh|merek|benda)\s*[:\-]?\s*$",
    re.I,
)
_EMOJI_VISUAL_INLINE_RE = re.compile(
    r"\btebak\s+(?:judul\s+)?(?:film|lagu|kata|hewan|kota|negara|makanan|minuman|tokoh|merek|benda)\s*[:\-]\s*(.+)$",
    re.I,
)
_LYRIC_TRANSLATION_RE = re.compile(
    r"(?:\b(?:terjemahan\s+(?:bebas|lirik|lagu)|(?:lirik|lagu)\s+terjemahan|arti\s+lirik|diterjemahkan(?:\s+(?:secara\s+)?bebas)?)\b"
    r"|\b(?:tebak|siapa|apa)\s+(?:penyanyi|judul\s+lagu|judul|band|grup)\b[^?\n]{0,45}\b(?:terjemahan|dari\s+lirik)\b)",
    re.I,
)
_LYRIC_POP_CUE_RE = re.compile(
    r"\b(?:lirik|lagu|penyanyi|band|album|dipopulerkan|dinyanyikan|vokalis)\b",
    re.I,
)
_POP_CULTURE_MEDIA_RE = re.compile(
    r"\b(?:serial|anime|soundtrack|ost|pemeran(?:\s+utama)?|aktor|aktris|box\s+office|oscar|grammy|billboard)\b",
    re.I,
)
_CIPHER_DECODE_CUE_RE = re.compile(
    r"\b(?:terjemahkan|sandi|dekode|kode\s+rahasia|enkripsi|ubah\s+kata|sisipan|caesar|atbash|morse|a1z26|akrostik|rot[\s\-]*\d+|geser\s+\d+)\b",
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
    r"(?:^(?:bagian(?:\s+pada|\s+dari)?\s+\w+|pekerjaan|profesi|cabang\s+olahraga|olahraga|hewan|binatang|buah|sayur|"
    r"benda|barang|makanan|minuman|kota|negara|kendaraan|alat|huruf|sesuatu|hal|tumbuhan)\b.{0,35}\byang\s+"
    r"(?:selalu|sering|suka|tidak\s+pernah|gak\s+pernah|nggak\s+pernah|paling\s+"
    r"(?:berat|ringan|jauh|dekat|siap|lama|cepat|tinggi|rendah|rendah\s+hati|ramah|"
    r"besar|kecil|manis|pahit|kuat|sabar|malas|rajin|lucu|aneh))\b"
    r"|\b(?:pekerjaan|profesi|cabang\s+olahraga|olahraga|hewan|binatang|buah|sayur|"
    r"benda|barang|makanan|minuman|kota|negara|kendaraan|alat|tumbuhan)\s+yang\s+"
    r"(?:selalu|sering|suka|tidak\s+pernah|paling\s+[a-z\s]{3,20})\b"
    r"|\b(?:kalau\s+ada|jika\s+ada|bagaimana\s+kalau)\b.{3,45}\b(?:siapa|apa|mana)\b"
    r"|^(?:mana|siapa|apa)\s+yang\s+(?:lebih\s+)?(?:duluan|pertama|lebih\s+dulu)\b"
    r"|^(?:apa\s+yang\s+(?:dikatakan|diucapkan|dibilang|dilakukan))\b)",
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
    r"|\bpertama\s+kali\s+(?:mengudara|dirilis|diluncurkan|diresmikan|dibuka|diperkenalkan)\b"
    r"|\b(?:yang\s+(?:bisa|dapat)\s+(?:dibeli|ditemukan|ditukar(?:kan)?|diklaim)\s+di|dapat\s+dibeli\s+di)\b"
    r"|\b(?:item|booster|koin|voucher|level|hadiah|fitur|misi|tab|menu|permainan|minigame|gim)\b[^?\n]{0,45}\b(?:aplikasi|platform|game|gim|minigame|fitur|event|promo|misi|halaman|hadiah)\b"
    r"|\b(?:di\s+dalam\s+(?:game|gim|minigame|aplikasi|platform)|(?:game|gim|minigame|aplikasi)\s+(?:ini|tersebut))\b)",
    re.I,
)
_CURRENT_PROMO_TRIVIA_RE = re.compile(
    r"(?:\b(?i:keuntungan|manfaat|benefit|fitur|promo|program|voucher|cashback|syarat|hadiah|eksklusif|ekskul|vip|member|membership|kampanye|event)\b"
    r"[^?\n]{0,60}\b(?:[A-Z][A-Za-z0-9]{2,}(?:\s+[A-Z0-9][A-Za-z0-9]{1,})*|(?i:vip)|(?i:aplikasi|program|promo|layanan)\s+[A-Z][A-Za-z0-9]{2,})\b"
    r"|\b(?i:aplikasi|program|promo|layanan|membership|member|kampanye)\s+(?!(?i:ini|itu|tersebut|tsb|yang|apa|mana)\b)[A-Z][A-Za-z0-9]{2,}\b)"
)
_SCIENTIFIC_OR_HISTORICAL_RE = re.compile(
    r"\b(?:ilmiah|fisika|kimia|biologi|gravitasi|atmosfer|fotosintesis|evolusi|"
    r"planet|tata\s+surya|matahari|bumi|orbit|sejarah|perang|kemerdekaan|"
    r"abad|tahun\s+\d{4}|presiden|kerajaan|ekonomi|inflasi|konstitusi|undang[\s-]+undang)\b",
    re.I,
)


def detect_emoji_visual_puzzle(question_text: str) -> str | None:
    """Detect visual/emoji rebus prompts where Tesseract drops symbol clusters."""
    flat = re.sub(r"\s+", " ", strip_spectator_banner_text(question_text or "")).strip()
    if not flat:
        return None
    flat_clean = re.sub(r"^(?:q\s*[:\-]?\s*|\d{1,2}\s+)", "", flat, flags=re.I).strip()
    if _EMOJI_CHAR_RE.search(flat_clean):
        return "emoji_visual_puzzle:emoji"
    q_only = "\n".join(ln for ln in flat_clean.splitlines() if not _OPTION_LINE_RE.match(ln.strip())).strip()
    if _EMOJI_VISUAL_RE.search(q_only):
        return "emoji_visual_puzzle:tebak visual"
    m_in = _EMOJI_VISUAL_INLINE_RE.search(q_only)
    if m_in:
        tail = re.sub(r"[^A-Za-z0-9]", "", m_in.group(1) or "")
        if len(tail) <= 4:
            return "emoji_visual_puzzle:tebak visual"
    return None


def detect_riddle_joke(question_text: str) -> str | None:
    """Return 'riddle_joke:<cue>' on general Indonesian joke/tebak-tebakan question templates."""
    flat = re.sub(r"\s+", " ", strip_spectator_banner_text(question_text or "")).strip()
    if not flat:
        return None
    flat_clean = re.sub(r"^(?:q\s*[:\-]?\s*|\d{1,2}\s+)", "", flat, flags=re.I).strip()
    if _NICHE_LOCAL_TRIVIA_RE.search(flat_clean):
        return None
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


_LYRIC_FILL_BLANK_RE = re.compile(
    r"(?:\b(?:sambung|lengkapi|lanjutan|teruskan|penggalan|potongan)\s+lirik\b"
    r"|\blirik\s+lagu\b[^?\n]{0,45}(?:_{2,}|\.{3,}|…|\.\s*\.\s*\.|lengkapi|sambung|lanjutan)"
    r"|(?:['\"“‘][^'\"”’]{6,}(?:_{2,}|\.{3,}|…)[^'\"”’]*['\"”’]))",
    re.I,
)
_RIDDLE_SUPERLATIVE_OPTION_RE = re.compile(
    r"\b(?:paling|ter\w{3,})\s+(?:berat|ringan|jauh|dekat|siap|lama|cepat|tinggi|rendah|"
    r"rendah\s+hati|ramah|besar|kecil|manis|pahit|kuat|sabar|malas|rajin|lucu|aneh|"
    r"setia|nakal|jujur|baper|galau|takut|berani|pintar|bahagia|sedih|mahal|murah|tajam)\b",
    re.I,
)


def is_lyric_fill_in_blank(question_text: str) -> bool:
    """Return True for lyric fill-in-the-blank prompts suitable for Phase-1 web search + presolve."""
    flat = re.sub(r"\s+", " ", strip_spectator_banner_text(question_text or "")).strip()
    if not flat:
        return False
    return bool(_LYRIC_FILL_BLANK_RE.search(flat))


def is_standalone_presolvable_riddle(question_text: str, risk_reason: str = "") -> bool:
    """Return True for standalone logic/paradox riddle_joke (not option-dependent or superlative-over-options)."""
    low = str(risk_reason or "").strip().lower()
    if low.startswith(("riddle_pun:", "riddle_state:")):
        return False
    if not low.startswith("riddle_joke:"):
        return False
    flat = re.sub(r"\s+", " ", strip_spectator_banner_text(question_text or "")).strip()
    if not flat or is_option_dependent_question(flat):
        return False
    if _RIDDLE_SUPERLATIVE_OPTION_RE.search(flat):
        return False
    if _RIDDLE_JOKE_CATEGORY_RE.search(flat) and re.search(r"\byang\s+(?:paling|sering|selalu|suka)\b", flat, re.I):
        return False
    return True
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
_FRAC_OR_UNIT_CUE_RE = re.compile(
    r"(?:\d+\s*/\s*\d+|\b(?:setengah|sepertiga|seperempat|seperlima|dari\s+sisa(?:nya)?|sisanya)\b)",
    re.I,
)
_NUM_TOKEN_RE = re.compile(r"\b\d+(?:[.,]\d+)?\b")


def _detect_math_word_risk(question_text: str) -> str | None:
    """Return 'math_word:<cue>' when a question has >=2 distinct numeric tokens and a quantitative cue."""
    flat = re.sub(r"\s+", " ", question_text or "").strip()
    if not flat or _TRIVIAL_BARE_ARITH_RE.match(flat):
        return None
    flat = re.sub(r"^\s*(?:q\s*:\s*)?\d{1,2}\s+(?=[A-Z\u00C0-\u00DF])", "", flat)
    m_expr = re.search(r"\d+(?:[.,]\d+)?\s*[+\-\u2212*\u00d7\u00f7/]\s*\d+(?:[.,]\d+)?", flat)
    if m_expr:
        _residual = flat[: m_expr.start()] + " " + flat[m_expr.end() :]
        _resid_words = re.findall(r"[A-Za-z]{2,}", _residual.lower())
        if len(_resid_words) >= 3 or re.search(
            r"\b(?:digit|kode|hasil dari|dikali|dikalikan|dibagi|dikurangi|ditambah)\b", flat, re.I
        ):
            return "math_word:expr"
    m_frac = _FRAC_OR_UNIT_CUE_RE.search(flat)
    m_cue = _MATH_WORD_CUE_RE.search(flat) or m_frac
    if not m_cue:
        return None
    cleaned = _CLOCK_TIME_RE.sub(" ", flat)
    cleaned = _STANDALONE_YEAR_RE.sub(" ", cleaned)
    cleaned = re.sub(r"\brp\.?\s*", " ", cleaned, flags=re.I)
    nums = _NUM_TOKEN_RE.findall(cleaned)
    has_word_frac = bool(re.search(r"\b(?:setengah|sepertiga|seperempat|seperlima)\b", flat, re.I))
    if len(set(nums)) < 2 and not (has_word_frac and len(nums) >= 1):
        return None
    raw_cue = re.sub(r"\s+", " ", m_cue.group(0).lower()).strip()[:24]
    cue = "persen" if raw_cue == "%" else raw_cue
    return f"math_word:{cue}"


_VISUAL_MEDIA_TEXT_RE = re.compile(
    r"\b(?:emoji|emotikon|gambar\s+(?:berikut|ini|di\s+atas|di\s+bawah)|logo\s+(?:berikut|ini)|bendera\s+(?:berikut|ini)|ikon\s+(?:berikut|ini)|tebak\s+gambar)\b",
    re.I,
)


def _label_ink_components(mask: np.ndarray) -> list[tuple[int, int, int, int, int]]:
    """Label 8-connected ink components in a small binary patch; return (x0,y0,x1,y1,area) each."""
    if mask.size == 0 or not mask.any():
        return []
    mh, mw = mask.shape
    visited = np.zeros((mh, mw), dtype=bool)
    comps: list[tuple[int, int, int, int, int]] = []
    ys_all, xs_all = np.where(mask)
    for sy0, sx0 in zip(ys_all.tolist(), xs_all.tolist()):
        if visited[sy0, sx0]:
            continue
        stack = [(sy0, sx0)]
        visited[sy0, sx0] = True
        c_min_y = c_max_y = sy0
        c_min_x = c_max_x = sx0
        area = 0
        while stack:
            cy, cx = stack.pop()
            area += 1
            c_min_y = min(c_min_y, cy); c_max_y = max(c_max_y, cy)
            c_min_x = min(c_min_x, cx); c_max_x = max(c_max_x, cx)
            for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                ny, nx = cy + dy, cx + dx
                if 0 <= ny < mh and 0 <= nx < mw and (not visited[ny, nx]) and mask[ny, nx]:
                    visited[ny, nx] = True
                    stack.append((ny, nx))
        comps.append((c_min_x, c_min_y, c_max_x, c_max_y, area))
    return comps


def _find_dark_inline_blob(rgb_arr: np.ndarray) -> bool:
    """Signal B: compact filled dark shape inline with text (solid circle/square/symbol emoji).

    Requires a filled blob whose height matches the surrounding text line height; plain glyphs
    (letters/digits) are narrower and far less filled, so they do not trigger.
    """
    try:
        if rgb_arr.ndim != 3 or rgb_arr.size == 0:
            return False
        gray = 0.299 * rgb_arr[:, :, 0] + 0.587 * rgb_arr[:, :, 1] + 0.114 * rgb_arr[:, :, 2]
        chroma = rgb_arr.max(axis=2) - rgb_arr.min(axis=2)
        bg = float(np.percentile(gray, 85))
        ink = (gray < min(180.0, bg - 35.0)) & (chroma <= 70.0)
        if int(ink.sum()) < 40:
            return False
        row_ink = ink.any(axis=1)
        # Line bands from ink projection; median band height = line height estimate.
        bands: list[tuple[int, int]] = []
        start: int | None = None
        for yi, flg in enumerate(row_ink):
            if flg and start is None:
                start = yi
            elif not flg and start is not None:
                bands.append((start, yi))
                start = None
        if start is not None:
            bands.append((start, len(row_ink)))
        heights = [b1 - b0 for b0, b1 in bands if b1 - b0 >= 4]
        if not heights:
            return False
        line_h = float(np.median(heights))
        if line_h < 8:
            return False
        for by0, by1 in bands:
            band_mask = ink[by0:by1, :]
            for (cx0, cy0, cx1, cy1, area) in _label_ink_components(band_mask):
                cw = cx1 - cx0 + 1
                chh = cy1 - cy0 + 1
                if chh < 18 or chh < 0.9 * line_h or chh > 1.7 * line_h:
                    continue
                if cw < 0.8 * line_h or cw > 1.8 * line_h:
                    continue
                if not (0.75 <= cw / float(max(1, chh)) <= 1.35):
                    continue
                fill = area / float(max(1, cw * chh))
                if fill >= 0.72:
                    return True
        return False
    except Exception:
        return False



def _find_interior_emoji_component(
    raw_card_rgb: Image.Image | None,
    question_box: tuple[int, int, int, int] | None,
) -> bool:
    """Detect dense chromatic emoji/icon connected components strictly inside safe QUESTION BLOCK interior."""
    if question_box is None or raw_card_rgb is None:
        return False
    x1, y1, x2, y2 = question_box
    w, h = raw_card_rgb.size
    bx1, by1 = max(0, int(x1)), max(0, int(y1))
    bx2, by2 = min(w, int(x2)), min(h, int(y2))
    bw_box = bx2 - bx1
    bh_box = by2 - by1
    if bw_box < 24 or bh_box < 14:
        return False

    # Safe inward margin (>= 10px at normal card width) AND x restricted to 10%..85% of QUESTION BLOCK width (rejects confetti & timer chrome)
    pad_y = min(max(10, int(round(bh_box * 0.08))), max(2, bh_box // 5))
    pad_left = max(min(10, bw_box // 8), int(round(bw_box * 0.10)))
    pad_right = max(min(10, bw_box // 8), int(round(bw_box * 0.15)))
    cx1 = min(bx2 - 8, bx1 + pad_left)
    cx2 = max(cx1 + 8, bx2 - pad_right)
    cy1 = min(by2 - 6, by1 + pad_y)
    cy2 = max(cy1 + 6, by2 - pad_y)
    if cx2 <= cx1 + 10 or cy2 <= cy1 + 8:
        return False

    rgb = raw_card_rgb if raw_card_rgb.mode == "RGB" else raw_card_rgb.convert("RGB")
    arr = np.asarray(rgb.crop((cx1, cy1, cx2, cy2)), dtype=np.float32)
    if arr.size == 0:
        return False
    mx = arr.max(axis=2)
    mn = arr.min(axis=2)
    sat = np.where(mx > 0.0, ((mx - mn) / np.maximum(1.0, mx)) * 255.0, 0.0)
    chroma = mx - mn
    mask = (sat >= 36.0) & (chroma >= 26.0) & (mx >= 50.0)
    scale = max(0.45, min(2.4, w / 520.0))
    min_total_px = max(18, int(round(18 * scale * scale)))
    if int(mask.sum()) < min_total_px:
        return _find_dark_inline_blob(arr)

    min_dim = max(6, int(round(12.0 * scale)))
    max_dim = max(min_dim + 12, int(round(95.0 * scale)))
    mh, mw = mask.shape
    max_w = max(max_dim, int(round(mw * 0.55)))
    max_h = max(max_dim, mh)
    visited = np.zeros((mh, mw), dtype=bool)
    ys_all, xs_all = np.where(mask)
    for sy, sx in zip(ys_all.tolist(), xs_all.tolist()):
        if visited[sy, sx]:
            continue
        stack = [(sy, sx)]
        visited[sy, sx] = True
        c_min_y = c_max_y = sy
        c_min_x = c_max_x = sx
        area = 0
        while stack:
            cy, cx = stack.pop()
            area += 1
            if cy < c_min_y:
                c_min_y = cy
            if cy > c_max_y:
                c_max_y = cy
            if cx < c_min_x:
                c_min_x = cx
            if cx > c_max_x:
                c_max_x = cx
            for dy in (-1, 0, 1):
                ny = cy + dy
                if ny < 0 or ny >= mh:
                    continue
                for dx in (-1, 0, 1):
                    nx = cx + dx
                    if 0 <= nx < mw and (not visited[ny, nx]) and mask[ny, nx]:
                        visited[ny, nx] = True
                        stack.append((ny, nx))
        comp_w = c_max_x - c_min_x + 1
        comp_h = c_max_y - c_min_y + 1
        if (
            min_dim <= comp_w <= max_w
            and min_dim <= comp_h <= max_h
            and (area / float(max(1, comp_w * comp_h))) >= 0.22
        ):
            return True
    return _find_dark_inline_blob(arr)


def question_has_emoji_clusters(
    raw_card_rgb: Image.Image | None,
    question_box: tuple[int, int, int, int] | None,
) -> bool:
    """Detect genuine interior high-saturation emoji/icon components inside QUESTION BLOCK."""
    return _find_interior_emoji_component(raw_card_rgb, question_box)


def question_has_embedded_graphic(
    raw_card_rgb: Image.Image | None,
    question_box: tuple[int, int, int, int] | None,
    question_text: str = "",
) -> bool:
    """Return True only for visual-media question cues OR dense interior emoji/icon components."""
    if question_text and _VISUAL_MEDIA_TEXT_RE.search(question_text):
        return True
    return _find_interior_emoji_component(raw_card_rgb, question_box)


def detect_embedded_graphic(
    raw_card_rgb: Image.Image | None,
    question_box: tuple[int, int, int, int] | None = None,
    question_text: str = "",
) -> bool:
    """Public wrapper checking explicit visual media cues or interior emoji/icon clusters in QUESTION BLOCK."""
    if question_text and _VISUAL_MEDIA_TEXT_RE.search(question_text):
        return True
    if raw_card_rgb is None:
        return False
    box = question_box
    if box is None:
        w, h = raw_card_rgb.size
        box = (int(w * 0.06), int(h * 0.14), int(w * 0.94), int(h * 0.36))
    return _find_interior_emoji_component(raw_card_rgb, box)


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
    embedded_graphic: bool = False
    ambiguous_math_symbol: bool = False
    needs_math_vision: bool = False
    q_reused: bool = False
    q_mad: float | None = None
    session_mode: str = "ACTIVE"
    is_practice: bool = False


_QUESTION_BLOCK_CACHE_TTL_SEC = 12.0
_QUESTION_BLOCK_CACHE_MAX = 6
_QUESTION_BLOCK_OCR_CACHE: list[dict[str, Any]] = []
_QUESTION_BLOCK_CACHE_LOCK = threading.Lock()


def clear_question_block_ocr_cache() -> None:
    """Clear Phase-1 QUESTION BLOCK grayscale reuse cache (used in tests and resets)."""
    with _QUESTION_BLOCK_CACHE_LOCK:
        _QUESTION_BLOCK_OCR_CACHE.clear()


def _cache_question_block_ocr(
    card_rgb: Image.Image,
    card_mode: str,
    raw_q_txt: str,
    clean_q_txt: str,
) -> None:
    """Store upper-card grayscale snapshot + clean Phase-1 question text for <=12s MAD reuse."""
    q_clean = (clean_q_txt or "").strip()
    q_raw = (raw_q_txt or q_clean).strip()
    if len(q_clean) < 12:
        return
    cw, ch = card_rgb.size
    if cw < 40 or ch < 40:
        return
    uh = min(ch, max(16, int(round(ch * 0.50))))
    upper_gray = card_rgb.crop((0, 0, cw, uh)).convert("L")
    now_t = time.time()
    entry = {
        "created_at": now_t,
        "card_mode": str(card_mode or "ACTIVE").upper(),
        "card_w": cw,
        "card_h": ch,
        "upper_gray": upper_gray,
        "raw_q_txt": q_raw,
        "clean_q_txt": q_clean,
    }
    with _QUESTION_BLOCK_CACHE_LOCK:
        _QUESTION_BLOCK_OCR_CACHE[:] = [
            it for it in _QUESTION_BLOCK_OCR_CACHE if (now_t - float(it.get("created_at", 0.0))) <= _QUESTION_BLOCK_CACHE_TTL_SEC
        ]
        _QUESTION_BLOCK_OCR_CACHE.append(entry)
        if len(_QUESTION_BLOCK_OCR_CACHE) > _QUESTION_BLOCK_CACHE_MAX:
            del _QUESTION_BLOCK_OCR_CACHE[: len(_QUESTION_BLOCK_OCR_CACHE) - _QUESTION_BLOCK_CACHE_MAX]


def _lookup_reusable_question_block_ocr(
    card_rgb: Image.Image,
    card_mode: str,
    q_box: tuple[int, int, int, int],
) -> tuple[str | None, float | None]:
    """Return cached Phase-1 question text when QUESTION BLOCK pixel MAD <= 2.5 within 12s."""
    qx1, qy1, qx2, qy2 = q_box
    cw, ch = card_rgb.size
    if (qx2 - qx1) < 12 or (qy2 - qy1) < 8 or cw < 40 or ch < 40:
        return None, None
    now_t = time.time()
    mode_u = str(card_mode or "ACTIVE").upper()
    with _QUESTION_BLOCK_CACHE_LOCK:
        _QUESTION_BLOCK_OCR_CACHE[:] = [
            it for it in _QUESTION_BLOCK_OCR_CACHE if (now_t - float(it.get("created_at", 0.0))) <= _QUESTION_BLOCK_CACHE_TTL_SEC
        ]
        candidates = list(reversed(_QUESTION_BLOCK_OCR_CACHE))
    if not candidates:
        return None, None
    cur_thumb = np.asarray(
        card_rgb.crop(q_box).convert("L").resize((96, 32), Image.BILINEAR),
        dtype=np.float32,
    )
    best_txt: str | None = None
    best_mad: float | None = None
    for it in candidates:
        if str(it.get("card_mode") or "") != mode_u:
            continue
        pw = int(it["card_w"])
        ph = int(it["card_h"])
        upper_gray: Image.Image = it["upper_gray"]
        sx1 = max(0, min(pw - 1, int(round(qx1 * pw / cw))))
        sy1 = max(0, min(ph - 1, int(round(qy1 * ph / ch))))
        sx2 = max(sx1 + 1, min(pw, int(round(qx2 * pw / cw))))
        sy2 = max(sy1 + 1, min(ph, int(round(qy2 * ph / ch))))
        if sy2 > upper_gray.height or (sx2 - sx1) < 10 or (sy2 - sy1) < 6:
            continue
        prev_thumb = np.asarray(
            upper_gray.crop((sx1, sy1, sx2, sy2)).resize((96, 32), Image.BILINEAR),
            dtype=np.float32,
        )
        mad = float(np.mean(np.abs(cur_thumb - prev_thumb)))
        if best_mad is None or mad < best_mad:
            best_mad = mad
            best_txt = str(it.get("raw_q_txt") or "")
    if best_mad is not None and best_mad <= 2.5 and best_txt:
        return best_txt, best_mad
    return None, best_mad



_EXCLUSION_CUE_RE = re.compile(
    r"\b(?:kecuali|yang\s+bukan|bukan\s+termasuk|tidak\s+termasuk|bukan\s+merupakan|bukanlah"
    r"|di\s+antara\b[^?.!]{0,40}\bbukan|selain\b[^?.!]{0,40}\b(?:manakah|bukan))\b",
    re.I,
)
_PLAYFUL_SUPERLATIVE_RE = re.compile(
    r"\bsiapa\s+\w+(?:\s+\w+){0,2}\s+yang\s+paling\s+(?:suka|rajin|sering|jago|pintar|kuat|cepat|malas|bahagia|sedih|takut|mahal|murah|besar|kecil)\b",
    re.I,
)
_PLAYFUL_NEGATION_RE = re.compile(
    r"\b\w+\s+apa\s+yang\s+(?:tidak\s+bisa|tak\s+bisa|selalu|tidak\s+pernah|paling)\b",
    re.I,
)
_INCONGRUOUS_RIDDLE_RE = re.compile(
    r"\b(?:benda\b[^?.!]{0,60}\b(?:bukan|yang\s+bisa|punya\s+gelar|sarjana|menikah|tidur)\b"
    r"|hewan\b[^?.!]{0,60}\b(?:paling|selalu|tidak\s+pernah|suka)\b)",
    re.I,
)
_FACTUAL_RECORD_CUE_RE = re.compile(r"\b(?:pemenang|rekor|terbanyak|di\s+dunia|sejarah)\b", re.I)
_ARITHMETIC_OP_CUE_RE = re.compile(r"\d\s*(?:\+|-|×|÷|/|=)\s*\d|\b(?:hasil\s+dari|digit|kode|hitung|berapakah)\b", re.I)


def detect_exclusion_cue(question_text: str) -> str | None:
    """Return the matched negation cue when a question asks for the exception / odd one out."""
    flat = re.sub(r"\s+", " ", question_text or "").strip()
    m = _EXCLUSION_CUE_RE.search(flat)
    if not m:
        return None
    return re.sub(r"\s+", " ", m.group(0).lower()).strip()[:24]


def detect_playful_superlative_riddle(question_text: str) -> str | None:
    """Return a riddle_pun tag for playful superlative/incongruous riddles (before lyric/factual routing).

    Factual record cues (winner/record/most-in-the-world/history) keep the question literal.
    """
    flat = re.sub(r"\s+", " ", question_text or "").strip()
    if not flat or _FACTUAL_RECORD_CUE_RE.search(flat):
        return None
    m = _PLAYFUL_SUPERLATIVE_RE.search(flat) or _PLAYFUL_NEGATION_RE.search(flat) or _INCONGRUOUS_RIDDLE_RE.search(flat)
    if not m:
        return None
    cue = re.sub(r"\s+", " ", m.group(0).lower()).strip()[:24]
    return f"riddle_pun:{cue}"


def build_exclusion_search_query(question_text: str, options: dict[str, str] | None) -> str:
    """Build a compact option-entity verification query for exclusion questions (no full-stem Wikipedia dump)."""
    flat = re.sub(r"\s+", " ", question_text or "").strip()
    flat = _EXCLUSION_CUE_RE.sub(" ", flat)
    stop = {
        "manakah", "mana", "yang", "bukan", "berikut", "ini", "itu", "adalah", "merupakan",
        "termasuk", "antara", "selain", "kecuali", "di", "ke", "dari", "pada", "dengan", "untuk",
    }
    core_words = [w for w in re.findall(r"[A-Za-z0-9][A-Za-z0-9.'-]*", flat) if len(w) >= 4 and w.lower() not in stop]
    core = " ".join(core_words[:4])
    opt_terms: list[str] = []
    for k in ("A", "B", "C", "D"):
        val = re.sub(r"\s+", " ", str((options or {}).get(k) or "")).strip()
        if not val:
            continue
        caps = [w for w in re.findall(r"[A-Z][A-Za-z0-9.'-]*", val) if len(w) >= 3]
        terms = caps[:2] if caps else val.split()[:2]
        for tterm in terms:
            if tterm not in opt_terms:
                opt_terms.append(tterm)
    query = f"{core} {' '.join(opt_terms[:6])}".strip()
    return re.sub(r"\s+", " ", query)[:140]


_ID_PHONETIC_SWAP_COSTS = {
    frozenset(("r", "l")): 0.35,
    frozenset(("s", "c")): 0.35,
    frozenset(("m", "w")): 0.35,
    frozenset(("f", "p")): 0.35,
    frozenset(("f", "v")): 0.35,
    frozenset(("p", "v")): 0.35,
    frozenset(("d", "t")): 0.35,
    frozenset(("k", "g")): 0.35,
    frozenset(("z", "s")): 0.35,
    frozenset(("o", "u")): 0.35,
    frozenset(("e", "a")): 0.35,
}


def _id_weighted_edit_distance(a: str, b: str) -> float:
    """Levenshtein distance with cheap Indonesian sound-swap substitutions (cadel pairs cost 0.35)."""
    la, lb = len(a), len(b)
    if la == 0:
        return float(lb)
    if lb == 0:
        return float(la)
    prev = [float(j) for j in range(lb + 1)]
    for i in range(1, la + 1):
        cur = [float(i)] + [0.0] * lb
        ca = a[i - 1]
        for j in range(1, lb + 1):
            cb = b[j - 1]
            if ca == cb:
                cost = 0.0
            elif frozenset((ca, cb)) in _ID_PHONETIC_SWAP_COSTS:
                cost = 0.35
            else:
                cost = 1.0
            cur[j] = min(prev[j] + 1.0, cur[j - 1] + 1.0, prev[j - 1] + cost)
        prev = cur
    return prev[lb]


def scan_indonesian_pun_candidates(
    options: dict[str, str] | None,
    related_words: list[str] | None,
) -> dict[str, dict[str, Any]]:
    """Fast (<5ms) Indonesian phonetic & prefix-blend scan of options A-D against related words.

    Signal 1: 1-phoneme/cadel edit similarity >= 0.76 on words of length >= 4 (identical excluded).
    Signal 2: option word is a clean prefix (or one vowel-shift away) of a longer related word.
    """
    rel_words: list[str] = []
    seen_rel: set[str] = set()
    for raw_rel in related_words or []:
        for tok in re.findall(r"[a-z]+", str(raw_rel or "").lower()):
            if len(tok) >= 3 and tok not in seen_rel:
                seen_rel.add(tok)
                rel_words.append(tok)
    if not rel_words or not options:
        return {}
    hits: dict[str, dict[str, Any]] = {}
    for ltr in ("A", "B", "C", "D"):
        opt_val = str((options or {}).get(ltr) or "").strip()
        if not opt_val:
            continue
        best: dict[str, Any] | None = None
        best_score = 0.0
        for opt_word in re.findall(r"[a-z]+", opt_val.lower()):
            if len(opt_word) < 3:
                continue
            for rel_word in rel_words:
                if opt_word == rel_word:
                    continue
                # Signal 2: syllable prefix-blend (exact prefix or <=1 vowel-shift prefix).
                if len(rel_word) >= len(opt_word) + 2 and rel_word.startswith(opt_word):
                    cand = {"score": 0.9, "signal": "prefix_blend", "opt_word": opt_word, "related_word": rel_word}
                    if cand["score"] > best_score:
                        best, best_score = cand, cand["score"]
                    continue
                if len(opt_word) >= 4 and len(rel_word) >= len(opt_word) + 2:
                    _pref = rel_word[: len(opt_word)]
                    _vowel_shifts = sum(
                        1
                        for _ca, _cb in zip(opt_word, _pref)
                        if _ca != _cb and frozenset((_ca, _cb)) in _ID_PHONETIC_SWAP_COSTS and _ca in "aeiou" and _cb in "aeiou"
                    )
                    _other_mismatch = any(
                        _ca != _cb and not (_ca in "aeiou" and _cb in "aeiou" and frozenset((_ca, _cb)) in _ID_PHONETIC_SWAP_COSTS)
                        for _ca, _cb in zip(opt_word, _pref)
                    )
                    if _vowel_shifts <= 1 and not _other_mismatch:
                        cand = {"score": 0.88, "signal": "prefix_blend", "opt_word": opt_word, "related_word": rel_word}
                        if cand["score"] > best_score:
                            best, best_score = cand, cand["score"]
                        continue
                # Signal 1: weighted phonetic edit similarity.
                if len(opt_word) < 4 or len(rel_word) < 4:
                    continue
                dist = _id_weighted_edit_distance(opt_word, rel_word)
                sim = 1.0 - dist / float(max(len(opt_word), len(rel_word)))
                if sim >= 0.76 and sim > best_score:
                    best_score = sim
                    best = {
                        "score": round(sim, 4),
                        "signal": "phonetic",
                        "opt_word": opt_word,
                        "related_word": rel_word,
                    }
        if best is not None and best_score >= 0.76:
            hits[ltr] = best
    return hits


def _strip_leaked_next_option_prefix(val: str, next_letter: str, next_text: str) -> str:
    """Strip a trailing leaked next-option fragment when it duplicates the next option's text.

    Handles both a clean next badge (`` B. <text>``) and a corrupted 1-2 char badge
    misread (`` b <text>`` / `` 8 <text>``) by also matching the tail against the next
    option's full text.
    """
    s = str(val or "").strip()
    nxt = str(next_text or "").strip()
    if not s or not nxt:
        return s
    pat = rf"\s+{re.escape(next_letter)}[._:\s]+{re.escape(nxt[:14])}.*$"
    stripped = re.sub(pat, "", s, flags=re.I | re.S).strip()
    if stripped != s:
        return stripped
    m_tail = re.match(r"^(.*?)\s+([A-Za-z0-9_]{1,2})\s+(.+)$", s, flags=re.S)
    if m_tail:
        tail = m_tail.group(3).strip()
        if tail.lower() == nxt.lower() or (len(tail) >= 4 and nxt.lower().startswith(tail.lower())):
            return m_tail.group(1).strip()
    return s


def _is_dense_or_arithmetic_question(crop_rgb: Image.Image, text_hint: str = "") -> bool:
    """True when QUESTION BLOCK crop is dense multi-line or carries arithmetic/code cues."""
    if _ARITHMETIC_OP_CUE_RE.search(text_hint or ""):
        return True
    try:
        gray = np.asarray(crop_rgb.convert("L"), dtype=np.float32)
    except Exception:
        return False
    if gray.ndim != 2 or gray.size == 0:
        return False
    bg = float(np.percentile(gray, 85))
    row_ink = (gray < (bg - 18.0)).mean(axis=1) > 0.015
    bands = 0
    in_band = False
    for flg in row_ink:
        if flg and not in_band:
            bands += 1
            in_band = True
        elif not flg:
            in_band = False
    return bands >= 3


def _estimate_question_lines(crop_rgb: Image.Image) -> tuple[int, float]:
    """Estimate (ink line-band count, median line height px) inside a QUESTION BLOCK crop."""
    try:
        gray = np.asarray(crop_rgb.convert("L"), dtype=np.float32)
    except Exception:
        return 0, 0.0
    if gray.ndim != 2 or gray.size == 0:
        return 0, 0.0
    bg = float(np.percentile(gray, 85))
    row_ink = (gray < (bg - 18.0)).mean(axis=1) > 0.015
    heights: list[int] = []
    band_start: int | None = None
    for yi, flg in enumerate(row_ink):
        if flg and band_start is None:
            band_start = yi
        elif not flg and band_start is not None:
            heights.append(yi - band_start)
            band_start = None
    if band_start is not None:
        heights.append(len(row_ink) - band_start)
    heights = [hh for hh in heights if hh >= 3]
    if not heights:
        return 0, 0.0
    return len(heights), float(np.median(heights))


_ARITH_OP_PATTERN_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*([+\-\u2212xX*/:\u00f7%])\s*(\d+(?:[.,]\d+)?)")


def _tesseract_word_boxes(img: Image.Image) -> list[dict[str, Any]]:
    """Word boxes via the tesseract CLI TSV mode (dense-math path only; empty list when unavailable)."""
    tesseract_bin = shutil.which("tesseract")
    if not tesseract_bin:
        return []
    try:
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        proc = subprocess.run(
            [tesseract_bin, "stdin", "stdout", "--psm", "6", "tsv"],
            input=buf.getvalue(),
            capture_output=True,
            timeout=2.0,
            check=False,
        )
        out = (proc.stdout or b"").decode("utf-8", errors="replace")
    except Exception:
        return []
    boxes: list[dict[str, Any]] = []
    lines = out.splitlines()
    if len(lines) < 2:
        return []
    header = lines[0].split("\t")
    try:
        idx = {name: header.index(name) for name in ("level", "left", "top", "width", "height", "conf", "text")}
    except ValueError:
        return []
    for ln in lines[1:]:
        cols = ln.split("\t")
        if len(cols) <= idx["text"]:
            continue
        try:
            if int(cols[idx["level"]]) != 5:
                continue
            txt = cols[idx["text"]].strip()
            if not txt:
                continue
            boxes.append(
                {
                    "text": txt,
                    "left": int(cols[idx["left"]]),
                    "top": int(cols[idx["top"]]),
                    "width": int(cols[idx["width"]]),
                    "height": int(cols[idx["height"]]),
                    "conf": float(cols[idx["conf"]] or -1),
                }
            )
        except (ValueError, IndexError):
            continue
    return boxes


def _classify_operator_patch(patch_gray: np.ndarray) -> str | None:
    """Classify an operator glyph patch by connected-component geometry (÷ / : / - / + / ×)."""
    if patch_gray.size == 0:
        return None
    bg = float(np.percentile(patch_gray, 85))
    ink = patch_gray < (bg - 35.0)
    ink_n = int(ink.sum())
    if ink_n < 6:
        return None
    comps = _label_ink_components(ink)
    if not comps:
        return None
    comps_sorted = sorted(comps, key=lambda c: ((c[1] + c[3]) / 2.0, c[0]))
    if len(comps_sorted) >= 3:
        top_c = comps_sorted[0]
        bot_c = comps_sorted[-1]
        mid_c = max(comps_sorted[1:-1], key=lambda c: c[4])
        top_w = top_c[2] - top_c[0] + 1
        bot_w = bot_c[2] - bot_c[0] + 1
        mid_w = mid_c[2] - mid_c[0] + 1
        if mid_w >= 1.5 * max(top_w, bot_w) and top_c[3] < mid_c[1] and mid_c[3] < bot_c[1]:
            return "\u00f7"  # 3 stacked blobs: dot / wide bar / dot
    if len(comps_sorted) == 2:
        a_c, b_c = comps_sorted[0], comps_sorted[1]
        aw, ah = a_c[2] - a_c[0] + 1, a_c[3] - a_c[1] + 1
        bw, bh = b_c[2] - b_c[0] + 1, b_c[3] - b_c[1] + 1
        if a_c[3] < b_c[1] and ah <= 1.6 * aw and bh <= 1.6 * bw and max(aw, bw) <= 2.0 * max(1, min(aw, bw)):
            return ":"  # 2 stacked dots, no central bar
        return None
    if len(comps_sorted) == 1:
        x0, y0, x1, y1, _area = comps_sorted[0]
        bw = x1 - x0 + 1
        bh = y1 - y0 + 1
        if bw >= 2.2 * bh:
            return "-"  # single horizontal bar
        sub = ink[y0 : y1 + 1, x0 : x1 + 1]
        hh, ww = sub.shape
        if hh >= 6 and ww >= 6:
            ys, xs = np.where(sub)
            rel_x = xs / float(max(1, ww - 1))
            rel_y = ys / float(max(1, hh - 1))
            corner_frac = float((((rel_x < 0.32) | (rel_x > 0.68)) & ((rel_y < 0.32) | (rel_y > 0.68))).mean()) if ys.size else 0.0
            cross_frac = float((((rel_x >= 0.42) & (rel_x <= 0.58)) | ((rel_y >= 0.42) & (rel_y <= 0.58))).mean()) if ys.size else 0.0
            top_center_frac = float((((rel_x >= 0.42) & (rel_x <= 0.58)) & (rel_y < 0.3)).mean()) if ys.size else 0.0
            if corner_frac >= 0.30 and top_center_frac < 0.12:
                return "\u00d7"  # diagonal-dominant crossing
            if cross_frac >= 0.45:
                return "+"  # center-axis-dominant crossing
        return None
    return None


def _correct_arithmetic_operators(
    q_crop_rgb: Image.Image, raw_text: str
) -> tuple[str, bool]:
    """Correct +, x, -, :, ÷ tokens between numbers using operator-patch geometry.

    Returns (corrected_text, ambiguous). Ambiguous is True when an operator patch between
    numbers cannot be classified confidently (caller escalates to Vision).
    """
    text = str(raw_text or "")
    matches = list(_ARITH_OP_PATTERN_RE.finditer(text))
    if not matches:
        return text, False
    try:
        work = q_crop_rgb.resize(
            (max(1, int(round(q_crop_rgb.width * 2.5))), max(1, int(round(q_crop_rgb.height * 2.5)))),
            Image.LANCZOS,
        ).filter(ImageFilter.UnsharpMask(radius=1.0, percent=120, threshold=3))
        # NEAREST-neighbor upscale preserves the white gaps between ÷ dots and bar (Lanczos blur merges them into +).
        work_patch = q_crop_rgb.resize(
            (max(1, int(round(q_crop_rgb.width * 3.0))), max(1, int(round(q_crop_rgb.height * 3.0)))),
            Image.NEAREST,
        )
    except Exception:
        return text, True
    boxes = _tesseract_word_boxes(work)
    if not boxes:
        return text, True
    gray = np.asarray(work_patch.convert("L"), dtype=np.float32)
    _patch_scale = 3.0 / 2.5
    # Numeric word sequence (by reading order) to anchor operator words between numbers.
    words = sorted(boxes, key=lambda b: (b["top"] // 24, b["left"]))
    numeric_idx = [i for i, wb in enumerate(words) if re.fullmatch(r"\d+(?:[.,]\d+)?", wb["text"])]
    ambiguous = False
    edits: list[tuple[int, int, str]] = []
    op_word_cursor = 0
    for m in matches:
        raw_op = m.group(2)
        # Find the first numeric word pair straddling an operator-like word after cursor.
        op_box = None
        scan = numeric_idx[op_word_cursor:] if op_word_cursor < len(numeric_idx) else []
        for pos in range(len(scan) - 1):
            i0, i1 = scan[pos], scan[pos + 1]
            wb0, wb1 = words[i0], words[i1]
            same_line = abs(wb0["top"] - wb1["top"]) <= max(wb0["height"], wb1["height"])
            if not same_line:
                continue
            for j in range(i0 + 1, i1):
                cand = words[j]
                if cand["left"] >= wb0["left"] and cand["left"] + cand["width"] <= wb1["left"] + wb1["width"]:
                    op_box = cand
                    op_word_cursor = pos + 1
                    break
            if op_box is not None:
                break
        if op_box is None:
            ambiguous = True
            continue
        x0 = max(0, int(op_box["left"] * _patch_scale) - 2)
        y0 = max(0, int(op_box["top"] * _patch_scale) - 2)
        x1 = min(gray.shape[1], int((op_box["left"] + op_box["width"]) * _patch_scale) + 2)
        y1 = min(gray.shape[0], int((op_box["top"] + op_box["height"]) * _patch_scale) + 2)
        if x1 <= x0 or y1 <= y0:
            ambiguous = True
            continue
        classified = _classify_operator_patch(gray[y0:y1, x0:x1])
        if classified in ("+", "\u00d7") and (int(op_box["height"]) / 2.5) < 15:
            # Tiny crossing glyphs (+ vs x vs merged division) are indistinguishable at this scale: escalate to Vision.
            ambiguous = True
            continue
        if classified is None:
            if raw_op in "+xX*\u00f7%:":
                ambiguous = True
            continue
        norm_raw = "-" if raw_op == "\u2212" else raw_op
        if classified != norm_raw:
            edits.append((m.start(2), m.end(2), classified))
            print(f"[OCR-OP-FIX] '{raw_op}' -> '{classified}' (operator patch geometry)", flush=True)
    if not edits:
        return text, ambiguous
    out_parts: list[str] = []
    last = 0
    for st, en, new_op in edits:
        out_parts.append(text[last:st])
        out_parts.append(new_op)
        last = en
    out_parts.append(text[last:])
    return "".join(out_parts), ambiguous



def encode_vision_question_crop(
    img_or_bytes: Image.Image | bytes,
    q_box: tuple[int, int, int, int] | None = None,
    min_width: int = 640,
) -> bytes:
    """Encode a sharp QUESTION BLOCK crop for Vision: card-crop, >=640px wide, JPEG quality 92 (4:4:4)."""
    if isinstance(img_or_bytes, (bytes, bytearray)):
        with Image.open(io.BytesIO(bytes(img_or_bytes))) as im:
            rgb = im.convert("RGB")
    else:
        rgb = img_or_bytes if img_or_bytes.mode == "RGB" else img_or_bytes.convert("RGB")
    w0, h0 = rgb.size
    if h0 > int(w0 * 1.45):
        det = detect_white_card_bbox(rgb)
        if det.get("found") and det.get("bbox"):
            rgb = rgb.crop(det["bbox"])
    cw, ch = rgb.size
    crop_box: tuple[int, int, int, int] | None = None
    if q_box is not None:
        qx1, qy1, qx2, qy2 = (int(v) for v in q_box)
        if 0 <= qx1 < qx2 <= cw and 0 <= qy1 < qy2 <= ch and (qx2 - qx1) >= 40 and (qy2 - qy1) >= 16:
            crop_box = (qx1, qy1, qx2, qy2)
    if crop_box is None:
        crop_box = (max(0, int(cw * 0.04)), int(ch * 0.08), min(cw, int(cw * 0.96)), max(int(ch * 0.08) + 8, int(ch * 0.48)))
    crop = rgb.crop(crop_box)
    target_w = max(720, int(min_width))
    if crop.width < target_w:
        scale = float(target_w) / float(max(1, crop.width))
        crop = crop.resize((target_w, max(1, int(round(crop.height * scale)))), Image.LANCZOS)
    crop = crop.filter(ImageFilter.UnsharpMask(radius=2, percent=100, threshold=2))
    crop = ImageOps.expand(crop, border=8, fill=(255, 255, 255))
    buf = io.BytesIO()
    crop.save(buf, format="PNG")
    png_bytes = buf.getvalue()
    if len(png_bytes) <= 140 * 1024:
        return png_bytes
    buf = io.BytesIO()
    crop.save(buf, format="JPEG", quality=95, subsampling=0)
    return buf.getvalue()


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
        emoji_tag = detect_emoji_visual_puzzle(q_clean)
        if emoji_tag:
            return True, emoji_tag
        m_ciph = _CIPHER_DECODE_CUE_RE.search(re.sub(r"\s+", " ", q_clean).strip())
        if m_ciph:
            cue = re.sub(r"\s+", " ", m_ciph.group(0).lower()).strip()[:24]
            return True, f"cipher_decode:{cue}"
        playful_tag = detect_playful_superlative_riddle(q_clean)
        if playful_tag:
            return True, playful_tag
        excl_cue = detect_exclusion_cue(q_clean)
        if excl_cue:
            return True, f"exclusion_odd_one_out:{excl_cue}"
        m_ltrans = _LYRIC_TRANSLATION_RE.search(q_clean)
        if m_ltrans:
            cue = re.sub(r"\s+", " ", m_ltrans.group(0).lower()).strip()[:24]
            return True, f"lyric_translation:{cue}"
        m_lyr = _LYRIC_POP_CUE_RE.search(re.sub(r"\s+", " ", q_clean).strip())
        if m_lyr:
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
        math_tag_early = _detect_math_word_risk(q_clean)
        if math_tag_early and _FRAC_OR_UNIT_CUE_RE.search(q_clean):
            return True, math_tag_early
        m_promo = _CURRENT_PROMO_TRIVIA_RE.search(q_clean)
        if m_promo:
            cue = re.sub(r"\s+", " ", m_promo.group(0).lower()).strip()[:24]
            return True, f"current_promo_trivia:{cue}"
        m_niche = _NICHE_LOCAL_TRIVIA_RE.search(q_clean)
        if m_niche:
            cue = re.sub(r"\s+", " ", m_niche.group(0).lower()).strip()[:24]
            return True, f"niche_local_trivia:{cue}"
        m_kw = _RISK_KW_RE.search(re.sub(r"\s+", " ", combined_clean).strip())
        if m_kw:
            kw_label = re.sub(r"\s+", " ", m_kw.group(0).lower()).strip()
            return True, f"keyword:{kw_label}"
        m_pop = _POP_CULTURE_MEDIA_RE.search(q_clean)
        if m_pop:
            cue = re.sub(r"\s+", " ", m_pop.group(0).lower()).strip()[:24]
            return True, f"pop_culture_media:{cue}"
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
    emoji_tag = detect_emoji_visual_puzzle(q_only_flat)
    if emoji_tag:
        return True, emoji_tag
    m_ciph = _CIPHER_DECODE_CUE_RE.search(flat_cleaned)
    if m_ciph:
        cue = re.sub(r"\s+", " ", m_ciph.group(0).lower()).strip()[:24]
        return True, f"cipher_decode:{cue}"
    m_ltrans = _LYRIC_TRANSLATION_RE.search(q_only_flat)
    if m_ltrans:
        cue = re.sub(r"\s+", " ", m_ltrans.group(0).lower()).strip()[:24]
        return True, f"lyric_translation:{cue}"
    playful_tag = detect_playful_superlative_riddle(q_only_flat)
    if playful_tag:
        return True, playful_tag
    excl_cue = detect_exclusion_cue(q_only_flat)
    if excl_cue:
        return True, f"exclusion_odd_one_out:{excl_cue}"
    m_lyr = _LYRIC_POP_CUE_RE.search(flat_cleaned)
    if m_lyr:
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

    math_tag_early = _detect_math_word_risk(" ".join(q_only_lines))
    if math_tag_early and _FRAC_OR_UNIT_CUE_RE.search(q_only_flat):
        return True, math_tag_early

    m_promo = _CURRENT_PROMO_TRIVIA_RE.search(q_only_flat)
    if m_promo:
        cue = re.sub(r"\s+", " ", m_promo.group(0).lower()).strip()[:24]
        return True, f"current_promo_trivia:{cue}"

    m_niche = _NICHE_LOCAL_TRIVIA_RE.search(q_only_flat)
    if m_niche:
        cue = re.sub(r"\s+", " ", m_niche.group(0).lower()).strip()[:24]
        return True, f"niche_local_trivia:{cue}"


    m_kw = _RISK_KW_RE.search(flat_cleaned)
    if m_kw:
        kw_label = re.sub(r"\s+", " ", m_kw.group(0).lower()).strip()
        return True, f"keyword:{kw_label}"

    m_pop = _POP_CULTURE_MEDIA_RE.search(q_only_flat)
    if m_pop:
        cue = re.sub(r"\s+", " ", m_pop.group(0).lower()).strip()[:24]
        return True, f"pop_culture_media:{cue}"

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


def extract_ocr_question_and_options(ocr_text: str, *, options_only: bool = False) -> tuple[str, dict[str, str]]:
    """Extract question text and multi-line-aware A-D option dictionary locally from OCR output."""
    cleaned = _clean_ocr_lines(ocr_text)
    if not cleaned:
        return "", {}

    options: dict[str, str] = {}
    q_lines: list[str] = []
    last_opt: str | None = None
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
                last_opt = ltr
                continue
        ln_cont = _clean_leading_option_artifacts(_strip_selected_badge_text(ln))
        if last_opt is not None and ln_cont and re.search(r"[A-Za-z0-9]", ln_cont):
            if options_only or (len(ln_cont) <= 64 and not ln_cont.endswith("?")):
                options[last_opt] = normalize_ocr_whitespace(f"{options[last_opt]} {ln_cont}")
                continue
        if options_only:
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


def _preprocess_ocr_strip(
    crop_rgb: Image.Image,
    *,
    low_contrast_boost: bool = False,
    is_option: bool = False,
) -> Image.Image:
    """Clean confetti/chrome, upscale (2x+ bicubic >=44px on Block-2 options, 3x Lanczos otherwise), contrast boost, + 14px pad."""
    arr_rgb = np.asarray(crop_rgb.convert("RGB"), dtype=np.uint8).copy()
    ch_c, cw_c = arr_rgb.shape[:2]
    cmax = arr_rgb.max(axis=2)
    cmin = arr_rgb.min(axis=2)
    delta = cmax - cmin
    confetti_mask = (delta.astype(np.int32) * 255 >= 55 * np.maximum(1, cmax.astype(np.int32))) & (cmax >= 90)
    # Chromatic confetti whitening (Tesseract input only; original RGB stays untouched for Vision/emoji):
    # question/option text is dark neutral ink (chroma < 26), so any strongly chromatic pixel is noise.
    confetti_mask |= (delta >= 26) & (cmax >= 50)
    confetti_mask |= (delta >= 14) & (cmax >= 200)
    if (not is_option) and cw_c >= 100 and ch_c >= 12:
        # Whiten only faint light/colored edge noise at outer 2% L/R margins without ever erasing dark text ink
        trim_x = max(1, int(round(cw_c * 0.02)))
        edge_light = cmin >= 140
        confetti_mask[:, :trim_x] |= edge_light[:, :trim_x]
        confetti_mask[:, -trim_x:] |= edge_light[:, -trim_x:]
    if is_option and cw_c >= 40:
        badge_guard_x = max(0, min(cw_c, int(round(cw_c * 0.13))))
        confetti_mask[:, :badge_guard_x] = False
    arr_rgb[confetti_mask] = 255
    gray = Image.fromarray(arr_rgb, mode="RGB").convert("L")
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


def find_option_badge_right_x(row_rgb: Image.Image) -> int | None:
    """Locate the square letter-badge right edge within x in [3%..14%] of option-row width."""
    if row_rgb is None:
        return None
    rgb = row_rgb if row_rgb.mode == "RGB" else row_rgb.convert("RGB")
    arr = np.asarray(rgb, dtype=np.int16)
    h, w = arr.shape[:2]
    if w < 40 or h < 10:
        return None
    gray = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    chroma = arr.max(axis=2) - arr.min(axis=2)
    # Badge fill: tinted/grey tile (not pure white card background), solid vertically.
    badge_fill = (((arr[:, :, 2] - arr[:, :, 0]) >= 4) & (gray < 248)) | ((chroma < 24) & (gray >= 195) & (gray <= 247)) | ((arr[:, :, 1] - arr[:, :, 0]) >= 10) | ((arr[:, :, 0] - arr[:, :, 1]) >= 12)
    x_lo, x_hi = int(w * 0.03), max(int(w * 0.03) + 1, int(w * 0.14))
    col_ratio = badge_fill[:, x_lo:x_hi].mean(axis=0)
    solid = np.where(col_ratio >= 0.45)[0]
    if solid.size == 0:
        return None
    # Badge is the first contiguous solid run starting near the left edge.
    start = int(solid[0])
    end = start
    for idx in range(start + 1, len(col_ratio)):
        if col_ratio[idx] >= 0.45 or (idx + 1 < len(col_ratio) and col_ratio[idx + 1] >= 0.45):
            end = idx
        else:
            break
    return x_lo + end + 1


def refine_option_text_crop(
    row_rgb: Image.Image,
    fallback_box: tuple[int, int, int, int] | None = None,
) -> Image.Image:
    """Exact option-text crop: start at badgeRightX+2px, trim 2px top/bottom row padding.

    Preserves the leftmost option characters (no shrink-back into the first glyph)
    while trimming vertical padding inside the row to prevent adjacent-row bleed.
    """
    rgb = row_rgb if row_rgb.mode == "RGB" else row_rgb.convert("RGB")
    w, h = rgb.size
    badge_right = find_option_badge_right_x(rgb)
    fb: tuple[int, int, int, int] | None = None
    if fallback_box is not None:
        fx0, fy0, fx1, fy1 = (int(v) for v in fallback_box)
        if 0 <= fx0 < w and 0 <= fy0 < fy1 <= h and (fx1 - fx0) >= 10:
            fb = (fx0, fy0, fx1, fy1)
    if badge_right is not None:
        # Start at badgeRightX+2px, but never later than the detected text-box start:
        # this preserves leftmost glyphs even if badge-fill detection overextends.
        x0 = badge_right + 2
        if fb is not None:
            x0 = min(x0, fb[0])
        x0 = max(0, min(w - 12, x0))
        x1 = fb[2] if fb is not None else w
        if fb is not None and (fb[3] - fb[1]) > 12:
            y0, y1 = fb[1] + 2, fb[3] - 2
        else:
            _trim = max(2, int(round(h * 0.08))) if h > 16 else 1
            y0, y1 = (_trim, h - _trim) if h > 2 * _trim + 6 else (1, h - 1)
        if (x1 - x0) >= 10 and (y1 - y0) >= 6:
            return rgb.crop((x0, y0, x1, y1))
    if fb is not None:
        fx0, fy0, fx1, fy1 = fb
        y0 = min(fy0 + 2, fy1 - 6) if fy1 - fy0 > 10 else fy0
        y1 = max(y0 + 6, fy1 - 2) if fy1 - fy0 > 10 else fy1
        return rgb.crop((fx0, y0, fx1, y1))
    _trim_fb = max(2, int(round(h * 0.08))) if h > 16 else 0
    y0, y1 = (_trim_fb, h - _trim_fb) if h > 2 * _trim_fb + 6 else (0, h)
    x0 = int(w * 0.14)
    if w - x0 < 12:
        x0 = max(0, w - 12)
    return rgb.crop((x0, y0, w, y1))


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
        hint_practice = bool(isinstance(card_box_hint, dict) and card_box_hint.get("is_practice"))
        is_practice_mode = bool(card_mode == "PRACTICE" or hint_practice)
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
            if det.get("is_practice"):
                is_practice_mode = True
                card_mode = "PRACTICE"
            elif not card_mode:
                card_mode = "SPECTATOR" if (hint_spec or str(det["mode"]) == "SPECTATOR") else str(det["mode"])
            if is_practice_mode:
                card_mode = "PRACTICE"
            p5 = float(det["p5_luma"])
            _, dark_cnt = measure_card_dark_p5(card_rgb)
        else:
            card_rgb = src_rgb
            p5, dark_cnt = measure_card_dark_p5(card_rgb)
            if not card_mode:
                if is_practice_mode:
                    card_mode = "PRACTICE"
                else:
                    card_mode = "SPECTATOR" if (hint_spec or (dark_cnt >= 30 and 65.0 < p5 < 210.0)) else "ACTIVE"

        if not engine.available:
            return StructuredCardOCR(
                is_spectator=(False if is_practice_mode else (card_mode == "SPECTATOR")),
                ocr_ms=int((time.time() - t0) * 1000),
                mode=card_mode,
                card_bbox=card_bbox,
                session_mode=card_mode,
                is_practice=is_practice_mode,
            )

        cw, ch = card_rgb.size
        opt_boxes, text_boxes = detect_option_boxes(
            card_rgb,
            is_spectator_hint=(True if (not is_practice_mode and card_mode == "SPECTATOR") else False if card_mode in ("ACTIVE", "PRACTICE") else None),
            is_practice_hint=is_practice_mode,
        )
        if opt_boxes is not None and text_boxes is not None:
            q_box, excluded, has_lock = detect_question_box(
                card_rgb,
                opt_boxes,
                is_spectator_hint=(True if (not is_practice_mode and card_mode == "SPECTATOR") else False if card_mode in ("ACTIVE", "PRACTICE") else None),
                is_practice_hint=is_practice_mode,
            )
            q_crop = card_rgb.crop(q_box)
            # Exact per-row text crops: badgeRightX+2px start (preserve leftmost chars), 2px vertical trim.
            opt_crops = {}
            for k in ("A", "B", "C", "D"):
                row_img = card_rgb.crop(opt_boxes[k])
                # Convert card-coord text box to row-local fallback coords.
                tb = text_boxes[k]
                local_tb = (tb[0] - opt_boxes[k][0], tb[1] - opt_boxes[k][1], tb[2] - opt_boxes[k][0], tb[3] - opt_boxes[k][1])
                refined = refine_option_text_crop(row_img, local_tb)
                # Never widen beyond the detected text box right edge by more than the row itself.
                opt_crops[k] = refined
            is_spec_visual = bool((not is_practice_mode) and (has_lock or card_mode == "SPECTATOR" or (dark_cnt >= 30 and 65.0 < p5 < 210.0)))

            b2_x1 = min(b[0] for b in opt_boxes.values())
            b2_y1 = opt_boxes["A"][1]
            b2_x2 = max(b[2] for b in opt_boxes.values())
            b2_y2 = opt_boxes["D"][3]
            b2_crop = card_rgb.crop((b2_x1, b2_y1, b2_x2, b2_y2))

            reused_q_txt, reused_q_mad = _lookup_reusable_question_block_ocr(card_rgb, card_mode, q_box)
            q_reused = False
            tasks: list[tuple[Image.Image, int]] = []
            task_slots: list[str] = []
            if reused_q_txt:
                q_reused = True
                print(
                    f"[OCR-Q-REUSE] Phase-1 QUESTION BLOCK reused (q_mad={reused_q_mad:.2f} <= 2.5) -> OCR B2 only",
                    flush=True,
                )
            else:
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
            raw_q_txt = reused_q_txt if q_reused else out_by_slot.get("Q", "")
            raw_b2_txt = out_by_slot.get("B2", "")
            # Dense small-font / arithmetic QUESTION BLOCK: re-OCR sharpened so operators (÷, ×, −, /, =) separate cleanly.
            if (not q_reused) and is_valid_ocr_crop(q_crop) and _is_dense_or_arithmetic_question(q_crop, raw_q_txt):
                sharp_pre = _preprocess_ocr_strip(
                    q_crop.filter(ImageFilter.UnsharpMask(radius=2, percent=120, threshold=2)),
                    low_contrast_boost=is_spec_visual,
                )
                sharp_raw = _recognize_with_optional_psm(engine, sharp_pre, psm=6)
                if sharp_raw and sharp_raw.strip():
                    raw_q_txt = sharp_raw
            ambiguous_math_symbol = False
            if _ARITH_OP_PATTERN_RE.search(raw_q_txt or ""):
                raw_q_txt, ambiguous_math_symbol = _correct_arithmetic_operators(q_crop, raw_q_txt)
            _line_count, _median_line_h = _estimate_question_lines(q_crop)
            needs_math_vision = bool(
                ambiguous_math_symbol
                or (
                    (_line_count >= 3 or _median_line_h < 30)
                    and re.search(r"\d+(?:[.,]\d+)?\s*[+\-\u2212*\u00d7\u00f7/]\s*\d+(?:[.,]\d+)?", raw_q_txt or "")
                )
            )

            _, opts = extract_ocr_question_and_options(raw_b2_txt, options_only=True)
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
                            _, up_opts = extract_ocr_question_and_options(up_raw, options_only=True)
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
            # Strip any trailing leaked next-option fragment duplicated from the following row.
            for cur_k, nxt_k in (("A", "B"), ("B", "C"), ("C", "D")):
                if opts.get(cur_k) and opts.get(nxt_k):
                    opts[cur_k] = _strip_leaked_next_option_prefix(opts[cur_k], nxt_k, opts[nxt_k])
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
            is_spec = bool((not is_practice_mode) and (is_spec_visual or has_banner_text or hint_spec))
            lines = [f"Q: {q_txt}"] + [f"{k}. {opts[k]}" for k in ("A", "B", "C", "D") if opts.get(k)]
            clean_text = "\n".join(lines).strip()
            _, _, is_non_quiz = classify_ocr_text(clean_text)
            session_phase = classify_non_quiz_screen(f"{raw_q_txt}\n{raw_b2_txt}\n{clean_text}")
            if (not session_phase) and (not is_practice_mode) and detect_post_quiz_summary_visual(src_rgb):
                session_phase = "POST_QUIZ_ENDED"
                is_non_quiz = True
            if has_lock or has_banner_text or re.search(r"detik tersisa|hanya .*pemain aktif", q_txt, re.I):
                q_txt = strip_spectator_banner_text(strip_ocr_ui_chrome(q_txt))
                lines = [f"Q: {q_txt}"] + [f"{k}. {opts[k]}" for k in ("A", "B", "C", "D") if opts.get(k)]
                clean_text = "\n".join(lines).strip()

            emb_graphic = detect_embedded_graphic(card_rgb, q_box, question_text=q_txt)
            if (not q_reused) and (not is_non_quiz) and (not session_phase) and len(q_txt) >= 12:
                _cache_question_block_ocr(card_rgb, card_mode, raw_q_txt, q_txt)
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
                embedded_graphic=emb_graphic,
                ambiguous_math_symbol=bool(ambiguous_math_symbol),
                needs_math_vision=bool(needs_math_vision),
                q_reused=q_reused,
                q_mad=reused_q_mad,
                session_mode=card_mode,
                is_practice=is_practice_mode,
            )

        # Graceful fallback for lobby/countdown/non-Shopee/question-only images without 4 option boxes
        if not is_valid_ocr_crop(card_rgb):
            return StructuredCardOCR(
                is_spectator=(False if is_practice_mode else (card_mode == "SPECTATOR")),
                is_non_quiz=True,
                ocr_ms=int((time.time() - t0) * 1000),
                mode=card_mode,
                card_bbox=card_bbox,
                session_mode=card_mode,
                is_practice=is_practice_mode,
            )
        pre_im, p5_f, dark_f = _prepare_ocr_grayscale(card_rgb)
        raw_text = engine.recognize_image(pre_im)
        _, text_spec, is_non_quiz = classify_ocr_text(raw_text)
        is_spec = bool((not is_practice_mode) and (text_spec or card_mode == "SPECTATOR" or (dark_f >= 30 and 65.0 < p5_f < 210.0)))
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
        fb_phase = classify_non_quiz_screen(raw_text)
        if (not fb_phase) and (not is_practice_mode) and detect_post_quiz_summary_visual(src_rgb):
            fb_phase = "POST_QUIZ_ENDED"
            is_non_quiz = True
        q_box_fb = (int(cw * 0.06), int(ch * 0.14), int(cw * 0.94), int(ch * 0.40))
        emb_graphic_fb = detect_embedded_graphic(card_rgb, q_box_fb, question_text=q_fb)
        if (not is_non_quiz) and (not fb_phase) and len(q_fb) >= 12 and len(opts_fb) < 2:
            _cache_question_block_ocr(card_rgb, card_mode, q_fb, q_fb)
        return StructuredCardOCR(
            question=q_fb,
            options=opts_fb,
            question_box=q_box_fb,
            clean_text=cleaned,
            is_spectator=is_spec,
            is_non_quiz=is_non_quiz,
            structured=False,
            ocr_ms=int((time.time() - t0) * 1000),
            mode=card_mode,
            card_bbox=card_bbox,
            raw_text=raw_text,
            session_phase=fb_phase,
            embedded_graphic=emb_graphic_fb,
            session_mode=card_mode,
            is_practice=is_practice_mode,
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
        is_practice = False
        if h > int(w * 1.45):
            det = detect_white_card_bbox(rgb)
            if not det.get("found"):
                return False
            is_practice = bool(det.get("is_practice"))
            if det.get("bbox"):
                rgb = rgb.crop(det["bbox"])
        small = np.asarray(rgb.resize((96, 96), Image.BILINEAR), dtype=np.int16)
        r = small[:, :, 0]
        g = small[:, :, 1]
        b = small[:, :, 2]
        ys = np.arange(96)[:, None]
        xs = np.arange(96)[None, :]
        has_blue_timer_top = bool(((b[3:18, 5:88] > r[3:18, 5:88] + 35) & (b[3:18, 5:88] > 115)).mean(axis=1).max() >= 0.10)
        if is_practice and (not has_blue_timer_top):
            opt_band = (xs >= 4) & (xs < 92) & (ys >= 18) & (ys < 84)
        elif is_practice:
            opt_band = (xs >= 4) & (xs < 92) & (ys >= 30) & (ys < 92)
        else:
            opt_band = (xs >= 4) & (xs < 92) & (ys >= 42) & (ys < 92)
        is_strong_green = (g > 85) & ((g - r) >= 20) & ((g - b) >= 10)
        is_strong_red = (r > 165) & ((r - g) >= 35) & ((r - b) >= 30) & (np.abs(g - b) < 35)
        if is_practice:
            is_soft_green = (g >= 145) & ((g - r) >= 10) & ((g - b) >= 8)
            is_soft_red = (r >= 185) & ((r - g) >= 16) & ((r - b) >= 14) & (np.abs(g - b) < 40)
            hit_mask = is_strong_green | is_strong_red | is_soft_green | is_soft_red
        else:
            hit_mask = is_strong_green | is_strong_red
        ratio = float((hit_mask & opt_band).sum()) / float(max(1, int(opt_band.sum())))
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

    # Strictly classify as QUESTION_ONLY when ready-cues/question-cues appear & Block 2 visually lacks >=3 option rows
    if (
        card_img is not None
        and n_valid_opts < 3
        and vis_text_quartiles < 3
        and vis_badge_slots < 3
        and has_valid_q
        and q_passes_clean
        and (has_ready_cue or looks_like_question or has_quiz_chrome)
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
