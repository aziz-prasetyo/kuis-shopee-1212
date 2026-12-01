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
        # 1st 503 -> immediate failover to rescue BACKUP_MODEL on fresh socket (single-model gemini_pro profile)
        body1, status1 = solver.solve_card_image(
            img_bytes=img_bytes,
            source="manual",
            profile_key="gemini_pro",
            bypass_cache=True,
        )
        assert status1 == 200
        assert body1["model"] == BACKUP_MODEL
        assert body1["decision"] == "FAILOVER-GPT-4.1-MINI"
        assert body1["failover_used"] is True
        assert fresh_openai.chat.completions.create.call_count == 1
        assert fresh_openai.chat.completions.create.call_args.kwargs["model"] == BACKUP_MODEL

        # 2nd 503 -> trips 90s circuit breaker on primary
        body2, status2 = solver.solve_card_image(
            img_bytes=img_bytes,
            source="manual",
            profile_key="gemini_pro",
            bypass_cache=True,
        )
        assert status2 == 200
        assert body2["decision"] == "FAILOVER-GPT-4.1-MINI"
        in_cd, rem = is_model_in_cooldown(PRIMARY_MODEL)
        assert in_cd is True
        assert rem > 60.0

        # 3rd call -> skips primary altogether and routes directly to BACKUP_MODEL
        fake_openai.chat.completions.create.reset_mock()
        fake_openai.chat.completions.create.side_effect = None
        fake_openai.chat.completions.create.return_value = _make_fake_response(valid_json)

        body3, status3 = solver.solve_card_image(
            img_bytes=img_bytes,
            source="manual",
            profile_key="gemini_pro",
            bypass_cache=True,
        )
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


def test_profile_aliases_and_locked_production_defaults() -> None:
    from quiz_assistant import config as cfg

    assert list(cfg.MODEL_PROFILES.keys()) == [
        "eco_smart",
        "pay_to_win",
        "smart_dual",
        "gemini_pro",
        "gpt41_mini_fast",
        "gpt41_pro",
        "gpt6_fast",
        "haiku_balanced",
        "gemini_lite",
        "deepseek_legacy",
    ]
    assert cfg.DEFAULT_PROFILE == "eco_smart"
    assert cfg.DEFAULT_SEARCH_MODE == "off"
    assert cfg.HEDGE_TRIGGER_SEC == 3.5
    assert cfg.HEDGE_RESCUE_MAX_TOKENS == 512
    assert cfg.PRIMARY_HOLD_BUFFER_SEC == 0.35
    assert cfg.ENSEMBLE_CUTOFF_SEC == 6.8
    assert cfg.DEEP_CUTOFF_SEC == 6.5
    assert cfg.HARD_DEADLINE_SEC == 7.4
    assert cfg.PAY_TO_WIN_HARD_DEADLINE_SEC == 7.7
    assert cfg.resolve_profile_key("auto_low_search") == "smart_dual"
    assert cfg.resolve_profile_key("deepseek_primary") == "deepseek_legacy"

    eco = cfg.MODEL_PROFILES["eco_smart"]
    assert eco["routing"] == "eco_smart"
    assert eco["payload_preference"] == "text_first"
    assert eco["primary_model"] == "gemini/gemini-3-flash-preview"
    assert eco["verifier_model"] == "hy4"
    assert eco["fast_hedge_model"] == "deepseek-v4.1-flash:auto"
    assert eco["vision_fallback_model"] == "gemini/gemini-3-flash-preview"
    assert eco["hedge_trigger_sec"] == 2.8
    assert eco["verify_min_remaining_sec"] == 3.0
    assert eco["dual_cutoff_sec"] == 5.8
    assert eco["hard_deadline_sec"] == 7.2

    p2w = cfg.MODEL_PROFILES["pay_to_win"]
    assert p2w["label"] == "Pay-to-Win Tri-Ensemble (Gemini 4 Argon + 3.5 Flash + GPT-4o)"
    assert p2w["routing"] == "tri_ensemble"
    assert p2w["primary_model"] == "gemini/gemini-4-argon"
    assert p2w["backup_model"] == "gpt-4o"
    assert [m["model_id"] for m in p2w["ensemble_models"]] == [
        "gemini/gemini-4-argon",
        "gemini/gemini-3.5-flash",
        "gpt-4o",
    ]
    assert [m["label"] for m in p2w["ensemble_models"]] == [
        "G4-Argon",
        "G3.5-Flash",
        "GPT-4o",
    ]
    assert [m["code"] for m in p2w["ensemble_models"]] == ["G4", "G3.5", "4o"]
    assert [m["reasoning_effort"] for m in p2w["ensemble_models"]] == ["low", "low", None]
    assert [m["max_tokens"] for m in p2w["ensemble_models"]] == [1024, 768, 320]
    assert p2w["ensemble_provider_priority"] == ["google", "openai", "anthropic"]
    assert p2w["ensemble_cutoff_sec"] == 6.8
    assert p2w["hard_deadline_sec"] == 7.7
    assert p2w["read_timeout_sec"] == 7.5

    assert cfg.MODEL_PROFILES["smart_dual"]["primary_model"] == "gpt-4.1-mini"
    assert cfg.MODEL_PROFILES["smart_dual"]["deep_model"] == "gemini/gemini-3.8-flash"
    assert cfg.MODEL_PROFILES["smart_dual"]["fast_hedge_model"] == "gemini/gemini-3.5-flash-lite"
    assert cfg.MODEL_PROFILES["smart_dual"]["deep_cutoff_sec"] == 6.5
    assert cfg.MODEL_PROFILES["smart_dual"]["escalate_min_remaining_sec"] == 4.0
    assert cfg.MODEL_PROFILES["gemini_pro"]["primary_model"] == "gemini/gemini-3.8-flash"
    assert cfg.MODEL_PROFILES["gemini_pro"]["backup_model"] == "gpt-4.1-mini"
    assert cfg.MODEL_PROFILES["gpt41_pro"]["primary_model"] == "gpt-4.1"
    assert cfg.MODEL_PROFILES["gpt41_pro"]["backup_model"] == "gpt-4.1-mini"
    assert cfg.MODEL_PROFILES["gpt41_mini_fast"]["primary_model"] == "gpt-4.1-mini"
    assert cfg.MODEL_PROFILES["gpt41_mini_fast"]["backup_model"] == "gemini/gemini-3.5-flash-lite"
    for key, prof in cfg.MODEL_PROFILES.items():
        if key not in ("eco_smart", "pay_to_win", "smart_dual", "gpt41_mini_fast"):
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


