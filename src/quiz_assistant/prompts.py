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
        "reasoning": {"type": "string"},
        "letter": {"type": "string", "enum": ["A", "B", "C", "D"]},
        "text": {"type": "string"},
        "confidence_tier": {"type": "string", "enum": CONFIDENCE_TIERS},
        "domain": {"type": "string", "enum": DOMAIN_ENUM},
        "question_type": {"type": "string", "enum": QUESTION_TYPE_ENUM},
        "has_alt_interpretation": {"type": "boolean"},
        "alt_letter": {"type": "string", "enum": ["", "A", "B", "C", "D"]},
    },
    "required": [
        "reasoning",
        "letter",
        "text",
        "confidence_tier",
        "domain",
        "question_type",
        "has_alt_interpretation",
        "alt_letter",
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
    "Baca soal serta opsi A-D secara teliti, verifikasi hitungan/aturan di 'reasoning' lebih dulu (maks 18 kata), "
    "lalu pastikan 'letter' dan 'text' persis sama dengan kesimpulan Anda dalam JSON Reason-First "
    "(reasoning, letter, text, confidence_tier, domain, question_type, has_alt_interpretation, alt_letter) "
    "tanpa menyalin ulang soal/opsi."
)

RIDDLE_STATE_USER_ADDENDUM = (
    "[Catatan Kondisi Fisik Langsung: Evaluasi keadaan fisik saat ini terlebih dahulu bila tidak ada "
    "durasi waktu lanjutan yang disebutkan; bila opsi lain mengasumsikan kondisi lanjutan/habis, "
    "set question_type='PUN_JOKE_AMBIGUOUS' dan taruh huruf alternatifnya di alt_letter dengan has_alt_interpretation=true.]"
)

RIDDLE_PUN_USER_ADDENDUM = (
    "[Mode Teka-Teki Plesetan — Tambahkan dua key scratchpad JSON ini SEBELUM key 'reasoning' dan 'letter', "
    "serta sertakan key opsional \"punchline_type\": \"SYLLABLE_SYNONYM_PUN|LITERALIZED_COMPONENT|DOUBLE_MEANING|PHONETIC_PUN|LITERAL_OR_METAPHOR\":]\n"
    '"en_idioms": [<3 frasa idiom atau slang bahasa Inggris MULTI-KATA yang umum (bukan terjemahan satu kata) '
    "untuk mengungkapkan sifat/emosi/aksi kunci pada soal>], "
    '"phonetic_hits": {"A": "<kecocokan bunyi atau none>", "B": "...", "C": "...", "D": "..."} '
    "dengan mengeja pelafalan Indonesia dari kata kunci di dalam 'en_idioms' terlebih dahulu lalu memeriksa HANYA kemiripan bunyi ucapan "
    "(homofon atau nyaris homofon) antara kata pada opsi A-D dengan kata di dalam 'en_idioms'—wajib tulis 'none' untuk makna "
    "harfiah murni atau metafora lokasi fisik yang tidak mirip bunyinya secara lisan. "
    "Selain itu, jalankan Uji Opsi Paling Tidak Nyambung Terlebih Dahulu (outlier option) serta Pecah Suku Kata dari 3-5 sinonim umum/gaul kata kunci soal, "
    "makna harfiah komponen/atribut simbolik pada objek opsi, dan makna ganda/homonim bahasa Indonesia. "
    "Aturan keputusan: jika ada opsi yang cocok bunyinya dengan kata di dalam 'en_idioms' atau membentuk plesetan Indonesia yang konkret, "
    "pilih opsi plesetan tersebut daripada analogi fisik literal, set 'punchline_type' sesuai mekanismenya, set question_type='PUN_JOKE_AMBIGUOUS', "
    "has_alt_interpretation=true, tulis opsi analogi literalnya di 'alt_letter', lalu tulis 'reasoning' sebagai "
    "SATU kalimat teks biasa dalam bahasa yang SAMA dengan soal (Bahasa Indonesia jika soal berbahasa Indonesia, English jika soal berbahasa Inggris; maks 28 kata, bukan dict atau list)."
)

