#!/usr/bin/env python3
"""Step-first SumoPod AI capability & latency probe for DeepSeek V4.1 Flash models."""

from __future__ import annotations

import argparse
import base64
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
from quiz_assistant.prompts import (
    RESPONSE_FORMAT_JSON_OBJECT,
    RESPONSE_FORMAT_JSON_SCHEMA,
    WEB_SEARCH_TOOL,
)
from quiz_assistant.sumopod_client import _parse_web_search_query, extract_completion_parts, parse_user_info_balance
from quiz_assistant.web_search import web_search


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
            max_tokens=400,
            timeout=12.0,
        )
        ms = int((time.time() - t0) * 1000)
        parts = extract_completion_parts(resp)
        json.loads(parts["content"])
        return {"ok": True, "ms": ms, "detail": f"{label} OK (in={parts['in_tok']}, out={parts['out_tok']})"}
    except Exception as exc:
        return {"ok": False, "ms": int((time.time() - t0) * 1000), "detail": f"{label} FAIL: {str(exc)[:110]}"}


def _probe_vision(
    client: OpenAI,
    model_id: str,
    b64_img: str,
    reasoning_effort: str | None = "low",
    thinking_type: str | None = "enabled",
) -> dict[str, Any]:
    t0 = time.time()
    try:
        req_kwargs: dict[str, Any] = {
            "model": model_id,
            "messages": [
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
            "max_tokens": 1536,
            "timeout": 18.0,
        }
        if reasoning_effort is not None:
            req_kwargs["reasoning_effort"] = reasoning_effort
        if thinking_type is not None:
            req_kwargs["extra_body"] = {"thinking": {"type": thinking_type}}

        resp = client.chat.completions.create(**req_kwargs)
        ms = int((time.time() - t0) * 1000)
        parts = extract_completion_parts(resp)
        preview = parts["content"][:55] or "(empty content)"
        return {
            "ok": bool(parts["content"]),
            "http": 200,
            "ms": ms,
            "in_tok": parts["in_tok"],
            "out_tok": parts["out_tok"],
            "thoughts": parts["thoughts"],
            "finish": parts["finish_reason"],
            "preview": preview,
            "detail": (
                f"in={parts['in_tok']}, out={parts['out_tok']}, think={parts['thoughts']}, "
                f"finish={parts['finish_reason']}: {preview}"
            ),
        }
    except Exception as exc:
        return {
            "ok": False,
            "http": getattr(exc, "status_code", "ERR"),
            "ms": int((time.time() - t0) * 1000),
            "in_tok": 0,
            "out_tok": 0,
            "thoughts": 0,
            "finish": "err",
            "preview": str(exc)[:60],
            "detail": str(exc)[:110],
        }


def _probe_vision_efforts(client: OpenAI, model_id: str, b64_img: str) -> dict[str, dict[str, Any]]:
    """Compare Vision thinking/effort settings: default vs effort=low vs effort=none."""
    configs = (
        ("default", None, None),
        ("effort=low", "low", "enabled"),
        ("effort=none", "none", "disabled"),
    )
    out: dict[str, dict[str, Any]] = {}
    for label, effort, t_type in configs:
        out[label] = _probe_vision(client, model_id, b64_img, reasoning_effort=effort, thinking_type=t_type)
    return out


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
            max_tokens=512,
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


def _format_source_diag(diag: dict[str, dict[str, Any]]) -> str:
    parts: list[str] = []
    for name in ("lrclib", "wiki-id", "wiki-en", "web-ddgs", "ddg-ia", "wiktionary"):
        info = diag.get(name)
        if not info:
            continue
        if info.get("error"):
            parts.append(f"{name}:err={info['error'][:45]}")
        else:
            parts.append(f"{name}:{info.get('ms', 0)}ms({info.get('count', 0)})")
    return ", ".join(parts) or "none"


def _probe_function_tool_loop(client: OpenAI, model_id: str) -> dict[str, Any]:
    """Probe OpenAI Function Calling with consistent effort (Turn 1: low -> Search -> Turn 2: low, 512 tokens)."""
    t0 = time.time()
    messages: list[dict[str, Any]] = [
        {
            "role": "system",
            "content": "You have a `web_search` function tool. Call it to verify facts, then reply in JSON.",
        },
        {
            "role": "user",
            "content": 'Use web_search to verify who directed the 2023 film "Oppenheimer", then return JSON {"director": "..."}.',
        },
    ]
    try:
        resp1 = client.chat.completions.create(
            model=model_id,
            messages=messages,
            tools=[WEB_SEARCH_TOOL],
            tool_choice="auto",
            reasoning_effort="low",
            extra_body={"thinking": {"type": "enabled"}},
            max_tokens=1536,
            timeout=15.0,
        )
        t1_ms = int((time.time() - t0) * 1000)
        parts1 = extract_completion_parts(resp1)
        tool_calls = parts1.get("tool_calls") or []
        if not tool_calls:
            return {
                "ok": bool(parts1["content"]),
                "ms": t1_ms,
                "mode": "direct_no_call",
                "detail": f"No tool call emitted ({t1_ms}ms): {parts1['content'][:60]}",
            }

        tc0 = tool_calls[0]
        query = _parse_web_search_query(tc0["function"]["arguments"]) or "Oppenheimer 2023 film director"
        sr = web_search(query=query, max_results=3, timeout=1.15, max_chars=750)
        diag_str = _format_source_diag(sr.get("source_diag") or {})

        assistant_msg: dict[str, Any] = {
            "role": "assistant",
            "content": parts1["content"] or "",
            "tool_calls": tool_calls,
        }
        if parts1["reasoning_content"]:
            assistant_msg["reasoning_content"] = parts1["reasoning_content"]

        tool_payload = (
            f"{sr['summary']}\n\n"
            "Instruction: Think very briefly, then output ONLY the final JSON object without calling tools."
            if sr["ok"]
            else sr["summary"]
        )
        turn2_messages = messages + [assistant_msg]
        for idx, tc in enumerate(tool_calls):
            turn2_messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": tool_payload if idx == 0 else "Skipped extra call.",
                }
            )

        t2_start = time.time()
        resp2 = client.chat.completions.create(
            model=model_id,
            messages=turn2_messages,
            response_format=RESPONSE_FORMAT_JSON_OBJECT,
            reasoning_effort="low",
            extra_body={"thinking": {"type": "enabled"}},
            max_tokens=512,
            timeout=15.0,
        )
        t2_ms = int((time.time() - t2_start) * 1000)
        parts2 = extract_completion_parts(resp2)
        json.loads(parts2["content"])
        ms = int((time.time() - t0) * 1000)
        return {
            "ok": bool(parts2["content"]),
            "ms": ms,
            "mode": f"{sr['provider']} {sr['elapsed_ms']}ms",
            "detail": (
                f"Low-effort 2-turn OK (T1={t1_ms}ms, Search={sr['provider']} {sr['elapsed_ms']}ms, T2(low)={t2_ms}ms, "
                f"quorum={sr.get('quorum_triggered')}, diag=[{diag_str}], total={ms}ms): {parts2['content'][:50]}"
            ),
        }
    except Exception as exc:
        return {
            "ok": False,
            "ms": int((time.time() - t0) * 1000),
            "mode": "none",
            "detail": str(exc)[:110],
        }