def test_reason_first_schema_and_partial_extraction() -> None:
    from quiz_assistant.prompts import QUIZ_JSON_SCHEMA, USER_VISION_PROMPT
    from quiz_assistant.sumopod_client import extract_partial_stream_answer

    assert list(QUIZ_JSON_SCHEMA["properties"].keys()) == [
        "reasoning",
        "letter",
        "text",
        "confidence_tier",
        "domain",
    ]
    assert QUIZ_JSON_SCHEMA["required"] == [
        "reasoning",
        "letter",
        "text",
        "confidence_tier",
        "domain",
    ]
    assert "question" not in QUIZ_JSON_SCHEMA["properties"]
    assert "options" not in QUIZ_JSON_SCHEMA["properties"]
    sys_p = build_system_prompt(search_mode="off", json_mode=True, ocr_text_mode=False)
    assert "reason-first" in sys_p.lower()
    assert "anti-hallucination" in sys_p.lower()
    assert "tidak yakin / perlu cek layar" in sys_p.lower()
    assert "reason-first" in USER_VISION_PROMPT.lower()
    assert "tanpa menyalin ulang" in USER_VISION_PROMPT.lower()

    # Partial stream 1: cut after "letter" + "text"
    partial = extract_partial_stream_answer('{"reasoning": "Canberra ibu kota.", "letter": "C", "text": "Canberr', "")
    assert partial is not None
    assert partial["letter"] == "C"
    assert partial["text"] == "Canberr"
    assert partial["confidence_tier"] == "LOW_GUESS"
    assert partial["reasoning"] == "Waktu hampir habis — ragu, wajib cek layar!"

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

    # 2. Pop-culture, cipher, Indonesian KBBI/language-precision & local-trivia keywords -> risky
    for sample, expected_kw in (
        ("Siapa penyanyi lagu tersebut?", "penyanyi"),
        ("Terjemahkan sandi berikut ini", "terjemahkan"),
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


def test_smart_dual_path_a_fast_solo_escalate_and_hedge(monkeypatch) -> None:
    from quiz_assistant import config as cfg
    from quiz_assistant import solver as solver_mod

    reset_model_caps()
    std_ocr = "Apa ibu kota resmi Australia?\nA. Sydney\nB. Melbourne\nC. Canberra\nD. Perth"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(std_ocr), False, False, 15, std_ocr))

    fake_openai = MagicMock()
    fresh_openai = MagicMock()
    seen_models: list[str] = []

    def _fast_only(**kwargs):
        seen_models.append(kwargs["model"])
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

    fake_openai.chat.completions.create.side_effect = _fast_only
    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    monkeypatch.setattr(client, "_build_fresh_openai", lambda read_timeout: (fresh_openai, MagicMock()))
    solver = QuizSolver(client=client)
    try:
        # Case 1a: Path A Fast-Solo -> VERIFIED_FACT + non-ARTS_POP_CULTURE -> returns in 1 call (Conf 94%)
        body, status = solver.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="smart_dual",
            bypass_cache=True,
        )
        assert status == 200
        assert body["decision"] == "PRIMARY-FAST"
        assert body["letter"] == "C"
        assert body["confidence_pct"] == 94
        assert body["is_risky"] is False
        assert body["question"] == "Apa ibu kota resmi Australia?"
        assert seen_models == ["gpt-4.1-mini"]
        assert fresh_openai.chat.completions.create.call_count == 0

        # Case 1b: Path A Fast-Solo -> HIGH_LOGIC + non-ARTS_POP_CULTURE -> ALSO returns immediately (Conf 89%, 0 escalation!)
        seen_models.clear()
        fake_openai.chat.completions.create.side_effect = lambda **kw: (
            seen_models.append(kw["model"])
            or _make_fake_response(
                json.dumps(
                    {
                        "reasoning": "200rb - 50% = 100rb, lalu - 20% = 80rb.",
                        "letter": "C",
                        "text": "Rp80.000",
                        "confidence_tier": "HIGH_LOGIC",
                        "domain": "LOGIC_NUMERICAL_REASONING",
                    }
                )
            )
        )
        body_hl, status_hl = solver.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="smart_dual",
            bypass_cache=True,
        )
        assert status_hl == 200
        assert body_hl["decision"] == "PRIMARY-FAST"
        assert body_hl["confidence_pct"] == 89
        assert seen_models == ["gpt-4.1-mini"]
        assert fresh_openai.chat.completions.create.call_count == 0

        # Case 2: Path A escalates on MODERATE_UNCERTAIN (or ARTS_POP_CULTURE) when >= 4.0s remain -> DUAL-CONSENSUS (99%)
        fake_openai.chat.completions.create.side_effect = lambda **kw: _make_fake_response(
            json.dumps(
                {
                    "reasoning": "Tidak yakin / perlu cek layar.",
                    "letter": "C",
                    "text": "Canberra",
                    "confidence_tier": "MODERATE_UNCERTAIN",
                    "domain": "GEOGRAPHY_HISTORY_CULTURE",
                }
            )
        )
        fresh_openai.chat.completions.create.return_value = _make_fake_response(
            json.dumps(
                {
                    "reasoning": "Canberra ibu kota Australia.",
                    "letter": "C",
                    "text": "Canberra",
                    "confidence_tier": "VERIFIED_FACT",
                    "domain": "GEOGRAPHY_HISTORY_CULTURE",
                }
            )
        )
        body2, status2 = solver.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="smart_dual",
            bypass_cache=True,
        )
        assert status2 == 200
        assert body2["decision"] == "DUAL-CONSENSUS"
        assert body2["confidence_pct"] == 99
        assert body2["needs_check"] is False
        assert fresh_openai.chat.completions.create.call_args.kwargs["model"] == "gemini/gemini-3.8-flash"

        # Case 3: Path A fast stall past fast_hedge_after_sec -> launches gemini/gemini-3.5-flash-lite
        prof = cfg.MODEL_PROFILES["smart_dual"]
        orig_ha = prof["fast_hedge_after_sec"]
        orig_dl = prof["hard_deadline_sec"]
        prof["fast_hedge_after_sec"] = 0.15
        prof["hard_deadline_sec"] = 1.6

        def _stall_fast(**kw):
            time.sleep(2.2)
            return _make_fake_response('{"reasoning":"Sydney.","letter":"A","text":"Sydney","confidence_tier":"VERIFIED_FACT"}')

        fake_openai.chat.completions.create.side_effect = _stall_fast
        fresh_openai.chat.completions.create.return_value = _make_fake_response(
            '{"reasoning":"Canberra.","letter":"C","text":"Canberra","confidence_tier":"VERIFIED_FACT","domain":"GEOGRAPHY_HISTORY_CULTURE"}'
        )
        try:
            body3, status3 = solver.solve_card_image(
                img_bytes=_make_dummy_jpeg_bytes(),
                source="manual",
                profile_key="smart_dual",
                bypass_cache=True,
            )
            assert status3 == 200
            assert body3["decision"] == "HEDGE-RESCUE"
            assert body3["model"] == "gemini/gemini-3.5-flash-lite"
            assert body3["hedge_launched"] is True
        finally:
            prof["fast_hedge_after_sec"] = orig_ha
            prof["hard_deadline_sec"] = orig_dl
    finally:
        client.close()
        reset_model_caps()


