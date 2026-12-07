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
    "[Audit 7-Lensa Plesetan A-D (pikir <=95 kata):]\n"
    "1) Uji SEMUA opsi A, B, C, D berurutan terhadap [WORDPLAY_SEEDS]—jangan berhenti di ide pertama.\n"
    "2) Cek 7 mekanisme umum: (1) idiom/bunyi EN-ID; (2) akar slang + akhiran (-in/-an) & mengeja pelafalan Indonesia / singkatan; (3) akhiran/suku kata berbunyi sapaan/aksi Indonesia; "
    "(4) bahan tersembunyi/bidak/sub-komponen lalu uji bunyi & harfiahnya; (5) nama mirip bunyi + warna/atribut; "
    "(6) geser 1 vokal/acara/sains bermakna ganda; (7) jebakan urutan kata atau metafora lokasi fisik pada teks soal.\n"
    "TOLAK pemecahan suku kata, akronim mengada-ada, atau hanya kemiripan bunyi ucapan yang tidak lazim; pilih pun natural yang langsung klik. "
    "3) Kembalikan JSON ringkas: letter, answer, backup_letter, backup_reason (<=14 kata alasan opsi ke-2), "
    "alasan (1 kalimat mekanisme pun), confidence_tier, question_type='PUN_JOKE_AMBIGUOUS', "
    "has_alt_interpretation=true, alt_letter, punchline_type, "
    "punchline_strength (EXACT_CLASSIC_PUN|PLAUSIBLE_PUN|STRETCHED_OR_LITERAL), en_idioms, phonetic_hits."
)

RIDDLE_JOKE_USER_ADDENDUM = (
    "[Audit 7-Lensa Receh A-D (pikir <=95 kata):]\n"
    "1) Uji SEMUA opsi A, B, C, D berurutan terhadap [WORDPLAY_SEEDS]—jangan berhenti di ide pertama.\n"
    "2) Cek 7 mekanisme umum: (1) idiom/bunyi EN-ID; (2) akar slang 2-suku-kata + (-in/-an); (3) suku kata/akhiran berbunyi sapaan/aksi; "
    "(4) bahan tersembunyi/komponen harfiah/bidak khas opsi lalu cek bunyi & harfiahnya; (5) ganti nama mirip bunyi + atribut; "
    "(6) geser vokal/acara/makna ganda sains; (7) jebakan urutan harfiah soal.\n"
    "TOLAK akronim mengada-ada atau pemecahan suku kata paksaan; pilih logika receh natural yang langsung klik. "
    "3) Kembalikan JSON ringkas: letter, answer, backup_letter, backup_reason (<=14 kata alasan opsi ke-2), "
    "alasan (1 kalimat mekanisme pun), confidence_tier, question_type='PUN_JOKE_AMBIGUOUS', "
    "has_alt_interpretation=true, alt_letter, punchline_type, "
    "punchline_strength (EXACT_CLASSIC_PUN|PLAUSIBLE_PUN|STRETCHED_OR_LITERAL)."
)

EMOJI_VISUAL_ADDENDUM = (
    "[Aturan Teka-Teki Emoji/Visual]: Baca SEMUA emoji dari kiri ke kanan secara cermat (ikon objek, ekspresi, aksi, latar, tempat); "
    "rangkai makna visual atau plot yang terbentuk lalu petakan ke judul/istilah paling tepat pada opsi A-D tanpa menebak acak."
)

