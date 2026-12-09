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
        "backup_letter": {"type": "string", "enum": ["", "A", "B", "C", "D"]},
        "backup_reason": {"type": "string"},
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
    "Baca soal serta opsi A-D secara teliti, verifikasi hitungan/aturan di 'reasoning' lebih dulu (maks 18 kata), "
    "lalu pastikan 'letter' dan 'text' persis sama dengan kesimpulan Anda dalam JSON Reason-First "
    "(reasoning, letter, text, confidence_tier, domain, question_type, has_alt_interpretation, alt_letter, backup_letter, backup_reason) "
    "tanpa menyalin ulang soal/opsi."
)

RIDDLE_STATE_USER_ADDENDUM = (
    "[Catatan Kondisi Fisik Langsung: Evaluasi keadaan fisik saat ini terlebih dahulu bila tidak ada "
    "durasi waktu lanjutan yang disebutkan; bila opsi lain mengasumsikan kondisi lanjutan/habis, "
    "set question_type='PUN_JOKE_AMBIGUOUS' dan taruh huruf alternatifnya di alt_letter dengan has_alt_interpretation=true.]"
)

RIDDLE_PUN_USER_ADDENDUM = (
    "[Audit Plesetan Dwibahasa A-D (pikir <=85 kata):]\n"
    "1) Isi DULU 'trait_id_synonyms' (4-6 sinonim sifat soal), 'idioms' (3-5 idiom Inggris MURNI, DILARANG menyalin nama opsi Indonesia), "
    "dan 'option_en_map' (terjemahan Inggris singkat A-D).\n"
    "2) Cek KEDUA arah secara fonetik: (a) idiom Inggris ~ opsi A-D, dan (b) bare/'a '/'an ' + terjemahan Inggris opsi ~ 'trait_id_synonyms'. "
    "ANTI-HALUSINASI: DILARANG mengarang plesetan palsu.\n"
    "3) JSON wajib (urutan): trait_id_synonyms, idioms, option_en_map, pun_direction (forward_en_idiom|reverse_en_option|id_wordplay|double_meaning|literal_metaphor), "
    "is_literal_metaphor, punchline_strength (EXACT_CLASSIC_PUN|PLAUSIBLE_PUN|STRETCHED_OR_LITERAL), "
    "punchline_type, question_type='PUN_JOKE_AMBIGUOUS', confidence_tier, letter, answer, alasan, backup_letter (!=letter), backup_reason."
)

RIDDLE_JOKE_USER_ADDENDUM = (
    "[Audit Receh Dwibahasa A-D (pikir <=85 kata):]\n"
    "1) Isi DULU 'trait_id_synonyms' (4-6 sinonim sifat soal), 'idioms' (3-5 idiom Inggris MURNI, DILARANG menyalin nama opsi Indonesia), "
    "dan 'option_en_map' (terjemahan Inggris singkat A-D).\n"
    "2) Uji pengucapan keras KEDUA arah (idiom EN ~ opsi ID, DAN 'a '/'an '+EN opsi ~ sinonim sifat ID), serta makna ganda atau komponen harfiah; DILARANG mengarang plesetan palsu.\n"
    "3) JSON wajib (urutan): trait_id_synonyms, idioms, option_en_map, pun_direction (forward_en_idiom|reverse_en_option|id_wordplay|double_meaning|literal_metaphor), "
    "is_literal_metaphor, punchline_strength (EXACT_CLASSIC_PUN|PLAUSIBLE_PUN|STRETCHED_OR_LITERAL), "
    "punchline_type, question_type='PUN_JOKE_AMBIGUOUS', confidence_tier, letter, answer, alasan, backup_letter (!=letter), backup_reason."
)

EMOJI_VISUAL_ADDENDUM = (
    "[Aturan Teka-Teki Emoji/Visual]: Baca SEMUA emoji dari kiri ke kanan secara cermat (ikon objek, ekspresi, aksi, latar, tempat); "
    "rangkai makna visual atau plot yang terbentuk lalu petakan ke judul/istilah paling tepat pada opsi A-D tanpa menebak acak."
)

LYRIC_TRANSLATION_ADDENDUM = (
    "[Protokol Lirik Terjemahan Anti-Halusinasi]: 1) Terjemahkan balik kutipan lirik secara mental ke teks asli Indonesia/Inggris "
    "(uji padanan harfiah maupun puitis); 2) Cocokkan HANYA dengan lagu hits nyata milik tiap opsi A-D. DILARANG keras mengarang judul lagu fiktif; "
    "3) Verifikasi pasangan tepat penyanyi dan judul lagu sebelum memilih, dan isi backup_letter + backup_reason jika masih ragu."
)

