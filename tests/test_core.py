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
            profile=get_profile("deepseek_legacy"),
            search_mode="auto",
        )
        assert res["letter"] == "B"
        assert res["ocr_fallback"] is True

        backup_caps = get_model_caps("deepseek-v4.1-flash-1017:tencent")
        assert backup_caps.stream_options is False
        assert backup_caps.search is False
        assert backup_caps.json_object is False
        assert backup_caps.vision is False
        assert backup_caps.json_schema is True

        # Primary model capabilities must remain 100% untouched
        primary_caps = get_model_caps(PRIMARY_MODEL)
        assert primary_caps.search is True
        assert primary_caps.json_schema is True
        assert primary_caps.json_object is True
        assert primary_caps.vision is True
        assert primary_caps.thinking is False  # Gemini 3.8 does not use DeepSeek thinking extra_body
        ds_caps = get_model_caps("deepseek-v4.1-flash-1017")
        assert ds_caps.thinking is True
    finally:
        client.close()
        reset_model_caps()


def test_failover_and_90s_circuit_breaker(monkeypatch) -> None:
    reset_model_caps()
    fake_openai = MagicMock()
    fresh_openai = MagicMock()

    valid_json = json.dumps(
        {
            "question": "Planet terpanas?",
            "options": {"A": "Merkurius", "B": "Venus", "C": "Mars", "D": "Jupiter"},
            "domain": "SCIENCE_TECH",
            "reasoning": "Atmosfer CO2 Venus memicu efek rumah kaca ekstrem.",
            "confidence_tier": "VERIFIED_FACT",
            "letter": "B",
            "text": "Venus",
        }
    )

    fake_openai.chat.completions.create.side_effect = _make_status_error(503, "upstream overloaded")
    fresh_openai.chat.completions.create.return_value = _make_fake_response(valid_json)

    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    monkeypatch.setattr(
        client,
        "_build_fresh_openai",
        lambda read_timeout: (fresh_openai, MagicMock()),
    )

    solver = QuizSolver(client=client)
    img_bytes = _make_dummy_jpeg_bytes()

    try:
        # 1st 503 -> immediate failover to rescue BACKUP_MODEL on fresh socket
        body1, status1 = solver.solve_card_image(img_bytes=img_bytes, source="manual", bypass_cache=True)
        assert status1 == 200
        assert body1["model"] == BACKUP_MODEL
        assert body1["decision"] == "FAILOVER-GPT-4.1-MINI"
        assert body1["failover_used"] is True
        assert fresh_openai.chat.completions.create.call_count == 1
        assert fresh_openai.chat.completions.create.call_args.kwargs["model"] == BACKUP_MODEL

        # 2nd 503 -> trips 90s circuit breaker on primary
        body2, status2 = solver.solve_card_image(img_bytes=img_bytes, source="manual", bypass_cache=True)
        assert status2 == 200
        assert body2["decision"] == "FAILOVER-GPT-4.1-MINI"
        in_cd, rem = is_model_in_cooldown(PRIMARY_MODEL)
        assert in_cd is True
        assert rem > 60.0

        # 3rd call -> skips primary altogether and routes directly to BACKUP_MODEL
        fake_openai.chat.completions.create.reset_mock()
        fake_openai.chat.completions.create.side_effect = None
        fake_openai.chat.completions.create.return_value = _make_fake_response(valid_json)

        body3, status3 = solver.solve_card_image(img_bytes=img_bytes, source="manual", bypass_cache=True)
        assert status3 == 200
        assert body3["decision"] == "FAILOVER-COOLDOWN"
        assert body3["model"] == BACKUP_MODEL
        assert fake_openai.chat.completions.create.call_args.kwargs["model"] == BACKUP_MODEL
    finally:
        client.close()
        reset_model_caps()


