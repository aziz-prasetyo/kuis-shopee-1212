"""Zero-leakage cache-stable prompts, OpenAI function tool schema, and JSON schemas."""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

CONFIDENCE_TIERS = [
    "VERIFIED_FACT",
    "HIGH_LOGIC",
    "MODERATE_UNCERTAIN",
    "LOW_GUESS",
]

TIER_SCORE_MAP: dict[str, int] = {
    "VERIFIED_FACT": 96,
    "HIGH_LOGIC": 89,
    "MODERATE_UNCERTAIN": 72,
    "LOW_GUESS": 55,
}

DOMAIN_ENUM = [
    "ARTS_POP_CULTURE",
    "LANGUAGE_COMMUNICATION",
    "SCIENCE_TECH",
    "GEOGRAPHY_HISTORY_CULTURE",
    "LOGIC_NUMERICAL_REASONING",
]

QUESTION_TYPE_ENUM = [
    "FACTUAL",
    "MATH_LOGIC",
    "DEDUCTIVE_LOGIC",
    "LANGUAGE_CIPHER",
    "PUN_JOKE_AMBIGUOUS",
    "LYRIC_POP_CULTURE",
]

PUNCHLINE_TYPE_ENUM = [
    "SYLLABLE_SYNONYM_PUN",
    "LITERALIZED_COMPONENT",
    "DOUBLE_MEANING",
    "PHONETIC_PUN",
    "LITERAL_OR_METAPHOR",
]

QUIZ_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "letter": {"type": "string", "enum": ["A", "B", "C", "D"]},
        "reason": {"type": "string"},
        "answer": {"type": "string"},
        "tier": {"type": "string", "enum": CONFIDENCE_TIERS},
        "domain": {"type": "string", "enum": DOMAIN_ENUM},
        "question_type": {"type": "string", "enum": QUESTION_TYPE_ENUM},
        "has_alt_interpretation": {"type": "boolean"},
        "alt_letter": {"type": "string", "enum": ["", "A", "B", "C", "D"]},
        "backup_letter": {"type": "string", "enum": ["", "A", "B", "C", "D"]},
        "backup_reason": {"type": "string"},
    },
    "required": [
        "letter",
        "reason",
        "answer",
        "tier",
        "domain",
        "question_type",
        "has_alt_interpretation",
        "alt_letter",
        "backup_letter",
        "backup_reason",
    ],
    "additionalProperties": False,
}

RESPONSE_FORMAT_JSON_SCHEMA: dict[str, Any] = {
    "type": "json_schema",
    "json_schema": {
        "name": "quiz_solution",
        "strict": True,
        "schema": QUIZ_JSON_SCHEMA,
    },
}

RESPONSE_FORMAT_JSON_OBJECT: dict[str, Any] = {"type": "json_object"}

PRESOLVE_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "canonical_answer": {"type": "string"},
        "aliases": {"type": "array", "items": {"type": "string"}},
        "reasoning": {"type": "string"},
        "confidence_tier": {"type": "string", "enum": CONFIDENCE_TIERS},
        "question_type": {"type": "string", "enum": QUESTION_TYPE_ENUM},
        "option_dependent": {"type": "boolean"},
        "en_idioms": {"type": "array", "items": {"type": "string"}},
        "visual_cue": {"type": "string"},
    },
    "required": [
        "canonical_answer",
        "aliases",
        "reasoning",
        "confidence_tier",
        "question_type",
        "option_dependent",
        "en_idioms",
    ],
    "additionalProperties": False,
}

RESPONSE_FORMAT_PRESOLVE_JSON_SCHEMA: dict[str, Any] = {
    "type": "json_schema",
    "json_schema": {
        "name": "quiz_presolve",
        "strict": True,
        "schema": PRESOLVE_JSON_SCHEMA,
    },
}

WORDPLAY_SEEDS_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "trait_id_synonyms": {"type": "array", "items": {"type": "string"}},
        "slang_roots": {"type": "array", "items": {"type": "string"}},
        "syllable_puns": {"type": "array", "items": {"type": "string"}},
        "literal_traits": {"type": "array", "items": {"type": "string"}},
        "en_idioms": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["slang_roots", "syllable_puns", "literal_traits", "en_idioms"],
    "additionalProperties": False,
}

RESPONSE_FORMAT_WORDPLAY_SEEDS_JSON_SCHEMA: dict[str, Any] = {
    "type": "json_schema",
    "json_schema": {
        "name": "wordplay_seeds",
        "strict": True,
        "schema": WORDPLAY_SEEDS_JSON_SCHEMA,
    },
}

WEB_SEARCH_TOOL: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "web_search",
        "description": (
            "Search the web for quick factual verification of uncertain song lyrics, "
            "pop culture, recent events, or obscure trivia. Do NOT call for math, "
            "logic riddles, wordplay, or standard textbook facts."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Concise search query (keywords, title, or quoted lyric).",
                }
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
}

USER_VISION_PROMPT = (
    "Read the question and options A-D carefully, compute/verify mentally, "
    "then output compact Letter-First JSON with 'reason' written in the exact language of the question (max 12 words) "
    "(letter, answer, tier, reason, domain, question_type, has_alt_interpretation, alt_letter, backup_letter, backup_reason) "
    "without copying the question/options."
)