STRING_COUNT_PUZZLE_ADDENDUM = (
    "[Aturan Hitung Karakter/Huruf]: Eja persis setiap huruf atau karakter target yang diminta langsung dari teks "
    "asli soal (perhatikan ejaan baku serta pembedaan huruf kapital/kecil bila disebut), hitung satu per satu "
    "secara eksak di 'reasoning' sebelum memilih A-D."
)

TRICK_LOGIC_ADDENDUM = (
    "[Aturan Logika Premis Ketat]: Evaluasi kondisi fisik, biologis, atau urutan posisi persis pada saat yang "
    "disebutkan dalam soal apa adanya; tolak asumsi kebiasaan bila premis soal memberi batas yang tegas."
)

NICHE_TRIVIA_ADDENDUM = (
    "[Aturan Fakta Spesifik/Lokal]: Utamakan verifikasi dari [WEB_CONTEXT] / [EXTERNAL VERIFICATION EVIDENCE] bila tersedia. "
    "Jika tidak ada bukti eksternal yang meyakinkan atau ragu, JANGAN pilih VERIFIED_FACT; set confidence_tier="
    "'MODERATE_UNCERTAIN' atau 'LOW_GUESS', has_alt_interpretation=true, dan isi 'backup_letter' (!= letter)."
)