LYRIC_TRANSLATION_ADDENDUM = (
    "[Protokol Lirik Terjemahan Anti-Halusinasi]: 1) Terjemahkan balik kutipan lirik secara mental ke teks asli Indonesia/Inggris "
    "(uji padanan harfiah maupun puitis); 2) Cocokkan HANYA dengan lagu hits nyata milik tiap opsi A-D—DILARANG keras mengarang judul lagu fiktif; "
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
    "[Aturan Fakta Spesifik/Lokal]: Utamakan verifikasi dari [EXTERNAL VERIFICATION EVIDENCE] bila tersedia. "
    "Jika tidak ada bukti eksternal yang meyakinkan atau ragu, JANGAN pilih VERIFIED_FACT—set confidence_tier="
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
        if raw.startswith("niche_local_trivia:") or raw == "niche_local_trivia":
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
        "Indonesian lateral-joke solver. Think in <=80 bullet words; reject forced syllable-splits or invented acronyms; prefer natural everyday Indonesian pun. Emit ONLY valid JSON:\n"
        '{"letter":"A|B|C|D","answer":"<exact option text>",'
        '"alasan":"<1 crisp Indonesian sentence <=20 words naming exact wordplay/literal punchline>",'
        '"confidence_tier":"HIGH_LOGIC|MODERATE_UNCERTAIN|LOW_GUESS",'
        '"punchline_type":"SYLLABLE_SYNONYM_PUN|LITERALIZED_COMPONENT|DOUBLE_MEANING|PHONETIC_PUN|LITERAL_OR_METAPHOR",'
        '"question_type":"PUN_JOKE_AMBIGUOUS","has_alt_interpretation":true,"alt_letter":"<literal decoy letter or empty>",'
        '"backup_letter":"<second strongest option != letter or empty>",'
        '"backup_reason":"<1 crisp sentence <=14 words why 2nd option is plausible or empty>"}'
    )


@lru_cache(maxsize=4)
def build_wordplay_seeds_system_prompt() -> str:
    """Build ultra-fast non-thinking Phase-1 linguistic cue extraction prompt (never guesses answer)."""
    return (
        "Extract compact Indonesian/English wordplay cues for the question's key predicate/trait. "
        "NEVER guess any quiz answer. Output ONLY valid JSON:\n"
        '{"slang_roots":["<4-6 everyday Indonesian colloquial/gaul synonyms, 2-syllable clipped slang roots, & -in/nge- verbs>"],'
        '"syllable_puns":["<4-5 phonetic splits or 2-word everyday Indonesian action phrases from those roots>"],'
        '"literal_traits":["<2-3 literalized physical twists of the superlative/trait>"],'
        '"en_idioms":["<2-3 English idioms if pun else []>"]}'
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
        "5. REASON-FIRST COMPACT JSON (NO QUESTION/OPTIONS TRANSCRIPTION): Derive your conclusion inside 'reasoning' FIRST, "
        "then set 'letter' and 'text' to match THAT EXACT conclusion without contradiction. "
        "ALWAYS write 'reasoning' as a single plain-text sentence (never a dict or list) in the SAME language as the question: "
        "English questions MUST have English reasoning; Indonesian questions MUST have Indonesian reasoning. Emit keys in this EXACT Reason-First order: "
        '{"reasoning": "<1 crisp sentence MAX 18 words in the SAME language as the question verifying the rule/calc/pun first>", '
        '"letter": "A|B|C|D", "text": "<exact option text matching the reasoning conclusion without translating>", '
        f'"confidence_tier": "{"|".join(CONFIDENCE_TIERS)}", "domain": "{"|".join(DOMAIN_ENUM)}", '
        f'"question_type": "{"|".join(QUESTION_TYPE_ENUM)}", "has_alt_interpretation": false, "alt_letter": "", '
        '"backup_letter": "<strongest backup option != letter whenever unsure or competing, else empty>", '
        '"backup_reason": "<concise 1-sentence Indonesian rationale for backup option or empty>"}. '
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
        "'LOW_GUESS', set has_alt_interpretation=true, fill 'backup_letter' (!= letter), and state 'Tidak yakin / perlu cek layar'. "
        "NEVER use VERIFIED_FACT for local/niche pop-culture or campaign trivia if uncertain or unverified offline. Reserve 'HIGH_LOGIC' for solid multi-step deductions.\n"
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