def test_failover_skipped_when_insufficient_remaining_time() -> None:
    reset_model_caps()
    fake_openai = MagicMock()

    def _slow_503(**kwargs):
        time.sleep(0.05)
        raise _make_status_error(503, "slow 503")

    fake_openai.chat.completions.create.side_effect = _slow_503
    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    solver = QuizSolver(client=client)

    from quiz_assistant import config as cfg

    orig_profiles = cfg.MODEL_PROFILES["gemini_pro"]["hard_deadline_sec"]
    cfg.MODEL_PROFILES["gemini_pro"]["hard_deadline_sec"] = 1.5
    try:
        # Zero-ERR policy: even when budget is too short for failover and 0 model bytes arrived,
        # solver returns HTTP 200 LOW-CONF-FALLBACK (35%, needs_check=True) rather than HTTP 500 ERR.
        body, status = solver.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="gemini_pro",
            bypass_cache=True,
        )
        assert status == 200
        assert body["decision"] == "LOW-CONF-FALLBACK"
        assert body["confidence_pct"] == 35
        assert body["needs_check"] is True
        assert body["letter"] in ("A", "B", "C", "D")
        assert fake_openai.chat.completions.create.call_count == 1
    finally:
        cfg.MODEL_PROFILES["gemini_pro"]["hard_deadline_sec"] = orig_profiles
        client.close()
        reset_model_caps()


def test_confidence_calibration() -> None:
    p1, d1 = compute_calibrated_confidence("VERIFIED_FACT", "PRIMARY", search_used=True)
    assert p1 == 98
    assert "Web" in d1

    p2, _ = compute_calibrated_confidence("HIGH_LOGIC", "FAILOVER-TENCENT", ocr_fallback=True, json_fallback=True)
    assert p2 == 89 - 6 - 8

    p3, _ = compute_calibrated_confidence("LOW_GUESS", "PRIMARY")
    assert p3 == 55


def test_zero_leakage_prompt_audit() -> None:
    prompts = [
        build_system_prompt(search_mode=sm, json_mode=jm, ocr_text_mode=om)
        for sm in ("auto", "always", "off")
        for jm in (True, False)
        for om in (True, False)
    ]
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