def test_smart_dual_path_b_concurrent_disagree_partial_and_risky_rescue_cap(monkeypatch) -> None:
    from quiz_assistant import config as cfg
    from quiz_assistant import solver as solver_mod

    reset_model_caps()
    risky_ocr = 'Potongan lirik "Kukira kita akan bersama, begitu banyak yang sama"\nA. Pamungkas\nB. Tulus\nC. Hindia\nD. Nadin Amizah'
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(risky_ocr), False, False, 15, risky_ocr))

    fake_openai = MagicMock()
    fresh_openai = MagicMock()
    client = SumoPodClient(api_key="sk-test", openai_client=fake_openai)
    monkeypatch.setattr(client, "_build_fresh_openai", lambda read_timeout: (fresh_openai, MagicMock()))
    solver = QuizSolver(client=client)

    try:
        # Case 1: Disagreement -> prefers gemini/gemini-3.8-flash (PRIMARY-DEEP, Conf 94%)
        fake_openai.chat.completions.create.return_value = _make_fake_response(
            '{"letter":"A","text":"Pamungkas","confidence_tier":"VERIFIED_FACT","domain":"ARTS_POP_CULTURE","reasoning":"Lagu terkenal."}'
        )

        def _deep_tulus(**kwargs):
            time.sleep(0.15)
            return _make_fake_response(
                '{"letter":"B","text":"Tulus","confidence_tier":"VERIFIED_FACT","domain":"ARTS_POP_CULTURE","reasoning":"Hati-Hati di Jalan oleh Tulus."}'
            )

        fresh_openai.chat.completions.create.side_effect = _deep_tulus
        body1, status1 = solver.solve_card_image(
            img_bytes=_make_dummy_jpeg_bytes(),
            source="manual",
            profile_key="smart_dual",
            bypass_cache=True,
        )
        assert status1 == 200
        assert body1["decision"] == "PRIMARY-DEEP"
        assert body1["letter"] == "B"
        assert body1["is_risky"] is True
        assert body1["confidence_pct"] == 94

        # Case 2: At deep_cutoff, 3.8-flash hasn't finished JSON yet BUT already streamed "letter" -> STREAM-PARTIAL-DEEP <= 65%
        prof = cfg.MODEL_PROFILES["smart_dual"]
        orig_dl = prof["hard_deadline_sec"]
        prof["hard_deadline_sec"] = 1.15  # deep_cutoff = 0.80s

        def _deep_partial_stream(**kwargs):
            def _gen():
                yield SimpleNamespace(
                    choices=[SimpleNamespace(delta=SimpleNamespace(content='{"letter": "B", "text": "Tulu', reasoning_content=""), finish_reason=None)],
                    usage=None,
                )
                time.sleep(1.2)
            return _gen()

        fresh_openai.chat.completions.create.side_effect = _deep_partial_stream
        try:
            body2, status2 = solver.solve_card_image(
                img_bytes=_make_dummy_jpeg_bytes(),
                source="manual",
                profile_key="smart_dual",
                bypass_cache=True,
            )
            assert status2 == 200
            assert body2["decision"] == "STREAM-PARTIAL-DEEP"
            assert body2["model"] == "gemini/gemini-3.8-flash"
            assert body2["letter"] == "B"
            assert body2["confidence_pct"] <= 65
            assert body2["needs_check"] is True

            # Case 3: 3.8-flash streams 0 bytes before deep_cutoff -> FAST-RESCUE capped <= 58% + needs_check=True
            orig_dc = prof["deep_cutoff_sec"]
            prof["deep_cutoff_sec"] = 0.65
            prof["hard_deadline_sec"] = 2.0

            def _deep_silent(**kwargs):
                time.sleep(1.5)
                return _make_fake_response('{"reasoning":"Tulus.","letter":"B","text":"Tulus","confidence_tier":"VERIFIED_FACT"}')

            fresh_openai.chat.completions.create.side_effect = _deep_silent
            try:
                t_c3 = time.time()
                body3, status3 = solver.solve_card_image(
                    img_bytes=_make_dummy_jpeg_bytes(),
                    source="manual",
                    profile_key="smart_dual",
                    bypass_cache=True,
                )
                dt_c3 = time.time() - t_c3
                assert status3 == 200
                assert body3["decision"] == "FAST-RESCUE"
                assert body3["model"] == "gpt-4.1-mini"
                assert body3["letter"] == "A"
                assert body3["confidence_pct"] <= 58
                assert body3["needs_check"] is True
                assert 0.55 <= dt_c3 < 1.3  # deep_cutoff_sec (0.65s) cut over well before hard_deadline (2.0s)
            finally:
                prof["deep_cutoff_sec"] = orig_dc
        finally:
            prof["hard_deadline_sec"] = orig_dl
    finally:
        client.close()
        reset_model_caps()


