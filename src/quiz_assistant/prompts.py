"""Zero-leakage cache-stable prompts, OpenAI function tool schema, and JSON schemas."""

from __future__ import annotations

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

QUIZ_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "question": {"type": "string"},
        "options": {
            "type": "object",
            "properties": {
                "A": {"type": "string"},
                "B": {"type": "string"},
                "C": {"type": "string"},
                "D": {"type": "string"},
            },
            "required": ["A", "B", "C", "D"],
            "additionalProperties": False,
        },
        "domain": {"type": "string", "enum": DOMAIN_ENUM},
        "reasoning": {"type": "string"},
        "confidence_tier": {"type": "string", "enum": CONFIDENCE_TIERS},
        "letter": {"type": "string", "enum": ["A", "B", "C", "D"]},
        "text": {"type": "string"},
    },
    "required": [
        "question",
        "options",
        "domain",
        "reasoning",
        "confidence_tier",
        "letter",
        "text",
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
    "Ekstrak pertanyaan serta opsi A-D secara persis dari gambar, bandingkan opsi yang mirip secara teliti, "
    "tulis alasan singkat (maks 15 kata, bahasa sama dengan soal), pilih confidence_tier secara jujur, "
    "dan tentukan jawaban paling benar."
)

_SEARCH_POLICY_RULES: dict[str, str] = {
    "auto": (
        "6. CONDITIONAL WEB SEARCH (TURN-1 IMMEDIATE TRIGGER): Keep internal thinking brief (target under ~250 tokens)—"
        "avoid long self-debates or guessing from uncertain memory. Whenever pop-culture, song lyrics, artist/quote "
        "attribution, recent events, or obscure trivia is uncertain, IMMEDIATELY invoke `web_search` on Turn 1 rather than "
        "deliberating. SKIP `web_search` completely for math, numerical discounts, logic riddles, wordplay/ciphers, and "
        "standard textbook facts."
    ),
    "always": (
        "6. WEB VERIFICATION: Keep internal thinking brief (under ~250 tokens) and immediately call the `web_search` "
        "function tool with a concise query on Turn 1 to verify factual trivia, lyrics, names, or dates before returning "
        "the final JSON answer."
    ),
    "off": (
        "6. NO EXTERNAL SEARCH: Keep internal thinking brief (under ~250 tokens) and solve directly from visual/text "
        "grounding and internal knowledge without external search."
    ),
}


def build_ocr_fallback_user_prompt(ocr_text: str) -> str:
    """Build user prompt when falling back from multimodal vision to OCR text."""
    clean_text = (ocr_text or "").strip() or "(teks OCR kosong)"
    return (
        "Teks hasil OCR dari kartu soal kuis:\n"
        f"```\n{clean_text}\n```\n\n"
        "Ekstrak pertanyaan serta opsi A-D dari teks OCR tersebut, bandingkan opsi yang mirip secara teliti, "
        "tulis alasan singkat (maks 15 kata, bahasa sama dengan soal), pilih confidence_tier secara jujur, "
        "dan tentukan jawaban paling benar."
    )


@lru_cache(maxsize=16)
def build_system_prompt(
    search_mode: str = "auto",
    json_mode: bool = True,
    ocr_text_mode: bool = False,
) -> str:
    """Build a static, byte-identical zero-leakage system instruction for prompt caching."""
    mode = (search_mode or "auto").strip().lower()
    search_rule = _SEARCH_POLICY_RULES.get(mode, _SEARCH_POLICY_RULES["auto"])

    grounding_src = (
        "an OCR transcript extracted from a live quiz card screenshot"
        if ocr_text_mode
        else "a live quiz card screenshot"
    )

    output_rule = (
        "5. COMPACT REASONING & EXACT OPTION MATCH: Write 'reasoning' in ONE crisp sentence (MAX 15 words) in the SAME "
        "language as the question. Copy the winning option's exact original wording into 'text' without translating. "
        "Return ONLY a valid JSON object (no markdown fences) with exact keys: question, options (object with keys A, B, C, D), "
        f"domain ({' | '.join(DOMAIN_ENUM)}), reasoning, confidence_tier ({' | '.join(CONFIDENCE_TIERS)}), "
        "letter (A|B|C|D), text."
        if json_mode
        else "5. COMPACT OUTPUT: Output STRICTLY one line: LETTER. EXACT OPTION TEXT."
    )

    return (
        f"You are an expert, rigorously factual multiple-choice quiz solver analyzing {grounding_src} "
        "(Indonesian, English, or mixed). Follow these 6 rules strictly:\n"
        "1. FULL VISUAL GROUNDING: Transcribe the exact question and all four options (A, B, C, D), "
        "including faded gray options. Ignore timers, 'Detik Tersisa', 'Hanya pemain aktif yang bisa menjawab', "
        "player/coin counts, and chat.\n"
        "2. OPERATOR & PREMISE ANALYSIS: Inspect negations/exclusions ('BUKAN', 'KECUALI', 'TIDAK', 'NOT', 'EXCEPT'), "
        "superlatives, implicit constraints, and literal vs. figurative framing.\n"
        "3. NEAR-MISS & UNIFORMITY CHECK: When two or more options differ by only one word, syllable, digit, or spelling, "
        "compare their exact differences. NEVER pick an option just because a surface word from the prompt appears verbatim in it; "
        "verify that any linguistic transformation, cipher rule, translation, or formula applies UNIFORMLY to EVERY word from start to end.\n"
        "4. NO FABRICATED FACTS & CONCISE REASONING: Never invent song titles, artist names, or rules, and keep "
        "internal reasoning brief (target under ~250 tokens) without repeating checks. Assign confidence_tier strictly: "
        "'VERIFIED_FACT' ONLY for certain textbook/math/search-verified facts; 'HIGH_LOGIC' for solid multi-step deductions; "
        "'MODERATE_UNCERTAIN' if pop-culture/lyrics/cipher recall has ANY doubt; 'LOW_GUESS' if guessing.\n"
        f"{output_rule}\n"
        f"{search_rule}"
    )