def test_white_card_cropper_active_and_spectator() -> None:
    for item in (UNSEEN_SET_B[0], UNSEEN_SET_B[1]):
        screen = render_synthetic_shopee_screen(item)
        found, top_pct, bot_pct = detect_white_card_bounds_py(screen)
        assert found is True
        assert 16 <= top_pct <= 35
        assert 55 <= bot_pct <= 77
        jpg, tag = crop_and_encode(screen, auto_crop=True)
        assert len(jpg) > 1000
        assert tag.startswith("LOCK(")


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
    assert b"DeepSeek V4.1 Flash" in r_idx.data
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
            model_id=PRIMARY_MODEL,
            img_bytes=_make_dummy_jpeg_bytes(),
            profile=get_profile("deepseek_primary"),
            search_mode="auto",
        )
        assert len(recorded_calls) == 2
        assert len(search_calls) == 1
        assert search_calls[0] == "Oppenheimer director 2023"

        # Turn 1 uses OpenAI function tool & json_object default
        assert recorded_calls[0]["tools"][0]["type"] == "function"
        assert recorded_calls[0]["tools"][0]["function"]["name"] == "web_search"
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
                profile=get_profile("deepseek_primary"),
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
            profile=get_profile("deepseek_primary"),
            search_mode="always",
        )
        kw_always = fake_openai.chat.completions.create.call_args.kwargs
        assert kw_always["tool_choice"] == {"type": "function", "function": {"name": "web_search"}}

        fake_openai.chat.completions.create.reset_mock()
        client.complete_quiz(
            model_id=PRIMARY_MODEL,
            img_bytes=_make_dummy_jpeg_bytes(),
            profile=get_profile("deepseek_primary"),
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
        prof_default = get_profile("deepseek_primary")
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
        res1 = client.complete_quiz(
            model_id="deepseek-v4.1-flash-1017",
            img_bytes=_make_dummy_jpeg_bytes(),
            profile=get_profile("deepseek_legacy"),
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
            profile=get_profile("deepseek_legacy"),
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
            profile=get_profile("deepseek_legacy"),
            search_mode="off",
        )
        kw_ds = fake_openai.chat.completions.create.call_args.kwargs
        assert kw_ds["reasoning_effort"] == "low"
        assert kw_ds["extra_body"] == {"thinking": {"type": "enabled"}}

        # Gemini / GPT-6 / Haiku receive reasoning_effort without DeepSeek extra_body.thinking
        client.complete_quiz(
            model_id=PRIMARY_MODEL,
            img_bytes=_make_dummy_jpeg_bytes(),
            profile=get_profile("gemini_pro"),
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

        # Gemini 3.8 and GPT-6 Luna receive reasoning_effort="low" without DeepSeek extra_body.thinking
        for r_model in ("gemini/gemini-3.8-flash", "gpt-6-luna"):
            client.complete_quiz(
                model_id=r_model,
                img_bytes=_make_dummy_jpeg_bytes(),
                profile={"max_tokens": 1024, "thinking_enabled": True, "reasoning_effort": "low"},
                search_mode="off",
            )
            kw_r = fake_openai.chat.completions.create.call_args.kwargs
            assert kw_r["reasoning_effort"] == "low"
            assert "extra_body" not in kw_r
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
            profile=get_profile("deepseek_primary"),
            search_mode="off",
            hard_deadline=time.time() + 1.5,
        )
        assert res["letter"] == "B"
        assert res["truncated_recovery"] is True

        conf_pct, conf_detail = compute_calibrated_confidence(
            tier_name=res["confidence_tier"],
            decision="PRIMARY",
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
            profile=get_profile("deepseek_legacy"),
            search_mode="auto",
        )
        assert res["letter"] == "B"
        assert len(seen_calls) == 2
        # Turn 1: reasoning_effort="low", max_tokens=1536, tools=[WEB_SEARCH_TOOL]
        assert seen_calls[0]["reasoning_effort"] == "low"
        assert seen_calls[0]["max_tokens"] == 1536
        assert seen_calls[0]["extra_body"] == {"thinking": {"type": "enabled"}}
        assert "tools" in seen_calls[0]
        # Turn 2: same effort ("low") to keep the cached prefix, max_tokens=512, no tools
        assert seen_calls[1]["reasoning_effort"] == "low"
        assert seen_calls[1]["extra_body"] == {"thinking": {"type": "enabled"}}
        assert seen_calls[1]["messages"][0] == seen_calls[0]["messages"][0]
        assert seen_calls[1]["max_tokens"] == 512
        assert "tools" not in seen_calls[1]
    finally:
        client.close()
        reset_model_caps()


def test_emergency_failover_fast_lane_under_2_6s(monkeypatch) -> None:
    reset_model_caps()
    from quiz_assistant import config as cfg

    fake_openai = MagicMock()
    fresh_openai = MagicMock()

    def _slow_503(**kwargs):
        time.sleep(0.02)
        raise _make_status_error(503, "upstream overloaded")

    fake_openai.chat.completions.create.side_effect = _slow_503
    fresh_openai.chat.completions.create.return_value = _make_fake_response(
        json.dumps(
            {
                "question": "Planet terpanas?",
                "options": {"A": "Merkurius", "B": "Venus", "C": "Mars", "D": "Jupiter"},
                "domain": "SCIENCE_TECH",
                "reasoning": "Venus paling panas.",
                "confidence_tier": "VERIFIED_FACT",
                "letter": "B",
                "text": "Venus",
            }
        )
    )

    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    monkeypatch.setattr(client, "_build_fresh_openai", lambda read_timeout: (fresh_openai, MagicMock()))
    solver = QuizSolver(client=client)

    orig_deadline = cfg.MODEL_PROFILES["gemini_pro"]["hard_deadline_sec"]
    # Force remaining time after primary 503 to ~2.35s (>= 2.2s and < 2.6s)
    cfg.MODEL_PROFILES["gemini_pro"]["hard_deadline_sec"] = 2.40
    try:
        body, status = solver.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="gemini_pro",
            search_mode="auto",
            bypass_cache=True,
        )
        assert status == 200
        assert body["decision"] == "FAILOVER-GPT-4.1-MINI-FAST"
        assert body["model"] == BACKUP_MODEL
        kw = fresh_openai.chat.completions.create.call_args.kwargs
        assert "reasoning_effort" not in kw  # gpt-4.1-mini never receives reasoning_effort
        assert "extra_body" not in kw
        assert kw["max_tokens"] == 512
        assert "tools" not in kw
    finally:
        cfg.MODEL_PROFILES["gemini_pro"]["hard_deadline_sec"] = orig_deadline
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

    # Small (< 544px) -> upscaled gently to 544px long edge
    small = Image.new("RGB", (200, 300), color=(255, 255, 255))
    up = ensure_vit_resolution(small, min_long_edge=544, max_long_edge=1280)
    assert max(up.size) == 544

    # In-range [544, 1280] -> bytes preserved untouched
    mid = Image.new("RGB", (414, 600), color=(255, 255, 255))
    buf_mid = io.BytesIO()
    mid.save(buf_mid, format="JPEG", quality=92)
    raw_mid = buf_mid.getvalue()
    assert normalize_vision_jpeg(raw_mid) is raw_mid

    # Large (> 1280px) -> downscaled to 1280px long edge
    big = Image.new("RGB", (900, 1600), color=(255, 255, 255))
    buf_big = io.BytesIO()
    big.save(buf_big, format="JPEG", quality=92)
    out_big = normalize_vision_jpeg(buf_big.getvalue())
    with Image.open(io.BytesIO(out_big)) as check_big:
        assert max(check_big.size) == 1280