def test_colab_run_git_safe_token_redaction() -> None:
    import ast
    from pathlib import Path

    nb_path = Path(__file__).resolve().parents[1] / "notebooks" / "colab_runner.ipynb"
    nb = json.loads(nb_path.read_text(encoding="utf-8"))
    assert nb["nbformat"] == 4
    assert len(nb["cells"]) == 3
    for cell in nb["cells"]:
        ast.parse("".join(cell["source"]))

    cell1_src = "".join(nb["cells"][0]["source"])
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


def test_benchmark_summary_reports_smart_dual_routes(capsys) -> None:
    from quiz_assistant.benchmark import print_benchmark_table

    rows = [
        {"no": "B01", "label": "x", "crop": "FULL", "exp": "B", "got": "B", "ok": True, "dec": "DUAL-CONSENSUS", "conf": 99,
         "is_risky": True, "risk_reason": "quoted-text", "think": 100, "search_used": False, "hedged": False, "sec": 4.2, "ans": "B. Tulus", "ai_reason": "", "gt_reason": ""},
        {"no": "B02", "label": "y", "crop": "FULL", "exp": "C", "got": "C", "ok": True, "dec": "PRIMARY-FAST", "conf": 94,
         "is_risky": False, "risk_reason": "standard", "think": 0, "search_used": False, "hedged": False, "sec": 1.8, "ans": "C. Canberra", "ai_reason": "", "gt_reason": ""},
    ]
    summary = print_benchmark_table("TEST-DUAL", rows)
    out = capsys.readouterr().out
    assert summary["dual_consensus"] == 1
    assert summary["fast_solo"] == 1
    assert "Fast-Solo = 1 | Dual-Consensus = 1" in out
    assert "[RISK:quoted-text]" in out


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
    from quiz_assistant import solver as solver_mod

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
        if mid == "gpt-4o":
            time.sleep(0.03)
            return _make_fake_response(
                '{"reasoning": "Lagu Tulus.", "letter": "B", "text": "Tulus", "confidence_tier": "VERIFIED_FACT", "domain": "ARTS_POP_CULTURE"}'
            )
        if mid == "gemini/gemini-3.5-flash":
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
        assert body["confidence_pct"] == 99
        assert body["needs_check"] is False
        # Higher-authority completed model (gemini/gemini-3.5-flash) preferred over gpt-4o
        assert body["model"] == "gemini/gemini-3.5-flash"
        assert "Hati-Hati di Jalan" in body["reasoning"]
        assert body["votes"] == {"G4": "-", "G3.5": "B", "4o": "B"}
        assert body["votes_str"] == "G4:- G3.5:B 4o:B"
        assert dt < 1.2
        assert closed_flag.wait(timeout=0.5)
    finally:
        closed_flag.set()
        client.close()
        reset_model_caps()


