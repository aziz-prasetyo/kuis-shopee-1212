"""Zero-quota local OCR guard (PersistentTesseract), visual dHash, and language detection."""

from __future__ import annotations

import atexit
import ctypes
import ctypes.util
from difflib import SequenceMatcher
import hashlib
import io
import os
import re
import shutil
import subprocess
import threading
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

SPECTATOR_HINTS = (
    "hanya pemain aktif",
    "mode penonton",
    "tonton sampai akhir",
    "spectator mode",
    "active players only",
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

    def recognize(self, gray_u8: np.ndarray) -> str:
        arr = np.ascontiguousarray(gray_u8, dtype=np.uint8)
        h, w = arr.shape
        with self.lock:
            if self._closed or not self.handle or not self.lib:
                return ""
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
    """Lazy-initialized bilingual OCR engine (in-memory libtesseract + subprocess fallback)."""

    def __init__(self) -> None:
        self._init_lock = threading.Lock()
        self._initialized = False
        self.available = False
        self.lang = "eng"
        self.fast_ocr: PersistentTesseract | None = None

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

        if "ind" in langs and "eng" in langs:
            self.lang = "ind+eng"
        elif "ind" in langs:
            self.lang = "ind"
        else:
            self.lang = "eng"

        self.available = True
        fast = PersistentTesseract(self.lang)
        if fast.ready:
            self.fast_ocr = fast

    def recognize_image(self, im_gray: Image.Image, timeout: float = 1.4) -> str:
        self.ensure_initialized()
        if not self.available:
            return ""
        if self.fast_ocr is not None:
            gray_u8 = np.asarray(im_gray, dtype=np.uint8)
            return self.fast_ocr.recognize(gray_u8)

        buf = io.BytesIO()
        im_gray.save(buf, format="PNG", compress_level=0)
        proc = subprocess.run(
            [
                "tesseract",
                "stdin",
                "stdout",
                "--psm",
                "6",
                "--oem",
                "1",
                "-l",
                self.lang,
                "-c",
                "tessedit_do_invert=0",
            ],
            input=buf.getvalue(),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
        )
        return proc.stdout.decode("utf-8", errors="ignore")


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
    r"(?:detik tersisa|hanya pemain aktif|mode penonton|pemain saat ini|potensi|kuis shopee|sm-a\d+|koin\s*:)",
    re.I,
)
_OPTION_LINE_RE = re.compile(r"^(?:[A-Da-d][\.\)\:]\s*|[A-D]{1,2}\s+.+|\d{1,2}\s*$)")


def _clean_ocr_lines(raw_text: str) -> str:
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in (raw_text or "").splitlines()]
    return "\n".join(ln for ln in lines if ln)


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
    """Zero-leakage detector: trigger 1-turn pre-search only on quotes >= 10 chars or general media/fact cues."""
    txt = (ocr_text or "").strip()
    if not txt:
        return False
    if extract_quoted_spans(txt):
        return True
    return bool(_PRESEARCH_KW_RE.search(txt))


def extract_ocr_options(ocr_text: str) -> list[str]:
    """Extract visible A-D candidate option texts from OCR lines (handling badge artifacts like 'AA')."""
    options: list[str] = []
    seen: set[str] = set()
    for raw_ln in (ocr_text or "").splitlines():
        ln = re.sub(r"\s+", " ", raw_ln).strip()
        if not ln or _UI_NOISE_LINE_RE.search(ln):
            continue
        m = re.match(r"^(?:[A-Da-d][\.\)\:\-]|(?:[A-D]{2}|[B-D]|[A](?=\s+[A-Z0-9])))\s+(.+)$", ln)
        if not m:
            continue
        body = m.group(1).strip(" \t\r\n.,;:")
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

_RISK_KW_RE = re.compile(
    r"\b(?:"
    + "|".join(r"\s+".join(re.escape(part) for part in k.split()) for k in RISK_KEYWORDS)
    + r")\b",
    re.I,
)


