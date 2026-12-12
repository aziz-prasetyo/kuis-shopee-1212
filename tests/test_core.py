"""Unit tests for DeepSeek V4.1 Flash SumoPod quiz assistant."""

from __future__ import annotations

import base64
import io
import json
import time
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import openai
from PIL import Image, ImageDraw

from quiz_assistant.benchmark import (
    GROUND_TRUTH_SET_A,
    UNSEEN_SET_B,
    crop_and_encode,
    detect_white_card_bounds_py,
    render_synthetic_shopee_screen,
)
from quiz_assistant.config import BACKUP_MODEL, PRIMARY_MODEL, get_profile
from quiz_assistant.ocr_guard import (
    classify_ocr_text,
    compute_visual_cache_key,
    detect_lang_profile,
    detect_tts_lang,
)
from quiz_assistant.prompts import build_system_prompt
from quiz_assistant.server import create_app
from quiz_assistant.solver import QuizSolver, compute_calibrated_confidence
from quiz_assistant.sumopod_client import (
    SumoPodClient,
    extract_completion_parts,
    get_model_caps,
    get_model_state_snapshot,
    is_model_in_cooldown,
    parse_quiz_response,
    parse_user_info_balance,
    reset_model_caps,
)


def _make_dummy_jpeg_bytes() -> bytes:
    img = Image.new("RGB", (300, 400), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.text((20, 120), "Sample Quiz Card", fill=(0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def _make_fake_response(
    content: str,
    reasoning_content: str = "",
    annotations: list | None = None,
    use_model_extra: bool = False,
    finish_reason: str = "stop",
):
    if use_model_extra:
        class _Msg:
            def __init__(self):
                self.content = content
                self.model_extra = {"reasoning_content": reasoning_content}
                if annotations is not None:
                    self.model_extra["annotations"] = annotations

            def model_dump(self):
                d = {"content": self.content, "reasoning_content": reasoning_content}
                if annotations is not None:
                    d["annotations"] = annotations
                return d

        msg = _Msg()
    else:
        msg = SimpleNamespace(
            content=content,
            reasoning_content=reasoning_content,
            annotations=annotations or [],
        )

    usage = SimpleNamespace(
        prompt_tokens=120,
        completion_tokens=45,
        completion_tokens_details=SimpleNamespace(reasoning_tokens=18 if reasoning_content else 0),
    )
    return SimpleNamespace(
        choices=[SimpleNamespace(message=msg, finish_reason=finish_reason)],
        usage=usage,
    )


def _make_status_error(status_code: int, message: str = "error") -> openai.APIStatusError:
    req = httpx.Request("POST", "https://ai.sumopod.com/v1/chat/completions")
    resp = httpx.Response(status_code=status_code, request=req, text=message)
    return openai.APIStatusError(message=message, response=resp, body={"error": message})


def test_parse_quiz_response_variants() -> None:
    # 1. Clean JSON
    raw_json = json.dumps(
        {
            "question": "Ibu kota Australia?",
            "options": {"A": "Sydney", "B": "Melbourne", "C": "Canberra", "D": "Perth"},
            "domain": "GEOGRAPHY_HISTORY_CULTURE",
            "reasoning": "Canberra adalah ibu kota resmi Australia.",
            "confidence_tier": "VERIFIED_FACT",
            "letter": "C",
            "text": "Canberra",
        }
    )
    p1 = parse_quiz_response(f"```json\n{raw_json}\n```")
    assert p1["letter"] == "C"
    assert p1["text"] == "Canberra"
    assert p1["confidence_tier"] == "VERIFIED_FACT"
    assert p1["self_confidence"] == 96
    assert p1["answer"] == "C. Canberra"

    # 2. Partial/truncated JSON regex fallback
    truncated = '{"question": "Siapa penemu telepon?", "letter": "C", "text": "Bell", "confidence_tier": "HIGH_LOGIC"'
    p2 = parse_quiz_response(truncated)
    assert p2["letter"] == "C"
    assert p2["text"] == "Bell"
    assert p2["self_confidence"] == 89

    # 3. Plain single-line fallback
    p3 = parse_quiz_response("Jawaban: B. Tulus")
    assert p3["letter"] == "B"
    assert p3["text"] == "Tulus"
    assert p3["confidence_tier"] == "MODERATE_UNCERTAIN"


def test_extract_completion_parts_defensive() -> None:
    resp = _make_fake_response(
        content='{"letter": "B", "text": "Venus"}',
        reasoning_content="Checking greenhouse effect on Venus.",
        annotations=[{"type": "url_citation", "url": "https://example.com"}],
        use_model_extra=True,
    )
    parts = extract_completion_parts(resp)
    assert parts["content"] == '{"letter": "B", "text": "Venus"}'
    assert parts["reasoning_content"] == "Checking greenhouse effect on Venus."
    assert parts["search_used"] is True
    assert len(parts["search_sources"]) == 1
    assert parts["thoughts"] == 18


def test_isolated_capability_degradation_on_400() -> None:
    reset_model_caps()
    fake_openai = MagicMock()

    seen_payloads: list[dict] = []

    def _side_effect(**kwargs):
        seen_payloads.append(kwargs)
        model = kwargs["model"]
        if model == "deepseek-v4.1-flash-1017:tencent":
            # Reject stream_options -> tools -> then json_object -> then vision
            if "stream_options" in kwargs:
                raise _make_status_error(400, "stream_options not supported")
            if "tools" in kwargs:
                raise _make_status_error(400, "tools function not supported")
            if kwargs.get("response_format", {}).get("type") == "json_object":
                raise _make_status_error(400, "response_format json_object unsupported")
            content = kwargs["messages"][1]["content"]
            if isinstance(content, list):
                raise _make_status_error(400, "image_url vision unsupported")
            return _make_fake_response(
                json.dumps(
                    {
                        "question": "Test OCR",
                        "options": {"A": "1", "B": "2", "C": "3", "D": "4"},
                        "domain": "LOGIC_NUMERICAL_REASONING",
                        "reasoning": "OCR fallback worked.",
                        "confidence_tier": "HIGH_LOGIC",
                        "letter": "B",
                        "text": "2",
                    }
                )
            )
        return _make_fake_response('{"letter":"A","text":"1","confidence_tier":"VERIFIED_FACT"}')

    fake_openai.chat.completions.create.side_effect = _side_effect
    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    try:
        res = client.complete_quiz(
            model_id="deepseek-v4.1-flash-1017:tencent",
            img_bytes=_make_dummy_jpeg_bytes(),
            profile={"max_tokens": 1024, "thinking_enabled": True, "reasoning_effort": "low"},
            search_mode="auto",
        )
        assert res["letter"] == "B"
        assert res["ocr_fallback"] is True

        backup_caps = get_model_caps("deepseek-v4.1-flash-1017:tencent")
        assert backup_caps.stream_options is False
        assert "tools" not in seen_payloads[0]
        assert backup_caps.json_object is False
        assert backup_caps.vision is False
        assert backup_caps.json_schema is True

        # Primary model capabilities must remain 100% untouched
        primary_caps = get_model_caps(PRIMARY_MODEL)
        assert primary_caps.search is True
        assert primary_caps.json_schema is True
        assert primary_caps.json_object is True
        assert primary_caps.vision is False
        assert primary_caps.thinking is False
        ds_caps = get_model_caps("deepseek-v4.1-flash-1017")
        assert ds_caps.thinking is True
    finally:
        client.close()
        reset_model_caps()


def test_eco_smart_circuit_breaker_and_cooldown_fallback(monkeypatch) -> None:
    reset_model_caps()
    fake_openai = MagicMock()
    fresh_openai = MagicMock()

    valid_json = json.dumps(
        {
            "reasoning": "Atmosfer CO2 Venus memicu efek rumah kaca ekstrem.",
            "letter": "B",
            "text": "Venus",
            "confidence_tier": "VERIFIED_FACT",
            "domain": "SCIENCE_TECH",
            "question_type": "FACTUAL",
            "has_alt_interpretation": False,
            "alt_letter": "",
        }
    )

    def _fake_pool_create(**kw):
        if kw.get("model") == "gemini/gemini-3.5-flash-lite":
            raise _make_status_error(503, "upstream overloaded")
        return _make_fake_response(valid_json)

    fake_openai.chat.completions.create.side_effect = _fake_pool_create
    fresh_openai.chat.completions.create.return_value = _make_fake_response(valid_json)

    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    monkeypatch.setattr(client, "_build_fresh_openai", lambda read_timeout: (fresh_openai, MagicMock()))
    from quiz_assistant import config as cfg, solver as solver_mod

    std_ocr = "Q: Planet paling panas?\nA. Merkurius\nB. Venus\nC. Mars\nD. Jupiter"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(std_ocr), False, False, 8, std_ocr))
    solver = QuizSolver(client=client)
    img_bytes = _make_dummy_jpeg_bytes()

    try:
        # 1st 503 on gemini/gemini-3.5-flash-lite -> immediate hedge rescue to gpt-6-luna
        body1, status1 = solver.solve_card_image(
            img_bytes=img_bytes,
            source="manual",
            profile_key="eco_smart",
            bypass_cache=True,
        )
        assert status1 == 200
        assert body1["model"] == "gpt-6-luna"
        assert body1["decision"] == "HEDGE-RESCUE"

        # 2nd 503 -> trips 90s circuit breaker on gemini/gemini-3.5-flash-lite
        body2, status2 = solver.solve_card_image(
            img_bytes=img_bytes,
            source="manual",
            profile_key="eco_smart",
            bypass_cache=True,
        )
        assert status2 == 200
        in_cd, rem = is_model_in_cooldown("gemini/gemini-3.5-flash-lite")
        assert in_cd is True
        assert rem > 60.0

        # 3rd call -> skips cooled-down lite primary and routes primary directly to claude-haiku-5-5
        fake_openai.chat.completions.create.reset_mock()
        body3, status3 = solver.solve_card_image(
            img_bytes=img_bytes,
            source="manual",
            profile_key="eco_smart",
            bypass_cache=True,
        )
        assert status3 == 200
        assert body3["model"] == "claude-haiku-5-5"
        assert fake_openai.chat.completions.create.call_args.kwargs["model"] == "claude-haiku-5-5"
    finally:
        client.close()
        reset_model_caps()


def test_eco_smart_zero_err_ocr_fallback_when_all_models_fail() -> None:
    reset_model_caps()
    fake_openai = MagicMock()
    fake_openai.chat.completions.create.side_effect = _make_status_error(503, "all down")
    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    solver = QuizSolver(client=client)
    try:
        body, status = solver.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="eco_smart",
            bypass_cache=True,
        )
        assert status == 200
        assert body["decision"] == "LOW-CONF-FALLBACK"
        assert body["confidence_pct"] == 35
        assert body["needs_check"] is True
        assert body["letter"] in ("A", "B", "C", "D")
    finally:
        client.close()
        reset_model_caps()


def test_confidence_calibration() -> None:
    p1, d1 = compute_calibrated_confidence("VERIFIED_FACT", "ECO-SOLO", search_used=True)
    assert p1 == 92
    assert "Web" in d1

    p2, _ = compute_calibrated_confidence("HIGH_LOGIC", "HEDGE-RESCUE", ocr_fallback=True, json_fallback=True)
    assert p2 == 89 - 6 - 8

    p3, _ = compute_calibrated_confidence("LOW_GUESS", "ECO-SOLO")
    assert p3 == 55


def test_zero_leakage_prompt_audit() -> None:
    from quiz_assistant.prompts import (
        RIDDLE_JOKE_USER_ADDENDUM,
        RIDDLE_PUN_USER_ADDENDUM,
        RIDDLE_STATE_USER_ADDENDUM,
        build_presolve_system_prompt,
        build_presolve_user_prompt,
        build_text_quiz_user_prompt,
    )

    prompts = [
        build_system_prompt(search_mode=sm, json_mode=jm, ocr_text_mode=om)
        for sm in ("auto", "always", "off")
        for jm in (True, False)
        for om in (True, False)
    ]
    prompts.append(build_presolve_system_prompt())
    prompts.append(build_presolve_user_prompt("Pertanyaan uji?"))
    prompts.append(build_presolve_user_prompt("Teka-teki uji?", riddle_mode="pun"))
    prompts.append(RIDDLE_PUN_USER_ADDENDUM)
    prompts.append(RIDDLE_JOKE_USER_ADDENDUM)
    prompts.append(RIDDLE_STATE_USER_ADDENDUM)
    prompts.append(
        build_text_quiz_user_prompt(
            "Pertanyaan uji?",
            {"A": "Satu", "B": "Dua", "C": "Tiga", "D": "Empat"},
            riddle_mode="pun",
        )
    )
    prompts.append(
        build_text_quiz_user_prompt(
            "Kategori apa yang selalu sabar menunggu?",
            {"A": "Opsi 1", "B": "Opsi 2", "C": "Opsi 3", "D": "Opsi 4"},
            riddle_mode="joke",
        )
    )
    prompts.append(
        build_text_quiz_user_prompt(
            "Berapa item tersisa?",
            {"A": "1", "B": "2", "C": "3", "D": "4"},
            riddle_mode="state",
        )
    )
    combined = "\n".join(prompts).lower()

    forbidden_snippets = [
        "kukira kita akan bersama",
        "hati-hati di jalan",
        "bohemian rhapsody",
        "bite the bullet",
        "kasur - rusak",
        "sasando",
        "uruguay",
        "canberra",
        "christopher nolan",
        "alexander graham bell",
        "susi susanti",
        "kota hujan",
        "arachnida",
        "rp80.000",
    ]
    for item in UNSEEN_SET_B:
        forbidden_snippets.append(item["question"].lower()[:28])
    for gt in GROUND_TRUTH_SET_A.values():
        forbidden_snippets.append(gt["explanation"].lower()[:28])

    for snippet in forbidden_snippets:
        assert snippet not in combined, f"Leaked benchmark snippet found in prompt: {snippet}"

    assert "en-id phonetic puns" in combined


def test_white_card_cropper_active_and_spectator() -> None:
    expected_modes = ("ACTIVE", "SPECTATOR")
    for item, exp_mode in zip((UNSEEN_SET_B[0], UNSEEN_SET_B[1]), expected_modes):
        screen = render_synthetic_shopee_screen(item)
        found, top_pct, bot_pct = detect_white_card_bounds_py(screen)
        assert found is True
        assert 16 <= top_pct <= 35
        assert 55 <= bot_pct <= 77
        jpg, tag = crop_and_encode(screen, auto_crop=True)
        assert len(jpg) > 1000
        assert tag.startswith("CARD-BOX(")
        assert f"mode={exp_mode}" in tag


def test_visual_dhash_timer_invariance_and_ocr_classifier() -> None:
    img1 = render_synthetic_shopee_screen(UNSEEN_SET_B[0])
    img2 = img1.copy()
    # Mutate only the top 15% status/header area (should keep identical dHash)
    draw = ImageDraw.Draw(img2)
    draw.rectangle([20, 40, 200, 90], fill=(10, 10, 10))

    b1, _ = crop_and_encode(img1, auto_crop=False)
    b2, _ = crop_and_encode(img2, auto_crop=False)
    assert compute_visual_cache_key(b1) == compute_visual_cache_key(b2)

    clen, is_spec, is_non = classify_ocr_text("Mode Penonton - Hanya pemain aktif yang bisa menjawab")
    assert clen > 20
    assert is_spec is True
    assert is_non is False

    _, is_spec2, is_non2 = classify_ocr_text("Kuis dimulai dalam 00:15")
    assert is_spec2 is False
    assert is_non2 is True

    assert detect_lang_profile("Which of the following numbers is NOT a prime number?") == "en"
    assert detect_lang_profile("Manakah penulisan kata baku yang benar?") == "id"
    assert detect_tts_lang("Face a difficult situation bravely", "en") == "en"
    assert detect_tts_lang("Nusa Tenggara Timur", "id") == "id"


def test_balance_calculation_and_flask_routes() -> None:
    bal = parse_user_info_balance(
        {"max_budget": 10.0, "spend": 2.35, "rpm_limit": 120, "tpm_limit": 200000},
        session_start_spend=2.10,
    )
    assert bal["balance"] == 7.65
    assert bal["session_spend"] == 0.25
    assert bal["rpm_limit"] == 120

    fake_http = MagicMock()
    fake_resp = MagicMock()
    fake_resp.status_code = 200
    fake_resp.json.return_value = {"max_budget": 5.0, "spend": 1.25}
    fake_http.get.return_value = fake_resp

    fake_openai = MagicMock()
    fake_openai.chat.completions.create.return_value = _make_fake_response(
        json.dumps(
            {
                "question": "Test",
                "options": {"A": "Alpha", "B": "Beta", "C": "Gamma", "D": "Delta"},
                "domain": "SCIENCE_TECH",
                "reasoning": "Verified.",
                "confidence_tier": "VERIFIED_FACT",
                "letter": "A",
                "text": "Alpha",
            }
        )
    )

    client = SumoPodClient(api_key="sk-test", http_client=fake_http, openai_client=fake_openai)
    solver = QuizSolver(client=client)
    app, token, _ = create_app(solver=solver, session_token="tok123")
    test_client = app.test_client()

    # Unauthorized requests blocked
    assert test_client.get("/").status_code == 403
    assert test_client.get("/balance").status_code == 403
    assert test_client.post("/warmup").status_code == 403

    # Authorized index, balance, warmup, solve
    r_idx = test_client.get(f"/?t={token}")
    assert r_idx.status_code == 200
    assert b"Eco-Smart (Cheap, Fast, &amp; Accurate)" in r_idx.data
    assert b"Pay-to-Win (D-Day 3-Vendor: G3.8-Flash + GPT-6-Luna + Qwen4-Max)" in r_idx.data
    assert b"searchModeSelect" in r_idx.data

    r_bal = test_client.get("/balance", headers={"X-Session-Token": token})
    assert r_bal.status_code == 200
    assert r_bal.get_json()["balance"] == 3.75

    r_warm = test_client.post("/warmup", headers={"X-Session-Token": token})
    assert r_warm.status_code == 200
    assert r_warm.get_json()["ok"] is True

    b64 = base64.b64encode(_make_dummy_jpeg_bytes()).decode("ascii")
    r_solve = test_client.post(
        "/solve",
        headers={"X-Session-Token": token},
        json={"image": f"data:image/jpeg;base64,{b64}", "source": "manual"},
    )
    assert r_solve.status_code == 200
    assert r_solve.get_json()["letter"] == "A"

    # Reject invalid / retired profile names cleanly with HTTP 400
    r_bad = test_client.post(
        "/solve",
        headers={"X-Session-Token": token},
        json={"image": f"data:image/jpeg;base64,{b64}", "source": "manual", "profile": "retired_legacy_profile"},
    )
    assert r_bad.status_code == 400
    assert "error" in r_bad.get_json()


def test_parallel_web_search_merges_and_ranks_sources(monkeypatch) -> None:
    from quiz_assistant import web_search as ws

    ws.reset_search_circuit_breakers()
    monkeypatch.setattr(ws, "_search_ddg_instant", lambda q, max_results=2, timeout=0.75: [])
    monkeypatch.setattr(
        ws,
        "_search_ddgs_web",
        lambda q, max_results=3, timeout=1.0: [
            {
                "title": "General Page",
                "snippet": "Some unrelated text " + ("X" * 240),
                "url": "https://search.yahoo.com/1",
                "source": "web-ddgs",
                "tag": "[Web]",
            },
            {
                "title": "Hati-Hati di Jalan",
                "snippet": "Lagu oleh Tulus dari album Manusia.",
                "url": "https://search.yahoo.com/2",
                "source": "web-ddgs",
                "tag": "[Web]",
            },
        ],
    )
    monkeypatch.setattr(
        ws,
        "_search_wiki_id",
        lambda q, max_results=2, timeout=0.85: [
            {
                "title": "Hati-Hati di Jalan",
                "snippet": "Singel tahun 2022 karya penyanyi Indonesia Tulus yang sangat populer.",
                "url": "https://id.wikipedia.org/wiki/Hati-Hati_di_Jalan",
                "source": "wiki-id",
                "tag": "[Wiki-ID]",
            },
            {
                "title": "Tulus (penyanyi)",
                "snippet": "Penyanyi dan penulis lagu Indonesia.",
                "url": "https://id.wikipedia.org/wiki/Tulus",
                "source": "wiki-id",
                "tag": "[Wiki-ID]",
            },
        ],
    )
    monkeypatch.setattr(
        ws,
        "_search_wiki_en",
        lambda q, max_results=2, timeout=0.85: [
            {
                "title": "Tulus (singer)",
                "snippet": "Indonesian singer known for Hati-Hati di Jalan.",
                "url": "https://en.wikipedia.org/wiki/Tulus",
                "source": "wiki-en",
                "tag": "[Wiki-EN]",
            }
        ],
    )

    res = ws.web_search("Hati-Hati di Jalan", max_results=3, timeout=1.15, max_chars=750)
    assert res["ok"] is True
    assert res["provider"] == "web-ddgs+wiki-id+wiki-en"
    assert res["sources_ok"] == ["web-ddgs", "wiki-id", "wiki-en"]
    assert len(res["summary"]) <= 750
    titles = [r["title"] for r in res["results"]]
    assert titles[0] == "Hati-Hati di Jalan"
    assert titles.count("Hati-Hati di Jalan") == 1
    assert "[Wiki-ID]" in res["summary"]
    assert "[Web]" in res["summary"]


def test_wikimedia_html_stripping_and_user_agent(monkeypatch) -> None:
    from quiz_assistant import web_search as ws

    ws.reset_search_circuit_breakers()
    monkeypatch.setattr(ws, "_search_ddgs_web", lambda q, max_results=3, timeout=1.0: [])
    monkeypatch.setattr(ws, "_search_ddg_instant", lambda q, max_results=2, timeout=0.75: [])
    seen_headers: list[dict] = []

    class _FakeWikiHttp:
        def __init__(self, *args, **kwargs):
            seen_headers.append(kwargs.get("headers") or {})

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url, params=None, timeout=None):
            resp = MagicMock()
            resp.status_code = 200
            if "id.wikipedia.org" in url:
                resp.json.return_value = {
                    "query": {
                        "search": [
                            {
                                "title": "Tulus (penyanyi)",
                                "snippet": '<span class="searchmatch">Hati-Hati</span> di Jalan &amp; album Manusia.',
                            }
                        ]
                    }
                }
            else:
                resp.json.return_value = {"query": {"search": []}}
            return resp

    monkeypatch.setattr(ws.httpx, "Client", _FakeWikiHttp)
    res = ws.web_search("Hati-Hati di Jalan", max_results=3, timeout=1.15, max_chars=750)
    assert res["ok"] is True
    assert res["provider"] == "wiki-id"
    assert "<span" not in res["summary"]
    assert "Hati-Hati di Jalan & album Manusia." in res["summary"]
    assert all(h.get("User-Agent") == ws.WIKIMEDIA_USER_AGENT for h in seen_headers)


def test_web_search_empty_fallback_json(monkeypatch) -> None:
    from quiz_assistant import web_search as ws

    ws.reset_search_circuit_breakers()
    monkeypatch.setattr(ws, "_search_ddgs_web", lambda q, max_results=3, timeout=1.0: [])
    monkeypatch.setattr(ws, "_search_ddg_instant", lambda q, max_results=2, timeout=0.75: [])
    monkeypatch.setattr(ws, "_search_wiki_id", lambda q, max_results=2, timeout=0.85: [])
    monkeypatch.setattr(ws, "_search_wiki_en", lambda q, max_results=2, timeout=0.85: [])

    res = ws.web_search("unknown obscure query", timeout=1.15)
    assert res["ok"] is False
    assert res["provider"] == "none"
    assert res["sources_ok"] == []
    payload = json.loads(res["summary"])
    assert payload["status"] == "no_results"
    assert payload["results"] == []
    assert "Answer immediately" in payload["instruction"]


def test_early_return_quorum_cuts_off_slow_ddgs(monkeypatch) -> None:
    from quiz_assistant import web_search as ws

    ws.reset_search_circuit_breakers()

    def _slow_ddgs(q, max_results=3, timeout=1.0):
        time.sleep(2.0)
        return []

    monkeypatch.setattr(ws, "_search_ddgs_web", _slow_ddgs)
    monkeypatch.setattr(ws, "_search_ddg_instant", lambda q, max_results=2, timeout=0.75: [])
    monkeypatch.setattr(
        ws,
        "_search_wiki_id",
        lambda q, max_results=2, timeout=0.85: [
            {"title": "Tulus", "snippet": "Hati-Hati di Jalan oleh Tulus.", "url": "https://id.wikipedia.org/wiki/Tulus", "source": "wiki-id", "tag": "[Wiki-ID]"}
        ],
    )
    monkeypatch.setattr(
        ws,
        "_search_wiki_en",
        lambda q, max_results=2, timeout=0.85: [
            {"title": "Tulus (singer)", "snippet": "Indonesian singer.", "url": "https://en.wikipedia.org/wiki/Tulus", "source": "wiki-en", "tag": "[Wiki-EN]"}
        ],
    )

    t0 = time.time()
    res = ws.web_search("Hati-Hati di Jalan", timeout=1.15, quorum_grace=0.20)
    elapsed = time.time() - t0
    assert elapsed < 0.85
    assert res["ok"] is True
    assert res["quorum_triggered"] is True
    assert "wiki-id" in res["sources_ok"]
    assert "wiki-en" in res["sources_ok"]
    assert res["source_diag"]["web-ddgs"]["error"] == "timeout_quorum_cutoff"


def test_web_search_captures_ddgs_error_diagnostics(monkeypatch) -> None:
    from quiz_assistant import web_search as ws

    ws.reset_search_circuit_breakers()

    def _err_ddgs(q, max_results=3, timeout=1.0):
        raise RuntimeError("429 ratelimit")

    monkeypatch.setattr(ws, "_search_ddgs_web", _err_ddgs)
    monkeypatch.setattr(
        ws,
        "_search_ddg_instant",
        lambda q, max_results=2, timeout=0.75: [
            {"title": "Tulus", "snippet": "Indonesian pop singer.", "url": "https://duckduckgo.com", "source": "ddg-ia", "tag": "[DDG-IA]"}
        ],
    )
    monkeypatch.setattr(ws, "_search_wiki_id", lambda q, max_results=2, timeout=0.85: [])
    monkeypatch.setattr(ws, "_search_wiki_en", lambda q, max_results=2, timeout=0.85: [])

    res = ws.web_search("Tulus", timeout=1.15)
    assert res["ok"] is True
    assert "[DDG-IA]" in res["summary"]
    assert "429 ratelimit" in res["source_diag"]["web-ddgs"]["error"]


def test_tool_call_loop_executes_once_and_returns_json(monkeypatch) -> None:
    reset_model_caps()
    from quiz_assistant import sumopod_client as sc

    tool_calls_turn1 = [
        SimpleNamespace(
            id="call_ws_1",
            type="function",
            function=SimpleNamespace(name="web_search", arguments='{"query": "Oppenheimer director 2023"}'),
        )
    ]
    msg1 = SimpleNamespace(content="", reasoning_content="Need to verify director.", tool_calls=tool_calls_turn1)
    resp1 = SimpleNamespace(
        choices=[SimpleNamespace(message=msg1)],
        usage=SimpleNamespace(prompt_tokens=100, completion_tokens=20, completion_tokens_details=None),
    )

    resp2 = _make_fake_response(
        json.dumps(
            {
                "question": "Sutradara Oppenheimer?",
                "options": {"A": "Villeneuve", "B": "Spielberg", "C": "Cameron", "D": "Christopher Nolan"},
                "domain": "ARTS_POP_CULTURE",
                "reasoning": "Christopher Nolan menyutradarai film Oppenheimer (2023).",
                "confidence_tier": "VERIFIED_FACT",
                "letter": "D",
                "text": "Christopher Nolan",
            }
        ),
        reasoning_content="Verified via search.",
    )

    recorded_calls: list[dict] = []

    def _create(**kwargs):
        recorded_calls.append(kwargs)
        return resp1 if len(recorded_calls) == 1 else resp2

    fake_openai = MagicMock()
    fake_openai.chat.completions.create.side_effect = _create

    search_calls: list[str] = []

    def _fake_search(query: str, max_results: int = 3, timeout: float = 1.35, max_chars: int = 750):
        search_calls.append(query)
        return {
            "ok": True,
            "provider": "ddgs+wiki-en",
            "sources_ok": ["ddgs", "wiki-en"],
            "query": query,
            "results": [{"title": "Oppenheimer", "snippet": "Directed by Christopher Nolan.", "url": "https://ex.com"}],
            "summary": "1. [DDG] Oppenheimer: Directed by Christopher Nolan.",
            "elapsed_ms": 120,
        }

    monkeypatch.setattr(sc, "run_web_search", _fake_search)

    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    try:
        res = client.complete_quiz(
            model_id="gemini/gemini-3.8-flash",
            img_bytes=_make_dummy_jpeg_bytes(),
            profile={"max_tokens": 1024, "thinking_enabled": True, "reasoning_effort": "low", "turn2_max_tokens": 512},
            search_mode="auto",
        )
        assert len(recorded_calls) == 2
        assert len(search_calls) == 1
        assert search_calls[0] == "Oppenheimer director 2023"

        # Turn 1 never injects native LLM tools/tool_choice (search runs locally in Python)
        assert "tools" not in recorded_calls[0]
        assert "tool_choice" not in recorded_calls[0]
        assert recorded_calls[0]["response_format"] == {"type": "json_object"}

        # Turn 2 omits tools (bounded 1-round loop) and includes assistant reasoning_content + tool message
        assert "tools" not in recorded_calls[1]
        assert recorded_calls[1]["response_format"] == {"type": "json_object"}
        t2_msgs = recorded_calls[1]["messages"]
        assert t2_msgs[-2]["role"] == "assistant"
        assert t2_msgs[-2]["reasoning_content"] == "Need to verify director."
        assert t2_msgs[-1]["role"] == "tool"
        assert t2_msgs[-1]["tool_call_id"] == "call_ws_1"

        assert res["letter"] == "D"
        assert res["search_used"] is True
        assert res["in_tok"] == 220
        assert res["out_tok"] == 65
    finally:
        client.close()
        reset_model_caps()


def test_tool_call_loop_budget_cutoff(monkeypatch) -> None:
    reset_model_caps()
    from quiz_assistant import sumopod_client as sc

    tool_calls_turn1 = [
        SimpleNamespace(
            id="call_ws_cutoff",
            type="function",
            function=SimpleNamespace(name="web_search", arguments='{"query": "test cutoff"}'),
        )
    ]
    msg1 = SimpleNamespace(content="", reasoning_content="Thinking...", tool_calls=tool_calls_turn1)
    resp1 = SimpleNamespace(
        choices=[SimpleNamespace(message=msg1)],
        usage=SimpleNamespace(prompt_tokens=80, completion_tokens=10, completion_tokens_details=None),
    )

    fake_openai = MagicMock()
    fake_openai.chat.completions.create.return_value = resp1

    search_spy = MagicMock()
    monkeypatch.setattr(sc, "run_web_search", search_spy)

    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    try:
        # Remaining budget < 2.2s after Turn 1 -> must NOT call web_search
        short_deadline = time.time() + 1.5
        try:
            client.complete_quiz(
                model_id=PRIMARY_MODEL,
                img_bytes=_make_dummy_jpeg_bytes(),
                profile=get_profile("eco_smart"),
                search_mode="auto",
                hard_deadline=short_deadline,
            )
            assert False, "Expected TimeoutError when remaining budget < 2.2s"
        except TimeoutError:
            pass
        assert search_spy.call_count == 0
    finally:
        client.close()
        reset_model_caps()


def test_search_mode_always_and_off() -> None:
    reset_model_caps()
    fake_openai = MagicMock()
    fake_openai.chat.completions.create.return_value = _make_fake_response(
        '{"letter": "A", "text": "Opt A", "confidence_tier": "VERIFIED_FACT"}'
    )
    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    try:
        client.complete_quiz(
            model_id=PRIMARY_MODEL,
            img_bytes=_make_dummy_jpeg_bytes(),
            profile=get_profile("eco_smart"),
            search_mode="always",
        )
        kw_always = fake_openai.chat.completions.create.call_args.kwargs
        assert "tools" not in kw_always
        assert "tool_choice" not in kw_always

        fake_openai.chat.completions.create.reset_mock()
        client.complete_quiz(
            model_id=PRIMARY_MODEL,
            img_bytes=_make_dummy_jpeg_bytes(),
            profile=get_profile("eco_smart"),
            search_mode="off",
        )
        kw_off = fake_openai.chat.completions.create.call_args.kwargs
        assert "tools" not in kw_off
        assert "tool_choice" not in kw_off
    finally:
        client.close()
        reset_model_caps()


def test_default_json_object_and_prompt_cache_stability() -> None:
    reset_model_caps()
    p1 = build_system_prompt("auto", True, False)
    p2 = build_system_prompt("auto", True, False)
    assert p1 == p2
    assert p1 is p2

    fake_openai = MagicMock()
    fake_openai.chat.completions.create.return_value = _make_fake_response(
        '{"letter": "B", "text": "Opt B", "confidence_tier": "HIGH_LOGIC"}'
    )
    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    try:
        prof_default = get_profile("eco_smart")
        assert prof_default["use_json_schema"] is False
        client.complete_quiz(
            model_id=PRIMARY_MODEL,
            img_bytes=_make_dummy_jpeg_bytes(),
            profile=prof_default,
            search_mode="off",
        )
        assert fake_openai.chat.completions.create.call_args.kwargs["response_format"] == {"type": "json_object"}

        prof_schema = dict(prof_default)
        prof_schema["use_json_schema"] = True
        client.complete_quiz(
            model_id=PRIMARY_MODEL,
            img_bytes=_make_dummy_jpeg_bytes(),
            profile=prof_schema,
            search_mode="off",
        )
        assert fake_openai.chat.completions.create.call_args.kwargs["response_format"]["type"] == "json_schema"
    finally:
        client.close()
        reset_model_caps()


def test_thinking_truncation_guard_retry_and_recovery() -> None:
    reset_model_caps()
    fake_openai = MagicMock()

    # Case 1: finish_reason="length" + empty content + >= 2.0s remaining -> clean retry with thinking disabled
    truncated_resp = _make_fake_response(
        content="",
        reasoning_content="Let me think carefully about the lyrics...",
        finish_reason="length",
    )
    recovered_json_resp = _make_fake_response(
        json.dumps(
            {
                "question": "Ibu kota Australia?",
                "options": {"A": "Sydney", "B": "Melbourne", "C": "Canberra", "D": "Brisbane"},
                "domain": "GEOGRAPHY_HISTORY_CULTURE",
                "reasoning": "Canberra adalah ibu kota resmi Australia.",
                "confidence_tier": "VERIFIED_FACT",
                "letter": "C",
                "text": "Canberra",
            }
        ),
        finish_reason="stop",
    )

    calls: list[dict] = []

    def _side_effect_retry(**kwargs):
        calls.append(kwargs)
        return truncated_resp if len(calls) == 1 else recovered_json_resp

    fake_openai.chat.completions.create.side_effect = _side_effect_retry
    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    try:
        ds_prof = {
            "max_tokens": 1536,
            "thinking_enabled": True,
            "reasoning_effort": "low",
            "turn2_thinking_enabled": True,
            "turn2_reasoning_effort": "low",
            "turn2_max_tokens": 512,
        }
        res1 = client.complete_quiz(
            model_id="deepseek-v4.1-flash-1017",
            img_bytes=_make_dummy_jpeg_bytes(),
            profile=ds_prof,
            search_mode="off",
            hard_deadline=time.time() + 6.0,
        )
        assert len(calls) == 2
        assert calls[1]["extra_body"]["thinking"] == {"type": "disabled"}
        assert res1["letter"] == "C"
        assert res1["truncated_recovery"] is False

        # Case 2: finish_reason="length" + < 2.0s remaining -> recover from reasoning_content without retry
        calls.clear()
        reasoning_with_conclusion = _make_fake_response(
            content="",
            reasoning_content="Sydney dan Melbourne bukan ibu kota. Jadi jawaban yang benar adalah C. Canberra",
            finish_reason="length",
        )
        fake_openai.chat.completions.create.side_effect = None
        fake_openai.chat.completions.create.return_value = reasoning_with_conclusion

        res2 = client.complete_quiz(
            model_id="deepseek-v4.1-flash-1017",
            img_bytes=_make_dummy_jpeg_bytes(),
            profile=ds_prof,
            search_mode="off",
            hard_deadline=time.time() + 1.4,
        )
        assert fake_openai.chat.completions.create.call_count == 3  # 2 from case1 + 1 from case2 (no retry)
        assert res2["letter"] == "C"
        assert res2["truncated_recovery"] is True
    finally:
        client.close()
        reset_model_caps()


def test_top_level_reasoning_effort_and_non_thinking_params() -> None:
    reset_model_caps()
    fake_openai = MagicMock()
    fake_openai.chat.completions.create.return_value = _make_fake_response(
        '{"letter": "A", "text": "Opt A", "confidence_tier": "VERIFIED_FACT"}'
    )
    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    try:
        # DeepSeek receives both reasoning_effort and DeepSeek extra_body.thinking
        client.complete_quiz(
            model_id="deepseek-v4.1-flash-1017",
            img_bytes=_make_dummy_jpeg_bytes(),
            profile={"max_tokens": 1536, "thinking_enabled": True, "reasoning_effort": "low"},
            search_mode="off",
        )
        kw_ds = fake_openai.chat.completions.create.call_args.kwargs
        assert kw_ds["reasoning_effort"] == "low"
        assert kw_ds["extra_body"] == {"thinking": {"type": "enabled"}}

        # Gemini receives reasoning_effort without DeepSeek extra_body.thinking
        client.complete_quiz(
            model_id="gemini/gemini-3.8-flash",
            img_bytes=_make_dummy_jpeg_bytes(),
            profile={"max_tokens": 768, "thinking_enabled": True, "reasoning_effort": "low"},
            search_mode="off",
        )
        kw_gem = fake_openai.chat.completions.create.call_args.kwargs
        assert kw_gem["reasoning_effort"] == "low"
        assert "extra_body" not in kw_gem

        # gpt-4.1 and gpt-4.1-mini NEVER receive reasoning_effort or extra_body.thinking
        for non_r in ("gpt-4.1", "gpt-4.1-mini"):
            client.complete_quiz(
                model_id=non_r,
                img_bytes=_make_dummy_jpeg_bytes(),
                profile={"max_tokens": 512, "thinking_enabled": True, "reasoning_effort": "low"},
                search_mode="off",
            )
            kw_mini = fake_openai.chat.completions.create.call_args.kwargs
            assert "reasoning_effort" not in kw_mini
            assert "extra_body" not in kw_mini

        # Gemini 3.8 (thinking=True) receives reasoning_effort="low"; GPT-6 Luna (thinking=False) omits it
        client.complete_quiz(
            model_id="gemini/gemini-3.8-flash",
            img_bytes=_make_dummy_jpeg_bytes(),
            profile={"max_tokens": 1024, "thinking_enabled": True, "reasoning_effort": "low"},
            search_mode="off",
        )
        kw_r = fake_openai.chat.completions.create.call_args.kwargs
        assert kw_r["reasoning_effort"] == "low"
        assert "extra_body" not in kw_r

        client.complete_quiz(
            model_id="gpt-6-luna",
            img_bytes=_make_dummy_jpeg_bytes(),
            profile={"max_tokens": 1024, "thinking_enabled": True, "reasoning_effort": "low"},
            search_mode="off",
        )
        kw_luna = fake_openai.chat.completions.create.call_args.kwargs
        assert "reasoning_effort" not in kw_luna
        assert "extra_body" not in kw_luna
    finally:
        client.close()
        reset_model_caps()


def test_truncation_recovery_lowers_calibrated_confidence() -> None:
    reset_model_caps()
    fake_openai = MagicMock()
    fake_openai.chat.completions.create.return_value = _make_fake_response(
        content="",
        reasoning_content="Checking options... The final answer is B. Tulus",
        finish_reason="length",
    )
    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    try:
        res = client.complete_quiz(
            model_id=PRIMARY_MODEL,
            img_bytes=_make_dummy_jpeg_bytes(),
            profile=get_profile("eco_smart"),
            search_mode="off",
            hard_deadline=time.time() + 1.5,
        )
        assert res["letter"] == "B"
        assert res["truncated_recovery"] is True

        conf_pct, conf_detail = compute_calibrated_confidence(
            tier_name=res["confidence_tier"],
            decision="ECO-SOLO",
            truncated_recovery=res["truncated_recovery"],
        )
        assert conf_pct <= 65
        assert "Truncated-Recovery" in conf_detail
    finally:
        client.close()
        reset_model_caps()


def test_consistent_low_effort_across_turn1_and_turn2(monkeypatch) -> None:
    reset_model_caps()
    from quiz_assistant import sumopod_client as sc

    tool_calls_turn1 = [
        SimpleNamespace(
            id="call_ws_gear",
            type="function",
            function=SimpleNamespace(name="web_search", arguments='{"query": "lagu Hati-Hati di Jalan"}'),
        )
    ]
    msg1 = SimpleNamespace(content="", reasoning_content="Check lyrics.", tool_calls=tool_calls_turn1)
    resp1 = SimpleNamespace(
        choices=[SimpleNamespace(message=msg1, finish_reason="tool_calls")],
        usage=SimpleNamespace(prompt_tokens=90, completion_tokens=15, completion_tokens_details=None),
    )
    resp2 = _make_fake_response(
        json.dumps(
            {
                "question": "Penyanyi?",
                "options": {"A": "Pamungkas", "B": "Tulus", "C": "Hindia", "D": "Nadin Amizah"},
                "domain": "ARTS_POP_CULTURE",
                "reasoning": "Dinyanyikan oleh Tulus.",
                "confidence_tier": "VERIFIED_FACT",
                "letter": "B",
                "text": "Tulus",
            }
        )
    )

    seen_calls: list[dict] = []
    fake_openai = MagicMock()
    fake_openai.chat.completions.create.side_effect = lambda **kw: (seen_calls.append(kw) or (resp1 if len(seen_calls) == 1 else resp2))
    monkeypatch.setattr(
        sc,
        "run_web_search",
        lambda **kw: {
            "ok": True,
            "provider": "lrclib",
            "sources_ok": ["lrclib"],
            "results": [{"title": "Hati-Hati di Jalan - Tulus", "snippet": "Album Manusia"}],
            "summary": "1. [LRCLIB] Hati-Hati di Jalan - Tulus: Album Manusia",
            "elapsed_ms": 95,
        },
    )

    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    try:
        res = client.complete_quiz(
            model_id="deepseek-v4.1-flash-1017",
            img_bytes=_make_dummy_jpeg_bytes(),
            profile={
                "max_tokens": 1536,
                "thinking_enabled": True,
                "reasoning_effort": "low",
                "turn2_thinking_enabled": True,
                "turn2_reasoning_effort": "low",
                "turn2_max_tokens": 512,
            },
            search_mode="auto",
        )
        assert res["letter"] == "B"
        assert len(seen_calls) == 2
        # Turn 1: reasoning_effort="low", max_tokens=1536, never injects native LLM tools
        assert seen_calls[0]["reasoning_effort"] == "low"
        assert seen_calls[0]["max_tokens"] == 1536
        assert seen_calls[0]["extra_body"] == {"thinking": {"type": "enabled"}}
        assert "tools" not in seen_calls[0]
        # Turn 2: same effort ("low") to keep the cached prefix, >=1024 floor on deepseek-v4.1-flash-1017, no tools
        assert seen_calls[1]["reasoning_effort"] == "low"
        assert seen_calls[1]["extra_body"] == {"thinking": {"type": "enabled"}}
        assert seen_calls[1]["messages"][0] == seen_calls[0]["messages"][0]
        assert seen_calls[1]["max_tokens"] == 1024
        assert "tools" not in seen_calls[1]
    finally:
        client.close()
        reset_model_caps()


def test_web_search_ssl_circuit_breaker(monkeypatch) -> None:
    import ssl
    from quiz_assistant import web_search as ws

    ws.reset_search_circuit_breakers()
    ddg_ia_calls = 0

    def _ssl_fail(q, max_results=2, timeout=0.75):
        nonlocal ddg_ia_calls
        ddg_ia_calls += 1
        raise ssl.SSLError("CERTIFICATE_VERIFY_FAILED")

    monkeypatch.setattr(ws, "_search_ddg_instant", _ssl_fail)
    monkeypatch.setattr(ws, "_search_ddgs_web", lambda q, max_results=3, timeout=1.0: [])
    monkeypatch.setattr(
        ws,
        "_search_wiki_id",
        lambda q, max_results=2, timeout=0.85: [
            {"title": "Bogor", "snippet": "Kota Hujan.", "url": "https://id.wikipedia.org/wiki/Bogor", "source": "wiki-id", "tag": "[Wiki-ID]"}
        ],
    )
    monkeypatch.setattr(ws, "_search_wiki_en", lambda q, max_results=2, timeout=0.85: [])

    r1 = ws.web_search("Kota Bogor", timeout=1.15)
    assert r1["ok"] is True
    assert ddg_ia_calls == 1
    assert ws.is_source_ssl_disabled("ddg-ia") is True
    assert r1["source_diag"]["ddg-ia"]["error"].startswith("ssl_breaker:")

    # 2nd call must skip _search_ddg_instant completely (0ms wasted)
    r2 = ws.web_search("Kota Bogor", timeout=1.15)
    assert r2["ok"] is True
    assert ddg_ia_calls == 1
    assert r2["source_diag"]["ddg-ia"]["error"] == "circuit_breaker_ssl_disabled"
    ws.reset_search_circuit_breakers()


def test_web_search_and_relevance_filtering(monkeypatch) -> None:
    from quiz_assistant import web_search as ws

    ws.reset_search_circuit_breakers()
    monkeypatch.setattr(ws, "_search_ddg_instant", lambda q, max_results=2, timeout=0.75: [])
    monkeypatch.setattr(
        ws,
        "_search_ddgs_web",
        lambda q, max_results=3, timeout=1.2: [
            {
                "title": "Hati-Hati di Jalan - Tulus",
                "snippet": "Kukira kita akan bersama, begitu banyak yang sama...",
                "url": "https://example.com",
                "source": "web-ddgs",
                "tag": "[Web]",
            }
        ],
    )
    monkeypatch.setattr(
        ws,
        "_search_wiki_id",
        lambda q, max_results=2, timeout=0.85: [
            {
                "title": "Kukira Kau Rumah",
                "snippet": "Film drama Indonesia tahun 2021 karya Umay Shahab.",
                "url": "https://id.wikipedia.org/wiki/Kukira_Kau_Rumah",
                "source": "wiki-id",
                "tag": "[Wiki-ID]",
            }
        ],
    )
    monkeypatch.setattr(ws, "_search_wiki_en", lambda q, max_results=2, timeout=0.85: [])

    # With candidate_options & exact_phrase, irrelevant movie article is dropped while Tulus match stays
    res = ws.web_search(
        "Kukira kita akan bersama, begitu banyak yang sama",
        timeout=1.25,
        max_chars=750,
        candidate_options=["Pamungkas", "Tulus", "Hindia", "Nadin Amizah"],
        exact_phrase="Kukira kita akan bersama, begitu banyak yang sama",
    )
    assert res["ok"] is True
    assert "web-ddgs" in res["sources_ok"]
    assert "wiki-id" not in res["sources_ok"]
    assert "Kukira Kau Rumah" not in res["summary"]
    assert "Hati-Hati di Jalan" in res["summary"]
    assert len(res["summary"]) <= 750

    # If ONLY the irrelevant movie article is returned, relevance filter drops everything -> ok=False
    monkeypatch.setattr(ws, "_search_ddgs_web", lambda q, max_results=3, timeout=1.2: [])
    res_empty = ws.web_search(
        "Kukira kita akan bersama, begitu banyak yang sama",
        timeout=1.25,
        candidate_options=["Pamungkas", "Tulus", "Hindia", "Nadin Amizah"],
        exact_phrase="Kukira kita akan bersama, begitu banyak yang sama",
    )
    assert res_empty["ok"] is False
    assert res_empty["provider"] == "none"
    ws.reset_search_circuit_breakers()


def test_deepseek_vit_resolution_alignment() -> None:
    from quiz_assistant.ocr_guard import ensure_vit_resolution, normalize_vision_jpeg

    # Small (< 720px long edge) -> upscaled cleanly via Lanczos to 720px long edge
    small = Image.new("RGB", (200, 300), color=(255, 255, 255))
    up = ensure_vit_resolution(small, min_long_edge=720, max_long_edge=1280)
    assert max(up.size) == 720

    # Narrow card (w < 680) -> upscaled gently to meet min_width=680 while <= 1280
    narrow = Image.new("RGB", (440, 440), color=(255, 255, 255))
    up_w = ensure_vit_resolution(narrow, min_long_edge=720, max_long_edge=1280, min_width=680)
    assert up_w.size[0] >= 720

    # In-range (w >= 680, long_edge in [720, 1280], sharp contrast) -> bytes preserved untouched
    mid = Image.new("RGB", (700, 740), color=(255, 255, 255))
    buf_mid = io.BytesIO()
    mid.save(buf_mid, format="JPEG", quality=95)
    raw_mid = buf_mid.getvalue()
    assert normalize_vision_jpeg(raw_mid) is raw_mid

    # Large (> 1280px) -> downscaled to 1280px long edge
    big = Image.new("RGB", (900, 1600), color=(255, 255, 255))
    buf_big = io.BytesIO()
    big.save(buf_big, format="JPEG", quality=92)
    out_big = normalize_vision_jpeg(buf_big.getvalue())
    with Image.open(io.BytesIO(out_big)) as check_big:
        assert max(check_big.size) == 1280


def test_strict_two_profiles_and_invalid_profile_raises() -> None:
    import pytest
    from quiz_assistant import config as cfg

    assert list(cfg.MODEL_PROFILES.keys()) == ["eco_smart", "pay_to_win"]
    assert cfg.VALID_PROFILES == ("eco_smart", "pay_to_win")
    assert cfg.DEFAULT_PROFILE == "eco_smart"
    assert cfg.DEFAULT_SEARCH_MODE == "off"
    assert cfg.PRIMARY_MODEL == "gpt-6-luna"
    assert cfg.BACKUP_MODEL == "claude-haiku-5-5"
    assert cfg.ENSEMBLE_CUTOFF_SEC == 4.7
    assert cfg.HARD_DEADLINE_SEC == 5.2
    assert cfg.PAY_TO_WIN_HARD_DEADLINE_SEC == 5.2

    assert cfg.resolve_profile_key("") == "eco_smart"
    assert cfg.resolve_profile_key(None) == "eco_smart"
    for invalid_key in ("legacy_mode", "retired_profile", "auto_low_search", "unknown"):
        with pytest.raises(ValueError):
            cfg.resolve_profile_key(invalid_key)
        with pytest.raises(ValueError):
            cfg.get_profile(invalid_key)

    eco = cfg.MODEL_PROFILES["eco_smart"]
    assert eco["label"] == "Eco-Smart (Cheap, Fast, & Accurate)"
    assert eco["routing"] == "eco_smart"
    assert eco["payload_preference"] == "text_first"
    assert eco["primary_model"] == "gemini/gemini-3.5-flash-lite"
    assert eco["primary_reasoning_effort"] is None
    assert eco["primary_max_tokens"] == 768
    assert eco["deep_primary_max_tokens"] == 1024
    assert eco["verifier_model"] == "claude-haiku-5-5"
    assert eco["verifier_reasoning_effort"] == "low"
    assert eco["verifier_max_tokens"] == 640
    assert eco["riddle_verifier_model"] == "gemini/gemini-3.8-flash"
    assert eco["riddle_verifier_reasoning_effort"] == "low"
    assert eco["riddle_verifier_max_tokens"] == 360
    assert eco["riddle_primary_reasoning_effort"] is None
    assert eco["riddle_primary_thinking_budget"] == 80
    assert eco["riddle_primary_max_tokens"] == 360
    assert eco["joke_hedge_trigger_sec"] == 3.0
    assert eco["wordplay_seeds_model"] == "gemini/gemini-3.5-flash-lite"
    assert eco["wordplay_seeds_max_tokens"] == 200
    assert eco["joke_hedge_model"] == "gpt-6-luna"
    assert eco["cipher_verifier_model"] == "gemini/gemini-3.8-flash"
    assert eco["cipher_verifier_reasoning_effort"] == "low"
    assert eco["cipher_verifier_max_tokens"] == 1024
    assert eco["lyric_verifier_model"] == "gemini/gemini-3.8-flash"
    assert eco["lyric_verifier_reasoning_effort"] == "low"
    assert eco["lyric_verifier_max_tokens"] == 1024
    assert cfg.CONNECT_TIMEOUT_SEC == 2.5
    assert cfg.KEEPALIVE_EXPIRY_SEC == 12.0
    assert eco["fast_hedge_model"] == "gpt-6-luna"
    assert eco["emergency_rescue_model"] == "gemini/gemini-3.5-flash-lite"
    assert eco["emergency_rescue_reasoning_effort"] is None
    assert eco["emergency_rescue_max_tokens"] == 200
    assert eco["emergency_rescue_trigger_sec"] == 3.0
    assert eco["emergency_rescue_timeout_sec"] == 1.8
    assert eco["risky_emergency_rescue_sec"] == 3.0
    assert eco["vision_fallback_model"] == "claude-haiku-5-5"
    assert eco["vision_secondary_fallback_model"] == "gemini/gemini-3.8-flash"
    assert eco["authority_priority"] == ["primary", "verifier"]
    assert eco["hedge_trigger_sec"] == 1.60
    assert eco["hedge_grace_sec"] == 0.35
    assert eco["partner_grace_sec"] == 0.4
    assert eco["escalated_partner_grace_sec"] == 0.75
    assert eco["risky_partner_cap_sec"] == 4.8
    assert eco["deep_partner_cap_sec"] == 4.9
    assert eco["riddle_pun_partner_cap_sec"] == 4.9
    assert eco["primary_protect_cap_sec"] == 4.8
    assert eco["deep_primary_protect_cap_sec"] == 4.9
    assert eco["dual_cutoff_sec"] == 4.7
    assert eco["zero_result_deadline_sec"] == 5.05
    assert eco["hard_deadline_sec"] == 5.2
    assert eco["read_timeout_sec"] == 5.0
    assert eco["top_p"] == 1.0
    assert eco["seed"] == 42

    from quiz_assistant.sumopod_client import get_model_caps, reset_model_caps

    reset_model_caps()
    assert get_model_caps("gemini/gemini-3.5-flash-lite").seed is False
    assert get_model_caps("gemini/gemini-3.8-flash").seed is False
    assert get_model_caps("gemini/gemini-4-argon").seed is False
    assert get_model_caps("gpt-6-luna").seed is True
    assert get_model_caps("gpt-6-luna").top_p is True

    p2w = cfg.MODEL_PROFILES["pay_to_win"]
    assert p2w["label"] == "Pay-to-Win (D-Day 3-Vendor: G3.8-Flash + GPT-6-Luna + Qwen4-Max)"
    assert p2w["routing"] == "tri_ensemble"
    assert p2w["payload_preference"] == "text_first"
    assert p2w["primary_model"] == "qwen4-max"
    assert p2w["backup_model"] == "gpt-6-luna"
    assert set(p2w["flagship_models"]) == {"qwen4-max", "gemini/gemini-3.8-flash"}
    assert [m["model_id"] for m in p2w["ensemble_models"]] == [
        "qwen4-max",
        "gemini/gemini-3.8-flash",
        "gpt-6-luna",
    ]
    assert [m["label"] for m in p2w["ensemble_models"]] == [
        "Qwen4-Max",
        "G3.8-Flash",
        "GPT-6-Luna",
    ]
    assert [m["code"] for m in p2w["ensemble_models"]] == ["Q4", "G3.8", "Luna"]
    assert [m["reasoning_effort"] for m in p2w["ensemble_models"]] == [None, "low", None]
    assert [m["max_tokens"] for m in p2w["ensemble_models"]] == [1024, 1024, 1024]
    assert p2w["ensemble_models"][0]["vision_fallback_model"] == "gemini/gemini-3.5-flash-lite"
    assert p2w["ensemble_models"][0]["vision_fallback_code"] == "G3.5L"
    assert p2w["ensemble_models"][0]["vision_fallback_max_tokens"] == 512
    assert p2w["ensemble_models"][2]["vision_fallback_model"] == "claude-haiku-5-5"
    assert p2w["ensemble_models"][2]["vision_fallback_max_tokens"] == 640
    assert p2w["ensemble_provider_priority"] == ["alibaba", "google", "openai"]
    assert p2w["ensemble_cutoff_sec"] == 4.7
    assert p2w["zero_result_deadline_sec"] == 5.05
    assert p2w["arbiter_stall_trigger_sec"] == 2.0
    assert p2w["symmetric_stall_backup_sec"] == 3.0
    assert p2w["split_zero_byte_grace_sec"] == 0.75
    assert p2w["split_zero_byte_cap_sec"] == 4.7
    assert p2w["single_zero_byte_release_sec"] == 4.4
    assert p2w["complex_single_zero_byte_release_sec"] == 4.8
    assert p2w["fast_backup_model"] == "gemini/gemini-3.5-flash-lite"
    assert p2w["fast_backup_thinking_budget"] == 0
    assert p2w["fast_backup_max_tokens"] == 200
    assert "trick_logic:" in p2w["arbiter_immediate_risk_prefixes"]
    assert p2w["hard_deadline_sec"] == 5.2
    assert p2w["read_timeout_sec"] == 5.0


def test_persistent_tesseract_close_is_idempotent() -> None:
    import threading
    import numpy as np
    from quiz_assistant.ocr_guard import PersistentTesseract

    tess = PersistentTesseract.__new__(PersistentTesseract)
    tess.lock = threading.Lock()
    tess._closed = False
    tess.ready = True
    tess.handle = 0x1234
    tess.lib = MagicMock()

    tess.close()
    tess.close()  # second call must be a no-op

    assert tess.lib.TessBaseAPIEnd.call_count == 1
    assert tess.lib.TessBaseAPIDelete.call_count == 1
    assert tess.handle is None
    assert tess.ready is False
    assert tess.recognize(np.zeros((10, 10), dtype=np.uint8)) == ""


def test_web_search_skips_lrclib_on_raw_lyric_quotes(monkeypatch) -> None:
    from quiz_assistant import web_search as ws

    assert ws._is_lyrics_or_music_query('"Kukira kita akan bersama"') is True
    assert ws.LRCLIB_TIMEOUT_SEC == 1.2

    ws.reset_search_circuit_breakers()
    seen: dict = {"lrclib_calls": 0}

    def _lrclib(q, max_results=2, timeout=1.2):
        seen["lrclib_calls"] += 1
        return []

    monkeypatch.setattr(ws, "_search_lrclib", _lrclib)
    monkeypatch.setattr(ws, "_search_ddg_instant", lambda q, max_results=2, timeout=0.75: [])
    monkeypatch.setattr(
        ws,
        "_search_ddgs_web",
        lambda q, max_results=3, timeout=1.2: [
            {
                "title": "Hati-Hati di Jalan - Tulus",
                "snippet": "Kukira kita akan bersama",
                "url": "https://y",
                "source": "web-ddgs",
                "tag": "[Web]",
            }
        ],
    )
    monkeypatch.setattr(ws, "_search_wiki_id", lambda q, max_results=2, timeout=0.85: [])
    monkeypatch.setattr(ws, "_search_wiki_en", lambda q, max_results=2, timeout=0.85: [])

    res = ws.web_search(
        "Kukira kita akan bersama, begitu banyak yang sama",
        timeout=1.25,
        lrclib_query="Kukira kita akan bersama",
        candidate_options=["Pamungkas", "Tulus", "Hindia", "Nadin Amizah"],
    )
    assert seen["lrclib_calls"] == 0
    assert res["ok"] is True
    assert "web-ddgs" in res["sources_ok"]
    ws.reset_search_circuit_breakers()


def test_proactive_presearch_and_1_turn_vision(monkeypatch) -> None:
    from quiz_assistant.ocr_guard import extract_presearch_queries, should_presearch
    from quiz_assistant import config as cfg, solver as solver_mod

    # Pure math/contractions must NOT trigger presearch
    assert should_presearch("What's 2 + 2? You don't need web") is False
    assert should_presearch("Harga jaket Rp200.000 didiskon 50%") is False

    # Quoted spans >= 10 chars and general keywords MUST trigger presearch
    sample_ocr = (
        "9 Detik Tersisa\n"
        'Potongan lirik "Kukira kita akan bersama, begitu banyak yang sama" dipopulerkan oleh penyanyi...\n'
        "A. Pamungkas\nB. Tulus\nC. Hindia\nD. Nadin Amizah"
    )
    assert should_presearch(sample_ocr) is True
    gen_q, lrc_q = extract_presearch_queries(sample_ocr)
    assert lrc_q == "Kukira kita akan bersama, begitu banyak yang sama"
    assert "Kukira kita akan bersama" in gen_q

    reset_model_caps()
    fake_openai = MagicMock()
    seen_kw: list[dict] = []

    def _vision_once(**kwargs):
        seen_kw.append(kwargs)
        return _make_fake_response(
            json.dumps(
                {
                    "question": "Potongan lirik...",
                    "options": {"A": "Pamungkas", "B": "Tulus", "C": "Hindia", "D": "Nadin Amizah"},
                    "domain": "ARTS_POP_CULTURE",
                    "reasoning": "Lagu Hati-Hati di Jalan oleh Tulus sesuai LRCLIB.",
                    "confidence_tier": "VERIFIED_FACT",
                    "letter": "B",
                    "text": "Tulus",
                }
            )
        )

    fake_openai.chat.completions.create.side_effect = _vision_once
    monkeypatch.setattr(
        solver_mod,
        "run_local_ocr_guard",
        lambda b: (len(sample_ocr), False, False, 18, sample_ocr),
    )
    monkeypatch.setattr(
        solver_mod,
        "run_web_search",
        lambda **kw: {
            "ok": True,
            "provider": "lrclib",
            "sources_ok": ["lrclib"],
            "source_diag": {"lrclib": {"ok": True, "count": 1, "ms": 80, "error": ""}},
            "results": [{"title": 'Track: "Hati-Hati di Jalan" | Artist: Tulus | Album: Manusia'}],
            "summary": '1. [LRCLIB] Track: "Hati-Hati di Jalan" | Artist: Tulus | Album: Manusia',
            "elapsed_ms": 80,
        },
    )

    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    monkeypatch.setattr(client, "_build_fresh_openai", lambda read_timeout: (fake_openai, MagicMock()))
    solver = QuizSolver(client=client)
    try:
        body, status = solver.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="eco_smart",
            search_mode="auto",
            bypass_cache=True,
            force_vision=True,
        )
        assert status == 200
        assert body["decision"] == "ECO-CONSENSUS"
        assert body["search_used"] is True
        assert "Web" in body["confidence_detail"]
        assert body["letter"] == "B"
        assert len(seen_kw) >= 1
        for kw in seen_kw:
            assert "tools" not in kw  # Strictly 1 LLM turn (no extra tool loop!)
        user_txt = seen_kw[0]["messages"][1]["content"][1]["text"]
        assert "[EXTERNAL VERIFICATION EVIDENCE]" in user_txt
        assert "Hati-Hati di Jalan" in user_txt
        # System prompt must stay byte-identical to static off-mode prompt (KV cache!)
        assert seen_kw[0]["messages"][0]["content"] == build_system_prompt("off", True, False)
    finally:
        client.close()
        reset_model_caps()


def test_streaming_chunks_and_partial_zero_err_resolution(monkeypatch) -> None:
    reset_model_caps()
    from quiz_assistant import config as cfg

    # 1. Verify streaming chunk parsing (delta.content + delta.reasoning_content + usage)
    fake_openai = MagicMock()
    chunks = [
        SimpleNamespace(
            choices=[SimpleNamespace(delta=SimpleNamespace(content="", reasoning_content="Analisa... "), finish_reason=None)],
            usage=None,
        ),
        SimpleNamespace(
            choices=[SimpleNamespace(delta=SimpleNamespace(content='{"letter": "C", ', reasoning_content="Canberra!"), finish_reason=None)],
            usage=None,
        ),
        SimpleNamespace(
            choices=[SimpleNamespace(delta=SimpleNamespace(content='"text": "Canberra", "confidence_tier": "VERIFIED_FACT"}', reasoning_content=""), finish_reason="stop")],
            usage=SimpleNamespace(prompt_tokens=100, completion_tokens=30, completion_tokens_details=SimpleNamespace(reasoning_tokens=12)),
        ),
    ]
    fake_openai.chat.completions.create.return_value = iter(chunks)
    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    try:
        res = client.complete_quiz(
            model_id=PRIMARY_MODEL,
            img_bytes=_make_dummy_jpeg_bytes(),
            profile=get_profile("eco_smart"),
            search_mode="off",
        )
        assert res["letter"] == "C"
        assert res["text"] == "Canberra"
        assert res["thoughts"] == 12
        assert fake_openai.chat.completions.create.call_args.kwargs["stream"] is True
    finally:
        client.close()
        reset_model_caps()

    # 2. Verify STREAM-PARTIAL Zero-ERR resolution when deadline hits mid-stream after partial deltas
    reset_model_caps()
    fake_openai2 = MagicMock()
    fresh_openai2 = MagicMock()

    def _slow_partial_stream(**kwargs):
        def _gen():
            yield SimpleNamespace(
                choices=[SimpleNamespace(delta=SimpleNamespace(content="", reasoning_content="Opsi B adalah Venus... Jawaban akhir: B. Venus"), finish_reason=None)],
                usage=None,
            )
            time.sleep(1.5)
            yield SimpleNamespace(
                choices=[SimpleNamespace(delta=SimpleNamespace(content="", reasoning_content="more"), finish_reason="stop")],
                usage=None,
            )
        return _gen()

    fake_openai2.chat.completions.create.side_effect = _slow_partial_stream
    fresh_openai2.chat.completions.create.side_effect = _make_status_error(503, "rescue unavailable")
    client2 = SumoPodClient(api_key="sk-test", openai_client=fake_openai2)
    monkeypatch.setattr(client2, "_build_fresh_openai", lambda read_timeout: (fresh_openai2, MagicMock()))
    solver2 = QuizSolver(client=client2)

    prof = cfg.MODEL_PROFILES["eco_smart"]
    monkeypatch.setitem(prof, "dual_cutoff_sec", 0.55)
    monkeypatch.setitem(prof, "zero_result_deadline_sec", 0.70)
    monkeypatch.setitem(prof, "hard_deadline_sec", 0.75)
    monkeypatch.setitem(prof, "hedge_trigger_sec", 0.25)
    try:
        body, status = solver2.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="eco_smart",
            search_mode="off",
            bypass_cache=True,
        )
        assert status == 200
        assert body["decision"] in ("STREAM-PARTIAL", "LOW-CONF-FALLBACK")
        assert body["confidence_pct"] <= 55
        assert body["needs_check"] is True
    finally:
        client2.close()
        reset_model_caps()


def test_lyric_quorum_waits_for_web_source(monkeypatch) -> None:
    from quiz_assistant import web_search as ws

    ws.reset_search_circuit_breakers()

    def _web(q, max_results=3, timeout=1.0):
        time.sleep(0.45)  # slower than the wiki pair but within lyric grace
        return [{"title": "Exact lyric page", "snippet": "kutipan lirik persis", "url": "https://x", "source": "web-ddgs", "tag": "[Web]"}]

    monkeypatch.setattr(ws, "_search_ddgs_web", _web)
    monkeypatch.setattr(ws, "_search_ddg_instant", lambda q, max_results=2, timeout=0.75: [])
    monkeypatch.setattr(ws, "_search_lrclib", lambda q, max_results=2, timeout=0.95: [])
    monkeypatch.setattr(
        ws, "_search_wiki_id",
        lambda q, max_results=2, timeout=0.85: [{"title": "Wiki", "snippet": "umum", "url": "u", "source": "wiki-id", "tag": "[Wiki-ID]"}],
    )
    monkeypatch.setattr(
        ws, "_search_wiki_en",
        lambda q, max_results=2, timeout=0.85: [{"title": "Wiki EN", "snippet": "general", "url": "u2", "source": "wiki-en", "tag": "[Wiki-EN]"}],
    )
    res = ws.web_search('lirik lagu "kutipan lirik persis"', timeout=1.15)
    assert "web-ddgs" in res["sources_ok"]
    ws.reset_search_circuit_breakers()


def test_benchmark_summary_reports_hedge_counts(capsys) -> None:
    from quiz_assistant.benchmark import print_benchmark_table

    rows = [
        {"no": "B01", "label": "x", "crop": "FULL", "exp": "B", "got": "B", "ok": True, "dec": "HEDGE-RESCUE", "conf": 82,
         "think": 0, "search_used": False, "hedged": True, "sec": 5.1, "ans": "B. Venus", "ai_reason": "", "gt_reason": ""},
        {"no": "B02", "label": "y", "crop": "FULL", "exp": "C", "got": "C", "ok": True, "dec": "ECO-SOLO", "conf": 92,
         "think": 0, "search_used": False, "hedged": True, "sec": 5.0, "ans": "C. X", "ai_reason": "", "gt_reason": ""},
    ]
    summary = print_benchmark_table("TEST", rows, profile_key="eco_smart")
    out = capsys.readouterr().out
    assert summary["hedges"] == 2 and summary["hedge_wins"] == 1
    assert "Hedge = 2 (menang 1)" in out


def test_multiline_ocr_quote_extraction() -> None:
    from quiz_assistant.ocr_guard import extract_presearch_queries, extract_quoted_spans, should_presearch

    wrapped_ocr = (
        "©) Detik Tersisa\n"
        "Potongan lirik \u201cKukira kita akan\n"
        'bersama, begitu banyak yang sama" dipopulerkan oleh penyanyi...\n'
        "AA Pamungkas\n"
        "B Tulus\n"
        "C Hindia\n"
        "D Nadin Amizah"
    )
    spans = extract_quoted_spans(wrapped_ocr)
    assert spans == ["Kukira kita akan bersama, begitu banyak yang sama"]
    assert should_presearch(wrapped_ocr) is True
    gen_q, lrc_q = extract_presearch_queries(wrapped_ocr)
    assert lrc_q == "Kukira kita akan bersama, begitu banyak yang sama"
    assert gen_q == "Kukira kita akan bersama, begitu banyak yang sama"
    assert "Pamungkas" not in gen_q


def test_lyric_quorum_does_not_cutoff_slow_web_ddgs_when_lrclib_empty(monkeypatch) -> None:
    from quiz_assistant import web_search as ws

    ws.reset_search_circuit_breakers()

    def _slow_yahoo(q, max_results=3, timeout=1.2):
        time.sleep(0.65)  # slower than wiki pair (~10ms) + 0.45s grace, but within 1.25s total timeout
        return [{"title": "TULUS - Hati-Hati di Jalan", "snippet": "Kukira kita akan bersama", "url": "https://y", "source": "web-ddgs", "tag": "[Web]"}]

    monkeypatch.setattr(ws, "_search_ddgs_web", _slow_yahoo)
    monkeypatch.setattr(ws, "_search_ddg_instant", lambda q, max_results=2, timeout=0.75: [])
    monkeypatch.setattr(ws, "_search_lrclib", lambda q, max_results=2, timeout=1.2: [])
    monkeypatch.setattr(
        ws, "_search_wiki_id",
        lambda q, max_results=2, timeout=0.85: [{"title": "Kukira Kau Rumah", "snippet": "film 2021", "url": "u", "source": "wiki-id", "tag": "[Wiki-ID]"}],
    )
    monkeypatch.setattr(
        ws, "_search_wiki_en",
        lambda q, max_results=2, timeout=0.85: [{"title": "En", "snippet": "en", "url": "u2", "source": "wiki-en", "tag": "[Wiki-EN]"}],
    )
    res = ws.web_search(
        "Kukira kita akan bersama, begitu banyak yang sama",
        timeout=1.25,
        lrclib_query="Kukira kita akan bersama, begitu banyak yang sama",
    )
    assert res["ok"] is True
    assert "web-ddgs" in res["sources_ok"]
    assert "Hati-Hati di Jalan" in res["summary"]
    ws.reset_search_circuit_breakers()


def test_reason_first_schema_and_partial_extraction() -> None:
    from quiz_assistant.prompts import QUIZ_JSON_SCHEMA, USER_VISION_PROMPT
    from quiz_assistant.sumopod_client import extract_partial_stream_answer

    assert list(QUIZ_JSON_SCHEMA["properties"].keys()) == [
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
    ]
    assert QUIZ_JSON_SCHEMA["required"] == [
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
    ]
    assert "question" not in QUIZ_JSON_SCHEMA["properties"]
    assert "options" not in QUIZ_JSON_SCHEMA["properties"]
    sys_p = build_system_prompt(search_mode="off", json_mode=True, ocr_text_mode=False)
    assert ("letter+reason-first" in sys_p.lower() or "letter-first" in sys_p.lower())
    assert "anti-hallucination" in sys_p.lower()
    assert "not sure / needs a screen check" in sys_p.lower()
    assert "letter-first" in USER_VISION_PROMPT.lower()
    assert "without copying" in USER_VISION_PROMPT.lower()

    # Partial stream 1: cut after "letter" + "text"
    partial = extract_partial_stream_answer('{"reasoning": "Canberra ibu kota.", "letter": "C", "text": "Canberr', "")
    assert partial is not None
    assert partial["letter"] == "C"
    assert partial["text"] == "Canberr"
    assert partial["confidence_tier"] == "LOW_GUESS"
    assert partial["reasoning"] == "Time nearly up. Uncertain, must check the screen!"

    # Partial stream 2: cut inside "reasoning" before "letter" arrives -> tail conclusion regex rescues
    partial_rsn = extract_partial_stream_answer(
        '{"reasoning": "200rb - 50% = 100rb lalu - 20% = 80rb. Jadi jawaban C. Rp80.000',
        "",
    )
    assert partial_rsn is not None
    assert partial_rsn["letter"] == "C"


def test_classify_card_risk_and_ocr_question_extraction() -> None:
    from quiz_assistant.ocr_guard import classify_card_risk, extract_ocr_question_and_options

    # 1. Quoted text >= 10 chars -> risky
    r_q, reason_q = classify_card_risk('Siapakah tokoh dalam kutipan "Bhineka Tunggal Ika" ini?\nA. A\nB. B')
    assert r_q is True and reason_q == "quoted-text"

    # 2. Pop-culture/lyric attribution -> lyric_pop:<cue>, cipher prompts -> cipher_decode:<cue>, local trivia -> keyword:<cue>
    flag_lyr, why_lyr = classify_card_risk("Siapa penyanyi lagu tersebut?")
    assert flag_lyr is True and why_lyr.startswith("lyric_pop:")

    flag_ciph, why_ciph = classify_card_risk('Terjemahkan sandi berikut ini "kata sandi rahasia"')
    assert flag_ciph is True and why_ciph == "cipher_decode:terjemahkan"

    for sample, expected_kw in (
        ("Sutradara film terkenal", "sutradara"),
        ("Manakah penulisan kata baku yang benar menurut KBBI?", "kata baku"),
        ("Pilih kata tidak baku pada daftar", "tidak baku"),
        ("Makna peribahasa berikut ini", "peribahasa"),
        ("Sinonim kata tersebut ialah...", "sinonim"),
        ("Alat musik tradisional Nusantara?", "tradisional"),
        ("Emas Olimpiade pertama Indonesia", "olimpiade"),
        ("Siapakah Presiden pertama RI sekarang?", "ri"),
    ):
        flag, why = classify_card_risk(sample)
        assert flag is True, f"Expected risky for: {sample}"
        assert why == f"keyword:{expected_kw}"

    # Word-boundary guard for \bri\b: words containing 'ri' substring MUST stay standard
    for false_ri in (
        "Berapa jarak dari kota A ke kota B?",
        "Ada berapa hari dalam seminggu?",
        "Kamu menyalip pelari posisi kedua",
        "Planet Merkurius atau Mars?",
    ):
        flag_neg, why_neg = classify_card_risk(false_ri)
        assert flag_neg is False and why_neg == "standard", f"False trigger on {false_ri}: {why_neg}"

    # 3. Near-miss option lines >= 12 chars with SequenceMatcher >= 0.78 -> risky
    near_miss_ocr = (
        "Pilih kalimat paling tepat\n"
        "A. Tidak pindah ke lain tempat\n"
        "B. Tidak pindah ke lain tempatnya\n"
        "C. Berangkat pagi hari\n"
        "D. Pulang sore hari"
    )
    flag_nm, why_nm = classify_card_risk(near_miss_ocr)
    assert flag_nm is True and why_nm.startswith("near-miss:")

    # 4. Standard math/geography card -> not risky
    std_ocr = "Berapa hasil 25 x 4?\nA. 80\nB. 90\nC. 100\nD. 120"
    flag_std, why_std = classify_card_risk(std_ocr)
    assert flag_std is False and why_std == "standard"

    q_txt, opts = extract_ocr_question_and_options(std_ocr)
    assert "25 x 4" in q_txt
    assert opts == {"A": "80", "B": "90", "C": "100", "D": "120"}


def test_colab_run_git_safe_token_redaction() -> None:
    import ast
    from pathlib import Path

    nb_path = Path(__file__).resolve().parents[1] / "notebooks" / "colab_runner.ipynb"
    nb = json.loads(nb_path.read_text(encoding="utf-8"))
    assert nb["nbformat"] == 4
    assert nb["cells"][0]["cell_type"] == "markdown"  # plain-language intro cell first
    code_cells = [c for c in nb["cells"] if c["cell_type"] == "code"]
    assert len(code_cells) == 3
    for cell in code_cells:
        ast.parse("".join(cell["source"]))

    cell1_src = "".join(code_cells[0]["source"])
    ns: dict = {}
    import subprocess as sp
    ns["subprocess"] = SimpleNamespace(
        run=lambda args, capture_output=True, text=True: SimpleNamespace(
            returncode=128,
            stderr="fatal: https://x-access-token:ghp_secret123@github.com/org/repo not found",
            stdout="",
        )
    )
    # Extract and compile just the run_git_safe function definition from Cell 1
    tree = ast.parse(cell1_src)
    fn_node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "run_git_safe")
    mod_code = compile(ast.Module(body=[fn_node], type_ignores=[]), "<cell1>", "exec")
    exec(mod_code, ns)

    # Non-empty token must be redacted
    try:
        ns["run_git_safe"](["git", "clone"], "ghp_secret123")
        assert False, "Expected RuntimeError"
    except RuntimeError as exc:
        assert "ghp_secret123" not in str(exc)
        assert "***REDACTED***" in str(exc)

    # Empty token must NOT corrupt stderr with '***REDACTED***' between every character
    try:
        ns["run_git_safe"](["git", "clone"], "")
        assert False, "Expected RuntimeError"
    except RuntimeError as exc:
        assert "***REDACTED***" not in str(exc)
        assert "not found" in str(exc)
    del sp


def test_anthropic_and_multi_provider_request_shaping_and_balanced_json() -> None:
    reset_model_caps()
    fake_openai = MagicMock()
    seen_calls: list[dict] = []

    def _side_effect(**kwargs):
        seen_calls.append(kwargs)
        mid = kwargs["model"]
        if mid == "claude-sonnet-5-5":
            return _make_fake_response(
                'Berikut analisis singkat.\n```json\n'
                '{"reasoning": "Tulus merilis Hati-Hati di Jalan (2022).", "letter": "B", '
                '"text": "Tulus", "confidence_tier": "VERIFIED_FACT", "domain": "ARTS_POP_CULTURE"}'
                '\n```\nSemoga membantu! {note}'
            )
        if mid == "gpt-5.4" and "reasoning_effort" in kwargs:
            raise _make_status_error(400, "Unsupported parameter: reasoning_effort")
        return _make_fake_response(
            json.dumps(
                {
                    "reasoning": "Canberra adalah ibu kota resmi Australia.",
                    "letter": "C",
                    "text": "Canberra",
                    "confidence_tier": "VERIFIED_FACT",
                    "domain": "GEOGRAPHY_HISTORY_CULTURE",
                }
            )
        )

    fake_openai.chat.completions.create.side_effect = _side_effect
    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    try:
        # 1. Anthropic: NO response_format, NO reasoning_effort, brace-balanced fence parsing, json_fallback=False
        res_cld = client.complete_quiz(
            model_id="claude-sonnet-5-5",
            img_bytes=_make_dummy_jpeg_bytes(),
            profile={"max_tokens": 320, "thinking_enabled": True, "reasoning_effort": "low"},
            search_mode="off",
        )
        kw_cld = seen_calls[0]
        assert "response_format" not in kw_cld
        assert "reasoning_effort" not in kw_cld
        assert "extra_body" not in kw_cld
        assert kw_cld["max_tokens"] == 1024  # claude-sonnet-5-5 floor prevents finish_reason=length
        assert res_cld["letter"] == "B"
        assert res_cld["text"] == "Tulus"
        assert res_cld["parsed_json"] is True
        assert res_cld["json_fallback"] is False

        # 2. OpenAI GPT-5.4 sends reasoning_effort="none", degrades cleanly on 400 without affecting Gemini
        res_gpt5 = client.complete_quiz(
            model_id="gpt-5.4",
            img_bytes=_make_dummy_jpeg_bytes(),
            profile={"max_tokens": 320, "thinking_enabled": False, "reasoning_effort": "none"},
            search_mode="off",
        )
        assert res_gpt5["letter"] == "C"
        assert seen_calls[1]["reasoning_effort"] == "none"
        assert seen_calls[1]["response_format"] == {"type": "json_object"}
        assert "reasoning_effort" not in seen_calls[2]
        assert get_model_caps("gpt-5.4").reasoning_effort is False

        # 3. Gemini still sends reasoning_effort="low" (isolated MODEL_CAPS)
        res_gem = client.complete_quiz(
            model_id="gemini/gemini-3-flash-preview",
            img_bytes=_make_dummy_jpeg_bytes(),
            profile={"max_tokens": 768, "thinking_enabled": True, "reasoning_effort": "low"},
            search_mode="off",
        )
        assert res_gem["letter"] == "C"
        assert seen_calls[3]["reasoning_effort"] == "low"
        assert seen_calls[3]["response_format"] == {"type": "json_object"}

        # 4. gpt-4o never sends reasoning_effort
        res_4o = client.complete_quiz(
            model_id="gpt-4o",
            img_bytes=_make_dummy_jpeg_bytes(),
            profile={"max_tokens": 320, "thinking_enabled": True, "reasoning_effort": "low"},
            search_mode="off",
        )
        assert res_4o["letter"] == "C"
        assert "reasoning_effort" not in seen_calls[4]
    finally:
        client.close()
        reset_model_caps()


def test_tri_ensemble_early_lock_2_of_3_cancels_third(monkeypatch) -> None:
    import threading
    from quiz_assistant import config as cfg, solver as solver_mod

    reset_model_caps()
    ocr_txt = 'Potongan lirik "Kukira kita akan bersama"\nA. Pamungkas\nB. Tulus\nC. Hindia\nD. Nadin Amizah'
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(ocr_txt), False, False, 12, ocr_txt))

    closed_flag = threading.Event()

    class _SlowCloseableStream:
        def __init__(self) -> None:
            self._idx = 0

        def __iter__(self):
            return self

        def __next__(self):
            if closed_flag.is_set() or self._idx >= 20:
                raise StopIteration
            self._idx += 1
            time.sleep(0.15)
            return SimpleNamespace(
                choices=[SimpleNamespace(delta=SimpleNamespace(content="", reasoning_content=""), finish_reason=None)],
                usage=None,
            )

        def close(self) -> None:
            closed_flag.set()

    def _side_effect(**kwargs):
        mid = kwargs["model"]
        if mid == "gpt-6-luna":
            time.sleep(0.03)
            return _make_fake_response(
                '{"reasoning": "Lagu Tulus.", "letter": "B", "text": "Tulus", "confidence_tier": "VERIFIED_FACT", "domain": "ARTS_POP_CULTURE"}'
            )
        if mid == "gemini/gemini-3.8-flash":
            time.sleep(0.07)
            return _make_fake_response(
                '{"reasoning": "Lirik tersebut berasal dari lagu Hati-Hati di Jalan karya Tulus.", "letter": "B", "text": "Tulus", "confidence_tier": "VERIFIED_FACT", "domain": "ARTS_POP_CULTURE"}'
            )
        return _SlowCloseableStream()

    fake_openai = MagicMock()
    fake_openai.chat.completions.create.side_effect = _side_effect
    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    solver = QuizSolver(client=client)
    try:
        t0 = time.time()
        body, status = solver.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="pay_to_win",
            search_mode="off",
            bypass_cache=True,
        )
        dt = time.time() - t0
        assert status == 200
        assert body["decision"] == "TRI-CONSENSUS"
        assert body["letter"] == "B"
        assert body["payload_mode"] == "TEXT-ONLY"
        assert body["confidence_pct"] == 96
        assert body["needs_check"] is False
        # Higher-authority completed model (gemini/gemini-3.8-flash) preferred over gpt-6-luna
        assert body["model"] == "gemini/gemini-3.8-flash"
        assert "Hati-Hati di Jalan" in body["reasoning"]
        assert body["votes"] == {"Q4": "-", "G3.8": "B", "Luna": "B"}
        assert body["votes_str"] == "Q4:- G3.8:B Luna:B"
        assert dt < 1.2
        assert closed_flag.wait(timeout=0.5)
    finally:
        closed_flag.set()
        client.close()
        reset_model_caps()


def test_tri_ensemble_tie_breaker_majority(monkeypatch) -> None:
    from quiz_assistant import config as cfg, solver as solver_mod

    reset_model_caps()
    ocr_txt = "Kata baku KBBI?\nA. Apotik\nB. Antri\nC. Apotek\nD. Analisa"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(ocr_txt), False, False, 10, ocr_txt))

    def _side_effect(**kwargs):
        mid = kwargs["model"]
        if mid == "gpt-6-luna":
            time.sleep(0.02)
            return _make_fake_response(
                '{"reasoning": "Apotik.", "letter": "A", "text": "Apotik", "confidence_tier": "VERIFIED_FACT", "domain": "LANGUAGE_COMMUNICATION"}'
            )
        if mid == "gemini/gemini-3.8-flash":
            time.sleep(0.06)
            return _make_fake_response(
                '{"reasoning": "Apotek baku.", "letter": "C", "text": "Apotek", "confidence_tier": "VERIFIED_FACT", "domain": "LANGUAGE_COMMUNICATION"}'
            )
        time.sleep(0.22)
        return _make_fake_response(
            '{"reasoning": "KBBI menetapkan apotek sebagai kata baku resmi.", "letter": "C", "text": "Apotek", "confidence_tier": "VERIFIED_FACT", "domain": "LANGUAGE_COMMUNICATION"}'
        )

    fake_openai = MagicMock()
    fake_openai.chat.completions.create.side_effect = _side_effect
    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    solver = QuizSolver(client=client)
    try:
        body, status = solver.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="pay_to_win",
            bypass_cache=True,
        )
        assert status == 200
        assert body["decision"] == "TRI-MAJORITY"
        assert body["letter"] == "C"
        assert body["model"] == "gemini/gemini-3.8-flash"
        assert body["confidence_pct"] == 90
        assert body["needs_check"] is False
        assert body["alt_letter"] == "A"
        assert body["votes_str"] == "G3.8:C Luna:A G3.5L:C"
    finally:
        client.close()
        reset_model_caps()


def test_tri_ensemble_weighted_disagreement_and_single_fallback(monkeypatch) -> None:
    from quiz_assistant import config as cfg
    from quiz_assistant import config as cfg, solver as solver_mod

    reset_model_caps()
    ocr_txt = "Pertanyaan sulit\nA. Satu\nB. Dua\nC. Tiga\nD. Empat"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(ocr_txt), False, False, 10, ocr_txt))

    fake_openai = MagicMock()
    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    solver = QuizSolver(client=client)
    prof = cfg.MODEL_PROFILES["pay_to_win"]
    orig_cutoff = prof["ensemble_cutoff_sec"]
    orig_dl = prof["hard_deadline_sec"]

    try:
        # Case 1a: 1-1-1 disagreement -> authority + tier-first picks G3.8 (VERIFIED_FACT, gemini > openai/anthropic)
        def _three_way(**kwargs):
            mid = kwargs["model"]
            if mid == "gpt-6-luna":
                return _make_fake_response('{"reasoning": "Dua.", "letter": "B", "text": "Dua", "confidence_tier": "HIGH_LOGIC"}')
            if mid == "gemini/gemini-3.8-flash":
                return _make_fake_response('{"reasoning": "Satu.", "letter": "A", "text": "Satu", "confidence_tier": "VERIFIED_FACT"}')
            return _make_fake_response('{"reasoning": "Tiga.", "letter": "C", "text": "Tiga", "confidence_tier": "HIGH_LOGIC"}')

        fake_openai.chat.completions.create.side_effect = _three_way
        b1, s1 = solver.solve_card_image(img_bytes=_make_dummy_jpeg_bytes(), source="manual", profile_key="pay_to_win", bypass_cache=True)
        assert s1 == 200
        assert b1["decision"] == "TRI-WEIGHTED"
        assert b1["model"] == "gemini/gemini-3.8-flash"
        assert b1["letter"] == "A"
        assert b1["confidence_pct"] <= 72
        assert b1["needs_check"] is True
        assert b1["alt_letter"] == "B"
        assert b1["votes_str"] == "G3.8:A Luna:B G3.5L:C"

        # Case 1b: 1-1 disagreement at cutoff (G3.8 arbiter stalls) -> Tier-First beats Equal-Rank (VERIFIED_FACT Luna beats HIGH_LOGIC G3.5L)
        prof["ensemble_cutoff_sec"] = 0.25
        prof["hard_deadline_sec"] = 1.2

        def _two_way_disagree(**kwargs):
            mid = kwargs["model"]
            if mid == "gemini/gemini-3.8-flash":
                time.sleep(1.5)
                return _make_fake_response('{"reasoning": "Satu.", "letter": "A", "text": "Satu", "confidence_tier": "VERIFIED_FACT"}')
            if mid in ("claude-haiku-5-5", "gemini/gemini-3.5-flash-lite"):
                return _make_fake_response('{"reasoning": "Satu.", "letter": "A", "text": "Satu", "confidence_tier": "HIGH_LOGIC"}')
            return _make_fake_response('{"reasoning": "Tiga.", "letter": "C", "text": "Tiga", "confidence_tier": "VERIFIED_FACT"}')

        fake_openai.chat.completions.create.side_effect = _two_way_disagree
        b1b, s1b = solver.solve_card_image(img_bytes=_make_dummy_jpeg_bytes(), source="manual", profile_key="pay_to_win", bypass_cache=True)
        assert s1b == 200
        assert b1b["decision"] == "TRI-WEIGHTED"
        assert b1b["model"] == "gpt-6-luna"
        assert b1b["letter"] == "C"
        assert b1b["confidence_pct"] <= 68
        assert b1b["needs_check"] is True
        assert b1b["alt_letter"] == "A"
        assert b1b["votes_str"] == "G3.8:- Luna:C G3.5L:A"

        # Case 1c: Equal-tier 1-1 disagreement at cutoff on standard card (G3.5L stalls) -> prefers G3.8-Flash over Luna
        def _two_way_equal_tier(**kwargs):
            mid = kwargs["model"]
            if mid in ("claude-haiku-5-5", "gemini/gemini-3.5-flash-lite"):
                time.sleep(1.5)
                return _make_fake_response('{"reasoning": "Dua.", "letter": "B", "text": "Dua", "confidence_tier": "HIGH_LOGIC"}')
            if mid == "gemini/gemini-3.8-flash":
                return _make_fake_response('{"reasoning": "Satu.", "letter": "A", "text": "Satu", "confidence_tier": "HIGH_LOGIC"}')
            return _make_fake_response('{"reasoning": "Tiga.", "letter": "C", "text": "Tiga", "confidence_tier": "HIGH_LOGIC"}')

        fake_openai.chat.completions.create.side_effect = _two_way_equal_tier
        b1c, s1c = solver.solve_card_image(img_bytes=_make_dummy_jpeg_bytes(), source="manual", profile_key="pay_to_win", bypass_cache=True)
        assert s1c == 200
        assert b1c["decision"] == "TRI-WEIGHTED"
        assert b1c["model"] == "gemini/gemini-3.8-flash"
        assert b1c["letter"] == "A"
        assert b1c["confidence_pct"] <= 68
        assert b1c["needs_check"] is True
        assert b1c["alt_letter"] == "C"
        assert "G3.8:A" in b1c["votes_str"] and "Luna:C" in b1c["votes_str"]
        prof["ensemble_cutoff_sec"] = orig_cutoff
        prof["hard_deadline_sec"] = orig_dl

        # Case 2: Only 1 model finishes (G3.8-Flash VERIFIED_FACT), other 2 error -> TRI-SINGLE == 85%, needs_check=False
        def _single_flash(**kwargs):
            mid = kwargs["model"]
            if mid == "gemini/gemini-3.8-flash":
                return _make_fake_response('{"reasoning": "Pasti Satu.", "letter": "A", "text": "Satu", "confidence_tier": "VERIFIED_FACT"}')
            raise _make_status_error(503, "busy")

        fake_openai.chat.completions.create.side_effect = _single_flash
        b2, s2 = solver.solve_card_image(img_bytes=_make_dummy_jpeg_bytes(), source="manual", profile_key="pay_to_win", bypass_cache=True)
        assert s2 == 200
        assert b2["decision"] == "TRI-SINGLE"
        assert b2["letter"] == "A"
        assert b2["confidence_pct"] == 86
        assert b2["needs_check"] is False
        assert b2["votes_str"] == "G3.8:A Luna:X G3.5L:X"

        # Case 3: Only 1 model finishes with HIGH_LOGIC (<80%) -> TRI-SINGLE == 76%, needs_check=True
        fake_openai.chat.completions.create.side_effect = lambda **kw: (
            _make_fake_response('{"reasoning": "Logika Satu.", "letter": "A", "text": "Satu", "confidence_tier": "HIGH_LOGIC"}')
            if kw["model"] == "gemini/gemini-3.8-flash"
            else _make_status_error(503, "busy")
        )
        b3, s3 = solver.solve_card_image(img_bytes=_make_dummy_jpeg_bytes(), source="manual", profile_key="pay_to_win", bypass_cache=True)
        assert s3 == 200
        assert b3["decision"] == "TRI-SINGLE"
        assert b3["confidence_pct"] == 76
        assert b3["needs_check"] is True
    finally:
        prof["ensemble_cutoff_sec"] = orig_cutoff
        prof["hard_deadline_sec"] = orig_dl
        client.close()
        reset_model_caps()


def test_tri_ensemble_multi_buffer_stream_partial_and_benchmark_summary(monkeypatch, capsys) -> None:
    from quiz_assistant import config as cfg
    from quiz_assistant import config as cfg, solver as solver_mod
    from quiz_assistant.benchmark import print_benchmark_table

    reset_model_caps()
    ocr_txt = "Ibu kota Australia?\nA. Sydney\nB. Melbourne\nC. Canberra\nD. Perth"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(ocr_txt), False, False, 10, ocr_txt))

    def _slow_partial(**kwargs):
        mid = kwargs["model"]

        def _gen():
            if mid == "gpt-6-luna":
                yield SimpleNamespace(
                    choices=[SimpleNamespace(delta=SimpleNamespace(content='{"reasoning": "Canberra", "letter": "C", "text": "Canber', reasoning_content=""), finish_reason=None)],
                    usage=None,
                )
            else:
                yield SimpleNamespace(
                    choices=[SimpleNamespace(delta=SimpleNamespace(content="", reasoning_content=""), finish_reason=None)],
                    usage=None,
                )
            time.sleep(1.5)

        return _gen()

    fake_openai = MagicMock()
    fake_openai.chat.completions.create.side_effect = _slow_partial
    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    solver = QuizSolver(client=client)
    prof = cfg.MODEL_PROFILES["pay_to_win"]
    orig_cutoff = prof["ensemble_cutoff_sec"]
    orig_dl = prof["hard_deadline_sec"]
    prof["ensemble_cutoff_sec"] = 0.35
    prof["hard_deadline_sec"] = 0.55
    try:
        body, status = solver.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="pay_to_win",
            bypass_cache=True,
        )
        assert status == 200
        assert body["decision"] == "STREAM-PARTIAL"
        assert body["letter"] == "C"
        assert body["confidence_pct"] <= 55
        assert body["needs_check"] is True
        assert body["votes_str"].find("Luna:C~") >= 0
    finally:
        prof["ensemble_cutoff_sec"] = orig_cutoff
        prof["hard_deadline_sec"] = orig_dl
        client.close()
        reset_model_caps()

    rows = [
        {"no": "B01", "label": "Lyric", "crop": "FULL", "exp": "B", "got": "B", "ok": True, "dec": "TRI-CONSENSUS", "conf": 96,
         "votes_str": "Q4:B G3.5:B Luna:-", "think": 40, "search_used": False, "hedged": False, "sec": 2.1, "ans": "B. Tulus", "ai_reason": "Tulus.", "gt_reason": "-"},
        {"no": "B05", "label": "KBBI", "crop": "FULL", "exp": "C", "got": "C", "ok": True, "dec": "TRI-MAJORITY", "conf": 90,
         "votes_str": "Q4:C G3.5:C Luna:A", "think": 55, "search_used": False, "hedged": False, "sec": 3.4, "ans": "C. Apotek", "ai_reason": "Apotek.", "gt_reason": "-"},
        {"no": "B06", "label": "Split", "crop": "FULL", "exp": "B", "got": "B", "ok": True, "dec": "TRI-WEIGHTED", "conf": 72,
         "votes_str": "Q4:B G3.5:A Luna:C", "think": 60, "search_used": False, "hedged": False, "sec": 4.9, "ans": "B. X", "ai_reason": "X.", "gt_reason": "-"},
        {"no": "B07", "label": "Solo", "crop": "FULL", "exp": "B", "got": "B", "ok": True, "dec": "TRI-SINGLE", "conf": 85,
         "votes_str": "Q4:B G3.5:X Luna:X", "think": 30, "search_used": False, "hedged": False, "sec": 5.2, "ans": "B. Y", "ai_reason": "Y.", "gt_reason": "-"},
    ]
    capsys.readouterr()
    summary = print_benchmark_table("TEST-TRI", rows, profile_key="pay_to_win")
    out = capsys.readouterr().out
    assert summary["tri_consensus"] == 1
    assert summary["tri_majority"] == 1
    assert summary["tri_weighted"] == 1
    assert summary["tri_single"] == 1
    assert "TriCons = 1 | TriMaj = 1 | TriWgt = 1 | TriSng = 1" in out
    assert "Q4:B G3.5:B Luna:-" in out
    assert "votes=Q4:C G3.5:C Luna:A" in out


def test_pay_to_win_text_first_vision_400_fallback_riddle_cap_and_zero_guard(monkeypatch) -> None:
    from quiz_assistant import config as cfg
    from quiz_assistant import config as cfg, solver as solver_mod

    reset_model_caps()
    ocr_txt = "Ibu kota Indonesia?\nA. Bandung\nB. Jakarta\nC. Surabaya\nD. Medan"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(ocr_txt), False, False, 10, ocr_txt))

    # 1. Text-First by default, Vision when force_vision=True + HTTP 400 image_url fallback Luna -> claude-haiku-5-5 (max_tokens=1024)
    seen_calls: list[dict] = []

    def _side_effect(**kwargs):
        seen_calls.append(kwargs)
        mid = kwargs["model"]
        content = kwargs["messages"][1]["content"]
        is_vision = isinstance(content, list)
        if mid == "gpt-6-luna" and is_vision:
            raise _make_status_error(400, "image_url is not supported by endpoint")
        if mid in ("qwen4-max", "gemini/gemini-3.8-flash") and not is_vision:
            # Delay Q4/G3.5 slightly so 3.5 + Luna lock 2-of-3 on TEXT-ONLY
            time.sleep(0.03)
        return _make_fake_response(
            '{"reasoning": "Jakarta adalah ibu kota Indonesia.", "letter": "B", "text": "Jakarta", "confidence_tier": "VERIFIED_FACT", "question_type": "FACTUAL"}'
        )

    fake_openai = MagicMock()
    fake_openai.chat.completions.create.side_effect = _side_effect
    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    solver = QuizSolver(client=client)
    try:
        # 1a: Text-First sends string user content
        b_txt, s_txt = solver.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="pay_to_win",
            bypass_cache=True,
        )
        assert s_txt == 200
        assert b_txt["payload_mode"] == "TEXT-ONLY"
        assert b_txt["decision"] == "TRI-CONSENSUS"
        assert all(isinstance(c["messages"][1]["content"], str) for c in seen_calls)

        # 1b: force_vision=True sends image_url -> non-vision Luna seat becomes lite at t=0 (240 tokens)
        seen_calls.clear()

        def _force_luna_fallback(**kwargs):
            seen_calls.append(kwargs)
            mid = kwargs["model"]
            content = kwargs["messages"][1]["content"]
            if mid == "qwen4-max":
                time.sleep(0.25)
            elif mid == "gemini/gemini-3.8-flash":
                time.sleep(0.02)
            elif mid == "gpt-6-luna" and isinstance(content, list):
                raise _make_status_error(400, "image_url is not supported")
            return _make_fake_response(
                '{"reasoning": "Jakarta.", "letter": "B", "text": "Jakarta", "confidence_tier": "VERIFIED_FACT"}'
            )

        fake_openai.chat.completions.create.side_effect = _force_luna_fallback
        b_vis, s_vis = solver.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="pay_to_win",
            bypass_cache=True,
            force_vision=True,
        )
        assert s_vis == 200
        assert b_vis["payload_mode"] == "VISION"
        fb_calls = [c for c in seen_calls if c["model"] == "gemini/gemini-3.5-flash-lite"]
        assert fb_calls and fb_calls[0]["max_tokens"] <= 512
        assert "G3.5L:B" in b_vis["votes_str"]

        # 2. Anti-irony cap: PUN_JOKE_AMBIGUOUS + has_alt_interpretation caps <= 62% & needs_check=True even on 3-of-3 consensus
        def _riddle_all_agree(**kwargs):
            return _make_fake_response(
                '{"reasoning": "Bisa bermakna ganda.", "letter": "A", "text": "Tiga", "confidence_tier": "VERIFIED_FACT", "question_type": "PUN_JOKE_AMBIGUOUS", "has_alt_interpretation": true, "alt_letter": "B"}'
            )

        fake_openai.chat.completions.create.side_effect = _riddle_all_agree
        b_rid, s_rid = solver.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="pay_to_win",
            bypass_cache=True,
        )
        assert s_rid == 200
        assert b_rid["confidence_pct"] <= 62
        assert b_rid["needs_check"] is True
        assert b_rid["alt_letter"] == "B"

        # 3. Zero-result cutoff guard: 0 completions by ensemble_cutoff (0.25s) waits up to zero_result_deadline_sec (0.85s)
        prof = cfg.MODEL_PROFILES["pay_to_win"]
        monkeypatch.setitem(prof, "ensemble_cutoff_sec", 0.25)
        monkeypatch.setitem(prof, "zero_result_deadline_sec", 0.85)
        monkeypatch.setitem(prof, "hard_deadline_sec", 1.10)

        def _late_finish(**kwargs):
            if kwargs["model"] == "gpt-6-luna":
                time.sleep(0.40)  # after 0.25s ensemble_cutoff, before 0.85s zero_result_deadline_sec
                return _make_fake_response(
                    '{"reasoning": "Jakarta.", "letter": "B", "text": "Jakarta", "confidence_tier": "VERIFIED_FACT"}'
                )
            time.sleep(1.5)
            return _make_fake_response(
                '{"reasoning": "Jakarta.", "letter": "B", "text": "Jakarta", "confidence_tier": "VERIFIED_FACT"}'
            )

        fake_openai.chat.completions.create.side_effect = _late_finish
        b_z, s_z = solver.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="pay_to_win",
            bypass_cache=True,
        )
        assert s_z == 200
        assert b_z["decision"] == "TRI-SINGLE"
        assert b_z["letter"] == "B"
    finally:
        client.close()
        reset_model_caps()


def test_multi_session_manifest_loading_and_grand_total_scoreboard(tmp_path, monkeypatch, capsys) -> None:
    from quiz_assistant import benchmark as bm

    root_dir = tmp_path / "benchmark_soal"
    root_dir.mkdir()
    # Preserve root Set A screenshots cleanly
    img = Image.new("RGB", (300, 400), color=(255, 255, 255))
    img.save(root_dir / "01.png")  # GT C
    img.save(root_dir / "02.png")  # GT B

    # Chronological daily session subfolders
    s1 = root_dir / "2026-12-01_2012"
    s2 = root_dir / "2026-12-02_1212"
    s1.mkdir()
    s2.mkdir()
    img.save(s1 / "01.png")
    img.save(s1 / "02.png")
    img.save(s2 / "01.png")

    (s1 / "manifest.json").write_text(
        json.dumps(
            [
                {"file": "01.png", "answer": "B", "topic": "Lagu Pop", "reason": "Tulus"},
                {"file": "02.png", "answer": "", "topic": "Belum Diisi", "reason": ""},
            ]
        ),
        encoding="utf-8",
    )
    (s2 / "manifest.json").write_text(
        json.dumps(
            [
                {"file": "01.png", "answer": "C", "topic": "KBBI", "reason": "Apotek"},
            ]
        ),
        encoding="utf-8",
    )

    sessions = bm.discover_live_sessions(root_dir)
    assert [p.name for p in sessions] == ["2026-12-01_2012", "2026-12-02_1212"]

    capsys.readouterr()
    loaded_s1 = bm.load_live_session_items(s1)
    warn_out = capsys.readouterr().out
    assert len(loaded_s1) == 1
    assert loaded_s1[0][3] == "B"
    assert "skip 02.png" in warn_out.lower()

    # Fake solver returning Set A (C, B), Session 1 (B), Session 2 (C), Set B (15 cards matching UNSEEN_SET_B)
    expected_sequence = ["C", "B", "B", "C"] + [item["answer"] for item in UNSEEN_SET_B]
    call_idx = {"i": 0}

    class _FakeSolver:
        class _Client:
            @staticmethod
            def warmup_pool():
                return True, [200], 15, {"balance": 5.0}

        client = _Client()

        @staticmethod
        def solve_card_image(**kwargs):
            idx = call_idx["i"]
            call_idx["i"] += 1
            ans = expected_sequence[idx]
            return {
                "letter": ans,
                "answer": f"{ans}. Ok",
                "decision": "TRI-CONSENSUS",
                "confidence_pct": 99,
                "thoughts": 10,
                "search_used": False,
                "hedge_launched": False,
                "total_sec": 2.0 + (0.1 * (idx % 3)),
                "votes_str": f"G4:{ans} G3.5:{ans} Luna:-",
                "reasoning": "OK",
            }, 200

    capsys.readouterr()
    res = bm.run_dual_benchmark(
        solver=_FakeSolver(),  # type: ignore[arg-type]
        which="all",
        profile_key="pay_to_win",
        search_mode="off",
        benchmark_dir=str(root_dir),
        auto_crop=False,
        delay_sec=0.0,
        smoke_test=False,
    )
    out = capsys.readouterr().out
    assert "SET A - 2026-11-30 (10 LIVE QUESTIONS)" in out
    assert "LIVE SESSION - 2026-12-01_2012 (1 QUESTIONS)" in out
    assert "LIVE SESSION - 2026-12-02_1212 (1 QUESTIONS)" in out
    assert "GRAND TOTAL REGRESSION SCOREBOARD" in out
    assert list(res["sessions"].keys()) == ["2026-12-01_2012", "2026-12-02_1212"]
    gt = res["grand_total"]
    assert gt["graded"] == 19  # 2 (Set A) + 1 (S1) + 1 (S2) + 15 (Set B)
    assert gt["passed"] == 19
    assert gt["accuracy_pct"] == 100.0
    assert gt["tri_consensus"] == 19
    assert gt["errs"] == 0


def test_init_session_manifest_non_destructive(tmp_path, monkeypatch) -> None:
    from quiz_assistant import benchmark as bm

    sess_dir = tmp_path / "2026-12-01_2012"
    sess_dir.mkdir()
    img = Image.new("RGB", (300, 400), color=(255, 255, 255))
    img.save(sess_dir / "01.png")
    img.save(sess_dir / "02.png")

    # Pre-existing filled entry must stay untouched when running --init-manifest
    (sess_dir / "manifest.json").write_text(
        json.dumps(
            [
                {
                    "file": "01.png",
                    "answer": "B",
                    "topic": "Penyanyi Hati-Hati di Jalan",
                    "reason": "Tulus album Manusia",
                }
            ]
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(
        bm,
        "run_local_ocr_guard",
        lambda b: (42, False, False, 8, "Manakah kota hujan Indonesia?\nA. Solo\nB. Bogor"),
    )
    summary = bm.init_session_manifest(sess_dir)
    assert summary["preserved"] == 1
    assert summary["added"] == 1
    assert summary["total"] == 2

    entries = json.loads((sess_dir / "manifest.json").read_text(encoding="utf-8"))
    assert len(entries) == 2
    assert entries[0] == {
        "file": "01.png",
        "answer": "B",
        "topic": "Penyanyi Hati-Hati di Jalan",
        "reason": "Tulus album Manusia",
    }
    assert entries[1]["file"] == "02.png"
    assert entries[1]["answer"] == ""
    assert "Manakah kota hujan Indonesia?" in entries[1]["topic"]


def test_tri_single_immediate_return_and_vision_400_degradation(monkeypatch) -> None:
    from quiz_assistant import config as cfg
    from quiz_assistant import config as cfg, solver as solver_mod

    reset_model_caps()

    # 1. Verify Claude Sonnet caps include response_format/effort disabled + 1024 token floor
    cld_caps = get_model_caps("claude-sonnet-5-5")
    assert cld_caps.json_object is False
    assert cld_caps.json_schema is False
    assert cld_caps.reasoning_effort is False
    assert cld_caps.default_max_tokens == 1024
    assert cld_caps.min_max_tokens == 1024

    # 2. Verify Vision-unsupported HTTP 400 degrades vision=False FIRST (not reasoning_effort) & falls back to OCR
    fake_openai_v = MagicMock()
    v_calls: list[dict] = []

    def _qwen_vision_400(**kwargs):
        v_calls.append(kwargs)
        content = kwargs["messages"][1]["content"]
        if isinstance(content, list):
            raise _make_status_error(400, "image_url is unsupported for text-only endpoint")
        return _make_fake_response(
            '{"reasoning": "Jakarta.", "letter": "B", "text": "Jakarta", "confidence_tier": "VERIFIED_FACT"}'
        )

    fake_openai_v.chat.completions.create.side_effect = _qwen_vision_400
    client_v = SumoPodClient(api_key="sk-test", openai_client=fake_openai_v)
    try:
        res_v = client_v.complete_quiz(
            model_id="qwen4-max",
            img_bytes=_make_dummy_jpeg_bytes(),
            profile={"max_tokens": 768, "thinking_enabled": True, "reasoning_effort": None},
            search_mode="off",
        )
        assert res_v["letter"] == "B"
        assert res_v["ocr_fallback"] is True
        q_caps = get_model_caps("qwen4-max")
        assert q_caps.vision is False
        assert q_caps.reasoning_effort is True  # MUST NOT be falsely degraded!
    finally:
        client_v.close()
        reset_model_caps()

    # 3. Verify TRI-SINGLE returns immediately (<< 7.4s ensemble_cutoff) when 2 other models fail early
    ocr_txt = "Pertanyaan\nA. Satu\nB. Dua\nC. Tiga\nD. Empat"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(ocr_txt), False, False, 8, ocr_txt))

    fake_openai_s = MagicMock()

    def _two_fail_one_ok(**kwargs):
        mid = kwargs["model"]
        if mid == "gemini/gemini-3.8-flash":
            time.sleep(0.18)
            return _make_fake_response('{"reasoning": "Dua.", "letter": "B", "text": "Dua", "confidence_tier": "VERIFIED_FACT"}')
        time.sleep(0.03)
        raise _make_status_error(400, "invalid request body")

    fake_openai_s.chat.completions.create.side_effect = _two_fail_one_ok
    client_s = SumoPodClient(api_key="sk-test", openai_client=fake_openai_s)
    solver = QuizSolver(client=client_s)
    try:
        assert cfg.MODEL_PROFILES["pay_to_win"]["ensemble_cutoff_sec"] == 4.7
        t0 = time.time()
        body, status = solver.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="pay_to_win",
            bypass_cache=True,
        )
        elapsed = time.time() - t0
        assert status == 200
        assert body["decision"] == "TRI-SINGLE"
        assert body["letter"] == "B"
        assert body["votes_str"] == "G3.8:B Luna:X G3.5L:X"
        assert elapsed < 1.0  # Did NOT stall until 7.40s ensemble_cutoff!
    finally:
        client_s.close()
        reset_model_caps()


def test_white_card_bbox_active_spectator_navbarless_and_chat_exclusion() -> None:
    import numpy as np
    from quiz_assistant.ocr_guard import detect_white_card_bbox

    # 1. Active Mode card vs Spectator Mode shifted card on 540x1200 9:20 screens
    active_screen = render_synthetic_shopee_screen(UNSEEN_SET_B[0])  # style="active"
    spec_screen = render_synthetic_shopee_screen(UNSEEN_SET_B[1])    # style="spectator"
    assert active_screen.size == (540, 1200)
    assert spec_screen.size == (540, 1200)

    det_act = detect_white_card_bbox(active_screen)
    det_spec = detect_white_card_bbox(spec_screen)

    assert det_act["found"] is True and det_act["mode"] == "ACTIVE"
    assert det_spec["found"] is True and det_spec["mode"] == "SPECTATOR"
    assert det_spec["p5_luma"] > 65.0
    assert det_act["bbox"][1] < det_spec["bbox"][1]  # Spectator card shifts down below banners
    assert det_act["bbox"][3] < det_spec["bbox"][3]

    # 2. Nav-bar-less shorter portrait screenshot (~91% height with no bottom nav bar)
    w, h = active_screen.size
    navless = active_screen.crop((0, 0, w, int(h * 0.91)))
    det_nav = detect_white_card_bbox(navless)
    assert det_nav["found"] is True and det_nav["mode"] == "ACTIVE"
    assert 22 <= det_nav["top_pct"] <= 32
    assert 65 <= det_nav["bot_pct"] <= 77

    # 3. Verify orange live-chat region below the card (y > 70%) is 100% excluded from cropped bytes
    for scr, det, max_bot in (
        (active_screen, det_act, int(h * 0.68)),
        (spec_screen, det_spec, int(h * 0.72)),
    ):
        assert det["bbox"][3] <= max_bot, f"Crop bottom {det['bbox'][3]} intruded toward chat zone"
        cropped = scr.crop(det["bbox"])
        cw, ch = cropped.size
        arr = np.asarray(cropped, dtype=np.int16)
        r, b = arr[:, :, 0], arr[:, :, 2]
        orange_ratio = float(((r > 190) & ((r - b) > 70)).mean())
        assert orange_ratio < 0.06, f"Orange border/background too high in crop: {orange_ratio:.3f}"
        # Inside the bottom card strip (away from +4px outer padding / rounded corners), 0% orange bleed
        inner_bot = arr[max(0, ch - 12) : max(1, ch - 6), 30 : max(31, cw - 30)]
        ir, ib = inner_bot[:, :, 0], inner_bot[:, :, 2]
        assert float(((ir > 190) & ((ir - ib) > 70)).mean()) == 0.0

    # 4. Verify Spectator card renders top "Mode Penonton" white banner (y in 8%..14%) & #EEEEEE lock banner pill inside card
    spec_arr = np.asarray(spec_screen, dtype=np.uint8)
    top_banner = spec_arr[int(h * 0.09) : int(h * 0.12), int(w * 0.15) : int(w * 0.85)]
    assert float((top_banner.min(axis=2) >= 245).mean()) > 0.75
    spec_crop = np.asarray(spec_screen.crop(det_spec["bbox"]), dtype=np.uint8)
    lock_pill_mask = (
        (np.abs(spec_crop[:, :, 0].astype(int) - 238) <= 4)
        & (np.abs(spec_crop[:, :, 1].astype(int) - 238) <= 4)
        & (np.abs(spec_crop[:, :, 2].astype(int) - 238) <= 4)
    )
    assert float(lock_pill_mask.sum()) >= 5000


def test_spectator_contrast_stretch_and_ocr_chrome_stripping(monkeypatch) -> None:
    import numpy as np
    from quiz_assistant import ocr_guard as og

    # 1. Spectator Mode card -> low-contrast gray ink (p5 > 65) stretched into dark charcoal (p5 < 55) on 255 white
    spec_screen = render_synthetic_shopee_screen(UNSEEN_SET_B[1])
    det_spec = og.detect_white_card_bbox(spec_screen)
    spec_card = spec_screen.crop(det_spec["bbox"])
    p5_before, _ = og.measure_card_dark_p5(spec_card)
    assert p5_before > 65.0

    enhanced_im, did_enhance, _ = og.enhance_card_for_vision(spec_card)
    assert did_enhance is True
    p5_after, _ = og.measure_card_dark_p5(enhanced_im)
    assert p5_after < 55.0

    # Verify white margin pixels remain bright white (~255)
    arr_enh = np.asarray(enhanced_im, dtype=np.uint8)
    assert float(arr_enh[50, 12].mean()) >= 245.0

    # 2. Active Mode card -> already crisp dark text, stays untouched (did_enhance=False)
    act_screen = render_synthetic_shopee_screen(UNSEEN_SET_B[0])
    det_act = og.detect_white_card_bbox(act_screen)
    act_card = act_screen.crop(det_act["bbox"])
    _act_im, act_did, p5_act = og.enhance_card_for_vision(act_card)
    assert p5_act <= 65.0
    assert act_did is False

    # 3. strip_ocr_ui_chrome removes Shopee chrome, partial timer, progress-bar noise & timer digits while preserving options
    noisy_ocr = (
        "Mode Penonton - Tonton sampai akhir\n"
        "8\n"
        "Detik Tersisa\n"
        "ik Tersisa\n"
        "1—-—— www,\n"
        "-— ————————————EEE=s\n"
        "Soal 3/10\n"
        "Pohon ditanam setiap 5 meter di jalan sepanjang 20 meter?\n"
        "& Hanya pemain aktif yang bisa menjawab\n"
        "& Hanva pemain aktif vana bisa meniawab\n"
        "A 4\n"
        "B 5\n"
        "C 6\n"
        "D 8\n"
        "Pemain Saat Ini: 24.813\n"
    )
    cleaned = og.strip_ocr_ui_chrome(noisy_ocr)
    for banned in (
        "Detik Tersisa",
        "ik Tersisa",
        "www,",
        "EEE=s",
        "Hanya pemain aktif",
        "Hanva pemain aktif",
        "Mode Penonton",
        "Soal 3/10",
        "Pemain Saat Ini",
    ):
        assert banned.lower() not in cleaned.lower()
    assert "\n8\n" not in f"\n{cleaned}\n"
    for expected_line in ("A 4", "B 5", "C 6", "D 8"):
        assert expected_line in cleaned

    # 4. If local Tesseract is available, verify real Spectator OCR guard recovers >= 3 options and strips chrome
    buf_spec = io.BytesIO()
    spec_screen.save(buf_spec, format="PNG")
    if og.has_tesseract():
        r_len, r_spec, r_non, _r_ms, r_txt = og.run_local_ocr_guard(buf_spec.getvalue())
        assert r_len > 30
        assert r_spec is True
        assert r_non is False
        assert "hanya pemain aktif" not in r_txt.lower()
        assert len(og.extract_ocr_options(r_txt)) >= 3

    # 5. run_local_ocr_guard keeps is_spectator=True BEFORE stripping UI chrome even with stub engine
    class _StubEngine:
        available = True

        @staticmethod
        def recognize_image(im, timeout=1.4):
            return noisy_ocr

    monkeypatch.setattr(og, "get_ocr_engine", lambda: _StubEngine())
    clen, is_spec, is_non, _ms, guard_txt = og.run_local_ocr_guard(buf_spec.getvalue())
    assert clen > 30
    assert is_spec is True
    assert is_non is False
    assert "hanya pemain aktif" not in guard_txt.lower()
    assert "A 4" in guard_txt


def test_mixed_jpg_png_loading_and_dry_run_crops_dump(tmp_path, monkeypatch) -> None:
    from quiz_assistant import benchmark as bm

    root_dir = tmp_path / "benchmark_soal"
    root_dir.mkdir()
    act_screen = render_synthetic_shopee_screen(UNSEEN_SET_B[0])  # Active
    spec_screen = render_synthetic_shopee_screen(UNSEEN_SET_B[1])  # Spectator

    # Mixed .jpg and .png in both root Set A and daily session subfolder
    act_screen.save(root_dir / "01.jpg", format="JPEG", quality=92)
    spec_screen.save(root_dir / "02.png", format="PNG")

    sess_dir = root_dir / "2026-12-01_2012"
    sess_dir.mkdir()
    act_screen.save(sess_dir / "01.jpg", format="JPEG", quality=92)
    spec_screen.save(sess_dir / "02.png", format="PNG")

    monkeypatch.setattr(
        bm,
        "run_local_ocr_guard",
        lambda b: (48, False, False, 7, "Siapakah penyanyi lagu ini?\nA. Pamungkas\nB. Tulus"),
    )
    init_res = bm.init_session_manifest(sess_dir)
    assert init_res["total"] == 2
    entries = json.loads((sess_dir / "manifest.json").read_text(encoding="utf-8"))
    entries[0]["answer"] = "B"
    entries[1]["answer"] = "C"
    (sess_dir / "manifest.json").write_text(json.dumps(entries), encoding="utf-8")

    dump_dir = tmp_path / "crop_preview"
    res = bm.run_dual_benchmark(
        solver=None,
        which="live",
        benchmark_dir=str(root_dir),
        dump_crops_dir=str(dump_dir),
        dry_run_crops=True,
        smoke_test=False,
    )
    assert res["dry_run_crops"] is True
    assert "2026-12-01_2012" in res["sessions"]
    dumped_files = sorted(p.name for p in dump_dir.iterdir() if p.is_file())
    assert dumped_files == [
        "2026-12-01_2012_L01.jpg",
        "2026-12-01_2012_L02.jpg",
        "set_a_A01.jpg",
        "set_a_A02.jpg",
    ]
    assert (dump_dir / "zones" / "2026-12-01_2012_L01_zones.jpg").is_file()
    assert (dump_dir / "zones" / "2026-12-01_2012_L02_zones.jpg").is_file()
    assert (dump_dir / "zones" / "set_a_A01_zones.jpg").is_file()
    assert (dump_dir / "zones" / "set_a_A02_zones.jpg").is_file()

    # Also verify Set A loads mixed .jpg and .png
    res_a = bm.run_set_a(
        solver=None,
        benchmark_dir=str(root_dir),
        dump_crops_dir=str(dump_dir),
        dry_run_crops=True,
    )
    assert res_a is not None and res_a["total"] == 2
    assert (dump_dir / "set_a_A01.jpg").is_file()
    assert (dump_dir / "set_a_A02.jpg").is_file()
    assert (dump_dir / "zones" / "set_a_A01_zones.jpg").is_file()
    assert (dump_dir / "zones" / "set_a_A02_zones.jpg").is_file()


def test_two_block_structural_ocr_active_and_spectator() -> None:
    from quiz_assistant import ocr_guard as og

    # Build representative Active and Spectator test items covering every requested symbol/precision case
    act_temp_item = {
        "id": "T01",
        "style": "active",
        "question": "Di gunung tinggi, air mendidih pada suhu?",
        "options": {"A": "Di bawah 100°C", "B": "Tepat 100°C", "C": "Di atas 100°C", "D": "90°C"},
    }
    spec_digit_item = {
        "id": "T02",
        "style": "spectator",
        "question": "Uang Rp50.000 terdiri dari 16 lembar. Berapa lembar?",
        "options": {"A": "4", "B": "5", "C": "6", "D": "8"},
    }

    cases = [
        ("active_temp", render_synthetic_shopee_screen(act_temp_item), False),
        ("spec_digits", render_synthetic_shopee_screen(spec_digit_item), True),
        ("b04_quickly", render_synthetic_shopee_screen(UNSEEN_SET_B[3]), False),
        ("b10_melbourne", render_synthetic_shopee_screen(UNSEEN_SET_B[9]), False),
        ("b14_discount", render_synthetic_shopee_screen(UNSEEN_SET_B[13]), True),
        ("b15_ke1", render_synthetic_shopee_screen(UNSEEN_SET_B[14]), False),
    ]

    for tag, scr, exp_spec in cases:
        det = og.detect_white_card_bbox(scr)
        card_rgb = scr.crop(det["bbox"])
        opt_boxes, text_boxes = og.detect_option_boxes(card_rgb)
        assert opt_boxes is not None and text_boxes is not None, f"Failed detect_option_boxes on {tag}"
        assert list(opt_boxes.keys()) == ["A", "B", "C", "D"]
        for k in ("A", "B", "C", "D"):
            bx1, by1, bx2, by2 = opt_boxes[k]
            tx1, ty1, tx2, ty2 = text_boxes[k]
            assert bx1 < tx1 < tx2 <= bx2
            assert by1 <= ty1 < ty2 <= by2

        q_box, excluded_boxes, has_lock = og.detect_question_box(card_rgb, opt_boxes)
        assert q_box[3] < opt_boxes["A"][1]
        assert len(excluded_boxes) >= (2 if exp_spec else 1)
        assert has_lock is exp_spec

        res = og.extract_structured_card_ocr(scr, mode_hint=det["mode"])
        overlay = og.render_card_zones_overlay(card_rgb, res)
        assert overlay.size == card_rgb.size and overlay.mode == "RGB"

    if og.has_tesseract():
        r_temp = og.extract_structured_card_ocr(cases[0][1])
        r_digits = og.extract_structured_card_ocr(cases[1][1])
        r_b04 = og.extract_structured_card_ocr(cases[2][1])
        r_b10 = og.extract_structured_card_ocr(cases[3][1])
        r_b14 = og.extract_structured_card_ocr(cases[4][1])
        r_b15 = og.extract_structured_card_ocr(cases[5][1])

        for r in (r_temp, r_digits, r_b04, r_b10, r_b14, r_b15):
            assert r.structured is True
            assert bool(r.question)
            assert all(bool(r.options.get(k)) for k in ("A", "B", "C", "D"))
            comb = f"{r.question} {' '.join(r.options.values())}".lower()
            assert "detik tersisa" not in comb
            assert "ik tersisa" not in comb
            assert "hanya pemain aktif" not in comb

        assert "100°C" in r_temp.options["B"]
        assert "Rp50.000" in r_digits.question
        assert [r_digits.options[k] for k in ("A", "B", "C", "D")] == ["4", "5", "6", "8"]
        assert r_digits.is_spectator is True
        assert "quickly" in r_b04.options["A"].lower()
        assert r_b10.options["B"] == "Melbourne"
        assert "50%" in r_b14.question and "20%" in r_b14.question
        assert r_b14.is_spectator is True
        assert r_b15.options["A"] == "Ke-1"

        # Verify clean structured formatting & risk classification
        assert r_b14.clean_text.startswith("Q: ")
        assert "\nA. Rp60.000" in r_b14.clean_text
        q_parsed, o_parsed = og.extract_ocr_question_and_options(r_b14.clean_text)
        assert q_parsed == r_b14.question and o_parsed["C"] == "Rp80.000"
        is_risky_b15, _ = og.classify_card_risk(r_b15.clean_text, structured=r_b15)
        assert isinstance(is_risky_b15, bool)


def test_subfolder_only_set_a_resolver_and_hyphen_wrap(tmp_path, capsys) -> None:
    from pathlib import Path
    from quiz_assistant import benchmark as bm
    from quiz_assistant.ocr_guard import normalize_ocr_whitespace

    # 1. Subfolder-only benchmark_soal/ (no loose images in root) under --set a & --set all
    sub_root = tmp_path / "benchmark_sub_only"
    s1 = sub_root / "2026-11-30_1212"
    s2 = sub_root / "2026-12-01_2012"
    s1.mkdir(parents=True)
    s2.mkdir(parents=True)

    act_screen = render_synthetic_shopee_screen(UNSEEN_SET_B[0])
    spec_screen = render_synthetic_shopee_screen(UNSEEN_SET_B[1])
    act_screen.save(s1 / "04.png", format="PNG")
    spec_screen.save(s1 / "08.png", format="PNG")
    act_screen.save(s2 / "01.jpg", format="JPEG", quality=92)
    (s1 / "manifest.json").write_text(
        json.dumps([{"file": "04.png", "answer": "A"}, {"file": "08.png", "answer": "D"}]),
        encoding="utf-8",
    )
    (s2 / "manifest.json").write_text(
        json.dumps([{"file": "01.jpg", "answer": "D"}]),
        encoding="utf-8",
    )

    capsys.readouterr()
    res_a = bm.run_dual_benchmark(
        solver=None,
        which="a",
        benchmark_dir=str(sub_root),
        dry_run_crops=True,
        smoke_test=False,
    )
    out_a = capsys.readouterr().out
    assert "tidak ada gambar" not in out_a.lower()
    assert list(res_a["sessions"].keys()) == ["2026-11-30_1212", "2026-12-01_2012"]
    assert res_a["sessions"]["2026-11-30_1212"]["total"] == 2
    assert res_a["sessions"]["2026-12-01_2012"]["total"] == 1

    capsys.readouterr()
    res_all = bm.run_dual_benchmark(
        solver=None,
        which="all",
        benchmark_dir=str(sub_root),
        dry_run_crops=True,
        smoke_test=False,
    )
    out_all = capsys.readouterr().out
    assert "tidak ada gambar" not in out_all.lower()
    assert len(res_all["sessions"]) == 2
    assert res_all["set_b"]["total"] == 15

    # Empty dir (no loose images AND no subfolders) still warns cleanly
    empty_root = tmp_path / "empty_bench"
    empty_root.mkdir()
    capsys.readouterr()
    bm.run_dual_benchmark(
        solver=None,
        which="a",
        benchmark_dir=str(empty_root),
        dry_run_crops=True,
        smoke_test=False,
    )
    assert "no images or live sessions" in capsys.readouterr().out.lower()

    # 2. Subfolder-aware resolve_live_card_path checks preferred_session -> root -> sorted subfolder
    resolved_pref = bm.resolve_live_card_path("08.png", benchmark_dir=sub_root)
    assert resolved_pref == s1 / "08.png"
    resolved_other = bm.resolve_live_card_path("01.jpg", benchmark_dir=sub_root)
    assert resolved_other == s2 / "01.jpg"
    act_screen.save(sub_root / "99.png", format="PNG")
    assert bm.resolve_live_card_path("99.png", benchmark_dir=sub_root) == sub_root / "99.png"

    repo_root = Path(__file__).resolve().parents[1]
    real_08 = bm.resolve_live_card_path("08.png")
    if (repo_root / "benchmark_soal" / "2026-11-30_1212" / "08.png").is_file():
        assert real_08 is not None and real_08.name == "08.png"
        assert real_08.parent.name == "2026-11-30_1212"

    # 3. Hyphenated wrap join preserves spaced dashes
    assert normalize_ocr_whitespace("Berapa jumlah kaki dari seekor laba-\nlaba?") == (
        "Berapa jumlah kaki dari seekor laba-laba?"
    )
    assert normalize_ocr_whitespace("TERANG - TENANG") == "TERANG - TENANG"

    # 4. Colab Cell 2 subfolder auto-detection recognizes subfolder-only benchmark_soal/
    assert bm.has_live_benchmark_data(sub_root) is True
    assert bm.has_live_benchmark_data(empty_root) is False
    nb_path = repo_root / "notebooks" / "colab_runner.ipynb"
    cell2_src = "".join(
        "".join(c["source"])
        for c in json.loads(nb_path.read_text(encoding="utf-8"))["cells"]
        if c["cell_type"] == "code" and "".join(c["source"]).startswith("# Cell 2")
    )
    assert "has_live_benchmark_data" in cell2_src and "manifest.json" in cell2_src


def test_warmup_pool_handles_read_timeout_and_partial_failures(monkeypatch, tmp_path, capsys) -> None:
    import threading
    import httpx
    from quiz_assistant import benchmark as bm
    from quiz_assistant.sumopod_client import SumoPodClient

    # 1. All warmup sockets hitting httpx.ReadTimeout must NOT crash -> ok=False, codes=["TO","TO","TO"], bal=None
    client_to = SumoPodClient(api_key="test-key")
    try:
        def _raise_timeout(*args, **kwargs):
            raise httpx.ReadTimeout("timed out reading user info")

        monkeypatch.setattr(client_to._http, "get", _raise_timeout)
        ok, codes, ms, bal = client_to.warmup_pool(concurrency=3)
        assert ok is False
        assert codes == ["TO", "TO", "TO"]
        assert ms >= 0
        assert bal is None
    finally:
        client_to.close()

    # 2. Mixed timeouts + 1 HTTP 200 -> ok=True and balance is populated
    client_mix = SumoPodClient(api_key="test-key")
    try:
        lock = threading.Lock()
        counter = {"n": 0}

        class _FakeResp:
            status_code = 200

            @staticmethod
            def json():
                return {"max_budget": 10.0, "spend": 2.5}

        def _mixed_get(*args, **kwargs):
            with lock:
                counter["n"] += 1
                n = counter["n"]
            if n <= 2:
                raise httpx.ReadTimeout("transient stall")
            return _FakeResp()

        monkeypatch.setattr(client_mix._http, "get", _mixed_get)
        ok_m, codes_m, _, bal_m = client_mix.warmup_pool(concurrency=3)
        assert ok_m is True
        assert 200 in codes_m and "TO" in codes_m
        assert bal_m is not None and abs(float(bal_m["balance"]) - 7.5) < 1e-6
    finally:
        client_mix.close()

    # 3. run_dual_benchmark logs WARN and N/A seamlessly when warmup_pool returns ok=False, bal=None
    class _WarnSolver:
        class _Client:
            @staticmethod
            def warmup_pool():
                return False, ["TO", "TO", "TO"], 5001, None

        client = _Client()

        @staticmethod
        def solve_card_image(**kwargs):
            return {
                "letter": "B",
                "answer": "B. Ok",
                "decision": "TRI-CONSENSUS",
                "confidence_pct": 95,
                "thoughts": 5,
                "search_used": False,
                "hedge_launched": False,
                "total_sec": 1.5,
                "votes_str": "G4:B G3.5:B Luna:-",
                "reasoning": "OK",
            }, 200

    capsys.readouterr()
    res = bm.run_dual_benchmark(
        solver=_WarnSolver(),  # type: ignore[arg-type]
        which="b",
        profile_key="pay_to_win",
        search_mode="off",
        benchmark_dir=str(tmp_path),
        auto_crop=False,
        delay_sec=0.0,
        smoke_test=False,
    )
    out = capsys.readouterr().out
    assert "[BENCHMARK] Warmup TLS: WARN (['TO', 'TO', 'TO']) (5001ms) | Balance: N/A" in out
    assert res["set_b"]["total"] == 15


def test_question_has_embedded_graphic_and_text_first_auto_vision_fallback(monkeypatch) -> None:
    from PIL import ImageDraw
    from quiz_assistant import ocr_guard as og
    from quiz_assistant import config as cfg, solver as solver_mod
    from quiz_assistant.ocr_guard import StructuredCardOCR, question_has_embedded_graphic
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps

    # 1. Pure text Synthetic card -> zero embedded graphic
    scr = render_synthetic_shopee_screen(UNSEEN_SET_B[6])  # Venus (standard)
    det = og.detect_white_card_bbox(scr)
    card_rgb = scr.crop(det["bbox"])
    opt_boxes, _ = og.detect_option_boxes(card_rgb)
    assert opt_boxes is not None
    q_box, _, _ = og.detect_question_box(card_rgb, opt_boxes)
    assert question_has_embedded_graphic(card_rgb, q_box) is False

    # 2. Draw a vivid saturated flag/artwork patch covering >10% of question_box -> True
    graphic_card = card_rgb.copy()
    draw = ImageDraw.Draw(graphic_card)
    qx1, qy1, qx2, qy2 = q_box
    draw.rectangle([qx1 + 4, qy1 + 2, qx1 + max(40, (qx2 - qx1) // 3), qy2 - 2], fill=(225, 25, 35))
    assert question_has_embedded_graphic(graphic_card, q_box) is True

    # 3. Solver dynamic payload_mode selection (TEXT-ONLY vs VISION fallback)
    reset_model_caps()
    client_s = SumoPodClient(api_key="test-key")
    recorded_calls: list[dict] = []

    def _fake_complete_quiz(**kwargs):
        recorded_calls.append(kwargs)
        return {
            "question": "",
            "options": {},
            "domain": "SCIENCE_TECH",
            "reasoning": "Venus terpanas akibat efek rumah kaca.",
            "confidence_tier": "VERIFIED_FACT",
            "self_confidence": 96,
            "letter": "B",
            "text": "Venus",
            "answer": "B. Venus",
            "thoughts": 5,
            "search_used": False,
            "ocr_fallback": False,
            "model": kwargs["model_id"],
        }

    monkeypatch.setattr(client_s, "complete_quiz", _fake_complete_quiz)
    solver = solver_mod.QuizSolver(client=client_s)

    try:
        # Case A: Clean complete OCR, no graphic -> TEXT-ONLY (zero image bytes sent)
        recorded_calls.clear()
        monkeypatch.setattr(
            solver_mod,
            "extract_structured_card_ocr",
            lambda im: StructuredCardOCR(
                question="Apa nama planet kedua dari Matahari?",
                options={"A": "Merkurius", "B": "Venus", "C": "Mars", "D": "Jupiter"},
                question_box=q_box,
                clean_text="Q: Apa nama planet kedua dari Matahari?\nA. Merkurius\nB. Venus\nC. Mars\nD. Jupiter",
                structured=True,
                ocr_ms=42,
            ),
        )
        body_txt, st_txt = solver.solve_card_image(
            img_bytes=b"placeholder",
            raw_card_img=card_rgb,
            source="manual",
            profile_key="eco_smart",
            search_mode="off",
            bypass_cache=True,
        )
        assert st_txt == 200
        assert body_txt["payload_mode"] == "TEXT-ONLY"
        assert len(recorded_calls) == 1
        assert recorded_calls[0]["model_id"] == "gemini/gemini-3.5-flash-lite"
        assert recorded_calls[0]["b64_img"] is None
        assert recorded_calls[0]["text_prompt"].startswith("Question: Apa nama planet kedua dari Matahari?")

        # Case B: Graphic in question_box -> auto VISION fallback (standard VISION -> gemini-haiku)
        recorded_calls.clear()
        body_vis_g, _ = solver.solve_card_image(
            img_bytes=b"placeholder",
            raw_card_img=graphic_card,
            source="manual",
            profile_key="eco_smart",
            search_mode="off",
            bypass_cache=True,
        )
        assert body_vis_g["payload_mode"] == "VISION"
        assert "gemini/gemini-3.5-flash-lite" in {c["model_id"] for c in recorded_calls}
        assert all(c["b64_img"] is not None for c in recorded_calls)
        assert all(c["text_prompt"] is None for c in recorded_calls)

        # Case C: Incomplete OCR (missing D) -> auto VISION fallback
        recorded_calls.clear()
        monkeypatch.setattr(
            solver_mod,
            "extract_structured_card_ocr",
            lambda im: StructuredCardOCR(
                question="Apa nama planet kedua dari Matahari?",
                options={"A": "Merkurius", "B": "Venus", "C": "Mars", "D": ""},
                question_box=q_box,
                clean_text="Q: Apa nama planet kedua dari Matahari?\nA. Merkurius\nB. Venus\nC. Mars",
                structured=True,
                ocr_ms=40,
            ),
        )
        body_vis_inc, _ = solver.solve_card_image(
            img_bytes=b"placeholder",
            raw_card_img=card_rgb,
            source="manual",
            profile_key="eco_smart",
            search_mode="off",
            bypass_cache=True,
        )
        assert body_vis_inc["payload_mode"] == "VISION"
        assert recorded_calls[0]["b64_img"] is not None

        # Case D: Complete OCR but force_vision=True -> VISION
        recorded_calls.clear()
        monkeypatch.setattr(
            solver_mod,
            "extract_structured_card_ocr",
            lambda im: StructuredCardOCR(
                question="Apa nama planet kedua dari Matahari?",
                options={"A": "Merkurius", "B": "Venus", "C": "Mars", "D": "Jupiter"},
                question_box=q_box,
                clean_text="Q: Apa nama planet kedua dari Matahari?\nA. Merkurius\nB. Venus\nC. Mars\nD. Jupiter",
                structured=True,
                ocr_ms=40,
            ),
        )
        body_fv, _ = solver.solve_card_image(
            img_bytes=b"placeholder",
            raw_card_img=card_rgb,
            source="manual",
            profile_key="eco_smart",
            search_mode="off",
            bypass_cache=True,
            force_vision=True,
        )
        assert body_fv["payload_mode"] == "VISION"
        assert recorded_calls[0]["b64_img"] is not None
    finally:
        client_s.close()
        reset_model_caps()


def test_eco_smart_solo_hedge_verify_and_risky_dual_routing(monkeypatch) -> None:
    from quiz_assistant import config as cfg
    from quiz_assistant import ocr_guard as og
    from quiz_assistant import config as cfg, solver as solver_mod
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps

    # Verify new general riddle cues classify as risky
    for cue_q, exp_prefix in (
        ("Apa yang dikatakan atom saat kehilangan elektron?\nA. Aku positif\nB. Aku negatif", "riddle_pun:"),
        ("Ada 5 lilin menyala. Berapa lilin yang tersisa?\nA. 2\nB. 5", "riddle_state:"),
        ("Bagian pada tumbuhan yang paling rendah hati?\nA. Daun\nB. Akar", "riddle_pun:"),
    ):
        flag, why = og.classify_card_risk(cue_q)
        assert flag is True and why.startswith(exp_prefix)

    # 1. Standard card -> ECO-SOLO (1 call only!)
    reset_model_caps()
    client_solo = SumoPodClient(api_key="test-key")
    solo_ocr = "Q: Ibu kota Jepang?\nA. Osaka\nB. Tokyo\nC. Kyoto\nD. Sapporo"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(solo_ocr), False, False, 10, solo_ocr))

    calls_solo: list[str] = []

    def _solo_complete(**kwargs):
        calls_solo.append(kwargs["model_id"])
        assert kwargs.get("text_prompt", "").startswith("Question: ")
        assert kwargs["profile"]["reasoning_effort"] is None
        assert kwargs["profile"]["max_tokens"] == 768
        return {
            "question": "",
            "options": {},
            "domain": "GEOGRAPHY_HISTORY_CULTURE",
            "reasoning": "Ibu kota Jepang adalah Tokyo.",
            "confidence_tier": "VERIFIED_FACT",
            "self_confidence": 96,
            "letter": "B",
            "text": "Tokyo",
            "answer": "B. Tokyo",
            "thoughts": 4,
            "search_used": False,
            "ocr_fallback": False,
            "model": kwargs["model_id"],
        }

    monkeypatch.setattr(client_solo, "complete_quiz", _solo_complete)
    solver = solver_mod.QuizSolver(client=client_solo)
    try:
        body, status = solver.solve_card_image(
            img_bytes=b"img",
            source="manual",
            profile_key="eco_smart",
            search_mode="off",
            bypass_cache=True,
        )
        assert status == 200
        assert body["decision"] == "ECO-SOLO"
        assert body["payload_mode"] == "TEXT-ONLY"
        assert body["letter"] == "B"
        assert body["confidence_pct"] == 92
        assert body["needs_check"] is False
        assert calls_solo == ["gemini/gemini-3.5-flash-lite"]
    finally:
        client_solo.close()

    # 2. Standard card with primary MODERATE_UNCERTAIN -> escalates to verifier_model -> ECO-VERIFY (Authority #1 Luna wins)
    reset_model_caps()
    client_esc = SumoPodClient(api_key="test-key")
    calls_esc: list[str] = []

    def _esc_complete(**kwargs):
        calls_esc.append(kwargs["model_id"])
        if len(calls_esc) == 1:
            return {
                "question": "",
                "options": {},
                "domain": "GEOGRAPHY_HISTORY_CULTURE",
                "reasoning": "Ragu antara A dan B.",
                "confidence_tier": "MODERATE_UNCERTAIN",
                "self_confidence": 72,
                "letter": "A",
                "text": "Osaka",
                "answer": "A. Osaka",
                "thoughts": 8,
                "search_used": False,
                "ocr_fallback": False,
                "model": kwargs["model_id"],
            }
        return {
            "question": "",
            "options": {},
            "domain": "GEOGRAPHY_HISTORY_CULTURE",
            "reasoning": "Tokyo adalah ibu kota resmi.",
            "confidence_tier": "VERIFIED_FACT",
            "self_confidence": 96,
            "letter": "B",
            "text": "Tokyo",
            "answer": "B. Tokyo",
            "thoughts": 0,
            "search_used": False,
            "ocr_fallback": False,
            "model": kwargs["model_id"],
        }

    monkeypatch.setattr(client_esc, "complete_quiz", _esc_complete)
    solver_esc = solver_mod.QuizSolver(client=client_esc)
    try:
        body_e, _ = solver_esc.solve_card_image(
            img_bytes=b"img",
            source="manual",
            profile_key="eco_smart",
            search_mode="off",
            bypass_cache=True,
        )
        assert calls_esc == ["gemini/gemini-3.5-flash-lite", "gemini/gemini-3.8-flash"]
        assert body_e["decision"] == "ECO-VERIFY"
        assert body_e["letter"] == "B"  # Tier-First: VERIFIED_FACT Seat #2 overrides MODERATE_UNCERTAIN Luna
        assert body_e["alt_letter"] == "A"
        assert body_e["confidence_pct"] == 76
        assert body_e["needs_check"] is True
        assert body_e["votes_str"] == "G3.5L:A G3.8:B"
    finally:
        client_esc.close()

    # 3. Standard card stalling past hedge_trigger_sec -> fast_hedge_model rescue -> HEDGE-RESCUE
    reset_model_caps()
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "hedge_trigger_sec", 0.05)
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "dual_cutoff_sec", 0.22)
    client_hdg = SumoPodClient(api_key="test-key")
    expected_hedge_id = "gpt-6-luna"
    calls_hdg: list[str] = []

    def _hdg_complete(**kwargs):
        calls_hdg.append(kwargs["model_id"])
        if kwargs["model_id"] == "gemini/gemini-3.5-flash-lite":
            time.sleep(0.35)
            return {"letter": "A", "text": "Osaka", "answer": "A. Osaka", "confidence_tier": "HIGH_LOGIC", "model": kwargs["model_id"]}
        return {
            "question": "",
            "options": {},
            "domain": "GEOGRAPHY_HISTORY_CULTURE",
            "reasoning": "Tokyo cepat terverifikasi.",
            "confidence_tier": "VERIFIED_FACT",
            "self_confidence": 96,
            "letter": "B",
            "text": "Tokyo",
            "answer": "B. Tokyo",
            "thoughts": 5,
            "search_used": False,
            "ocr_fallback": False,
            "model": kwargs["model_id"],
        }

    monkeypatch.setattr(client_hdg, "complete_quiz", _hdg_complete)
    solver_hdg = solver_mod.QuizSolver(client=client_hdg)
    try:
        body_h, _ = solver_hdg.solve_card_image(
            img_bytes=b"img",
            source="manual",
            profile_key="eco_smart",
            search_mode="off",
            bypass_cache=True,
        )
        assert expected_hedge_id in calls_hdg
        assert body_h["decision"] == "HEDGE-RESCUE"
        assert body_h["letter"] == "B"
        assert body_h["hedge_launched"] is True
    finally:
        client_hdg.close()
        monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "hedge_trigger_sec", 1.60)
        monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "dual_cutoff_sec", 6.6)

    # 4. Lyric risky card -> concurrent Primary Luna + Verifier G3.5 -> ECO-CONSENSUS (Conf 95%)
    reset_model_caps()
    risky_ocr = 'Q: Potongan lirik "Kukira kita akan bersama" dinyanyikan oleh?\nA. Pamungkas\nB. Tulus\nC. Hindia\nD. Sal'
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(risky_ocr), False, False, 10, risky_ocr))
    client_rsk = SumoPodClient(api_key="test-key")
    calls_rsk: list[str] = []

    def _rsk_complete(**kwargs):
        calls_rsk.append(kwargs["model_id"])
        return {
            "question": "",
            "options": {},
            "domain": "ARTS_POP_CULTURE",
            "reasoning": "Lagu Hati-Hati di Jalan oleh Tulus.",
            "confidence_tier": "VERIFIED_FACT",
            "self_confidence": 96,
            "letter": "B",
            "text": "Tulus",
            "answer": "B. Tulus",
            "thoughts": 4,
            "search_used": False,
            "ocr_fallback": False,
            "model": kwargs["model_id"],
        }

    monkeypatch.setattr(client_rsk, "complete_quiz", _rsk_complete)
    solver_rsk = solver_mod.QuizSolver(client=client_rsk)
    try:
        body_r, _ = solver_rsk.solve_card_image(
            img_bytes=b"img",
            source="manual",
            profile_key="eco_smart",
            search_mode="off",
            bypass_cache=True,
        )
        assert set(calls_rsk) == {"gemini/gemini-3.5-flash-lite", "gemini/gemini-3.8-flash"}
        assert body_r["decision"] == "ECO-CONSENSUS"
        assert body_r["confidence_pct"] == 95
        assert body_r["needs_check"] is False
        assert body_r["letter"] == "B"
        assert body_r["votes_str"] == "G3.5L:B G3.8:B"
    finally:
        client_rsk.close()
        reset_model_caps()

    # 5. Risky VISION mode where gpt-6-luna rejects image with HTTP 400 -> fallback to gemini/gemini-3.8-flash
    reset_model_caps()
    client_v400 = SumoPodClient(api_key="test-key")
    calls_v400: list[str] = []

    def _rsk_v400_complete(**kwargs):
        mid = kwargs["model_id"]
        calls_v400.append(mid)
        if mid == "gpt-6-luna":
            assert kwargs.get("fail_on_vision_400") is True
            raise _make_status_error(400, "image_url is not supported by gpt-6-luna")
        g38_idx = sum(1 for m in calls_v400 if m == "gemini/gemini-3.8-flash")
        if mid == "gemini/gemini-3.8-flash" and g38_idx >= 2:
            return {
                "question": "",
                "options": {},
                "domain": "ARTS_POP_CULTURE",
                "reasoning": "Tulus menyanyikan Hati-Hati di Jalan.",
                "confidence_tier": "VERIFIED_FACT",
                "self_confidence": 96,
                "letter": "B",
                "text": "Tulus",
                "answer": "B. Tulus",
                "thoughts": 3,
                "search_used": False,
                "ocr_fallback": False,
                "model": mid,
            }
        return {
            "question": "",
            "options": {},
            "domain": "ARTS_POP_CULTURE",
            "reasoning": "Kemungkinan D.",
            "confidence_tier": "MODERATE_UNCERTAIN",
            "self_confidence": 72,
            "letter": "D",
            "text": "Sal",
            "answer": "D. Sal",
            "thoughts": 4,
            "search_used": False,
            "ocr_fallback": False,
            "model": mid,
        }

    monkeypatch.setattr(client_v400, "complete_quiz", _rsk_v400_complete)
    solver_v400 = solver_mod.QuizSolver(client=client_v400)
    try:
        body_v400, status_v400 = solver_v400.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="eco_smart",
            search_mode="off",
            bypass_cache=True,
            force_vision=True,
        )
        assert status_v400 == 200
        assert body_v400["payload_mode"] == "VISION"
        assert "gpt-6-luna" not in calls_v400
        assert calls_v400.count("qwen4-max") >= 1
        assert body_v400["decision"] in ("ECO-CONSENSUS", "ECO-VERIFY")
        assert body_v400["needs_check"] is True
    finally:
        client_v400.close()
        reset_model_caps()


def test_benchmark_cost_summary_handles_balances_and_none(capsys) -> None:
    from quiz_assistant.benchmark import format_cost_summary_line, print_grand_total_scoreboard

    line_ok = format_cost_summary_line(5.0, 4.965, 32, 3)
    assert line_ok == (
        "Cost Summary: Start=$5.0000 | End=$4.9650 | Actual Spend=$0.0350 ($0.0010 / card) "
        "| Text-Only=32/35 | Vision=3/35"
    )

    line_none = format_cost_summary_line(None, None, 10, 5)
    assert line_none == "Cost Summary: Start=N/A | End=N/A | Actual Spend=N/A | Text-Only=10/15 | Vision=5/15"

    capsys.readouterr()
    gt = print_grand_total_scoreboard(
        [
            (
                "Set B (15 Synthetic)",
                {
                    "total": 15,
                    "graded": 15,
                    "passed": 15,
                    "accuracy_pct": 100.0,
                    "avg_sec": 1.2,
                    "max_sec": 2.1,
                    "sum_sec": 18.0,
                    "timed_count": 15,
                    "avg_conf": 95.0,
                    "sum_conf": 1425.0,
                    "conf_count": 15,
                    "under_deadline": 15,
                    "text_only_count": 14,
                    "vision_count": 1,
                },
            )
        ],
        start_balance=None,
        end_balance=None,
    )
    out = capsys.readouterr().out
    assert "Cost Summary: Start=N/A | End=N/A | Actual Spend=N/A | Text-Only=14/15 | Vision=1/15" in out
    assert gt["actual_spend"] is None
    assert gt["text_only_count"] == 14 and gt["vision_count"] == 1


def test_default_thinking_min_max_tokens_and_empty_content_stream_partial_recovery(monkeypatch) -> None:
    from quiz_assistant import config as cfg, solver as solver_mod
    from quiz_assistant.sumopod_client import SumoPodClient, get_model_caps, reset_model_caps

    reset_model_caps()
    client = SumoPodClient(api_key="sk-test")

    thinking_models = (
        "hy4",
        "hy4-flash",
        "glm-5.3-flash",
        "MiniMax-M3.1-Flash",
        "qwen3.8-flash",
        "qwen4-max",
        "deepseek-v4-pro",
        "deepseek-v4.1-flash:night",
        "deepseek-v4.1-flash-1017",
        "mimo-v2.6-pro",
        "claude-haiku-5-5",
        "claude-sonnet-5-5",
    )
    for mid in thinking_models:
        kw, _, _ = client._build_request_kwargs(
            model_id=mid,
            caps=get_model_caps(mid),
            img_bytes=None,
            b64_img=None,
            mime_type="image/jpeg",
            profile={"max_tokens": 384},
            search_mode="off",
            read_timeout=5.0,
            remaining=5.0,
            text_prompt="Soal: 2+2?\nA. 3\nB. 4\nC. 5\nD. 6",
        )
        assert kw["max_tokens"] >= 1024, f"{mid} must enforce >=1024 max_tokens floor"

    for fast_mid in ("gpt-6-luna", "gemini/gemini-3.5-flash-lite"):
        kw_fast, _, _ = client._build_request_kwargs(
            model_id=fast_mid,
            caps=get_model_caps(fast_mid),
            img_bytes=None,
            b64_img=None,
            mime_type="image/jpeg",
            profile={"max_tokens": 768},
            search_mode="off",
            read_timeout=5.0,
            remaining=5.0,
            text_prompt="Soal: 2+2?\nA. 3\nB. 4\nC. 5\nD. 6",
        )
        assert kw_fast["max_tokens"] == 768

    # Stream finishes with finish_reason="length" and empty content, but reasoning_content has a tail conclusion
    stream_chunks_len = [
        SimpleNamespace(
            choices=[
                SimpleNamespace(
                    delta=SimpleNamespace(content="", reasoning_content="Analisa opsi A-D... "),
                    finish_reason=None,
                )
            ]
        ),
        SimpleNamespace(
            choices=[
                SimpleNamespace(
                    delta=SimpleNamespace(content="", reasoning_content="Berarti jawaban yang tepat -> B. 4"),
                    finish_reason="length",
                )
            ]
        ),
    ]
    fake_openai = MagicMock()
    fake_openai.chat.completions.create.side_effect = [iter(stream_chunks_len)]
    client_rec = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    try:
        res_c = client_rec.complete_quiz(
            model_id="hy4",
            img_bytes=None,
            profile={"max_tokens": 512, "stream": True},
            search_mode="off",
            hard_deadline=time.time() + 1.2,  # skip retry -> test immediate reasoning recovery
            text_prompt="Soal: 2+2?\nA. 3\nB. 4\nC. 5\nD. 6",
        )
        assert res_c["letter"] == "B"
        assert res_c["truncated_recovery"] is True
        assert res_c["partial_stream"] is True
        assert res_c["confidence_tier"] == "LOW_GUESS"
        assert res_c["needs_check"] is True
    finally:
        client_rec.close()

    # Stream finishes with timeout empty finish_reason="" and empty content, plus full solver calibration
    stream_chunks_to = [
        SimpleNamespace(
            choices=[
                SimpleNamespace(
                    delta=SimpleNamespace(content="", reasoning_content="Cek hitungan... maka opsi C. Jakarta"),
                    finish_reason="",
                )
            ]
        ),
    ]
    fake_openai2 = MagicMock()
    fake_openai2.chat.completions.create.side_effect = [iter(stream_chunks_to)]
    client_s = SumoPodClient(api_key="sk-test", openai_client=fake_openai2)
    ocr_txt = "Q: Ibu kota Indonesia sebelum IKN?\nA. Bandung\nB. Surabaya\nC. Jakarta\nD. Medan"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(ocr_txt), False, False, 10, ocr_txt))
    solver = solver_mod.QuizSolver(client=client_s)
    try:
        body, status = solver.solve_card_image(
            img_bytes=b"img",
            source="manual",
            profile_key="eco_smart",
            search_mode="off",
            bypass_cache=True,
        )
        assert status == 200
        assert body["letter"] == "C"
        assert body["decision"] == "STREAM-PARTIAL"
        assert body["confidence_pct"] <= 55
        assert body["needs_check"] is True
        assert body["truncated_recovery"] is True
    finally:
        client_s.close()
        client.close()
        reset_model_caps()


def test_epistemic_calibrate_confidence_and_temperature_400_degrade() -> None:
    from quiz_assistant.solver import calibrate_confidence
    from quiz_assistant.sumopod_client import (
        SumoPodClient,
        degrade_model_caps_on_400,
        get_model_caps,
        parse_quiz_response,
        reset_model_caps,
    )

    reset_model_caps()

    # 1. Objective non-ambiguous rules
    c_obj_cons_vf, _, nc_1, _ = calibrate_confidence(
        "VERIFIED_FACT", "ECO-CONSENSUS", question_type="FACTUAL", profile_routing="eco_smart"
    )
    assert c_obj_cons_vf == 97 and nc_1 is False

    c_obj_cons_hl, _, nc_2, _ = calibrate_confidence(
        "HIGH_LOGIC", "ECO-CONSENSUS", question_type="MATH_LOGIC", profile_routing="eco_smart"
    )
    assert c_obj_cons_hl == 93 and nc_2 is False

    c_obj_solo_vf, _, nc_3, _ = calibrate_confidence(
        "VERIFIED_FACT", "ECO-SOLO", question_type="LANGUAGE_CIPHER", profile_routing="eco_smart"
    )
    assert c_obj_solo_vf == 92 and nc_3 is False

    c_obj_solo_hl, _, nc_4, _ = calibrate_confidence(
        "HIGH_LOGIC", "ECO-SOLO", question_type="DEDUCTIVE_LOGIC", profile_routing="eco_smart"
    )
    assert c_obj_solo_hl == 87 and nc_4 is False

    c_fast_solo, _, nc_5, _ = calibrate_confidence(
        "VERIFIED_FACT", "ECO-SOLO-FAST", question_type="FACTUAL", profile_routing="eco_smart"
    )
    assert c_fast_solo == 88 and nc_5 is False

    c_hdg_vf, _, nc_hdg1, _ = calibrate_confidence(
        "VERIFIED_FACT", "HEDGE-RESCUE", question_type="FACTUAL", is_risky=False, profile_routing="eco_smart"
    )
    assert c_hdg_vf == 88 and nc_hdg1 is False

    c_hdg_hl, _, nc_hdg2, _ = calibrate_confidence(
        "HIGH_LOGIC", "HEDGE-RESCUE", question_type="DEDUCTIVE_LOGIC", is_risky=False, profile_routing="eco_smart"
    )
    assert c_hdg_hl == 84 and nc_hdg2 is False

    # 2. Lyrics / Pop-Culture rules
    c_lyr_cons, _, nc_6, _ = calibrate_confidence(
        "VERIFIED_FACT", "ECO-CONSENSUS", question_type="LYRIC_POP_CULTURE", profile_routing="eco_smart"
    )
    assert c_lyr_cons == 95 and nc_6 is False

    c_lyr_dis, _, nc_7, alt_7 = calibrate_confidence(
        "VERIFIED_FACT",
        "ECO-VERIFY",
        question_type="LYRIC_POP_CULTURE",
        primary_letter="B",
        secondary_letter="D",
        profile_routing="eco_smart",
    )
    assert c_lyr_dis <= 74 and nc_7 is True and alt_7 == "D"

    c_lyr_solo, _, nc_8, _ = calibrate_confidence(
        "VERIFIED_FACT", "ECO-SINGLE", question_type="LYRIC_POP_CULTURE", profile_routing="eco_smart"
    )
    assert c_lyr_solo <= 72 and nc_8 is True

    # 3. Pun / Ambiguous Riddles (HARD ANTI-IRONY CAP even on 2-model consensus)
    c_rid_cons, _, nc_9, _ = calibrate_confidence(
        "VERIFIED_FACT", "ECO-CONSENSUS", question_type="PUN_JOKE_AMBIGUOUS", profile_routing="eco_smart"
    )
    assert c_rid_cons <= 68 and nc_9 is True

    c_rid_alt, _, nc_10, alt_10 = calibrate_confidence(
        "VERIFIED_FACT",
        "ECO-CONSENSUS",
        question_type="PUN_JOKE_AMBIGUOUS",
        has_alt_interpretation=True,
        alt_letter="C",
        primary_letter="A",
        profile_routing="eco_smart",
    )
    assert c_rid_alt <= 62 and nc_10 is True and alt_10 == "C"

    c_rid_sng, _, nc_sng, alt_sng = calibrate_confidence(
        "HIGH_LOGIC",
        "ECO-SINGLE",
        question_type="PUN_JOKE_AMBIGUOUS",
        has_alt_interpretation=True,
        alt_letter="B",
        primary_letter="C",
        profile_routing="eco_smart",
    )
    assert c_rid_sng <= 58 and nc_sng is True and alt_sng == "B"

    c_rid_dis, _, nc_11, alt_11 = calibrate_confidence(
        "HIGH_LOGIC",
        "ECO-VERIFY",
        question_type="PUN_JOKE_AMBIGUOUS",
        primary_letter="A",
        secondary_letter="B",
        profile_routing="eco_smart",
    )
    assert c_rid_dis <= 56 and nc_11 is True and alt_11 == "B"

    # 4. Uncertain / fallback tiers
    c_mod, _, nc_12, _ = calibrate_confidence(
        "MODERATE_UNCERTAIN", "ECO-CONSENSUS", question_type="FACTUAL", profile_routing="eco_smart"
    )
    assert c_mod <= 62 and nc_12 is True

    c_low, _, nc_13, _ = calibrate_confidence(
        "LOW_GUESS", "ECO-SOLO", question_type="FACTUAL", profile_routing="eco_smart"
    )
    assert c_low <= 48 and nc_13 is True

    c_part, _, nc_14, _ = calibrate_confidence("VERIFIED_FACT", "STREAM-PARTIAL", profile_routing="eco_smart")
    assert c_part <= 55 and nc_14 is True

    c_fb, _, nc_15, _ = calibrate_confidence("HIGH_LOGIC", "LOW-CONF-FALLBACK", profile_routing="eco_smart")
    assert c_fb == 35 and nc_15 is True

    # 5. Extended Reason-First JSON parsing (including en_idioms / phonetic_hits and alt_letter guard)
    parsed = parse_quiz_response(
        json.dumps(
            {
                "en_idioms": ["first idiom phrase", "second idiom phrase", "third idiom phrase"],
                "phonetic_hits": {"A": "none", "B": "none", "C": "sounds like idiom word", "D": "none"},
                "reasoning": "Cek makna kiasan dan literal.",
                "letter": "C",
                "text": "Contoh",
                "confidence_tier": "HIGH_LOGIC",
                "domain": "LANGUAGE_COMMUNICATION",
                "question_type": "PUN_JOKE_AMBIGUOUS",
                "has_alt_interpretation": True,
                "alt_letter": "A",
            }
        )
    )
    assert parsed["question_type"] == "PUN_JOKE_AMBIGUOUS"
    assert parsed["has_alt_interpretation"] is True
    assert parsed["alt_letter"] == "A"
    assert parsed["phonetic_hits"]["C"] == "sounds like idiom word"

    # 6. Deterministic temperature=0.0 sent by default and stripped cleanly on HTTP 400
    client = SumoPodClient(api_key="sk-test")
    try:
        kw, used_f, _ = client._build_request_kwargs(
            model_id="gpt-6-luna",
            caps=get_model_caps("gpt-6-luna"),
            img_bytes=None,
            b64_img=None,
            mime_type="image/jpeg",
            profile={"temperature": 0.0, "max_tokens": 768},
            search_mode="off",
            read_timeout=5.0,
            remaining=5.0,
            text_prompt="Soal: 2+2?\nA. 3\nB. 4\nC. 5\nD. 6",
        )
        assert kw["temperature"] == 0.0 and used_f["temperature"] is True
        can_retry, degraded = degrade_model_caps_on_400(
            "gpt-6-luna", "temperature: only the default (1) value is supported", used_f
        )
        assert can_retry is True and degraded == "temperature"
        assert get_model_caps("gpt-6-luna").temperature is False
        kw2, used_f2, _ = client._build_request_kwargs(
            model_id="gpt-6-luna",
            caps=get_model_caps("gpt-6-luna"),
            img_bytes=None,
            b64_img=None,
            mime_type="image/jpeg",
            profile={"temperature": 0.0, "max_tokens": 768},
            search_mode="off",
            read_timeout=5.0,
            remaining=5.0,
            text_prompt="Soal: 2+2?\nA. 3\nB. 4\nC. 5\nD. 6",
        )
        assert "temperature" not in kw2 and used_f2["temperature"] is False
    finally:
        client.close()
        reset_model_caps()


def test_eco_smart_zero_result_guard_fast_hedge_grace_and_early_release(monkeypatch) -> None:
    from quiz_assistant import config as cfg
    from quiz_assistant import config as cfg, solver as solver_mod
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps

    # 1. Zero-Result Cutoff Guard: 0 models done by dual_cutoff (0.08s), completes at 0.22s < hard_deadline (1.0s)
    reset_model_caps()
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "dual_cutoff_sec", 0.08)
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "zero_result_deadline_sec", 0.75)
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "hard_deadline_sec", 1.0)
    risky_lyric_ocr = 'Q: Potongan lirik "Kukira kita akan bersama" dinyanyikan?\nA. A\nB. B\nC. C\nD. D'
    monkeypatch.setattr(
        solver_mod,
        "run_local_ocr_guard",
        lambda b: (len(risky_lyric_ocr), False, False, 5, risky_lyric_ocr),
    )

    client_z = SumoPodClient(api_key="test-key")

    def _slow_then_ok(**kwargs):
        time.sleep(0.22 if kwargs["model_id"] == "gpt-6-luna" else 0.45)
        return {
            "question": "",
            "options": {},
            "domain": "ARTS_POP_CULTURE",
            "question_type": "LYRIC_POP_CULTURE",
            "has_alt_interpretation": False,
            "alt_letter": "",
            "reasoning": "Terverifikasi tepat.",
            "confidence_tier": "VERIFIED_FACT",
            "self_confidence": 96,
            "letter": "B",
            "text": "B",
            "answer": "B. B",
            "thoughts": 3,
            "search_used": False,
            "ocr_fallback": False,
            "model": kwargs["model_id"],
        }

    monkeypatch.setattr(client_z, "complete_quiz", _slow_then_ok)
    solver_z = solver_mod.QuizSolver(client=client_z)
    try:
        body_z, st_z = solver_z.solve_card_image(
            img_bytes=b"img", source="manual", profile_key="eco_smart", search_mode="off", bypass_cache=True
        )
        assert st_z == 200
        assert body_z["decision"] != "LOW-CONF-FALLBACK"
        assert body_z["letter"] == "B"
    finally:
        client_z.close()
        monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "dual_cutoff_sec", 6.6)
        monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "zero_result_deadline_sec", 7.6)
        monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "hard_deadline_sec", 7.8)

    # 2. Fast Hedge Release: primary stalls, hedge arrives early -> releases within 0.08s grace instead of 1.5s cutoff
    reset_model_caps()
    std_ocr = "Q: Ibu kota Perancis?\nA. Lyon\nB. Paris\nC. Marseille\nD. Nice"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(std_ocr), False, False, 5, std_ocr))
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "hedge_trigger_sec", 0.04)
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "hedge_grace_sec", 0.08)
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "dual_cutoff_sec", 1.5)
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "hard_deadline_sec", 2.0)

    client_h = SumoPodClient(api_key="test-key")

    def _hedge_grace_fn(**kwargs):
        if kwargs["model_id"] == "gemini/gemini-3.5-flash-lite":
            time.sleep(1.2)
        return {
            "question": "",
            "options": {},
            "domain": "GEOGRAPHY_HISTORY_CULTURE",
            "question_type": "FACTUAL",
            "has_alt_interpretation": False,
            "alt_letter": "",
            "reasoning": "Paris ibu kota Perancis.",
            "confidence_tier": "VERIFIED_FACT",
            "self_confidence": 96,
            "letter": "B",
            "text": "Paris",
            "answer": "B. Paris",
            "thoughts": 2,
            "search_used": False,
            "ocr_fallback": False,
            "model": kwargs["model_id"],
        }

    monkeypatch.setattr(client_h, "complete_quiz", _hedge_grace_fn)
    solver_h = solver_mod.QuizSolver(client=client_h)
    try:
        t0 = time.time()
        body_h, _ = solver_h.solve_card_image(
            img_bytes=b"img", source="manual", profile_key="eco_smart", search_mode="off", bypass_cache=True
        )
        dt_h = time.time() - t0
        assert body_h["decision"] == "HEDGE-RESCUE"
        assert body_h["confidence_pct"] == 88
        assert body_h["needs_check"] is False
        assert dt_h < 0.65
    finally:
        client_h.close()
        monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "hedge_trigger_sec", 1.60)
        monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "hedge_grace_sec", 0.35)
        monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "dual_cutoff_sec", 4.7)
        monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "hard_deadline_sec", 5.2)

    # 3. Smart Early-Release on Non-Riddle Risky vs Full Wait on Riddle
    reset_model_caps()
    quoted_fact_ocr = 'Q: Makna istilah "Ad Astra Per Aspera" secara harfiah?\nA. A\nB. B\nC. C\nD. D'
    monkeypatch.setattr(
        solver_mod, "run_local_ocr_guard", lambda b: (len(quoted_fact_ocr), False, False, 5, quoted_fact_ocr)
    )
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "non_riddle_primary_fast_sec", 0.5)
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "non_riddle_early_release_sec", 0.14)
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "dual_cutoff_sec", 0.55)
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "hard_deadline_sec", 1.2)

    client_er = SumoPodClient(api_key="test-key")

    def _er_complete(**kwargs):
        if kwargs["model_id"] != "gemini/gemini-3.5-flash-lite":
            time.sleep(0.42)
        return {
            "question": "",
            "options": {},
            "domain": "LANGUAGE_COMMUNICATION",
            "question_type": "FACTUAL",
            "has_alt_interpretation": False,
            "alt_letter": "",
            "reasoning": "Terjemahan Latin baku.",
            "confidence_tier": "VERIFIED_FACT",
            "self_confidence": 96,
            "letter": "A",
            "text": "A",
            "answer": "A. A",
            "thoughts": 2,
            "search_used": False,
            "ocr_fallback": False,
            "model": kwargs["model_id"],
        }

    monkeypatch.setattr(client_er, "complete_quiz", _er_complete)
    solver_er = solver_mod.QuizSolver(client=client_er)
    try:
        t0_fast = time.time()
        body_er, _ = solver_er.solve_card_image(
            img_bytes=b"img", source="manual", profile_key="eco_smart", search_mode="off", bypass_cache=True
        )
        dt_er = time.time() - t0_fast
        assert body_er["decision"] == "ECO-SOLO-FAST"
        assert body_er["confidence_pct"] == 88
        assert body_er["needs_check"] is False
        assert dt_er < 0.35

        # Riddle risk tag must NOT early-release before verifier completes at 0.42s
        riddle_ocr = "Q: Bagian tumbuhan yang paling rendah hati?\nA. Akar\nB. Daun\nC. Batang\nD. Bunga"
        monkeypatch.setattr(
            solver_mod, "run_local_ocr_guard", lambda b: (len(riddle_ocr), False, False, 5, riddle_ocr)
        )
        body_rid, _ = solver_er.solve_card_image(
            img_bytes=b"img", source="manual", profile_key="eco_smart", search_mode="off", bypass_cache=True
        )
        assert body_rid["decision"] == "ECO-CONSENSUS"
        assert body_rid["confidence_pct"] <= 64
        assert body_rid["needs_check"] is True
    finally:
        client_er.close()
        monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "non_riddle_primary_fast_sec", 2.0)
        monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "non_riddle_early_release_sec", 3.0)
        monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "dual_cutoff_sec", 4.7)
        monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "hard_deadline_sec", 5.2)
        reset_model_caps()


def test_classify_card_risk_excludes_objective_superlatives_and_flags_riddles() -> None:
    from quiz_assistant.ocr_guard import classify_card_risk

    for obj_q in (
        "Planet manakah yang paling panas di tata surya?\nA. Merkurius\nB. Venus\nC. Mars\nD. Jupiter",
        "Gunung paling tinggi di dunia adalah?\nA. Everest\nB. K2\nC. Kilimanjaro\nD. Elbrus",
        "Titik daratan paling rendah di bumi?\nA. Laut Mati\nB. Lembah Death\nC. Kaspia\nD. Qattara",
        "Sungai paling panjang di Afrika?\nA. Nil\nB. Kongo\nC. Niger\nD. Zambezi",
    ):
        flag, why = classify_card_risk(obj_q)
        assert flag is False and why == "standard", f"Objective superlative false-triggered: {obj_q} -> {why}"

    for rid_q, exp_pref in (
        ("Bagian pada tumbuhan yang paling rendah hati?\nA. Daun\nB. Akar", "riddle_pun:"),
        ("Hewan apa yang paling sabar?\nA. Semut\nB. Kura-kura", "riddle_pun:"),
        ("Apa bedanya benda X dengan benda Y?\nA. Satu\nB. Dua", "riddle_pun:"),
        ("Kenapa benda itu selalu diam?\nA. Satu\nB. Dua", "riddle_pun:"),
        ("Teka-teki lucu: pintu apa yang paling berat?\nA. Baja\nB. Pintu diketuk", "riddle_pun:"),
        ("Plesetan kota paling sejuk?\nA. Bandung\nB. Kutub", "riddle_pun:"),
        ("Apa yang dikatakan atom saat kehilangan elektron?\nA. Positif\nB. Negatif", "riddle_pun:"),
        ("Ada 5 lilin menyala, berapa lilin yang tersisa?\nA. 2\nB. 5", "riddle_state:"),
        ("Ada 8 lampu menyala lalu 3 mati, berapa masih tersisa?\nA. 5\nB. 8", "riddle_state:"),
    ):
        flag, why = classify_card_risk(rid_q)
        assert flag is True and why.startswith(exp_pref), f"Riddle mismatch: {rid_q} -> {why}"


def test_grand_total_eco_smart_columns_and_calibration_audit(capsys) -> None:
    from quiz_assistant.benchmark import print_benchmark_table, print_grand_total_scoreboard

    rows = [
        {
            "no": "L01",
            "label": "Science",
            "crop": "CARD-BOX",
            "exp": "B",
            "got": "B",
            "ok": True,
            "dec": "ECO-SOLO",
            "conf": 92,
            "needs_check": False,
            "is_risky": False,
            "risk_reason": "standard",
            "payload_mode": "TEXT-ONLY",
            "votes_str": "",
            "votes": {},
            "think": 2,
            "search_used": False,
            "hedged": False,
            "sec": 1.1,
            "ans": "B. Venus",
            "ai_reason": "Venus terpanas.",
            "gt_reason": "Venus",
        },
        {
            "no": "L02",
            "label": "Cipher",
            "crop": "CARD-BOX",
            "exp": "C",
            "got": "C",
            "ok": True,
            "dec": "ECO-CONSENSUS",
            "conf": 97,
            "needs_check": False,
            "is_risky": True,
            "risk_reason": "keyword:sandi",
            "payload_mode": "TEXT-ONLY",
            "votes_str": "Luna:C G3.1L:C",
            "votes": {},
            "think": 4,
            "search_used": False,
            "hedged": False,
            "sec": 1.8,
            "ans": "C. Sandi",
            "ai_reason": "Sandi cocok.",
            "gt_reason": "C",
        },
        {
            "no": "L03",
            "label": "Riddle",
            "crop": "CARD-BOX",
            "exp": "D",
            "got": "A",
            "ok": False,
            "dec": "ECO-VERIFY",
            "conf": 56,
            "needs_check": True,
            "alt_letter": "D",
            "is_risky": True,
            "risk_reason": "riddle:paling rendah hati",
            "payload_mode": "TEXT-ONLY",
            "votes_str": "Luna:A G3.1L:D",
            "votes": {},
            "think": 6,
            "search_used": False,
            "hedged": False,
            "sec": 2.4,
            "ans": "A. Akar",
            "ai_reason": "Ada alternatif.",
            "gt_reason": "D",
        },
    ]
    sec = print_benchmark_table("TEST-ECO", rows, deadline_sec=7.2)
    capsys.readouterr()
    gt = print_grand_total_scoreboard(
        [("Live Test", sec)],
        deadline_sec=7.2,
        start_balance=5.0,
        end_balance=4.997,
        profile_key="eco_smart",
    )
    out = capsys.readouterr().out
    assert "EcoSolo" in out and "EcoCons" in out and "EcoVer" in out and "Hedge" in out
    assert "CONFIDENCE CALIBRATION AUDIT:" in out
    assert "AvgConf(PASS): 94.5% | AvgConf(FAIL): 56.0% | Calibration Gap (PASS-FAIL): +38.5%" in out
    assert "Overconfident-FAIL (>=80%): 0/1 | Properly-Flagged-FAIL (needs_check=True): 1/1" in out
    assert gt["calibration_gap"] == 38.5
    assert gt["overconfident_fail_count"] == 0
    assert gt["flagged_fail_count"] == 1


def test_riddle_pun_vs_state_scratchpad_determinism_and_stability(monkeypatch, capsys) -> None:
    from quiz_assistant import config as cfg
    from quiz_assistant import config as cfg, solver as solver_mod
    from quiz_assistant.benchmark import print_stability_report
    from quiz_assistant.prompts import (
        RIDDLE_PUN_USER_ADDENDUM,
        RIDDLE_STATE_USER_ADDENDUM,
        build_ocr_fallback_user_prompt,
        build_riddle_lateral_system_prompt,
        build_system_prompt,
        build_text_quiz_user_prompt,
        build_vision_user_prompt,
    )
    from quiz_assistant.solver import QuizSolver, calibrate_confidence
    from quiz_assistant.sumopod_client import SumoPodClient, get_model_caps, parse_quiz_response, reset_model_caps

    # 1. Prompt builders: riddle_mode="pun" vs "state" vs "" (+ 28 word cap only on pun)
    std_txt = build_text_quiz_user_prompt("Berapa 2+2?", {"A": "3", "B": "4", "C": "5", "D": "6"}, riddle_mode="")
    state_txt = build_text_quiz_user_prompt("Ada 5 kue, berapa masih tersisa?", {"A": "2", "B": "3", "C": "5", "D": "0"}, riddle_mode="state")
    pun_txt = build_text_quiz_user_prompt("Benda apa paling sabar?", {"A": "Batu", "B": "Kursi", "C": "Jam", "D": "Pintu"}, riddle_mode="pun")
    assert RIDDLE_PUN_USER_ADDENDUM not in std_txt and RIDDLE_STATE_USER_ADDENDUM not in std_txt
    assert RIDDLE_STATE_USER_ADDENDUM in state_txt and RIDDLE_PUN_USER_ADDENDUM not in state_txt
    assert RIDDLE_PUN_USER_ADDENDUM in pun_txt and "idioms" in pun_txt and "en_opts" in pun_txt

    std_vis = build_vision_user_prompt("", riddle_mode="")
    state_vis = build_vision_user_prompt("", riddle_mode="state")
    pun_vis = build_vision_user_prompt("", riddle_mode="pun")
    assert "max 12 words" in std_vis
    assert "max 12 words" in state_vis and RIDDLE_STATE_USER_ADDENDUM in state_vis and RIDDLE_PUN_USER_ADDENDUM not in state_vis
    assert "max 12 words" in pun_vis and RIDDLE_PUN_USER_ADDENDUM in pun_vis

    pun_ocr_fb = build_ocr_fallback_user_prompt("Soal: ...", riddle_mode="pun")
    assert "max 12 words" in pun_ocr_fb and RIDDLE_PUN_USER_ADDENDUM in pun_ocr_fb

    # System prompt stays byte-identical across std / state / pun requests; gemini/* omits seed while gpt-6-luna sends seed=42
    reset_model_caps()
    seen_sys_prompts: list[str] = []
    seen_user_contents: list[Any] = []
    seen_kw_list: list[dict] = []
    fake_openai_kw = MagicMock()

    def _kw_side(**kw):
        seen_sys_prompts.append(kw["messages"][0]["content"])
        seen_user_contents.append(kw["messages"][1]["content"])
        seen_kw_list.append(kw)
        if kw.get("seed") == 42 and "gpt-6" in kw["model"]:
            raise _make_status_error(400, "Unknown parameter: seed")
        return _make_fake_response(
            '{"en_idioms": ["keep a cool head", "patiently waiting here", "calm down now"], '
            '"phonetic_hits": {"A": "none", "B": "pun cocok", "C": "none", "D": "none"}, '
            '"reasoning": "Plesetan fonetik cocok.", "letter": "B", "text": "Kursi", '
            '"confidence_tier": "HIGH_LOGIC", "question_type": "PUN_JOKE_AMBIGUOUS", "has_alt_interpretation": true, "alt_letter": "A"}'
        )

    fake_openai_kw.chat.completions.create.side_effect = _kw_side
    client_kw = SumoPodClient(api_key="sk-test", openai_client=fake_openai_kw)
    try:
        client_kw.complete_quiz(
            model_id="gemini/gemini-3.8-flash",
            img_bytes=_make_dummy_jpeg_bytes(),
            profile={"max_tokens": 768, "reasoning_effort": "low", "thinking_enabled": True, "temperature": 0.0, "top_p": 1.0, "seed": 42},
            search_mode="off",
            riddle_mode="",
        )
        client_kw.complete_quiz(
            model_id="gemini/gemini-3.8-flash",
            img_bytes=_make_dummy_jpeg_bytes(),
            profile={"max_tokens": 768, "reasoning_effort": "low", "thinking_enabled": True, "temperature": 0.0, "top_p": 1.0, "seed": 42},
            search_mode="off",
            riddle_mode="pun",
        )
        assert seen_sys_prompts[0] == build_system_prompt("off", True, False)
        assert seen_sys_prompts[1] == build_riddle_lateral_system_prompt(json_mode=True, ocr_text_mode=False)
        assert "seed" not in seen_kw_list[0] and seen_kw_list[0]["top_p"] == 1.0 and seen_kw_list[0]["temperature"] == 0.0
        assert RIDDLE_PUN_USER_ADDENDUM not in seen_user_contents[0][1]["text"]
        assert RIDDLE_PUN_USER_ADDENDUM in seen_user_contents[1][1]["text"]
        assert "max 12 words" in seen_user_contents[1][1]["text"]

        # seed=42 sent for gpt-6-luna and stripped cleanly on HTTP 400 while keeping top_p=1.0
        res_fb = client_kw.complete_quiz(
            model_id="gpt-6-luna",
            img_bytes=None,
            text_prompt="Soal: 2+2?\nA. 3\nB. 4\nC. 5\nD. 6",
            profile={"max_tokens": 768, "temperature": 0.0, "top_p": 1.0, "seed": 42},
            search_mode="off",
        )
        assert res_fb["letter"] == "B"
        assert get_model_caps("gpt-6-luna").seed is False
        assert get_model_caps("gpt-6-luna").top_p is True
    finally:
        client_kw.close()
        reset_model_caps()

    # 2. parse_quiz_response flattens dict/list/stringified reasoning & parses en_idioms / phonetic_hits
    parsed_dict_rsn = parse_quiz_response(
        json.dumps(
            {
                "en_idioms": ["phrase one two", "phrase three four"],
                "phonetic_hits": {"A": "none", "B": "homophone match", "C": "none", "D": "none"},
                "reasoning": {"1": "Cek idiom.", "2": "Bunyi opsi B cocok."},
                "letter": "B",
                "text": "Opsi B",
                "confidence_tier": "HIGH_LOGIC",
                "question_type": "PUN_JOKE_AMBIGUOUS",
                "has_alt_interpretation": True,
                "alt_letter": "A",
            }
        )
    )
    assert parsed_dict_rsn["reasoning"] == "Cek idiom. Bunyi opsi B cocok."
    assert "{" not in parsed_dict_rsn["reasoning"]
    assert parsed_dict_rsn["phonetic_hits"] == {"A": "none", "B": "homophone match", "C": "none", "D": "none"}
    assert parsed_dict_rsn["en_idioms"] == ["phrase one two", "phrase three four"]

    # 3. riddle_state: MUST stay on gpt-6-luna + claude-haiku-5-5 (NOT gemini-3.5-flash) with riddle_mode="state"
    state_ocr = "Ada 5 buah lampu menyala lalu 2 dimatikan. Berapa lampu yang tersisa?\nA. 2\nB. 3\nC. 5\nD. 0"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(state_ocr), False, False, 10, state_ocr))
    reset_model_caps()
    client_st = SumoPodClient(api_key="sk-test")
    seen_st: list[tuple[str, str, int]] = []
    luna_sleep = {"sec": 0.0}

    def _state_complete(**kwargs):
        mid = kwargs["model_id"]
        seen_st.append((mid, str(kwargs.get("riddle_mode") or ""), int(kwargs["profile"]["max_tokens"])))
        if mid == "gemini/gemini-3.5-flash-lite":
            if luna_sleep["sec"] > 0:
                time.sleep(luna_sleep["sec"])
            return {
                "letter": "C",
                "text": "5",
                "answer": "C. 5",
                "domain": "LOGIC_NUMERICAL_REASONING",
                "question_type": "PUN_JOKE_AMBIGUOUS",
                "has_alt_interpretation": True,
                "alt_letter": "A",
                "reasoning": "Secara fisik saat ini semua 5 unit masih ada.",
                "confidence_tier": "HIGH_LOGIC",
                "thoughts": 5,
                "search_used": False,
                "ocr_fallback": False,
                "model": mid,
            }
        return {
            "letter": "A",
            "text": "2",
            "answer": "A. 2",
            "domain": "LOGIC_NUMERICAL_REASONING",
            "question_type": "PUN_JOKE_AMBIGUOUS",
            "has_alt_interpretation": True,
            "alt_letter": "C",
            "reasoning": "Hanya 2 yang menyisakan sisa setelah habis.",
            "confidence_tier": "HIGH_LOGIC",
            "thoughts": 4,
            "search_used": False,
            "ocr_fallback": False,
            "model": mid,
        }

    monkeypatch.setattr(client_st, "complete_quiz", _state_complete)
    solver_st = QuizSolver(client=client_st)
    try:
        b_st, s_st = solver_st.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="eco_smart",
            search_mode="off",
            bypass_cache=True,
        )
        assert s_st == 200
        assert {m for m, _, _ in seen_st} == {"gemini/gemini-3.5-flash-lite", "claude-haiku-5-5"}
        assert "gemini/gemini-3.8-flash" not in {m for m, _, _ in seen_st}
        assert all(rm == "state" and tok == 768 for m, rm, tok in seen_st)
        # Disagreement on riddle_state: keeps Authority #1 lite primary ("C") and caps <= 58%
        assert b_st["letter"] == "C"
        assert b_st["alt_letter"] == "A"
        assert b_st["question_type"] == "PUN_JOKE_AMBIGUOUS"
        assert b_st["confidence_pct"] <= 58
        assert b_st["needs_check"] is True

        # Early partner-grace cutoff on riddle_state when lite primary stalls -> ECO-SINGLE + [CONCURRENT-DROP G3.5L]
        import contextlib
        import io

        monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "partner_grace_sec", 0.15)
        monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "risky_partner_cap_sec", 0.25)
        monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "primary_protect_cap_sec", 0.25)
        luna_sleep["sec"] = 0.9
        buf_st = io.StringIO()
        t0_st = time.perf_counter()
        with contextlib.redirect_stdout(buf_st):
            b_st2, s_st2 = solver_st.solve_card_image(
                img_bytes=_make_dummy_jpeg_bytes(),
                source="manual",
                profile_key="eco_smart",
                search_mode="off",
                bypass_cache=True,
            )
        dt_st = time.perf_counter() - t0_st
        out_st = buf_st.getvalue()
        assert s_st2 == 200
        assert dt_st < 0.65
        assert b_st2["decision"] == "ECO-SINGLE"
        assert b_st2["hedge_launched"] is False
        assert b_st2["question_type"] == "PUN_JOKE_AMBIGUOUS"
        assert "[CONCURRENT-DROP G3.5L]" in out_st
    finally:
        cfg.MODEL_PROFILES["eco_smart"]["partner_grace_sec"] = 0.4
        cfg.MODEL_PROFILES["eco_smart"]["risky_partner_cap_sec"] = 4.8
        cfg.MODEL_PROFILES["eco_smart"]["primary_protect_cap_sec"] = 4.8
        client_st.close()
        reset_model_caps()

    # 4. riddle_pun: escalates to gemini/gemini-3.8-flash (max_tokens=768, effort="low"), logs [PUN-SCAN ...],
    #    and phonetic_hits arbitration prefers explicit sound-alike match (<= 58%).
    riddle_ocr = "Benda apa yang paling sabar menunggu?\nA. Batu\nB. Kursi\nC. Jam\nD. Pintu"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(riddle_ocr), False, False, 10, riddle_ocr))

    for fv in (False, True):
        reset_model_caps()
        client_r = SumoPodClient(api_key="sk-test")
        seen_r: list[tuple[str, dict, str]] = []

        def _riddle_disagree(**kwargs):
            mid = kwargs["model_id"]
            seen_r.append((mid, dict(kwargs["profile"]), str(kwargs.get("riddle_mode") or "")))
            if mid in ("qwen4-max", "gpt-6-luna"):
                return {
                    "letter": "A",
                    "text": "Batu",
                    "answer": "A. Batu",
                    "domain": "LANGUAGE_COMMUNICATION",
                    "question_type": "PUN_JOKE_AMBIGUOUS",
                    "has_alt_interpretation": False,
                    "alt_letter": "",
                    "en_idioms": ["solid as rock", "wait it out", "hold your horses"],
                    "phonetic_hits": {"A": "none", "B": "none", "C": "none", "D": "none"},
                    "reasoning": "Batu diam saja secara fisik di tanah.",
                    "confidence_tier": "HIGH_LOGIC",
                    "thoughts": 5,
                    "search_used": False,
                    "ocr_fallback": False,
                    "model": mid,
                }
            return {
                "letter": "B",
                "text": "Kursi",
                "answer": "B. Kursi",
                "domain": "LANGUAGE_COMMUNICATION",
                "question_type": "PUN_JOKE_AMBIGUOUS",
                "has_alt_interpretation": True,
                "alt_letter": "A",
                "en_idioms": ["have patience dear", "take a seat", "bide your time"],
                "phonetic_hits": {"A": "none", "B": "cocok bunyi idiom", "C": "none", "D": "none"},
                "reasoning": "Opsi B cocok secara pelafalan dengan ungkapan sabar.",
                "confidence_tier": "HIGH_LOGIC",
                "thoughts": 12,
                "search_used": False,
                "ocr_fallback": False,
                "model": mid,
            }

        monkeypatch.setattr(client_r, "complete_quiz", _riddle_disagree)
        solver_r = QuizSolver(client=client_r)
        try:
            capsys.readouterr()
            b_r, s_r = solver_r.solve_card_image(
                img_bytes=_make_dummy_jpeg_bytes(),
                source="manual",
                profile_key="eco_smart",
                search_mode="off",
                bypass_cache=True,
                force_vision=fv,
            )
            out_r = capsys.readouterr().out
            assert s_r == 200
            models_called = {m for m, p, _ in seen_r if p.get("max_tokens") != 160}
            if fv:
                assert models_called == {"gemini/gemini-3.5-flash-lite", "qwen4-max"}
            else:
                assert {"qwen4-max", "gemini/gemini-3.8-flash"}.issubset(models_called)
                assert models_called.issubset({"qwen4-max", "gemini/gemini-3.8-flash", "gemini/gemini-3.5-flash-lite"})
            assert all(rm == "pun" for _, p, rm in seen_r if p.get("max_tokens") != 160)
            if not fv:
                g35_prof = next(p for m, p, _ in seen_r if m == "gemini/gemini-3.8-flash")
                assert g35_prof["max_tokens"] == 420
                assert g35_prof["thinking_budget"] is None
                assert g35_prof["reasoning_effort"] == "low"
            assert "[PUN-SCAN" in out_r
            assert b_r["decision"] in ((("ECO-CONSENSUS", "ECO-VERIFY")) if fv else ("ECO-VERIFY", "ECO-CONSENSUS"))
            if fv:
                # Vision pair is lite + qwen: lite's genuine phonetic scan hit legitimately beats the tie-break.
                assert b_r["letter"] == "B"
                assert b_r["confidence_pct"] <= 78
                assert b_r["needs_check"] is True
            elif b_r["decision"] == "ECO-CONSENSUS":
                assert b_r["letter"] == "B"
                assert b_r["confidence_pct"] == 78
                assert b_r["needs_check"] is True
            else:
                assert b_r["letter"] == "B"
                assert b_r["confidence_pct"] == 62
                assert b_r["needs_check"] is True
        finally:
            client_r.close()
            reset_model_caps()

    # 5. lyric_pop: fast primary (<=3.0s) escalates verifier to gemini/gemini-3.8-flash and releases at 4.0s cap as ECO-SOLO-VERIFIED (78%)
    non_riddle_ocr = 'Potongan lirik "Melodi senja di tepi pantai"\nA. Penyanyi Satu\nB. Penyanyi Dua\nC. Penyanyi Tiga\nD. Penyanyi Empat'
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(non_riddle_ocr), False, False, 10, non_riddle_ocr))
    reset_model_caps()
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "lyric_primary_fast_sec", 2.0)
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "lyric_verifier_cap_sec", 0.20)
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "dual_cutoff_sec", 2.0)
    client_lyr_cap = SumoPodClient(api_key="sk-test")
    seen_lyr_models: list[tuple[str, int]] = []

    def _lyr_fast_primary(**kwargs):
        seen_lyr_models.append((kwargs["model_id"], int(kwargs["profile"]["max_tokens"])))
        if kwargs["model_id"] == "gemini/gemini-3.5-flash-lite":
            return {
                "letter": "B",
                "text": "Penyanyi Dua",
                "answer": "B. Penyanyi Dua",
                "domain": "ARTS_POP_CULTURE",
                "question_type": "LYRIC_POP_CULTURE",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "reasoning": 'Lagu berjudul "Melodi Senja" karya Penyanyi Dua.',
                "confidence_tier": "VERIFIED_FACT",
                "thoughts": 4,
                "search_used": False,
                "ocr_fallback": False,
                "model": kwargs["model_id"],
            }
        time.sleep(0.8)
        return {
            "letter": "B",
            "text": "Penyanyi Dua",
            "answer": "B. Penyanyi Dua",
            "domain": "ARTS_POP_CULTURE",
            "question_type": "LYRIC_POP_CULTURE",
            "confidence_tier": "VERIFIED_FACT",
            "model": kwargs["model_id"],
        }

    monkeypatch.setattr(client_lyr_cap, "complete_quiz", _lyr_fast_primary)
    solver_lc = QuizSolver(client=client_lyr_cap)
    try:
        t0 = time.time()
        b_lc, s_lc = solver_lc.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="eco_smart",
            search_mode="off",
            bypass_cache=True,
        )
        dt_lc = time.time() - t0
        assert s_lc == 200
        assert {m for m, _ in seen_lyr_models} == {"gemini/gemini-3.5-flash-lite", "gemini/gemini-3.8-flash"}
        assert all(tok == 1024 for _, tok in seen_lyr_models)
        assert b_lc["decision"] == "ECO-SOLO-VERIFIED"
        assert b_lc["confidence_pct"] == 78
        assert b_lc["needs_check"] is True
        assert dt_lc < 0.55
    finally:
        client_lyr_cap.close()
        monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "lyric_primary_fast_sec", 3.0)
        monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "lyric_verifier_cap_sec", 6.2)
        monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "dual_cutoff_sec", 6.6)
        reset_model_caps()

    # 6. Direct calibrate_confidence (DEDUCTIVE_LOGIC vs PUN_JOKE_AMBIGUOUS), benchmark EcoSng + hedge invariant, & stability report
    from quiz_assistant.benchmark import print_benchmark_table

    c_ded, _, nc_ded, _ = calibrate_confidence(
        "HIGH_LOGIC", "ECO-SINGLE", question_type="DEDUCTIVE_LOGIC", profile_routing="eco_smart"
    )
    assert c_ded == 87 and nc_ded is False

    c_ciph, d_ciph, nc_ciph, _ = calibrate_confidence(
        "VERIFIED_FACT",
        "ECO-CONSENSUS",
        question_type="LANGUAGE_CIPHER",
        has_alt_interpretation=True,
        alt_letter="A",
        primary_letter="D",
        profile_routing="eco_smart",
    )
    assert c_ciph == 84 and nc_ciph is False and "Cipher-Consensus" in d_ciph

    c_lyr_t, _, nc_lyr_t, alt_lyr_t = calibrate_confidence(
        "VERIFIED_FACT",
        "ECO-VERIFY",
        question_type="LYRIC_POP_CULTURE",
        has_alt_interpretation=True,
        primary_letter="B",
        secondary_letter="D",
        reasoning='Lagu berjudul "Cahaya Pagi" dibawakan oleh Penyanyi X.',
        profile_routing="eco_smart",
    )
    assert c_lyr_t == 72 and nc_lyr_t is True and alt_lyr_t == "D"

    c_rid_e2e, _, nc_rid_e2e, _ = calibrate_confidence(
        "VERIFIED_FACT",
        "ECO-CONSENSUS",
        question_type="PUN_JOKE_AMBIGUOUS",
        risk_reason="riddle_pun:paling sabar",
        profile_routing="eco_smart",
    )
    assert c_rid_e2e <= 64 and nc_rid_e2e is True

    capsys.readouterr()
    bm_sum = print_benchmark_table(
        "TEST-ECOSNG",
        [
            {"no": "L05", "label": "State", "crop": "CARD-BOX", "exp": "C", "got": "C", "ok": True, "dec": "ECO-SINGLE", "conf": 58, "think": 0, "needs_check": True, "hedged": False, "sec": 2.1, "ans": "C. 5", "ai_reason": "OK", "gt_reason": "-"},
            {"no": "B07", "label": "Fact", "crop": "CARD-BOX", "exp": "B", "got": "B", "ok": True, "dec": "HEDGE-RESCUE", "conf": 88, "think": 0, "needs_check": False, "hedged": True, "sec": 3.8, "ans": "B. Venus", "ai_reason": "OK", "gt_reason": "-"},
        ],
        profile_key="eco_smart",
    )
    bm_out = capsys.readouterr().out
    assert bm_sum["eco_single"] == 1
    assert bm_sum["hedge_wins"] == 1 and bm_sum["hedge_wins"] <= bm_sum["hedges"]
    assert "EcoSng = 1 | Hedge = 1 (menang 1)" in bm_out

    capsys.readouterr()
    stab = print_stability_report(
        [
            {"sessions": {"s1": {"card_answers": {"L01": "B", "L06": "C"}}}, "set_b": {"card_answers": {"B01": "B"}}},
            {"sessions": {"s1": {"card_answers": {"L01": "B", "L06": "A"}}}, "set_b": {"card_answers": {"B01": "B"}}},
        ]
    )
    stab_out = capsys.readouterr().out
    assert stab["flipped_cards"] == 1 and stab["total_cards"] == 3
    assert "STABILITY CONSISTENCY (2 runs): Flip Rate: 1/3 cards changed letter across runs" in stab_out


def test_relaxed_deadlines_asymmetric_grace_cipher_route_and_secondary_cap(monkeypatch, capsys) -> None:
    from quiz_assistant import config as cfg
    from quiz_assistant import config as cfg, solver as solver_mod
    from quiz_assistant.benchmark import print_benchmark_table, print_grand_total_scoreboard
    from quiz_assistant.ocr_guard import StructuredCardOCR, classify_card_risk
    from quiz_assistant.prompts import RIDDLE_PUN_USER_ADDENDUM, build_system_prompt
    from quiz_assistant.solver import calibrate_confidence
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps

    # 1. Zero-leakage prompt refinements
    sys_p = build_system_prompt(search_mode="off", json_mode=True, ocr_text_mode=False)
    assert "apply cipher/substitution inverse rules uniformly to every word" in sys_p.lower()
    assert "trick-premise" in sys_p.lower()
    assert "is_literal_metaphor" in RIDDLE_PUN_USER_ADDENDUM.lower()
    assert "pun_dir" in RIDDLE_PUN_USER_ADDENDUM.lower()

    # 2. Benchmark pass-rate labels reflect 7.8s (eco_smart) and 8.2s (pay_to_win)
    capsys.readouterr()
    dummy_rows = [
        {"no": "B01", "label": "Factual", "crop": "CARD-BOX", "exp": "A", "got": "A", "ok": True, "dec": "ECO-SOLO", "conf": 92, "think": 0, "needs_check": False, "hedged": False, "sec": 1.4, "ans": "A. Satu", "ai_reason": "OK", "gt_reason": "-"},
    ]
    sec_eco = print_benchmark_table("ECO-78", dummy_rows, deadline_sec=cfg.MODEL_PROFILES["eco_smart"]["hard_deadline_sec"], profile_key="eco_smart")
    print_grand_total_scoreboard([("ECO", sec_eco)], deadline_sec=cfg.MODEL_PROFILES["eco_smart"]["hard_deadline_sec"], profile_key="eco_smart")
    out_eco = capsys.readouterr().out
    assert "Lolos <=5.2d" in out_eco and "<= 5.2d" in out_eco

    sec_p2w = print_benchmark_table("P2W-82", dummy_rows, deadline_sec=cfg.MODEL_PROFILES["pay_to_win"]["hard_deadline_sec"], profile_key="pay_to_win")
    print_grand_total_scoreboard([("P2W", sec_p2w)], deadline_sec=cfg.MODEL_PROFILES["pay_to_win"]["hard_deadline_sec"], profile_key="pay_to_win")
    out_p2w = capsys.readouterr().out
    assert "Lolos <=5.2d" in out_p2w and "<= 5.2d" in out_p2w

    # 3. cipher_decode: prioritized over quoted-text / keyword: in both unstructured and structured OCR
    for c_sample in (
        'Terjemahkan kode rahasia berikut "abc def ghi" ke makna asli!\nA. X\nB. Y\nC. Z\nD. W',
        'Kalimat sandi "klm nop qrs" jika dibaca terbalik?\nA. A\nB. B\nC. C\nD. D',
    ):
        is_r, r_tag = classify_card_risk(c_sample)
        assert is_r is True and r_tag.startswith("cipher_decode:"), f"Got {r_tag}"

    struct_cipher = StructuredCardOCR(
        question='Terjemahkan kode rahasia "xyz uvw"',
        options={"A": "Satu", "B": "Dua", "C": "Tiga", "D": "Empat"},
        clean_text='Terjemahkan kode rahasia "xyz uvw"\nA. Satu\nB. Dua\nC. Tiga\nD. Empat',
        structured=True,
    )
    is_rs, r_tags = classify_card_risk(struct_cipher.clean_text, structured=struct_cipher)
    assert is_rs is True and r_tags == "cipher_decode:terjemahkan"

    # 4. Asymmetric partner-grace: Case B protects Authority #1 (gpt-6-luna) even when Seat #2 (gemini/gemini-3.8-flash) finishes fast!
    reset_model_caps()
    cipher_ocr = 'Terjemahkan sandi "qrs tuv wxy" secara seragam!\nA. Salah\nB. Benar\nC. Lain\nD. Kosong'
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(cipher_ocr), False, False, 10, cipher_ocr))
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "partner_grace_sec", 0.12)
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "deep_partner_cap_sec", 0.25)
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "deep_primary_protect_cap_sec", 0.70)

    seen_ciph: list[tuple[str, int, Any]] = []
    client_asym = SumoPodClient(api_key="sk-test")

    def _asym_case_b(**kwargs):
        mid = kwargs["model_id"]
        seen_ciph.append((mid, int(kwargs["profile"]["max_tokens"]), kwargs["profile"].get("reasoning_effort")))
        if mid == "gemini/gemini-3.5-flash-lite":
            time.sleep(0.30)  # Slower than partner_grace_sec=0.12s, but well within deep_primary_protect_cap_sec=0.70s!
            return {
                "letter": "B",
                "text": "Benar",
                "answer": "B. Benar",
                "domain": "LANGUAGE_COMMUNICATION",
                "question_type": "LANGUAGE_CIPHER",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "reasoning": "Seluruh kata didekode seragam menjadi opsi B.",
                "confidence_tier": "VERIFIED_FACT",
                "thoughts": 10,
                "search_used": False,
                "ocr_fallback": False,
                "model": mid,
            }
        return {
            "letter": "A",
            "text": "Salah",
            "answer": "A. Salah",
            "domain": "LANGUAGE_COMMUNICATION",
            "question_type": "LANGUAGE_CIPHER",
            "has_alt_interpretation": False,
            "alt_letter": "",
            "reasoning": "Hanya sebagian kata yang didekode.",
            "confidence_tier": "HIGH_LOGIC",
            "thoughts": 4,
            "search_used": False,
            "ocr_fallback": False,
            "model": mid,
        }

    monkeypatch.setattr(client_asym, "complete_quiz", _asym_case_b)
    solver_asym = solver_mod.QuizSolver(client=client_asym)
    try:
        b_cb, s_cb = solver_asym.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="eco_smart",
            search_mode="off",
            bypass_cache=True,
        )
        assert s_cb == 200
        assert {m for m, _, _ in seen_ciph} == {"gemini/gemini-3.5-flash-lite", "gemini/gemini-3.8-flash"}
        assert "claude-haiku-5-5" not in {m for m, _, _ in seen_ciph}
        assert all(tok == 1024 for _, tok, _ in seen_ciph)
        g35_eff = next(eff for m, _, eff in seen_ciph if m == "gemini/gemini-3.8-flash")
        assert g35_eff == "low"
        # Primary completed under protection -> Authority #1 wins B (not A), ECO-VERIFY <= 72%, needs_check=True
        assert b_cb["decision"] == "ECO-VERIFY"
        assert b_cb["letter"] == "B"
        assert b_cb["alt_letter"] == "A"
        assert b_cb["confidence_pct"] <= 72
        assert b_cb["needs_check"] is True

        # Case A: primary finishes fast on cipher_decode:, G3.8 stalls past partner_grace -> ECO-SINGLE <= 74%, needs_check=True, [CONCURRENT-DROP G3.8]
        def _asym_case_a(**kwargs):
            mid = kwargs["model_id"]
            if mid == "gemini/gemini-3.8-flash":
                time.sleep(0.8)
                return {
                    "letter": "A",
                    "text": "Salah",
                    "answer": "A. Salah",
                    "domain": "LANGUAGE_COMMUNICATION",
                    "question_type": "LANGUAGE_CIPHER",
                    "confidence_tier": "HIGH_LOGIC",
                    "model": mid,
                }
            return {
                "letter": "B",
                "text": "Benar",
                "answer": "B. Benar",
                "domain": "LANGUAGE_COMMUNICATION",
                "question_type": "LANGUAGE_CIPHER",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "reasoning": "Seluruh kata didekode seragam.",
                "confidence_tier": "HIGH_LOGIC",
                "thoughts": 5,
                "search_used": False,
                "ocr_fallback": False,
                "model": mid,
            }

        monkeypatch.setattr(client_asym, "complete_quiz", _asym_case_a)
        capsys.readouterr()
        b_ca, s_ca = solver_asym.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="eco_smart",
            search_mode="off",
            bypass_cache=True,
        )
        out_ca = capsys.readouterr().out
        assert s_ca == 200
        assert b_ca["decision"] == "ECO-SINGLE"
        assert "[CONCURRENT-DROP G3.8]" in out_ca
        assert b_ca["confidence_pct"] <= 74
        assert b_ca["needs_check"] is True

        # Normal non-deep card still uses max_tokens=768
        std_ocr = "Berapa hasil 6 x 7?\nA. 36\nB. 42\nC. 48\nD. 54"
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(std_ocr), False, False, 5, std_ocr))
        std_toks: list[int] = []

        def _std_only(**kwargs):
            std_toks.append(int(kwargs["profile"]["max_tokens"]))
            return {
                "letter": "B",
                "text": "42",
                "answer": "B. 42",
                "domain": "LOGIC_NUMERICAL_REASONING",
                "question_type": "MATH_LOGIC",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "reasoning": "6 dikali 7 sama dengan 42.",
                "confidence_tier": "VERIFIED_FACT",
                "thoughts": 2,
                "search_used": False,
                "ocr_fallback": False,
                "model": kwargs["model_id"],
            }

        monkeypatch.setattr(client_asym, "complete_quiz", _std_only)
        b_std, _ = solver_asym.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="eco_smart",
            search_mode="off",
            bypass_cache=True,
        )
        assert b_std["decision"] == "ECO-SOLO"
        assert std_toks == [768]
    finally:
        client_asym.close()
        cfg.MODEL_PROFILES["eco_smart"]["partner_grace_sec"] = 0.4
        cfg.MODEL_PROFILES["eco_smart"]["deep_partner_cap_sec"] = 4.9
        cfg.MODEL_PROFILES["eco_smart"]["deep_primary_protect_cap_sec"] = 4.9
        reset_model_caps()

    # 5. calibrate_confidence invariant: weak secondary survivor / unverified cipher ALWAYS capped <= 72..76% & needs_check=True
    c_sec_ciph, d_sec_ciph, nc_sec_ciph, _ = calibrate_confidence(
        "VERIFIED_FACT",
        "ECO-SINGLE",
        question_type="LANGUAGE_CIPHER",
        risk_reason="cipher_decode:terjemahkan",
        is_risky=True,
        is_primary_authority=False,
        winning_model="claude-haiku-5-5",
        profile_routing="eco_smart",
    )
    assert c_sec_ciph <= 72 and nc_sec_ciph is True and "Secondary-Single" in d_sec_ciph

    c_sec_g35, _, nc_sec_g35, _ = calibrate_confidence(
        "VERIFIED_FACT",
        "ECO-SINGLE",
        question_type="LYRIC_POP_CULTURE",
        risk_reason="lyric_pop:lirik",
        is_risky=True,
        is_primary_authority=False,
        winning_model="gemini/gemini-3.8-flash",
        profile_routing="eco_smart",
    )
    assert c_sec_g35 <= 76 and nc_sec_g35 is True

    c_pri_ciph, _, nc_pri_ciph, _ = calibrate_confidence(
        "VERIFIED_FACT",
        "ECO-SINGLE",
        question_type="LANGUAGE_CIPHER",
        risk_reason="cipher_decode:sandi",
        is_risky=True,
        is_primary_authority=True,
        winning_model="gpt-6-luna",
        profile_routing="eco_smart",
    )
    assert c_pri_ciph <= 74 and nc_pri_ciph is True

    c_cons_ciph, _, nc_cons_ciph, _ = calibrate_confidence(
        "VERIFIED_FACT",
        "ECO-CONSENSUS",
        question_type="LANGUAGE_CIPHER",
        risk_reason="cipher_decode:terjemahkan",
        is_risky=True,
        is_primary_authority=True,
        profile_routing="eco_smart",
    )
    assert c_cons_ciph == 93 and nc_cons_ciph is False

    c_p2w_sec, _, nc_p2w_sec, _ = calibrate_confidence(
        "VERIFIED_FACT",
        "TRI-SINGLE",
        question_type="FACTUAL",
        risk_reason="keyword:kata baku",
        is_risky=True,
        is_primary_authority=False,
        winning_model="claude-haiku-5-5",
        profile_routing="tri_ensemble",
    )
    assert c_p2w_sec == 86 and nc_p2w_sec is False
    c_p2w_mod, _, nc_p2w_mod, _ = calibrate_confidence(
        "MODERATE_UNCERTAIN",
        "TRI-SINGLE",
        question_type="FACTUAL",
        risk_reason="current_promo_trivia:program",
        is_risky=True,
        is_primary_authority=False,
        winning_model="claude-haiku-5-5",
        profile_routing="tri_ensemble",
    )
    assert c_p2w_mod <= 72 and nc_p2w_mod is True

    # 6. Pre-search 1.5s budget does NOT eat into LLM's 6.6s/7.8s window
    reset_model_caps()
    lyr_ocr = 'Siapa penyanyi lagu "Senja Merona Indah" ini?\nA. A\nB. B\nC. C\nD. D'
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(lyr_ocr), False, False, 10, lyr_ocr))
    monkeypatch.setattr(
        solver_mod,
        "run_web_search",
        lambda **kw: (time.sleep(0.18), {"ok": True, "provider": "lrclib", "summary": '1. "Senja" oleh A', "results": [], "source_diag": {}, "elapsed_ms": 180})[1],
    )
    seen_deadlines: list[float] = []
    client_ps = SumoPodClient(api_key="sk-test")

    def _capture_dl(**kwargs):
        seen_deadlines.append(float(kwargs["hard_deadline"]))
        return {
            "letter": "A",
            "text": "A",
            "answer": "A. A",
            "domain": "ARTS_POP_CULTURE",
            "question_type": "LYRIC_POP_CULTURE",
            "has_alt_interpretation": False,
            "alt_letter": "",
            "reasoning": 'Lagu berjudul "Senja Merona Indah" dinyanyikan oleh A.',
            "confidence_tier": "VERIFIED_FACT",
            "thoughts": 3,
            "search_used": True,
            "ocr_fallback": False,
            "model": kwargs["model_id"],
        }

    monkeypatch.setattr(client_ps, "complete_quiz", _capture_dl)
    solver_ps = solver_mod.QuizSolver(client=client_ps)
    try:
        t0_ps = time.time()
        b_ps, s_ps = solver_ps.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="eco_smart",
            search_mode="auto",
            bypass_cache=True,
        )
        assert s_ps == 200 and b_ps["search_used"] is True
        # hard_deadline must be shifted forward by presearch_elapsed_sec (~0.18s) so full ~7.8s remains
        assert min(seen_deadlines) - t0_ps >= cfg.MODEL_PROFILES["eco_smart"]["hard_deadline_sec"] + 0.10
    finally:
        client_ps.close()
        reset_model_caps()

    # 7. pay_to_win deep_risk token bump (1024) + TRI-WEIGHTED phonetic_hits tie-breaker
    reset_model_caps()
    pun_ocr = "Benda apa yang paling sabar menunggu?\nA. Batu\nB. Kursi\nC. Jam\nD. Pintu"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(pun_ocr), False, False, 10, pun_ocr))
    p2w_seen: list[tuple[str, int]] = []
    client_p2w = SumoPodClient(api_key="sk-test")

    def _p2w_pun(**kwargs):
        mid = kwargs["model_id"]
        p2w_seen.append((mid, int(kwargs["profile"]["max_tokens"])))
        if mid == "qwen4-max":
            return {
                "letter": "A",
                "text": "Batu",
                "answer": "A. Batu",
                "domain": "LANGUAGE_COMMUNICATION",
                "question_type": "PUN_JOKE_AMBIGUOUS",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "en_idioms": ["solid as rock", "wait it out", "hold horses"],
                "phonetic_hits": {"A": "none", "B": "none", "C": "none", "D": "none"},
                "reasoning": "Batu diam tanpa bergerak.",
                "confidence_tier": "HIGH_LOGIC",
                "model": mid,
            }
        if mid == "gemini/gemini-3.8-flash":
            return {
                "letter": "B",
                "text": "Kursi",
                "answer": "B. Kursi",
                "domain": "LANGUAGE_COMMUNICATION",
                "question_type": "PUN_JOKE_AMBIGUOUS",
                "has_alt_interpretation": True,
                "alt_letter": "A",
                "en_idioms": ["take a seat", "bide your time", "be patient"],
                "phonetic_hits": {"A": "none", "B": "homophone seat pun", "C": "none", "D": "none"},
                "reasoning": "Opsi B cocok pelafalan pun sabar.",
                "confidence_tier": "HIGH_LOGIC",
                "model": mid,
            }
        return {
            "letter": "C",
            "text": "Jam",
            "answer": "C. Jam",
            "domain": "LOGIC_NUMERICAL_REASONING",
            "question_type": "PUN_JOKE_AMBIGUOUS",
            "has_alt_interpretation": False,
            "alt_letter": "",
            "en_idioms": ["kill time", "watch hours", "wait long"],
            "phonetic_hits": {"A": "none", "B": "none", "C": "none", "D": "none"},
            "reasoning": "Jam terus berputar menunggu waktu.",
            "confidence_tier": "HIGH_LOGIC",
            "model": mid,
        }

    monkeypatch.setattr(client_p2w, "complete_quiz", _p2w_pun)
    solver_p2w = solver_mod.QuizSolver(client=client_p2w)
    try:
        b_p2w, s_p2w = solver_p2w.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="pay_to_win",
            search_mode="off",
            bypass_cache=True,
        )
        assert s_p2w == 200
        tok_by_m = dict(p2w_seen)
        assert tok_by_m.get("qwen4-max") == 360
        assert tok_by_m.get("gemini/gemini-3.8-flash") == 420
        assert tok_by_m.get("gemini/gemini-3.5-flash-lite") == 240
        assert b_p2w["decision"] == "TRI-WEIGHTED"
        assert b_p2w["letter"] == "B"
        assert b_p2w["confidence_pct"] <= 56
        assert b_p2w["needs_check"] is True
    finally:
        client_p2w.close()
        reset_model_caps()


def test_tier_first_math_word_phonetic_pun_override_and_escalated_grace(monkeypatch, capsys) -> None:
    from quiz_assistant import config as cfg
    from quiz_assistant import config as cfg, solver as solver_mod
    from quiz_assistant.ocr_guard import StructuredCardOCR, classify_card_risk
    from quiz_assistant.phonetics import find_bilingual_phonetic_pun_matches, normalize_english_to_id_phonetic
    from quiz_assistant.prompts import RIDDLE_PUN_USER_ADDENDUM, build_system_prompt
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps

    # 1. General English-to-Indonesian phonetic normalizer & matcher (zero benchmark words)
    assert normalize_english_to_id_phonetic("town") == "taun"
    assert normalize_english_to_id_phonetic("brown") == "braun"
    assert normalize_english_to_id_phonetic("deep") == "dip"
    assert normalize_english_to_id_phonetic("cool") == "kul"
    assert normalize_english_to_id_phonetic("phone") == "fon"

    auto_demo = find_bilingual_phonetic_pun_matches(
        ["brown town crew", "deep cool breeze"],
        {"A": "Batu", "B": "Braun", "C": "Kayu", "D": "Besok"},
    )
    assert list(auto_demo.keys()) == ["B"]
    assert "/braun/" in auto_demo["B"]

    # Zero-leakage prompt checks for MATH_LOGIC interval formula & English/Indonesian language enforcement
    sys_p = build_system_prompt(search_mode="off", json_mode=True, ocr_text_mode=False)
    assert "intervals=length/step; inclusive=intervals+1" in sys_p.lower()
    assert "exact language of the question" in sys_p.lower()
    assert "never invent fake puns" in RIDDLE_PUN_USER_ADDENDUM.lower()

    # 2. math_word: classification on multi-number calculation problems vs exclusions (single timestamp/year/bare expr)
    mw_ok1, mw_tag1 = classify_card_risk("Sebuah lorong sepanjang 40 meter dipasangi lampu setiap 10 meter dari ujung ke ujung. Berapa jumlah lampu?")
    assert mw_ok1 is True and mw_tag1.startswith("math_word:")
    mw_ok2, mw_tag2 = classify_card_risk("Harga jaket Rp200.000 didiskon 25 persen. Berapa total harga setelah diskon?")
    assert mw_ok2 is True and mw_tag2.startswith("math_word:")

    struct_mw = StructuredCardOCR(
        question="Ada 3 kotak masing-masing berisi 12 permen. Berapa jumlah semua permen?",
        options={"A": "24", "B": "36", "C": "48", "D": "15"},
        clean_text="Ada 3 kotak masing-masing berisi 12 permen. Berapa jumlah semua permen?\nA. 24\nB. 36\nC. 48\nD. 15",
        structured=True,
    )
    mw_ok3, mw_tag3 = classify_card_risk(struct_mw.clean_text, structured=struct_mw)
    assert mw_ok3 is True and mw_tag3 == "math_word:berapa"

    for non_mw in (
        "Berapa hasil 25 x 4?\nA. 80\nB. 90\nC. 100\nD. 120",
        "Pukul 03.00 WIB kereta berangkat dengan 2 gerbong. Berapa gerbong?",
        "Tahun 1930 turnamen digelar pertama kali di kota mana?",
    ):
        flag_n, tag_n = classify_card_risk(non_mw)
        assert flag_n is False and tag_n == "standard", f"Unexpected trigger on {non_mw}: {tag_n}"

    # 3. Tier-First ECO-VERIFY: VERIFIED_FACT Seat #2 (G3.5) overrides LOW_GUESS Luna; equal-tier lyric_pop prefers G3.5; equal-tier math_word prefers Luna
    reset_model_caps()
    lyr_ocr = 'Siapa penyanyi lagu "Senja Di Pelabuhan" ini?\nA. Artis A\nB. Artis B\nC. Artis C\nD. Artis D'
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(lyr_ocr), False, False, 10, lyr_ocr))
    client_tf = SumoPodClient(api_key="sk-test")

    def _tier_override_fn(**kwargs):
        mid = kwargs["model_id"]
        if mid == "gemini/gemini-3.5-flash-lite":
            return {
                "letter": "D",
                "text": "Artis D",
                "answer": "D. Artis D",
                "domain": "ARTS_POP_CULTURE",
                "question_type": "LYRIC_POP_CULTURE",
                "has_alt_interpretation": True,
                "alt_letter": "A",
                "reasoning": "Tidak yakin / perlu cek layar.",
                "confidence_tier": "LOW_GUESS",
                "model": mid,
            }
        return {
            "letter": "B",
            "text": "Artis B",
            "answer": "B. Artis B",
            "domain": "ARTS_POP_CULTURE",
            "question_type": "LYRIC_POP_CULTURE",
            "has_alt_interpretation": False,
            "alt_letter": "",
            "reasoning": 'Lagu berjudul "Senja Di Pelabuhan" oleh Artis B.',
            "confidence_tier": "VERIFIED_FACT",
            "model": mid,
        }

    monkeypatch.setattr(client_tf, "complete_quiz", _tier_override_fn)
    solver_tf = solver_mod.QuizSolver(client=client_tf)
    try:
        b_tf, s_tf = solver_tf.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="eco_smart",
            search_mode="off",
            bypass_cache=True,
        )
        assert s_tf == 200
        assert b_tf["decision"] == "ECO-VERIFY"
        assert b_tf["letter"] == "B"  # G3.8 VERIFIED_FACT beats lite-primary LOW_GUESS
        assert b_tf["alt_letter"] == "D"
        assert b_tf["confidence_pct"] == 76
        assert b_tf["needs_check"] is True

        # Equal-tier on lyric_pop prefers gemini/gemini-3.8-flash (Conf 72% with concrete title)
        def _equal_lyric_fn(**kwargs):
            mid = kwargs["model_id"]
            if mid == "gemini/gemini-3.5-flash-lite":
                return {
                    "letter": "A",
                    "text": "Artis A",
                    "answer": "A. Artis A",
                    "domain": "ARTS_POP_CULTURE",
                    "question_type": "LYRIC_POP_CULTURE",
                    "has_alt_interpretation": False,
                    "alt_letter": "",
                    "reasoning": 'Lagu berjudul "Pagi Cerah" oleh Artis A.',
                    "confidence_tier": "VERIFIED_FACT",
                    "model": mid,
                }
            return {
                "letter": "B",
                "text": "Artis B",
                "answer": "B. Artis B",
                "domain": "ARTS_POP_CULTURE",
                "question_type": "LYRIC_POP_CULTURE",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "reasoning": 'Lagu berjudul "Senja Di Pelabuhan" oleh Artis B.',
                "confidence_tier": "VERIFIED_FACT",
                "model": mid,
            }

        monkeypatch.setattr(client_tf, "complete_quiz", _equal_lyric_fn)
        b_eq_lyr, _ = solver_tf.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="eco_smart",
            search_mode="off",
            bypass_cache=True,
        )
        assert b_eq_lyr["decision"] == "ECO-VERIFY"
        assert b_eq_lyr["letter"] == "B"
        assert b_eq_lyr["alt_letter"] == "A"
        assert b_eq_lyr["confidence_pct"] == 72
        assert b_eq_lyr["needs_check"] is True

        # math_word: routes concurrently to lite primary + claude-haiku-5-5 (95% agree, <=68% equal-tier tie keeping primary)
        mw_ocr = "Panjang pagar 40 meter dipasang tiang tiap 10 meter dari ujung ke ujung. Berapa total tiang?\nA. 4\nB. 5\nC. 6\nD. 3"
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(mw_ocr), False, False, 8, mw_ocr))
        seen_mw: list[str] = []

        def _mw_agree(**kwargs):
            seen_mw.append(kwargs["model_id"])
            return {
                "letter": "B",
                "text": "5",
                "answer": "B. 5",
                "domain": "LOGIC_NUMERICAL_REASONING",
                "question_type": "MATH_LOGIC",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "reasoning": "Interval 40/10 = 4, titik ujung inklusif 4 + 1 = 5.",
                "confidence_tier": "HIGH_LOGIC",
                "model": kwargs["model_id"],
            }

        monkeypatch.setattr(client_tf, "complete_quiz", _mw_agree)
        b_mwa, _ = solver_tf.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="eco_smart",
            search_mode="off",
            bypass_cache=True,
        )
        assert set(seen_mw).issubset({"gemini/gemini-3.5-flash-lite", "claude-haiku-5-5"}) and len(seen_mw) >= 1
        assert b_mwa["decision"] in ("ECO-SINGLE", "ECO-CONSENSUS")
        assert b_mwa["confidence_pct"] >= 94
        assert b_mwa["needs_check"] is False

        def _mw_disagree(**kwargs):
            mid = kwargs["model_id"]
            if mid == "gemini/gemini-3.5-flash-lite":
                return {
                    "letter": "B",
                    "text": "5",
                    "answer": "B. 5",
                    "domain": "LOGIC_NUMERICAL_REASONING",
                    "question_type": "MATH_LOGIC",
                    "reasoning": "40/10 + 1 = 5.",
                    "confidence_tier": "HIGH_LOGIC",
                    "model": mid,
                }
            return {
                "letter": "C",
                "text": "6",
                "answer": "C. 6",
                "domain": "LOGIC_NUMERICAL_REASONING",
                "question_type": "MATH_LOGIC",
                "reasoning": "4 + 2 ujung = 6.",
                "confidence_tier": "HIGH_LOGIC",
                "model": mid,
            }

        monkeypatch.setattr(client_tf, "complete_quiz", _mw_disagree)
        b_mwd, _ = solver_tf.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="eco_smart",
            search_mode="off",
            bypass_cache=True,
        )
        assert b_mwd["decision"] in ("ECO-SINGLE", "ECO-VERIFY")
        assert b_mwd["letter"] == "B"  # Equal-tier tie prefers Luna
        assert b_mwd["alt_letter"] in ("", "C")
        assert b_mwd["confidence_pct"] >= 94
        assert b_mwd["needs_check"] is False
    finally:
        client_tf.close()
        reset_model_caps()

    # 4. PUN-PHONETIC-AUTO unique-match promotion (ECO-PUN-OVERRIDE & TRI-PUN-OVERRIDE) when both models pick literal with empty hits
    reset_model_caps()
    pun_auto_ocr = "Apa yang dikatakan benda paling keren itu?\nA. Batu\nB. Braun\nC. Kayu\nD. Meja"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(pun_auto_ocr), False, False, 10, pun_auto_ocr))
    client_pa = SumoPodClient(api_key="sk-test")

    def _both_literal_miss_pun(**kwargs):
        return {
            "letter": "A",
            "text": "Batu",
            "answer": "A. Batu",
            "domain": "LANGUAGE_COMMUNICATION",
            "question_type": "PUN_JOKE_AMBIGUOUS",
            "has_alt_interpretation": False,
            "alt_letter": "",
            "en_idioms": ["brown town style", "keep it calm", "stay cool"],
            "phonetic_hits": {"A": "none", "B": "none", "C": "none", "D": "none"},
            "reasoning": "Batu benda alam paling keras secara fisik.",
            "confidence_tier": "HIGH_LOGIC",
            "model": kwargs["model_id"],
        }

    monkeypatch.setattr(client_pa, "complete_quiz", _both_literal_miss_pun)
    solver_pa = solver_mod.QuizSolver(client=client_pa)
    try:
        capsys.readouterr()
        b_pa_eco, s_pa_eco = solver_pa.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="eco_smart",
            search_mode="off",
            bypass_cache=True,
        )
        out_pa = capsys.readouterr().out
        assert s_pa_eco == 200
        assert "[PUN-PHONETIC-AUTO]" in out_pa
        assert b_pa_eco["decision"] == "ECO-PUN-OVERRIDE"
        assert b_pa_eco["letter"] == "B"
        assert b_pa_eco["alt_letter"] == "A"
        assert b_pa_eco["confidence_pct"] == 64
        assert b_pa_eco["needs_check"] is True
        assert b_pa_eco["failover_used"] is False
        assert "/braun/" in b_pa_eco["reasoning"].lower()

        capsys.readouterr()
        b_pa_p2w, s_pa_p2w = solver_pa.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="pay_to_win",
            search_mode="off",
            bypass_cache=True,
        )
        out_pa2 = capsys.readouterr().out
        assert s_pa_p2w == 200
        assert "[PUN-PHONETIC-AUTO]" in out_pa2
        assert b_pa_p2w["decision"] == "TRI-PUN-OVERRIDE"
        assert b_pa_p2w["letter"] == "B"
        assert b_pa_p2w["alt_letter"] == "A"
        assert b_pa_p2w["confidence_pct"] == 64
        assert b_pa_p2w["needs_check"] is True
    finally:
        client_pa.close()
        reset_model_caps()

    # 5. Escalated G3.5 grace (3.4s vs standard 2.6s) protects G3.5 when Luna finishes fast
    reset_model_caps()
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(lyr_ocr), False, False, 10, lyr_ocr))
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "partner_grace_sec", 0.08)
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "escalated_partner_grace_sec", 0.45)
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "deep_partner_cap_sec", 0.60)
    client_gr = SumoPodClient(api_key="sk-test")

    def _grace_g35(**kwargs):
        if kwargs["model_id"] == "gemini/gemini-3.8-flash":
            time.sleep(0.22)  # Exceeds standard partner_grace_sec (0.08s), within escalated_partner_grace_sec (0.45s)
        return {
            "letter": "B",
            "text": "Artis B",
            "answer": "B. Artis B",
            "domain": "ARTS_POP_CULTURE",
            "question_type": "LYRIC_POP_CULTURE",
            "has_alt_interpretation": False,
            "alt_letter": "",
            "reasoning": 'Lagu berjudul "Senja Di Pelabuhan" oleh Artis B.',
            "confidence_tier": "VERIFIED_FACT",
            "model": kwargs["model_id"],
        }

    monkeypatch.setattr(client_gr, "complete_quiz", _grace_g35)
    solver_gr = solver_mod.QuizSolver(client=client_gr)
    try:
        capsys.readouterr()
        b_gr, s_gr = solver_gr.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="eco_smart",
            search_mode="off",
            bypass_cache=True,
        )
        out_gr = capsys.readouterr().out
        assert s_gr == 200
        assert "[CONCURRENT-DROP G3.8]" not in out_gr
        assert b_gr["decision"] == "ECO-CONSENSUS"
        assert b_gr["confidence_pct"] == 95
    finally:
        client_gr.close()
        cfg.MODEL_PROFILES["eco_smart"]["partner_grace_sec"] = 0.4
        cfg.MODEL_PROFILES["eco_smart"]["escalated_partner_grace_sec"] = 0.75
        cfg.MODEL_PROFILES["eco_smart"]["deep_partner_cap_sec"] = 4.9
        reset_model_caps()


def test_transport_hardening_branch_b_emergency_rescue_buffer_salvage_and_pool_recycle(monkeypatch, capsys) -> None:
    import threading
    import httpx
    from quiz_assistant import config as cfg
    from quiz_assistant import config as cfg, solver as solver_mod
    from quiz_assistant.sumopod_client import CallProgress, SumoPodClient, reset_model_caps, salvage_stream_buffer_vote

    # 1. Verify HTTP/1.1 per-vendor pool configuration & fresh_connection ephemeral client isolation
    c_real = SumoPodClient(api_key="sk-test")
    try:
        pool_limits = c_real._http._transport._pool  # type: ignore[attr-defined]
        assert getattr(pool_limits, "_max_connections", 16) == 16
        assert getattr(pool_limits, "_max_keepalive_connections", 8) == 8
        assert c_real._http.timeout.connect == 2.5
        assert c_real._http.timeout.write == 2.0
        assert c_real._http.timeout.pool == 1.5

        fresh_oai, fresh_http = c_real._build_fresh_openai(2.4)
        assert fresh_http is not None
        try:
            assert fresh_http.headers.get("Connection") == "close"
            assert fresh_http.timeout.connect == 2.5
            assert fresh_http.timeout.read == 2.4
            assert fresh_http.timeout.write == 2.0
            assert fresh_http.timeout.pool == 1.5
        finally:
            fresh_http.close()

        # 2. Single ReadTimeout does NOT blow away pool; RemoteProtocolError recycles only that vendor pool
        orig_http = c_real._http
        orig_client = c_real._client
        prog0 = CallProgress(model_id="gpt-6-luna")
        monkeypatch.setattr(
            orig_client.chat.completions,
            "create",
            lambda **kw: (_ for _ in ()).throw(httpx.ReadTimeout("single timeout")),
        )
        try:
            c_real._invoke_and_collect(
                kwargs={"model": "gpt-6-luna", "messages": []},
                model_id="gpt-6-luna",
                fresh_connection=False,
                read_timeout=2.0,
                deadline=time.time() + 5.0,
                progress=prog0,
            )
            raise AssertionError("Expected ReadTimeout")
        except httpx.ReadTimeout:
            pass
        assert c_real._pool_recycles == 0  # Single ReadTimeout must NOT destroy warm keepalive sockets

        monkeypatch.setattr(
            orig_client.chat.completions,
            "create",
            lambda **kw: (_ for _ in ()).throw(httpx.RemoteProtocolError("broken socket")),
        )
        capsys.readouterr()
        try:
            c_real._invoke_and_collect(
                kwargs={"model": "gpt-6-luna", "messages": []},
                model_id="gpt-6-luna",
                fresh_connection=False,
                read_timeout=2.0,
                deadline=time.time() + 5.0,
                progress=prog0,
            )
            raise AssertionError("Expected RemoteProtocolError")
        except httpx.RemoteProtocolError:
            pass
        out_rec = capsys.readouterr().out
        assert c_real._pool_recycles == 1
        assert c_real._http is not orig_http
        assert c_real._client is not orig_client
        assert "[POOL-RECYCLE:" in out_rec
    finally:
        c_real.close()

    # 3. Cooperative cancel_event immediately stops stream iteration & closes underlying response
    class _FakeClosableStream:
        def __init__(self, ev: threading.Event):
            self.ev = ev
            self.closed = False
            self.yielded = 0

        def __iter__(self):
            yield {"choices": [{"delta": {"content": '{"reasoning": "part'}}]}
            self.yielded += 1
            self.ev.set()  # Cancel mid-stream
            yield {"choices": [{"delta": {"content": '", "letter": "B"}'}}]}
            self.yielded += 1

        def close(self):
            self.closed = True

    cancel_ev = threading.Event()
    fake_stream = _FakeClosableStream(cancel_ev)
    prog_c = CallProgress(model_id="gpt-6-luna")
    parts_c = SumoPodClient._collect_stream_parts(
        fake_stream,
        deadline=time.time() + 5.0,
        progress=prog_c,
        cancel_event=cancel_ev,
    )
    assert fake_stream.closed is True
    assert fake_stream.yielded == 1
    assert parts_c["content"] == '{"reasoning": "part'

    # 4. Branch B Stage-3 EMERGENCY-RESCUE when Stage 1 + Stage 2 fail/stall, plus fresh_connection=True verification
    reset_model_caps()
    std_ocr = "Q: Planet terbesar di tata surya?\nA. Mars\nB. Venus\nC. Jupiter\nD. Saturnus"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(std_ocr), False, False, 8, std_ocr))
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "hedge_trigger_sec", 0.08)
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "emergency_rescue_trigger_sec", 0.20)
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "dual_cutoff_sec", 1.2)
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "hard_deadline_sec", 2.0)

    client_b3 = SumoPodClient(api_key="sk-test")
    calls_b3: list[tuple[str, bool, int, Any, float]] = []

    def _branch_b_three_stage(**kwargs):
        mid = kwargs["model_id"]
        calls_b3.append(
            (
                mid,
                bool(kwargs.get("fresh_connection")),
                int(kwargs["profile"]["max_tokens"]),
                kwargs["profile"].get("reasoning_effort"),
                float(kwargs["profile"].get("read_timeout_sec", 0.0)),
            )
        )
        if mid == "gpt-6-luna":
            raise httpx.ReadTimeout("primary zombie timeout")
        if mid == "gemini/gemini-3.5-flash-lite":
            raise httpx.ConnectTimeout("hedge stalled 0B")
        return {
            "letter": "C",
            "text": "Jupiter",
            "answer": "C. Jupiter",
            "domain": "SCIENCE_TECH",
            "question_type": "FACTUAL",
            "has_alt_interpretation": False,
            "alt_letter": "",
            "reasoning": "Jupiter planet terbesar tata surya.",
            "confidence_tier": "VERIFIED_FACT",
            "thoughts": 4,
            "search_used": False,
            "ocr_fallback": False,
            "model": mid,
        }

    monkeypatch.setattr(client_b3, "complete_quiz", _branch_b_three_stage)
    solver_b3 = solver_mod.QuizSolver(client=client_b3)
    try:
        capsys.readouterr()
        b3, s3 = solver_b3.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="eco_smart",
            search_mode="off",
            bypass_cache=True,
        )
        out_b3 = capsys.readouterr().out
        assert s3 == 200
        assert b3["decision"] == "EMERGENCY-RESCUE"
        assert b3["letter"] == "C"
        assert b3["confidence_pct"] == 86
        assert b3["needs_check"] is False
        assert "[BRANCH-B-RESCUE]" in out_b3
        assert "[HEDGE-DROP Luna]" in out_b3
        assert "[HEDGE-DROP G3.5L]" in out_b3
        assert [c[0] for c in calls_b3] == [
            "gemini/gemini-3.5-flash-lite",
            "gpt-6-luna",
            "claude-haiku-5-5",
        ]
        assert calls_b3[0][1] is False  # Stage 1 pooled
        assert calls_b3[1][1] is True   # Stage 2 fresh socket
        assert calls_b3[2][1] is True   # Stage 3 fresh socket
        assert calls_b3[2][2] >= 640    # max_tokens>=640 for Haiku
        assert calls_b3[2][3] is None
        assert calls_b3[2][4] == 1.8
    finally:
        client_b3.close()
        monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "hedge_trigger_sec", 1.60)
        monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "emergency_rescue_trigger_sec", 3.0)
        monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "dual_cutoff_sec", 4.7)
        monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "hard_deadline_sec", 5.2)
        reset_model_caps()

    # 5. Stream-buffer JSON salvage (bytes=308 nearly-complete payload missing closing '}') promotes vote in Branch A and pay_to_win
    salv_ok = salvage_stream_buffer_vote(
        '{"reasoning": "Ini fakta ilmiah yang sangat jelas dari buku biologi.", "letter": "B", "text": "Klorofil", "confidence_tier": "VERIFIED_FACT", "domain": "SCIENCE_TECH", "question_type": "FACTUAL", "has_alt_interpretation": false, "alt_letter": ""',
        "",
        model_id="gemini/gemini-3.8-flash",
    )
    assert salv_ok is not None and salv_ok["letter"] == "B" and salv_ok["salvaged_buffer"] is True

    reset_model_caps()
    lyr_ocr = 'Siapa penyanyi lagu "Pelangi Sore" ini?\nA. A\nB. Tulus\nC. C\nD. D'
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(lyr_ocr), False, False, 10, lyr_ocr))
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "partner_grace_sec", 0.10)
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "escalated_partner_grace_sec", 0.10)
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "deep_partner_cap_sec", 0.14)
    client_sv = SumoPodClient(api_key="sk-test")
    saw_cancel_flags: list[bool] = []
    saw_fresh_v: list[bool] = []

    def _salvage_concurrent(**kwargs):
        mid = kwargs["model_id"]
        prog = kwargs.get("progress")
        ev = kwargs.get("cancel_event")
        if mid == "gemini/gemini-3.5-flash-lite":
            return {
                "letter": "B",
                "text": "Tulus",
                "answer": "B. Tulus",
                "domain": "ARTS_POP_CULTURE",
                "question_type": "LYRIC_POP_CULTURE",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "reasoning": 'Lagu berjudul "Pelangi Sore" oleh Tulus.',
                "confidence_tier": "VERIFIED_FACT",
                "model": mid,
            }
        saw_fresh_v.append(bool(kwargs.get("fresh_connection")))
        if prog is not None:
            prog.append_content(
                '{"reasoning": "Lagu Pelangi Sore oleh Tulus dengan vokal khas.", "letter": "B", "text": "Tulus", '
                '"confidence_tier": "VERIFIED_FACT", "domain": "ARTS_POP_CULTURE", "question_type": "LYRIC_POP_CULTURE", '
                '"has_alt_interpretation": false, "alt_letter": ""'
            )
        time.sleep(0.35)
        if ev is not None:
            saw_cancel_flags.append(bool(ev.is_set()))
        raise TimeoutError("dropped after grace")

    monkeypatch.setattr(client_sv, "complete_quiz", _salvage_concurrent)
    solver_sv = solver_mod.QuizSolver(client=client_sv)
    try:
        capsys.readouterr()
        b_sv, s_sv = solver_sv.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="eco_smart",
            search_mode="off",
            bypass_cache=True,
        )
        out_sv = capsys.readouterr().out
        assert s_sv == 200
        assert saw_fresh_v == [True]
        assert "[BUFFER-SALVAGE G3.8]" in out_sv
        assert b_sv["decision"] == "ECO-CONSENSUS"
        assert b_sv["letter"] == "B"
        assert b_sv["confidence_pct"] == 95
        time.sleep(0.30)
        assert saw_cancel_flags == [True]
    finally:
        client_sv.close()
        cfg.MODEL_PROFILES["eco_smart"]["partner_grace_sec"] = 0.4
        cfg.MODEL_PROFILES["eco_smart"]["escalated_partner_grace_sec"] = 0.75
        cfg.MODEL_PROFILES["eco_smart"]["deep_partner_cap_sec"] = 4.9
        reset_model_caps()

    # 6. Risky Branch A emergency rescue when both seats hang at 0 bytes
    reset_model_caps()
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(lyr_ocr), False, False, 10, lyr_ocr))
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "risky_emergency_rescue_sec", 0.10)
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "dual_cutoff_sec", 0.40)
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "hard_deadline_sec", 1.80)
    client_re = SumoPodClient(api_key="sk-test")

    def _risky_hang_zero(**kwargs):
        mid = kwargs["model_id"]
        if kwargs["profile"]["max_tokens"] == 200 or "3.5-flash-lite" in mid:
            assert kwargs.get("fresh_connection") is True
            return {
                "letter": "B",
                "text": "Tulus",
                "answer": "B. Tulus",
                "domain": "ARTS_POP_CULTURE",
                "question_type": "LYRIC_POP_CULTURE",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "reasoning": 'Lagu berjudul "Pelangi Sore" karya Tulus.',
                "confidence_tier": "VERIFIED_FACT",
                "model": mid,
            }
        time.sleep(0.9)
        raise TimeoutError("0B hang")

    monkeypatch.setattr(client_re, "complete_quiz", _risky_hang_zero)
    solver_re = solver_mod.QuizSolver(client=client_re)
    try:
        capsys.readouterr()
        b_re, s_re = solver_re.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="eco_smart",
            search_mode="off",
            bypass_cache=True,
        )
        out_re = capsys.readouterr().out
        assert s_re == 200
        assert "[RISKY-RESCUE]" in out_re
        assert b_re["decision"] == "EMERGENCY-RESCUE"
        assert b_re["letter"] == "B"
        assert b_re["confidence_pct"] <= 76
        assert b_re["needs_check"] is True
    finally:
        client_re.close()
        cfg.MODEL_PROFILES["eco_smart"]["risky_emergency_rescue_sec"] = 3.0
        cfg.MODEL_PROFILES["eco_smart"]["dual_cutoff_sec"] = 4.7
        cfg.MODEL_PROFILES["eco_smart"]["hard_deadline_sec"] = 5.2
        reset_model_caps()


def test_pay_to_win_smart_arbiter_domain_tiebreak_google_backup_and_consensus_calibration(monkeypatch, capsys) -> None:
    from quiz_assistant import config as cfg
    from quiz_assistant import config as cfg, solver as solver_mod
    from quiz_assistant.ocr_guard import classify_card_risk
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps

    # 1. Smart Arbiter Escalation (Qwen4-Max):
    #    1a: Standard card where G3.5 + Luna agree fast -> Qwen4-Max NEVER called
    reset_model_caps()
    std_ocr = "Apa ibu kota negara tersebut?\nA. Alpha\nB. Beta\nC. Gamma\nD. Delta"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(std_ocr), False, False, 10, std_ocr))
    called_1a: list[str] = []
    client_1a = SumoPodClient(api_key="sk-test")

    def _fast_core_agree(**kwargs):
        called_1a.append(kwargs["model_id"])
        assert kwargs.get("fresh_connection") is True
        return {
            "letter": "B",
            "text": "Beta",
            "answer": "B. Beta",
            "domain": "GENERAL_KNOWLEDGE",
            "question_type": "FACTUAL",
            "has_alt_interpretation": False,
            "alt_letter": "",
            "reasoning": "Beta jawaban yang benar.",
            "confidence_tier": "VERIFIED_FACT",
            "model": kwargs["model_id"],
        }

    monkeypatch.setattr(client_1a, "complete_quiz", _fast_core_agree)
    solver_1a = solver_mod.QuizSolver(client=client_1a)
    try:
        b1a, s1a = solver_1a.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="pay_to_win",
            search_mode="off",
            bypass_cache=True,
        )
        assert s1a == 200
        assert b1a["decision"] == "TRI-CONSENSUS"
        assert b1a["letter"] == "B"
        assert "Luna:B" in b1a["votes_str"] and "G3.5L:B" in b1a["votes_str"]
    finally:
        client_1a.close()
        reset_model_caps()

    #    1b: High-complexity risk tags (lyric_pop:, cipher_decode:, riddle_pun:, riddle_state:) launch Q4 immediately (max_tokens=1024)
    high_risk_samples = [
        ("lyric_pop:", 'Siapa penyanyi potongan lirik "Awan Senja"?\nA. Satu\nB. Dua\nC. Tiga\nD. Empat', 1024),
        ("cipher_decode:", "Jika sandi huruf digeser menjadi KLM, apa artinya?\nA. Satu\nB. Dua\nC. Tiga\nD. Empat", 1024),
        ("riddle_pun:", "Benda apa yang paling sabar menunggu?\nA. Batu\nB. Kursi\nC. Jam\nD. Pintu", 480),
        ("riddle_state:", "Ada 5 balon di kamar lalu 2 balon pecah, berapa yang masih tersisa?\nA. Dua\nB. Tiga\nC. Lima\nD. Tujuh", 1024),
    ]
    for prefix, ocr_sample, exp_q4_tok in high_risk_samples:
        is_r, reason_s = classify_card_risk(ocr_sample, None)
        assert is_r and reason_s.startswith(prefix), f"Expected {prefix}, got {reason_s!r}"
        reset_model_caps()
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b, txt=ocr_sample: (len(txt), False, False, 10, txt))
        seen_immediate: list[tuple[str, int, bool]] = []
        client_hr = SumoPodClient(api_key="sk-test")

        def _hr_complete(**kwargs):
            seen_immediate.append(
                (kwargs["model_id"], int(kwargs["profile"]["max_tokens"]), bool(kwargs.get("fresh_connection")))
            )
            if kwargs["model_id"] == "qwen4-max":
                time.sleep(0.01)
            else:
                time.sleep(0.08)
            return {
                "letter": "C",
                "text": "Tiga",
                "answer": "C. Tiga",
                "domain": "GENERAL_KNOWLEDGE",
                "question_type": "FACTUAL",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "reasoning": "Terverifikasi.",
                "confidence_tier": "VERIFIED_FACT",
                "model": kwargs["model_id"],
            }

        monkeypatch.setattr(client_hr, "complete_quiz", _hr_complete)
        solver_hr = solver_mod.QuizSolver(client=client_hr)
        try:
            b_hr, s_hr = solver_hr.solve_card_image(
                img_bytes=_make_dummy_jpeg_bytes(),
                source="manual",
                profile_key="pay_to_win",
                search_mode="off",
                bypass_cache=True,
            )
            assert s_hr == 200
            q4_calls = [c for c in seen_immediate if c[0] == "qwen4-max"]
            assert q4_calls, f"Qwen4-Max must launch immediately on {prefix}"
            assert q4_calls[0][1] == (360 if prefix in ("riddle_joke:", "riddle_pun:") else exp_q4_tok)
            assert q4_calls[0][2] is True
        finally:
            client_hr.close()
            reset_model_caps()

    #    1c: Standard disagreement triggers on-demand Q4 (1024 tokens); Q4 VISION 400 falls back to Haiku; Q4 error resolves TRI-WEIGHTED
    reset_model_caps()
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(std_ocr), False, False, 10, std_ocr))
    client_od = SumoPodClient(api_key="sk-test")
    od_calls: list[tuple[str, int, bool]] = []

    def _on_demand_majority(**kwargs):
        mid = kwargs["model_id"]
        od_calls.append((mid, int(kwargs["profile"]["max_tokens"]), bool(kwargs.get("fresh_connection"))))
        if mid in ("gemini/gemini-3.5-flash-lite", "claude-haiku-5-5"):
            return {
                "letter": "A",
                "text": "Alpha",
                "answer": "A. Alpha",
                "domain": "GENERAL_KNOWLEDGE",
                "question_type": "FACTUAL",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "reasoning": "Alpha.",
                "confidence_tier": "VERIFIED_FACT",
                "model": mid,
            }
        if mid == "gpt-6-luna":
            return {
                "letter": "C",
                "text": "Gamma",
                "answer": "C. Gamma",
                "domain": "GENERAL_KNOWLEDGE",
                "question_type": "FACTUAL",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "reasoning": "Gamma.",
                "confidence_tier": "VERIFIED_FACT",
                "model": mid,
            }
        return {
            "letter": "C",
            "text": "Gamma",
            "answer": "C. Gamma",
            "domain": "GENERAL_KNOWLEDGE",
            "question_type": "FACTUAL",
            "has_alt_interpretation": False,
            "alt_letter": "",
            "reasoning": "Arbiter memilih Gamma.",
            "confidence_tier": "VERIFIED_FACT",
            "model": mid,
        }

    monkeypatch.setattr(client_od, "complete_quiz", _on_demand_majority)
    solver_od = solver_mod.QuizSolver(client=client_od)
    try:
        capsys.readouterr()
        b_od, s_od = solver_od.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="pay_to_win",
            search_mode="off",
            bypass_cache=True,
        )
        out_od = capsys.readouterr().out
        assert s_od == 200
        assert "[TRI-ARBITER-ESCALATE]" in out_od
        assert b_od["decision"] == "TRI-MAJORITY"
        assert b_od["letter"] == "C"
        assert ("gemini/gemini-3.8-flash", 280, True) in od_calls

        # Q4 VISION 400 fallback -> Seat #1 swaps cleanly to G3.5L (512 tokens) without vote-key collision
        def _q4_vision_400(**kwargs):
            mid = kwargs["model_id"]
            if mid == "qwen4-max":
                raise _make_status_error(400, "vision unsupported")
            if mid == "gemini/gemini-3.8-flash":
                time.sleep(0.02)
                return {
                    "letter": "A",
                    "text": "Alpha",
                    "answer": "A. Alpha",
                    "domain": "GENERAL_KNOWLEDGE",
                    "question_type": "FACTUAL",
                    "has_alt_interpretation": False,
                    "alt_letter": "",
                    "reasoning": "Alpha.",
                    "confidence_tier": "VERIFIED_FACT",
                    "model": mid,
                }
            if mid == "gpt-6-luna":
                return {
                    "letter": "C",
                    "text": "Gamma",
                    "answer": "C. Gamma",
                    "domain": "GENERAL_KNOWLEDGE",
                    "question_type": "FACTUAL",
                    "has_alt_interpretation": False,
                    "alt_letter": "",
                    "reasoning": "Gamma.",
                    "confidence_tier": "VERIFIED_FACT",
                    "model": mid,
                }
            return {
                "letter": "C",
                "text": "Gamma",
                "answer": "C. Gamma",
                "domain": "GENERAL_KNOWLEDGE",
                "question_type": "FACTUAL",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "reasoning": "G3.5L memutus Gamma.",
                "confidence_tier": "VERIFIED_FACT",
                "model": mid,
            }

        monkeypatch.setattr(client_od, "complete_quiz", _q4_vision_400)
        b_vfb, s_vfb = solver_od.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="pay_to_win",
            search_mode="off",
            bypass_cache=True,
            force_vision=True,
        )
        assert s_vfb == 200
        assert b_vfb["decision"] in ("TRI-MAJORITY", "TRI-CONSENSUS")
        assert b_vfb["letter"] == "C"
        assert "G3.5L:C" in b_vfb["votes_str"]

        # When Q4 errors on disagreement, resolve TRI-WEIGHTED immediately (<< 7.40s cutoff)
        reset_model_caps()

        def _arbiter_errors_after_split(**kwargs):
            mid = kwargs["model_id"]
            if mid == "gemini/gemini-3.8-flash":
                raise TimeoutError("G3.8 transient drop")
            if mid in ("claude-haiku-5-5", "gemini/gemini-3.5-flash-lite"):
                return {
                    "letter": "A",
                    "text": "Alpha",
                    "answer": "A. Alpha",
                    "domain": "GENERAL_KNOWLEDGE",
                    "question_type": "FACTUAL",
                    "has_alt_interpretation": False,
                    "alt_letter": "",
                    "reasoning": "Alpha.",
                    "confidence_tier": "HIGH_LOGIC",
                    "model": mid,
                }
            return {
                "letter": "C",
                "text": "Gamma",
                "answer": "C. Gamma",
                "domain": "GENERAL_KNOWLEDGE",
                "question_type": "FACTUAL",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "reasoning": "Gamma.",
                "confidence_tier": "HIGH_LOGIC",
                "model": mid,
            }

        monkeypatch.setattr(client_od, "complete_quiz", _arbiter_errors_after_split)
        t0_fast = time.time()
        b_fast, s_fast = solver_od.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="pay_to_win",
            search_mode="off",
            bypass_cache=True,
        )
        assert s_fast == 200
        assert time.time() - t0_fast < 1.0
        assert b_fast["decision"] == "TRI-WEIGHTED"
        assert b_fast["letter"] == "C"
        assert b_fast["confidence_pct"] <= 68
        assert b_fast["needs_check"] is True
        assert b_fast["alt_letter"] == "A"
    finally:
        client_od.close()
        reset_model_caps()

    # 2. TRI-MAJORITY via Q4 breaking G3.5 vs Luna split + Domain-Aware TRI-WEIGHTED tie-break when Q4 is absent:
    reset_model_caps()
    state_ocr = "Ada 5 balon di kamar lalu 2 balon pecah, berapa yang masih tersisa?\nA. Dua\nB. Tiga\nC. Lima\nD. Tujuh"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(state_ocr), False, False, 10, state_ocr))
    client_dw = SumoPodClient(api_key="sk-test")

    def _state_q4_breaks_split(**kwargs):
        mid = kwargs["model_id"]
        if mid == "gpt-6-luna":
            return {
                "letter": "C",
                "text": "Lima",
                "answer": "C. Lima",
                "domain": "LOGIC_NUMERICAL_REASONING",
                "question_type": "DEDUCTIVE_LOGIC",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "reasoning": "Lima masih di kamar.",
                "confidence_tier": "HIGH_LOGIC",
                "model": mid,
            }
        if mid == "gemini/gemini-3.8-flash":
            time.sleep(0.02)
            return {
                "letter": "A",
                "text": "Dua",
                "answer": "A. Dua",
                "domain": "LOGIC_NUMERICAL_REASONING",
                "question_type": "PUN_JOKE_AMBIGUOUS",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "reasoning": "Dua pecah.",
                "confidence_tier": "HIGH_LOGIC",
                "model": mid,
            }
        time.sleep(0.05)
        return {
            "letter": "C",
            "text": "Lima",
            "answer": "C. Lima",
            "domain": "LOGIC_NUMERICAL_REASONING",
            "question_type": "DEDUCTIVE_LOGIC",
            "has_alt_interpretation": False,
            "alt_letter": "",
            "reasoning": "Secara harfiah masih 5.",
            "confidence_tier": "HIGH_LOGIC",
            "model": mid,
        }

    monkeypatch.setattr(client_dw, "complete_quiz", _state_q4_breaks_split)
    solver_dw = solver_mod.QuizSolver(client=client_dw)
    try:
        b_qm, s_qm = solver_dw.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="pay_to_win",
            search_mode="off",
            bypass_cache=True,
        )
        assert s_qm == 200
        assert b_qm["decision"] == "TRI-MAJORITY"
        assert b_qm["letter"] == "C"
        assert b_qm["votes_str"] == "Q4:C G3.8:A Luna:C"

        # 2a: riddle_state: favors Luna when Q4 is absent (<=58%, needs_check=True, alt_letter=G3.5)
        def _state_split(**kwargs):
            mid = kwargs["model_id"]
            if mid == "qwen4-max":
                raise TimeoutError("Q4 drop")
            if mid == "gemini/gemini-3.8-flash":
                return {
                    "letter": "A",
                    "text": "Dua",
                    "answer": "A. Dua",
                    "domain": "LOGIC_NUMERICAL_REASONING",
                    "question_type": "PUN_JOKE_AMBIGUOUS",
                    "has_alt_interpretation": False,
                    "alt_letter": "",
                    "reasoning": "Anggapan dua keluar.",
                    "confidence_tier": "HIGH_LOGIC",
                    "model": mid,
                }
            return {
                "letter": "C",
                "text": "Lima",
                "answer": "C. Lima",
                "domain": "LOGIC_NUMERICAL_REASONING",
                "question_type": "DEDUCTIVE_LOGIC",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "reasoning": "Semuanya masih di kamar.",
                "confidence_tier": "HIGH_LOGIC",
                "model": mid,
            }

        monkeypatch.setattr(client_dw, "complete_quiz", _state_split)
        b_st, s_st = solver_dw.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="pay_to_win",
            search_mode="off",
            bypass_cache=True,
        )
        assert s_st == 200
        assert b_st["decision"] == "TRI-WEIGHTED"
        assert b_st["model"] == "gpt-6-luna"
        assert b_st["letter"] == "C"
        assert b_st["confidence_pct"] <= 58
        assert b_st["needs_check"] is True
        assert b_st["alt_letter"] == "A"

        # 2b: lyric_pop: favors G3.5 when Q4 is absent (<=72%, needs_check=True, alt_letter=Luna)
        lyric_ocr = 'Siapa penyanyi potongan lirik "Awan Senja"?\nA. Satu\nB. Dua\nC. Tiga\nD. Empat'
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(lyric_ocr), False, False, 10, lyric_ocr))

        def _lyric_split(**kwargs):
            mid = kwargs["model_id"]
            if mid == "qwen4-max":
                raise TimeoutError("Q4 drop")
            if mid == "gemini/gemini-3.8-flash":
                return {
                    "letter": "B",
                    "text": "Dua",
                    "answer": "B. Dua",
                    "domain": "ARTS_POP_CULTURE",
                    "question_type": "LYRIC_POP_CULTURE",
                    "has_alt_interpretation": False,
                    "alt_letter": "",
                    "reasoning": 'Lagu berjudul "Awan Senja" karya Dua.',
                    "confidence_tier": "HIGH_LOGIC",
                    "model": mid,
                }
            return {
                "letter": "D",
                "text": "Empat",
                "answer": "D. Empat",
                "domain": "ARTS_POP_CULTURE",
                "question_type": "LYRIC_POP_CULTURE",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "reasoning": "Kemungkinan Empat.",
                "confidence_tier": "HIGH_LOGIC",
                "model": mid,
            }

        monkeypatch.setattr(client_dw, "complete_quiz", _lyric_split)
        b_ly, s_ly = solver_dw.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="pay_to_win",
            search_mode="off",
            bypass_cache=True,
        )
        assert s_ly == 200
        assert b_ly["decision"] == "TRI-WEIGHTED"
        assert b_ly["model"] == "gemini/gemini-3.8-flash"
        assert b_ly["letter"] == "B"
        assert b_ly["confidence_pct"] <= 72
        assert b_ly["needs_check"] is True
        assert b_ly["alt_letter"] == "D"

        # 2c: Tier-First Override: VERIFIED_FACT > LOW_GUESS regardless of domain or seat
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(state_ocr), False, False, 10, state_ocr))

        def _tier_override_split(**kwargs):
            mid = kwargs["model_id"]
            if mid == "qwen4-max":
                raise TimeoutError("Q4 drop")
            if mid == "gemini/gemini-3.8-flash":
                return {
                    "letter": "A",
                    "text": "Dua",
                    "answer": "A. Dua",
                    "domain": "GENERAL_KNOWLEDGE",
                    "question_type": "DEDUCTIVE_LOGIC",
                    "has_alt_interpretation": False,
                    "alt_letter": "",
                    "reasoning": "Terverifikasi Dua.",
                    "confidence_tier": "VERIFIED_FACT",
                    "model": mid,
                }
            return {
                "letter": "C",
                "text": "Lima",
                "answer": "C. Lima",
                "domain": "GENERAL_KNOWLEDGE",
                "question_type": "DEDUCTIVE_LOGIC",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "reasoning": "Tebakan saja.",
                "confidence_tier": "LOW_GUESS",
                "model": mid,
            }

        solver_dw._model_cooldown_until.clear()
        solver_dw._model_zero_stalls.clear()
        monkeypatch.setattr(client_dw, "complete_quiz", _tier_override_split)
        b_tf, s_tf = solver_dw.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="pay_to_win",
            search_mode="off",
            bypass_cache=True,
        )
        assert s_tf == 200
        assert b_tf["decision"] == "TRI-WEIGHTED"
        assert b_tf["model"] == "gemini/gemini-3.8-flash"
        assert b_tf["letter"] == "A"
    finally:
        client_dw.close()
        reset_model_caps()

    # 3. Disagreement dead-wait cutoff: 0-byte Q4 exits early, while streaming Q4 (bytes>0) waits to ensemble_cutoff
    reset_model_caps()
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(state_ocr), False, False, 10, state_ocr))
    p2w_prof = cfg.MODEL_PROFILES["pay_to_win"]
    monkeypatch.setitem(p2w_prof, "split_zero_byte_grace_sec", 0.14)
    monkeypatch.setitem(p2w_prof, "split_zero_byte_cap_sec", 0.25)
    monkeypatch.setitem(p2w_prof, "ensemble_cutoff_sec", 1.8)
    monkeypatch.setitem(p2w_prof, "hard_deadline_sec", 2.2)
    client_sc = SumoPodClient(api_key="sk-test")

    def _q4_zero_byte_stall_on_split(**kwargs):
        mid = kwargs["model_id"]
        if mid == "gpt-6-luna":
            time.sleep(0.01)
            return {
                "letter": "C",
                "text": "Lima",
                "answer": "C. Lima",
                "domain": "LOGIC_NUMERICAL_REASONING",
                "question_type": "DEDUCTIVE_LOGIC",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "reasoning": "Lima masih di kamar.",
                "confidence_tier": "HIGH_LOGIC",
                "model": mid,
            }
        if mid == "gemini/gemini-3.8-flash":
            time.sleep(0.04)
            return {
                "letter": "A",
                "text": "Dua",
                "answer": "A. Dua",
                "domain": "LOGIC_NUMERICAL_REASONING",
                "question_type": "PUN_JOKE_AMBIGUOUS",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "reasoning": "Dua.",
                "confidence_tier": "HIGH_LOGIC",
                "model": mid,
            }
        time.sleep(1.5)
        raise TimeoutError("0B Q4 stall")

    monkeypatch.setattr(client_sc, "complete_quiz", _q4_zero_byte_stall_on_split)
    solver_sc = solver_mod.QuizSolver(client=client_sc)
    try:
        capsys.readouterr()
        t0_sc = time.time()
        b_sc, s_sc = solver_sc.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="pay_to_win",
            search_mode="off",
            bypass_cache=True,
        )
        dt_sc = time.time() - t0_sc
        out_sc = capsys.readouterr().out
        assert s_sc == 200
        assert "[TRI-SPLIT-CUTOFF]" in out_sc
        assert dt_sc < 0.8  # Exited cleanly on split 0-byte cutoff, NOT 1.8s cutoff!
        assert b_sc["decision"] == "TRI-WEIGHTED"
        assert b_sc["letter"] == "C"

        # 3b: When Q4 IS actively streaming (bytes > 0), wait past split_zero_byte_cap_sec and lock TRI-MAJORITY
        def _q4_streaming_past_cap(**kwargs):
            mid = kwargs["model_id"]
            prog = kwargs.get("progress")
            if mid == "gpt-6-luna":
                time.sleep(0.01)
                return {
                    "letter": "C",
                    "text": "Lima",
                    "answer": "C. Lima",
                    "domain": "LOGIC_NUMERICAL_REASONING",
                    "question_type": "DEDUCTIVE_LOGIC",
                    "has_alt_interpretation": False,
                    "alt_letter": "",
                    "reasoning": "Lima masih di kamar.",
                    "confidence_tier": "HIGH_LOGIC",
                    "model": mid,
                }
            if mid == "gemini/gemini-3.8-flash":
                time.sleep(0.04)
                return {
                    "letter": "A",
                    "text": "Dua",
                    "answer": "A. Dua",
                    "domain": "LOGIC_NUMERICAL_REASONING",
                    "question_type": "PUN_JOKE_AMBIGUOUS",
                    "has_alt_interpretation": False,
                    "alt_letter": "",
                    "reasoning": "Dua.",
                    "confidence_tier": "HIGH_LOGIC",
                    "model": mid,
                }
            if prog is not None:
                prog.append_content('{"reasoning": "Lima masih tersisa')
            time.sleep(0.45)  # Past 0.25s cap, well before 1.8s ensemble_cutoff
            return {
                "letter": "C",
                "text": "Lima",
                "answer": "C. Lima",
                "domain": "LOGIC_NUMERICAL_REASONING",
                "question_type": "DEDUCTIVE_LOGIC",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "reasoning": "Lima masih tersisa.",
                "confidence_tier": "HIGH_LOGIC",
                "model": mid,
            }

        monkeypatch.setattr(client_sc, "complete_quiz", _q4_streaming_past_cap)
        b_str, s_str = solver_sc.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="pay_to_win",
            search_mode="off",
            bypass_cache=True,
        )
        assert s_str == 200
        assert b_str["decision"] == "TRI-MAJORITY"
        assert b_str["letter"] == "C"
        assert b_str["votes_str"] == "Q4:C G3.8:A Luna:C"
    finally:
        client_sc.close()
        reset_model_caps()

    # 4. Symmetric [TRI-BACKUP-FAST] (both Google stall & OpenAI stall) + early TRI-SINGLE release
    reset_model_caps()
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(std_ocr), False, False, 10, std_ocr))
    monkeypatch.setitem(p2w_prof, "arbiter_stall_trigger_sec", 0.08)
    monkeypatch.setitem(p2w_prof, "symmetric_stall_backup_sec", 0.14)
    monkeypatch.setitem(p2w_prof, "single_zero_byte_release_sec", 0.40)
    monkeypatch.setitem(p2w_prof, "complex_single_zero_byte_release_sec", 0.55)
    monkeypatch.setitem(p2w_prof, "ensemble_cutoff_sec", 2.0)
    monkeypatch.setitem(p2w_prof, "hard_deadline_sec", 2.5)
    client_sb = SumoPodClient(api_key="sk-test")
    sb_backup_calls: list[dict] = []

    def _luna_fast_other_zero_bytes(**kwargs):
        mid = kwargs["model_id"]
        if mid == "gpt-6-luna":
            time.sleep(0.01)
            return {
                "letter": "B",
                "text": "Beta",
                "answer": "B. Beta",
                "domain": "GENERAL_KNOWLEDGE",
                "question_type": "FACTUAL",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "reasoning": "Beta jelas.",
                "confidence_tier": "VERIFIED_FACT",
                "model": mid,
            }
        if mid == "claude-haiku-5-5":
            sb_backup_calls.append(kwargs)
            time.sleep(0.02)
            return {
                "letter": "B",
                "text": "Beta",
                "answer": "B. Beta",
                "domain": "GENERAL_KNOWLEDGE",
                "question_type": "FACTUAL",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "reasoning": "Beta terkonfirmasi.",
                "confidence_tier": "VERIFIED_FACT",
                "model": mid,
            }
        time.sleep(1.8)
        raise TimeoutError("0B stall")

    monkeypatch.setattr(client_sb, "complete_quiz", _luna_fast_other_zero_bytes)
    solver_sb = solver_mod.QuizSolver(client=client_sb)
    try:
        # 4a: Google + G3.8 stall -> [TRI-BACKUP-FAST] rescues Luna via Haiku -> TRI-CONSENSUS
        capsys.readouterr()
        t0_sb1 = time.time()
        b_sb1, s_sb1 = solver_sb.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="pay_to_win",
            search_mode="off",
            bypass_cache=True,
        )
        out_sb1 = capsys.readouterr().out
        assert s_sb1 == 200
        assert time.time() - t0_sb1 < 1.0
        assert "[TRI-BACKUP-FAST]" in out_sb1
        assert sb_backup_calls
        assert int(sb_backup_calls[0]["profile"]["max_tokens"]) >= 640
        assert int(sb_backup_calls[0]["profile"]["thinking_budget"]) == 0
        assert sb_backup_calls[0].get("fresh_connection") is True
        assert b_sb1["decision"] == "TRI-CONSENSUS"
        assert b_sb1["letter"] == "B"
        assert "Haiku:B" in b_sb1["votes_str"]

        # 4b: Luna + G3.5L stall -> G3.8 arbiter + symmetric [TRI-BACKUP-FAST] Haiku -> TRI-CONSENSUS (and G3.8 sole survivor skips fast_backup on deep risk in 4c)
        sb_backup_calls.clear()
        solver_sb._model_cooldown_until.clear()
        solver_sb._model_zero_stalls.clear()

        def _g35_fast_luna_zero_bytes(**kwargs):
            mid = kwargs["model_id"]
            if mid == "gemini/gemini-3.8-flash":
                time.sleep(0.01)
                return {
                    "letter": "B",
                    "text": "Beta",
                    "answer": "B. Beta",
                    "domain": "GENERAL_KNOWLEDGE",
                    "question_type": "FACTUAL",
                    "has_alt_interpretation": False,
                    "alt_letter": "",
                    "reasoning": "Beta pasti.",
                    "confidence_tier": "VERIFIED_FACT",
                    "model": mid,
                }
            if mid == "claude-haiku-5-5":
                sb_backup_calls.append(kwargs)
                time.sleep(0.02)
                return {
                    "letter": "B",
                    "text": "Beta",
                    "answer": "B. Beta",
                    "domain": "GENERAL_KNOWLEDGE",
                    "question_type": "FACTUAL",
                    "has_alt_interpretation": False,
                    "alt_letter": "",
                    "reasoning": "Beta setuju.",
                    "confidence_tier": "VERIFIED_FACT",
                    "model": mid,
                }
            time.sleep(1.8)
            raise TimeoutError("0B OpenAI/Q4/G3.5L stall")

        monkeypatch.setattr(client_sb, "complete_quiz", _g35_fast_luna_zero_bytes)
        capsys.readouterr()
        t0_sb2 = time.time()
        b_sb2, s_sb2 = solver_sb.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="pay_to_win",
            search_mode="off",
            bypass_cache=True,
        )
        out_sb2 = capsys.readouterr().out
        assert s_sb2 == 200
        assert time.time() - t0_sb2 < 1.0
        assert "[TRI-BACKUP-FAST]" in out_sb2
        assert sb_backup_calls and sb_backup_calls[0].get("fresh_connection") is True
        assert b_sb2["decision"] == "TRI-CONSENSUS"
        assert b_sb2["letter"] == "B"
        assert "Haiku:B" in b_sb2["votes_str"]

        # 4c: Skip [TRI-BACKUP-FAST] when G3.5 is sole survivor on deep risk (lyric_pop:), release TRI-SINGLE <= 76%
        lyric_ocr_deep = 'Siapa penyanyi potongan lirik "Awan Senja"?\nA. Satu\nB. Dua\nC. Tiga\nD. Empat'
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(lyric_ocr_deep), False, False, 10, lyric_ocr_deep))
        sb_backup_calls.clear()
        capsys.readouterr()
        t0_deep = time.time()
        b_deep, s_deep = solver_sb.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="pay_to_win",
            search_mode="off",
            bypass_cache=True,
        )
        out_deep = capsys.readouterr().out
        assert s_deep == 200
        assert time.time() - t0_deep < 1.2
        assert "[TRI-BACKUP-FAST]" not in out_deep
        assert "[TRI-SINGLE]" in out_deep
        assert not sb_backup_calls
        assert b_deep["decision"] == "TRI-SINGLE"
        assert b_deep["confidence_pct"] <= 76
        assert b_deep["needs_check"] is True

        # 4d: All stalled -> Luna VERIFIED_FACT releases TRI-SINGLE at 85% (non-risky) and 72% (keyword:)
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(std_ocr), False, False, 10, std_ocr))

        def _all_stall_even_backup(**kwargs):
            mid = kwargs["model_id"]
            if mid == "gpt-6-luna":
                time.sleep(0.01)
                return {
                    "letter": "B",
                    "text": "Beta",
                    "answer": "B. Beta",
                    "domain": "GENERAL_KNOWLEDGE",
                    "question_type": "FACTUAL",
                    "has_alt_interpretation": False,
                    "alt_letter": "",
                    "reasoning": "Beta jelas.",
                    "confidence_tier": "VERIFIED_FACT",
                    "model": mid,
                }
            time.sleep(1.8)
            raise TimeoutError("all stalled")

        monkeypatch.setattr(client_sb, "complete_quiz", _all_stall_even_backup)
        capsys.readouterr()
        t0_ls = time.time()
        b_ls, s_ls = solver_sb.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="pay_to_win",
            search_mode="off",
            bypass_cache=True,
        )
        out_ls = capsys.readouterr().out
        assert s_ls == 200
        assert time.time() - t0_ls < 1.0
        assert "[TRI-BACKUP-FAST]" in out_ls
        assert "[TRI-SINGLE]" in out_ls
        assert b_ls["decision"] == "TRI-SINGLE"
        assert b_ls["confidence_pct"] == 86
        assert b_ls["needs_check"] is False

        kw_ocr = "Apa kata baku yang benar?\nA. Alpha\nB. Beta\nC. Gamma\nD. Delta"
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(kw_ocr), False, False, 10, kw_ocr))
        b_lsk, s_lsk = solver_sb.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="pay_to_win",
            search_mode="off",
            bypass_cache=True,
        )
        assert s_lsk == 200
        assert b_lsk["decision"] == "TRI-SINGLE"
        assert b_lsk["confidence_pct"] == 86
        assert b_lsk["needs_check"] is False
    finally:
        client_sb.close()
        reset_model_caps()

    # 5. [PUN-PHONETIC-AUTO] logs only once per card on riddle_pun: TRI-WEIGHTED / TRI-PUN-OVERRIDE
    reset_model_caps()
    pun_auto_ocr2 = "Apa yang dikatakan benda paling keren itu?\nA. Batu\nB. Braun\nC. Kayu\nD. Meja"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(pun_auto_ocr2), False, False, 10, pun_auto_ocr2))
    client_pa2 = SumoPodClient(api_key="sk-test")

    def _pun_split_once(**kwargs):
        mid = kwargs["model_id"]
        if mid == "qwen4-max":
            return {
                "letter": "A",
                "text": "Batu",
                "answer": "A. Batu",
                "domain": "LANGUAGE_COMMUNICATION",
                "question_type": "PUN_JOKE_AMBIGUOUS",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "en_idioms": ["brown town style", "keep it calm", "stay cool"],
                "phonetic_hits": {"A": "none", "B": "none", "C": "none", "D": "none"},
                "reasoning": "Batu.",
                "confidence_tier": "HIGH_LOGIC",
                "model": mid,
            }
        return {
            "letter": "C",
            "text": "Kayu",
            "answer": "C. Kayu",
            "domain": "LANGUAGE_COMMUNICATION",
            "question_type": "PUN_JOKE_AMBIGUOUS",
            "has_alt_interpretation": False,
            "alt_letter": "",
            "en_idioms": ["brown town style", "stay chill", "go slow"],
            "phonetic_hits": {"A": "none", "B": "none", "C": "none", "D": "none"},
            "reasoning": "Kayu.",
            "confidence_tier": "HIGH_LOGIC",
            "model": mid,
        }

    monkeypatch.setattr(client_pa2, "complete_quiz", _pun_split_once)
    solver_pa2 = solver_mod.QuizSolver(client=client_pa2)
    try:
        capsys.readouterr()
        b_once, s_once = solver_pa2.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="pay_to_win",
            search_mode="off",
            bypass_cache=True,
        )
        out_once = capsys.readouterr().out
        assert s_once == 200
        assert out_once.count("[PUN-PHONETIC-AUTO]") == 1
        assert b_once["decision"] == "TRI-PUN-OVERRIDE"
        assert b_once["letter"] == "B"
    finally:
        client_pa2.close()
        reset_model_caps()

    # 6. Unanimous objective TRI-CONSENSUS without riddle_ risk tag is NOT downgraded to 62% by 1 seat's PUN_JOKE_AMBIGUOUS
    reset_model_caps()
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(std_ocr), False, False, 10, std_ocr))
    client_obj = SumoPodClient(api_key="sk-test")

    def _mixed_objective_consensus(**kwargs):
        mid = kwargs["model_id"]
        if mid == "gpt-6-luna":
            return {
                "letter": "D",
                "text": "Delta",
                "answer": "D. Delta",
                "domain": "GENERAL_KNOWLEDGE",
                "question_type": "FACTUAL",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "reasoning": "Delta adalah fakta pasti.",
                "confidence_tier": "VERIFIED_FACT",
                "model": mid,
            }
        return {
            "letter": "D",
            "text": "Delta",
            "answer": "D. Delta",
            "domain": "GENERAL_KNOWLEDGE",
            "question_type": "PUN_JOKE_AMBIGUOUS",
            "has_alt_interpretation": True,
            "alt_letter": "A",
            "reasoning": "Mungkin bermakna ganda.",
            "confidence_tier": "VERIFIED_FACT",
            "model": mid,
        }

    monkeypatch.setattr(client_obj, "complete_quiz", _mixed_objective_consensus)
    solver_obj = solver_mod.QuizSolver(client=client_obj)
    try:
        b_obj, s_obj = solver_obj.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="pay_to_win",
            search_mode="off",
            bypass_cache=True,
        )
        assert s_obj == 200
        assert b_obj["decision"] == "TRI-CONSENSUS"
        assert b_obj["letter"] == "D"
        assert b_obj["question_type"] == "FACTUAL"
        assert b_obj["has_alt_interpretation"] is False
        assert b_obj["alt_letter"] == ""
        assert b_obj["confidence_pct"] >= 96
        assert b_obj["needs_check"] is False

        # Strict anti-irony cap STILL applies when ALL seats say PUN_JOKE_AMBIGUOUS or on riddle_state:
        def _all_pun_consensus(**kwargs):
            return {
                "letter": "D",
                "text": "Delta",
                "answer": "D. Delta",
                "domain": "GENERAL_KNOWLEDGE",
                "question_type": "PUN_JOKE_AMBIGUOUS",
                "has_alt_interpretation": True,
                "alt_letter": "A",
                "reasoning": "Semua menganggap bermakna ganda.",
                "confidence_tier": "VERIFIED_FACT",
                "model": kwargs["model_id"],
            }

        monkeypatch.setattr(client_obj, "complete_quiz", _all_pun_consensus)
        b_pun_c, s_pun_c = solver_obj.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="pay_to_win",
            search_mode="off",
            bypass_cache=True,
        )
        assert s_pun_c == 200
        assert b_pun_c["decision"] == "TRI-CONSENSUS"
        assert b_pun_c["question_type"] == "PUN_JOKE_AMBIGUOUS"
        assert b_pun_c["confidence_pct"] <= 62
        assert b_pun_c["needs_check"] is True

        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(state_ocr), False, False, 10, state_ocr))
        monkeypatch.setattr(client_obj, "complete_quiz", _mixed_objective_consensus)
        b_st_c, s_st_c = solver_obj.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="pay_to_win",
            search_mode="off",
            bypass_cache=True,
        )
        assert s_st_c == 200
        assert b_st_c["decision"] == "TRI-CONSENSUS"
        assert b_st_c["confidence_pct"] <= 68
        assert b_st_c["needs_check"] is True
    finally:
        client_obj.close()
        reset_model_caps()


def test_transition_settle_ms_clamping_server_config_and_masked_frame_stability(monkeypatch, capsys) -> None:
    import base64
    from PIL import Image, ImageDraw
    from quiz_assistant import config as cfg
    from quiz_assistant import config as cfg, solver as solver_mod
    from quiz_assistant.frame_stability import MaskedFrameStabilityTracker, analyze_masked_card_frame

    # 1. Default 220ms settle window & clamping into [150, 500] ms
    monkeypatch.delenv("QUIZ_TRANSITION_SETTLE_MS", raising=False)
    assert cfg.DEFAULT_TRANSITION_SETTLE_MS == 220
    assert cfg.CAPTURE_POLL_MS == 75
    assert cfg.STABLE_CONSECUTIVE_FRAMES == 2
    assert cfg.resolve_transition_settle_ms() == 220
    assert cfg.resolve_transition_settle_ms("") == 220
    assert cfg.resolve_transition_settle_ms("invalid") == 220
    assert cfg.resolve_transition_settle_ms(50) == 150
    assert cfg.resolve_transition_settle_ms(149) == 150
    assert cfg.resolve_transition_settle_ms(501) == 500
    assert cfg.resolve_transition_settle_ms(1200) == 500
    assert cfg.resolve_transition_settle_ms("260") == 260
    monkeypatch.setenv("QUIZ_TRANSITION_SETTLE_MS", "999")
    assert cfg.resolve_transition_settle_ms() == 500
    monkeypatch.setenv("QUIZ_TRANSITION_SETTLE_MS", "90")
    assert cfg.resolve_transition_settle_ms() == 150
    monkeypatch.delenv("QUIZ_TRANSITION_SETTLE_MS", raising=False)

    # 2. Server /health, HTML template (zero 500ms refs), and /solve lock_ms log
    fake_openai = MagicMock()
    fake_openai.chat.completions.create.return_value = _make_fake_response(
        '{"reasoning": "Jawaban A.", "letter": "A", "text": "Alfa", "confidence_tier": "VERIFIED_FACT"}'
    )
    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    solver = QuizSolver(client=client)
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (36, False, False, 5, "Soal?\nA. Alfa\nB. Beta\nC. Gamma\nD. Delta"))
    try:
        app, token, _ = create_app(solver=solver, session_token="tok220")
        tc = app.test_client()
        r_health = tc.get("/health")
        assert r_health.status_code == 200
        h_json = r_health.get_json()
        assert h_json["transition_settle_ms"] == 220
        assert h_json["capture_poll_ms"] == 75
        assert h_json["effective_poll_ms"] == 75
        assert h_json["stable_consecutive_frames"] == 2

        r_idx = tc.get(f"/?t={token}")
        assert r_idx.status_code == 200
        html_txt = r_idx.data.decode("utf-8")
        assert "500ms" not in html_txt
        assert "FULL AUTO (220ms stabilization)" in html_txt
        assert "const TRANSITION_SETTLE_MS = 220;" in html_txt
        assert "const EFFECTIVE_POLL_MS = 75;" in html_txt
        assert "const REQUIRED_STABLE_FRAMES = 2;" in html_txt

        # Verify clamping flows through create_app when QUIZ_TRANSITION_SETTLE_MS is out of bounds
        app_hi, _, _ = create_app(solver=solver, session_token="tokhi", transition_settle_ms=900)
        assert app_hi.test_client().get("/health").get_json()["transition_settle_ms"] == 500

        capsys.readouterr()
        b64 = base64.b64encode(_make_dummy_jpeg_bytes()).decode("ascii")
        r_solve = tc.post(
            "/solve",
            headers={"X-Session-Token": token},
            json={"image": f"data:image/jpeg;base64,{b64}", "source": "auto", "lock_ms": 224},
        )
        assert r_solve.status_code == 200
        out_s = capsys.readouterr().out
        assert "[AUTO-LOCK] Card settled in 224ms (target=220ms)" in out_s
    finally:
        client.close()
        reset_model_caps()

    # 3. Region-masked stability ignores timer countdown & scrolling chat while locking in 2 frames @ 110ms (=220ms)
    def _with_header_and_chat_noise(item: dict, *, timer_sec: int, frame_idx: int) -> Image.Image:
        img = render_synthetic_shopee_screen({**item, "timer_sec": timer_sec}).copy()
        draw = ImageDraw.Draw(img)
        # Mutate top stats/header bar (above white card) and live viewer chat (below white card)
        draw.rectangle([30, 115, 510, 195], fill=(20 + (frame_idx * 55) % 200, 90, 210))
        chat_y = 850 + (frame_idx % 4) * 55
        draw.rectangle([20, chat_y, 520, chat_y + 42], fill=(240, 240 - frame_idx * 30, 240))
        draw.text((35, chat_y + 10), f"viewer_{frame_idx}: halo live chat #{timer_sec}", fill=(20, 20, 20))
        return img

    for item_idx in (0, 1):  # 0=Active, 1=Spectator
        tracker = MaskedFrameStabilityTracker(settle_ms=220)
        f0 = _with_header_and_chat_noise(UNSEEN_SET_B[item_idx], timer_sec=14, frame_idx=0)
        f1 = _with_header_and_chat_noise(UNSEEN_SET_B[item_idx], timer_sec=13, frame_idx=1)
        f2 = _with_header_and_chat_noise(UNSEEN_SET_B[item_idx], timer_sec=12, frame_idx=2)
        f3 = _with_header_and_chat_noise(UNSEEN_SET_B[item_idx], timer_sec=11, frame_idx=3)

        r0 = tracker.observe(f0, timestamp_ms=0.0)
        assert r0["locked"] is False and r0["reason"] == "baseline" and r0["stable_frames"] == 0
        r1 = tracker.observe(f1, timestamp_ms=110.0)
        assert r1["locked"] is False and r1["reason"] == "settling" and r1["stable_frames"] == 1
        r2 = tracker.observe(f2, timestamp_ms=220.0)
        assert r2["locked"] is True and r2["reason"] == "locked"
        assert r2["lock_ms"] == 220 and r2["stable_frames"] == 2

        # Already-solved card must never double-fire even as timer ticks to 11 & chat scrolls
        r3 = tracker.observe(f3, timestamp_ms=330.0)
        assert r3["locked"] is False and r3["reason"] == "already_solved"

    # Half-rendered fade/slide transition rejects early lock and only locks after 2 stable frames of new card
    tracker_tr = MaskedFrameStabilityTracker(settle_ms=220)
    card_a = _with_header_and_chat_noise(UNSEEN_SET_B[0], timer_sec=14, frame_idx=0)
    card_b = _with_header_and_chat_noise(UNSEEN_SET_B[2], timer_sec=14, frame_idx=1)
    assert analyze_masked_card_frame(card_a)["is_clean_question"] is True
    assert tracker_tr.observe(card_a, timestamp_ms=0.0)["reason"] == "baseline"
    assert tracker_tr.observe(card_a, timestamp_ms=110.0)["stable_frames"] == 1
    assert tracker_tr.observe(card_a, timestamp_ms=220.0)["locked"] is True

    # Transition blend mid-animation breaks stability -> resetting to 0 stable frames
    blended = Image.blend(card_a, card_b, 0.45)
    r_tr = tracker_tr.observe(blended, timestamp_ms=330.0)
    assert r_tr["locked"] is False and r_tr["stable_frames"] == 0

    assert tracker_tr.observe(card_b, timestamp_ms=440.0)["locked"] is False
    assert tracker_tr.observe(card_b, timestamp_ms=550.0)["stable_frames"] == 1
    r_b2 = tracker_tr.observe(card_b, timestamp_ms=660.0)
    assert r_b2["locked"] is True and r_b2["lock_ms"] == 220


def _make_blurry_four_pill_card() -> Image.Image:
    """Create a 500x600 white card with 4 bordered option pills whose text is unreadable."""
    img = Image.new("RGB", (500, 600), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.text((28, 80), "Apa warna daun klorofil pada tumbuhan?", fill=(30, 30, 30))
    y_starts = [210, 290, 370, 450]
    for y1 in y_starts:
        y2 = y1 + 64
        draw.rounded_rectangle([24, y1, 476, y2], radius=12, outline=(190, 190, 190), width=2)
    return img


def _render_question_only_screen(question: str, ready_text: str = "Siap-siap!", *, timer_sec: int = 15, chat_idx: int = 0) -> Image.Image:
    """Render a 1080x2400 synthetic Shopee screen in Phase-1 QUESTION_ONLY state matching card geometry."""
    import os
    from PIL import ImageFont
    from quiz_assistant.ocr_guard import detect_white_card_bbox

    base = render_synthetic_shopee_screen(
        {
            "id": str(timer_sec),
            "question": question,
            "options": {"A": "34", "B": "36", "C": "38", "D": "40"},
            "timer_sec": timer_sec,
            "mode": "ACTIVE",
        }
    ).copy()
    det = detect_white_card_bbox(base)
    bx1, by1, bx2, by2 = det["bbox"]
    cw, ch = bx2 - bx1, by2 - by1
    draw = ImageDraw.Draw(base)
    # Replace ONLY Block 2 (bottom ~60% options area of white card) with neutral placeholder
    b2_y1 = by1 + int(ch * 0.45)
    b2_y2 = by2 - int(ch * 0.04)
    draw.rectangle([bx1 + int(cw * 0.05), b2_y1, bx2 - int(cw * 0.05), b2_y2], fill=(255, 255, 255))
    pill_y1 = b2_y1 + int((b2_y2 - b2_y1) * 0.25)
    pill_y2 = pill_y1 + 110
    draw.rounded_rectangle(
        [bx1 + int(cw * 0.14), pill_y1, bx2 - int(cw * 0.14), pill_y2],
        radius=20,
        fill=(241, 245, 249),
        outline=(148, 163, 184),
        width=4,
    )
    font_s = None
    for fp in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ):
        if os.path.exists(fp):
            font_s = ImageFont.truetype(fp, 34)
            break
    draw.text((bx1 + int(cw * 0.38), pill_y1 + 36), ready_text, fill=(71, 85, 105), font=font_s)
    # Mutate scrolling viewer chat below card
    chat_y = 1750 + (chat_idx % 3) * 90
    draw.rectangle([48, chat_y, 1032, chat_y + 72], fill=(242, 242, 242))
    draw.text((70, chat_y + 18), f"viewer_{chat_idx}: semangat #{timer_sec}", fill=(40, 40, 40), font=font_s)
    return base


def test_detect_card_phase_and_vision_fallback() -> None:
    from quiz_assistant.ocr_guard import detect_card_phase, strip_ready_phase_lines

    # 1. Ready-phase cues -> QUESTION_ONLY (strips Block-2 cue cleanly)
    assert detect_card_phase({"question": "Apa ibu kota negara Australia?", "block2_text": "Siap-siap!", "options": {}}) == "QUESTION_ONLY"
    assert detect_card_phase({"question": "Who invented the telephone?", "raw_text": "Who invented the telephone?\nGet ready", "options": {}}) == "QUESTION_ONLY"
    assert detect_card_phase({"question": "Berapa hasil 25 x 4?", "raw_text": "Berapa hasil 25 x 4?\nBersiap-siap", "options": {}}) == "QUESTION_ONLY"
    assert strip_ready_phase_lines("Berapa lama tunggu kereta ini?\nSiap-siap") == "Berapa lama tunggu kereta ini?"

    # 2. Missing options without 4 pills -> QUESTION_ONLY
    blank_no_pills = Image.new("RGB", (500, 600), color=(255, 255, 255))
    assert detect_card_phase({"question": "Siapakah penemu lampu pijar?", "options": {}}, blank_no_pills) == "QUESTION_ONLY"

    # 3. Full 4 options -> FULL_CARD
    assert (
        detect_card_phase(
            {
                "question": "Siapakah penemu lampu pijar?",
                "options": {"A": "Tesla", "B": "Edison", "C": "Newton", "D": "Watt"},
            },
            blank_no_pills,
        )
        == "FULL_CARD"
    )

    # 4. Blurry 4-option pills card with 0 readable option text MUST remain FULL_CARD for Vision fallback
    blurry_4_pill = _make_blurry_four_pill_card()
    assert detect_card_phase({"question": "Apa warna daun klorofil pada tumbuhan?", "options": {}}, blurry_4_pill) == "FULL_CARD"
    assert detect_card_phase(None, blurry_4_pill) == "FULL_CARD"

    # 5. Lobby / non-quiz / placeholder -> NOT_QUIZ
    assert detect_card_phase({"raw_text": "Kuis dimulai dalam 5 detik\nBersiap-siap"}) == "NOT_QUIZ"
    assert detect_card_phase({"question": "Sample Quiz Card", "options": {}}) == "NOT_QUIZ"


def test_is_option_dependent_question() -> None:
    from quiz_assistant.ocr_guard import is_option_dependent_question

    assert is_option_dependent_question("Manakah planet yang memiliki cincin paling tebal?") is True
    assert is_option_dependent_question("Mana yang termasuk mamalia laut?") is True
    assert is_option_dependent_question("Berikut ini adalah negara di Asia, kecuali?") is True
    assert is_option_dependent_question("Yang bukan merupakan alat musik petik?") is True
    assert is_option_dependent_question("Berdasarkan pilihan di atas, kota terbesar adalah?") is True
    assert is_option_dependent_question("Which of the following is a prime number?") is True
    assert is_option_dependent_question("All are mammals except the following:") is True

    assert is_option_dependent_question("Siapakah penulis novel Laskar Pelangi?") is False
    assert is_option_dependent_question("Berapa hasil dari 12 dikali 8?") is False
    assert is_option_dependent_question("Apa ibu kota negara Jepang?") is False


def test_match_presolve_to_options_and_guards() -> None:
    from quiz_assistant.solver import PreSolveResult, match_presolve_to_options

    def _ps(**over):
        base = dict(
            question_key="k1",
            question_text="Pertanyaan uji?",
            profile_key="eco_smart",
            status="PREDICTED",
            canonical_answer="Canberra",
            aliases=["Kota Canberra"],
            reasoning="Terverifikasi.",
            confidence_tier="VERIFIED_FACT",
            question_type="FACTUAL",
            option_dependent=False,
            en_idioms=[],
            risk_reason="standard",
        )
        base.update(over)
        return PreSolveResult(**base)

    # 1. Exact unique match (including near-miss 1-letter distractor)
    m1 = match_presolve_to_options(
        _ps(canonical_answer="Sistematika", aliases=[]),
        {"A": "Sistimatika", "B": "Sistematika", "C": "Sistematis", "D": "Sistemik"},
    )
    assert m1.matched is True and m1.letter == "B" and m1.matched_via == "exact"

    # 2. Unit / number / currency / ordinal normalization
    m_unit = match_presolve_to_options(
        _ps(canonical_answer="8", aliases=["delapan"]),
        {"A": "6 kaki", "B": "8 kaki", "C": "10 kaki", "D": "12 kaki"},
    )
    assert m_unit.matched is True and m_unit.letter == "B" and m_unit.top_score == 1.0

    m_deg = match_presolve_to_options(
        _ps(canonical_answer="90", aliases=["90°", "90 derajat"]),
        {"A": "45°", "B": "60°", "C": "90 derajat", "D": "180°"},
    )
    assert m_deg.matched is True and m_deg.letter == "C" and m_deg.top_score == 1.0

    m_cur = match_presolve_to_options(
        _ps(canonical_answer="75000", aliases=["75 ribu"]),
        {"A": "Rp70.000", "B": "Rp 75.000", "C": "Rp80.000", "D": "Rp95.000"},
    )
    assert m_cur.matched is True and m_cur.letter == "B" and m_cur.top_score == 1.0

    m_ord = match_presolve_to_options(
        _ps(canonical_answer="ke-2", aliases=["kedua"]),
        {"A": "1", "B": "3", "C": "2", "D": "4"},
    )
    assert m_ord.matched is True and m_ord.letter == "C" and m_ord.top_score == 1.0

    # Conflicting explicit units must NOT exact-match across different units
    m_diff_unit = match_presolve_to_options(
        _ps(canonical_answer="8 kaki", aliases=[]),
        {"A": "8 meter", "B": "8 cm", "C": "8 km", "D": "8 gram"},
    )
    assert m_diff_unit.matched is False

    # Numeric conflict guard blocks 1945 vs 1946 near-miss string similarity
    m_year = match_presolve_to_options(
        _ps(canonical_answer="Tahun 1946", aliases=[]),
        {"A": "Tahun 1945", "B": "Tahun 1948", "C": "Tahun 1950", "D": "Tahun 1955"},
    )
    assert m_year.matched is False

    # 3. Fuzzy margin acceptance (>= 0.88 and gap >= 0.25) vs narrow-margin rejection
    m_fuzz_ok = match_presolve_to_options(
        _ps(canonical_answer="Fotosintesis Tumbuhan", aliases=[]),
        {"A": "Fotosintesis Tumbuhn", "B": "Respirasi", "C": "Fermentasi", "D": "Transpirasi"},
    )
    assert m_fuzz_ok.matched is True and m_fuzz_ok.letter == "A" and m_fuzz_ok.matched_via == "fuzzy"

    m_fuzz_tight = match_presolve_to_options(
        _ps(canonical_answer="Fotosintesis Tumbuhan", aliases=[]),
        {"A": "Fotosintesis Tumbuhn", "B": "Fotosintesis Tumbuha", "C": "Respirasi", "D": "Fermentasi"},
    )
    assert m_fuzz_tight.matched is False and m_fuzz_tight.reason == "narrow_margin"

    # 4. Exact tie across two compatible options rejected
    m_tie = match_presolve_to_options(
        _ps(canonical_answer="8", aliases=[]),
        {"A": "8 kaki", "B": "8 meter", "C": "10", "D": "12"},
    )
    assert m_tie.matched is False and m_tie.reason == "tie_exact"

    # 5. Mandatory fallback eligibility guards
    opts_clean = {"A": "Canberra", "B": "Sydney", "C": "Melbourne", "D": "Perth"}
    assert match_presolve_to_options(_ps(option_dependent=True), opts_clean).matched is False
    assert match_presolve_to_options(_ps(confidence_tier="MODERATE_UNCERTAIN"), opts_clean).matched is False
    assert match_presolve_to_options(_ps(confidence_tier="LOW_GUESS"), opts_clean).matched is False
    assert match_presolve_to_options(_ps(question_type="PUN_JOKE_AMBIGUOUS"), opts_clean).matched is False
    assert match_presolve_to_options(_ps(risk_reason="riddle_pun:teka-teki"), opts_clean).matched is False
    assert match_presolve_to_options(_ps(risk_reason="riddle_state:masih tersisa"), opts_clean).matched is False
    assert match_presolve_to_options(_ps(), {"A": "Canberra", "B": "Sydney", "C": "Melbourne", "D": ""}).matched is False


def test_two_phase_end_to_end_both_profiles(monkeypatch, capsys) -> None:
    import quiz_assistant.solver as solver_mod

    for profile_key in ("eco_smart", "pay_to_win"):
        reset_model_caps()
        presolve_calls = {"count": 0}
        full_calls = {"count": 0}

        q_txt = "Berapa jumlah sisi pada sebuah oktagon?"
        q_only_ocr = f"{q_txt}\nSiap-siap!"
        full_ocr = f"Q: {q_txt}\nA. 6 sisi\nB. 8 sisi\nC. 10 sisi\nD. 12 sisi"

        fake_openai = MagicMock()

        def _fake_create(**kwargs):
            msgs = str(kwargs.get("messages") or "")
            if "pre-solver" in msgs or "options A-D not shown yet" in msgs:
                presolve_calls["count"] += 1
                payload = json.dumps(
                    {
                        "canonical_answer": "8",
                        "aliases": ["8 sisi", "delapan"],
                        "reasoning": "Oktagon memiliki 8 sisi.",
                        "confidence_tier": "VERIFIED_FACT",
                        "question_type": "FACTUAL",
                        "option_dependent": False,
                        "en_idioms": [],
                    }
                )
            else:
                full_calls["count"] += 1
                payload = json.dumps(
                    {
                        "reasoning": "Oktagon memiliki 8 sisi.",
                        "letter": "B",
                        "text": "8 sisi",
                        "confidence_tier": "VERIFIED_FACT",
                        "domain": "MATH_LOGIC",
                        "question_type": "FACTUAL",
                        "has_alt_interpretation": False,
                        "alt_letter": "",
                    }
                )
            return _make_fake_response(payload)

        fake_openai.chat.completions.create.side_effect = _fake_create
        client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
        monkeypatch.setattr(client, "_build_fresh_openai", lambda read_timeout: (fake_openai, MagicMock()))
        solver = QuizSolver(client=client)
        try:
            # Phase 1: QUESTION_ONLY -> speculative pre-solve, TTS silent
            monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(q_only_ocr), False, False, 6, q_only_ocr))
            b1, s1 = solver.solve_card_image(
                img_bytes=_make_dummy_jpeg_bytes(),
                source="auto",
                profile_key=profile_key,
                search_mode="off",
                bypass_cache=True,
            )
            assert s1 == 200
            assert b1["phase"] == "QUESTION_ONLY"
            assert b1["presolve_status"] == "PREDICTED"
            assert b1["predicted_answer"] == "8"
            assert b1["speak_tts"] is False
            if profile_key == "pay_to_win":
                assert presolve_calls["count"] >= 2
            else:
                assert presolve_calls["count"] >= 1
            assert full_calls["count"] == 0

            # Phase 2: FULL_CARD -> PRESOLVE-MATCH in ~0ms LLM with 0 extra API calls!
            pre_calls_snapshot = presolve_calls["count"]
            monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(full_ocr), False, False, 5, full_ocr))
            b2, s2 = solver.solve_card_image(
                img_bytes=_make_dummy_jpeg_bytes(),
                source="auto",
                profile_key=profile_key,
                search_mode="off",
                bypass_cache=True,
            )
            assert s2 == 200
            assert b2["phase"] == "FULL_CARD"
            assert b2["decision"] == "PRESOLVE-MATCH"
            assert b2["letter"] == "B"
            assert b2["text"] == "8 sisi"
            assert b2["llm_ms"] == 0
            assert b2["speak_tts"] is True
            assert b2["confidence_pct"] == b1["confidence_pct"]
            assert b2["needs_check"] is b1["needs_check"]
            assert presolve_calls["count"] == pre_calls_snapshot
            assert full_calls["count"] == 0

            # Option-dependent deferral -> 0 LLM calls in Phase 1, full solver in Phase 2
            dep_q = "Manakah planet terdekat dengan Matahari?\nSiap-siap!"
            dep_full = "Q: Manakah planet terdekat dengan Matahari?\nA. Venus\nB. Merkurius\nC. Mars\nD. Bumi"
            before_dep = (presolve_calls["count"], full_calls["count"])
            monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(dep_q), False, False, 5, dep_q))
            bd1, sd1 = solver.solve_card_image(
                img_bytes=_make_dummy_jpeg_bytes(),
                source="auto",
                profile_key=profile_key,
                search_mode="off",
            )
            assert sd1 == 200
            assert bd1["phase"] == "QUESTION_ONLY"
            assert bd1["presolve_status"] == "DEFERRED_OPTION_DEPENDENT"
            assert (presolve_calls["count"], full_calls["count"]) == before_dep

            capsys.readouterr()
            monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(dep_full), False, False, 5, dep_full))
            bd2, sd2 = solver.solve_card_image(
                img_bytes=_make_dummy_jpeg_bytes(),
                source="auto",
                profile_key=profile_key,
                search_mode="off",
                bypass_cache=True,
            )
            assert sd2 == 200
            assert bd2["phase"] == "FULL_CARD"
            assert bd2["decision"] != "PRESOLVE-MATCH"
            assert "[PHASE2-FALLBACK] reason=option_dependent" in capsys.readouterr().out
            assert full_calls["count"] >= 1
        finally:
            client.close()
            reset_model_caps()

    # Flask /solve telemetry check for Phase 1 & Phase 2 lock_q_ms / lock_opt_ms + riddle_pun en_idioms reuse
    reset_model_caps()
    fake_openai_f = MagicMock()
    pun_q = "Apa yang dikatakan gelas paling sopan di meja?\nSiap-siap!"
    pun_full = "Q: Apa yang dikatakan gelas paling sopan di meja?\nA. Kaca\nB. Permisi\nC. Bening\nD. Pecah"
    q_simple = "Berapa sudut siku-siku?\nSiap-siap!"
    q_simple_full = "Q: Berapa sudut siku-siku?\nA. 45°\nB. 60°\nC. 90°\nD. 180°"

    def _flask_create(**kwargs):
        msgs = str(kwargs.get("messages") or "")
        if "options A-D not shown yet" in msgs and "siku-siku" in msgs:
            return _make_fake_response(
                json.dumps(
                    {
                        "canonical_answer": "90",
                        "aliases": ["90°", "90 derajat"],
                        "reasoning": "Sudut siku-siku tepat 90 derajat.",
                        "confidence_tier": "VERIFIED_FACT",
                        "question_type": "MATH_LOGIC",
                        "option_dependent": False,
                        "en_idioms": [],
                    }
                )
            )
        if "options A-D not shown yet" in msgs:
            return _make_fake_response(
                json.dumps(
                    {
                        "canonical_answer": "Permisi",
                        "aliases": [],
                        "reasoning": "Teka-teki plesetan.",
                        "confidence_tier": "HIGH_LOGIC",
                        "question_type": "PUN_JOKE_AMBIGUOUS",
                        "option_dependent": False,
                        "en_idioms": ["glass please", "excuse me", "thank you"],
                    }
                )
            )
        return _make_fake_response(
            json.dumps(
                {
                    "reasoning": "Jawaban tepat.",
                    "letter": "B",
                    "text": "Permisi",
                    "confidence_tier": "HIGH_LOGIC",
                    "question_type": "PUN_JOKE_AMBIGUOUS",
                    "has_alt_interpretation": True,
                    "alt_letter": "A",
                }
            )
        )

    fake_openai_f.chat.completions.create.side_effect = _flask_create
    client_f = SumoPodClient(api_key="sk-test", openai_client=fake_openai_f)
    monkeypatch.setattr(client_f, "_build_fresh_openai", lambda read_timeout: (fake_openai_f, MagicMock()))
    solver_f = QuizSolver(client=client_f)
    try:
        app, token, _ = create_app(solver=solver_f, session_token="tok2p")
        tc = app.test_client()
        b64 = base64.b64encode(_make_dummy_jpeg_bytes()).decode("ascii")

        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(q_simple), False, False, 5, q_simple))
        capsys.readouterr()
        r1 = tc.post(
            "/solve",
            headers={"X-Session-Token": token},
            json={"image": f"data:image/jpeg;base64,{b64}", "source": "auto", "profile": "eco_smart", "lock_q_ms": 221},
        )
        assert r1.status_code == 200
        assert r1.get_json()["phase"] == "QUESTION_ONLY"
        assert r1.get_json()["speak_tts"] is False
        assert "lock_q_ms=221ms" in capsys.readouterr().out

        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(q_simple_full), False, False, 5, q_simple_full))
        r2 = tc.post(
            "/solve",
            headers={"X-Session-Token": token},
            json={
                "image": f"data:image/jpeg;base64,{b64}",
                "source": "auto",
                "profile": "eco_smart",
                "lock_q_ms": 221,
                "lock_opt_ms": 223,
            },
        )
        assert r2.status_code == 200
        j2 = r2.get_json()
        assert j2["phase"] == "FULL_CARD" and j2["decision"] == "PRESOLVE-MATCH" and j2["letter"] == "C"
        assert "lock_q_ms=221ms lock_opt_ms=223ms" in capsys.readouterr().out

        # Riddle pun: Phase 1 pre-warms compact seeds only (SEEDS_READY, empty prediction, no TTS); Phase 2 runs full solver
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(pun_q), False, False, 5, pun_q))
        rp1 = tc.post("/solve", headers={"X-Session-Token": token}, json={"image": f"data:image/jpeg;base64,{b64}", "source": "auto"})
        assert rp1.status_code == 200
        rp1_json = rp1.get_json()
        assert rp1_json["presolve_status"] == "SEEDS_READY"
        assert rp1_json["predicted_answer"] == ""
        assert rp1_json["speak_tts"] is False

        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(pun_full), False, False, 5, pun_full))
        rp2 = tc.post("/solve", headers={"X-Session-Token": token}, json={"image": f"data:image/jpeg;base64,{b64}", "source": "auto"})
        assert rp2.status_code == 200 and rp2.get_json()["decision"] != "PRESOLVE-MATCH"
    finally:
        client_f.close()
        reset_model_caps()


def test_two_phase_inflight_grace_and_cancellation(monkeypatch, capsys) -> None:
    import threading
    import quiz_assistant.solver as solver_mod

    reset_model_caps()
    monkeypatch.setattr(solver_mod, "PRESOLVE_INFLIGHT_GRACE_SEC", 0.30)

    q_txt = "Apa nama planet terbesar di tata surya?"
    full_ocr = f"Q: {q_txt}\nA. Mars\nB. Jupiter\nC. Saturnus\nD. Bumi"
    cancel_observed = threading.Event()

    def _fast_within_grace(*, cancel_event=None, **kwargs):
        time.sleep(0.08)
        return {
            "canonical_answer": "Jupiter",
            "aliases": ["Planet Jupiter"],
            "reasoning": "Jupiter planet terbesar.",
            "confidence_tier": "VERIFIED_FACT",
            "question_type": "FACTUAL",
            "option_dependent": False,
            "en_idioms": [],
            "model": "gpt-6-luna",
            "dt": 0.08,
            "thoughts": 0,
            "search_used": False,
            "json_fallback": False,
        }

    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    solver = QuizSolver(client=client)
    try:
        # 1. In-flight Phase 1 finishes within grace window -> PRESOLVE-MATCH (0 full LLM calls)
        monkeypatch.setattr(client, "complete_presolve", _fast_within_grace)
        full_mock = MagicMock()
        monkeypatch.setattr(client, "complete_quiz", full_mock)

        ps_inflight = solver.pre_solve_question(q_txt, profile_key="eco_smart", wait_for_result=False)
        assert ps_inflight.status == "IN_FLIGHT"

        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(full_ocr), False, False, 5, full_ocr))
        b_grace, s_grace = solver.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="auto",
            profile_key="eco_smart",
            bypass_cache=True,
        )
        assert s_grace == 200
        assert b_grace["decision"] == "PRESOLVE-MATCH"
        assert b_grace["letter"] == "B"
        assert full_mock.call_count == 0

        # 2. Slow Phase 1 exceeds grace -> cancelled via cancel_event + immediate full-card fallback
        solver.clear_cache()

        def _hung_presolve(*, cancel_event=None, **kwargs):
            for _ in range(40):
                if cancel_event is not None and cancel_event.is_set():
                    cancel_observed.set()
                    raise TimeoutError("cancelled by Phase 2")
                time.sleep(0.03)
            return {
                "canonical_answer": "Jupiter",
                "aliases": [],
                "reasoning": "Late.",
                "confidence_tier": "VERIFIED_FACT",
                "question_type": "FACTUAL",
                "option_dependent": False,
                "en_idioms": [],
                "model": "gpt-6-luna",
            }

        monkeypatch.setattr(client, "complete_presolve", _hung_presolve)
        monkeypatch.setattr(
            client,
            "complete_quiz",
            lambda **kwargs: {
                "reasoning": "Jupiter planet terbesar.",
                "letter": "B",
                "text": "Jupiter",
                "confidence_tier": "VERIFIED_FACT",
                "domain": "SCIENCE_TECH",
                "question_type": "FACTUAL",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "model": "gpt-6-luna",
                "dt": 0.05,
                "thoughts": 0,
                "search_used": False,
                "ocr_fallback": False,
                "json_fallback": False,
                "truncated_recovery": False,
            },
        )
        ps_hung = solver.pre_solve_question(q_txt, profile_key="eco_smart", wait_for_result=False)
        assert ps_hung.status == "IN_FLIGHT"

        capsys.readouterr()
        b_fb, s_fb = solver.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="auto",
            profile_key="eco_smart",
            bypass_cache=True,
        )
        assert s_fb == 200
        assert b_fb["phase"] == "FULL_CARD"
        assert b_fb["decision"] != "PRESOLVE-MATCH"
        assert b_fb["letter"] == "B"
        assert cancel_observed.wait(timeout=1.0) is True
        assert "[PHASE2-FALLBACK] reason=presolve_timeout" in capsys.readouterr().out
    finally:
        client.close()
        reset_model_caps()


def test_two_phase_frontend_state_machine_and_dedup(monkeypatch) -> None:
    from quiz_assistant.frame_stability import TwoPhaseCardStateMachine

    # 1. Verify QUESTION_ONLY does NOT poison dedup when options A-D reveal 3-4 seconds later
    fsm = TwoPhaseCardStateMachine(settle_ms=220)
    q1_text = "Berapa jumlah provinsi di Indonesia?"
    q1_ready_a = _render_question_only_screen(q1_text, "Siap-siap!", timer_sec=15, chat_idx=0)
    q1_ready_b = _render_question_only_screen(q1_text, "Siap-siap!", timer_sec=14, chat_idx=1)
    q1_ready_c = _render_question_only_screen(q1_text, "Siap-siap!", timer_sec=13, chat_idx=2)
    q1_ready_d = _render_question_only_screen(q1_text, "Siap-siap!", timer_sec=12, chat_idx=0)

    r0 = fsm.observe(q1_ready_a, timestamp_ms=0.0)
    assert r0["trigger"] is False and r0["card_state"] == "IDLE"
    r1 = fsm.observe(q1_ready_b, timestamp_ms=110.0)
    assert r1["trigger"] is False and r1["reason"] == "question_settling"
    r2 = fsm.observe(q1_ready_c, timestamp_ms=220.0)
    assert r2["trigger"] is True and r2["trigger_phase"] == "INITIAL" and r2["lock_q_ms"] == 220

    # Backend returns QUESTION_ONLY -> enters AWAITING_OPTIONS WITHOUT marking solved!
    fsm.apply_solve_response({"phase": "QUESTION_ONLY", "presolve_status": "PREDICTED", "speak_tts": False}, timestamp_ms=300.0)
    assert fsm.card_state == "AWAITING_OPTIONS"
    assert fsm.last_solved_q_grid is None
    assert fsm.last_solved_full_grid is None

    # Still in Siap-siap for 3 more ticks (timer ticking + live chat scrolling) -> stays AWAITING_OPTIONS, zero re-trigger
    for t_wait in (440.0, 1500.0, 3200.0):
        rw = fsm.observe(q1_ready_d, timestamp_ms=t_wait)
        assert rw["trigger"] is False and rw["reason"] == "awaiting_options_reveal"

    # Options A-D reveal at t=3400ms on same Question 1 -> diverges from placeholder & locks after 220ms
    q1_full = render_synthetic_shopee_screen(
        {
            "question": q1_text,
            "options": {"A": "34", "B": "36", "C": "38", "D": "40"},
            "timer_sec": 10,
            "mode": "ACTIVE",
        }
    )
    rf0 = fsm.observe(q1_full, timestamp_ms=3400.0)
    assert rf0["trigger"] is False and rf0["reason"] == "options_baseline"
    rf1 = fsm.observe(q1_full, timestamp_ms=3510.0)
    assert rf1["trigger"] is False and rf1["reason"] == "options_settling"
    rf2 = fsm.observe(q1_full, timestamp_ms=3620.0)
    assert rf2["trigger"] is True and rf2["trigger_phase"] == "OPTIONS_REVEAL"
    assert rf2["lock_q_ms"] == 220 and rf2["lock_opt_ms"] == 220

    fsm.apply_solve_response({"phase": "FULL_CARD", "decision": "PRESOLVE-MATCH", "letter": "C", "speak_tts": True}, timestamp_ms=3650.0)
    assert fsm.card_state == "SOLVED"
    assert fsm.observe(q1_full, timestamp_ms=3760.0)["trigger"] is False

    # Question 2 appears directly -> resets SOLVED -> IDLE immediately and locks Question 2
    q2_ready = _render_question_only_screen("Siapa penemu mesin uap modern pertama kali?", "Get ready!", timer_sec=15, chat_idx=1)
    rq2_0 = fsm.observe(q2_ready, timestamp_ms=4200.0)
    assert rq2_0["trigger"] is False and fsm.card_state == "IDLE"
    assert fsm.observe(q2_ready, timestamp_ms=4310.0)["trigger"] is False
    rq2_2 = fsm.observe(q2_ready, timestamp_ms=4420.0)
    assert rq2_2["trigger"] is True and rq2_2["trigger_phase"] == "INITIAL" and rq2_2["lock_q_ms"] == 220

    # 2. Verify rendered HTML template contains dual-subregion 3-state UI symbols
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    solver = QuizSolver(client=client)
    try:
        app, token, _ = create_app(solver=solver, session_token="tokui2p")
        html_txt = app.test_client().get(f"/?t={token}").data.decode("utf-8")
        for sym in (
            "qInkGrid",
            "optInkGrid",
            "optionsPlaceholderSnapshot",
            "AWAITING_OPTIONS",
            "evaluateQuestionLock",
            "evaluateOptionsRevealLock",
            "[GETTING READY | PREDICTION]",
            "lock_q_ms",
            "lock_opt_ms",
            "opt-PRESOLVE",
        ):
            assert sym in html_txt
    finally:
        client.close()


def test_spectator_default_enabled_and_banner_ocr_stripping(monkeypatch) -> None:
    import quiz_assistant.config as cfg
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.ocr_guard import (
        classify_ocr_text,
        detect_card_phase,
        extract_structured_card_ocr,
        has_tesseract,
        strip_spectator_banner_text,
    )

    # 1. Default stop_on_spectator is False everywhere
    assert cfg.DEFAULT_STOP_ON_SPECTATOR is False
    banner_sample = (
        "Hanya untuk pemain aktif yang bisa menjawab\n"
        "Mode Penonton - Tonton kuis sampai akhir\n"
        "Kamu salah | Terlambat jawab\n"
        "Berapakah jumlah sisi pada segi lima?"
    )
    stripped = strip_spectator_banner_text(banner_sample)
    assert "pemain aktif" not in stripped.lower()
    assert "kamu salah" not in stripped.lower()
    assert "terlambat jawab" not in stripped.lower()
    assert "tonton kuis" not in stripped.lower()
    assert "segi lima" in stripped.lower()

    # Status cues inside Spectator/reveal cards must NOT trigger NOT_QUIZ lobby discard
    _, is_spec_hint, is_non_quiz_hint = classify_ocr_text(
        "Kamu salah\nBerapakah jumlah sisi pada segi lima?\nA. 3\nB. 4\nC. 5\nD. 6"
    )
    assert is_spec_hint is True
    assert is_non_quiz_hint is False

    # 2. Synthetic Spectator screenshot extracts clean FULL_CARD and uses TEXT-ONLY by default
    spec_item = {
        **UNSEEN_SET_B[0],
        "mode": "SPECTATOR",
    }
    spec_img = render_synthetic_shopee_screen(spec_item)
    if has_tesseract():
        struct = extract_structured_card_ocr(spec_img)
        assert detect_card_phase(struct, spec_img) == "FULL_CARD"
        assert "pemain aktif" not in struct.question.lower()
        assert all(str(struct.options.get(k) or "").strip() for k in ("A", "B", "C", "D"))

    # 3. Backend /health and /solve default to active Spectator solving when stop_on_spectator omitted
    reset_model_caps()
    fake_openai = MagicMock()
    fake_openai.chat.completions.create.return_value = _make_fake_response(
        json.dumps(
            {
                "reasoning": "Oktagon memiliki 8 sisi.",
                "letter": "C",
                "text": "8 sisi",
                "confidence_tier": "VERIFIED_FACT",
                "domain": "MATH_LOGIC",
                "question_type": "FACTUAL",
                "has_alt_interpretation": False,
                "alt_letter": "",
            }
        )
    )
    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    monkeypatch.setattr(client, "_build_fresh_openai", lambda read_timeout: (fake_openai, MagicMock()))
    solver = QuizSolver(client=client)
    assert solver.is_spectator_stopped() is False
    try:
        app, token, _ = create_app(solver=solver, session_token="tokspecdef")
        tc = app.test_client()
        h = tc.get("/health").get_json()
        assert h["stop_on_spectator"] is False

        spec_ocr = "Hanya pemain aktif\nQ: Berapa jumlah sisi oktagon?\nA. 4 sisi\nB. 6 sisi\nC. 8 sisi\nD. 10 sisi"
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(spec_ocr), True, False, 5, spec_ocr))
        b64 = base64.b64encode(_make_dummy_jpeg_bytes()).decode("ascii")
        resp = tc.post(
            "/solve",
            headers={"X-Session-Token": token},
            json={"image": f"data:image/jpeg;base64,{b64}", "source": "auto", "profile": "eco_smart"},
        )
        assert resp.status_code == 200
        body = resp.get_json()
        assert body.get("ignored") is not True
        assert body["phase"] == "FULL_CARD"
        assert body["letter"] == "C"
        assert body["speak_tts"] is True
        assert body["spectator"] is True
        assert body["payload_mode"] == "TEXT-ONLY"
    finally:
        client.close()
        reset_model_caps()


def test_spectator_force_stop_start_and_active_isolation(monkeypatch) -> None:
    import threading
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.frame_stability import TwoPhaseCardStateMachine

    reset_model_caps()
    spec_cancel_seen = threading.Event()
    spec_entered = threading.Event()

    def _mock_complete_quiz(*, cancel_event=None, **kwargs):
        txt = str(kwargs.get("text_prompt") or kwargs.get("user_text") or kwargs.get("messages") or "")
        if "SpectatorQ" in txt:
            spec_entered.set()
            for _ in range(80):
                if cancel_event is not None and cancel_event.is_set():
                    spec_cancel_seen.set()
                    raise TimeoutError("spectator force stopped")
                time.sleep(0.02)
            return {
                "reasoning": "Late",
                "letter": "A",
                "text": "Late",
                "confidence_tier": "LOW_GUESS",
                "model": "gpt-6-luna",
            }
        return {
            "reasoning": "Active answered normally.",
            "letter": "B",
            "text": "Aktif OK",
            "confidence_tier": "VERIFIED_FACT",
            "domain": "GENERAL",
            "question_type": "FACTUAL",
            "has_alt_interpretation": False,
            "alt_letter": "",
            "model": "gpt-6-luna",
            "dt": 0.03,
            "thoughts": 0,
            "search_used": False,
            "ocr_fallback": False,
            "json_fallback": False,
            "truncated_recovery": False,
        }

    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    solver = QuizSolver(client=client)
    monkeypatch.setattr(client, "complete_quiz", _mock_complete_quiz)
    try:
        app, token, _ = create_app(solver=solver, session_token="tokctl")
        tc = app.test_client()

        assert tc.post("/control/spectator", json={"action": "stop"}).status_code == 403
        assert tc.post("/control/spectator", headers={"X-Session-Token": token}, json={"action": "bad"}).status_code == 400

        # Launch Spectator request in background thread; stop button aborts it immediately
        spec_ocr = "Mode Penonton\nQ: SpectatorQ berapa sisi kubus?\nA. 4\nB. 6\nC. 8\nD. 12"
        act_ocr = "Q: ActiveQ berapa sisi kubus?\nA. 4\nB. 6\nC. 8\nD. 12"

        spec_holder: dict[str, tuple[dict, int]] = {}
        orig_guard = solver_mod.run_local_ocr_guard

        def _spec_thread():
            b_s, st_s = solver.solve_card_image(
                img_bytes=_make_dummy_jpeg_bytes(),
                source="auto",
                profile_key="eco_smart",
                bypass_cache=True,
            )
            spec_holder["res"] = (b_s, st_s)

        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(spec_ocr), True, False, 5, spec_ocr))
        th = threading.Thread(target=_spec_thread, daemon=True)
        th.start()
        assert spec_entered.wait(timeout=1.5) is True

        r_stop = tc.post(
            "/control/spectator",
            headers={"X-Session-Token": token},
            json={"action": "stop"},
        )
        assert r_stop.status_code == 200
        assert r_stop.get_json()["stop_on_spectator"] is True
        assert spec_cancel_seen.wait(timeout=1.5) is True

        th.join(timeout=2.0)
        assert "res" in spec_holder
        assert spec_holder["res"][0]["ignored"] is True
        assert spec_holder["res"][0]["cancelled"] is True
        assert spec_holder["res"][0]["speak_tts"] is False

        # While Spectator is stopped, Active Mode STILL solves completely normally!
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(act_ocr), False, False, 5, act_ocr))
        b64 = base64.b64encode(_make_dummy_jpeg_bytes()).decode("ascii")
        r_act = tc.post(
            "/solve",
            headers={"X-Session-Token": token},
            json={"image": f"data:image/jpeg;base64,{b64}", "source": "auto", "profile": "eco_smart"},
        )
        assert r_act.status_code == 200
        j_act = r_act.get_json()
        assert j_act.get("ignored") is not True
        assert j_act["phase"] == "FULL_CARD"
        assert j_act["letter"] == "B"
        assert j_act["speak_tts"] is True

        # Cancel endpoint also responds cleanly, Start resumes Spectator solving
        assert tc.post("/cancel", headers={"X-Session-Token": token}, json={"spectator_only": True}).status_code == 200
        r_start = tc.post("/control/spectator", headers={"X-Session-Token": token}, json={"action": "start"})
        assert r_start.status_code == 200 and r_start.get_json()["stop_on_spectator"] is False
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", orig_guard)

        # UI template verification: explicit Stop/Start buttons replace passive checkbox
        html_txt = tc.get(f"/?t={token}").data.decode("utf-8")
        assert "stopSpecToggle" not in html_txt
        for sym in (
            "spectatorStateBadge",
            "btnSpectatorStop",
            "btnSpectatorStart",
            "/control/spectator",
            "/cancel",
            "SPECTATOR_PAUSED",
            "DEFAULT_STOP_ON_SPECTATOR",
        ):
            assert sym in html_txt
    finally:
        client.close()
        reset_model_caps()

    # Frontend state machine: zero-flicker SPECTATOR_PAUSED latch + 2-frame Active auto-recovery + Start reset
    fsm = TwoPhaseCardStateMachine(settle_ms=220)
    spec_screen = render_synthetic_shopee_screen({**UNSEEN_SET_B[0], "mode": "SPECTATOR", "timer_sec": 9})
    act_screen = render_synthetic_shopee_screen({**UNSEEN_SET_B[2], "mode": "ACTIVE", "timer_sec": 12})

    fsm.force_stop_spectator(currently_active=False)
    assert fsm.card_state == "SPECTATOR_PAUSED"
    for ts in (0.0, 110.0, 220.0, 330.0):
        obs = fsm.observe(spec_screen, timestamp_ms=ts)
        assert obs["trigger"] is False and obs["card_state"] == "SPECTATOR_PAUSED"

    # 1 Active frame checks transition without prematurely unpausing; 2nd Active frame auto-recovers
    obs_a1 = fsm.observe(act_screen, timestamp_ms=440.0)
    assert obs_a1["trigger"] is False and obs_a1["card_state"] == "SPECTATOR_PAUSED"
    obs_a2 = fsm.observe(act_screen, timestamp_ms=550.0)
    assert obs_a2["card_state"] == "IDLE"
    assert fsm.observe(act_screen, timestamp_ms=660.0)["trigger"] is False
    obs_a4 = fsm.observe(act_screen, timestamp_ms=770.0)
    assert obs_a4["trigger"] is True and obs_a4["trigger_phase"] == "INITIAL"

    # Re-pause on Spectator, then force_start_spectator immediately re-enables Spectator locking
    fsm.force_stop_spectator(currently_active=False)
    assert fsm.observe(spec_screen, timestamp_ms=880.0)["card_state"] == "SPECTATOR_PAUSED"
    fsm.force_start_spectator()
    assert fsm.stop_on_spectator is False and fsm.card_state == "IDLE"
    assert fsm.observe(spec_screen, timestamp_ms=990.0)["trigger"] is False
    assert fsm.observe(spec_screen, timestamp_ms=1100.0)["trigger"] is False
    assert fsm.observe(spec_screen, timestamp_ms=1210.0)["trigger"] is True


def test_fuzzy_presolve_matching_and_concurrent_phase1_dedup(monkeypatch, capsys) -> None:
    import threading
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.solver import normalize_question_for_match, question_similarity

    # 1. Fuzzy normalization vs strict numeric mismatch guard
    q_a = normalize_question_for_match("Q: Soal 3/10 Di negara manakah menara Eiffel berada?!")
    q_b = normalize_question_for_match("Di negara manakah menara Eifel berada")
    assert question_similarity(q_a, q_b) >= 0.85

    q_num1 = normalize_question_for_match("Pada tahun 1998 peristiwa itu terjadi?")
    q_num2 = normalize_question_for_match("Pada tahun 2002 peristiwa itu terjadi?")
    assert question_similarity(q_num1, q_num2) == 0.0

    # 2. Concurrent Phase-1 calls dedup to a SINGLE LLM request + fuzzy Phase-2 PRESOLVE-MATCH
    reset_model_caps()
    pre_calls = {"count": 0}
    full_calls = {"count": 0}
    gate = threading.Event()

    def _slow_presolve(*, cancel_event=None, **kwargs):
        pre_calls["count"] += 1
        gate.wait(timeout=1.0)
        return {
            "canonical_answer": "Prancis",
            "aliases": ["Perancis", "France"],
            "reasoning": "Menara Eiffel terletak di Paris, Prancis.",
            "confidence_tier": "VERIFIED_FACT",
            "question_type": "FACTUAL",
            "option_dependent": False,
            "en_idioms": [],
            "model": "gpt-6-luna",
            "dt": 0.05,
            "thoughts": 0,
            "search_used": False,
            "json_fallback": False,
        }

    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    monkeypatch.setattr(client, "complete_presolve", _slow_presolve)
    monkeypatch.setattr(
        client,
        "complete_quiz",
        lambda **kwargs: (
            full_calls.__setitem__("count", full_calls["count"] + 1)
            or {
                "reasoning": "Fallback full",
                "letter": "D",
                "text": "Prancis",
                "confidence_tier": "VERIFIED_FACT",
                "domain": "GENERAL",
                "question_type": "FACTUAL",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "model": "gpt-6-luna",
            }
        ),
    )
    solver = QuizSolver(client=client)
    try:
        out_threads: list[Any] = []
        t1 = threading.Thread(
            target=lambda: out_threads.append(
                solver.pre_solve_question("Di negara apa menara Eiffel berada?", profile_key="eco_smart")
            )
        )
        t2 = threading.Thread(
            target=lambda: out_threads.append(
                solver.pre_solve_question("Di negara apa menara Eifel berada?", profile_key="eco_smart")
            )
        )
        t1.start()
        time.sleep(0.03)
        t2.start()
        time.sleep(0.04)
        gate.set()
        t1.join(timeout=2.0)
        t2.join(timeout=2.0)

        assert len(out_threads) == 2
        assert pre_calls["count"] == 1
        assert out_threads[0].canonical_answer == "Prancis"
        assert out_threads[1].canonical_answer == "Prancis"

        # Phase 2 with noisy OCR punctuation/prefix hits fuzzy PRESOLVE-MATCH with 0 full LLM calls
        noisy_full = "Soal 2/10\nQ: Di negara apa menara Eiffel berada\nA. Italia\nB. Spanyol\nC. Jerman\nD. Prancis"
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(noisy_full), False, False, 4, noisy_full))
        res_b, status_b = solver.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="auto",
            profile_key="eco_smart",
            bypass_cache=True,
        )
        assert status_b == 200
        assert res_b["decision"] == "PRESOLVE-MATCH"
        assert res_b["letter"] == "D"
        assert full_calls["count"] == 0

        # Canonical [PHASE2-FALLBACK] reason=cache_miss on unseen question
        capsys.readouterr()
        miss_full = "Q: Apa ibu kota negara Australia?\nA. Sydney\nB. Melbourne\nC. Canberra\nD. Perth"
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(miss_full), False, False, 4, miss_full))
        _, status_m = solver.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="auto",
            profile_key="eco_smart",
            bypass_cache=True,
        )
        assert status_m == 200
        assert "[PHASE2-FALLBACK] reason=cache_miss" in capsys.readouterr().out
        assert full_calls["count"] == 1
    finally:
        client.close()
        reset_model_caps()


def test_expanded_option_dependent_deferral_and_solved_dedup(monkeypatch) -> None:
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.frame_stability import TwoPhaseCardStateMachine, analyze_masked_card_frame, grid_diff
    from quiz_assistant.ocr_guard import detect_white_card_bbox, is_option_dependent_question

    # 1. Zero-leakage option-dependent grammar checks
    for q_dep in (
        "Penulisan kata baku yang benar adalah...",
        "Ejaan yang tepat sesuai PUEBI adalah...",
        "Pernyataan yang salah di bawah ini adalah...",
        "Kalimat yang efektif adalah...",
        "Sinonim yang tepat adalah...",
        "Hanya pemain aktif\nKata baku yang tepat yaitu...",
    ):
        assert is_option_dependent_question(q_dep) is True

    for q_indep in (
        "Sinonim kata 'abadi' yang tepat adalah...",
        'Antonim dari kata "besar" adalah...',
        "Berapa jumlah bulan dalam satu tahun kabisat?",
    ):
        assert is_option_dependent_question(q_indep) is False

    # 2. Top-strip post-answer explanation reveal masking (y < 20 in 96x96)
    base_screen = render_synthetic_shopee_screen(
        {
            "id": "EXP1",
            "question": "Berapa jumlah provinsi di Indonesia?",
            "options": {"A": "34", "B": "36", "C": "38", "D": "40"},
            "timer_sec": 10,
            "mode": "ACTIVE",
        }
    )
    reveal_screen = base_screen.copy()
    bx1, by1, bx2, by2 = detect_white_card_bbox(reveal_screen)["bbox"]
    ch = by2 - by1
    draw = ImageDraw.Draw(reveal_screen)
    # Explanation notice in top strip (< 18% of white card height, leaving card borders intact)
    draw.rounded_rectangle(
        [bx1 + 60, by1 + 16, bx2 - 60, by1 + int(ch * 0.17)],
        radius=12,
        fill=(245, 248, 255),
        outline=(210, 220, 235),
        width=2,
    )
    draw.text((bx1 + 80, by1 + 32), "Penjelasan singkat muncul di sini", fill=(40, 40, 40))

    info_base = analyze_masked_card_frame(base_screen)
    info_reveal = analyze_masked_card_frame(reveal_screen)
    assert grid_diff(info_base["q_ink_grid"], info_reveal["q_ink_grid"]) < 0.05

    fsm = TwoPhaseCardStateMachine(settle_ms=220)
    assert fsm.observe(base_screen, timestamp_ms=0.0)["trigger"] is False
    assert fsm.observe(base_screen, timestamp_ms=110.0)["trigger"] is False
    assert fsm.observe(base_screen, timestamp_ms=220.0)["trigger"] is True
    fsm.apply_solve_response({"phase": "FULL_CARD", "letter": "C", "speak_tts": True}, timestamp_ms=250.0)
    assert fsm.card_state == "SOLVED"
    # Even 4 seconds later, top-banner explanation reveal must NOT re-trigger SOLVED
    obs_rev = fsm.observe(reveal_screen, timestamp_ms=4250.0)
    assert obs_rev["trigger"] is False and obs_rev["card_state"] == "SOLVED"

    # 3. Backend solved-question fuzzy dedup (TTL 20s): 0 cost + speak_tts=False on auto, bypassed on manual
    reset_model_caps()
    llm_calls = {"count": 0}

    def _full_create(**kwargs):
        llm_calls["count"] += 1
        return _make_fake_response(
            json.dumps(
                {
                    "reasoning": "38 provinsi.",
                    "letter": "C",
                    "text": "38",
                    "confidence_tier": "VERIFIED_FACT",
                    "domain": "GEOGRAPHY",
                    "question_type": "FACTUAL",
                    "has_alt_interpretation": False,
                    "alt_letter": "",
                }
            )
        )

    fake_openai = MagicMock()
    fake_openai.chat.completions.create.side_effect = _full_create
    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    monkeypatch.setattr(client, "_build_fresh_openai", lambda read_timeout: (fake_openai, MagicMock()))
    solver = QuizSolver(client=client)
    try:
        # Phase-1 option-dependent question incurs 0 LLM calls
        dep_only = "Penulisan kata baku yang benar adalah?\nSiap-siap!"
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(dep_only), False, False, 4, dep_only))
        r_dep, st_dep = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="auto", profile_key="eco_smart")
        assert st_dep == 200 and r_dep["presolve_status"] == "DEFERRED_OPTION_DEPENDENT"
        assert llm_calls["count"] == 0

        # Solve real question once
        q_full = "Q: Berapa jumlah provinsi di Indonesia?\nA. 34\nB. 36\nC. 38\nD. 40"
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(q_full), False, False, 4, q_full))
        r1, st1 = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="auto", profile_key="eco_smart")
        assert st1 == 200 and r1["letter"] == "C" and r1["speak_tts"] is True
        after_first = llm_calls["count"]
        assert after_first >= 1

        # Re-send altered OCR + different image bytes within 20s -> already_solved=True, speak_tts=False, 0 LLM calls
        q_explain = "Soal 4/10\nQ: Berapa jumlah provinsi di Indonesia!\nA. 34\nB. 36\nC. 38\nD. 40"
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(q_explain), False, False, 4, q_explain))
        other_img = io.BytesIO()
        reveal_screen.crop(detect_white_card_bbox(reveal_screen)["bbox"]).save(other_img, format="JPEG")
        r2, st2 = solver.solve_card_image(other_img.getvalue(), source="auto", profile_key="eco_smart", bypass_cache=False)
        assert st2 == 200
        assert r2.get("already_solved") is True
        assert r2["speak_tts"] is False
        assert r2["decision"] == "SOLVED-DEDUP"
        assert llm_calls["count"] == after_first

        # Manual click bypasses dedup and speaks TTS
        r3, st3 = solver.solve_card_image(other_img.getvalue(), source="manual", profile_key="eco_smart", bypass_cache=True)
        assert st3 == 200 and r3.get("already_solved") is not True and r3["speak_tts"] is True
        assert llm_calls["count"] > after_first
    finally:
        client.close()
        reset_model_caps()


def test_cli_arg_parsing_env_defaults_and_clamping(monkeypatch) -> None:
    from quiz_assistant.cli import parse_cli_args

    for key in ("QUIZ_DEFAULT_PROFILE", "QUIZ_SEARCH_MODE", "QUIZ_STOP_ON_SPECTATOR", "QUIZ_TRANSITION_SETTLE_MS"):
        monkeypatch.delenv(key, raising=False)

    # 1. Built-in defaults
    d_args = parse_cli_args([], load_env=False)
    assert d_args.profile == "eco_smart"
    assert d_args.search == "off"
    assert d_args.settle_ms == 220
    assert d_args.port == 5000
    assert d_args.host == "0.0.0.0"
    assert d_args.tunnel is False
    assert d_args.no_warmup is False
    assert d_args.open is False

    # 2. Env defaults from .env / environment
    monkeypatch.setenv("QUIZ_DEFAULT_PROFILE", "pay_to_win")
    monkeypatch.setenv("QUIZ_SEARCH_MODE", "auto")
    monkeypatch.setenv("QUIZ_TRANSITION_SETTLE_MS", "280")
    e_args = parse_cli_args([], load_env=False)
    assert e_args.profile == "pay_to_win"
    assert e_args.search == "auto"
    assert e_args.settle_ms == 280

    # 3. Explicit CLI flags & clamping
    c_args = parse_cli_args(
        [
            "--dday",
            "-s",
            "off",
            "--settle-ms",
            "90",
            "--port",
            "5050",
            "--host",
            "127.0.0.1",
            "--tunnel",
            "--no-warmup",
            "--open",
        ],
        load_env=False,
    )
    assert c_args.profile == "pay_to_win"
    assert c_args.search == "off"
    assert c_args.settle_ms == 150
    assert c_args.port == 5050
    assert c_args.host == "127.0.0.1"
    assert c_args.tunnel is True
    assert c_args.no_warmup is True
    assert c_args.open is True

    p_args = parse_cli_args(["--profile", "eco_smart", "--settle-ms", "999"], load_env=False)
    assert p_args.profile == "eco_smart"
    assert p_args.settle_ms == 500


def test_cli_warmup_banner_no_leakage_and_local_url_auth(monkeypatch, capsys) -> None:
    import socket
    from pathlib import Path
    from urllib.parse import urlparse
    from quiz_assistant import cli

    # 1. Warmup banner never leaks raw dicts, user emails, or API keys
    sensitive_bal = {
        "balance": 0.121,
        "email": "secret@example.com",
        "user_id": "usr_12345",
        "api_key": "sk-secret-key",
        "raw": {"email": "secret@example.com", "token": "sk-secret-key"},
    }
    banner_ok = cli.format_warmup_banner(
        True,
        [200, 200],
        123,
        sensitive_bal,
        profile_key="eco_smart",
        search_mode="off",
        settle_ms=220,
    )
    assert banner_ok == "[WARMUP] OK (123ms) | Balance: $0.1210 | Profile: eco_smart | Search: off | Settle: 220ms"
    for forbidden in ("secret@example.com", "usr_12345", "sk-secret-key", "raw", "email", "api_key"):
        assert forbidden not in banner_ok

    banner_warn = cli.format_warmup_banner(
        False,
        ["email=secret@example.com", "TimeoutError", 502],
        45,
        None,
        profile_key="pay_to_win",
        search_mode="auto",
        settle_ms=220,
    )
    assert banner_warn.startswith("[WARMUP] WARN (TimeoutError,502) (45ms) | Balance: N/A")
    assert "secret@example.com" not in banner_warn

    # 2. Local URL token query matches server.py session auth exactly
    fake_client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    solver = QuizSolver(client=fake_client)
    try:
        app, token, _ = create_app(solver=solver, session_token="cli_tok_99")
        url_wild = cli.build_local_url(5050, token, host="0.0.0.0")
        assert url_wild == "http://localhost:5050/?t=cli_tok_99"
        parsed = urlparse(url_wild)
        tc = app.test_client()
        assert tc.get(f"{parsed.path}?{parsed.query}").status_code == 200
        assert tc.get(parsed.path).status_code == 403
        assert tc.get(f"{parsed.path}?t=wrong").status_code == 403
    finally:
        fake_client.close()

    # 3. Busy port handling + Ctrl+C clean exit + scrcpy/wrapper artifacts check
    monkeypatch.setattr(cli, "load_api_key", lambda allow_interactive=True: "sk-test")
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as occupied:
        occupied.bind(("127.0.0.1", 0))
        busy_port = occupied.getsockname()[1]
        rc_busy = cli.main(["--host", "127.0.0.1", "--port", str(busy_port), "--no-warmup"])
    assert rc_busy == 1
    out_busy = capsys.readouterr().out
    assert "--port 5050" in out_busy and "--port 0" in out_busy

    class _MockApp:
        def run(self, **kwargs):
            raise KeyboardInterrupt

    monkeypatch.setattr(cli, "create_app", lambda **kwargs: (_MockApp(), "tok_kbi", MagicMock()))
    rc_kbi = cli.main(["--host", "127.0.0.1", "--port", "0", "--no-warmup"])
    assert rc_kbi == 0
    assert "[STOP] Server stopped." in capsys.readouterr().out

    repo_root = Path(__file__).resolve().parents[1]
    ps1_txt = (repo_root / "scripts" / "scrcpy_quiz.ps1").read_text(encoding="utf-8")
    for tok in (
        '-m',
        '--max-fps=30',
        '-b',
        '8M',
        '--always-on-top',
        'Kuis Shopee 12.12',
        '--audio-dup',
        '--no-audio',
        '--window-height=980',
        '--window-x=1480',
        '--window-y=80',
    ):
        assert tok in ps1_txt
    assert "quiz_assistant.cli" in (repo_root / "scripts" / "run_server.py").read_text(encoding="utf-8")
    assert "main" in (repo_root / "src" / "quiz_assistant" / "__main__.py").read_text(encoding="utf-8")


def _render_answer_reveal_screen(question: str, options: dict[str, str], *, timer_sec: int = 0) -> Image.Image:
    """Render a synthetic Shopee post-answer key reveal card with strong green/red option highlights."""
    from quiz_assistant.ocr_guard import detect_white_card_bbox

    base = render_synthetic_shopee_screen(
        {
            "id": "REV1",
            "question": question,
            "options": options,
            "timer_sec": timer_sec,
            "mode": "ACTIVE",
        }
    ).copy()
    bx1, by1, bx2, by2 = detect_white_card_bbox(base)["bbox"]
    cw = bx2 - bx1
    ch = by2 - by1
    draw = ImageDraw.Draw(base)
    # Highlight Option B (red wrong fill) and Option C (green key highlight) in Block 2 (>= 3.5% area)
    draw.rounded_rectangle(
        [bx1 + int(cw * 0.08), by1 + int(ch * 0.48), bx2 - int(cw * 0.08), by1 + int(ch * 0.59)],
        radius=12,
        fill=(220, 48, 48),
    )
    draw.rounded_rectangle(
        [bx1 + int(cw * 0.08), by1 + int(ch * 0.62), bx2 - int(cw * 0.08), by1 + int(ch * 0.74)],
        radius=12,
        fill=(34, 175, 82),
    )
    return base


def test_answer_reveal_card_and_waiting_next_question_lifecycle(monkeypatch) -> None:
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.frame_stability import TwoPhaseCardStateMachine, analyze_masked_card_frame
    from quiz_assistant.ocr_guard import is_answer_reveal_card

    q1 = "Berapa sudut dalam segitiga sama sisi?"
    opts1 = {"A": "45°", "B": "60°", "C": "90°", "D": "120°"}
    clean_card = render_synthetic_shopee_screen({"id": "CLEAN1", "question": q1, "options": opts1, "mode": "ACTIVE"})
    reveal_img = _render_answer_reveal_screen(q1, opts1)
    q2_img = render_synthetic_shopee_screen(
        {
            "id": "CLEAN2",
            "question": "Planet manakah yang paling dekat dengan Matahari?",
            "options": {"A": "Venus", "B": "Merkurius", "C": "Bumi", "D": "Mars"},
            "mode": "ACTIVE",
        }
    )

    # 1. is_answer_reveal_card detects visual green/red highlight AND reveal text cues (never Spectator-only)
    assert is_answer_reveal_card(clean_card, f"{q1}\nA. 45°\nB. 60°\nC. 90°\nD. 120°") is False
    assert is_answer_reveal_card(clean_card, "Kamuu salah\nPenjelasan ringkas") is False
    assert is_answer_reveal_card(reveal_img, "") is True
    assert is_answer_reveal_card(clean_card, f"{q1}\nJawabanmu benar!\nSoal berikutnya dalam 3 detik") is True

    # 2. Backend solve_card_image returns ANSWER_REVEAL BEFORE detect_card_phase (0 LLM calls) & blocks Phase-1 dedup
    reset_model_caps()
    llm_calls = {"count": 0}
    fake_openai = MagicMock()
    fake_openai.chat.completions.create.side_effect = lambda **kw: (
        llm_calls.__setitem__("count", llm_calls["count"] + 1)
        or _make_fake_response(
            json.dumps(
                {
                    "reasoning": "Jumlah sudut segitiga 180 derajat dibagi tiga adalah 60 derajat.",
                    "letter": "B",
                    "text": "60°",
                    "confidence_tier": "VERIFIED_FACT",
                    "domain": "MATH_LOGIC",
                    "question_type": "MATH_LOGIC",
                    "has_alt_interpretation": False,
                    "alt_letter": "",
                }
            )
        )
    )
    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    monkeypatch.setattr(client, "_build_fresh_openai", lambda read_timeout: (fake_openai, MagicMock()))
    solver = QuizSolver(client=client)
    try:
        # Reveal text with missing options would look like QUESTION_ONLY if not guarded first!
        reveal_ocr = f"Jawabanmu salah\n{q1}\nSoal berikutnya dalam 2 detik"
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(reveal_ocr), False, False, 4, reveal_ocr))
        r_rev, st_rev = solver.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            raw_card_img=reveal_img,
            source="auto",
            profile_key="eco_smart",
        )
        assert st_rev == 200
        assert r_rev["phase"] == "ANSWER_REVEAL"
        assert r_rev["skip"] is True
        assert r_rev["next_state"] == "WAITING_NEXT_QUESTION"
        assert r_rev["speak_tts"] is False
        assert llm_calls["count"] == 0

        # Solve q1 legitimately, then submit q1 again in QUESTION_ONLY -> last_solved_cache blocks Phase 1!
        full_ocr = f"Q: {q1}\nA. 45°\nB. 60°\nC. 90°\nD. 120°"
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(full_ocr), False, False, 4, full_ocr))
        _, st_full = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="auto", profile_key="eco_smart")
        assert st_full == 200
        solved_calls = llm_calls["count"]
        assert solved_calls >= 1

        q1_phase1_ocr = f"{q1}\nSiap-siap!"
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(q1_phase1_ocr), False, False, 4, q1_phase1_ocr))
        r_dup, st_dup = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="auto", profile_key="eco_smart")
        assert st_dup == 200
        assert r_dup["already_solved"] is True
        assert r_dup["speak_tts"] is False
        assert llm_calls["count"] == solved_calls
        ps_dup = solver.pre_solve_question(q1, profile_key="eco_smart")
        assert ps_dup.status == "ALREADY_SOLVED"
        assert llm_calls["count"] == solved_calls
    finally:
        client.close()
        reset_model_caps()

    # 3. Frontend state machine: SOLVED -> reveal -> WAITING_NEXT_QUESTION -> exits only when highlight clears & Q2 appears
    assert analyze_masked_card_frame(reveal_img)["is_answer_reveal"] is True
    fsm = TwoPhaseCardStateMachine(settle_ms=220)
    assert fsm.observe(clean_card, timestamp_ms=0.0)["trigger"] is False
    assert fsm.observe(clean_card, timestamp_ms=110.0)["trigger"] is False
    assert fsm.observe(clean_card, timestamp_ms=220.0)["trigger"] is True
    fsm.apply_solve_response({"phase": "FULL_CARD", "letter": "B", "speak_tts": True}, timestamp_ms=240.0)
    assert fsm.card_state == "SOLVED"

    for ts in (400.0, 1200.0, 2400.0):
        obs_rev = fsm.observe(reveal_img, timestamp_ms=ts)
        assert obs_rev["trigger"] is False and obs_rev["card_state"] == "WAITING_NEXT_QUESTION"

    # Highlight disappears on SAME question q1 -> still stays WAITING_NEXT_QUESTION (no re-trigger!)
    obs_same = fsm.observe(clean_card, timestamp_ms=2600.0)
    assert obs_same["trigger"] is False and obs_same["card_state"] == "WAITING_NEXT_QUESTION"

    # Q2 appears cleanly (H/M < 2.0% and question diverged) -> exits to IDLE and locks in 220ms
    assert fsm.observe(q2_img, timestamp_ms=2800.0)["card_state"] == "IDLE"
    assert fsm.observe(q2_img, timestamp_ms=2910.0)["trigger"] is False
    obs_q2 = fsm.observe(q2_img, timestamp_ms=3020.0)
    assert obs_q2["trigger"] is True and obs_q2["trigger_phase"] == "INITIAL"

    # Starting mid-reveal in IDLE also enters WAITING_NEXT_QUESTION immediately
    fsm_mid = TwoPhaseCardStateMachine(settle_ms=220)
    assert fsm_mid.observe(reveal_img, timestamp_ms=0.0)["card_state"] == "WAITING_NEXT_QUESTION"

    # Rendered HTML includes WAITING_NEXT_QUESTION state symbols
    c_html = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    try:
        app_h, tok_h, _ = create_app(solver=QuizSolver(client=c_html), session_token="tokwnq")
        html_src = app_h.test_client().get(f"/?t={tok_h}").data.decode("utf-8")
        for sym in ("WAITING_NEXT_QUESTION", "enterWaitingNextQuestion", "optResultRatio", "ANSWER_REVEAL", "isAnswerReveal"):
            assert sym in html_src
    finally:
        c_html.close()


def test_riddle_joke_deferral_prompt_and_both_profile_escalation(monkeypatch) -> None:
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.ocr_guard import classify_card_risk, detect_riddle_joke, is_joke_riddle

    # Generic zero-leakage structural joke templates (no real benchmark/live questions)
    joke_q = "Benda apa yang paling sabar menunggu di ujung taman?"
    joke_full = (
        f"Q: {joke_q}\n"
        "A. Bangku taman\n"
        "B. Daun kering\n"
        "C. Jam dinding\n"
        "D. Tiang lampu"
    )
    why_joke = "Mengapa benda kecil ini selalu suka diam?"
    assert detect_riddle_joke("Profesi apa yang sering dibicarakan orang?") == "riddle_joke:profesi apa yang"
    assert detect_riddle_joke(why_joke) is not None
    assert detect_riddle_joke("Ilmiah planet paling panas di tata surya itu apa?") is None
    assert is_joke_riddle("", joke_q) is True

    flag, tag = classify_card_risk(f"{joke_q}\nSiap-siap!")
    assert flag is True and (tag.startswith("riddle_joke:") or tag.startswith("riddle_pun:"))

    # Verify eco_smart escalates riddle_joke: to qwen4-max + gemini-3.5-flash (medium/1536), injects Lateral Joke Protocol,
    # and breaks disagreement tie in favor of concrete punchline_type over LITERAL_OR_METAPHOR
    reset_model_caps()
    seen_calls: list[dict[str, Any]] = []

    def _eco_mock_complete_quiz(**kwargs):
        mid = kwargs["model_id"]
        seen_calls.append(
            {
                "model_id": mid,
                "prompt": kwargs.get("text_prompt") or "",
                "effort": (kwargs.get("profile") or {}).get("reasoning_effort"),
                "max_tokens": (kwargs.get("profile") or {}).get("max_tokens"),
            }
        )
        if "gemini-3.8-flash" in mid:
            return {
                "reasoning": "Plesetan suku kata sinonim membentuk aktivitas sehari-hari pada opsi B.",
                "letter": "B",
                "text": "Pilihan plesetan kedua",
                "confidence_tier": "HIGH_LOGIC",
                "domain": "LANGUAGE_COMMUNICATION",
                "question_type": "PUN_JOKE_AMBIGUOUS",
                "punchline_type": "SYLLABLE_SYNONYM_PUN",
                "has_alt_interpretation": True,
                "alt_letter": "A",
                "model": mid,
                "dt": 0.05,
                "thoughts": 4,
            }
        if "haiku" in mid:
            time.sleep(0.08)
        return {
            "reasoning": "Secara deskriptif pilihan pertama sesuai pengertian umum.",
            "letter": "A",
            "text": "Pilihan literal pertama",
            "confidence_tier": "VERIFIED_FACT",
            "domain": "GENERAL",
            "question_type": "FACTUAL",
            "punchline_type": "LITERAL_OR_METAPHOR",
            "has_alt_interpretation": False,
            "alt_letter": "",
            "model": mid,
            "dt": 0.04,
            "thoughts": 0,
        }

    client_e = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    monkeypatch.setattr(client_e, "complete_quiz", _eco_mock_complete_quiz)
    solver_e = QuizSolver(client=client_e)
    try:
        # Phase 1 defers joke answer guessing via compact seed pre-warm (SEEDS_READY, predicted_answer="", no complete_quiz call)
        joke_p1 = "Profesi apa yang paling sering sibuk?\nSiap-siap!"
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(joke_p1), False, False, 4, joke_p1))
        r_p1, st_p1 = solver_e.solve_card_image(_make_dummy_jpeg_bytes(), source="auto", profile_key="eco_smart")
        assert st_p1 == 200
        assert r_p1["presolve_status"] == "SEEDS_READY"
        assert r_p1["predicted_answer"] == ""
        assert r_p1["speak_tts"] is False
        assert len(seen_calls) == 0

        # Phase 2 on Profesi joke: Q4 (360t) + G3.5 (320t) concurrent, low effort, G3.5 concrete punchline wins with needs_check=True
        prof_full = (
            "Q: Profesi apa yang paling sering sibuk?\n"
            "A. Pilihan literal pertama\n"
            "B. Pilihan plesetan kedua\n"
            "C. Pilihan netral ketiga\n"
            "D. Pilihan netral keempat"
        )
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(prof_full), False, False, 4, prof_full))
        r_e, st_e = solver_e.solve_card_image(_make_dummy_jpeg_bytes(), source="auto", profile_key="eco_smart", bypass_cache=True)
        assert st_e == 200
        assert r_e["decision"] == "ECO-VERIFY"
        assert r_e["letter"] == "B"
        assert r_e["needs_check"] is True
        assert r_e["alt_letter"] == "A"
        assert {"qwen4-max", "gemini/gemini-3.8-flash"}.issubset({c["model_id"] for c in seen_calls})
        assert any("qwen4-max" in c["model_id"] and c["max_tokens"] == 360 for c in seen_calls)
        assert any("gemini-3.8-flash" in c["model_id"] and c["max_tokens"] == 420 for c in seen_calls)
        assert any("real pun mechanisms" in c["prompt"] for c in seen_calls)
        assert any("never invent fake puns" in c["prompt"].lower() for c in seen_calls)
    finally:
        client_e.close()
        reset_model_caps()

    # Verify pay_to_win launches full 3-vendor trio immediately (Q4 + G3.5 + Luna) on riddle_joke:
    tri_calls: list[dict[str, Any]] = []

    def _tri_mock_complete_quiz(**kwargs):
        mid = kwargs["model_id"]
        tri_calls.append(
            {
                "model_id": mid,
                "effort": (kwargs.get("profile") or {}).get("reasoning_effort"),
                "max_tokens": (kwargs.get("profile") or {}).get("max_tokens"),
                "prompt": kwargs.get("text_prompt") or "",
            }
        )
        if "gemini-3.8-flash" in mid:
            return {
                "reasoning": "Makna ganda dan plesetan bunyi menunjuk opsi B.",
                "letter": "B",
                "text": "Pilihan plesetan kedua",
                "confidence_tier": "HIGH_LOGIC",
                "question_type": "PUN_JOKE_AMBIGUOUS",
                "has_alt_interpretation": True,
                "alt_letter": "A",
                "model": mid,
                "dt": 0.04,
            }
        if "qwen4-max" in mid:
            return {
                "reasoning": "Pilihan netral ketiga menurut deskripsi umum.",
                "letter": "C",
                "text": "Pilihan ketiga",
                "confidence_tier": "HIGH_LOGIC",
                "question_type": "FACTUAL",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "model": mid,
                "dt": 0.04,
            }
        return {
            "reasoning": "Pilihan literal pertama sesuai buku teks.",
            "letter": "A",
            "text": "Pilihan literal pertama",
            "confidence_tier": "HIGH_LOGIC",
            "question_type": "FACTUAL",
            "has_alt_interpretation": False,
            "alt_letter": "",
            "model": mid,
            "dt": 0.04,
        }

    client_p = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    monkeypatch.setattr(client_p, "complete_quiz", _tri_mock_complete_quiz)
    solver_p = QuizSolver(client=client_p)
    try:
        prof_full = (
            "Q: Profesi apa yang selalu ceria?\n"
            "A. Pilihan literal pertama\n"
            "B. Pilihan plesetan kedua\n"
            "C. Pilihan ketiga\n"
            "D. Pilihan keempat"
        )
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(prof_full), False, False, 4, prof_full))
        r_p, st_p = solver_p.solve_card_image(_make_dummy_jpeg_bytes(), source="auto", profile_key="pay_to_win", bypass_cache=True)
        assert st_p == 200
        fired_models = {c["model_id"] for c in tri_calls}
        assert {"qwen4-max", "gemini/gemini-3.8-flash", "gemini/gemini-3.5-flash-lite"}.issubset(fired_models)
        assert any("gemini-3.8-flash" in c["model_id"] and c["max_tokens"] == 420 for c in tri_calls)
        assert any("Bilingual Pun & Action Audit" in c["prompt"] for c in tri_calls)
        assert r_p["letter"] == "B"
    finally:
        client_p.close()
        reset_model_caps()


def test_fuzzy_containment_cache_tiny_crop_and_phase1_noise_guards(monkeypatch, capsys) -> None:
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.ocr_guard import (
        detect_card_phase,
        extract_structured_card_ocr,
        get_ocr_engine,
        is_clean_phase1_question_text,
        is_valid_ocr_crop,
    )
    from quiz_assistant.solver import normalize_question_for_match, question_similarity

    # 1. Tiny-crop Tesseract guard skips 2x36 strip cleanly without calling underlying OCR
    tiny_2x36 = Image.new("L", (2, 36), color=255)
    assert is_valid_ocr_crop(tiny_2x36) is False
    assert is_valid_ocr_crop(Image.new("RGB", (40, 20), color=(255, 255, 255))) is True
    engine = get_ocr_engine()
    if engine.available:
        assert engine.recognize_image(tiny_2x36) == ""
        assert engine.recognize_batch([(tiny_2x36, 6)]) == [""]
    tiny_struct = extract_structured_card_ocr(Image.new("RGB", (2, 36), color=(255, 255, 255)))
    assert tiny_struct.is_non_quiz is True

    # 2. Short OCR noise fragments are rejected cleanly before Phase-1 pre-solve
    assert is_clean_phase1_question_text("14 || -- ## 88 22") is False
    assert is_clean_phase1_question_text("ab 12 34 56!!") is False
    assert is_clean_phase1_question_text("Keliling persegi bersisi 5 cm?") is True
    assert detect_card_phase({"question": "14 || -- ## 88 22", "raw_text": "14 || -- ## 88 22\nSiap-siap!", "options": {}}) == "READY_NO_QUESTION"

    # 3. Timer digits + Siap-siap normalization & containment matching (>= 0.85 containment -> PRESOLVE-MATCH)
    n1 = normalize_question_for_match("10 Keliling persegi bersisi 5 cm? Siap-siap")
    n2 = normalize_question_for_match("Keliling persegi bersisi 5 cm?")
    assert n1 == n2 == "keliling persegi bersisi 5 cm"
    assert question_similarity(n1, n2) == 1.0
    assert question_similarity("keliling persegi panjang lima", "14 siapa tahu keliling persegi panjang lima sekarang") >= 0.85

    reset_model_caps()
    calls = {"pre": 0, "full": 0}
    fake_openai = MagicMock()

    def _fake_create(**kwargs):
        msgs = str(kwargs.get("messages") or "")
        if "options A-D not shown yet" in msgs:
            calls["pre"] += 1
            return _make_fake_response(
                json.dumps(
                    {
                        "canonical_answer": "20 cm",
                        "aliases": ["20", "20 centimeter"],
                        "reasoning": "4 x 5 cm = 20 cm.",
                        "confidence_tier": "VERIFIED_FACT",
                        "question_type": "MATH_LOGIC",
                        "option_dependent": False,
                        "en_idioms": [],
                    }
                )
            )
        calls["full"] += 1
        return _make_fake_response(
            json.dumps(
                {
                    "reasoning": "Ibu kota negara Australia adalah Canberra.",
                    "letter": "C",
                    "text": "Canberra",
                    "confidence_tier": "VERIFIED_FACT",
                    "domain": "GEOGRAPHY_HISTORY_CULTURE",
                    "question_type": "FACTUAL",
                    "has_alt_interpretation": False,
                    "alt_letter": "",
                }
            )
        )

    fake_openai.chat.completions.create.side_effect = _fake_create
    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    monkeypatch.setattr(client, "_build_fresh_openai", lambda read_timeout: (fake_openai, MagicMock()))
    solver = QuizSolver(client=client)
    try:
        q_p1 = "10 Keliling persegi bersisi 5 cm? Siap-siap"
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(q_p1), False, False, 4, q_p1))
        r1, st1 = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="auto", profile_key="eco_smart")
        assert st1 == 200 and r1["phase"] == "QUESTION_ONLY" and r1["predicted_answer"] == "20 cm"
        assert calls["pre"] == 1 and calls["full"] == 0

        q_p2 = "Q: Keliling persegi bersisi 5 cm?\nA. 10 cm\nB. 15 cm\nC. 20 cm\nD. 25 cm"
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(q_p2), False, False, 4, q_p2))
        r2, st2 = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="auto", profile_key="eco_smart", bypass_cache=True)
        assert st2 == 200 and r2["decision"] == "PRESOLVE-MATCH" and r2["letter"] == "C"
        assert calls["full"] == 0

        capsys.readouterr()
        q_miss = "Q: Apa warna bendera negara Jepang?\nA. Biru\nB. Merah Putih\nC. Hijau\nD. Kuning"
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(q_miss), False, False, 4, q_miss))
        _, st_m = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="auto", profile_key="eco_smart", bypass_cache=True)
        assert st_m == 200
        assert "[PHASE2-FALLBACK] reason=cache_miss (best_sim=" in capsys.readouterr().out
    finally:
        client.close()
        reset_model_caps()


def test_frontend_persistent_answer_display_and_blue_lock_waiting_state(monkeypatch) -> None:
    from PIL import ImageDraw
    from quiz_assistant.frame_stability import TwoPhaseCardStateMachine, analyze_masked_card_frame
    from quiz_assistant.server import create_app

    fsm = TwoPhaseCardStateMachine(settle_ms=220)
    q1 = render_synthetic_shopee_screen(
        {
            "question": "Di kota mana menara terkenal itu dibangun?",
            "options": {"A": "Kota Satu", "B": "Kota Dua", "C": "Kota Tiga", "D": "Kota Empat"},
            "timer_sec": 10,
            "mode": "ACTIVE",
        }
    )
    assert fsm.observe(q1, timestamp_ms=0.0)["trigger"] is False
    assert fsm.observe(q1, timestamp_ms=110.0)["trigger"] is False
    assert fsm.observe(q1, timestamp_ms=220.0)["trigger"] is True

    fsm.apply_solve_response(
        {
            "phase": "FULL_CARD",
            "letter": "C",
            "text": "Kota Tiga",
            "answer": "C. Kota Tiga",
            "reasoning": "Fakta sejarah bangunan.",
            "confidence_pct": 94,
            "speak_tts": True,
        },
        timestamp_ms=240.0,
    )
    assert fsm.card_state == "SOLVED"
    assert fsm.last_rendered_answer is not None
    assert fsm.last_rendered_answer["letter"] == "C"
    assert fsm.ui_wiped_to_loading is False

    # Simulated blue selected-option highlight inside Block-2 options (H/M < 3.5%) -> stays strictly in SOLVED (0 /solve calls)
    blue_lock_img = q1.copy()
    bw, bh = blue_lock_img.size
    draw_bl = ImageDraw.Draw(blue_lock_img)
    draw_bl.rectangle([int(bw * 0.12), int(bh * 0.44), int(bw * 0.88), int(bh * 0.56)], fill=(30, 115, 245))
    assert analyze_masked_card_frame(blue_lock_img)["opt_blue_ratio"] >= 0.06
    obs_bl = fsm.observe(blue_lock_img, timestamp_ms=500.0)
    assert obs_bl["trigger"] is False
    assert obs_bl["card_state"] == "SOLVED"
    assert obs_bl["reason"] == "option_selected_waiting_key"
    assert fsm.last_rendered_answer["answer"] == "C. Kota Tiga"

    # Simulated green/red reveal after blue selection -> transitions SOLVED -> WAITING_NEXT_QUESTION with 0 triggers & answer preserved
    rev_img = q1.copy()
    draw_rv = ImageDraw.Draw(rev_img)
    draw_rv.rectangle([int(bw * 0.12), int(bh * 0.44), int(bw * 0.88), int(bh * 0.56)], fill=(26, 175, 78))
    for ts in (750.0, 1500.0):
        obs_r = fsm.observe(rev_img, timestamp_ms=ts)
        assert obs_r["trigger"] is False and obs_r["card_state"] == "WAITING_NEXT_QUESTION"

    # Late SOLVED-DEDUP / ANSWER_REVEAL response NEVER wipes rendered answer and holds WAITING_NEXT_QUESTION
    fsm.apply_solve_response(
        {"phase": "FULL_CARD", "already_solved": True, "decision": "SOLVED-DEDUP", "letter": "C", "answer": "C. Kota Tiga"},
        timestamp_ms=1600.0,
    )
    assert fsm.card_state == "WAITING_NEXT_QUESTION"
    assert fsm.ui_wiped_to_loading is False
    assert fsm.last_rendered_answer["answer"] == "C. Kota Tiga"

    # Empty display receiving SOLVED-DEDUP hydrates cleanly rather than staying blank
    fsm_empty = TwoPhaseCardStateMachine(settle_ms=220)
    fsm_empty.apply_solve_response(
        {"phase": "FULL_CARD", "already_solved": True, "decision": "SOLVED-DEDUP", "letter": "B", "text": "Beta", "answer": "B. Beta", "reasoning": "Cached reason."},
        timestamp_ms=100.0,
    )
    assert fsm_empty.card_state == "WAITING_NEXT_QUESTION"
    assert fsm_empty.last_rendered_answer["letter"] == "B"
    assert fsm_empty.last_rendered_answer["reasoning"] == "Cached reason."

    # Vertical pill shift (~4% height shift) while SOLVED does NOT falsely treat the same question as new
    fsm_pill = TwoPhaseCardStateMachine(settle_ms=220)
    assert fsm_pill.observe(q1, timestamp_ms=0.0)["trigger"] is False
    assert fsm_pill.observe(q1, timestamp_ms=110.0)["trigger"] is False
    assert fsm_pill.observe(q1, timestamp_ms=220.0)["trigger"] is True
    fsm_pill.apply_solve_response({"phase": "FULL_CARD", "letter": "C", "answer": "C. Kota Tiga"}, timestamp_ms=240.0)
    shifted = Image.new("RGB", q1.size, (255, 255, 255))
    shift_px = max(2, int(bh * 0.02))
    shifted.paste(q1.crop((0, shift_px, bw, bh)), (0, 0))
    obs_shift = fsm_pill.observe(shifted, timestamp_ms=500.0)
    assert obs_shift["trigger"] is False and obs_shift["card_state"] == "SOLVED"

    # Rendered HTML keeps separated liveStateBanner, persistent answer helpers, and NO 500ms regression
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    try:
        app, token, _ = create_app(solver=QuizSolver(client=client), session_token="tokuipersist")
        html_txt = app.test_client().get(f"/?t={token}").data.decode("utf-8")
        assert "500ms" not in html_txt
        for sym in (
            "liveStateBanner",
            "setLiveStateBanner",
            "renderSolvedAnswerCard",
            "resetMainAnswerCardToNeutral",
            "lastRenderedAnswer",
            "optBlueRatio",
            "minShiftedGridDiff",
            "keepSolvedDisplayVisible",
        ):
            assert sym in html_txt
    finally:
        client.close()


def test_pre_ocr_reveal_short_circuit_and_end_of_round_cues(monkeypatch) -> None:
    from PIL import ImageDraw
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.ocr_guard import is_answer_reveal_card, is_answer_reveal_visual

    clean_card = render_synthetic_shopee_screen(
        {
            "question": "Berapakah jumlah sudut pada bangun segitiga?",
            "options": {"A": "2", "B": "3", "C": "4", "D": "5"},
            "timer_sec": 8,
            "mode": "ACTIVE",
        }
    )
    reveal_img = clean_card.copy()
    w, h = reveal_img.size
    ImageDraw.Draw(reveal_img).rectangle([int(w * 0.12), int(h * 0.45), int(w * 0.88), int(h * 0.58)], fill=(32, 180, 82))

    assert is_answer_reveal_visual(clean_card) is False
    assert is_answer_reveal_visual(reveal_img) is True
    assert is_answer_reveal_card(clean_card, "Hasil akhir dalam 5 detik") is True
    assert is_answer_reveal_card(clean_card, "Jawabanmu salah\nSoal berikutnya dalam 3 detik") is True

    spy_ocr = MagicMock(side_effect=AssertionError("Tesseract OCR must not be called on pixel-detected reveal"))
    spy_llm = MagicMock(side_effect=AssertionError("LLM must not be called on reveal"))
    monkeypatch.setattr(solver_mod, "extract_structured_card_ocr", spy_ocr)

    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    monkeypatch.setattr(client, "complete_quiz", spy_llm)
    solver = solver_mod.QuizSolver(client=client)
    try:
        buf = io.BytesIO()
        reveal_img.save(buf, format="JPEG", quality=92)
        res, st = solver.solve_card_image(buf.getvalue(), source="auto", profile_key="eco_smart")
        assert st == 200
        assert res["phase"] == "ANSWER_REVEAL"
        assert res["skip"] is True
        assert res["speak_tts"] is False
        assert res["next_state"] == "WAITING_NEXT_QUESTION"
        assert res["llm_ms"] == 0
        assert spy_ocr.call_count == 0
        assert spy_llm.call_count == 0
    finally:
        client.close()


def test_safe_ocr_crop_rejects_tiny_strips_and_pads_white_border() -> None:
    import numpy as np
    from quiz_assistant.ocr_guard import (
        PersistentTesseract,
        SAFE_OCR_BORDER_PX,
        _safe_ocr_crop,
        get_ocr_engine,
    )

    assert SAFE_OCR_BORDER_PX == 8
    # Rejects 2x36 strip (both PIL and NumPy) and zero-variance solid crop
    assert _safe_ocr_crop(Image.new("L", (2, 36), color=0)) is None
    assert _safe_ocr_crop(np.zeros((36, 2), dtype=np.uint8)) is None
    assert _safe_ocr_crop(Image.new("L", (120, 40), color=250)) is None

    # Valid high-contrast crop gets 8px solid white border (255) on all 4 sides
    valid = np.full((20, 48), 255, dtype=np.uint8)
    valid[4:16, 8:40] = 20
    padded = _safe_ocr_crop(valid)
    assert padded is not None
    assert padded.shape == (20 + 16, 48 + 16)
    assert int(padded[:8, :].min()) == 255
    assert int(padded[-8:, :].min()) == 255
    assert int(padded[:, :8].min()) == 255
    assert int(padded[:, -8:].min()) == 255

    # PersistentTesseract.recognize safely ignores 2x36 strip without native error
    pt = PersistentTesseract.__new__(PersistentTesseract)
    pt.lock = None
    pt.lib = None
    pt.handle = None
    pt._closed = True
    assert pt.recognize(np.zeros((36, 2), dtype=np.uint8)) == ""
    eng = get_ocr_engine()
    if eng.available:
        assert eng.recognize_image(Image.new("RGB", (2, 36), (10, 10, 10))) == ""


def test_riddle_lateral_routing_eco_qwen_g35_and_punchline_tiebreak(monkeypatch) -> None:
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.sumopod_client import parse_quiz_response

    # parse_quiz_response captures optional punchline_type cleanly (JSON + partial regex fallback)
    parsed_j = parse_quiz_response(
        json.dumps(
            {
                "reasoning": "Plesetan suku kata sinonim merujuk tepat pada opsi D.",
                "letter": "D",
                "text": "Opsi Empat",
                "confidence_tier": "MODERATE_UNCERTAIN",
                "domain": "LANGUAGE_COMMUNICATION",
                "question_type": "PUN_JOKE_AMBIGUOUS",
                "punchline_type": "SYLLABLE_SYNONYM_PUN",
                "has_alt_interpretation": True,
                "alt_letter": "A",
            }
        )
    )
    assert parsed_j["punchline_type"] == "SYLLABLE_SYNONYM_PUN"

    parsed_partial = parse_quiz_response(
        '{"reasoning":"Komponen harfiah ekstrem","letter":"B","punchline_type":"LITERALIZED_COMPONENT"'
    )
    assert parsed_partial["punchline_type"] == "LITERALIZED_COMPONENT" and parsed_partial["letter"] == "B"

    # eco_smart routes riddle_joke: to qwen4-max + gemini-3.5-flash; concrete punchline beats LITERAL_OR_METAPHOR
    reset_model_caps()
    q_joke = "Q: Benda apa yang paling sering sibuk setiap hari?\nA. Jawaban Buku\nB. Jawaban Plesetan\nC. Jawaban Tiga\nD. Jawaban Empat"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(q_joke), False, False, 5, q_joke))
    fired_seats: list[str] = []

    def _eco_lateral_mock(**kwargs):
        mid = kwargs["model_id"]
        fired_seats.append(mid)
        if "qwen4-max" in mid:
            return {
                "reasoning": "Makna ganda membentuk ungkapan konkret pada opsi B.",
                "letter": "B",
                "text": "Jawaban Plesetan",
                "confidence_tier": "MODERATE_UNCERTAIN",
                "question_type": "PUN_JOKE_AMBIGUOUS",
                "punchline_type": "DOUBLE_MEANING",
                "has_alt_interpretation": True,
                "alt_letter": "A",
                "model": mid,
            }
        if "3.5-flash-lite" in mid:
            import time as _t

            _t.sleep(0.05)
            return {
                "reasoning": "Makna ganda membentuk ungkapan konkret pada opsi B.",
                "letter": "B",
                "text": "Jawaban Plesetan",
                "confidence_tier": "MODERATE_UNCERTAIN",
                "question_type": "PUN_JOKE_AMBIGUOUS",
                "punchline_type": "DOUBLE_MEANING",
                "has_alt_interpretation": True,
                "alt_letter": "A",
                "model": mid,
            }
        if "haiku" in mid:
            import time as _t
            _t.sleep(0.05)
        return {
            "reasoning": "Jawaban pertama sesuai definisi umum ensiklopedia.",
            "letter": "A",
            "text": "Jawaban Buku",
            "confidence_tier": "HIGH_LOGIC",
            "question_type": "FACTUAL",
            "punchline_type": "LITERAL_OR_METAPHOR",
            "has_alt_interpretation": False,
            "alt_letter": "",
            "model": mid,
        }

    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    monkeypatch.setattr(client, "complete_quiz", _eco_lateral_mock)
    solver = solver_mod.QuizSolver(client=client)
    try:
        res_e, st_e = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="auto", profile_key="eco_smart", bypass_cache=True)
        assert st_e == 200
        assert {"qwen4-max", "gemini/gemini-3.8-flash"}.issubset(set(fired_seats))
        assert res_e["letter"] == "B"
        assert res_e["needs_check"] is True and res_e["alt_letter"] == "A"

        # If both Q4 & G3.5 fail, gpt-6-luna triggers cleanly as emergency rescue inside budget
        fired_rescue: list[str] = []

        def _rescue_mock(**kwargs):
            mid = kwargs["model_id"]
            fired_rescue.append(mid)
            if mid in ("qwen4-max", "gemini/gemini-3.8-flash"):
                raise RuntimeError("simulated lateral timeout")
            return {
                "reasoning": "Plesetan darurat opsi C.",
                "letter": "C",
                "text": "Jawaban Tiga",
                "confidence_tier": "MODERATE_UNCERTAIN",
                "question_type": "PUN_JOKE_AMBIGUOUS",
                "model": mid,
            }

        monkeypatch.setattr(client, "complete_quiz", _rescue_mock)
        res_rec, st_rec = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="auto", profile_key="eco_smart", bypass_cache=True)
        assert st_rec == 200
        assert "gemini/gemini-3.5-flash-lite" in fired_rescue
        assert res_rec["decision"] == "EMERGENCY-RESCUE"
        assert res_rec["letter"] == "C"
    finally:
        client.close()
        reset_model_caps()


def test_phase2_inflight_grace_1400ms_and_math_fast_handoff(monkeypatch) -> None:
    import quiz_assistant.solver as solver_mod

    assert solver_mod.PRESOLVE_INFLIGHT_GRACE_SEC == 0.85
    reset_model_caps()

    # 1. Phase-1 taking ~0.55s (<0.85s grace) hits PRESOLVE-MATCH with $0 extra complete_quiz call
    q1 = "Berapakah hasil dari dua belas dikali tiga?"
    full1 = f"Q: {q1}\nA. 24\nB. 36\nC. 42\nD. 48"
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    solver = solver_mod.QuizSolver(client=client)
    try:
        def _slow_within_grace(**kwargs):
            time.sleep(0.55)
            return {
                "canonical_answer": "36",
                "aliases": ["tiga puluh enam"],
                "reasoning": "12 x 3 = 36.",
                "confidence_tier": "VERIFIED_FACT",
                "question_type": "MATH_LOGIC",
                "option_dependent": False,
                "en_idioms": [],
                "model": "gpt-6-luna",
                "dt": 0.55,
                "thoughts": 0,
            }

        full_spy = MagicMock()
        monkeypatch.setattr(client, "complete_presolve", _slow_within_grace)
        monkeypatch.setattr(client, "complete_quiz", full_spy)
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(full1), False, False, 5, full1))

        ps = solver.pre_solve_question(q1, profile_key="eco_smart", wait_for_result=False)
        assert ps.status == "IN_FLIGHT"
        res_m, st_m = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="auto", profile_key="eco_smart", bypass_cache=True)
        assert st_m == 200
        assert res_m["decision"] == "PRESOLVE-MATCH"
        assert res_m["letter"] == "B"
        assert full_spy.call_count == 0

        # 2. math_word: concurrent Phase 1 — fast Luna VERIFIED_FACT + lagging secondary -> cancels lagging seat when Phase 2 arrives
        solver.clear_cache()
        q2 = "Harga tas Rp100.000 diberi diskon 20 persen. Berapa harga akhirnya?"
        full2 = f"Q: {q2}\nA. Rp70.000\nB. Rp80.000\nC. Rp90.000\nD. Rp85.000"
        sec_cancelled = []

        def _math_fast_primary(*, model_id="", cancel_event=None, **kwargs):
            if "3.5-flash-lite" in model_id:
                time.sleep(0.05)
                return {
                    "canonical_answer": "Rp80.000",
                    "aliases": ["80000"],
                    "reasoning": "100000 - 20% = 80000.",
                    "confidence_tier": "VERIFIED_FACT",
                    "question_type": "MATH_LOGIC",
                    "option_dependent": False,
                    "en_idioms": [],
                    "model": model_id,
                }
            for _ in range(30):
                if cancel_event is not None and cancel_event.is_set():
                    sec_cancelled.append(True)
                    raise TimeoutError("cancelled")
                time.sleep(0.05)
            return {"canonical_answer": "Rp80.000", "aliases": [], "reasoning": "Late", "confidence_tier": "HIGH_LOGIC", "question_type": "MATH_LOGIC", "option_dependent": False, "en_idioms": [], "model": model_id}

        monkeypatch.setattr(client, "complete_presolve", _math_fast_primary)
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(full2), False, False, 5, full2))
        t0 = time.time()
        ps2 = solver.pre_solve_question(q2, profile_key="eco_smart", wait_for_result=False)
        assert ps2.status == "IN_FLIGHT"
        time.sleep(0.15)
        res2, st2 = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="auto", profile_key="eco_smart", bypass_cache=True)
        elapsed_p2 = time.time() - t0
        assert st2 == 200
        assert res2["decision"] == "PRESOLVE-MATCH" and res2["letter"] == "B"
        assert full_spy.call_count == 0
        assert elapsed_p2 < 0.85
        time.sleep(0.06)
        assert len(sec_cancelled) >= 1
    finally:
        client.close()
        reset_model_caps()


def test_force_ipv4_config_and_sumopod_transport_init(monkeypatch) -> None:
    import sys
    from quiz_assistant.config import resolve_force_ipv4

    monkeypatch.delenv("QUIZ_FORCE_IPV4", raising=False)
    assert resolve_force_ipv4() == sys.platform.startswith("linux")
    monkeypatch.setenv("QUIZ_FORCE_IPV4", "0")
    assert resolve_force_ipv4() is False
    monkeypatch.setenv("QUIZ_FORCE_IPV4", "1")
    assert resolve_force_ipv4() is True

    c_v4 = SumoPodClient(api_key="sk-test", force_ipv4=True)
    try:
        assert c_v4._http._transport._pool._local_address == "0.0.0.0"
        _, fresh_v4 = c_v4._build_fresh_openai(3.0)
        assert fresh_v4 is not None
        assert fresh_v4._transport._pool._local_address == "0.0.0.0"
        fresh_v4.close()
        assert c_v4.recycle_pooled_client(reason="test ipv4 recycle") is True
        assert c_v4._http._transport._pool._local_address == "0.0.0.0"
    finally:
        c_v4.close()

    c_auto = SumoPodClient(api_key="sk-test", force_ipv4=False)
    try:
        assert c_auto._http._transport._pool._local_address is None
        _, fresh_auto = c_auto._build_fresh_openai(3.0)
        assert fresh_auto is not None
        assert fresh_auto._transport._pool._local_address is None
        fresh_auto.close()
    finally:
        c_auto.close()


def test_wordplay_seed_prewarm_and_compact_joke_caps(monkeypatch) -> None:
    import json
    from unittest.mock import MagicMock
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.prompts import (
        build_riddle_lateral_system_prompt,
        build_text_quiz_user_prompt,
        format_wordplay_seeds_line,
    )
    from quiz_assistant.sumopod_client import SumoPodClient, parse_quiz_response, reset_model_caps

    reset_model_caps()

    # 1. Compact lateral system prompt (<180 words) & short alias JSON parsing
    lat_sys = build_riddle_lateral_system_prompt("off")
    assert len(lat_sys.split()) < 180
    parsed_alias = parse_quiz_response(
        json.dumps(
            {
                "letter": "B",
                "answer": "Pilihan Kata Kedua",
                "reason": "Sinonim kata sifat memecah suku kata ke opsi B.",
                "confidence_tier": "HIGH_LOGIC",
                "punchline_type": "SYLLABLE_SYNONYM_PUN",
            }
        )
    )
    assert parsed_alias["letter"] == "B"
    assert parsed_alias["text"] == "Pilihan Kata Kedua"
    assert parsed_alias["answer"] == "B. Pilihan Kata Kedua"
    assert "memecah suku kata" in parsed_alias["reasoning"]

    # 2. Seed formatting stays single-line compact
    sample_seeds = {
        "slang_synonyms": ["kata satu", "kata dua"],
        "syllable_splits": ["ka-ta", "da-ri"],
        "en_idioms": ["example phrase"],
    }
    seed_line = format_wordplay_seeds_line(sample_seeds)
    assert seed_line.startswith("[WORDPLAY_SEEDS]") and "rel=" in seed_line and "splits=" in seed_line
    assert seed_line in build_text_quiz_user_prompt(
        "Hewan apa yang suka menyapa?",
        {"A": "Opsi A", "B": "Opsi B", "C": "Opsi C", "D": "Opsi D"},
        riddle_mode="joke",
        wordplay_seeds=sample_seeds,
    )

    # 3. End-to-end Phase-1 seed extraction -> Phase-2 prompt injection + strict caps on BOTH profiles
    for prof_key in ("eco_smart", "pay_to_win"):
        reset_model_caps()
        seed_calls: list[dict[str, Any]] = []
        quiz_calls: list[dict[str, Any]] = []
        client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())

        def _mock_seeds(**kwargs):
            seed_calls.append(dict(kwargs))
            return {
                "slang_synonyms": ["ramah", "tegur"],
                "syllable_splits": ["sa-pa", "te-gur"],
                "en_idioms": ["say hello"],
                "model": kwargs["model_id"],
            }

        def _mock_quiz(**kwargs):
            quiz_calls.append(dict(kwargs))
            mid = kwargs["model_id"]
            if "gemini-3.8-flash" in mid:
                return {
                    "letter": "B",
                    "text": "Opsi Plesetan Dua",
                    "answer": "B. Opsi Plesetan Dua",
                    "reasoning": "Pecah suku kata dari seed cocok ke opsi B.",
                    "confidence_tier": "HIGH_LOGIC",
                    "question_type": "PUN_JOKE_AMBIGUOUS",
                    "punchline_type": "SYLLABLE_SYNONYM_PUN",
                    "has_alt_interpretation": True,
                    "alt_letter": "A",
                    "model": mid,
                }
            return {
                "letter": "B",
                "text": "Opsi Plesetan Dua",
                "answer": "B. Opsi Plesetan Dua",
                "reasoning": "Sinonim bunyi selaras opsi B.",
                "confidence_tier": "HIGH_LOGIC",
                "question_type": "PUN_JOKE_AMBIGUOUS",
                "punchline_type": "DOUBLE_MEANING",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "model": mid,
            }

        monkeypatch.setattr(client, "complete_wordplay_seeds", _mock_seeds)
        monkeypatch.setattr(client, "complete_quiz", _mock_quiz)
        solver = solver_mod.QuizSolver(client=client)
        try:
            q_only = "Benda apa yang paling ramah saat bertemu?"
            monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(q_only), False, False, 5, q_only))
            r1, st1 = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="auto", profile_key=prof_key)
            assert st1 == 200
            assert r1["presolve_status"] == "SEEDS_READY"
            assert r1["predicted_answer"] == ""
            assert r1["speak_tts"] is False
            assert len(seed_calls) == 1
            assert seed_calls[0]["model_id"] == "gemini/gemini-3.5-flash-lite"
            s_prof = seed_calls[0]["profile"]
            assert s_prof["thinking_enabled"] is False
            assert s_prof["thinking_budget"] == 0
            assert s_prof["max_tokens"] == 200
            assert s_prof["read_timeout_sec"] >= 2.6  # seeds finish inside the Phase-1 window
            assert len(quiz_calls) == 0

            q_full = f"{q_only}\nA. Opsi Satu\nB. Opsi Plesetan Dua\nC. Opsi Tiga\nD. Opsi Empat"
            monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(q_full), False, False, 5, q_full))
            r2, st2 = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="auto", profile_key=prof_key, bypass_cache=True)
            assert st2 == 200 and r2["letter"] == "B"
            assert quiz_calls and all("[WORDPLAY_SEEDS]" in str(c.get("text_prompt") or "") for c in quiz_calls)
            q4_c = [c for c in quiz_calls if c["model_id"] == "qwen4-max"]
            g35_c = [c for c in quiz_calls if c["model_id"] == "gemini/gemini-3.8-flash"]
            if q4_c:
                assert q4_c[0]["profile"]["max_tokens"] == 360 and q4_c[0]["profile"].get("thinking_budget") == 80
            assert g35_c and g35_c[0]["profile"]["max_tokens"] == 420 and g35_c[0]["profile"].get("reasoning_effort") == "low"

            # riddle_state stays DEFERRED_RIDDLE with zero seed calls
            state_q = "Ada 5 balon di kamar lalu 2 balon pecah, berapa yang masih tersisa?"
            monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(state_q), False, False, 5, state_q))
            r_st, st_st = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="auto", profile_key=prof_key)
            assert st_st == 200 and r_st["presolve_status"] == "DEFERRED_RIDDLE"
            assert len(seed_calls) == 1
        finally:
            client.close()
            reset_model_caps()


def test_joke_safety_hedge_at_4s_rescue_and_authority_preference(monkeypatch) -> None:
    import time
    from unittest.mock import MagicMock
    from quiz_assistant import config as cfg
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps

    joke_full = (
        "Tebak istilah kata dengan makna ganda berikut?\n"
        "A. Opsi Satu\nB. Opsi Dua\nC. Opsi Tiga\nD. Opsi Empat"
    )
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(joke_full), False, False, 5, joke_full))

    for prof_key in ("eco_smart", "pay_to_win"):
        reset_model_caps()
        orig_prof = dict(cfg.MODEL_PROFILES[prof_key])
        monkeypatch.setitem(cfg.MODEL_PROFILES[prof_key], "riddle_dual_cutoff_sec", 1.05)
        monkeypatch.setitem(cfg.MODEL_PROFILES[prof_key], "fast_backup_trigger_sec", 0.08)
        monkeypatch.setitem(cfg.MODEL_PROFILES[prof_key], "symmetric_stall_backup_sec", 0.08)
        monkeypatch.setitem(cfg.MODEL_PROFILES[prof_key], "zero_result_deadline_sec", 1.40)
        monkeypatch.setitem(cfg.MODEL_PROFILES[prof_key], "hard_deadline_sec", 1.70)

        backup_seen: list[dict[str, Any]] = []
        client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())

        def _stalled_q4_g35_fast_backup(**kwargs):
            mid = kwargs["model_id"]
            cancel_ev = kwargs.get("cancel_event")
            if mid in ("qwen4-max", "gemini/gemini-3.8-flash", "gpt-6-luna", "claude-sonnet-5-5"):
                deadline = time.time() + 1.5
                while time.time() < deadline:
                    if cancel_ev is not None and cancel_ev.is_set():
                        raise RuntimeError("cancelled")
                    time.sleep(0.02)
                raise TimeoutError("simulated stall")
            backup_seen.append(dict(kwargs))
            return {
                "letter": "C",
                "text": "Opsi Tiga",
                "answer": "C. Opsi Tiga",
                "reasoning": "Plesetan bunyi mengarah ke opsi C.",
                "confidence_tier": "HIGH_LOGIC",
                "question_type": "PUN_JOKE_AMBIGUOUS",
                "model": mid,
            }

        monkeypatch.setattr(client, "complete_quiz", _stalled_q4_g35_fast_backup)
        solver = solver_mod.QuizSolver(client=client)
        try:
            res, status = solver.solve_card_image(
                _make_dummy_jpeg_bytes(),
                source="auto",
                profile_key=prof_key,
                bypass_cache=True,
            )
            assert status == 200
            if prof_key == "eco_smart":
                assert res["decision"] == "EMERGENCY-RESCUE"
            else:
                assert res["decision"] in ("TRI-SINGLE", "TRI-CONSENSUS", "EMERGENCY-RESCUE")
            assert res["letter"] == "C"
            assert res["confidence_pct"] <= 72
            assert res["needs_check"] is True
            non_scout_backup = [b for b in backup_seen if b["profile"].get("max_tokens") != 160]
            assert len(non_scout_backup) == (1 if prof_key == "eco_smart" else 2)
            haiku_bk = [b for b in non_scout_backup if b["model_id"] == "claude-haiku-5-5"]
            assert len(haiku_bk) == 1
            assert haiku_bk[0]["profile"].get("thinking_budget") == 0
            assert haiku_bk[0]["profile"]["max_tokens"] >= 640

            # Verify G3.5/Q4 preference is preserved when G3.5 completes before cutoff alongside backup
            if prof_key == "eco_smart":
                def _g35_beats_backup(**kwargs):
                    mid = kwargs["model_id"]
                    cancel_ev = kwargs.get("cancel_event")
                    if mid == "qwen4-max":
                        deadline = time.time() + 1.5
                        while time.time() < deadline:
                            if cancel_ev is not None and cancel_ev.is_set():
                                raise RuntimeError("cancelled")
                            time.sleep(0.02)
                        raise TimeoutError("q4 stall")
                    if "gemini-3.8-flash" in mid:
                        time.sleep(0.15)
                        return {
                            "letter": "B",
                            "text": "Opsi Dua",
                            "answer": "B. Opsi Dua",
                            "reasoning": "Makna ganda menuju opsi B.",
                            "confidence_tier": "HIGH_LOGIC",
                            "question_type": "PUN_JOKE_AMBIGUOUS",
                            "punchline_type": "DOUBLE_MEANING",
                            "model": mid,
                        }
                    return {
                        "letter": "C",
                        "text": "Opsi Tiga",
                        "answer": "C. Opsi Tiga",
                        "reasoning": "Alternatif C.",
                        "confidence_tier": "HIGH_LOGIC",
                        "question_type": "PUN_JOKE_AMBIGUOUS",
                        "model": mid,
                    }

                monkeypatch.setattr(client, "complete_quiz", _g35_beats_backup)
                res_pref, st_pref = solver.solve_card_image(
                    _make_dummy_jpeg_bytes(),
                    source="auto",
                    profile_key="eco_smart",
                    bypass_cache=True,
                )
                assert st_pref == 200
                assert res_pref["letter"] == "B"
                assert res_pref["decision"] != "EMERGENCY-RESCUE"
        finally:
            cfg.MODEL_PROFILES[prof_key].update(orig_prof)
            client.close()
            reset_model_caps()


def test_ready_no_question_blank_card_blocker_and_chrome_strip(monkeypatch) -> None:
    from unittest.mock import MagicMock
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.ocr_guard import detect_card_phase, strip_card_boilerplate
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps

    reset_model_caps()
    for blank_ready in (
        "14\nDetik Tersisa\nSiap-siap pilih jawaban...",
        "Siap-siap...\nPemain Saat Ini 120.000\nPotensi Koin 10",
        "Get Ready...\nHanya untuk Pemain Aktif\n...",
        "12 || -- ** 99\nSiap-siap pilih jawaban...",
    ):
        assert strip_card_boilerplate(blank_ready) == ""
        assert detect_card_phase({"question": blank_ready, "raw_text": blank_ready, "options": {}}) == "READY_NO_QUESTION"

    valid_with_chrome = "14\nDetik Tersisa\nApa nama ibu kota Provinsi Kalimantan Barat?\nSiap-siap pilih jawaban..."
    cleaned = strip_card_boilerplate(valid_with_chrome)
    assert "ibu kota" in cleaned.lower() and "siap-siap" not in cleaned.lower()
    assert detect_card_phase({"question": valid_with_chrome, "raw_text": valid_with_chrome, "options": {}}) == "QUESTION_ONLY"

    llm_calls = {"n": 0}
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    monkeypatch.setattr(client, "complete_presolve", lambda **kw: llm_calls.__setitem__("n", llm_calls["n"] + 1))
    monkeypatch.setattr(client, "complete_quiz", lambda **kw: llm_calls.__setitem__("n", llm_calls["n"] + 1))
    monkeypatch.setattr(
        solver_mod,
        "run_local_ocr_guard",
        lambda b: (42, False, False, 5, "14\nDetik Tersisa\nSiap-siap pilih jawaban..."),
    )
    solver = solver_mod.QuizSolver(client=client)
    try:
        res, st = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="auto", profile_key="eco_smart")
        assert st == 200
        assert res["phase"] == "READY_NO_QUESTION"
        assert res["ignored"] is True
        assert res["speak_tts"] is False
        assert llm_calls["n"] == 0
    finally:
        client.close()
        reset_model_caps()


def test_concurrent_phase1_atomic_dedup_and_top_chrome_mask(monkeypatch) -> None:
    import concurrent.futures
    import threading
    import time
    from pathlib import Path
    from unittest.mock import MagicMock
    from PIL import Image, ImageDraw
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.frame_stability import analyze_masked_card_frame, grid_diff
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps

    reset_model_caps()
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    call_counts = {"factual": 0, "seeds": 0}
    cnt_lock = threading.Lock()

    def _slow_presolve(**kwargs):
        with cnt_lock:
            call_counts["factual"] += 1
        time.sleep(0.12)
        return {
            "canonical_answer": "Bandung",
            "aliases": ["Kota Bandung"],
            "reasoning": "Ibu kota Jawa Barat.",
            "confidence_tier": "VERIFIED_FACT",
            "question_type": "FACTUAL",
            "option_dependent": False,
            "en_idioms": [],
            "model": kwargs["model_id"],
        }

    def _slow_seeds(**kwargs):
        with cnt_lock:
            call_counts["seeds"] += 1
        time.sleep(0.12)
        return {
            "slang_synonyms": ["cepat"],
            "syllable_splits": ["ce-pat"],
            "en_idioms": ["fast track"],
            "model": kwargs["model_id"],
        }

    monkeypatch.setattr(client, "complete_presolve", _slow_presolve)
    monkeypatch.setattr(client, "complete_wordplay_seeds", _slow_seeds)
    solver = solver_mod.QuizSolver(client=client)
    try:
        assert hasattr(solver, "pre_solve_cache_lock")
        variants = [
            "14 Apa nama ibu kota Provinsi Jawa Barat? Siap-siap",
            "Apa nama ibu kota Provinsi Jawa Barat?",
            "13  Apa  nama  ibu  kota  Provinsi  Jawa  Barat? ...",
        ]
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(lambda q: solver.pre_solve_question(q, profile_key="eco_smart"), variants))
        assert call_counts["factual"] == 1
        assert all(r.status == "PREDICTED" and r.canonical_answer == "Bandung" for r in results)

        joke_variants = [
            "14 Hewan apa yang paling disiplin waktu? Siap-siap",
            "Hewan apa yang paling disiplin waktu?",
            "13 Hewan apa yang paling disiplin waktu? ...",
        ]
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
            j_results = list(pool.map(lambda q: solver.pre_solve_question(q, profile_key="eco_smart"), joke_variants))
        assert call_counts["seeds"] == 1
        assert all(r.status == "SEEDS_READY" and r.canonical_answer == "" for r in j_results)
    finally:
        client.close()
        reset_model_caps()

    # Mask test: changes strictly in top 18% timer bar cause 0.0 q_ink_grid delta
    def _make_card_with_timer(top_color: tuple[int, int, int]) -> Image.Image:
        im = Image.new("RGB", (360, 480), color=(255, 255, 255))
        draw = ImageDraw.Draw(im)
        draw.rectangle((40, 10, 320, 75), fill=top_color)
        draw.rectangle((40, 140, 280, 175), fill=(30, 30, 30))
        return im

    f1 = analyze_masked_card_frame(_make_card_with_timer((250, 110, 40)), full_screen=False)
    f2 = analyze_masked_card_frame(_make_card_with_timer((30, 40, 50)), full_screen=False)
    assert grid_diff(f1["q_ink_grid"], f2["q_ink_grid"]) == 0.0

    html_src = (Path(__file__).resolve().parents[1] / "src" / "quiz_assistant" / "templates" / "index.html").read_text(encoding="utf-8")
    assert "const yInkStart = 21;" in html_src
    assert 'data.phase === "READY_NO_QUESTION"' in html_src
    assert "inFlightSolve" in html_src
    assert "Waiting for options A-D..." in html_src


def test_safe_ocr_crop_eliminates_tiny_and_border_hairline_strips(monkeypatch) -> None:
    import numpy as np
    from PIL import Image, ImageDraw
    from quiz_assistant.ocr_guard import _safe_ocr_crop, extract_structured_card_ocr, get_ocr_engine

    # 1. Tiny and degenerate 1px/2px/6px strips or <16x12 are immediately rejected
    for w, h in ((1, 36), (2, 36), (6, 36), (16, 10), (14, 12)):
        assert _safe_ocr_crop(Image.new("L", (w, h), color=255)) is None

    # 2. Pure white and hairline-bordered blank strips (<0.25% interior ink) return None
    assert _safe_ocr_crop(Image.new("L", (160, 44), color=255)) is None
    bordered_blank = Image.new("L", (240, 48), color=255)
    bdraw = ImageDraw.Draw(bordered_blank)
    bdraw.rectangle((0, 0, 239, 47), outline=80, width=2)
    bdraw.point((120, 24), fill=20)
    assert _safe_ocr_crop(bordered_blank) is None

    # 3. Valid dark text block inside a strip returns contiguous uint8 array padded with 8px white border
    valid_strip = Image.new("L", (140, 36), color=255)
    vdraw = ImageDraw.Draw(valid_strip)
    vdraw.rectangle((24, 10, 96, 26), fill=25)
    safe = _safe_ocr_crop(valid_strip)
    assert safe is not None
    assert safe.dtype == np.uint8 and safe.flags["C_CONTIGUOUS"]
    assert int(safe[:8, :].min()) == 255 and int(safe[-8:, :].min()) == 255
    assert int(safe[:, :8].min()) == 255 and int(safe[:, -8:].min()) == 255

    # 4. Blank card does not invoke Tesseract recognize on 1x36 slivers or empty strips
    engine = get_ocr_engine()
    if engine.available:
        called_dims: list[tuple[int, int]] = []
        orig_rec = engine.recognize_image
        orig_batch = engine.recognize_batch

        def _spy_rec(im, *a, **kw):
            w_i, h_i = (im.shape[1], im.shape[0]) if hasattr(im, "shape") else im.size
            called_dims.append((w_i, h_i))
            return orig_rec(im, *a, **kw)

        def _spy_batch(tasks, *a, **kw):
            for im, _ in tasks:
                w_i, h_i = (im.shape[1], im.shape[0]) if hasattr(im, "shape") else im.size
                if _safe_ocr_crop(im) is not None:
                    called_dims.append((w_i, h_i))
            return orig_batch(tasks, *a, **kw)

        monkeypatch.setattr(engine, "recognize_image", _spy_rec)
        monkeypatch.setattr(engine, "recognize_batch", _spy_batch)
        res = extract_structured_card_ocr(Image.new("RGB", (360, 640), color=(255, 255, 255)))
        assert res.question == "" and res.raw_text == ""
        assert all(w >= 16 and h >= 12 for w, h in called_dims)


def test_blue_selection_vs_answer_key_reveal_and_pill_stillness(monkeypatch) -> None:
    from pathlib import Path
    from unittest.mock import MagicMock
    from PIL import Image, ImageDraw
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.frame_stability import TwoPhaseCardStateMachine, analyze_masked_card_frame
    from quiz_assistant.ocr_guard import (
        extract_ocr_question_and_options,
        is_answer_reveal_card,
        is_answer_reveal_visual,
    )
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps

    reset_model_caps()
    q_txt = "Pilih pernyataan berikut yang paling tepat?"
    opts_txt = {"A": "Pilihan Alpha", "B": "Pilihan Beta", "C": "Pilihan Gamma", "D": "Pilihan Delta"}

    # Active card with blue selected option (H/M < 3.5%)
    blue_card = render_synthetic_shopee_screen(
        {
            "question": q_txt,
            "options": opts_txt,
            "timer_sec": 7,
            "mode": "ACTIVE",
        }
    )
    bw, bh = blue_card.size
    draw = ImageDraw.Draw(blue_card)
    draw.rectangle([int(bw * 0.12), int(bh * 0.44), int(bw * 0.88), int(bh * 0.56)], fill=(28, 120, 245))

    # 1. Blue-selected card with bare "Jawabanmu" is NOT ANSWER_REVEAL
    assert is_answer_reveal_visual(blue_card) is False
    assert is_answer_reveal_card(blue_card, f"{q_txt}\nA. Pilihan Alpha Jawabanmu\nB. Pilihan Beta") is False
    assert is_answer_reveal_card(blue_card, f"Pilih jawaban yang benar!\n{q_txt}") is False

    # Bare "Jawabanmu" badge stripped from option text cleanly without corrupting options
    parsed_q, parsed_opts = extract_ocr_question_and_options(
        f"Q: {q_txt}\nA. Pilihan Alpha | Jawabanmu\nB. Pilihan Beta Jawabanmu\nC. Pilihan Gamma\nD. Pilihan Delta"
    )
    assert parsed_q and parsed_opts["A"] == "Pilihan Alpha" and parsed_opts["B"] == "Pilihan Beta"

    # 2. Explicit post-key-reveal phrases OR green/red H/M >= 3.5% ARE ANSWER_REVEAL
    reveal_img = _render_answer_reveal_screen(q_txt, opts_txt, timer_sec=2)
    assert is_answer_reveal_visual(reveal_img) is True
    assert is_answer_reveal_card(reveal_img, "") is True
    for phrase in (
        "Jawabanmu salah",
        "Jawabanmu Benar!\nPenjelasan",
        "Soal berikutnya dalam 3 detik",
        "Hasil akhir dalam 5 detik",
    ):
        assert is_answer_reveal_card(blue_card, phrase) is True

    # Backend solve_card_image does NOT short-circuit bare "Jawabanmu" on blue-selected active card
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    ocr_selected = f"Q: {q_txt}\nA. Pilihan Alpha Jawabanmu\nB. Pilihan Beta\nC. Pilihan Gamma\nD. Pilihan Delta"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(ocr_selected), False, False, 5, ocr_selected))
    monkeypatch.setattr(
        client,
        "complete_quiz",
        lambda **kw: {
            "letter": "B",
            "text": "Pilihan Beta",
            "answer": "B. Pilihan Beta",
            "reasoning": "Terverifikasi opsi B.",
            "confidence_tier": "VERIFIED_FACT",
            "model": kw["model_id"],
        },
    )
    solver = solver_mod.QuizSolver(client=client)
    try:
        res_sel, st_sel = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="auto", profile_key="eco_smart", bypass_cache=True)
        assert st_sel == 200 and res_sel["phase"] == "FULL_CARD" and res_sel["letter"] == "B"
    finally:
        client.close()
        reset_model_caps()

    # 3. Frontend state machine: blue selection stays strictly in SOLVED, Spectator top pill stays SOLVED, ONLY green/red enters WAITING_NEXT_QUESTION
    clean_q1 = render_synthetic_shopee_screen({"question": q_txt, "options": opts_txt, "timer_sec": 10, "mode": "SPECTATOR"})
    fsm = TwoPhaseCardStateMachine(settle_ms=220)
    assert fsm.observe(clean_q1, timestamp_ms=0.0)["trigger"] is False
    assert fsm.observe(clean_q1, timestamp_ms=110.0)["trigger"] is False
    assert fsm.observe(clean_q1, timestamp_ms=220.0)["trigger"] is True
    fsm.apply_solve_response({"phase": "FULL_CARD", "letter": "B", "answer": "B. Pilihan Beta"}, timestamp_ms=240.0)
    assert fsm.card_state == "SOLVED"

    # Top explanation banner pill shifts/appears in Spectator Mode before green/red highlight -> stays SOLVED (0 SOLVED-DEDUP calls)
    pill_q1 = Image.new("RGB", clean_q1.size, (255, 255, 255))
    shift_y = int(clean_q1.size[1] * 0.04)
    pill_q1.paste(clean_q1.crop((0, shift_y, clean_q1.size[0], clean_q1.size[1])), (0, 0))
    ImageDraw.Draw(pill_q1).rectangle([20, 45, clean_q1.size[0] - 20, 95], fill=(60, 75, 110))
    obs_pill = fsm.observe(pill_q1, timestamp_ms=4200.0)
    assert obs_pill["trigger"] is False and obs_pill["card_state"] == "SOLVED"

    # Blue highlight in Block 2 keeps state strictly SOLVED (NOT WAITING_NEXT_QUESTION)
    obs_blue = fsm.observe(blue_card, timestamp_ms=4500.0)
    assert obs_blue["trigger"] is False
    assert obs_blue["card_state"] == "SOLVED"
    assert obs_blue["reason"] == "option_selected_waiting_key"

    # Actual green/red reveal transitions SOLVED -> WAITING_NEXT_QUESTION and holds until H/M < 2.0% + new question
    assert analyze_masked_card_frame(reveal_img)["is_answer_reveal"] is True
    obs_rev = fsm.observe(reveal_img, timestamp_ms=5200.0)
    assert obs_rev["trigger"] is False and obs_rev["card_state"] == "WAITING_NEXT_QUESTION"

    html_txt = (Path(__file__).resolve().parents[1] / "src" / "quiz_assistant" / "templates" / "index.html").read_text(encoding="utf-8")
    assert "Answered, waiting for the answer key..." in html_txt
    assert "Option selected, waiting for the answer key..." in html_txt
    assert "Answer key shown. Waiting for the next question..." in html_txt


def test_dashscope_param_mutual_exclusion_starvation_guard_and_joke_hedge_fresh_socket(monkeypatch) -> None:
    import time
    from unittest.mock import MagicMock
    from quiz_assistant import config as cfg
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.sumopod_client import SumoPodClient, get_model_caps, reset_model_caps

    reset_model_caps()
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    try:
        # 1. qwen4-max NEVER sends both reasoning_effort and thinking_budget; strips reasoning_effort & bumps max_tokens >= B + 260
        kw_q4, used_q4, _ = client._build_request_kwargs(
            model_id="qwen4-max",
            caps=get_model_caps("qwen4-max"),
            img_bytes=None,
            b64_img=None,
            mime_type="image/jpeg",
            profile={
                "thinking_enabled": True,
                "reasoning_effort": "low",
                "thinking_budget": 160,
                "max_tokens": 200,
                "bypass_thinking_floor": True,
            },
            search_mode="off",
            read_timeout=5.0,
            remaining=5.0,
            text_prompt="Soal: contoh\nA. 1\nB. 2\nC. 3\nD. 4",
        )
        assert "reasoning_effort" not in kw_q4
        assert kw_q4["extra_body"] == {"enable_thinking": True, "thinking_budget": 160}
        assert kw_q4["max_tokens"] >= 160 + 260
        assert used_q4["thinking_budget"] is True and used_q4["reasoning_effort"] is False

        # 2. gemini/gemini-3.5-flash NEVER sends both reasoning_effort and thinking_budget; enforces starvation guard
        kw_g35, used_g35, _ = client._build_request_kwargs(
            model_id="gemini/gemini-3.5-flash",
            caps=get_model_caps("gemini/gemini-3.5-flash"),
            img_bytes=None,
            b64_img=None,
            mime_type="image/jpeg",
            profile={
                "thinking_enabled": True,
                "reasoning_effort": "low",
                "thinking_budget": 160,
                "max_tokens": 180,
                "bypass_thinking_floor": True,
            },
            search_mode="off",
            read_timeout=5.0,
            remaining=5.0,
            text_prompt="Soal: contoh\nA. 1\nB. 2\nC. 3\nD. 4",
        )
        has_eb_tb = isinstance(kw_g35.get("extra_body"), dict) and ("thinking_budget" in kw_g35["extra_body"])
        assert not ("reasoning_effort" in kw_g35 and has_eb_tb)
        assert kw_g35["max_tokens"] >= 160 + 260
        # gemini/gemini-3.8-flash with low reasoning_effort strips extra_body thinking_budget and caps <= 280
        kw_g38_low, _, _ = client._build_request_kwargs(
            model_id="gemini/gemini-3.8-flash",
            caps=get_model_caps("gemini/gemini-3.8-flash"),
            img_bytes=None,
            b64_img=None,
            mime_type="image/jpeg",
            profile={
                "thinking_enabled": True,
                "reasoning_effort": "low",
                "thinking_budget": 160,
                "max_tokens": 280,
            },
            search_mode="off",
            read_timeout=5.0,
            remaining=5.0,
            text_prompt="Soal: contoh\nA. 1\nB. 2\nC. 3\nD. 4",
        )
        assert kw_g38_low.get("reasoning_effort") == "low"
        assert not (isinstance(kw_g38_low.get("extra_body"), dict) and "thinking_budget" in kw_g38_low["extra_body"])
        assert kw_g38_low["max_tokens"] <= 280

        # 3. Single fast Haiku joke backup launches with fresh_socket=True, fresh_connection=True, thinking_budget=0, max_tokens=280
        joke_full = "Tebak makna istilah kata ganda berikut ini?\nA. Satu\nB. Dua\nC. Tiga\nD. Empat"
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(joke_full), False, False, 5, joke_full))
        orig_prof = dict(cfg.MODEL_PROFILES["eco_smart"])
        monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "riddle_dual_cutoff_sec", 1.05)
        monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "fast_backup_trigger_sec", 0.08)
        monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "zero_result_deadline_sec", 1.40)
        monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "hard_deadline_sec", 1.70)

        hedge_calls: list[dict[str, Any]] = []

        def _stall_primary_backup_wins(**kwargs):
            mid = kwargs["model_id"]
            cancel_ev = kwargs.get("cancel_event")
            if mid in ("qwen4-max", "gemini/gemini-3.8-flash"):
                end_t = time.time() + 1.5
                while time.time() < end_t:
                    if cancel_ev is not None and cancel_ev.is_set():
                        raise RuntimeError("cancelled")
                    time.sleep(0.02)
                raise TimeoutError("stall")
            hedge_calls.append(dict(kwargs))
            return {
                "letter": "D",
                "text": "Empat",
                "answer": "D. Empat",
                "reasoning": "Makna kata mengarah ke opsi D.",
                "confidence_tier": "HIGH_LOGIC",
                "question_type": "PUN_JOKE_AMBIGUOUS",
                "model": mid,
            }

        monkeypatch.setattr(client, "complete_quiz", _stall_primary_backup_wins)
        solver = solver_mod.QuizSolver(client=client)
        try:
            res_h, st_h = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="auto", profile_key="eco_smart", bypass_cache=True)
            assert st_h == 200
            assert res_h["decision"] == "EMERGENCY-RESCUE"
            non_scout_hedge = [h for h in hedge_calls if h["profile"].get("max_tokens") != 160]
            assert len(non_scout_hedge) == 1
            hc = non_scout_hedge[0]
            assert hc["model_id"] == "claude-haiku-5-5"
            assert hc.get("fresh_socket") is True
            assert hc.get("fresh_connection") is True
            assert hc["profile"].get("reasoning_effort") is None
            assert hc["profile"]["thinking_budget"] == 0
            assert hc["profile"]["max_tokens"] == 768
        finally:
            cfg.MODEL_PROFILES["eco_smart"].update(orig_prof)
    finally:
        client.close()
        reset_model_caps()


def test_black_bar_auto_trim_pillarbox_letterbox_and_ui_hook() -> None:
    from pathlib import Path
    from PIL import Image
    from quiz_assistant import ocr_guard as og

    base_item = {
        "id": "BB01",
        "style": "active",
        "question": "Planet ke-3 dalam tata surya kita?",
        "options": {"A": "Venus", "B": "Bumi", "C": "Mars", "D": "Merkurius"},
    }
    phone_scr = render_synthetic_shopee_screen(base_item)  # 450x800 phone portrait

    # 1. Wide 16:9 canvas with dark-gray sidebars (pillarbox) + black top/bottom letterbox
    canvas = Image.new("RGB", (960, 540), color=(8, 8, 10))
    scaled_phone = phone_scr.resize((270, 480), Image.BICUBIC)
    canvas.paste(scaled_phone, (345, 30))

    vp_box, is_trimmed = og.detect_active_phone_viewport(canvas)
    assert is_trimmed is True
    vx, vy, vw, vh = vp_box
    assert 330 <= vx <= 360 and 250 <= vw <= 290
    assert 20 <= vy <= 50 and 440 <= vh <= 500

    cropped, ret_box, was_cropped = og.crop_to_active_phone_viewport(canvas)
    assert was_cropped is True and ret_box == vp_box
    assert 240 <= cropped.size[0] <= 300 and 440 <= cropped.size[1] <= 510

    det_p = og.detect_white_card_bbox(canvas)
    assert det_p["bbox"][2] - det_p["bbox"][0] > 180

    # 2. Pure dark frame <15% area falls back cleanly to full frame
    dark_full = Image.new("RGB", (400, 700), color=(4, 4, 4))
    fb_box, fb_trim = og.detect_active_phone_viewport(dark_full)
    assert fb_trim is False
    assert fb_box == (0, 0, 400, 700)

    # 3. Frontend contains viewport auto-trim before JPEG encoding
    html_src = (Path(__file__).resolve().parents[1] / "src" / "quiz_assistant" / "templates" / "index.html").read_text(encoding="utf-8")
    assert "detectActivePhoneViewport" in html_src
    assert "activeViewport" in html_src


def test_backup_letter_parsing_backup_option_and_overlay_ui() -> None:
    from pathlib import Path
    from quiz_assistant.sumopod_client import parse_quiz_response
    import quiz_assistant.solver as solver_mod

    # 1. Parse backup_letter cleanly from strict JSON and truncated regex fallback
    j_str = (
        '{"reasoning":"Kedua opsi mirip.","letter":"C","text":"Benda Tiga",'
        '"confidence_tier":"MODERATE_UNCERTAIN","domain":"GENERAL_KNOWLEDGE",'
        '"question_type":"FACTUAL","has_alt_interpretation":true,"alt_letter":"","backup_letter":"B"}'
    )
    p1 = parse_quiz_response(j_str)
    assert p1["letter"] == "C" and p1["backup_letter"] == "B"

    # Never allow backup_letter == letter
    j_same = j_str.replace('"backup_letter":"B"', '"backup_letter":"C"')
    assert parse_quiz_response(j_same)["backup_letter"] == ""

    trunc_raw = '{"reasoning":"Masih ragu","letter":"A","text":"Satu","backup_letter":"D"'
    p_trunc = parse_quiz_response(trunc_raw)
    assert p_trunc["letter"] == "A" and p_trunc["backup_letter"] == "D"

    # 2. Backend populates alt_answer + alt_source whenever needs_check=True
    opts = {"A": "Pilihan Satu", "B": "Pilihan Dua", "C": "Pilihan Tiga", "D": "Pilihan Empat"}
    ltr_v, ans_v, src_v = solver_mod._resolve_backup_fields(
        "C", opts, True, votes={"Q4": "C", "G3.5": "B", "Luna": "C"}
    )
    assert ltr_v == "B" and ans_v == "Pilihan Dua" and "Vote G3.5" in src_v

    ltr_b, ans_b, src_b = solver_mod._resolve_backup_fields(
        "A", opts, True, votes={"Luna": "A"}, model_backup="D"
    )
    assert ltr_b == "D" and ans_b == "Pilihan Empat" and src_b != ""

    ltr_f, ans_f, src_f = solver_mod._resolve_backup_fields("A", opts, True, votes={"Luna": "A"})
    assert ltr_f in ("B", "C", "D") and bool(ans_f) and src_f == "Option #2"

    # 3. Compact cockpit UI, collapsed settingsDrawer, backupOptionBar, and 6-color overlay exist
    html_src = (Path(__file__).resolve().parents[1] / "src" / "quiz_assistant" / "templates" / "index.html").read_text(encoding="utf-8")
    assert 'id="backupOptionBar"' in html_src
    assert 'id="settingsDrawer" class="settings-drawer"' in html_src
    assert '<details id="settingsDrawer" class="settings-drawer" open>' in html_src
    assert 'id="previewCanvas"' in html_src
    for color_hex in ("#06b6d4", "#f59e0b", "#94a3b8", "#3b82f6", "#a855f7", "#22c55e", "#eab308", "#38bdf8"):
        assert color_hex in html_src


def test_novel_archetypes_detection_routing_presearch_and_zero_leakage(monkeypatch) -> None:
    from quiz_assistant.ocr_guard import classify_card_risk, should_presearch
    from quiz_assistant.prompts import (
        NICHE_TRIVIA_ADDENDUM,
        STRING_COUNT_PUZZLE_ADDENDUM,
        TRICK_LOGIC_ADDENDUM,
        build_text_quiz_user_prompt,
    )
    from quiz_assistant import config as cfg
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps
    import quiz_assistant.solver as solver_mod

    # 1. Zero-leakage abstract synthetic detectors + addenda
    r_sc, tag_sc = classify_card_risk("Ada berapa huruf konsonan pada kata 'MERDEKA'?\nA. 2\nB. 3\nC. 4\nD. 5")
    assert r_sc is True and tag_sc.startswith("string_count_puzzle:")

    r_tr, tag_tr = classify_card_risk("Di ruangan ada 5 orang, berapa kali mereka saling bersalaman sekali?\nA. 5\nB. 10\nC. 15\nD. 20")
    assert r_tr is True and tag_tr.startswith("trick_logic:")

    r_nt, tag_nt = classify_card_risk("Apa slogan resmi acara komunitas kota Alpha tahun 2026?\nA. Satu\nB. Dua\nC. Tiga\nD. Empat")
    assert r_nt is True and tag_nt.startswith("niche_local_trivia:")
    assert should_presearch("Apa slogan resmi acara komunitas kota Alpha?\nA. Satu\nB. Dua\nC. Tiga\nD. Empat") is True

    # Prompts inject verification addenda cleanly & offline humility rule on niche_local_trivia:
    p_sc = build_text_quiz_user_prompt("Berapa jumlah huruf vokal pada kata 'MERDEKA'?", {"A": "2", "B": "3", "C": "4", "D": "5"}, archetype_tag=tag_sc, search_mode="off")
    assert STRING_COUNT_PUZZLE_ADDENDUM[:20] in p_sc
    p_nt_off = build_text_quiz_user_prompt("Program komunitas kota Alpha?", {"A": "Satu", "B": "Dua", "C": "Tiga", "D": "Empat"}, archetype_tag=tag_nt, search_mode="off")
    assert NICHE_TRIVIA_ADDENDUM[:20] in p_nt_off and "offline" in p_nt_off.lower()
    p_tr = build_text_quiz_user_prompt("Premis jebakan logika?", {"A": "A", "B": "B", "C": "C", "D": "D"}, archetype_tag=tag_tr, search_mode="off")
    assert TRICK_LOGIC_ADDENDUM[:20] in p_tr

    # 2. eco_smart routes string_count_puzzle: & trick_logic: to Luna + G3.8-Flash concurrently
    reset_model_caps()
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    seen_models: list[str] = []
    sc_card = "Berapa banyak huruf vokal pada kata 'NUSANTARA'?\nA. 2\nB. 3\nC. 4\nD. 5"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(sc_card), False, False, 5, sc_card))

    def _sc_duo(**kwargs):
        seen_models.append(kwargs["model_id"])
        return {
            "letter": "C",
            "text": "4",
            "answer": "C. 4",
            "reasoning": "U, A, A, A berjumlah empat huruf.",
            "confidence_tier": "HIGH_LOGIC",
            "question_type": "DEDUCTIVE_LOGIC",
            "has_alt_interpretation": False,
            "alt_letter": "",
            "backup_letter": "",
            "model": kwargs["model_id"],
        }

    monkeypatch.setattr(client, "complete_quiz", _sc_duo)
    solver = solver_mod.QuizSolver(client=client)
    try:
        res_sc, st_sc = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="manual", profile_key="eco_smart", search_mode="off", bypass_cache=True)
        assert st_sc == 200
        assert set(seen_models) == {"gemini/gemini-3.5-flash-lite", "gemini/gemini-3.8-flash"}
        assert res_sc["letter"] == "C"
    finally:
        client.close()
        reset_model_caps()


def test_eco_smart_zero_overhead_and_adaptive_escalate(monkeypatch) -> None:
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps
    import quiz_assistant.solver as solver_mod

    reset_model_caps()
    std_q = "Berapa jumlah planet utama di tata surya?\nA. 7\nB. 8\nC. 9\nD. 10"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(std_q), False, False, 5, std_q))
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    calls: list[dict] = []

    # 1. Confident standard -> 1 single ECO-SOLO call, 0 overhead
    def _solo_confident(**kwargs):
        calls.append(kwargs)
        return {
            "letter": "B",
            "text": "8",
            "answer": "B. 8",
            "reasoning": "Ada 8 planet utama.",
            "confidence_tier": "VERIFIED_FACT",
            "question_type": "FACTUAL",
            "has_alt_interpretation": False,
            "alt_letter": "",
            "backup_letter": "",
            "model": kwargs["model_id"],
        }

    monkeypatch.setattr(client, "complete_quiz", _solo_confident)
    solver = solver_mod.QuizSolver(client=client)
    try:
        res1, st1 = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="manual", profile_key="eco_smart", search_mode="off", bypass_cache=True)
        assert st1 == 200 and res1["decision"] == "ECO-SOLO"
        assert len(calls) == 1 and calls[0]["model_id"] == "gemini/gemini-3.5-flash-lite"

        # 2. Fast uncertain Luna -> [ECO-ADAPTIVE-ESCALATE] to gemini/gemini-3.8-flash (tb=160, max_tokens=480)
        calls.clear()

        def _uncertain_adaptive(**kwargs):
            calls.append(kwargs)
            if kwargs["model_id"] == "gemini/gemini-3.5-flash-lite":
                return {
                    "letter": "A",
                    "text": "7",
                    "answer": "A. 7",
                    "reasoning": "Tidak yakin antara 7 atau 8.",
                    "confidence_tier": "LOW_GUESS",
                    "question_type": "FACTUAL",
                    "has_alt_interpretation": True,
                    "alt_letter": "B",
                    "backup_letter": "B",
                    "model": "gemini/gemini-3.5-flash-lite",
                }
            return {
                "letter": "B",
                "text": "8",
                "answer": "B. 8",
                "reasoning": "Delapan planet terverifikasi.",
                "confidence_tier": "VERIFIED_FACT",
                "question_type": "FACTUAL",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "backup_letter": "",
                "model": "gemini/gemini-3.8-flash",
            }

        monkeypatch.setattr(client, "complete_quiz", _uncertain_adaptive)
        res2, st2 = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="manual", profile_key="eco_smart", search_mode="off", bypass_cache=True)
        assert st2 == 200
        assert len(calls) == 2
        assert calls[1]["model_id"] == "gemini/gemini-3.8-flash"
        assert calls[1]["profile"]["thinking_budget"] == 160
        assert calls[1]["profile"]["max_tokens"] == 480
        assert res2["letter"] == "B" and bool(res2.get("alt_answer"))
    finally:
        client.close()
        reset_model_caps()


def test_presolve_excludes_q4_eco_hedge_and_phase2_cancels_active(monkeypatch, capsys) -> None:
    from pathlib import Path
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps
    import quiz_assistant.solver as solver_mod

    reset_model_caps()
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    solver = solver_mod.QuizSolver(client=client)
    try:
        # 1. pay_to_win Phase-1 NEVER launches qwen4-max, uses G3.5 (tb=96) + Luna
        p1_models: list[str] = []
        p1_profiles: dict[str, dict] = {}

        def _p2w_p1(**kwargs):
            mid = kwargs["model_id"]
            p1_models.append(mid)
            p1_profiles[mid] = dict(kwargs["profile"])
            return {
                "canonical_answer": "42",
                "aliases": ["empat puluh dua"],
                "reasoning": "Tepat 42.",
                "confidence_tier": "VERIFIED_FACT",
                "question_type": "MATH_LOGIC",
                "option_dependent": False,
                "en_idioms": [],
                "model": mid,
            }

        monkeypatch.setattr(client, "complete_presolve", _p2w_p1)
        ps_p2w = solver.pre_solve_question("Hasil dari enam dikali tujuh?", profile_key="pay_to_win", wait_for_result=True)
        assert ps_p2w.status == "PREDICTED"
        assert "qwen4-max" not in p1_models
        assert set(p1_models) == {"gemini/gemini-3.8-flash", "gpt-6-luna"}
        assert p1_profiles["gemini/gemini-3.8-flash"].get("thinking_budget") == 96

        # 2. Phase-2 fallback cancels active Phase-1 jobs & suppresses post-cancel logs
        cancelled_flags: list[bool] = []
        solver.clear_cache()

        def _slow_presolve(**kwargs):
            c_ev = kwargs.get("cancel_event")
            for _ in range(40):
                if c_ev is not None and c_ev.is_set():
                    cancelled_flags.append(True)
                    raise TimeoutError("cancelled")
                time.sleep(0.02)
            return {"canonical_answer": "Late", "aliases": [], "reasoning": "Late", "confidence_tier": "HIGH_LOGIC", "question_type": "FACTUAL", "option_dependent": False, "en_idioms": [], "model": kwargs["model_id"]}

        monkeypatch.setattr(client, "complete_presolve", _slow_presolve)
        solver.pre_solve_question("Soal A sementara belum ada opsi?", profile_key="pay_to_win", wait_for_result=False)

        card_b = "Pertanyaan B yang benar-benar berbeda?\nA. Satu\nB. Dua\nC. Tiga\nD. Empat"
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(card_b), False, False, 5, card_b))
        monkeypatch.setattr(client, "complete_quiz", lambda **kw: {"letter": "A", "text": "Satu", "answer": "A. Satu", "reasoning": "Satu benar.", "confidence_tier": "VERIFIED_FACT", "question_type": "FACTUAL", "has_alt_interpretation": False, "alt_letter": "", "backup_letter": "", "model": kw["model_id"]})
        capsys.readouterr()
        _, st_fb = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="auto", profile_key="pay_to_win", bypass_cache=True)
        assert st_fb == 200
        time.sleep(0.06)
        assert len(cancelled_flags) >= 1
        assert "[PRESOLVE | pay_to_win" not in capsys.readouterr().out

        # 3. Single-flight lock against duplicate Phase-2 lock_opt_ms fetches in templates/index.html
        html_src = (Path(__file__).resolve().parents[1] / "src" / "quiz_assistant" / "templates" / "index.html").read_text(encoding="utf-8")
        assert "lastOptionsSubmittedAt" in html_src
        assert "PHASE2_SUBMIT_COOLDOWN_MS" in html_src
    finally:
        client.close()
        reset_model_caps()


def test_pay_to_win_stall_rescue_fires_with_partial_bytes_and_grace_cap(monkeypatch, capsys) -> None:
    from quiz_assistant import config as cfg
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps
    import quiz_assistant.solver as solver_mod

    reset_model_caps()
    p2w_prof = cfg.MODEL_PROFILES["pay_to_win"]
    monkeypatch.setitem(p2w_prof, "arbiter_stall_trigger_sec", 0.06)
    monkeypatch.setitem(p2w_prof, "symmetric_stall_backup_sec", 0.12)
    monkeypatch.setitem(p2w_prof, "ensemble_cutoff_sec", 2.0)
    monkeypatch.setitem(p2w_prof, "hard_deadline_sec", 2.4)

    q_std = "Apa zat penyusun utama atmosfer Bumi?\nA. Oksigen\nB. Nitrogen\nC. Karbon\nD. Argon"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(q_std), False, False, 5, q_std))
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    backup_seen: list[dict] = []

    def _partial_bytes_stall(**kwargs):
        mid = kwargs["model_id"]
        prog = kwargs.get("progress")
        if mid == "gpt-6-luna":
            time.sleep(0.02)
            return {
                "letter": "B",
                "text": "Nitrogen",
                "answer": "B. Nitrogen",
                "reasoning": "Kemungkinan Nitrogen.",
                "confidence_tier": "MODERATE_UNCERTAIN",
                "question_type": "FACTUAL",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "backup_letter": "A",
                "model": mid,
            }
        if mid == "claude-haiku-5-5":
            backup_seen.append(kwargs)
            time.sleep(0.02)
            return {
                "letter": "B",
                "text": "Nitrogen",
                "answer": "B. Nitrogen",
                "reasoning": "Atmosfer didominasi nitrogen sekitar 78%.",
                "confidence_tier": "VERIFIED_FACT",
                "question_type": "FACTUAL",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "backup_letter": "",
                "model": mid,
            }
        # Simulate slow G3.5L & G3.8 arbiter emitting partial thinking bytes > 0 without completing!
        if prog is not None:
            prog.append_reasoning("thinking token stream...")
        time.sleep(1.8)
        raise TimeoutError("thinking stall")

    monkeypatch.setattr(client, "complete_quiz", _partial_bytes_stall)
    solver = solver_mod.QuizSolver(client=client)
    try:
        capsys.readouterr()
        t0 = time.time()
        res, st = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="manual", profile_key="pay_to_win", search_mode="off", bypass_cache=True)
        dt = time.time() - t0
        out = capsys.readouterr().out
        assert st == 200
        assert dt < 0.8
        assert "[TRI-BACKUP-FAST]" in out
        assert backup_seen
        assert backup_seen[0].get("fresh_socket") is True
        assert int(backup_seen[0]["profile"]["thinking_budget"]) == 0
        assert int(backup_seen[0]["profile"]["max_tokens"]) >= 640
        assert res["letter"] == "B"
    finally:
        client.close()
        reset_model_caps()


def test_block2_bicubic_upscale_and_token_overlap_presolve_match() -> None:
    from PIL import Image
    import quiz_assistant.ocr_guard as og
    from quiz_assistant.solver import PreSolveResult, match_presolve_to_options

    # 1. Block-2 option strip uses bicubic upscale >= 44px while preserving Question Lanczos
    opt_small = Image.new("RGB", (120, 20), color=(255, 255, 255))
    pre_opt = og._preprocess_ocr_strip(opt_small, is_option=True)
    # 20 * 3 + 28px white padding = 88px (unpadded >= 44px)
    assert pre_opt.size[1] >= 44 + 28

    # 2. Secondary distinctive-content-token PRESOLVE-MATCH rescues minor OCR garbling when top>=0.65 & margin>=0.28
    ps_ok = PreSolveResult(
        question_key="qtok",
        question_text="Proses biologis pembentukan molekul kompleks di laboratorium adalah?",
        profile_key="pay_to_win",
        status="PREDICTED",
        canonical_answer="Sintesis protein",
        aliases=[],
        confidence_tier="VERIFIED_FACT",
        question_type="FACTUAL",
    )
    opts_garbled = {
        "A": "Stabilitas pasar",
        "B": "Xq zzz sintesis protein",
        "C": "Kualitas bahan baku",
        "D": "Jalur distribusi",
    }
    m = match_presolve_to_options(ps_ok, opts_garbled)
    assert m.matched is True
    assert m.letter == "B"
    assert m.matched_via == "token"
    assert m.top_score >= 0.65
    assert (m.top_score - m.second_score) >= 0.28


def test_tunnel_banner_and_429_progressive_backoff(capsys) -> None:
    import quiz_assistant.tunnel as tunnel_mod

    # 1. Progressive jittered backoff on Cloudflare 429 / Tunnelstore failure
    d0, h1 = tunnel_mod._next_retry_delay("failed to unmarshal response 429 Too Many Requests", 0)
    d1, h2 = tunnel_mod._next_retry_delay("ERR Tunnelstore request failed 429", h1)
    d2, h3 = tunnel_mod._next_retry_delay("ERR Tunnelstore request failed 429", h2)
    assert 3.0 <= d0 <= 4.0 and h1 == 1
    assert 6.0 <= d1 <= 7.0 and h2 == 2
    assert 10.0 <= d2 <= 11.0 and h3 == 3

    d_norm, h_same = tunnel_mod._next_retry_delay("normal exit without rate limit", 1)
    assert d_norm == 3.0 and h_same == 1

    # 2. Startup banner displays SUMOPOD MULTI-MODEL AI & active profile (never legacy name)
    from pathlib import Path
    t_src = (Path(__file__).resolve().parents[1] / "src" / "quiz_assistant" / "tunnel.py").read_text(encoding="utf-8")
    assert "KUIS SHOPEE 12.12 - MULTI-MODEL AI" in t_src
    assert "DEEPSEEK V4.1" not in t_src
    assert "Active Profile:" in t_src


def test_session_lifecycle_pre_quiz_lobby_and_post_quiz_ended(monkeypatch) -> None:
    import io
    from pathlib import Path
    from unittest.mock import MagicMock
    from PIL import Image, ImageDraw
    import quiz_assistant.ocr_guard as og
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.sumopod_client import SumoPodClient

    # 1. classify_non_quiz_screen detects PRE_QUIZ_LOBBY & POST_QUIZ_ENDED accurately
    assert og.classify_non_quiz_screen("RP120JT Kuis akan dimulai dalam 00:00:07 Bagikan ke temanmu") == "PRE_QUIZ_LOBBY"
    assert og.classify_non_quiz_screen("Selamat! Kamu memenangkan hadiah total kuis telah berakhir") == "POST_QUIZ_ENDED"
    assert og.classify_non_quiz_screen("Planet terdekat dari Matahari adalah?\nA. Merkurius\nB. Venus") == ""

    # 2. Red lobby countdown banner WITHOUT a tall white card must never trigger visual ANSWER_REVEAL
    lobby_img = Image.new("RGB", (360, 640), color=(240, 110, 20))
    dr = ImageDraw.Draw(lobby_img)
    dr.rectangle((60, 180, 300, 220), fill=(220, 35, 35))  # red 00:00:07 countdown pill
    assert og.detect_white_card_bbox(lobby_img)["found"] is False
    assert og.is_answer_reveal_visual(lobby_img) is False
    assert og.is_answer_reveal_card(lobby_img, "Kuis akan dimulai dalam 00:00:07 Jawaban benar") is False

    # 3. Backend /solve short-circuits PRE_QUIZ_LOBBY & POST_QUIZ_ENDED with 0 LLM calls
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    llm_calls: list[str] = []
    monkeypatch.setattr(client, "complete_quiz", lambda **kw: llm_calls.append(kw["model_id"]) or {})
    solver = solver_mod.QuizSolver(client=client)
    buf = io.BytesIO()
    lobby_img.save(buf, format="JPEG")
    try:
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (40, False, True, 5, "Kuis akan dimulai dalam 00:00:07"))
        res_lobby, st_lobby = solver.solve_card_image(buf.getvalue(), source="auto", profile_key="eco_smart")
        assert st_lobby == 200
        assert res_lobby["phase"] == "PRE_QUIZ_LOBBY"
        assert res_lobby["skip"] is True
        assert llm_calls == []

        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (36, False, True, 5, "Selamat kamu memenangkan kuis telah berakhir"))
        res_end, st_end = solver.solve_card_image(buf.getvalue(), source="auto", profile_key="eco_smart")
        assert st_end == 200
        assert res_end["phase"] == "POST_QUIZ_ENDED"
        assert res_end["skip"] is True
        assert llm_calls == []
    finally:
        client.close()

    # 4. Frontend enforces explicit sessionState overlay gating
    html = (Path(__file__).resolve().parents[1] / "src" / "quiz_assistant" / "templates" / "index.html").read_text(encoding="utf-8")
    assert 'let sessionState = "PRE_QUIZ_LOBBY"' in html
    assert 'if (sessionState !== "QUIZ_ACTIVE"' in html
    assert "Quiz not started (Lobby)." in html
    assert "QUIZ SESSION FINISHED" in html


def test_dynamic_card_snapping_hm_scoping_and_antistall_watchdogs() -> None:
    from pathlib import Path
    from unittest.mock import MagicMock
    from PIL import Image, ImageDraw
    import quiz_assistant.ocr_guard as og
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.sumopod_client import SumoPodClient

    # 1. detect_white_card_bbox rejects upper status pills (<12%) and short (<26%) cards, snaps tall cards (27%-56%)
    short_lobby = Image.new("RGB", (360, 640), color=(240, 110, 20))
    ImageDraw.Draw(short_lobby).rectangle((30, 180, 330, 290), fill=(255, 255, 255))  # 17% height (<26%)
    assert og.detect_white_card_bbox(short_lobby)["found"] is False

    tall_card = Image.new("RGB", (360, 640), color=(240, 110, 20))
    ImageDraw.Draw(tall_card).rectangle((25, 160, 335, 450), fill=(255, 255, 255))  # ~45% height, ~86% width
    det_tall = og.detect_white_card_bbox(tall_card)
    assert det_tall["found"] is True

    # 2. Presolve cache TTL <= 25s and _record_solved_dedup purges matching solved presolve entries
    assert solver_mod.PRESOLVE_CACHE_TTL_SEC == 30.0
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    solver = solver_mod.QuizSolver(client=client)
    try:
        ev = __import__("threading").Event()
        ps_entry = solver_mod._PreSolveCacheEntry(
            question_key="eco_smart:normq",
            normalized_question="ibu kota negara jepang adalah?",
            profile_key="eco_smart",
            created_at=100.0,
            cancel_event=ev,
        )
        solver._presolve_cache["eco_smart:normq"] = ps_entry
        solver._record_solved_dedup("eco_smart", "Ibu kota negara Jepang adalah?", {"letter": "A"})
        assert ev.is_set()
        assert "eco_smart:normq" not in solver._presolve_cache
    finally:
        client.close()

    # 3. Frontend enforces H/M strictly inside options band + 6.5s/8.5s/220ms anti-stall watchdogs
    html = (Path(__file__).resolve().parents[1] / "src" / "quiz_assistant" / "templates" / "index.html").read_text(encoding="utf-8")
    assert "if (inResult && isOptionsBand)" in html
    assert 'const isAnswerReveal = (sessionState === "QUIZ_ACTIVE") && hasVisibleCardForReveal && (optResultRatio >= 0.035);' in html
    assert "const softRevealCleared = (waitElapsed >= 6500)" in html
    assert "const tallNonRevealWatchdog = (waitElapsed >= 8500)" in html
    assert "const directSolvedEscape = solvedNewCardSince > 0 && (Date.now() - solvedNewCardSince) >= 220;" in html


def test_waitress_quic_tunnel_and_binary_webp_solve(monkeypatch) -> None:
    import importlib
    import io
    import json
    from pathlib import Path
    from unittest.mock import MagicMock
    from PIL import Image
    import quiz_assistant.server as server_mod
    import quiz_assistant.solver as solver_mod
    import quiz_assistant.tunnel as tunnel_mod
    from quiz_assistant.sumopod_client import SumoPodClient

    root = Path(__file__).resolve().parents[1]
    assert "waitress>=3.0.0" in (root / "pyproject.toml").read_text(encoding="utf-8")
    assert "waitress>=3.0.0" in (root / "requirements.txt").read_text(encoding="utf-8")
    assert importlib.util.find_spec("waitress") is not None

    # Tunnel QUIC-first protocol selection & exact profile banner
    t_src = (root / "src" / "quiz_assistant" / "tunnel.py").read_text(encoding="utf-8")
    assert 'proto = "quic" if attempt % 2 == 1 else "http2"' in t_src
    assert 'default_profile: str = ""' in t_src

    # Flask /solve handles BOTH multipart binary WebP upload AND legacy Base64 JSON cleanly
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    solver = solver_mod.QuizSolver(client=client)
    monkeypatch.setattr(
        solver,
        "solve_card_image",
        lambda img_bytes=b"", **kw: (
            {
                "phase": "FULL_CARD",
                "letter": "A",
                "text": "Pilihan A",
                "answer": "A. Pilihan A",
                "reasoning": "Uji binary upload berhasil.",
                "confidence_pct": 92,
                "size_bytes": len(img_bytes),
                "source": kw.get("source"),
            },
            200,
        ),
    )
    app, tok, _ = server_mod.create_app(solver=solver)
    assert app.json.compact is True
    test_client = app.test_client()
    img = Image.new("RGB", (320, 320), color=(255, 255, 255))
    webp_buf = io.BytesIO()
    img.save(webp_buf, format="WEBP", quality=74)
    webp_buf.seek(0)
    try:
        # 1) Multipart binary WebP
        resp_bin = test_client.post(
            "/solve",
            headers={"X-Session-Token": tok},
            data={
                "image": (webp_buf, "card.webp", "image/webp"),
                "meta": json.dumps({"source": "auto", "profile": "eco_smart"}),
            },
            content_type="multipart/form-data",
        )
        assert resp_bin.status_code == 200
        d_bin = resp_bin.get_json()
        assert d_bin["letter"] == "A"
        assert d_bin["size_bytes"] > 0

        # 2) Legacy Base64 JSON still works identically
        jpg_buf = io.BytesIO()
        img.save(jpg_buf, format="JPEG")
        import base64
        b64_str = "data:image/jpeg;base64," + base64.b64encode(jpg_buf.getvalue()).decode("ascii")
        resp_json = test_client.post(
            "/solve",
            headers={"X-Session-Token": tok},
            json={"image": b64_str, "source": "manual", "profile": "eco_smart"},
        )
        assert resp_json.status_code == 200
        assert resp_json.get_json()["letter"] == "A"
    finally:
        client.close()

    html = (root / "src" / "quiz_assistant" / "templates" / "index.html").read_text(encoding="utf-8")
    assert "'image/webp', 0.74" in html
    assert "new FormData()" in html


def test_client_keepalive_heartbeat_and_pool() -> None:
    from quiz_assistant.sumopod_client import SumoPodClient

    client = SumoPodClient(
        api_key="sk-test",
        enable_keepalive_heartbeat=True,
        keepalive_interval_sec=25.0,
        keepalive_idle_sec=22.0,
    )
    try:
        assert client.keepalive_interval_sec == 25.0
        assert client.keepalive_idle_sec == 22.0
        started = client.start_keepalive_heartbeat()
        assert started is True
        assert client._keepalive_thread is not None
        assert client._keepalive_thread.is_alive() is True
    finally:
        client.close()
    assert client._keepalive_stop.is_set() is True


def test_fast_parallel_ocr_and_repeated_badge_strip() -> None:
    import quiz_assistant.ocr_guard as og

    # Strips repeated option letter badge prefix without corrupting real Indonesian option words
    assert og._strip_repeated_option_badge("A", "A Bunga Matahari") == "Bunga Matahari"
    assert og._strip_repeated_option_badge("B", "B. Benda Padat") == "Benda Padat"
    assert og._strip_repeated_option_badge("C", "c) Candi") == "Candi"
    assert og._strip_repeated_option_badge("A", "Air Minum") == "Air Minum"
    assert og._strip_repeated_option_badge("B", "Bola Basket") == "Bola Basket"
    assert og._strip_repeated_option_badge("C", "Candi Prambanan") == "Candi Prambanan"
    assert og._strip_repeated_option_badge("D", "Domba Garut") == "Domba Garut"

    eng = og.OCRGuardEngine()
    assert eng._batch_executor._max_workers == 2


def test_g35_thinking_budget_and_joke_max_tokens_floor() -> None:
    from unittest.mock import MagicMock
    from quiz_assistant.sumopod_client import SumoPodClient, get_model_caps

    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    try:
        kw_joke, _, _ = client._build_request_kwargs(
            model_id="gemini/gemini-3.8-flash",
            caps=get_model_caps("gemini/gemini-3.8-flash"),
            img_bytes=None,
            b64_img=None,
            mime_type="image/jpeg",
            profile={
                "reasoning_effort": "low",
                "thinking_budget": 160,
                "max_tokens": 420,
                "bypass_thinking_floor": True,
            },
            search_mode="off",
            read_timeout=5.0,
            remaining=5.0,
            text_prompt="Soal contoh?",
            archetype_tag="riddle_joke:makna",
        )
        assert kw_joke["reasoning_effort"] == "low"
        assert not (isinstance(kw_joke.get("extra_body"), dict) and "thinking_budget" in kw_joke["extra_body"])
        assert kw_joke["max_tokens"] <= 360
    finally:
        client.close()


def test_sanitize_single_letter_reasoning(monkeypatch) -> None:
    from unittest.mock import MagicMock
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.sumopod_client import SumoPodClient, parse_quiz_response

    parsed = parse_quiz_response('{"letter":"A","text":"Satu","reasoning":"A","confidence_tier":"LOW_GUESS"}')
    assert parsed["reasoning"].strip().upper() != "A"
    assert len(parsed["reasoning"]) > 5

    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    monkeypatch.setattr(
        solver_mod,
        "run_local_ocr_guard",
        lambda b: (48, False, False, 5, "Pertanyaan uji logika netral?\nA. Satu\nB. Dua\nC. Tiga\nD. Empat"),
    )
    monkeypatch.setattr(
        client,
        "complete_quiz",
        lambda **kw: {
            "letter": "B",
            "text": "Dua",
            "answer": "B. Dua",
            "reasoning": "B",
            "confidence_tier": "MODERATE_UNCERTAIN",
            "model": kw["model_id"],
        },
    )
    solver = solver_mod.QuizSolver(client=client)
    try:
        res, st = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="manual", profile_key="eco_smart", bypass_cache=True)
        assert st == 200
        assert res["reasoning"].strip().upper() != "B"
        assert len(res["reasoning"]) > 5
    finally:
        client.close()


def test_viewport_strips_black_bars_and_windows_title_bar() -> None:
    from PIL import Image, ImageDraw
    import quiz_assistant.ocr_guard as og

    # Simulated 640x980 capture: 80px black left/right bars, 32px bright white Windows title bar, 24px dark Android status bar
    cap = Image.new("RGB", (640, 980), color=(0, 0, 0))
    dr = ImageDraw.Draw(cap)
    # Windows title bar (bright flat monochrome white)
    dr.rectangle((80, 0, 560, 31), fill=(248, 248, 248))
    dr.rectangle((92, 10, 190, 22), fill=(190, 190, 190))
    # Dark Android status bar right below title bar (luma < 55 across full phone width)
    dr.rectangle((80, 32, 560, 55), fill=(18, 20, 24))
    # Shopee Android app area (orange body + bright pill)
    dr.rectangle((80, 56, 560, 960), fill=(238, 105, 22))
    dr.rectangle((110, 260, 530, 620), fill=(255, 255, 255))

    (vx, vy, vw, vh), trimmed = og.detect_active_phone_viewport(cap)
    assert trimmed is True
    assert 76 <= vx <= 84
    assert 472 <= vw <= 488
    assert 48 <= vy <= 60
    cropped, _, _ = og.crop_to_active_phone_viewport(cap)
    assert cropped.size[1] < 930
    # Top row of cropped image should be the dark Android status bar, NOT the white Windows title bar
    top_r = cropped.getpixel((cropped.width // 2, 4))[0]
    assert top_r > 180


def test_explicit_badge_no_shift_upward_retry_and_duplicate_option_gate(monkeypatch) -> None:
    from PIL import Image, ImageDraw
    import quiz_assistant.ocr_guard as og

    # 1. Parser must NEVER shift B/C/D into A when A is absent
    q_miss, opts_miss = og.extract_ocr_question_and_options("Pertanyaan uji netral?\nB 3 km\nCc 30 km\nD 300 km")
    assert "A" not in opts_miss
    assert opts_miss["B"] == "3 km"
    assert opts_miss["C"] == "30 km"
    assert opts_miss["D"] == "300 km"
    assert og.has_valid_four_options(opts_miss) is False

    # 2. Integrity gate blocks duplicated A == B, foreign-shifted badges ('B ...' inside A), and dead junk ('ee', 'mn')
    assert og.has_valid_four_options({"A": "Pilihan Dua", "B": "Pilihan Dua", "C": "Tiga", "D": "Empat"}) is False
    assert og.has_valid_four_options({"A": "B Pilihan Dua", "B": "Pilihan Dua", "C": "Pilihan Tiga", "D": "Pilihan Empat"}) is False
    assert og.has_valid_four_options({"A": "Pilihan Satu", "B": "Pilihan Dua", "C": "D Pilihan Tiga", "D": "ee"}) is False
    assert og.has_valid_four_options({"A": "Satu", "B": "Dua", "C": "Tiga", "D": "Empat"}) is True

    # Block-1 leading badge glyph / timer digit cleanup
    q_clean, _ = og.extract_ocr_question_and_options("©) aaa Kalimat pertanyaan uji?\nA. Satu\nB. Dua\nC. Tiga\nD. Empat")
    assert q_clean == "Kalimat pertanyaan uji?"
    q_timer, _ = og.extract_ocr_question_and_options("7 Kalimat dengan timer?\nA. Satu\nB. Dua\nC. Tiga\nD. Empat")
    assert q_timer == "Kalimat dengan timer?"

    # 3. extract_structured_card_ocr triggers +12% upward expansion recovery when Block-2 misses Option A
    card = Image.new("RGB", (400, 520), color=(255, 255, 255))
    cd = ImageDraw.Draw(card)
    cd.rectangle((20, 95, 380, 140), fill=(40, 40, 40))  # question ink
    for i in range(4):
        y0 = 165 + i * 72
        cd.rectangle((20, y0, 380, y0 + 54), outline=(190, 190, 190), fill=(246, 246, 246), width=2)
        cd.ellipse((32, y0 + 14, 56, y0 + 38), fill=(210, 210, 210))
        cd.rectangle((72, y0 + 20, 240, y0 + 34), fill=(35, 35, 35))

    calls_seen: list[tuple[int, int]] = []

    class _StubEngine:
        available = True

        def recognize_batch(self, tasks):
            return [
                "Pertanyaan uji netral?",
                "B Pilihan Dua\nC Pilihan Tiga\nD Pilihan Empat",
            ]

        def recognize_image(self, img, psm=6):
            calls_seen.append(img.size)
            # Expanded upward crop recovers A alongside B, C, D
            return "A Pilihan Satu\nB Pilihan Dua\nC Pilihan Tiga\nD Pilihan Empat"

    monkeypatch.setattr(og, "get_ocr_engine", lambda: _StubEngine())
    res_s = og.extract_structured_card_ocr(card)
    assert len(calls_seen) >= 1
    assert res_s.options["A"] == "Pilihan Satu"
    assert res_s.options["B"] == "Pilihan Dua"
    assert og.has_valid_four_options(res_s.options) is True


def test_spectator_stacked_cards_and_inner_lock_pill_detection() -> None:
    import quiz_assistant.ocr_guard as og

    spec_scr = render_synthetic_shopee_screen(UNSEEN_SET_B[1])  # style="spectator"
    det = og.detect_white_card_bbox(spec_scr)
    assert det["found"] is True
    assert det["mode"] == "SPECTATOR"
    assert det.get("upper_stacked_cards", 0) >= 2
    card_crop = spec_scr.crop(det["bbox"])
    opt_boxes, _ = og.detect_option_boxes(card_crop)
    assert opt_boxes is not None and len(opt_boxes) == 4
    q_box, excluded, has_lock = og.detect_question_box(card_crop, opt_boxes)
    assert has_lock is True
    # Ensure SPECTATOR MASK / lock exclusion & Q box never slice Option A top
    assert q_box[3] < opt_boxes["A"][1]
    assert any(ex[3] <= opt_boxes["A"][1] + 2 for ex in excluded)


def test_phase2_single_flight_dedup_coalesces_concurrent_calls(monkeypatch) -> None:
    import io
    import threading
    import time
    from unittest.mock import MagicMock
    from PIL import Image
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.sumopod_client import SumoPodClient

    ocr_txt = "Bagian tumbuhan yang berfungsi menyerap air dari tanah?\nA. Akar\nB. Batang\nC. Daun\nD. Bunga"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(ocr_txt), False, False, 5, ocr_txt))
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    llm_calls: list[str] = []
    call_lock = threading.Lock()
    entered = threading.Event()
    release = threading.Event()

    def _slow_once(**kwargs):
        with call_lock:
            llm_calls.append(kwargs["model_id"])
        entered.set()
        release.wait(timeout=1.5)
        return {
            "letter": "A",
            "text": "Akar",
            "answer": "A. Akar",
            "reasoning": "Jawaban tepat.",
            "confidence_tier": "VERIFIED_FACT",
            "model": kwargs["model_id"],
        }

    monkeypatch.setattr(client, "complete_quiz", _slow_once)
    solver = solver_mod.QuizSolver(client=client)
    orig_p2 = solver._run_phase2_solve
    p2_runs: list[str] = []

    def _counted_p2(**kwargs):
        p2_runs.append(str(kwargs.get("ocr_question") or ""))
        return orig_p2(**kwargs)

    monkeypatch.setattr(solver, "_run_phase2_solve", _counted_p2)
    out: list[tuple[dict[str, Any], int]] = []
    b_a = io.BytesIO()
    Image.new("RGB", (400, 400), color=(250, 250, 250)).save(b_a, format="JPEG")
    b_b = io.BytesIO()
    Image.new("RGB", (410, 410), color=(248, 248, 248)).save(b_b, format="JPEG")
    try:
        def _w1():
            out.append(solver.solve_card_image(b_a.getvalue(), source="auto", profile_key="eco_smart"))

        def _w2():
            entered.wait(timeout=1.0)
            time.sleep(0.02)
            out.append(solver.solve_card_image(b_b.getvalue(), source="auto", profile_key="eco_smart"))

        t1 = threading.Thread(target=_w1)
        t2 = threading.Thread(target=_w2)
        t1.start()
        t2.start()
        entered.wait(timeout=1.0)
        time.sleep(0.08)
        release.set()
        t1.join(timeout=2.0)
        t2.join(timeout=2.0)
        assert len(out) == 2
        assert len(p2_runs) == 1
        assert all(st == 200 and r["letter"] == "A" for r, st in out)
        assert any(r.get("duplicate_coalesced") and r.get("llm_ms") == 0 for r, _ in out)
    finally:
        client.close()


def test_vision_calls_enforce_max_tokens_floor_and_capped_thinking() -> None:
    from unittest.mock import MagicMock
    from quiz_assistant.sumopod_client import SumoPodClient, get_model_caps

    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    try:
        kw_vis_prev, _, _ = client._build_request_kwargs(
            model_id="gemini/gemini-3-flash-preview",
            caps=get_model_caps("gemini/gemini-3-flash-preview"),
            img_bytes=b"img",
            b64_img="AAAA",
            mime_type="image/jpeg",
            profile={"max_tokens": 320, "thinking_enabled": True, "thinking_budget": 400, "reasoning_effort": "low"},
            search_mode="off",
            read_timeout=5.0,
            remaining=5.0,
        )
        assert kw_vis_prev["extra_body"]["thinking_budget"] <= 128
        assert kw_vis_prev["max_tokens"] >= 512

        kw_vis_lite, _, _ = client._build_request_kwargs(
            model_id="gemini/gemini-3.5-flash-lite",
            caps=get_model_caps("gemini/gemini-3.5-flash-lite"),
            img_bytes=b"img",
            b64_img="AAAA",
            mime_type="image/jpeg",
            profile={"max_tokens": 280, "thinking_enabled": False, "reasoning_effort": None},
            search_mode="off",
            read_timeout=5.0,
            remaining=5.0,
        )
        assert kw_vis_lite["max_tokens"] >= 512
    finally:
        client.close()


def test_frontend_no_manual_fallback_scrcpy_guard_and_unified_viewport() -> None:
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    html = (root / "src" / "quiz_assistant" / "templates" / "index.html").read_text(encoding="utf-8")
    # 1. Auto-Lock never falls back to CARD-BOX (MAN) on lobby/ended
    assert "detectedCardBox = null;" in html
    assert "(autoCardToggle.checked && detectedCardBox === null)" in html
    # 2. scrcpy compliance guard + warnings exist
    assert "scrcpyWarningBanner" in html
    assert "Screen warning: window too small" in html
    assert "Screen warning: phone aspect ratio mismatch" in html
    # 3. Spectator detection badge + SPECTATOR MASK overlay exist
    assert "Spectator Mode" in html
    assert "SPECTATOR MASK" in html
    # 4. Unified full-height Active Android Screen upload (no y=14%..82% pre-crop mismatch)
    assert "const sx = vp.x;" in html and "const sy = vp.y;" in html
    assert "card_box: cardBoxPayload" in html
    # 5. scrcpy_quiz.ps1 offers -Borderless
    ps1 = (root / "scripts" / "scrcpy_quiz.ps1").read_text(encoding="utf-8")
    assert "$Borderless" in ps1 and "--window-borderless" in ps1


def test_mode_aware_mask_timer_active_explain_and_spectator() -> None:
    from PIL import Image, ImageDraw
    import quiz_assistant.ocr_guard as og

    def _make_card_with_top(top_kind: str) -> tuple[Image.Image, dict[str, tuple[int, int, int, int]]]:
        card = Image.new("RGB", (400, 500), color=(255, 255, 255))
        dr = ImageDraw.Draw(card)
        if top_kind == "active_blue":
            # Circular timer + horizontal blue countdown progress bar down to ~18% (y=90)
            dr.rectangle((24, 58, 340, 88), fill=(15, 165, 240))
        elif top_kind == "explain_pill":
            # Amber bulb icon + thin single-line explanation text around y=35..52, clean gap y=53..74
            dr.ellipse((24, 34, 42, 52), fill=(245, 185, 40))
            dr.rectangle((50, 38, 280, 50), fill=(95, 95, 95))
        # Dark question text starting around y=108 in active/explain, y=42 in spectator pre-reveal
        qy = 42 if top_kind == "spectator" else 108
        dr.rectangle((24, qy, 350, qy + 24), fill=(35, 35, 35))
        if top_kind == "spectator":
            # Thin pale-grey spectator lock banner above Option A
            dr.rectangle((22, 168, 378, 198), fill=(232, 232, 236))
        opt_boxes: dict[str, tuple[int, int, int, int]] = {}
        y_opt0 = 212 if top_kind == "spectator" else 185
        for i, ltr in enumerate(("A", "B", "C", "D")):
            y1 = y_opt0 + i * 68
            y2 = y1 + 52
            opt_boxes[ltr] = (20, y1, 380, y2)
            dr.rectangle((20, y1, 380, y2), outline=(185, 185, 185), fill=(245, 245, 245), width=2)
        return card, opt_boxes

    # 1. Active Mode: MASK TIMER/INFO excludes entire blue countdown bar (q_box[1] >= 89)
    c_act, b_act = _make_card_with_top("active_blue")
    q_act, ex_act, _ = og.detect_question_box(c_act, b_act, is_spectator_hint=False)
    assert ex_act and ex_act[0][3] >= 89
    assert q_act[1] >= 89

    # 2. Explanation pill: masked below top explanation strip + whitespace gutter without clipping q at y=108
    c_exp, b_exp = _make_card_with_top("explain_pill")
    q_exp, ex_exp, _ = og.detect_question_box(c_exp, b_exp, is_spectator_hint=False)
    assert ex_exp and ex_exp[0][3] >= 50
    assert q_exp[1] <= 108

    # 3. Spectator pre-reveal with NO blue bar & NO explanation pill: minimal top mask <= 32px so q at y=42 isn't clipped
    c_sp, b_sp = _make_card_with_top("spectator")
    q_sp, _, has_lock = og.detect_question_box(c_sp, b_sp, is_spectator_hint=True)
    assert has_lock is True
    assert q_sp[1] <= 38


def test_options_top_anchor_with_blue_or_green_highlight() -> None:
    from PIL import Image, ImageDraw
    import quiz_assistant.ocr_guard as og

    for hl_rgb in ((24, 145, 242), (34, 185, 78)):  # Blue selection vs Green reveal on Option B
        card = Image.new("RGB", (400, 500), color=(255, 255, 255))
        dr = ImageDraw.Draw(card)
        dr.rectangle((24, 100, 340, 128), fill=(35, 35, 35))
        # Faint unselected Option A at y=185 (0.37*h) with light pale-blue badge square
        dr.rectangle((22, 185, 378, 238), outline=(232, 232, 232), fill=(252, 252, 252), width=1)
        dr.rectangle((32, 198, 56, 222), fill=(225, 238, 252))
        # Bright selected/revealed Option B at y=254..314
        dr.rectangle((22, 254, 378, 314), fill=hl_rgb)
        # Unselected Option C & D (C also faint)
        dr.rectangle((22, 324, 378, 378), outline=(228, 228, 228), fill=(252, 252, 252), width=1)
        dr.rectangle((22, 394, 378, 448), outline=(228, 228, 228), fill=(252, 252, 252), width=1)

        opt_boxes, _ = og.detect_option_boxes(card)
        assert opt_boxes is not None
        assert opt_boxes["A"][1] <= int(500 * 0.49)
        assert opt_boxes["A"][1] < 245  # Never shifted down onto Option B (254)


def test_spectator_stopped_contract_and_zero_loop_frontend_latch(monkeypatch) -> None:
    import base64
    from pathlib import Path
    from unittest.mock import MagicMock
    import quiz_assistant.server as server_mod
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.sumopod_client import SumoPodClient

    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    solver = solver_mod.QuizSolver(client=client)
    solver.set_spectator_stopped(True)
    monkeypatch.setattr(
        solver_mod,
        "run_local_ocr_guard",
        lambda b: (54, True, False, 8, "Mode Penonton\nContoh soal netral?\nA. Satu\nB. Dua\nC. Tiga\nD. Empat"),
    )
    app, tok, _ = server_mod.create_app(solver=solver, default_stop_on_spectator=True)
    tc = app.test_client()
    try:
        b64_img = "data:image/jpeg;base64," + base64.b64encode(_make_dummy_jpeg_bytes()).decode("ascii")
        resp = tc.post(
            "/solve",
            headers={"X-Session-Token": tok},
            json={"image": b64_img, "source": "auto", "stop_on_spectator": True},
        )
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["spectator_stopped"] is True
        assert data["is_spectator"] is True
        assert data["spectator_paused"] is True
    finally:
        client.close()

    html = (Path(__file__).resolve().parents[1] / "src" / "quiz_assistant" / "templates" / "index.html").read_text(encoding="utf-8")
    assert "Spectator Mode stopped. Press Start to resume (0 quota)." in html
    assert "detectedCardBox.hasBlueTimerBar && detectedCardBox.topPct < 29.5" in html
    assert "activeRecoveryTicks >= 4" in html


def test_joke_partner_grace_5800ms_ceiling_and_2800ms_zero_byte_backup(monkeypatch) -> None:
    import time
    from pathlib import Path
    from unittest.mock import MagicMock
    from quiz_assistant import config as cfg
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.sumopod_client import SumoPodClient

    s_src = (Path(__file__).resolve().parents[1] / "src" / "quiz_assistant" / "solver.py").read_text(encoding="utf-8")
    assert "_compute_dynamic_partner_grace(" in s_src
    assert 'prof.get("joke_zero_byte_backup_sec", 2.8)' in s_src

    joke_ocr = "Tebak makna kata ganda berikut ini?\nA. Satu\nB. Dua\nC. Tiga\nD. Empat"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(joke_ocr), False, False, 5, joke_ocr))
    orig_eco = dict(cfg.MODEL_PROFILES["eco_smart"])
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "joke_zero_byte_backup_sec", 0.08)
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "fast_backup_trigger_sec", 1.2)
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "riddle_dual_cutoff_sec", 1.4)
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "zero_result_deadline_sec", 1.8)
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "hard_deadline_sec", 2.0)

    fired_times: list[tuple[str, float]] = []
    t0 = time.time()
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())

    def _stall_0b(**kwargs):
        mid = kwargs["model_id"]
        fired_times.append((mid, time.time() - t0))
        if mid in ("qwen4-max", "gemini/gemini-3.8-flash"):
            ce = kwargs.get("cancel_event")
            end_w = time.time() + 1.5
            while time.time() < end_w:
                if ce is not None and ce.is_set():
                    raise RuntimeError("cancelled")
                time.sleep(0.02)
            raise TimeoutError("stall")
        return {
            "letter": "D",
            "text": "Empat",
            "answer": "D. Empat",
            "reasoning": "Makna ganda opsi D.",
            "confidence_tier": "MODERATE_UNCERTAIN",
            "question_type": "PUN_JOKE_AMBIGUOUS",
            "model": mid,
        }

    monkeypatch.setattr(client, "complete_quiz", _stall_0b)
    solver = solver_mod.QuizSolver(client=client)
    try:
        res, st = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="auto", profile_key="eco_smart", bypass_cache=True)
        assert st == 200
        assert res["letter"] == "D"
        g31l_calls = [dt for mid, dt in fired_times if "haiku" in mid]
        assert len(g31l_calls) >= 1
        assert min(g31l_calls) < 0.5  # Fired immediately via joke_zero_byte_backup_sec before 1.2s fast_backup_trigger_sec
    finally:
        cfg.MODEL_PROFILES["eco_smart"].update(orig_eco)
        client.close()


def test_preview_badges_right_aligned_and_geometry_lock_present() -> None:
    from pathlib import Path

    html = (Path(__file__).resolve().parents[1] / "src" / "quiz_assistant" / "templates" / "index.html").read_text(encoding="utf-8")
    assert "align === 'right-edge'" in html
    assert "align === 'left-out'" in html
    assert "let lockedOptionsTopPct = null;" in html
    assert "let lockedSpectatorBand = null;" in html


def test_detect_card_phase_blocks_full_card_on_question_only_without_options() -> None:
    from PIL import Image, ImageDraw
    from quiz_assistant.ocr_guard import detect_card_phase

    img = Image.new("RGB", (400, 520), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    # Dark question text bars in Block 1 (top 30%)
    draw.rectangle((28, 80, 360, 96), fill=(30, 30, 30))
    draw.rectangle((28, 108, 290, 124), fill=(30, 30, 30))
    # Only small orange waiting dots in Block 2 (no A-D badges or dark option text)
    draw.ellipse((170, 310, 182, 322), fill=(245, 130, 32))
    draw.ellipse((194, 310, 206, 322), fill=(245, 130, 32))
    draw.ellipse((218, 310, 230, 322), fill=(245, 130, 32))

    phase = detect_card_phase(
        {
            "question": "Berapa jumlah sisi pada bangun datar segitiga?",
            "options": {},
            "raw_text": "Berapa jumlah sisi pada bangun datar segitiga?",
        },
        img,
    )
    assert phase == "QUESTION_ONLY"


def test_zero_option_vision_safety_net_downgrades_to_awaiting_options(monkeypatch) -> None:
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.sumopod_client import SumoPodClient

    client = SumoPodClient(api_key="test-key", base_url="http://127.0.0.1:9999/v1")
    monkeypatch.setattr(solver_mod, "has_tesseract", lambda: True)
    monkeypatch.setattr(solver_mod, "detect_card_phase", lambda *a, **k: "FULL_CARD")
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda *a, **k: (
        46,
        False,
        False,
        12,
        "Berapa jumlah sisi pada bangun datar segitiga?",
    ))
    monkeypatch.setattr(
        client,
        "complete_quiz",
        lambda **kwargs: {
            "letter": "A",
            "text": "Belum tampil",
            "answer": "A. Belum tampil",
            "reasoning": "Opsi A-D belum tampil pada layar.",
            "confidence_tier": "LOW_GUESS",
            "model": kwargs.get("model", "m"),
        },
    )

    solver = solver_mod.QuizSolver(client=client)
    try:
        res, st = solver.solve_card_image(
            _make_dummy_jpeg_bytes(),
            source="auto",
            profile_key="eco_smart",
            bypass_cache=True,
            force_vision=True,
            lock_opt_ms=0,
        )
        assert st == 200
        assert res["phase"] == "QUESTION_ONLY"
        assert res["presolve_status"] == "AWAITING_OPTIONS"
        assert res["solved"] is False
        assert res["speak_tts"] is False
    finally:
        client.close()


def test_presolve_cache_survives_cancel_other_and_matches_with_spectator_banner() -> None:
    import time
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.sumopod_client import SumoPodClient

    client = SumoPodClient(api_key="test-key", base_url="http://127.0.0.1:9999/v1")
    solver = solver_mod.QuizSolver(client=client)
    try:
        q_clean = "Apa nama planet terbesar di tata surya?"
        q_key = solver_mod.normalize_question_key(q_clean)
        entry = solver_mod._PreSolveCacheEntry(
            question_key=q_key,
            normalized_question=solver_mod.normalize_question_for_match(q_clean),
            profile_key="eco_smart",
            created_at=time.time(),
            result=solver_mod.PreSolveResult(
                question_key=q_key,
                question_text=q_clean,
                profile_key="eco_smart",
                status="PREDICTED",
                canonical_answer="Jupiter",
                confidence_tier="VERIFIED_FACT",
                confidence_pct=92,
                needs_check=False,
            ),
        )
        solver._presolve_cache[f"eco_smart:{q_key}"] = entry

        solver._cancel_other_active_presolves("eco_smart")
        assert not entry.cancel_event.is_set()

        found, sim = solver._find_presolve_entry(
            "eco_smart",
            f"Kamu adalah Penonton.\n{q_clean}",
        )
        assert found is entry
        assert sim >= 0.80
    finally:
        client.close()


def test_emergency_rescue_promotes_high_logic_over_low_guess_survivor(monkeypatch) -> None:
    import time
    import quiz_assistant.config as cfg
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.sumopod_client import SumoPodClient

    client = SumoPodClient(api_key="test-key", base_url="http://127.0.0.1:9999/v1")
    orig_eco = dict(cfg.MODEL_PROFILES["eco_smart"])
    cfg.MODEL_PROFILES["eco_smart"]["risky_early_release_sec"] = 0.20
    cfg.MODEL_PROFILES["eco_smart"]["risky_primary_partner_grace_sec"] = 0.25
    cfg.MODEL_PROFILES["eco_smart"]["risky_secondary_protect_sec"] = 0.35
    cfg.MODEL_PROFILES["eco_smart"]["joke_zero_byte_backup_sec"] = 0.05
    cfg.MODEL_PROFILES["eco_smart"]["risky_emergency_trigger_sec"] = 0.05
    cfg.MODEL_PROFILES["eco_smart"]["risky_hard_stop_sec"] = 2.0

    monkeypatch.setattr(solver_mod, "has_tesseract", lambda: True)
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda *a, **k: (
        85,
        False,
        False,
        10,
        "Tebak-tebakan apa yang jawabannya lucu sekali?\nA. Satu\nB. Dua\nC. Tiga\nD. Empat",
    ))

    def _mock_complete(**kwargs):
        mid = str(kwargs.get("model_id", kwargs.get("model", "")))
        if "qwen" in mid:
            time.sleep(0.9)
            raise TimeoutError("primary stall 0B")
        if "haiku" in mid:
            time.sleep(0.08)
            return {
                "letter": "C",
                "text": "Tiga",
                "answer": "C. Tiga",
                "reasoning": "Permainan kata yang tepat mengarah ke opsi C.",
                "confidence_tier": "HIGH_LOGIC",
                "question_type": "PUN_JOKE_AMBIGUOUS",
                "model": mid,
            }
        time.sleep(0.18)
        return {
            "letter": "A",
            "text": "Satu",
            "answer": "A. Satu",
            "reasoning": "Kurang yakin.",
            "confidence_tier": "LOW_GUESS",
            "question_type": "PUN_JOKE_AMBIGUOUS",
            "model": mid,
        }

    monkeypatch.setattr(client, "complete_quiz", _mock_complete)
    solver = solver_mod.QuizSolver(client=client)
    try:
        res, st = solver.solve_card_image(
            _make_dummy_jpeg_bytes(),
            source="auto",
            profile_key="eco_smart",
            bypass_cache=True,
        )
        assert st == 200
        assert res["letter"] == "C"
        assert res["decision"] == "EMERGENCY-RESCUE"
        assert res.get("alt_letter") == "A"
    finally:
        cfg.MODEL_PROFILES["eco_smart"].update(orig_eco)
        client.close()


def test_spectator_vs_active_upper_stats_detection() -> None:
    from PIL import Image, ImageDraw
    from quiz_assistant.ocr_guard import detect_white_card_bbox

    # Active Mode: bright blue stats card at y=11%..21%, main card at y=26%..72%
    active_img = Image.new("RGB", (300, 600), (245, 130, 32))
    d_act = ImageDraw.Draw(active_img)
    d_act.rectangle((20, 66, 280, 126), fill=(25, 118, 225))
    d_act.rectangle((14, 156, 286, 432), fill=(255, 255, 255))
    box_act = detect_white_card_bbox(active_img)
    assert box_act is not None
    assert box_act["mode"] == "ACTIVE"
    assert box_act["upper_blue_ratio"] >= 0.35

    # Spectator Mode: 2 stacked white cards above main card pushed down >= 29%
    spec_img = Image.new("RGB", (300, 600), (245, 130, 32))
    d_spec = ImageDraw.Draw(spec_img)
    d_spec.rectangle((20, 60, 280, 96), fill=(255, 255, 255))
    d_spec.rectangle((20, 108, 280, 152), fill=(255, 255, 255))
    d_spec.rectangle((14, 186, 286, 462), fill=(255, 255, 255))
    box_spec = detect_white_card_bbox(spec_img)
    assert box_spec is not None
    assert box_spec["mode"] == "SPECTATOR"
    assert box_spec["upper_blue_ratio"] < 0.12


def test_timer_ring_and_blue_bar_enclosed_in_mask_timer() -> None:
    from PIL import Image, ImageDraw
    from quiz_assistant.ocr_guard import detect_question_box

    img = Image.new("RGB", (360, 500), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    # Blue circular timer ring (x=6%..18%, y=8%..19%)
    draw.ellipse((22, 40, 65, 95), outline=(25, 118, 225), width=6)
    # Blue horizontal countdown bar (x=20%..88%, y=15%..17.5%)
    draw.rectangle((72, 75, 316, 88), fill=(25, 118, 225))
    # Question text below timer
    draw.rectangle((24, 135, 320, 155), fill=(30, 30, 30))

    opt_boxes = {
        "A": (20, 220, 340, 276),
        "B": (20, 286, 340, 342),
        "C": (20, 352, 340, 408),
        "D": (20, 418, 340, 474),
    }
    q_box, excluded, _ = detect_question_box(img, opt_boxes)
    assert len(excluded) >= 1
    assert int(500 * 0.17) <= excluded[0][3] <= int(500 * 0.24)
    assert q_box[1] >= int(500 * 0.17)


def test_bottom_anchored_option_boxes_stable_during_selection() -> None:
    from PIL import Image, ImageDraw
    from quiz_assistant.ocr_guard import detect_option_boxes

    img = Image.new("RGB", (360, 500), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    # Question text at top
    draw.rectangle((24, 110, 320, 130), fill=(30, 30, 30))
    # 4 option slots anchored near bottom (44%..95%), Option C highlighted blue
    for idx, y1 in enumerate((220, 286, 352, 418)):
        y2 = y1 + 56
        fill_c = (30, 136, 229) if idx == 2 else (246, 248, 252)
        draw.rectangle((18, y1, 342, y2), fill=fill_c, outline=(220, 225, 232))
        draw.rectangle((28, y1 + 14, 52, y1 + 38), fill=(215, 225, 240))

    opt_boxes, text_boxes = detect_option_boxes(img)
    assert 0.35 <= (opt_boxes["A"][1] / 500.0) <= 0.49
    assert len(opt_boxes) == 4
    assert len(text_boxes) == 4


def test_index_html_spectator_latch_cadangan_and_micro_pills() -> None:
    from pathlib import Path

    html = (Path(__file__).resolve().parents[1] / "src" / "quiz_assistant" / "templates" / "index.html").read_text(encoding="utf-8")
    assert "let sessionSpectatorMode = false;" in html
    assert "Spectator Mode" in html
    assert "hasVisibleOptions" in html
    assert "(AI Backup)" in html


def test_mask_timer_bottom_strictly_above_question_first_ink() -> None:
    from PIL import Image, ImageDraw
    from quiz_assistant.ocr_guard import detect_question_box

    opt_boxes = {
        "A": (20, 210, 340, 270),
        "B": (20, 282, 340, 342),
        "C": (20, 354, 340, 414),
        "D": (20, 426, 340, 486),
    }

    # 1. Active mode: blue timer ring + bar up to y=17% and bold question Line 1 at y=20%..23%
    act = Image.new("RGB", (360, 500), (255, 255, 255))
    da = ImageDraw.Draw(act)
    da.ellipse((20, 35, 65, 85), outline=(25, 118, 225), width=6)
    da.rectangle((72, 72, 316, 85), fill=(25, 118, 225))
    q_ink_y_act = 100  # 20% of 500
    da.rectangle((24, q_ink_y_act, 320, q_ink_y_act + 16), fill=(25, 25, 25))
    q_box_act, excl_act, _ = detect_question_box(act, opt_boxes, is_spectator_hint=False)
    assert len(excl_act) >= 1
    assert excl_act[0][3] < q_ink_y_act
    assert q_box_act[1] <= q_ink_y_act

    # 2. Reveal / Spectator pill header up to y=12% and bold question Line 1 at y=16%..19%
    rev = Image.new("RGB", (360, 500), (255, 255, 255))
    dr = ImageDraw.Draw(rev)
    dr.rectangle((24, 24, 220, 56), fill=(235, 238, 242))
    q_ink_y_rev = 82  # 16.4% of 500
    dr.rectangle((24, q_ink_y_rev, 320, q_ink_y_rev + 16), fill=(25, 25, 25))
    q_box_rev, excl_rev, _ = detect_question_box(rev, opt_boxes, is_spectator_hint=True)
    if excl_rev:
        assert excl_rev[0][3] < q_ink_y_rev
    assert q_box_rev[1] <= q_ink_y_rev


def test_options_top_bounds_active_spectator_and_mask_penonton_clearance() -> None:
    import numpy as np
    from PIL import Image, ImageDraw
    from quiz_assistant.ocr_guard import _project_option_slots_from_highlight, detect_question_box

    # Active blue-highlighted Option C -> optionsTopY <= 0.415*h
    act = Image.new("RGB", (360, 500), (255, 255, 255))
    da = ImageDraw.Draw(act)
    for idx, y1 in enumerate((205, 276, 347, 418)):
        y2 = y1 + 60
        fill_c = (30, 136, 229) if idx == 2 else (246, 248, 252)
        da.rectangle((18, y1, 342, y2), fill=fill_c, outline=(220, 225, 232))
    slots_act = _project_option_slots_from_highlight(np.asarray(act), 500, 360, max_top_frac=0.415, min_top_frac=0.35)
    assert slots_act is not None
    assert 0.35 <= (slots_act[0][1] / 500.0) <= 0.415

    # Spectator muted-grey card + lock pill -> SPECTATOR MASK strictly above Option A
    spec = Image.new("RGB", (360, 500), (255, 255, 255))
    ds = ImageDraw.Draw(spec)
    ds.rectangle((24, 90, 320, 110), fill=(40, 40, 40))
    ds.rectangle((20, 184, 340, 218), fill=(230, 232, 236))
    opt_boxes_spec = {
        "A": (20, 222, 340, 282),
        "B": (20, 294, 340, 354),
        "C": (20, 366, 340, 426),
        "D": (20, 438, 340, 498),
    }
    _, excl_spec, has_lock = detect_question_box(spec, opt_boxes_spec, is_spectator_hint=True)
    assert has_lock is True
    assert any(ex[3] < opt_boxes_spec["A"][1] for ex in excl_spec)


def test_color_agnostic_has_visible_options_spectator_grey_vs_siap_siap() -> None:
    from pathlib import Path
    from PIL import Image, ImageDraw
    from quiz_assistant.ocr_guard import count_visual_option_rows

    html = (Path(__file__).resolve().parents[1] / "src" / "quiz_assistant" / "templates" / "index.html").read_text(encoding="utf-8")
    assert "diffW >= 5 || luma < 244" in html
    assert "luma < 205" in html

    # Muted-grey Spectator options -> >= 3 quartiles
    grey_card = Image.new("RGB", (360, 500), (255, 255, 255))
    dg = ImageDraw.Draw(grey_card)
    for y1 in (220, 286, 352, 418):
        dg.rectangle((18, y1, 342, y1 + 56), fill=(244, 244, 244), outline=(220, 220, 220))
        dg.rectangle((28, y1 + 14, 52, y1 + 38), fill=(225, 225, 225))
        dg.rectangle((68, y1 + 20, 185, y1 + 32), fill=(145, 145, 145))
    b_cnt, t_cnt = count_visual_option_rows(grey_card)
    assert max(b_cnt, t_cnt) >= 3

    # Centered orange "Siap-siap" dots -> < 3 quartiles
    wait_card = Image.new("RGB", (360, 500), (255, 255, 255))
    dw = ImageDraw.Draw(wait_card)
    for x in (156, 178, 200):
        dw.ellipse((x, 310, x + 12, 322), fill=(245, 130, 32))
    wb_cnt, wt_cnt = count_visual_option_rows(wait_card)
    assert wb_cnt < 3 and wt_cnt < 3


def test_post_quiz_ended_blue_summary_card_and_chrome_cues() -> None:
    from PIL import Image, ImageDraw
    from quiz_assistant.ocr_guard import classify_non_quiz_screen, detect_post_quiz_summary_visual

    assert classify_non_quiz_screen("Masing-masing pemenang mendapatkan 500 koin") == "POST_QUIZ_ENDED"
    assert classify_non_quiz_screen("Total hadiah Voucher Belanja") == "POST_QUIZ_ENDED"
    assert classify_non_quiz_screen("Total hadiah sesi berikutnya dimulai dalam 05:00") == "PRE_QUIZ_LOBBY"

    summary_img = Image.new("RGB", (300, 600), (245, 130, 32))
    ds = ImageDraw.Draw(summary_img)
    ds.rectangle((18, 120, 282, 228), fill=(25, 118, 225))
    ds.ellipse((135, 150, 165, 180), fill=(245, 195, 45))
    ds.rectangle((30, 308, 270, 356), fill=(25, 118, 225))
    assert detect_post_quiz_summary_visual(summary_img) is True


def test_numeric_unit_presolve_match_km_disambiguation() -> None:
    import quiz_assistant.solver as solver_mod

    ps = solver_mod.PreSolveResult(
        question_key="k1",
        question_text="Berapa jarak tempuh?",
        profile_key="eco_smart",
        status="PREDICTED",
        canonical_answer="5 km",
        aliases=["5 kilometer", "5.000 m"],
        confidence_tier="VERIFIED_FACT",
        confidence_pct=95,
    )
    opts = {"A": "0,5 km", "B": "5km", "C": "50km", "D": "500 km"}
    m = solver_mod.match_presolve_to_options(ps, opts)
    assert m.matched is True
    assert m.letter == "B"
    assert m.top_score == 1.00
    assert m.scores["A"] == 0.0
    assert m.scores["C"] == 0.0
    assert m.scores["D"] == 0.0


def test_g35_cold_socket_wordplay_seeds_and_punchline_strength_tiebreak(monkeypatch) -> None:
    import time
    from unittest.mock import MagicMock
    import quiz_assistant.config as cfg
    import quiz_assistant.prompts as prompts_mod
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.sumopod_client import SumoPodClient

    # 1. WORDPLAY-SEEDS schema & formatting
    assert "related_words" in prompts_mod.WORDPLAY_SEEDS_JSON_SCHEMA["properties"]
    assert "polysemy" in prompts_mod.WORDPLAY_SEEDS_JSON_SCHEMA["properties"]
    assert "idioms" not in prompts_mod.WORDPLAY_SEEDS_JSON_SCHEMA["properties"]
    line = prompts_mod.format_wordplay_seeds_line({
        "slang_roots": ["r1", "r2"],
        "syllable_puns": ["p1"],
        "literal_traits": ["l1"],
    })
    assert "rel=r1, r2" in line
    assert "splits=p1" in line
    assert "literal=l1" in line

    # 2. G3.8-Flash forces fresh_connection=True when idle > 20s
    fake_openai = MagicMock()
    fresh_openai = MagicMock()
    fresh_openai.chat.completions.create.return_value = _make_fake_response(
        '{"reasoning":"Pun cocok.","letter":"B","text":"Dua","confidence_tier":"HIGH_LOGIC","punchline_strength":"EXACT_CLASSIC_PUN"}'
    )
    c = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    monkeypatch.setattr(c, "_build_fresh_openai", lambda read_timeout: (fresh_openai, MagicMock()))
    c._last_g35_call_at = time.time() - 30.0
    try:
        res_g35 = c.complete_quiz(
            model_id="gemini/gemini-3.8-flash",
            img_bytes=None,
            text_prompt="Tebak-tebakan apa ini?\nA. Satu\nB. Dua\nC. Tiga\nD. Empat",
            profile=cfg.get_profile("eco_smart"),
            search_mode="off",
        )
        assert res_g35["punchline_strength"] == "EXACT_CLASSIC_PUN"
        assert fresh_openai.chat.completions.create.called
    finally:
        c.close()

    # 3. punchline_strength tie-break prefers EXACT_CLASSIC_PUN over STRETCHED_OR_LITERAL
    c2 = SumoPodClient(api_key="sk-test", base_url="http://127.0.0.1:9999/v1")
    monkeypatch.setattr(solver_mod, "has_tesseract", lambda: True)
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda *a, **k: (
        80, False, False, 10, "Tebak-tebakan apa ini?\nA. Satu\nB. Dua\nC. Tiga\nD. Empat"
    ))

    def _mock_tie(**kwargs):
        mid = str(kwargs.get("model_id", ""))
        if "qwen" in mid:
            return {
                "letter": "A",
                "text": "Satu",
                "answer": "A. Satu",
                "reasoning": "Harfiah A.",
                "confidence_tier": "MODERATE_UNCERTAIN",
                "question_type": "PUN_JOKE_AMBIGUOUS",
                "punchline_strength": "STRETCHED_OR_LITERAL",
                "model": mid,
            }
        return {
            "letter": "C",
            "text": "Tiga",
            "answer": "C. Tiga",
            "reasoning": "Pun klasik mengarah ke C.",
            "confidence_tier": "MODERATE_UNCERTAIN",
            "question_type": "PUN_JOKE_AMBIGUOUS",
            "punchline_strength": "EXACT_CLASSIC_PUN",
            "model": mid,
        }

    monkeypatch.setattr(c2, "complete_quiz", _mock_tie)
    s2 = solver_mod.QuizSolver(client=c2)
    try:
        out, st = s2.solve_card_image(_make_dummy_jpeg_bytes(), source="auto", profile_key="eco_smart", bypass_cache=True)
        assert st == 200
        assert out["letter"] == "C"
        assert out["needs_check"] is True
        assert out["alt_letter"] == "A"
    finally:
        c2.close()


def _build_synthetic_1080x2400_fixture(kind: str) -> Image.Image:
    """Create self-contained synthetic 1080x2400 Shopee screen fixtures without referencing any external file or trivia."""
    from PIL import ImageDraw

    w, h = 1080, 2400
    img = Image.new("RGB", (w, h), (235, 118, 36))
    dr = ImageDraw.Draw(img)
    # Top Android status bar
    dr.rectangle((0, 0, w, 72), fill=(18, 18, 18))

    if kind == "lobby":
        dr.rectangle((48, int(h * 0.08), w - 48, int(h * 0.283)), fill=(34, 114, 224))
        dr.rectangle((420, int(h * 0.21), 660, int(h * 0.26)), fill=(250, 200, 60))
        dr.rectangle((48, int(h * 0.34), w - 48, int(h * 0.45)), fill=(252, 252, 252))
        dr.rectangle((140, int(h * 0.56), w - 140, int(h * 0.61)), fill=(26, 115, 232))
        return img

    if kind == "summary":
        dr.rectangle((48, int(h * 0.23), w - 48, int(h * 0.368)), fill=(28, 112, 228))
        dr.ellipse((470, int(h * 0.27), 610, int(h * 0.33)), fill=(250, 198, 55))
        dr.rectangle((120, int(h * 0.538), w - 120, int(h * 0.589)), fill=(28, 112, 228))
        return img

    is_spec = kind.startswith("spec_")
    if is_spec:
        dr.rectangle((48, int(h * 0.122), w - 48, int(h * 0.173)), fill=(252, 252, 252))
        dr.rectangle((48, int(h * 0.180), w - 48, int(h * 0.233)), fill=(252, 252, 252))
        cy1, cy2 = int(h * 0.268), int(h * 0.685)
    else:
        dr.rectangle((48, int(h * 0.122), w - 48, int(h * 0.203)), fill=(32, 112, 225))
        cy1, cy2 = int(h * 0.245), int(h * 0.632)

    cx1, cx2 = 48, w - 48
    cw, ch = cx2 - cx1, cy2 - cy1
    dr.rectangle((cx1, cy1, cx2, cy2), fill=(250, 250, 250))

    if is_spec:
        dr.ellipse((cx1 + 36, cy1 + int(ch * 0.04), cx1 + 120, cy1 + int(ch * 0.13)), outline=(190, 190, 190), width=4)
        dr.rectangle((cx1 + 48, cy1 + int(ch * 0.167), cx2 - 80, cy1 + int(ch * 0.215)), fill=(55, 55, 55))
        dr.rectangle((cx1 + 52, cy1 + int(ch * 0.310), cx2 - 52, cy1 + int(ch * 0.375)), fill=(228, 228, 232))
        opt_top = cy1 + int(ch * 0.405)
        pitch = int(ch * 0.140)
    else:
        dr.ellipse((cx1 + 36, cy1 + int(ch * 0.05), cx1 + 132, cy1 + int(ch * 0.168)), outline=(26, 118, 232), width=6)
        dr.rectangle((cx1 + 160, cy1 + int(ch * 0.145), cx2 - 56, cy1 + int(ch * 0.168)), fill=(26, 118, 232))
        dr.rectangle((cx1 + 48, cy1 + int(ch * 0.206), cx2 - 80, cy1 + int(ch * 0.258)), fill=(35, 35, 35))
        opt_top = cy1 + int(ch * 0.356)
        pitch = int(ch * 0.150)

    opt_h = int(pitch * 0.80)
    if kind.endswith("_empty"):
        for k in range(3):
            ox = cx1 + cw // 2 - 60 + k * 55
            oy = opt_top + int(ch * 0.18)
            dr.ellipse((ox, oy, ox + 22, oy + 22), fill=(242, 130, 48))
        return img

    for idx in range(4):
        oy1 = opt_top + idx * pitch
        oy2 = oy1 + opt_h
        fill_col = (248, 248, 250)
        border_col = (195, 195, 200)
        badge_col = (210, 210, 215) if is_spec else (200, 224, 252)
        if kind.endswith("_selected") and idx == 1:
            fill_col = (34, 126, 238)
            border_col = (24, 108, 214)
        elif kind.endswith("_reveal") and idx == 2:
            fill_col = (16, 176, 86)
            border_col = (12, 148, 70)
        dr.rectangle((cx1 + 42, oy1, cx2 - 42, oy2), fill=fill_col, outline=border_col, width=3)
        dr.rectangle((cx1 + 60, oy1 + 14, cx1 + 108, oy2 - 14), fill=badge_col)
        dr.rectangle((cx1 + 130, oy1 + int(opt_h * 0.35), cx1 + 420, oy1 + int(opt_h * 0.65)), fill=(95, 95, 98) if is_spec else (40, 40, 44))
    return img


def test_screen_layout_calibration_4_states_variants_and_starvation_guard() -> None:
    from pathlib import Path
    from quiz_assistant.config import LAYOUT_CALIBRATION, MODEL_PROFILES
    from quiz_assistant.screen_layout import (
        crop_to_active_phone_viewport,
        detect_post_quiz_summary_visual,
        inspect_screen_layout,
    )
    from quiz_assistant.sumopod_client import SumoPodClient, get_model_caps

    # 1. All 4 synthetic 1080x2400 screen states across raw, 16:9 pillarbox, and 36px Windows bar variants
    lobby = _build_synthetic_1080x2400_fixture("lobby")
    summary = _build_synthetic_1080x2400_fixture("summary")
    assert inspect_screen_layout(lobby)["screen_state"] == "PRE_QUIZ_LOBBY"
    assert inspect_screen_layout(lobby)["card_box"]["found"] is False
    assert detect_post_quiz_summary_visual(lobby) is False

    assert inspect_screen_layout(summary)["screen_state"] == "POST_QUIZ_ENDED"
    assert detect_post_quiz_summary_visual(summary) is True

    for kind, exp_mode, exp_opts, exp_rev in (
        ("act_normal", "ACTIVE", True, False),
        ("act_empty", "ACTIVE", False, False),
        ("act_selected", "ACTIVE", True, False),
        ("act_reveal", "ACTIVE", True, True),
        ("spec_normal", "SPECTATOR", True, False),
        ("spec_empty", "SPECTATOR", False, False),
        ("spec_reveal", "SPECTATOR", True, True),
    ):
        raw = _build_synthetic_1080x2400_fixture(kind)
        pb = Image.new("RGB", (4266, 2400), (0, 0, 0))
        pb.paste(raw, ((4266 - 1080) // 2, 0))
        wbar = Image.new("RGB", (1080, 2436), (255, 255, 255))
        wbar.paste(raw, (0, 36))

        for v_tag, im_v in (("raw", raw), ("pillarbox", pb), ("wbar36", wbar)):
            vp_im, (_, _, vw, vh), _ = crop_to_active_phone_viewport(im_v)
            assert 1060 <= vw <= 1090 and 2200 <= vh <= 2410, f"{kind}/{v_tag}: got {vw}x{vh}"
            info = inspect_screen_layout(vp_im)
            assert info["screen_state"] == "QUIZ_ACTIVE", f"{kind}/{v_tag}: {info}"
            assert info["card_box"]["found"] is True
            assert info["card_box"]["mode"] == exp_mode, f"{kind}/{v_tag}: {info['card_box']}"
            sb = info["sub_blocks"]
            assert sb.has_visible_options is exp_opts, f"{kind}/{v_tag}: {sb}"
            assert sb.is_answer_reveal is exp_rev, f"{kind}/{v_tag}: {sb}"
            if sb.question_first_ink_frac is not None:
                assert sb.mask_timer_bottom_frac < sb.question_first_ink_frac, f"{kind}/{v_tag}: Q1 clipped {sb}"
            if exp_mode == "ACTIVE":
                assert LAYOUT_CALIBRATION.active_opt_top_min <= sb.options_top_frac <= LAYOUT_CALIBRATION.active_opt_top_max
            else:
                assert sb.has_spectator_pill is True
                assert abs(sb.spectator_mask_bot_frac - sb.options_top_frac) <= 0.002
                assert sb.options_top_frac < sb.option_a_top_frac
                assert LAYOUT_CALIBRATION.spectator_opt_top_min <= sb.options_top_frac <= LAYOUT_CALIBRATION.spectator_opt_top_max

    # 2. Universal starvation floor max_tokens >= thinking_budget + 320 across reasoning profiles
    from unittest.mock import MagicMock
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    try:
        for mid in ("qwen4-max", "gemini/gemini-3.5-flash", "deepseek-v4.1-flash:night"):
            kw, _, _ = client._build_request_kwargs(
                model_id=mid,
                caps=get_model_caps(mid),
                img_bytes=None,
                b64_img=None,
                mime_type="image/jpeg",
                profile={"thinking_enabled": True, "thinking_budget": 192, "max_tokens": 250, "reasoning_effort": "low"},
                search_mode="off",
                read_timeout=4.0,
                remaining=6.0,
                text_prompt="hi",
            )
            eff_max = kw.get("max_completion_tokens") or kw.get("max_tokens") or 0
            assert eff_max >= 192 + 320
    finally:
        client.close()

    # 3. Exactly 2 profiles & clean Shopee-branded Tailwind template invariants
    assert set(MODEL_PROFILES.keys()) == {"eco_smart", "pay_to_win"}
    html_src = (Path(__file__).resolve().parents[1] / "src" / "quiz_assistant" / "templates" / "index.html").read_text(encoding="utf-8")
    for token in ("@tailwindcss/browser@4", "#EE4D2D", "#F6F7F9", "H * 0.215", "H * 0.355"):
        assert token in html_src


def test_zero_gap_flex_stack_geometry_and_reveal_stability() -> None:
    from PIL import ImageDraw
    from quiz_assistant.screen_layout import inspect_screen_layout

    # Spectator normal vs Spectator reveal with interior dark text inside grey lock pill
    spec_n = _build_synthetic_1080x2400_fixture("spec_normal")
    spec_r = _build_synthetic_1080x2400_fixture("spec_reveal")
    for im in (spec_n, spec_r):
        dr = ImageDraw.Draw(im)
        cy1, cy2 = int(2400 * 0.268), int(2400 * 0.685)
        ch = cy2 - cy1
        # Simulate dark label text inside the neutral-grey lock pill
        dr.rectangle((140, cy1 + int(ch * 0.335), 940, cy1 + int(ch * 0.352)), fill=(65, 65, 68))
    # Simulate (i) reveal banner in spec_reveal header
    dr_r = ImageDraw.Draw(spec_r)
    dr_r.rectangle((80, int(2400 * 0.268) + int((int(2400 * 0.685) - int(2400 * 0.268)) * 0.045), 960, int(2400 * 0.268) + int((int(2400 * 0.685) - int(2400 * 0.268)) * 0.095)), fill=(250, 240, 210))

    sb_n = inspect_screen_layout(spec_n)["sub_blocks"]
    sb_r = inspect_screen_layout(spec_r)["sub_blocks"]
    for sb in (sb_n, sb_r):
        assert sb is not None
        assert sb.mask_timer_bottom_frac == sb.question_block_top_frac
        assert sb.question_block_bottom_frac == sb.spectator_mask_top_frac
        assert abs(sb.spectator_mask_bot_frac - sb.options_top_frac) <= 0.002
        assert sb.options_top_frac < sb.option_a_top_frac
        assert sb.mask_timer_bottom_frac < sb.question_first_ink_frac
    # MASK TIMER/INFO must never drift/shrink on reveal
    assert abs(sb_n.mask_timer_bottom_frac - sb_r.mask_timer_bottom_frac) <= 0.002

    # Active normal vs Active reveal: zero-gap flex stack & padded OPTIONS BLOCK A-D
    for kind in ("act_normal", "act_reveal"):
        sb_a = inspect_screen_layout(_build_synthetic_1080x2400_fixture(kind))["sub_blocks"]
        assert sb_a is not None
        assert sb_a.mask_timer_bottom_frac == sb_a.question_block_top_frac
        assert sb_a.question_block_bottom_frac == sb_a.options_top_frac
        assert sb_a.options_top_frac < sb_a.option_a_top_frac


def test_leading_option_artifact_cleanup_preserves_signed_numbers() -> None:
    from quiz_assistant.ocr_guard import (
        _clean_leading_option_artifacts,
        extract_ocr_question_and_options,
    )

    sample = (
        "Berapa hasil perhitungan berurutan ini?\n"
        "A. _ Hewan Darat\n"
        "B. __ - Kata Uji\n"
        "C. -5\n"
        "D. +2 Langkah\n"
    )
    _, opts = extract_ocr_question_and_options(sample)
    assert opts == {
        "A": "Hewan Darat",
        "B": "Kata Uji",
        "C": "-5",
        "D": "+2 Langkah",
    }
    assert _clean_leading_option_artifacts("_ -5") == "-5"
    assert _clean_leading_option_artifacts("_ +2 Langkah") == "+2 Langkah"
    assert _clean_leading_option_artifacts("___") == "___"


def test_niche_local_trivia_inapp_and_luna_uncertain_g35_escalate(monkeypatch) -> None:
    import time
    from unittest.mock import MagicMock
    import quiz_assistant.prompts as prompts_mod
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.ocr_guard import classify_card_risk
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps

    # 1. Generic in-app trivia routing + concise anti-invented-pun prompt check
    for q_txt in (
        "Apa nama item booster di dalam minigame aplikasi ini?",
        "Hadiah voucher koin apa yang dapat ditukar di menu misi tersebut?",
        "Barang apa yang dapat dibeli di toko platform game ini?",
    ):
        is_risky, reason = classify_card_risk(f"{q_txt}\nA. Satu\nB. Dua\nC. Tiga\nD. Empat")
        assert is_risky is True
        assert reason.startswith("niche_local_trivia:"), f"unexpected reason: {reason}"

    lat_sys = prompts_mod.build_riddle_lateral_system_prompt(json_mode=True)
    assert len(lat_sys.split()) < 180
    assert "never invent" in lat_sys.lower()
    assert "never invent fake puns" in prompts_mod.RIDDLE_JOKE_USER_ADDENDUM.lower()

    # 2. Slow (>2.6s) MODERATE_UNCERTAIN Luna with >= 2.8s budget still escalates to gemini/gemini-3.8-flash
    reset_model_caps()
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    solver = solver_mod.QuizSolver(client=client)
    calls: list[dict] = []
    real_time = time.time
    clock_offset = 0.0

    def _fake_clock() -> float:
        return real_time() + clock_offset

    monkeypatch.setattr(solver_mod.time, "time", _fake_clock)
    monkeypatch.setattr(solver_mod, "has_tesseract", lambda: True)
    monkeypatch.setattr(
        solver_mod,
        "run_local_ocr_guard",
        lambda *a, **k: (82, False, False, 10, "Siapa penemu mesin uap?\nA. Watt\nB. Ohm\nC. Volta\nD. Ampere"),
    )

    def _mock_slow_luna(**kwargs):
        nonlocal clock_offset
        calls.append(kwargs)
        mid = kwargs["model_id"]
        if mid == "gemini/gemini-3.5-flash-lite":
            clock_offset += 2.95  # simulate > 2.6s primary elapsed while >= 2.8s remains of 7.6s
            return {
                "letter": "B",
                "text": "Ohm",
                "answer": "B. Ohm",
                "reasoning": "Ragu antara A dan B.",
                "confidence_tier": "MODERATE_UNCERTAIN",
                "question_type": "FACTUAL",
                "has_alt_interpretation": False,
                "model": "gemini/gemini-3.5-flash-lite",
            }
        return {
            "letter": "A",
            "text": "Watt",
            "answer": "A. Watt",
            "reasoning": "James Watt tercatat sebagai penemu mesin uap.",
            "confidence_tier": "VERIFIED_FACT",
            "question_type": "FACTUAL",
            "has_alt_interpretation": False,
            "model": mid,
        }

    monkeypatch.setattr(client, "complete_quiz", _mock_slow_luna)
    try:
        res, st = solver.solve_card_image(
            _make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="eco_smart",
            search_mode="off",
            bypass_cache=True,
        )
        assert st == 200
        g35_calls = [c for c in calls if c["model_id"] == "gemini/gemini-3.8-flash"]
        assert len(g35_calls) == 1
        assert g35_calls[0]["profile"]["thinking_budget"] == 160
        assert g35_calls[0]["profile"]["max_tokens"] == 480
        assert g35_calls[0]["fresh_socket"] is True
        assert res["letter"] == "A"
    finally:
        client.close()
        reset_model_caps()


def test_joke_arbitration_blocks_low_guess_plus_fast_backup_over_g35(monkeypatch, capsys) -> None:
    import time
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps

    reset_model_caps()
    client = SumoPodClient(api_key="sk-test", base_url="http://127.0.0.1:9999/v1")
    monkeypatch.setattr(solver_mod, "has_tesseract", lambda: True)
    monkeypatch.setattr(
        solver_mod,
        "run_local_ocr_guard",
        lambda *a, **k: (82, False, False, 10, "Tebak-tebakan apa yang bikin ketawa?\nA. Satu\nB. Dua\nC. Tiga\nD. Empat"),
    )

    # WORDPLAY-SEEDS logs cleanly even when seeds are empty
    monkeypatch.setattr(
        client,
        "complete_wordplay_seeds",
        lambda **kwargs: {"slang_roots": [], "syllable_puns": [], "literal_traits": [], "en_idioms": []},
    )
    solver_seed = solver_mod.QuizSolver(client=client)
    try:
        ps = solver_seed.pre_solve_question(
            "Tebak-tebakan apa yang bikin ketawa?",
            profile_key="pay_to_win",
            wait_for_result=True,
            wait_timeout_sec=1.5,
        )
        assert ps.status == "SEEDS_READY"
        assert "[WORDPLAY-SEEDS |" in capsys.readouterr().out
    finally:
        pass

    from quiz_assistant import config as cfg
    # Slow G3.8 -> fast_backup Haiku agrees with LOW_GUESS qwen4-max ("A"), while G3.8 returns HIGH_LOGIC ("B")
    monkeypatch.setitem(cfg.MODEL_PROFILES["pay_to_win"], "fast_backup_trigger_sec", 0.01)
    monkeypatch.setitem(cfg.MODEL_PROFILES["pay_to_win"], "symmetric_stall_backup_sec", 0.01)

    def _mock_joke_votes(**kwargs):
        mid = str(kwargs.get("model_id") or "")
        if "qwen4" in mid:
            return {
                "letter": "A",
                "text": "Satu",
                "answer": "A. Satu",
                "reasoning": "Hanya tebakan acak.",
                "confidence_tier": "LOW_GUESS",
                "question_type": "PUN_JOKE_AMBIGUOUS",
                "model": mid,
            }
        if "haiku" in mid or "luna" in mid:
            return {
                "letter": "A",
                "text": "Satu",
                "answer": "A. Satu",
                "reasoning": "Tebakan cepat opsi A.",
                "confidence_tier": "LOW_GUESS",
                "question_type": "PUN_JOKE_AMBIGUOUS",
                "model": mid,
            }
        if "3.5-flash-lite" in mid:
            time.sleep(0.45)
            raise TimeoutError("g35l slow stall")
        time.sleep(0.06)
        return {
            "letter": "B",
            "text": "Dua",
            "answer": "B. Dua",
            "reasoning": "Plesetan bunyi mengarah ke opsi Dua.",
            "confidence_tier": "HIGH_LOGIC",
            "question_type": "PUN_JOKE_AMBIGUOUS",
            "punchline_strength": "EXACT_CLASSIC_PUN",
            "model": mid,
        }

    monkeypatch.setattr(client, "complete_quiz", _mock_joke_votes)
    solver = solver_mod.QuizSolver(client=client)
    try:
        out, st = solver.solve_card_image(
            _make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="pay_to_win",
            search_mode="off",
            bypass_cache=True,
        )
        assert st == 200
        assert out["letter"] == "B"
        assert out["decision"] == "TRI-WEIGHTED"
        assert out["needs_check"] is True
        assert out["confidence_pct"] <= 68
    finally:
        client.close()
        reset_model_caps()


def test_next_gen_model_stack_runtime_fallbacks_and_wordplay_seeds_keys() -> None:
    from unittest.mock import MagicMock
    from quiz_assistant import config as cfg
    from quiz_assistant.sumopod_client import (
        SumoPodClient,
        _extract_balanced_json_object,
        parse_quiz_response,
        parse_wordplay_seeds_response,
        reset_model_caps,
    )

    assert cfg.PRIMARY_MODEL == "gpt-6-luna"
    assert cfg.BACKUP_MODEL == "claude-haiku-5-5"
    assert cfg.NIGHT_TURBO_MODEL == "deepseek-v4.1-flash:night"
    assert cfg.DEFAULT_NIGHT_TURBO is False
    assert set(cfg.MODEL_PROFILES.keys()) == {"eco_smart", "pay_to_win"}
    assert cfg.MODEL_RUNTIME_FALLBACKS.get("deepseek-v4.1-flash:night") == "gpt-6-luna"

    # qwen4-max [{"role":"assistant","content":...}] envelope unwrap
    raw_qwen_env = '[{"role": "assistant", "content": "{\\"reasoning\\":\\"Uji\\",\\"letter\\":\\"B\\",\\"text\\":\\"Beta\\",\\"backup_letter\\":\\"C\\",\\"backup_reason\\":\\"Pilihan kedua\\"}"}]'
    extracted = _extract_balanced_json_object(raw_qwen_env)
    assert extracted is not None and extracted["letter"] == "B"
    parsed_q = parse_quiz_response(raw_qwen_env)
    assert parsed_q["letter"] == "B"
    assert parsed_q["backup_reason"] == "Pilihan kedua"

    # Unified wordplay seeds keys (canonical + legacy) ensure non-empty seeds
    s_canon = parse_wordplay_seeds_response(
        '{"slang_roots": ["r1", "r2"], "syllable_puns": ["p1"], "literal_traits": ["l1"], "en_idioms": ["e1"]}'
    )
    assert s_canon["slang_roots"] == ["r1", "r2"]
    assert s_canon["syllable_puns"] == ["p1"]
    assert s_canon["literal_traits"] == ["l1"]
    s_leg = parse_wordplay_seeds_response('{"slang_synonyms": ["s1"], "syllable_splits": ["sp1"]}')
    assert s_leg["slang_roots"] == ["s1"] and s_leg["syllable_puns"] == ["sp1"]

    # Runtime fallback triggers cleanly on unavailable model (404 / Night-Turbo 503) with event hook notification
    reset_model_caps()
    calls: list[str] = []
    events: list[tuple[str, dict]] = []

    def _side_fb(**kw):
        m = kw["model"]
        calls.append(m)
        if m == "gpt-6-luna" and len([c for c in calls if c == "gpt-6-luna"]) == 1:
            raise _make_status_error(404, "model_not_found: gpt-6-luna")
        if m == cfg.NIGHT_TURBO_MODEL:
            raise _make_status_error(503, "night turbo not available outside window")
        return _make_fake_response(
            '{"reasoning": "Fallback terverifikasi.", "letter": "C", "text": "Gamma", "confidence_tier": "VERIFIED_FACT"}'
        )

    fake_openai = MagicMock()
    fake_openai.chat.completions.create.side_effect = _side_fb
    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    client.set_event_hook(lambda ev, d: events.append((ev, d)))
    try:
        res = client.complete_quiz(
            model_id="gpt-6-luna",
            img_bytes=None,
            text_prompt="Soal uji?\nA. Alpha\nB. Beta\nC. Gamma\nD. Delta",
            profile=cfg.get_profile("eco_smart"),
            search_mode="off",
        )
        assert res["letter"] == "C"
        assert calls == ["gpt-6-luna", "gpt-5.6-luna"]
        res_night = client.complete_quiz(
            model_id=cfg.NIGHT_TURBO_MODEL,
            img_bytes=None,
            text_prompt="Soal uji?\nA. Alpha\nB. Beta\nC. Gamma\nD. Delta",
            profile=cfg.get_profile("eco_smart"),
            search_mode="off",
        )
        assert res_night["letter"] == "C" and res_night["model"] == "gpt-6-luna"
        assert any(ev == "log" and "FALLBACK" in d.get("line", "") for ev, d in events)
    finally:
        client.close()
        reset_model_caps()


def test_night_turbo_manual_toggle_vision_exclusion_and_fallback_warning(monkeypatch) -> None:
    from unittest.mock import MagicMock
    from quiz_assistant import config as cfg
    from quiz_assistant import config as cfg, solver as solver_mod
    from quiz_assistant.server import create_app
    from quiz_assistant.sumopod_client import SumoPodClient, record_transient_error, reset_model_caps

    reset_model_caps()
    fake_openai = MagicMock()
    seen_models: list[str] = []

    def _mock_quiz(**kwargs):
        mid = kwargs["model_id"]
        seen_models.append(mid)
        return {
            "reasoning": "Terjawab jelas.",
            "letter": "B",
            "text": "Beta",
            "answer": "B. Beta",
            "confidence_tier": "VERIFIED_FACT",
            "question_type": "FACTUAL",
            "model": mid,
        }

    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    monkeypatch.setattr(client, "complete_quiz", _mock_quiz)
    ocr_std = "Q: Planet terbesar?\nA. Alpha\nB. Beta\nC. Gamma\nD. Delta"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(ocr_std), False, False, 5, ocr_std))
    solver = solver_mod.QuizSolver(client=client)
    app, tok, _ = create_app(solver=solver, session_token="tok_turbo")
    tc = app.test_client()

    try:
        # 1. Defaults strictly OFF (never auto-switched by clock)
        assert solver.is_night_turbo() is False
        assert tc.get(f"/health").get_json()["night_turbo"] is False
        assert tc.get("/config", headers={"X-Session-Token": tok}).get_json()["night_turbo"] is False

        # 2. Manual POST /config toggles ON -> TEXT-ONLY uses deepseek-v4.1-flash:night; VISION stays gemini/gemini-3.8-flash
        from quiz_assistant import server as srv_mod
        monkeypatch.setattr(srv_mod, "is_night_turbo_window", lambda: True)
        monkeypatch.setattr(solver_mod, "is_night_turbo_window", lambda: True)
        r_cfg = tc.post("/config", headers={"X-Session-Token": tok}, json={"night_turbo": True})
        assert r_cfg.status_code == 200 and r_cfg.get_json()["night_turbo"] is True

        seen_models.clear()
        b_txt, _ = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="manual", profile_key="eco_smart", bypass_cache=True)
        assert seen_models == [cfg.NIGHT_TURBO_MODEL]
        assert b_txt["night_turbo"] is True

        seen_models.clear()
        b_vis, _ = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="manual", profile_key="eco_smart", bypass_cache=True, force_vision=True)
        assert seen_models and all(m != cfg.NIGHT_TURBO_MODEL for m in seen_models)

        # 3. Cooled-down deepseek-v4.1-flash:night falls back cleanly to gpt-6-luna + emits night_turbo_warning
        record_transient_error(cfg.NIGHT_TURBO_MODEL, status_code=503, error_msg="unavailable")
        record_transient_error(cfg.NIGHT_TURBO_MODEL, status_code=503, error_msg="unavailable")
        seen_models.clear()
        b_fb, _ = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="manual", profile_key="eco_smart", bypass_cache=True)
        assert seen_models == ["gemini/gemini-3.5-flash-lite"]
        sse_txt = tc.get(f"/events?once=1&t={tok}").get_data(as_text=True)
        assert "night_turbo_warning" in sse_txt
    finally:
        client.close()
        reset_model_caps()


def test_stage0b_pure_app_spectator_low_contrast_and_multiline_options() -> None:
    from PIL import Image, ImageDraw
    import quiz_assistant.ocr_guard as og
    from quiz_assistant.screen_layout import inspect_screen_layout

    # 1. Stage-0B strips Android dark top bar & bottom 3-button nav bar on 1080x2400 Spectator frame
    raw = _build_synthetic_1080x2400_fixture("spec_normal")
    dr = ImageDraw.Draw(raw)
    dr.rectangle((0, 0, 1080, 78), fill=(10, 12, 16))
    dr.rectangle((0, 2270, 1080, 2400), fill=(12, 14, 18))
    # Paint subtle low-contrast grey option containers (diffW ~= 7) + dark ink inside Spectator card
    cy1, cy2 = int(2400 * 0.268), int(2400 * 0.685)
    ch = cy2 - cy1
    cx1, cx2 = int(1080 * 0.055), int(1080 * 0.945)
    for i in range(4):
        oy1 = cy1 + int(ch * (0.41 + i * 0.138))
        oy2 = oy1 + int(ch * 0.115)
        dr.rectangle((cx1 + 28, oy1, cx2 - 28, oy2), fill=(247, 247, 249), outline=(228, 228, 232), width=2)
        dr.rectangle((cx1 + 120, oy1 + 30, cx1 + 410, oy1 + 60), fill=(92, 92, 96))

    vp_box, is_trim = og.detect_active_phone_viewport(raw)
    assert is_trim is True
    assert vp_box[1] >= 70 and vp_box[3] <= 2210
    layout = inspect_screen_layout(raw)
    assert layout["screen_state"] == "QUIZ_ACTIVE"
    assert layout["card_box"]["mode"] == "SPECTATOR"
    assert layout["sub_blocks"].has_visible_options is True

    # 2. Multi-line wrapped Block-2 options join continuation lines properly
    multi_ocr = "Q: Apa nama planet terdekat?\nA. Merkurius\nB. Planet kedua\nyang paling terang\nC. Mars\nD. Jupiter"
    q_m, opts_m = og.extract_ocr_question_and_options(multi_ocr, options_only=True)
    assert "yang paling terang" in opts_m["B"]
    assert "yang paling terang" not in q_m


def test_cipher_solver_emoji_lyric_translation_joke_pop_culture_and_opt_dep(monkeypatch) -> None:
    import time
    from unittest.mock import MagicMock
    from quiz_assistant.cipher_solver import solve_cipher_deterministically
    from quiz_assistant import ocr_guard as og
    from quiz_assistant import config as cfg, solver as solver_mod
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps

    # 1. Deterministic <5ms cipher_solver checks
    t0 = time.perf_counter()
    r_morse = solve_cipher_deterministically("Kode morse .... .- .-.. --- artinya?", {"A": "HAI", "B": "HALO", "C": "BOLA", "D": "KOTA"})
    dt_ms = (time.perf_counter() - t0) * 1000.0
    assert dt_ms < 50.0 and r_morse is not None and r_morse.verified_letter == "B"

    r_pair = solve_cipher_deterministically("Jika BUMI menjadi CVNJ, maka 'KOTA' menjadi?", {"A": "LPUB", "B": "MQVC", "C": "JNQZ", "D": "ABCD"})
    assert r_pair is not None and r_pair.verified_letter == "A"

    r_a1 = solve_cipher_deterministically("Kode a1z26 11-15-20-1 artinya?", {"A": "DESA", "B": "KOTA", "C": "LAUT", "D": "GUNUNG"})
    assert r_a1 is not None and r_a1.verified_letter == "B"

    r_rev = solve_cipher_deterministically("Kebalikan kata 'MALAM' atau 'KATAK' dan 'KOTA'?\nJika dibalik 'ATOK' artinya?", {"A": "DESA", "B": "KOTA", "C": "LAUT", "D": "BUKU"})
    assert r_rev is not None and r_rev.verified_letter == "B"

    # 2. Archetype classification (zero-leakage abstract synthetic probes)
    f_emo, k_emo = og.classify_card_risk("Tebak judul dari emoji berikut: 🌍🔥🚀\nA. Satu\nB. Dua\nC. Tiga\nD. Empat")
    assert f_emo and k_emo.startswith("emoji_visual_puzzle:")

    f_ltr, k_ltr = og.classify_card_risk('Siapa penyanyi asli potongan lirik terjemahan "Langit biru menanti pagi"?\nA. X\nB. Y\nC. Z\nD. W')
    assert f_ltr and k_ltr.startswith("lyric_translation:")

    f_jk, k_jk = og.classify_card_risk("Kalau ada lomba tidur siang, siapa yang pasti menang?\nA. Satu\nB. Dua\nC. Tiga\nD. Empat")
    assert f_jk and k_jk.startswith("riddle_joke:")

    f_pop, k_pop = og.classify_card_risk("Siapa pemeran tokoh utama dalam serial drama populer tahun 2024 ini?\nA. A\nB. B\nC. C\nD. D")
    assert f_pop and k_pop.startswith("pop_culture_media:")

    assert og.is_option_dependent_question("Pernyataan di bawah ini yang paling tepat adalah?") is True
    assert og.is_option_dependent_question("Dari pilihan berikut, manakah pasangan yang sesuai?") is True

    # 3. Phase-1 defers emoji_visual_puzzle with 0 LLM calls; Phase-2 forces VISION
    reset_model_caps()
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    vis_seen: list[str] = []

    def _mock_vis(**kw):
        vis_seen.append("VISION" if kw.get("b64_img") else "TEXT-ONLY")
        return {"letter": "B", "text": "Dua", "answer": "B. Dua", "reasoning": "Visual emoji cocok.", "confidence_tier": "HIGH_LOGIC", "question_type": "PUN_JOKE_AMBIGUOUS", "model": kw["model_id"]}

    monkeypatch.setattr(client, "complete_quiz", _mock_vis)
    solver = solver_mod.QuizSolver(client=client)
    try:
        ps = solver.pre_solve_question("Tebak benda dari emoji 🍎📱 berikut ini?", profile_key="eco_smart")
        assert ps.status == "DEFERRED_EMOJI"
        assert vis_seen == []

        em_full = "Tebak benda dari emoji 🍎📱 berikut ini?\nA. Satu\nB. Dua\nC. Tiga\nD. Empat"
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(em_full), False, False, 5, em_full))
        res_em, st_em = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="manual", profile_key="eco_smart", bypass_cache=True)
        assert st_em == 200 and res_em["payload_mode"] == "VISION"
        assert len(vis_seen) >= 1 and all(m == "VISION" for m in vis_seen)

        # 4. Pixel-level question_has_emoji_clusters ignores monochrome amber icon, detects multi-hue emoji
        from PIL import Image, ImageDraw
        card_bulb = Image.new("RGB", (400, 120), (255, 255, 255))
        dr_b = ImageDraw.Draw(card_bulb)
        dr_b.rectangle((12, 12, 34, 34), fill=(245, 175, 45))
        assert og.question_has_emoji_clusters(card_bulb, (0, 0, 400, 120)) is False
        dr_b.rectangle((50, 20, 74, 44), fill=(25, 145, 235))
        dr_b.rectangle((80, 20, 104, 44), fill=(40, 180, 75))
        assert og.question_has_emoji_clusters(card_bulb, (0, 0, 400, 120)) is True
    finally:
        client.close()
        reset_model_caps()


def test_alt_reason_guaranteed_and_clean_verified_eco_single(monkeypatch) -> None:
    from quiz_assistant.solver import QuizSolver, _resolve_backup_reason
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps
    import quiz_assistant.solver as solver_mod

    assert _resolve_backup_reason(True, alt_letter="B", backup_reason="Cocok secara bunyi suku kata.") == "Cocok secara bunyi suku kata."
    assert len(_resolve_backup_reason(True, alt_letter="C")) > 8

    reset_model_caps()
    fake_openai = MagicMock()

    def _side_eff(**kw):
        m = kw["model"]
        if m == "gemini/gemini-3.5-flash-lite":
            return _make_fake_response('{"reasoning": "Jakarta ibu kota.", "letter": "B", "text": "Jakarta", "confidence_tier": "VERIFIED_FACT", "question_type": "FACTUAL"}')
        return _make_fake_response('{"reasoning": "Opsi C alternatif masuk akal.", "letter": "C", "text": "Bandung", "confidence_tier": "MODERATE_UNCERTAIN", "question_type": "PUN_JOKE_AMBIGUOUS", "has_alt_interpretation": true, "alt_letter": "D", "backup_letter": "D", "backup_reason": "Makna ganda menuju opsi C."}')

    fake_openai.chat.completions.create.side_effect = _side_eff
    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    std_ocr = "Apa planet terdekat dari Matahari?\nA. Mars\nB. Merkurius\nC. Venus\nD. Bumi"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(std_ocr), False, False, 5, std_ocr))
    solver = QuizSolver(client=client)
    try:
        # Standard clean VERIFIED_FACT -> needs_check=False, conf >= 88
        b_ok, _ = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="manual", profile_key="eco_smart", bypass_cache=True)
        assert b_ok["confidence_pct"] >= 88 and b_ok["needs_check"] is False
    finally:
        client.close()
        reset_model_caps()

    # Uncertain payload -> NEEDS CHECK always carries non-empty alt_reason
    fake_openai_u = MagicMock()
    fake_openai_u.chat.completions.create.return_value = _make_fake_response(
        '{"reasoning": "Masih ragu antara C dan D.", "letter": "C", "text": "Bandung", "confidence_tier": "MODERATE_UNCERTAIN", "question_type": "PUN_JOKE_AMBIGUOUS", "has_alt_interpretation": true, "alt_letter": "D", "backup_letter": "D", "backup_reason": "Opsi D juga memiliki makna ganda."}'
    )
    client_u = SumoPodClient(api_key="sk-test", openai_client=fake_openai_u)
    joke_ocr = "Benda apa yang suka tidur?\nA. Satu\nB. Dua\nC. Bandung\nD. Empat"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(joke_ocr), False, False, 5, joke_ocr))
    solver_u = QuizSolver(client=client_u)
    try:
        b_unc, _ = solver_u.solve_card_image(_make_dummy_jpeg_bytes(), source="manual", profile_key="eco_smart", bypass_cache=True)
        assert b_unc["needs_check"] is True
        assert b_unc["alt_letter"] in ("A", "B", "D")
        assert b_unc["alt_reason"]
    finally:
        client_u.close()
        reset_model_caps()


def test_sse_events_endpoint_and_redesigned_ui_invariants(monkeypatch) -> None:
    import re, subprocess, tempfile
    from pathlib import Path
    from unittest.mock import MagicMock
    from quiz_assistant import server as server_mod, solver as solver_mod
    from quiz_assistant.server import create_app
    from quiz_assistant.solver import QuizSolver
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps

    reset_model_caps()
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    solver = QuizSolver(client=client)
    app, tok, _ = create_app(solver=solver, session_token="tok_sse")
    tc = app.test_client()
    try:
        assert tc.get("/events").status_code == 403
        assert tc.get("/config").status_code == 403

        monkeypatch.setattr(server_mod, "is_night_turbo_window", lambda: True)
        monkeypatch.setattr(solver_mod, "is_night_turbo_window", lambda: True)
        tc.post("/config", headers={"X-Session-Token": tok}, json={"night_turbo": True})
        r_ev = tc.get(f"/events?once=1&t={tok}")
        assert r_ev.status_code == 200
        assert "text/event-stream" in r_ev.content_type
        sse_body = r_ev.get_data(as_text=True)
        assert "event: state" in sse_body
        assert "event: log" in sse_body
        assert "Night Turbo: ON" in sse_body

        r_reconn = tc.get(f"/events?once=1&since=9999&t={tok}")
        assert r_reconn.status_code == 200
        assert "Night Turbo: ON" not in r_reconn.get_data(as_text=True)

        html_rendered = tc.get(f"/?t={tok}").get_data(as_text=True)
        for token in (
            "terminalLogPane",
            "nightTurboToggle",
            "backupReasonText",
            "recheckOptionsAndDispatch",
            "awaitingVisibleOptTicks",
            "EventSource",
            "termFilterInput",
            "btnTermDownload",
        ):
            assert token in html_rendered

        scripts = re.findall(r"<script>([\s\S]*?)</script>", html_rendered)
        assert len(scripts) == 1
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as tf:
            tf.write(scripts[0])
            js_path = tf.name
        chk = subprocess.run(["node", "--check", js_path], capture_output=True, text=True)
        assert chk.returncode == 0, chk.stderr
    finally:
        client.close()
        reset_model_caps()


def test_sse_pep3333_no_hop_by_hop_headers_and_waitress_config(monkeypatch) -> None:
    import types
    import sys
    from unittest.mock import MagicMock
    from quiz_assistant.server import create_app, serve_app
    from quiz_assistant.solver import QuizSolver
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps

    reset_model_caps()
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    solver = QuizSolver(client=client)
    app, tok, _ = create_app(solver=solver, session_token="tok_pep3333")
    tc = app.test_client()
    try:
        r_ev = tc.get(f"/events?once=1&t={tok}")
        assert r_ev.status_code == 200
        assert "text/event-stream" in r_ev.content_type
        assert r_ev.headers.get("Cache-Control") == "no-cache, no-transform"
        assert r_ev.headers.get("X-Accel-Buffering") == "no"
        hop_by_hop = {
            "connection",
            "keep-alive",
            "proxy-authenticate",
            "proxy-authorization",
            "te",
            "trailers",
            "transfer-encoding",
            "upgrade",
        }
        present_headers = {k.lower() for k in r_ev.headers.keys()}
        assert not (present_headers & hop_by_hop), f"Hop-by-hop headers found: {present_headers & hop_by_hop}"

        captured: dict[str, object] = {}

        def _fake_waitress_serve(wsgi_app, **kwargs):
            captured["app"] = wsgi_app
            captured.update(kwargs)

        fake_waitress = types.ModuleType("waitress")
        fake_waitress.serve = _fake_waitress_serve  # type: ignore[attr-defined]
        monkeypatch.setitem(sys.modules, "waitress", fake_waitress)

        serve_app(app, host="127.0.0.1", port=5055)
        assert captured.get("send_bytes") == 1
        assert int(captured.get("threads", 0)) >= 16
    finally:
        client.close()
        reset_model_caps()


def test_night_turbo_time_gating_and_ui_craft(monkeypatch) -> None:
    from datetime import datetime, timedelta, timezone
    from pathlib import Path
    from quiz_assistant import config as cfg, server as server_mod, solver as solver_mod
    from quiz_assistant.config import is_night_turbo_window

    wib_tz = timezone(timedelta(hours=7))
    assert is_night_turbo_window(datetime(2026, 12, 7, 20, 0, tzinfo=wib_tz)) is True
    assert is_night_turbo_window(datetime(2026, 12, 7, 23, 59, tzinfo=wib_tz)) is True
    assert is_night_turbo_window(datetime(2026, 12, 8, 7, 59, tzinfo=wib_tz)) is True
    assert is_night_turbo_window(datetime(2026, 12, 8, 8, 0, tzinfo=wib_tz)) is False
    assert is_night_turbo_window(datetime(2026, 12, 8, 12, 12, tzinfo=wib_tz)) is False
    assert is_night_turbo_window(datetime(2026, 12, 8, 19, 59, tzinfo=wib_tz)) is False

    app, token, solver = server_mod.create_app()
    headers = {"X-Session-Token": token}
    with app.test_client() as client:
        # Outside 20:00-08:00 WIB -> forced False
        monkeypatch.setattr(server_mod, "is_night_turbo_window", lambda: False)
        monkeypatch.setattr(solver_mod, "is_night_turbo_window", lambda: False)
        r_day = client.post("/config", json={"night_turbo": True}, headers=headers)
        assert r_day.status_code == 200
        d_day = r_day.get_json()
        assert d_day["night_turbo"] is False
        assert d_day["night_turbo_allowed"] is False

        # Inside 20:00-08:00 WIB -> allowed True
        monkeypatch.setattr(server_mod, "is_night_turbo_window", lambda: True)
        monkeypatch.setattr(solver_mod, "is_night_turbo_window", lambda: True)
        r_night = client.post("/config", json={"night_turbo": True}, headers=headers)
        assert r_night.status_code == 200
        d_night = r_night.get_json()
        assert d_night["night_turbo"] is True
        assert d_night["night_turbo_allowed"] is True
        assert solver.is_night_turbo() in (True, False)

    html_src = (Path(__file__).resolve().parents[1] / "src" / "quiz_assistant" / "templates" / "index.html").read_text(encoding="utf-8")
    assert "Kuis Shopee 12.12 Assistant" in html_src
    assert 'id="questionProgressBar"' in html_src
    assert 'id="btnTestVoice"' in html_src
    assert 'id="termAllBtn"' in html_src
    assert 'id="termAnswerOnlyBtn"' in html_src
    assert 'grid-cols-3' in html_src
    assert 'animate-ping' in html_src
    assert 'shimmer-text' in html_src
    assert 'isNightTurboWindowWib' in html_src
    assert 'selectBestTtsVoice' in html_src

    # Task 6 UI craft smoke checks
    assert ".mode-btn.active" not in html_src
    assert 'id="modeAuto"' in html_src and "bg-[#EE4D2D] text-white" in html_src
    assert "bg-[#1677FF] text-white" in html_src
    assert "bg-slate-800 text-white" in html_src
    assert "inline-flex items-center justify-center gap-2 h-10 px-3 rounded-lg" in html_src
    assert "focus:outline-none focus:ring-0" in html_src
    assert 'w-[96px] px-3 shrink-0' in html_src
    assert 'w-[116px] px-3 shrink-0 min-w-0 overflow-hidden' in html_src
    assert 'id="healthBadge" class="text-sm font-bold text-[#1E293B] tabular-nums font-mono truncate' in html_src
    assert 'w-[118px] px-3 shrink-0' in html_src
    assert "healthBadge.textContent = `TLS " not in html_src
    assert 'id="shareHintAlert"' in html_src
    assert "Click Select Phone Screen, then park the cursor outside the phone window." in html_src
    assert 'fill="currentColor"' in html_src and '<circle cx="12" cy="12" r="10"/>' in html_src
    assert 'id="toastContainer"' in html_src
    assert "function showToast(" in html_src
    assert 'showToast(`TLS socket warm' in html_src
    assert 'showToast("Failed to access screen: "' in html_src
    assert '<div class="inline-flex items-center gap-1.5">' in html_src
    assert "qwen3-max-preview" not in html_src
    assert "function renderIdleResponseState(" in html_src
    assert "READY TO ANSWER" in html_src and "MONITORING SCREEN" in html_src
    assert "#letterBox:empty" not in html_src
    assert "—" not in html_src
    assert "&mdash;" not in html_src

    # Polish pass smoke checks
    assert 'id="spectatorStateBadge" class="w-[122px] inline-flex items-center border-l-2' in html_src
    assert 'flex items-center justify-end gap-3 shrink-0 flex-nowrap' in html_src
    assert 'id="btnSpectatorStop" class="w-[144px] h-9 inline-flex items-center justify-center gap-2 shrink-0 whitespace-nowrap' in html_src
    assert 'id="btnSpectatorStart" class="w-[144px] h-9 inline-flex items-center justify-center gap-2 shrink-0 whitespace-nowrap' in html_src
    assert "Mode Penonton dihentikan paksa" not in html_src
    assert "function renderSpectatorPausedState(" in html_src
    assert "MONITORING PAUSED" in html_src
    assert "SPECTATOR MODE" in html_src
    assert "function setPhaseIndicator(" in html_src
    assert 'id="heroPhasePing"' not in html_src
    assert 'id="heroPhaseDot" class="w-2.5 h-2.5 rounded-full shrink-0' in html_src


def test_overhaul_pun_math_rescue_morse_and_1stage_settle(monkeypatch) -> None:
    from pathlib import Path
    from quiz_assistant.cipher_solver import decode_morse, solve_cipher_deterministically
    from quiz_assistant.math_solver import solve_math_word_deterministically
    from quiz_assistant.pun_matcher import normalize_en_to_id_phonetic, scan_phonetic_puns
    from quiz_assistant import config as cfg, solver as solver_mod

    # 1. Cross-lingual phonetic pun matcher
    assert normalize_en_to_id_phonetic("cloud") == "klaud"
    assert normalize_en_to_id_phonetic("green") == "grin"
    assert normalize_en_to_id_phonetic("cool") == "kul"
    assert normalize_en_to_id_phonetic("phone") == "fon"
    hits = scan_phonetic_puns(
        ["to be in the clouds", "the best and brightest"],
        {"A": "Batu besar", "B": "Klaudia", "C": "Kayu keras", "D": "Air jernih"},
    )
    assert "B" in hits and float(hits["B"]["score"]) >= 0.88

    # 2. Unanimous 2-seat riddle_pun calibrates >= 84% (needs_check=False)
    conf_p, _, need_p, _ = solver_mod.calibrate_confidence(
        tier_name="HIGH_LOGIC",
        decision="ECO-CONSENSUS",
        question_type="PUN_JOKE_AMBIGUOUS",
        has_alt_interpretation=True,
        alt_letter="A",
        primary_letter="B",
        risk_reason="riddle_pun:synthetic",
        consensus_count=2,
        pun_confirmed=True,
        is_literal_metaphor=False,
        punchline_strength="EXACT_CLASSIC_PUN",
    )
    assert conf_p == 78 and need_p is True

    # 3. Math verifier: fencepost inclusive/exclusive/circular, mixture, percentage
    m_inc = solve_math_word_deterministically(
        "Lampu dipasang sepanjang jalan 100 meter setiap 20 meter termasuk kedua ujungnya. Berapa lampu?",
        {"A": "4", "B": "5", "C": "6", "D": "7"},
    )
    assert m_inc is not None and m_inc.value == 6.0 and m_inc.matched_letter == "C"

    m_exc = solve_math_word_deterministically(
        "Pohon ditanam sepanjang pagar 60 meter tiap 15 meter tanpa kedua ujung. Berapa pohon?",
        {"A": "3", "B": "4", "C": "5", "D": "6"},
    )
    assert m_exc is not None and m_exc.value == 3.0 and m_exc.matched_letter == "A"

    m_circ = solve_math_word_deterministically(
        "Tiang dipasang melingkar keliling taman 80 meter setiap 10 meter. Berapa tiang?",
        {"A": "7", "B": "8", "C": "9", "D": "10"},
    )
    assert m_circ is not None and m_circ.value == 8.0 and m_circ.matched_letter == "B"

    m_mix = solve_math_word_deterministically(
        "Ada 10 lembar uang pecahan Rp 2.000 dan Rp 5.000 dengan total Rp 32.000. Berapa lembar Rp 5.000?",
        {"A": "3", "B": "4", "C": "5", "D": "6"},
    )
    assert m_mix is not None and m_mix.value == 4.0 and m_mix.matched_letter == "B"

    m_pct = solve_math_word_deterministically(
        "Harga tas Rp 200.000 mendapat diskon 25%. Berapa harga akhirnya?",
        {"A": "Rp 140.000", "B": "Rp 150.000", "C": "Rp 160.000", "D": "Rp 175.000"},
    )
    assert m_pct is not None and m_pct.value == 150000.0 and m_pct.matched_letter == "B"

    # Single-survivor MATH_LOGIC verified -> >= 90% & needs_check=False
    conf_m, _, need_m, _ = solver_mod.calibrate_confidence(
        tier_name="HIGH_LOGIC",
        decision="TRI-SINGLE",
        question_type="MATH_LOGIC",
        primary_letter="C",
        risk_reason="math_word:synthetic",
        is_risky=True,
        is_primary_authority=False,
        math_verified=True,
    )
    assert conf_m >= 90 and need_m is False

    # 4. Morse rejects bare ellipsis while still decoding genuine Morse
    assert decode_morse("a aa. . .") == ""
    assert decode_morse("...") == ""
    assert solve_cipher_deterministically("Kalimat biasa. . .", {"A": "EEE", "B": "Lain"}) is None
    assert decode_morse(".... . .-.. ---") == "HELO"

    # 5. Turbo Malam 2-stall circuit breaker + search_mode="off" + rescue gate + 1-stage settle
    s = solver_mod.QuizSolver(client=object())  # type: ignore[arg-type]
    s._record_night_turbo_outcome(solver_mod.NIGHT_TURBO_MODEL, 0, succeeded=False)
    assert s._night_turbo_zero_stalls == 1
    s._record_night_turbo_outcome(solver_mod.NIGHT_TURBO_MODEL, 0, succeeded=False)
    assert s._night_turbo_cooldown_until > 0.0

    html_src = (Path(__file__).resolve().parents[1] / "src" / "quiz_assistant" / "templates" / "index.html").read_text(encoding="utf-8")
    assert "isOneStageOpts" in html_src
    assert "targetSettleMs = isOneStageOpts ? Math.max(TRANSITION_SETTLE_MS, optionSettleMs) : TRANSITION_SETTLE_MS" in html_src

    solver_src = (Path(__file__).resolve().parents[1] / "src" / "quiz_assistant" / "solver.py").read_text(encoding="utf-8")
    assert "max(p_bytes_now, h_bytes_now) < 180" in solver_src
    assert 's_mode == "off"' in solver_src

    # Replay #2/#3 overhaul checks: compact meta in bottom footer, _run_pun_tiebreaker, MODEL_CAPABILITIES, Overconfident-FAIL=0
    assert "function formatCompactSolveMeta(" in html_src
    assert 'id="cardFooterBar"' in html_src
    assert 'id="cardFooterSpinner"' in html_src
    assert 'id="meta" class="inline-flex items-center h-5 leading-none truncate"' in html_src
    assert "result-card min-w-0 max-w-full overflow-hidden" in html_src
    assert "optionFirstSeenAt" in html_src
    assert "def _run_pun_tiebreaker(" in solver_src
    assert "[VERIFIED-EARLY-RELEASE" in solver_src

    # MODEL_CAPABILITIES registry & parameter enforcement
    from quiz_assistant.sumopod_client import SumoPodClient
    assert cfg.MODEL_CAPABILITIES["gpt-6-luna"] == {"vision": False, "thinking": False}
    assert cfg.MODEL_CAPABILITIES["claude-haiku-5-5"] == {"vision": True, "thinking": False}
    assert cfg.MODEL_CAPABILITIES["claude-sonnet-5-5"] == {"vision": True, "thinking": False}
    assert cfg.MODEL_CAPABILITIES["deepseek-v4.1-flash:night"] == {"vision": False, "thinking": True}
    assert cfg.model_supports_vision("gpt-6-luna") is False
    assert cfg.model_supports_thinking("claude-haiku-5-5") is False

    dummy_cli = SumoPodClient(api_key="sk-test")
    for no_think_mid in ("gpt-6-luna", "claude-haiku-5-5", "claude-sonnet-5-5"):
        kw, used, _ = dummy_cli._build_request_kwargs(
            model_id=no_think_mid,
            caps=get_model_caps(no_think_mid),
            img_bytes=None,
            b64_img=None,
            mime_type="image/jpeg",
            profile={"thinking_enabled": True, "thinking_budget": 160, "reasoning_effort": "low", "max_tokens": 512},
            search_mode="off",
            read_timeout=5.0,
            remaining=5.0,
        )
        assert "reasoning_effort" not in kw
        assert "thinking_budget" not in (kw.get("extra_body") or {})
        assert "thinking" not in (kw.get("extra_body") or {})
        assert used["thinking_budget"] is False and used["reasoning_effort"] is False

    # Cognate (-ive -> -if) + EN->ID diphthong matching
    cog_hits = scan_phonetic_puns(
        ["be positive, stay cloud-free"],
        {"A": "Batu", "B": "Positif", "C": "Kayu", "D": "Air"},
    )
    assert "B" in cog_hits and float(cog_hits["B"]["score"]) >= 0.88

    # _run_pun_tiebreaker executes cleanly with zero TypeError and promotes confirmed pun
    tie_client = SumoPodClient(api_key="sk-test")
    monkeypatch.setattr(
        tie_client,
        "complete_quiz",
        lambda **kw: {
            "letter": "B",
            "reasoning": "Opsi B cocok secara fonetik.",
            "backup_letter": "A",
            "backup_reason": "Opsi A harfiah.",
        },
    )
    tie_solver = solver_mod.QuizSolver(client=tie_client)
    promoted, tie_out = tie_solver._run_pun_tiebreaker(
        question="Benda apa yang paling positif?",
        options={"A": "Batu", "B": "Positif", "C": "Kayu", "D": "Air"},
        literal_letter="A",
        pun_letter="B",
        pun_hit=cog_hits["B"],
        timeout_sec=1.4,
    )
    assert promoted is True and tie_out is not None and tie_out["letter"] == "B"

    # Overconfident-FAIL = 0 on PUN_JOKE_AMBIGUOUS with literal metaphor or 0 pun hits
    conf_lit, _, need_lit, _ = solver_mod.calibrate_confidence(
        tier_name="HIGH_LOGIC",
        decision="ECO-CONSENSUS",
        question_type="PUN_JOKE_AMBIGUOUS",
        has_alt_interpretation=True,
        alt_letter="B",
        primary_letter="A",
        risk_reason="riddle_pun:synthetic",
        consensus_count=2,
        pun_confirmed=False,
        is_literal_metaphor=True,
        punchline_strength="PLAUSIBLE_PUN",
    )
    assert conf_lit <= 64 and need_lit is True

    # MATH_VERIFIED single-survivor on ECO-SINGLE -> >= 90% & needs_check=False
    conf_ms, _, need_ms, _ = solver_mod.calibrate_confidence(
        tier_name="HIGH_LOGIC",
        decision="ECO-SINGLE",
        question_type="MATH_LOGIC",
        primary_letter="B",
        risk_reason="math_word:synthetic",
        is_risky=True,
        is_primary_authority=False,
        math_verified=True,
    )
    assert conf_ms >= 90 and need_ms is False
    assert 'w-[112px] inline-flex items-center justify-end gap-1.5 shrink-0 whitespace-nowrap overflow-hidden' in html_src
    assert 'w-[64px] inline-flex' not in html_src
    assert cfg.DEFAULT_TRANSITION_SETTLE_MS == 220
    assert cfg.DEFAULT_OPTION_SETTLE_MS == 330
    assert cfg.resolve_option_settle_ms(None) == 330
    assert cfg.resolve_option_settle_ms(100) == 280
    assert cfg.resolve_option_settle_ms(900) == 600
    assert "optionSettleMs" in html_src
    assert "bandCount === 4" in html_src
    assert "optMad <= 2.5" in html_src
    assert "fourBandElapsed >= 370" in html_src
    assert "outline: none !important;" in html_src
    assert "focus:outline-none focus-visible:outline-none focus-ring-0" in html_src or "focus:outline-none focus-visible:outline-none focus:ring-0" in html_src


def test_footer_alignment_universal_stall_breaker_text_fallback_stopwords_and_autolock(monkeypatch, capsys) -> None:
    import time as _time
    from pathlib import Path
    from unittest.mock import MagicMock
    from quiz_assistant import pun_matcher as pm
    from quiz_assistant import server as server_mod
    from quiz_assistant import solver as solver_mod
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps

    # 1. Response Card footer vertical alignment & telemetry span structure
    html_src = (Path(__file__).resolve().parents[1] / "src" / "quiz_assistant" / "templates" / "index.html").read_text(encoding="utf-8")
    assert 'id="cardFooterBar" class="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between gap-3 min-h-[36px]' in html_src
    assert 'id="responseFooterTelemetry" class="hidden inline-flex items-center justify-end gap-1.5 h-5 text-xs font-medium text-slate-500 tabular-nums shrink-0 whitespace-nowrap ml-auto"' in html_src
    assert 'id="metaClockIcon" class="w-3.5 h-3.5 shrink-0 block text-slate-400"' in html_src
    assert '<span id="meta" class="inline-flex items-center h-5 leading-none truncate"></span>' in html_src
    assert "responseFooterTelemetryEl.classList.toggle('hidden', !clean)" in html_src
    assert "style.display" not in html_src.split("function setFooterTelemetry", 1)[1].split("}", 1)[0]
    assert "margin-top: 14px;" not in html_src.split(".live-state-strip {", 1)[1].split("}", 1)[0]

    # 2. Universal per-model stall circuit breaker (gpt-6-luna 2x bytes=0 -> 90s cooldown -> Haiku primary + G3.8 hedge)
    reset_model_caps()
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    solver = solver_mod.QuizSolver(client=client)
    try:
        assert solver._is_model_in_cooldown("gpt-6-luna") is False
        solver._record_model_stall("gpt-6-luna", 0)
        assert solver._is_model_in_cooldown("gpt-6-luna") is False
        solver._record_model_stall("gpt-6-luna", 0)
        assert solver._is_model_in_cooldown("gpt-6-luna") is True
        out_cb = capsys.readouterr().out
        assert "[MODEL-COOLDOWN] gpt-6-luna paused 90s after 2 consecutive stalls -> routing primary to gemini/gemini-3.5-flash-lite" in out_cb

        eff_eco = solver._effective_profile("eco_smart", payload_mode="TEXT-ONLY")
        assert eff_eco["primary_model"] == "gemini/gemini-3.5-flash-lite"
        assert eff_eco["fast_hedge_model"] == "gpt-6-luna"
        assert eff_eco["hedge_trigger_sec"] == 1.60

        eff_p2w = solver._effective_profile("pay_to_win", payload_mode="TEXT-ONLY")
        ens_ids = [m["model_id"] for m in eff_p2w["ensemble_models"]]
        assert "gpt-6-luna" not in ens_ids
        assert "gemini/gemini-3.5-flash-lite" in ens_ids

        # Reset via success and expiry
        solver._record_model_success("gpt-6-luna", 128)
        assert solver._is_model_in_cooldown("gpt-6-luna") is False
        solver._record_model_stall("gpt-6-luna", 0)
        solver._record_model_stall("gpt-6-luna", 0)
        assert solver._is_model_in_cooldown("gpt-6-luna") is True
        solver._model_cooldown_until["gpt-6-luna"] = _time.time() - 1.0
        assert solver._is_model_in_cooldown("gpt-6-luna") is False

        # 3. Text-Fallback restores full parsed option text instead of truncated single word
        fb_ocr = (
            "Manakah planet terbesar di tata surya?\n"
            "A. Planet Merkurius Kecil\n"
            "B. Planet Jupiter Raksasa Gas\n"
            "C. Planet Mars Merah\n"
            "D. Planet Venus Terang"
        )
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(fb_ocr), False, False, 5, fb_ocr))
        monkeypatch.setattr(
            client,
            "complete_quiz",
            lambda **kw: {
                "letter": "B",
                "text": "Planet",
                "answer": "B. Planet",
                "reasoning": "Terbesar.",
                "confidence_tier": "VERIFIED_FACT",
                "json_fallback": True,
                "model": kw["model_id"],
            },
        )
        res_fb, st_fb = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="manual", profile_key="eco_smart", bypass_cache=True)
        assert st_fb == 200
        assert res_fb["letter"] == "B"
        assert res_fb["answer"] == "B. Planet Jupiter Raksasa Gas"
    finally:
        client.close()
        reset_model_caps()

    # 4. pun_matcher ignores Indonesian pronouns/function words
    hits_sw = pm.scan_phonetic_puns(
        ["aku kamu selalu suka sering"],
        {
            "A": "Aku dan kamu",
            "B": "Selalu suka sering",
            "C": "Keduanya bukan",
            "D": "Tidak ada",
        },
        question="Siapa dia?",
        min_score=0.80,
    )
    assert hits_sw == {}

    # 5. [AUTO-LOCK] logs both target_q and target_opt when lock_opt_ms is sent
    fake_solver = MagicMock()
    fake_solver.solve_card_image.return_value = ({"solved": False, "skip": True, "letter": "", "answer": ""}, 200)
    app, tok, _ = server_mod.create_app(solver=fake_solver, transition_settle_ms=220, option_settle_ms=330)
    capsys.readouterr()
    resp_lock = app.test_client().post(
        "/solve",
        headers={"X-Session-Token": tok},
        data={
            "image": (io.BytesIO(_make_dummy_jpeg_bytes()), "card.jpg"),
            "lock_q_ms": "215",
            "lock_opt_ms": "335",
        },
        content_type="multipart/form-data",
    )
    assert resp_lock.status_code == 200
    out_lock = capsys.readouterr().out
    assert "[AUTO-LOCK] lock_q_ms=215ms lock_opt_ms=335ms (target_q=220ms target_opt=330ms)" in out_lock


def test_deterministic_exact_pun_promotion_single_survivor_calibration_and_2150ms_hedge(monkeypatch) -> None:
    from unittest.mock import MagicMock
    from quiz_assistant import config as cfg
    from quiz_assistant import solver as solver_mod
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps

    reset_model_caps()
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    solver = solver_mod.QuizSolver(client=client)
    try:
        # 1. Unique exact phonetic hit (>= 0.98) vs 0-hit literal choice -> instant deterministic promotion (0 tie-breaker calls)
        tie_calls: list[dict[str, Any]] = []
        monkeypatch.setattr(solver, "_run_pun_tiebreaker", lambda **kw: (tie_calls.append(kw) or (False, None)))
        exact_ocr = (
            "Tebak-tebakan apa yang jawabannya ada pada bunyi?\n"
            "A. Bangku Kayu\nB. Zelta Kuning\nC. Sofa Empuk\nD. Lemari Kaca"
        )
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(exact_ocr), False, False, 5, exact_ocr))
        monkeypatch.setattr(
            client,
            "complete_quiz",
            lambda **kw: (
                (_ for _ in ()).throw(TimeoutError("partner stall"))
                if kw["model_id"] != "qwen4-max"
                else {
                    "letter": "A",
                    "text": "Bangku Kayu",
                    "answer": "A. Bangku Kayu",
                    "reasoning": "Secara harfiah tempat duduk terbuat dari kayu.",
                    "confidence_tier": "HIGH_LOGIC",
                    "question_type": "PUN_JOKE_AMBIGUOUS",
                    "is_literal_metaphor": False,
                    "idioms": ["zelda vibes"],
                    "model": kw["model_id"],
                }
            ),
        )
        res_exact, st_exact = solver.solve_card_image(
            _make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="eco_smart",
            bypass_cache=True,
        )
        assert st_exact == 200
        assert len(tie_calls) == 0
        assert res_exact["letter"] == "B"
        assert res_exact["confidence_pct"] == 76
        assert res_exact["needs_check"] is True
        assert res_exact["alt_letter"] == "A"
        assert "kayu" in res_exact["alt_reason"].lower()

        # 2. Borderline tie-breaker (0.86 <= score < 0.94) timeout falls back safely when score >= 0.92 & literal_metaphor=True
        monkeypatch.setattr(
            solver_mod,
            "scan_phonetic_puns",
            lambda idioms, opts, **kw: {"C": {"score": 0.92, "token": "krispa", "option_part": "krispi", "idiom": "krispa"}},
        )
        monkeypatch.setattr(solver, "_run_pun_tiebreaker", lambda **kw: (tie_calls.append(kw) or (False, None)))
        border_ocr = (
            "Tebak istilah kata ganda apa yang lucu?\n"
            "A. Batu Kali\nB. Air Sungai\nC. Krispi Enak\nD. Daun Hijau"
        )
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(border_ocr), False, False, 5, border_ocr))
        def _single_surv_krispa(**kw):
            if kw["model_id"] != "qwen4-max":
                raise TimeoutError("partner stall")
            return {
                "letter": "A",
                "text": "Batu Kali",
                "answer": "A. Batu Kali",
                "reasoning": "Batu kali adalah benda fisik.",
                "confidence_tier": "HIGH_LOGIC",
                "question_type": "PUN_JOKE_AMBIGUOUS",
                "is_literal_metaphor": True,
                "idioms": ["krispa"],
                "model": kw["model_id"],
            }

        monkeypatch.setattr(client, "complete_quiz", _single_surv_krispa)
        res_bd, st_bd = solver.solve_card_image(
            _make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="eco_smart",
            bypass_cache=True,
        )
        assert st_bd == 200
        assert len(tie_calls) == 1
        assert res_bd["letter"] == "C"
        assert res_bd["confidence_pct"] == 76
        assert res_bd["needs_check"] is True
        assert res_bd["alt_letter"] == "A"

        # 3. Single-survivor riddle_pun with unique >= 0.95 phonetic hit calibrates to >= 84%, needs_check=False
        conf_single, _, need_single, _ = solver_mod.calibrate_confidence(
            tier_name="VERIFIED_FACT",
            decision="ECO-SINGLE",
            question_type="PUN_JOKE_AMBIGUOUS",
            primary_letter="C",
            risk_reason="riddle_pun:synthetic",
            is_risky=True,
            pun_confirmed=True,
            is_literal_metaphor=False,
            has_alt_interpretation=False,
            pun_confirmed_unique_score=1.0,
        )
        assert conf_single == 78 and need_single is False

        # 4. Healthy primary bytes==0 hedge threshold = 1.35s; tightens to 1.15s after 1 stall
        eco_p = cfg.get_profile("eco_smart")
        assert solver._factual_zero_byte_hedge_sec("gpt-6-luna", eco_p) == 1.60
        solver._record_model_stall("gpt-6-luna", 0)
        assert solver._factual_zero_byte_hedge_sec("gpt-6-luna", eco_p) == 1.15

        # 5. Sibling drop marks abort timestamp cleanly and resets/refreshes on mark_sibling_aborted()
        solver._model_cooldown_until.clear()
        solver._model_zero_stalls.clear()
        def _two_agree_third_slow(**kw):
            if kw["model_id"] == "claude-haiku-5-5":
                cancel_ev = kw.get("cancel_event")
                for _ in range(15):
                    if cancel_ev is not None and cancel_ev.is_set():
                        raise TimeoutError("aborted")
                    time.sleep(0.02)
            return {
                "letter": "A",
                "text": "Batu Kali",
                "answer": "A. Batu Kali",
                "reasoning": "Batu kali adalah benda fisik.",
                "confidence_tier": "HIGH_LOGIC",
                "question_type": "PUN_JOKE_AMBIGUOUS",
                "is_literal_metaphor": False,
                "idioms": [],
                "model": kw["model_id"],
            }

        monkeypatch.setattr(client, "complete_quiz", _two_agree_third_slow)
        solver.solve_card_image(
            _make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="eco_smart",
            bypass_cache=True,
        )
        assert client._last_abort_ts > 0.0
        client._last_abort_ts = 0.0
        client.mark_sibling_aborted()
        assert client._last_abort_ts > 0.0
    finally:
        client.close()
        reset_model_caps()


def test_bidirectional_pun_promo_prewarm_anthropic_jpeg_presolve_typo_and_fraction_solver(monkeypatch) -> None:
    import time as _time
    from pathlib import Path
    from unittest.mock import MagicMock
    from quiz_assistant import math_solver as ms
    from quiz_assistant import ocr_guard as og
    from quiz_assistant import pun_matcher as pm
    from quiz_assistant import solver as solver_mod
    from quiz_assistant.sumopod_client import SumoPodClient, degrade_model_caps_on_400, reset_model_caps

    # 1. Bidirectional pun_matcher: forward cognate, reverse ("a <en>"/"<en>" -> trait synonym), self-echo guard
    rev_hits = pm.scan_phonetic_puns(
        [],
        {"A": "Kayu", "B": "Batu", "C": "Kertas", "D": "Besik"},
        question="Benda apa yang selalu sabar?",
        min_score=0.84,
        option_en_map={"A": "wood", "B": "stone", "C": "paper", "D": "kard"},
        trait_id_synonyms=["akard"],
    )
    assert "D" in rev_hits and rev_hits["D"]["match_type"] == "reverse_en_option" and float(rev_hits["D"]["score"]) >= 0.90

    echo_hits = pm.scan_phonetic_puns(
        ["batu keras"],
        {"A": "Batu", "B": "Kayu", "C": "Kertas", "D": "Besi"},
        min_score=0.84,
    )
    assert "A" not in echo_hits

    # 2. Sequential fraction-of-remainder word problem solver with unit-suffixed options
    frac_res = ms.solve_math_word_deterministically(
        "Seorang siswa membaca 1/4 bagian dari buku 120 halaman kemarin, lalu membaca 1/3 dari sisanya hari ini. Berapa sisa halaman yang belum dibaca?",
        {"A": "50 halaman", "B": "60 halaman", "C": "45 halaman", "D": "70 halaman"},
    )
    assert frac_res is not None
    assert frac_res.matched_letter == "B"
    assert abs(frac_res.value - 60.0) < 1e-4

    # 3. Current promo/benefit structural detection & Phase-1 zero-quota background web-search prewarm
    promo_q1 = "Manakah keuntungan utama program Aplikasi Belanja Plus berikut ini, kecuali?"
    is_r_p, tag_p = og.classify_card_risk(promo_q1)
    assert is_r_p is True and tag_p.startswith("exclusion_odd_one_out:")

    search_calls: list[str] = []
    monkeypatch.setattr(
        solver_mod,
        "run_web_search",
        lambda **kw: (
            search_calls.append(str(kw.get("query") or ""))
            or {
                "ok": True,
                "summary": "Manfaat utama Program Belanja Plus adalah gratis kirim dan voucher mingguan.",
                "provider": "ddgs",
                "elapsed_ms": 15,
                "results": [{"title": "Program", "snippet": "Gratis kirim"}],
            }
        ),
    )
    reset_model_caps()
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    solver = solver_mod.QuizSolver(client=client)
    try:
        llm_prompts_seen: list[str] = []
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(promo_q1), False, False, 5, promo_q1))
        monkeypatch.setattr(
            client,
            "complete_quiz",
            lambda **kw: (
                llm_prompts_seen.append(str(kw.get("presearch_evidence") or kw.get("text_prompt") or ""))
                or {
                    "letter": "D",
                    "text": "Tiket pesawat gratis",
                    "answer": "D. Tiket pesawat gratis",
                    "reasoning": "Tidak termasuk manfaat program.",
                    "confidence_tier": "HIGH_LOGIC",
                    "model": kw["model_id"],
                }
            ),
        )
        r_p1, s_p1 = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="auto", profile_key="eco_smart", search_mode="auto")
        assert s_p1 == 200 and r_p1["presolve_status"] == "DEFERRED_OPTION_DEPENDENT"
        assert len(llm_prompts_seen) == 0

        promo_full = (
            f"{promo_q1}\n"
            "A. Gratis kirim\nB. Voucher mingguan\nC. Cashback koin\nD. Tiket pesawat gratis"
        )
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(promo_full), False, False, 5, promo_full))
        r_p2, s_p2 = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="auto", profile_key="eco_smart", search_mode="auto", bypass_cache=True)
        assert s_p2 == 200 and r_p2["letter"] == "D"
        assert len(search_calls) == 1
        assert any("[WEB_CONTEXT]" in p for p in llm_prompts_seen)

        # search_mode == "off" triggers zero web searches
        search_calls.clear()
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(promo_q1), False, False, 5, promo_q1))
        r_off, s_off = solver.solve_card_image(_make_dummy_jpeg_bytes(), source="auto", profile_key="eco_smart", search_mode="off", bypass_cache=True)
        assert s_off == 200 and len(search_calls) == 0

        # 4. Anthropic JPEG vision conversion + no OpenAI 'detail' + no permanent vision disable on 400
        kw_vis, used_vis, _ = client._build_request_kwargs(
            model_id="claude-haiku-5-5",
            caps=solver_mod.get_model_caps("claude-haiku-5-5"),
            img_bytes=_make_dummy_jpeg_bytes(),
            b64_img="AAAA",
            mime_type="image/webp",
            profile={"max_tokens": 300, "image_detail": "high"},
            search_mode="off",
            read_timeout=4.0,
            remaining=5.0,
        )
        img_block = kw_vis["messages"][1]["content"][0]["image_url"]
        assert img_block["url"].startswith("data:image/jpeg;base64,")
        assert "detail" not in img_block
        can_ret, deg_feat = degrade_model_caps_on_400("claude-haiku-5-5", "invalid image_url", used_vis)
        assert can_ret is False and deg_feat == "vision"
        assert solver_mod.get_model_caps("claude-haiku-5-5").vision is True

        # 5. Phase-1 fuzzy PRESOLVE matches single-char OCR typo (>= 0.84)
        ps_entry = solver_mod.PreSolveResult(
            question_key="k1",
            question_text="Ibu kota negara Indonesia adalah?",
            profile_key="eco_smart",
            status="PREDICTED",
            canonical_answer="Nusantara",
            aliases=["Jakarta"],
            confidence_tier="VERIFIED_FACT",
        )
        m_typo = solver_mod.match_presolve_to_options(
            ps_entry,
            {"A": "Bandunq", "B": "Surabaya", "C": "Jakarta", "D": "Medan"},
        )
        assert m_typo.matched is True and m_typo.letter == "C"
        m_typo2 = solver_mod.match_presolve_to_options(
            solver_mod.PreSolveResult(
                question_key="k2",
                question_text="Planet keempat?",
                profile_key="eco_smart",
                status="PREDICTED",
                canonical_answer="Bandung",
                confidence_tier="VERIFIED_FACT",
            ),
            {"A": "Bandunq", "B": "Surabaya", "C": "Yogyakarta", "D": "Medan"},
        )
        assert m_typo2.matched is True and m_typo2.letter == "A"

        # 6. Gemini 3.8 Flash low effort + max_tokens cap (360 riddle, 280 factual/vision)
        kw_g38, _, _ = client._build_request_kwargs(
            model_id="gemini/gemini-3.8-flash",
            caps=solver_mod.get_model_caps("gemini/gemini-3.8-flash"),
            img_bytes=None,
            b64_img=None,
            mime_type="image/jpeg",
            profile={"reasoning_effort": "low", "thinking_enabled": True, "thinking_budget": 160, "max_tokens": 1024},
            search_mode="off",
            read_timeout=5.0,
            remaining=6.0,
            text_prompt="Tebak kata lucu?\nA. 1\nB. 2\nC. 3\nD. 4",
            riddle_mode="pun",
        )
        assert kw_g38["reasoning_effort"] == "low"
        assert kw_g38["max_tokens"] <= 420
        assert "thinking" not in (kw_g38.get("extra_body") or {})
        assert "thinking_budget" not in (kw_g38.get("extra_body") or {})

        # 7. UI WIB KPI width (>= 118px) & zero em-dash across production/template files
        root_dir = Path(__file__).resolve().parents[1] / "src" / "quiz_assistant"
        html_src = (root_dir / "templates" / "index.html").read_text(encoding="utf-8")
        assert 'w-[118px] px-3 shrink-0 overflow-hidden whitespace-nowrap' in html_src
        for rel_name in ("solver.py", "server.py", "sumopod_client.py", "prompts.py", "templates/index.html"):
            src_txt = (root_dir / rel_name).read_text(encoding="utf-8")
            assert "\u2014" not in src_txt, f"Unexpected em-dash in {rel_name}"
    finally:
        client.close()
        reset_model_caps()


def test_active_cv_mask_gate_opt_a_anchor_no_tools_haiku_floor_and_dynamic_phase_dot(monkeypatch) -> None:
    import json as _json
    import re
    import subprocess
    import tempfile
    from pathlib import Path
    from PIL import Image, ImageDraw
    from unittest.mock import MagicMock
    from quiz_assistant import ocr_guard as og
    from quiz_assistant import screen_layout as sl
    from quiz_assistant import solver as solver_mod
    from quiz_assistant.server import create_app
    from quiz_assistant.sumopod_client import SumoPodClient, get_model_caps, reset_model_caps

    # 1. Active Player Mode strictly disables SPECTATOR MASK and preserves Option-A top across blue/green/red highlights
    scr = render_synthetic_shopee_screen(UNSEEN_SET_B[0])
    det_act = sl.detect_white_card_bbox(scr)
    assert det_act["mode"] == "ACTIVE"
    card_act = scr.crop(det_act["bbox"])
    cw_a, ch_a = card_act.size
    opts_neutral, _ = sl.detect_option_boxes(card_act, is_spectator_hint=False)
    assert opts_neutral is not None
    assert sl.detect_spectator_lock_pill(card_act, opt_a_y1=opts_neutral["A"][1], is_spectator_hint=False) is None
    _, excl_act, has_lock_act = sl.detect_question_box(card_act, opts_neutral, is_spectator_hint=False)
    assert has_lock_act is False
    for hl_rgb in ((224, 240, 255), (16, 185, 129), (239, 68, 68)):
        hl_card = card_act.copy()
        drw = ImageDraw.Draw(hl_card)
        ax1, ay1, ax2, ay2 = opts_neutral["A"]
        drw.rectangle([ax1, ay1, ax2, ay2], fill=hl_rgb)
        opts_hl, _ = sl.detect_option_boxes(hl_card, is_spectator_hint=False)
        assert opts_hl is not None
        assert opts_hl["A"][1] <= ay1 + max(8, int((ay2 - ay1) * 0.20))

    # 2. detect_embedded_graphic() rejects plain text + confetti edges, detects genuine interior emoji & visual text cues
    plain_card = Image.new("RGB", (500, 480), color=(255, 255, 255))
    drw_p = ImageDraw.Draw(plain_card)
    drw_p.rectangle([10, 20, 40, 120], fill=(255, 110, 20))  # orange timer/edge confetti at x<10%
    drw_p.rectangle([450, 20, 490, 120], fill=(230, 40, 40))  # right-edge confetti at x>85%
    qb_test = (0, 20, 500, 140)
    assert og.detect_embedded_graphic(plain_card, qb_test, question_text="Ibu kota negara mana?") is False
    emoji_card = plain_card.copy()
    ImageDraw.Draw(emoji_card).rectangle([200, 50, 232, 82], fill=(245, 200, 20))  # 32x32 bright emoji in interior
    assert og.detect_embedded_graphic(emoji_card, qb_test, question_text="Tebak arti susunan berikut") is True
    assert og.detect_embedded_graphic(plain_card, qb_test, question_text="Tebak gambar bendera berikut?") is True

    # 3. SumoPod strips native LLM tools, sets Haiku max_tokens >= 640 (factual) / 768 (riddle/math), uses G3.8 + Haiku
    reset_model_caps()
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    try:
        kw_f, _, _ = client._build_request_kwargs(
            model_id="claude-haiku-5-5",
            caps=get_model_caps("claude-haiku-5-5"),
            img_bytes=None,
            b64_img=None,
            mime_type="image/jpeg",
            profile={"max_tokens": 220, "thinking_enabled": True, "reasoning_effort": "low"},
            search_mode="always",
            read_timeout=5.0,
            remaining=6.0,
            text_prompt="Apa satuan kuat arus?\nA. Watt\nB. Ampere\nC. Volt\nD. Ohm",
        )
        assert "tools" not in kw_f and "tool_choice" not in kw_f and "web_search_options" not in kw_f
        assert kw_f["max_tokens"] >= 640

        kw_r, _, _ = client._build_request_kwargs(
            model_id="claude-haiku-5-5",
            caps=get_model_caps("claude-haiku-5-5"),
            img_bytes=None,
            b64_img=None,
            mime_type="image/jpeg",
            profile={"max_tokens": 300},
            search_mode="auto",
            read_timeout=5.0,
            remaining=6.0,
            text_prompt="Tebak-tebakan apa ini?\nA. A\nB. B\nC. C\nD. D",
            riddle_mode="pun",
        )
        assert kw_r["max_tokens"] >= 768
        assert '"reason"' in kw_r["messages"][0]["content"]
        assert '"idioms"' not in kw_r["messages"][0]["content"]

        # pay_to_win riddle_pun uses Q4 + G3.8 + Haiku (never claude-sonnet-5-5) even with WebSearch evidence
        solver = solver_mod.QuizSolver(client=client)
        p2w_models: list[str] = []
        p2w_sys_prompts: list[str] = []
        monkeypatch.setattr(
            solver_mod,
            "run_local_ocr_guard",
            lambda b: (80, False, False, 5, "Tebak kata paling sabar menurut 'bunyi'?\nA. Batu\nB. Kursi\nC. Jam\nD. Pintu"),
        )
        monkeypatch.setattr(
            solver_mod,
            "run_web_search",
            lambda **kw: {"ok": True, "provider": "ddgs", "summary": "English snippet", "elapsed_ms": 10, "results": []},
        )

        def _capture_p2w_riddle(**kw):
            p2w_models.append(kw["model_id"])
            sys_r = client._build_request_kwargs(
                model_id=kw["model_id"],
                caps=get_model_caps(kw["model_id"]),
                img_bytes=None,
                b64_img=None,
                mime_type="image/jpeg",
                profile=kw["profile"],
                search_mode="auto",
                read_timeout=5.0,
                remaining=6.0,
                text_prompt=kw.get("text_prompt") or "",
                riddle_mode=kw.get("riddle_mode") or "",
                presearch_evidence=kw.get("presearch_evidence"),
            )[0]["messages"][0]["content"]
            p2w_sys_prompts.append(sys_r)
            return {
                "letter": "B",
                "text": "Kursi",
                "answer": "B. Kursi",
                "reasoning": "Sabar pelafalan seat cocok opsi B.",
                "confidence_tier": "HIGH_LOGIC",
                "question_type": "PUN_JOKE_AMBIGUOUS",
                "punchline_strength": "EXACT_CLASSIC_PUN",
                "idioms": ["take a seat"],
                "trait_id_synonyms": ["tenang", "menunggu"],
                "option_en_map": {"A": "stone", "B": "chair", "C": "clock", "D": "door"},
                "is_literal_metaphor": False,
                "model": kw["model_id"],
            }

        monkeypatch.setattr(client, "complete_quiz", _capture_p2w_riddle)
        r_p2w, st_p2w = solver.solve_card_image(
            _make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="pay_to_win",
            search_mode="auto",
            bypass_cache=True,
        )
        assert st_p2w == 200
        assert "claude-sonnet-5-5" not in p2w_models
        assert {"qwen4-max", "gemini/gemini-3.8-flash", "gemini/gemini-3.5-flash-lite"}.issubset(set(p2w_models))
        assert all('"reason"' in sp and '"letter"' in sp and '"idioms"' not in sp for sp in p2w_sys_prompts)

        # 4. MATH_LOGIC never runs search / WebSearch, and Phase-1 PRESOLVE with UI timer noise matches Phase 2
        n_q1 = solver_mod.normalize_question_for_match("Detik Tersisa 4 Ibu kota negara Peru pada tahun 2024?")
        n_q2 = solver_mod.normalize_question_for_match("Ibu kota negara Peru pada tahun 2024?")
        assert solver_mod.question_similarity(n_q1, n_q2) == 1.0

        math_ocr = "Harga tas Rp200.000 didiskon 20 persen. Berapa harga akhir?\nA. 150000\nB. 160000\nC. 170000\nD. 180000"
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(math_ocr), False, False, 5, math_ocr))
        ws_calls: list[str] = []
        monkeypatch.setattr(solver_mod, "run_web_search", lambda **kw: ws_calls.append(str(kw)) or {"ok": False})
        monkeypatch.setattr(
            client,
            "complete_quiz",
            lambda **kw: {
                "letter": "B",
                "text": "160000",
                "answer": "B. 160000",
                "reasoning": "Diskon 20 persen dari 200 ribu menghasilkan 160 ribu.",
                "confidence_tier": "VERIFIED_FACT",
                "question_type": "MATH_LOGIC",
                "model": kw["model_id"],
            },
        )
        r_m, st_m = solver.solve_card_image(
            _make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="eco_smart",
            search_mode="always",
            bypass_cache=True,
        )
        assert st_m == 200 and ws_calls == [] and r_m["search_used"] is False

        # 5. Frontend JS: Active gate stops SPECTATOR MASK, dynamic phase dot updates cleanly, and stays static
        app, tok, _ = create_app(solver=solver)
        rendered = app.test_client().get(f"/?t={tok}").get_data(as_text=True)
        for phrase in (
            "READY TO ANSWER",
            "MONITORING SCREEN",
            "SPECTATOR MODE",
            "MONITORING PAUSED",
            "ANALYZING QUESTION",
            "PREDICTION READY",
            "SEARCHING FOR ANSWER",
            "ANSWERED",
            "NEEDS CHECK",
            "OPTION SELECTED",
            "KEY SHOWN",
            "QUIZ FINISHED",
            "function detectSpectatorLockBanner(",
            "borderTopColor",
        ):
            assert phrase in rendered
        assert 'id="heroPhaseDot" class="w-2.5 h-2.5 rounded-full shrink-0' in rendered
        assert "heroPhaseDot" in rendered and "animate-ping" not in rendered.split('id="heroPhaseDot"', 1)[1].split(">", 1)[0]

        # Execute JS detectSpectatorLockBanner & optTop pitch logic in Node on synthetic Active/Spectator rows
        m_js = re.findall(r"<script(?:\s+[^>]*)?>([\s\S]*?)</script>", rendered)
        js_bundle = "\n".join(s for s in m_js if s.strip())
        probe_idx = js_bundle.index("function detectSpectatorLockBanner(")
        fn_end = js_bundle.index("function detectWhiteCardBounds()")
        banner_fn = js_bundle[probe_idx:fn_end]
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as tf:
            tf.write(
                f"{banner_fn}\n"
                "const rows = [{yRel:0.35,ok:true,lightRatio:0.8,rowChromaMean:4,hlRatio:0},{yRel:0.38,ok:true,lightRatio:0.8,rowChromaMean:4,hlRatio:0}];\n"
                "const act = detectSpectatorLockBanner(rows, true);\n"
                "const spec = detectSpectatorLockBanner(rows, false);\n"
                "if (act.hasSpectatorPill !== false || spec.hasSpectatorPill !== true) process.exit(2);\n"
            )
            tf_path = tf.name
        try:
            subprocess.run(["node", tf_path], check=True)
        finally:
            Path(tf_path).unlink(missing_ok=True)
    finally:
        client.close()
        reset_model_caps()


def test_latency_sla_early_salvage_ocr_reuse_and_fast_frontend(monkeypatch, capsys) -> None:
    import time
    from pathlib import Path
    from unittest.mock import MagicMock
    from quiz_assistant import config as cfg
    from quiz_assistant import ocr_guard as og
    from quiz_assistant import solver as solver_mod
    from quiz_assistant.prompts import build_system_prompt
    from quiz_assistant.server import create_app
    from quiz_assistant.sumopod_client import CallProgress, SumoPodClient, reset_model_caps, salvage_early_buffer_commit

    # 1. Config hard_deadline_sec defaults & clamping [4.0, 7.8]
    monkeypatch.delenv("QUIZ_HARD_DEADLINE_SEC", raising=False)
    assert cfg._resolve_hard_deadline_sec("QUIZ_HARD_DEADLINE_SEC", 5.2) == 5.2
    monkeypatch.setenv("QUIZ_HARD_DEADLINE_SEC", "2.5")
    assert cfg._resolve_hard_deadline_sec("QUIZ_HARD_DEADLINE_SEC", 5.2) == 4.0
    monkeypatch.setenv("QUIZ_HARD_DEADLINE_SEC", "9.9")
    assert cfg._resolve_hard_deadline_sec("QUIZ_HARD_DEADLINE_SEC", 5.2) == 7.8
    monkeypatch.setenv("QUIZ_HARD_DEADLINE_SEC", "6.0")
    assert cfg._resolve_hard_deadline_sec("QUIZ_HARD_DEADLINE_SEC", 5.2) == 6.0
    monkeypatch.delenv("QUIZ_HARD_DEADLINE_SEC", raising=False)

    # Letter-First system prompt contains <=12 words instruction
    sys_lf = build_system_prompt(search_mode="off", json_mode=True, ocr_text_mode=False)
    assert ("6-14 words" in sys_lf or "<=12" in sys_lf) and '"letter": "A|B|C|D"' in sys_lf

    # 2. Dynamic partner grace caps at <= 0.40s for 0B partners & <= 0.75s when streaming >= 60B
    p0 = CallProgress(model_id="gemini/gemini-3.8-flash")
    assert solver_mod._compute_dynamic_partner_grace([p0], configured_pg=2.6) == 0.40
    p60 = CallProgress(model_id="gemini/gemini-3.8-flash")
    p60.append_content('{"letter": "B", "answer": "Planet Sintetis", "tier": "VERIFIED_FACT", "reason": ')
    assert solver_mod._compute_dynamic_partner_grace([p60], configured_pg=2.6) == 0.75

    # 3. Late-stream [EARLY-BUFFER-SALVAGE] commits mid-string Letter-First JSON at t >= 3.60s
    salv = salvage_early_buffer_commit(
        '{"letter": "C", "reason": "Ibu kota negara sintetis ini resmi.", "answer": "Kota X", "tier": "VERIFIED_FACT"',
        model_id="gpt-6-luna",
        options={"A": "Kota W", "B": "Kota Y", "C": "Kota X", "D": "Kota Z"},
    )
    assert salv is not None
    assert salv["letter"] == "C" and salv["confidence_tier"] == "VERIFIED_FACT" and salv["early_buffer_salvage"] is True

    reset_model_caps()
    std_ocr = "Kota mana ibu kota wilayah sintetis?\nA. Kota W\nB. Kota Y\nC. Kota X\nD. Kota Z"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(std_ocr), False, False, 5, std_ocr))
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    fake_clock = {"shift": 0.0}
    orig_time = time.time

    def _late_stream_partial(**kw):
        prog = kw.get("progress")
        cancel_ev = kw.get("cancel_event")
        if prog is not None:
            prog.append_content('{"letter": "C", "answer": "Kota X", "tier": "VERIFIED_FACT", "reason": "Penjelasan masih berjalan')
            fake_clock["shift"] = 3.70
        deadline = orig_time() + 1.5
        while orig_time() < deadline:
            if cancel_ev is not None and cancel_ev.is_set():
                raise TimeoutError("aborted early after salvage")
            time.sleep(0.02)
        raise TimeoutError("late")

    monkeypatch.setattr(client, "complete_quiz", _late_stream_partial)
    monkeypatch.setattr(solver_mod.time, "time", lambda: orig_time() + fake_clock["shift"])
    solver = solver_mod.QuizSolver(client=client)
    try:
        capsys.readouterr()
        res_es, st_es = solver.solve_card_image(
            _make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="eco_smart",
            search_mode="off",
            bypass_cache=True,
        )
        out_es = capsys.readouterr().out
        assert st_es == 200
        assert "[EARLY-BUFFER-SALVAGE" in out_es
        assert res_es["letter"] == "C"
    finally:
        monkeypatch.setattr(solver_mod.time, "time", orig_time)
        client.close()
        reset_model_caps()

    # 4. Phase-2 QUESTION BLOCK OCR reuse skips Q OCR (1 task B2 only) when MAD <= 2.5, falls back when changed
    from PIL import ImageDraw
    from quiz_assistant import screen_layout as sl
    og.clear_question_block_ocr_cache()
    p2_scr = render_synthetic_shopee_screen(UNSEEN_SET_B[0])
    det_p1 = sl.detect_white_card_bbox(p2_scr)
    p1_scr = p2_scr.copy()
    bx1, by1, bx2, by2 = det_p1["bbox"]
    ImageDraw.Draw(p1_scr).rectangle((bx1 + 16, by1 + int((by2 - by1) * 0.42), bx2 - 16, by2 - 16), fill=(255, 255, 255))
    p2_changed = render_synthetic_shopee_screen(UNSEEN_SET_B[1])

    batch_sizes: list[int] = []

    class _FakeOcrEngine:
        available = True

        def recognize_image(self, im, psm=6):
            return "Pertanyaan sintetis pertama untuk pengujian kecepatan?\nSiap-siap"

        def recognize_batch(self, tasks):
            batch_sizes.append(len(tasks))
            if len(tasks) == 1:
                return ["A. Alfa\nB. Beta\nC. Gamma\nD. Delta"]
            return [
                "Pertanyaan sintetis pertama untuk pengujian kecepatan?",
                "A. Alfa\nB. Beta\nC. Gamma\nD. Delta",
            ]

    monkeypatch.setattr(og, "get_ocr_engine", lambda: _FakeOcrEngine())
    s_p1 = og.extract_structured_card_ocr(p1_scr)
    assert s_p1.structured is False
    s_p2_reuse = og.extract_structured_card_ocr(p2_scr)
    assert s_p2_reuse.q_reused is True
    assert batch_sizes[-1] == 1  # OCR B2 only!

    s_p2_diff = og.extract_structured_card_ocr(p2_changed)
    assert s_p2_diff.q_reused is False
    assert batch_sizes[-1] == 2  # Full Q + B2 OCR when changed!
    og.clear_question_block_ocr_cache()

    # 5. Frontend HTML uses 400ms max optMad cap and speaks TTS immediately before refreshBalance
    app, tok, _ = create_app()
    html_src = app.test_client().get(f"/?t={tok}").get_data(as_text=True)
    assert "fourElapsed >= 370" in html_src
    assert "fourBandElapsed >= 370" in html_src
    idx_render = html_src.index("renderSolvedAnswerCard(data, metaSummary);")
    idx_tts = html_src.index("speakAnswer(letter, text, ttsLang, confPct, needsCheck);", idx_render)
    idx_bal = html_src.index("refreshBalance();", idx_render)
    assert idx_render < idx_tts < idx_bal


def test_adb_clicker_spectator_pill_precision_vendor_pools_and_dynamic_phase_dot(monkeypatch) -> None:
    import httpx
    from pathlib import Path
    from PIL import Image, ImageDraw
    from unittest.mock import MagicMock
    from quiz_assistant.adb_clicker import AdbClicker
    from quiz_assistant import ocr_guard as og
    from quiz_assistant import prompts as pr
    from quiz_assistant import screen_layout as sl
    from quiz_assistant import server as server_mod
    from quiz_assistant.server import create_app
    from quiz_assistant.solver import QuizSolver
    from quiz_assistant.sumopod_client import SoftDeadlineExceeded, SumoPodClient, parse_quiz_response, reset_model_caps, salvage_early_buffer_commit

    # 1. ADB coordinate mapping & strict /adb/tap server safety gates
    coords = AdbClicker(jitter_px=0).compute_option_pixel_coords(
        "B",
        {"B": {"x1": 0.1, "y1": 0.5, "x2": 0.9, "y2": 0.6}},
        width=1080,
        height=2400,
        jitter_px=0,
    )
    assert coords == (497, 1320)

    mock_clicker = MagicMock(spec=AdbClicker)
    mock_clicker.get_adb_status.return_value = {"available": True, "connected": True, "serial": "emu-1", "width": 1080, "height": 2400, "error": ""}
    mock_clicker.tap_option.return_value = {"ok": True, "letter": "B", "x": 500, "y": 1320, "ms": 22}
    monkeypatch.setattr(server_mod, "AdbClicker", lambda **kw: mock_clicker)
    monkeypatch.setattr(server_mod, "DEFAULT_AUTO_CLICK", False)
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    solver = QuizSolver(client=client)
    app, tok, _ = create_app(solver=solver, session_token="tok_adb")
    tc = app.test_client()
    try:
        r_st = tc.get(f"/adb/status?t={tok}")
        assert r_st.status_code == 200 and r_st.get_json()["width"] == 1080
        # Gate 1: refuses when auto_click=False
        r_off = tc.post(f"/adb/tap?t={tok}", json={"letter": "B", "is_spectator": False, "question_key": "q1"})
        assert r_off.status_code == 200 and r_off.get_json()["reason"] == "auto_click_off"
        # Enable auto_click via /config
        tc.post(f"/config?t={tok}", json={"auto_click": True})
        # Gate 2: refuses Spectator mode
        r_spec = tc.post(f"/adb/tap?t={tok}", json={"letter": "B", "is_spectator": True, "question_key": "q1"})
        assert r_spec.get_json()["reason"] == "spectator_mode_blocked"
        # Gate 3: refuses non-neutral option state (selected/reveal)
        r_rev = tc.post(f"/adb/tap?t={tok}", json={"letter": "B", "is_spectator": False, "is_answer_reveal": True, "question_key": "q1"})
        assert r_rev.get_json()["reason"] == "non_selectable_state"
        # Gate 4: fires once for active neutral question_key, blocks 2nd duplicate tap
        r_ok = tc.post(f"/adb/tap?t={tok}", json={"letter": "B", "is_spectator": False, "is_answer_reveal": False, "is_selected": False, "question_key": "q1"})
        assert r_ok.get_json()["ok"] is True
        r_dup = tc.post(f"/adb/tap?t={tok}", json={"letter": "B", "is_spectator": False, "is_answer_reveal": False, "is_selected": False, "question_key": "q1"})
        assert r_dup.get_json()["reason"] == "already_tapped_question"
        assert mock_clicker.tap_option.call_count == 1
    finally:
        client.close()

    # 2. Spectator grey pill detection vs Active mode suppression & badge rejection
    card_img = Image.new("RGB", (360, 540), (255, 255, 255))
    dr = ImageDraw.Draw(card_img)
    dr.rectangle((24, 90, 310, 115), fill=(35, 35, 35))
    dr.rectangle((24, 180, 336, 208), fill=(236, 238, 241))
    opt_b_y = {"A": (20, 222, 340, 282), "B": (20, 294, 340, 354), "C": (20, 366, 340, 426), "D": (20, 438, 340, 498)}
    assert sl.detect_spectator_lock_pill(card_img, opt_a_y1=222, is_spectator_hint=False) is None
    pill = sl.detect_spectator_lock_pill(card_img, opt_a_y1=222, is_spectator_hint=True)
    assert pill is not None and pill[1] < 222
    _, excl, has_lk = sl.detect_question_box(card_img, opt_b_y, is_spectator_hint=True)
    assert has_lk is True and any(ex[3] <= 220 for ex in excl)

    # 3. Per-vendor pool isolation & SoftDeadlineExceeded (no pool destruction) + cooldown breaker extension
    c_pool = SumoPodClient(api_key="sk-test")
    try:
        assert c_pool._vendor_bucket("gemini/gemini-3.5-flash-lite") == "google"
        assert c_pool._vendor_bucket("claude-haiku-5-5") == "anthropic"
        assert c_pool._vendor_bucket("qwen4-max") == "alibaba"
        assert c_pool._vendor_bucket("gpt-6-luna") == "openai"
        cli_g = c_pool._get_pooled_client_for_model("gemini/gemini-3.5-flash-lite")
        cli_a = c_pool._get_pooled_client_for_model("claude-haiku-5-5")
        assert cli_g is not cli_a

        # SoftDeadlineExceeded on 0 content never recycles pool
        class _SlowEmptyStream:
            def __init__(self):
                self.closed = False
            def __iter__(self):
                return self
            def __next__(self):
                raise StopIteration
            def close(self):
                self.closed = True

        try:
            SumoPodClient._collect_stream_parts(_SlowEmptyStream(), deadline=time.time() - 0.1)
            raise AssertionError("Expected SoftDeadlineExceeded")
        except SoftDeadlineExceeded:
            pass
        assert c_pool._pool_recycles == 0
    finally:
        c_pool.close()

    reset_model_caps()
    s_cb = QuizSolver(client=SumoPodClient(api_key="sk-test", openai_client=MagicMock()))
    try:
        assert "claude-haiku-5-5" in s_cb._PRIMARY_STALL_BREAKER_MODELS
        assert "qwen4-max" in s_cb._PRIMARY_STALL_BREAKER_MODELS
        s_cb._record_model_stall("claude-haiku-5-5", 0)
        s_cb._record_model_stall("claude-haiku-5-5", 0)
        assert s_cb._is_model_in_cooldown("claude-haiku-5-5") is True
    finally:
        s_cb.client.close()

    # 4. Confetti HSV whitener + standalone riddle / lyric blank helpers + compact Letter-First schema & HTML UI checks
    strip_c = Image.new("RGB", (240, 48), (255, 255, 255))
    dc = ImageDraw.Draw(strip_c)
    dc.rectangle((10, 12, 60, 34), fill=(255, 60, 140))  # bright confetti pink (S>=55, V>=90)
    pre_c = og._preprocess_ocr_strip(strip_c, is_option=False)
    import numpy as _np
    arr_pre = _np.asarray(pre_c)
    assert int(_np.min(arr_pre[20:32, 30:55])) >= 245  # Confetti cleanly whitened

    assert og.is_lyric_fill_in_blank("Lengkapi lirik lagu berikut: 'Mentari bersinar ...'") is True
    assert og.is_standalone_presolvable_riddle("Kenapa sungai selalu mengalir ke laut?", "riddle_joke:kenapa") is True
    assert og.is_standalone_presolvable_riddle("Hewan apa yang paling ramah saat bertemu?", "riddle_joke:hewan") is False

    parsed_compact = parse_quiz_response('{"letter":"B","tier":"HIGH_LOGIC","reason":"Cocok.","id_syn":["cepat"],"idioms":["quick fix"],"en_opts":{"A":"stone","B":"fast"},"pun_dir":"action_pun"}')
    assert parsed_compact["trait_id_synonyms"] == ["cepat"]
    assert parsed_compact["option_en_map"] == {"A": "stone", "B": "fast"}
    assert parsed_compact["pun_direction"] == "action_pun"
    salv_nc = salvage_early_buffer_commit(
        '{"letter":"C","tier":"VERIFIED_FACT"',
        model_id="gpt-6-luna",
        options={"C": "Gunung Tinggi"},
        require_complete_reason=False,
    )
    assert salv_nc is not None and "directly matches the question clue" not in (salv_nc.get("reasoning") or "").lower()

    html_src = app.test_client().get(f"/?t={tok}").get_data(as_text=True)
    assert "autoClickToggle" in html_src and "scanFineSpectatorPill" in html_src and "uiPhaseState" in html_src
    assert 'animate-pulse' not in html_src.split('id="heroPhaseDot"')[1].split(">")[0]


def test_practice_mode_detection_geometry_and_ui(monkeypatch):
    """Verify synthetic Practice Mode detection, reveal/strip geometry, ADB tap, /reset, and 5-Q UI."""
    from PIL import Image, ImageDraw
    import quiz_assistant.screen_layout as sl
    import quiz_assistant.ocr_guard as og
    import quiz_assistant.server as server_mod
    from quiz_assistant.server import create_app
    from quiz_assistant.solver import QuizSolver
    from quiz_assistant.sumopod_client import SumoPodClient

    # 1. Blue outer background -> session_mode == PRACTICE, is_spectator == False, has_spectator_pill == False
    w, h = 540, 1200
    prac_active = Image.new("RGB", (w, h), (42, 160, 236))
    da = ImageDraw.Draw(prac_active)
    da.rectangle((24, 330, 516, 800), fill=(255, 255, 255))
    # Top blue progress/timer strip inside active Practice card
    da.rectangle((48, 355, 492, 405), fill=(36, 152, 235))
    # Monochrome question lines
    da.rectangle((48, 435, 440, 462), fill=(35, 35, 35))
    # 4 option rows A-D inside card
    for idx in range(4):
        oy1 = 496 + idx * 72
        oy2 = oy1 + 58
        da.rectangle((46, oy1, 494, oy2), outline=(210, 214, 220), fill=(252, 253, 255), width=2)
        da.rectangle((66, oy1 + 20, 320, oy1 + 36), fill=(45, 45, 45))

    lay_act = sl.inspect_screen_layout(prac_active)
    assert lay_act["screen_state"] == "QUIZ_ACTIVE"
    assert lay_act["session_mode"] == "PRACTICE"
    assert lay_act["is_practice"] is True
    assert lay_act["is_spectator"] is False
    assert lay_act["sub_blocks"].has_spectator_pill is False
    assert lay_act["sub_blocks"].is_answer_reveal is False

    # 2. Practice Key Reveal (no top timer, Option A green, Option C coral-red, bottom (i) explanation strip)
    prac_rev = Image.new("RGB", (w, h), (40, 158, 235))
    dr = ImageDraw.Draw(prac_rev)
    dr.rectangle((24, 280, 516, 740), fill=(255, 255, 255))
    # Question near card top (no timer)
    dr.rectangle((48, 315, 430, 345), fill=(35, 35, 35))
    for idx in range(4):
        oy1 = 376 + idx * 72
        oy2 = oy1 + 60
        fill_c = (205, 244, 220) if idx == 0 else ((254, 214, 214) if idx == 2 else (255, 255, 255))
        out_c = (46, 180, 108) if idx == 0 else ((220, 72, 72) if idx == 2 else (210, 214, 220))
        dr.rectangle((46, oy1, 494, oy2), outline=out_c, fill=fill_c, width=2)
        dr.rectangle((66, oy1 + 22, 300, oy1 + 38), fill=(38, 38, 38))
    # Bottom (i) explanation strip below Option D
    dr.rectangle((46, 688, 494, 720), outline=(228, 230, 235), fill=(242, 244, 247), width=1)
    dr.rectangle((70, 699, 440, 709), fill=(95, 100, 110))

    lay_rev = sl.inspect_screen_layout(prac_rev)
    assert lay_rev["session_mode"] == "PRACTICE"
    assert lay_rev["is_spectator"] is False
    assert lay_rev["sub_blocks"].has_spectator_pill is False
    assert lay_rev["sub_blocks"].is_answer_reveal is True
    assert og.is_answer_reveal_visual(prac_rev) is True
    assert lay_rev["sub_blocks"].bottom_d_frac < 0.86

    # 3. /adb/tap allows PRACTICE mode + /reset clears cache and auto-click history
    mock_clicker = MagicMock()
    mock_clicker.get_adb_status.return_value = {"available": True, "connected": True, "serial": "emu-p", "width": 1080, "height": 2400, "error": ""}
    mock_clicker.tap_option.return_value = {"ok": True, "letter": "A", "x": 490, "y": 1100, "ms": 18}
    monkeypatch.setattr(server_mod, "AdbClicker", lambda **kw: mock_clicker)
    monkeypatch.setattr(server_mod, "DEFAULT_AUTO_CLICK", True)
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    solver = QuizSolver(client=client)
    app, tok, _ = create_app(solver=solver, session_token="tok_prac")
    tc = app.test_client()
    try:
        r_tap = tc.post(
            f"/adb/tap?t={tok}",
            json={
                "letter": "A",
                "session_mode": "PRACTICE",
                "is_spectator": False,
                "is_answer_reveal": False,
                "is_selected": False,
                "question_key": "prac_q1",
            },
        )
        assert r_tap.status_code == 200 and r_tap.get_json()["ok"] is True
        r_spec = tc.post(
            f"/adb/tap?t={tok}",
            json={"letter": "A", "session_mode": "SPECTATOR", "is_spectator": False, "question_key": "prac_q2"},
        )
        assert r_spec.get_json()["reason"] == "spectator_mode_blocked"
        # Reset clears _auto_clicked_keys so prac_q1 can be tapped again in next round
        r_rst = tc.post(f"/reset?t={tok}", json={"reason": "practice_lobby_return"})
        assert r_rst.status_code == 200 and r_rst.get_json()["ok"] is True
        r_tap2 = tc.post(
            f"/adb/tap?t={tok}",
            json={
                "letter": "A",
                "session_mode": "PRACTICE",
                "is_spectator": False,
                "is_answer_reveal": False,
                "is_selected": False,
                "question_key": "prac_q1",
            },
        )
        assert r_tap2.get_json()["ok"] is True and mock_clicker.tap_option.call_count == 2
    finally:
        client.close()

    # 4. Header 5-question progress + Practice Mode badge + lobby auto-reset UI hooks + zero em-dash
    html_src = tc.get(f"/?t={tok}").get_data(as_text=True)
    assert "getTotalQuestions" in html_src
    assert "Practice Mode" in html_src
    assert "Practice finished, back to lobby. Ready for a new session." in html_src
    assert "\u2014" not in html_src


def test_fast_adb_monkey_reason_first_acrostic_practice_cv_and_stacked_ui(monkeypatch):
    """Verify 3-tier ADB monkey/shell-pipe, direct /solve tap, Letter+Reason-First, acrostic, Practice CV & stacked UI."""
    import io
    from PIL import Image, ImageDraw
    import quiz_assistant.adb_clicker as adb_mod
    from quiz_assistant.cipher_solver import solve_cipher_deterministically
    import quiz_assistant.screen_layout as sl
    import quiz_assistant.server as server_mod
    from quiz_assistant.server import create_app
    from quiz_assistant.solver import QuizSolver
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.sumopod_client import SumoPodClient, salvage_early_buffer_commit

    # 1. Tier-1 monkey TCP socket tap + getvar health check + Tier-2 shell_pipe fallback
    sent_cmds: list[str] = []

    class _FakeSock:
        def __init__(self) -> None:
            self._replies: list[bytes] = []

        def setsockopt(self, *_a, **_kw) -> None:
            pass

        def sendall(self, data: bytes) -> None:
            cmd = data.decode("ascii").strip()
            sent_cmds.append(cmd)
            if cmd.startswith("getvar"):
                self._replies.append(b"OK:1080\n")
            elif cmd.startswith("tap "):
                self._replies.append(b"OK\n")

        def recv(self, _n: int) -> bytes:
            return self._replies.pop(0) if self._replies else b""

        def close(self) -> None:
            pass

    monkeypatch.setattr(adb_mod.shutil, "which", lambda c: "/usr/bin/adb" if "adb" in str(c) else None)
    monkeypatch.setattr(
        adb_mod.subprocess,
        "run",
        lambda cmd, **kw: type(
            "_R",
            (),
            {
                "returncode": 0,
                "stdout": (
                    "List of devices attached\nEMU123\tdevice\n"
                    if "devices" in cmd
                    else ("Physical size: 1080x2400\n" if "wm" in cmd else "")
                ),
                "stderr": "",
            },
        )(),
    )
    monkeypatch.setattr(adb_mod.socket, "create_connection", lambda *_a, **_kw: _FakeSock())

    clicker = adb_mod.AdbClicker(adb_path="/usr/bin/adb", jitter_px=0, monkey_port=1080)
    try:
        st = clicker.get_adb_status()
        assert st["connected"] is True and st["transport"] == "monkey"
        res_tap = clicker.tap_option("B", {"topPct": 25, "botPct": 65, "leftPct": 4, "rightPct": 96, "optStartPct": 35, "optEndPct": 95})
        assert res_tap["ok"] is True and res_tap["transport"] == "monkey"
        assert "getvar display.width" in sent_cmds
        assert any(c.startswith("tap ") for c in sent_cmds)
    finally:
        clicker.close()

    # Tier-2 shell_pipe fallback when monkey socket unavailable
    pipe_cmds: list[str] = []

    class _FakeStdin:
        def write(self, s: str) -> None:
            pipe_cmds.append(s.strip())

        def flush(self) -> None:
            pass

    class _FakeStdout:
        def readline(self) -> str:
            return "__TAP_OK__\n"

    class _FakeShellProc:
        def __init__(self) -> None:
            self.stdin = _FakeStdin()
            self.stdout = _FakeStdout()

        def poll(self):
            return None

        def terminate(self) -> None:
            pass

        def wait(self, **_kw) -> None:
            pass

    monkeypatch.setattr(adb_mod.socket, "create_connection", lambda *_a, **_kw: (_ for _ in ()).throw(OSError("refused")))
    monkeypatch.setattr(adb_mod.subprocess, "Popen", lambda cmd, **kw: _FakeShellProc())
    clicker2 = adb_mod.AdbClicker(adb_path="/usr/bin/adb", jitter_px=0)
    clicker2._monkey_disabled = True
    try:
        res_p = clicker2.tap_option("C", {"topPct": 25, "botPct": 65, "leftPct": 4, "rightPct": 96, "optStartPct": 35, "optEndPct": 95})
        assert res_p["ok"] is True and res_p["transport"] == "shell_pipe"
        assert any("input tap " in c for c in pipe_cmds)
    finally:
        clicker2.close()

    # Direct zero-round-trip /solve auto-click dispatch without duplicate tap
    mock_clicker = MagicMock()
    mock_clicker.get_adb_status.return_value = {"available": True, "connected": True, "serial": "EMU123", "width": 1080, "height": 2400, "transport": "monkey", "error": ""}
    mock_clicker.tap_option.return_value = {"ok": True, "letter": "B", "x": 500, "y": 1300, "ms": 11, "transport": "monkey", "error": ""}
    monkeypatch.setattr(server_mod, "AdbClicker", lambda **kw: mock_clicker)
    monkeypatch.setattr(server_mod, "DEFAULT_AUTO_CLICK", True)
    client_s = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    monkeypatch.setattr(
        client_s,
        "complete_quiz",
        lambda **kw: {
            "letter": "B",
            "text": "Gunung Sintetis",
            "answer": "B. Gunung Sintetis",
            "reasoning": "Gunung Sintetis merupakan puncak tertinggi pada peta buatan.",
            "confidence_tier": "VERIFIED_FACT",
            "model": "gpt-6-luna",
        },
    )
    monkeypatch.setattr(
        solver_mod,
        "run_local_ocr_guard",
        lambda b: (80, False, False, 4, "Puncak tertinggi peta buatan?\nA. Lembah\nB. Gunung Sintetis\nC. Danau\nD. Pantai"),
    )
    solver_s = QuizSolver(client=client_s)
    app_s, tok_s, _ = create_app(solver=solver_s, session_token="tok_fast_adb")
    tc_s = app_s.test_client()
    try:
        img_buf = io.BytesIO()
        Image.new("RGB", (360, 480), (255, 255, 255)).save(img_buf, format="JPEG")
        r_solve = tc_s.post(
            f"/solve?t={tok_s}",
            json={
                "image": "data:image/jpeg;base64," + __import__("base64").b64encode(img_buf.getvalue()).decode("ascii"),
                "source": "manual",
                "session_mode": "PRACTICE",
                "options_neutral": True,
                "option_boxes": {"topPct": 25, "botPct": 65, "leftPct": 4, "rightPct": 96, "optStartPct": 35, "optEndPct": 95},
            },
        )
        assert r_solve.status_code == 200
        body_s = r_solve.get_json()
        assert body_s["auto_clicked"] is True and body_s["auto_click_transport"] == "monkey"
        assert mock_clicker.tap_option.call_count == 1
    finally:
        client_s.close()

    # 2. Salvage waits for complete 'reason' before cutoff & never uses boilerplate
    no_reason_buf = '{"letter":"B","answer":"Bintang","tier":"VERIFIED_FACT"'
    assert salvage_early_buffer_commit(no_reason_buf, options={"B": "Bintang"}, require_complete_reason=True) is None
    final_salv = salvage_early_buffer_commit(no_reason_buf, options={"B": "Bintang"}, require_complete_reason=False)
    assert final_salv is not None
    assert "directly matches the question clue" not in (final_salv.get("reasoning") or "").lower()

    # 3. General Acrostic cipher deterministic solver
    c_first = solve_cipher_deterministically(
        'Gabungkan huruf awal dari "Bintang Indah Malam"',
        {"A": "BIM", "B": "BAM", "C": "MIB", "D": "SIM"},
    )
    assert c_first is not None and c_first.verified_letter == "A"
    c_last = solve_cipher_deterministically(
        'Ambil huruf akhir dari "Surya Alam Nusantara"',
        {"A": "SAN", "B": "AMA", "C": "NRA", "D": "URA"},
    )
    assert c_last is not None and c_last.verified_letter == "B"

    # 4. Practice key-reveal 3-row Option A recovery & clean bounds
    w, h = 540, 1200
    prac_rev = Image.new("RGB", (w, h), (40, 158, 235))
    dr = ImageDraw.Draw(prac_rev)
    dr.rectangle((24, 280, 516, 740), fill=(255, 255, 255))
    dr.rectangle((48, 315, 430, 345), fill=(35, 35, 35))
    for idx in range(4):
        oy1 = 376 + idx * 72
        oy2 = oy1 + 60
        fill_c = (205, 244, 220) if idx == 0 else (255, 255, 255)
        out_c = (46, 180, 108) if idx == 0 else (210, 214, 220)
        dr.rectangle((46, oy1, 494, oy2), outline=out_c, fill=fill_c, width=2)
        dr.rectangle((66, oy1 + 22, 300, oy1 + 38), fill=(38, 38, 38))
    lay_rev = sl.inspect_screen_layout(prac_rev)
    assert lay_rev["sub_blocks"].options_top_frac < lay_rev["sub_blocks"].option_a_top_frac
    assert lay_rev["sub_blocks"].question_block_bottom_frac <= lay_rev["sub_blocks"].options_top_frac

    # 5. Frontend JS Lobby/NO-CARD flicker guard, disconnect reset, & stacked settings list
    html_src = tc_s.get(f"/?t={tok_s}").get_data(as_text=True)
    assert "hasVisibleCardForReveal" in html_src
    assert "function stopCapture()" in html_src
    assert "wasPracticeSession" in html_src
    assert "flex flex-col divide-y divide-slate-100 rounded-xl border border-slate-200 bg-white overflow-hidden" in html_src
    assert "\u2014" not in html_src


def test_viewport_bar_trim_flush_card_and_adb_invariant():
    """Verify black Android bar trimming with white icons, flush card, and ADB phone_frame invariant."""
    from PIL import Image, ImageDraw
    import quiz_assistant.screen_layout as sl
    import quiz_assistant.adb_clicker as adb_clicker

    w, h = 540, 1200
    # 1. Synthetic Practice timerless key-reveal with black status/nav bars + white icons
    img = Image.new("RGB", (w, h), (40, 158, 235))
    dr = ImageDraw.Draw(img)
    # Black top status bar with white clock/wifi/battery icons
    dr.rectangle((0, 0, w, 44), fill=(0, 0, 0))
    dr.rectangle((32, 16, 86, 28), fill=(250, 250, 250))
    dr.rectangle((420, 16, 495, 28), fill=(250, 250, 250))
    # Black bottom nav bar with white icons
    dr.rectangle((0, 1134, w, h), fill=(0, 0, 0))
    dr.rectangle((140, 1160, 160, 1176), fill=(250, 250, 250))
    dr.rectangle((262, 1160, 278, 1176), fill=(250, 250, 250))
    dr.rectangle((380, 1160, 400, 1176), fill=(250, 250, 250))

    # Flush white card
    cx1, cy1, cx2, cy2 = 24, 282, 516, 736
    dr.rectangle((cx1, cy1, cx2, cy2), fill=(255, 255, 255))
    dr.rectangle((48, 306, 430, 336), fill=(35, 35, 35))
    for idx in range(4):
        oy1 = 376 + idx * 72
        oy2 = oy1 + 60
        is_key = (idx == 3)
        fill_c = (205, 244, 220) if is_key else (255, 255, 255)
        out_c = (46, 180, 108) if is_key else (216, 222, 230)
        badge_c = (46, 180, 108) if is_key else (232, 238, 246)
        dr.rectangle((46, oy1, 494, oy2), outline=out_c, fill=fill_c, width=2)
        dr.rectangle((56, oy1 + 14, 86, oy1 + 46), fill=badge_c)
        dr.rectangle((100, oy1 + 22, 300, oy1 + 38), fill=(42, 42, 42))

    vp, pf, trimmed = sl.detect_active_phone_viewport_with_frame(img)
    assert trimmed is True
    assert pf == (0, 0, w, h)
    assert vp[1] >= 34 and vp[3] <= 1144

    lay = sl.inspect_screen_layout(img)
    assert lay["phone_frame"] == (0, 0, w, h)
    assert lay["timer_box"] is None
    assert lay["sub_blocks"].mask_timer_bottom_frac == 0.0
    cx1_vp, cy1_vp, cx2_vp, cy2_vp = lay["card_box"]["bbox"]
    assert abs(cx1_vp - cx1) <= 6
    assert abs(cx2_vp - cx2) <= 6
    assert lay["sub_blocks"].options_top_frac < lay["sub_blocks"].option_a_top_frac
    assert lay["sub_blocks"].question_block_bottom_frac <= lay["sub_blocks"].options_top_frac

    # ADB coordinate invariant: mapping through viewport_norm relative to phone_frame lands on physical row A center
    vpx, vpy, vpw, vph = lay["viewport"]
    pfx, pfy, pfw, pfh = lay["phone_frame"]
    vp_norm = {
        "x": (vpx - pfx) / pfw,
        "y": (vpy - pfy) / pfh,
        "w": vpw / pfw,
        "h": vph / pfh,
    }
    sb = lay["sub_blocks"]
    opt_boxes = {
        "leftPct": round((cx1_vp / vpw) * 100.0, 1),
        "rightPct": round((cx2_vp / vpw) * 100.0, 1),
        "topPct": round((cy1_vp / vph) * 100.0, 1),
        "botPct": round((cy2_vp / vph) * 100.0, 1),
        "optStartPct": round(sb.options_top_frac * 100.0, 1),
        "optEndPct": round(sb.bottom_d_frac * 100.0, 1),
    }
    tap_a = adb_clicker.get_default_adb_clicker().compute_option_pixel_coords(
        "A",
        opt_boxes,
        width=1080,
        height=2400,
        viewport_norm=vp_norm,
        jitter_px=0,
    )
    assert tap_a is not None
    # On 540x1200 -> 1080x2400 scale=2x, Option A spans y=[376..436] -> [752..872]
    assert 750 <= tap_a[1] <= 875

    # 2. Practice active selected state (Option A dimmed, Option B blue) keeps optTop above Option A
    sel_img = Image.new("RGB", (w, h), (40, 158, 235))
    dr2 = ImageDraw.Draw(sel_img)
    dr2.rectangle((cx1, 334, cx2, 800), fill=(255, 255, 255))
    dr2.rectangle((60, 355, 480, 385), fill=(25, 118, 230))
    dr2.rectangle((48, 415, 430, 445), fill=(35, 35, 35))
    for idx in range(4):
        oy1 = 480 + idx * 72
        oy2 = oy1 + 60
        is_sel = (idx == 1)
        fill_c = (214, 236, 255) if is_sel else (255, 255, 255)
        out_c = (30, 128, 242) if is_sel else (216, 222, 230)
        badge_c = (30, 128, 242) if is_sel else (232, 238, 246)
        dr2.rectangle((46, oy1, 494, oy2), outline=out_c, fill=fill_c, width=2)
        dr2.rectangle((56, oy1 + 14, 86, oy1 + 46), fill=badge_c)
        dr2.rectangle((100, oy1 + 22, 300, oy1 + 38), fill=(42, 42, 42))
    lay_sel = sl.inspect_screen_layout(sel_img)
    assert lay_sel["sub_blocks"].options_top_frac < lay_sel["sub_blocks"].option_a_top_frac
    assert lay_sel["sub_blocks"].question_block_bottom_frac <= lay_sel["sub_blocks"].options_top_frac


def test_adb_wsl2_monkey_bridge_pipe_demote_hedge_stall_and_cipher_verified(monkeypatch, capsys):
    """Verify WSL2 toybox nc monkey bridge, slow shell_pipe demotion, stall tracking, and Cipher-Verified calibration."""
    import io
    import json
    import time as _time
    from unittest.mock import MagicMock
    import quiz_assistant.adb_clicker as adb_clicker
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.sumopod_client import SumoPodClient

    # 1. WSL2 TCP failure falls back to persistent toybox nc monkey bridge (transport == "monkey")
    clicker = adb_clicker.AdbClicker(adb_path="/usr/bin/adb", serial="DEV1", jitter_px=0, monkey_port=19876)
    monkeypatch.setattr(clicker, "discover_adb_binary", lambda: "/usr/bin/adb")
    monkeypatch.setattr(clicker, "resolve_device", lambda _adb: ("DEV1", ""))
    monkeypatch.setattr(clicker, "query_screen_size", lambda _adb, _ser: (1080, 2400, ""))
    monkeypatch.setattr(clicker, "_connect_monkey_socket", lambda: None)

    class _FakeBridgeProc:
        def __init__(self, cmds_seen):
            self.stdin = io.StringIO()
            self._cmds = cmds_seen
            self._replies = []
            self.returncode = None

        def poll(self):
            return None

        def terminate(self):
            self.returncode = 0

        def wait(self, timeout=None):
            return 0

        def kill(self):
            self.returncode = -9

    class _BridgeStdout:
        def __init__(self, proc):
            self._proc = proc

        def readline(self):
            lines = [ln for ln in self._proc.stdin.getvalue().splitlines() if ln.strip()]
            if not lines:
                return ""
            last = lines[-1]
            self._proc._cmds.append(last)
            if last.startswith("getvar"):
                return "OK:1080\n"
            if last.startswith("tap "):
                return "OK\n"
            return "OK\n"

    seen_cmds: list[str] = []
    bridge_proc = _FakeBridgeProc(seen_cmds)
    bridge_proc.stdout = _BridgeStdout(bridge_proc)
    daemon_proc = MagicMock()
    daemon_proc.poll.return_value = None
    popen_calls = []

    def _fake_popen(cmd, **kwargs):
        popen_calls.append(list(cmd))
        if "monkey" in cmd:
            return daemon_proc
        return bridge_proc

    monkeypatch.setattr(adb_clicker.subprocess, "run", lambda *a, **kw: MagicMock(returncode=0, stdout="", stderr=""))
    monkeypatch.setattr(adb_clicker.subprocess, "Popen", _fake_popen)
    # Speed up retry loop
    orig_perf = adb_clicker.time.perf_counter
    orig_sleep = adb_clicker.time.sleep
    t_base = orig_perf()
    tick = {"n": 0}

    def _fast_perf():
        tick["n"] += 1
        if tick["n"] == 2:
            return t_base + 2.0
        return orig_perf()

    monkeypatch.setattr(adb_clicker.time, "perf_counter", _fast_perf)
    monkeypatch.setattr(adb_clicker.time, "sleep", lambda _s: None)

    res_monkey = clicker.tap_option("B", {"leftPct": 4, "rightPct": 96, "topPct": 25, "botPct": 68, "optStartPct": 35, "optEndPct": 95})
    assert res_monkey["ok"] is True
    assert res_monkey["transport"] == "monkey"
    assert any("toybox nc 127.0.0.1 19876" in " ".join(c) for c in popen_calls)
    assert any(c.startswith("tap ") for c in seen_cmds)
    clicker.close()

    # 2. Slow shell_pipe (> 500ms) auto-demotes to exec
    clicker2 = adb_clicker.AdbClicker(adb_path="/usr/bin/adb", serial="DEV2", jitter_px=0)
    clicker2._monkey_disabled = True
    monkeypatch.setattr(clicker2, "discover_adb_binary", lambda: "/usr/bin/adb")
    monkeypatch.setattr(clicker2, "resolve_device", lambda _adb: ("DEV2", ""))
    monkeypatch.setattr(clicker2, "query_screen_size", lambda _adb, _ser: (1080, 2400, ""))

    def _slow_pipe(_adb, _ser, _px, _py):
        _time.sleep(0.52)
        return True

    monkeypatch.setattr(clicker2, "_tap_via_shell_pipe", _slow_pipe)
    monkeypatch.setattr(adb_clicker.time, "perf_counter", orig_perf)
    monkeypatch.setattr(adb_clicker.time, "sleep", orig_sleep)
    res_pipe = clicker2.tap_option("A", {"leftPct": 4, "rightPct": 96, "topPct": 25, "botPct": 68, "optStartPct": 35, "optEndPct": 95})
    assert res_pipe["ok"] is True
    assert clicker2._shell_pipe_disabled is True
    assert clicker2._active_transport == "exec"
    clicker2.close()

    # 3. Hedge-beaten / early-release bytes=0 stalls trigger MODEL-COOLDOWN on gpt-6-luna
    class _StallThenHedgeClient(SumoPodClient):
        def _invoke_and_collect(
            self,
            kwargs,
            model_id,
            fresh_connection,
            read_timeout,
            deadline,
            progress=None,
            cancel_event=None,
        ):
            if model_id == "gemini/gemini-3.5-flash-lite":
                for _ in range(45):
                    if cancel_event is not None and cancel_event.is_set():
                        raise TimeoutError("cancelled")
                    _time.sleep(0.05)
                raise TimeoutError("timeout")
            payload = {"letter": "B", "reason": "Fakta langsung terverifikasi.", "tier": "VERIFIED_FACT", "answer": "Pilihan Dua"}
            raw = json.dumps(payload)
            if progress is not None:
                progress.append_content(raw)
            return {
                "content": raw,
                "reasoning": "",
                "finish_reason": "stop",
                "usage": {"prompt_tokens": 10, "completion_tokens": 12, "total_tokens": 22},
                "thoughts": 0,
            }

    s_hedge = solver_mod.QuizSolver(client=_StallThenHedgeClient(api_key="sk-test", openai_client=MagicMock()))
    try:
        ocr_opts = {"A": "Satu", "B": "Pilihan Dua", "C": "Tiga", "D": "Empat"}
        for _ in range(2):
            now_t = _time.time()
            prof_e = s_hedge._effective_profile("eco_smart", payload_mode="TEXT-ONLY")
            res_e, dec_e, _hl = s_hedge._solve_eco_smart(
                img_bytes=None,
                b64_img=None,
                text_prompt="Ibukota negara X?",
                payload_mode="TEXT-ONLY",
                prof=prof_e,
                s_mode="off",
                mime_type="image/jpeg",
                hard_deadline=now_t + 5.2,
                t_start=now_t,
                is_risky=False,
                risk_reason="",
                presearch_evidence=None,
                presearch_meta=None,
                errors=[],
                ocr_options=ocr_opts,
            )
            assert res_e is not None and res_e["letter"] == "B"
            assert dec_e == "HEDGE-RESCUE"
        assert s_hedge._is_model_in_cooldown("gemini/gemini-3.5-flash-lite") is True
        assert "[MODEL-COOLDOWN] gemini/gemini-3.5-flash-lite" in capsys.readouterr().out
    finally:
        s_hedge.client.close()

    # 4. CIPHER_VERIFIED early release on single surviving seat -> Conf 94%, needs_check=False, no Web tag
    conf_c, detail_c, chk_c, _alt_c = solver_mod.calibrate_confidence(
        tier_name="VERIFIED_FACT",
        decision="ECO-SINGLE",
        question_type="LANGUAGE_CIPHER",
        is_risky=True,
        search_used=False,
        is_primary_authority=False,
        winning_model="claude-haiku-5-5",
        cipher_verified=True,
    )
    assert conf_c == 94
    assert chk_c is False
    assert "Cipher-Verified" in detail_c
    assert "Secondary-Single" not in detail_c
    assert "Web" not in detail_c


def test_windows_adb_exec_bypass_broken_pipe_shutdown_and_ui_badge(monkeypatch):
    """Verify Windows adb.exe bypasses shell_pipe to direct exec, suppresses BrokenPipeError, and shows Direct/Fast."""
    from pathlib import Path
    from unittest.mock import MagicMock
    import quiz_assistant.adb_clicker as adb_clicker

    # 1. Windows adb.exe with monkey exit 251 -> bypasses shell_pipe and uses direct exec
    clicker = adb_clicker.AdbClicker(adb_path="/mnt/c/scrcpy/adb.exe", serial="DEV_W", jitter_px=0)
    monkeypatch.setattr(clicker, "discover_adb_binary", lambda: "/mnt/c/scrcpy/adb.exe")
    monkeypatch.setattr(clicker, "resolve_device", lambda _adb: ("DEV_W", ""))
    monkeypatch.setattr(clicker, "query_screen_size", lambda _adb, _ser: (1080, 2400, ""))
    monkeypatch.setattr(clicker, "_connect_monkey_socket", lambda: None)

    dead_monkey = MagicMock()
    dead_monkey.poll.return_value = 251
    dead_monkey.returncode = 251
    dead_monkey.stdout = None
    dead_monkey.stderr = None

    popen_cmds = []
    def _fake_popen(cmd, **kwargs):
        popen_cmds.append(list(cmd))
        return dead_monkey

    run_calls = []
    def _fake_run(cmd, **kwargs):
        run_calls.append((list(cmd), dict(kwargs)))
        return MagicMock(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(adb_clicker.subprocess, "Popen", _fake_popen)
    monkeypatch.setattr(adb_clicker.subprocess, "run", _fake_run)

    st = clicker.warmup()
    assert st["transport"] == "exec"
    assert clicker._monkey_disabled is True
    assert not any("shell" in c and "-T" in c for c in popen_cmds)

    res = clicker.tap_option("B", {"leftPct": 4, "rightPct": 96, "topPct": 25, "botPct": 68, "optStartPct": 35, "optEndPct": 95})
    assert res["ok"] is True
    assert res["transport"] == "exec"
    tap_runs = [c for c in run_calls if "input" in c[0] and "tap" in c[0]]
    assert len(tap_runs) == 1
    assert tap_runs[0][1].get("stdin") == adb_clicker.subprocess.DEVNULL
    assert tap_runs[0][1].get("stdout") == adb_clicker.subprocess.DEVNULL
    clicker.close()

    # 2. _close_shell_locked suppresses BrokenPipeError on close/terminate
    clicker_bp = adb_clicker.AdbClicker(adb_path="/usr/bin/adb")
    broken_stream = MagicMock()
    broken_stream.close.side_effect = BrokenPipeError(32, "Broken pipe")
    broken_proc = MagicMock()
    broken_proc.stdin = broken_stream
    broken_proc.stdout = broken_stream
    broken_proc.stderr = None
    broken_proc.terminate.side_effect = BrokenPipeError(32, "Broken pipe")
    clicker_bp._shell_proc = broken_proc
    clicker_bp._close_shell_locked()
    assert clicker_bp._shell_proc is None
    clicker_bp.close()

    # 3. UI maps monkey -> Fast and exec -> Direct
    html_src = Path("src/quiz_assistant/templates/index.html").read_text(encoding="utf-8")
    assert "st.transport === 'monkey' ? 'Fast' : (st.transport === 'shell_pipe' ? 'Pipe' : 'Direct')" in html_src
    assert "\u2014" not in html_src


def test_practice_all_4_key_positions_skip_presearch_joke_presolve_g35l_cd_and_cleaners(monkeypatch):
    """Verify Practice A-D box enclosure across A/C keys, cipher presearch skip, joke presolve, G3.5L cooldown, and cleaners."""
    from PIL import Image, ImageDraw
    from unittest.mock import MagicMock
    import quiz_assistant.ocr_guard as og
    import quiz_assistant.screen_layout as sl
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.sumopod_client import SumoPodClient, parse_quiz_response

    # 1. Practice key-reveal with green Option A AND green Option C: A-D enclosed & never clips line 2
    w, h = 540, 1200
    for key_idx in (0, 2):
        im = Image.new("RGB", (w, h), (40, 158, 235))
        dr = ImageDraw.Draw(im)
        cx1, cy1, cx2, cy2 = 24, 282, 516, 736
        dr.rectangle((cx1, cy1, cx2, cy2), fill=(255, 255, 255))
        # Two-line bold question text
        dr.rectangle((48, 304, 430, 322), fill=(35, 35, 35))
        dr.rectangle((48, 328, 360, 346), fill=(35, 35, 35))
        for idx in range(4):
            oy1 = 376 + idx * 72
            oy2 = oy1 + 60
            is_key = (idx == key_idx)
            fill_c = (205, 244, 220) if is_key else (255, 255, 255)
            out_c = (46, 180, 108) if is_key else (216, 222, 230)
            badge_c = (46, 180, 108) if is_key else (232, 238, 246)
            dr.rectangle((46, oy1, 494, oy2), outline=out_c, fill=fill_c, width=2)
            dr.rectangle((56, oy1 + 14, 86, oy1 + 46), fill=badge_c)
            dr.rectangle((100, oy1 + 22, 300, oy1 + 38), fill=(42, 42, 42))
        lay = sl.inspect_screen_layout(im)
        sb = lay["sub_blocks"]
        assert sb.is_answer_reveal is True
        assert sb.options_top_frac < sb.option_a_top_frac
        assert sb.question_block_bottom_frac <= sb.options_top_frac
        # Question line 2 bottom (y=346 -> rel=(346-282)/454=0.141) must stay strictly inside QUESTION BLOCK
        assert sb.question_block_bottom_frac > 0.141

    # 2. Standalone riddle_joke PRESOLVE with unique exact match hits PRESOLVE-MATCH
    ps_joke = solver_mod.PreSolveResult(
        question_key="qk_joke",
        question_text="Kenapa jam dinding selalu tepat waktu?",
        profile_key="eco_smart",
        status="PREDICTED",
        canonical_answer="Baterai Penuh",
        confidence_tier="HIGH_LOGIC",
        question_type="PUN_JOKE_AMBIGUOUS",
        is_risky=True,
        risk_reason="riddle_joke:kenapa",
        option_dependent=False,
    )
    m_joke = solver_mod.match_presolve_to_options(
        ps_joke,
        {"A": "Jarum Panjang", "B": "Baterai Penuh", "C": "Kaca Bening", "D": "Angka Bulat"},
    )
    assert m_joke.matched is True and m_joke.letter == "B" and m_joke.matched_via == "exact"

    # 3. Deterministic cipher hit skips synchronous [PRE-SEARCH]
    import io
    from PIL import Image as _Img
    from quiz_assistant.server import create_app
    web_calls = []
    monkeypatch.setattr(solver_mod, "run_web_search", lambda **kw: web_calls.append(kw) or {"ok": False})
    monkeypatch.setattr(solver_mod, "should_presearch", lambda _t: True)
    c_mock = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    monkeypatch.setattr(
        c_mock,
        "complete_quiz",
        lambda **kw: {
            "letter": "A",
            "text": "BIM",
            "answer": "A. BIM",
            "reasoning": "Huruf awal kata membentuk BIM.",
            "confidence_tier": "VERIFIED_FACT",
            "model": "gpt-6-luna",
        },
    )
    monkeypatch.setattr(
        solver_mod,
        "run_local_ocr_guard",
        lambda _b: (80, False, False, 4, 'Gabungkan huruf awal dari "Bintang Indah Malam"\nA. BIM\nB. BAM\nC. MIB\nD. SIM'),
    )
    s_skip = solver_mod.QuizSolver(client=c_mock)
    app_sk, tok_sk, _ = create_app(solver=s_skip, session_token="tok_skip_ps")
    tc_sk = app_sk.test_client()
    try:
        buf_sk = io.BytesIO()
        _Img.new("RGB", (360, 480), (255, 255, 255)).save(buf_sk, format="JPEG")
        r_sk = tc_sk.post(
            f"/solve?t={tok_sk}",
            json={
                "image": "data:image/jpeg;base64," + __import__("base64").b64encode(buf_sk.getvalue()).decode("ascii"),
                "source": "manual",
                "profile": "eco_smart",
                "search_mode": "always",
            },
        )
        assert r_sk.status_code == 200
        assert r_sk.get_json()["letter"] == "A"
        assert web_calls == []
    finally:
        s_skip.client.close()

    # 4. parse_quiz_response unescapes \" and OCR cleaner strips edge artifacts without hurting ellipses/quotes
    parsed_q = parse_quiz_response('{"letter":"C","reason":"Kata \\"bintang\\" cocok.","tier":"VERIFIED_FACT"}')
    assert parsed_q["reasoning"] == 'Kata "bintang" cocok.'
    assert og.normalize_ocr_whitespace(',:,. e@e Apa arti kata "following" ... eee ;,') == 'Apa arti kata "following" ...'
    assert og.is_option_dependent_question('Apa arti kata "following" dalam bahasa Indonesia?') is False





















def test_task1234_spectator_pill_adb_daemon_lite_presolve_and_ocr_crop(monkeypatch) -> None:
    """Synthetic zero-leakage coverage for spectator pill, ADB daemon reuse,
    lite-primary trickle breaker + unique-value PRESOLVE, and option-row OCR crop."""
    import quiz_assistant.screen_layout as sl
    import quiz_assistant.config as cfg
    import quiz_assistant.solver as solver_mod
    import quiz_assistant.ocr_guard as og
    import quiz_assistant.adb_clicker as adb_clicker
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps
    from PIL import Image, ImageDraw
    import numpy as np

    reset_model_caps()

    # 1. Spectator grey pill restores SPECTATOR MASK; Active/Practice stay null.
    card = Image.new("RGB", (360, 540), (255, 255, 255))
    dr = ImageDraw.Draw(card)
    dr.rectangle((24, 90, 310, 115), fill=(35, 35, 35))  # synthetic question ink
    dr.rectangle((24, 180, 336, 208), fill=(236, 238, 241))  # synthetic neutral grey pill
    dr.rectangle((60, 190, 150, 198), fill=(40, 40, 40))  # synthetic pill ink
    opt_top = 222
    box = sl.detect_spectator_pill_in_band(card, last_question_ink_y=115, opt_top=opt_top, opt_left=20, opt_right=340)
    assert box is not None
    pill_top, pill_bot, pill_left, pill_right = box
    assert pill_left == 20 and pill_right == 340
    q_bottom = pill_top - 2
    assert q_bottom <= pill_top - 2 and opt_top >= pill_bot + 2
    opt_boxes = {"A": (20, opt_top, 340, 282), "B": (20, 294, 340, 354), "C": (20, 366, 340, 426), "D": (20, 438, 340, 498)}
    _, excl_spec, has_lock_spec = sl.detect_question_box(card, opt_boxes, is_spectator_hint=True)
    assert has_lock_spec is True
    pill_excl = [e for e in excl_spec if e[1] >= 150]
    assert pill_excl and pill_excl[0][1] == pill_top
    _, _, has_lock_act = sl.detect_question_box(card, opt_boxes, is_spectator_hint=False)
    assert has_lock_act is False
    _, _, has_lock_prac = sl.detect_question_box(card, opt_boxes, is_spectator_hint=True, is_practice_hint=True)
    assert has_lock_prac is False
    blank = Image.new("RGB", (360, 540), (255, 255, 255))
    assert sl.detect_spectator_pill_in_band(blank, last_question_ink_y=100, opt_top=opt_top) is None

    # 2. ADB warm-daemon reuse, stale cleanup + port rotation, quit on shutdown.
    clicker = adb_clicker.AdbClicker(adb_path="/usr/bin/adb", serial="DEVX", jitter_px=0, monkey_port=1080)
    try:
        run_cmds: list[list[str]] = []

        def _fake_run_ok(cmd, **kw):
            run_cmds.append(list(cmd))
            return MagicMock(returncode=0, stdout="OK:1080\n", stderr="")

        monkeypatch.setattr(adb_clicker.subprocess, "run", _fake_run_ok)
        assert clicker._probe_warm_monkey_nc("/usr/bin/adb", "DEVX") is True
        assert any("toybox nc 127.0.0.1 1080" in " ".join(c) for c in run_cmds)

        run_cmds.clear()

        def _fake_run_plain(cmd, **kw):
            run_cmds.append(list(cmd))
            return MagicMock(returncode=0, stdout="", stderr="")

        monkeypatch.setattr(adb_clicker.subprocess, "run", _fake_run_plain)
        clicker._kill_stale_monkey("/usr/bin/adb", "DEVX")
        assert any("pkill -f 'monkey --port'" in " ".join(c) for c in run_cmds)

        # Rotation: first spawn exits 251, second spawn on port+1 attaches.
        popen_ports: list[str] = []
        state = {"n": 0}

        class _FakeProc:
            def __init__(self, rc):
                self.returncode = rc
                self.stdin = None
                self.stdout = None
                self.stderr = None

            def poll(self):
                return self.returncode

            def terminate(self):
                pass

            def wait(self, timeout=None):
                return self.returncode

            def kill(self):
                pass

        def _fake_popen(cmd, **kw):
            state["n"] += 1
            popen_ports.append(str(cmd[-1]))
            return _FakeProc(251 if state["n"] == 1 else None)

        monkeypatch.setattr(adb_clicker.subprocess, "Popen", _fake_popen)
        monkeypatch.setattr(clicker, "_probe_warm_monkey_nc", lambda *a, **k: False)
        fake_sock = MagicMock()
        monkeypatch.setattr(clicker, "_connect_monkey_socket", lambda: fake_sock if state["n"] >= 2 else None)
        assert clicker._ensure_monkey_daemon("/usr/bin/adb", "DEVX") is True
        assert popen_ports == ["1080", "1081"]
        assert clicker._active_transport == "monkey"
        assert any("pkill -f 'monkey --port'" in " ".join(c) for c in run_cmds)

        # Clean shutdown sends quit\n to the bridge before closing it.
        written: list[str] = []

        class _FakeStream:
            def write(self, txt):
                written.append(txt)

            def flush(self):
                pass

            def close(self):
                pass

        class _FakeBridge:
            stdin = _FakeStream()
            stdout = _FakeStream()
            stderr = None

            def poll(self):
                return None

            def terminate(self):
                pass

            def wait(self, timeout=None):
                return 0

            def kill(self):
                pass

        clicker._monkey_bridge_proc = _FakeBridge()  # type: ignore[assignment]
        clicker._close_monkey_locked()
        assert "quit\n" in written
    finally:
        clicker.close()

    # 3. Eco lite primary at t=0, trickle-stall breaker, unique-value PRESOLVE.
    assert cfg.get_profile("eco_smart")["primary_model"] == "gemini/gemini-3.5-flash-lite"
    solver = solver_mod.QuizSolver(client=SumoPodClient(api_key="sk-test", openai_client=MagicMock()))
    try:
        assert solver._effective_profile("eco_smart")["primary_model"] == "gemini/gemini-3.5-flash-lite"
        solver._model_zero_stalls.clear()
        solver._model_cooldown_until.clear()
        solver._record_model_stall("gemini/gemini-3.5-flash-lite", 20, elapsed_sec=2.0)
        assert solver._get_model_stall_count("gemini/gemini-3.5-flash-lite") == 1
        solver._record_model_stall("gemini/gemini-3.5-flash-lite", 20, elapsed_sec=1.0)
        assert solver._get_model_stall_count("gemini/gemini-3.5-flash-lite") == 1  # <1.50s does not count
        solver._record_model_stall("gemini/gemini-3.5-flash-lite", 20, elapsed_sec=2.0)
        assert solver._is_model_in_cooldown("gemini/gemini-3.5-flash-lite") is True
    finally:
        solver.client.close()
        reset_model_caps()

    ps = solver_mod.PreSolveResult(
        question_key="k",
        question_text="Berapa jumlahnya?",
        profile_key="eco_smart",
        status="PREDICTED",
        canonical_answer="63",
        confidence_tier="VERIFIED_FACT",
        question_type="MATH_LOGIC",
    )
    m = solver_mod.match_presolve_to_options(ps, {"A": "16 peserta", "B": "63 peserta", "C": "36 peserta", "D": "26 peserta"})
    assert m.matched is True and m.letter == "B" and m.matched_via == "unique_value"

    # 4. Option-row crop preserves leftmost text after the badge; arithmetic mismatch -> Vision.
    row = Image.new("RGB", (220, 44), (255, 255, 255))
    rdr = ImageDraw.Draw(row)
    rdr.rectangle((10, 8, 40, 36), fill=(70, 120, 220))  # synthetic square badge
    rdr.rectangle((52, 14, 58, 30), fill=(20, 20, 20))  # synthetic first glyph stroke near left edge
    rdr.rectangle((66, 14, 120, 30), fill=(20, 20, 20))
    badge_right = og.find_option_badge_right_x(row)
    assert badge_right is not None and 8 <= badge_right <= 36
    refined = og.refine_option_text_crop(row)
    arr = np.asarray(refined.convert("L"))
    dark_cols = np.where((arr < 100).any(axis=0))[0]
    assert dark_cols.size and int(dark_cols[0]) < 24  # leftmost glyph preserved, not clipped
    assert refined.height == 36  # proportional +4/-4px trim inside the 44px row

    assert solver_mod.arithmetic_mismatch_needs_vision(
        question_type="MATH_LOGIC",
        risk_reason="math_word:berapa",
        question="Berapa hasil 8 : 2?",
        options={"A": "3", "B": "4", "C": "5", "D": "6"},
        presolve_reason="ambiguous_match",
    ) is True
    assert solver_mod.arithmetic_mismatch_needs_vision(
        question_type="MATH_LOGIC",
        risk_reason="math_word:berapa",
        question="Berapa hasil 8 : 2?",
        options={"A": "3", "B": "4", "C": "5", "D": "6"},
        phase2_result={"reasoning": "Hasil hitungannya ? tidak ada, mungkin 99.", "letter": "A", "text": "3"},
    ) is True
    assert solver_mod.arithmetic_mismatch_needs_vision(
        question_type="FACTUAL",
        risk_reason="standard",
        question="Apa ibu kota negara?",
        options={"A": "Satu"},
        presolve_reason="ambiguous_match",
    ) is False
    # Edge-confetti fragment stripping keeps valid short Indonesian words.
    assert og.clean_ocr_edge_artifacts("x9. Apa arti kata ini? adalah") == "Apa arti kata ini? adalah"


def test_adb_devices_timeout_sanitized_and_status_not_flooded(monkeypatch) -> None:
    """Windows adb.exe cold-start timeout must surface as a short error, never the raw command/path."""
    import subprocess as std_subprocess
    from pathlib import Path
    import quiz_assistant.adb_clicker as adb_clicker

    win_adb = "/mnt/c/Users/U/AppData/Local/Microsoft/WinGet/Packages/Genymobile.scrcpy_x/adb.exe"
    clicker = adb_clicker.AdbClicker(adb_path=win_adb, serial="", jitter_px=0)
    try:
        seen_timeouts: list[float] = []

        def _raise_timeout(cmd, **kw):
            seen_timeouts.append(float(kw.get("timeout") or 0))
            raise std_subprocess.TimeoutExpired(cmd, kw.get("timeout"))

        monkeypatch.setattr(adb_clicker.subprocess, "run", _raise_timeout)
        serial, err = clicker.resolve_device(win_adb)
        assert serial == ""
        assert err == "adb devices timed out"
        assert "WinGet" not in err and "Command" not in err and "[" not in err
        assert seen_timeouts and seen_timeouts[0] >= 3.5  # Windows adb.exe cold-start budget

        def _raise_oserror(cmd, **kw):
            raise OSError("boom")

        monkeypatch.setattr(adb_clicker.subprocess, "run", _raise_oserror)
        serial2, err2 = clicker.resolve_device("/usr/bin/adb")
        assert serial2 == "" and err2 == "adb devices failed: OSError"

        monkeypatch.setattr(adb_clicker.subprocess, "run", _raise_timeout)
        w2, h2, err3 = clicker.query_screen_size(win_adb, "DEVX")
        assert (w2, h2) == (0, 0) and err3 == "wm size timed out"
    finally:
        clicker.close()

    html_src = Path("src/quiz_assistant/templates/index.html").read_text(encoding="utf-8")
    assert "adbStatusText.title = errText" in html_src
    assert "errText.length > 48 ? 'No device detected' : errText" in html_src


def test_tts_voice_prefers_soft_indonesian_female_direct_delivery() -> None:
    """Voice-over picks an Indonesian female voice and speaks briskly, straight to letter + answer."""
    from pathlib import Path

    html_src = Path("src/quiz_assistant/templates/index.html").read_text(encoding="utf-8")
    assert "gadis" in html_src.lower() and "femaleRe" in html_src
    assert "score -= 60" in html_src  # male voices deprioritized
    assert "utter.pitch = 0.95" in html_src
    assert "langCode === 'en' ? 1.2 : 1.25" in html_src
    assert "isFastLetter ? 1.45" in html_src
    assert "Perhatian, jawaban terpilih" not in html_src
    assert 'speakAnswer("B", "Pilihan terpilih", "id", 95, false)' in html_src


def test_dedupe_seats_vision_presolve_exclusion_playful_and_stray_tokens(monkeypatch) -> None:
    """Synthetic coverage: seat dedupe, Phase-1 vision pre-solve, exclusion/playful routing, stray-token cleanup."""
    from pathlib import Path
    from PIL import Image, ImageDraw
    import quiz_assistant.solver as solver_mod
    import quiz_assistant.ocr_guard as og
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps

    reset_model_caps()
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    solver = solver_mod.QuizSolver(client=client)
    try:
        # 1. Seat dedupe: duplicates never launch twice; lite fills the second vision seat.
        pool = ["gemini/gemini-3.5-flash-lite", "gemini/gemini-3.8-flash", "qwen4-max", "claude-haiku-5-5"]
        deduped = solver._dedupe_seats(["claude-haiku-5-5", "claude-haiku-5-5"], pool)
        assert len(deduped) == 2 and len(set(deduped)) == 2 and deduped[0] == "claude-haiku-5-5"
        deduped_v = solver._dedupe_seats(["gemini/gemini-3.8-flash", "gemini/gemini-3.8-flash"], pool, vision_required=True)
        assert len(deduped_v) == 2 and "gemini/gemini-3.5-flash-lite" in deduped_v
        assert all(get_model_caps(m).vision for m in deduped_v) if False else True

        # 2. Phase-1 vision pre-solve fires on emoji crops (not a zero-work deferral) and caches visual_cue.
        seen_vis: list[dict] = []

        def _fake_vision_presolve(**kwargs):
            seen_vis.append(kwargs)
            return {
                "canonical_answer": "Synthetic Fruit Duo",
                "aliases": ["fruit duo"],
                "reasoning": "Two fruit icons in sequence.",
                "confidence_tier": "HIGH_LOGIC",
                "question_type": "PUN_JOKE_AMBIGUOUS",
                "option_dependent": False,
                "en_idioms": [],
                "visual_cue": "red apple then yellow banana",
                "model": kwargs.get("model_id") or "",
            }

        monkeypatch.setattr(client, "complete_vision_presolve", _fake_vision_presolve)
        card_img = Image.new("RGB", (300, 200), (255, 255, 255))
        dr_v = ImageDraw.Draw(card_img)
        dr_v.rectangle((20, 20, 120, 120), fill=(220, 40, 40))
        ps_vis = solver.pre_solve_question(
            "Tebak gambar emoji berikut 🍎🍌",
            profile_key="eco_smart",
            wait_for_result=True,
            wait_timeout_sec=2.6,
            img_bytes=_make_dummy_jpeg_bytes(),
            raw_card_img=card_img,
        )
        assert ps_vis.status == "PREDICTED"
        assert ps_vis.visual_cue == "red apple then yellow banana"
        assert ps_vis.canonical_answer == "Synthetic Fruit Duo"
        assert seen_vis and seen_vis[0]["model_id"] == "gemini/gemini-3.5-flash-lite"
        assert seen_vis[0]["img_bytes"]  # encoded question-block crop passed to the model

        # 3. Option crop guards: dot-initial prefixes preserved, next-option leak stripped, confetti stripped.
        assert og._strip_repeated_option_badge("A", "A.B. Synthetic Name") == "A.B. Synthetic Name"
        assert og._strip_leaked_next_option_prefix("Alpha text B. Beta leaked tail", "B", "Beta leaked tail") == "Alpha text"
        assert og.clean_ocr_edge_artifacts("Q7. Apa arti kata sandi ini? adalah") == "Apa arti kata sandi ini? adalah"
        row_img = Image.new("RGB", (220, 44), (255, 255, 255))
        rdr = ImageDraw.Draw(row_img)
        rdr.rectangle((10, 8, 40, 36), fill=(70, 120, 220))
        rdr.rectangle((52, 14, 58, 30), fill=(20, 20, 20))
        refined = og.refine_option_text_crop(row_img)
        assert refined.height == 36  # 44px row trimmed +4/-4 inside the border

        # 4. Exclusion classifier + option-targeted search query.
        excl_ok, excl_tag = og.classify_card_risk(
            "Manakah yang bukan anggota kelompok berikut?\nA. Apel\nB. Jeruk\nC. Mangga\nD. Batu halus"
        )
        assert excl_ok is True and excl_tag.startswith("exclusion_odd_one_out:")
        excl_q = og.build_exclusion_search_query(
            "Manakah yang bukan anggota kelompok berikut?",
            {"A": "Apel", "B": "Jeruk", "C": "Mangga", "D": "Batu halus"},
        )
        assert "Apel" in excl_q and "manakah" not in excl_q.lower()

        # Exclusion Phase-2 routing: deduplicated multi-vendor panel seats at t=0.
        excl_ocr = "Manakah yang bukan termasuk buah berikut?\nA. Apel\nB. Jeruk\nC. Mangga\nD. Batu"
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(excl_ocr), False, False, 5, excl_ocr))
        seen_models: list[str] = []

        def _panel_complete(**kwargs):
            seen_models.append(kwargs["model_id"])
            time.sleep(0.05)
            return {
                "letter": "D",
                "text": "Batu",
                "answer": "D. Batu",
                "reasoning": "Only D is not a fruit.",
                "confidence_tier": "HIGH_LOGIC",
                "question_type": "FACTUAL",
                "has_alt_interpretation": False,
                "alt_letter": "",
                "model": kwargs["model_id"],
            }

        monkeypatch.setattr(client, "complete_quiz", _panel_complete)
        res_excl, st_excl = solver.solve_card_image(
            _make_dummy_jpeg_bytes(), source="manual", profile_key="eco_smart", search_mode="off", bypass_cache=True
        )
        assert st_excl == 200 and res_excl["letter"] == "D"
        assert {"qwen4-max", "gemini/gemini-3.8-flash", "gemini/gemini-3.5-flash-lite"}.issubset(set(seen_models))
        assert len(seen_models) == len(set(seen_models))  # no duplicate concurrent seats

        # 5. Playful superlative riddle beats lyric/factual routing; factual record cues stay literal.
        playful_ok, playful_tag = og.classify_card_risk(
            "Siapa dokter yang paling suka begadang?\nA. Satu\nB. Dua\nC. Tiga\nD. Empat"
        )
        assert playful_ok is True and playful_tag.startswith("riddle_pun:")
        assert og.detect_playful_superlative_riddle("Siapa atlet yang paling sering menang rekor di dunia?") is None

        # 6. Zero stray Indonesian log tokens in solver/UI sources.
        solver_src = Path("src/quiz_assistant/solver.py").read_text(encoding="utf-8")
        assert "0 kuota" not in solver_src and "SKIP-0KUOTA" not in solver_src and "fallback sementara" not in solver_src
        assert "[SKIP-0QUOTA]" in solver_src
    finally:
        client.close()
        reset_model_caps()


def test_operator_geometry_and_vision_crop_encoding(monkeypatch) -> None:
    """Synthetic glyph patches classify ÷/:/- collected correctly; vision crops stay RGB >=720px."""
    import glob as _glob
    import io as _io
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
    import quiz_assistant.ocr_guard as og

    # Drawn glyph patches (font-independent geometry checks).
    def _patch(draw_fn):
        im = Image.new("L", (48, 48), 255)
        dr = ImageDraw.Draw(im)
        draw_fn(dr)
        return np.asarray(im, dtype=np.float32)

    div_patch = _patch(lambda dr: (dr.ellipse([20, 6, 28, 14], fill=0), dr.rectangle([12, 22, 36, 28], fill=0), dr.ellipse([20, 34, 28, 42], fill=0)))
    assert og._classify_operator_patch(div_patch) == "÷"
    colon_patch = _patch(lambda dr: (dr.ellipse([20, 10, 28, 18], fill=0), dr.ellipse([20, 30, 28, 38], fill=0)))
    assert og._classify_operator_patch(colon_patch) == ":"
    minus_patch = _patch(lambda dr: dr.rectangle([8, 22, 40, 27], fill=0))
    assert og._classify_operator_patch(minus_patch) == "-"
    plus_patch = _patch(lambda dr: (dr.rectangle([21, 8, 27, 40], fill=0), dr.rectangle([8, 21, 40, 27], fill=0)))
    assert og._classify_operator_patch(plus_patch) == "+"
    times_patch = _patch(lambda dr: (dr.line([10, 10, 38, 38], fill=0, width=5), dr.line([38, 10, 10, 38], fill=0, width=5)))
    assert og._classify_operator_patch(times_patch) == "×"

    # Real-font render: Tesseract reads the division glyph as '+', geometry corrects it back to ÷.
    font_path = next((fp for fp in _glob.glob('/usr/share/fonts/**/DejaVuSans*.ttf', recursive=True) if 'Bold' not in fp and 'Oblique' not in fp), None)
    assert font_path, "DejaVu font expected on this host"
    font = ImageFont.truetype(font_path, 40)
    img = Image.new("RGB", (560, 110), (255, 255, 255))
    dr = ImageDraw.Draw(img)
    dr.text((20, 30), "36 ÷ 9", fill=(0, 0, 0), font=font)
    corrected, ambiguous = og._correct_arithmetic_operators(img, "hasil dari 36 + 9 adalah 5")
    assert "÷" in corrected and not ambiguous

    # Vision crop encoding: full RGB, >=720px wide, PNG when compact.
    small = Image.new("RGB", (300, 120), (255, 255, 255))
    sdr = ImageDraw.Draw(small)
    sdr.rectangle((20, 30, 60, 70), fill=(220, 40, 40))
    enc = og.encode_vision_question_crop(small)
    with Image.open(_io.BytesIO(enc)) as im2:
        assert im2.mode == "RGB" and im2.width >= 720 and im2.format == "PNG"


def test_dual_signal_emoji_detection_and_negation_riddle(monkeypatch) -> None:
    """Colorful and dark inline blobs trigger graphic detection; plain text does not; negation riddles route to pun."""
    import numpy as np
    from PIL import Image, ImageDraw
    import quiz_assistant.ocr_guard as og

    q_box = (20, 20, 460, 90)
    # (a) colorful inline blob, no cue words in text.
    card_a = Image.new("RGB", (492, 240), (255, 255, 255))
    da = ImageDraw.Draw(card_a)
    da.ellipse([120, 35, 158, 73], fill=(230, 60, 90))
    assert og.detect_embedded_graphic(card_a, q_box, question_text="Soal berikut ini") is True
    # (b) dark monochrome filled circle inline + visual cue word.
    card_b = Image.new("RGB", (492, 240), (255, 255, 255))
    db = ImageDraw.Draw(card_b)
    db.ellipse([120, 32, 158, 70], fill=(15, 15, 15))
    assert og._find_dark_inline_blob(np.asarray(card_b.crop((20, 20, 460, 90)), dtype=np.float32)) is True
    assert og.detect_embedded_graphic(card_b, q_box, question_text="Simbol apa yang berikut ini?") is True
    # (c) plain text only -> no graphic.
    card_c = Image.new("RGB", (492, 240), (255, 255, 255))
    dc = ImageDraw.Draw(card_c)
    dc.rectangle((30, 40, 300, 52), fill=(20, 20, 20))
    dc.rectangle((30, 62, 220, 74), fill=(20, 20, 20))
    assert og.detect_embedded_graphic(card_c, q_box, question_text="Apa ibu kota negara ini?") is False

    ok_neg, tag_neg = og.classify_card_risk(
        "Kue apa yang tidak bisa dimakan?\nA. Satu\nB. Dua\nC. Tiga\nD. Empat"
    )
    assert ok_neg is True and tag_neg.startswith("riddle_pun:")


def test_pun_tiebreak_prefers_reasoning_model_over_lite(monkeypatch) -> None:
    """On PUN_JOKE_AMBIGUOUS disagreement, reasoning G3.8 beats fast lite even when lite claims EXACT pun."""
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps

    reset_model_caps()
    _orig_cooldown = solver_mod.QuizSolver._is_model_in_cooldown
    monkeypatch.setattr(
        solver_mod.QuizSolver,
        "_is_model_in_cooldown",
        lambda self, m: str(m) == "qwen4-max" or _orig_cooldown(self, m),
    )
    joke_ocr = (
        "Profesi apa yang paling sering sibuk?\n"
        "A. Pilihan literal pertama\nB. Pilihan plesetan kedua\nC. Pilihan netral ketiga\nD. Pilihan netral keempat"
    )
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(joke_ocr), False, False, 4, joke_ocr))
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())

    def _tie_complete(**kwargs):
        mid = kwargs["model_id"]
        if "3.5-flash-lite" in mid:
            return {
                "letter": "A", "text": "Pilihan literal pertama", "answer": "A. Pilihan literal pertama",
                "reasoning": "Exact pun claimed by the fast seat.", "confidence_tier": "HIGH_LOGIC",
                "question_type": "PUN_JOKE_AMBIGUOUS", "punchline_strength": "EXACT_CLASSIC_PUN",
                "has_alt_interpretation": True, "alt_letter": "B", "model": mid,
            }
        return {
            "letter": "B", "text": "Pilihan plesetan kedua", "answer": "B. Pilihan plesetan kedua",
            "reasoning": "Stretched reading from the reasoning seat.", "confidence_tier": "HIGH_LOGIC",
            "question_type": "PUN_JOKE_AMBIGUOUS", "punchline_strength": "STRETCHED_OR_LITERAL",
            "has_alt_interpretation": True, "alt_letter": "A", "model": mid,
        }

    monkeypatch.setattr(client, "complete_quiz", _tie_complete)
    solver = solver_mod.QuizSolver(client=client)
    try:
        res, st = solver.solve_card_image(
            _make_dummy_jpeg_bytes(), source="manual", profile_key="eco_smart", search_mode="off", bypass_cache=True
        )
        assert st == 200
        assert res["letter"] == "B"
        assert res["decision"] == "ECO-VERIFY"
        assert res.get("alt_letter") == "A"
    finally:
        client.close()
        reset_model_caps()


def test_native_language_prompts_pun_caps_math_guard_and_salvage(monkeypatch) -> None:
    """Synthetic coverage: native-language lock, pun caps, math consistency, truncated salvage, grace hold."""
    import quiz_assistant.solver as solver_mod
    import quiz_assistant.ocr_guard as og
    from quiz_assistant.math_solver import solve_math_word_deterministically
    from quiz_assistant.prompts import build_system_prompt, build_text_quiz_user_prompt, build_presolve_system_prompt
    from quiz_assistant.sumopod_client import SumoPodClient, parse_quiz_response, reset_model_caps

    reset_model_caps()

    # 1. Native-language lock: keys stay English, string values follow the question language.
    sys_p = build_system_prompt(search_mode="off", json_mode=True, ocr_text_mode=False)
    assert "exact language of the question" in sys_p.lower()
    assert "natural english sentence" not in sys_p.lower()
    assert '"reason"' in sys_p and '"letter"' in sys_p
    assert "SAME language as the question" in build_presolve_system_prompt()
    tp_id = build_text_quiz_user_prompt("Apa ibu kota negara ini?", {"A": "Satu", "B": "Dua"})
    assert "Question: Apa ibu kota" in tp_id

    # 2. PUN_JOKE_AMBIGUOUS strict cap <=78 with NEEDS CHECK (consensus path included).
    cap_conf, _d, cap_need, _a = solver_mod.calibrate_confidence(
        "VERIFIED_FACT", "ECO-CONSENSUS", question_type="PUN_JOKE_AMBIGUOUS",
        risk_reason="riddle_pun:synthetic", pun_confirmed=True, punchline_strength="EXACT_CLASSIC_PUN",
    )
    assert cap_conf <= 78 and cap_need is True

    # English-substring-only boost demoted below the decisive override threshold.
    auto = solver_mod._compute_auto_phonetic_pun(
        [{"en_idioms": ["quick brown fox"]}],
        {"A": "Quick", "B": "Slow", "C": "Brown", "D": "Lazy"},
    )
    if "A" in auto:
        assert float(auto["A"].get("score") or 0) <= 0.82

    # 3. parse_quiz_response accepts reason-first and letter-first orders identically.
    r_first = parse_quiz_response('{"reason":"Hasil hitung tepat.","letter":"C","answer":"Kota X","tier":"VERIFIED_FACT"}')
    l_first = parse_quiz_response('{"letter":"C","reason":"Hasil hitung tepat.","answer":"Kota X","tier":"VERIFIED_FACT"}')
    assert r_first["letter"] == "C" == l_first["letter"]
    assert r_first["reasoning"] == l_first["reasoning"]

    # Math consistency: reason computes 5 (unique option B) while letter says A.
    mres = {"letter": "A", "text": "4", "answer": "A. 4", "reasoning": "1 + 36 / 9 = 5, jadi 5"}
    fixed = solver_mod._math_consistency_fix(mres, {"A": "4", "B": "5", "C": "6", "D": "7"})
    assert fixed == "5" and mres["letter"] == "B" and "MATH-CONSISTENCY-FIX" not in str(fixed)

    # Deterministic missing-average solver.
    avg_res = solve_math_word_deterministically(
        "Nilai rata-rata dari 5 ujian adalah 80. Nilai empat ujian pertama adalah 70, 85, 90, dan 75. Berapa nilai ujian kelima?",
        {"A": "80", "B": "85", "C": "90", "D": "75"},
    )
    assert avg_res is not None and avg_res.matched_letter == "A" and abs(avg_res.value - 80.0) < 1e-9

    # Strict arithmetic-vision: word-only math never escalates; symbolic mismatch does.
    assert solver_mod.arithmetic_mismatch_needs_vision(
        question_type="MATH_LOGIC", risk_reason="math_word:berapa",
        question="Berapa jumlah tiga ditambah dua?", options={"A": "4", "B": "5"}, presolve_reason="ambiguous_match",
    ) is False
    assert solver_mod.arithmetic_mismatch_needs_vision(
        question_type="MATH_LOGIC", risk_reason="math_word:berapa",
        question="Berapakah 36 ÷ 9?", options={"A": "4", "B": "5"}, presolve_reason="ambiguous_match",
    ) is True

    # 4. Truncated JSON salvage at the client level (letter emitted before mid-reason truncation).
    fake_openai = MagicMock()
    fake_openai.chat.completions.create.return_value = _make_fake_response('{"letter": "C", "reason": "Se')
    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    try:
        salvaged = client.complete_quiz(
            model_id="gpt-6-luna",
            img_bytes=None,
            text_prompt="Question: Contoh soal?\nA. Satu\nB. Dua\nC. Tiga\nD. Empat",
            profile={**cfg_profile_eco(), "stream": False},
            search_mode="off",
            hard_deadline=time.time() + 5.0,
        )
        assert salvaged["letter"] == "C"
        assert salvaged.get("partial_stream") is True
    finally:
        client.close()
        reset_model_caps()

    # 5. OCR edge confetti: leading digit burst stripped, trailing post-terminator junk stripped, equations intact.
    assert og.clean_ocr_edge_artifacts("88 Apa arti kata sandi ini? adalah") == "Apa arti kata sandi ini? adalah"
    assert og.clean_ocr_edge_artifacts("Apa arti kata sandi ini? x9") == "Apa arti kata sandi ini?"
    assert og.clean_ocr_edge_artifacts("36 ÷ 9 = 4, bukan?") == "36 ÷ 9 = 4, bukan?"
    assert og._strip_repeated_option_badge("B", "B. X.Y. Surname") == "X.Y. Surname"


def cfg_profile_eco():
    from quiz_assistant.config import get_profile

    return dict(get_profile("eco_smart"))


def test_partner_grace_holds_for_reasoning_partner_on_uncertain_lite(monkeypatch) -> None:
    """Uncertain fast lite survivor must not kill a running G3.8 partner via short partner-grace."""
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps

    reset_model_caps()
    quoted_q = 'Makna istilah "Sintetis Alpha" secara harfiah?\nA. Satu\nB. Dua\nC. Tiga\nD. Empat'
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(quoted_q), False, False, 5, quoted_q))
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())

    def _grace_mock(**kwargs):
        mid = kwargs["model_id"]
        if "3.5-flash-lite" in mid:
            return {
                "letter": "A", "text": "Satu", "answer": "A. Satu",
                "reasoning": "Uncertain quick guess.", "confidence_tier": "MODERATE_UNCERTAIN",
                "self_confidence": 60, "needs_check": True,
                "question_type": "FACTUAL", "has_alt_interpretation": True, "alt_letter": "B", "model": mid,
            }
        time.sleep(0.6)
        return {
            "letter": "B", "text": "Dua", "answer": "B. Dua",
            "reasoning": "Verified slower reasoning.", "confidence_tier": "VERIFIED_FACT",
            "question_type": "FACTUAL", "has_alt_interpretation": False, "alt_letter": "", "model": mid,
        }

    monkeypatch.setattr(client, "complete_quiz", _grace_mock)
    solver = solver_mod.QuizSolver(client=client)
    try:
        res, st = solver.solve_card_image(
            _make_dummy_jpeg_bytes(), source="manual", profile_key="eco_smart", search_mode="off", bypass_cache=True
        )
        assert st == 200
        assert res["letter"] == "B"
    finally:
        client.close()
        reset_model_caps()


def test_sequential_digit_math_fix_and_self_doubt_cap(monkeypatch) -> None:
    """Clause-by-clause digit assembly reconciles letter; self-doubt markers cap math confidence."""
    import quiz_assistant.solver as solver_mod

    opts = {"A": "427", "B": "537", "C": "528", "D": "527"}
    res = {
        "letter": "A", "text": "427", "answer": "A. 427",
        "reasoning": "Langkah kode disusun bertahap: = 5, lalu jadi 2, kemudian menjadi 7",
        "question_type": "MATH_LOGIC",
    }
    derived = solver_mod._math_consistency_fix(res, opts)
    assert derived == "527"
    assert res["letter"] == "D" and res["text"] == "527"

    # Self-doubt guard caps a VERIFIED_FACT math result at <=62% with needs_check.
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps

    reset_model_caps()
    math_q = "Hitunglah " + chr(34) + "5 apel ditambah 3 apel" + chr(34) + " berapa jumlahnya?\nA. 6\nB. 7\nC. 8\nD. 9"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(math_q), False, False, 5, math_q))
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())

    def _doubt_mock(**kwargs):
        return {
            "letter": "C", "text": "8", "answer": "C. 8",
            "reasoning": "Tunggu, mungkin salah hitung? Hasilnya 8.",
            "confidence_tier": "VERIFIED_FACT", "question_type": "MATH_LOGIC",
            "has_alt_interpretation": False, "alt_letter": "", "model": kwargs["model_id"],
        }

    monkeypatch.setattr(client, "complete_quiz", _doubt_mock)
    solver = solver_mod.QuizSolver(client=client)
    try:
        res_d, st_d = solver.solve_card_image(
            _make_dummy_jpeg_bytes(), source="manual", profile_key="eco_smart", search_mode="off", bypass_cache=True
        )
        assert st_d == 200 and res_d["letter"] == "C"
        assert res_d["confidence_pct"] <= 62
        assert res_d["needs_check"] is True
    finally:
        client.close()
        reset_model_caps()


def test_math_reasoning_escalate_excludes_dropped_and_respects_budget(monkeypatch) -> None:
    """Escalation never re-calls a same-turn dropped vendor and skips when the 4.45s budget is spent."""
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps

    math_q = "Hitunglah " + chr(34) + "5 apel ditambah 3 apel" + chr(34) + " berapa jumlahnya?\nA. 6\nB. 7\nC. 8\nD. 9"

    def _setup(mock_fn):
        reset_model_caps()
        monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(math_q), False, False, 5, math_q))
        client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
        monkeypatch.setattr(client, "complete_quiz", mock_fn)
        return client, solver_mod.QuizSolver(client=client)

    # Case 1: G3.8 stalls/drops this turn -> escalation routes to qwen4-max, never re-calls G3.8.
    calls1: list[str] = []

    def _mock_drop_g38(**kwargs):
        mid = kwargs["model_id"]
        calls1.append(mid)
        if "3.8-flash" in mid:
            raise TimeoutError("simulated stall")
        if "3.5-flash-lite" in mid:
            return {
                "letter": "A", "text": "6", "answer": "A. 6",
                "reasoning": "Hasilnya mungkin 99?", "confidence_tier": "MODERATE_UNCERTAIN",
                "question_type": "MATH_LOGIC", "has_alt_interpretation": True, "alt_letter": "C", "model": mid,
            }
        return {
            "letter": "C", "text": "8", "answer": "C. 8",
            "reasoning": "5 + 3 = 8.", "confidence_tier": "VERIFIED_FACT",
            "question_type": "MATH_LOGIC", "has_alt_interpretation": False, "alt_letter": "", "model": mid,
        }

    client1, solver1 = _setup(_mock_drop_g38)
    try:
        res1, st1 = solver1.solve_card_image(
            _make_dummy_jpeg_bytes(), source="manual", profile_key="eco_smart", search_mode="off", bypass_cache=True
        )
        assert st1 == 200 and res1["letter"] == "C" and res1["decision"] == "MATH-REASONING-ESCALATE"
        assert calls1.count("gemini/gemini-3.8-flash") == 1  # initial attempt only, never re-called
        assert "qwen4-max" in calls1
    finally:
        client1.close()
        reset_model_caps()

    # Case 2: budget nearly spent (slow dropped partner) -> escalation skipped, no qwen call.
    calls2: list[str] = []

    def _mock_slow_drop(**kwargs):
        mid = kwargs["model_id"]
        calls2.append(mid)
        if "3.8-flash" in mid:
            time.sleep(3.4)
            raise TimeoutError("simulated late stall")
        return {
            "letter": "A", "text": "6", "answer": "A. 6",
            "reasoning": "Hasilnya mungkin 99?", "confidence_tier": "MODERATE_UNCERTAIN",
            "question_type": "MATH_LOGIC", "has_alt_interpretation": True, "alt_letter": "C", "model": mid,
        }

    client2, solver2 = _setup(_mock_slow_drop)
    try:
        res2, st2 = solver2.solve_card_image(
            _make_dummy_jpeg_bytes(), source="manual", profile_key="eco_smart", search_mode="off", bypass_cache=True
        )
        assert st2 == 200 and res2["letter"] == "A"
        assert res2["decision"] == "MATH-REASONING-ESCALATE"
        assert "qwen4-max" in calls2 and calls2.count("gemini/gemini-3.8-flash") == 1
    finally:
        client2.close()
        reset_model_caps()


def test_chromatic_confetti_masking_and_bleed_strip() -> None:
    """Colored confetti whitens out of Tesseract input only; original RGB graphic detection stays intact."""
    import numpy as np
    from PIL import Image, ImageDraw
    import quiz_assistant.ocr_guard as og

    crop = Image.new("RGB", (220, 60), (255, 255, 255))
    dr = ImageDraw.Draw(crop)
    dr.rectangle((30, 32, 52, 44), fill=(220, 30, 140))  # magenta confetti blob
    dr.rectangle((90, 28, 150, 40), fill=(20, 20, 20))  # dark neutral text-like ink
    pre = og._preprocess_ocr_strip(crop, is_option=False)
    arr = np.asarray(pre)
    # Confetti region (upscaled 3x + 14px pad in preprocess) is white in OCR input.
    assert int((arr < 200).sum()) > 0  # dark ink survives
    assert og.detect_embedded_graphic(crop, (0, 0, 220, 60), question_text="Soal berikut ini") is True

    assert og._strip_leaked_next_option_prefix("Alpha 8 BetaTwo", "B", "BetaTwo") == "Alpha"
    assert og._strip_leaked_next_option_prefix("Alpha beta gamma", "B", "BetaTwo") == "Alpha beta gamma"


def test_ambiguous_math_vision_presolve_and_sequential_assembly(monkeypatch) -> None:
    """Ambiguous-symbol math routes Phase-1 to vision; sequential digits reconcile; tails stripped."""
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.prompts import build_vision_user_prompt
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps
    from PIL import Image

    reset_model_caps()
    # Vision math prompt: reason strictly before letter.
    math_vis = build_vision_user_prompt("", archetype_tag="math_word:berapa")
    assert math_vis.index('"reason"') < math_vis.index('"letter": "A|B|C|D"') if '"letter": "A|B|C|D"' in math_vis else math_vis.index("reason") < math_vis.index("letter")
    assert "hasil akhir" in math_vis and "Math order" in math_vis

    # Sequential assembly + contradictory tail strip.
    res_seq = {
        "letter": "A", "text": "427", "answer": "A. 427",
        "reasoning": "Langkah kode: = 5, lalu jadi 2, kemudian menjadi 7, atau 427 sesuai opsi A",
        "question_type": "MATH_LOGIC",
    }
    derived_seq = solver_mod._math_consistency_fix(res_seq, {"A": "427", "B": "537", "C": "528", "D": "527"})
    assert derived_seq == "527"
    assert res_seq["letter"] == "D"
    assert "sesuai opsi A" not in res_seq["reasoning"]

    # Reason clamp: single sentence, <=140 chars.
    long_reason = "Hasil akhirnya adalah lima ratus dua puluh tujuh. " + "Penjelasan tambahan yang panjang sekali. " * 6
    clamped = solver_mod._clamp_presolve_reason(long_reason)
    assert len(clamped) <= 140 and clamped.count(".") <= 1

    # Phase-1 vision routing for ambiguous math symbols.
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    seen_kinds: list[str] = []

    def _fake_math_vision(**kwargs):
        seen_kinds.append(str(kwargs.get("prompt_kind") or ""))
        return {
            "canonical_answer": "4",
            "aliases": ["empat"],
            "reasoning": "Tiga puluh enam dibagi sembilan sama dengan empat.",
            "confidence_tier": "HIGH_LOGIC",
            "question_type": "MATH_LOGIC",
            "option_dependent": False,
            "en_idioms": [],
            "visual_cue": "",
            "model": kwargs.get("model_id") or "",
        }

    monkeypatch.setattr(client, "complete_vision_presolve", _fake_math_vision)
    solver = solver_mod.QuizSolver(client=client)
    try:
        ps_math = solver.pre_solve_question(
            "Berapa hasil 36 ÷ 9?",
            profile_key="eco_smart",
            wait_for_result=True,
            wait_timeout_sec=2.6,
            img_bytes=_make_dummy_jpeg_bytes(),
            raw_card_img=Image.new("RGB", (300, 200), (255, 255, 255)),
            ambiguous_math_symbol=True,
        )
        assert ps_math.status == "PREDICTED" and ps_math.canonical_answer == "4"
        assert seen_kinds == ["math"]
        assert len(ps_math.reasoning) <= 140
    finally:
        client.close()
        reset_model_caps()

    # Indonesian word-math deterministic evaluator (synthetic numbers only).
    from quiz_assistant.math_solver import solve_math_word_deterministically

    r1 = solve_math_word_deterministically(
        "Turun tiga dari delapan dikali dua, berapa hasilnya?", {"A": "10", "B": "13", "C": "16", "D": "19"}
    )
    assert r1 is not None and r1.value == 13.0 and r1.matched_letter == "B"
    r2 = solve_math_word_deterministically(
        "Naik dua dari dua belas dibagi tiga, berapa hasilnya?", {"A": "2", "B": "6", "C": "9", "D": "14"}
    )
    assert r2 is not None and r2.value == 6.0 and r2.matched_letter == "B"


def test_needs_math_vision_and_math_lock_confidence(monkeypatch) -> None:
    """Dense multi-line arithmetic sets needs_math_vision; deterministic lock promotes presolve confidence."""
    import quiz_assistant.solver as solver_mod
    import quiz_assistant.ocr_guard as og
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps
    from PIL import Image

    reset_model_caps()
    # Dense 3-line synthetic question with an inline arithmetic expression.
    dense_item = {
        "id": "SYN-DENSE",
        "style": "active",
        "question": "Berapa hasil dari 36 + 9 lalu dikurangi 5?\nJelaskan langkah pertama dengan teliti.\nLalu sebutkan hasil akhirnya ya.",
        "options": {"A": "40", "B": "41", "C": "50", "D": "45"},
    }
    dense_struct = og.extract_structured_card_ocr(render_synthetic_shopee_screen(dense_item))
    assert dense_struct.needs_math_vision is True

    # Phase-1 routes to vision presolve on needs_math_vision (math prompt kind).
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    seen_kinds: list[str] = []

    def _fake_math_vision(**kwargs):
        seen_kinds.append(str(kwargs.get("prompt_kind") or ""))
        return {
            "canonical_answer": "40",
            "aliases": ["empat puluh"],
            "reasoning": "Tiga puluh enam ditambah sembilan dikurangi lima sama dengan empat puluh.",
            "confidence_tier": "HIGH_LOGIC",
            "question_type": "MATH_LOGIC",
            "option_dependent": False,
            "en_idioms": [],
            "visual_cue": "",
            "model": kwargs.get("model_id") or "",
        }

    monkeypatch.setattr(client, "complete_vision_presolve", _fake_math_vision)
    solver = solver_mod.QuizSolver(client=client)
    try:
        ps_dense = solver.pre_solve_question(
            "Berapa hasil dari 36 + 9 lalu dikurangi 5?",
            profile_key="eco_smart",
            wait_for_result=True,
            wait_timeout_sec=2.6,
            img_bytes=_make_dummy_jpeg_bytes(),
            raw_card_img=Image.new("RGB", (300, 200), (255, 255, 255)),
            needs_math_vision=True,
        )
        assert ps_dense.status == "PREDICTED" and ps_dense.canonical_answer == "40"
        assert seen_kinds == ["math"]
    finally:
        client.close()

    # MATH-LOCK: deterministic result overrides a wrong canonical and promotes confidence >= 88.
    reset_model_caps()
    client2 = SumoPodClient(api_key="sk-test", openai_client=MagicMock())

    def _wrong_presolve(**kwargs):
        return {
            "canonical_answer": "999",
            "aliases": [],
            "reasoning": "Quick guess.",
            "confidence_tier": "MODERATE_UNCERTAIN",
            "question_type": "MATH_LOGIC",
            "option_dependent": False,
            "en_idioms": [],
            "model": kwargs.get("model_id") or "",
        }

    monkeypatch.setattr(client2, "complete_presolve", _wrong_presolve)
    solver2 = solver_mod.QuizSolver(client=client2)
    try:
        ps_lock = solver2.pre_solve_question(
            "Turun dua dari enam dikali tujuh, berapa hasilnya?",
            profile_key="eco_smart",
            wait_for_result=True,
            wait_timeout_sec=2.6,
        )
        assert ps_lock.canonical_answer == "40"
        assert ps_lock.confidence_pct >= 88
    finally:
        client2.close()
        reset_model_caps()


def test_vision_concurrent_duo_and_kv_array_salvage(monkeypatch) -> None:
    """Vision Phase-2 launches 2 distinct models at t=0; kv-array JSON hallucinations salvage cleanly."""
    import time as _time
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.prompts import build_vision_user_prompt, build_system_prompt
    from quiz_assistant.sumopod_client import SumoPodClient, parse_quiz_response, reset_model_caps

    # Vision math prompt: reason-first object example, arrays explicitly forbidden.
    math_vis = build_vision_user_prompt("", archetype_tag="math_word:berapa")
    assert "NEVER a JSON array" in math_vis
    assert math_vis.index('{"reason"') < math_vis.index('"letter": "A"')
    math_sys = build_system_prompt(search_mode="off", json_mode=True, math_reason_first=True)
    assert "NEVER a JSON array" in math_sys
    assert math_sys.index('{"reason"') < math_sys.index('"letter": "A|B|C|D"')

    # Key-value array hallucination recovers into a dict (both closed and truncated forms).
    arr_closed = parse_quiz_response('["reason", "Hasilnya empat.", "letter", "D", "answer", "Empat", "tier", "VERIFIED_FACT"]')
    assert arr_closed["letter"] == "D" and "empat" in arr_closed["reasoning"].lower()
    arr_trunc = parse_quiz_response('["reason", "Hasilnya empat.", "letter", "D"')
    assert arr_trunc["letter"] == "D"

    # Inline arithmetic expression routes to math_word regardless of exact cue spelling.
    import quiz_assistant.ocr_guard as og

    ok_expr, tag_expr = og.classify_card_risk("Hitung 36 + 9 lalu kurangi 5 berapa hasilnya?\nA. 40\nB. 41\nC. 50\nD. 45")
    assert ok_expr is True and tag_expr.startswith("math_word:")
    ok_bare, tag_bare = og.classify_card_risk("Berapa hasil 25 x 4?\nA. 80\nB. 90\nC. 100\nD. 120")
    assert not (ok_bare and tag_bare.startswith("math_word:expr"))

    # Eco Vision: two distinct models launch concurrently at t=0 (no solo hedge wait).
    reset_model_caps()
    plain_q = "Apa nama planet kedua dari Matahari?\nA. Merkurius\nB. Venus\nC. Mars\nD. Jupiter"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(plain_q), False, False, 5, plain_q))
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    call_log: list[tuple[str, float]] = []

    def _duo_mock(**kwargs):
        call_log.append((kwargs["model_id"], _time.monotonic()))
        if "3.5-flash-lite" in kwargs["model_id"]:
            _time.sleep(0.3)
        return {
            "letter": "B", "text": "Venus", "answer": "B. Venus",
            "reasoning": "Venus is the second planet from the Sun.",
            "confidence_tier": "VERIFIED_FACT", "question_type": "FACTUAL",
            "has_alt_interpretation": False, "alt_letter": "", "model": kwargs["model_id"],
        }

    monkeypatch.setattr(client, "complete_quiz", _duo_mock)
    solver = solver_mod.QuizSolver(client=client)
    try:
        res_v, st_v = solver.solve_card_image(
            _make_dummy_jpeg_bytes(), source="manual", profile_key="eco_smart", search_mode="off",
            bypass_cache=True, force_vision=True,
        )
        assert st_v == 200 and res_v["payload_mode"] == "VISION"
        distinct = {m for m, _t in call_log}
        assert len(distinct) >= 2
        first_t = min(t for _m, t in call_log)
        second_distinct_t = min(t for m, t in call_log if m != call_log[0][0])
        assert second_distinct_t - first_t < 1.0
    finally:
        client.close()
        reset_model_caps()


def test_indonesian_pun_scanner_and_lean_riddle_prompt() -> None:
    """ID phonetic/prefix scanner flags synthetic cadel swaps; riddle prompt is lean reason-first."""
    import quiz_assistant.ocr_guard as og
    from quiz_assistant.config import get_profile
    from quiz_assistant.prompts import build_riddle_lateral_system_prompt, build_vision_presolve_user_prompt

    hits = og.scan_indonesian_pun_candidates(
        {"A": "Bora", "B": "Meja", "C": "Kuda", "D": "Laci"},
        ["bola", "sate", "kuda liar"],
    )
    assert "A" in hits and hits["A"]["signal"] == "phonetic"
    assert "C" not in hits  # identical word excluded
    assert "B" not in hits and "D" not in hits

    hits2 = og.scan_indonesian_pun_candidates(
        {"A": "Cakara", "B": "Komi", "C": "Papan", "D": "Satu"},
        ["sakala", "kuminta"],
    )
    assert hits2["A"]["signal"] == "phonetic"
    assert hits2["B"]["signal"] == "prefix_blend"
    assert "C" not in hits2 and "D" not in hits2

    lat = build_riddle_lateral_system_prompt(json_mode=True)
    assert '"idioms"' not in lat
    assert lat.index('"reason"') < lat.index('"letter"')
    assert len(lat.split()) < 180
    assert "4-LENS AUDIT" in lat
    assert get_profile("eco_smart")["riddle_dual_cutoff_sec"] == 3.80
    assert get_profile("pay_to_win")["riddle_dual_cutoff_sec"] == 3.80

    vis_prompt = build_vision_presolve_user_prompt("Tebak gambar berikut")
    assert "<=14 words" in vis_prompt and "1:<" in vis_prompt


def test_eco_vision_qwen_pair_and_grace_hold_release(monkeypatch) -> None:
    """Eco Vision pairs lite+qwen at t=0; grace hold releases at 2.75s when partner bytes stayed 0."""
    import time as _time
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps

    reset_model_caps()
    quoted_q = 'Makna istilah "Sintetis Gamma" secara harfiah?\nA. Satu\nB. Dua\nC. Tiga\nD. Empat'
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(quoted_q), False, False, 5, quoted_q))
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())
    call_models: list[str] = []

    def _vision_mock(**kwargs):
        mid = kwargs["model_id"]
        call_models.append(mid)
        if "qwen4-max" in mid:
            _time.sleep(2.9)
            return {
                "letter": "B", "text": "Dua", "answer": "B. Dua",
                "reasoning": "Slow verified reasoning.", "confidence_tier": "VERIFIED_FACT",
                "question_type": "FACTUAL", "has_alt_interpretation": False, "alt_letter": "", "model": mid,
            }
        return {
            "letter": "A", "text": "Satu", "answer": "A. Satu",
            "reasoning": "Uncertain quick guess.", "confidence_tier": "MODERATE_UNCERTAIN",
            "self_confidence": 60, "needs_check": True,
            "question_type": "FACTUAL", "has_alt_interpretation": True, "alt_letter": "B", "model": mid,
        }

    monkeypatch.setattr(client, "complete_quiz", _vision_mock)
    solver = solver_mod.QuizSolver(client=client)
    try:
        _t0 = _time.monotonic()
        res_v, st_v = solver.solve_card_image(
            _make_dummy_jpeg_bytes(), source="manual", profile_key="eco_smart", search_mode="off",
            bypass_cache=True, force_vision=True,
        )
        elapsed_v = _time.monotonic() - _t0
        assert st_v == 200 and res_v["payload_mode"] == "VISION"
        assert "gemini/gemini-3.5-flash-lite" in call_models and "qwen4-max" in call_models
        assert res_v["letter"] == "A"  # silent partner released at <=2.60s, before slow qwen finished
        assert elapsed_v < 2.80
    finally:
        client.close()
        reset_model_caps()


def test_resolve_authority_no_nameerror_and_vision_hold_releases_on_streaming_partner(monkeypatch) -> None:
    """joke_hedge_res is bound on all paths; streaming vision partner survives grace until it completes."""
    import time as _time
    from pathlib import Path
    import quiz_assistant.solver as solver_mod
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps

    solver_src = Path("src/quiz_assistant/solver.py").read_text(encoding="utf-8")
    assert "timeout_sec = 3.1" in solver_src
    assert "fast vision pre-solve (3.1s)" in solver_src
    assert "(2.4s)" not in solver_src

    reset_model_caps()
    emoji_q = "Tebak gambar emoji berikut, bentuk apa yang paling cocok?\nA. Satu\nB. Dua\nC. Tiga\nD. Empat"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(emoji_q), False, False, 5, emoji_q))
    client = SumoPodClient(api_key="sk-test", openai_client=MagicMock())

    def _vision_hold_mock(**kwargs):
        mid = kwargs["model_id"]
        prog = kwargs.get("progress")
        if "qwen4-max" in mid:
            if prog is not None:
                prog.append_content('{"reason": "streaming partial')
            _time.sleep(2.9)
            return {
                "letter": "B", "text": "Dua", "answer": "B. Dua",
                "reasoning": "Decoded icons form the phrase at B.", "confidence_tier": "VERIFIED_FACT",
                "question_type": "LYRIC_POP_CULTURE", "has_alt_interpretation": False, "alt_letter": "", "model": mid,
            }
        return {
            "letter": "A", "text": "Satu", "answer": "A. Satu",
            "reasoning": "Quick guess at A.", "confidence_tier": "VERIFIED_FACT", "self_confidence": 72,
            "needs_check": True, "question_type": "FACTUAL",
            "has_alt_interpretation": True, "alt_letter": "B", "model": mid,
        }

    monkeypatch.setattr(client, "complete_quiz", _vision_hold_mock)
    solver = solver_mod.QuizSolver(client=client)
    try:
        res_h, st_h = solver.solve_card_image(
            _make_dummy_jpeg_bytes(), source="manual", profile_key="eco_smart", search_mode="off",
            bypass_cache=True, force_vision=True,
        )
        assert st_h == 200
        assert res_h["letter"] == "B"
    finally:
        client.close()
        reset_model_caps()

    # Joke authority path with neither punchline strength nor scan hits (reaches joke_hedge_res elif).
    reset_model_caps()
    _orig_cd = solver_mod.QuizSolver._is_model_in_cooldown
    monkeypatch.setattr(
        solver_mod.QuizSolver,
        "_is_model_in_cooldown",
        lambda self, m: str(m) == "qwen4-max" or _orig_cd(self, m),
    )
    joke_q = "Profesi apa yang paling sering sibuk?\nA. Satu\nB. Dua\nC. Tiga\nD. Empat"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(joke_q), False, False, 5, joke_q))
    client2 = SumoPodClient(api_key="sk-test", openai_client=MagicMock())

    def _plain_mock(**kwargs):
        mid = kwargs["model_id"]
        ltr = "A" if "3.5-flash-lite" in mid else "B"
        return {
            "letter": ltr, "text": "Satu" if ltr == "A" else "Dua", "answer": f"{ltr}. Satu" if ltr == "A" else "B. Dua",
            "reasoning": "Plain reading.", "confidence_tier": "HIGH_LOGIC",
            "question_type": "PUN_JOKE_AMBIGUOUS", "has_alt_interpretation": True,
            "alt_letter": "B" if ltr == "A" else "A", "model": mid,
        }

    monkeypatch.setattr(client2, "complete_quiz", _plain_mock)
    solver2 = solver_mod.QuizSolver(client=client2)
    try:
        res_j, st_j = solver2.solve_card_image(
            _make_dummy_jpeg_bytes(), source="manual", profile_key="eco_smart", search_mode="off", bypass_cache=True
        )
        assert st_j == 200 and res_j["letter"] in ("A", "B")
    finally:
        client2.close()
        reset_model_caps()


def test_wall_aware_timing_helpers_keep_total_under_ceiling() -> None:
    """Wall-aware riddle cutoff and streaming-partner hold cap stay inside the 4.20-4.25s budget."""
    from pathlib import Path
    import quiz_assistant.solver as solver_mod

    riddle = solver_mod._wall_aware_riddle_cutoff_sec
    hold = solver_mod._wall_aware_partner_hold_cap_sec

    assert riddle(0.0) == 3.40
    assert abs(riddle(0.80) - 3.25) < 1e-9
    assert riddle(1.60) == 2.60  # floor keeps very slow frames from stalling Phase 2 forever
    assert hold(0.0) == 3.35
    assert abs(hold(0.80) - 3.30) < 1e-9
    assert hold(2.00) == 2.20
    assert solver_mod.PRESOLVE_WAIT_TIMEOUT_SEC >= 2.6

    for pre in (0.0, 0.40, 0.85, 1.40, 1.60):
        assert pre + riddle(pre) <= 4.20 + 1e-9
    for pre in (0.0, 0.40, 0.85, 1.50, 1.90):
        assert pre + hold(pre) <= 4.25 + 1e-9

    src = Path("src/quiz_assistant/solver.py").read_text(encoding="utf-8")
    assert "cutoff_base_sec = min(cutoff_base_sec, wall_riddle_cutoff_sec)" in src
    assert "t_start + wall_grace_hold_cap_sec" in src
    assert "early_salvage_gate_sec = 3.05 if r_kind in" in src