RIDDLE_STATE_USER_ADDENDUM = (
    "[Direct Physical-State Note: Evaluate the current physical state first when no follow-up duration is stated; "
    "if another option assumes a continuing/depleted state, "
    "set question_type='PUN_JOKE_AMBIGUOUS' and put the alternative letter in alt_letter with has_alt_interpretation=true.]"
)

RIDDLE_PUN_USER_ADDENDUM = (
    "[Bilingual Pun & Action Audit A-D (think <=75 words):]\n"
    "1) Emit FIRST: letter, confidence_tier, reason (<=12 words in the question language) as fast as possible.\n"
    "2) Check 3 real pun mechanisms (NEVER copy Indonesian options into idioms & NEVER invent fake puns): "
    "(a) Forward EN idiom ~ ID option; (b) Reverse 'a '/'an '+EN option ~ ID trait synonym; "
    "(c) _CHECK_ACTION_PUN: 1-hop sound-alike pun from an everyday Indonesian action/attribute phrase ~ options A-D.\n"
    "3) Fill compactly: letter, tier, reason, id_syn (<=3 trait synonyms), idioms (<=3 pure EN idioms), "
    "en_opts (brief English A-D), pun_dir (forward|reverse|action_pun|double|literal), "
    "is_literal_metaphor, punchline_strength (EXACT_CLASSIC_PUN|PLAUSIBLE_PUN|STRETCHED_OR_LITERAL), "
    "question_type='PUN_JOKE_AMBIGUOUS', backup_letter (!=letter), backup_reason (<=10 words)."
)

RIDDLE_JOKE_USER_ADDENDUM = (
    "[Bilingual Joke & Action Audit A-D (think <=75 words):]\n"
    "1) Emit FIRST: letter, confidence_tier, reason (<=12 words in the question language).\n"
    "2) Test pronunciation aloud in BOTH directions (EN idiom ~ ID option, AND 'a '/'an '+EN option ~ ID trait synonym), "
    "_CHECK_ACTION_PUN (sound-alike pun from an everyday ID action/attribute phrase ~ option), plus double meaning/literalized components; NEVER invent fake puns.\n"
    "3) Fill compactly: letter, tier, reason, id_syn (<=3 trait synonyms), idioms (<=3 pure EN idioms), "
    "en_opts (brief English A-D), pun_dir (forward|reverse|action_pun|double|literal), "
    "is_literal_metaphor, punchline_strength (EXACT_CLASSIC_PUN|PLAUSIBLE_PUN|STRETCHED_OR_LITERAL), "
    "question_type='PUN_JOKE_AMBIGUOUS', backup_letter (!=letter), backup_reason (<=10 words)."
)

EMOJI_VISUAL_ADDENDUM = (
    "[Emoji/Visual Riddle Rule]: Read ALL emojis carefully left to right (object icons, expressions, actions, background, place); "
    "assemble the visual meaning or plot that forms, then map it to the best-fitting title/term among options A-D without random guessing."
)

LYRIC_TRANSLATION_ADDENDUM = (
    "[Anti-Hallucination Lyric-Translation Protocol]: 1) Translate the lyric quote back mentally to its original Indonesian/English text "
    "(test literal and poetic equivalents); 2) Match ONLY against real hit songs owned by each option A-D. NEVER invent fictional song titles; "
    "3) Verify the exact singer-and-title pairing before choosing, and fill backup_letter + backup_reason if still unsure."
)

STRING_COUNT_PUZZLE_ADDENDUM = (
    "[Character/Letter Counting Rule]: Spell out exactly every requested target letter or character from the original "
    "question text (respect standard spelling and uppercase/lowercase distinctions when stated), count them one by one "
    "exactly in 'reasoning' before choosing A-D."
)

TRICK_LOGIC_ADDENDUM = (
    "[Strict Premise-Logic Rule]: Evaluate the physical/biological condition or exact positional order at the moment "
    "stated in the question as-is; reject habitual assumptions when the premise gives a firm boundary."
)

EXCLUSION_ADDENDUM = (
    "[Exclusion / Odd-One-Out Verification]: Check EVERY option A, B, C, D explicitly before selecting the ONE exception: "
    "(1) confirm whether 3 options are exact real members of the category and 1 is fabricated, slightly misspelled (1-2 altered letters), or from a different category; "
    "(2) if the stem looks playful/incongruous, find the shared literal or ID/EN double-meaning trait held by 3 options and pick the 1 lacking it; "
    "(3) STRICT NEGATION GUARD: your letter must be the ONE option that does NOT belong, never one of the 3 valid items. "
    "Keep the audit inside the first 'reason' sentence (letter, reason first)."
)

NICHE_TRIVIA_ADDENDUM = (
    "[Specific/Local Fact Rule]: Prefer verification from [WEB_CONTEXT] / [EXTERNAL VERIFICATION EVIDENCE] when available. "
    "If no convincing external evidence exists or you are unsure, do NOT pick VERIFIED_FACT; set confidence_tier="
    "'MODERATE_UNCERTAIN' or 'LOW_GUESS', has_alt_interpretation=true, and fill 'backup_letter' (!= letter)."
)

NICHE_TRIVIA_OFFLINE_NOTE = (
    " Because web search is off (offline mode), stay low-calibration (MODERATE_UNCERTAIN/LOW_GUESS) "
    "unless the specific local fact is 100% certain, and fill 'backup_letter'."
)