def test_profile_aliases_and_locked_production_defaults() -> None:
    from quiz_assistant import config as cfg

    assert list(cfg.MODEL_PROFILES.keys()) == [
        "gemini_pro",
        "gpt41_mini_fast",
        "gpt41_pro",
        "gpt6_fast",
        "haiku_balanced",
        "gemini_lite",
        "deepseek_legacy",
    ]
    assert cfg.DEFAULT_PROFILE == "gemini_pro"
    assert cfg.DEFAULT_SEARCH_MODE == "off"
    assert cfg.HEDGE_TRIGGER_SEC == 3.5
    assert cfg.HEDGE_RESCUE_MAX_TOKENS == 512
    assert cfg.PRIMARY_HOLD_BUFFER_SEC == 0.35
    assert cfg.HARD_DEADLINE_SEC == 7.9
    assert cfg.resolve_profile_key("auto_low_search") == "gemini_pro"
    assert cfg.resolve_profile_key("deepseek_primary") == "deepseek_legacy"
    assert cfg.MODEL_PROFILES["gemini_pro"]["primary_model"] == "gemini/gemini-3.8-flash"
    assert cfg.MODEL_PROFILES["gemini_pro"]["backup_model"] == "gpt-4.1-mini"
    assert cfg.MODEL_PROFILES["gpt41_pro"]["primary_model"] == "gpt-4.1"
    assert cfg.MODEL_PROFILES["gpt41_pro"]["backup_model"] == "gpt-4.1-mini"
    assert cfg.MODEL_PROFILES["gpt41_mini_fast"]["primary_model"] == "gpt-4.1-mini"
    assert cfg.MODEL_PROFILES["gpt41_mini_fast"]["backup_model"] == "gemini/gemini-3.5-flash-lite"
    for key, prof in cfg.MODEL_PROFILES.items():
        if key != "gpt41_mini_fast":
            assert prof["backup_model"] == "gpt-4.1-mini", f"{key} must use gpt-4.1-mini rescue"