def classify_card_risk(ocr_text: str) -> tuple[bool, str]:
    """Zero-leakage heuristic classifying a quiz card as high-risk (Deep concurrency) vs standard.

    Triggers True ONLY on general structural cues:
    1) Quoted substrings >= 10 chars,
    2) General pop-culture / quote / cipher / Indonesian language-precision / local-trivia keywords, or
    3) Near-miss option/line pairs (>= 12 chars, SequenceMatcher >= 0.78).
    """
    cleaned = _clean_ocr_lines(ocr_text)
    if not cleaned:
        return False, "standard"

    if extract_quoted_spans(cleaned):
        return True, "quoted-text"

    flat_cleaned = re.sub(r"\s+", " ", cleaned).strip()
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
        m = re.match(r"^(?:([A-Da-d])[\.\)\:\-]|([A-D]{2}|[B-D]|[A](?=\s+[A-Z0-9])))\s+(.+)$", ln)
        if m:
            ltr_raw = m.group(1) or m.group(2) or ""
            ltr = ltr_raw.upper()[:1]
            body = m.group(3).strip(" \t\r\n.,;:")
            if ltr in ("A", "B", "C", "D") and body and ltr not in options:
                options[ltr] = body
                continue
        if len(ln) <= 2 or re.fullmatch(r"\d{1,2}", ln):
            continue
        q_lines.append(ln)

    question = re.sub(r"\s+", " ", " ".join(q_lines)).strip()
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
        if len(ln) <= 2:
            continue
        q_lines.append(ln)

    question_core = re.sub(r"\s+", " ", " ".join(q_lines)).strip()
    if not question_core:
        question_core = re.sub(r"\s+", " ", cleaned).strip()

    if lrclib_query and _PRESEARCH_LYRIC_ONLY_RE.search(cleaned):
        general_query = lrclib_query[:140]
    elif lrclib_query:
        general_query = (f"{lrclib_query} {question_core}" if len(lrclib_query) < 28 else lrclib_query)[:140]
    else:
        general_query = question_core[:140]

    return general_query.strip(), lrclib_query.strip()


def run_local_ocr_guard(img_bytes: bytes) -> tuple[int, bool, bool, int, str]:
    """Run zero-quota OCR guard and return (compact_len, is_spectator, is_non_quiz, ocr_ms, cleaned_text)."""
    t0 = time.time()
    engine = get_ocr_engine()
    if not engine.available:
        return 0, False, False, 0, ""

    try:
        im = Image.open(io.BytesIO(img_bytes)).convert("L")
        im = ImageOps.autocontrast(im, cutoff=1)
        w, h = im.size
        if h > 440 or h < 340:
            scale = 400 / max(1, h)
            im = im.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.BILINEAR)
        raw_text = engine.recognize_image(im)
        compact_len, is_spectator, is_non_quiz = classify_ocr_text(raw_text)
        cleaned_text = _clean_ocr_lines(raw_text)
        ocr_ms = int((time.time() - t0) * 1000)
        return compact_len, is_spectator, is_non_quiz, ocr_ms, cleaned_text
    except Exception:
        return 0, False, False, int((time.time() - t0) * 1000), ""


def extract_high_contrast_text(img_bytes: bytes) -> str:
    """Extract higher-resolution autocontrasted OCR text for Vision->OCR fallback."""
    engine = get_ocr_engine()
    if not engine.available:
        return ""
    try:
        im = Image.open(io.BytesIO(img_bytes)).convert("L")
        im = ImageOps.autocontrast(im, cutoff=2)
        w, h = im.size
        if h < 640:
            scale = 640 / max(1, h)
            im = im.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.BICUBIC)
        raw_text = engine.recognize_image(im, timeout=2.0)
        lines = [re.sub(r"\s+", " ", ln).strip() for ln in raw_text.splitlines()]
        return "\n".join(ln for ln in lines if ln)
    except Exception:
        return ""


def compute_visual_cache_key(img_bytes: bytes) -> str:
    """Compute perceptual dHash over the question body (ignoring top 24% timer area)."""
    try:
        im = Image.open(io.BytesIO(img_bytes)).convert("L")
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
    min_long_edge: int = 544,
    max_long_edge: int = 1280,
) -> Image.Image:
    """Align image long edge to DeepSeek-ViT sweet spot ([min_long_edge, max_long_edge])."""
    w, h = pil_img.size
    long_edge = max(w, h)
    if long_edge <= 0:
        return pil_img
    if long_edge < min_long_edge:
        scale = min_long_edge / long_edge
        new_size = (max(1, int(round(w * scale))), max(1, int(round(h * scale))))
        return pil_img.resize(new_size, Image.BICUBIC)
    if long_edge > max_long_edge:
        scale = max_long_edge / long_edge
        new_size = (max(1, int(round(w * scale))), max(1, int(round(h * scale))))
        return pil_img.resize(new_size, Image.LANCZOS)
    return pil_img


def normalize_vision_jpeg(
    img_bytes: bytes,
    min_long_edge: int = 544,
    max_long_edge: int = 1280,
) -> bytes:
    """Return JPEG bytes aligned to [min_long_edge, max_long_edge] without re-encoding if already in range."""
    try:
        with Image.open(io.BytesIO(img_bytes)) as im:
            long_edge = max(im.size)
            if min_long_edge <= long_edge <= max_long_edge:
                return img_bytes
            aligned = ensure_vit_resolution(im.convert("RGB"), min_long_edge=min_long_edge, max_long_edge=max_long_edge)
            buf = io.BytesIO()
            aligned.save(buf, format="JPEG", quality=94)
            return buf.getvalue()
    except Exception:
        return img_bytes