def _normalize_riddle_mode(riddle_mode: str | bool | None) -> str:
    """Normalize riddle_mode flag/tag into 'pun', 'joke', 'state', or ''."""
    if riddle_mode is True:
        return "pun"
    if not riddle_mode:
        return ""
    raw = str(riddle_mode).strip().lower()
    if raw in ("joke", "riddle_joke") or raw.startswith("riddle_joke:"):
        return "joke"
    if raw in ("pun", "riddle_pun") or raw.startswith("riddle_pun:") or raw == "riddle" or raw.startswith("riddle:"):
        return "pun"
    if raw in ("state", "riddle_state") or raw.startswith("riddle_state:"):
        return "state"
    return ""


def _normalize_archetype_kind(riddle_mode: str | bool = "", archetype_tag: str = "") -> str:
    """Normalize zero-leakage structural archetype tag into concise addendum category."""
    for src in (archetype_tag, riddle_mode):
        raw = str(src or "").strip().lower()
        if not raw or raw in ("true", "false"):
            continue
        if raw.startswith("string_count_puzzle:") or raw == "string_count_puzzle":
            return "string_count"
        if raw.startswith("emoji_visual_puzzle:") or raw == "emoji_visual_puzzle":
            return "emoji_visual"
        if raw.startswith("lyric_translation:") or raw == "lyric_translation":
            return "lyric_translation"
        if raw.startswith("trick_logic:") or raw == "trick_logic":
            return "trick_logic"
        if raw.startswith(("niche_local_trivia:", "current_promo_trivia:")) or raw in ("niche_local_trivia", "current_promo_trivia"):
            return "niche_trivia"
        if raw.startswith("exclusion_odd_one_out:") or raw == "exclusion_odd_one_out":
            return "exclusion"
    return ""


def _append_archetype_addenda(
    parts: list[str],
    *,
    riddle_mode: str | bool = "",
    archetype_tag: str = "",
    wordplay_seeds: dict[str, Any] | str | None = None,
    has_evidence: bool = False,
    search_mode: str = "auto",
) -> None:
    """Append compact riddle and structural archetype verification addenda uniformly."""
    r_kind = _normalize_riddle_mode(riddle_mode)
    seeds_line = format_wordplay_seeds_line(wordplay_seeds) if r_kind in ("joke", "pun") else ""
    if seeds_line:
        parts.append(seeds_line)
    if r_kind == "pun":
        parts.append(RIDDLE_PUN_USER_ADDENDUM)
    elif r_kind == "joke":
        parts.append(RIDDLE_JOKE_USER_ADDENDUM)
    elif r_kind == "state":
        parts.append(RIDDLE_STATE_USER_ADDENDUM)

    arch = _normalize_archetype_kind(riddle_mode, archetype_tag)
    if arch == "emoji_visual":
        parts.append(EMOJI_VISUAL_ADDENDUM)
    elif arch == "lyric_translation":
        parts.append(LYRIC_TRANSLATION_ADDENDUM)
    elif arch == "string_count":
        parts.append(STRING_COUNT_PUZZLE_ADDENDUM)
    elif arch == "trick_logic":
        parts.append(TRICK_LOGIC_ADDENDUM)
    elif arch == "niche_trivia":
        note = NICHE_TRIVIA_ADDENDUM + (
            NICHE_TRIVIA_OFFLINE_NOTE if (search_mode == "off" and not has_evidence) else ""
        )
        parts.append(note)
    elif arch == "exclusion":
        parts.append(EXCLUSION_ADDENDUM)

_SEARCH_POLICY_RULES: dict[str, str] = {
    "auto": (
        "6. GROUNDED EVIDENCE USE: Keep internal thinking brief (target under ~250 tokens) and avoid long self-debates. "
        "Whenever [WEB_CONTEXT] or [EXTERNAL VERIFICATION EVIDENCE] is supplied, verify facts strictly from those snippets "
        "(and always write your 'reason' in the exact language of the question (Indonesian for Indonesian questions; English only if the question itself is English), even when snippets are in the other language)."
    ),
    "always": (
        "6. GROUNDED VERIFICATION: Keep internal thinking brief (under ~250 tokens). Verify factual trivia, lyrics, names, or dates "
        "strictly from supplied [WEB_CONTEXT] / [EXTERNAL VERIFICATION EVIDENCE], and write 'reason' in the exact language of the question (6-14 words)."
    ),
    "off": (
        "6. NO EXTERNAL SEARCH: Keep internal thinking brief (under ~250 tokens) and solve directly from visual/text "
        "grounding and internal knowledge without external search."
    ),
}