def test_tri_ensemble_tie_breaker_majority(monkeypatch) -> None:
    from quiz_assistant import solver as solver_mod

    reset_model_caps()
    ocr_txt = "Kata baku KBBI?\nA. Apotik\nB. Antri\nC. Apotek\nD. Analisa"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(ocr_txt), False, False, 10, ocr_txt))

    def _side_effect(**kwargs):
        mid = kwargs["model"]
        if mid == "gpt-4o":
            time.sleep(0.02)
            return _make_fake_response(
                '{"reasoning": "Apotik.", "letter": "A", "text": "Apotik", "confidence_tier": "VERIFIED_FACT", "domain": "LANGUAGE_COMMUNICATION"}'
            )
        if mid == "gemini/gemini-3.5-flash":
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
        assert body["model"] == "gemini/gemini-4-argon"
        assert body["confidence_pct"] == 94
        assert body["needs_check"] is False
        assert body["votes_str"] == "G4:C G3.5:C 4o:A"
    finally:
        client.close()
        reset_model_caps()


def test_tri_ensemble_weighted_disagreement_and_single_fallback(monkeypatch) -> None:
    from quiz_assistant import config as cfg
    from quiz_assistant import solver as solver_mod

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
        # Case 1a: 1-1-1 disagreement -> strict authority picks G4-Argon even if G3.5-Flash & GPT-4o claim VERIFIED_FACT
        def _three_way(**kwargs):
            mid = kwargs["model"]
            if mid == "gemini/gemini-4-argon":
                return _make_fake_response('{"reasoning": "Dua.", "letter": "B", "text": "Dua", "confidence_tier": "HIGH_LOGIC"}')
            if mid == "gemini/gemini-3.5-flash":
                return _make_fake_response('{"reasoning": "Satu.", "letter": "A", "text": "Satu", "confidence_tier": "VERIFIED_FACT"}')
            return _make_fake_response('{"reasoning": "Tiga.", "letter": "C", "text": "Tiga", "confidence_tier": "VERIFIED_FACT"}')

        fake_openai.chat.completions.create.side_effect = _three_way
        b1, s1 = solver.solve_card_image(img_bytes=_make_dummy_jpeg_bytes(), source="manual", profile_key="pay_to_win", bypass_cache=True)
        assert s1 == 200
        assert b1["decision"] == "TRI-WEIGHTED"
        assert b1["model"] == "gemini/gemini-4-argon"
        assert b1["letter"] == "B"
        assert b1["confidence_pct"] <= 72
        assert b1["needs_check"] is True
        assert b1["votes_str"] == "G4:B G3.5:A 4o:C"

        # Case 1b: 1-1 disagreement at cutoff (G4-Argon stalls) -> strict authority picks G3.5-Flash over GPT-4o
        prof["ensemble_cutoff_sec"] = 0.25
        prof["hard_deadline_sec"] = 1.2

        def _two_way_disagree(**kwargs):
            mid = kwargs["model"]
            if mid == "gemini/gemini-4-argon":
                time.sleep(1.5)
                return _make_fake_response('{"reasoning": "Dua.", "letter": "B", "text": "Dua", "confidence_tier": "VERIFIED_FACT"}')
            if mid == "gemini/gemini-3.5-flash":
                return _make_fake_response('{"reasoning": "Satu.", "letter": "A", "text": "Satu", "confidence_tier": "HIGH_LOGIC"}')
            return _make_fake_response('{"reasoning": "Tiga.", "letter": "C", "text": "Tiga", "confidence_tier": "VERIFIED_FACT"}')

        fake_openai.chat.completions.create.side_effect = _two_way_disagree
        b1b, s1b = solver.solve_card_image(img_bytes=_make_dummy_jpeg_bytes(), source="manual", profile_key="pay_to_win", bypass_cache=True)
        assert s1b == 200
        assert b1b["decision"] == "TRI-WEIGHTED"
        assert b1b["model"] == "gemini/gemini-3.5-flash"
        assert b1b["letter"] == "A"
        assert b1b["confidence_pct"] <= 72
        assert b1b["needs_check"] is True
        assert b1b["votes_str"] == "G4:- G3.5:A 4o:C"
        prof["ensemble_cutoff_sec"] = orig_cutoff
        prof["hard_deadline_sec"] = orig_dl

        # Case 2: Only 1 model finishes (G3.5-Flash VERIFIED_FACT), other 2 error -> TRI-SINGLE <= 85%, needs_check=False
        def _single_flash(**kwargs):
            mid = kwargs["model"]
            if mid == "gemini/gemini-3.5-flash":
                return _make_fake_response('{"reasoning": "Pasti Satu.", "letter": "A", "text": "Satu", "confidence_tier": "VERIFIED_FACT"}')
            raise _make_status_error(503, "busy")

        fake_openai.chat.completions.create.side_effect = _single_flash
        b2, s2 = solver.solve_card_image(img_bytes=_make_dummy_jpeg_bytes(), source="manual", profile_key="pay_to_win", bypass_cache=True)
        assert s2 == 200
        assert b2["decision"] == "TRI-SINGLE"
        assert b2["letter"] == "A"
        assert b2["confidence_pct"] <= 85
        assert b2["needs_check"] is False
        assert b2["votes_str"] == "G4:X G3.5:A 4o:X"

        # Case 3: Only 1 model finishes with HIGH_LOGIC (<80%) -> TRI-SINGLE <= 72%, needs_check=True
        fake_openai.chat.completions.create.side_effect = lambda **kw: (
            _make_fake_response('{"reasoning": "Logika Satu.", "letter": "A", "text": "Satu", "confidence_tier": "HIGH_LOGIC"}')
            if kw["model"] == "gemini/gemini-3.5-flash"
            else _make_status_error(503, "busy")
        )
        b3, s3 = solver.solve_card_image(img_bytes=_make_dummy_jpeg_bytes(), source="manual", profile_key="pay_to_win", bypass_cache=True)
        assert s3 == 200
        assert b3["decision"] == "TRI-SINGLE"
        assert b3["confidence_pct"] <= 72
        assert b3["needs_check"] is True
    finally:
        prof["ensemble_cutoff_sec"] = orig_cutoff
        prof["hard_deadline_sec"] = orig_dl
        client.close()
        reset_model_caps()


