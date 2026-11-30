#!/usr/bin/env python3
"""Step-first SumoPod AI capability & latency probe for DeepSeek V4.1 Flash models."""

from __future__ import annotations

import argparse
import base64
import io
import json
import sys
import time
from pathlib import Path
from typing import Any

import httpx
from openai import OpenAI

ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from quiz_assistant.benchmark import UNSEEN_SET_B, crop_and_encode, render_synthetic_shopee_screen
from quiz_assistant.config import (
    ALL_KNOWN_MODELS,
    CONNECT_TIMEOUT_SEC,
    SUMOPOD_BASE_URL,
    SUMOPOD_USER_INFO_URL,
    load_api_key,
)
from quiz_assistant.prompts import RESPONSE_FORMAT_JSON_OBJECT, RESPONSE_FORMAT_JSON_SCHEMA
from quiz_assistant.sumopod_client import extract_completion_parts, parse_user_info_balance


def _probe_balance(http: httpx.Client, api_key: str) -> dict[str, Any]:
    t0 = time.time()
    try:
        resp = http.get(
            SUMOPOD_USER_INFO_URL,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=5.0,
        )
        ms = int((time.time() - t0) * 1000)
        if resp.status_code != 200:
            return {"ok": False, "status": resp.status_code, "ms": ms, "error": resp.text[:140]}
        parsed = parse_user_info_balance(resp.json())
        parsed["ms"] = ms
        parsed["status"] = resp.status_code
        return parsed
    except Exception as exc:
        return {"ok": False, "ms": int((time.time() - t0) * 1000), "error": str(exc)[:140]}


def _probe_json_format(client: OpenAI, model_id: str, fmt: dict[str, Any], label: str) -> dict[str, Any]:
    t0 = time.time()
    try:
        resp = client.chat.completions.create(
            model=model_id,
            messages=[
                {
                    "role": "system",
                    "content": "Return strictly valid JSON matching the requested fields.",
                },
                {
                    "role": "user",
                    "content": (
                        'Question: "Capital of Indonesia?" Options: A=Bandung, B=Jakarta, C=Surabaya, D=Medan. '
                        "Respond with JSON keys: question, options (A,B,C,D), domain, reasoning, confidence_tier, letter, text."
                    ),
                },
            ],
            response_format=fmt,
            max_tokens=300,
            timeout=12.0,
        )
        ms = int((time.time() - t0) * 1000)
        parts = extract_completion_parts(resp)
        json.loads(parts["content"])
        return {"ok": True, "ms": ms, "detail": f"{label} OK"}
    except Exception as exc:
        return {"ok": False, "ms": int((time.time() - t0) * 1000), "detail": f"{label} FAIL: {str(exc)[:110]}"}


def _probe_vision(client: OpenAI, model_id: str, b64_img: str) -> dict[str, Any]:
    t0 = time.time()
    try:
        resp = client.chat.completions.create(
            model=model_id,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/jpeg;base64,{b64_img}", "detail": "high"},
                        },
                        {
                            "type": "text",
                            "text": "Read the quiz question and reply with just the winning option letter (A/B/C/D) and text.",
                        },
                    ],
                }
            ],
            max_tokens=160,
            timeout=15.0,
        )
        ms = int((time.time() - t0) * 1000)
        parts = extract_completion_parts(resp)
        return {"ok": bool(parts["content"]), "ms": ms, "detail": parts["content"][:70]}
    except Exception as exc:
        return {"ok": False, "ms": int((time.time() - t0) * 1000), "detail": str(exc)[:110]}


def _probe_thinking_stream(client: OpenAI, model_id: str) -> dict[str, Any]:
    t0 = time.time()
    ttft_ms: int | None = None
    reason_chunks: list[str] = []
    content_chunks: list[str] = []
    try:
        stream = client.chat.completions.create(
            model=model_id,
            messages=[
                {
                    "role": "user",
                    "content": "A jacket costs Rp200.000, discounted 50%, then discounted 20%. Final price? Reply concisely.",
                }
            ],
            extra_body={"thinking": {"type": "enabled"}, "reasoning_effort": "low"},
            max_tokens=400,
            stream=True,
            timeout=15.0,
        )
        for chunk in stream:
            choices = getattr(chunk, "choices", None) or []
            if not choices:
                continue
            delta = getattr(choices[0], "delta", None)
            if delta is None:
                continue
            r_piece = getattr(delta, "reasoning_content", None)
            if not r_piece and isinstance(getattr(delta, "model_extra", None), dict):
                r_piece = delta.model_extra.get("reasoning_content")
            c_piece = getattr(delta, "content", None)
            if (r_piece or c_piece) and ttft_ms is None:
                ttft_ms = int((time.time() - t0) * 1000)
            if r_piece:
                reason_chunks.append(str(r_piece))
            if c_piece:
                content_chunks.append(str(c_piece))

        total_ms = int((time.time() - t0) * 1000)
        has_reasoning = len("".join(reason_chunks).strip()) > 0
        has_content = len("".join(content_chunks).strip()) > 0
        return {
            "ok": has_content,
            "ms": total_ms,
            "ttft_ms": ttft_ms or total_ms,
            "has_reasoning": has_reasoning,
            "detail": f"TTFT={ttft_ms or total_ms}ms, reasoning_chars={len(''.join(reason_chunks))}",
        }
    except Exception as exc:
        return {
            "ok": False,
            "ms": int((time.time() - t0) * 1000),
            "ttft_ms": None,
            "has_reasoning": False,
            "detail": str(exc)[:110],
        }


