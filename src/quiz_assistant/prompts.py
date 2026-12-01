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
        "reasoning": {"type": "string"},
        "letter": {"type": "string", "enum": ["A", "B", "C", "D"]},
        "text": {"type": "string"},
        "confidence_tier": {"type": "string", "enum": CONFIDENCE_TIERS},
        "domain": {"type": "string", "enum": DOMAIN_ENUM},
    },
    "required": [
        "reasoning",
        "letter",
        "text",
        "confidence_tier",
        "domain",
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
    "Baca soal serta opsi A-D secara teliti, verifikasi hitungan/aturan di 'reasoning' lebih dulu (maks 15 kata), "
    "lalu pastikan 'letter' dan 'text' persis sama dengan kesimpulan Anda dalam JSON Reason-First "
    "(reasoning, letter, text, confidence_tier, domain) tanpa menyalin ulang soal/opsi."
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


def build_vision_user_prompt(evidence_text: str = "") -> str:
    """Build Turn-1 Vision user prompt, optionally grounded with pre-fetched external evidence."""
    ev = (evidence_text or "").strip()
    if not ev:
        return USER_VISION_PROMPT
    return (
        f"{USER_VISION_PROMPT}\n\n"
        f"[EXTERNAL VERIFICATION EVIDENCE]\n{ev}\n\n"
        "Gunakan bukti di atas untuk memverifikasi judul lagu, artis, atau fakta secara ketat; jangan mengarang."
    )


def build_text_quiz_user_prompt(
    question: str,
    options: dict[str, str],
    evidence_text: str = "",
) -> str:
    """Build compact Text-First user message (~70 tokens) reusing the static Reason-First system prompt."""
    base = (
        f"Soal: {(question or '').strip()}\n"
        f"A. {str(options.get('A', '') or '').strip()}\n"
        f"B. {str(options.get('B', '') or '').strip()}\n"
        f"C. {str(options.get('C', '') or '').strip()}\n"
        f"D. {str(options.get('D', '') or '').strip()}"
    )
    ev = (evidence_text or "").strip()
    if not ev:
        return base
    return (
        f"{base}\n\n"
        f"[EXTERNAL VERIFICATION EVIDENCE]\n{ev}\n\n"
        "Gunakan bukti di atas untuk memverifikasi judul lagu, artis, atau fakta secara ketat; jangan mengarang."
    )


def build_ocr_fallback_user_prompt(ocr_text: str, evidence_text: str = "") -> str:
    """Build user prompt when falling back from multimodal vision to OCR text."""
    clean_text = (ocr_text or "").strip() or "(teks OCR kosong)"
    ev = (evidence_text or "").strip()
    ev_block = (
        f"\n\n[EXTERNAL VERIFICATION EVIDENCE]\n{ev}\n\n"
        "Gunakan bukti di atas untuk memverifikasi judul lagu, artis, atau fakta secara ketat; jangan mengarang."
        if ev
        else ""
    )
    return (
        "Teks hasil OCR dari kartu soal kuis:\n"
        f"```\n{clean_text}\n```\n\n"
        "Baca soal serta opsi A-D dari teks OCR tersebut, verifikasi hitungan/aturan di 'reasoning' lebih dulu (maks 15 kata), "
        "lalu pastikan 'letter' dan 'text' persis sama dengan kesimpulan tersebut dalam JSON ringkas urutan Reason-First "
        f"(reasoning, letter, text, confidence_tier, domain) tanpa menyalin ulang soal atau daftar opsi.{ev_block}"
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
        "5. REASON-FIRST COMPACT JSON (NO QUESTION/OPTIONS TRANSCRIPTION): Derive your conclusion inside 'reasoning' FIRST, "
        "then set 'letter' and 'text' to match THAT EXACT conclusion without contradiction. Emit keys in this EXACT Reason-First order: "
        '{"reasoning": "<ONE crisp sentence MAX 15 words in the question language verifying calculation/rule first>", '
        '"letter": "A|B|C|D", "text": "<exact option wording matching the reasoning conclusion without translating>", '
        f'"confidence_tier": "{"|".join(CONFIDENCE_TIERS)}", "domain": "{"|".join(DOMAIN_ENUM)}"}}. '
        "Return ONLY the valid JSON object (no markdown fences) and do NOT include 'question' or 'options' fields."
        if json_mode
        else "5. COMPACT OUTPUT: Output STRICTLY one line: LETTER. EXACT OPTION TEXT."
    )

    return (
        f"You are an expert, rigorously factual multiple-choice quiz solver analyzing {grounding_src} "
        "(Indonesian, English, or mixed). Follow these 6 rules strictly:\n"
        "1. FULL VISUAL GROUNDING & UI ISOLATION: Read the exact question and all four options (A, B, C, D) silently from the card, "
        "including faded gray spectator options. Do NOT waste output tokens transcribing them into JSON. "
        "Strictly ignore the circular countdown timer number at the top-left of the card, 'Detik Tersisa', "
        "'Hanya pemain aktif yang bisa menjawab', player/coin counts, and chat—never treat the timer number or lock banner "
        "as part of the question. Verify the exact letter (A, B, C, or D) on the same horizontal row as your chosen answer value, "
        "especially for short or single-digit options.\n"
        "2. CHARACTER-EXACT READING & PREMISE ANALYSIS: Read every digit, thousands separator, currency symbol, unit/math/degree symbol, "
        "negations/exclusions ('BUKAN', 'KECUALI', 'TIDAK', 'NOT', 'EXCEPT'), superlatives, and boundary/inclusion conditions "
        "with 100% precision before computing or selecting a letter. For literal physical-state riddles "
        "without a stated future time window, evaluate the immediate present state.\n"
        "3. NEAR-MISS & UNIFORMITY CHECK: When two or more options differ by only one word, syllable, digit, or spelling, "
        "compare their exact differences. NEVER pick an option just because a surface word from the prompt appears verbatim in it; "
        "verify that any linguistic transformation, cipher rule, translation, or formula applies UNIFORMLY to EVERY word from start to end.\n"
        "4. ANTI-HALLUCINATION & ANTI-VAGUENESS: Keep internal reasoning brief (under ~250 tokens). NEVER invent song titles, "
        "artist names, or facts, and NEVER write vague circular excuses (e.g., claiming something is a 'famous song by Artist X' "
        "without knowing the exact real title). When `[EXTERNAL VERIFICATION EVIDENCE]` is present in the user message, ground "
        "facts strictly in it. For songs, lyrics, quotes, films, or trivia attribution, select 'VERIFIED_FACT' ONLY if you are "
        "100% certain of the exact real title/attribution; if uncertain, you MUST set confidence_tier to 'LOW_GUESS' or "
        "'MODERATE_UNCERTAIN' and state 'Tidak yakin / perlu cek layar'. Reserve 'HIGH_LOGIC' for solid multi-step deductions.\n"
        f"{output_rule}\n"
        f"{search_rule}"
    )
