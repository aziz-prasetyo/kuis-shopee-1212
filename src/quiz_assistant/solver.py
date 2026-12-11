"""Model-agnostic quiz solver with OCR pre-search, streaming Zero-ERR rescue, and calibration."""

from __future__ import annotations

import base64
import hashlib
import io
import re
import threading
import time
import unicodedata
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, TimeoutError as FuturesTimeoutError, wait
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any

from PIL import Image

from .cipher_solver import solve_cipher_deterministically
from .config import (
    BACKUP_MODEL,
    CACHE_TTL_SEC,
    DEFAULT_NIGHT_TURBO,
    DEFAULT_PROFILE,
    DEFAULT_SEARCH_MODE,
    DEFAULT_STOP_ON_SPECTATOR,
    ENSEMBLE_CUTOFF_SEC,
    HARD_DEADLINE_SEC,
    NIGHT_TURBO_MODEL,
    is_night_turbo_window,
    PRIMARY_HOLD_BUFFER_SEC,
    PRIMARY_MODEL,
    VISION_MAX_LONG_EDGE,
    VISION_MIN_LONG_EDGE,
    VISION_MIN_WIDTH,
    WEB_SEARCH_TIMEOUT_SEC,
    get_model_spec,
    get_profile,
    normalize_search_mode,
    resolve_profile_key,
)
from .ocr_guard import (
    _detect_math_word_risk,
    _is_math_expr_question_text,
    classify_card_risk,
    classify_non_quiz_screen,
    clear_question_block_ocr_cache,
    compute_visual_cache_key,
    detect_card_phase,
    detect_embedded_graphic,
    detect_lang_profile,
    detect_post_quiz_summary_visual,
    detect_tts_lang,
    build_exclusion_search_query,
    detect_playful_superlative_riddle,
    scan_indonesian_pun_candidates,
    detect_white_card_bbox,
    encode_vision_question_crop,
    extract_high_contrast_text,
    extract_ocr_options,
    extract_ocr_question_and_options,
    extract_presearch_queries,
    extract_question_number,
    extract_structured_card_ocr,
    has_tesseract,
    has_valid_four_options,
    is_answer_reveal_card,
    is_answer_reveal_visual,
    is_clean_phase1_question_text,
    is_lyric_fill_in_blank,
    is_option_dependent_question,
    is_standalone_presolvable_riddle,
    normalize_vision_jpeg,
    question_has_embedded_graphic,
    question_has_emoji_clusters,
    run_local_ocr_guard,
    should_presearch,
    strip_card_boilerplate,
    strip_ready_phase_lines,
    strip_spectator_banner_text,
)
from .math_solver import solve_math_word_deterministically
from .phonetics import find_bilingual_phonetic_pun_scored
from .prompts import MATH_ORDER_NOTE, TIER_SCORE_MAP, build_phonetic_scout_prompt, build_text_quiz_user_prompt
from .pun_matcher import scan_phonetic_puns

PRESOLVE_CACHE_TTL_SEC = 30.0
PRESOLVE_INFLIGHT_GRACE_SEC = 0.85
PRESOLVE_WAIT_TIMEOUT_SEC = 2.7
PRESOLVE_FUZZY_THRESHOLD = 0.80
SOLVED_DEDUP_TTL_SEC = 20.0

_DEFAULT_RUN_LOCAL_OCR_GUARD = run_local_ocr_guard
from .sumopod_client import (
    CallProgress,
    SumoPodClient,
    extract_partial_stream_answer,
    extract_status_code,
    get_model_caps,
    get_model_state_snapshot,
    is_model_in_cooldown,
    is_transient_error,
    record_hedge,
    record_transient_error,
    salvage_early_buffer_commit,
    salvage_stream_buffer_vote,
)
from .web_search import format_source_diag
from .web_search import web_search as run_web_search

_PHONETIC_PUN_TERM_RE = re.compile(
    r"\b(?:"
    r"plesetan|pelafalan|homofon|homophone|pun|wordplay|sound[\s-]?alike|phonetic|fonetik"
    r"|bunyi(?:nya)?\s+(?:mirip|sama|seperti)"
    r"|terdengar\s+(?:seperti|mirip)"
    r"|sounds?\s+like"
    r"|dibaca\s+(?:seperti|mirip)"
    r"|idiom\s+(?:inggris|english)"
    r")\b",
    re.I,
)
_QUOTED_TITLE_RE = re.compile(r"[\"'“‘][^\"'”’]{2,60}[\"'”’]")
_WORK_TITLE_RE = re.compile(
    r"\b(?:lagu|album|film|novel|buku|karya|single|berjudul|judul(?:nya)?|song|titled|movie|series)\s+[A-Z0-9][^\.,;]{1,40}"
)
_UNCERTAIN_TITLE_RE = re.compile(r"\b(?:tidak\s+yakin|perlu\s+cek|not\s+sure|needs\s+a\s+screen\s+check)\b", re.I)


def _reasoning_detects_phonetic_pun(reasoning: str) -> bool:
    """Return True when reasoning explicitly notes a phonetic/homophone or idiom pun."""
    return bool(_PHONETIC_PUN_TERM_RE.search(reasoning or ""))


_JOKE_PUNCHLINE_TERM_RE = re.compile(
    r"(?:"
    r"\b(?:plesetan|pelafalan|homofon|homophone|pun|wordplay|sound[\s-]?alike|phonetic|"
    r"suku\s+kata|dipenggal|makna\s+ganda|homonim|tebak[\s-]?tebakan|"
    r"(?:makna|tafsiran|diartikan)\s+harfiah|"
    r"permainan\s+kata|bunyi(?:nya)?\s+(?:mirip|sama|seperti)|terdengar\s+(?:seperti|mirip)|"
    r"kiasan|idiom|kocak|lucu|jebakan\s+literal|arti\s+kedua)\b"
    r"|->|=>"
    r")",
    re.I,
)


def _reasoning_identifies_punchline(reasoning: str) -> bool:
    """Return True when reasoning articulates an explicit wordplay, phonetic, or literalized-attribute punchline."""
    return bool(_PHONETIC_PUN_TERM_RE.search(reasoning or "") or _JOKE_PUNCHLINE_TERM_RE.search(reasoning or ""))


_CONCRETE_PUNCHLINE_TYPES = frozenset(
    {
        "SYLLABLE_SYNONYM_PUN",
        "LITERALIZED_COMPONENT",
        "DOUBLE_MEANING",
        "PHONETIC_PUN",
    }
)


def _classify_punchline_mechanism(res: dict[str, Any]) -> tuple[bool, str]:
    """Return (is_concrete_punchline, canonical_type) using optional punchline_type or reasoning cues."""
    pt = str(res.get("punchline_type") or "").strip().upper()
    if pt in _CONCRETE_PUNCHLINE_TYPES:
        return True, pt
    if pt == "LITERAL_OR_METAPHOR":
        return False, "LITERAL_OR_METAPHOR"
    if _reasoning_identifies_punchline(str(res.get("reasoning") or "")):
        return True, "INFERRED_PUNCHLINE"
    return False, "LITERAL_OR_METAPHOR"


def _has_concrete_work_title(reasoning: str) -> bool:
    """Return True when reasoning cites a concrete title rather than hedging with uncertainty."""
    txt = (reasoning or "").strip()
    if not txt or _UNCERTAIN_TITLE_RE.search(txt):
        return False
    return bool(_QUOTED_TITLE_RE.search(txt) or _WORK_TITLE_RE.search(txt))


def _seat_alias(model_id: str) -> str:
    """Return short seat alias (e.g. 'Luna', 'G3.5', 'G3.1L') for concurrent logs."""
    spec = get_model_spec(model_id)
    return str(spec.get("vote_label") or spec.get("short") or model_id)


def _wall_aware_riddle_cutoff_sec(pre_llm_s: float) -> float:
    """Riddle LLM cutoff so wall-clock total (pre-LLM + LLM) stays <= ~4.20s."""
    return min(3.40, max(2.60, 4.05 - max(0.0, float(pre_llm_s))))


def _wall_aware_partner_hold_cap_sec(pre_llm_s: float) -> float:
    """Partner-grace ceiling so wall-clock total stays <= ~4.25s even while a partner streams."""
    return min(3.35, max(2.20, 4.10 - max(0.0, float(pre_llm_s))))


def _compute_dynamic_partner_grace(
    pending_progs: list[CallProgress],
    *,
    configured_pg: float,
    is_lyric_translation: bool = False,
) -> float:
    """Cap partner wait to 0.40s when pending seats are at 0B, or 0.75s (1.0s lyric) if streaming >=60B."""
    max_b = max((int(p.snapshot()["bytes_received"]) for p in pending_progs), default=0)
    streaming_cap = 1.0 if is_lyric_translation else 0.75
    target_cap = streaming_cap if max_b >= 60 else (0.55 if max_b > 0 else 0.40)
    return min(max(0.05, float(configured_pg)), target_cap)


def _riddle_kind(risk_reason: str) -> str:
    """Classify risk_reason into 'pun', 'joke', 'state', or ''."""
    low = str(risk_reason or "").strip().lower()
    if low.startswith("riddle_joke:"):
        return "joke"
    if low.startswith("riddle_pun:") or low.startswith("riddle:"):
        return "pun"
    if low.startswith("riddle_state:"):
        return "state"
    return ""


def _is_gemini_pro_flash(model_id: str) -> bool:
    """Return True for flagship non-lite Gemini Flash models (3.8-flash and 3.5-flash)."""
    low = str(model_id or "").strip().lower()
    return ("gemini-3.8-flash" in low or "gemini-3.5-flash" in low) and ("lite" not in low)


def _preferred_gemini_flash(prof: dict[str, Any] | None = None) -> str:
    """Return configured flagship Gemini Flash verifier/escalation model ID."""
    if prof:
        for k in ("riddle_verifier_model", "emergency_rescue_model", "lyric_verifier_model"):
            val = str(prof.get(k) or "").strip()
            if val:
                return val
    return "gemini/gemini-3.8-flash"


def _eco_verifier_for_risk(prof: dict[str, Any], risk_reason: str) -> str:
    """Resolve Eco-Smart verifier seat uniformly across riddle, emoji, lyric, cipher, pop-culture, and niche archetypes."""
    r_kind = _riddle_kind(risk_reason)
    risk_low = str(risk_reason or "").strip().lower()
    if r_kind in ("pun", "joke") and prof.get("riddle_verifier_model"):
        return str(prof["riddle_verifier_model"])
    if risk_low.startswith("emoji_visual_puzzle:"):
        return str(prof.get("emoji_verifier_model") or _preferred_gemini_flash(prof))
    if risk_low.startswith(("lyric_translation:", "lyric_pop:")) and prof.get("lyric_verifier_model"):
        return str(prof["lyric_verifier_model"])
    if risk_low.startswith(("pop_culture_media:", "keyword:film", "keyword:sutradara", "keyword:judul")):
        return str(prof.get("pop_culture_verifier_model") or _preferred_gemini_flash(prof))
    if risk_low.startswith("cipher_decode:") and prof.get("cipher_verifier_model"):
        return str(prof["cipher_verifier_model"])
    if risk_low.startswith(("string_count_puzzle:", "trick_logic:", "niche_local_trivia:")) or risk_low == "quoted-text":
        return _preferred_gemini_flash(prof)
    return str(prof.get("verifier_model") or "claude-haiku-5-5")


def _resolve_backup_reason(
    needs_check: bool,
    *,
    alt_letter: str = "",
    secondary_reasoning: str = "",
    backup_reason: str = "",
) -> str:
    """Guarantee a concise English explanation for the backup option whenever needs_check=True."""
    if not needs_check or not alt_letter:
        return ""
    for cand in (secondary_reasoning, backup_reason):
        s = re.sub(r"\s+", " ", str(cand or "")).strip()
        if s and len(s) > 4:
            return s
    return f"Second-strongest alternative (option {alt_letter}) based on A-D comparison."


def _resolve_backup_fields(
    letter: str,
    options: dict[str, str],
    needs_check: bool,
    *,
    votes: dict[str, str] | None = None,
    primary_alt: str = "",
    model_backup: str = "",
    sec_letter: str = "",
) -> tuple[str, str, str]:
    """Resolve (alt_letter, alt_answer, alt_source), guaranteeing prominent backup option on needs_check=True."""
    clean_opts = {k: str(v or "").strip() for k, v in (options or {}).items() if k in ("A", "B", "C", "D") and str(v or "").strip()}
    win = str(letter or "").strip().upper()[:1]
    p_alt = str(primary_alt or "").strip().upper()[:1]
    if p_alt not in ("A", "B", "C", "D") or p_alt == win:
        p_alt = ""

    if not needs_check:
        alt_ans = clean_opts.get(p_alt, "") if p_alt else ""
        return p_alt, alt_ans, ""

    # 1. Dissenting model vote from votes map (e.g. "Vote G3.5")
    vote_buckets: dict[str, list[str]] = {}
    for code, raw_v in (votes or {}).items():
        v_ltr = str(raw_v or "").strip().upper().rstrip("~")[:1]
        if v_ltr in ("A", "B", "C", "D") and v_ltr != win:
            vote_buckets.setdefault(v_ltr, []).append(str(code))
    if vote_buckets:
        best_ltr, voters = max(vote_buckets.items(), key=lambda kv: (len(kv[1]), 1 if kv[0] in clean_opts else 0))
        return best_ltr, clean_opts.get(best_ltr, best_ltr), f"Vote {'+'.join(voters)}"

    # 2. Explicit second-place / model backup letter (!= winner)
    for cand_ltr, src_lbl in (
        (str(sec_letter or "").strip().upper()[:1], "Vote Pembanding"),
        (p_alt, "Option #2"),
        (str(model_backup or "").strip().upper()[:1], "AI Backup"),
    ):
        if cand_ltr in ("A", "B", "C", "D") and cand_ltr != win:
            return cand_ltr, clean_opts.get(cand_ltr, cand_ltr), src_lbl

    # 3. Deterministic fallback runner-up option from options A-D (!= winner)
    for cand_ltr in ("A", "B", "C", "D"):
        if cand_ltr != win and cand_ltr in clean_opts:
            return cand_ltr, clean_opts[cand_ltr], "Option #2"
    for cand_ltr in ("A", "B", "C", "D"):
        if cand_ltr != win:
            return cand_ltr, cand_ltr, "Option #2"
    return "", "", ""


_NEGATIVE_SCAN_TOKENS = frozenset({"none", "no", "tidak", "tidak ada", "-", "n/a", "null", "false", "tdk"})


def _extract_positive_phonetic_hits(res: dict[str, Any]) -> dict[str, str]:
    raw_scan = res.get("phonetic_hits") or res.get("phonetic_scan") or {}
    if not isinstance(raw_scan, dict):
        return {}
    out: dict[str, str] = {}
    for k, v in raw_scan.items():
        val = str(v or "").strip()
        low = val.lower()
        if not val or low in _NEGATIVE_SCAN_TOKENS or re.match(r"^(?:none|no|tidak(?:\s+ada)?)\b", low):
            continue
        out[str(k or "").strip().upper()[:1]] = val
    return out


def _collect_bidirectional_pun_ctx(
    results_list: list[dict[str, Any]],
    wordplay_seeds: dict[str, Any] | None = None,
) -> tuple[list[str], list[str], dict[str, str]]:
    """Collect deduplicated (en_idioms, trait_id_synonyms, option_en_map) across seats & seeds."""
    idioms: list[str] = []
    traits: list[str] = []
    opt_en: dict[str, str] = {}
    seen_i: set[str] = set()
    seen_t: set[str] = set()
    for res in results_list:
        for raw in list(res.get("idioms") or res.get("en_idioms") or res.get("idiom_variants") or []):
            s = str(raw or "").strip()
            if s and s.lower() not in seen_i:
                seen_i.add(s.lower())
                idioms.append(s)
        for raw_t in list(res.get("trait_id_synonyms") or []):
            st = str(raw_t or "").strip()
            if st and st.lower() not in seen_t:
                seen_t.add(st.lower())
                traits.append(st)
        raw_map = res.get("option_en_map")
        if isinstance(raw_map, dict):
            for k in ("A", "B", "C", "D"):
                v = str(raw_map.get(k) or "").strip()
                if v and k not in opt_en:
                    opt_en[k] = v
    if isinstance(wordplay_seeds, dict):
        for raw in list(wordplay_seeds.get("en_idioms") or []):
            s = str(raw or "").strip()
            if s and s.lower() not in seen_i:
                seen_i.add(s.lower())
                idioms.append(s)
        for raw_t in list(wordplay_seeds.get("trait_id_synonyms") or []) + list(wordplay_seeds.get("slang_roots") or []):
            st = str(raw_t or "").strip()
            if st and st.lower() not in seen_t:
                seen_t.add(st.lower())
                traits.append(st)
    return idioms, traits, opt_en


def _log_pun_scan(
    alias: str,
    res: dict[str, Any],
    card_options: dict[str, str] | None = None,
    extra_idioms: list[str] | None = None,
) -> None:
    """Emit a compact 1-line debug trace of idioms and merged deterministic phonetic hits."""
    idioms = list(res.get("idioms") or res.get("en_idioms") or res.get("idiom_variants") or [])
    hits = _extract_positive_phonetic_hits(res)
    if card_options:
        merged_idioms, traits, opt_en = _collect_bidirectional_pun_ctx([res])
        for ex in (extra_idioms or []):
            s_ex = str(ex or "").strip()
            if s_ex and s_ex not in merged_idioms:
                merged_idioms.append(s_ex)
        if merged_idioms or (opt_en and traits):
            auto_hits = scan_phonetic_puns(
                merged_idioms,
                card_options,
                min_score=0.84,
                option_en_map=opt_en or None,
                trait_id_synonyms=traits or None,
            )
            for ltr_a, info_a in auto_hits.items():
                if ltr_a not in hits:
                    hits[ltr_a] = f"{info_a.get('token', '')}~{info_a.get('option_part', '')} ({float(info_a.get('score') or 0):.2f})"
    print(f"[PUN-SCAN {alias}] idioms={idioms} hits={hits}", flush=True)


def _phonetic_scan_matches_letter(res: dict[str, Any]) -> bool:
    """Return True when phonetic_hits/phonetic_scan explicitly marks a sound-alike/pun match for the chosen letter."""
    ltr = str(res.get("letter") or "").strip().upper()[:1]
    if ltr not in ("A", "B", "C", "D"):
        return False
    return ltr in _extract_positive_phonetic_hits(res)


_EPISTEMIC_TIER_RANK: dict[str, int] = {
    "LOW_GUESS": 1,
    "MODERATE_UNCERTAIN": 2,
    "HIGH_LOGIC": 3,
    "VERIFIED_FACT": 4,
}


def _compute_auto_phonetic_pun(
    results_list: list[dict[str, Any]],
    card_options: dict[str, str],
    min_ratio: float = 0.85,
    extra_idioms: list[str] | None = None,
) -> dict[str, dict[str, Any]]:
    """Run bilingual English-to-Indonesian phonetic matching over model-emitted en_idioms."""
    if (not results_list and not extra_idioms) or not card_options:
        return {}
    all_idioms, trait_syns, opt_en_map = _collect_bidirectional_pun_ctx(results_list)
    seen: set[str] = {i.lower() for i in all_idioms}
    for raw_idiom in (extra_idioms or []):
        txt = str(raw_idiom or "").strip()
        low = txt.lower()
        if txt and low not in seen:
            seen.add(low)
            all_idioms.append(txt)
    if (not all_idioms) and not (opt_en_map and trait_syns):
        return {}
    auto_scored = find_bilingual_phonetic_pun_scored(all_idioms, card_options, min_ratio=min_ratio)
    cross_hits = scan_phonetic_puns(
        all_idioms,
        card_options,
        min_score=max(0.84, min_ratio - 0.01),
        option_en_map=opt_en_map or None,
        trait_id_synonyms=trait_syns or None,
    )
    for ltr, info in cross_hits.items():
        sc = float(info.get("score") or 0.0)
        prev = auto_scored.get(ltr)
        if prev is None or sc > float(prev.get("score") or 0.0):
            auto_scored[ltr] = {
                "score": sc,
                "idiom": str(info.get("idiom") or ""),
                "token": str(info.get("token") or ""),
                "option_part": str(info.get("option_part") or ""),
                "opt_word": str(info.get("option_part") or ""),
                "en_word": str(info.get("token") or ""),
                "phon": str(info.get("option_part") or info.get("token") or ""),
                "match_type": str(info.get("match_type") or "near_phonetic"),
                "desc": f"{info.get('token', '')}~{info.get('option_part', '')} ({sc:.2f}, {info.get('match_type', '')})",
            }
    # Demote English-only substring echoes: a verbatim EN token matching the option word
    # (no Indonesian phonetic mutation) must not earn a decisive 1.00 boost on Indonesian riddles.
    for _ltr_d, _info_d in auto_scored.items():
        _en_w = str(_info_d.get("en_word") or _info_d.get("token") or "").strip().lower()
        _opt_w = str(_info_d.get("opt_word") or _info_d.get("option_part") or "").strip().lower()
        if _en_w and _opt_w and _en_w == _opt_w and float(_info_d.get("score") or 0.0) > 0.82:
            _info_d["score"] = 0.82
            _info_d["match_type"] = "english_substring_demoted"
            _info_d["desc"] = f"{_opt_w}~'{_en_w}' (0.82, english_substring_demoted)"
    if auto_scored:
        print(
            f"[PUN-PHONETIC-AUTO] { {ltr: info['desc'] for ltr, info in auto_scored.items()} }",
            flush=True,
        )
    return auto_scored


@dataclass
class PreSolveResult:
    """Result of Phase-1 Question-Only speculative pre-solving before options A-D appear."""

    question_key: str
    question_text: str
    profile_key: str
    status: str = "PREDICTED"
    canonical_answer: str = ""
    aliases: list[str] = field(default_factory=list)
    reasoning: str = ""
    confidence_tier: str = "HIGH_LOGIC"
    question_type: str = "FACTUAL"
    option_dependent: bool = False
    en_idioms: list[str] = field(default_factory=list)
    risk_reason: str = "standard"
    is_risky: bool = False
    model: str = ""
    decision: str = "ECO-SOLO"
    confidence_pct: int = 85
    confidence_detail: str = ""
    needs_check: bool = False
    votes: dict[str, str] = field(default_factory=dict)
    votes_str: str = ""
    consensus_count: int = 0
    thoughts: int = 0
    llm_ms: int = 0
    search_used: bool = False
    json_fallback: bool = False
    wordplay_seeds: dict[str, Any] = field(default_factory=dict)
    visual_cue: str = ""
    created_at: float = field(default_factory=time.time)


@dataclass
class _InFlightHandle:
    """Cancellable in-flight request handle tagged with spectator/active scope."""

    req_id: int
    is_spectator: bool = False
    cancel_event: threading.Event = field(default_factory=threading.Event)
    _child_lock: threading.Lock = field(default_factory=threading.Lock)
    _child_events: list[threading.Event] = field(default_factory=list)
    _child_progs: list[CallProgress] = field(default_factory=list)

    def register_seat(self, child_ev: threading.Event, prog: CallProgress | None = None) -> None:
        with self._child_lock:
            self._child_events.append(child_ev)
            if prog is not None:
                self._child_progs.append(prog)
            if self.cancel_event.is_set():
                child_ev.set()
                if prog is not None:
                    prog.abort_stream()

    def cancel_all(self) -> None:
        self.cancel_event.set()
        with self._child_lock:
            for ev in self._child_events:
                ev.set()
            for prog in self._child_progs:
                prog.abort_stream()


@dataclass
class _PreSolveCacheEntry:
    """Thread-safe TTL entry holding in-flight Future, cancellation signals, and PreSolveResult."""

    question_key: str
    profile_key: str
    created_at: float
    normalized_question: str = ""
    is_spectator: bool = False
    cancel_event: threading.Event = field(default_factory=threading.Event)
    phase2_arrived: threading.Event = field(default_factory=threading.Event)
    future: Future[PreSolveResult] | None = None
    result: PreSolveResult | None = None
    wordplay_seeds: dict[str, Any] = field(default_factory=dict)
    is_seed_job: bool = False
    is_vision_job: bool = False
    _child_lock: threading.Lock = field(default_factory=threading.Lock)
    _child_events: list[threading.Event] = field(default_factory=list)
    _child_progs: list[CallProgress] = field(default_factory=list)

    def register_seat(self, child_ev: threading.Event, prog: CallProgress | None = None) -> None:
        with self._child_lock:
            self._child_events.append(child_ev)
            if prog is not None:
                self._child_progs.append(prog)
            if self.cancel_event.is_set():
                child_ev.set()
                if prog is not None:
                    prog.abort_stream()

    def cancel_all(self) -> None:
        self.cancel_event.set()
        with self._child_lock:
            for ev in self._child_events:
                ev.set()
            for prog in self._child_progs:
                prog.abort_stream()
        if self.future is not None and not self.future.done():
            self.future.cancel()


@dataclass
class MatchResult:
    """Outcome of deterministic Phase-2 matching against revealed options A-D."""

    matched: bool
    letter: str = ""
    option_text: str = ""
    top_score: float = 0.0
    second_score: float = 0.0
    matched_via: str = ""
    reason: str = ""
    scores: dict[str, float] = field(default_factory=dict)


def normalize_question_for_match(question_text: str) -> str:
    """Aggressively normalize OCR question text (strip timer digits, ready/spectator banners, numbering, punct)."""
    cleaned = strip_card_boilerplate(question_text or "") or strip_ready_phase_lines(question_text or "")
    cleaned = strip_spectator_banner_text(cleaned)
    cleaned = re.sub(r"\bdetik\s+tersisa\b(?:\s*\d{1,2})?", " ", cleaned, flags=re.I)
    cleaned = re.sub(r"\bsoal\s*\d+\s*/\s*\d+\b", " ", cleaned, flags=re.I)
    cleaned = re.sub(r"\bhanya\s+pemain\s+aktif[^.\n]*", " ", cleaned, flags=re.I)
    cleaned = re.sub(
        r"\s*(?:siap[\s-]*siap|bersiap[\s-]*siap|get\s*ready|menunggu\s+pilihan)[!.\u2026\s]*$",
        "",
        cleaned,
        flags=re.I,
    )
    for _ in range(3):
        nxt = re.sub(
            r"^(?:q\s*[:\-]?\s*|soal\s*\d+\s*/\s*\d+\s*[:\-]?\s*|\d{1,2}[\.\)\:\-]\s+)+",
            "",
            cleaned.strip(),
            flags=re.I,
        )
        nxt = re.sub(r"^\d{1,2}\s+(?=[A-Z\u00C0-\u00DF])", "", nxt.strip())
        if nxt == cleaned:
            break
        cleaned = nxt
    cleaned = unicodedata.normalize("NFKC", cleaned).lower()
    cleaned = re.sub(r"[^\w]+", " ", cleaned).strip()
    return re.sub(r"\s+", " ", cleaned)


def token_containment(norm_a: str, norm_b: str) -> float:
    """Compute token subset containment |A&B| / min(|A|,|B|) when min(|A|,|B|) >= 3."""
    tok_a = set((norm_a or "").split())
    tok_b = set((norm_b or "").split())
    min_len = min(len(tok_a), len(tok_b))
    if min_len < 3:
        return 0.0
    return len(tok_a & tok_b) / float(min_len)


def question_similarity(norm_a: str, norm_b: str) -> float:
    """Compute OCR-tolerant similarity in [0.0, 1.0] using combined SequenceMatcher/Jaccard and containment."""
    a = (norm_a or "").strip()
    b = (norm_b or "").strip()
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    nums_a = re.findall(r"\d+", a)
    nums_b = re.findall(r"\d+", b)
    if nums_a and nums_b and nums_a != nums_b:
        return 0.0
    seq = SequenceMatcher(None, a, b).ratio()
    tok_a = set(a.split())
    tok_b = set(b.split())
    jaccard = (len(tok_a & tok_b) / float(len(tok_a | tok_b))) if (tok_a or tok_b) else 0.0
    combined = 0.65 * seq + 0.35 * jaccard
    contain = token_containment(a, b)
    if contain >= 0.85:
        return max(combined, contain)
    return combined


def normalize_question_key(question_text: str) -> str:
    """Compute stable hash key from aggressively normalized Block-1 question text."""
    cleaned = normalize_question_for_match(question_text)
    if not cleaned:
        return ""
    return hashlib.sha256(cleaned.encode("utf-8")).hexdigest()[:16]


_LEADING_ARTICLES = ("the", "a", "an", "sebuah", "seorang", "sang", "para", "si")
_ORDINAL_WORDS: dict[str, int] = {
    "pertama": 1,
    "kesatu": 1,
    "first": 1,
    "kedua": 2,
    "second": 2,
    "ketiga": 3,
    "third": 3,
    "keempat": 4,
    "fourth": 4,
    "kelima": 5,
    "fifth": 5,
    "keenam": 6,
    "sixth": 6,
    "ketujuh": 7,
    "seventh": 7,
    "kedelapan": 8,
    "eighth": 8,
    "kesembilan": 9,
    "ninth": 9,
    "kesepuluh": 10,
    "tenth": 10,
    "kesebelas": 11,
    "eleventh": 11,
    "keduabelas": 12,
    "twelfth": 12,
}
_CARDINAL_ONES: dict[str, int] = {
    "nol": 0,
    "zero": 0,
    "satu": 1,
    "one": 1,
    "dua": 2,
    "two": 2,
    "tiga": 3,
    "three": 3,
    "empat": 4,
    "four": 4,
    "lima": 5,
    "five": 5,
    "enam": 6,
    "six": 6,
    "tujuh": 7,
    "seven": 7,
    "delapan": 8,
    "eight": 8,
    "sembilan": 9,
    "nine": 9,
    "sepuluh": 10,
    "ten": 10,
    "sebelas": 11,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "seratus": 100,
    "hundred": 100,
    "seribu": 1000,
    "sejuta": 1000000,
}
_CARDINAL_TENS: dict[str, int] = {
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
}
_NUM_SCALE_WORDS: dict[str, int] = {
    "ribu": 1000,
    "rb": 1000,
    "thousand": 1000,
    "juta": 1000000,
    "jt": 1000000,
    "million": 1000000,
}


def _canonical_num_token(tok: str, mult: int = 1) -> str:
    s = tok.strip()
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,0+)?", s):
        val = float(s.split(",")[0].replace(".", "")) * mult
    elif re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.0+)?", s):
        val = float(s.split(".")[0].replace(",", "")) * mult
    else:
        s_clean = s.replace(",", ".") if ("," in s and "." not in s) else s.replace(",", "")
        try:
            val = float(s_clean) * mult
        except ValueError:
            return s.lstrip("0") or "0"
    if abs(val - round(val)) < 1e-9:
        return str(int(round(val)))
    return f"{val:.6f}".rstrip("0").rstrip(".")


def _parse_spelled_number(text: str) -> tuple[str, str] | None:
    """Parse purely spelled Indonesian/English cardinals or ordinals into (num_str, tag)."""
    t = re.sub(r"[\s-]+", " ", (text or "").lower()).strip()
    if not t:
        return None
    if t in _ORDINAL_WORDS:
        return str(_ORDINAL_WORDS[t]), "ord"
    m_ke = re.fullmatch(r"ke\s*(\d+)", t)
    if m_ke:
        return _canonical_num_token(m_ke.group(1)), "ord"
    m_en_ord = re.fullmatch(r"(\d+)(?:st|nd|rd|th)", t)
    if m_en_ord:
        return _canonical_num_token(m_en_ord.group(1)), "ord"
    if t in _CARDINAL_ONES:
        return str(_CARDINAL_ONES[t]), ""
    if t in _CARDINAL_TENS:
        return str(_CARDINAL_TENS[t]), ""
    parts = t.split()
    if len(parts) == 2 and parts[1] == "belas" and parts[0] in _CARDINAL_ONES and 1 <= _CARDINAL_ONES[parts[0]] <= 9:
        return str(10 + _CARDINAL_ONES[parts[0]]), ""
    if len(parts) == 2 and parts[1] == "puluh" and parts[0] in _CARDINAL_ONES and 2 <= _CARDINAL_ONES[parts[0]] <= 9:
        return str(10 * _CARDINAL_ONES[parts[0]]), ""
    if (
        len(parts) == 3
        and parts[1] == "puluh"
        and parts[0] in _CARDINAL_ONES
        and parts[2] in _CARDINAL_ONES
        and 2 <= _CARDINAL_ONES[parts[0]] <= 9
        and 1 <= _CARDINAL_ONES[parts[2]] <= 9
    ):
        return str(10 * _CARDINAL_ONES[parts[0]] + _CARDINAL_ONES[parts[2]]), ""
    if len(parts) == 2 and parts[0] in _CARDINAL_TENS and parts[1] in _CARDINAL_ONES and 1 <= _CARDINAL_ONES[parts[1]] <= 9:
        return str(_CARDINAL_TENS[parts[0]] + _CARDINAL_ONES[parts[1]]), ""
    return None


def _extract_norm_forms(raw: str) -> dict[str, Any]:
    """Normalize surface option/answer into comparable text, numeric set, and unit-tagged quantity."""
    s = unicodedata.normalize("NFKC", str(raw or "")).strip().lower()
    if not s:
        return {"norm": "", "no_art": "", "nums": (), "qty": None}

    s = s.replace("º", "°")
    s_work = re.sub(r"(\d)\s*(?:°|derajat|degrees?|deg)\b", r"\1 derajat", s)
    s_work = re.sub(r"(\d)\s*°", r"\1 derajat", s_work)
    s_work = re.sub(r"(\d)\s*(?:%|persen|percent)\b", r"\1 %", s_work)
    s_work = re.sub(r"(\d)\s*%", r"\1 %", s_work)

    has_currency = bool(re.match(r"^(?:rp\.?|idr|\$|usd|eur)\s*\d", s_work))
    s_nocur = re.sub(r"\b(?:rp\.?|idr|usd|eur)\s*", "", s_work).replace("$", "").strip()

    # Check if the entire string represents an unambiguous numeric / currency / single-unit value
    qty: tuple[str, str] | None = None
    spelled = _parse_spelled_number(re.sub(r"[^\w\s-]", " ", s_nocur))
    if spelled is not None:
        qty = spelled
    else:
        m_cur_num = re.fullmatch(
            r"(\d+(?:[.,]\d+)*)\s*(ribu|rb|thousand|juta|jt|million)?(?:\s*([a-z%°]{1,20}))?",
            s_nocur.strip(" .,:;"),
        )
        if m_cur_num:
            raw_num = m_cur_num.group(1)
            scale_tok = m_cur_num.group(2) or ""
            unit_tok = (m_cur_num.group(3) or "").strip()
            unit_aliases = {
                "kilometer": "km",
                "meter": "m",
                "sentimeter": "cm",
                "centimeter": "cm",
                "kilogram": "kg",
                "gram": "g",
                "persen": "pct",
                "%": "pct",
                "derajat": "deg",
                "°": "deg",
                "detik": "detik",
                "s": "detik",
                "menit": "menit",
                "jam": "jam",
            }
            unit_tok = unit_aliases.get(unit_tok, unit_tok)
            mult = _NUM_SCALE_WORDS.get(scale_tok, 1)
            num_core = _canonical_num_token(raw_num, mult=mult)
            if has_currency and not unit_tok:
                qty = (num_core, "currency")
            else:
                qty = (num_core, unit_tok)

    # Extract all normalized numbers inside the expression to block near-miss numeric conflicts
    nums: list[str] = []
    if qty is not None:
        nums.append(qty[0])
    else:
        for m_n in re.finditer(r"(\d+(?:[.,]\d+)*)(?:\s*(ribu|rb|thousand|juta|jt|million))?", s_nocur):
            mult_i = _NUM_SCALE_WORDS.get(m_n.group(2) or "", 1)
            nums.append(_canonical_num_token(m_n.group(1), mult=mult_i))
        for tok in re.findall(r"[a-z]+", s_nocur):
            if tok in _ORDINAL_WORDS:
                nums.append(str(_ORDINAL_WORDS[tok]))

    # Canonical plain text normalization (join punctuation cleanly without breaking thousand groupings)
    txt_norm = re.sub(r"(\d)\s*%\b", r"\1 persen", s_nocur)
    txt_norm = re.sub(r"(\d)\s*derajat\b", r"\1 derajat", txt_norm)
    txt_norm = re.sub(r"(?<=\d)[.,](?=\d{3}\b)", "", txt_norm)
    txt_norm = re.sub(r"[^\w\s]", " ", txt_norm)
    txt_norm = re.sub(r"\s+", " ", txt_norm).strip()

    tokens = txt_norm.split()
    while tokens and tokens[0] in _LEADING_ARTICLES and len(tokens) > 1:
        tokens = tokens[1:]
    no_art = " ".join(tokens)

    return {
        "norm": txt_norm,
        "no_art": no_art,
        "nums": tuple(nums),
        "qty": qty,
    }


def _qty_compatible(q1: tuple[str, str] | None, q2: tuple[str, str] | None) -> bool:
    """Return True when two extracted quantities match in value and have non-conflicting units."""
    if q1 is None or q2 is None:
        return False
    val1, u1 = q1
    val2, u2 = q2
    if val1 != val2:
        return False
    if u1 == u2:
        return True
    if u1 == "" or u2 == "":
        # Bare integers can bridge to currency, ordinal, angle, or a single unit term cleanly
        return True
    return False


def _score_candidate_vs_option(cand: str, opt: str) -> float:
    """Score similarity in [0.0, 1.0], returning 1.00 strictly on unambiguous normalized equality."""
    fc = _extract_norm_forms(cand)
    fo = _extract_norm_forms(opt)
    if not fc["norm"] or not fo["norm"]:
        return 0.0
    if fc["qty"] is not None and fo["qty"] is not None:
        v1_s, u1 = fc["qty"]
        v2_s, u2 = fo["qty"]
        if u1 == u2 or u1 == "" or u2 == "":
            try:
                if abs(float(v1_s) - float(v2_s)) <= 1e-6:
                    return 1.00
                return 0.00
            except ValueError:
                pass
        return 0.00
    if fc["norm"] == fo["norm"] or (fc["no_art"] and fc["no_art"] == fo["no_art"]):
        return 1.00
    if _qty_compatible(fc["qty"], fo["qty"]):
        return 1.00
    if fc["nums"] and fo["nums"] and fc["nums"] != fo["nums"]:
        return min(0.45, SequenceMatcher(None, fc["no_art"], fo["no_art"]).ratio())
    sim = SequenceMatcher(None, fc["no_art"], fo["no_art"]).ratio()
    fold_c = fc["no_art"].replace("q", "g").replace("rn", "m")
    fold_o = fo["no_art"].replace("q", "g").replace("rn", "m")
    fold_c = re.sub(r"(?<=[a-z])[1|l](?=[a-z])", "i", fold_c)
    fold_o = re.sub(r"(?<=[a-z])[1|l](?=[a-z])", "i", fold_o)
    fold_c = re.sub(r"(?<=[a-z])0(?=[a-z])", "o", fold_c)
    fold_o = re.sub(r"(?<=[a-z])0(?=[a-z])", "o", fold_o)
    conf_sim = SequenceMatcher(None, fold_c, fold_o).ratio()
    return min(0.99, max(sim, min(0.95, conf_sim)))


def _presolve_answers_equivalent(res_a: dict[str, Any], res_b: dict[str, Any]) -> bool:
    """Return True when two Phase-1 pre-solve results express the same canonical answer."""
    if bool(res_a.get("option_dependent")) != bool(res_b.get("option_dependent")):
        return False
    if bool(res_a.get("option_dependent")) and bool(res_b.get("option_dependent")):
        return True
    cands_a = [str(res_a.get("canonical_answer") or "").strip(), *(res_a.get("aliases") or [])]
    cands_b = [str(res_b.get("canonical_answer") or "").strip(), *(res_b.get("aliases") or [])]
    cands_a = [c for c in cands_a if c]
    cands_b = [c for c in cands_b if c]
    for ca in cands_a:
        for cb in cands_b:
            if _score_candidate_vs_option(ca, cb) >= 1.00:
                return True
    return False


_CONTENT_STOPWORDS = frozenset(
    {
        "yang",
        "dan",
        "di",
        "ke",
        "dari",
        "untuk",
        "pada",
        "adalah",
        "dengan",
        "ini",
        "itu",
        "atau",
        "dalam",
        "sebagai",
        "the",
        "a",
        "an",
        "of",
        "in",
        "on",
        "to",
        "for",
        "and",
        "or",
        "is",
    }
)


def _distinctive_content_tokens(text: str) -> set[str]:
    """Extract distinctive normalized content words/numbers, excluding common articles and glue words."""
    norm = _extract_norm_forms(text)["norm"]
    out: set[str] = set()
    for tok in norm.split():
        if tok in _CONTENT_STOPWORDS:
            continue
        if len(tok) >= 2 or tok.isdigit():
            out.add(tok)
    return out


def _score_token_overlap(cand: str, opt: str) -> float:
    """Compute secondary distinctive-content-token Dice score with strict numeric-conflict blocking."""
    fc = _extract_norm_forms(cand)
    fo = _extract_norm_forms(opt)
    if fc["nums"] and fo["nums"] and fc["nums"] != fo["nums"]:
        return 0.0
    tc = _distinctive_content_tokens(cand)
    to = _distinctive_content_tokens(opt)
    if not tc or not to:
        return 0.0
    common = tc & to
    if not common:
        return 0.0
    if len(common) == 1 and not (len(tc) == 1 and len(to) <= 2):
        return min(0.55, (2.0 * len(common)) / float(len(tc) + len(to)))
    return min(0.99, (2.0 * len(common)) / float(len(tc) + len(to)))


def match_presolve_to_options(
    presolve: PreSolveResult,
    options: dict[str, str],
) -> MatchResult:
    """Deterministically map Phase-1 PreSolveResult onto clean revealed options A-D."""
    risk_low = str(presolve.risk_reason or "").strip().lower()
    if presolve.status != "PREDICTED":
        return MatchResult(matched=False, reason=f"status:{presolve.status.lower()}")
    if presolve.option_dependent:
        return MatchResult(matched=False, reason="option_dependent")
    if presolve.confidence_tier not in ("VERIFIED_FACT", "HIGH_LOGIC"):
        return MatchResult(matched=False, reason=f"low_tier:{presolve.confidence_tier}")
    rk = _riddle_kind(risk_low)
    is_standalone_joke = (rk == "joke")
    if rk in ("pun", "state") or (presolve.question_type == "PUN_JOKE_AMBIGUOUS" and not is_standalone_joke):
        return MatchResult(matched=False, reason="riddle_or_ambiguous")

    clean_opts: dict[str, str] = {}
    for ltr in ("A", "B", "C", "D"):
        val = str((options or {}).get(ltr) or "").strip()
        if not val:
            return MatchResult(matched=False, reason="incomplete_ocr_options")
        clean_opts[ltr] = val

    cands: list[str] = []
    seen_c: set[str] = set()
    for raw_c in [presolve.canonical_answer, *(presolve.aliases or [])]:
        c_txt = str(raw_c or "").strip()
        c_low = c_txt.lower()
        if c_txt and c_low not in seen_c:
            seen_c.add(c_low)
            cands.append(c_txt)
    if not cands:
        return MatchResult(matched=False, reason="empty_canonical_answer")

    scores: dict[str, float] = {
        ltr: max(_score_candidate_vs_option(cand, opt_val) for cand in cands)
        for ltr, opt_val in clean_opts.items()
    }
    exact_hits = [ltr for ltr in ("A", "B", "C", "D") if scores[ltr] >= 1.00]
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    top_ltr, top_score = ranked[0]
    second_score = ranked[1][1]

    # Unique value-token match: crisp standalone numeric/short token appearing as a
    # whole token in EXACTLY ONE option (0 matches in the other three) wins.
    def _norm_value_token(tok: str) -> str:
        return tok.strip().lower().replace(",", ".")
    for cand in cands:
        cand_txt = str(cand or "").strip()
        if not re.fullmatch(r"[+-]?\d+(?:[.,]\d+)?|[A-Za-z0-9]{1,6}", cand_txt):
            continue
        # Crisp tokens only: pure numeric, or a single short alphanumeric token.
        if not re.fullmatch(r"[+-]?\d+(?:[.,]\d+)?", cand_txt) and (
            " " in cand_txt or len(cand_txt) > 6 or cand_txt.isdigit() is False and not any(c.isdigit() for c in cand_txt)
        ):
            # Short value tokens must contain a digit (or be pure numeric above).
            if not any(c.isdigit() for c in cand_txt):
                continue
        tok_norm = _norm_value_token(cand_txt)
        hits: list[str] = []
        for ltr in ("A", "B", "C", "D"):
            opt_tokens = {_norm_value_token(t) for t in re.findall(r"[+-]?\d+(?:[.,]\d+)?|[A-Za-z0-9]+", clean_opts[ltr])}
            if tok_norm in opt_tokens:
                hits.append(ltr)
        if len(hits) == 1:
            win_ltr = hits[0]
            return MatchResult(
                matched=True,
                letter=win_ltr,
                option_text=clean_opts[win_ltr],
                top_score=1.0,
                second_score=second_score,
                matched_via="unique_value",
                reason="unique_value",
                scores=scores,
            )
    if len(exact_hits) == 1:
        win_ltr = exact_hits[0]
        return MatchResult(
            matched=True,
            letter=win_ltr,
            option_text=clean_opts[win_ltr],
            top_score=scores[win_ltr],
            second_score=second_score,
            matched_via="exact",
            reason="exact_unique",
            scores=scores,
        )
    if len(exact_hits) > 1:
        return MatchResult(
            matched=False,
            top_score=top_score,
            second_score=second_score,
            reason="riddle_or_ambiguous" if is_standalone_joke else "tie_exact",
            scores=scores,
        )
    min_fuzzy = 0.90 if is_standalone_joke else 0.84
    min_margin = 0.25 if is_standalone_joke else 0.15
    if top_score >= min_fuzzy and (top_score - second_score) >= min_margin:
        return MatchResult(
            matched=True,
            letter=top_ltr,
            option_text=clean_opts[top_ltr],
            top_score=top_score,
            second_score=second_score,
            matched_via="fuzzy",
            reason="fuzzy_margin",
            scores=scores,
        )
    if is_standalone_joke:
        return MatchResult(
            matched=False,
            top_score=top_score,
            second_score=second_score,
            reason="riddle_or_ambiguous",
            scores=scores,
        )

    tok_scores: dict[str, float] = {
        ltr: max(_score_token_overlap(cand, opt_val) for cand in cands)
        for ltr, opt_val in clean_opts.items()
    }
    tok_ranked = sorted(tok_scores.items(), key=lambda kv: (-kv[1], kv[0]))
    tok_top_ltr, tok_top_score = tok_ranked[0]
    tok_second_score = tok_ranked[1][1]
    if tok_top_score >= 0.65 and (tok_top_score - tok_second_score) >= 0.28:
        return MatchResult(
            matched=True,
            letter=tok_top_ltr,
            option_text=clean_opts[tok_top_ltr],
            top_score=tok_top_score,
            second_score=tok_second_score,
            matched_via="token",
            reason="token_margin",
            scores=tok_scores,
        )

    reason = "low_score" if top_score < 0.84 else "narrow_margin"
    return MatchResult(
        matched=False,
        top_score=top_score,
        second_score=second_score,
        reason=reason,
        scores=scores,
    )


_ARITHMETIC_OP_RE = re.compile(r"\d\s*(?:\+|-|÷|×|\*|/|x|:)\s*\d", re.I)


def has_arithmetic_operator(text: str) -> bool:
    """True when text contains a digit-operator-digit arithmetic expression."""
    return bool(_ARITHMETIC_OP_RE.search(str(text or "")))


def _is_arithmetic_question(question_type: str, risk_reason: str, question: str) -> bool:
    qt = str(question_type or "").strip().upper()
    risk_low = str(risk_reason or "").strip().lower()
    if qt in ("MATH_LOGIC", "LOGIC_NUMERICAL_REASONING"):
        return True
    if risk_low.startswith(("math_word:", "logic_numerical", "math_logic")):
        return True
    return False


def _norm_math_number_token(tok: str) -> float | None:
    """Normalize an ID/EN numeric token (dot thousands / comma decimal) to a float."""
    try:
        from .math_solver import _parse_id_number

        return _parse_id_number(tok)
    except Exception:
        try:
            return float(re.sub(r"[^0-9.,-]", "", tok or "").replace(".", "").replace(",", ".")) if False else float(tok)
        except (TypeError, ValueError):
            return None


def _clamp_presolve_reason(text: str) -> str:
    """Clamp a presolve reason to one clean sentence (<=140 chars) for display."""
    raw = re.sub(r"\s+", " ", str(text or "")).strip()
    if not raw:
        return ""
    m_first = re.match(r"^[^.!?]+[.!?]?\s*", raw)
    first = (m_first.group(0).strip() if m_first else raw)
    if len(first) <= 140:
        return first
    cut = first[:140]
    last_space = cut.rfind(" ")
    return (cut[:last_space] if last_space > 80 else cut).strip()


def _strip_contradictory_reason_tail(reasoning: str) -> str:
    """Remove trailing fallback clauses that contradict a reconciled math letter."""
    txt = str(reasoning or "").strip()
    txt = re.sub(
        r"(?:\s*atau\s+[^.,;]*\bopsi\s+[A-D]\b|\s*\(\s*catatan\s*:[^)]*\)|\s*\(\s*opsi terdekat[^)]*\))\s*$",
        "",
        txt,
        flags=re.I,
    )
    return txt.rstrip(" ,;").strip()


def _derive_math_value_from_reason(reasoning: str) -> str | None:
    """Extract the final computed value or ordered digit sequence stated in a math reason string."""
    txt = str(reasoning or "")
    if not txt:
        return None
    # Ordered digits: first/second/third/last digit statements.
    _pos_pats = (
        ("first", r"(?:pertama|first)\D{0,24}?(\d)"),
        ("second", r"(?:kedua|second)\D{0,24}?(\d)"),
        ("third", r"(?:ketiga|third)\D{0,24}?(\d)"),
        ("last", r"(?:terakhir|last)\D{0,24}?(\d)"),
    )
    _seq: list[str] = []
    for _label, _pat in _pos_pats:
        _m = re.search(_pat, txt, re.I)
        if _m:
            _seq.append(_m.group(1))
    if len(_seq) >= 3:
        return "".join(_seq)
    # Final number after a result marker (=, jadi, hasilnya, equals, hasil).
    _marker = None
    for _cand in re.finditer(r"(?:hasil akhir|kodenya|kode|total|jadi|menjadi|adalah|hasilnya|equals|hasil\b|->|=)", txt, re.I):
        _marker = _cand
    if _marker is not None:
        _tail = txt[_marker.end() :]
        _nums = re.findall(r"-?\d{1,3}(?:\.\d{3})+(?:,\d+)?|-?\d+(?:[.,]\d+)?", _tail)
        if _nums:
            return _nums[0]
    return None


def _math_consistency_fix(result: dict[str, Any], options: dict[str, str]) -> str | None:
    """Correct result letter when its reason computes a value uniquely matching another option.

    Returns the derived value string when a correction was applied, else None.
    """
    reasoning = str(result.get("reasoning") or "")
    # Arithmetic-slip validation: "<N> dikurangi/turun <K> ... menjadi <M>" with M != N-K must never pass clean.
    _slip_m = re.search(
        r"(-?\d+(?:[.,]\d+)?)\s*(?:dikurangi|kurang|turun)\s*(-?\d+(?:[.,]\d+)?)\b[^.]{0,30}?(?:menjadi|jadi|=)\s*(-?\d+(?:[.,]\d+)?)",
        reasoning,
        re.I,
    )
    if _slip_m:
        _nv = _norm_math_number_token(_slip_m.group(1))
        _kv = _norm_math_number_token(_slip_m.group(2))
        _mv = _norm_math_number_token(_slip_m.group(3))
        if None not in (_nv, _kv, _mv) and abs(_mv - (_nv - _kv)) > 1e-9:
            _correct_v = _nv - _kv
            _chits = []
            for _ltr_s in ("A", "B", "C", "D"):
                _ovals = re.findall(r"-?\d{1,3}(?:\.\d{3})+(?:,\d+)?|-?\d+(?:[.,]\d+)?", str((options or {}).get(_ltr_s) or ""))
                _onums = [_norm_math_number_token(_t) for _t in _ovals]
                if any(_on is not None and abs(_on - _correct_v) < 1e-9 for _on in _onums):
                    _chits.append(_ltr_s)
            _sold = str(result.get("letter") or "").strip().upper()[:1]
            if len(_chits) == 1 and _chits[0] != _sold:
                _derived_s = str(int(round(_correct_v))) if abs(_correct_v - round(_correct_v)) < 1e-9 else ("%g" % _correct_v)
                print(f"[MATH-CONSISTENCY-FIX] {_sold} -> {_chits[0]} (derived='{_derived_s}' from reason)", flush=True)
                result["letter"] = _chits[0]
                result["reasoning"] = _strip_contradictory_reason_tail(str(result.get("reasoning") or ""))
                result["text"] = str((options or {}).get(_chits[0]) or result.get("text") or "").strip()
                result["answer"] = f"{_chits[0]}. {result['text']}" if result["text"] else _chits[0]
                return _derived_s
            result["_math_slip"] = True
    derived = _derive_math_value_from_reason(reasoning)
    if not derived:
        return None
    derived_val = _norm_math_number_token(derived)
    if derived_val is None:
        # Digit-sequence form: compare as digit strings when options are plain digit codes.
        deriv_digits = re.sub(r"\D", "", derived)
        hits = [
            ltr for ltr in ("A", "B", "C", "D")
            if re.sub(r"\D", "", str((options or {}).get(ltr) or "")) == deriv_digits and deriv_digits
        ]
        if len(hits) != 1:
            return None
        target = hits[0]
    else:
        hits = []
        for ltr in ("A", "B", "C", "D"):
            opt_val = str((options or {}).get(ltr) or "").strip()
            if not opt_val:
                continue
            opt_toks = re.findall(r"-?\d{1,3}(?:\.\d{3})+(?:,\d+)?|-?\d+(?:[.,]\d+)?", opt_val)
            for _tok in opt_toks:
                _ov = _norm_math_number_token(_tok)
                if _ov is not None and abs(_ov - derived_val) < 1e-9:
                    hits.append(ltr)
                    break
        if len(hits) != 1:
            # Pass B: sequential single-digit clause outputs assembled into a k-digit code.
            _opt_digit_strs = {
                ltr_b: re.sub(r"\D", "", str((options or {}).get(ltr_b) or ""))
                for ltr_b in ("A", "B", "C", "D")
            }
            _lens = {len(v) for v in _opt_digit_strs.values() if v}
            if len(_lens) == 1:
                _k = next(iter(_lens))
                if _k in (2, 3, 4):
                    _clause_digits = re.findall(r"(?:=|jadi|menjadi|adalah|->|is)\s*(\d)\b", reasoning, re.I)
                    if len(_clause_digits) == _k:
                        _assembled = "".join(_clause_digits)
                        _ahits = [ltr_b for ltr_b, dv in _opt_digit_strs.items() if dv == _assembled]
                        if len(_ahits) == 1:
                            _atarget = _ahits[0]
                            _aold = str(result.get("letter") or "").strip().upper()[:1]
                            if _atarget != _aold:
                                print(f"[MATH-CONSISTENCY-FIX] {_aold} -> {_atarget} (assembled='{_assembled}' from reason)", flush=True)
                                result["letter"] = _atarget
                                result["reasoning"] = _strip_contradictory_reason_tail(str(result.get("reasoning") or ""))
                                result["text"] = str((options or {}).get(_atarget) or result.get("text") or "").strip()
                                result["answer"] = f"{_atarget}. {result['text']}" if result["text"] else _atarget
                                return _assembled
                            return None
            return None
        target = hits[0]
    old_ltr = str(result.get("letter") or "").strip().upper()[:1]
    if target == old_ltr:
        return None
    print(f"[MATH-CONSISTENCY-FIX] {old_ltr} -> {target} (derived='{derived}' from reason)", flush=True)
    result["letter"] = target
    result["reasoning"] = _strip_contradictory_reason_tail(str(result.get("reasoning") or ""))
    result["text"] = str((options or {}).get(target) or result.get("text") or "").strip()
    result["answer"] = f"{target}. {result['text']}" if result["text"] else target
    return derived



def _phase2_math_mismatch_hint(phase2_result: dict[str, Any] | None, options: dict[str, str] | None) -> bool:
    """True when a text-only math response signals uncertainty or computes a value absent from A-D."""
    if not phase2_result:
        return False
    reasoning = str(phase2_result.get("reasoning") or "")
    if "?" not in reasoning:
        return False
    opt_nums = {
        tok.replace(",", ".")
        for opt_val in (options or {}).values()
        for tok in re.findall(r"[+-]?\d+(?:[.,]\d+)?", str(opt_val or ""))
    }
    computed = [t.replace(",", ".") for t in re.findall(r"[+-]?\d+(?:[.,]\d+)?", reasoning)]
    return (not computed) or any(c not in opt_nums for c in computed)



def arithmetic_mismatch_needs_vision(
    *,
    question_type: str = "",
    risk_reason: str = "",
    question: str = "",
    options: dict[str, str] | None = None,
    presolve_reason: str = "",
    phase2_result: dict[str, Any] | None = None,
) -> bool:
    """True when a text-only arithmetic read mismatches A-D and Vision must re-read operators.

    (a) presolve_reason == ambiguous_match for an arithmetic question, or
    (b) Phase-2 text response signals mismatch ("?" / computed value absent from A-D).
    """
    # Strict trigger: symbolic operators between digits only (pure word-only math never escalates to Vision;
    # the ambiguous-glyph case is handled by the caller via the OCR ambiguous_math_symbol flag).
    if not has_arithmetic_operator(question):
        return False
    is_arith = _is_arithmetic_question(question_type, risk_reason, question) or has_arithmetic_operator(question)
    if not is_arith:
        return False
    # Presolve path: arithmetic question (kind gate or an explicit digit-operator expression).
    if presolve_reason in ("ambiguous_match", "cache_miss") and (
        _is_arithmetic_question(question_type, risk_reason, question) or has_arithmetic_operator(question)
    ):
        _nums = re.findall(r"[+-]?\d+(?:[.,]\d+)?", question or "")
        if presolve_reason == "cache_miss" and len(set(_nums)) < 2:
            pass
        else:
            return True
    # Classic division misread as addition: "a + b" where b divides a cleanly but a+b matches no option.
    _m_add = re.search(r"(\d+(?:[.,]\d+)?)\s*\+\s*(\d+(?:[.,]\d+)?)", question or "")
    if _m_add:
        try:
            _a_val = float(_m_add.group(1).replace(",", "."))
            _b_val = float(_m_add.group(2).replace(",", "."))
        except ValueError:
            _a_val = _b_val = 0.0
        if _b_val and abs(_a_val / _b_val - round(_a_val / _b_val)) < 1e-9:
            _opt_nums = {
                tok.replace(",", ".")
                for opt_val in (options or {}).values()
                for tok in re.findall(r"[+-]?\d+(?:[.,]\d+)?", str(opt_val or ""))
            }
            _sum_tok = ("%g" % (_a_val + _b_val))
            if _sum_tok not in _opt_nums:
                return True
    if phase2_result is not None:
        reasoning = str(phase2_result.get("reasoning") or "")
        result_text = str(phase2_result.get("text") or phase2_result.get("answer") or "")
        blob = f"{reasoning} {result_text}"
        if "?" in reasoning:
            # Computed numbers in the text response that appear in NO option -> mismatch.
            opt_nums: set[str] = set()
            for opt_val in (options or {}).values():
                for tok in re.findall(r"[+-]?\d+(?:[.,]\d+)?", str(opt_val or "")):
                    opt_nums.add(tok.replace(",", "."))
            computed = [t.replace(",", ".") for t in re.findall(r"[+-]?\d+(?:[.,]\d+)?", blob)]
            if computed and any(c not in opt_nums for c in computed):
                return True
            if not computed:
                return True
    return False


def _maybe_apply_phonetic_pun_override(
    results_list: list[dict[str, Any]],
    auto_scored: dict[str, dict[str, Any]],
    card_options: dict[str, str],
    fallback_chosen: dict[str, Any],
) -> dict[str, Any] | None:
    """Promote unique high-confidence phonetic match when all models fell back to literal options."""
    if len(auto_scored) != 1:
        return None
    auto_ltr, auto_info = next(iter(auto_scored.items()))
    if float(auto_info.get("score", 0.0)) < 0.90:
        return None
    if any(_extract_positive_phonetic_hits(r) for r in results_list):
        return None
    if any(str(r.get("letter") or "").strip().upper()[:1] == auto_ltr for r in results_list):
        return None

    lit_ltr = ""
    for cand_r in [fallback_chosen, *results_list]:
        ltr_c = str(cand_r.get("letter") or "").strip().upper()[:1]
        if ltr_c in ("A", "B", "C", "D") and ltr_c != auto_ltr:
            lit_ltr = ltr_c
            break

    out = dict(fallback_chosen)
    opt_body = str(card_options.get(auto_ltr) or auto_info.get("opt_word") or "").strip()
    out["letter"] = auto_ltr
    out["text"] = opt_body
    out["answer"] = f"{auto_ltr}. {opt_body}" if opt_body else auto_ltr
    out["question_type"] = "PUN_JOKE_AMBIGUOUS"
    out["has_alt_interpretation"] = True
    out["alt_letter"] = lit_ltr
    out["secondary_letter"] = lit_ltr
    orig_reason_fb = str(fallback_chosen.get("reasoning") or "").strip()
    if orig_reason_fb and not out.get("backup_reason"):
        out["backup_reason"] = orig_reason_fb
    out["reasoning"] = (
        f"Bilingual phonetic pun: '{auto_info.get('opt_word') or auto_info.get('option_part', '')}' sounds like "
        f"'{auto_info.get('en_word') or auto_info.get('token', '')}' (/{auto_info.get('phon') or auto_info.get('option_part', '')}/) in the idiom '{auto_info.get('idiom', '')}'."
    )
    return out


def compute_calibrated_confidence(
    tier_name: str,
    decision: str,
    search_used: bool = False,
    ocr_fallback: bool = False,
    json_fallback: bool = False,
    truncated_recovery: bool = False,
    rescue_model_short: str = "",
    is_risky: bool = False,
    domain: str = "",
) -> tuple[int, str]:
    """Calibrate confidence percentage from tier, routing, risk, and fallback flags."""
    if decision == "LOW-CONF-FALLBACK":
        return 35, "LOW_GUESS | OCR-Last-Resort"

    base = TIER_SCORE_MAP.get(tier_name, TIER_SCORE_MAP["HIGH_LOGIC"])
    adj = base
    tags: list[str] = [tier_name]

    if search_used and tier_name in ("VERIFIED_FACT", "HIGH_LOGIC"):
        adj += 2
        tags.append("Web")
    if ocr_fallback:
        adj -= 6
        tags.append("OCR-Fallback")
    if json_fallback:
        adj -= 8
        tags.append("Text-Fallback")
    if truncated_recovery:
        adj -= 12
        tags.append("Truncated-Recovery")

    suffix = f" {rescue_model_short}" if rescue_model_short else ""
    if decision == "TRI-CONSENSUS":
        tags.append("Tri-Consensus")
        conf_pct = max(40, min(99, int(round(99 - (6 if ocr_fallback else 0) - (8 if json_fallback else 0)))))
        return conf_pct, " | ".join(tags)
    if decision == "TRI-MAJORITY":
        tags.append("Tri-Majority")
        conf_pct = max(40, min(90, int(round(90 - (6 if ocr_fallback else 0) - (8 if json_fallback else 0)))))
        return conf_pct, " | ".join(tags)
    if decision == "TRI-WEIGHTED":
        tags.append("Tri-Weighted")
        conf_pct = max(40, min(72, int(round(min(adj, 72)))))
        return conf_pct, " | ".join(tags)
    if decision == "TRI-SINGLE":
        tags.append("Tri-Single")
        cap = 85 if tier_name == "VERIFIED_FACT" else 76
        conf_pct = max(40, min(cap, int(round(min(adj, cap)))))
        return conf_pct, " | ".join(tags)
    if decision == "ECO-CONSENSUS":
        tags.append("Eco-Consensus")
        conf_pct = max(40, min(97, int(round(97 - (6 if ocr_fallback else 0) - (8 if json_fallback else 0)))))
        return conf_pct, " | ".join(tags)
    if decision == "ECO-VERIFY":
        tags.append(f"Eco-Verify{suffix}")
        raw_v = min(adj, 78)
        if truncated_recovery:
            raw_v -= 8
        conf_pct = max(40, min(78, int(round(raw_v))))
        return conf_pct, " | ".join(tags)
    if decision == "ECO-SOLO-FAST":
        tags.append("Eco-Solo-Fast")
        return max(40, min(88, int(round(min(adj, 88))))), " | ".join(tags)
    if decision == "ECO-SOLO":
        tags.append("Eco-Solo")
        cap = 92 if tier_name == "VERIFIED_FACT" else 86
        conf_pct = max(40, min(cap, int(round(min(adj, cap)))))
        return conf_pct, " | ".join(tags)
    if decision == "STREAM-PARTIAL":
        tags.append("Stream-Partial")
        conf_pct = max(35, min(55, int(round(min(adj, 55)))))
        return conf_pct, " | ".join(tags)

    if "HEDGE-RESCUE" in decision:
        tags.append(f"Hedge-Rescue{suffix}")
    elif "HEDGE" in decision:
        tags.append(f"Hedge{suffix}")
    elif "FAILOVER" in decision:
        tags.append(f"Failover{suffix}")

    upper = 76 if truncated_recovery else 98
    if "HEDGE-RESCUE" in decision:
        risk_cap = 58 if (is_risky or domain == "ARTS_POP_CULTURE") else 82
        if is_risky or domain == "ARTS_POP_CULTURE":
            tags.append("Risk-Capped<=58%")
        upper = min(upper, risk_cap)
    conf_pct = max(40, min(upper, int(round(adj))))
    return conf_pct, " | ".join(tags)


def _merge_epistemic_fields(
    p_res: dict[str, Any],
    v_res: dict[str, Any],
    chosen: dict[str, Any],
    disagreed: bool,
    winner_role: str = "primary",
) -> dict[str, Any]:
    """Conservatively combine epistemic metadata across primary and verifier responses."""
    qt_p = str(p_res.get("question_type") or "").strip().upper()
    qt_v = str(v_res.get("question_type") or "").strip().upper()
    if qt_p == "RIDDLE_PUN_TRAP":
        qt_p = "PUN_JOKE_AMBIGUOUS"
    if qt_v == "RIDDLE_PUN_TRAP":
        qt_v = "PUN_JOKE_AMBIGUOUS"
    if "PUN_JOKE_AMBIGUOUS" in (qt_p, qt_v):
        merged_qt = "PUN_JOKE_AMBIGUOUS"
    elif "LYRIC_POP_CULTURE" in (qt_p, qt_v):
        merged_qt = "LYRIC_POP_CULTURE"
    else:
        raw_chosen_qt = str(chosen.get("question_type") or qt_p or qt_v or "").strip().upper()
        merged_qt = "PUN_JOKE_AMBIGUOUS" if raw_chosen_qt == "RIDDLE_PUN_TRAP" else raw_chosen_qt

    has_alt = bool(p_res.get("has_alt_interpretation")) or bool(v_res.get("has_alt_interpretation"))
    chosen_letter = str(chosen.get("letter") or "").strip().upper()[:1]
    other = p_res if winner_role == "verifier" else v_res
    other_letter = str(other.get("letter") or "").strip().upper()[:1]

    if disagreed and other_letter in ("A", "B", "C", "D") and other_letter != chosen_letter:
        merged_alt = other_letter
    else:
        raw_alt = str(chosen.get("alt_letter") or p_res.get("alt_letter") or v_res.get("alt_letter") or "").strip().upper()[:1]
        merged_alt = raw_alt if (raw_alt in ("A", "B", "C", "D") and raw_alt != chosen_letter) else ""

    tier_rank = {"LOW_GUESS": 0, "MODERATE_UNCERTAIN": 1, "HIGH_LOGIC": 2, "VERIFIED_FACT": 3}
    t_p = str(p_res.get("confidence_tier") or "HIGH_LOGIC")
    t_v = str(v_res.get("confidence_tier") or "HIGH_LOGIC")
    if not disagreed:
        min_tier = t_p if tier_rank.get(t_p, 2) <= tier_rank.get(t_v, 2) else t_v
        chosen["confidence_tier"] = min_tier

    chosen["question_type"] = merged_qt
    chosen["has_alt_interpretation"] = has_alt
    chosen["alt_letter"] = merged_alt
    chosen["secondary_letter"] = other_letter if disagreed else ""
    if disagreed:
        sec_r = str(other.get("reasoning") or "").strip()
        if sec_r:
            chosen["secondary_reasoning"] = sec_r
    return chosen


def calibrate_confidence(
    tier_name: str,
    decision: str,
    *,
    question_type: str = "",
    has_alt_interpretation: bool = False,
    alt_letter: str = "",
    secondary_letter: str = "",
    primary_letter: str = "",
    risk_reason: str = "standard",
    domain: str = "",
    is_risky: bool = False,
    search_used: bool = False,
    ocr_fallback: bool = False,
    json_fallback: bool = False,
    truncated_recovery: bool = False,
    rescue_model_short: str = "",
    profile_routing: str = "",
    consensus_count: int = 0,
    reasoning: str = "",
    is_primary_authority: bool = True,
    winning_model: str = "",
    tier_override: bool = False,
    pun_match_win: bool = False,
    pun_confirmed: bool = False,
    is_literal_metaphor: bool = False,
    punchline_strength: str = "",
    math_verified: bool = False,
    cipher_verified: bool = False,
    deterministic_pun_promoted: bool = False,
    pun_confirmed_unique_score: float = 0.0,
) -> tuple[int, str, bool, str]:
    """Deterministic epistemic confidence calibration shared by eco_smart and pay_to_win."""
    tier = (tier_name or "HIGH_LOGIC").strip().upper()
    if tier not in TIER_SCORE_MAP:
        tier = "HIGH_LOGIC"
    qtype = str(question_type or "").strip().upper()
    if qtype == "RIDDLE_PUN_TRAP":
        qtype = "PUN_JOKE_AMBIGUOUS"
    p_l = str(primary_letter or "").strip().upper()[:1]
    alt = str(alt_letter or "").strip().upper()[:1]
    if alt not in ("A", "B", "C", "D") or alt == p_l:
        alt = ""
    sec_l = str(secondary_letter or "").strip().upper()[:1]
    if sec_l not in ("A", "B", "C", "D") or sec_l == p_l:
        sec_l = ""

    if decision == "LOW-CONF-FALLBACK":
        return 35, "LOW_GUESS | OCR-Last-Resort", True, ""

    risk_is_riddle = bool(_riddle_kind(risk_reason))
    is_riddle_card = (qtype == "PUN_JOKE_AMBIGUOUS") or risk_is_riddle
    risk_low_cal = str(risk_reason or "").strip().lower()
    is_lyric_pop = (
        (qtype == "LYRIC_POP_CULTURE")
        or risk_low_cal.startswith(("lyric_pop:", "lyric_translation:"))
        or (not qtype and domain == "ARTS_POP_CULTURE")
    )
    is_cipher_card = (qtype == "LANGUAGE_CIPHER") or risk_low_cal.startswith("cipher_decode:")
    is_flash35_survivor = _is_gemini_pro_flash(str(winning_model or "")) or _is_gemini_pro_flash(str(rescue_model_short or ""))

    tags: list[str] = [tier]
    if qtype:
        tags.append(qtype)
    if search_used and tier in ("VERIFIED_FACT", "HIGH_LOGIC"):
        tags.append("Web")
    penalty = 0
    if ocr_fallback:
        penalty += 6
        tags.append("OCR-Fallback")
    if json_fallback:
        penalty += 8
        tags.append("Text-Fallback")
    if truncated_recovery:
        penalty += 12
        tags.append("Truncated-Recovery")

    if decision == "STREAM-PARTIAL":
        tags.append("Stream-Partial")
        return max(35, min(55, 55 - penalty)), " | ".join(tags), True, alt

    if decision == "LOW-CONF-FALLBACK":
        return 35, "LOW_GUESS | OCR-Last-Resort", True, ""

    is_emerg_rescue = decision == "EMERGENCY-RESCUE"

    if decision in ("ECO-PUN-OVERRIDE", "TRI-PUN-OVERRIDE"):
        tags.append("Pun-Auto-Override")
        cap = 64
        if tier == "LOW_GUESS":
            cap = min(cap, 48)
        conf_pct = max(35, min(cap, cap - penalty))
        return conf_pct, " | ".join(tags), True, (alt or sec_l)

    is_tri_consensus = decision == "TRI-CONSENSUS"
    is_eco_consensus = decision == "ECO-CONSENSUS"
    is_consensus = is_tri_consensus or is_eco_consensus
    is_majority = decision == "TRI-MAJORITY"
    is_disagree = decision in ("ECO-VERIFY", "TRI-WEIGHTED")
    is_hedge = "HEDGE" in decision
    is_early_fast = decision == "ECO-SOLO-FAST"
    is_eco_single = decision == "ECO-SINGLE"
    is_tri_single = decision == "TRI-SINGLE"
    suffix = f" {rescue_model_short}" if rescue_model_short else ""
    final_alt = (sec_l or alt) if (is_disagree or is_majority) else alt

    is_cipher_consensus = (qtype == "LANGUAGE_CIPHER") and is_consensus and (not is_riddle_card)
    is_lyric_verified_title_disagree = (
        is_lyric_pop
        and (not is_riddle_card)
        and (decision == "ECO-VERIFY")
        and (tier == "VERIFIED_FACT")
        and _has_concrete_work_title(reasoning)
    )

    if is_riddle_card or (has_alt_interpretation and not is_cipher_consensus and not is_lyric_verified_title_disagree and not tier_override):
        ps_norm = str(punchline_strength or "").strip().upper()
        is_pun_or_joke_risk = _riddle_kind(risk_reason) in ("pun", "joke")
        has_confirmed_pun_or_classic = (
            (ps_norm == "EXACT_CLASSIC_PUN")
            or pun_confirmed
            or pun_match_win
        )
        force_low_literal_cap = (
            is_literal_metaphor
            or (ps_norm == "STRETCHED_OR_LITERAL")
            or (is_pun_or_joke_risk and not has_confirmed_pun_or_classic)
        )
        if deterministic_pun_promoted:
            tags.append("Pun-Exact-Promote")
            conf_pct = max(35, min(76, 76 - penalty))
            return conf_pct, " | ".join(tags), True, final_alt
        if (
            (is_consensus or is_majority)
            and (is_pun_or_joke_risk or pun_confirmed or ps_norm in ("EXACT_CLASSIC_PUN", "PLAUSIBLE_PUN"))
            and (not force_low_literal_cap)
            and tier not in ("MODERATE_UNCERTAIN", "LOW_GUESS")
        ):
            tags.append("Tri-Consensus" if is_tri_consensus else ("Tri-Majority" if is_majority else "Eco-Consensus"))
            cap = 90 if (ps_norm == "EXACT_CLASSIC_PUN" or tier == "VERIFIED_FACT") else 86
            cap = min(cap, 78)  # PUN_JOKE_AMBIGUOUS strict cap; [NEEDS CHECK] stays visible
            conf_pct = max(35, min(cap, cap - penalty))
            return conf_pct, " | ".join(tags), True, final_alt
        if is_disagree:
            if pun_match_win and decision == "ECO-VERIFY":
                cap = 62
                tags.append(f"Eco-Verify-Pun{suffix}")
            else:
                cap = 56
                tags.append(f"Eco-Verify{suffix}" if decision == "ECO-VERIFY" else "Tri-Weighted")
        elif decision == "JOKE-HEDGE-RESCUE":
            cap = 66
            tags.append(f"Joke-Hedge-Rescue{suffix}")
        elif (
            (is_eco_single or is_tri_single or is_emerg_rescue or is_early_fast)
            and pun_confirmed
            and (not is_literal_metaphor)
            and (not has_alt_interpretation)
            and tier in ("VERIFIED_FACT", "HIGH_LOGIC")
            and pun_confirmed_unique_score >= 0.95
        ):
            tags.append("Pun-Confirmed")
            cap = 78  # strict cap even for verified pun consensus (Overconfident-FAIL = 0)
            conf_pct = max(35, min(cap, cap - penalty))
            return conf_pct, " | ".join(tags), bool(truncated_recovery or conf_pct < 70), final_alt
        elif is_eco_single:
            cap = 58
            tags.append("Eco-Single")
        elif has_alt_interpretation:
            cap = 62
            tags.append("Alt-Interp")
        else:
            cap = 68
            tags.append("Pun-Ambig")
        if tier == "MODERATE_UNCERTAIN":
            cap = min(cap, 62)
        elif tier == "LOW_GUESS":
            cap = min(cap, 48)
        if force_low_literal_cap:
            cap = min(cap, 62 if (is_literal_metaphor and not pun_confirmed) else 64)
        conf_pct = max(35, min(cap, cap - penalty))
        return conf_pct, " | ".join(tags), True, final_alt

    if is_lyric_pop:
        if is_consensus:
            tags.append("Tri-Consensus" if is_tri_consensus else "Eco-Consensus")
            if tier == "VERIFIED_FACT":
                cap = (97 if consensus_count >= 3 else 96) if is_tri_consensus else 95
            elif tier == "HIGH_LOGIC":
                cap = 86 if is_tri_consensus else 82
            elif tier == "MODERATE_UNCERTAIN":
                cap = 62
            else:
                cap = 48
            conf_pct = max(35, min(cap, cap - penalty))
            needs_check = tier in ("MODERATE_UNCERTAIN", "LOW_GUESS") or truncated_recovery or conf_pct < 70
            return conf_pct, " | ".join(tags), needs_check, final_alt
        if is_majority:
            tags.append("Tri-Majority")
            cap = 84 if tier == "VERIFIED_FACT" else (78 if tier == "HIGH_LOGIC" else (62 if tier == "MODERATE_UNCERTAIN" else 48))
            conf_pct = max(35, min(cap, cap - penalty))
            return conf_pct, " | ".join(tags), True, final_alt
        if is_disagree:
            tags.append(f"Eco-Verify{suffix}" if decision == "ECO-VERIFY" else "Tri-Weighted")
            if decision == "ECO-VERIFY":
                if tier_override:
                    base_d = 76
                elif tier == "VERIFIED_FACT" and _has_concrete_work_title(reasoning):
                    base_d = 72
                elif has_alt_interpretation and tier != "VERIFIED_FACT":
                    base_d = 56
                else:
                    base_d = 68
            else:
                base_d = 72
            cap = 62 if tier == "MODERATE_UNCERTAIN" else (48 if tier == "LOW_GUESS" else base_d)
            conf_pct = max(35, min(cap, cap - penalty))
            return conf_pct, " | ".join(tags), True, final_alt
        if decision == "ECO-SOLO-VERIFIED":
            tags.append("Eco-Solo-Verified")
            cap = 78 if tier == "VERIFIED_FACT" else (72 if tier == "HIGH_LOGIC" else (62 if tier == "MODERATE_UNCERTAIN" else 48))
            conf_pct = max(35, min(cap, cap - penalty))
            return conf_pct, " | ".join(tags), True, final_alt
        if (is_eco_single or (is_tri_single and is_risky)) and (not is_primary_authority):
            tags.append("Secondary-Single")
            if is_flash35_survivor and tier == "VERIFIED_FACT":
                cap = 76
            elif tier == "MODERATE_UNCERTAIN":
                cap = 62
            elif tier == "LOW_GUESS":
                cap = 48
            else:
                cap = 72
            conf_pct = max(35, min(cap, cap - penalty))
            return conf_pct, " | ".join(tags), True, final_alt
        tags.append(decision)
        base_ly = 76 if (is_tri_single and is_primary_authority and tier == "VERIFIED_FACT") else 72
        cap = 62 if tier == "MODERATE_UNCERTAIN" else (48 if tier == "LOW_GUESS" else base_ly)
        conf_pct = max(35, min(cap, cap - penalty))
        return conf_pct, " | ".join(tags), True, final_alt

    # Objective Non-Ambiguous (FACTUAL, MATH_LOGIC, DEDUCTIVE_LOGIC, LANGUAGE_CIPHER)
    is_math_word_card = str(risk_reason or "").strip().lower().startswith("math_word:")
    if is_consensus:
        if is_cipher_consensus and has_alt_interpretation:
            tags.append("Cipher-Consensus")
            cap = 84 if tier in ("VERIFIED_FACT", "HIGH_LOGIC") else (62 if tier == "MODERATE_UNCERTAIN" else 48)
        elif is_cipher_card and is_eco_consensus:
            tags.append("Eco-Consensus")
            cap = 93 if tier in ("VERIFIED_FACT", "HIGH_LOGIC") else (62 if tier == "MODERATE_UNCERTAIN" else 48)
        elif is_math_word_card and is_eco_consensus:
            tags.append("Eco-Consensus")
            cap = 95 if tier in ("VERIFIED_FACT", "HIGH_LOGIC") else (62 if tier == "MODERATE_UNCERTAIN" else 48)
        else:
            tags.append("Tri-Consensus" if is_tri_consensus else "Eco-Consensus")
            if tier == "VERIFIED_FACT":
                cap = (99 if consensus_count >= 3 else 98) if is_tri_consensus else 97
            elif tier == "HIGH_LOGIC":
                cap = 97 if is_tri_consensus else 93
            elif tier == "MODERATE_UNCERTAIN":
                cap = 62
            else:
                cap = 48
        conf_pct = max(35, min(cap, cap - penalty))
        needs_check = tier in ("MODERATE_UNCERTAIN", "LOW_GUESS") or truncated_recovery or conf_pct < 70
        return conf_pct, " | ".join(tags), needs_check, final_alt

    if is_majority:
        tags.append("Tri-Majority")
        if tier == "VERIFIED_FACT":
            cap = 90
        elif tier == "HIGH_LOGIC":
            cap = 86
        elif tier == "MODERATE_UNCERTAIN":
            cap = 62
        else:
            cap = 48
        conf_pct = max(35, min(cap, cap - penalty))
        needs_check = tier in ("MODERATE_UNCERTAIN", "LOW_GUESS") or truncated_recovery or conf_pct < 70
        return conf_pct, " | ".join(tags), needs_check, final_alt

    if is_disagree:
        tags.append(f"Eco-Verify{suffix}" if decision == "ECO-VERIFY" else "Tri-Weighted")
        if decision == "ECO-VERIFY":
            base_d = 76 if tier_override else 68
        else:
            is_lyric_risk = str(risk_reason or "").strip().lower().startswith("lyric_pop:")
            is_arbiter_win = str(winning_model or "").strip().lower() == "qwen4-max"
            base_d = 72 if (is_cipher_card or is_arbiter_win or is_lyric_risk) else 68
        cap = 62 if tier == "MODERATE_UNCERTAIN" else (48 if tier == "LOW_GUESS" else base_d)
        conf_pct = max(35, min(cap, cap - penalty))
        return conf_pct, " | ".join(tags), True, final_alt

    if cipher_verified and tier in ("VERIFIED_FACT", "HIGH_LOGIC") and (
        is_tri_single or is_eco_single or is_emerg_rescue or is_hedge
    ):
        tags.append(
            "Tri-Single" if is_tri_single
            else ("Eco-Single" if is_eco_single else (f"Emergency-Rescue{suffix}" if is_emerg_rescue else f"Hedge{suffix}"))
        )
        tags.append("Cipher-Verified")
        cap = 94
        conf_pct = max(35, min(cap, cap - penalty))
        return conf_pct, " | ".join(tags), bool(truncated_recovery or conf_pct < 70), ("" if not truncated_recovery else final_alt)

    if is_tri_single or is_eco_single:
        if (is_math_word_card or qtype == "MATH_LOGIC") and (
            math_verified or (is_tri_single and tier in ("VERIFIED_FACT", "HIGH_LOGIC"))
        ):
            tags.append("Tri-Single" if is_tri_single else "Eco-Single")
            tags.append("Math-Verified" if math_verified else "Math-Logic")
            cap = 94 if math_verified else (92 if tier == "VERIFIED_FACT" else 90)
            conf_pct = max(35, min(cap, cap - penalty))
            return conf_pct, " | ".join(tags), bool(truncated_recovery or conf_pct < 70), final_alt
    risk_low = str(risk_reason or "").strip().lower()
    is_clean_factual_type = qtype in ("", "FACTUAL", "MATH_LOGIC", "DEDUCTIVE_LOGIC")
    is_hard_uncertain_tag = risk_low.startswith(
        ("riddle_", "cipher_", "lyric_", "pop_culture_", "current_promo_trivia:", "niche_local_trivia:")
    )
    if is_tri_single:
        tags.append("Tri-Single")
        if is_cipher_card:
            tags.append("Secondary-Single" if not is_primary_authority else "Unverified-Cipher")
            base_cap = 72 if not is_primary_authority else 74
            cap = 62 if tier == "MODERATE_UNCERTAIN" else (48 if tier == "LOW_GUESS" else base_cap)
            conf_pct = max(35, min(cap, cap - penalty))
            return conf_pct, " | ".join(tags), True, final_alt
        if is_risky:
            if (
                is_clean_factual_type
                and not is_hard_uncertain_tag
                and tier == "VERIFIED_FACT"
                and not has_alt_interpretation
                and not truncated_recovery
            ):
                conf_pct = max(35, min(88, 86 - penalty))
                return conf_pct, " | ".join(tags), conf_pct < 70, ""
            if not is_primary_authority:
                tags.append("Secondary-Single")
                base_cap = 76 if (is_flash35_survivor and qtype in ("", "FACTUAL")) else 72
            else:
                tags.append("Risky-Single")
                base_cap = 76 if tier == "VERIFIED_FACT" else 72
            cap = 62 if tier == "MODERATE_UNCERTAIN" else (48 if tier == "LOW_GUESS" else base_cap)
            conf_pct = max(35, min(cap, cap - penalty))
            return conf_pct, " | ".join(tags), True, final_alt
        if tier == "VERIFIED_FACT":
            cap = 86
        elif tier == "HIGH_LOGIC":
            cap = 76
        elif tier == "MODERATE_UNCERTAIN":
            cap = 62
        else:
            cap = 48
        conf_pct = max(35, min(cap, cap - penalty))
        needs_check = tier != "VERIFIED_FACT" or truncated_recovery or conf_pct < 70
        return conf_pct, " | ".join(tags), needs_check, ("" if not needs_check else final_alt)

    if is_early_fast:
        tags.append("Eco-Solo-Fast")
        cap = 62 if tier == "MODERATE_UNCERTAIN" else (48 if tier == "LOW_GUESS" else 88)
        conf_pct = max(35, min(cap, cap - penalty))
        needs_check = tier in ("MODERATE_UNCERTAIN", "LOW_GUESS") or truncated_recovery or conf_pct < 70
        return conf_pct, " | ".join(tags), needs_check, final_alt

    if decision == "ECO-SOLO-VERIFIED":
        tags.append("Eco-Solo-Verified")
        cap = 78 if tier == "VERIFIED_FACT" else (72 if tier == "HIGH_LOGIC" else (62 if tier == "MODERATE_UNCERTAIN" else 48))
        conf_pct = max(35, min(cap, cap - penalty))
        return conf_pct, " | ".join(tags), True, final_alt

    if is_emerg_rescue:
        tags.append(f"Emergency-Rescue{suffix}")
        if is_cipher_card:
            cap = 62 if tier == "MODERATE_UNCERTAIN" else (48 if tier == "LOW_GUESS" else 74)
            conf_pct = max(35, min(cap, cap - penalty))
            needs_check = True
        elif is_risky:
            cap = 62 if tier == "MODERATE_UNCERTAIN" else (48 if tier == "LOW_GUESS" else 76)
            conf_pct = max(35, min(cap, cap - penalty))
            needs_check = True
        else:
            if tier == "VERIFIED_FACT":
                cap = 86
            elif tier == "HIGH_LOGIC":
                cap = 82
            elif tier == "MODERATE_UNCERTAIN":
                cap = 62
            else:
                cap = 48
            conf_pct = max(35, min(cap, cap - penalty))
            needs_check = tier in ("MODERATE_UNCERTAIN", "LOW_GUESS") or truncated_recovery or conf_pct < 70
        return conf_pct, " | ".join(tags), needs_check, final_alt

    if is_hedge:
        tags.append(f"Hedge{suffix}")
        is_clear_hedge = (not is_risky) and (qtype in ("", "FACTUAL", "MATH_LOGIC", "DEDUCTIVE_LOGIC"))
        if is_risky:
            cap = 62 if tier == "MODERATE_UNCERTAIN" else (48 if tier == "LOW_GUESS" else 72)
        elif tier == "VERIFIED_FACT":
            cap = 88 if is_clear_hedge else 82
        elif tier == "HIGH_LOGIC":
            cap = 84 if is_clear_hedge else 76
        elif tier == "MODERATE_UNCERTAIN":
            cap = 62
        else:
            cap = 48
        conf_pct = max(35, min(cap, cap - penalty))
        needs_check = (not is_clear_hedge) or tier in ("MODERATE_UNCERTAIN", "LOW_GUESS") or truncated_recovery or conf_pct < 70
        return conf_pct, " | ".join(tags), needs_check, final_alt

    if is_eco_single:
        tags.append("Eco-Single")
        if is_cipher_card:
            tags.append("Secondary-Single" if not is_primary_authority else "Unverified-Cipher")
            base_cap = 72 if not is_primary_authority else 74
            cap = 62 if tier == "MODERATE_UNCERTAIN" else (48 if tier == "LOW_GUESS" else base_cap)
            conf_pct = max(35, min(cap, cap - penalty))
            return conf_pct, " | ".join(tags), True, final_alt
        if not is_primary_authority:
            if (
                (not is_risky or (is_clean_factual_type and not is_hard_uncertain_tag))
                and tier == "VERIFIED_FACT"
                and (not has_alt_interpretation)
                and (not truncated_recovery)
            ):
                conf_pct = max(35, min(86, 86 - penalty))
                return conf_pct, " | ".join(tags), conf_pct < 70, ("" if conf_pct >= 70 else final_alt)
            tags.append("Secondary-Single")
            base_cap = 76 if (is_flash35_survivor and qtype in ("", "FACTUAL")) else 72
            cap = 62 if tier == "MODERATE_UNCERTAIN" else (48 if tier == "LOW_GUESS" else base_cap)
            conf_pct = max(35, min(cap, cap - penalty))
            return conf_pct, " | ".join(tags), True, final_alt

    tags.append("Eco-Single" if is_eco_single else ("Eco-Solo" if decision == "ECO-SOLO" else decision))
    if tier == "VERIFIED_FACT":
        cap = 92
    elif tier == "HIGH_LOGIC":
        cap = 87
    elif tier == "MODERATE_UNCERTAIN":
        cap = 62
    else:
        cap = 48
    conf_pct = max(35, min(cap, cap - penalty))
    needs_check = tier in ("MODERATE_UNCERTAIN", "LOW_GUESS") or truncated_recovery or conf_pct < 70
    return conf_pct, " | ".join(tags), needs_check, final_alt


def extract_ocr_last_resort_answer(
    ocr_text: str,
    img_bytes: bytes | None = None,
) -> dict[str, Any]:
    """Tier-4 Zero-ERR last-resort fallback when 0 model bytes arrived before deadline."""
    txt = (ocr_text or "").strip()
    if not txt and img_bytes is not None:
        txt = extract_high_contrast_text(img_bytes)

    options: dict[str, str] = {}
    q_lines: list[str] = []
    for ln in (txt or "").splitlines():
        clean_ln = re.sub(r"\s+", " ", ln).strip()
        if not clean_ln:
            continue
        m_opt = re.match(r"^([A-D])\s*[\.\)\:\-]\s*(.+)$", clean_ln, re.I)
        if m_opt:
            ltr = m_opt.group(1).upper()
            body = m_opt.group(2).strip()
            if ltr not in options and body:
                options[ltr] = body
        else:
            q_lines.append(clean_ln)

    chosen_ltr = "A"
    for candidate in ("A", "B", "C", "D"):
        if candidate in options:
            chosen_ltr = candidate
            break
    chosen_body = options.get(chosen_ltr, "")
    full_ans = f"{chosen_ltr}. {chosen_body}" if chosen_body else chosen_ltr
    return {
        "question": " ".join(q_lines)[:180],
        "options": options,
        "domain": "-",
        "reasoning": "Timed out without a model response (OCR fallback, must check the screen!).",
        "confidence_tier": "LOW_GUESS",
        "self_confidence": 35,
        "letter": chosen_ltr,
        "text": chosen_body,
        "answer": full_ans,
        "ocr_fallback": True,
        "truncated_recovery": False,
        "search_used": False,
        "thoughts": 0,
    }


def format_options_line(opts: dict[str, str]) -> str:
    """Format A-D options compactly for logs."""
    if not opts:
        return "(no options distilled)"
    return " | ".join(f"{k}. {opts[k]}" for k in ("A", "B", "C", "D") if k in opts)


class QuizSolver:
    """Coordinates zero-quota guards, dHash cache, single-model solve, and fast :tencent failover."""

    def __init__(self, client: SumoPodClient) -> None:
        self.client = client
        self._cache: dict[str, dict[str, Any]] = {}
        self._last_solved_cache: dict[str, dict[str, Any]] = {}
        self._cache_lock = threading.Lock()
        self._presolve_cache: dict[str, _PreSolveCacheEntry] = {}
        self._presolve_lock = threading.Lock()
        self._spectator_stopped: bool = bool(DEFAULT_STOP_ON_SPECTATOR)
        self._spectator_lock = threading.Lock()
        self._night_turbo: bool = bool(DEFAULT_NIGHT_TURBO)
        self._night_lock = threading.Lock()
        self._night_turbo_zero_stalls: int = 0
        self._night_turbo_cooldown_until: float = 0.0
        self._model_zero_stalls: dict[str, int] = {}
        self._model_cooldown_until: dict[str, float] = {}
        self._turn_dropped_models: set[str] = set()
        self._event_emitter: Any = None
        self._inflight_lock = threading.Lock()
        self._inflight_seq: int = 0
        self._active_handles: dict[int, _InFlightHandle] = {}
        self._phase2_inflight_lock = threading.Lock()
        self._phase2_inflight: dict[str, dict[str, Any]] = {}
        self._presearch_bg_lock = threading.Lock()
        self._presearch_bg_cache: dict[str, dict[str, Any]] = {}
        self._executor = ThreadPoolExecutor(max_workers=8, thread_name_prefix="quiz-llm")

    @property
    def pre_solve_cache_lock(self) -> threading.Lock:
        """Lock serializing atomic check-and-register operations on the Phase-1 pre-solve cache."""
        return self._presolve_lock

    def is_night_turbo(self) -> bool:
        """Return whether manual Turbo Malam (deepseek-v4.1-flash:night) mode is active within 20:00–08:00 WIB."""
        with self._night_lock:
            return bool(self._night_turbo and is_night_turbo_window())

    def set_night_turbo(self, enabled: bool) -> bool:
        """Manually enable/disable Turbo Malam, gated to 20:00–08:00 WIB."""
        with self._night_lock:
            self._night_turbo = bool(enabled) and is_night_turbo_window()
            return self._night_turbo

    def set_event_emitter(self, emitter: Any) -> None:
        """Register an optional (event_type, data_dict) callback for SSE broadcasting."""
        self._event_emitter = emitter

    def _emit_event(self, event_type: str, data: dict[str, Any]) -> None:
        cb = getattr(self, "_event_emitter", None)
        if callable(cb):
            try:
                cb(event_type, data)
            except Exception:
                pass

    def _effective_profile(
        self,
        prof_key: str,
        *,
        payload_mode: str = "TEXT-ONLY",
        force_vision: bool = False,
    ) -> dict[str, Any]:
        """Return profile dict applying manual Night-Turbo overrides strictly to non-Vision seats."""
        base = get_profile(prof_key)
        effective_night_turbo = bool(self.is_night_turbo() and is_night_turbo_window())
        if payload_mode == "VISION" or force_vision:
            return base
        if not effective_night_turbo:
            g35_ok = (
                (not self._is_model_in_cooldown("gemini/gemini-3.5-flash-lite"))
                and (not is_model_in_cooldown("gemini/gemini-3.5-flash-lite")[0])
                and (not get_model_caps("gemini/gemini-3.5-flash-lite").disabled)
            )
            if str(base.get("routing")) == "eco_smart" and self._is_model_in_cooldown(str(base.get("primary_model") or "")):
                eff_cd = dict(base)
                if g35_ok:
                    eff_cd["primary_model"] = "gemini/gemini-3.5-flash-lite"
                    eff_cd["primary_reasoning_effort"] = None
                    eff_cd["primary_thinking_budget"] = 0
                    eff_cd["primary_max_tokens"] = 240
                    luna_ok_cd = (not self._is_model_in_cooldown("gpt-6-luna")) and (not is_model_in_cooldown("gpt-6-luna")[0]) and (not get_model_caps("gpt-6-luna").disabled)
                    eff_cd["fast_hedge_model"] = "gpt-6-luna" if luna_ok_cd and "lite" not in str(base.get("primary_model") or "").lower() else "claude-haiku-5-5"
                else:
                    eff_cd["primary_model"] = "claude-haiku-5-5"
                    eff_cd["primary_reasoning_effort"] = None
                    eff_cd["primary_thinking_budget"] = 0
                    eff_cd["primary_max_tokens"] = 640
                    eff_cd["fast_hedge_model"] = "gemini/gemini-3.8-flash"
                eff_cd["hedge_trigger_sec"] = 1.60
                eff_cd["_primary_cooldown_fallback"] = True
                return eff_cd
            if str(base.get("routing")) == "tri_ensemble":
                raw_ens = list(base.get("ensemble_models") or [])
                if any(self._is_model_in_cooldown(str(m.get("model_id") or "")) for m in raw_ens):
                    eff_cd = dict(base)
                    cd_sub_mid = "gemini/gemini-3.5-flash-lite" if g35_ok else "claude-haiku-5-5"
                    cd_sub_lbl = "G3.5-Lite" if g35_ok else "Haiku 5.5"
                    cd_sub_prov = "google" if g35_ok else "anthropic"
                    cd_sub_code = "G3.5L" if g35_ok else "Haiku"
                    cd_sub_tok = 240 if g35_ok else 640
                    eff_cd["ensemble_models"] = [
                        (
                            {
                                **dict(m),
                                "model_id": cd_sub_mid,
                                "label": cd_sub_lbl,
                                "provider": cd_sub_prov,
                                "code": cd_sub_code,
                                "reasoning_effort": None,
                                "thinking_budget": 0,
                                "max_tokens": cd_sub_tok,
                            }
                            if self._is_model_in_cooldown(str(m.get("model_id") or ""))
                            else dict(m)
                        )
                        for m in raw_ens
                    ]
                    eff_cd["_primary_cooldown_fallback"] = True
                    return eff_cd
            return base
        in_cd, _ = is_model_in_cooldown(NIGHT_TURBO_MODEL)
        with self._night_lock:
            turbo_cb_active = time.time() < self._night_turbo_cooldown_until
        if in_cd or turbo_cb_active or self._is_model_in_cooldown(NIGHT_TURBO_MODEL) or get_model_caps(NIGHT_TURBO_MODEL).disabled:
            eff_fb = dict(base)
            eff_fb["_night_turbo_fallback"] = True
            if turbo_cb_active and str(eff_fb.get("routing")) == "eco_smart":
                g35_ok_nt = (not self._is_model_in_cooldown("gemini/gemini-3.5-flash-lite")) and (not is_model_in_cooldown("gemini/gemini-3.5-flash-lite")[0]) and (not get_model_caps("gemini/gemini-3.5-flash-lite").disabled)
                eff_fb["primary_model"] = "gemini/gemini-3.5-flash-lite" if g35_ok_nt else "claude-haiku-5-5"
                eff_fb["primary_reasoning_effort"] = None
                eff_fb["primary_thinking_budget"] = 0
                eff_fb["primary_max_tokens"] = 240 if g35_ok_nt else 640
                eff_fb["fast_hedge_model"] = "gpt-6-luna" if g35_ok_nt else "gemini/gemini-3.8-flash"
                eff_fb["hedge_trigger_sec"] = 1.60
            return eff_fb
        eff = dict(base)
        eff["_night_turbo_applied"] = True
        if str(eff.get("routing")) == "eco_smart":
            # Manual Turbo Malam ON (20:00-08:00 WIB) is the ONLY switch away from the lite primary.
            if "luna" in str(eff.get("primary_model") or "").lower() or "3.5-flash-lite" in str(eff.get("primary_model") or "").lower():
                eff["primary_model"] = NIGHT_TURBO_MODEL
                eff["primary_reasoning_effort"] = "none"
                eff["primary_max_tokens"] = 240
        elif str(eff.get("routing")) == "tri_ensemble":
            new_ens: list[dict[str, Any]] = []
            for m in eff.get("ensemble_models") or []:
                mc = dict(m)
                if "luna" in str(mc.get("model_id") or "").lower():
                    mc["model_id"] = NIGHT_TURBO_MODEL
                    mc["label"] = "DS-V4.1-Night"
                    mc["provider"] = "deepseek"
                    mc["code"] = "DSN"
                    mc["reasoning_effort"] = "low"
                    mc["max_tokens"] = max(1024, int(mc.get("max_tokens", 1024)))
                new_ens.append(mc)
            eff["ensemble_models"] = new_ens
            eff["ensemble_provider_priority"] = ["alibaba", "google", "deepseek"]
            eff["backup_model"] = NIGHT_TURBO_MODEL
        return eff

    _PRIMARY_STALL_BREAKER_MODELS: tuple[str, ...] = (
        "gpt-6-luna",
        NIGHT_TURBO_MODEL,
        "claude-haiku-5-5",
        "gemini/gemini-3.8-flash",
        "gemini/gemini-3.5-flash-lite",
        "qwen4-max",
    )

    def _is_model_in_cooldown(self, model_id: str) -> bool:
        key = str(model_id or "").strip().lower()
        if not key:
            return False
        now = time.time()
        with self._night_lock:
            until = self._model_cooldown_until.get(key, 0.0)
            if key == NIGHT_TURBO_MODEL.lower():
                until = max(until, self._night_turbo_cooldown_until)
            if until > now:
                return True
            if key in self._model_cooldown_until:
                self._model_cooldown_until.pop(key, None)
                self._model_zero_stalls[key] = 0
            if key == NIGHT_TURBO_MODEL.lower() and self._night_turbo_cooldown_until > 0.0:
                self._night_turbo_cooldown_until = 0.0
                self._night_turbo_zero_stalls = 0
            return False

    def _dedupe_seats(
        self,
        models: list[str],
        fallback_pool: list[str],
        *,
        vision_required: bool = False,
    ) -> list[str]:
        """Guarantee no model ID repeats in a concurrent batch after cooldown substitution.

        Duplicate or unhealthy seats are replaced by the first distinct healthy
        vendor from ``fallback_pool`` (vision-capable when ``vision_required``).
        Seats with no healthy substitute are dropped.
        """

        def _usable(mid: str) -> bool:
            if not mid:
                return False
            caps = get_model_caps(mid)
            if caps.disabled:
                return False
            if vision_required and not caps.vision:
                return False
            in_cd, _ = is_model_in_cooldown(mid)
            return not in_cd and not self._is_model_in_cooldown(mid)

        out: list[str] = []
        seen: set[str] = set()
        for raw_mid in models or []:
            mid = str(raw_mid or "").strip()
            if mid and mid.lower() not in seen and _usable(mid):
                out.append(mid)
                seen.add(mid.lower())
                continue
            for cand in fallback_pool or []:
                cand_mid = str(cand or "").strip()
                if cand_mid and cand_mid.lower() not in seen and _usable(cand_mid):
                    out.append(cand_mid)
                    seen.add(cand_mid.lower())
                    break
        return out

    def _record_model_success(self, model_id: str, bytes_received: int = 1) -> None:
        key = str(model_id or "").strip().lower()
        if not key or bytes_received <= 0:
            return
        with self._night_lock:
            self._model_zero_stalls[key] = 0
            self._model_cooldown_until.pop(key, None)
            if key == NIGHT_TURBO_MODEL.lower():
                self._night_turbo_zero_stalls = 0
                self._night_turbo_cooldown_until = 0.0

    def _record_model_stall(
        self, model_id: str, bytes_received: int = 0, elapsed_sec: float | None = None
    ) -> None:
        """Circuit-breaker for zero-byte AND trickle stalls (content_bytes < 40).

        Counts when a tracked model is dropped/cancelled with <40 content bytes
        and no parsed answer. When elapsed_sec is supplied, only stalls at
        elapsed >= 1.50s count (trickle-stall definition).
        """
        key = str(model_id or "").strip().lower()
        if int(bytes_received or 0) >= 40 or key not in {m.lower() for m in self._PRIMARY_STALL_BREAKER_MODELS}:
            return
        if elapsed_sec is not None and float(elapsed_sec) < 1.50:
            return
        with self._night_lock:
            cnt = self._model_zero_stalls.get(key, 0) + 1
            self._model_zero_stalls[key] = cnt
            if key == NIGHT_TURBO_MODEL.lower():
                self._night_turbo_zero_stalls = cnt
            if cnt >= 2:
                until = time.time() + 90.0
                self._model_cooldown_until[key] = until
                self._model_zero_stalls[key] = 0
                if key == NIGHT_TURBO_MODEL.lower():
                    self._night_turbo_cooldown_until = until
                    self._night_turbo_zero_stalls = 0
                    print(
                        "[TURBO-COOLDOWN] 2 consecutive bytes=0 stalls on deepseek-v4.1-flash:night -> "
                        "routing fast text primary to claude-haiku-5-5 for 90s",
                        flush=True,
                    )
                g35_avail = (
                    "gemini/gemini-3.5-flash-lite" not in self._model_cooldown_until
                    or time.time() >= self._model_cooldown_until.get("gemini/gemini-3.5-flash-lite", 0.0)
                ) and (not get_model_caps("gemini/gemini-3.5-flash-lite").disabled)
                fb_target = (
                    "claude-haiku-5-5"
                    if key == "gemini/gemini-3.5-flash-lite" or not g35_avail
                    else "gemini/gemini-3.5-flash-lite"
                )
                print(
                    f"[MODEL-COOLDOWN] {model_id} paused 90s after 2 consecutive stalls -> "
                    f"routing primary to {fb_target}",
                    flush=True,
                )
                self._emit_event(
                    "log",
                    {
                        "line": f"[MODEL-COOLDOWN] {model_id} stall 2x -> temporary fallback to {fb_target} (90s).",
                        "level": "warn",
                        "ts": time.time(),
                    },
                )

    def _get_model_stall_count(self, model_id: str) -> int:
        key = str(model_id or "").strip().lower()
        with self._night_lock:
            return int(self._model_zero_stalls.get(key, 0))

    def _factual_zero_byte_hedge_sec(self, primary_model: str, prof: dict[str, Any]) -> float:
        """Return bytes=0 factual hedge threshold: 1.35s healthy, 1.15s after 1 prior stall."""
        configured = float(prof.get("hedge_trigger_sec", 2.1))
        if prof.get("_primary_cooldown_fallback"):
            return configured
        stalls = self._get_model_stall_count(primary_model)
        base_zero_sec = 1.15 if stalls >= 1 else 1.60
        return min(configured, base_zero_sec)

    def _record_night_turbo_outcome(self, model_id: str, bytes_received: int, *, succeeded: bool) -> None:
        """Record model outcome into the universal per-model 90s stall circuit breaker."""
        if succeeded and bytes_received > 0:
            self._record_model_success(model_id, bytes_received)
        elif int(bytes_received or 0) < 40 or not succeeded:
            self._record_model_stall(model_id, bytes_received)

    def is_spectator_stopped(self) -> bool:
        with self._spectator_lock:
            return self._spectator_stopped

    def set_spectator_stopped(self, stopped: bool) -> bool:
        with self._spectator_lock:
            self._spectator_stopped = bool(stopped)
            return self._spectator_stopped

    def _register_inflight_handle(self, *, is_spectator: bool) -> _InFlightHandle:
        with self._inflight_lock:
            self._inflight_seq += 1
            handle = _InFlightHandle(req_id=self._inflight_seq, is_spectator=bool(is_spectator))
            self._active_handles[handle.req_id] = handle
            return handle

    def _unregister_inflight_handle(self, handle: _InFlightHandle | None) -> None:
        if handle is None:
            return
        with self._inflight_lock:
            self._active_handles.pop(handle.req_id, None)

    def cancel_inflight(self, *, spectator_only: bool = True) -> int:
        """Immediately cancel active Phase-1/Phase-2 requests matching spectator_only scope."""
        cancelled_count = 0
        with self._inflight_lock:
            targets = [
                h
                for h in self._active_handles.values()
                if (not spectator_only) or h.is_spectator
            ]
        for h in targets:
            if not h.cancel_event.is_set():
                cancelled_count += 1
            h.cancel_all()

        with self._presolve_lock:
            for k in list(self._presolve_cache.keys()):
                entry = self._presolve_cache[k]
                if (not spectator_only) or entry.is_spectator:
                    is_unfinished = entry.result is None or (entry.future is not None and not entry.future.done())
                    if is_unfinished or spectator_only:
                        entry.cancel_all()
                        cancelled_count += 1
                        if is_unfinished:
                            self._presolve_cache.pop(k, None)
        if cancelled_count:
            scope = "SPECTATOR" if spectator_only else "ALL"
            print(f"[CANCEL-INFLIGHT | {scope}] Aborted {cancelled_count} active job(s)", flush=True)
        return cancelled_count

    def _cancel_other_active_presolves(self, profile_key: str, *, max_age_sec: float = 8.0) -> int:
        """Cancel all active or recent non-predicted Phase-1 pre-solve futures for profile_key."""
        now = time.time()
        cancelled_count = 0
        with self._presolve_lock:
            for k in list(self._presolve_cache.keys()):
                entry = self._presolve_cache[k]
                if entry.profile_key != profile_key:
                    continue
                is_predicted = entry.result is not None and getattr(entry.result, "status", "") == "PREDICTED"
                if is_predicted:
                    continue
                is_unfinished = entry.result is None or (entry.future is not None and not entry.future.done())
                is_recent = (now - entry.created_at) <= max_age_sec
                if is_unfinished or is_recent:
                    entry.cancel_all()
                    cancelled_count += 1
                    if is_unfinished:
                        self._presolve_cache.pop(k, None)
        return cancelled_count

    @property
    def pre_solve_cache(self) -> dict[str, _PreSolveCacheEntry]:
        """Return thread-guarded Phase-1 Question-Only pre-solve TTL cache."""
        return self._presolve_cache

    def clear_cache(self) -> None:
        with self._cache_lock:
            self._cache.clear()
            self._last_solved_cache.clear()
        with self._presolve_lock:
            for entry in self._presolve_cache.values():
                entry.cancel_all()
            self._presolve_cache.clear()
        clear_question_block_ocr_cache()

    def _prune_presolve_cache_locked(self, now: float | None = None) -> None:
        ts_now = time.time() if now is None else now
        expired = [
            k
            for k, entry in self._presolve_cache.items()
            if (ts_now - entry.created_at) >= PRESOLVE_CACHE_TTL_SEC
        ]
        for k in expired:
            old = self._presolve_cache.pop(k, None)
            if old is not None:
                old.cancel_all()

    def _find_presolve_entry(self, profile_key: str, question_text: str) -> tuple[_PreSolveCacheEntry | None, float]:
        """Find matching Phase-1 cache entry by exact key or fuzzy similarity/containment (>= 0.80)."""
        clean_lookup = strip_card_boilerplate(strip_spectator_banner_text(strip_ready_phase_lines(question_text or ""))) or (question_text or "")
        norm_q = normalize_question_for_match(clean_lookup)
        q_key = normalize_question_key(clean_lookup)
        if not q_key or not norm_q:
            return None, 0.0
        cache_id = f"{profile_key}:{q_key}"
        with self._presolve_lock:
            self._prune_presolve_cache_locked()
            exact = self._presolve_cache.get(cache_id)
            if exact is not None and (
                not exact.cancel_event.is_set()
                or (exact.result is not None and exact.result.status == "PREDICTED")
            ):
                return exact, 1.0
            best_entry: _PreSolveCacheEntry | None = None
            highest_sim = 0.0
            for entry in self._presolve_cache.values():
                if entry.profile_key != profile_key:
                    continue
                is_pred = entry.result is not None and entry.result.status == "PREDICTED"
                if entry.cancel_event.is_set() and not is_pred:
                    continue
                if entry.result is not None and entry.result.status in ("CANCELLED", "FAILED"):
                    continue
                sim = question_similarity(norm_q, entry.normalized_question)
                if sim > highest_sim:
                    highest_sim = sim
                    if sim >= PRESOLVE_FUZZY_THRESHOLD:
                        best_entry = entry
            return best_entry, highest_sim

    def _launch_bg_presearch(self, clean_q: str, ocr_text: str) -> None:
        """Pre-warm web search in background ($0 LLM cost) for Phase-1 deferred promo/local trivia."""
        norm_q = normalize_question_for_match(clean_q)
        if not norm_q:
            return
        with self._presearch_bg_lock:
            now_p = time.time()
            stale = [k for k, v in self._presearch_bg_cache.items() if (now_p - float(v.get("ts", 0.0))) >= 25.0]
            for k in stale:
                self._presearch_bg_cache.pop(k, None)
            if norm_q in self._presearch_bg_cache:
                return
            gen_q, lrc_q = extract_presearch_queries(clean_q or ocr_text)
            if not (gen_q or lrc_q):
                return

            def _run_bg() -> dict[str, Any]:
                return run_web_search(
                    query=gen_q or clean_q,
                    max_results=3,
                    timeout=2.4,
                    max_chars=800,
                    lrclib_query=lrc_q or None,
                    exact_phrase=lrc_q or None,
                )

            fut = self._executor.submit(_run_bg)
            self._presearch_bg_cache[norm_q] = {
                "norm_q": norm_q,
                "query": lrc_q or gen_q or clean_q,
                "ts": now_p,
                "future": fut,
            }
            print(f"[PRESEARCH-PREWARM] Started background search q='{(lrc_q or gen_q or clean_q)[:60]}' (0 quota)", flush=True)

    def _pop_bg_presearch(self, question_text: str) -> tuple[str | None, dict[str, Any] | None]:
        """Retrieve pre-warmed Phase-1 background web search evidence at 0ms Phase-2 search latency."""
        norm_q = normalize_question_for_match(question_text)
        if not norm_q:
            return None, None
        entry: dict[str, Any] | None = None
        with self._presearch_bg_lock:
            now_p = time.time()
            stale = [k for k, v in self._presearch_bg_cache.items() if (now_p - float(v.get("ts", 0.0))) >= 25.0]
            for k in stale:
                self._presearch_bg_cache.pop(k, None)
            entry = self._presearch_bg_cache.pop(norm_q, None)
            if entry is None:
                best_k = ""
                best_sim = 0.0
                for k, cand in self._presearch_bg_cache.items():
                    sim = question_similarity(norm_q, str(cand.get("norm_q") or k))
                    if sim >= PRESOLVE_FUZZY_THRESHOLD and sim > best_sim:
                        best_sim = sim
                        best_k = k
                if best_k:
                    entry = self._presearch_bg_cache.pop(best_k, None)
        if entry is None:
            return None, None
        fut = entry.get("future")
        if fut is None:
            return None, None
        try:
            s_res = fut.result(timeout=0.35)
        except Exception:
            return None, None
        if not isinstance(s_res, dict) or not (s_res.get("ok") and s_res.get("summary")):
            return None, None
        meta = {
            "query": str(entry.get("query") or ""),
            "elapsed_ms": int(s_res.get("elapsed_ms", 0)),
            "provider": str(s_res.get("provider", "") or ""),
            "diag": format_source_diag(s_res.get("source_diag") or {}),
            "results": s_res.get("results") or [],
        }
        return str(s_res["summary"]), meta

    def _find_solved_dedup(self, profile_key: str, question_text: str) -> tuple[dict[str, Any] | None, float]:
        """Look up recently solved full-card answer by fuzzy question similarity (>= 0.85, TTL 20s)."""
        norm_q = normalize_question_for_match(question_text)
        if not norm_q:
            return None, 0.0
        now = time.time()
        with self._cache_lock:
            stale = [
                k for k, v in self._last_solved_cache.items()
                if (now - float(v.get("ts", 0.0))) >= SOLVED_DEDUP_TTL_SEC
            ]
            for k in stale:
                self._last_solved_cache.pop(k, None)
            exact_k = f"{profile_key}:{norm_q}"
            if exact_k in self._last_solved_cache:
                return dict(self._last_solved_cache[exact_k]["payload"]), 1.0
            best_payload: dict[str, Any] | None = None
            best_sim = 0.0
            for item in self._last_solved_cache.values():
                if item.get("profile_key") != profile_key:
                    continue
                sim = question_similarity(norm_q, str(item.get("norm_q") or ""))
                if sim >= PRESOLVE_FUZZY_THRESHOLD and sim > best_sim:
                    best_sim = sim
                    best_payload = dict(item["payload"])
            return best_payload, best_sim

    def _purge_presolve_for_question(self, profile_key: str, question_text: str) -> int:
        """Purge and cancel matching presolve entries once a question is definitively solved."""
        norm_q = normalize_question_for_match(question_text)
        if not norm_q:
            return 0
        removed = 0
        with self._presolve_lock:
            to_drop: list[str] = []
            for key, entry in self._presolve_cache.items():
                if entry.profile_key != profile_key:
                    continue
                if entry.normalized_question == norm_q or question_similarity(norm_q, entry.normalized_question) >= PRESOLVE_FUZZY_THRESHOLD:
                    to_drop.append(key)
            for key in to_drop:
                entry = self._presolve_cache.pop(key, None)
                if entry is not None:
                    entry.cancel_all()
                    removed += 1
        return removed

    def _acquire_or_wait_phase2_inflight(
        self,
        profile_key: str,
        question_text: str,
    ) -> tuple[str, dict[str, Any], str | None]:
        """Single-flight lock for auto Phase-2 solves on the same question."""
        norm_q = normalize_question_for_match(question_text)
        if not norm_q:
            return "SKIP", {}, None
        now = time.time()
        with self._phase2_inflight_lock:
            stale = [
                k for k, v in self._phase2_inflight.items()
                if (now - float(v.get("ts", 0.0))) >= 12.0
            ]
            for k in stale:
                old = self._phase2_inflight.pop(k, None)
                if old is not None:
                    old["event"].set()
            exact_key = f"{profile_key}:{norm_q}"
            if exact_key in self._phase2_inflight:
                return "WAIT", self._phase2_inflight[exact_key], None
            for existing in self._phase2_inflight.values():
                if existing.get("profile_key") != profile_key:
                    continue
                if question_similarity(norm_q, str(existing.get("norm_q") or "")) >= 0.85:
                    return "WAIT", existing, None
            new_entry: dict[str, Any] = {
                "profile_key": profile_key,
                "norm_q": norm_q,
                "event": threading.Event(),
                "result": None,
                "status": 200,
                "ts": now,
            }
            self._phase2_inflight[exact_key] = new_entry
            return "OWNER", new_entry, exact_key

    def _release_phase2_inflight(
        self,
        slot_key: str | None,
        payload: dict[str, Any] | None = None,
        status: int = 200,
    ) -> None:
        if not slot_key:
            return
        with self._phase2_inflight_lock:
            entry = self._phase2_inflight.pop(slot_key, None)
            if entry is not None:
                if payload is not None:
                    entry["result"] = dict(payload)
                    entry["status"] = status
                entry["event"].set()

    def _record_solved_dedup(self, profile_key: str, question_text: str, payload_out: dict[str, Any]) -> None:
        norm_q = normalize_question_for_match(question_text)
        if not norm_q:
            return
        self._purge_presolve_for_question(profile_key, question_text)
        now = time.time()
        with self._cache_lock:
            self._last_solved_cache[f"{profile_key}:{norm_q}"] = {
                "profile_key": profile_key,
                "norm_q": norm_q,
                "payload": dict(payload_out),
                "ts": now,
            }

    def get_stats_snapshot(self, profile_key: str | None = None) -> dict[str, Any]:
        prof = get_profile(profile_key or DEFAULT_PROFILE)
        primary_m = prof["primary_model"]
        backup_m = prof.get("backup_model") or BACKUP_MODEL
        snap: dict[str, Any] = {
            "primary": get_model_state_snapshot(primary_m),
            "backup": get_model_state_snapshot(backup_m),
        }
        ensemble_cfg = prof.get("ensemble_models")
        if isinstance(ensemble_cfg, list) and ensemble_cfg:
            snap["ensemble"] = [
                get_model_state_snapshot(str(m.get("model_id", "")))
                for m in ensemble_cfg
                if m.get("model_id")
            ]
        return snap

    def _solve_tri_ensemble(
        self,
        *,
        img_bytes: bytes | None,
        b64_img: str | None,
        text_prompt: str | None,
        payload_mode: str,
        prof: dict[str, Any],
        s_mode: str,
        mime_type: str,
        hard_deadline: float,
        t_start: float,
        presearch_evidence: str | None,
        presearch_meta: dict[str, Any] | None,
        errors: list[str],
        riddle_mode: str | bool = "",
        risk_reason: str = "standard",
        ocr_options: dict[str, str] | None = None,
        presolve_en_idioms: list[str] | None = None,
        external_handle: _InFlightHandle | None = None,
        wordplay_seeds: dict[str, Any] | None = None,
        verified_match_letter: str = "",
    ) -> tuple[dict[str, Any] | None, str, bool]:
        """Run Cross-Provider Tri-Ensemble with Smart Arbiter Escalation, Domain-Aware Tie-Break, and Google-Stall Backup."""
        pre_llm_s = max(0.0, time.time() - t_start)
        wall_riddle_cutoff_sec = _wall_aware_riddle_cutoff_sec(pre_llm_s)
        wall_vision_cutoff_sec = max(2.20, 4.10 - pre_llm_s)
        riddle_norm = str(riddle_mode or "").strip().lower()
        risk_lower = str(risk_reason or "").strip().lower()
        is_riddle_pun = (riddle_norm in ("pun", "true", "riddle_pun")) or risk_lower.startswith("riddle_pun:")
        is_riddle_joke = (riddle_norm in ("joke", "riddle_joke")) or risk_lower.startswith("riddle_joke:")
        is_riddle_state = (riddle_norm in ("state", "riddle_state")) or risk_lower.startswith("riddle_state:")
        is_riddle_risk = is_riddle_pun or is_riddle_joke or is_riddle_state
        is_deep_risk = is_riddle_pun or is_riddle_joke or risk_lower.startswith(
            ("cipher_decode:", "lyric_pop:", "lyric_translation:", "emoji_visual_puzzle:", "pop_culture_media:")
        )
        arbiter_prefixes = tuple(
            str(p).strip().lower()
            for p in (
                prof.get("arbiter_immediate_risk_prefixes")
                or (
                    "lyric_pop:",
                    "lyric_translation:",
                    "cipher_decode:",
                    "riddle_pun:",
                    "riddle_state:",
                    "riddle_joke:",
                    "trick_logic:",
                    "emoji_visual_puzzle:",
                    "pop_culture_media:",
                )
            )
        )
        is_high_complexity_risk = is_riddle_risk or risk_lower.startswith(arbiter_prefixes)
        raw_members = list(prof.get("ensemble_models") or [])
        if not raw_members:
            raw_members = [
                {
                    "model_id": prof.get("primary_model", "qwen4-max"),
                    "label": "Qwen4-Max",
                    "provider": "alibaba",
                    "code": "Q4",
                    "reasoning_effort": prof.get("reasoning_effort"),
                    "max_tokens": int(prof.get("max_tokens", 1024)),
                    "priority": 1,
                }
            ]
        provider_priority = list(prof.get("ensemble_provider_priority") or ["alibaba", "google", "openai"])
        if is_riddle_pun or is_riddle_joke or is_riddle_state:
            base_cutoff_sec = float(prof.get("riddle_dual_cutoff_sec", 3.80))
            if is_riddle_pun or is_riddle_joke:
                base_cutoff_sec = min(base_cutoff_sec, wall_riddle_cutoff_sec)
        elif is_high_complexity_risk:
            base_cutoff_sec = float(prof.get("risky_dual_cutoff_sec", 4.8))
            if payload_mode == "VISION":
                base_cutoff_sec = min(base_cutoff_sec, wall_vision_cutoff_sec)
        else:
            base_cutoff_sec = float(prof.get("ensemble_cutoff_sec", ENSEMBLE_CUTOFF_SEC))
        ensemble_cutoff = min(
            t_start + base_cutoff_sec,
            hard_deadline - 0.25,
        )
        zero_result_stop = min(
            t_start + float(prof.get("zero_result_deadline_sec", 5.05)),
            hard_deadline - 0.1,
        )

        slots: list[dict[str, Any]] = []
        for idx, member in enumerate(raw_members):
            mid = str(member.get("model_id") or "")
            if not mid:
                continue
            swapped_to_g35l = False
            swapped_to_claude = False
            if (
                payload_mode != "VISION"
                and (is_riddle_pun or is_riddle_joke or risk_lower.startswith("lyric_translation:") or risk_lower.startswith("exclusion_odd_one_out:"))
                and "luna" in mid.lower()
            ):
                g35_ok = (not get_model_caps("gemini/gemini-3.5-flash-lite").disabled) and (not is_model_in_cooldown("gemini/gemini-3.5-flash-lite")[0]) and (not self._is_model_in_cooldown("gemini/gemini-3.5-flash-lite"))
                if g35_ok:
                    mid = "gemini/gemini-3.5-flash-lite"
                    swapped_to_g35l = True
                else:
                    mid = "claude-haiku-5-5"
                    swapped_to_claude = True
            elif (
                payload_mode != "VISION"
                and (self._is_model_in_cooldown(mid) or is_model_in_cooldown(mid)[0])
            ):
                haiku_cd = self._is_model_in_cooldown("claude-haiku-5-5") or is_model_in_cooldown("claude-haiku-5-5")[0] or get_model_caps("claude-haiku-5-5").disabled
                if not haiku_cd and "haiku" not in mid.lower():
                    mid = "claude-haiku-5-5"
                    swapped_to_claude = True
                elif not get_model_caps("gemini/gemini-3.5-flash-lite").disabled and "3.5-flash-lite" not in mid.lower():
                    mid = "gemini/gemini-3.5-flash-lite"
                    swapped_to_g35l = True
            thinking_budget: int | None = None
            vis_fb_mid = str(member.get("vision_fallback_model") or "")
            spec = get_model_spec(mid)
            is_bad_vision_model = ("luna" in mid.lower()) or ("deepseek" in mid.lower()) or (not get_model_caps(mid).vision)
            if payload_mode == "VISION" and is_bad_vision_model:
                _lite_ok_v = (
                    (not get_model_caps("gemini/gemini-3.5-flash-lite").disabled)
                    and (not is_model_in_cooldown("gemini/gemini-3.5-flash-lite")[0])
                    and (not self._is_model_in_cooldown("gemini/gemini-3.5-flash-lite"))
                )
                if "luna" in mid.lower() and _lite_ok_v:
                    # Fast t=0 vision seat: lite replaces the non-vision Luna seat (arithmetic/emoji/all vision solves).
                    mid = "gemini/gemini-3.5-flash-lite"
                elif prof.get("_arithmetic_vision") and "luna" in mid.lower():
                    mid = "gemini/gemini-3.5-flash-lite"  # arithmetic escalation: lite re-reads the QUESTION BLOCK
                else:
                    mid = vis_fb_mid or ("claude-haiku-5-5" if "haiku" not in mid.lower() else "gemini/gemini-3.8-flash")
                spec = get_model_spec(mid)
                label = str(member.get("vision_fallback_label") or spec.get("short") or mid)
                code = str(member.get("vision_fallback_code") or spec.get("provider_code") or mid[0].upper())
                effort = None if "haiku" in mid.lower() else member.get("vision_fallback_reasoning_effort", spec.get("default_reasoning_effort"))
                default_mtok = int(spec.get("default_max_tokens", 640 if "haiku" in mid.lower() else 320))
                max_tok = max(640, int(member.get("vision_fallback_max_tokens", 640))) if "haiku" in mid.lower() else int(member.get("vision_fallback_max_tokens", default_mtok))
                if "haiku" in mid.lower():
                    thinking_budget = 0
                vis_fb_mid = ""
                if "3.5-flash-lite" in mid.lower():
                    label = "G3.5-Lite"
                    code = "G3.5L"
                    effort = None
                    thinking_budget = 0
                    max_tok = 240
            else:
                if swapped_to_g35l:
                    label = "G3.5-Lite"
                    code = "G3.5L"
                    effort = None
                    thinking_budget = 0
                    max_tok = 240
                else:
                    label = str(spec.get("short") or mid) if swapped_to_claude else str(member.get("label") or spec.get("vote_label") or spec.get("short") or mid)
                    code = str(spec.get("vote_label") or spec.get("provider_code") or "Haiku") if swapped_to_claude else str(member.get("code") or spec.get("provider_code") or mid[0].upper())
                    effort = None if swapped_to_claude else member.get("reasoning_effort", spec.get("default_reasoning_effort"))
                    if swapped_to_claude:
                        thinking_budget = 0
                    default_mtok = int(spec.get("default_max_tokens", 768 if (effort and str(effort).lower() != "none") else 320))
                    max_tok = int(member.get("max_tokens", default_mtok))
                if is_deep_risk and "qwen4-max" in mid.lower():
                    max_tok = max(max_tok, 1024)
                if (is_riddle_joke or is_riddle_pun) and "qwen4-max" in mid.lower():
                    effort = None
                    max_tok = 360
                    thinking_budget = 80
                if _is_gemini_pro_flash(mid):
                    effort = "low"
                    thinking_budget = None
                    max_tok = 420 if (is_riddle_joke or is_riddle_pun or is_riddle_state) else (360 if payload_mode == "VISION" else 280)
                if "haiku" in mid.lower() and payload_mode == "VISION":
                    thinking_budget = 0
                    effort = None
                    max_tok = max(max_tok, 640)

            provider = (
                "google"
                if swapped_to_g35l
                else (str(spec.get("provider") or "anthropic").lower() if swapped_to_claude else str(member.get("provider") or spec.get("provider") or "openai").lower())
            )
            if "haiku" in mid.lower() and payload_mode != "VISION":
                haiku_floor = 768 if (is_deep_risk or is_riddle_risk or risk_lower.startswith("math_word:")) else 640
                max_tok = max(max_tok, haiku_floor)
                thinking_budget = 0
                effort = None
            slots.append(
                {
                    "idx": idx,
                    "model_id": mid,
                    "label": label,
                    "provider": provider,
                    "code": code,
                    "provider_rank": provider_priority.index(provider) if provider in provider_priority else 99,
                    "priority": int(member.get("priority", idx + 1)),
                    "effort": effort,
                    "max_tokens": max_tok,
                    "thinking_budget": thinking_budget,
                    "vision_fallback_model": vis_fb_mid,
                    "vision_fallback_label": str(member.get("vision_fallback_label") or "GPT-4o"),
                    "vision_fallback_code": str(member.get("vision_fallback_code") or "4o"),
                    "vision_fallback_max_tokens": int(member.get("vision_fallback_max_tokens", 320)),
                    "vision_fallback_reasoning_effort": member.get("vision_fallback_reasoning_effort"),
                    "vis_fb_attempted": False,
                    "prog": CallProgress(model_id=mid),
                    "cancel_event": threading.Event(),
                }
            )

        if not slots:
            return None, "PRIMARY", False

        slots_by_idx = {s["idx"]: s for s in slots}
        usable_slots = [
            s
            for s in slots
            if not get_model_caps(s["model_id"]).disabled
            and not is_model_in_cooldown(s["model_id"])[0]
            and not self._is_model_in_cooldown(s["model_id"])
        ]
        if not usable_slots:
            usable_slots = [s for s in slots if not get_model_caps(s["model_id"]).disabled]
        if not usable_slots:
            return None, "PRIMARY", False

        arbiter_slot = (
            next((s for s in usable_slots if s["priority"] == 1), None)
            if len(usable_slots) >= 3
            else None
        )
        arbiter_idx = arbiter_slot["idx"] if arbiter_slot is not None else -1
        core_slots = [s for s in usable_slots if s is not arbiter_slot]

        pending: dict[Future[dict[str, Any]], int] = {}
        completed: dict[int, dict[str, Any]] = {}
        failed: dict[int, str] = {}
        launched_idxs: set[int] = set()
        arbiter_launched = False
        fast_backup_launched = False
        first_vote_at: float | None = None
        split_detected_at: float | None = None
        pun_auto_computed = False
        pun_auto_cached: dict[str, dict[str, Any]] = {}

        def _submit_slot(sl: dict[str, Any]) -> Future[dict[str, Any]]:
            if external_handle is not None:
                external_handle.register_seat(sl["cancel_event"], sl["prog"])
            m_prof = {
                **prof,
                "thinking_enabled": bool(sl.get("thinking_budget")) or (bool(sl["effort"]) and str(sl["effort"]).lower() != "none"),
                "reasoning_effort": sl["effort"],
                "max_tokens": sl["max_tokens"],
                "stream": True,
                "use_json_schema": bool(prof.get("use_json_schema", False)),
            }
            if sl.get("thinking_budget") is not None:
                m_prof["thinking_budget"] = int(sl["thinking_budget"])
                m_prof["bypass_thinking_floor"] = True
            else:
                m_prof.pop("thinking_budget", None)
            submit_kw: dict[str, Any] = {
                "model_id": sl["model_id"],
                "img_bytes": img_bytes if payload_mode == "VISION" else None,
                "b64_img": b64_img if payload_mode == "VISION" else None,
                "profile": m_prof,
                "search_mode": s_mode,
                "hard_deadline": hard_deadline,
                "fresh_connection": True,
                "fresh_socket": True,
                "mime_type": mime_type,
                "progress": sl["prog"],
                "presearch_evidence": presearch_evidence,
                "presearch_meta": presearch_meta,
                "cancel_event": sl["cancel_event"],
                "text_prompt": text_prompt if payload_mode == "TEXT-ONLY" else None,
                "riddle_mode": riddle_mode,
                "archetype_tag": risk_reason,
            }
            if wordplay_seeds:
                submit_kw["wordplay_seeds"] = wordplay_seeds
            if payload_mode == "VISION" and sl.get("vision_fallback_model") and not sl.get("vis_fb_attempted"):
                submit_kw["fail_on_vision_400"] = True
            return self._executor.submit(self.client.complete_quiz, **submit_kw)

        def _launch_slot(sl: dict[str, Any]) -> None:
            sl["submitted_at"] = time.time()
            pending[_submit_slot(sl)] = sl["idx"]
            launched_idxs.add(sl["idx"])

        if (
            not is_high_complexity_risk
            and bool(prof.get("factual_2vendor_mode", False))
            and payload_mode != "VISION"
        ):
            def _p2w_healthy(m: str) -> bool:
                return (
                    bool(m)
                    and not get_model_caps(m).disabled
                    and not is_model_in_cooldown(m)[0]
                    and not self._is_model_in_cooldown(m)
                )

            luna_in_cd = not _p2w_healthy("gpt-6-luna")
            p1_fb = "claude-haiku-5-5" if _p2w_healthy("claude-haiku-5-5") else "gemini/gemini-3.8-flash"
            p1_mid = NIGHT_TURBO_MODEL if prof.get("_night_turbo_applied") else (p1_fb if luna_in_cd else "gpt-6-luna")
            if p1_mid == NIGHT_TURBO_MODEL and not _p2w_healthy(p1_mid):
                p1_mid = p1_fb if luna_in_cd else "gpt-6-luna"
            p1_spec = get_model_spec(p1_mid)
            p1_slot = {
                "idx": 0,
                "model_id": p1_mid,
                "label": str(p1_spec.get("short") or p1_mid),
                "provider": str(p1_spec.get("provider") or "openai").lower(),
                "code": str(p1_spec.get("vote_label") or p1_spec.get("provider_code") or "Luna"),
                "provider_rank": 1,
                "priority": 2,
                "effort": "low" if _is_gemini_pro_flash(p1_mid) else None,
                "max_tokens": 280 if _is_gemini_pro_flash(p1_mid) else (640 if "haiku" in p1_mid.lower() else 280),
                "thinking_budget": None if _is_gemini_pro_flash(p1_mid) else 0,
                "vision_fallback_model": "claude-haiku-5-5",
                "vision_fallback_label": "Haiku-5.5",
                "vision_fallback_code": "Haiku",
                "vision_fallback_max_tokens": 640,
                "vision_fallback_reasoning_effort": None,
                "vis_fb_attempted": False,
                "prog": CallProgress(model_id=p1_mid),
                "cancel_event": threading.Event(),
            }
            p2_mid = "gemini/gemini-3.5-flash-lite" if _p2w_healthy("gemini/gemini-3.5-flash-lite") else "claude-haiku-5-5"
            p2_is_g35 = "3.5-flash-lite" in p2_mid.lower()
            p2_slot = {
                "idx": 1,
                "model_id": p2_mid,
                "label": "G3.5-Lite" if p2_is_g35 else "Haiku-5.5",
                "provider": "google" if p2_is_g35 else "anthropic",
                "code": "G3.5L" if p2_is_g35 else "Haiku",
                "provider_rank": 2,
                "priority": 3,
                "effort": None,
                "max_tokens": 220 if p2_is_g35 else (768 if risk_lower.startswith("math_word:") else 640),
                "thinking_budget": 0,
                "vision_fallback_model": "qwen4-max",
                "vision_fallback_label": "Qwen4-Max",
                "vision_fallback_code": "Q4",
                "vision_fallback_max_tokens": 512,
                "vision_fallback_reasoning_effort": None,
                "vis_fb_attempted": False,
                "prog": CallProgress(model_id=p2_mid),
                "cancel_event": threading.Event(),
            }
            if not _is_gemini_pro_flash(p1_mid) and _p2w_healthy("gemini/gemini-3.8-flash"):
                tie_mid = "gemini/gemini-3.8-flash"
            elif p1_mid != "claude-haiku-5-5" and p2_mid != "claude-haiku-5-5" and _p2w_healthy("claude-haiku-5-5"):
                tie_mid = "claude-haiku-5-5"
            else:
                tie_mid = "qwen4-max"
            tie_spec = get_model_spec(tie_mid)
            tie_slot = {
                "idx": 2,
                "model_id": tie_mid,
                "label": str(tie_spec.get("short") or tie_mid),
                "provider": str(tie_spec.get("provider") or "google").lower(),
                "code": str(tie_spec.get("vote_label") or tie_spec.get("provider_code") or "G3.8"),
                "provider_rank": 0,
                "priority": 1,
                "effort": "low" if _is_gemini_pro_flash(tie_mid) else None,
                "max_tokens": 280 if _is_gemini_pro_flash(tie_mid) else (640 if "haiku" in tie_mid.lower() else 512),
                "thinking_budget": None if _is_gemini_pro_flash(tie_mid) else (0 if "haiku" in tie_mid.lower() else 80),
                "vision_fallback_model": "qwen4-max",
                "vision_fallback_label": "Qwen4-Max",
                "vision_fallback_code": "Q4",
                "vision_fallback_max_tokens": 512,
                "vision_fallback_reasoning_effort": None,
                "vis_fb_attempted": False,
                "prog": CallProgress(model_id=tie_mid),
                "cancel_event": threading.Event(),
            }
            core_slots = [p1_slot, p2_slot]
            arbiter_slot = tie_slot
            arbiter_idx = tie_slot["idx"]
            usable_slots = [s for s in (tie_slot, p1_slot, p2_slot) if not get_model_caps(s["model_id"]).disabled]
            slots = [tie_slot, p1_slot, p2_slot]
            slots_by_idx = {s["idx"]: s for s in slots}
        # Strict dedupe: no model ID may occupy two concurrent tri seats after substitution.
        _seen_tri_models: set[str] = set()
        for _tslot in ([arbiter_slot] if arbiter_slot is not None else []) + [s for s in core_slots if s is not arbiter_slot]:
            _tmid = str(_tslot.get("model_id") or "")
            if _tmid.lower() in _seen_tri_models:
                for _cand in ("gemini/gemini-3.5-flash-lite", "gemini/gemini-3.8-flash", "qwen4-max", "claude-haiku-5-5"):
                    _ccaps = get_model_caps(_cand)
                    _cin_cd, _ = is_model_in_cooldown(_cand)
                    if _cand.lower() in _seen_tri_models or _ccaps.disabled or _cin_cd or self._is_model_in_cooldown(_cand):
                        continue
                    if payload_mode == "VISION" and not _ccaps.vision:
                        continue
                    _tslot["model_id"] = _cand
                    _tslot["prog"] = CallProgress(model_id=_cand)
                    _tspec = get_model_spec(_cand)
                    _tslot["label"] = str(_tspec.get("short") or _cand)
                    _tslot["code"] = str(_tspec.get("vote_label") or _tspec.get("provider_code") or _cand[0].upper())
                    _tslot["provider"] = str(_tspec.get("provider") or "openai").lower()
                    if "3.5-flash-lite" in _cand.lower():
                        _tslot["effort"] = None
                        _tslot["max_tokens"] = 240
                        _tslot["thinking_budget"] = 0
                    break
            _seen_tri_models.add(str(_tslot.get("model_id") or "").lower())

        if arbiter_slot is not None and not is_high_complexity_risk:
            for s in core_slots:
                _launch_slot(s)
            launch_desc = " + ".join(f"{s['code']}:{s['label']}" for s in core_slots)
            print(
                f"[TRI-LAUNCH | {payload_mode}] {launch_desc} [Arbiter {arbiter_slot['code']} on-demand] "
                f"(cutoff={max(0.0, ensemble_cutoff - t_start):.2f}s)",
                flush=True,
            )
        else:
            for s in usable_slots:
                _launch_slot(s)
            arbiter_launched = arbiter_slot is not None
            launch_desc = " + ".join(f"{s['code']}:{s['label']}" for s in usable_slots)
            print(
                f"[TRI-LAUNCH | {payload_mode}] {launch_desc} (cutoff={max(0.0, ensemble_cutoff - t_start):.2f}s)",
                flush=True,
            )

        cutoff_span = max(0.05, ensemble_cutoff - t_start)
        effective_stall_trigger = min(
            float(prof.get("arbiter_stall_trigger_sec", 2.6)),
            max(0.05, cutoff_span * 0.45),
        )
        symmetric_backup_trigger = float(prof.get("symmetric_stall_backup_sec", 3.6))
        split_zero_byte_grace_sec = float(prof.get("split_zero_byte_grace_sec", 2.2))
        split_zero_byte_cap_sec = float(prof.get("split_zero_byte_cap_sec", 5.8))
        single_zero_byte_release_sec = float(prof.get("single_zero_byte_release_sec", 5.4))
        complex_single_zero_byte_release_sec = float(prof.get("complex_single_zero_byte_release_sec", 6.2))

        def _maybe_launch_arbiter(reason: str) -> bool:
            nonlocal arbiter_launched
            if arbiter_slot is None or arbiter_launched:
                return False
            now_a = time.time()
            if now_a >= ensemble_cutoff - 0.02:
                return False
            arbiter_launched = True
            _launch_slot(arbiter_slot)
            print(
                f"[TRI-ARBITER-ESCALATE] Launching {arbiter_slot['code']}:{arbiter_slot['label']} "
                f"(reason={reason}, t={now_a - t_start:.2f}s)",
                flush=True,
            )
            return True

        def _remaining_active_stalled_at_zero(sole_idx: int) -> bool:
            other_launched = [slots_by_idx[si] for si in launched_idxs if si != sole_idx]
            if not other_launched:
                return False
            return all(
                (sl["idx"] in failed) or (sl["prog"].snapshot()["bytes_received"] == 0)
                for sl in other_launched
            )

        def _maybe_launch_fast_backup(elapsed_t: float) -> bool:
            nonlocal fast_backup_launched
            if fast_backup_launched:
                return False
            b_mid = str(prof.get("fast_backup_model") or "gemini/gemini-3.5-flash-lite")
            used_fallback_b = False
            b_invalid = get_model_caps(b_mid).disabled or is_model_in_cooldown(b_mid)[0] or self._is_model_in_cooldown(b_mid) or any(s["model_id"] == b_mid for s in slots)
            if b_invalid:
                picked_b = ""
                for cand_b in ("gemini/gemini-3.5-flash-lite", "claude-haiku-5-5", "gemini/gemini-3.8-flash"):
                    if (
                        cand_b != b_mid
                        and not get_model_caps(cand_b).disabled
                        and not is_model_in_cooldown(cand_b)[0]
                        and not self._is_model_in_cooldown(cand_b)
                        and not any(s["model_id"] == cand_b for s in slots)
                    ):
                        picked_b = cand_b
                        break
                if picked_b:
                    b_mid = picked_b
                    used_fallback_b = True
                else:
                    return False
            if time.time() >= ensemble_cutoff - 0.15:
                return False
            b_spec = get_model_spec(b_mid)
            b_code = (
                str(b_spec.get("vote_label") or b_spec.get("provider_code") or "G3.5L")
                if used_fallback_b
                else str(prof.get("fast_backup_code") or b_spec.get("vote_label") or b_spec.get("provider_code") or "G3.5L")
            )
            b_label = (
                str(b_spec.get("short") or b_mid)
                if used_fallback_b
                else str(prof.get("fast_backup_label") or b_spec.get("short") or b_mid)
            )
            b_provider = str(b_spec.get("provider") or "google").lower()
            b_effort = prof.get("fast_backup_reasoning_effort", None)
            b_tb = int(prof.get("fast_backup_thinking_budget", 0))
            b_max_tok = 640 if "haiku" in b_mid.lower() else int(prof.get("fast_backup_max_tokens", 200))
            if "3.5-flash-lite" in b_mid.lower():
                b_effort = None
                b_tb = 0
            b_idx = max(slots_by_idx.keys(), default=-1) + 1
            b_slot: dict[str, Any] = {
                "idx": b_idx,
                "model_id": b_mid,
                "label": b_label,
                "provider": b_provider,
                "code": b_code,
                "provider_rank": provider_priority.index(b_provider) if b_provider in provider_priority else 99,
                "priority": 4,
                "effort": b_effort,
                "thinking_budget": b_tb,
                "max_tokens": b_max_tok,
                "vision_fallback_model": "",
                "vision_fallback_label": "GPT-4o",
                "vision_fallback_code": "4o",
                "vision_fallback_max_tokens": 320,
                "vision_fallback_reasoning_effort": None,
                "vis_fb_attempted": True,
                "prog": CallProgress(model_id=b_mid),
                "cancel_event": threading.Event(),
            }
            slots.append(b_slot)
            usable_slots.append(b_slot)
            slots_by_idx[b_idx] = b_slot
            fast_backup_launched = True
            print(
                f"[TRI-BACKUP-FAST] Pending/slow seats at t={elapsed_t:.2f}s (votes={len(completed)}) -> launching fresh {b_code} backup",
                flush=True,
            )
            _launch_slot(b_slot)
            return True

        def _get_pun_auto(
            results_list: list[dict[str, Any]],
            card_opts_in: dict[str, str],
        ) -> dict[str, dict[str, Any]]:
            nonlocal pun_auto_computed, pun_auto_cached
            if not pun_auto_computed:
                pun_auto_cached = _compute_auto_phonetic_pun(
                    results_list,
                    card_opts_in,
                    extra_idioms=presolve_en_idioms,
                )
                pun_auto_computed = True
            return pun_auto_cached

        def _priority_key(slot_idx: int, res: dict[str, Any]) -> tuple[int, int, int, int]:
            sl = slots_by_idx[slot_idx]
            tier_score = TIER_SCORE_MAP.get(str(res.get("confidence_tier") or "HIGH_LOGIC"), 89)
            return (sl["priority"], sl["provider_rank"], -tier_score, sl["idx"])

        def _format_votes(extra_partial_votes: dict[int, str] | None = None) -> tuple[dict[str, str], str]:
            v_dict: dict[str, str] = {}
            parts: list[str] = []
            for sl in slots:
                si = sl["idx"]
                if si in completed:
                    val = str(completed[si]["letter"])
                elif extra_partial_votes and si in extra_partial_votes:
                    val = f"{extra_partial_votes[si]}~"
                elif si in failed:
                    val = "X"
                else:
                    val = "-"
                v_dict[sl["code"]] = val
                parts.append(f"{sl['code']}:{val}")
            return v_dict, " ".join(parts)

        def _cancel_pending(reason_label: str = "cutoff", allow_salvage: bool = False) -> list[str]:
            cancelled: list[str] = []
            now_c = time.time()
            for f_rem, si in list(pending.items()):
                sl = slots_by_idx[si]
                snap_c = sl["prog"].snapshot()
                salvaged = (
                    salvage_stream_buffer_vote(
                        snap_c["content_buf"],
                        snap_c["reasoning_buf"],
                        model_id=sl["model_id"],
                    )
                    if allow_salvage
                    else None
                )
                if salvaged is not None:
                    completed[si] = salvaged
                    print(
                        f"[BUFFER-SALVAGE {sl['code']}] Promoted valid JSON vote={salvaged['letter']} "
                        f"from {snap_c['bytes_received']}B buffer (t={now_c - t_start:.2f}s)",
                        flush=True,
                    )
                else:
                    rb_c = int(snap_c.get("reasoning_bytes", 0) or 0)
                    rb_tag = f", rbytes={rb_c}" if rb_c > 0 else ""
                    print(
                        f"[CONCURRENT-DROP {sl['code']}] {reason_label} (bytes={snap_c['bytes_received']}{rb_tag}, t={now_c - t_start:.2f}s)",
                        flush=True,
                    )
                    elapsed_c = now_c - float(sl.get("submitted_at") or t_start)
                    if snap_c["bytes_received"] < 40 and elapsed_c >= 1.50:
                        self._record_model_stall(sl["model_id"], snap_c["bytes_received"], elapsed_sec=elapsed_c)
                self._turn_dropped_models.add(str(sl["model_id"] or "").strip().lower())
                sl["cancel_event"].set()
                threading.Thread(target=sl["prog"].abort_stream, daemon=True).start()
                f_rem.cancel()
                cancelled.append(sl["model_id"])
            if pending and hasattr(self.client, "mark_sibling_aborted"):
                self.client.mark_sibling_aborted()
            pending.clear()
            return cancelled

        def _is_weak_joke_vote(si: int, res: dict[str, Any]) -> bool:
            tier_u = str(res.get("confidence_tier") or "HIGH_LOGIC").strip().upper()
            ps_u = str(res.get("punchline_strength") or "").strip().upper()
            sl_meta = slots_by_idx.get(si, {})
            is_non_thinking_backup = (
                int(sl_meta.get("priority", 0)) >= 4
                and not int(sl_meta.get("thinking_budget", 0) or 0)
                and sl_meta.get("effort") is None
            )
            return tier_u == "LOW_GUESS" or ps_u == "STRETCHED_OR_LITERAL" or is_non_thinking_backup

        def _find_majority() -> tuple[str | None, list[int]]:
            buckets: dict[str, list[int]] = {}
            for si, res in completed.items():
                ltr = str(res.get("letter") or "")
                if ltr in ("A", "B", "C", "D"):
                    buckets.setdefault(ltr, []).append(si)
            best_ltr: str | None = None
            best_idxs: list[int] = []
            for ltr, idxs in buckets.items():
                if len(idxs) >= 2 and len(idxs) > len(best_idxs):
                    if (is_riddle_joke or is_riddle_pun) and all(
                        _is_weak_joke_vote(si, completed[si]) for si in idxs
                    ):
                        has_strong_other = any(
                            str(ores.get("letter") or "") != ltr and not _is_weak_joke_vote(oi, ores)
                            for oi, ores in completed.items()
                        )
                        has_flagship_pending = any(
                            int(slots_by_idx.get(psi, {}).get("priority", 99)) <= 3
                            for psi in pending.values()
                        )
                        if has_strong_other or has_flagship_pending:
                            continue
                    best_ltr = ltr
                    best_idxs = idxs
            if best_ltr is None:
                return None, []
            ordered = sorted(best_idxs, key=lambda si: _priority_key(si, completed[si]))
            return best_ltr, ordered

        def _select_weighted_winner() -> int:
            arbiter_present = arbiter_idx in completed
            if is_riddle_pun:
                card_opts_w = dict(ocr_options or {})
                for r in completed.values():
                    card_opts_w.update(r.get("options") or {})
                auto_w = _get_pun_auto(list(completed.values()), card_opts_w)
                scan_hits = [
                    si
                    for si, r in completed.items()
                    if _phonetic_scan_matches_letter(r)
                    or str(r.get("letter") or "").strip().upper()[:1] in auto_w
                ]
                if scan_hits:
                    return min(scan_hits, key=lambda si: _priority_key(si, completed[si]))
                if not arbiter_present and len(completed) >= 2:
                    tier_ranks = {
                        si: _EPISTEMIC_TIER_RANK.get(
                            str(r.get("confidence_tier") or "HIGH_LOGIC").strip().upper(),
                            3,
                        )
                        for si, r in completed.items()
                    }
                    max_rank = max(tier_ranks.values())
                    min_rank = min(tier_ranks.values())
                    top_idxs = [si for si, rk in tier_ranks.items() if rk == max_rank]
                    if len(top_idxs) == 1:
                        w_si = top_idxs[0]
                        if max_rank >= 4 and min_rank <= 2:
                            completed[w_si]["tier_override"] = True
                        return w_si
                reason_hits = [
                    si
                    for si, r in completed.items()
                    if _reasoning_detects_phonetic_pun(str(r.get("reasoning") or ""))
                    or _classify_punchline_mechanism(r)[0]
                ]
                if reason_hits:
                    return min(reason_hits, key=lambda si: _priority_key(si, completed[si]))
                return min(completed.keys(), key=lambda si: _priority_key(si, completed[si]))

            if is_riddle_joke:
                _ps_rank = {"EXACT_CLASSIC_PUN": 3, "PLAUSIBLE_PUN": 2, "": 1, "STRETCHED_OR_LITERAL": 0}

                def _joke_seat_rank(si: int) -> tuple[int, int, int, int, int, int, tuple[int, int, int, int]]:
                    res = completed[si]
                    tier_u = str(res.get("confidence_tier") or "HIGH_LOGIC").strip().upper()
                    ps_u = str(res.get("punchline_strength") or "").strip().upper()
                    is_strong = 1 if (tier_u != "LOW_GUESS" and ps_u != "STRETCHED_OR_LITERAL" and not _is_weak_joke_vote(si, res)) else 0
                    ps_val = _ps_rank.get(ps_u, 1)
                    tier_val = _EPISTEMIC_TIER_RANK.get(tier_u, 3)
                    is_conc = 1 if _classify_punchline_mechanism(res)[0] else 0
                    is_amb = 1 if str(res.get("question_type") or "").strip().upper() == "PUN_JOKE_AMBIGUOUS" else 0
                    mid_s = str(res.get("model") or slots_by_idx.get(si, {}).get("model_id") or "").lower()
                    is_g35 = 1 if _is_gemini_pro_flash(mid_s) else 0
                    return (-is_strong, -ps_val, -tier_val, -is_conc, -is_amb, -is_g35, _priority_key(si, res))

                return min(completed.keys(), key=_joke_seat_rank)

            if arbiter_present:
                return min(completed.keys(), key=lambda si: _priority_key(si, completed[si]))

            tier_ranks = {
                si: _EPISTEMIC_TIER_RANK.get(
                    str(r.get("confidence_tier") or "HIGH_LOGIC").strip().upper(),
                    3,
                )
                for si, r in completed.items()
            }
            max_rank = max(tier_ranks.values())
            min_rank = min(tier_ranks.values())
            top_idxs = [si for si, rk in tier_ranks.items() if rk == max_rank]
            if len(top_idxs) == 1:
                w_si = top_idxs[0]
                if max_rank >= 4 and min_rank <= 2:
                    completed[w_si]["tier_override"] = True
                return w_si

            if is_riddle_state:
                return min(
                    top_idxs,
                    key=lambda si: (
                        0
                        if "luna" in slots_by_idx[si]["model_id"].lower()
                        else (1 if slots_by_idx[si]["provider"] == "openai" else 2),
                        _priority_key(si, completed[si]),
                    ),
                )
            return min(top_idxs, key=lambda si: _priority_key(si, completed[si]))

        def _consume_done(done_futs: set[Future[dict[str, Any]]]) -> None:
            nonlocal first_vote_at
            ordered = sorted(
                done_futs,
                key=lambda f: (slots_by_idx[pending[f]]["priority"], slots_by_idx[pending[f]]["provider_rank"], slots_by_idx[pending[f]]["idx"]),
            )
            for fut in ordered:
                si = pending.pop(fut)
                sl = slots_by_idx[si]
                mid = sl["model_id"]
                try:
                    res = fut.result()
                except Exception as exc:
                    status = extract_status_code(exc)
                    msg = f"{mid}({status or type(exc).__name__}): {str(exc)[:100]}"
                    errors.append(msg)
                    print(
                        f"[CONCURRENT-DROP {sl['code']}] {type(exc).__name__}: {str(exc)[:100]} (t={time.time() - t_start:.2f}s)",
                        flush=True,
                    )
                    vis_fb_mid = str(sl.get("vision_fallback_model") or "")
                    if (
                        payload_mode == "VISION"
                        and vis_fb_mid
                        and not sl.get("vis_fb_attempted")
                        and (status == 400 or not get_model_caps(mid).vision)
                        and not get_model_caps(vis_fb_mid).disabled
                        and (ensemble_cutoff - time.time()) >= 0.8
                    ):
                        sl["vis_fb_attempted"] = True
                        fb_spec = get_model_spec(vis_fb_mid)
                        sl["model_id"] = vis_fb_mid
                        sl["label"] = sl.get("vision_fallback_label") or fb_spec.get("short") or vis_fb_mid
                        sl["code"] = sl.get("vision_fallback_code") or fb_spec.get("provider_code") or "4o"
                        sl["effort"] = sl.get("vision_fallback_reasoning_effort", fb_spec.get("default_reasoning_effort"))
                        sl["max_tokens"] = int(sl.get("vision_fallback_max_tokens") or fb_spec.get("default_max_tokens", 320))
                        sl["prog"] = CallProgress(model_id=vis_fb_mid)
                        print(
                            f"[TRI-VISION-400-FB] Seat #{si + 1} {mid} rejected VISION -> swapping to {vis_fb_mid}",
                            flush=True,
                        )
                        _launch_slot(sl)
                        continue
                    failed[si] = msg
                    if not sl["cancel_event"].is_set():
                        self._record_model_stall(mid, sl["prog"].snapshot()["bytes_received"])
                    if is_transient_error(exc) and not sl["cancel_event"].is_set():
                        record_transient_error(mid, status_code=status, error_msg=str(exc))
                    continue

                if res.get("letter") in ("A", "B", "C", "D"):
                    self._record_model_success(mid, max(1, sl["prog"].snapshot()["bytes_received"]))
                    completed[si] = res
                    now_done = time.time() - t_start
                    if is_riddle_pun or is_riddle_joke:
                        _log_pun_scan(sl["code"], res, ocr_options, presolve_en_idioms)
                    print(
                        f"[TRI-VOTE {sl['code']}] {mid}={res['letter']} ({res.get('confidence_tier')}, "
                        f"t={now_done:.2f}s)",
                        flush=True,
                    )
                    if (
                        verified_match_letter
                        and res.get("letter") == verified_match_letter
                        and str(res.get("confidence_tier") or "HIGH_LOGIC").strip().upper() in ("VERIFIED_FACT", "HIGH_LOGIC")
                    ):
                        print(
                            f"[VERIFIED-EARLY-RELEASE {sl['code']}] {mid}={res['letter']} matches verified answer ({time.time() - t_start:.2f}s)",
                            flush=True,
                        )
                        _cancel_pending("Verified match early release", allow_salvage=False)
                else:
                    failed[si] = f"{mid}: invalid answer letter"
                    print(
                        f"[CONCURRENT-DROP {sl['code']}] InvalidAnswer: missing valid letter A-D (t={time.time() - t_start:.2f}s)",
                        flush=True,
                    )

        def _finalize_result(
            winner: dict[str, Any],
            decision_name: str,
            cancelled_models: list[str],
            extra_partial_votes: dict[int, str] | None = None,
            consensus_cnt: int = 0,
        ) -> tuple[dict[str, Any], str, bool]:
            v_dict, v_str = _format_votes(extra_partial_votes=extra_partial_votes)
            out = dict(winner)
            win_letter = str(out.get("letter") or "").strip().upper()[:1]
            all_res = list(completed.values()) if completed else [out]

            raw_qts = {str(r.get("question_type") or "").strip().upper() for r in all_res if r.get("question_type")}
            qts = {"PUN_JOKE_AMBIGUOUS" if qt == "RIDDLE_PUN_TRAP" else qt for qt in raw_qts}
            objective_agree_qtypes: list[str] = []
            if decision_name == "TRI-CONSENSUS" and len(completed) >= 2 and (not is_riddle_risk):
                objective_agree_qtypes = [
                    r_qt
                    for si in sorted(completed.keys(), key=lambda i: _priority_key(i, completed[i]))
                    for r_qt in (str(completed[si].get("question_type") or "").strip().upper(),)
                    if r_qt in ("FACTUAL", "MATH_LOGIC", "DEDUCTIVE_LOGIC")
                    and not bool(completed[si].get("has_alt_interpretation"))
                ]

            if objective_agree_qtypes:
                out["question_type"] = objective_agree_qtypes[0]
            elif "PUN_JOKE_AMBIGUOUS" in qts:
                out["question_type"] = "PUN_JOKE_AMBIGUOUS"
            elif "LYRIC_POP_CULTURE" in qts:
                out["question_type"] = "LYRIC_POP_CULTURE"
            else:
                raw_o = str(out.get("question_type") or "").strip().upper()
                out["question_type"] = "PUN_JOKE_AMBIGUOUS" if raw_o == "RIDDLE_PUN_TRAP" else raw_o

            has_alt = False if objective_agree_qtypes else any(bool(r.get("has_alt_interpretation")) for r in all_res)
            dissenters = [
                si
                for si, r in sorted(
                    completed.items(),
                    key=lambda kv: _priority_key(kv[0], kv[1]),
                )
                if str(r.get("letter") or "").strip().upper()[:1] in ("A", "B", "C", "D")
                and str(r.get("letter") or "").strip().upper()[:1] != win_letter
            ]
            sec_letter = str(completed[dissenters[0]]["letter"]).strip().upper()[:1] if dissenters else ""
            if sec_letter:
                out["secondary_letter"] = sec_letter
                out["alt_letter"] = sec_letter
                sec_reason = str(
                    completed[dissenters[0]].get("reasoning") or ""
                ).strip()
                if sec_reason and not out.get("secondary_reasoning"):
                    out["secondary_reasoning"] = sec_reason
            elif objective_agree_qtypes:
                out["alt_letter"] = ""
            else:
                alts = [
                    str(r.get("alt_letter") or "").strip().upper()[:1]
                    for r in all_res
                    if str(r.get("alt_letter") or "").strip().upper()[:1] in ("A", "B", "C", "D")
                    and str(r.get("alt_letter") or "").strip().upper()[:1] != win_letter
                ]
                out["alt_letter"] = alts[0] if alts else ""

            if decision_name == "TRI-CONSENSUS" and len(completed) >= 2:
                tier_rank = {"LOW_GUESS": 0, "MODERATE_UNCERTAIN": 1, "HIGH_LOGIC": 2, "VERIFIED_FACT": 3}
                min_t = min(
                    (str(r.get("confidence_tier") or "HIGH_LOGIC") for r in all_res),
                    key=lambda t: tier_rank.get(t, 2),
                )
                out["confidence_tier"] = min_t

            out["has_alt_interpretation"] = has_alt
            out["consensus_count"] = consensus_cnt
            out["votes"] = v_dict
            out["votes_str"] = v_str
            out["cancelled_models"] = cancelled_models
            if (
                is_riddle_pun
                and len(all_res) >= 2
                and decision_name in ("TRI-CONSENSUS", "TRI-MAJORITY", "TRI-WEIGHTED")
            ):
                card_opts_t = dict(ocr_options or {})
                for r in all_res:
                    card_opts_t.update(r.get("options") or {})
                auto_t = _get_pun_auto(all_res, card_opts_t)
                override_t = _maybe_apply_phonetic_pun_override(all_res, auto_t, card_opts_t, out)
                if override_t is not None:
                    override_t["votes"] = v_dict
                    override_t["votes_str"] = v_str
                    override_t["cancelled_models"] = cancelled_models
                    return override_t, "TRI-PUN-OVERRIDE", False
            return out, decision_name, False

        # Phase 1: Collect completions up to ensemble_cutoff, locking immediately on 2-of-3 agreement,
        # escalating Qwen4-Max / fresh G3.5L backup symmetrically on 0B stalls, and cutting off 0B dead-waits.
        last_early_salvage_scan = 0.0

        early_salvage_gate_sec = 3.05 if (is_riddle_pun or is_riddle_joke) else 3.40

        def _try_tri_early_salvage(now_s: float) -> tuple[dict[str, Any], str, bool] | None:
            nonlocal last_early_salvage_scan
            if (now_s - t_start) < early_salvage_gate_sec or len(completed) > 0 or (now_s - last_early_salvage_scan) < 0.15:
                return None
            last_early_salvage_scan = now_s
            for f_s, si_s in list(pending.items()):
                sl_s = slots_by_idx[si_s]
                snap_s = sl_s["prog"].snapshot()
                salv_s = salvage_early_buffer_commit(
                    snap_s["content_buf"],
                    snap_s["reasoning_buf"],
                    model_id=sl_s["model_id"],
                    options=ocr_options,
                    require_complete_reason=(now_s < (ensemble_cutoff - 0.35)),
                )
                if salv_s is not None:
                    print(
                        f"[EARLY-BUFFER-SALVAGE {sl_s['code']}] Promoted letter={salv_s['letter']} "
                        f"from {snap_s['bytes_received']}B at t={now_s - t_start:.2f}s",
                        flush=True,
                    )
                    completed[si_s] = salv_s
                    cancelled = _cancel_pending("Early buffer salvage", allow_salvage=False)
                    return _finalize_result(salv_s, "TRI-SINGLE", cancelled)
            return None

        while time.time() < ensemble_cutoff:
            if external_handle is not None and external_handle.cancel_event.is_set():
                cancelled = _cancel_pending("Cancelled by user", allow_salvage=False)
                return None, "CANCELLED", False
            now_t = time.time()
            elapsed_t = now_t - t_start
            early_hit = _try_tri_early_salvage(now_t)
            if early_hit is not None:
                return early_hit

            distinct_letters = {
                str(r.get("letter") or "")
                for r in completed.values()
                if str(r.get("letter") or "") in ("A", "B", "C", "D")
            }
            if len(completed) >= 2 and len(distinct_letters) >= 2 and split_detected_at is None:
                split_detected_at = now_t

            if arbiter_slot is not None and not arbiter_launched:
                has_uncertain = any(
                    str(r.get("confidence_tier") or "HIGH_LOGIC").strip().upper()
                    in ("MODERATE_UNCERTAIN", "LOW_GUESS")
                    for r in completed.values()
                )
                if len(distinct_letters) >= 2:
                    _maybe_launch_arbiter("disagreement")
                elif has_uncertain:
                    _maybe_launch_arbiter("uncertain_tier")
                elif failed:
                    _maybe_launch_arbiter("early_error")
                elif elapsed_t >= effective_stall_trigger and len(completed) < 2:
                    _maybe_launch_arbiter(f"stall_{effective_stall_trigger:.1f}s")

            is_joke_wait_0b = (is_riddle_pun or is_riddle_joke) and len(completed) == 0 and any(
                slots_by_idx[si]["prog"].snapshot()["bytes_received"] == 0
                for si in pending.values()
            )
            eff_backup_trigger = min(symmetric_backup_trigger, 2.8) if is_joke_wait_0b else symmetric_backup_trigger
            max_inflight_b = max(
                (slots_by_idx[si]["prog"].snapshot()["bytes_received"] for si in pending.values()),
                default=0,
            )
            if (
                not fast_backup_launched
                and len(completed) <= 1
                and pending
                and elapsed_t >= eff_backup_trigger
                and max_inflight_b < 180
            ):
                skip_deep_flash = False
                if len(completed) == 1:
                    sole_idx = next(iter(completed.keys()))
                    sole_sl = slots_by_idx[sole_idx]
                    skip_deep_flash = _is_gemini_pro_flash(sole_sl["model_id"]) and is_deep_risk
                if not skip_deep_flash:
                    _maybe_launch_fast_backup(elapsed_t)

            if len(completed) >= 2 and split_detected_at is not None and pending:
                split_zero_dl = min(
                    split_detected_at + split_zero_byte_grace_sec,
                    t_start + split_zero_byte_cap_sec,
                )
                pending_all_zero = all(
                    slots_by_idx[si]["prog"].snapshot()["bytes_received"] == 0
                    for si in pending.values()
                )
                if now_t >= split_zero_dl and pending_all_zero:
                    print(
                        f"[TRI-SPLIT-CUTOFF] Pending seat(s) 0-bytes at t={elapsed_t:.2f}s "
                        f"(split+{now_t - split_detected_at:.2f}s) -> resolving TRI-WEIGHTED",
                        flush=True,
                    )
                    cancelled = _cancel_pending("Timeout: split 0-byte cutoff", allow_salvage=True)
                    maj_ltr, maj_idxs = _find_majority()
                    if maj_ltr is not None:
                        win_idx = maj_idxs[0]
                        is_consensus = len(maj_idxs) == len(completed)
                        dec = "TRI-CONSENSUS" if is_consensus else "TRI-MAJORITY"
                        return _finalize_result(
                            completed[win_idx],
                            dec,
                            cancelled,
                            consensus_cnt=len(maj_idxs) if is_consensus else 0,
                        )
                    win_idx = _select_weighted_winner()
                    return _finalize_result(completed[win_idx], "TRI-WEIGHTED", cancelled)

            single_grace_dl: float | None = None
            if len(completed) == 1 and pending:
                sole_idx = next(iter(completed.keys()))
                sole_tier = str(completed[sole_idx].get("confidence_tier") or "HIGH_LOGIC").strip().upper()
                single_release_sec = (
                    complex_single_zero_byte_release_sec
                    if is_high_complexity_risk
                    else single_zero_byte_release_sec
                )
                pending_all_zero = all(
                    slots_by_idx[si]["prog"].snapshot()["bytes_received"] == 0
                    for si in pending.values()
                )
                if first_vote_at is None:
                    first_vote_at = now_t
                pending_progs_t = [slots_by_idx[si]["prog"] for si in pending.values()]
                base_pg = 1.6 if risk_lower.startswith("lyric_translation:") else 0.75
                dyn_pg = _compute_dynamic_partner_grace(
                    pending_progs_t,
                    configured_pg=base_pg,
                    is_lyric_translation=risk_lower.startswith("lyric_translation:"),
                )
                tri_cap = min(ensemble_cutoff, hard_deadline - 0.15)
                single_grace_dl = min(tri_cap, first_vote_at + dyn_pg)
                grace_expired = now_t >= single_grace_dl
                zero_byte_expired = sole_tier == "VERIFIED_FACT" and elapsed_t >= single_release_sec and pending_all_zero
                if zero_byte_expired or grace_expired:
                    drop_msg = (
                        "Timeout: single 0-byte early release"
                        if zero_byte_expired
                        else "Timeout: missed partner-grace"
                    )
                    cancelled = _cancel_pending(drop_msg, allow_salvage=True)
                    maj_ltr, maj_idxs = _find_majority()
                    if maj_ltr is not None:
                        win_idx = maj_idxs[0]
                        is_consensus = len(maj_idxs) == len(completed)
                        dec = "TRI-CONSENSUS" if is_consensus else "TRI-MAJORITY"
                        return _finalize_result(
                            completed[win_idx],
                            dec,
                            cancelled,
                            consensus_cnt=len(maj_idxs) if is_consensus else 0,
                        )
                    if len(completed) >= 2:
                        win_idx = _select_weighted_winner()
                        return _finalize_result(completed[win_idx], "TRI-WEIGHTED", cancelled)
                    print(
                        f"[TRI-SINGLE] {slots_by_idx[sole_idx]['code']} ({sole_tier}) sole survivor "
                        f"at t={elapsed_t:.2f}s -> release",
                        flush=True,
                    )
                    return _finalize_result(completed[sole_idx], "TRI-SINGLE", cancelled)

            if not pending:
                if len(completed) >= 2:
                    win_idx = _select_weighted_winner()
                    return _finalize_result(completed[win_idx], "TRI-WEIGHTED", [])
                if len(completed) == 1:
                    win_idx = next(iter(completed.keys()))
                    return _finalize_result(completed[win_idx], "TRI-SINGLE", [])
                break

            next_wake = ensemble_cutoff
            if not fast_backup_launched and len(completed) <= 1 and pending:
                next_wake = min(next_wake, t_start + symmetric_backup_trigger)
            if single_grace_dl is not None:
                next_wake = min(next_wake, single_grace_dl)
            wait_slice = max(0.01, min(0.03, next_wake - time.time()))
            done, _ = wait(list(pending), timeout=wait_slice, return_when=FIRST_COMPLETED)
            if not done:
                continue
            _consume_done(done)
            if len(completed) >= 1 and first_vote_at is None:
                first_vote_at = time.time()
            maj_ltr, maj_idxs = _find_majority()
            if maj_ltr is not None:
                cancelled = _cancel_pending("Early lock majority", allow_salvage=False) if pending else []
                win_idx = maj_idxs[0]
                is_consensus = len(maj_idxs) == len(completed)
                dec = "TRI-CONSENSUS" if is_consensus else "TRI-MAJORITY"
                return _finalize_result(
                    completed[win_idx],
                    dec,
                    cancelled,
                    consensus_cnt=len(maj_idxs) if is_consensus else 0,
                )

        # Phase 2 (Zero-Result Cutoff Guard): if 0 models completed by ensemble_cutoff, wait up to zero_result_stop
        while pending and len(completed) == 0 and time.time() < zero_result_stop:
            if external_handle is not None and external_handle.cancel_event.is_set():
                _cancel_pending("Cancelled by user", allow_salvage=False)
                return None, "CANCELLED", False
            now_z_t = time.time()
            early_z_hit = _try_tri_early_salvage(now_z_t)
            if early_z_hit is not None:
                return early_z_hit
            max_z_b = max(
                (slots_by_idx[si]["prog"].snapshot()["bytes_received"] for si in pending.values()),
                default=0,
            )
            if not fast_backup_launched and (now_z_t - t_start) >= symmetric_backup_trigger and max_z_b < 180:
                _maybe_launch_fast_backup(now_z_t - t_start)
            wait_slice = max(0.01, min(0.03, zero_result_stop - now_z_t))
            done, _ = wait(list(pending), timeout=wait_slice, return_when=FIRST_COMPLETED)
            if done:
                _consume_done(done)

        cancelled = _cancel_pending("Timeout: exceeded cutoff", allow_salvage=True)

        maj_ltr, maj_idxs = _find_majority()
        if maj_ltr is not None:
            win_idx = maj_idxs[0]
            is_consensus = len(maj_idxs) == len(completed)
            dec = "TRI-CONSENSUS" if is_consensus else "TRI-MAJORITY"
            return _finalize_result(
                completed[win_idx],
                dec,
                cancelled,
                consensus_cnt=len(maj_idxs) if is_consensus else 0,
            )

        if len(completed) >= 2:
            win_idx = _select_weighted_winner()
            return _finalize_result(completed[win_idx], "TRI-WEIGHTED", cancelled)

        if len(completed) == 1:
            win_idx = next(iter(completed.keys()))
            return _finalize_result(completed[win_idx], "TRI-SINGLE", cancelled)

        # Zero-ERR fallback: scan all ensemble stream buffers in priority order
        partials: list[tuple[int, dict[str, Any]]] = []
        partial_votes: dict[int, str] = {}
        for sl in sorted(usable_slots, key=lambda x: (x["priority"], x["provider_rank"], x["idx"])):
            snap = sl["prog"].snapshot()
            if snap["content_buf"] or snap["reasoning_buf"]:
                partial = extract_partial_stream_answer(snap["content_buf"], snap["reasoning_buf"])
                if partial is not None and partial.get("letter") in ("A", "B", "C", "D"):
                    partial["model"] = sl["model_id"]
                    partial["thoughts"] = max(0, len(snap["reasoning_buf"]) // 4)
                    partial["search_used"] = bool(presearch_evidence and "[WEB_CONTEXT]" in str(presearch_evidence))
                    partials.append((sl["idx"], partial))
                    partial_votes[sl["idx"]] = str(partial["letter"])

        if partials:
            p_counts: dict[str, list[tuple[int, dict[str, Any]]]] = {}
            for si, p_res in partials:
                p_counts.setdefault(str(p_res["letter"]), []).append((si, p_res))
            best_p_group = max(p_counts.values(), key=len)
            chosen_p = best_p_group[0][1] if len(best_p_group) >= 2 else partials[0][1]
            return _finalize_result(chosen_p, "STREAM-PARTIAL", cancelled, extra_partial_votes=partial_votes)

        return None, "PRIMARY", False

    def _solve_eco_smart(
        self,
        *,
        img_bytes: bytes | None,
        b64_img: str | None,
        text_prompt: str | None,
        payload_mode: str,
        prof: dict[str, Any],
        s_mode: str,
        mime_type: str,
        hard_deadline: float,
        t_start: float,
        is_risky: bool,
        risk_reason: str,
        presearch_evidence: str | None,
        presearch_meta: dict[str, Any] | None,
        errors: list[str],
        riddle_mode: str | bool = "",
        ocr_options: dict[str, str] | None = None,
        presolve_en_idioms: list[str] | None = None,
        external_handle: _InFlightHandle | None = None,
        wordplay_seeds: dict[str, Any] | None = None,
        verified_match_letter: str = "",
    ) -> tuple[dict[str, Any] | None, str, bool]:
        """Run Eco-Smart Text-First routing (1 call standard, 2 concurrent calls risky)."""
        pre_llm_s = max(0.0, time.time() - t_start)
        wall_riddle_cutoff_sec = _wall_aware_riddle_cutoff_sec(pre_llm_s)
        wall_grace_hold_cap_sec = _wall_aware_partner_hold_cap_sec(pre_llm_s)
        wall_vision_cutoff_sec = max(2.20, 4.10 - pre_llm_s)
        primary_m = prof["primary_model"]
        r_kind = _riddle_kind(risk_reason)
        if not r_kind and riddle_mode:
            rm_low = str(riddle_mode).strip().lower()
            if rm_low in ("joke", "riddle_joke"):
                r_kind = "joke"
            elif riddle_mode is True or rm_low in ("pun", "riddle_pun"):
                r_kind = "pun"
            elif rm_low in ("state", "riddle_state"):
                r_kind = "state"
        if r_kind:
            is_risky = True
        riddle_verifier_m = str(prof.get("riddle_verifier_model") or "")
        cipher_verifier_m = str(prof.get("cipher_verifier_model") or "")
        lyric_verifier_m = str(prof.get("lyric_verifier_model") or "")
        is_cipher_decode_risk = str(risk_reason or "").lower().startswith("cipher_decode:")
        is_lyric_translation = str(risk_reason or "").lower().startswith("lyric_translation:")
        is_lyric_pop_risk = str(risk_reason or "").lower().startswith(("lyric_pop:", "lyric_translation:"))
        is_emoji_visual_risk = str(risk_reason or "").lower().startswith("emoji_visual_puzzle:")
        is_pop_culture_risk = str(risk_reason or "").lower().startswith("pop_culture_media:")
        is_math_word_risk = str(risk_reason or "").lower().startswith("math_word:")
        is_exclusion_risk = str(risk_reason or "").lower().startswith("exclusion_odd_one_out:")
        is_playful_risk = bool(detect_playful_superlative_riddle(text_prompt or ""))
        is_deep_risk = (
            (r_kind in ("pun", "joke"))
            or is_cipher_decode_risk
            or is_lyric_pop_risk
            or is_emoji_visual_risk
            or is_pop_culture_risk
        )
        use_riddle_verifier = (r_kind in ("pun", "joke")) and bool(riddle_verifier_m)
        use_cipher_verifier = (not use_riddle_verifier) and is_cipher_decode_risk and bool(cipher_verifier_m)
        use_lyric_verifier = (
            (not use_riddle_verifier)
            and (not use_cipher_verifier)
            and (is_lyric_pop_risk or is_emoji_visual_risk or is_pop_culture_risk)
            and bool(lyric_verifier_m)
        )
        def _usable(mid: str) -> bool:
            in_cd, _ = is_model_in_cooldown(mid)
            return bool(mid) and not get_model_caps(mid).disabled and not in_cd and not self._is_model_in_cooldown(mid)

        verifier_m = _eco_verifier_for_risk(prof, risk_reason)
        is_riddle_lateral = r_kind in ("joke", "pun")
        riddle_primary_m = str(prof.get("riddle_primary_model") or "")
        using_riddle_lateral_duo = False
        if is_riddle_lateral and riddle_primary_m and _usable(riddle_primary_m):
            primary_m = riddle_primary_m
            using_riddle_lateral_duo = True

        if is_exclusion_risk and payload_mode != "VISION":
            # Exclusion/odd-one-out: multi-vendor consensus panel (Qwen primary + G3.8 verifier, lite third seat in Branch A).
            if _usable("qwen4-max"):
                primary_m = "qwen4-max"
                using_riddle_lateral_duo = False
            if _usable("gemini/gemini-3.8-flash"):
                verifier_m = "gemini/gemini-3.8-flash"

        hedge_m = prof.get("fast_hedge_model") or "gemini/gemini-3.5-flash-lite"
        if "luna" in str(hedge_m).lower() and not _usable(hedge_m) and _usable("claude-haiku-5-5"):
            hedge_m = "claude-haiku-5-5"  # Luna in cooldown -> Haiku hedge seat
        vision_fb_m = prof.get("vision_fallback_model") or "gemini/gemini-3.5-flash-lite"
        vision_sec_fb_m = prof.get("vision_secondary_fallback_model") or "gemini/gemini-3.8-flash"
        verifier_vis_fb = prof.get("verifier_vision_fallback") or "gemini/gemini-3.5-flash-lite"
        hedge_vis_fb = prof.get("hedge_vision_fallback") or "gemini/gemini-3.5-flash-lite"

        def _role_profile(
            mid: str,
            effort_key: str | None,
            max_tok_key: str | None,
            default_tok: int,
        ) -> dict[str, Any]:
            spec = get_model_spec(mid)
            if effort_key and effort_key in prof:
                effort = prof.get(effort_key)
            else:
                effort = spec.get("default_reasoning_effort")
            thinking_on = bool(spec.get("supports_thinking_extra_body", False)) and bool(
                prof.get("thinking_enabled", True)
            )
            max_tok = int(prof.get(max_tok_key, default_tok) if max_tok_key else default_tok)
            return {
                **prof,
                "thinking_enabled": thinking_on,
                "reasoning_effort": effort,
                "max_tokens": max_tok,
                "use_json_schema": bool(prof.get("use_json_schema", False)),
                "stream": True,
            }

        primary_tok_key = "deep_primary_max_tokens" if (is_deep_risk and "deep_primary_max_tokens" in prof) else "primary_max_tokens"
        if using_riddle_lateral_duo:
            primary_prof = _role_profile(
                primary_m,
                "riddle_primary_reasoning_effort" if "riddle_primary_reasoning_effort" in prof else None,
                "riddle_primary_max_tokens" if r_kind == "joke" and "riddle_primary_max_tokens" in prof else primary_tok_key,
                1536 if r_kind == "joke" else 1024,
            )
            if r_kind == "pun":
                primary_prof["max_tokens"] = min(1536, max(1024, int(primary_prof.get("max_tokens", 1024))))
        else:
            primary_prof = _role_profile(primary_m, "primary_reasoning_effort", primary_tok_key, 1024 if is_deep_risk else 768)
        if r_kind == "joke" and use_riddle_verifier:
            verifier_prof = _role_profile(
                verifier_m,
                "riddle_joke_verifier_reasoning_effort"
                if "riddle_joke_verifier_reasoning_effort" in prof
                else "riddle_verifier_reasoning_effort",
                "riddle_joke_verifier_max_tokens"
                if "riddle_joke_verifier_max_tokens" in prof
                else "riddle_verifier_max_tokens",
                1536,
            )
        else:
            verifier_prof = (
                _role_profile(verifier_m, "riddle_verifier_reasoning_effort", "riddle_verifier_max_tokens", 1024)
                if use_riddle_verifier
                else (
                    _role_profile(verifier_m, "cipher_verifier_reasoning_effort", "cipher_verifier_max_tokens", 1024)
                    if use_cipher_verifier
                    else (
                        _role_profile(verifier_m, "lyric_verifier_reasoning_effort", "lyric_verifier_max_tokens", 1024)
                        if use_lyric_verifier
                        else _role_profile(verifier_m, "verifier_reasoning_effort", "verifier_max_tokens", 768)
                    )
                )
            )
        hedge_prof = _role_profile(hedge_m, "hedge_reasoning_effort", "hedge_max_tokens", 768)
        if "haiku" in str(hedge_m).lower() and (not is_risky) and r_kind not in ("joke", "pun"):
            hedge_prof.update(
                thinking_enabled=False,
                thinking_budget=0,
                reasoning_effort=None,
                max_tokens=768 if (r_kind or is_deep_risk or is_math_word_risk) else 640,
                bypass_thinking_floor=True,
            )

        def _apply_joke_caps(mid: str, rp: dict[str, Any]) -> None:
            """Strict latency-safe thinking/token caps for riddle_joke:/riddle_pun: lateral seats."""
            low_m = str(mid or "").lower()
            if "qwen4-max" in low_m:
                rp.update(
                    thinking_enabled=True,
                    reasoning_effort=None,
                    thinking_budget=80,
                    max_tokens=360,
                    bypass_thinking_floor=True,
                )
            elif _is_gemini_pro_flash(low_m):
                rp.update(
                    thinking_enabled=True,
                    reasoning_effort="low",
                    thinking_budget=None,
                    max_tokens=420,
                    bypass_thinking_floor=True,
                )

        if is_riddle_lateral and r_kind in ("joke", "pun"):
            if using_riddle_lateral_duo:
                _apply_joke_caps(primary_m, primary_prof)
            if use_riddle_verifier:
                _apply_joke_caps(verifier_m, verifier_prof)

        if payload_mode == "VISION":
            # Fast t=0 vision seat: lite (non-thinking) paired with a distinct strong vision vendor.
            if _usable("gemini/gemini-3.5-flash-lite"):
                primary_m = "gemini/gemini-3.5-flash-lite"
            elif _usable("gemini/gemini-3.8-flash"):
                primary_m = "gemini/gemini-3.8-flash"
            else:
                primary_m = vision_fb_m
            primary_prof = _role_profile(primary_m, None, "vision_fallback_max_tokens", 360)
            if "3.5-flash-lite" in primary_m.lower():
                primary_prof.update(thinking_enabled=False, thinking_budget=0, reasoning_effort=None, max_tokens=240, bypass_thinking_floor=True)
            else:
                primary_prof.update(thinking_enabled=True, thinking_budget=None, reasoning_effort="low", max_tokens=360, bypass_thinking_floor=True)
            _vis_pool = ["qwen4-max", "gemini/gemini-3.8-flash", "claude-haiku-5-5", "gemini/gemini-3.5-flash-lite"]
            _vis_seats = self._dedupe_seats([primary_m] + _vis_pool, _vis_pool, vision_required=True)
            verifier_m = _vis_seats[1] if len(_vis_seats) > 1 else "claude-haiku-5-5"
            verifier_prof = _role_profile(verifier_m, None, "verifier_max_tokens", 640)
            if "haiku" in verifier_m.lower() or "3.5-flash-lite" in verifier_m.lower():
                verifier_prof.update(thinking_enabled=False, thinking_budget=0, reasoning_effort=None, max_tokens=640 if "haiku" in verifier_m.lower() else 240, bypass_thinking_floor=True)
            else:
                verifier_prof.update(thinking_enabled=True, thinking_budget=None, reasoning_effort="low", max_tokens=360, bypass_thinking_floor=True)
            hedge_m = verifier_m
            hedge_prof = dict(verifier_prof)
            vision_sec_fb_m = next((m for m in _vis_seats if m not in (primary_m, verifier_m)), vision_sec_fb_m)

        primary_prog = CallProgress(model_id=primary_m)
        verifier_prog = CallProgress(model_id=verifier_m)
        hedge_prog = CallProgress(model_id=hedge_m)

        def _submit(
            model_id: str,
            r_prof: dict[str, Any],
            fresh: bool,
            prog: CallProgress,
            cancel_ev: threading.Event | None = None,
            fail_on_vision_400: bool = False,
        ) -> Future[dict[str, Any]]:
            if "haiku" in str(model_id).lower():
                haiku_floor = 768 if (r_kind or is_deep_risk or is_math_word_risk) else 640
                r_prof = dict(r_prof)
                r_prof["max_tokens"] = max(int(r_prof.get("max_tokens", haiku_floor)), haiku_floor)
                r_prof["thinking_enabled"] = False
                r_prof["thinking_budget"] = 0
                r_prof["reasoning_effort"] = None
            elif _is_gemini_pro_flash(str(model_id)) and r_kind in ("joke", "pun", "state"):
                r_prof = dict(r_prof)
                r_prof["reasoning_effort"] = "low"
                r_prof["thinking_budget"] = None
                r_prof["max_tokens"] = 420
            if external_handle is not None and cancel_ev is not None:
                external_handle.register_seat(cancel_ev, prog)
            submit_kw: dict[str, Any] = {
                "model_id": model_id,
                "img_bytes": img_bytes if payload_mode == "VISION" else None,
                "b64_img": b64_img if payload_mode == "VISION" else None,
                "profile": r_prof,
                "search_mode": s_mode,
                "hard_deadline": hard_deadline,
                "fresh_connection": fresh,
                "mime_type": mime_type,
                "progress": prog,
                "presearch_evidence": presearch_evidence,
                "presearch_meta": presearch_meta,
                "cancel_event": cancel_ev,
                "text_prompt": text_prompt if payload_mode == "TEXT-ONLY" else None,
                "riddle_mode": r_kind,
                "archetype_tag": risk_reason,
            }
            if fresh or (_is_gemini_pro_flash(model_id) and r_kind in ("joke", "pun")):
                submit_kw["fresh_socket"] = True
            if wordplay_seeds:
                submit_kw["wordplay_seeds"] = wordplay_seeds
            if fail_on_vision_400:
                submit_kw["fail_on_vision_400"] = True
            return self._executor.submit(self.client.complete_quiz, **submit_kw)

        def _format_two_votes(
            p_res: dict[str, Any],
            v_res: dict[str, Any],
            p_mid: str,
            v_mid: str,
        ) -> tuple[dict[str, str], str]:
            p_spec = get_model_spec(p_mid)
            v_spec = get_model_spec(v_mid)
            p_lbl = str(p_spec.get("vote_label") or p_spec.get("short") or p_mid)[:10]
            v_lbl = str(v_spec.get("vote_label") or v_spec.get("short") or v_mid)[:10]
            if p_lbl == v_lbl:
                p_lbl = f"{p_lbl[:8]}1"
                v_lbl = f"{v_lbl[:8]}2"
            p_l = str(p_res.get("letter") or "-")
            v_l = str(v_res.get("letter") or "-")
            return {p_lbl: p_l, v_lbl: v_l}, f"{p_lbl}:{p_l} {v_lbl}:{v_l}"

        def _resolve_authority(
            p_res: dict[str, Any],
            v_res: dict[str, Any],
            used_hedge: bool,
            p_mid: str = primary_m,
            v_mid: str = verifier_m,
        ) -> tuple[dict[str, Any], str, bool]:
            joke_hedge_res = h3_res or emergency_res
            votes_map, votes_str = _format_two_votes(p_res, v_res, p_mid=p_mid, v_mid=v_mid)
            card_opts = {**(ocr_options or {}), **(p_res.get("options") or {}), **(v_res.get("options") or {})}
            auto_scored: dict[str, dict[str, Any]] = {}
            if r_kind == "pun":
                auto_scored = _compute_auto_phonetic_pun(
                    [p_res, v_res],
                    card_opts,
                    extra_idioms=presolve_en_idioms,
                )
                override_res = _maybe_apply_phonetic_pun_override([p_res, v_res], auto_scored, card_opts, p_res)
                if override_res is not None:
                    override_res["votes"] = votes_map
                    override_res["votes_str"] = votes_str
                    return override_res, "ECO-PUN-OVERRIDE", used_hedge

            if p_res.get("letter") == v_res.get("letter"):
                chosen = dict(p_res)
                _merge_epistemic_fields(p_res, v_res, chosen, disagreed=False, winner_role="primary")
                chosen["votes"] = votes_map
                chosen["votes_str"] = votes_str
                return chosen, "ECO-CONSENSUS", used_hedge

            prio = list(prof.get("authority_priority") or ["primary", "verifier"])
            p_rank = _EPISTEMIC_TIER_RANK.get(str(p_res.get("confidence_tier") or "HIGH_LOGIC").strip().upper(), 3)
            v_rank = _EPISTEMIC_TIER_RANK.get(str(v_res.get("confidence_tier") or "HIGH_LOGIC").strip().upper(), 3)
            pun_match_win = False
            tier_override = False
            # Tie-break guard: on PUN_JOKE_AMBIGUOUS disagreements, a reasoning model (G3.8/Qwen) beats the fast non-thinking lite seat.
            _tiebreak_win: str | None = None
            _vision_rebus_tb = payload_mode == "VISION" and (
                is_emoji_visual_risk
                or str(risk_reason or "").lower().startswith(("emoji_visual_puzzle:", "lyric_pop:", "lyric_translation:"))
                or str(p_res.get("question_type") or "").strip().upper() == "LYRIC_POP_CULTURE"
                or str(v_res.get("question_type") or "").strip().upper() == "LYRIC_POP_CULTURE"
            )
            if (r_kind in ("joke", "pun") or _vision_rebus_tb) and p_res.get("letter") != v_res.get("letter"):
                _p_lite_tb = "3.5-flash-lite" in str(p_mid).lower()
                _v_lite_tb = "3.5-flash-lite" in str(v_mid).lower()
                _p_reason_tb = ("3.8-flash" in str(p_mid).lower()) or ("qwen4-max" in str(p_mid).lower())
                _v_reason_tb = ("3.8-flash" in str(v_mid).lower()) or ("qwen4-max" in str(v_mid).lower())
                _scan_decided_tb = r_kind == "pun" and (
                    str(p_res.get("letter") or "").strip().upper()[:1] in auto_scored
                    or str(v_res.get("letter") or "").strip().upper()[:1] in auto_scored
                )
                if not _scan_decided_tb:
                    if _p_lite_tb and _v_reason_tb:
                        _tiebreak_win = "verifier"
                    elif _v_lite_tb and _p_reason_tb:
                        _tiebreak_win = "primary"

            if r_kind == "joke":
                _ps_rank = {"EXACT_CLASSIC_PUN": 3, "PLAUSIBLE_PUN": 2, "STRETCHED_OR_LITERAL": 1}
                p_ps_str = str(p_res.get("punchline_strength") or "").strip().upper()
                v_ps_str = str(v_res.get("punchline_strength") or "").strip().upper()
                p_ps = _ps_rank.get(p_ps_str, 0)
                v_ps = _ps_rank.get(v_ps_str, 0)
                p_weak = (p_rank <= 1) or (p_ps_str == "STRETCHED_OR_LITERAL")
                v_weak = (v_rank <= 1) or (v_ps_str == "STRETCHED_OR_LITERAL")
                p_strong = (p_rank >= 4) and (not p_weak)
                v_strong = (v_rank >= 4) and (not v_weak)
                p_concrete, _ = _classify_punchline_mechanism(p_res)
                v_concrete, _ = _classify_punchline_mechanism(v_res)
                p_ambig = str(p_res.get("question_type") or "").strip().upper() == "PUN_JOKE_AMBIGUOUS"
                v_ambig = str(v_res.get("question_type") or "").strip().upper() == "PUN_JOKE_AMBIGUOUS"
                v_is_g35 = _is_gemini_pro_flash(str(v_mid))
                p_is_q4 = "qwen4-max" in str(p_mid).lower()
                if _tiebreak_win:
                    winner_role = _tiebreak_win
                elif v_strong and p_weak:
                    winner_role = "verifier"
                    tier_override = True
                elif p_strong and v_weak:
                    winner_role = "primary"
                    tier_override = True
                elif p_ps != v_ps and max(p_ps, v_ps) > 0:
                    winner_role = "primary" if p_ps > v_ps else "verifier"
                elif p_concrete and not v_concrete:
                    winner_role = "primary"
                elif v_concrete and not p_concrete:
                    winner_role = "verifier"
                elif v_ambig and not p_ambig:
                    winner_role = "verifier"
                elif p_ambig and not v_ambig:
                    winner_role = "primary"
                elif p_rank != v_rank:
                    winner_role = "primary" if p_rank > v_rank else "verifier"
                    tier_override = max(p_rank, v_rank) >= 4 and min(p_rank, v_rank) <= 2
                elif joke_hedge_res is not None and joke_hedge_res.get("letter") in (
                    p_res.get("letter"),
                    v_res.get("letter"),
                ):
                    winner_role = "primary" if joke_hedge_res.get("letter") == p_res.get("letter") else "verifier"
                elif (p_is_q4 and not p_weak) or not v_is_g35:
                    winner_role = "primary" if (p_is_q4 and not p_weak) else (prio[0] if prio else "primary")
                else:
                    winner_role = "verifier"
            elif r_kind == "pun":
                p_scan = _phonetic_scan_matches_letter(p_res) or (str(p_res.get("letter") or "").strip().upper()[:1] in auto_scored)
                v_scan = _phonetic_scan_matches_letter(v_res) or (str(v_res.get("letter") or "").strip().upper()[:1] in auto_scored)
                p_concrete, _ = _classify_punchline_mechanism(p_res)
                v_concrete, _ = _classify_punchline_mechanism(v_res)
                v_is_g35 = _is_gemini_pro_flash(str(v_mid))
                p_is_q4 = "qwen4-max" in str(p_mid).lower()
                if _tiebreak_win and not p_scan and not v_scan:
                    winner_role = _tiebreak_win
                elif p_scan and not v_scan:
                    winner_role = "primary"
                    pun_match_win = True
                elif v_scan and not p_scan:
                    winner_role = "verifier"
                    pun_match_win = True
                elif p_concrete and not v_concrete:
                    winner_role = "primary"
                elif v_concrete and not p_concrete:
                    winner_role = "verifier"
                elif p_rank != v_rank:
                    winner_role = "primary" if p_rank > v_rank else "verifier"
                    tier_override = max(p_rank, v_rank) >= 4 and min(p_rank, v_rank) <= 2
                elif joke_hedge_res is not None and joke_hedge_res.get("letter") in (
                    p_res.get("letter"),
                    v_res.get("letter"),
                ):
                    winner_role = "primary" if joke_hedge_res.get("letter") == p_res.get("letter") else "verifier"
                elif p_is_q4:
                    winner_role = "primary"
                elif v_is_g35:
                    winner_role = "verifier"
                else:
                    winner_role = prio[0] if prio else "primary"
            else:
                if _tiebreak_win:
                    winner_role = _tiebreak_win
                elif p_rank > v_rank:
                    winner_role = "primary"
                    tier_override = p_rank >= 4 and v_rank <= 2
                elif v_rank > p_rank:
                    winner_role = "verifier"
                    tier_override = v_rank >= 4 and p_rank <= 2
                elif (is_lyric_pop_risk or is_cipher_decode_risk or is_emoji_visual_risk or is_pop_culture_risk) and (
                    _is_gemini_pro_flash(str(v_mid)) or v_mid in (lyric_verifier_m, cipher_verifier_m)
                ):
                    winner_role = "verifier"
                else:
                    winner_role = prio[0] if prio else "primary"

            chosen = dict(v_res if winner_role == "verifier" else p_res)
            _merge_epistemic_fields(p_res, v_res, chosen, disagreed=True, winner_role=winner_role)
            chosen["tier_override"] = tier_override
            chosen["pun_match_win"] = pun_match_win
            chosen["votes"] = votes_map
            chosen["votes_str"] = votes_str
            return chosen, "ECO-VERIFY", used_hedge

        cutoff_base_sec = float(
            prof.get("riddle_dual_cutoff_sec", 3.80)
            if is_riddle_lateral
            else (prof.get("risky_dual_cutoff_sec", 4.8) if is_risky else prof.get("dual_cutoff_sec", 4.7))
        )
        if is_riddle_lateral:
            cutoff_base_sec = min(cutoff_base_sec, wall_riddle_cutoff_sec)
        elif payload_mode == "VISION" and is_risky:
            cutoff_base_sec = min(cutoff_base_sec, wall_vision_cutoff_sec)
        dual_cutoff = min(
            t_start + cutoff_base_sec,
            hard_deadline - 0.25,
        )
        zero_result_stop = min(
            t_start + float(prof.get("zero_result_deadline_sec", 5.05)),
            hard_deadline - 0.1,
        )
        hedge_at = t_start + float(prof.get("hedge_trigger_sec", 2.1))
        early_zero_hedge_at = t_start + self._factual_zero_byte_hedge_sec(primary_m, prof)
        hedge_grace_sec = float(prof.get("hedge_grace_sec", 0.35))
        if r_kind in ("joke", "pun"):
            emerg_m = str(prof.get("fast_backup_model") or "gemini/gemini-3.5-flash-lite")
            if payload_mode == "VISION" and not get_model_caps(emerg_m).vision:
                emerg_m = vision_sec_fb_m
            emerg_prof = _role_profile(emerg_m, None, "fast_backup_max_tokens", 200)
            emerg_prof["thinking_enabled"] = False
            emerg_prof["thinking_budget"] = 0
            emerg_prof["reasoning_effort"] = None
            emerg_prof["max_tokens"] = 640 if "haiku" in emerg_m.lower() else int(prof.get("fast_backup_max_tokens", 200))
            emerg_prof["bypass_thinking_floor"] = True
        elif using_riddle_lateral_duo and _usable(prof["primary_model"]):
            emerg_m = str(prof["primary_model"])  # gpt-6-luna emergency fallback when Q4+G3.8 stall/error
            emerg_prof = _role_profile(emerg_m, "primary_reasoning_effort", "deep_primary_max_tokens", 1024)
        else:
            emerg_m = str(prof.get("emergency_rescue_model") or "gemini/gemini-3.5-flash-lite")
            if (not is_risky) and (emerg_m == hedge_m or emerg_m == primary_m or not _usable(emerg_m)):
                for cand_em in ("claude-haiku-5-5", "gemini/gemini-3.8-flash", "gemini/gemini-3.5-flash-lite"):
                    if cand_em != hedge_m and cand_em != primary_m and _usable(cand_em):
                        emerg_m = cand_em
                        break
            if payload_mode == "VISION" and not get_model_caps(emerg_m).vision:
                emerg_m = verifier_vis_fb if get_model_caps(verifier_vis_fb).vision else vision_sec_fb_m
            emerg_prof = _role_profile(
                emerg_m,
                "emergency_rescue_reasoning_effort",
                "emergency_rescue_max_tokens",
                640 if "haiku" in emerg_m.lower() else (200 if "3.5-flash-lite" in emerg_m.lower() else 280),
            )
            if "3.5-flash-lite" in emerg_m.lower() or "haiku" in emerg_m.lower():
                emerg_prof["thinking_enabled"] = False
                emerg_prof["thinking_budget"] = 0
                emerg_prof["reasoning_effort"] = None
                if "haiku" in emerg_m.lower():
                    emerg_prof["max_tokens"] = max(640, int(emerg_prof.get("max_tokens", 640)))
            emerg_prof["read_timeout_sec"] = float(prof.get("emergency_rescue_timeout_sec", 1.8))
        early_fast_sec = float(prof.get("non_riddle_primary_fast_sec", 2.0))
        early_release_sec = float(prof.get("non_riddle_early_release_sec", 3.0))
        lyric_fast_sec = float(prof.get("lyric_primary_fast_sec", 2.6))
        lyric_cap_sec = float(prof.get("lyric_verifier_cap_sec", 4.8))
        verify_min_rem = float(prof.get("verify_min_remaining_sec", 2.4))
        hedge_launched = False
        h3_res: dict[str, Any] | None = None
        emergency_res: dict[str, Any] | None = None

        # Branch A: Risky card -> concurrent Primary + Verifier at t = 0.0s
        if is_risky:
            p_cancel = threading.Event()
            v_cancel = threading.Event()
            e_cancel = threading.Event()
            active_p_model = primary_m
            active_p_prog = primary_prog
            emerg_prog = CallProgress(model_id=emerg_m)
            vision_fb_attempted = False
            fail_v400 = (payload_mode == "VISION") and (active_p_model != vision_sec_fb_m)
            p_fut = (
                _submit(
                    active_p_model,
                    primary_prof,
                    False,
                    active_p_prog,
                    p_cancel,
                    fail_on_vision_400=fail_v400,
                )
                if _usable(active_p_model)
                else None
            )
            use_verifier = _usable(verifier_m) and verifier_m != primary_m
            active_v_model = verifier_m if use_verifier else hedge_m
            # Strict dedupe: never launch the same model in two concurrent seats (cooldown substitution guard).
            if active_v_model == active_p_model or not _usable(active_v_model):
                _seat_pool = ["gemini/gemini-3.5-flash-lite", "gemini/gemini-3.8-flash", "qwen4-max", "claude-haiku-5-5"]
                _deduped = self._dedupe_seats([active_p_model, active_v_model], _seat_pool, vision_required=(payload_mode == "VISION"))
                if len(_deduped) > 1:
                    active_v_model = _deduped[1]
                    use_verifier = True
            v_prof = verifier_prof if use_verifier else hedge_prof
            v_prog = verifier_prog if use_verifier else hedge_prog
            v_fut = (
                _submit(active_v_model, v_prof, True, v_prog, v_cancel)
                if (_usable(active_v_model) and active_v_model != primary_m)
                else None
            )
            pending: dict[Future[dict[str, Any]], str] = {}
            if p_fut is not None:
                pending[p_fut] = "primary"
            if v_fut is not None:
                pending[v_fut] = "verifier"
            h3_mid = (
                "gemini/gemini-3.5-flash-lite"
                if (is_exclusion_risk or is_playful_risk) and _usable("gemini/gemini-3.5-flash-lite")
                else ("claude-haiku-5-5" if _usable("claude-haiku-5-5") else "gemini/gemini-3.5-flash-lite")
            )
            h3_cancel = threading.Event()
            h3_prog = CallProgress(model_id=h3_mid)
            h3_res = None
            p_res: dict[str, Any] | None = None
            v_res: dict[str, Any] | None = None
            emergency_res = None
            risky_emerg_launched = False
            launch_seats_desc = [active_p_model, active_v_model]
            if (
                (r_kind in ("pun", "joke") or is_exclusion_risk or is_playful_risk)
                and payload_mode != "VISION"
                and _usable(h3_mid)
                and h3_mid != active_p_model
                and h3_mid != active_v_model
            ):
                h3_is_haiku = "haiku" in h3_mid.lower()
                h3_prof = _role_profile(h3_mid, None, "fast_backup_max_tokens", 768 if h3_is_haiku else 240)
                h3_prof.update(
                    thinking_enabled=False,
                    thinking_budget=0,
                    reasoning_effort=None,
                    max_tokens=768 if h3_is_haiku else 240,
                    bypass_thinking_floor=True,
                )
                h3_fut = _submit(h3_mid, h3_prof, True, h3_prog, h3_cancel)
                pending[h3_fut] = "haiku3"
                risky_emerg_launched = True
                launch_seats_desc.append(h3_mid)
            print(
                f"[ECO-SMART RISKY | {payload_mode} | {risk_reason}] Concurrent: {' + '.join(launch_seats_desc)} "
                f"(cutoff={max(0.1, dual_cutoff - t_start):.2f}s)",
                flush=True,
            )
            risky_emerg_sec = (
                float(prof.get("fast_backup_trigger_sec", 3.0))
                if r_kind in ("joke", "pun")
                else float(prof.get("risky_emergency_rescue_sec", 3.0))
            )
            risky_emerg_at = t_start + risky_emerg_sec
            risky_hard_stop = max(zero_result_stop, hard_deadline - 0.15)
            early_salvage_gate_sec = 3.05 if r_kind in ("joke", "pun") else 3.40
            early_release_at: float | None = None
            early_release_decision: str = "ECO-SINGLE"
            early_release_reason: str = "Timeout: missed partner-grace"
            is_escalated_verifier = (
                use_riddle_verifier
                or use_cipher_verifier
                or use_lyric_verifier
                or _is_gemini_pro_flash(active_v_model)
            )
            partner_grace = float(
                prof.get("escalated_partner_grace_sec", 0.75)
                if is_escalated_verifier
                else prof.get("partner_grace_sec", 0.4)
            )
            if is_lyric_translation:
                partner_grace = max(partner_grace, 1.0)
            if is_deep_risk:
                primary_first_cap = float(prof.get("deep_partner_cap_sec", 4.9))
                if r_kind == "pun" and "riddle_pun_partner_cap_sec" in prof:
                    primary_first_cap = min(primary_first_cap, float(prof["riddle_pun_partner_cap_sec"]))
                secondary_first_cap = float(prof.get("deep_primary_protect_cap_sec", 4.9))
                if r_kind == "joke":
                    joke_cap = max(primary_first_cap, float(prof.get("riddle_dual_cutoff_sec", 3.80)) - 0.15)
                    primary_first_cap = joke_cap
                    secondary_first_cap = joke_cap
            else:
                primary_first_cap = float(prof.get("risky_partner_cap_sec", 4.8))
                secondary_first_cap = float(prof.get("primary_protect_cap_sec", 4.8))

            def _drop_pending_partners(reason_msg: str, allow_salvage: bool = False) -> None:
                nonlocal p_res, v_res
                now_d = time.time()
                for fut_d, role_d in list(pending.items()):
                    if role_d == "primary":
                        mid_d, prog_d, cancel_d = active_p_model, active_p_prog, p_cancel
                    elif role_d == "verifier":
                        mid_d, prog_d, cancel_d = active_v_model, v_prog, v_cancel
                    elif role_d == "haiku3":
                        mid_d, prog_d, cancel_d = h3_mid, h3_prog, h3_cancel
                    else:
                        mid_d, prog_d, cancel_d = emerg_m, emerg_prog, e_cancel
                    self._turn_dropped_models.add(str(mid_d or "").strip().lower())
                    snap_d = prog_d.snapshot()
                    salvaged = (
                        salvage_stream_buffer_vote(
                            snap_d["content_buf"],
                            snap_d["reasoning_buf"],
                            model_id=mid_d,
                        )
                        if (allow_salvage and role_d in ("primary", "verifier"))
                        else None
                    )
                    if salvaged is not None:
                        if role_d == "primary" and p_res is None:
                            p_res = salvaged
                        elif role_d == "verifier" and v_res is None:
                            v_res = salvaged
                        print(
                            f"[BUFFER-SALVAGE {_seat_alias(mid_d)}] Promoted valid JSON vote={salvaged['letter']} "
                            f"from {snap_d['bytes_received']}B buffer (t={now_d - t_start:.2f}s)",
                            flush=True,
                        )
                    else:
                        rb_d = int(snap_d.get("reasoning_bytes", 0) or 0)
                        rb_d_tag = f", rbytes={rb_d}" if rb_d > 0 else ""
                        print(
                            f"[CONCURRENT-DROP {_seat_alias(mid_d)}] {reason_msg} "
                            f"(bytes={snap_d['bytes_received']}{rb_d_tag}, t={now_d - t_start:.2f}s)",
                            flush=True,
                        )
                        if snap_d["bytes_received"] < 40 and (now_d - t_start) >= 1.50:
                            self._record_model_stall(mid_d, snap_d["bytes_received"], elapsed_sec=now_d - t_start)
                    cancel_d.set()
                    prog_d.abort_stream()
                    fut_d.cancel()
                if pending and hasattr(self.client, "mark_sibling_aborted"):
                    self.client.mark_sibling_aborted()
                pending.clear()

            def _has_unique_phonetic_corroboration(cand: dict[str, Any], min_score: float = 0.95) -> bool:
                ltr_c = str(cand.get("letter") or "").strip().upper()[:1]
                if ltr_c not in ("A", "B", "C", "D"):
                    return False
                if str(cand.get("confidence_tier") or "").strip().upper() not in ("VERIFIED_FACT", "HIGH_LOGIC"):
                    return False
                if bool(cand.get("is_literal_metaphor", False)):
                    return False
                opts_map = {**(ocr_options or {}), **(cand.get("options") or {})}
                idioms_c, traits_c, opt_en_c = _collect_bidirectional_pun_ctx([cand], wordplay_seeds)
                for ex in (presolve_en_idioms or []):
                    s_ex = str(ex or "").strip()
                    if s_ex and s_ex not in idioms_c:
                        idioms_c.append(s_ex)
                if not opts_map or (not idioms_c and not (opt_en_c and traits_c)):
                    return False
                hits_c = scan_phonetic_puns(
                    idioms_c,
                    opts_map,
                    min_score=min_score,
                    option_en_map=opt_en_c or None,
                    trait_id_synonyms=traits_c or None,
                )
                return len(hits_c) == 1 and ltr_c in hits_c and float(hits_c[ltr_c].get("score") or 0.0) >= min_score

            def _harvest_scout_idioms() -> None:
                return None

            def _handle_risky_done(done_futs: set[Future[dict[str, Any]]]) -> tuple[dict[str, Any], str, bool] | None:
                nonlocal p_res, v_res, h3_res, emergency_res, early_release_at, early_release_decision, early_release_reason, vision_fb_attempted, active_p_model, active_p_prog
                for fut in done_futs:
                    role = pending.pop(fut)
                    if role == "primary":
                        mid = active_p_model
                    elif role == "verifier":
                        mid = active_v_model
                    elif role == "haiku3":
                        mid = h3_mid
                    else:
                        mid = emerg_m
                    alias = _seat_alias(mid)
                    try:
                        res = fut.result()
                    except Exception as exc:
                        status = extract_status_code(exc)
                        errors.append(f"{mid}({status or type(exc).__name__}): {str(exc)[:100]}")
                        _fail_prog = active_p_prog if role == "primary" else (v_prog if role == "verifier" else (h3_prog if role == "haiku3" else emerg_prog))
                        if not (p_cancel if role == "primary" else (v_cancel if role == "verifier" else (h3_cancel if role == "haiku3" else e_cancel))).is_set():
                            self._record_model_stall(mid, _fail_prog.snapshot()["bytes_received"])
                        print(
                            f"[CONCURRENT-DROP {alias}] {type(exc).__name__}: {str(exc)[:100]} "
                            f"(t={time.time() - t_start:.2f}s)",
                            flush=True,
                        )
                        if (
                            role == "primary"
                            and payload_mode == "VISION"
                            and not vision_fb_attempted
                            and (status == 400 or not get_model_caps(active_p_model).vision)
                            and active_p_model != vision_sec_fb_m
                            and _usable(vision_sec_fb_m)
                            and (dual_cutoff - time.time()) >= 0.8
                        ):
                            vision_fb_attempted = True
                            active_p_model = vision_sec_fb_m
                            fb_prof = _role_profile(active_p_model, None, "primary_max_tokens", 768)
                            active_p_prog = CallProgress(model_id=active_p_model)
                            print(
                                f"[ECO-VISION-400-FB] {mid} rejected VISION -> swapping to {active_p_model}",
                                flush=True,
                            )
                            pending[_submit(active_p_model, fb_prof, True, active_p_prog, p_cancel)] = "primary"
                            continue
                        if is_transient_error(exc):
                            record_transient_error(mid, status_code=status, error_msg=str(exc))
                        continue
                    if res.get("letter") not in ("A", "B", "C", "D"):
                        _r_prog = active_p_prog if role == "primary" else (v_prog if role == "verifier" else emerg_prog)
                        self._record_night_turbo_outcome(mid, _r_prog.snapshot()["bytes_received"], succeeded=False)
                        print(
                            f"[CONCURRENT-DROP {alias}] InvalidAnswer: missing valid letter A-D "
                            f"(t={time.time() - t_start:.2f}s)",
                            flush=True,
                        )
                        continue
                    _ok_prog = active_p_prog if role == "primary" else (v_prog if role == "verifier" else (h3_prog if role == "haiku3" else emerg_prog))
                    self._record_model_success(mid, max(1, _ok_prog.snapshot()["bytes_received"]))
                    if (
                        verified_match_letter
                        and res.get("letter") == verified_match_letter
                        and str(res.get("confidence_tier") or "HIGH_LOGIC").strip().upper() in ("VERIFIED_FACT", "HIGH_LOGIC")
                    ):
                        print(
                            f"[VERIFIED-EARLY-RELEASE {alias}] {mid}={res['letter']} matches verified answer ({time.time() - t_start:.2f}s)",
                            flush=True,
                        )
                        _drop_pending_partners("Verified match early release", allow_salvage=False)
                        return res, "ECO-SINGLE", False
                    if role == "emergency":
                        if r_kind in ("joke", "pun") and any(r in ("primary", "verifier") for r in pending.values()) and time.time() < min(dual_cutoff, t_start + 5.8):
                            emergency_res = res
                            print(
                                f"[EMERGENCY-VOTE {alias}] {mid}={res['letter']} ({res.get('confidence_tier')}, t={time.time() - t_start:.2f}s)",
                                flush=True,
                            )
                            continue
                        _drop_pending_partners("Emergency rescue completed", allow_salvage=False)
                        return res, "EMERGENCY-RESCUE", False
                    if r_kind in ("pun", "joke"):
                        _log_pun_scan(alias, res, ocr_options, presolve_en_idioms)
                    if role == "haiku3":
                        h3_res = res
                        if emergency_res is None:
                            emergency_res = res
                        for other_r, other_m in ((p_res, active_p_model), (v_res, active_v_model)):
                            if other_r is not None and other_r.get("letter") == res.get("letter"):
                                _drop_pending_partners("2-of-3 riddle consensus", allow_salvage=False)
                                chosen_r, dec_r, h_flag = _resolve_authority(
                                    other_r, res, False, p_mid=other_m, v_mid=mid
                                )
                                return chosen_r, dec_r, h_flag
                        continue
                    now_done = time.time()
                    partner_hard_cap = min(dual_cutoff, hard_deadline - 0.15)
                    def _prog_for_role_done(r_name: str) -> CallProgress:
                        if r_name == "primary":
                            return active_p_prog
                        if r_name == "verifier":
                            return v_prog
                        if r_name == "haiku3":
                            return h3_prog
                        return emerg_prog
                    pending_progs_done = [_prog_for_role_done(rn) for rn in pending.values()]
                    eff_partner_grace = _compute_dynamic_partner_grace(
                        pending_progs_done,
                        configured_pg=partner_grace,
                        is_lyric_translation=is_lyric_translation,
                    )
                    primary_partner_dl = min(dual_cutoff, now_done + eff_partner_grace, t_start + primary_first_cap, partner_hard_cap)
                    try:
                        _first_tier_h = str(res.get("confidence_tier") or "").strip().upper()
                        _first_mid_h = active_p_model if role == "primary" else active_v_model
                        _first_uncertain_h = (
                            _first_tier_h in ("MODERATE_UNCERTAIN", "LOW_GUESS")
                            or bool(res.get("needs_check"))
                            or bool(res.get("alt_letter") or res.get("backup_letter") or res.get("has_alt_interpretation"))
                            or float(res.get("self_confidence") or 100) <= 72
                        )
                        _partner_reasoning_pending_h = any(
                            (r_name_h == "verifier" and ("3.8-flash" in active_v_model.lower() or "qwen4-max" in active_v_model.lower()))
                            or (r_name_h == "primary" and ("3.8-flash" in active_p_model.lower() or "qwen4-max" in active_p_model.lower()))
                            for r_name_h in pending.values()
                        )
                        if (
                            "3.5-flash-lite" in str(_first_mid_h).lower()
                            and _first_uncertain_h
                            and _partner_reasoning_pending_h
                            and (dual_cutoff - now_done) >= 1.2
                        ):
                            primary_partner_dl = min(partner_hard_cap, t_start + wall_grace_hold_cap_sec)
                            print(
                                f"[PARTNER-GRACE-HOLD {_seat_alias(_first_mid_h)}] uncertain fast survivor; holding for reasoning partner",
                                flush=True,
                            )
                    except Exception:
                        pass
                    secondary_protect_dl = min(dual_cutoff, now_done + eff_partner_grace, t_start + secondary_first_cap, partner_hard_cap)
                    if role == "primary":
                        p_res = res
                        p_dt = now_done - t_start
                        p_qt = str(res.get("question_type") or "").strip().upper()
                        p_dom = str(res.get("domain") or "").strip().upper()
                        p_alt = bool(res.get("has_alt_interpretation", False))
                        p_tier = str(res.get("confidence_tier") or "HIGH_LOGIC")
                        is_lyric_q = (p_qt == "LYRIC_POP_CULTURE") or (
                            (not p_qt)
                            and (
                                p_dom == "ARTS_POP_CULTURE"
                                or is_lyric_pop_risk
                                or str(risk_reason or "").lower() == "quoted-text"
                            )
                        )
                        if (
                            v_res is None
                            and not r_kind
                            and not is_cipher_decode_risk
                            and not is_exclusion_risk
                            and not is_math_word_risk
                            and p_tier == "VERIFIED_FACT"
                            and not p_alt
                            and p_qt not in ("PUN_JOKE_AMBIGUOUS", "RIDDLE_PUN_TRAP", "LANGUAGE_CIPHER")
                        ):
                            if not is_lyric_q and p_dt <= early_fast_sec:
                                early_release_at = min(primary_partner_dl, t_start + early_release_sec)
                                early_release_decision = "ECO-SOLO-FAST"
                                early_release_reason = "Timeout: missed partner-grace"
                            elif (
                                is_lyric_q
                                and p_dt <= lyric_fast_sec
                                and _has_concrete_work_title(str(res.get("reasoning") or ""))
                            ):
                                early_release_at = min(primary_partner_dl, t_start + lyric_cap_sec)
                                early_release_decision = "ECO-SOLO-VERIFIED"
                                early_release_reason = "Timeout: missed partner-grace"
                            elif pending:
                                early_release_at = primary_partner_dl
                                early_release_decision = "ECO-SINGLE"
                                early_release_reason = "Timeout: missed partner-grace"
                        elif v_res is None and pending:
                            early_release_at = primary_partner_dl
                            early_release_decision = "ECO-SINGLE"
                            early_release_reason = "Timeout: missed partner-grace"
                    else:
                        v_res = res
                        if p_res is None and pending and early_release_at is None:
                            # Case B: Seat #2 finished first; protect Authority #1 up to secondary_protect_dl
                            early_release_at = secondary_protect_dl
                            early_release_decision = "ECO-SINGLE"
                            early_release_reason = "Timeout: missed primary-protect"
                    if (
                        r_kind in ("pun", "joke")
                        and ((p_res is not None) ^ (v_res is not None))
                        and pending
                    ):
                        surv_p = p_res if p_res is not None else v_res
                        if surv_p is not None and _has_unique_phonetic_corroboration(surv_p, 0.95):
                            def _prog_for_role(r_name: str) -> CallProgress:
                                if r_name == "primary":
                                    return active_p_prog
                                if r_name == "verifier":
                                    return v_prog
                                if r_name == "haiku3":
                                    return h3_prog
                                return emerg_prog
                            all_partners_0b = all(
                                _prog_for_role(r_name).snapshot()["bytes_received"] == 0
                                for r_name in pending.values()
                            )
                            if (now_done - t_start) >= 3.2 and all_partners_0b:
                                early_release_at = now_done
                            elif all_partners_0b:
                                early_release_at = min(early_release_at or dual_cutoff, now_done + 0.8)
                            early_release_decision = early_release_decision or "ECO-SINGLE"
                            early_release_reason = "Phonetic-confirmed early release"
                    if p_res is not None and v_res is not None:
                        _harvest_scout_idioms()
                        _drop_pending_partners("Both partners resolved", allow_salvage=False)
                        return _resolve_authority(
                            p_res,
                            v_res,
                            False,
                            p_mid=p_res.get("model") or active_p_model,
                            v_mid=v_res.get("model") or active_v_model,
                        )
                    if h3_res is not None:
                        just_res = p_res if role == "primary" else (v_res if role == "verifier" else None)
                        just_mid = active_p_model if role == "primary" else active_v_model
                        if just_res is not None and just_res.get("letter") == h3_res.get("letter"):
                            _drop_pending_partners("2-of-3 riddle consensus", allow_salvage=False)
                            chosen_r, dec_r, h_flag = _resolve_authority(
                                just_res, h3_res, False, p_mid=just_mid, v_mid=h3_mid
                            )
                            return chosen_r, dec_r, h_flag
                return None

            def _maybe_launch_risky_emergency(now_t: float) -> None:
                nonlocal risky_emerg_launched
                if risky_emerg_launched or p_res is not None or v_res is not None:
                    return
                if not _usable(emerg_m) or (risky_hard_stop - now_t) < 0.8:
                    return
                p_b = active_p_prog.snapshot()["bytes_received"]
                v_b = v_prog.snapshot()["bytes_received"]
                both_zero_bytes = (p_b == 0 and v_b == 0)
                joke_zero_at = t_start + float(prof.get("joke_zero_byte_backup_sec", 2.8))
                any_zero_joke = (r_kind in ("joke", "pun")) and now_t >= joke_zero_at and (p_b == 0 or v_b == 0)
                joke_stall_trigger = ((r_kind in ("joke", "pun")) and now_t >= risky_emerg_at) or any_zero_joke
                if joke_stall_trigger or (now_t >= risky_emerg_at and both_zero_bytes) or (not pending):
                    risky_emerg_launched = True
                    print(
                        f"[RISKY-RESCUE] 0 votes at t={now_t - t_start:.2f}s (bytes={p_b}/{v_b}) -> "
                        f"firing fresh fast backup ({emerg_m})",
                        flush=True,
                    )
                    pending[_submit(emerg_m, emerg_prof, True, emerg_prog, e_cancel)] = "emergency"

            def _arbitrate_risky_survivor(
                survivor: dict[str, Any],
                default_decision: str,
            ) -> tuple[dict[str, Any], str, bool]:
                if emergency_res is not None:
                    s_tier = str(survivor.get("confidence_tier") or "")
                    e_tier = str(emergency_res.get("confidence_tier") or "")
                    e_ltr = emergency_res.get("letter")
                    s_ltr = survivor.get("letter")
                    if s_tier == "LOW_GUESS" and e_tier in ("HIGH_LOGIC", "VERIFIED_FACT") and e_ltr in ("A", "B", "C", "D"):
                        promoted = dict(emergency_res)
                        if s_ltr in ("A", "B", "C", "D") and s_ltr != e_ltr:
                            promoted["alt_letter"] = s_ltr
                            promoted["has_alt_interpretation"] = True
                        print(
                            f"[EMERGENCY-RESCUE] Promoted {e_tier} backup ({e_ltr}) over {s_tier} survivor ({s_ltr})",
                            flush=True,
                        )
                        return promoted, "EMERGENCY-RESCUE", False
                    if e_ltr in ("A", "B", "C", "D") and e_ltr != s_ltr and not survivor.get("secondary_letter"):
                        survivor["secondary_letter"] = e_ltr
                return survivor, default_decision, False

            q4_salvage_grace_used = False
            last_risky_early_scan = 0.0
            first_risky_vote_at: float | None = None

            def _try_risky_early_salvage(now_s: float) -> tuple[dict[str, Any], str, bool] | None:
                nonlocal last_risky_early_scan
                if (now_s - t_start) < early_salvage_gate_sec or p_res is not None or v_res is not None or emergency_res is not None:
                    return None
                if (now_s - last_risky_early_scan) < 0.15:
                    return None
                last_risky_early_scan = now_s
                for f_s, r_s in list(pending.items()):
                    mid_s = active_p_model if r_s == "primary" else (active_v_model if r_s == "verifier" else (h3_mid if r_s == "haiku3" else emerg_m))
                    prog_s = active_p_prog if r_s == "primary" else (v_prog if r_s == "verifier" else (h3_prog if r_s == "haiku3" else emerg_prog))
                    snap_s = prog_s.snapshot()
                    salv_s = salvage_early_buffer_commit(
                        snap_s["content_buf"],
                        snap_s["reasoning_buf"],
                        model_id=mid_s,
                        options=ocr_options,
                        require_complete_reason=(now_s < (dual_cutoff - 0.35)),
                    )
                    if salv_s is not None:
                        print(
                            f"[EARLY-BUFFER-SALVAGE {_seat_alias(mid_s)}] Promoted letter={salv_s['letter']} "
                            f"from {snap_s['bytes_received']}B at t={now_s - t_start:.2f}s",
                            flush=True,
                        )
                        _drop_pending_partners("Early buffer salvage", allow_salvage=False)
                        return _arbitrate_risky_survivor(salv_s, "EMERGENCY-RESCUE" if r_s == "emergency" else "ECO-SINGLE")
                return None

            while (pending or (not risky_emerg_launched and p_res is None and v_res is None and (risky_hard_stop - time.time()) >= 0.8)) and time.time() < dual_cutoff:
                if external_handle is not None and external_handle.cancel_event.is_set():
                    _drop_pending_partners("Cancelled by user", allow_salvage=False)
                    return None, "CANCELLED", False
                now = time.time()
                early_r_hit = _try_risky_early_salvage(now)
                if early_r_hit is not None:
                    return early_r_hit
                partner_hard_cap = min(dual_cutoff, hard_deadline - 0.15)
                if emergency_res is not None and p_res is None and v_res is None and now >= partner_hard_cap:
                    _drop_pending_partners("Emergency rescue @ cap", allow_salvage=False)
                    return emergency_res, "EMERGENCY-RESCUE", False
                if (p_res is not None) ^ (v_res is not None):
                    if first_risky_vote_at is None:
                        first_risky_vote_at = now
                    rem_progs = [
                        (active_p_prog if r_n == "primary" else (v_prog if r_n == "verifier" else (h3_prog if r_n == "haiku3" else emerg_prog)))
                        for r_n in pending.values()
                    ]
                    dyn_r_pg = _compute_dynamic_partner_grace(
                        rem_progs,
                        configured_pg=partner_grace,
                        is_lyric_translation=is_lyric_translation,
                    )
                    # Hold: uncertain fast lite survivor must not kill a running reasoning partner early.
                    _surv_res_w = p_res if p_res is not None else v_res
                    _surv_mid_w = active_p_model if p_res is not None else active_v_model
                    _partner_prog_w = active_v_model if p_res is not None else active_p_model
                    _partner_prog_obj_w = v_prog if p_res is not None else active_p_prog
                    _partner_bytes_w = int(_partner_prog_obj_w.snapshot()["bytes_received"] or 0)
                    _vision_rebus_w = payload_mode == "VISION" and (
                        is_emoji_visual_risk
                        or str(risk_reason or "").lower().startswith(("emoji_visual_puzzle:", "lyric_pop:", "lyric_translation:"))
                        or str((_surv_res_w or {}).get("question_type") or "").strip().upper() == "LYRIC_POP_CULTURE"
                    )
                    _hold_w = (
                        _surv_res_w is not None
                        and "3.5-flash-lite" in str(_surv_mid_w).lower()
                        and (
                            str(_surv_res_w.get("confidence_tier") or "").strip().upper() in ("MODERATE_UNCERTAIN", "LOW_GUESS")
                            or bool(_surv_res_w.get("needs_check"))
                            or bool(_surv_res_w.get("alt_letter") or _surv_res_w.get("backup_letter") or _surv_res_w.get("has_alt_interpretation"))
                            or float(_surv_res_w.get("self_confidence") or 100) <= 72
                            or (_vision_rebus_w and _partner_bytes_w > 0)
                        )
                        and _partner_prog_w not in (None, "")
                        and (("3.8-flash" in str(_partner_prog_w).lower()) or ("qwen4-max" in str(_partner_prog_w).lower()))
                        and (
                            _partner_bytes_w > 0
                            or (
                                (dual_cutoff - now) >= 1.2
                                and not (
                                    (now - t_start) >= 2.60
                                    and _partner_bytes_w == 0
                                )
                            )
                        )
                    )
                    if _hold_w:
                        dyn_r_pg = max(dyn_r_pg, min(partner_hard_cap, t_start + wall_grace_hold_cap_sec) - first_risky_vote_at)
                        early_release_at = min(partner_hard_cap, t_start + wall_grace_hold_cap_sec)
                    elif _partner_bytes_w == 0:
                        early_release_at = min(
                            early_release_at or dual_cutoff,
                            first_risky_vote_at + dyn_r_pg,
                            partner_hard_cap,
                            t_start + 2.60,
                        )
                    else:
                        early_release_at = min(early_release_at or dual_cutoff, first_risky_vote_at + dyn_r_pg, partner_hard_cap)
                if (
                    early_release_at is not None
                    and (p_res is not None or v_res is not None)
                    and not (p_res is not None and v_res is not None)
                    and now >= min(early_release_at, partner_hard_cap)
                ):
                    if (
                        not q4_salvage_grace_used
                        and p_res is None
                        and "qwen4-max" in str(active_p_model).lower()
                        and active_p_prog.snapshot()["bytes_received"] >= 600
                    ):
                        snap_q4 = active_p_prog.snapshot()
                        salv_q4 = salvage_stream_buffer_vote(
                            snap_q4["content_buf"],
                            snap_q4["reasoning_buf"],
                            model_id=active_p_model,
                        )
                        if salv_q4 is not None and v_res is not None:
                            _harvest_scout_idioms()
                            _drop_pending_partners("Q4 buffer salvaged", allow_salvage=False)
                            return _resolve_authority(salv_q4, v_res, False, p_mid=active_p_model, v_mid=active_v_model)
                        q4_salvage_grace_used = True
                        early_release_at = min(dual_cutoff, partner_hard_cap, t_start + wall_grace_hold_cap_sec, now + 0.45)
                        continue
                    _harvest_scout_idioms()
                    _drop_pending_partners(early_release_reason, allow_salvage=True)
                    if p_res is not None and v_res is not None:
                        return _resolve_authority(
                            p_res,
                            v_res,
                            False,
                            p_mid=p_res.get("model") or active_p_model,
                            v_mid=v_res.get("model") or active_v_model,
                        )
                    survivor = p_res if p_res is not None else v_res
                    print(
                        f"[{early_release_decision}] Concurrent single survivor ({now - t_start:.2f}s) -> early release",
                        flush=True,
                    )
                    return _arbitrate_risky_survivor(survivor, early_release_decision)
                _maybe_launch_risky_emergency(now)
                if not pending:
                    break
                cap_t = min(dual_cutoff, early_release_at, partner_hard_cap) if early_release_at is not None else dual_cutoff
                if (not risky_emerg_launched) and p_res is None and v_res is None:
                    joke_zero_at = t_start + float(prof.get("joke_zero_byte_backup_sec", 2.8))
                    cap_t = min(cap_t, joke_zero_at if r_kind in ("joke", "pun") else risky_emerg_at)
                wait_slice = max(0.01, min(0.03, cap_t - now))
                done, _ = wait(list(pending), timeout=wait_slice, return_when=FIRST_COMPLETED)
                if done:
                    resolved = _handle_risky_done(done)
                    if resolved is not None:
                        return resolved

            # Fix 1 (Zero-Result Cutoff Guard): if 0 models finished by dual_cutoff, wait up to zero_result_stop / risky_hard_stop
            guard_stop = risky_hard_stop if risky_emerg_launched else zero_result_stop
            if emergency_res is None and p_res is None and v_res is None and (pending or not risky_emerg_launched) and time.time() < guard_stop:
                print(
                    f"[ECO-ZERO-GUARD] 0 models finished within {dual_cutoff - t_start:.2f}s -> "
                    f"waiting until {guard_stop - t_start:.2f}s",
                    flush=True,
                )
                while emergency_res is None and p_res is None and v_res is None and time.time() < guard_stop:
                    if external_handle is not None and external_handle.cancel_event.is_set():
                        _drop_pending_partners("Cancelled by user", allow_salvage=False)
                        return None, "CANCELLED", False
                    now_z = time.time()
                    early_rz_hit = _try_risky_early_salvage(now_z)
                    if early_rz_hit is not None:
                        return early_rz_hit
                    _maybe_launch_risky_emergency(now_z)
                    if not pending:
                        break
                    guard_stop = max(guard_stop, risky_hard_stop if risky_emerg_launched else zero_result_stop)
                    wait_slice = max(0.01, min(0.03, guard_stop - now_z))
                    done, _ = wait(list(pending), timeout=wait_slice, return_when=FIRST_COMPLETED)
                    if done:
                        resolved = _handle_risky_done(done)
                        if resolved is not None:
                            return resolved

            if pending:
                _drop_pending_partners("Timeout: exceeded cutoff", allow_salvage=True)
            if p_res is not None and v_res is not None:
                _harvest_scout_idioms()
                return _resolve_authority(
                    p_res,
                    v_res,
                    False,
                    p_mid=p_res.get("model") or active_p_model,
                    v_mid=v_res.get("model") or active_v_model,
                )
            if p_res is not None:
                return _arbitrate_risky_survivor(p_res, "ECO-SINGLE")
            if v_res is not None:
                return _arbitrate_risky_survivor(v_res, "ECO-SINGLE")
            if emergency_res is not None:
                return emergency_res, "EMERGENCY-RESCUE", False

            for snap_src, mid in (
                (active_p_prog.snapshot(), active_p_model),
                (v_prog.snapshot(), active_v_model),
                (emerg_prog.snapshot(), emerg_m),
            ):
                if snap_src["content_buf"] or snap_src["reasoning_buf"]:
                    partial = extract_partial_stream_answer(snap_src["content_buf"], snap_src["reasoning_buf"])
                    if partial is not None and partial.get("letter") in ("A", "B", "C", "D"):
                        partial["model"] = mid
                        partial["search_used"] = bool(presearch_evidence and "[WEB_CONTEXT]" in str(presearch_evidence))
                        return partial, "STREAM-PARTIAL", False
            return None, "PRIMARY", False

        # Branch B: Standard card -> Stage 1 Primary, Stage 2 Fresh Hedge, Stage 3 Fresh Emergency Rescue
        p_cancel = threading.Event()
        h_cancel = threading.Event()
        e_cancel = threading.Event()
        emerg_prog = CallProgress(model_id=emerg_m)
        p_fut = _submit(primary_m, primary_prof, False, primary_prog, p_cancel) if _usable(primary_m) else None
        pending_s: dict[Future[dict[str, Any]], str] = {}
        if p_fut is not None:
            pending_s[p_fut] = "primary"
            if payload_mode == "VISION" and _usable(hedge_m) and hedge_m != primary_m:
                # Mandatory concurrent 2-vendor Vision batch at t=0 (never solo hedge-wait on Vision).
                hedge_launched = True
                hedge_started_at = time.time()
                record_hedge(primary_m, hedge_m)
                print(f"[ECO-VISION-DUO] launching concurrent vision hedge {hedge_m} at t=0", flush=True)
                pending_s[_submit(hedge_m, hedge_prof, True, hedge_prog, h_cancel)] = "hedge"
        elif _usable(hedge_m):
            hedge_launched = True
            pending_s[_submit(hedge_m, hedge_prof, True, hedge_prog, h_cancel)] = "hedge"

        hedge_res: dict[str, Any] | None = None
        hedge_release_at: float | None = None
        hedge_started_at = t_start
        emergency_launched = False
        emerg_started_at = t_start
        emergency_at = t_start + float(prof.get("emergency_rescue_trigger_sec", 3.0))
        branch_b_stop = min(hard_deadline - 0.15, max(zero_result_stop, hard_deadline - 0.15))
        seat_errors: dict[str, str] = {}
        last_b_early_scan = 0.0

        def _abort_branch_b_all() -> None:
            now_ab = time.time()
            p_cancel.set()
            h_cancel.set()
            e_cancel.set()
            primary_prog.abort_stream()
            hedge_prog.abort_stream()
            emerg_prog.abort_stream()
            for f_rem, role_rem in list(pending_s.items()):
                if role_rem == "primary":
                    mid_rem, prog_rem, sub_rem = primary_m, primary_prog, t_start
                elif role_rem == "hedge":
                    mid_rem, prog_rem, sub_rem = hedge_m, hedge_prog, hedge_started_at
                else:
                    mid_rem, prog_rem, sub_rem = emerg_m, emerg_prog, emerg_started_at
                self._turn_dropped_models.add(str(mid_rem or "").strip().lower())
                if prog_rem.snapshot()["bytes_received"] < 40 and (now_ab - sub_rem) >= 1.50:
                    self._record_model_stall(mid_rem, prog_rem.snapshot()["bytes_received"], elapsed_sec=now_ab - sub_rem)
                f_rem.cancel()
            if pending_s and hasattr(self.client, "mark_sibling_aborted"):
                self.client.mark_sibling_aborted()

        def _branch_b_diag(role_name: str, prog_obj: CallProgress) -> str:
            snap_b = prog_obj.snapshot()
            b_cnt = snap_b["bytes_received"]
            rb_cnt = int(snap_b.get("reasoning_bytes", 0) or 0)
            err_s = seat_errors.get(role_name)
            b_txt = f"bytes={b_cnt}/rbytes={rb_cnt}" if rb_cnt > 0 else f"bytes={b_cnt}"
            return f"{b_txt}/{err_s}" if err_s else b_txt

        while True:
            if external_handle is not None and external_handle.cancel_event.is_set():
                _abort_branch_b_all()
                return None, "CANCELLED", hedge_launched
            now = time.time()
            if hedge_res is not None and hedge_release_at is not None and now >= hedge_release_at:
                _abort_branch_b_all()
                print(
                    f"[ECO-HEDGE-RELEASE] Hedge {hedge_m} done -> releasing fast ({now - t_start:.2f}s)",
                    flush=True,
                )
                return hedge_res, "HEDGE-RESCUE", hedge_launched

            if (now - t_start) >= 3.40 and hedge_res is None and (now - last_b_early_scan) >= 0.15:
                last_b_early_scan = now
                for f_b, r_b in list(pending_s.items()):
                    mid_b = primary_m if r_b == "primary" else (hedge_m if r_b == "hedge" else emerg_m)
                    prog_b = primary_prog if r_b == "primary" else (hedge_prog if r_b == "hedge" else emerg_prog)
                    snap_b = prog_b.snapshot()
                    salv_b = salvage_early_buffer_commit(
                        snap_b["content_buf"],
                        snap_b["reasoning_buf"],
                        model_id=mid_b,
                        options=ocr_options,
                        require_complete_reason=(now < (branch_b_stop - 0.35)),
                    )
                    if salv_b is not None:
                        print(
                            f"[EARLY-BUFFER-SALVAGE {_seat_alias(mid_b)}] Promoted letter={salv_b['letter']} "
                            f"from {snap_b['bytes_received']}B at t={now - t_start:.2f}s",
                            flush=True,
                        )
                        _abort_branch_b_all()
                        dec_b = "EMERGENCY-RESCUE" if r_b == "emergency" else ("HEDGE-RESCUE" if r_b == "hedge" else "ECO-SOLO")
                        return salv_b, dec_b, hedge_launched

            if now >= branch_b_stop:
                break

            p_bytes_now = primary_prog.snapshot()["bytes_received"]
            h_bytes_now = hedge_prog.snapshot()["bytes_received"]
            if p_bytes_now == 0:
                eff_hedge_at = early_zero_hedge_at
            elif p_bytes_now < 40:
                # Slow trickle-stall: hedge at 2.30s unless a shorter configured trigger applies.
                _trickle_sec = float(prof.get("slow_trickle_hedge_sec", 2.30))
                eff_hedge_at = (t_start + _trickle_sec) if (hedge_at - t_start) >= 1.0 else hedge_at
            elif p_bytes_now < 140:
                eff_hedge_at = hedge_at
            else:
                eff_hedge_at = max(hedge_at, t_start + 2.60)
            if (
                not hedge_launched
                and p_fut in pending_s
                and now >= eff_hedge_at
                and _usable(hedge_m)
                and (branch_b_stop - now) >= 0.8
            ):
                hedge_launched = True
                hedge_started_at = now
                record_hedge(primary_m, hedge_m)
                print(
                    f"[ECO-HEDGE] {primary_m} stall (bytes={p_bytes_now}) at t={now - t_start:.2f}s -> launching {hedge_m} (fresh)",
                    flush=True,
                )
                pending_s[_submit(hedge_m, hedge_prof, True, hedge_prog, h_cancel)] = "hedge"

            if (
                not emergency_launched
                and hedge_res is None
                and ((now >= emergency_at) or (not pending_s))
                and max(p_bytes_now, h_bytes_now) < 180
                and _usable(emerg_m)
                and (branch_b_stop - now) >= 0.55
            ):
                emergency_launched = True
                emerg_started_at = now
                print(
                    f"[BRANCH-B-RESCUE] 0 results at t={now - t_start:.2f}s "
                    f"({_seat_alias(primary_m)} {_branch_b_diag('primary', primary_prog)}, "
                    f"{_seat_alias(hedge_m)} {_branch_b_diag('hedge', hedge_prog)}) -> "
                    f"firing fresh emergency rescue ({emerg_m})",
                    flush=True,
                )
                pending_s[_submit(emerg_m, emerg_prof, True, emerg_prog, e_cancel)] = "emergency"

            if not pending_s:
                break

            if now >= branch_b_stop:
                break

            next_evt = branch_b_stop
            if hedge_release_at is not None:
                next_evt = min(next_evt, hedge_release_at)
            if not hedge_launched and p_fut in pending_s:
                next_evt = min(next_evt, eff_hedge_at)
            if not emergency_launched and hedge_res is None:
                next_evt = min(next_evt, emergency_at)
            wait_slice = max(0.01, min(0.03, next_evt - time.time()))
            done, _ = wait(list(pending_s), timeout=wait_slice, return_when=FIRST_COMPLETED)
            for fut in done:
                role = pending_s.pop(fut)
                if role == "primary":
                    mid, prog_r = primary_m, primary_prog
                elif role == "hedge":
                    mid, prog_r = hedge_m, hedge_prog
                else:
                    mid, prog_r = emerg_m, emerg_prog
                try:
                    res = fut.result()
                except Exception as exc:
                    status = extract_status_code(exc)
                    msg = f"{mid}({status or type(exc).__name__}): {str(exc)[:100]}"
                    errors.append(msg)
                    seat_errors[role] = type(exc).__name__
                    b_rx = prog_r.snapshot()["bytes_received"]
                    self._record_night_turbo_outcome(mid, b_rx, succeeded=False)
                    print(
                        f"[HEDGE-DROP {_seat_alias(mid)}] {type(exc).__name__}: {str(exc)[:100]} "
                        f"(bytes={b_rx}, t={time.time() - t_start:.2f}s)",
                        flush=True,
                    )
                    if is_transient_error(exc):
                        record_transient_error(mid, status_code=status, error_msg=str(exc))
                    if role == "primary":
                        if hedge_res is not None:
                            _abort_branch_b_all()
                            return hedge_res, "HEDGE-RESCUE", hedge_launched
                        if not hedge_launched and _usable(hedge_m) and (branch_b_stop - time.time()) >= 0.8:
                            hedge_launched = True
                            record_hedge(primary_m, hedge_m)
                            print(
                                f"[ECO-HEDGE] {primary_m} failed early -> launching {hedge_m} (fresh)",
                                flush=True,
                            )
                            pending_s[_submit(hedge_m, hedge_prof, True, hedge_prog, h_cancel)] = "hedge"
                    continue

                if res.get("letter") not in ("A", "B", "C", "D"):
                    self._record_night_turbo_outcome(mid, prog_r.snapshot()["bytes_received"], succeeded=False)
                else:
                    self._record_night_turbo_outcome(mid, max(1, prog_r.snapshot()["bytes_received"]), succeeded=True)
                if res.get("letter") not in ("A", "B", "C", "D"):
                    seat_errors[role] = "InvalidAnswer"
                    b_rx = prog_r.snapshot()["bytes_received"]
                    self._record_night_turbo_outcome(mid, b_rx, succeeded=False)
                    print(
                        f"[HEDGE-DROP {_seat_alias(mid)}] InvalidAnswer: missing valid letter A-D "
                        f"(bytes={b_rx}, t={time.time() - t_start:.2f}s)",
                        flush=True,
                    )
                    continue

                if role == "emergency":
                    _abort_branch_b_all()
                    return res, "EMERGENCY-RESCUE", hedge_launched

                if role == "hedge":
                    if p_fut in pending_s and time.time() < branch_b_stop:
                        hedge_res = res
                        if res.get("confidence_tier") in ("VERIFIED_FACT", "HIGH_LOGIC"):
                            hedge_release_at = min(dual_cutoff, time.time() + hedge_grace_sec)
                        continue
                    _abort_branch_b_all()
                    return res, "HEDGE-RESCUE", hedge_launched

                # role == "primary" succeeded cleanly!
                _abort_branch_b_all()

                tier_p = res.get("confidence_tier") or "HIGH_LOGIC"
                needs_adapt = tier_p in ("MODERATE_UNCERTAIN", "LOW_GUESS") or bool(res.get("has_alt_interpretation", False))
                if not needs_adapt:
                    return res, "ECO-SOLO", hedge_launched

                flash_esc_m = _preferred_gemini_flash(prof)
                rem_for_g35 = hard_deadline - time.time()
                g35_upgradable = (
                    tier_p in ("MODERATE_UNCERTAIN", "LOW_GUESS")
                    and rem_for_g35 >= 1.8
                    and not _is_gemini_pro_flash(primary_m)
                    and _usable(flash_esc_m)
                )
                if (
                    hedge_res is not None
                    and hedge_m == verifier_m
                    and not _is_gemini_pro_flash(verifier_m)
                    and not g35_upgradable
                ):
                    return _resolve_authority(
                        res,
                        hedge_res,
                        hedge_launched,
                        p_mid=res.get("model") or primary_m,
                        v_mid=hedge_res.get("model") or hedge_m,
                    )

                elapsed_b = time.time() - t_start
                rem_raw = hard_deadline - time.time()
                use_adaptive_g35 = (
                    (elapsed_b <= 2.6 or (tier_p in ("MODERATE_UNCERTAIN", "LOW_GUESS") and rem_raw >= 1.8))
                    and not _is_gemini_pro_flash(primary_m)
                    and _usable(flash_esc_m)
                )
                if use_adaptive_g35:
                    adapt_m = flash_esc_m
                    adapt_dl = (
                        min(hard_deadline, max(t_start + 5.2, time.time() + 2.2))
                        if tier_p in ("MODERATE_UNCERTAIN", "LOW_GUESS") and rem_raw >= 1.8
                        else min(hard_deadline, t_start + 5.2)
                    )
                    rem_adapt = adapt_dl - time.time()
                    if rem_adapt >= min(verify_min_rem, 1.8):
                        adapt_prof = _role_profile(adapt_m, None, None, 480)
                        adapt_prof["thinking_enabled"] = True
                        adapt_prof["thinking_budget"] = 160
                        adapt_prof["reasoning_effort"] = None
                        adapt_prof["max_tokens"] = 480
                        adapt_prof["bypass_thinking_floor"] = True
                        print(
                            f"[ECO-ADAPTIVE-ESCALATE] {primary_m}={res['letter']} ({tier_p}, alt={bool(res.get('has_alt_interpretation'))}, "
                            f"t={elapsed_b:.2f}s, remaining {rem_adapt:.2f}s) -> {adapt_m}",
                            flush=True,
                        )
                        try:
                            v_res = self.client.complete_quiz(
                                model_id=adapt_m,
                                img_bytes=img_bytes if payload_mode == "VISION" else None,
                                b64_img=b64_img if payload_mode == "VISION" else None,
                                profile=adapt_prof,
                                search_mode=s_mode,
                                hard_deadline=adapt_dl,
                                fresh_connection=True,
                                fresh_socket=True,
                                mime_type=mime_type,
                                progress=verifier_prog,
                                presearch_evidence=presearch_evidence,
                                presearch_meta=presearch_meta,
                                text_prompt=text_prompt if payload_mode == "TEXT-ONLY" else None,
                                archetype_tag=risk_reason,
                            )
                            if v_res.get("letter") in ("A", "B", "C", "D"):
                                return _resolve_authority(
                                    res,
                                    v_res,
                                    hedge_launched,
                                    p_mid=res.get("model") or primary_m,
                                    v_mid=v_res.get("model") or adapt_m,
                                )
                        except Exception as exc:
                            status = extract_status_code(exc)
                            errors.append(f"{adapt_m}({status or type(exc).__name__}): {str(exc)[:100]}")
                            if is_transient_error(exc):
                                record_transient_error(adapt_m, status_code=status, error_msg=str(exc))
                        return res, "ECO-SOLO", hedge_launched

                rem_budget = hard_deadline - time.time()
                esc_m = verifier_m
                esc_prof = verifier_prof
                esc_fresh_sock = False
                if (
                    tier_p in ("MODERATE_UNCERTAIN", "LOW_GUESS")
                    and rem_budget >= 2.8
                    and not _is_gemini_pro_flash(esc_m)
                    and _usable(flash_esc_m)
                    and not _is_gemini_pro_flash(primary_m)
                ):
                    esc_m = flash_esc_m
                    esc_prof = _role_profile(esc_m, None, None, 480)
                    esc_prof["thinking_enabled"] = True
                    esc_prof["thinking_budget"] = 160
                    esc_prof["reasoning_effort"] = None
                    esc_prof["max_tokens"] = 480
                    esc_prof["bypass_thinking_floor"] = True
                    esc_fresh_sock = True
                if rem_budget >= verify_min_rem and _usable(esc_m) and esc_m != primary_m:
                    print(
                        f"[ECO-ESCALATE] {primary_m}={res['letter']} ({tier_p}, remaining {rem_budget:.2f}s) -> {esc_m}",
                        flush=True,
                    )
                    try:
                        v_res = self.client.complete_quiz(
                            model_id=esc_m,
                            img_bytes=img_bytes if payload_mode == "VISION" else None,
                            b64_img=b64_img if payload_mode == "VISION" else None,
                            profile=esc_prof,
                            search_mode=s_mode,
                            hard_deadline=hard_deadline,
                            fresh_connection=True,
                            fresh_socket=esc_fresh_sock,
                            mime_type=mime_type,
                            progress=verifier_prog,
                            presearch_evidence=presearch_evidence,
                            presearch_meta=presearch_meta,
                            text_prompt=text_prompt if payload_mode == "TEXT-ONLY" else None,
                            archetype_tag=risk_reason,
                        )
                        if v_res.get("letter") in ("A", "B", "C", "D"):
                            return _resolve_authority(
                                res,
                                v_res,
                                hedge_launched,
                                p_mid=res.get("model") or primary_m,
                                v_mid=v_res.get("model") or verifier_m,
                            )
                    except Exception as exc:
                        status = extract_status_code(exc)
                        errors.append(f"{verifier_m}({status or type(exc).__name__}): {str(exc)[:100]}")
                        if is_transient_error(exc):
                            record_transient_error(verifier_m, status_code=status, error_msg=str(exc))
                return res, "ECO-SOLO", hedge_launched

        now_end = time.time()
        for f_rem, role_rem in list(pending_s.items()):
            mid_rem = primary_m if role_rem == "primary" else (hedge_m if role_rem == "hedge" else emerg_m)
            prog_rem = primary_prog if role_rem == "primary" else (hedge_prog if role_rem == "hedge" else emerg_prog)
            snap_rem = prog_rem.snapshot()
            rb_rem = int(snap_rem.get("reasoning_bytes", 0) or 0)
            rb_rem_tag = f", rbytes={rb_rem}" if rb_rem > 0 else ""
            print(
                f"[HEDGE-DROP {_seat_alias(mid_rem)}] Timeout: exceeded deadline "
                f"(bytes={snap_rem['bytes_received']}{rb_rem_tag}, t={now_end - t_start:.2f}s)",
                flush=True,
            )

        if hedge_res is not None:
            _abort_branch_b_all()
            return hedge_res, "HEDGE-RESCUE", hedge_launched

        for prog_s, mid_s, role_s in (
            (primary_prog, primary_m, "primary"),
            (hedge_prog, hedge_m, "hedge"),
            (emerg_prog, emerg_m, "emergency"),
        ):
            snap_s = prog_s.snapshot()
            salvaged_s = salvage_stream_buffer_vote(snap_s["content_buf"], snap_s["reasoning_buf"], model_id=mid_s)
            if salvaged_s is not None:
                _abort_branch_b_all()
                print(
                    f"[BUFFER-SALVAGE {_seat_alias(mid_s)}] Promoted valid JSON vote={salvaged_s['letter']} "
                    f"from {snap_s['bytes_received']}B buffer",
                    flush=True,
                )
                dec_s = "EMERGENCY-RESCUE" if role_s == "emergency" else ("HEDGE-RESCUE" if role_s == "hedge" else "ECO-SOLO")
                return salvaged_s, dec_s, hedge_launched

        _abort_branch_b_all()

        for snap_src, mid in (
            (primary_prog.snapshot(), primary_m),
            (hedge_prog.snapshot(), hedge_m),
            (emerg_prog.snapshot(), emerg_m),
        ):
            if snap_src["content_buf"] or snap_src["reasoning_buf"]:
                partial = extract_partial_stream_answer(snap_src["content_buf"], snap_src["reasoning_buf"])
                if partial is not None and partial.get("letter") in ("A", "B", "C", "D"):
                    partial["model"] = mid
                    partial["search_used"] = bool(presearch_evidence and "[WEB_CONTEXT]" in str(presearch_evidence))
                    return partial, "STREAM-PARTIAL", hedge_launched

        return None, "PRIMARY", hedge_launched

    def _merge_presolve_lists(
        self,
        winner: dict[str, Any],
        others: list[dict[str, Any]],
    ) -> tuple[list[str], list[str]]:
        canonical_low = str(winner.get("canonical_answer") or "").strip().lower()
        aliases: list[str] = []
        seen_a = {canonical_low} if canonical_low else set()
        idioms: list[str] = []
        seen_i: set[str] = set()
        for res in [winner, *others]:
            for raw_a in (res.get("aliases") or []):
                txt_a = str(raw_a or "").strip()
                low_a = txt_a.lower()
                if txt_a and low_a not in seen_a:
                    seen_a.add(low_a)
                    aliases.append(txt_a)
            for raw_i in (res.get("en_idioms") or []):
                txt_i = str(raw_i or "").strip()
                low_i = txt_i.lower()
                if txt_i and low_i not in seen_i:
                    seen_i.add(low_i)
                    idioms.append(txt_i)
        return aliases[:6], idioms[:6]

    def _presolve_eco_smart(
        self,
        *,
        question_text: str,
        prof: dict[str, Any],
        s_mode: str,
        t_start: float,
        hard_deadline: float,
        is_risky: bool,
        risk_reason: str,
        presearch_evidence: str | None,
        presearch_meta: dict[str, Any] | None,
        entry: _PreSolveCacheEntry,
    ) -> tuple[dict[str, Any] | None, str]:
        """Run Eco-Smart Question-Only pre-solve preserving exact roster and risk escalation."""
        primary_m = prof["primary_model"]
        r_kind = _riddle_kind(risk_reason)
        risk_lower = str(risk_reason or "").strip().lower()
        is_cipher_decode = risk_lower.startswith("cipher_decode:")
        is_lyric_pop = risk_lower.startswith(("lyric_pop:", "lyric_translation:", "pop_culture_media:"))
        is_deep_risk = (r_kind == "pun") or is_cipher_decode or is_lyric_pop
        riddle_verifier_m = str(prof.get("riddle_verifier_model") or "")
        cipher_verifier_m = str(prof.get("cipher_verifier_model") or "")
        lyric_verifier_m = str(prof.get("lyric_verifier_model") or "")
        verifier_m = _eco_verifier_for_risk(prof, risk_reason)
        hedge_m = str(prof.get("fast_hedge_model") or "gemini/gemini-3.5-flash-lite")
        emerg_m = str(prof.get("emergency_rescue_model") or _preferred_gemini_flash(prof))

        def _usable(mid: str) -> bool:
            in_cd, _ = is_model_in_cooldown(mid)
            return bool(mid) and not get_model_caps(mid).disabled and not in_cd and not self._is_model_in_cooldown(mid)

        def _role_prof(mid: str, eff_key: str, tok_key: str, def_tok: int) -> dict[str, Any]:
            spec = get_model_spec(mid)
            effort = prof.get(eff_key, spec.get("default_reasoning_effort"))
            thinking_on = bool(spec.get("supports_thinking_extra_body", False)) and bool(
                prof.get("thinking_enabled", True)
            )
            return {
                **prof,
                "thinking_enabled": thinking_on,
                "reasoning_effort": effort,
                "max_tokens": int(prof.get(tok_key, def_tok)),
                "use_json_schema": bool(prof.get("use_json_schema", False)),
                "stream": True,
            }

        p_tok_key = "deep_primary_max_tokens" if (is_deep_risk and "deep_primary_max_tokens" in prof) else "primary_max_tokens"
        p_prof = _role_prof(primary_m, "primary_reasoning_effort", p_tok_key, 1024 if is_deep_risk else 768)
        if "luna" in primary_m.lower():
            p_prof["read_timeout_sec"] = min(float(p_prof.get("read_timeout_sec", 7.4)), 2.4)
        v_eff_k = (
            "riddle_verifier_reasoning_effort"
            if r_kind == "pun"
            else ("cipher_verifier_reasoning_effort" if is_cipher_decode else ("lyric_verifier_reasoning_effort" if is_lyric_pop else "verifier_reasoning_effort"))
        )
        v_tok_k = (
            "riddle_verifier_max_tokens"
            if r_kind == "pun"
            else ("cipher_verifier_max_tokens" if is_cipher_decode else ("lyric_verifier_max_tokens" if is_lyric_pop else "verifier_max_tokens"))
        )
        v_prof = _role_prof(verifier_m, v_eff_k, v_tok_k, 768)
        h_prof = _role_prof(hedge_m, "hedge_reasoning_effort", "hedge_max_tokens", 768)
        e_prof = _role_prof(emerg_m, "emergency_rescue_reasoning_effort", "emergency_rescue_max_tokens", 384)
        e_prof["read_timeout_sec"] = float(prof.get("emergency_rescue_timeout_sec", 2.4))

        def _submit_ps(mid: str, r_prof: dict[str, Any], fresh: bool, prog: CallProgress, c_ev: threading.Event) -> Future[dict[str, Any]]:
            entry.register_seat(c_ev, prog)
            return self._executor.submit(
                self.client.complete_presolve,
                model_id=mid,
                question_text=question_text,
                profile=r_prof,
                search_mode=s_mode,
                hard_deadline=hard_deadline,
                fresh_connection=fresh,
                progress=prog,
                presearch_evidence=presearch_evidence,
                presearch_meta=presearch_meta,
                cancel_event=c_ev,
                riddle_mode=r_kind,
                archetype_tag=risk_reason,
            )

        def _format_two(p_r: dict[str, Any], v_r: dict[str, Any], p_mid: str, v_mid: str) -> tuple[dict[str, str], str]:
            p_lbl = _seat_alias(p_mid)[:10]
            v_lbl = _seat_alias(v_mid)[:10]
            if p_lbl == v_lbl:
                p_lbl, v_lbl = f"{p_lbl[:8]}1", f"{v_lbl[:8]}2"
            pa = "?" if p_r.get("option_dependent") else str(p_r.get("canonical_answer") or "-")[:18]
            va = "?" if v_r.get("option_dependent") else str(v_r.get("canonical_answer") or "-")[:18]
            return {p_lbl: pa, v_lbl: va}, f"{p_lbl}:{pa} {v_lbl}:{va}"

        if is_risky:
            ps_p_mid = primary_m
            ps_v_mid = verifier_m
            ps_p_prof = p_prof
            ps_v_prof = v_prof
            if r_kind == "joke":
                if _usable("gemini/gemini-3.8-flash"):
                    ps_p_mid = "gemini/gemini-3.8-flash"
                    ps_p_prof = {
                        **prof,
                        "thinking_enabled": True,
                        "reasoning_effort": "low",
                        "thinking_budget": None,
                        "max_tokens": 360,
                        "read_timeout_sec": 2.7,
                        "use_json_schema": bool(prof.get("use_json_schema", False)),
                        "stream": True,
                    }
                if _usable("gemini/gemini-3.5-flash-lite"):
                    ps_v_mid = "gemini/gemini-3.5-flash-lite"
                    ps_v_prof = {
                        **prof,
                        "thinking_enabled": False,
                        "thinking_budget": 0,
                        "reasoning_effort": None,
                        "max_tokens": 240,
                        "read_timeout_sec": 2.7,
                        "bypass_thinking_floor": True,
                        "use_json_schema": bool(prof.get("use_json_schema", False)),
                        "stream": True,
                    }
            p_cancel, v_cancel, e_cancel = threading.Event(), threading.Event(), threading.Event()
            p_prog, v_prog, e_prog = CallProgress(ps_p_mid), CallProgress(ps_v_mid), CallProgress(emerg_m)
            active_v = ps_v_mid if (_usable(ps_v_mid) and ps_v_mid != ps_p_mid) else hedge_m
            if active_v == ps_p_mid or not _usable(active_v):
                _ps_seats = self._dedupe_seats(
                    [ps_p_mid, active_v],
                    ["gemini/gemini-3.5-flash-lite", "gemini/gemini-3.8-flash", "qwen4-max", "claude-haiku-5-5"],
                )
                if len(_ps_seats) > 1:
                    active_v = _ps_seats[1]
            v_rprof = ps_v_prof if active_v == ps_v_mid else h_prof
            pending: dict[Future[dict[str, Any]], str] = {}
            if _usable(ps_p_mid):
                pending[_submit_ps(ps_p_mid, ps_p_prof, False, p_prog, p_cancel)] = "primary"
            if _usable(active_v) and active_v != ps_p_mid:
                pending[_submit_ps(active_v, v_rprof, True, v_prog, v_cancel)] = "verifier"
            p_res: dict[str, Any] | None = None
            v_res: dict[str, Any] | None = None
            dual_cutoff = min(t_start + float(prof.get("dual_cutoff_sec", 6.6)), hard_deadline - 0.15)
            partner_grace = float(
                prof.get("escalated_partner_grace_sec", 3.4)
                if _is_gemini_pro_flash(active_v)
                else prof.get("partner_grace_sec", 2.6)
            )
            emerg_at = t_start + float(prof.get("risky_emergency_rescue_sec", 5.4))
            emerg_launched = False
            release_at: float | None = None

            def _stop_all() -> None:
                p_cancel.set()
                v_cancel.set()
                e_cancel.set()
                for pr in (p_prog, v_prog, e_prog):
                    pr.abort_stream()
                for f_r in list(pending):
                    f_r.cancel()
                pending.clear()

            while pending and time.time() < dual_cutoff:
                if entry.cancel_event.is_set():
                    _stop_all()
                    return None, "CANCELLED"
                now_t = time.time()
                if (
                    is_risky
                    and str(risk_reason or "").lower().startswith(("math_word:", "keyword:"))
                    and entry.phase2_arrived.is_set()
                    and p_res is not None
                    and v_res is None
                    and (not bool(p_res.get("option_dependent")))
                    and str(p_res.get("confidence_tier") or "").strip().upper() in ("VERIFIED_FACT", "HIGH_LOGIC")
                ):
                    break
                if release_at is not None and now_t >= release_at and (p_res is not None or v_res is not None):
                    break
                if (not emerg_launched) and p_res is None and v_res is None and now_t >= emerg_at and _usable(emerg_m):
                    emerg_launched = True
                    pending[_submit_ps(emerg_m, e_prof, True, e_prog, e_cancel)] = "emergency"
                wait_s = max(0.01, min(0.03, dual_cutoff - now_t))
                done, _ = wait(list(pending), timeout=wait_s, return_when=FIRST_COMPLETED)
                for f_d in done:
                    role = pending.pop(f_d)
                    ps_mid = primary_m if role == "primary" else (active_v if role == "verifier" else emerg_m)
                    ps_prog = p_prog if role == "primary" else (v_prog if role == "verifier" else e_prog)
                    try:
                        r_d = f_d.result()
                        self._record_model_success(ps_mid, max(1, ps_prog.snapshot()["bytes_received"]))
                    except Exception:
                        if not entry.cancel_event.is_set():
                            self._record_model_stall(ps_mid, ps_prog.snapshot()["bytes_received"])
                        continue
                    if role == "emergency":
                        _stop_all()
                        return r_d, "EMERGENCY-RESCUE"
                    eff_pg = min(partner_grace, min(1.2, max(0.0, 5.8 - (time.time() - t_start))))
                    if role == "primary":
                        p_res = r_d
                        if v_res is None and pending:
                            release_at = min(dual_cutoff, time.time() + eff_pg)
                    else:
                        v_res = r_d
                        if p_res is None and pending and release_at is None:
                            release_at = min(dual_cutoff, time.time() + eff_pg)
                    if p_res is not None and v_res is not None:
                        break
                if p_res is not None and v_res is not None:
                    break

            _stop_all()
            if p_res is not None and v_res is not None:
                v_map, v_str = _format_two(p_res, v_res, primary_m, active_v)
                agree = _presolve_answers_equivalent(p_res, v_res)
                if agree:
                    chosen = dict(p_res)
                    t_rk = {"LOW_GUESS": 0, "MODERATE_UNCERTAIN": 1, "HIGH_LOGIC": 2, "VERIFIED_FACT": 3}
                    t_p = str(p_res.get("confidence_tier") or "HIGH_LOGIC")
                    t_v = str(v_res.get("confidence_tier") or "HIGH_LOGIC")
                    chosen["confidence_tier"] = t_p if t_rk.get(t_p, 2) <= t_rk.get(t_v, 2) else t_v
                    al, idm = self._merge_presolve_lists(chosen, [v_res])
                    chosen["aliases"] = al
                    chosen["en_idioms"] = idm
                    chosen["votes"] = v_map
                    chosen["votes_str"] = v_str
                    return chosen, "ECO-CONSENSUS"
                p_rk = _EPISTEMIC_TIER_RANK.get(str(p_res.get("confidence_tier") or "HIGH_LOGIC"), 3)
                v_rk = _EPISTEMIC_TIER_RANK.get(str(v_res.get("confidence_tier") or "HIGH_LOGIC"), 3)
                if v_rk > p_rk or (v_rk == p_rk and (is_lyric_pop or is_cipher_decode or r_kind == "pun") and _is_gemini_pro_flash(active_v)):
                    chosen = dict(v_res)
                    other = p_res
                    chosen["tier_override"] = v_rk >= 4 and p_rk <= 2
                else:
                    chosen = dict(p_res)
                    other = v_res
                    chosen["tier_override"] = p_rk >= 4 and v_rk <= 2
                al, idm = self._merge_presolve_lists(chosen, [other])
                chosen["aliases"] = al
                chosen["en_idioms"] = idm
                chosen["votes"] = v_map
                chosen["votes_str"] = v_str
                return chosen, "ECO-VERIFY"
            if p_res is not None:
                return p_res, ("ECO-SOLO-FAST" if str(p_res.get("confidence_tier")) == "VERIFIED_FACT" else "ECO-SINGLE")
            if v_res is not None:
                return v_res, "ECO-SINGLE"
            return None, "PRIMARY"

        # Non-risky Branch B: Primary + ultra-fast Phase-1 hedge (G3.5-Lite / Haiku) capped <= 2.60s
        p_cancel, h_cancel, e_cancel = threading.Event(), threading.Event(), threading.Event()
        ps_hedge_m = (
            "gemini/gemini-3.5-flash-lite"
            if primary_m != "gemini/gemini-3.5-flash-lite" and _usable("gemini/gemini-3.5-flash-lite")
            else hedge_m
        )
        if "luna" in str(ps_hedge_m).lower() and not _usable(ps_hedge_m) and _usable("claude-haiku-5-5"):
            ps_hedge_m = "claude-haiku-5-5"  # Luna in cooldown -> Haiku presolve hedge
        ps_hedge_prof = (
            _role_prof(ps_hedge_m, None, "fast_backup_max_tokens", 200)
            if "3.5-flash-lite" in ps_hedge_m.lower()
            else h_prof
        )
        if "3.5-flash-lite" in ps_hedge_m.lower():
            ps_hedge_prof["thinking_enabled"] = False
            ps_hedge_prof["thinking_budget"] = 0
            ps_hedge_prof["reasoning_effort"] = None
        p_prog, h_prog, e_prog = CallProgress(primary_m), CallProgress(ps_hedge_m), CallProgress(emerg_m)
        pending_b: dict[Future[dict[str, Any]], str] = {}
        if _usable(primary_m):
            pending_b[_submit_ps(primary_m, p_prof, False, p_prog, p_cancel)] = "primary"
        elif _usable(ps_hedge_m):
            pending_b[_submit_ps(ps_hedge_m, ps_hedge_prof, True, h_prog, h_cancel)] = "hedge"
        hedge_at = t_start + float(prof.get("presolve_hedge_trigger_sec", 0.9))
        hedge_grace = float(prof.get("hedge_grace_sec", 0.35))
        emerg_at = t_start + min(1.8, float(prof.get("emergency_rescue_trigger_sec", 3.0)))
        hedge_launched = any(r == "hedge" for r in pending_b.values())
        emerg_launched = False
        hedge_res: dict[str, Any] | None = None
        hedge_done_at = 0.0

        def _abort_b() -> None:
            p_cancel.set()
            h_cancel.set()
            e_cancel.set()
            for pr in (p_prog, h_prog, e_prog):
                pr.abort_stream()
            for f_r in list(pending_b):
                f_r.cancel()
            pending_b.clear()

        while pending_b and time.time() < hard_deadline:
            if entry.cancel_event.is_set():
                _abort_b()
                return None, "CANCELLED"
            now_t = time.time()
            if hedge_res is not None and (now_t - hedge_done_at) >= hedge_grace:
                _abort_b()
                return hedge_res, "HEDGE-RESCUE"
            if (not hedge_launched) and (now_t >= hedge_at or not pending_b) and _usable(ps_hedge_m):
                hedge_launched = True
                pending_b[_submit_ps(ps_hedge_m, ps_hedge_prof, True, h_prog, h_cancel)] = "hedge"
            if hedge_launched and (not emerg_launched) and hedge_res is None and now_t >= emerg_at and _usable(emerg_m) and emerg_m != ps_hedge_m:
                if p_prog.snapshot()["bytes_received"] == 0 and h_prog.snapshot()["bytes_received"] == 0:
                    emerg_launched = True
                    pending_b[_submit_ps(emerg_m, e_prof, True, e_prog, e_cancel)] = "emergency"
            wait_s = max(0.01, min(0.03, hard_deadline - now_t))
            done, _ = wait(list(pending_b), timeout=wait_s, return_when=FIRST_COMPLETED)
            for f_d in done:
                role = pending_b.pop(f_d)
                ps_mid = primary_m if role == "primary" else (ps_hedge_m if role == "hedge" else emerg_m)
                ps_prog = p_prog if role == "primary" else (h_prog if role == "hedge" else e_prog)
                try:
                    r_d = f_d.result()
                    self._record_model_success(ps_mid, max(1, ps_prog.snapshot()["bytes_received"]))
                except Exception:
                    if not entry.cancel_event.is_set():
                        self._record_model_stall(ps_mid, ps_prog.snapshot()["bytes_received"])
                    continue
                if role == "primary":
                    _abort_b()
                    return r_d, "HEDGE" if hedge_launched else "ECO-SOLO"
                if role == "hedge":
                    hedge_res = r_d
                    hedge_done_at = time.time()
                else:
                    _abort_b()
                    return r_d, "EMERGENCY-RESCUE"
        _abort_b()
        if hedge_res is not None:
            return hedge_res, "HEDGE-RESCUE"
        return None, "PRIMARY"

    def _presolve_tri_ensemble(
        self,
        *,
        question_text: str,
        prof: dict[str, Any],
        s_mode: str,
        t_start: float,
        hard_deadline: float,
        risk_reason: str,
        presearch_evidence: str | None,
        presearch_meta: dict[str, Any] | None,
        entry: _PreSolveCacheEntry,
    ) -> tuple[dict[str, Any] | None, str]:
        """Run Pay-to-Win Question-Only Tri-Ensemble (Core Duo G3.5+Luna + Smart Arbiter Qwen4-Max)."""
        r_kind = _riddle_kind(risk_reason)
        risk_lower = str(risk_reason or "").strip().lower()
        arbiter_prefixes = tuple(
            str(p).strip().lower()
            for p in (prof.get("arbiter_immediate_risk_prefixes") or ("lyric_pop:", "cipher_decode:", "riddle_pun:", "riddle_state:"))
        )
        is_high_complex = bool(r_kind) or risk_lower.startswith(arbiter_prefixes)
        provider_priority = list(prof.get("ensemble_provider_priority") or ["alibaba", "google", "openai"])
        ps_standalone_joke = r_kind == "joke"
        ps_lyric_blank = is_lyric_fill_in_blank(question_text)
        ensemble_cutoff = min(
            t_start + (2.7 if ps_standalone_joke else 2.6),
            t_start + float(prof.get("ensemble_cutoff_sec", ENSEMBLE_CUTOFF_SEC)),
            hard_deadline - 0.15,
        )
        raw_members = list(prof.get("ensemble_models") or [])
        slots: list[dict[str, Any]] = []
        if ps_standalone_joke:
            for idx_j, mid_j in enumerate(("gemini/gemini-3.8-flash", "gemini/gemini-3.5-flash-lite")):
                if get_model_caps(mid_j).disabled or is_model_in_cooldown(mid_j)[0] or self._is_model_in_cooldown(mid_j):
                    continue
                is_g38 = _is_gemini_pro_flash(mid_j)
                slots.append(
                    {
                        "idx": idx_j,
                        "model_id": mid_j,
                        "code": "G3.8" if is_g38 else "G3.5L",
                        "provider": "google",
                        "provider_rank": idx_j,
                        "priority": idx_j + 1,
                        "effort": "low" if is_g38 else None,
                        "thinking_budget": None if is_g38 else 0,
                        "max_tokens": 360 if is_g38 else 240,
                        "read_timeout_sec": 2.7,
                        "prog": CallProgress(mid_j),
                        "cancel_event": threading.Event(),
                    }
                )
        elif ps_lyric_blank:
            for idx_l, mid_l in enumerate(("gemini/gemini-3.5-flash-lite", "gpt-6-luna")):
                if get_model_caps(mid_l).disabled or is_model_in_cooldown(mid_l)[0] or self._is_model_in_cooldown(mid_l):
                    continue
                is_g35 = "3.5-flash-lite" in mid_l.lower()
                slots.append(
                    {
                        "idx": idx_l,
                        "model_id": mid_l,
                        "code": "G3.5L" if is_g35 else "Luna",
                        "provider": "google" if is_g35 else "openai",
                        "provider_rank": idx_l,
                        "priority": idx_l + 1,
                        "effort": None,
                        "thinking_budget": 0,
                        "max_tokens": 240,
                        "read_timeout_sec": 2.5 if is_g35 else 2.4,
                        "prog": CallProgress(mid_l),
                        "cancel_event": threading.Event(),
                    }
                )
        if not slots:
            for idx, member in enumerate(raw_members):
                mid = str(member.get("model_id") or "")
                # Exclude slow qwen4-max from Phase-1 pre-solve to eliminate post-fallback lag
                if not mid or "qwen4-max" in mid.lower() or get_model_caps(mid).disabled:
                    continue
                in_cd, _ = is_model_in_cooldown(mid)
                if in_cd or self._is_model_in_cooldown(mid):
                    continue
                spec = get_model_spec(mid)
                effort = member.get("reasoning_effort", spec.get("default_reasoning_effort"))
                max_tok = int(member.get("max_tokens", spec.get("default_max_tokens", 768)))
                thinking_budget: int | None = None
                read_to = float(prof.get("read_timeout_sec", 6.5))
                if _is_gemini_pro_flash(mid):
                    thinking_budget = 96
                    effort = None
                    max_tok = 480
                    read_to = 2.6
                elif "luna" in mid.lower():
                    read_to = 2.4
                provider = str(member.get("provider") or spec.get("provider") or "openai").lower()
                if "haiku" in mid.lower():
                    max_tok = max(max_tok, 768 if r_kind in ("joke", "pun", "state") else 640)
                    thinking_budget = 0
                    effort = None
                slots.append(
                    {
                        "idx": idx,
                        "model_id": mid,
                        "code": str(member.get("code") or spec.get("provider_code") or mid[0].upper()),
                        "provider": provider,
                        "provider_rank": provider_priority.index(provider) if provider in provider_priority else 99,
                        "priority": int(member.get("priority", idx + 1)),
                        "effort": effort,
                        "thinking_budget": thinking_budget,
                        "max_tokens": max_tok,
                        "read_timeout_sec": read_to,
                        "prog": CallProgress(mid),
                        "cancel_event": threading.Event(),
                    }
                )
        if not slots:
            return None, "PRIMARY"

        slots_by_idx = {s["idx"]: s for s in slots}
        arbiter_slot = next((s for s in slots if s["priority"] == 1), None) if len(slots) >= 3 else None
        core_slots = [s for s in slots if s is not arbiter_slot]
        pending: dict[Future[dict[str, Any]], int] = {}
        completed: dict[int, dict[str, Any]] = {}
        failed: dict[int, str] = {}
        launched: set[int] = set()
        arbiter_launched = False
        fast_backup_launched = False
        split_detected_at: float | None = None

        def _launch(sl: dict[str, Any]) -> None:
            entry.register_seat(sl["cancel_event"], sl["prog"])
            m_prof = {
                **prof,
                "thinking_enabled": bool(sl.get("thinking_budget")) or (bool(sl["effort"]) and str(sl["effort"]).lower() != "none"),
                "reasoning_effort": sl["effort"],
                "max_tokens": sl["max_tokens"],
                "read_timeout_sec": float(sl.get("read_timeout_sec", prof.get("read_timeout_sec", 6.5))),
                "stream": True,
                "use_json_schema": bool(prof.get("use_json_schema", False)),
            }
            if sl.get("thinking_budget") is not None:
                m_prof["thinking_budget"] = int(sl["thinking_budget"])
                m_prof["bypass_thinking_floor"] = True
            else:
                m_prof.pop("thinking_budget", None)
            fut = self._executor.submit(
                self.client.complete_presolve,
                model_id=sl["model_id"],
                question_text=question_text,
                profile=m_prof,
                search_mode=s_mode,
                hard_deadline=hard_deadline,
                fresh_connection=True,
                progress=sl["prog"],
                presearch_evidence=presearch_evidence,
                presearch_meta=presearch_meta,
                cancel_event=sl["cancel_event"],
                riddle_mode=r_kind,
                archetype_tag=risk_reason,
            )
            pending[fut] = sl["idx"]
            launched.add(sl["idx"])

        if arbiter_slot is not None and not is_high_complex:
            for s in core_slots:
                _launch(s)
        else:
            for s in slots:
                _launch(s)
            arbiter_launched = arbiter_slot is not None

        stall_trig = min(float(prof.get("arbiter_stall_trigger_sec", 2.0)), max(0.05, (ensemble_cutoff - t_start) * 0.45))
        sym_backup_trig = min(1.4, float(prof.get("symmetric_stall_backup_sec", 3.0)))

        def _stop_pending() -> None:
            for f_r, si in list(pending.items()):
                slots_by_idx[si]["cancel_event"].set()
                slots_by_idx[si]["prog"].abort_stream()
                f_r.cancel()
            pending.clear()

        def _find_agreement() -> list[int]:
            if len(completed) < 2:
                return []
            idxs = sorted(
                completed.keys(),
                key=lambda si: (slots_by_idx[si]["priority"], slots_by_idx[si]["provider_rank"], si),
            )
            best_group: list[int] = []
            for base_i in idxs:
                grp = [si for si in idxs if _presolve_answers_equivalent(completed[base_i], completed[si])]
                if len(grp) >= 2 and len(grp) > len(best_group):
                    best_group = grp
            return best_group

        def _finalize(win_idx: int, dec_name: str, consensus_cnt: int = 0) -> tuple[dict[str, Any], str]:
            _stop_pending()
            out = dict(completed[win_idx])
            others = [res for si, res in completed.items() if si != win_idx]
            al, idm = self._merge_presolve_lists(out, others)
            out["aliases"] = al
            out["en_idioms"] = idm
            if dec_name in ("TRI-CONSENSUS", "TRI-MAJORITY") and any(bool(r.get("option_dependent")) for r in completed.values()):
                if sum(1 for r in completed.values() if r.get("option_dependent")) >= 2:
                    out["option_dependent"] = True
            if dec_name == "TRI-CONSENSUS" and len(completed) >= 2:
                t_rk = {"LOW_GUESS": 0, "MODERATE_UNCERTAIN": 1, "HIGH_LOGIC": 2, "VERIFIED_FACT": 3}
                out["confidence_tier"] = min(
                    (str(r.get("confidence_tier") or "HIGH_LOGIC") for r in completed.values()),
                    key=lambda t: t_rk.get(t, 2),
                )
            v_dict: dict[str, str] = {}
            v_parts: list[str] = []
            for sl in slots:
                si = sl["idx"]
                if si in completed:
                    val = "?" if completed[si].get("option_dependent") else str(completed[si].get("canonical_answer") or "-")[:14]
                elif si in failed:
                    val = "X"
                else:
                    val = "-"
                v_dict[sl["code"]] = val
                v_parts.append(f"{sl['code']}:{val}")
            out["votes"] = v_dict
            out["votes_str"] = " ".join(v_parts)
            out["consensus_count"] = consensus_cnt
            return out, dec_name

        while pending and time.time() < ensemble_cutoff:
            if entry.cancel_event.is_set():
                _stop_pending()
                return None, "CANCELLED"
            now_t = time.time()
            elapsed_t = now_t - t_start
            if len(completed) >= 2 and not _find_agreement() and split_detected_at is None:
                split_detected_at = now_t
            if arbiter_slot is not None and not arbiter_launched and now_t < ensemble_cutoff - 0.05:
                has_unc = any(
                    str(r.get("confidence_tier") or "").upper() in ("MODERATE_UNCERTAIN", "LOW_GUESS")
                    for r in completed.values()
                )
                if (split_detected_at is not None) or has_unc or failed or (elapsed_t >= stall_trig and len(completed) < 2):
                    arbiter_launched = True
                    _launch(arbiter_slot)
            if (not fast_backup_launched) and len(completed) == 1 and elapsed_t >= sym_backup_trig and now_t < ensemble_cutoff - 0.15:
                b_mid = str(prof.get("fast_backup_model") or "gemini/gemini-3.5-flash-lite")
                in_cd_b, _ = is_model_in_cooldown(b_mid)
                if not get_model_caps(b_mid).disabled and not in_cd_b and not any(s["model_id"] == b_mid for s in slots):
                    sole_i = next(iter(completed))
                    other_zero = all((si in failed) or (slots_by_idx[si]["prog"].snapshot()["bytes_received"] == 0) for si in launched if si != sole_i)
                    if other_zero:
                        fast_backup_launched = True
                        b_idx = max(slots_by_idx.keys(), default=-1) + 1
                        b_sl = {
                            "idx": b_idx,
                            "model_id": b_mid,
                            "code": str(prof.get("fast_backup_code") or get_model_spec(b_mid).get("provider_code") or "G3.5L"),
                            "provider": "google",
                            "provider_rank": provider_priority.index("google") if "google" in provider_priority else 99,
                            "priority": 4,
                            "effort": prof.get("fast_backup_reasoning_effort", None),
                            "thinking_budget": int(prof.get("fast_backup_thinking_budget", 0)),
                            "max_tokens": int(prof.get("fast_backup_max_tokens", 280)),
                            "prog": CallProgress(b_mid),
                            "cancel_event": threading.Event(),
                        }
                        slots.append(b_sl)
                        slots_by_idx[b_idx] = b_sl
                        _launch(b_sl)
            wait_s = max(0.01, min(0.03, ensemble_cutoff - now_t))
            done, _ = wait(list(pending), timeout=wait_s, return_when=FIRST_COMPLETED)
            for f_d in done:
                si = pending.pop(f_d)
                sl_ps = slots_by_idx[si]
                try:
                    completed[si] = f_d.result()
                    self._record_model_success(sl_ps["model_id"], max(1, sl_ps["prog"].snapshot()["bytes_received"]))
                except Exception as exc:
                    failed[si] = str(exc)[:80]
                    if not entry.cancel_event.is_set():
                        self._record_model_stall(sl_ps["model_id"], sl_ps["prog"].snapshot()["bytes_received"])
            grp = _find_agreement()
            if grp:
                is_cons = len(grp) == len(completed)
                return _finalize(grp[0], "TRI-CONSENSUS" if is_cons else "TRI-MAJORITY", len(grp) if is_cons else 0)

        _stop_pending()
        grp = _find_agreement()
        if grp:
            is_cons = len(grp) == len(completed)
            return _finalize(grp[0], "TRI-CONSENSUS" if is_cons else "TRI-MAJORITY", len(grp) if is_cons else 0)
        if len(completed) >= 2:
            arb_i = arbiter_slot["idx"] if arbiter_slot is not None else -1
            if arb_i in completed:
                win_i = min(completed.keys(), key=lambda si: (slots_by_idx[si]["priority"], slots_by_idx[si]["provider_rank"], si))
            else:
                win_i = min(
                    completed.keys(),
                    key=lambda si: (
                        -_EPISTEMIC_TIER_RANK.get(str(completed[si].get("confidence_tier") or "HIGH_LOGIC"), 3),
                        0 if (r_kind == "state" and "luna" in slots_by_idx[si]["model_id"].lower()) else 1,
                        slots_by_idx[si]["priority"],
                        slots_by_idx[si]["provider_rank"],
                    ),
                )
            return _finalize(win_i, "TRI-WEIGHTED")
        if len(completed) == 1:
            return _finalize(next(iter(completed)), "TRI-SINGLE")
        return None, "PRIMARY"

    def _execute_presolve(
        self,
        *,
        q_key: str,
        clean_q: str,
        prof_key: str,
        s_mode: str,
        presearch_evidence: str | None,
        presearch_meta: dict[str, Any] | None,
        entry: _PreSolveCacheEntry,
    ) -> PreSolveResult:
        """Worker executing profile-aware Question-Only pre-solve and populating PreSolveResult."""
        t0 = time.time()
        prof = self._effective_profile(prof_key, payload_mode="TEXT-ONLY")
        is_risky, risk_reason = classify_card_risk(clean_q)
        routing = str(prof.get("routing") or "eco_smart")
        if is_standalone_presolvable_riddle(clean_q, risk_reason):
            presolve_timeout = min(2.7, float(prof.get("hard_deadline_sec", HARD_DEADLINE_SEC)))
        else:
            presolve_timeout = min(
                2.60,
                float(prof.get("presolve_timeout_sec", 2.60)),
                float(prof.get("hard_deadline_sec", HARD_DEADLINE_SEC)),
            )
        hard_deadline = t0 + presolve_timeout

        if routing == "tri_ensemble":
            raw_res, decision = self._presolve_tri_ensemble(
                question_text=clean_q,
                prof=prof,
                s_mode=s_mode,
                t_start=t0,
                hard_deadline=hard_deadline,
                risk_reason=risk_reason,
                presearch_evidence=presearch_evidence,
                presearch_meta=presearch_meta,
                entry=entry,
            )
        else:
            raw_res, decision = self._presolve_eco_smart(
                question_text=clean_q,
                prof=prof,
                s_mode=s_mode,
                t_start=t0,
                hard_deadline=hard_deadline,
                is_risky=is_risky,
                risk_reason=risk_reason,
                presearch_evidence=presearch_evidence,
                presearch_meta=presearch_meta,
                entry=entry,
            )

        if entry.cancel_event.is_set() or decision == "CANCELLED":
            ps_cancel = PreSolveResult(
                question_key=q_key,
                question_text=clean_q,
                profile_key=prof_key,
                status="CANCELLED",
                risk_reason=risk_reason,
                is_risky=is_risky,
                llm_ms=int((time.time() - t0) * 1000),
            )
            entry.result = ps_cancel
            return ps_cancel

        if raw_res is None:
            ps_fail = PreSolveResult(
                question_key=q_key,
                question_text=clean_q,
                profile_key=prof_key,
                status="FAILED",
                confidence_tier="LOW_GUESS",
                option_dependent=True,
                reasoning="Pre-solve did not finish before options appeared.",
                risk_reason=risk_reason,
                is_risky=is_risky,
                decision="FAILED",
                confidence_pct=35,
                needs_check=True,
                llm_ms=int((time.time() - t0) * 1000),
            )
            entry.result = ps_fail
            return ps_fail

        primary_m = prof["primary_model"]
        winning_m = str(raw_res.get("model") or primary_m)
        flagship = set(prof.get("flagship_models") or (primary_m,))
        is_primary_auth = (winning_m == primary_m) or (routing == "tri_ensemble" and winning_m in flagship)
        tier_name = str(raw_res.get("confidence_tier") or "HIGH_LOGIC").strip().upper()
        qtype = str(raw_res.get("question_type") or "FACTUAL").strip().upper()
        conf_pct, conf_detail, needs_check, _ = calibrate_confidence(
            tier_name=tier_name,
            decision=decision,
            question_type=qtype,
            risk_reason=risk_reason,
            is_risky=is_risky,
            search_used=bool(raw_res.get("search_used")),
            json_fallback=bool(raw_res.get("json_fallback")),
            truncated_recovery=bool(raw_res.get("truncated_recovery")),
            rescue_model_short=get_model_spec(winning_m).get("short", ""),
            profile_routing=routing,
            consensus_count=int(raw_res.get("consensus_count", 0)),
            reasoning=str(raw_res.get("reasoning") or ""),
            is_primary_authority=is_primary_auth,
            winning_model=winning_m,
            tier_override=bool(raw_res.get("tier_override", False)),
        )
        # Word-math guard: never accept a solo unverified Haiku presolve at high confidence.
        if "haiku" in winning_m.lower() and conf_pct >= 85 and re.search(r"\b(?:rata-rata|selisih|kali|bagi|diskon|gratis|turun|naik)\b", clean_q, re.I):
            try:
                _det_hit = solve_math_word_deterministically(clean_q, None) is not None
            except Exception:
                _det_hit = False
            if not _det_hit:
                tier_name = "MODERATE_UNCERTAIN"
                conf_pct = min(conf_pct, 72)
                needs_check = True
                print(f"[PRESOLVE-MATH-GUARD] solo unverified word-math presolve downgraded (conf<={conf_pct})", flush=True)
        # Deterministic word-math lock: a verified computed value overrides the model's canonical answer.
        try:
            _det_lock = solve_math_word_deterministically(clean_q, None)
        except Exception:
            _det_lock = None
        if _det_lock is not None:
            _det_val_s = str(int(round(_det_lock.value))) if abs(_det_lock.value - round(_det_lock.value)) < 1e-9 else ("%g" % _det_lock.value)
            _old_canon = str(raw_res.get("canonical_answer") or "").strip()
            _canon_num_m = re.search(r"-?\d{1,3}(?:\.\d{3})+(?:,\d+)?|-?\d+(?:[.,]\d+)?", _old_canon)
            _canon_val = _norm_math_number_token(_canon_num_m.group(0)) if _canon_num_m else None
            if _canon_val is None or abs(_canon_val - _det_lock.value) > 1e-9:
                _old_aliases = list(raw_res.get("aliases") or [])
                raw_res = {
                    **raw_res,
                    "canonical_answer": _det_val_s,
                    "aliases": ([_old_canon] + _old_aliases)[:5] if _old_canon else _old_aliases,
                }
                print(f"[MATH-LOCK] presolve canonical '{_old_canon}' -> deterministic '{_det_val_s}' ({_det_lock.formula})", flush=True)
            tier_name = "VERIFIED_FACT"
            conf_pct = max(conf_pct, 90)
            needs_check = False
        ps_ok = PreSolveResult(
            question_key=q_key,
            question_text=clean_q,
            profile_key=prof_key,
            status="PREDICTED",
            canonical_answer=str(raw_res.get("canonical_answer") or "").strip(),
            aliases=list(raw_res.get("aliases") or []),
            reasoning=_clamp_presolve_reason(str(raw_res.get("reasoning") or "")),
            confidence_tier=tier_name,
            question_type=qtype,
            option_dependent=bool(raw_res.get("option_dependent", False)),
            en_idioms=list(raw_res.get("en_idioms") or []),
            risk_reason=risk_reason,
            is_risky=is_risky,
            model=winning_m,
            decision=decision,
            confidence_pct=conf_pct,
            confidence_detail=conf_detail,
            needs_check=needs_check,
            votes=dict(raw_res.get("votes") or {}),
            votes_str=str(raw_res.get("votes_str") or ""),
            consensus_count=int(raw_res.get("consensus_count", 0)),
            thoughts=int(raw_res.get("thoughts", 0)),
            llm_ms=int((time.time() - t0) * 1000),
            search_used=bool(raw_res.get("search_used")),
            json_fallback=bool(raw_res.get("json_fallback")),
        )
        if entry.cancel_event.is_set():
            return PreSolveResult(
                question_key=q_key,
                question_text=clean_q,
                profile_key=prof_key,
                status="CANCELLED",
                risk_reason=risk_reason,
                is_risky=is_risky,
                llm_ms=int((time.time() - t0) * 1000),
            )
        entry.result = ps_ok
        print(
            f"[PRESOLVE | {prof_key} | {decision} | Conf {conf_pct}%] {winning_m} ({ps_ok.llm_ms}ms) "
            f"-> '{ps_ok.canonical_answer}' aliases={ps_ok.aliases}",
            flush=True,
        )
        return ps_ok

    def _execute_vision_presolve(
        self,
        *,
        q_key: str,
        clean_q: str,
        prof_key: str,
        risk_reason: str,
        entry: _PreSolveCacheEntry,
        img_bytes: bytes | None,
        raw_card_img: Any,
        vision_kind: str = "emoji",
    ) -> PreSolveResult:
        """Phase-1 fast vision pre-solve on the cropped QUESTION BLOCK (single lite seat, 3.1s)."""
        t0 = time.time()
        timeout_sec = 3.1
        hard_deadline = t0 + timeout_sec

        def _failed(reasoning_text: str) -> PreSolveResult:
            res = PreSolveResult(
                question_key=q_key,
                question_text=clean_q,
                profile_key=prof_key,
                status="FAILED",
                confidence_tier="LOW_GUESS",
                question_type="PUN_JOKE_AMBIGUOUS",
                option_dependent=True,
                is_risky=True,
                risk_reason=risk_reason,
                reasoning=reasoning_text,
                confidence_pct=0,
                needs_check=True,
                decision="VISION-PRESOLVE-FAILED",
                llm_ms=int((time.time() - t0) * 1000),
            )
            entry.result = res
            return res

        crop_bytes: bytes | None = None
        try:
            src_img = raw_card_img if raw_card_img is not None else img_bytes
            if src_img is not None:
                crop_bytes = encode_vision_question_crop(src_img)
        except Exception:
            crop_bytes = None
        if not crop_bytes:
            return _failed("Vision pre-solve unavailable: no usable question-block image.")

        def _usable_v(mid: str) -> bool:
            in_cd, _ = is_model_in_cooldown(mid)
            return bool(mid) and get_model_caps(mid).vision and not get_model_caps(mid).disabled and not in_cd and not self._is_model_in_cooldown(mid)

        model = "gemini/gemini-3.5-flash-lite"
        if not _usable_v(model):
            for cand in ("gemini/gemini-3.8-flash", "qwen4-max", "claude-haiku-5-5"):
                if _usable_v(cand):
                    model = cand
                    break
        prog = CallProgress(model_id=model)
        c_ev = threading.Event()
        entry.register_seat(c_ev, prog)
        vis_prof: dict[str, Any] = {
            "thinking_enabled": False,
            "thinking_budget": 0,
            "reasoning_effort": None,
            "max_tokens": 240,
            "read_timeout_sec": timeout_sec,
            "stream": True,
            "use_json_schema": False,
            "image_detail": "high",
        }
        try:
            parsed = self.client.complete_vision_presolve(
                model_id=model,
                question_text=clean_q,
                img_bytes=crop_bytes,
                profile=vis_prof,
                hard_deadline=hard_deadline,
                progress=prog,
                cancel_event=c_ev,
                prompt_kind=vision_kind,
            )
        except Exception as exc:
            if entry.cancel_event.is_set():
                res_cancel = PreSolveResult(
                    question_key=q_key,
                    question_text=clean_q,
                    profile_key=prof_key,
                    status="CANCELLED",
                    risk_reason=risk_reason,
                    is_risky=True,
                    option_dependent=True,
                    decision="CANCELLED",
                    llm_ms=int((time.time() - t0) * 1000),
                )
                entry.result = res_cancel
                return res_cancel
            print(f"[VISION-PRESOLVE-SKIP] {model} {type(exc).__name__}: {str(exc)[:80]}", flush=True)
            return _failed("Vision pre-solve failed; Phase 2 will run full vision consensus.")

        canonical = str((parsed or {}).get("canonical_answer") or "").strip()
        visual_cue = " ".join(str((parsed or {}).get("visual_cue") or "").split()[:14])
        if entry.cancel_event.is_set():
            res_cancel = PreSolveResult(
                question_key=q_key,
                question_text=clean_q,
                profile_key=prof_key,
                status="CANCELLED",
                risk_reason=risk_reason,
                is_risky=True,
                option_dependent=True,
                decision="CANCELLED",
                llm_ms=int((time.time() - t0) * 1000),
            )
            entry.result = res_cancel
            return res_cancel
        if not canonical and not visual_cue:
            return _failed("Vision pre-solve returned no usable prediction.")
        tier = str((parsed or {}).get("confidence_tier") or "HIGH_LOGIC").strip().upper()
        if tier not in ("VERIFIED_FACT", "HIGH_LOGIC", "MODERATE_UNCERTAIN", "LOW_GUESS"):
            tier = "HIGH_LOGIC"
        res_ok = PreSolveResult(
            question_key=q_key,
            question_text=clean_q,
            profile_key=prof_key,
            status="PREDICTED" if canonical else "FAILED",
            canonical_answer=canonical,
            aliases=list((parsed or {}).get("aliases") or []),
            reasoning=_clamp_presolve_reason(str((parsed or {}).get("reasoning") or "")),
            confidence_tier=tier,
            question_type=str((parsed or {}).get("question_type") or ("MATH_LOGIC" if vision_kind == "math" else "PUN_JOKE_AMBIGUOUS")),
            option_dependent=bool((parsed or {}).get("option_dependent", False)),
            en_idioms=list((parsed or {}).get("en_idioms") or []),
            risk_reason=risk_reason,
            is_risky=True,
            model=model,
            decision="VISION-PRESOLVE",
            confidence_pct=int(TIER_SCORE_MAP.get(tier, 85)),
            needs_check=tier in ("MODERATE_UNCERTAIN", "LOW_GUESS"),
            llm_ms=int((time.time() - t0) * 1000),
            visual_cue=visual_cue,
        )
        entry.result = res_ok
        print(
            f"[VISION-PRESOLVE | {prof_key}] {model} ({res_ok.llm_ms}ms) cue='{visual_cue[:60]}' -> '{canonical}'",
            flush=True,
        )
        return res_ok

    def _execute_wordplay_seeds(
        self,
        *,
        q_key: str,
        clean_q: str,
        prof_key: str,
        risk_reason: str,
        entry: _PreSolveCacheEntry,
    ) -> PreSolveResult:
        """Phase-1 ultra-fast non-thinking linguistic cue extraction (never guesses an answer)."""
        t0 = time.time()
        prof = self._effective_profile(prof_key, payload_mode="TEXT-ONLY")
        model = str(prof.get("wordplay_seeds_model") or "gemini/gemini-3.5-flash-lite")
        if self._is_model_in_cooldown(model) or is_model_in_cooldown(model)[0] or get_model_caps(model).disabled:
            for fb_seed_m in ("gemini/gemini-3.5-flash-lite", "claude-haiku-5-5"):
                if fb_seed_m != model and not get_model_caps(fb_seed_m).disabled and not is_model_in_cooldown(fb_seed_m)[0] and not self._is_model_in_cooldown(fb_seed_m):
                    model = fb_seed_m
                    break
        seeds_spec = get_model_spec(model)
        timeout = 2.7  # Phase-1 window (3.5-4.0s) lets Indonesian seeds finish before options appear.
        seeds: dict[str, list[str]] = {}
        in_cd, _ = is_model_in_cooldown(model)
        if not entry.cancel_event.is_set() and not get_model_caps(model).disabled and not in_cd and not self._is_model_in_cooldown(model):
            prog = CallProgress(model_id=model)
            c_ev = threading.Event()
            entry.register_seat(c_ev, prog)
            seeds_prof = {
                **prof,
                "thinking_enabled": False,
                "thinking_budget": 0,
                "reasoning_effort": seeds_spec.get("default_reasoning_effort"),
                "max_tokens": min(200, int(prof.get("wordplay_seeds_max_tokens", 200))),
                "read_timeout_sec": timeout,
                "stream": True,
                "use_json_schema": False,
            }
            try:
                res = self.client.complete_wordplay_seeds(
                    model_id=model,
                    question_text=clean_q,
                    profile=seeds_prof,
                    hard_deadline=t0 + timeout,
                    fresh_connection=True,
                    progress=prog,
                    cancel_event=c_ev,
                    riddle_mode=_riddle_kind(risk_reason),
                )
                _rel_words = [str(x) for x in (res.get("related_words") or []) if str(x or "").strip()]
                _poly_words = [str(x) for x in (res.get("polysemy") or []) if str(x or "").strip()]
                seeds = {
                    "related_words": _rel_words,
                    "polysemy": _poly_words,
                    "trait_id_synonyms": [
                        str(x)
                        for x in (res.get("trait_id_synonyms") or [])
                        if str(x or "").strip()
                    ],
                    "slang_roots": [
                        str(x)
                        for x in (res.get("slang_roots") or res.get("slang_synonyms") or [])
                        if str(x or "").strip()
                    ],
                    "syllable_puns": [
                        str(x)
                        for x in (res.get("syllable_puns") or res.get("syllable_splits") or [])
                        if str(x or "").strip()
                    ],
                    "literal_traits": [
                        str(x)
                        for x in (res.get("literal_traits") or [])
                        if str(x or "").strip()
                    ],
                    "en_idioms": [str(x) for x in (res.get("en_idioms") or []) if str(x or "").strip()],
                }
            except Exception as exc:
                print(
                    f"[WORDPLAY-SEEDS-SKIP] {type(exc).__name__}: {str(exc)[:80]} (proceed without seeds)",
                    flush=True,
                )
        if entry.cancel_event.is_set():
            cancel_ms = int((time.time() - t0) * 1000)
            print(f"[WORDPLAY-SEEDS-CANCEL | {prof_key}] {model} ({cancel_ms}ms)", flush=True)
            ps_cancel = PreSolveResult(
                question_key=q_key,
                question_text=clean_q,
                profile_key=prof_key,
                status="CANCELLED",
                risk_reason=risk_reason,
                is_risky=True,
                option_dependent=True,
                decision="CANCELLED",
                llm_ms=cancel_ms,
            )
            entry.result = ps_cancel
            return ps_cancel
        has_seeds = any(seeds.values())
        ready = PreSolveResult(
            question_key=q_key,
            question_text=clean_q,
            profile_key=prof_key,
            status="SEEDS_READY",
            canonical_answer="",
            confidence_tier="LOW_GUESS",
            question_type="PUN_JOKE_AMBIGUOUS",
            option_dependent=True,
            en_idioms=list(seeds.get("en_idioms") or []),
            risk_reason=risk_reason,
            is_risky=True,
            model=model,
            decision="SEEDS-PREWARM",
            confidence_pct=0,
            needs_check=True,
            reasoning=(
                "Wordplay cues ready; waiting for options A-D."
                if has_seeds
                else "Riddle/pun: waiting for options A-D."
            ),
            llm_ms=int((time.time() - t0) * 1000),
            wordplay_seeds=seeds if has_seeds else {},
        )
        entry.wordplay_seeds = dict(seeds) if has_seeds else {}
        entry.result = ready
        print(
            f"[WORDPLAY-SEEDS | {prof_key}] {model} ({ready.llm_ms}ms) syn={len(seeds.get('slang_roots', []))} "
            f"split={len(seeds.get('syllable_puns', []))} en={len(seeds.get('en_idioms', []))}"
            + ("" if has_seeds else " (empty)"),
            flush=True,
        )
        return ready

    def pre_solve_question(
        self,
        question_text: str,
        *,
        profile_key: str | None = None,
        search_mode: str = DEFAULT_SEARCH_MODE,
        wait_for_result: bool = True,
        wait_timeout_sec: float = PRESOLVE_WAIT_TIMEOUT_SEC,
        presearch_evidence: str | None = None,
        presearch_meta: dict[str, Any] | None = None,
        is_spectator: bool = False,
        allow_solved_dedup: bool = True,
        img_bytes: bytes | None = None,
        raw_card_img: Any = None,
        has_embedded_graphic: bool = False,
        ambiguous_math_symbol: bool = False,
        needs_math_vision: bool = False,
    ) -> PreSolveResult:
        """Speculatively pre-solve Block-1 Question with solved-dedup, riddle deferral, and fuzzy atomic dedup."""
        prof_key = resolve_profile_key(profile_key)
        s_mode = normalize_search_mode(search_mode)
        clean_q = strip_card_boilerplate(strip_spectator_banner_text(strip_ready_phase_lines(question_text or "")))
        norm_q = normalize_question_for_match(clean_q)
        q_key = normalize_question_key(clean_q) or hashlib.sha256((clean_q or "").encode("utf-8")).hexdigest()[:16]
        cache_id = f"{prof_key}:{q_key}"

        if allow_solved_dedup and clean_q:
            solved_hit, solved_sim = self._find_solved_dedup(prof_key, clean_q)
            if solved_hit is not None:
                print(
                    f"[PRESOLVE-SOLVED-DEDUP] {prof_key} key={q_key} ({solved_sim:.2f}) -> 0 quota",
                    flush=True,
                )
                return PreSolveResult(
                    question_key=q_key,
                    question_text=clean_q,
                    profile_key=prof_key,
                    status="ALREADY_SOLVED",
                    canonical_answer=str(solved_hit.get("text") or solved_hit.get("answer") or ""),
                    confidence_tier="LOW_GUESS",
                    reasoning="This question was already answered earlier.",
                    confidence_pct=0,
                    needs_check=False,
                    decision="SOLVED-DEDUP",
                )

        if not is_clean_phase1_question_text(clean_q) and not _is_math_expr_question_text(clean_q):
            print(f"[PRESOLVE-NOISE-SKIP] {prof_key} key={q_key} (0 quota)", flush=True)
            return PreSolveResult(
                question_key=q_key,
                question_text=clean_q,
                profile_key=prof_key,
                status="SKIPPED_NOISE",
                confidence_tier="LOW_GUESS",
                reasoning="OCR text fragment too short for pre-solve.",
                confidence_pct=0,
                needs_check=True,
                decision="SKIPPED_NOISE",
            )

        q_risk_reason = ""
        with self._presolve_lock:
            self._prune_presolve_cache_locked()

            # Atomic exact OR fuzzy (>= 0.80) in-flight / completed lookup BEFORE checking deferral/launch
            existing: _PreSolveCacheEntry | None = self._presolve_cache.get(cache_id)
            if existing is not None and (
                existing.cancel_event.is_set()
                or (existing.result is not None and existing.result.status in ("CANCELLED", "FAILED"))
            ):
                existing = None
            if existing is None:
                best_sim = 0.0
                for cand in self._presolve_cache.values():
                    if cand.profile_key != prof_key or cand.cancel_event.is_set():
                        continue
                    if cand.result is not None and cand.result.status in ("CANCELLED", "FAILED"):
                        continue
                    sim = question_similarity(norm_q, cand.normalized_question)
                    if sim >= PRESOLVE_FUZZY_THRESHOLD and sim > best_sim:
                        best_sim = sim
                        existing = cand

            if (
                existing is not None
                and ambiguous_math_symbol
                and (img_bytes is not None or raw_card_img is not None)
                and not getattr(existing, "is_vision_job", False)
            ):
                existing = None  # stale text-only presolve must not shadow the vision re-read
            if existing is not None and not existing.cancel_event.is_set():
                if is_spectator:
                    existing.is_spectator = True
                if existing.result is not None and existing.result.status in (
                    "PREDICTED",
                    "DEFERRED_OPTION_DEPENDENT",
                    "DEFERRED_RIDDLE",
                    "SEEDS_READY",
                ):
                    return existing.result
                entry = existing
                fut = existing.future
                print(f"[PRESOLVE-DEDUP] {prof_key} key={entry.question_key} attached to in-flight Future", flush=True)
            else:
                _, q_risk_reason = classify_card_risk(clean_q)
                _is_emoji_q = (
                    str(q_risk_reason or "").lower().startswith("emoji_visual_puzzle:")
                    or bool(has_embedded_graphic)
                    or bool(ambiguous_math_symbol)
                    or bool(needs_math_vision)
                )
                vision_launched = False
                if _is_emoji_q and (img_bytes is not None or raw_card_img is not None):
                    entry = _PreSolveCacheEntry(
                        question_key=q_key,
                        profile_key=prof_key,
                        created_at=time.time(),
                        normalized_question=norm_q,
                        is_spectator=bool(is_spectator),
                        is_vision_job=True,
                    )
                    self._presolve_cache[cache_id] = entry
                    fut = self._executor.submit(
                        self._execute_vision_presolve,
                        q_key=q_key,
                        clean_q=clean_q,
                        prof_key=prof_key,
                        risk_reason=q_risk_reason,
                        entry=entry,
                        img_bytes=img_bytes,
                        raw_card_img=raw_card_img,
                        vision_kind="math" if ((ambiguous_math_symbol or needs_math_vision) and not str(q_risk_reason or "").lower().startswith("emoji_visual_puzzle:")) else "emoji",
                    )
                    entry.future = fut
                    vision_launched = True
                    print(f"[PRESOLVE-VISION] {prof_key} key={q_key} ambiguous_math_symbol={bool(ambiguous_math_symbol)} -> fast vision pre-solve (3.1s)", flush=True)
                elif _is_emoji_q:
                    deferred_emoji = PreSolveResult(
                        question_key=q_key,
                        question_text=clean_q,
                        profile_key=prof_key,
                        status="DEFERRED_EMOJI",
                        confidence_tier="LOW_GUESS",
                        question_type="PUN_JOKE_AMBIGUOUS",
                        option_dependent=True,
                        is_risky=True,
                        risk_reason=q_risk_reason,
                        reasoning="Emoji riddle needs the image directly in Phase 2.",
                        confidence_pct=0,
                        needs_check=True,
                        decision="SKIPPED_EMOJI",
                    )
                    entry = _PreSolveCacheEntry(
                        question_key=q_key,
                        profile_key=prof_key,
                        created_at=time.time(),
                        normalized_question=norm_q,
                        is_spectator=bool(is_spectator),
                        result=deferred_emoji,
                    )
                    self._presolve_cache[cache_id] = entry
                    print(
                        f"[PRESOLVE-DEFER] {prof_key} key={q_key} emoji={q_risk_reason} (0 quota)",
                        flush=True,
                    )
                    return deferred_emoji
                if (not vision_launched) and str(q_risk_reason or "").lower().startswith("exclusion_odd_one_out:"):
                    deferred_excl = PreSolveResult(
                        question_key=q_key,
                        question_text=clean_q,
                        profile_key=prof_key,
                        status="DEFERRED_OPTION_DEPENDENT",
                        confidence_tier="LOW_GUESS",
                        option_dependent=True,
                        is_risky=True,
                        risk_reason=q_risk_reason,
                        reasoning="Exclusion/odd-one-out questions are verified option-by-option in Phase 2.",
                        confidence_pct=0,
                        needs_check=True,
                        decision="SKIPPED_EXCLUSION",
                    )
                    entry = _PreSolveCacheEntry(
                        question_key=q_key,
                        profile_key=prof_key,
                        created_at=time.time(),
                        normalized_question=norm_q,
                        is_spectator=bool(is_spectator),
                        result=deferred_excl,
                    )
                    self._presolve_cache[cache_id] = entry
                    print(f"[PRESOLVE-DEFER] {prof_key} key={q_key} exclusion={q_risk_reason} (0 quota)", flush=True)
                    return deferred_excl
                lyric_fill_p1 = is_lyric_fill_in_blank(clean_q)
                if (not vision_launched) and (not lyric_fill_p1) and is_option_dependent_question(clean_q):
                    deferred = PreSolveResult(
                        question_key=q_key,
                        question_text=clean_q,
                        profile_key=prof_key,
                        status="DEFERRED_OPTION_DEPENDENT",
                        confidence_tier="LOW_GUESS",
                        option_dependent=True,
                        reasoning="The question requires reading options A-D first.",
                        confidence_pct=0,
                        needs_check=True,
                        decision="SKIPPED_OPTION_DEPENDENT",
                    )
                    entry = _PreSolveCacheEntry(
                        question_key=q_key,
                        profile_key=prof_key,
                        created_at=time.time(),
                        normalized_question=norm_q,
                        is_spectator=bool(is_spectator),
                        result=deferred,
                    )
                    self._presolve_cache[cache_id] = entry
                    print(f"[PRESOLVE-DEFER] {prof_key} key={q_key} option_dependent=True (0 quota)", flush=True)
                    return deferred
                r_kind_p1 = _riddle_kind(q_risk_reason)
                standalone_riddle_p1 = is_standalone_presolvable_riddle(clean_q, q_risk_reason)
                if (not vision_launched) and r_kind_p1 == "state":
                    deferred_riddle = PreSolveResult(
                        question_key=q_key,
                        question_text=clean_q,
                        profile_key=prof_key,
                        status="DEFERRED_RIDDLE",
                        confidence_tier="LOW_GUESS",
                        question_type="PUN_JOKE_AMBIGUOUS",
                        option_dependent=True,
                        is_risky=True,
                        risk_reason=q_risk_reason,
                        reasoning="The riddle/pun requires reading options A-D first.",
                        confidence_pct=0,
                        needs_check=True,
                        decision="SKIPPED_RIDDLE",
                    )
                    entry = _PreSolveCacheEntry(
                        question_key=q_key,
                        profile_key=prof_key,
                        created_at=time.time(),
                        normalized_question=norm_q,
                        is_spectator=bool(is_spectator),
                        result=deferred_riddle,
                    )
                    self._presolve_cache[cache_id] = entry
                    print(
                        f"[PRESOLVE-DEFER] {prof_key} key={q_key} riddle={q_risk_reason} (0 quota)",
                        flush=True,
                    )
                    return deferred_riddle
                elif (not vision_launched) and r_kind_p1 in ("joke", "pun") and not standalone_riddle_p1:
                    # Register (entry, Future, cancel_event) BEFORE releasing the lock -> 0 duplicate seed calls
                    entry = _PreSolveCacheEntry(
                        question_key=q_key,
                        profile_key=prof_key,
                        created_at=time.time(),
                        normalized_question=norm_q,
                        is_spectator=bool(is_spectator),
                        is_seed_job=True,
                    )
                    self._presolve_cache[cache_id] = entry
                    fut = self._executor.submit(
                        self._execute_wordplay_seeds,
                        q_key=q_key,
                        clean_q=clean_q,
                        prof_key=prof_key,
                        risk_reason=q_risk_reason,
                        entry=entry,
                    )
                    entry.future = fut
                    print(
                        f"[PRESOLVE-DEFER] {prof_key} key={q_key} riddle={q_risk_reason} -> wordplay seed pre-warm",
                        flush=True,
                    )
                elif vision_launched:
                    pass  # vision pre-solve already submitted above; shared wait handling below consumes it
                else:
                    eff_ps_ev = presearch_evidence
                    if str(q_risk_reason or "").lower().startswith("cipher_decode:"):
                        cipher_p1 = solve_cipher_deterministically(clean_q, None)
                        if cipher_p1 and cipher_p1.summary:
                            eff_ps_ev = (
                                f"[CIPHER-DETERMINISTIC]\n{cipher_p1.summary}\n\n{eff_ps_ev}"
                                if eff_ps_ev
                                else f"[CIPHER-DETERMINISTIC]\n{cipher_p1.summary}"
                            )
                    entry = _PreSolveCacheEntry(
                        question_key=q_key,
                        profile_key=prof_key,
                        created_at=time.time(),
                        normalized_question=norm_q,
                        is_spectator=bool(is_spectator),
                    )
                    # Insert atomically BEFORE submitting to executor so concurrent requests attach cleanly
                    self._presolve_cache[cache_id] = entry
                    fut = self._executor.submit(
                        self._execute_presolve,
                        q_key=q_key,
                        clean_q=clean_q,
                        prof_key=prof_key,
                        s_mode=s_mode,
                        presearch_evidence=eff_ps_ev,
                        presearch_meta=presearch_meta,
                        entry=entry,
                    )
                    entry.future = fut

        if getattr(entry, "is_seed_job", False):
            if wait_for_result and fut is not None:
                try:
                    fut.result(
                        timeout=max(
                            0.05,
                            min(
                                float(wait_timeout_sec),
                                max(2.7, float(get_profile(prof_key).get("wordplay_seeds_timeout_sec", 2.7))) + 0.25,
                            ),
                        )
                    )
                except Exception:
                    pass
            return (
                entry.result
                if entry.result is not None
                else PreSolveResult(
                    question_key=q_key,
                    question_text=clean_q,
                    profile_key=prof_key,
                    status="SEEDS_READY",
                    canonical_answer="",
                    confidence_tier="LOW_GUESS",
                    question_type="PUN_JOKE_AMBIGUOUS",
                    option_dependent=True,
                    is_risky=True,
                    risk_reason=q_risk_reason,
                    reasoning="Riddle/pun: waiting for options A-D.",
                    confidence_pct=0,
                    needs_check=True,
                    decision="SEEDS-PREWARM",
                )
            )
        if wait_for_result and fut is not None:
            try:
                res_out = fut.result(timeout=max(0.05, float(wait_timeout_sec)))
                return res_out
            except FuturesTimeoutError:
                return PreSolveResult(
                    question_key=q_key,
                    question_text=clean_q,
                    profile_key=prof_key,
                    status="IN_FLIGHT",
                    confidence_tier="MODERATE_UNCERTAIN",
                    reasoning="Prediction is being processed in the background...",
                    confidence_pct=0,
                    needs_check=True,
                    decision="IN_FLIGHT",
                )
        if entry.result is not None:
            return entry.result
        return PreSolveResult(
            question_key=q_key,
            question_text=clean_q,
            profile_key=prof_key,
            status="IN_FLIGHT",
            confidence_tier="MODERATE_UNCERTAIN",
            reasoning="Prediction is being processed in the background...",
            confidence_pct=0,
            needs_check=True,
            decision="IN_FLIGHT",
        )

    def solve_card_image(
        self,
        img_bytes: bytes,
        source: str = "manual",
        profile_key: str | None = None,
        search_mode: str = DEFAULT_SEARCH_MODE,
        stop_on_spectator: bool | None = None,
        bypass_cache: bool = False,
        mime_type: str = "image/jpeg",
        raw_card_img: Image.Image | None = None,
        force_vision: bool = False,
        card_box_hint: dict[str, Any] | None = None,
        lock_opt_ms: int | None = None,
    ) -> tuple[dict[str, Any], int]:
        """Solve a Shopee 12.12 quiz screenshot with proactive pre-search, 2-phase cache, and Zero-ERR fallback."""
        prof_key = resolve_profile_key(profile_key)
        prof = self._effective_profile(prof_key)
        s_mode = normalize_search_mode(search_mode)
        effective_stop_on_spectator = (
            self.is_spectator_stopped() if stop_on_spectator is None else bool(stop_on_spectator)
        )

        primary_m = prof["primary_model"]
        backup_m = prof.get("backup_model") or BACKUP_MODEL

        t_start = time.time()
        raw_rgb_for_graphic: Image.Image | None = raw_card_img
        struct_q_box: tuple[int, int, int, int] | None = None
        has_graphic = False
        is_practice = bool(isinstance(card_box_hint, dict) and card_box_hint.get("is_practice"))
        ocr_meta: Any = None
        phase_img: Any = raw_card_img if raw_card_img is not None else img_bytes

        if source == "auto" and phase_img is not None and is_answer_reveal_visual(phase_img):
            reveal_ms = int((time.time() - t_start) * 1000)
            print(f"[SKIP-0QUOTA] Answer-reveal screen detected (ANSWER_REVEAL | Pre-OCR {reveal_ms}ms)", flush=True)
            return {
                "phase": "ANSWER_REVEAL",
                "skip": True,
                "ignored": True,
                "speak_tts": False,
                "spectator": False,
                "next_state": "WAITING_NEXT_QUESTION",
                "reason": "Answer key shown. Waiting for the next question...",
                "ocr_ms": reveal_ms,
                "llm_ms": 0,
                "stats": self.get_stats_snapshot(prof_key),
            }, 200

        if run_local_ocr_guard is _DEFAULT_RUN_LOCAL_OCR_GUARD:
            ocr_src = raw_card_img
            if ocr_src is None and img_bytes:
                try:
                    with Image.open(io.BytesIO(img_bytes)) as _im:
                        ocr_src = _im.convert("RGB")
                except Exception:
                    ocr_src = None
            if ocr_src is not None:
                struct = (
                    extract_structured_card_ocr(ocr_src, card_box_hint=card_box_hint)
                    if card_box_hint is not None
                    else extract_structured_card_ocr(ocr_src)
                )
                ocr_meta = struct
                phase_img = ocr_src
                ocr_text = struct.clean_text
                is_spectator = struct.is_spectator
                is_practice = bool(getattr(struct, "is_practice", False) or is_practice)
                if is_practice:
                    is_spectator = False
                is_non_quiz = struct.is_non_quiz
                ocr_ms = struct.ocr_ms
                guard_len = len(re.sub(r"\s+", " ", ocr_text).strip())
                is_risky, risk_reason = classify_card_risk(ocr_text, structured=struct)
                ocr_question = struct.question or ""
                ocr_options = dict(struct.options or {})
                struct_q_box = struct.question_box
                if ocr_src.size[0] <= 560 or ocr_src.size[1] <= int(ocr_src.size[0] * 1.45):
                    raw_rgb_for_graphic = (
                        ocr_src.crop(struct.card_bbox)
                        if (struct.card_bbox is not None and ocr_src.size[1] > int(ocr_src.size[0] * 1.45))
                        else ocr_src
                    )
                    has_graphic = bool(struct.embedded_graphic) or question_has_embedded_graphic(
                        raw_rgb_for_graphic,
                        struct_q_box,
                        ocr_question,
                    )
                else:
                    raw_rgb_for_graphic = ocr_src
                    has_graphic = bool(struct.embedded_graphic)
            else:
                guard_len, is_spectator, is_non_quiz, ocr_ms, ocr_text = 0, False, False, 0, ""
                is_risky, risk_reason = False, "standard"
                ocr_question, ocr_options = "", {}
        else:
            ocr_input_bytes = img_bytes
            if raw_card_img is not None:
                raw_buf = io.BytesIO()
                (raw_card_img if raw_card_img.mode == "RGB" else raw_card_img.convert("RGB")).save(
                    raw_buf, format="PNG", compress_level=0
                )
                ocr_input_bytes = raw_buf.getvalue()
            guard_len, is_spectator, is_non_quiz, ocr_ms, ocr_text = run_local_ocr_guard(ocr_input_bytes)
            is_risky, risk_reason = classify_card_risk(ocr_text)
            ocr_question, ocr_options = extract_ocr_question_and_options(ocr_text)
            ocr_meta = {
                "raw_text": ocr_text,
                "clean_text": ocr_text,
                "question": ocr_question,
                "options": ocr_options,
                "is_non_quiz": is_non_quiz,
            }

        raw_text_for_reveal = str(ocr_text or "")
        if ocr_meta is not None and not isinstance(ocr_meta, dict) and getattr(ocr_meta, "raw_text", ""):
            raw_text_for_reveal = str(ocr_meta.raw_text)
        question_no = extract_question_number(f"{raw_text_for_reveal}\n{ocr_question or ''}")
        if str(risk_reason or "").lower().startswith("emoji_visual_puzzle:") or has_graphic:
            force_vision = True
        session_phase = classify_non_quiz_screen(raw_text_for_reveal) or (
            str(getattr(ocr_meta, "session_phase", "") or "")
            if (ocr_meta is not None and not isinstance(ocr_meta, dict))
            else ""
        )
        if not session_phase and phase_img is not None and isinstance(phase_img, Image.Image):
            if detect_post_quiz_summary_visual(phase_img):
                session_phase = "POST_QUIZ_ENDED"
        if source == "auto" and session_phase in ("PRE_QUIZ_LOBBY", "POST_QUIZ_ENDED"):
            reason_msg = (
                "Lobby screen, quiz not started."
                if session_phase == "PRE_QUIZ_LOBBY"
                else "Quiz session finished."
            )
            print(f"[SKIP-0QUOTA] {session_phase} detected (Guard {ocr_ms}ms)", flush=True)
            out_sess = {
                "phase": session_phase,
                "skip": True,
                "ignored": True,
                "speak_tts": False,
                "spectator": False,
                "question_no": question_no,
                "night_turbo": self.is_night_turbo(),
                "reason": reason_msg,
                "ocr_ms": ocr_ms,
                "llm_ms": 0,
                "stats": self.get_stats_snapshot(prof_key),
            }
            self._emit_event("state", {"phase": session_phase, "spectator": False, "question_no": question_no, "night_turbo": self.is_night_turbo()})
            return out_sess, 200
        if source == "auto" and (
            is_answer_reveal_card(None, raw_text_for_reveal)
            or (phase_img is not None and run_local_ocr_guard is _DEFAULT_RUN_LOCAL_OCR_GUARD and is_answer_reveal_visual(phase_img))
        ):
            print(f"[SKIP-0QUOTA] Answer-reveal screen detected (ANSWER_REVEAL | Guard {ocr_ms}ms)", flush=True)
            out_rev = {
                "phase": "ANSWER_REVEAL",
                "skip": True,
                "ignored": True,
                "speak_tts": False,
                "spectator": is_spectator,
                "question_no": question_no,
                "night_turbo": self.is_night_turbo(),
                "next_state": "WAITING_NEXT_QUESTION",
                "reason": "Answer key shown. Waiting for the next question...",
                "ocr_ms": ocr_ms,
                "llm_ms": 0,
                "stats": self.get_stats_snapshot(prof_key),
            }
            self._emit_event("state", {"phase": "ANSWER_REVEAL", "spectator": is_spectator, "question_no": question_no, "night_turbo": self.is_night_turbo()})
            return out_rev, 200

        card_phase = detect_card_phase(ocr_meta, phase_img)

        if source == "auto" and is_spectator and effective_stop_on_spectator:
            print(f"[SKIP-0QUOTA] Spectator Mode stopped (Guard {ocr_ms}ms)", flush=True)
            self._emit_event("state", {"phase": "SPECTATOR_PAUSED", "spectator": True, "question_no": question_no, "night_turbo": self.is_night_turbo()})
            return {
                "phase": "NOT_QUIZ",
                "skip": True,
                "speak_tts": False,
                "ignored": True,
                "spectator": True,
                "is_spectator": True,
                "spectator_paused": True,
                "spectator_stopped": True,
                "question_no": question_no,
                "night_turbo": self.is_night_turbo(),
                "reason": "Spectator Mode stopped manually",
                "stats": self.get_stats_snapshot(prof_key),
            }, 200

        if card_phase == "READY_NO_QUESTION" and source == "auto":
            print(f"[SKIP-0QUOTA] Getting-ready card without question text (READY_NO_QUESTION | Guard {ocr_ms}ms)", flush=True)
            self._emit_event("state", {"phase": "READY_NO_QUESTION", "spectator": is_spectator, "question_no": question_no, "night_turbo": self.is_night_turbo()})
            return {
                "phase": "READY_NO_QUESTION",
                "skip": True,
                "ignored": True,
                "speak_tts": False,
                "spectator": is_spectator,
                "question_no": question_no,
                "night_turbo": self.is_night_turbo(),
                "reason": "Card getting ready, waiting for question text...",
                "ocr_ms": ocr_ms,
                "llm_ms": 0,
                "stats": self.get_stats_snapshot(prof_key),
            }, 200

        if (
            source == "auto"
            and (not bypass_cache)
            and card_phase != "NOT_QUIZ"
            and (ocr_question or "").strip()
        ):
            dedup_payload, dedup_sim = self._find_solved_dedup(prof_key, ocr_question)
            if dedup_payload is not None:
                total_dt = time.time() - t_start
                print(
                    f"[SOLVED-DEDUP] Skip re-solve ({dedup_sim:.2f} | Guard {ocr_ms}ms) -> {dedup_payload.get('answer', '')}",
                    flush=True,
                )
                return {
                    **dedup_payload,
                    "phase": "FULL_CARD",
                    "speak_tts": False,
                    "already_solved": True,
                    "next_state": "WAITING_NEXT_QUESTION",
                    "question_key": dedup_payload.get("question_key") or normalize_question_key(ocr_question),
                    "decision": "SOLVED-DEDUP",
                    "spectator": is_spectator,
                    "ocr_ms": ocr_ms,
                    "llm_ms": 0,
                    "total_sec": round(total_dt, 2),
                    "stats": self.get_stats_snapshot(prof_key),
                }, 200

        if card_phase == "QUESTION_ONLY":
            clean_q = strip_spectator_banner_text(strip_ready_phase_lines(ocr_question or extract_ocr_question_and_options(ocr_text)[0]))
            if has_graphic or str(risk_reason or "").lower().startswith("emoji_visual_puzzle:"):
                # Fast Phase-1 vision pre-solve on the question block (falls through to pre_solve_question with image).
                print(
                    f"[PRESOLVE-VISION] {prof_key} key={normalize_question_key(clean_q)} embedded_graphic -> fast vision pre-solve",
                    flush=True,
                )
            lyric_fill_q1 = is_lyric_fill_in_blank(clean_q)
            if (
                s_mode in ("auto", "always")
                and (is_option_dependent_question(clean_q) or lyric_fill_q1)
                and (lyric_fill_q1 or str(risk_reason or "").lower().startswith(("current_promo_trivia:", "niche_local_trivia:", "exclusion_odd_one_out:")))
            ):
                self._launch_bg_presearch(clean_q, ocr_text)
            ps_presearch_ev: str | None = None
            ps_presearch_meta: dict[str, Any] | None = None
            if (
                s_mode != "off"
                and (not _riddle_kind(risk_reason))
                and (lyric_fill_q1 or not is_option_dependent_question(clean_q))
                and is_clean_phase1_question_text(clean_q)
                and (should_presearch(clean_q) or lyric_fill_q1)
            ):
                gen_q, lrc_q = extract_presearch_queries(clean_q)
                if gen_q or lrc_q:
                    s_budget = max(0.35, min(min(float(WEB_SEARCH_TIMEOUT_SEC), 1.5), float(prof["hard_deadline_sec"]) - 2.2))
                    s_res = run_web_search(
                        query=gen_q,
                        max_results=3,
                        timeout=s_budget,
                        max_chars=750,
                        lrclib_query=lrc_q or None,
                        exact_phrase=lrc_q or None,
                    )
                    if s_res.get("ok") and s_res.get("summary"):
                        ps_presearch_ev = str(s_res["summary"])
                        ps_presearch_meta = {
                            "query": lrc_q or gen_q,
                            "elapsed_ms": int(s_res.get("elapsed_ms", 0)),
                            "provider": str(s_res.get("provider", "") or ""),
                            "diag": format_source_diag(s_res.get("source_diag") or {}),
                            "results": s_res.get("results") or [],
                        }
            pre_res = self.pre_solve_question(
                clean_q,
                profile_key=prof_key,
                search_mode=s_mode,
                wait_for_result=True,
                wait_timeout_sec=min(PRESOLVE_WAIT_TIMEOUT_SEC, max(0.2, float(prof.get("hard_deadline_sec", HARD_DEADLINE_SEC)) - 0.2)),
                presearch_evidence=ps_presearch_ev,
                presearch_meta=ps_presearch_meta,
                is_spectator=is_spectator,
                allow_solved_dedup=(source == "auto" and not bypass_cache),
                img_bytes=img_bytes,
                raw_card_img=raw_card_img,
                has_embedded_graphic=bool(has_graphic),
                ambiguous_math_symbol=bool(getattr(locals().get("struct"), "ambiguous_math_symbol", False)),
                needs_math_vision=bool(getattr(locals().get("struct"), "needs_math_vision", False)),
            )
            if pre_res.status == "ALREADY_SOLVED":
                hydrated, _ = self._find_solved_dedup(prof_key, clean_q)
                base_hyd = dict(hydrated or {})
                return {
                    **base_hyd,
                    "phase": "FULL_CARD",
                    "speak_tts": False,
                    "already_solved": True,
                    "ignored": False,
                    "next_state": "WAITING_NEXT_QUESTION",
                    "question_key": base_hyd.get("question_key") or pre_res.question_key,
                    "spectator": is_spectator,
                    "decision": "SOLVED-DEDUP",
                    "question": base_hyd.get("question") or pre_res.question_text or clean_q,
                    "answer": base_hyd.get("answer") or pre_res.canonical_answer,
                    "ocr_ms": ocr_ms,
                    "llm_ms": 0,
                    "total_sec": round(time.time() - t_start, 2),
                    "stats": self.get_stats_snapshot(prof_key),
                }, 200
            if pre_res.status == "SKIPPED_NOISE":
                return {
                    "phase": "NOT_QUIZ",
                    "ignored": True,
                    "spectator": False,
                    "speak_tts": False,
                    "reason": "OCR text fragment too short",
                    "stats": self.get_stats_snapshot(prof_key),
                }, 200
            if pre_res.status == "CANCELLED":
                return {
                    "phase": "NOT_QUIZ",
                    "ignored": True,
                    "cancelled": True,
                    "spectator": is_spectator,
                    "spectator_paused": bool(is_spectator and self.is_spectator_stopped()),
                    "speak_tts": False,
                    "reason": "Pre-solve cancelled",
                    "stats": self.get_stats_snapshot(prof_key),
                }, 200
            q1_payload = {
                "phase": "QUESTION_ONLY",
                "ignored": False,
                "spectator": is_spectator,
                "question_no": question_no,
                "night_turbo": self.is_night_turbo(),
                "question_key": pre_res.question_key,
                "question": pre_res.question_text or clean_q,
                "presolve_status": pre_res.status,
                "predicted_answer": pre_res.canonical_answer,
                "aliases": list(pre_res.aliases),
                "confidence": pre_res.confidence_tier,
                "confidence_tier": pre_res.confidence_tier,
                "confidence_pct": pre_res.confidence_pct,
                "confidence_detail": pre_res.confidence_detail,
                "reasoning": pre_res.reasoning,
                "question_type": pre_res.question_type,
                "option_dependent": pre_res.option_dependent,
                "en_idioms": list(pre_res.en_idioms),
                "wordplay_seeds": dict(pre_res.wordplay_seeds),
                "visual_cue": pre_res.visual_cue,
                "model": pre_res.model or primary_m,
                "decision": pre_res.decision,
                "votes": dict(pre_res.votes),
                "votes_str": pre_res.votes_str,
                "needs_check": pre_res.needs_check,
                "is_risky": pre_res.is_risky,
                "risk_reason": pre_res.risk_reason,
                "speak_tts": False,
                "ocr_ms": ocr_ms,
                "llm_ms": pre_res.llm_ms,
                "total_sec": round(time.time() - t_start, 2),
                "stats": self.get_stats_snapshot(prof_key),
                "balance": self.client.get_cached_balance(),
            }
            self._emit_event("state", {"phase": "QUESTION_ONLY", "spectator": is_spectator, "question_no": question_no, "question": q1_payload["question"], "night_turbo": self.is_night_turbo(), "decision": pre_res.decision, "predicted_answer": pre_res.canonical_answer})
            return q1_payload, 200

        if source == "auto":
            if card_phase == "NOT_QUIZ" or is_non_quiz or (has_tesseract() and guard_len < 12 and card_phase != "FULL_CARD"):
                print(f"[SKIP-0QUOTA] Lobby/non-question screen (Guard {ocr_ms}ms)", flush=True)
                return {
                    "phase": "NOT_QUIZ",
                    "speak_tts": False,
                    "ignored": True,
                    "spectator": False,
                    "reason": "Lobby/Countdown/Transition screen",
                    "stats": self.get_stats_snapshot(prof_key),
                }, 200

        cache_key = f"{prof_key}:{s_mode}:{compute_visual_cache_key(img_bytes)}"
        if source == "auto" and not bypass_cache:
            with self._cache_lock:
                cached = self._cache.get(cache_key)
                if cached and (time.time() - cached["ts"]) < CACHE_TTL_SEC:
                    total_dt = time.time() - t_start
                    print(
                        f"[CACHE {cached['lang'].upper()}] {cached['model']} (total {total_dt:.2f}s | Guard {ocr_ms}ms) "
                        f"-> {cached['answer']}",
                        flush=True,
                    )
                    return {
                        "phase": "FULL_CARD",
                        "speak_tts": True,
                        **cached["payload"],
                        "decision": "CACHE",
                        "spectator": is_spectator,
                        "ocr_ms": ocr_ms,
                        "llm_ms": 0,
                        "total_sec": round(total_dt, 2),
                        "stats": self.get_stats_snapshot(prof_key),
                    }, 200

        p2_slot_key: str | None = None
        p2_result_payload: dict[str, Any] | None = None
        p2_result_status: int = 200
        if (
            source == "auto"
            and (not bypass_cache)
            and card_phase == "FULL_CARD"
            and (ocr_question or "").strip()
        ):
            p2_mode, p2_entry, p2_cand_key = self._acquire_or_wait_phase2_inflight(prof_key, ocr_question)
            if p2_mode == "WAIT":
                wait_cap = max(0.2, min(8.0, float(prof["hard_deadline_sec"])))
                p2_entry["event"].wait(timeout=wait_cap)
                if p2_entry.get("result") is not None:
                    print(f"[PHASE2-DEDUP] Coalesced concurrent Phase-2 request ($0 LLM) -> {p2_entry['result'].get('letter', '-')}", flush=True)
                    return {
                        **dict(p2_entry["result"]),
                        "already_solved": True,
                        "duplicate_coalesced": True,
                        "speak_tts": False,
                        "llm_ms": 0,
                        "stats": self.get_stats_snapshot(prof_key),
                    }, int(p2_entry.get("status", 200))
                dedup_after, _ = self._find_solved_dedup(prof_key, ocr_question)
                if dedup_after is not None:
                    return {
                        **dedup_after,
                        "already_solved": True,
                        "duplicate_coalesced": True,
                        "speak_tts": False,
                        "llm_ms": 0,
                        "stats": self.get_stats_snapshot(prof_key),
                    }, 200
            elif p2_mode == "OWNER":
                p2_slot_key = p2_cand_key

        try:
            return self._run_phase2_solve(
                p2_slot_key=p2_slot_key,
                prof_key=prof_key,
                prof=prof,
                s_mode=s_mode,
                source=source,
                img_bytes=img_bytes,
                mime_type=mime_type,
                raw_card_img=raw_card_img,
                raw_rgb_for_graphic=raw_rgb_for_graphic,
                force_vision=force_vision,
                has_graphic=has_graphic,
                ocr_text=ocr_text,
                ocr_question=ocr_question,
                ocr_options=ocr_options,
                ocr_ms=ocr_ms,
                is_spectator=is_spectator,
                stop_on_spectator=stop_on_spectator,
                is_risky=is_risky,
                risk_reason=risk_reason,
                primary_m=primary_m,
                backup_m=backup_m,
                cache_key=cache_key,
                t_start=t_start,
                lock_opt_ms=lock_opt_ms,
                question_no=question_no,
                is_practice=is_practice,
                ambiguous_math_symbol=bool(getattr(locals().get("struct"), "ambiguous_math_symbol", False)),
                needs_math_vision=bool(getattr(locals().get("struct"), "needs_math_vision", False)),
            )
        finally:
            self._release_phase2_inflight(p2_slot_key)

    def _run_pun_tiebreaker(
        self,
        *,
        question: str,
        options: dict[str, str],
        literal_letter: str,
        pun_letter: str,
        pun_hit: dict[str, Any],
        timeout_sec: float = 1.5,
    ) -> tuple[bool, dict[str, Any] | None]:
        """Run fast non-thinking claude-haiku-5-5 verification tie-breaker for phonetic pun rescue."""
        if timeout_sec < 0.65 or get_model_caps("claude-haiku-5-5").disabled:
            return False, None
        tie_prompt = (
            f"Question: {question}\n"
            f"Options: {format_options_line(options)}\n"
            f"Literal candidate: {literal_letter}. {options.get(literal_letter, '')}\n"
            f"Phonetic-pun candidate: {pun_letter}. {options.get(pun_letter, '')} "
            f"(sound match '{pun_hit.get('token')}' ~ '{pun_hit.get('option_part')}' from '{pun_hit.get('idiom')}').\n"
            'Is the phonetic-pun candidate a genuinely valid Indonesian/bilingual pun? Reply with JSON only: '
            '{"prefer_pun": true|false, "letter": "A|B|C|D", "reason": "<1 English sentence>", '
            '"backup_letter": "A|B|C|D", "backup_reason": "<1 English sentence>"}'
        )
        try:
            tie_res = self.client.complete_quiz(
                model_id="claude-haiku-5-5",
                img_bytes=None,
                profile={
                    "thinking_enabled": False,
                    "thinking_budget": 0,
                    "reasoning_effort": None,
                    "max_tokens": 640,
                    "bypass_thinking_floor": True,
                    "temperature": 0.0,
                },
                search_mode="off",
                hard_deadline=time.time() + min(1.4, float(timeout_sec)),
                fresh_socket=True,
                text_prompt=tie_prompt,
            )
            promoted = (
                str(tie_res.get("letter") or "").strip().upper()[:1] == pun_letter
                or "true" in str(tie_res.get("reasoning") or "").lower()
            )
            return promoted, tie_res
        except Exception as exc_tie:
            print(f"[PUN-RESCUE-TIEBREAKER] skipped: {type(exc_tie).__name__}: {exc_tie}", flush=True)
            return False, None

    def _run_phase2_solve(
        self,
        *,
        p2_slot_key: str | None,
        prof_key: str,
        prof: dict[str, Any],
        s_mode: str,
        source: str,
        img_bytes: bytes,
        mime_type: str,
        raw_card_img: Image.Image | None,
        raw_rgb_for_graphic: Image.Image | None,
        force_vision: bool,
        has_graphic: bool,
        ocr_text: str,
        ocr_question: str,
        ocr_options: dict[str, str],
        ocr_ms: int,
        is_spectator: bool,
        stop_on_spectator: bool | None,
        is_risky: bool,
        risk_reason: str,
        primary_m: str,
        backup_m: str,
        cache_key: str,
        t_start: float,
        lock_opt_ms: int | None = None,
        question_no: int | None = None,
        is_practice: bool = False,
        ambiguous_math_symbol: bool = False,
        needs_math_vision: bool = False,
    ) -> tuple[dict[str, Any], int]:
        complete_ocr = bool((ocr_question or "").strip()) and has_valid_four_options(ocr_options)
        self._turn_dropped_models = set()
        arithmetic_vision_needed = bool(ambiguous_math_symbol or needs_math_vision)
        presolve_en_idioms: list[str] | None = None
        visual_cue_hint = ""
        wordplay_seeds: dict[str, Any] | None = None
        if (ocr_question or "").strip():
            ps_entry, ps_q_sim = self._find_presolve_entry(prof_key, ocr_question)
            if ps_entry is None:
                self._cancel_other_active_presolves(prof_key)
                if is_option_dependent_question(ocr_question):
                    print("[PHASE2-FALLBACK] reason=option_dependent", flush=True)
                elif _riddle_kind(risk_reason):
                    print("[PHASE2-FALLBACK] reason=riddle_guard", flush=True)
                else:
                    print(f"[PHASE2-FALLBACK] reason=cache_miss (best_sim={ps_q_sim:.2f})", flush=True)
            else:
                if getattr(ps_entry, "is_seed_job", False):
                    seed_fut = ps_entry.future
                    if seed_fut is not None and not seed_fut.done():
                        try:
                            seed_fut.result(timeout=0.25)
                        except Exception as seed_exc:
                            print(
                                f"[WORDPLAY-SEEDS-TIMEOUT] {type(seed_exc).__name__} after 0.25s grace (proceed without pending seeds)",
                                flush=True,
                            )
                    if ps_entry.wordplay_seeds:
                        wordplay_seeds = dict(ps_entry.wordplay_seeds)
                        print("[WORDPLAY-SEEDS] injecting cached cues into Phase-2 joke prompt", flush=True)
                ps_res: PreSolveResult | None = ps_entry.result
                if ps_res is None and ps_entry.future is not None:
                    ps_entry.phase2_arrived.set()
                    rem_budget = max(
                        0.0,
                        float(prof.get("hard_deadline_sec", HARD_DEADLINE_SEC)) - (time.time() - t_start),
                    )
                    effective_grace = (
                        PRESOLVE_INFLIGHT_GRACE_SEC
                        if rem_budget >= 5.0
                        else min(PRESOLVE_INFLIGHT_GRACE_SEC, max(0.2, min(0.9, rem_budget - 4.0)))
                    )
                    try:
                        ps_res = ps_entry.future.result(timeout=effective_grace)
                    except Exception:
                        ps_entry.cancel_all()
                        self._cancel_other_active_presolves(prof_key)
                        ps_res = None
                        print("[PHASE2-FALLBACK] reason=presolve_timeout", flush=True)
                if ps_entry.cancel_event.is_set() and source == "auto" and is_spectator and self.is_spectator_stopped():
                    return {
                        "phase": "NOT_QUIZ",
                        "speak_tts": False,
                        "ignored": True,
                        "cancelled": True,
                        "spectator": True,
                        "spectator_paused": True,
                        "reason": "Spectator Mode stopped manually",
                        "stats": self.get_stats_snapshot(prof_key),
                    }, 200
                if ps_res is not None:
                    if ps_res.en_idioms:
                        presolve_en_idioms = list(ps_res.en_idioms)
                    if getattr(ps_res, "visual_cue", ""):
                        visual_cue_hint = str(ps_res.visual_cue)
                    if complete_ocr and ((not has_graphic and not force_vision) or bool(getattr(ps_res, "visual_cue", ""))):
                        ps_match = match_presolve_to_options(ps_res, ocr_options)
                        if ps_match.matched:
                            lang = detect_lang_profile(f"{ocr_question} {format_options_line(ocr_options)}")
                            tts_lang = detect_tts_lang(ps_match.option_text, lang)
                            total_dt = time.time() - t_start
                            full_ans = f"{ps_match.letter}. {ps_match.option_text}"
                            conf_detail_out = (
                                f"{ps_res.confidence_detail} | Presolve-Match"
                                if ps_res.confidence_detail
                                else "Presolve-Match"
                            )
                            ps_alt_ltr, ps_alt_ans, ps_alt_src = _resolve_backup_fields(
                                ps_match.letter,
                                ocr_options,
                                ps_res.needs_check,
                                votes=ps_res.votes,
                            )
                            ps_alt_reason = _resolve_backup_reason(
                                ps_res.needs_check,
                                alt_letter=ps_alt_ltr,
                            )
                            payload_match = {
                                "phase": "FULL_CARD",
                                "speak_tts": True,
                                "answer": full_ans,
                                "letter": ps_match.letter,
                                "text": ps_match.option_text,
                                "question_no": question_no,
                                "night_turbo": self.is_night_turbo(),
                                "question_key": normalize_question_key(ocr_question),
                                "question": ocr_question,
                                "options": dict(ocr_options),
                                "domain": "-",
                                "question_type": ps_res.question_type,
                                "has_alt_interpretation": bool(ps_alt_ltr),
                                "alt_letter": ps_alt_ltr,
                                "alt_answer": ps_alt_ans,
                                "alt_source": ps_alt_src,
                                "alt_reason": ps_alt_reason,
                                "backup_reason": ps_alt_reason,
                                "backup_letter": ps_alt_ltr,
                                "reasoning": ps_res.reasoning,
                                "confidence_tier": ps_res.confidence_tier,
                                "confidence_pct": ps_res.confidence_pct,
                                "confidence_detail": conf_detail_out,
                                "needs_check": ps_res.needs_check,
                                "is_risky": ps_res.is_risky,
                                "risk_reason": ps_res.risk_reason,
                                "lang": lang,
                                "tts_lang": tts_lang,
                                "model": ps_res.model or primary_m,
                                "decision": "PRESOLVE-MATCH",
                                "votes": dict(ps_res.votes),
                                "votes_str": ps_res.votes_str,
                                "thoughts": ps_res.thoughts,
                                "search_used": ps_res.search_used,
                                "ocr_fallback": False,
                                "truncated_recovery": False,
                                "failover_used": False,
                                "hedge_launched": False,
                                "search_query": "",
                                "search_provider": "",
                                "spectator": is_spectator,
                                "payload_mode": "TEXT-ONLY",
                                "ocr_ms": ocr_ms,
                                "llm_ms": 0,
                                "total_sec": round(total_dt, 2),
                                "presolve_matched": True,
                                "matched_via": ps_match.matched_via,
                                "match_score": round(ps_match.top_score, 3),
                                "question_similarity": round(ps_q_sim, 3),
                            }
                            self._record_solved_dedup(prof_key, ocr_question, payload_match)
                            if ps_res.decision not in ("STREAM-PARTIAL", "LOW-CONF-FALLBACK"):
                                with self._cache_lock:
                                    self._cache[cache_key] = {
                                        "answer": full_ans,
                                        "lang": lang,
                                        "model": payload_match["model"],
                                        "payload": payload_match,
                                        "ts": time.time(),
                                    }
                            print(
                                f"[PRESOLVE-MATCH | TEXT-ONLY | Conf {ps_res.confidence_pct}% ({conf_detail_out}) | "
                                f"{lang.upper()}->TTS:{tts_lang.upper()}] {payload_match['model']} "
                                f"(total {total_dt:.2f}s | Guard {ocr_ms}ms + LLM 0ms | via={ps_match.matched_via} {ps_match.top_score:.2f} q={ps_q_sim:.2f})\n"
                                f"  Q: {ocr_question}\n"
                                f"  Options: {format_options_line(ocr_options)}\n"
                                f"  -> ANSWER: {full_ans}",
                                flush=True,
                            )
                            self._release_phase2_inflight(p2_slot_key, payload_match, 200)
                            self._emit_event("state", {k: payload_match.get(k) for k in ("phase", "answer", "letter", "text", "question", "question_no", "confidence_pct", "confidence_tier", "needs_check", "alt_letter", "alt_answer", "alt_source", "alt_reason", "decision", "model", "spectator", "night_turbo", "payload_mode")})
                            return {
                                **payload_match,
                                "stats": self.get_stats_snapshot(prof_key),
                                "balance": self.client.get_cached_balance(),
                            }, 200
                        ps_entry.cancel_all()
                        self._cancel_other_active_presolves(prof_key)
                        raw_reason = str(ps_match.reason or "")
                        # Phase-1 actually ran and failed/timed out: never log the misleading
                        # option_dependent reason; surface presolve_miss / presolve_timeout.
                        _ps_ran_failed = ps_res.status in ("FAILED", "CANCELLED") or (
                            ps_res.status != "PREDICTED"
                            and ps_res.status not in ("DEFERRED_OPTION_DEPENDENT", "DEFERRED_RIDDLE", "SEEDS_READY", "DEFERRED_EMOJI")
                            and bool(ps_res.model or ps_res.canonical_answer or ps_res.decision)
                            and ps_res.option_dependent
                        )
                        if ps_res.status == "CANCELLED" or raw_reason.startswith("status:cancelled"):
                            canon_reason = "presolve_timeout"
                        elif _ps_ran_failed:
                            canon_reason = "presolve_miss"
                        elif (
                            raw_reason in ("option_dependent", "status:deferred_option_dependent")
                            or (ps_res.option_dependent and ps_res.status not in ("DEFERRED_RIDDLE", "SEEDS_READY"))
                        ):
                            canon_reason = "option_dependent"
                        elif raw_reason.startswith("low_tier:"):
                            canon_reason = "low_tier"
                        elif raw_reason in ("riddle_or_ambiguous", "riddle_guard", "status:deferred_riddle", "status:seeds_ready") or ps_res.status in ("DEFERRED_RIDDLE", "SEEDS_READY"):
                            canon_reason = "riddle_guard"
                            is_risky = True
                            if not _riddle_kind(risk_reason):
                                risk_reason = str(ps_res.risk_reason or "riddle_joke:presolve_guard")
                        elif raw_reason in ("tie_exact", "low_score", "narrow_margin", "empty_canonical_answer"):
                            canon_reason = "ambiguous_match"
                        elif raw_reason.startswith("status:cancelled"):
                            canon_reason = "presolve_timeout"
                        elif raw_reason.startswith("status:"):
                            canon_reason = "cache_miss"
                        else:
                            canon_reason = raw_reason or "cache_miss"
                        # Arithmetic-mismatch (a): implausible Phase-1 value matching no option.
                        _amb_reason = "ambiguous_match" if canon_reason == "ambiguous_match" else raw_reason
                        if arithmetic_mismatch_needs_vision(
                            question_type=str(ps_res.question_type or ""),
                            risk_reason=str(risk_reason or ps_res.risk_reason or ""),
                            question=ocr_question,
                            options=ocr_options,
                            presolve_reason=_amb_reason,
                        ):
                            arithmetic_vision_needed = True
                            print("[ARITHMETIC-VISION] Phase-1 PRESOLVE implausible (ambiguous_match) -> QUESTION BLOCK Vision escalation", flush=True)
                        if canon_reason == "cache_miss":
                            print(f"[PHASE2-FALLBACK] reason=cache_miss (best_sim={ps_q_sim:.2f})", flush=True)
                        else:
                            print(f"[PHASE2-FALLBACK] reason={canon_reason}", flush=True)
                    else:
                        ps_entry.cancel_all()
                        self._cancel_other_active_presolves(prof_key)
                        fb_why = "embedded_graphic" if has_graphic else ("force_vision" if force_vision else "incomplete_ocr")
                        print(f"[PHASE2-FALLBACK] reason={fb_why}", flush=True)

        # Pure-Python deterministic cipher pre-solve (<5ms) + optional OCR-triggered pre-search
        presearch_evidence: str | None = None
        presearch_meta: dict[str, Any] | None = None
        presearch_elapsed_sec = 0.0
        cipher_res = solve_cipher_deterministically(ocr_question, ocr_options)
        if cipher_res and cipher_res.summary:
            presearch_evidence = f"[CIPHER-DETERMINISTIC]\n{cipher_res.summary}"
            print(
                f"[CIPHER-SOLVER] {cipher_res.method} -> "
                f"{cipher_res.verified_letter or '-'}:{cipher_res.verified_answer or cipher_res.summary[:60]}",
                flush=True,
            )
        math_res = None
        _math_gate_prev = str(risk_reason or "").lower().startswith("math_word:") or re.search(
            r"\b(?:setiap|tiap|jarak|sepanjang|diskon|potongan|total|sebanyak|persegi|keliling|luas)\b",
            ocr_question or ocr_text or "",
            re.I,
        )
        _det_math = solve_math_word_deterministically(ocr_question or ocr_text, ocr_options)
        if _det_math is not None and (_math_gate_prev or _det_math.matched_letter):
            math_res = _det_math
            if math_res.summary:
                presearch_evidence = f"{presearch_evidence}\n{math_res.summary}" if presearch_evidence else math_res.summary
                print(f"[MATH-SOLVER] {math_res.summary}", flush=True)
        has_det_verified = bool(
            (cipher_res is not None and cipher_res.verified_letter)
            or (math_res is not None and math_res.matched_letter)
        )
        bg_ps_ev, bg_ps_meta = self._pop_bg_presearch(ocr_question or ocr_text)
        if bg_ps_ev and s_mode != "off":
            presearch_evidence = f"{presearch_evidence}\n\n[WEB_CONTEXT]\n{bg_ps_ev}" if presearch_evidence else f"[WEB_CONTEXT]\n{bg_ps_ev}"
            presearch_meta = bg_ps_meta
            print(
                f"[PRE-SEARCH-HIT] q='{str((bg_ps_meta or {}).get('query') or '')[:60]}' (0ms Phase-2 wait)",
                flush=True,
            )
        elif (
            s_mode != "off"
            and not has_det_verified
            and math_res is None
            and not str(risk_reason or "").lower().startswith("math_word:")
            and not _detect_math_word_risk(ocr_question or ocr_text or "")
            and (should_presearch(ocr_text) or str(risk_reason or "").lower().startswith(("current_promo_trivia:", "niche_local_trivia:", "exclusion_odd_one_out:")))
        ):
            gen_q, lrc_q = extract_presearch_queries(ocr_text)
            cand_opts = extract_ocr_options(ocr_text)
            if str(risk_reason or "").lower().startswith("exclusion_odd_one_out:") and cand_opts:
                excl_q = build_exclusion_search_query(ocr_question, cand_opts)
                if excl_q:
                    gen_q = excl_q
                    print(f"[PRE-SEARCH-EXCLUSION] option-targeted query q='{gen_q[:60]}'", flush=True)
            if gen_q or lrc_q:
                presearch_cap_sec = min(float(WEB_SEARCH_TIMEOUT_SEC), 0.85)
                search_budget = max(0.35, min(presearch_cap_sec, float(prof["hard_deadline_sec"]) - 2.2))
                t_ps0 = time.time()
                s_res = run_web_search(
                    query=gen_q,
                    max_results=3,
                    timeout=search_budget,
                    max_chars=750,
                    lrclib_query=lrc_q or None,
                    candidate_options=cand_opts or None,
                    exact_phrase=lrc_q or None,
                )
                presearch_elapsed_sec = min(presearch_cap_sec, max(0.0, time.time() - t_ps0))
                if s_res.get("ok") and s_res.get("summary"):
                    web_sum = str(s_res["summary"])
                    presearch_evidence = f"{presearch_evidence}\n\n{web_sum}" if presearch_evidence else web_sum
                    presearch_meta = {
                        "query": lrc_q or gen_q,
                        "elapsed_ms": int(s_res.get("elapsed_ms", 0)),
                        "provider": str(s_res.get("provider", "") or ""),
                        "diag": format_source_diag(s_res.get("source_diag") or {}),
                        "results": s_res.get("results") or [],
                    }
                    print(
                        f"[PRE-SEARCH] q='{presearch_meta['query'][:60]}' win={presearch_meta['provider']} "
                        f"{presearch_meta['elapsed_ms']}ms",
                        flush=True,
                    )

        if wordplay_seeds and _riddle_kind(risk_reason) in ("pun", "joke"):
            try:
                _rel_bank = list((wordplay_seeds or {}).get("related_words") or (wordplay_seeds or {}).get("slang_roots") or [])
                _id_hits = scan_indonesian_pun_candidates(ocr_options, _rel_bank)
                if _id_hits:
                    _id_hint = "; ".join(
                        f"{_ltr}: '{_info['opt_word']}'~'{_info['related_word']}' ({_info['signal']} {_info['score']:.2f})"
                        for _ltr, _info in sorted(_id_hits.items())
                    )
                    presearch_evidence = f"[ID_PUN_CANDIDATES] {_id_hint}\n{presearch_evidence}" if presearch_evidence else f"[ID_PUN_CANDIDATES] {_id_hint}"
                    print(f"[ID-PUN-CANDIDATES] {_id_hint}", flush=True)
            except Exception:
                pass
        if visual_cue_hint:
            presearch_evidence = (
                f"[VISUAL_CUE] {visual_cue_hint}\n{presearch_evidence}" if presearch_evidence else f"[VISUAL_CUE] {visual_cue_hint}"
            )
            print(f"[VISION-CUE] injecting cached visual cue into Phase 2: '{visual_cue_hint[:60]}'", flush=True)
        if arithmetic_vision_needed and MATH_ORDER_NOTE not in (presearch_evidence or ""):
            presearch_evidence = f"{presearch_evidence}\n{MATH_ORDER_NOTE}" if presearch_evidence else MATH_ORDER_NOTE

        llm_t_start = t_start + presearch_elapsed_sec
        hard_deadline = llm_t_start + float(prof["hard_deadline_sec"])
        route_t_start = llm_t_start - max(0.0, float(lock_opt_ms or 0) / 1000.0)

        riddle_kind = _riddle_kind(risk_reason)
        if arithmetic_vision_needed:
            force_vision = True
        want_text_first = (prof.get("payload_preference") == "text_first") and (not force_vision)
        if want_text_first and complete_ocr and (not has_graphic):
            payload_mode = "TEXT-ONLY"
            text_payload: str | None = build_text_quiz_user_prompt(
                ocr_question,
                ocr_options,
                evidence_text=presearch_evidence or "",
                riddle_mode=riddle_kind,
                wordplay_seeds=wordplay_seeds,
                archetype_tag=risk_reason,
                search_mode=s_mode,
            )
            b64_img = ""
        else:
            payload_mode = "VISION"
            text_payload = None
            # Crop complete snapped white quiz card with >=4% top/bottom padding so Question + all A-D options remain intact
            vis_src = raw_card_img
            if vis_src is None and img_bytes:
                try:
                    with Image.open(io.BytesIO(img_bytes)) as _vim:
                        vis_src = _vim.convert("RGB")
                except Exception:
                    vis_src = None
            if vis_src is not None:
                vw_s, vh_s = vis_src.size
                if vh_s > int(vw_s * 1.45):
                    det_v = detect_white_card_bbox(vis_src)
                    if det_v.get("found") and det_v.get("bbox"):
                        bx1, by1, bx2, by2 = det_v["bbox"]
                        bw_c = max(1, bx2 - bx1)
                        bh_c = max(1, by2 - by1)
                        pad_x = max(8, int(round(bw_c * 0.03)))
                        pad_y = max(12, int(round(bh_c * 0.05)))
                        full_card_vis = vis_src.crop(
                            (
                                max(0, bx1 - pad_x),
                                max(0, by1 - pad_y),
                                min(vw_s, bx2 + pad_x),
                                min(vh_s, by2 + pad_y),
                            )
                        )
                        v_buf = io.BytesIO()
                        full_card_vis.save(v_buf, format="JPEG", quality=92, subsampling=0)
                        img_bytes = v_buf.getvalue()
                        if arithmetic_vision_needed:
                            # Pass the cropped QUESTION BLOCK (question band) so Vision reads operators directly.
                            _fcw, _fch = full_card_vis.size
                            _blok = full_card_vis.crop(
                                (0, int(_fch * 0.08), _fcw, max(int(_fch * 0.08) + 8, int(_fch * 0.48)))
                            )
                            _b_buf = io.BytesIO()
                            _blok.save(_b_buf, format="JPEG", quality=92, subsampling=0)
                            img_bytes = _b_buf.getvalue()
            img_bytes = normalize_vision_jpeg(
                img_bytes,
                min_long_edge=VISION_MIN_LONG_EDGE,
                max_long_edge=VISION_MAX_LONG_EDGE,
                min_width=VISION_MIN_WIDTH,
                enhance_low_contrast=True,
            )
            b64_img = base64.b64encode(img_bytes).decode("ascii")
        t_llm_start = time.time()

        if (
            source == "auto"
            and is_spectator
            and (self.is_spectator_stopped() if stop_on_spectator is None else bool(stop_on_spectator))
        ):
            print("[SKIP-0QUOTA] Spectator Mode stopped before LLM call", flush=True)
            return {
                "phase": "NOT_QUIZ",
                "skip": True,
                "speak_tts": False,
                "ignored": True,
                "spectator": True,
                "is_spectator": True,
                "spectator_paused": True,
                "spectator_stopped": True,
                "reason": "Spectator Mode stopped manually",
                "stats": self.get_stats_snapshot(prof_key),
            }, 200

        result: dict[str, Any] | None = None
        decision = "PRIMARY"
        hedge_launched = False
        h3_res: dict[str, Any] | None = None
        emergency_res: dict[str, Any] | None = None
        errors: list[str] = []

        prof = self._effective_profile(prof_key, payload_mode=payload_mode, force_vision=force_vision)
        if arithmetic_vision_needed:
            prof = {**prof, "_arithmetic_vision": True}
        if prof.get("_night_turbo_fallback"):
            print(
                f"[NIGHT-TURBO-FALLBACK] {NIGHT_TURBO_MODEL} unavailable -> falling back to {prof['primary_model']}",
                flush=True,
            )
            self._emit_event(
                "state",
                {
                    "night_turbo": self.is_night_turbo(),
                    "night_turbo_warning": f"{NIGHT_TURBO_MODEL} unavailable, switched to {prof['primary_model']}",
                },
            )
        routing = prof.get("routing")
        req_handle = self._register_inflight_handle(is_spectator=is_spectator)
        try:
            if routing == "eco_smart":
                result, decision, hedge_launched = self._solve_eco_smart(
                    img_bytes=img_bytes if payload_mode == "VISION" else None,
                    b64_img=b64_img if payload_mode == "VISION" else None,
                    text_prompt=text_payload,
                    payload_mode=payload_mode,
                    prof=prof,
                    s_mode=s_mode,
                    mime_type=mime_type,
                    hard_deadline=hard_deadline,
                    t_start=route_t_start,
                    is_risky=is_risky,
                    risk_reason=risk_reason,
                    presearch_evidence=presearch_evidence,
                    presearch_meta=presearch_meta,
                    errors=errors,
                    riddle_mode=riddle_kind,
                    ocr_options=ocr_options,
                    presolve_en_idioms=presolve_en_idioms,
                    external_handle=req_handle,
                    wordplay_seeds=wordplay_seeds,
                    verified_match_letter=(
                        math_res.matched_letter
                        if (math_res and math_res.matched_letter)
                        else (cipher_res.verified_letter if (cipher_res and cipher_res.verified_letter) else "")
                    ),
                )
            elif routing == "tri_ensemble":
                result, decision, hedge_launched = self._solve_tri_ensemble(
                    img_bytes=img_bytes if payload_mode == "VISION" else None,
                    b64_img=b64_img if payload_mode == "VISION" else None,
                    text_prompt=text_payload,
                    payload_mode=payload_mode,
                    prof=prof,
                    s_mode=s_mode,
                    mime_type=mime_type,
                    hard_deadline=hard_deadline,
                    t_start=route_t_start,
                    presearch_evidence=presearch_evidence,
                    presearch_meta=presearch_meta,
                    errors=errors,
                    riddle_mode=riddle_kind,
                    risk_reason=risk_reason,
                    ocr_options=ocr_options,
                    presolve_en_idioms=presolve_en_idioms,
                    external_handle=req_handle,
                    wordplay_seeds=wordplay_seeds,
                    verified_match_letter=(
                        math_res.matched_letter
                        if (math_res and math_res.matched_letter)
                        else (cipher_res.verified_letter if (cipher_res and cipher_res.verified_letter) else "")
                    ),
                )
            else:
                raise ValueError(f"Unsupported quiz routing: {routing!r}")
        finally:
            self._unregister_inflight_handle(req_handle)

        if req_handle.cancel_event.is_set():
            total_dt = time.time() - t_start
            print(f"[CANCEL-PHASE2] Request cancelled before completion ({total_dt:.2f}s)", flush=True)
            return {
                "phase": "NOT_QUIZ",
                "speak_tts": False,
                "ignored": True,
                "cancelled": True,
                "spectator": is_spectator,
                "spectator_paused": bool(is_spectator and self.is_spectator_stopped()),
                "reason": "Request cancelled (Spectator Mode stopped)" if is_spectator else "Request cancelled",
                "stats": self.get_stats_snapshot(prof_key),
            }, 200

        # Zero-Option Vision Safety Net: if Vision sees no options A-D during auto Phase 1, downgrade cleanly to QUESTION_ONLY
        if source == "auto" and payload_mode == "VISION" and result is not None:
            no_opts_re = re.compile(
                r"belum\s+tampil|tidak\s+(?:menampilkan|ada)\s+opsi|opsi.{0,20}(?:kosong|tidak\s+terlihat|belum\s+muncul)|not\s+(?:yet\s+)?(?:shown|displayed|visible)|no\s+options|cannot\s+see\s+(?:the\s+)?options",
                re.I,
            )
            vision_opts = result.get("options") if isinstance(result.get("options"), dict) else {}
            no_ocr_opts_and_no_lock = (
                len(ocr_options) < 2
                and len(vision_opts) < 3
                and (lock_opt_ms is None or lock_opt_ms <= 0)
            )
            if no_opts_re.search(str(result.get("reasoning") or "")) or no_ocr_opts_and_no_lock:
                effective_stop_spec = (
                    self.is_spectator_stopped() if stop_on_spectator is None else bool(stop_on_spectator)
                )
                print("[PHASE2-DOWNGRADE->PHASE1] Vision saw no options A-D -> returning AWAITING_OPTIONS", flush=True)
                return {
                    "phase": "QUESTION_ONLY",
                    "presolve_status": "AWAITING_OPTIONS",
                    "predicted_answer": "",
                    "solved": False,
                    "skip": False,
                    "speak_tts": False,
                    "ignored": False,
                    "spectator": is_spectator,
                    "is_spectator": is_spectator,
                    "spectator_stopped": bool(effective_stop_spec),
                    "question_key": normalize_question_key(ocr_question or str(result.get("question") or "")),
                    "question": ocr_question or str(result.get("question") or ""),
                    "reasoning": "",
                    "ocr_ms": ocr_ms,
                    "llm_ms": int((time.time() - t_llm_start) * 1000),
                    "model": result.get("model") or primary_m,
                    "decision": "AWAITING_OPTIONS",
                    "stats": self.get_stats_snapshot(prof_key),
                }, 200

        # Arithmetic-mismatch (b): TEXT-ONLY Phase-2 signalled mismatch -> re-read the QUESTION BLOCK via lite Vision.
        if (
            payload_mode == "TEXT-ONLY"
            and result is not None
            and result.get("letter") in ("A", "B", "C", "D")
            and arithmetic_mismatch_needs_vision(
                question_type=str(result.get("question_type") or ""),
                risk_reason=str(risk_reason or ""),
                question=ocr_question,
                options=ocr_options,
                phase2_result=result,
            )
            and (hard_deadline - time.time()) >= 1.6
        ):
            try:
                _vis_src = raw_card_img
                if _vis_src is None and img_bytes:
                    try:
                        with Image.open(io.BytesIO(img_bytes)) as _vim2:
                            _vis_src = _vim2.convert("RGB")
                    except Exception:
                        _vis_src = None
                _vis_bytes = img_bytes
                if _vis_src is not None:
                    _vw2, _vh2 = _vis_src.size
                    _blok2 = _vis_src.crop((0, int(_vh2 * 0.08), _vw2, max(int(_vh2 * 0.08) + 8, int(_vh2 * 0.48))))
                    _bb2 = io.BytesIO()
                    _blok2.save(_bb2, format="JPEG", quality=92, subsampling=0)
                    _vis_bytes = _bb2.getvalue()
                _lite_prof = {
                    **prof,
                    "thinking_enabled": False,
                    "thinking_budget": 0,
                    "reasoning_effort": None,
                    "max_tokens": 240,
                    "stream": True,
                    "use_json_schema": bool(prof.get("use_json_schema", False)),
                }
                print("[ARITHMETIC-VISION] Phase-2 text mismatch -> QUESTION BLOCK Vision (gemini/gemini-3.5-flash-lite)", flush=True)
                _vis_res = self.client.complete_quiz(
                    model_id="gemini/gemini-3.5-flash-lite",
                    img_bytes=_vis_bytes,
                    b64_img=base64.b64encode(_vis_bytes).decode("ascii") if _vis_bytes else None,
                    profile=_lite_prof,
                    search_mode="off",
                    hard_deadline=hard_deadline,
                    fresh_connection=True,
                    mime_type=mime_type,
                    text_prompt=build_text_quiz_user_prompt(
                        ocr_question, ocr_options, evidence_text="", riddle_mode=riddle_kind, archetype_tag=risk_reason, search_mode="off"
                    ),
                )
                if _vis_res and _vis_res.get("letter") in ("A", "B", "C", "D"):
                    _vis_res.setdefault("model", "gemini/gemini-3.5-flash-lite")
                    result = _vis_res
                    decision = "ARITHMETIC-VISION"
                    payload_mode = "VISION"
            except Exception as _vis_exc:
                errors.append(f"arithmetic-vision({type(_vis_exc).__name__}): {str(_vis_exc)[:100]}")
                print(f"[ARITHMETIC-VISION] skipped: {type(_vis_exc).__name__}: {str(_vis_exc)[:80]}", flush=True)
        elif (
            payload_mode == "TEXT-ONLY"
            and result is not None
            and result.get("letter") in ("A", "B", "C", "D")
            and _is_arithmetic_question(str(result.get("question_type") or ""), str(risk_reason or ""), ocr_question)
            and _phase2_math_mismatch_hint(result, ocr_options)
        ):
            # Word-only math mismatch: escalate to a reasoning TEXT model (never a repeat Vision call,
            # and never the exact vendor that already stalled/dropped this turn).
            try:
                _dropped_now = set(self._turn_dropped_models)
                for _err_e in errors:
                    _em = str(_err_e or "").split("(", 1)[0].strip().lower()
                    if _em:
                        _dropped_now.add(_em)

                def _esc_healthy(_cand: str) -> bool:
                    _in_cd, _ = is_model_in_cooldown(_cand)
                    return (
                        _cand.lower() not in _dropped_now
                        and not _in_cd
                        and not self._is_model_in_cooldown(_cand)
                        and not get_model_caps(_cand).disabled
                    )

                _esc_pool = ["qwen4-max", "gemini/gemini-3.8-flash"] if "gemini/gemini-3.8-flash" in _dropped_now else ["gemini/gemini-3.8-flash", "qwen4-max"]
                _esc_model = next((_c for _c in _esc_pool if _esc_healthy(_c)), "")
                _esc_remaining = 4.45 - (time.time() - t_start)
                if not _esc_model or _esc_remaining < 1.40:
                    print(f"[MATH-REASONING-ESCALATE] skipped: budget={max(0.0, _esc_remaining):.2f}s", flush=True)
                    raise TimeoutError("escalation budget exhausted")
                _esc_prof = {
                    **prof,
                    "thinking_enabled": True,
                    "reasoning_effort": "low",
                    "max_tokens": 480,
                    "stream": True,
                    "use_json_schema": bool(prof.get("use_json_schema", False)),
                }
                print(f"[MATH-REASONING-ESCALATE] word-math mismatch -> reasoning text model ({_esc_model})", flush=True)
                _esc_res = self.client.complete_quiz(
                    model_id=_esc_model,
                    img_bytes=None,
                    b64_img=None,
                    profile=_esc_prof,
                    search_mode="off",
                    hard_deadline=min(hard_deadline, t_start + 4.60, time.time() + min(2.20, _esc_remaining)),
                    fresh_connection=True,
                    mime_type=mime_type,
                    text_prompt=build_text_quiz_user_prompt(
                        ocr_question, ocr_options, evidence_text="", riddle_mode=riddle_kind, archetype_tag=risk_reason, search_mode="off"
                    ),
                )
                if _esc_res and _esc_res.get("letter") in ("A", "B", "C", "D"):
                    _esc_res.setdefault("model", _esc_model)
                    result = _esc_res
                    decision = "MATH-REASONING-ESCALATE"
            except Exception as _esc_exc:
                errors.append(f"math-reasoning-escalate({type(_esc_exc).__name__}): {str(_esc_exc)[:100]}")
                print(f"[MATH-REASONING-ESCALATE] skipped: {type(_esc_exc).__name__}: {str(_esc_exc)[:80]}", flush=True)

        # Tier 4 Zero-ERR guarantee: last-resort OCR fallback if all model paths returned nothing
        if result is None or result.get("letter") not in ("A", "B", "C", "D"):
            result = extract_ocr_last_resort_answer(ocr_text, img_bytes=img_bytes)
            result["model"] = primary_m
            decision = "LOW-CONF-FALLBACK"
        elif (
            (result.get("partial_stream") or result.get("decision_hint") == "STREAM-PARTIAL")
            and decision
            not in (
                "STREAM-PARTIAL",
                "ECO-CONSENSUS",
                "TRI-CONSENSUS",
                "TRI-MAJORITY",
            )
        ):
            decision = "STREAM-PARTIAL"

        failover_used = decision not in (
            "ECO-SOLO",
            "ECO-SOLO-FAST",
            "ECO-SOLO-VERIFIED",
            "ECO-SINGLE",
            "ECO-CONSENSUS",
            "ECO-VERIFY",
            "ECO-PUN-OVERRIDE",
            "TRI-CONSENSUS",
            "TRI-MAJORITY",
            "TRI-WEIGHTED",
            "TRI-PUN-OVERRIDE",
            "TRI-SINGLE",
            "PRESOLVE-MATCH",
        )

        question = result.get("question") or ocr_question or ""
        options = result.get("options") or ocr_options or {}
        domain = result.get("domain") or "-"
        qtype = str(result.get("question_type") or "").strip().upper()
        if (
            s_mode == "off"
            or qtype == "MATH_LOGIC"
            or str(risk_reason or "").lower().startswith("math_word:")
            or (math_res is not None)
        ):
            result["search_used"] = False
            result["search_query"] = ""
        has_alt = bool(result.get("has_alt_interpretation", False))
        raw_alt = str(result.get("alt_letter") or "").strip().upper()[:1]
        sec_letter = str(result.get("secondary_letter") or "").strip().upper()[:1]
        reasoning = str(result.get("reasoning") or "").strip()
        if reasoning and re.fullmatch(r"[A-Da-d][\.\)\:\-]?", reasoning):
            reasoning = "Response truncated before the full explanation; check the options on screen."
        letter = result["letter"]
        body = str(result.get("text") or "").strip()
        if letter in options and str(options[letter] or "").strip():
            opt_body = str(options[letter]).strip()
            if (
                not body
                or bool(result.get("json_fallback"))
                or bool(result.get("partial_stream"))
                or len(opt_body) > len(body)
            ):
                body = opt_body
        if (
            not reasoning
            or reasoning in ("-", "\u2014", "--", "n/a", "null")
            or "directly matches the question clue" in reasoning.lower()
        ):
            r_idioms = [str(x).strip() for x in (result.get("idioms") or []) if str(x).strip()]
            r_en_map = result.get("option_en_map") if isinstance(result.get("option_en_map"), dict) else {}
            if math_res is not None and math_res.verified_letter == letter:
                reasoning = f"The calculation {math_res.formula} yields exactly {body or letter}."
            elif cipher_res is not None and cipher_res.verified_letter == letter:
                reasoning = f"Aturan sandi {cipher_res.method} membentuk '{body or letter}'."
            elif r_idioms:
                reasoning = f"Matches the meaning/sound of '{r_idioms[0]}' for option {letter} ({body or letter})."
            elif letter in r_en_map and r_en_map.get(letter):
                reasoning = f"The translation '{r_en_map[letter]}' for option {letter} matches the question predicate."
            elif body:
                reasoning = f"Option {letter} ({body}) directly matches the core facts of the question."
            else:
                reasoning = f"Option {letter} was chosen based on the fit between the facts and the on-screen options."

        # Bidirectional Deterministic Phonetic Rescue Against Literal Metaphor Decoys
        r_kind_cur = _riddle_kind(risk_reason)
        all_idioms_union, all_traits_union, all_opt_en_map = _collect_bidirectional_pun_ctx(
            [result],
            wordplay_seeds,
        )
        for ex in (presolve_en_idioms or []):
            s_ex = str(ex or "").strip()
            if s_ex and s_ex.lower() not in {x.lower() for x in all_idioms_union}:
                all_idioms_union.append(s_ex)
        phon_hits_map = scan_phonetic_puns(
            all_idioms_union,
            options,
            question=question,
            min_score=0.84,
            option_en_map=all_opt_en_map or None,
            trait_id_synonyms=all_traits_union or None,
        ) if (r_kind_cur in ("pun", "joke") and options and (all_idioms_union or (all_opt_en_map and all_traits_union))) else {}
        pun_confirmed = (letter in phon_hits_map) or _phonetic_scan_matches_letter(result)
        pun_confirmed_unique_score = 0.0
        if len(phon_hits_map) == 1 and letter in phon_hits_map:
            pun_confirmed_unique_score = float(phon_hits_map[letter].get("score") or 0.0)
        is_lit_meta = bool(result.get("is_literal_metaphor", False))
        p_strength_u = str(result.get("punchline_strength") or "").strip().upper()
        unique_exact_puns = [
            (ltr_p, hit_p)
            for ltr_p, hit_p in phon_hits_map.items()
            if float(hit_p.get("score") or 0.0) >= 0.94
        ]
        strong_alt_puns = [
            (ltr_p, hit_p)
            for ltr_p, hit_p in phon_hits_map.items()
            if ltr_p != letter and float(hit_p.get("score") or 0.0) >= 0.86
        ]
        deterministic_pun_promoted = False
        if (
            r_kind_cur in ("pun", "joke")
            and (letter not in phon_hits_map)
            and len(unique_exact_puns) == 1
            and unique_exact_puns[0][0] != letter
        ):
            cand_p_ltr, cand_p_hit = unique_exact_puns[0]
            orig_w = letter
            orig_reason = reasoning
            letter = cand_p_ltr
            body = options.get(cand_p_ltr, body)
            reasoning = (
                f"Exact phonetic pun match ({cand_p_hit.get('token')} ~ {cand_p_hit.get('option_part')}) "
                f"from the expression '{cand_p_hit.get('idiom')}'."
            )
            result["letter"] = cand_p_ltr
            result["text"] = body
            result["reasoning"] = reasoning
            result["backup_letter"] = orig_w
            result["alt_letter"] = orig_w
            raw_alt = orig_w
            has_alt = True
            result["backup_reason"] = orig_reason or f"Option {orig_w} was the initial literal alternative."
            result["pun_match_win"] = True
            result["deterministic_pun_promoted"] = True
            deterministic_pun_promoted = True
            pun_confirmed = True
            pun_confirmed_unique_score = float(cand_p_hit.get("score") or 1.0)
            print(
                f"[PUN-EXACT-PROMOTE] Promoted {cand_p_ltr} over 0-hit {orig_w} "
                f"(score={pun_confirmed_unique_score:.2f}, {cand_p_hit.get('token')}~{cand_p_hit.get('option_part')})",
                flush=True,
            )
        elif (
            r_kind_cur in ("pun", "joke")
            and len(strong_alt_puns) == 1
            and ((letter not in phon_hits_map) or is_lit_meta or p_strength_u == "STRETCHED_OR_LITERAL")
        ):
            cand_p_ltr, cand_p_hit = strong_alt_puns[0]
            cand_score = float(cand_p_hit.get("score") or 0.0)
            elapsed_now = time.time() - t_llm_start
            promoted = False
            tie_res: dict[str, Any] | None = None
            if 0.86 <= cand_score < 0.94 and elapsed_now <= 4.2:
                tie_rem = min(1.4, max(0.0, hard_deadline - time.time()))
                promoted, tie_res = self._run_pun_tiebreaker(
                    question=question,
                    options=options,
                    literal_letter=letter,
                    pun_letter=cand_p_ltr,
                    pun_hit=cand_p_hit,
                    timeout_sec=tie_rem,
                )
            if promoted and tie_res is not None:
                orig_w = letter
                letter = cand_p_ltr
                body = options.get(cand_p_ltr, body)
                reasoning = str(tie_res.get("reasoning") or reasoning or "")
                result["letter"] = cand_p_ltr
                result["text"] = body
                result["reasoning"] = reasoning
                result["backup_letter"] = orig_w
                result["alt_letter"] = orig_w
                raw_alt = orig_w
                has_alt = True
                result["backup_reason"] = str(
                    tie_res.get("backup_reason") or f"Option {orig_w} is the literal alternative."
                )
                result["pun_match_win"] = True
                pun_confirmed = True
                print(
                    f"[PUN-RESCUE-TIEBREAKER] Promoted {cand_p_ltr} over literal {orig_w} "
                    f"({cand_p_hit.get('token')}~{cand_p_hit.get('option_part')})",
                    flush=True,
                )
            elif cand_score >= 0.92 and is_lit_meta and (letter not in phon_hits_map):
                orig_w = letter
                orig_reason = reasoning
                letter = cand_p_ltr
                body = options.get(cand_p_ltr, body)
                reasoning = (
                    f"Strong phonetic pun match ({cand_p_hit.get('token')} ~ {cand_p_hit.get('option_part')}) "
                    f"from the expression '{cand_p_hit.get('idiom')}'."
                )
                result["letter"] = cand_p_ltr
                result["text"] = body
                result["reasoning"] = reasoning
                result["backup_letter"] = orig_w
                result["alt_letter"] = orig_w
                raw_alt = orig_w
                has_alt = True
                result["backup_reason"] = orig_reason or f"Option {orig_w} was the initial literal alternative."
                result["pun_match_win"] = True
                result["deterministic_pun_promoted"] = True
                deterministic_pun_promoted = True
                pun_confirmed = True
                pun_confirmed_unique_score = cand_score
                print(
                    f"[PUN-EXACT-PROMOTE] Tie-breaker fallback promoted {cand_p_ltr} over literal {orig_w} "
                    f"(score={cand_score:.2f}, {cand_p_hit.get('token')}~{cand_p_hit.get('option_part')})",
                    flush=True,
                )
            if (not promoted) and (not deterministic_pun_promoted) and not result.get("backup_letter"):
                result["backup_letter"] = cand_p_ltr
                result["backup_reason"] = (
                    f"Possible sound pun '{cand_p_hit.get('token')}' -> '{cand_p_hit.get('option_part')}'."
                )

        if (
            str(result.get("question_type") or "").strip().upper() in ("MATH_LOGIC", "LOGIC_NUMERICAL_REASONING")
            or str(risk_reason or "").lower().startswith("math_word:")
        ):
            _fix_derived = _math_consistency_fix(result, options)
            if _fix_derived:
                letter = str(result.get("letter") or letter).strip().upper()[:1]
                body = str(result.get("text") or body).strip()

        full_ans = f"{letter}. {body}" if (letter and body) else (result.get("answer") or letter)

        tier_name = result.get("confidence_tier") or "HIGH_LOGIC"
        winning_model = str(result.get("model") or primary_m)
        rescue_short = get_model_spec(result.get("model") or backup_m)["short"]
        flagship_models = set(prof.get("flagship_models") or (primary_m,))
        primary_auth_set = {primary_m}
        if prof.get("riddle_primary_model"):
            primary_auth_set.add(str(prof["riddle_primary_model"]))
        is_primary_auth = (winning_model in primary_auth_set) or (
            routing == "tri_ensemble" and winning_model in flagship_models
        )
        conf_pct, conf_detail, needs_check, final_alt = calibrate_confidence(
            tier_name=tier_name,
            decision=decision,
            question_type=qtype,
            has_alt_interpretation=has_alt,
            alt_letter=raw_alt,
            secondary_letter=sec_letter,
            primary_letter=letter,
            risk_reason=risk_reason,
            domain=domain,
            is_risky=is_risky,
            search_used=bool(
                result.get("search_used")
                and s_mode != "off"
                and str(result.get("search_query") or "").strip()
            ),
            ocr_fallback=bool(result.get("ocr_fallback")),
            json_fallback=bool(result.get("json_fallback")),
            truncated_recovery=bool(result.get("truncated_recovery")),
            rescue_model_short=rescue_short,
            profile_routing=str(prof.get("routing") or ""),
            consensus_count=int(result.get("consensus_count", 0)),
            reasoning=reasoning,
            is_primary_authority=is_primary_auth,
            winning_model=winning_model,
            tier_override=bool(result.get("tier_override", False)),
            pun_match_win=bool(result.get("pun_match_win", False)),
            pun_confirmed=pun_confirmed,
            is_literal_metaphor=is_lit_meta,
            punchline_strength=p_strength_u,
            math_verified=bool(math_res and math_res.matched_letter == letter),
            cipher_verified=bool(cipher_res and cipher_res.verified_letter == letter),
            deterministic_pun_promoted=deterministic_pun_promoted,
            pun_confirmed_unique_score=pun_confirmed_unique_score,
        )
        if str(risk_reason or "").lower().startswith("exclusion_odd_one_out:") and decision in (
            "ECO-SOLO", "ECO-SOLO-FAST", "ECO-SINGLE", "TRI-SINGLE", "EMERGENCY-RESCUE", "HEDGE-RESCUE"
        ):
            conf_pct = min(conf_pct, 74)
            needs_check = True
        if (
            qtype in ("MATH_LOGIC", "LOGIC_NUMERICAL_REASONING")
            or str(risk_reason or "").lower().startswith("math_word:")
        ) and (
            "?" in reasoning
            or re.search(r"\b(tunggu|salah|keliru|bingung|atau mungkin|wait|wrong|not sure)\b", reasoning, re.I)
        ):
            conf_pct = min(conf_pct, 62)
            needs_check = True
        if result.get("_math_slip"):
            conf_pct = min(conf_pct, 62)
            needs_check = True
        model_backup_ltr = str(result.get("backup_letter") or "").strip().upper()[:1]
        p_strength = str(result.get("punchline_strength") or "").strip().upper()
        if (
            _riddle_kind(risk_reason) in ("joke", "pun")
            and p_strength == "STRETCHED_OR_LITERAL"
            and (not pun_confirmed)
        ):
            needs_check = True
        final_alt, alt_answer, alt_source = _resolve_backup_fields(
            letter,
            options,
            needs_check,
            votes=result.get("votes"),
            primary_alt=final_alt,
            model_backup=model_backup_ltr,
            sec_letter=sec_letter,
        )
        alt_reason = _resolve_backup_reason(
            needs_check,
            alt_letter=final_alt,
            secondary_reasoning=str(result.get("secondary_reasoning") or ""),
            backup_reason=str(result.get("backup_reason") or ""),
        )
        lang = detect_lang_profile(f"{question} {format_options_line(options)}")
        tts_lang = detect_tts_lang(body, lang)
        total_dt = time.time() - t_start
        llm_ms = int((time.time() - t_llm_start) * 1000)

        payload_out = {
            "phase": "FULL_CARD",
            "speak_tts": True,
            "answer": full_ans,
            "letter": letter,
            "text": body,
            "question_no": question_no,
            "night_turbo": self.is_night_turbo(),
            "question_key": normalize_question_key(question or ocr_question),
            "question": question,
            "options": options,
            "domain": domain,
            "question_type": qtype,
            "has_alt_interpretation": has_alt,
            "alt_letter": final_alt,
            "alt_answer": alt_answer,
            "alt_source": alt_source,
            "alt_reason": alt_reason,
            "backup_reason": alt_reason,
            "backup_letter": model_backup_ltr or final_alt,
            "reasoning": reasoning,
            "confidence_tier": tier_name,
            "confidence_pct": conf_pct,
            "confidence_detail": conf_detail,
            "needs_check": needs_check,
            "is_risky": is_risky,
            "risk_reason": risk_reason,
            "lang": lang,
            "tts_lang": tts_lang,
            "model": result.get("model") or primary_m,
            "decision": decision,
            "votes": result.get("votes") or {},
            "votes_str": str(result.get("votes_str") or ""),
            "thoughts": int(result.get("thoughts", 0)),
            "search_used": bool(result.get("search_used")),
            "ocr_fallback": bool(result.get("ocr_fallback")),
            "truncated_recovery": bool(result.get("truncated_recovery")),
            "failover_used": failover_used,
            "hedge_launched": hedge_launched,
            "search_query": result.get("search_query") or "",
            "search_provider": result.get("search_provider") or "",
            "spectator": is_spectator,
            "is_practice": is_practice,
            "session_mode": ("PRACTICE" if is_practice else ("SPECTATOR" if is_spectator else "ACTIVE")),
            "payload_mode": payload_mode,
            "ocr_ms": ocr_ms,
            "llm_ms": llm_ms,
            "total_sec": round(total_dt, 2),
        }

        if decision != "LOW-CONF-FALLBACK":
            self._record_solved_dedup(prof_key, question or ocr_question, payload_out)
        if decision not in ("STREAM-PARTIAL", "LOW-CONF-FALLBACK"):
            with self._cache_lock:
                self._cache[cache_key] = {
                    "answer": full_ans,
                    "lang": lang,
                    "model": payload_out["model"],
                    "payload": payload_out,
                    "ts": time.time(),
                }

        search_q_clean = str(result.get("search_query") or "").strip()
        has_real_search = bool(result.get("search_used") and s_mode != "off" and search_q_clean)
        web_tag = " + WebSearch" if has_real_search else ""
        if has_real_search:
            print(
                f"[SEARCH] q='{search_q_clean[:80]}' "
                f"win={result.get('search_provider') or 'none'} {int(result.get('search_ms', 0))}ms "
                f"diag=[{result.get('search_diag') or '-'}]",
                flush=True,
            )
        ocr_tag = " + OCR-Fallback" if result.get("ocr_fallback") else ""
        votes_tag = f" | votes={payload_out['votes_str']}" if payload_out["votes_str"] else ""
        alt_tag = f" | Alt: {final_alt}" if final_alt else ""
        check_tag = f" [NEEDS CHECK{alt_tag}]" if needs_check else ""
        type_tag = f" type={qtype}" if qtype else ""
        print(
            f"[{decision} | {payload_mode} | Conf {conf_pct}% ({conf_detail}) | {lang.upper()}->TTS:{tts_lang.upper()}]{check_tag} "
            f"{result['model']} (total {total_dt:.2f}s | Guard {ocr_ms}ms + LLM {llm_ms}ms | think={payload_out['thoughts']}{type_tag}{web_tag}{ocr_tag}{votes_tag})\n"
            f"  Q ({domain}): {question or '(not extracted)'}\n"
            f"  Options: {format_options_line(options)}\n"
            f"  Reason: {reasoning or '-'}\n"
            f"  -> ANSWER: {full_ans}",
            flush=True,
        )

        self._release_phase2_inflight(p2_slot_key, payload_out, 200)
        self._emit_event("state", {k: payload_out.get(k) for k in ("phase", "answer", "letter", "text", "question", "question_no", "confidence_pct", "confidence_tier", "needs_check", "alt_letter", "alt_answer", "alt_source", "alt_reason", "decision", "model", "spectator", "night_turbo", "payload_mode")})
        return {
            **payload_out,
            "stats": self.get_stats_snapshot(prof_key),
            "balance": self.client.get_cached_balance(),
        }, 200
