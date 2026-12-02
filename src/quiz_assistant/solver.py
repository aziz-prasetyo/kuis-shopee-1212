"""Model-agnostic quiz solver with OCR pre-search, streaming Zero-ERR rescue, and calibration."""

from __future__ import annotations

import base64
import io
import re
import threading
import time
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from typing import Any

from PIL import Image

from .config import (
    BACKUP_MODEL,
    CACHE_TTL_SEC,
    DEFAULT_PROFILE,
    DEFAULT_SEARCH_MODE,
    ENSEMBLE_CUTOFF_SEC,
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
    classify_card_risk,
    compute_visual_cache_key,
    detect_lang_profile,
    detect_tts_lang,
    extract_high_contrast_text,
    extract_ocr_options,
    extract_ocr_question_and_options,
    extract_presearch_queries,
    extract_structured_card_ocr,
    has_tesseract,
    normalize_vision_jpeg,
    question_has_embedded_graphic,
    run_local_ocr_guard,
    should_presearch,
)
from .phonetics import find_bilingual_phonetic_pun_scored
from .prompts import TIER_SCORE_MAP, build_text_quiz_user_prompt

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
_UNCERTAIN_TITLE_RE = re.compile(r"\b(?:tidak\s+yakin|perlu\s+cek)\b", re.I)


def _reasoning_detects_phonetic_pun(reasoning: str) -> bool:
    """Return True when reasoning explicitly notes a phonetic/homophone or idiom pun."""
    return bool(_PHONETIC_PUN_TERM_RE.search(reasoning or ""))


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


def _riddle_kind(risk_reason: str) -> str:
    """Classify risk_reason into 'pun', 'state', or ''."""
    low = str(risk_reason or "").strip().lower()
    if low.startswith("riddle_pun:") or low.startswith("riddle:"):
        return "pun"
    if low.startswith("riddle_state:"):
        return "state"
    return ""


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