def _valid_quiz_json(letter: str = "B", text: str = "Venus") -> str:
    return json.dumps(
        {
            "question": "Planet terpanas?",
            "options": {"A": "Merkurius", "B": "Venus", "C": "Mars", "D": "Jupiter"},
            "domain": "SCIENCE_TECH",
            "reasoning": "Venus paling panas.",
            "confidence_tier": "VERIFIED_FACT",
            "letter": letter,
            "text": text,
        }
    )


def test_hold_for_primary_returns_primary_when_it_beats_cutoff(monkeypatch) -> None:
    reset_model_caps()
    from quiz_assistant import config as cfg

    fake_openai = MagicMock()
    fresh_openai = MagicMock()

    def _primary_before_cutoff(**kwargs):
        time.sleep(0.55)  # finishes after rescue (0.2s) but before primary_cutoff (1.65s)
        return _make_fake_response(_valid_quiz_json("A", "Merkurius"))

    fake_openai.chat.completions.create.side_effect = _primary_before_cutoff
    fresh_openai.chat.completions.create.return_value = _make_fake_response(_valid_quiz_json("B", "Venus"))

    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    monkeypatch.setattr(client, "_build_fresh_openai", lambda read_timeout: (fresh_openai, MagicMock()))
    solver = QuizSolver(client=client)

    prof = cfg.MODEL_PROFILES["gemini_pro"]
    orig_deadline = prof["hard_deadline_sec"]
    prof["hedge_after_sec"] = 0.2
    prof["hard_deadline_sec"] = 2.0  # primary_cutoff = 1.65s
    try:
        body, status = solver.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="gemini_pro",
            search_mode="auto",
            bypass_cache=True,
        )
        assert status == 200
        assert body["decision"] == "PRIMARY"
        assert body["letter"] == "A"
        assert body["hedge_launched"] is True
        # Rescue ran with gpt-4.1-mini in Fast-Rescue Mode (no reasoning_effort, no thinking, no tools)
        kw = fresh_openai.chat.completions.create.call_args.kwargs
        assert kw["model"] == "gpt-4.1-mini"
        assert "reasoning_effort" not in kw
        assert "extra_body" not in kw
        assert kw["max_tokens"] == 512
        assert kw["stream"] is True
        assert kw["response_format"] == {"type": "json_object"}
        assert "tools" not in kw
        assert get_model_state_snapshot(BACKUP_MODEL)["hedges_to"] == 1
    finally:
        prof.pop("hedge_after_sec", None)
        prof["hard_deadline_sec"] = orig_deadline
        client.close()
        reset_model_caps()


