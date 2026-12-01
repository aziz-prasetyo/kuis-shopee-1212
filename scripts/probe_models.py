#!/usr/bin/env python3
"""Finalist Multi-Model SumoPod shootout probe (live /v1/models, JSON, Vision B01 raw+presearch, A08)."""

from __future__ import annotations

import argparse
import base64
import sys
import time
from pathlib import Path
from typing import Any

import httpx
from openai import OpenAI
from PIL import Image

ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from quiz_assistant.benchmark import UNSEEN_SET_B, crop_and_encode, render_synthetic_shopee_screen
from quiz_assistant.config import (
    CONNECT_TIMEOUT_SEC,
    SUMOPOD_BASE_URL,
    SUMOPOD_USER_INFO_URL,
    get_model_spec,
    is_colab,
    load_api_key,
)
from quiz_assistant.ocr_guard import (
    extract_ocr_options,
    extract_presearch_queries,
    run_local_ocr_guard,
    should_presearch,
)
from quiz_assistant.prompts import (
    RESPONSE_FORMAT_JSON_OBJECT,
    build_system_prompt,
    build_vision_user_prompt,
)
from quiz_assistant.sumopod_client import (
    extract_completion_parts,
    extract_status_code,
    parse_quiz_response,
    parse_user_info_balance,
)
from quiz_assistant.web_search import format_source_diag, web_search

CANDIDATE_MODELS: tuple[str, ...] = (
    "gpt-4.1-mini",
    "gpt-4.1",
    "gemini/gemini-3.8-flash",
    "gpt-6-luna",
)


def _fetch_balance(http: httpx.Client, api_key: str) -> dict[str, Any]:
    try:
        resp = http.get(
            SUMOPOD_USER_INFO_URL,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=5.0,
        )
        if resp.status_code != 200:
            return {"ok": False, "status": resp.status_code}
        return parse_user_info_balance(resp.json())
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:100]}


def _fetch_live_models(http: httpx.Client, base_url: str, api_key: str) -> list[str]:
    try:
        resp = http.get(
            f"{base_url.rstrip('/')}/models",
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=6.0,
        )
        if resp.status_code != 200:
            return []
        data = resp.json() or {}
        rows = data.get("data") if isinstance(data, dict) else data
        out: list[str] = []
        for entry in list(rows or []):
            if isinstance(entry, dict) and entry.get("id"):
                out.append(str(entry["id"]))
            elif isinstance(entry, str):
                out.append(entry)
        return out
    except Exception:
        return []


def resolve_live_model_id(candidate: str, live_ids: list[str]) -> str | None:
    """Match a candidate model name against exact or normalized SumoPod /v1/models IDs."""
    if not live_ids:
        return candidate
    if candidate in live_ids:
        return candidate
    low_map = {m.lower(): m for m in live_ids}
    if candidate.lower() in low_map:
        return low_map[candidate.lower()]
    tail = candidate.split("/")[-1].lower()
    for mid in live_ids:
        if mid.lower().split("/")[-1] == tail:
            return mid
    for mid in live_ids:
        if tail in mid.lower():
            return mid
    return None


def _estimate_cost_usd(model_id: str, in_tok: int, out_tok: int) -> float:
    spec = get_model_spec(model_id)
    return (in_tok * float(spec.get("est_in_per_1m", 0.3)) + out_tok * float(spec.get("est_out_per_1m", 1.5))) / 1_000_000.0


def _call_with_family_filter(
    client: OpenAI,
    live_id: str,
    messages: list[dict[str, Any]],
    max_tokens: int,
    timeout_sec: float = 14.0,
) -> tuple[dict[str, Any], int, str]:
    """Call OpenAI chat completions using per-model family filtering + HTTP 400 fallback.

    Returns (parts, elapsed_ms, effort_label).
    """
    spec = get_model_spec(live_id)
    use_json_obj = True
    use_effort = bool(spec.get("supports_reasoning_effort", False))
    use_thinking = bool(spec.get("supports_thinking_extra_body", False))

    for _attempt in range(4):
        kwargs: dict[str, Any] = {
            "model": live_id,
            "messages": messages,
            "max_tokens": max_tokens,
            "timeout": timeout_sec,
        }
        effort_val = spec.get("default_reasoning_effort") if use_effort else None
        if use_json_obj:
            kwargs["response_format"] = RESPONSE_FORMAT_JSON_OBJECT
        if effort_val:
            kwargs["reasoning_effort"] = effort_val
        if use_thinking:
            kwargs["extra_body"] = {"thinking": {"type": "enabled"}}

        t0 = time.time()
        try:
            resp = client.chat.completions.create(**kwargs)
            ms = int((time.time() - t0) * 1000)
            parts = extract_completion_parts(resp)
            return parts, ms, (str(effort_val) if effort_val else "-")
        except Exception as exc:
            status = extract_status_code(exc)
            body_text = str(exc)
            if status == 400:
                msg_low = body_text.lower()
                if use_effort and any(h in msg_low for h in ("reasoning_effort", "effort", "reasoning", "thinking_budget", "unsupported")):
                    use_effort = False
                    continue
                if use_thinking and any(h in msg_low for h in ("thinking", "extra_body")):
                    use_thinking = False
                    continue
                if use_json_obj and any(h in msg_low for h in ("json_object", "response_format", "response_mime_type", "schema", "unsupported")):
                    use_json_obj = False
                    continue
            raise RuntimeError(f"HTTP {status or type(exc).__name__}: {body_text}") from exc
    raise RuntimeError("Exceeded HTTP 400 retry attempts")