def _probe_search_tools(client: OpenAI, model_id: str) -> dict[str, Any]:
    for label, tools in (
        ("web_search+read_url", [{"type": "deepseek_web_search"}, {"type": "deepseek_read_url"}]),
        ("web_search_only", [{"type": "deepseek_web_search"}]),
    ):
        t0 = time.time()
        try:
            resp = client.chat.completions.create(
                model=model_id,
                messages=[
                    {
                        "role": "user",
                        "content": "Use web search to verify who directed the 2023 film Oppenheimer. Reply in 1 short sentence.",
                    }
                ],
                tools=tools,
                extra_body={"thinking": {"type": "enabled"}, "reasoning_effort": "low"},
                max_tokens=300,
                timeout=18.0,
            )
            ms = int((time.time() - t0) * 1000)
            parts = extract_completion_parts(resp)
            return {
                "ok": bool(parts["content"]),
                "ms": ms,
                "mode": label,
                "search_meta": parts["search_used"],
                "detail": f"{label} (meta={parts['search_used']}): {parts['content'][:60]}",
            }
        except Exception as exc:
            err = str(exc)[:100]
            if label == "web_search_only":
                return {"ok": False, "ms": int((time.time() - t0) * 1000), "mode": "none", "search_meta": False, "detail": err}
    return {"ok": False, "ms": 0, "mode": "none", "search_meta": False, "detail": "unreachable"}


def run_probe(models: tuple[str, ...] = ALL_KNOWN_MODELS, allow_interactive: bool = True) -> dict[str, Any]:
    """Run all 5 SumoPod diagnostic checks across primary and backup DeepSeek models."""
    api_key = load_api_key(allow_interactive=allow_interactive)
    http = httpx.Client(
        timeout=httpx.Timeout(connect=CONNECT_TIMEOUT_SEC, read=20.0, write=3.0, pool=2.0),
    )
    client = OpenAI(api_key=api_key, base_url=SUMOPOD_BASE_URL, http_client=http, max_retries=0)

    try:
        print("=" * 102)
        print("SUMOPOD AI CAPABILITY & LATENCY PROBE (DeepSeek V4.1 Flash)")
        print(f"Base URL: {SUMOPOD_BASE_URL} | User Info: {SUMOPOD_USER_INFO_URL}")
        print("=" * 102)

        bal = _probe_balance(http, api_key)
        if bal.get("ok"):
            print(
                f"[BALANCE] HTTP {bal['status']} ({bal['ms']}ms) | "
                f"max_budget={bal.get('max_budget')} | spend={bal.get('spend')} | "
                f"balance={bal.get('balance')} | rpm_limit={bal.get('rpm_limit')} | tpm_limit={bal.get('tpm_limit')}\n"
            )
        else:
            print(f"[BALANCE] FAIL ({bal.get('ms')}ms): {bal.get('error')}\n")

        sample_img = render_synthetic_shopee_screen(UNSEEN_SET_B[0])
        img_bytes, crop_tag = crop_and_encode(sample_img, auto_crop=True)
        b64_img = base64.b64encode(img_bytes).decode("ascii")
        print(f"[FIXTURE] Rendered synthetic card ({crop_tag}, {len(img_bytes)} bytes JPEG)\n")

        results: dict[str, Any] = {"balance": bal, "models": {}}
        for m in models:
            print(f"--- Probing {m} ---")
            r_schema = _probe_json_format(client, m, RESPONSE_FORMAT_JSON_SCHEMA, "json_schema")
            r_obj = _probe_json_format(client, m, RESPONSE_FORMAT_JSON_OBJECT, "json_object")
            r_vis = _probe_vision(client, m, b64_img)
            r_think = _probe_thinking_stream(client, m)
            r_search = _probe_search_tools(client, m)
            results["models"][m] = {
                "json_schema": r_schema,
                "json_object": r_obj,
                "vision": r_vis,
                "thinking_stream": r_think,
                "search_tools": r_search,
            }

        print("\n" + "=" * 102)
        print(f"{'Model':<34} {'json_schema':<14} {'json_object':<14} {'Vision':<12} {'Think/TTFT':<16} {'WebSearch'}")
        print("-" * 102)
        for m, res in results["models"].items():
            c_schema = f"OK {res['json_schema']['ms']}ms" if res["json_schema"]["ok"] else "FAIL"
            c_obj = f"OK {res['json_object']['ms']}ms" if res["json_object"]["ok"] else "FAIL"
            c_vis = f"OK {res['vision']['ms']}ms" if res["vision"]["ok"] else "FAIL"
            th = res["thinking_stream"]
            c_think = f"{'R+' if th['has_reasoning'] else 'C+'}{th['ttft_ms']}ms" if th["ok"] else "FAIL"
            sr = res["search_tools"]
            c_sr = f"{sr['mode']} {sr['ms']}ms" if sr["ok"] else "FAIL"
            print(f"{m:<34} {c_schema:<14} {c_obj:<14} {c_vis:<12} {c_think:<16} {c_sr}")
        print("=" * 102)

        for m, res in results["models"].items():
            print(f"\nDetails [{m}]:")
            for k, v in res.items():
                print(f"  - {k}: {v.get('detail')}")
        return results
    finally:
        http.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Probe SumoPod DeepSeek V4.1 Flash capabilities & latency")
    parser.add_argument(
        "--models",
        nargs="+",
        default=list(ALL_KNOWN_MODELS),
        help="Model IDs to probe",
    )
    args = parser.parse_args()
    run_probe(models=tuple(args.models))


if __name__ == "__main__":
    main()