def test_tri_ensemble_multi_buffer_stream_partial_and_benchmark_summary(monkeypatch, capsys) -> None:
    from quiz_assistant import config as cfg
    from quiz_assistant import solver as solver_mod
    from quiz_assistant.benchmark import print_benchmark_table

    reset_model_caps()
    ocr_txt = "Ibu kota Australia?\nA. Sydney\nB. Melbourne\nC. Canberra\nD. Perth"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(ocr_txt), False, False, 10, ocr_txt))

    def _slow_partial(**kwargs):
        mid = kwargs["model"]

        def _gen():
            if mid == "gemini/gemini-4-argon":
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
        assert body["votes_str"].startswith("G4:C~")
    finally:
        prof["ensemble_cutoff_sec"] = orig_cutoff
        prof["hard_deadline_sec"] = orig_dl
        client.close()
        reset_model_caps()

    rows = [
        {"no": "B01", "label": "Lyric", "crop": "FULL", "exp": "B", "got": "B", "ok": True, "dec": "TRI-CONSENSUS", "conf": 99,
         "votes_str": "G4:B G3.5:B 4o:-", "think": 40, "search_used": False, "hedged": False, "sec": 2.1, "ans": "B. Tulus", "ai_reason": "Tulus.", "gt_reason": "-"},
        {"no": "B05", "label": "KBBI", "crop": "FULL", "exp": "C", "got": "C", "ok": True, "dec": "TRI-MAJORITY", "conf": 94,
         "votes_str": "G4:C G3.5:C 4o:A", "think": 55, "search_used": False, "hedged": False, "sec": 3.4, "ans": "C. Apotek", "ai_reason": "Apotek.", "gt_reason": "-"},
        {"no": "B06", "label": "Split", "crop": "FULL", "exp": "B", "got": "B", "ok": True, "dec": "TRI-WEIGHTED", "conf": 72,
         "votes_str": "G4:B G3.5:A 4o:C", "think": 60, "search_used": False, "hedged": False, "sec": 4.9, "ans": "B. X", "ai_reason": "X.", "gt_reason": "-"},
        {"no": "B07", "label": "Solo", "crop": "FULL", "exp": "B", "got": "B", "ok": True, "dec": "TRI-SINGLE", "conf": 85,
         "votes_str": "G4:B G3.5:X 4o:X", "think": 30, "search_used": False, "hedged": False, "sec": 5.2, "ans": "B. Y", "ai_reason": "Y.", "gt_reason": "-"},
    ]
    capsys.readouterr()
    summary = print_benchmark_table("TEST-TRI", rows)
    out = capsys.readouterr().out
    assert summary["tri_consensus"] == 1
    assert summary["tri_majority"] == 1
    assert summary["tri_weighted"] == 1
    assert summary["tri_single"] == 1
    assert "Tri-Consensus = 1 | Tri-Majority = 1 | Tri-Weighted = 1 | Tri-Single = 1" in out
    assert "G4:B G3.5:B 4o:-" in out
    assert "votes=G4:C G3.5:C 4o:A" in out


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
                "votes_str": f"G4:{ans} G3.5:{ans} 4o:-",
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
    assert "SET A — 2026-11-30 (10 SOAL LIVE)" in out
    assert "LIVE SESSION — 2026-12-01_2012 (1 SOAL)" in out
    assert "LIVE SESSION — 2026-12-02_1212 (1 SOAL)" in out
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
    from quiz_assistant import solver as solver_mod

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

    # 3. Verify TRI-SINGLE returns immediately (<< 6.8s ensemble_cutoff) when 2 other models fail early
    ocr_txt = "Pertanyaan\nA. Satu\nB. Dua\nC. Tiga\nD. Empat"
    monkeypatch.setattr(solver_mod, "run_local_ocr_guard", lambda b: (len(ocr_txt), False, False, 8, ocr_txt))

    fake_openai_s = MagicMock()

    def _two_fail_one_ok(**kwargs):
        mid = kwargs["model"]
        if mid == "gemini/gemini-3.5-flash":
            time.sleep(0.18)
            return _make_fake_response('{"reasoning": "Dua.", "letter": "B", "text": "Dua", "confidence_tier": "VERIFIED_FACT"}')
        time.sleep(0.03)
        raise _make_status_error(400, "invalid request body")

    fake_openai_s.chat.completions.create.side_effect = _two_fail_one_ok
    client_s = SumoPodClient(api_key="sk-test", openai_client=fake_openai_s)
    solver = QuizSolver(client=client_s)
    try:
        assert cfg.MODEL_PROFILES["pay_to_win"]["ensemble_cutoff_sec"] == 6.8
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
        assert body["votes_str"] == "G4:X G3.5:B 4o:X"
        assert elapsed < 1.0  # Did NOT stall until 6.80s ensemble_cutoff!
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
    assert "tidak ada gambar" in capsys.readouterr().out.lower()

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
    cell2_src = "".join(json.loads(nb_path.read_text(encoding="utf-8"))["cells"][1]["source"])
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
                "votes_str": "G4:B G3.5:B 4o:-",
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
    assert "[BENCHMARK] Warmup TLS: WARN (['TO', 'TO', 'TO']) (5001ms) | Saldo SumoPod: N/A" in out
    assert res["set_b"]["total"] == 15