def _probe_json_latency(client: OpenAI, live_id: str) -> dict[str, Any]:
    msgs = [
        {"role": "system", "content": "Return ONLY a valid JSON object."},
        {
            "role": "user",
            "content": (
                'Question: "Capital of Indonesia?" Options: A=Bandung, B=Jakarta, C=Surabaya, D=Medan. '
                'Return JSON keys: {"letter":"B","text":"Jakarta","reasoning":"Jakarta is capital."}'
            ),
        },
    ]
    try:
        parts, ms, effort = _call_with_family_filter(client, live_id, msgs, max_tokens=400, timeout_sec=12.0)
        parsed = parse_quiz_response(parts["content"])
        ok = parsed.get("letter") in ("A", "B", "C", "D")
        err_msg = "" if ok else f"Empty/unparseable content: {parts['content']!r} (finish={parts['finish_reason']})"
        return {
            "ok": ok,
            "ms": ms,
            "effort": effort,
            "err": err_msg,
            "in_tok": parts["in_tok"],
            "out_tok": parts["out_tok"],
        }
    except Exception as exc:
        return {"ok": False, "ms": 0, "effort": "-", "err": str(exc), "in_tok": 0, "out_tok": 0}


def _probe_vision_card(
    client: OpenAI,
    live_id: str,
    b64_img: str,
    evidence_text: str = "",
    max_tokens: int = 1024,
) -> dict[str, Any]:
    sys_prompt = build_system_prompt(search_mode="off", json_mode=True, ocr_text_mode=False)
    user_txt = build_vision_user_prompt(evidence_text)
    msgs = [
        {"role": "system", "content": sys_prompt},
        {
            "role": "user",
            "content": [
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/jpeg;base64,{b64_img}", "detail": "high"},
                },
                {"type": "text", "text": user_txt},
            ],
        },
    ]
    try:
        parts, ms, effort = _call_with_family_filter(client, live_id, msgs, max_tokens=max_tokens, timeout_sec=16.0)
        parsed = parse_quiz_response(parts["content"])
        ltr = parsed.get("letter") or "?"
        reason = (parsed.get("reasoning") or parsed.get("text") or "").strip()
        ok = ltr in ("A", "B", "C", "D")
        err_msg = "" if ok else f"No A-D letter: content={parts['content']!r} finish={parts['finish_reason']}"
        return {
            "ok": ok,
            "letter": ltr,
            "ms": ms,
            "effort": effort,
            "reason": reason[:42],
            "err": err_msg,
            "in_tok": parts["in_tok"],
            "out_tok": parts["out_tok"],
        }
    except Exception as exc:
        return {
            "ok": False,
            "letter": "ERR",
            "ms": 0,
            "effort": "-",
            "reason": str(exc)[:42],
            "err": str(exc),
            "in_tok": 0,
            "out_tok": 0,
        }


def _load_or_render_a08(set_a_dir: str | None = None) -> tuple[bytes, str]:
    candidates = []
    if set_a_dir:
        candidates.append(Path(set_a_dir) / "08.png")
    candidates.extend([ROOT_DIR / "benchmark_soal" / "08.png", Path("/content/benchmark_soal/08.png")])
    for path in candidates:
        if path.exists():
            with Image.open(path) as im:
                img_bytes, _ = crop_and_encode(im, auto_crop=True)
                return img_bytes, str(path)

    synthetic_a08 = {
        "id": "A08-SYN",
        "pillar": "Sandi/BahasaG",
        "style": "active",
        "question": 'Terjemahkan kalimat bahasa G: "Gagak pigindagah kege lagaiigin hagatiigi"',
        "options": {
            "A": "Gak pindah ke lain tempat",
            "B": "Gak pindah ke luar negeri",
            "C": "Jangan pindah ke lain hati",
            "D": "Gak pindah ke lain hati",
        },
        "answer": "D",
    }
    screen = render_synthetic_shopee_screen(synthetic_a08)
    img_bytes, _ = crop_and_encode(screen, auto_crop=True)
    return img_bytes, "synthetic-A08"