def _log_pun_scan(alias: str, res: dict[str, Any]) -> None:
    """Emit a compact 1-line debug trace of multi-word idioms and non-negative phonetic hits."""
    idioms = list(res.get("en_idioms") or res.get("idiom_variants") or [])
    hits = _extract_positive_phonetic_hits(res)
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
) -> dict[str, dict[str, Any]]:
    """Run bilingual English-to-Indonesian phonetic matching over model-emitted en_idioms."""
    if not results_list or not card_options:
        return {}
    all_idioms: list[str] = []
    seen: set[str] = set()
    for res in results_list:
        for raw_idiom in (res.get("en_idioms") or res.get("idiom_variants") or []):
            txt = str(raw_idiom or "").strip()
            low = txt.lower()
            if txt and low not in seen:
                seen.add(low)
                all_idioms.append(txt)
    if not all_idioms:
        return {}
    auto_scored = find_bilingual_phonetic_pun_scored(all_idioms, card_options, min_ratio=min_ratio)
    if auto_scored:
        print(
            f"[PUN-PHONETIC-AUTO] { {ltr: info['desc'] for ltr, info in auto_scored.items()} }",
            flush=True,
        )
    return auto_scored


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
    out["reasoning"] = (
        f"Plesetan fonetik dwibahasa: '{auto_info['opt_word']}' mirip bunyi "
        f"'{auto_info['en_word']}' (/{auto_info['phon']}/) dalam idiom '{auto_info['idiom']}'."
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
    is_lyric_pop = (qtype == "LYRIC_POP_CULTURE") or (not qtype and domain == "ARTS_POP_CULTURE")
    is_cipher_card = (qtype == "LANGUAGE_CIPHER") or str(risk_reason or "").strip().lower().startswith("cipher_decode:")
    is_flash35_survivor = ("gemini-3.5-flash" in str(winning_model or "").lower()) or (
        "gemini-3.5-flash" in str(rescue_model_short or "").lower()
    )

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
        if is_disagree:
            if pun_match_win and decision == "ECO-VERIFY":
                cap = 62
                tags.append(f"Eco-Verify-Pun{suffix}")
            else:
                cap = 56
                tags.append(f"Eco-Verify{suffix}" if decision == "ECO-VERIFY" else "Tri-Weighted")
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

    if is_tri_single:
        tags.append("Tri-Single")
        if is_cipher_card:
            tags.append("Secondary-Single" if not is_primary_authority else "Unverified-Cipher")
            base_cap = 72 if not is_primary_authority else 74
            cap = 62 if tier == "MODERATE_UNCERTAIN" else (48 if tier == "LOW_GUESS" else base_cap)
            conf_pct = max(35, min(cap, cap - penalty))
            return conf_pct, " | ".join(tags), True, final_alt
        if is_risky:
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
            cap = 85
        elif tier == "HIGH_LOGIC":
            cap = 76
        elif tier == "MODERATE_UNCERTAIN":
            cap = 62
        else:
            cap = 48
        conf_pct = max(35, min(cap, cap - penalty))
        needs_check = tier != "VERIFIED_FACT" or truncated_recovery or conf_pct < 70
        return conf_pct, " | ".join(tags), needs_check, final_alt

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
        "reasoning": "Waktu habis tanpa respons model (fallback OCR — wajib cek layar!)",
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
        return "(tidak terdistilasi)"
    return " | ".join(f"{k}. {opts[k]}" for k in ("A", "B", "C", "D") if k in opts)


class QuizSolver:
    """Coordinates zero-quota guards, dHash cache, single-model solve, and fast :tencent failover."""

    def __init__(self, client: SumoPodClient) -> None:
        self.client = client
        self._cache: dict[str, dict[str, Any]] = {}
        self._cache_lock = threading.Lock()
        self._executor = ThreadPoolExecutor(max_workers=8, thread_name_prefix="quiz-llm")

    def clear_cache(self) -> None:
        with self._cache_lock:
            self._cache.clear()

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
    ) -> tuple[dict[str, Any] | None, str, bool]:
        """Run Cross-Provider Tri-Ensemble with Smart Arbiter Escalation, Domain-Aware Tie-Break, and Google-Stall Backup."""
        riddle_norm = str(riddle_mode or "").strip().lower()
        risk_lower = str(risk_reason or "").strip().lower()
        is_riddle_pun = (riddle_norm in ("pun", "true", "riddle_pun")) or risk_lower.startswith("riddle_pun:")
        is_riddle_state = (riddle_norm in ("state", "riddle_state")) or risk_lower.startswith("riddle_state:")
        is_riddle_risk = is_riddle_pun or is_riddle_state
        is_deep_risk = is_riddle_pun or risk_lower.startswith(("cipher_decode:", "lyric_pop:"))
        arbiter_prefixes = tuple(
            str(p).strip().lower()
            for p in (
                prof.get("arbiter_immediate_risk_prefixes")
                or ("lyric_pop:", "cipher_decode:", "riddle_pun:", "riddle_state:")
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
        ensemble_cutoff = min(
            t_start + float(prof.get("ensemble_cutoff_sec", ENSEMBLE_CUTOFF_SEC)),
            hard_deadline - 0.15,
        )
        zero_result_stop = min(
            t_start + float(prof.get("zero_result_deadline_sec", 8.0)),
            hard_deadline - 0.1,
        )

        slots: list[dict[str, Any]] = []
        for idx, member in enumerate(raw_members):
            mid = str(member.get("model_id") or "")
            if not mid:
                continue
            vis_fb_mid = str(member.get("vision_fallback_model") or "")
            spec = get_model_spec(mid)
            if payload_mode == "VISION" and not get_model_caps(mid).vision and vis_fb_mid:
                mid = vis_fb_mid
                spec = get_model_spec(mid)
                label = str(member.get("vision_fallback_label") or spec.get("short") or mid)
                code = str(member.get("vision_fallback_code") or spec.get("provider_code") or mid[0].upper())
                effort = member.get("vision_fallback_reasoning_effort", spec.get("default_reasoning_effort"))
                default_mtok = int(spec.get("default_max_tokens", 320))
                max_tok = int(member.get("vision_fallback_max_tokens", default_mtok))
                vis_fb_mid = ""
            else:
                label = str(member.get("label") or spec.get("vote_label") or spec.get("short") or mid)
                code = str(member.get("code") or spec.get("provider_code") or mid[0].upper())
                effort = member.get("reasoning_effort", spec.get("default_reasoning_effort"))
                default_mtok = int(spec.get("default_max_tokens", 768 if (effort and str(effort).lower() != "none") else 320))
                max_tok = int(member.get("max_tokens", default_mtok))
                if is_deep_risk:
                    max_tok = max(max_tok, 1024)

            provider = str(member.get("provider") or spec.get("provider") or "openai").lower()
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
            if not get_model_caps(s["model_id"]).disabled and not is_model_in_cooldown(s["model_id"])[0]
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
        split_detected_at: float | None = None
        pun_auto_computed = False
        pun_auto_cached: dict[str, dict[str, Any]] = {}

        def _submit_slot(sl: dict[str, Any]) -> Future[dict[str, Any]]:
            m_prof = {
                **prof,
                "thinking_enabled": bool(sl["effort"] and str(sl["effort"]).lower() != "none"),
                "reasoning_effort": sl["effort"],
                "max_tokens": sl["max_tokens"],
                "stream": True,
                "use_json_schema": bool(prof.get("use_json_schema", False)),
            }
            submit_kw: dict[str, Any] = {
                "model_id": sl["model_id"],
                "img_bytes": img_bytes if payload_mode == "VISION" else None,
                "b64_img": b64_img if payload_mode == "VISION" else None,
                "profile": m_prof,
                "search_mode": s_mode,
                "hard_deadline": hard_deadline,
                "fresh_connection": True,
                "mime_type": mime_type,
                "progress": sl["prog"],
                "presearch_evidence": presearch_evidence,
                "presearch_meta": presearch_meta,
                "cancel_event": sl["cancel_event"],
                "text_prompt": text_prompt if payload_mode == "TEXT-ONLY" else None,
                "riddle_mode": riddle_mode,
            }
            if payload_mode == "VISION" and sl.get("vision_fallback_model") and not sl.get("vis_fb_attempted"):
                submit_kw["fail_on_vision_400"] = True
            return self._executor.submit(self.client.complete_quiz, **submit_kw)

        def _launch_slot(sl: dict[str, Any]) -> None:
            pending[_submit_slot(sl)] = sl["idx"]
            launched_idxs.add(sl["idx"])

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
            b_mid = str(prof.get("fast_backup_model") or "gemini/gemini-3.1-flash-lite")
            if get_model_caps(b_mid).disabled or any(s["model_id"] == b_mid for s in slots):
                return False
            if time.time() >= ensemble_cutoff - 0.15:
                return False
            b_spec = get_model_spec(b_mid)
            b_code = str(prof.get("fast_backup_code") or "G3.1L")
            b_label = str(prof.get("fast_backup_label") or b_spec.get("short") or b_mid)
            b_effort = prof.get("fast_backup_reasoning_effort", "low")
            b_max_tok = int(prof.get("fast_backup_max_tokens", 512))
            b_idx = max(slots_by_idx.keys(), default=-1) + 1
            b_slot: dict[str, Any] = {
                "idx": b_idx,
                "model_id": b_mid,
                "label": b_label,
                "provider": "google",
                "code": b_code,
                "provider_rank": provider_priority.index("google") if "google" in provider_priority else 99,
                "priority": 4,
                "effort": b_effort,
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
                f"[TRI-BACKUP-FAST] Remaining seats 0-bytes at t={elapsed_t:.2f}s -> launching fresh {b_code} backup",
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
                pun_auto_cached = _compute_auto_phonetic_pun(results_list, card_opts_in)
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
                    print(
                        f"[CONCURRENT-DROP {sl['code']}] {reason_label} (bytes={snap_c['bytes_received']}, t={now_c - t_start:.2f}s)",
                        flush=True,
                    )
                sl["cancel_event"].set()
                sl["prog"].abort_stream()
                f_rem.cancel()
                cancelled.append(sl["model_id"])
            pending.clear()
            return cancelled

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
                ]
                if reason_hits:
                    return min(reason_hits, key=lambda si: _priority_key(si, completed[si]))
                return min(completed.keys(), key=lambda si: _priority_key(si, completed[si]))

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
                        if slots_by_idx[si]["model_id"] == "gpt-5.6-luna"
                        else (1 if slots_by_idx[si]["provider"] == "openai" else 2),
                        _priority_key(si, completed[si]),
                    ),
                )
            return min(top_idxs, key=lambda si: _priority_key(si, completed[si]))

        def _consume_done(done_futs: set[Future[dict[str, Any]]]) -> None:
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
                    if is_transient_error(exc) and not sl["cancel_event"].is_set():
                        record_transient_error(mid, status_code=status, error_msg=str(exc))
                    continue

                if res.get("letter") in ("A", "B", "C", "D"):
                    completed[si] = res
                    now_done = time.time() - t_start
                    if is_riddle_pun:
                        _log_pun_scan(sl["code"], res)
                    print(
                        f"[TRI-VOTE {sl['code']}] {mid}={res['letter']} ({res.get('confidence_tier')}, "
                        f"t={now_done:.2f}s)",
                        flush=True,
                    )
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
        # escalating Qwen4-Max / fresh G3.1L backup symmetrically on 0B stalls, and cutting off 0B dead-waits.
        while time.time() < ensemble_cutoff:
            now_t = time.time()
            elapsed_t = now_t - t_start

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

            if (
                not fast_backup_launched
                and len(completed) == 1
                and elapsed_t >= symmetric_backup_trigger
            ):
                sole_idx = next(iter(completed.keys()))
                sole_sl = slots_by_idx[sole_idx]
                sole_tier = str(completed[sole_idx].get("confidence_tier") or "HIGH_LOGIC").strip().upper()
                skip_deep_flash = (sole_sl["model_id"] == "gemini/gemini-3.5-flash") and is_deep_risk
                if (
                    sole_sl["model_id"] in ("gemini/gemini-3.5-flash", "gpt-5.6-luna")
                    and sole_tier in ("VERIFIED_FACT", "HIGH_LOGIC")
                    and not skip_deep_flash
                    and _remaining_active_stalled_at_zero(sole_idx)
                ):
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
                if sole_tier == "VERIFIED_FACT" and elapsed_t >= single_release_sec and pending_all_zero:
                    cancelled = _cancel_pending("Timeout: single 0-byte early release", allow_salvage=True)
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
                        f"[TRI-SINGLE] {slots_by_idx[sole_idx]['code']} VERIFIED_FACT sole survivor "
                        f"(remaining 0B) at t={elapsed_t:.2f}s -> early release",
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

            wait_slice = max(0.01, min(0.03, ensemble_cutoff - time.time()))
            done, _ = wait(list(pending), timeout=wait_slice, return_when=FIRST_COMPLETED)
            if not done:
                continue
            _consume_done(done)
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
            wait_slice = max(0.01, min(0.03, zero_result_stop - time.time()))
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
                    partial["search_used"] = bool(presearch_evidence)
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
    ) -> tuple[dict[str, Any] | None, str, bool]:
        """Run Eco-Smart Text-First routing (1 call standard, 2 concurrent calls risky)."""
        primary_m = prof["primary_model"]
        r_kind = _riddle_kind(risk_reason)
        if not r_kind and riddle_mode:
            rm_low = str(riddle_mode).strip().lower()
            if riddle_mode is True or rm_low in ("pun", "riddle_pun"):
                r_kind = "pun"
            elif rm_low in ("state", "riddle_state"):
                r_kind = "state"
        riddle_verifier_m = str(prof.get("riddle_verifier_model") or "")
        cipher_verifier_m = str(prof.get("cipher_verifier_model") or "")
        lyric_verifier_m = str(prof.get("lyric_verifier_model") or "")
        is_cipher_decode_risk = str(risk_reason or "").lower().startswith("cipher_decode:")
        is_lyric_pop_risk = str(risk_reason or "").lower().startswith("lyric_pop:")
        is_math_word_risk = str(risk_reason or "").lower().startswith("math_word:")
        is_deep_risk = (r_kind == "pun") or is_cipher_decode_risk or is_lyric_pop_risk
        use_riddle_verifier = (r_kind == "pun") and bool(riddle_verifier_m)
        use_cipher_verifier = (not use_riddle_verifier) and is_cipher_decode_risk and bool(cipher_verifier_m)
        use_lyric_verifier = (not use_riddle_verifier) and (not use_cipher_verifier) and is_lyric_pop_risk and bool(lyric_verifier_m)
        verifier_m = (
            riddle_verifier_m
            if use_riddle_verifier
            else (
                cipher_verifier_m
                if use_cipher_verifier
                else (
                    lyric_verifier_m
                    if use_lyric_verifier
                    else (prof.get("verifier_model") or "gemini/gemini-3.1-flash-lite")
                )
            )
        )
        hedge_m = prof.get("fast_hedge_model") or "gemini/gemini-3.1-flash-lite"
        vision_fb_m = prof.get("vision_fallback_model") or "gemini/gemini-3.1-flash-lite"
        vision_sec_fb_m = prof.get("vision_secondary_fallback_model") or "gemini/gemini-3-flash-preview"
        verifier_vis_fb = prof.get("verifier_vision_fallback") or "gemini/gemini-3.1-flash-lite"
        hedge_vis_fb = prof.get("hedge_vision_fallback") or "gemini/gemini-3.1-flash-lite"

        def _usable(mid: str) -> bool:
            in_cd, _ = is_model_in_cooldown(mid)
            return bool(mid) and not get_model_caps(mid).disabled and not in_cd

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
        primary_prof = _role_profile(primary_m, "primary_reasoning_effort", primary_tok_key, 1024 if is_deep_risk else 768)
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

        if payload_mode == "VISION":
            if is_risky:
                if not get_model_caps(primary_m).vision:
                    primary_m = vision_sec_fb_m
                    primary_prof = _role_profile(primary_m, None, "primary_max_tokens", 768)
                if not get_model_caps(verifier_m).vision:
                    verifier_m = verifier_vis_fb
                    verifier_prof = _role_profile(verifier_m, None, "verifier_max_tokens", 768)
                if not get_model_caps(hedge_m).vision:
                    hedge_m = hedge_vis_fb
                    hedge_prof = _role_profile(hedge_m, None, "hedge_max_tokens", 768)
            else:
                primary_m = vision_fb_m
                primary_prof = _role_profile(
                    primary_m,
                    "vision_fallback_reasoning_effort",
                    "vision_fallback_max_tokens",
                    768,
                )
                if verifier_m == primary_m or not get_model_caps(verifier_m).vision:
                    verifier_m = vision_sec_fb_m
                    verifier_prof = _role_profile(verifier_m, None, "verifier_max_tokens", 768)
                if hedge_m == primary_m or not get_model_caps(hedge_m).vision:
                    hedge_m = vision_sec_fb_m
                    hedge_prof = _role_profile(hedge_m, None, "hedge_max_tokens", 768)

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
            }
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
            votes_map, votes_str = _format_two_votes(p_res, v_res, p_mid=p_mid, v_mid=v_mid)
            card_opts = {**(ocr_options or {}), **(p_res.get("options") or {}), **(v_res.get("options") or {})}
            auto_scored: dict[str, dict[str, Any]] = {}
            if r_kind == "pun":
                auto_scored = _compute_auto_phonetic_pun([p_res, v_res], card_opts)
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

            if r_kind == "pun":
                p_scan = _phonetic_scan_matches_letter(p_res) or (str(p_res.get("letter") or "").strip().upper()[:1] in auto_scored)
                v_scan = _phonetic_scan_matches_letter(v_res) or (str(v_res.get("letter") or "").strip().upper()[:1] in auto_scored)
                if p_scan and not v_scan:
                    winner_role = "primary"
                    pun_match_win = True
                elif v_scan and not p_scan:
                    winner_role = "verifier"
                    pun_match_win = True
                elif p_rank != v_rank:
                    winner_role = "primary" if p_rank > v_rank else "verifier"
                    tier_override = max(p_rank, v_rank) >= 4 and min(p_rank, v_rank) <= 2
                else:
                    p_pun = _reasoning_detects_phonetic_pun(str(p_res.get("reasoning") or ""))
                    v_pun = _reasoning_detects_phonetic_pun(str(v_res.get("reasoning") or ""))
                    if p_pun and not v_pun:
                        winner_role = "primary"
                    elif v_pun and not p_pun:
                        winner_role = "verifier"
                    elif riddle_verifier_m and v_mid == riddle_verifier_m:
                        winner_role = "verifier"
                    else:
                        winner_role = prio[0] if prio else "primary"
            else:
                if p_rank > v_rank:
                    winner_role = "primary"
                    tier_override = p_rank >= 4 and v_rank <= 2
                elif v_rank > p_rank:
                    winner_role = "verifier"
                    tier_override = v_rank >= 4 and p_rank <= 2
                elif (is_lyric_pop_risk or is_cipher_decode_risk) and (
                    v_mid == "gemini/gemini-3.5-flash" or v_mid in (lyric_verifier_m, cipher_verifier_m)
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

        dual_cutoff = min(
            t_start + float(prof.get("dual_cutoff_sec", 6.6)),
            hard_deadline - float(prof.get("primary_hold_buffer_sec", PRIMARY_HOLD_BUFFER_SEC)),
        )
        zero_result_stop = min(
            t_start + float(prof.get("zero_result_deadline_sec", 7.6)),
            hard_deadline - 0.1,
        )
        hedge_at = t_start + float(prof.get("hedge_trigger_sec", 2.6))
        hedge_grace_sec = float(prof.get("hedge_grace_sec", 0.35))
        emerg_m = str(prof.get("emergency_rescue_model") or "gemini/gemini-3.5-flash")
        if payload_mode == "VISION" and not get_model_caps(emerg_m).vision:
            emerg_m = verifier_vis_fb if get_model_caps(verifier_vis_fb).vision else vision_sec_fb_m
        emerg_prof = _role_profile(
            emerg_m,
            "emergency_rescue_reasoning_effort",
            "emergency_rescue_max_tokens",
            384,
        )
        emerg_prof["read_timeout_sec"] = float(prof.get("emergency_rescue_timeout_sec", 2.4))
        early_fast_sec = float(prof.get("non_riddle_primary_fast_sec", 2.2))
        early_release_sec = float(prof.get("non_riddle_early_release_sec", 3.6))
        lyric_fast_sec = float(prof.get("lyric_primary_fast_sec", 3.0))
        lyric_cap_sec = float(prof.get("lyric_verifier_cap_sec", 6.2))
        verify_min_rem = float(prof.get("verify_min_remaining_sec", 3.0))
        hedge_launched = False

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
            print(
                f"[ECO-SMART RISKY | {payload_mode} | {risk_reason}] Concurrent: {active_p_model} + {active_v_model} "
                f"(cutoff={max(0.1, dual_cutoff - t_start):.2f}s)",
                flush=True,
            )

            p_res: dict[str, Any] | None = None
            v_res: dict[str, Any] | None = None
            risky_emerg_launched = False
            risky_emerg_at = t_start + float(prof.get("risky_emergency_rescue_sec", 5.4))
            risky_hard_stop = max(zero_result_stop, hard_deadline - 0.15)
            early_release_at: float | None = None
            early_release_decision: str = "ECO-SINGLE"
            early_release_reason: str = "Timeout: missed partner-grace"
            is_escalated_verifier = (
                use_riddle_verifier
                or use_cipher_verifier
                or use_lyric_verifier
                or (active_v_model == "gemini/gemini-3.5-flash")
            )
            partner_grace = float(
                prof.get("escalated_partner_grace_sec", 3.4)
                if is_escalated_verifier
                else prof.get("partner_grace_sec", 2.6)
            )
            if is_deep_risk:
                primary_first_cap = float(prof.get("deep_partner_cap_sec", 6.2))
                if r_kind == "pun" and "riddle_pun_partner_cap_sec" in prof:
                    primary_first_cap = min(primary_first_cap, float(prof["riddle_pun_partner_cap_sec"]))
                secondary_first_cap = float(prof.get("deep_primary_protect_cap_sec", 6.5))
            else:
                primary_first_cap = float(prof.get("risky_partner_cap_sec", 5.6))
                secondary_first_cap = float(prof.get("primary_protect_cap_sec", 5.8))

            def _drop_pending_partners(reason_msg: str, allow_salvage: bool = False) -> None:
                nonlocal p_res, v_res
                now_d = time.time()
                for fut_d, role_d in list(pending.items()):
                    if role_d == "primary":
                        mid_d, prog_d, cancel_d = active_p_model, active_p_prog, p_cancel
                    elif role_d == "verifier":
                        mid_d, prog_d, cancel_d = active_v_model, v_prog, v_cancel
                    else:
                        mid_d, prog_d, cancel_d = emerg_m, emerg_prog, e_cancel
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
                        print(
                            f"[CONCURRENT-DROP {_seat_alias(mid_d)}] {reason_msg} "
                            f"(bytes={snap_d['bytes_received']}, t={now_d - t_start:.2f}s)",
                            flush=True,
                        )
                    cancel_d.set()
                    prog_d.abort_stream()
                    fut_d.cancel()
                pending.clear()

            def _handle_risky_done(done_futs: set[Future[dict[str, Any]]]) -> tuple[dict[str, Any], str, bool] | None:
                nonlocal p_res, v_res, early_release_at, early_release_decision, early_release_reason, vision_fb_attempted, active_p_model, active_p_prog
                for fut in done_futs:
                    role = pending.pop(fut)
                    if role == "primary":
                        mid = active_p_model
                    elif role == "verifier":
                        mid = active_v_model
                    else:
                        mid = emerg_m
                    alias = _seat_alias(mid)
                    try:
                        res = fut.result()
                    except Exception as exc:
                        status = extract_status_code(exc)
                        errors.append(f"{mid}({status or type(exc).__name__}): {str(exc)[:100]}")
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
                        print(
                            f"[CONCURRENT-DROP {alias}] InvalidAnswer: missing valid letter A-D "
                            f"(t={time.time() - t_start:.2f}s)",
                            flush=True,
                        )
                        continue
                    if role == "emergency":
                        _drop_pending_partners("Emergency rescue completed", allow_salvage=False)
                        return res, "EMERGENCY-RESCUE", False
                    if r_kind == "pun":
                        _log_pun_scan(alias, res)
                    now_done = time.time()
                    primary_partner_dl = min(dual_cutoff, now_done + partner_grace, t_start + primary_first_cap)
                    secondary_protect_dl = min(dual_cutoff, t_start + secondary_first_cap)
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
                    if p_res is not None and v_res is not None:
                        _drop_pending_partners("Both partners resolved", allow_salvage=False)
                        return _resolve_authority(
                            p_res,
                            v_res,
                            False,
                            p_mid=p_res.get("model") or active_p_model,
                            v_mid=v_res.get("model") or active_v_model,
                        )
                return None

            def _maybe_launch_risky_emergency(now_t: float) -> None:
                nonlocal risky_emerg_launched
                if risky_emerg_launched or p_res is not None or v_res is not None:
                    return
                if not _usable(emerg_m) or (risky_hard_stop - now_t) < 0.8:
                    return
                both_zero_bytes = (
                    active_p_prog.snapshot()["bytes_received"] == 0
                    and v_prog.snapshot()["bytes_received"] == 0
                )
                if (now_t >= risky_emerg_at and both_zero_bytes) or (not pending):
                    risky_emerg_launched = True
                    print(
                        f"[RISKY-RESCUE] 0 votes at t={now_t - t_start:.2f}s (bytes=0/0) -> "
                        f"firing fresh emergency rescue ({emerg_m})",
                        flush=True,
                    )
                    pending[_submit(emerg_m, emerg_prof, True, emerg_prog, e_cancel)] = "emergency"

            while (pending or (not risky_emerg_launched and p_res is None and v_res is None and (risky_hard_stop - time.time()) >= 0.8)) and time.time() < dual_cutoff:
                now = time.time()
                if (
                    early_release_at is not None
                    and (p_res is not None or v_res is not None)
                    and not (p_res is not None and v_res is not None)
                    and now >= early_release_at
                ):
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
                    return survivor, early_release_decision, False
                _maybe_launch_risky_emergency(now)
                if not pending:
                    break
                cap_t = min(dual_cutoff, early_release_at) if early_release_at is not None else dual_cutoff
                if (not risky_emerg_launched) and p_res is None and v_res is None:
                    cap_t = min(cap_t, risky_emerg_at)
                wait_slice = max(0.01, min(0.03, cap_t - now))
                done, _ = wait(list(pending), timeout=wait_slice, return_when=FIRST_COMPLETED)
                if done:
                    resolved = _handle_risky_done(done)
                    if resolved is not None:
                        return resolved

            # Fix 1 (Zero-Result Cutoff Guard): if 0 models finished by dual_cutoff, wait up to zero_result_stop / risky_hard_stop
            guard_stop = risky_hard_stop if risky_emerg_launched else zero_result_stop
            if p_res is None and v_res is None and (pending or not risky_emerg_launched) and time.time() < guard_stop:
                print(
                    f"[ECO-ZERO-GUARD] 0 model selesai di {dual_cutoff - t_start:.2f}s -> "
                    f"tunggu hingga {guard_stop - t_start:.2f}s",
                    flush=True,
                )
                while p_res is None and v_res is None and time.time() < guard_stop:
                    now_z = time.time()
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
                return _resolve_authority(
                    p_res,
                    v_res,
                    False,
                    p_mid=p_res.get("model") or active_p_model,
                    v_mid=v_res.get("model") or active_v_model,
                )
            if p_res is not None:
                return p_res, "ECO-SINGLE", False
            if v_res is not None:
                return v_res, "ECO-SINGLE", False

            for snap_src, mid in (
                (active_p_prog.snapshot(), active_p_model),
                (v_prog.snapshot(), active_v_model),
                (emerg_prog.snapshot(), emerg_m),
            ):
                if snap_src["content_buf"] or snap_src["reasoning_buf"]:
                    partial = extract_partial_stream_answer(snap_src["content_buf"], snap_src["reasoning_buf"])
                    if partial is not None and partial.get("letter") in ("A", "B", "C", "D"):
                        partial["model"] = mid
                        partial["search_used"] = bool(presearch_evidence)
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
        elif _usable(hedge_m):
            hedge_launched = True
            pending_s[_submit(hedge_m, hedge_prof, True, hedge_prog, h_cancel)] = "hedge"

        hedge_res: dict[str, Any] | None = None
        hedge_release_at: float | None = None
        emergency_launched = False
        emergency_at = t_start + float(prof.get("emergency_rescue_trigger_sec", 5.0))
        branch_b_stop = min(hard_deadline - 0.15, max(zero_result_stop, hard_deadline - 0.15))
        seat_errors: dict[str, str] = {}

        def _abort_branch_b_all() -> None:
            p_cancel.set()
            h_cancel.set()
            e_cancel.set()
            primary_prog.abort_stream()
            hedge_prog.abort_stream()
            emerg_prog.abort_stream()
            for f_rem in list(pending_s.keys()):
                f_rem.cancel()

        def _branch_b_diag(role_name: str, prog_obj: CallProgress) -> str:
            b_cnt = prog_obj.snapshot()["bytes_received"]
            err_s = seat_errors.get(role_name)
            return f"bytes={b_cnt}/{err_s}" if err_s else f"bytes={b_cnt}"

        while True:
            now = time.time()
            if hedge_res is not None and hedge_release_at is not None and now >= hedge_release_at:
                _abort_branch_b_all()
                print(
                    f"[ECO-HEDGE-RELEASE] Hedge {hedge_m} selesai -> lepas cepat ({now - t_start:.2f}s)",
                    flush=True,
                )
                return hedge_res, "HEDGE-RESCUE", hedge_launched

            if now >= branch_b_stop:
                break

            if (
                not hedge_launched
                and p_fut in pending_s
                and now >= hedge_at
                and _usable(hedge_m)
                and (branch_b_stop - now) >= 0.8
            ):
                hedge_launched = True
                record_hedge(primary_m, hedge_m)
                print(
                    f"[ECO-HEDGE] {primary_m} stall at t={now - t_start:.2f}s -> launching {hedge_m} (fresh)",
                    flush=True,
                )
                pending_s[_submit(hedge_m, hedge_prof, True, hedge_prog, h_cancel)] = "hedge"

            if (
                not emergency_launched
                and hedge_res is None
                and ((now >= emergency_at) or (not pending_s))
                and _usable(emerg_m)
                and (branch_b_stop - now) >= 0.55
            ):
                emergency_launched = True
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

            next_evt = branch_b_stop
            if hedge_release_at is not None:
                next_evt = min(next_evt, hedge_release_at)
            if not hedge_launched and p_fut in pending_s:
                next_evt = min(next_evt, hedge_at)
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
                    seat_errors[role] = "InvalidAnswer"
                    b_rx = prog_r.snapshot()["bytes_received"]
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
                if tier_p in ("VERIFIED_FACT", "HIGH_LOGIC"):
                    return res, "ECO-SOLO", hedge_launched

                if hedge_res is not None and hedge_m == verifier_m:
                    return _resolve_authority(
                        res,
                        hedge_res,
                        hedge_launched,
                        p_mid=res.get("model") or primary_m,
                        v_mid=hedge_res.get("model") or hedge_m,
                    )

                rem_budget = hard_deadline - time.time()
                if rem_budget >= verify_min_rem and _usable(verifier_m) and verifier_m != primary_m:
                    print(
                        f"[ECO-ESCALATE] {primary_m}={res['letter']} ({tier_p}, sisa {rem_budget:.2f}s) -> {verifier_m}",
                        flush=True,
                    )
                    try:
                        v_res = self.client.complete_quiz(
                            model_id=verifier_m,
                            img_bytes=img_bytes if payload_mode == "VISION" else None,
                            b64_img=b64_img if payload_mode == "VISION" else None,
                            profile=verifier_prof,
                            search_mode=s_mode,
                            hard_deadline=hard_deadline,
                            fresh_connection=True,
                            mime_type=mime_type,
                            progress=verifier_prog,
                            presearch_evidence=presearch_evidence,
                            presearch_meta=presearch_meta,
                            text_prompt=text_prompt if payload_mode == "TEXT-ONLY" else None,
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
            print(
                f"[HEDGE-DROP {_seat_alias(mid_rem)}] Timeout: exceeded deadline "
                f"(bytes={snap_rem['bytes_received']}, t={now_end - t_start:.2f}s)",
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
                    partial["search_used"] = bool(presearch_evidence)
                    return partial, "STREAM-PARTIAL", hedge_launched

        return None, "PRIMARY", hedge_launched

    def solve_card_image(
        self,
        img_bytes: bytes,
        source: str = "manual",
        profile_key: str | None = None,
        search_mode: str = DEFAULT_SEARCH_MODE,
        stop_on_spectator: bool = True,
        bypass_cache: bool = False,
        mime_type: str = "image/jpeg",
        raw_card_img: Image.Image | None = None,
        force_vision: bool = False,
    ) -> tuple[dict[str, Any], int]:
        """Solve a Shopee 12.12 quiz screenshot with proactive pre-search and Zero-ERR fallback."""
        prof_key = resolve_profile_key(profile_key)
        prof = get_profile(prof_key)
        s_mode = normalize_search_mode(search_mode)

        primary_m = prof["primary_model"]
        backup_m = prof.get("backup_model") or BACKUP_MODEL

        t_start = time.time()
        raw_rgb_for_graphic: Image.Image | None = raw_card_img
        struct_q_box: tuple[int, int, int, int] | None = None
        has_graphic = False

        if run_local_ocr_guard is _DEFAULT_RUN_LOCAL_OCR_GUARD:
            ocr_src = raw_card_img
            if ocr_src is None and img_bytes:
                try:
                    with Image.open(io.BytesIO(img_bytes)) as _im:
                        ocr_src = _im.convert("RGB")
                except Exception:
                    ocr_src = None
            if ocr_src is not None:
                struct = extract_structured_card_ocr(ocr_src)
                ocr_text = struct.clean_text
                is_spectator = struct.is_spectator
                is_non_quiz = struct.is_non_quiz
                ocr_ms = struct.ocr_ms
                guard_len = len(re.sub(r"\s+", " ", ocr_text).strip())
                is_risky, risk_reason = classify_card_risk(ocr_text, structured=struct)
                ocr_question = struct.question or ""
                ocr_options = dict(struct.options or {})
                struct_q_box = struct.question_box
                raw_rgb_for_graphic = (
                    ocr_src.crop(struct.card_bbox)
                    if (struct.card_bbox is not None and ocr_src.size[1] > int(ocr_src.size[0] * 1.45))
                    else ocr_src
                )
                has_graphic = question_has_embedded_graphic(raw_rgb_for_graphic, struct_q_box)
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

        if source == "auto":
            if is_spectator and stop_on_spectator:
                print(f"[SKIP-0KUOTA] Mode Penonton terdeteksi (Guard {ocr_ms}ms)", flush=True)
                return {
                    "ignored": True,
                    "spectator": True,
                    "reason": "Mode Penonton aktif (hemat kuota)",
                    "stats": self.get_stats_snapshot(prof_key),
                }, 200
            if is_non_quiz or (has_tesseract() and guard_len < 12):
                print(f"[SKIP-0KUOTA] Layar Lobby/Non-Soal (Guard {ocr_ms}ms)", flush=True)
                return {
                    "ignored": True,
                    "spectator": False,
                    "reason": "Layar Lobby/Countdown/Transisi",
                    "stats": self.get_stats_snapshot(prof_key),
                }, 200

        cache_key = f"{prof_key}:{s_mode}:{compute_visual_cache_key(img_bytes)}"
        if source == "auto" and not bypass_cache:
            with self._cache_lock:
                cached = self._cache.get(cache_key)
                if cached and (time.time() - cached["ts"]) < CACHE_TTL_SEC:
                    total_dt = time.time() - t_start
                    print(
                        f"[CACHE {cached['lang'].upper()}] {cached['model']} (total {total_dt:.2f}d | Guard {ocr_ms}ms) "
                        f"-> {cached['answer']}",
                        flush=True,
                    )
                    return {
                        **cached["payload"],
                        "decision": "CACHE",
                        "spectator": is_spectator,
                        "ocr_ms": ocr_ms,
                        "llm_ms": 0,
                        "total_sec": round(total_dt, 2),
                        "stats": self.get_stats_snapshot(prof_key),
                    }, 200

        # Optional OCR-triggered pre-search with strict option/phrase relevance filtering
        presearch_evidence: str | None = None
        presearch_meta: dict[str, Any] | None = None
        presearch_elapsed_sec = 0.0
        if s_mode != "off" and should_presearch(ocr_text):
            gen_q, lrc_q = extract_presearch_queries(ocr_text)
            cand_opts = extract_ocr_options(ocr_text)
            if gen_q or lrc_q:
                presearch_cap_sec = min(float(WEB_SEARCH_TIMEOUT_SEC), 1.5)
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
                    presearch_evidence = str(s_res["summary"])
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

        llm_t_start = t_start + presearch_elapsed_sec
        hard_deadline = llm_t_start + float(prof["hard_deadline_sec"])

        riddle_kind = _riddle_kind(risk_reason)
        complete_ocr = bool((ocr_question or "").strip()) and all(
            bool(str((ocr_options or {}).get(k, "")).strip()) for k in ("A", "B", "C", "D")
        )
        want_text_first = (prof.get("payload_preference") == "text_first") and (not force_vision)
        if want_text_first and complete_ocr and (not has_graphic):
            payload_mode = "TEXT-ONLY"
            text_payload: str | None = build_text_quiz_user_prompt(
                ocr_question,
                ocr_options,
                evidence_text=presearch_evidence or "",
                riddle_mode=riddle_kind,
            )
            b64_img = ""
        else:
            payload_mode = "VISION"
            text_payload = None
            img_bytes = normalize_vision_jpeg(
                img_bytes,
                min_long_edge=VISION_MIN_LONG_EDGE,
                max_long_edge=VISION_MAX_LONG_EDGE,
                min_width=VISION_MIN_WIDTH,
                enhance_low_contrast=True,
            )
            b64_img = base64.b64encode(img_bytes).decode("ascii")
        t_llm_start = time.time()

        result: dict[str, Any] | None = None
        decision = "PRIMARY"
        hedge_launched = False
        errors: list[str] = []

        routing = prof.get("routing")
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
                t_start=llm_t_start,
                is_risky=is_risky,
                risk_reason=risk_reason,
                presearch_evidence=presearch_evidence,
                presearch_meta=presearch_meta,
                errors=errors,
                riddle_mode=riddle_kind,
                ocr_options=ocr_options,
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
                t_start=llm_t_start,
                presearch_evidence=presearch_evidence,
                presearch_meta=presearch_meta,
                errors=errors,
                riddle_mode=riddle_kind,
                risk_reason=risk_reason,
                ocr_options=ocr_options,
            )
        else:
            raise ValueError(f"Routing profil tidak didukung: {routing!r}")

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
        )

        question = result.get("question") or ocr_question or ""
        options = result.get("options") or ocr_options or {}
        domain = result.get("domain") or "-"
        qtype = str(result.get("question_type") or "").strip().upper()
        has_alt = bool(result.get("has_alt_interpretation", False))
        raw_alt = str(result.get("alt_letter") or "").strip().upper()[:1]
        sec_letter = str(result.get("secondary_letter") or "").strip().upper()[:1]
        reasoning = result.get("reasoning") or ""
        letter = result["letter"]
        body = result.get("text") or ""
        if letter in options and not body:
            body = options[letter]
        full_ans = f"{letter}. {body}" if (letter and body) else (result.get("answer") or letter)

        tier_name = result.get("confidence_tier") or "HIGH_LOGIC"
        winning_model = str(result.get("model") or primary_m)
        rescue_short = get_model_spec(result.get("model") or backup_m)["short"]
        flagship_models = set(prof.get("flagship_models") or (primary_m,))
        is_primary_auth = (winning_model == primary_m) or (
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
            search_used=bool(result.get("search_used")),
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
        )
        lang = detect_lang_profile(f"{question} {format_options_line(options)}")
        tts_lang = detect_tts_lang(body, lang)
        total_dt = time.time() - t_start
        llm_ms = int((time.time() - t_llm_start) * 1000)

        payload_out = {
            "answer": full_ans,
            "letter": letter,
            "text": body,
            "question": question,
            "options": options,
            "domain": domain,
            "question_type": qtype,
            "has_alt_interpretation": has_alt,
            "alt_letter": final_alt,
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
            "payload_mode": payload_mode,
            "ocr_ms": ocr_ms,
            "llm_ms": llm_ms,
            "total_sec": round(total_dt, 2),
        }

        if decision not in ("STREAM-PARTIAL", "LOW-CONF-FALLBACK"):
            with self._cache_lock:
                self._cache[cache_key] = {
                    "answer": full_ans,
                    "lang": lang,
                    "model": payload_out["model"],
                    "payload": payload_out,
                    "ts": time.time(),
                }

        web_tag = " + WebSearch" if result.get("search_used") else ""
        if result.get("search_used"):
            print(
                f"[SEARCH] q='{(result.get('search_query') or '')[:80]}' "
                f"win={result.get('search_provider') or 'none'} {int(result.get('search_ms', 0))}ms "
                f"diag=[{result.get('search_diag') or '-'}]",
                flush=True,
            )
        ocr_tag = " + OCR-Fallback" if result.get("ocr_fallback") else ""
        votes_tag = f" | votes={payload_out['votes_str']}" if payload_out["votes_str"] else ""
        alt_tag = f" | Alt: {final_alt}" if final_alt else ""
        check_tag = f" [PERLU CEK{alt_tag}]" if needs_check else ""
        type_tag = f" type={qtype}" if qtype else ""
        print(
            f"[{decision} | {payload_mode} | Conf {conf_pct}% ({conf_detail}) | {lang.upper()}->TTS:{tts_lang.upper()}]{check_tag} "
            f"{result['model']} (total {total_dt:.2f}d | Guard {ocr_ms}ms + LLM {llm_ms}ms | think={payload_out['thoughts']}{type_tag}{web_tag}{ocr_tag}{votes_tag})\n"
            f"  Q ({domain}): {question or '(tidak terekstrak)'}\n"
            f"  Opsi: {format_options_line(options)}\n"
            f"  Alasan: {reasoning or '-'}\n"
            f"  -> JAWABAN: {full_ans}",
            flush=True,
        )

        return {
            **payload_out,
            "stats": self.get_stats_snapshot(prof_key),
            "balance": self.client.get_cached_balance(),
        }, 200