def test_hold_for_primary_returns_rescue_when_primary_stalls_past_cutoff(monkeypatch) -> None:
    reset_model_caps()
    from quiz_assistant import config as cfg

    fake_openai = MagicMock()
    fresh_openai = MagicMock()

    def _stalled_primary(**kwargs):
        time.sleep(2.5)  # exceeds primary_cutoff (1.65s)
        return _make_fake_response(_valid_quiz_json("A", "Merkurius"))

    fake_openai.chat.completions.create.side_effect = _stalled_primary
    # Case 1: HEDGE-RESCUE with VERIFIED_FACT -> confidence <= 78% and needs_check=False
    fresh_openai.chat.completions.create.return_value = _make_fake_response(_valid_quiz_json("B", "Venus"))

    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    monkeypatch.setattr(client, "_build_fresh_openai", lambda read_timeout: (fresh_openai, MagicMock()))
    solver = QuizSolver(client=client)

    prof = cfg.MODEL_PROFILES["gemini_pro"]
    orig_deadline = prof["hard_deadline_sec"]
    prof["hedge_after_sec"] = 0.2
    prof["hard_deadline_sec"] = 2.0  # primary_cutoff = 1.65s
    try:
        t0 = time.time()
        body, status = solver.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="gemini_pro",
            bypass_cache=True,
        )
        elapsed = time.time() - t0
        assert status == 200
        assert body["decision"] == "HEDGE-RESCUE"
        assert body["model"] == BACKUP_MODEL
        assert body["letter"] == "B"
        assert body["hedge_launched"] is True
        assert body["confidence_pct"] <= 78
        assert body["needs_check"] is False  # VERIFIED_FACT on fast-rescue
        assert "Hedge-Rescue" in body["confidence_detail"]
        assert 1.5 <= elapsed < 2.2

        # Case 2: HEDGE-RESCUE with confidence_tier != VERIFIED_FACT -> needs_check=True
        fresh_openai.chat.completions.create.return_value = _make_fake_response(
            json.dumps(
                {
                    "question": "Planet terpanas?",
                    "options": {"A": "Merkurius", "B": "Venus", "C": "Mars", "D": "Jupiter"},
                    "domain": "SCIENCE_TECH",
                    "reasoning": "Deduksi logika.",
                    "confidence_tier": "HIGH_LOGIC",
                    "letter": "B",
                    "text": "Venus",
                }
            )
        )
        body2, status2 = solver.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="gemini_pro",
            bypass_cache=True,
        )
        assert status2 == 200
        assert body2["decision"] == "HEDGE-RESCUE"
        assert body2["confidence_pct"] <= 78
        assert body2["needs_check"] is True
    finally:
        prof.pop("hedge_after_sec", None)
        prof["hard_deadline_sec"] = orig_deadline
        client.close()
        reset_model_caps()