def run_probe_models(
    candidates: tuple[str, ...] | list[str] = CANDIDATE_MODELS,
    set_a_dir: str | None = None,
    allow_interactive: bool = True,
) -> dict[str, Any]:
    """Run finalist multi-model shootout on SumoPod with full error & pre-search diagnostics."""
    api_key = load_api_key(allow_interactive=allow_interactive)
    http = httpx.Client(timeout=httpx.Timeout(connect=CONNECT_TIMEOUT_SEC, read=16.0, write=2.0, pool=1.2))
    client = OpenAI(api_key=api_key, base_url=SUMOPOD_BASE_URL, http_client=http, max_retries=0)

    print("============================================================================================", flush=True)
    print("FINALIST MULTI-MODEL SHOOTOUT PROBE (SumoPod AI)", flush=True)
    print(f"Runtime : {'Google Colab' if is_colab() else 'Localhost'} | Base URL: {SUMOPOD_BASE_URL}", flush=True)
    print("============================================================================================", flush=True)

    try:
        bal_start = _fetch_balance(http, api_key)
        bal_str = f"${bal_start['balance']:.4f}" if bal_start.get("balance") is not None else "N/A"
        live_ids = _fetch_live_models(http, SUMOPOD_BASE_URL, api_key)
        print(f"Saldo Awal: {bal_str} | Live /v1/models count: {len(live_ids)}", flush=True)

        # Prepare B01 (lyric card, expected B. Tulus) + mandatory Proactive Pre-Search attempt
        b01_screen = render_synthetic_shopee_screen(UNSEEN_SET_B[0])
        b01_bytes, b01_crop = crop_and_encode(b01_screen, auto_crop=True)
        b01_b64 = base64.b64encode(b01_bytes).decode("ascii")
        _g_len, _sp, _nq, ocr_ms, b01_ocr = run_local_ocr_guard(b01_bytes)
        text_for_presearch = b01_ocr if b01_ocr.strip() else UNSEEN_SET_B[0]["question"]
        gen_q, lrc_q = extract_presearch_queries(text_for_presearch)
        cand_opts = extract_ocr_options(text_for_presearch) or list(UNSEEN_SET_B[0]["options"].values())
        triggered = should_presearch(text_for_presearch)

        s_res = web_search(
            query=gen_q or lrc_q,
            max_results=3,
            timeout=1.25,
            max_chars=750,
            lrclib_query=lrc_q or None,
            candidate_options=cand_opts,
            exact_phrase=lrc_q or None,
        )
        diag_str = format_source_diag(s_res.get("source_diag") or {})
        evidence_b01 = str(s_res["summary"]) if (s_res.get("ok") and s_res.get("summary")) else ""
        preview = (evidence_b01 or str(s_res.get("summary") or "")).replace("\n", " | ")[:160]
        print(
            f"[PRE-SEARCH B01] OCR={ocr_ms}ms trigger={triggered} lrc_q={lrc_q!r} "
            f"ok={s_res.get('ok')} win={s_res.get('provider')} ({s_res.get('elapsed_ms')}ms)\n"
            f"  diag=[{diag_str}]\n"
            f"  preview={preview}",
            flush=True,
        )

        # Prepare A08 (expected D)
        a08_bytes, a08_src = _load_or_render_a08(set_a_dir)
        a08_b64 = base64.b64encode(a08_bytes).decode("ascii")
        print(f"[CARDS] B01={b01_crop} (exp=B) | A08={a08_src} (exp=D)\n", flush=True)

        rows: list[dict[str, Any]] = []
        error_details: list[str] = []

        for cand in candidates:
            live_id = resolve_live_model_id(cand, live_ids)
            spec = get_model_spec(cand)
            effort_col = str(spec.get("default_reasoning_effort") or "-")

            if live_id is None:
                error_details.append(f"{cand}: NOT_LISTED in GET /v1/models")
                rows.append(
                    {
                        "candidate": cand,
                        "live_id": "NOT_LISTED",
                        "effort": effort_col,
                        "json_str": "-",
                        "b01_raw_str": "SKIP",
                        "b01_pre_str": "SKIP",
                        "a08_str": "SKIP",
                        "cost_usd": 0.0,
                    }
                )
                continue

            j_res = _probe_json_latency(client, live_id)
            if not j_res["ok"] and j_res.get("err"):
                error_details.append(f"[{live_id}][JSON] {j_res['err']}")

            b01_raw = _probe_vision_card(client, live_id, b01_b64, evidence_text="", max_tokens=1024)
            if b01_raw.get("err"):
                error_details.append(f"[{live_id}][B01-Raw] {b01_raw['err']}")

            if evidence_b01:
                b01_pre = _probe_vision_card(client, live_id, b01_b64, evidence_text=evidence_b01, max_tokens=1024)
                if b01_pre.get("err"):
                    error_details.append(f"[{live_id}][B01+PreSearch] {b01_pre['err']}")
            else:
                b01_pre = {"ok": False, "letter": "NOEV", "ms": 0, "reason": "search empty", "in_tok": 0, "out_tok": 0}

            a08_res = _probe_vision_card(client, live_id, a08_b64, evidence_text="", max_tokens=1024)
            if a08_res.get("err"):
                error_details.append(f"[{live_id}][A08] {a08_res['err']}")

            tot_in = j_res["in_tok"] + b01_raw["in_tok"] + b01_pre["in_tok"] + a08_res["in_tok"]
            tot_out = j_res["out_tok"] + b01_raw["out_tok"] + b01_pre["out_tok"] + a08_res["out_tok"]
            est_cost = _estimate_cost_usd(live_id, tot_in, tot_out)

            j_str = f"{j_res['ms']}ms" if j_res["ok"] else "ERR (see below)"
            raw_mark = "OK" if b01_raw.get("letter") == "B" else "X"
            pre_mark = "OK" if b01_pre.get("letter") == "B" else ("X" if evidence_b01 else "NO-EV")
            a08_mark = "OK" if a08_res.get("letter") == "D" else "X"

            rows.append(
                {
                    "candidate": cand,
                    "live_id": live_id,
                    "effort": b01_raw.get("effort") or effort_col,
                    "json_str": j_str,
                    "b01_raw_str": f"{raw_mark} {b01_raw['letter']} / {b01_raw['ms']}ms / {b01_raw['reason'][:20]}",
                    "b01_pre_str": (
                        f"{pre_mark} {b01_pre['letter']} / {b01_pre['ms']}ms / {b01_pre['reason'][:20]}"
                        if evidence_b01
                        else f"NO-EV ({s_res.get('provider')})"
                    ),
                    "a08_str": f"{a08_mark} {a08_res['letter']} / {a08_res['ms']}ms",
                    "cost_usd": est_cost,
                }
            )

        bal_end = _fetch_balance(http, api_key)
        spend_delta = None
        if bal_start.get("spend") is not None and bal_end.get("spend") is not None:
            spend_delta = max(0.0, float(bal_end["spend"]) - float(bal_start["spend"]))

        print("-" * 148)
        print(
            f"{'Model':<25} {'LiveID':<25} {'Effort':<7} {'JSON ms':<15} "
            f"{'Vision B01 Raw (Ans/ms/Reason)':<31} {'B01+PreSearch (Ans/ms/Reason)':<31} "
            f"{'A08 (Ans/ms)':<13} {'Est Cost'}"
        )
        print("-" * 148)
        for r in rows:
            print(
                f"{r['candidate'][:24]:<25} {r['live_id'][:24]:<25} {r['effort'][:6]:<7} {r['json_str'][:14]:<15} "
                f"{r['b01_raw_str'][:30]:<31} {r['b01_pre_str'][:30]:<31} "
                f"{r['a08_str'][:12]:<13} ${r['cost_usd']:.5f}"
            )
        print("-" * 148)
        tot_est = sum(r["cost_usd"] for r in rows)
        delta_str = f" | Actual Spend Delta: ${spend_delta:.5f}" if spend_delta is not None else ""
        print(f"Total Est Cost: ${tot_est:.5f}{delta_str}\n", flush=True)

        if error_details:
            print("--- ERROR DETAILS (FULL, NON-TRUNCATED) ---")
            for idx, msg in enumerate(error_details, start=1):
                print(f"{idx}. {msg}")
            print("-------------------------------------------\n", flush=True)

        return {
            "rows": rows,
            "error_details": error_details,
            "presearch_diag": diag_str,
            "total_est_cost_usd": round(tot_est, 6),
            "spend_delta_usd": spend_delta,
        }
    finally:
        http.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Finalist Multi-Model Shootout Probe on SumoPod AI")
    parser.add_argument(
        "--models",
        nargs="+",
        default=list(CANDIDATE_MODELS),
        help="Model candidates to evaluate",
    )
    parser.add_argument("--set-a-path", default=None, help="Directory containing 08.png")
    parser.add_argument("--non-interactive", action="store_true", help="Fail if SUMOPOD_API_KEY is unset")
    args = parser.parse_args()
    run_probe_models(
        candidates=args.models,
        set_a_dir=args.set_a_path,
        allow_interactive=not args.non_interactive,
    )


if __name__ == "__main__":
    main()