def format_wordplay_seeds_line(wordplay_seeds: dict[str, Any] | str | None) -> str:
    """Format cached Phase-1 wordplay cues as a single compact [WORDPLAY_SEEDS] prompt line."""
    if not wordplay_seeds:
        return ""
    if isinstance(wordplay_seeds, str):
        s = " ".join(wordplay_seeds.split()).strip()
        return f"[WORDPLAY_SEEDS] {s}" if s else ""
    if not isinstance(wordplay_seeds, dict):
        return ""
    parts: list[str] = []
    syns = [
        str(x).strip()
        for x in (wordplay_seeds.get("slang_roots") or wordplay_seeds.get("slang_synonyms") or [])
        if str(x or "").strip()
    ][:6]
    splits = [
        str(x).strip()
        for x in (wordplay_seeds.get("syllable_puns") or wordplay_seeds.get("syllable_splits") or [])
        if str(x or "").strip()
    ][:5]
    lits = [str(x).strip() for x in (wordplay_seeds.get("literal_traits") or []) if str(x or "").strip()][:3]
    idioms = [str(x).strip() for x in (wordplay_seeds.get("en_idioms") or []) if str(x or "").strip()][:3]
    if syns:
        parts.append("syn=" + ", ".join(syns))
    if splits:
        parts.append("splits=" + ", ".join(splits))
    if lits:
        parts.append("literal=" + ", ".join(lits))
    if idioms:
        parts.append("en=" + ", ".join(idioms))
    return ("[WORDPLAY_SEEDS] " + " | ".join(parts)) if parts else ""


MATH_ORDER_NOTE = (
    "[Math order]: compute first - emit 'reason' BEFORE 'letter' so the arithmetic finishes before the option "
    "letter is chosen. Return ONLY a valid JSON object starting with { and ending with }, NEVER a JSON array. Compute in one direct clean pass (multiplication/division before addition/subtraction; "
    "parse relative phrases literally) without rambling or self-contradicting, and end 'reason' with the concise "
    "final assembled answer/code (e.g. '... -> hasil akhir: <value>') before emitting 'letter'. "
    "Indonesian relative phrases '<turun/kurang/naik/tambah> X dari <ekspresi>': evaluate <ekspresi> FIRST "
    "(multiplication/division before addition/subtraction), then apply -X or +X. "
    "NEVER add fallback disclaimers like 'atau <other value> sesuai opsi X' after finishing the calculation."
)

USER_VISION_MATH_PROMPT = (
    "Read every operator (÷, ×, +, -, /, :) and number directly from the image, compute step-by-step in ONE short "
    "sentence in the question's language inside 'reason' BEFORE emitting 'letter', and end 'reason' with the final "
    "assembled answer/code (e.g. '... -> hasil akhir: <value>'). Then emit the exact matching 'letter'. "
    "Keys in exact order: (reason, letter, answer, tier, domain, question_type, has_alt_interpretation, alt_letter, backup_letter, backup_reason) "
    "without copying the question/options. NEVER add fallback disclaimers like 'atau <other value> sesuai opsi X'. "
    'Return ONLY a valid JSON object starting with { and ending with }, NEVER a JSON array: '
    '{"reason": "<langkah hitung ringkas -> hasil akhir: X>", "letter": "A", "tier": "HIGH_LOGIC", "question_type": "MATH_LOGIC"}'
)


def _is_math_prompt(question: str, archetype_tag: str = "") -> bool:
    """True when a question/archetype is arithmetic (digits with operators or math_word risk)."""
    if str(archetype_tag or "").lower().startswith("math_word:"):
        return True
    flat = re.sub(r"\s+", " ", question or "")
    return bool(re.search(r"\d\s*(?:\+|-|×|÷|/|x|=)\s*\d", flat, re.I))


def build_vision_user_prompt(
    evidence_text: str = "",
    riddle_mode: str | bool = "",
    wordplay_seeds: dict[str, Any] | str | None = None,
    archetype_tag: str = "",
    search_mode: str = "auto",
) -> str:
    """Build Turn-1 Vision user prompt, optionally grounded with external evidence or archetype cues."""
    r_kind = _normalize_riddle_mode(riddle_mode)
    base = (
        "Read the question + A-D in the image and fill the JSON per protocol directly."
        if r_kind == "joke"
        else USER_VISION_MATH_PROMPT
        if _is_math_prompt("", archetype_tag)
        else USER_VISION_PROMPT
    )
    ev = (evidence_text or "").strip()
    parts = [base]
    if ev:
        parts.append(
            f"[EXTERNAL VERIFICATION EVIDENCE]\n{ev}\n\n"
            "Use the evidence above to strictly verify song titles, artists, or facts; never invent anything."
        )
    _append_archetype_addenda(
        parts,
        riddle_mode=riddle_mode,
        archetype_tag=archetype_tag,
        wordplay_seeds=wordplay_seeds,
        has_evidence=bool(ev),
        search_mode=search_mode,
    )
    if _is_math_prompt("", archetype_tag):
        parts.append(MATH_ORDER_NOTE)
    return "\n\n".join(parts)


def build_text_quiz_user_prompt(
    question: str,
    options: dict[str, str],
    evidence_text: str = "",
    riddle_mode: str | bool = "",
    wordplay_seeds: dict[str, Any] | str | None = None,
    archetype_tag: str = "",
    search_mode: str = "auto",
) -> str:
    """Build compact Text-First user message (~70 tokens) reusing the static Reason-First system prompt."""
    base = (
        f"Question: {(question or '').strip()}\n"
        f"A. {str(options.get('A', '') or '').strip()}\n"
        f"B. {str(options.get('B', '') or '').strip()}\n"
        f"C. {str(options.get('C', '') or '').strip()}\n"
        f"D. {str(options.get('D', '') or '').strip()}"
    )
    parts = [base]
    ev = (evidence_text or "").strip()
    if ev:
        parts.append(
            f"[EXTERNAL VERIFICATION EVIDENCE]\n{ev}\n\n"
            "Use the evidence above to strictly verify song titles, artists, or facts; never invent anything."
        )
    _append_archetype_addenda(
        parts,
        riddle_mode=riddle_mode,
        archetype_tag=archetype_tag,
        wordplay_seeds=wordplay_seeds,
        has_evidence=bool(ev),
        search_mode=search_mode,
    )
    if _is_math_prompt(question, archetype_tag):
        parts.append(MATH_ORDER_NOTE)
    return "\n\n".join(parts)