def test_question_has_embedded_graphic_and_text_first_auto_vision_fallback(monkeypatch) -> None:
    from PIL import ImageDraw
    from quiz_assistant import ocr_guard as og
    from quiz_assistant import solver as solver_mod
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
        assert recorded_calls[0]["b64_img"] is None
        assert recorded_calls[0]["text_prompt"].startswith("Soal: Apa nama planet kedua dari Matahari?")

        # Case B: Graphic in question_box -> auto VISION fallback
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
        assert recorded_calls[0]["b64_img"] is not None
        assert recorded_calls[0]["text_prompt"] is None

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


def test_wib_night_window_and_time_aware_model_resolver() -> None:
    from datetime import datetime
    from quiz_assistant.config import (
        WIB_TZ,
        get_model_spec,
        is_sumopod_night_window,
        resolve_time_aware_model,
    )

    # Inside 20:05-07:55 WIB night window
    for h, m in ((20, 5), (23, 59), (0, 30), (7, 55)):
        dt = datetime(2026, 12, 2, h, m, tzinfo=WIB_TZ)
        assert is_sumopod_night_window(dt) is True
        assert resolve_time_aware_model("deepseek-v4.1-flash:auto", dt) == "deepseek-v4.1-flash:night"
        assert resolve_time_aware_model("deepseek-v4-pro:auto", dt) == "deepseek-v4-pro"

    # Outside night window (5-minute safety margin around boundaries + midday peak)
    for h, m in ((7, 56), (12, 12), (20, 4)):
        dt = datetime(2026, 12, 2, h, m, tzinfo=WIB_TZ)
        assert is_sumopod_night_window(dt) is False
        assert resolve_time_aware_model("deepseek-v4.1-flash:auto", dt) == "deepseek-v4.1-flash-1017"
        assert resolve_time_aware_model("deepseek-v4-pro:auto", dt) == "hy4"

    # Unrelated models stay unchanged & specs report vision capability flags accurately
    assert resolve_time_aware_model("hy4") == "hy4"
    assert get_model_spec("hy4")["supports_vision"] is False
    assert get_model_spec("gemini/gemini-3-flash-preview")["supports_vision"] is True