def run_probe(models: tuple[str, ...] = ALL_KNOWN_MODELS, allow_interactive: bool = True) -> dict[str, Any]:
    """Run all 5 SumoPod diagnostic checks across primary and backup DeepSeek models."""
    api_key = load_api_key(allow_interactive=allow_interactive)
    http = httpx.Client(
        timeout=httpx.Timeout(connect=CONNECT_TIMEOUT_SEC, read=20.0, write=3.0, pool=2.0),
    )
    client = OpenAI(api_key=api_key, base_url=SUMOPOD_BASE_URL, http_client=http, max_retries=0)

    try:
        print("=" * 108)
        print("SUMOPOD AI CAPABILITY & LATENCY PROBE (DeepSeek V4.1 Flash)")
        print(f"Base URL: {SUMOPOD_BASE_URL} | User Info: {SUMOPOD_USER_INFO_URL}")
        print("=" * 108)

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
            r_obj = _probe_json_format(client, m, RESPONSE_FORMAT_JSON_OBJECT, "json_object")
            r_schema = _probe_json_format(client, m, RESPONSE_FORMAT_JSON_SCHEMA, "json_schema")
            r_vis_efforts = _probe_vision_efforts(client, m, b64_img)
            r_vis = r_vis_efforts["effort=low"]
            r_think = _probe_thinking_stream(client, m)
            r_fn = _probe_function_tool_loop(client, m)
            results["models"][m] = {
                "json_object": r_obj,
                "json_schema": r_schema,
                "vision": r_vis,
                "vision_efforts": r_vis_efforts,
                "thinking_stream": r_think,
                "function_search": r_fn,
            }

        print("\n" + "=" * 116)
        print(f"{'Model':<34} {'json_object':<14} {'json_schema':<14} {'Vision(1536)':<14} {'Think/TTFT':<15} {'FnSearch'}")
        print("-" * 116)
        for m, res in results["models"].items():
            c_obj = f"OK {res['json_object']['ms']}ms" if res["json_object"]["ok"] else "FAIL"
            c_schema = f"OK {res['json_schema']['ms']}ms" if res["json_schema"]["ok"] else "FAIL"
            c_vis = f"OK {res['vision']['ms']}ms" if res["vision"]["ok"] else "FAIL"
            th = res["thinking_stream"]
            c_think = f"{'R+' if th['has_reasoning'] else 'C+'}{th['ttft_ms']}ms" if th["ok"] else "FAIL"
            fn = res["function_search"]
            c_fn = f"{fn['mode']} / {fn['ms']}ms" if fn["ok"] else "FAIL"
            print(f"{m:<34} {c_obj:<14} {c_schema:<14} {c_vis:<14} {c_think:<15} {c_fn}")
        print("=" * 116)

        print("\nVISION EFFORT COMPARISON (max_tokens=1536):")
        print(f"{'Model':<34} {'Effort':<12} {'HTTP':<6} {'Time':<9} {'Think':<7} {'Out':<6} {'Finish':<8} {'Preview'}")
        print("-" * 116)
        for m, res in results["models"].items():
            for eff_lbl, ev in res["vision_efforts"].items():
                print(
                    f"{m:<34} {eff_lbl:<12} {str(ev['http']):<6} {str(ev['ms'])+'ms':<9} "
                    f"{ev['thoughts']:<7} {ev['out_tok']:<6} {ev['finish']:<8} {ev['preview'][:32]}"
                )
        print("-" * 116)

        for m, res in results["models"].items():
            print(f"\nDetails [{m}]:")
            for k, v in res.items():
                if k == "vision_efforts":
                    continue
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