def build_ocr_fallback_user_prompt(
    ocr_text: str,
    evidence_text: str = "",
    riddle_mode: str | bool = "",
    wordplay_seeds: dict[str, Any] | str | None = None,
    archetype_tag: str = "",
    search_mode: str = "auto",
) -> str:
    """Build user prompt when falling back from multimodal vision to OCR text."""
    r_kind = _normalize_riddle_mode(riddle_mode)
    clean_text = (ocr_text or "").strip() or "(empty OCR text)"
    ev = (evidence_text or "").strip()
    word_lim = "max 12 words"
    if r_kind == "joke":
        parts = [f"Quiz OCR text:\n```\n{clean_text}\n```"]
    else:
        parts = [
            "OCR text from the quiz card:\n"
            f"```\n{clean_text}\n```\n\n"
            f"Read the question and options A-D from that OCR text, verify calculations/rules quickly, "
            f"then output compact Letter-First JSON ('reason' in concise English {word_lim}) "
            "(letter, answer, tier, reason, domain, question_type, has_alt_interpretation, alt_letter, backup_letter, backup_reason) "
            "without copying the question or option list."
        ]
    if ev:
        parts.append(
            f"[EXTERNAL VERIFICATION EVIDENCE]\n{ev}\n\n"
            "Use the evidence above to strictly verify song titles, artists, or facts; never invent anything."
        )
    _append_archetype_addenda(
        parts,
        riddle_mode=riddle_mode,
        archetype_tag=archetype_tag,
        wordplay_seeds=wordplay_seeds,
        has_evidence=bool(ev),
        search_mode=search_mode,
    )
    return "\n\n".join(parts)


@lru_cache(maxsize=8)
def build_riddle_lateral_system_prompt(
    json_mode: bool = True,
    ocr_text_mode: bool = False,
) -> str:
    """Build ultra-compact (<180 tokens) lateral joke system prompt capping thinking <=80 words."""
    del ocr_text_mode
    if not json_mode:
        return "Indonesian lateral-joke solver. Think <=80 bullet words, output: LETTER. OPTION TEXT."
    return (
        "Indonesian Shopee-quiz bidirectional lateral-joke solver (plesetan bunyi / tebak-tebakan receh). "
        "4-WAY CHECK A-D (Indonesian links FIRST: ID slang/prefix puns, 1-consonant swaps; EN homonyms secondary): (1) phonetic scan: test each option for a genuine 1-consonant/1-syllable mutation of core-keyword words (sports/food/objects/places; forward EN idiom, reverse EN option, or _CHECK_ACTION_PUN everyday action phrases); NEVER invent sound-alikes without real phonetic overlap; "
        "(2) homonym/double-meaning scan ID<->EN linking 3 options or 1 option to the clue; (3) shared-trait vs outlier comparison across A-D; (4) impossible-premise check ('None'/'Tidak ada' may be the punchline). NOT serious metaphors.\n"
        "ANTI-FABRICATION RULE: Check all 4 options aloud carefully; NEVER invent or force fake puns and NEVER copy raw Indonesian option words into 'idioms'.\n"
        "Think <=65 bullet words. Emit ONLY valid Letter+Reason-First JSON in this exact compact order:\n"
        '{"letter":"A|B|C|D",'
        '"reason":"<1 concrete sentence in the question language, 6-14 words: explain the pun sound/fact/logic; NO generic phrases>",'
        '"tier":"HIGH_LOGIC|MODERATE_UNCERTAIN|LOW_GUESS",'
        '"answer":"<exact option text>",'
        '"id_syn":["<=3 ID synonyms of core trait>"],'
        '"idioms":["<=3 pure EN idioms/phrases, NEVER raw ID options>"],'
        '"en_opts":{"A":"<en>","B":"<en>","C":"<en>","D":"<en>"},'
        '"pun_dir":"forward|reverse|action_pun|double|literal",'
        '"pun_hits":{"<letter>":"<detected phonetic/action pun>"},'
        '"is_literal_metaphor":false,'
        '"punchline_strength":"EXACT_CLASSIC_PUN|PLAUSIBLE_PUN|STRETCHED_OR_LITERAL",'
        '"punchline_type":"SYLLABLE_SYNONYM_PUN|LITERALIZED_COMPONENT|DOUBLE_MEANING|PHONETIC_PUN|LITERAL_OR_METAPHOR",'
        '"question_type":"PUN_JOKE_AMBIGUOUS",'
        '"has_alt_interpretation":true,"alt_letter":"<competing letter or empty>",'
        '"backup_letter":"<second strongest option A-D != letter>",'
        '"backup_reason":"<1 natural sentence in the question language <=10 words>"}'
    )


def build_phonetic_scout_prompt(question_text: str) -> str:
    """Build ultra-fast non-thinking scout prompt returning idioms & slang for the core trait."""
    q_clean = (question_text or "").strip()
    return (
        f"Question: {q_clean}\n"
        "Extract 4-6 English idioms/expressions and Indonesian slang synonyms for the question key trait/action (do NOT guess the answer). "
        'Output ONLY JSON: {"idioms":["..."],"slang":["..."]}'
    )