def test_eco_smart_solo_hedge_verify_and_risky_dual_routing(monkeypatch) -> None:
    from quiz_assistant import config as cfg
    from quiz_assistant import ocr_guard as og
    from quiz_assistant import solver as solver_mod
    from quiz_assistant.sumopod_client import SumoPodClient, reset_model_caps

    # Verify new general riddle cues classify as risky
    for cue_q, exp_prefix in (
        ("Apa yang dikatakan atom saat kehilangan elektron?\nA. Aku positif\nB. Aku negatif", "riddle:"),
        ("Ada 5 lilin menyala. Berapa lilin yang tersisa?\nA. 2\nB. 5", "riddle:"),
        ("Bagian pada tumbuhan yang paling rendah hati?\nA. Daun\nB. Akar", "riddle:"),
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
        assert kwargs.get("text_prompt", "").startswith("Soal: ")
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
        assert body["needs_check"] is False
        assert calls_solo == ["gemini/gemini-3-flash-preview"]
    finally:
        client_solo.close()

    # 2. Standard card with primary MODERATE_UNCERTAIN -> escalates to verifier_model -> ECO-VERIFY / ECO-CONSENSUS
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
        assert calls_esc == ["gemini/gemini-3-flash-preview", "hy4"]
        assert body_e["decision"] == "ECO-VERIFY"
        assert body_e["letter"] == "A"  # authority_priority = ["primary", "verifier"]
        assert body_e["confidence_pct"] <= 82
        assert body_e["needs_check"] is True
        assert "hy4:B" in body_e["votes_str"]
    finally:
        client_esc.close()

    # 3. Standard card stalling past hedge_trigger_sec -> fast_hedge_model rescue -> HEDGE-RESCUE
    reset_model_caps()
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "hedge_trigger_sec", 0.05)
    monkeypatch.setitem(cfg.MODEL_PROFILES["eco_smart"], "dual_cutoff_sec", 0.22)
    client_hdg = SumoPodClient(api_key="test-key")
    expected_hedge_id = cfg.resolve_time_aware_model("deepseek-v4.1-flash:auto")
    calls_hdg: list[str] = []

    def _hdg_complete(**kwargs):
        calls_hdg.append(kwargs["model_id"])
        if kwargs["model_id"] == "gemini/gemini-3-flash-preview":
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

    # 4. Risky card -> concurrent Primary + Verifier -> ECO-CONSENSUS (Conf 99%)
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
        assert set(calls_rsk) == {"gemini/gemini-3-flash-preview", "hy4"}
        assert body_r["decision"] == "ECO-CONSENSUS"
        assert body_r["confidence_pct"] == 99
        assert body_r["needs_check"] is False
        assert body_r["letter"] == "B"
    finally:
        client_rsk.close()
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