def test_hedge_launches_during_web_search_and_rescues_late_tool_call(monkeypatch) -> None:
    reset_model_caps()
    from quiz_assistant import config as cfg
    from quiz_assistant import sumopod_client as sc

    tool_calls = [
        SimpleNamespace(
            id="call_x",
            type="function",
            function=SimpleNamespace(name="web_search", arguments='{"query": "planet terpanas"}'),
        )
    ]
    resp1 = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="", reasoning_content="r", tool_calls=tool_calls), finish_reason="tool_calls")],
        usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5, completion_tokens_details=None),
    )

    fake_openai = MagicMock()
    fresh_openai = MagicMock()

    # Primary hits Turn 1 -> enters web_search (which sleeps past hedge_after_sec) -> Turn 2 raises TimeoutError
    def _create(**kwargs):
        if "tools" in kwargs:
            return resp1
        raise openai.APITimeoutError(request=httpx.Request("POST", "https://ai.sumopod.com/v1/chat/completions"))

    fake_openai.chat.completions.create.side_effect = _create
    fresh_openai.chat.completions.create.return_value = _make_fake_response(_valid_quiz_json("B", "Venus"))

    def _slow_search(**kw):
        time.sleep(0.4)  # passes hedge_after_sec while progress.phase == "search"
        return {"ok": True, "provider": "wiki-id", "results": [], "summary": "1. [Wiki-ID] Venus", "elapsed_ms": 400}

    monkeypatch.setattr(sc, "run_web_search", _slow_search)
    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    monkeypatch.setattr(client, "_build_fresh_openai", lambda read_timeout: (fresh_openai, MagicMock()))
    solver = QuizSolver(client=client)

    prof = cfg.MODEL_PROFILES["gemini_pro"]
    orig_deadline = prof["hard_deadline_sec"]
    prof["hedge_after_sec"] = 0.15
    prof["hard_deadline_sec"] = 2.6
    try:
        # Case A: hedge launches EVEN DURING web_search and rescues Turn 2 failure
        body, status = solver.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="gemini_pro",
            search_mode="auto",
            bypass_cache=True,
        )
        assert status == 200
        assert body["decision"] == "HEDGE-RESCUE"
        assert body["letter"] == "B"
        assert body["hedge_launched"] is True

        # Case B: late tool call (rem < 2.2s raises TimeoutError inside complete_quiz) -> rescued cleanly, no HTTP 500
        def _late_t1(**kwargs):
            time.sleep(0.55)  # remaining < 2.2s on 2.6s deadline -> late tool-call TimeoutError
            return resp1

        fake_openai.chat.completions.create.side_effect = _late_t1
        body2, status2 = solver.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="gemini_pro",
            search_mode="auto",
            bypass_cache=True,
        )
        assert status2 == 200
        assert body2["decision"] == "HEDGE-RESCUE"
        assert body2["letter"] == "B"
    finally:
        prof.pop("hedge_after_sec", None)
        prof["hard_deadline_sec"] = orig_deadline
        client.close()
        reset_model_caps()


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
    from quiz_assistant import solver as solver_mod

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
    solver = QuizSolver(client=client)
    try:
        body, status = solver.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="gemini_pro",
            search_mode="auto",
            bypass_cache=True,
        )
        assert status == 200
        assert body["decision"] == "PRIMARY+WEB"
        assert body["search_used"] is True
        assert body["letter"] == "B"
        assert len(seen_kw) == 1  # Strictly 1 LLM turn (no extra tool loop!)
        assert "tools" not in seen_kw[0]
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
            profile=get_profile("gemini_pro"),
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

    prof = cfg.MODEL_PROFILES["gemini_pro"]
    orig_dl = prof["hard_deadline_sec"]
    prof["hard_deadline_sec"] = 0.75
    prof["hedge_after_sec"] = 0.25
    try:
        body, status = solver2.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="gemini_pro",
            search_mode="off",
            bypass_cache=True,
        )
        assert status == 200
        assert body["decision"] == "STREAM-PARTIAL"
        assert body["letter"] == "B"
        assert body["confidence_pct"] <= 55
        assert body["needs_check"] is True
        assert body["reasoning"] == "Waktu hampir habis — ragu, wajib cek layar!"
    finally:
        prof.pop("hedge_after_sec", None)
        prof["hard_deadline_sec"] = orig_dl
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
        {"no": "B01", "label": "x", "crop": "FULL", "exp": "B", "got": "B", "ok": True, "dec": "HEDGE-TENCENT", "conf": 90,
         "think": 0, "search_used": False, "hedged": True, "sec": 5.1, "ans": "B. Venus", "ai_reason": "", "gt_reason": ""},
        {"no": "B02", "label": "y", "crop": "FULL", "exp": "C", "got": "C", "ok": True, "dec": "PRIMARY", "conf": 90,
         "think": 0, "search_used": False, "hedged": True, "sec": 5.0, "ans": "C. X", "ai_reason": "", "gt_reason": ""},
    ]
    summary = print_benchmark_table("TEST", rows)
    out = capsys.readouterr().out
    assert summary["hedges"] == 2 and summary["hedge_wins"] == 1 and summary["failovers"] == 0
    assert "Hedge = 2 (menang 1)" in out


def test_multiline_ocr_quote_extraction_and_probe_finalists() -> None:
    from quiz_assistant.ocr_guard import extract_presearch_queries, extract_quoted_spans, should_presearch
    import importlib.util
    from pathlib import Path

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
    assert gen_q == "Kukira kita akan bersama, begitu banyak yang sama"
    assert lrc_q == "Kukira kita akan bersama, begitu banyak yang sama"
    assert "Pamungkas" not in gen_q

    probe_path = Path(__file__).resolve().parents[1] / "scripts" / "probe_models.py"
    spec = importlib.util.spec_from_file_location("probe_models", probe_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    assert mod.CANDIDATE_MODELS == (
        "gpt-4.1-mini",
        "gpt-4.1",
        "gemini/gemini-3.8-flash",
        "gpt-6-luna",
    )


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