@lru_cache(maxsize=4)
def build_wordplay_seeds_system_prompt() -> str:
    """Build ultra-fast non-thinking Phase-1 linguistic cue extraction prompt (never guesses answer)."""
    return (
        "Extract compact Indonesian/English wordplay cues for the question key predicate/trait. "
        "Prioritize Indonesian slang/colloquialisms, syllable-prefix pickup-line puns (an option name forming the prefix of a common Indonesian verb/phrase), and 1-consonant Indonesian phonetic swaps FIRST; treat English homonyms/idioms only as secondary checks. "
        "NEVER guess any quiz answer. Output ONLY valid JSON:\n"
        '{"trait_id_synonyms":["<4-6 common Indonesian synonyms for the core trait>"],'
        '"slang_roots":["<4-6 everyday Indonesian colloquial/gaul synonyms, 2-syllable clipped slang roots, & -in/nge- verbs>"],'
        '"syllable_puns":["<4-5 phonetic splits or 2-word everyday Indonesian action phrases from those roots>"],'
        '"literal_traits":["<2-3 literalized physical twists of the superlative/trait>"],'
        '"en_idioms":["<2-3 pure English idioms if pun else []>"]}'
    )


def build_wordplay_seeds_user_prompt(
    question_text: str,
    riddle_mode: str | bool = "joke",
) -> str:
    """Build compact Phase-1 linguistic seed user prompt without guessing an option."""
    r_kind = _normalize_riddle_mode(riddle_mode)
    q_clean = (question_text or "").strip()
    en_note = (
        "Fill en_idioms with 2-3 concise English idioms/translations."
        if r_kind == "pun"
        else "Fill en_idioms when relevant, or []."
    )
    return f"Question: {q_clean}\nExtract the key predicate/trait keyword block into JSON (do not guess the answer). {en_note}"