NICHE_TRIVIA_OFFLINE_NOTE = (
    " Karena pencarian web dimatikan (mode offline), wajib kalibrasi rendah (MODERATE_UNCERTAIN/LOW_GUESS) "
    "jika fakta spesifik lokal tidak 100% pasti dan isi 'backup_letter'."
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

_SEARCH_POLICY_RULES: dict[str, str] = {
    "auto": (
        "6. CONDITIONAL WEB SEARCH (TURN-1 IMMEDIATE TRIGGER): Keep internal thinking brief (target under ~250 tokens), "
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
        parts.append("sinonim=" + ", ".join(syns))
    if splits:
        parts.append("pecah=" + ", ".join(splits))
    if lits:
        parts.append("harfiah=" + ", ".join(lits))
    if idioms:
        parts.append("en=" + ", ".join(idioms))
    return ("[WORDPLAY_SEEDS] " + " | ".join(parts)) if parts else ""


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
        "Baca soal + A-D di gambar dan langsung isi JSON sesuai protokol."
        if r_kind == "joke"
        else (USER_VISION_PROMPT.replace("maks 18 kata", "maks 28 kata", 1) if r_kind == "pun" else USER_VISION_PROMPT)
    )
    ev = (evidence_text or "").strip()
    parts = [base]
    if ev:
        parts.append(
            f"[EXTERNAL VERIFICATION EVIDENCE]\n{ev}\n\n"
            "Gunakan bukti di atas untuk memverifikasi judul lagu, artis, atau fakta secara ketat; jangan mengarang."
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
    _append_archetype_addenda(
        parts,
        riddle_mode=riddle_mode,
        archetype_tag=archetype_tag,
        wordplay_seeds=wordplay_seeds,
        has_evidence=bool(ev),
        search_mode=search_mode,
    )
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
    clean_text = (ocr_text or "").strip() or "(teks OCR kosong)"
    ev = (evidence_text or "").strip()
    word_lim = "maks 28 kata" if r_kind in ("pun", "joke") else "maks 18 kata"
    if r_kind == "joke":
        parts = [f"Teks OCR kuis:\n```\n{clean_text}\n```"]
    else:
        parts = [
            "Teks hasil OCR dari kartu soal kuis:\n"
            f"```\n{clean_text}\n```\n\n"
            f"Baca soal serta opsi A-D dari teks OCR tersebut, verifikasi hitungan/aturan di 'reasoning' lebih dulu ({word_lim}), "
            "lalu pastikan 'letter' dan 'text' persis sama dengan kesimpulan tersebut dalam JSON ringkas urutan Reason-First "
            "(reasoning, letter, text, confidence_tier, domain, question_type, has_alt_interpretation, alt_letter, backup_letter, backup_reason) "
            "tanpa menyalin ulang soal atau daftar opsi."
        ]
    if ev:
        parts.append(
            f"[EXTERNAL VERIFICATION EVIDENCE]\n{ev}\n\n"
            "Gunakan bukti di atas untuk memverifikasi judul lagu, artis, atau fakta secara ketat; jangan mengarang."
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
        "Indonesian Shopee-quiz bidirectional lateral-joke solver. Indonesian quiz riddles use cheesy wordplay "
        "(plesetan bunyi / tebak-tebakan receh / bapak-bapak) in BOTH cross-lingual directions: "
        "(1) Forward EN trait idiom -> sounds like ID option; (2) Reverse ID option -> EN translation (or 'a '/'an ' + EN) -> sounds like ID trait synonym, "
        "plus ID wordplay, embedded syllables, or double-meaning dad-jokes, NOT serious metaphors.\n"
        "ANTI-FABRICATION RULE: Fill 'trait_id_synonyms' (4-6 ID synonyms of the prompt trait), 'idioms' (3-5 PURE English idioms; NEVER copy raw Indonesian option words into 'idioms'), "
        "and 'option_en_map' (literal concise English translation for A-D). Check ALL 4 options aloud in BOTH directions. "
        "A pun is valid ONLY when the spoken sound closely matches and makes immediate humorous sense; NEVER invent or force fake puns.\n"
        "Think <=70 bullet words. Emit ONLY valid JSON with this schema order:\n"
        '{"trait_id_synonyms":["<4-6 ID synonyms of core trait>"],'
        '"idioms":["<3-5 pure EN idioms/phrases, NEVER raw ID options>"],'
        '"option_en_map":{"A":"<en>","B":"<en>","C":"<en>","D":"<en>"},'
        '"pun_direction":"forward_en_idiom|reverse_en_option|id_wordplay|double_meaning|literal_metaphor",'
        '"pun_hits":{"<letter>":"<detected phonetic/suffix pun>"},'
        '"is_literal_metaphor":false,'
        '"punchline_strength":"EXACT_CLASSIC_PUN|PLAUSIBLE_PUN|STRETCHED_OR_LITERAL",'
        '"punchline_type":"SYLLABLE_SYNONYM_PUN|LITERALIZED_COMPONENT|DOUBLE_MEANING|PHONETIC_PUN|LITERAL_OR_METAPHOR",'
        '"question_type":"PUN_JOKE_AMBIGUOUS","confidence_tier":"HIGH_LOGIC|MODERATE_UNCERTAIN|LOW_GUESS",'
        '"letter":"A|B|C|D","answer":"<exact option text>",'
        '"alasan":"<1 crisp Indonesian sentence <=18 words>",'
        '"has_alt_interpretation":true,"alt_letter":"<competing letter or empty>",'
        '"backup_letter":"<second strongest option A-D != letter>",'
        '"backup_reason":"<1 crisp Indonesian sentence <=14 words>"}'
    )


def build_phonetic_scout_prompt(question_text: str) -> str:
    """Build ultra-fast non-thinking scout prompt returning idioms & slang for the core trait."""
    q_clean = (question_text or "").strip()
    return (
        f"Soal: {q_clean}\n"
        "Ekstrak 4-6 idiom/ekspresi Inggris dan sinonim gaul Indonesia untuk sifat/aksi utama soal (JANGAN menebak jawaban). "
        'Output ONLY JSON: {"idioms":["..."],"slang":["..."]}'
    )


@lru_cache(maxsize=4)
def build_wordplay_seeds_system_prompt() -> str:
    """Build ultra-fast non-thinking Phase-1 linguistic cue extraction prompt (never guesses answer)."""
    return (
        "Extract compact Indonesian/English wordplay cues for the question's key predicate/trait. "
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
        "Isi en_idioms dengan 2-3 idiom/terjemahan Inggris ringkas."
        if r_kind == "pun"
        else "Isi en_idioms bila relevan atau []."
    )
    return f"Soal: {q_clean}\nEkstrak blok kata kunci predikat/sifat ke JSON (jangan menebak jawaban). {en_note}"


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
        "5. REASON-FIRST JSON (NO QUESTION/OPTIONS COPY): Write 'reasoning' first (single plain-text sentence <=18 words in the question's language), "
        "then match 'letter' and 'text' to it. Keys in exact order: "
        '{"reasoning": "<1 crisp sentence <=18 words>", "letter": "A|B|C|D", "text": "<exact option text>", '
        f'"confidence_tier": "{"|".join(CONFIDENCE_TIERS)}", "domain": "{"|".join(DOMAIN_ENUM)}", '
        f'"question_type": "{"|".join(QUESTION_TYPE_ENUM)}", "has_alt_interpretation": false, "alt_letter": "", '
        '"backup_letter": "<strongest backup != letter if unsure, else empty>", '
        '"backup_reason": "<1-sentence Indonesian rationale or empty>"}. '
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
        "backup_letter (!=letter), and 'Tidak yakin / perlu cek layar'.\n"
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
    archetype_tag: str = "",
    search_mode: str = "auto",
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
    parts.append("Keluarkan HANYA objek JSON pre-solve yang valid.")
    return "\n\n".join(parts)