RIDDLE_JOKE_USER_ADDENDUM = (
    "[Protokol Tebak-Tebakan / Plesetan Indonesia — Berpikir Lateral 4 Langkah Sebelum Memilih:]\n"
    "1. UJI OPSI PALING TIDAK NYAMBUNG TERLEBIH DAHULU (Outlier-First Hypothesis): Pindai opsi A-D dan tandai opsi yang tampak "
    "biasa, janggal, atau sama sekali tidak nyambung dengan arti harfiah soal. Dalam kuis tebak-tebakan Indonesia, opsi yang tampak paling masuk akal/ensiklopedis "
    "sering merupakan JEBAKAN literal, sedangkan opsi yang paling tidak nyambung kerap menyembunyikan punchline.\n"
    "2. PLESETAN SINONIM & PECAH SUKU KATA (Synonym Expansion + Syllable-Split): Jangan hanya menguji kata persis yang tertulis di soal. "
    "Daftar 3-5 sinonim umum, percakapan sehari-hari, bahasa gaul, atau padanan baku bahasa Indonesia untuk kata kerja/sifat/benda kunci pada soal; "
    "lalu pecah suku katanya atau ubah sedikit satu konsonan/vokal untuk memeriksa apakah terbentuk frasa 2 kata Indonesia konkret "
    "(tindakan, kebiasaan, alat, atau bahan) yang langsung merujuk pada salah satu opsi.\n"
    "3. MAKNA HARFIAH KOMPONEN & HOMONIM (Literalized Components & Double Meaning): Uji apakah salah satu opsi memiliki bagian penyusun, "
    "bidak/atribut, simbol, atau ungkapan yang menjadi absurd ekstrem bila dimaknai secara harfiah sebagai benda fisik nyata sesuai superlatif/sifat di soal, "
    "atau apakah ada homonim/arti kedua dalam bahasa gaul serta homofon Inggris-Indonesia (PUN-PHONETIC-AUTO).\n"
    "4. ATURAN SELEKSI ANTI-LITERAL & KALIBRASI: Bandingkan kandidat penjelasan dengan ketat. Jika satu opsi didukung oleh punchline konkret "
    "(pecah suku kata sinonim, makna harfiah komponen, homonim, atau plesetan bunyi), sedangkan opsi lain hanya berupa pembenaran buku teks polos atau kiasan kabur, "
    "WAJIB PILIH opsi punchline tersebut dan tulis mekanisme persisnya dalam SATU kalimat ringkas di 'reasoning' (bahasa yang SAMA dengan soal, maks 28 kata). "
    "Sertakan key JSON ringan \"punchline_type\": \"SYLLABLE_SYNONYM_PUN|LITERALIZED_COMPONENT|DOUBLE_MEANING|PHONETIC_PUN|LITERAL_OR_METAPHOR\", "
    "set question_type='PUN_JOKE_AMBIGUOUS', has_alt_interpretation=true, taruh huruf jebakan literalnya di 'alt_letter', dan JANGAN memberi confidence_tier di atas 'MODERATE_UNCERTAIN' bila belum ada mekanisme punchline yang jelas."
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


def build_vision_user_prompt(evidence_text: str = "", riddle_mode: str | bool = "") -> str:
    """Build Turn-1 Vision user prompt, optionally grounded with pre-fetched external evidence."""
    r_kind = _normalize_riddle_mode(riddle_mode)
    base = USER_VISION_PROMPT.replace("maks 18 kata", "maks 28 kata", 1) if r_kind in ("pun", "joke") else USER_VISION_PROMPT
    ev = (evidence_text or "").strip()
    parts = [base]
    if ev:
        parts.append(
            f"[EXTERNAL VERIFICATION EVIDENCE]\n{ev}\n\n"
            "Gunakan bukti di atas untuk memverifikasi judul lagu, artis, atau fakta secara ketat; jangan mengarang."
        )
    if r_kind == "pun":
        parts.append(RIDDLE_PUN_USER_ADDENDUM)
    elif r_kind == "joke":
        parts.append(RIDDLE_JOKE_USER_ADDENDUM)
    elif r_kind == "state":
        parts.append(RIDDLE_STATE_USER_ADDENDUM)
    return "\n\n".join(parts)


def build_text_quiz_user_prompt(
    question: str,
    options: dict[str, str],
    evidence_text: str = "",
    riddle_mode: str | bool = "",
) -> str:
    """Build compact Text-First user message (~70 tokens) reusing the static Reason-First system prompt."""
    r_kind = _normalize_riddle_mode(riddle_mode)
    base = (
        f"Soal: {(question or '').strip()}\n"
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
            "Gunakan bukti di atas untuk memverifikasi judul lagu, artis, atau fakta secara ketat; jangan mengarang."
        )
    if r_kind == "pun":
        parts.append(RIDDLE_PUN_USER_ADDENDUM)
    elif r_kind == "joke":
        parts.append(RIDDLE_JOKE_USER_ADDENDUM)
    elif r_kind == "state":
        parts.append(RIDDLE_STATE_USER_ADDENDUM)
    return "\n\n".join(parts)


def build_ocr_fallback_user_prompt(
    ocr_text: str,
    evidence_text: str = "",
    riddle_mode: str | bool = "",
) -> str:
    """Build user prompt when falling back from multimodal vision to OCR text."""
    r_kind = _normalize_riddle_mode(riddle_mode)
    clean_text = (ocr_text or "").strip() or "(teks OCR kosong)"
    ev = (evidence_text or "").strip()
    ev_block = (
        f"\n\n[EXTERNAL VERIFICATION EVIDENCE]\n{ev}\n\n"
        "Gunakan bukti di atas untuk memverifikasi judul lagu, artis, atau fakta secara ketat; jangan mengarang."
        if ev
        else ""
    )
    word_lim = "maks 28 kata" if r_kind in ("pun", "joke") else "maks 18 kata"
    addendum = (
        RIDDLE_PUN_USER_ADDENDUM
        if r_kind == "pun"
        else (
            RIDDLE_JOKE_USER_ADDENDUM
            if r_kind == "joke"
            else (RIDDLE_STATE_USER_ADDENDUM if r_kind == "state" else "")
        )
    )
    riddle_block = f"\n\n{addendum}" if addendum else ""
    return (
        "Teks hasil OCR dari kartu soal kuis:\n"
        f"```\n{clean_text}\n```\n\n"
        f"Baca soal serta opsi A-D dari teks OCR tersebut, verifikasi hitungan/aturan di 'reasoning' lebih dulu ({word_lim}), "
        "lalu pastikan 'letter' dan 'text' persis sama dengan kesimpulan tersebut dalam JSON ringkas urutan Reason-First "
        f"(reasoning, letter, text, confidence_tier, domain, question_type, has_alt_interpretation, alt_letter) "
        f"tanpa menyalin ulang soal atau daftar opsi.{ev_block}{riddle_block}"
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
        "then set 'letter' and 'text' to match THAT EXACT conclusion without contradiction. "
        "ALWAYS write 'reasoning' as a single plain-text sentence (never a dict or list) in the SAME language as the question: "
        "English questions MUST have English reasoning; Indonesian questions MUST have Indonesian reasoning. Emit keys in this EXACT Reason-First order: "
        '{"reasoning": "<1 crisp sentence MAX 18 words in the SAME language as the question verifying the rule/calc/pun first>", '
        '"letter": "A|B|C|D", "text": "<exact option text matching the reasoning conclusion without translating>", '
        f'"confidence_tier": "{"|".join(CONFIDENCE_TIERS)}", "domain": "{"|".join(DOMAIN_ENUM)}", '
        f'"question_type": "{"|".join(QUESTION_TYPE_ENUM)}", "has_alt_interpretation": false, "alt_letter": ""}}. '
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
        "2. CHARACTER-EXACT READING, RIDDLES & WORDPLAY ANALYSIS: Read every digit, thousands separator, currency symbol, "
        "unit/math/degree symbol, negations/exclusions ('BUKAN', 'KECUALI', 'TIDAK', 'NOT', 'EXCEPT'), superlatives, and "
        "boundary/inclusion conditions with 100% precision. "
        "For State-Change / Ambiguous Riddles: when a physical-state riddle asks how many items remain without specifying future elapsed time, "
        "check the immediate literal physical state vs. any assumed future-depletion reading; if both readings map to different options A-D, "
        "set question_type='PUN_JOKE_AMBIGUOUS', has_alt_interpretation=true, and put the competing option letter in alt_letter. "
        "For Humor / Personification Puns: whenever a question attributes a human personality trait, emotion, or speech to a non-human object, "
        "organism, or scientific concept, actively test every option A-D aloud for Indonesian-English phonetic puns or sound-alike wordplay "
        "(homophones or multi-word idiom puns) BEFORE settling on a literal spatial/physical analogy; always set question_type='PUN_JOKE_AMBIGUOUS', "
        "and if both a pun and a literal metaphor exist among options, prefer the clever phonetic/idiom pun when clearly valid AND set "
        "has_alt_interpretation=true with the runner-up in alt_letter. "
        "Classify objective arithmetic, calendar, biology, geometry, spatial, order-swap, or impossible-premise biological/physical trick questions "
        "that have ONE indisputable objective factual outcome once read carefully as 'DEDUCTIVE_LOGIC', 'MATH_LOGIC', or 'FACTUAL' "
        "(NEVER 'PUN_JOKE_AMBIGUOUS'). For numeric word problems involving intervals, spacing, endpoints, discounts, or two-variable equations, "
        "explicitly write out the formula or enumerate boundary positions starting from 0 (intervals = length/step; inclusive points = intervals + 1, "
        "never + 2) before choosing A/B/C/D. Reserve 'PUN_JOKE_AMBIGUOUS' strictly "
        "for subjective humor, cross-lingual/phonetic puns, dad jokes, or physical-state riddles with genuinely competing literal vs. implicit interpretations.\n"
        "3. NEAR-MISS & UNIFORMITY CHECK: When two or more options differ by only one word, syllable, digit, or spelling, "
        "compare their exact differences. NEVER pick an option just because a surface word from the prompt appears verbatim in it. "
        "For word-substitution, syllable-insertion, or letter-cipher decoding questions, apply the exact inverse rule uniformly to "
        "EVERY word from the very first word to the last—never skip transforming a word just because its encoded form looks like a real "
        "dictionary word—then match the exact decoded string against options A-D.\n"
        "4. ANTI-HALLUCINATION & LYRIC/POP-CULTURE GROUNDING: Keep internal reasoning brief (under ~250 tokens). NEVER invent song titles, "
        "artist names, or facts, and NEVER write vague circular excuses. When `[EXTERNAL VERIFICATION EVIDENCE]` is present in the user message, "
        "ground facts strictly in it. For songs, lyrics, quotes, films, or pop-culture trivia, set question_type='LYRIC_POP_CULTURE' and select "
        "'VERIFIED_FACT' ONLY if 100% certain of the exact real title/creator; if uncertain, set confidence_tier to 'MODERATE_UNCERTAIN' or "
        "'LOW_GUESS', set has_alt_interpretation=true, and state 'Tidak yakin / perlu cek layar'. Reserve 'HIGH_LOGIC' for solid multi-step deductions.\n"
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
        '"reasoning": "<1 concise sentence MAX 18 words in the SAME language as the question>", '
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
        "Output ONLY valid JSON (no markdown fences)."
    )


def build_presolve_user_prompt(
    question_text: str,
    evidence_text: str = "",
    riddle_mode: str | bool = "",
) -> str:
    """Build compact Question-Only pre-solve user prompt without exposing benchmark examples."""
    r_kind = _normalize_riddle_mode(riddle_mode)
    q_clean = (question_text or "").strip()
    parts = [f"Soal (Opsi A-D belum muncul):\n{q_clean}"]
    ev = (evidence_text or "").strip()
    if ev:
        parts.append(
            f"[EXTERNAL VERIFICATION EVIDENCE]\n{ev}\n\n"
            "Gunakan bukti di atas secara ketat; jangan mengarang."
        )
    if r_kind == "pun":
        parts.append(
            "[Mode Teka-Teki Plesetan]: Set question_type='PUN_JOKE_AMBIGUOUS' dan isi 'en_idioms' dengan tepat "
            "3 frasa idiom bahasa Inggris MULTI-KATA yang relevan dengan premis soal agar fase berikutnya dapat memeriksa homofon."
        )
    elif r_kind == "state":
        parts.append(
            "[Catatan Kondisi Fisik Langsung]: Evaluasi keadaan fisik saat ini secara harfiah jika tidak ada durasi lanjutan "
            "dan set question_type='PUN_JOKE_AMBIGUOUS' jika ada potensi tafsiran ganda."
        )
    parts.append("Keluarkan HANYA objek JSON pre-solve yang valid.")
    return "\n\n".join(parts)