@lru_cache(maxsize=16)
def build_system_prompt(
    search_mode: str = "auto",
    json_mode: bool = True,
    ocr_text_mode: bool = False,
    math_reason_first: bool = False,
) -> str:
    """Build a static, byte-identical zero-leakage system instruction for prompt caching."""
    mode = (search_mode or "auto").strip().lower()
    search_rule = _SEARCH_POLICY_RULES.get(mode, _SEARCH_POLICY_RULES["auto"])

    grounding_src = (
        "an OCR transcript extracted from a live quiz card screenshot"
        if ocr_text_mode
        else "a live quiz card screenshot"
    )

    if math_reason_first and json_mode:
        output_rule = (
            "5. REASON-FIRST COMPACT JSON (NO QUESTION/OPTIONS COPY): Emit 'reason' FIRST (1 concise calculation sentence in the exact language of the question, ending with the final assembled value, e.g. '... -> hasil akhir: <value>'; Return ONLY a valid JSON object starting with { and ending with }, NEVER a JSON array; "
            "NEVER add fallback disclaimers like 'atau <other value> sesuai opsi X'). Keys in exact order: "
            '{"reason": "<langkah hitung ringkas -> hasil akhir: X>", '
            '"letter": "A|B|C|D", '
            '"answer": "<exact option text>", '
            f'"tier": "{"|".join(CONFIDENCE_TIERS)}", '
            f'"domain": "{"|".join(DOMAIN_ENUM)}", '
            f'"question_type": "{"|".join(QUESTION_TYPE_ENUM)}", "has_alt_interpretation": false, "alt_letter": "", '
            '"backup_letter": "<strongest backup != letter if unsure, else empty>", '
            '"backup_reason": "<=10 words in the question language or empty>"}. '
            "Return ONLY valid JSON without markdown fences."
        )
        return (
            f"Expert factual multiple-choice quiz solver analyzing {grounding_src} (ID/EN). Follow 6 rules:\n"
            "1. VISUAL GROUNDING: Read question and options A-D silently (including faded spectator options). Ignore countdown timer, "
            "'Detik Tersisa', 'Hanya pemain aktif yang bisa menjawab', player/coin counts, and chat. Match exact row letter A-D.\n"
            "2. PRECISION, LOGIC & PUNS: Read digits, currency, units, negations ('BUKAN','KECUALI','TIDAK','NOT','EXCEPT'), and endpoint rules exactly. "
            "For math word problems (intervals, spacing, endpoints, discounts, 2-variable systems), compute formula (intervals=length/step; inclusive=intervals+1) before choosing A-D. "
            "For objective math/logic/science/trick-premise questions, set question_type='DEDUCTIVE_LOGIC', 'MATH_LOGIC', or 'FACTUAL' (NEVER 'PUN_JOKE_AMBIGUOUS'). "
            "For humor/personification/state riddles with competing pun vs literal readings, test A-D for EN-ID phonetic puns, set question_type='PUN_JOKE_AMBIGUOUS', "
            "has_alt_interpretation=true, put runner-up in alt_letter, and prefer a valid pun over a literal metaphor.\n"
            "3. NEAR-MISS & CIPHERS: Compare near-miss options word-by-word; never pick solely on surface word overlap. Apply cipher/substitution inverse rules uniformly to EVERY word.\n"
            "4. ANTI-HALLUCINATION: Keep internal reasoning concise. Never invent titles/facts; ground in [EXTERNAL VERIFICATION EVIDENCE] if present. "
            "For songs/lyrics/pop-culture, set question_type='LYRIC_POP_CULTURE' and use VERIFIED_FACT only if 100% certain; otherwise use MODERATE_UNCERTAIN/LOW_GUESS, "
            "backup_letter (!=letter), and 'Not sure / needs a screen check'.\n"
            f"{output_rule}\n"
            f"{search_rule}"
        )

    output_rule = (
        "5. LETTER+REASON-FIRST COMPACT JSON (NO QUESTION/OPTIONS COPY): Emit 'letter' and 'reason' FIRST "
        "(1 crisp, concrete sentence in the exact language of the question (Indonesian for Indonesian questions) of 6-14 words naming the exact fact, formula, cipher rule, or wordplay; "
        "NEVER use generic boilerplate like 'directly matches the question clue'). Keys in exact order: "
        '{"letter": "A|B|C|D", '
        '"reason": "<1 concrete sentence in the question language, 6-14 words>", '
        '"answer": "<exact option text>", '
        f'"tier": "{"|".join(CONFIDENCE_TIERS)}", '
        f'"domain": "{"|".join(DOMAIN_ENUM)}", '
        f'"question_type": "{"|".join(QUESTION_TYPE_ENUM)}", "has_alt_interpretation": false, "alt_letter": "", '
        '"backup_letter": "<strongest backup != letter if unsure, else empty>", '
        '"backup_reason": "<=10 words in the question language or empty>"}. '
        "Return ONLY valid JSON without markdown fences."
        if json_mode
        else "5. COMPACT OUTPUT: Output STRICTLY one line: LETTER. EXACT OPTION TEXT."
    )

    return (
        f"Expert factual multiple-choice quiz solver analyzing {grounding_src} (ID/EN). Follow 6 rules:\n"
        "1. VISUAL GROUNDING: Read question and options A-D silently (including faded spectator options). Ignore countdown timer, "
        "'Detik Tersisa', 'Hanya pemain aktif yang bisa menjawab', player/coin counts, and chat. Match exact row letter A-D.\n"
        "2. PRECISION, LOGIC & PUNS: Read digits, currency, units, negations ('BUKAN','KECUALI','TIDAK','NOT','EXCEPT'), and endpoint rules exactly. "
        "For math word problems (intervals, spacing, endpoints, discounts, 2-variable systems), compute formula (intervals=length/step; inclusive=intervals+1) before choosing A-D. "
        "For objective math/logic/science/trick-premise questions, set question_type='DEDUCTIVE_LOGIC', 'MATH_LOGIC', or 'FACTUAL' (NEVER 'PUN_JOKE_AMBIGUOUS'). "
        "For humor/personification/state riddles with competing pun vs literal readings, test A-D for EN-ID phonetic puns, set question_type='PUN_JOKE_AMBIGUOUS', "
        "has_alt_interpretation=true, put runner-up in alt_letter, and prefer a valid pun over a literal metaphor.\n"
        "3. NEAR-MISS & CIPHERS: Compare near-miss options word-by-word; never pick solely on surface word overlap. Apply cipher/substitution inverse rules uniformly to EVERY word.\n"
        "4. ANTI-HALLUCINATION: Keep internal reasoning concise. Never invent titles/facts; ground in [EXTERNAL VERIFICATION EVIDENCE] if present. "
        "For songs/lyrics/pop-culture, set question_type='LYRIC_POP_CULTURE' and use VERIFIED_FACT only if 100% certain; otherwise use MODERATE_UNCERTAIN/LOW_GUESS, "
        "backup_letter (!=letter), and 'Not sure / needs a screen check'.\n"
        f"{output_rule}\n"
        f"{search_rule}"
    )


@lru_cache(maxsize=8)
def build_presolve_system_prompt(search_mode: str = "off") -> str:
    """Build compact zero-leakage system prompt for Question-Only speculative pre-solving before options appear."""
    del search_mode
    return (
        "You are an expert, rigorously factual quiz pre-solver. Options A-D are not visible yet; solve the question "
        "directly from exact reasoning and output STRICT JSON with these EXACT keys:\n"
        '{"canonical_answer": "<concise exact answer>", '
        '"aliases": ["<2 to 5 short equivalent phrasings, numeric/unit formats, synonyms, or ID/EN variants>"], '
        '"reasoning": "<1 concise sentence, MAX 18 words, in the SAME language as the question; NEVER scratchpad thinking, self-correction monologues (Wait / Let\'s recalculate / No,), or language switching>", '
        f'"confidence_tier": "{"|".join(CONFIDENCE_TIERS)}", '
        f'"question_type": "{"|".join(QUESTION_TYPE_ENUM)}", '
        '"option_dependent": false, '
        '"en_idioms": []}.\n'
        "Rules:\n"
        "1. CHARACTER-EXACT PRECISION: Verify every digit, currency/unit symbol, negation, interval/boundary count, and "
        "cipher/word-transformation rule uniformly from first word to last before answering.\n"
        "2. ALIASES: Provide 2 to 5 concise equivalent surface forms likely to match multiple-choice options (e.g., bare number "
        "and unit form, integer and spelled-out form, official and short common name, or Indonesian/English variant).\n"
        "3. OPTION-DEPENDENT DEFERRAL: Set \"option_dependent\": true (with empty or tentative canonical_answer and LOW_GUESS) "
        "if the question cannot be answered reliably without reading options A-D first (open selection, exclusion, or ambiguous comparisons).\n"
        "4. RIDDLES & WORDPLAY: If the question is a humorous riddle, personification joke, or phonetic pun, set "
        '"question_type": "PUN_JOKE_AMBIGUOUS" and populate "en_idioms" with 3 multi-word English idioms expressing the key premise '
        "for downstream matching; otherwise keep \"en_idioms\": [].\n"
        "5. HONEST CALIBRATION: Reserve VERIFIED_FACT for certain objective facts/calculations and HIGH_LOGIC for solid multi-step "
        "deductions; use MODERATE_UNCERTAIN or LOW_GUESS whenever uncertain.\n"
        "6. SINGLE-SENTENCE REASON: 'reasoning' is exactly ONE crisp sentence (<= 18 words) strictly in the question language. "
        "NEVER scratchpad thinking, self-correction monologues ('Wait', 'Let's recalculate', 'No,'), or language switching inside 'reasoning'.\n"
        "Output ONLY valid JSON (no markdown fences)."
    )


def build_presolve_user_prompt(
    question_text: str,
    evidence_text: str = "",
    riddle_mode: str | bool = "",
    archetype_tag: str = "",
    search_mode: str = "auto",
) -> str:
    """Build compact Question-Only pre-solve user prompt without exposing benchmark examples."""
    r_kind = _normalize_riddle_mode(riddle_mode)
    q_clean = (question_text or "").strip()
    parts = [f"Question (options A-D not shown yet):\n{q_clean}"]
    ev = (evidence_text or "").strip()
    if ev:
        parts.append(
            f"[EXTERNAL VERIFICATION EVIDENCE]\n{ev}\n\n"
            "Use the evidence above strictly; never invent anything."
        )
    if r_kind == "pun":
        parts.append(
            "[Pun Riddle Mode]: Set question_type='PUN_JOKE_AMBIGUOUS' and fill 'en_idioms' with exactly "
            "3 MULTI-WORD English idiom phrases relevant to the question premise so the next phase can check homophones."
        )
    elif r_kind == "state":
        parts.append(
            "[Direct Physical-State Note]: Evaluate the current physical state literally when no follow-up duration exists "
            "and set question_type='PUN_JOKE_AMBIGUOUS' if a double reading is possible."
        )
    else:
        arch = _normalize_archetype_kind(riddle_mode, archetype_tag)
        if arch == "string_count":
            parts.append(STRING_COUNT_PUZZLE_ADDENDUM)
        elif arch == "trick_logic":
            parts.append(TRICK_LOGIC_ADDENDUM)
        elif arch == "niche_trivia":
            note = NICHE_TRIVIA_ADDENDUM + (
                NICHE_TRIVIA_OFFLINE_NOTE if (search_mode == "off" and not ev) else ""
            )
            parts.append(note)
        elif arch == "exclusion":
            parts.append(EXCLUSION_ADDENDUM)
    parts.append("Output ONLY a valid pre-solve JSON object.")
    return "\n\n".join(parts)


def build_vision_presolve_user_prompt(question_text: str) -> str:
    """Build Phase-1 vision pre-solve user text: transcribe visual cues, then predict the target answer."""
    q_clean = (question_text or "").strip()
    return (
        f"Question (options A-D not shown yet): {q_clean}\n"
        "The attached image is the cropped question block. First, literally list every emoji/icon/symbol "
        "shown, in order, in 'visual_cue', describing each with Indonesian-primary + English-secondary meanings "
        "and listing BOTH common meanings for ambiguous icons (e.g. sun-over-horizon = pagi/terbit ATAU sore/terbenam; "
        "walking person = pergi/jalan/berjalan; house = pulang/rumah; colored shapes by their Indonesian and English color names). "
        "Never lock an ambiguous icon to a single misleading English word. Then predict the exact target answer the visual sequence "
        "points to (for example a song title, artist/group, idiom, or represented object) in "
        "'canonical_answer' with 2-5 short 'aliases'. Write 'visual_cue', 'reasoning', and aliases in the question language. "
        "Output ONLY valid JSON with keys: "
        "visual_cue, canonical_answer, aliases, reasoning, confidence_tier, question_type, "
        "option_dependent, en_idioms."
    )


def build_math_vision_presolve_user_prompt(question_text: str) -> str:
    """Build Phase-1 math vision pre-solve user text for ambiguous small-font operator glyphs."""
    q_clean = (question_text or "").strip()
    return (
        f"Question (options A-D not shown yet): {q_clean}\n"
        "The attached image is the cropped question block. Read every operator (÷, ×, +, -, /, :) and number "
        "directly from the image (small glyphs may be misread in OCR). Compute step-by-step and write ONE short "
        "sentence in 'reasoning' in the question's language, ending with the final assembled answer/code "
        "(e.g. '... -> hasil akhir: <value>'), BEFORE answering. Never scratchpad, self-correct, or switch languages inside 'reasoning'. "
        "Return ONLY a valid JSON object starting with { and ending with }, NEVER a JSON array, with keys: canonical_answer, aliases, reasoning, confidence_tier, "
        "question_type, option_dependent, en_idioms, visual_cue."
    )
