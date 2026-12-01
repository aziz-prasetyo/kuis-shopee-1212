#!/usr/bin/env python3
"""Arbiter-Seat Frontier Shootout Probe (Baseline + Google/Anthropic + China frontier wildcards)."""

from __future__ import annotations

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeoutError
import sys
import time
from pathlib import Path
from typing import Any

import httpx
import openai
from PIL import Image

ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from quiz_assistant.benchmark import (
    GROUND_TRUTH_SET_A,
    UNSEEN_SET_B,
    crop_and_encode,
    load_live_session_cards,
    render_synthetic_shopee_screen,
    resolve_live_card_path,
    resolve_session_dir,
)
from quiz_assistant.config import (
    CONNECT_TIMEOUT_SEC,
    SUMOPOD_BASE_URL,
    SUMOPOD_USER_INFO_URL,
    get_model_spec,
    is_colab,
    load_api_key,
)
from quiz_assistant.sumopod_client import (
    CallProgress,
    SumoPodClient,
    extract_partial_stream_answer,
    extract_status_code,
    get_model_caps,
    reset_model_caps,
)

CANDIDATE_CONFIGS: tuple[dict[str, Any], ...] = (
    {"role": "Baseline", "model_id": "gemini/gemini-4-argon", "reasoning_effort": "low", "max_tokens": 1024},
    {"role": "Google-Fast", "model_id": "gemini/gemini-3-flash-preview", "reasoning_effort": "low", "max_tokens": 768},
    {"role": "Anthropic", "model_id": "claude-sonnet-5-5", "reasoning_effort": None, "max_tokens": 1024},
    {"role": "CN-Alibaba", "model_id": "qwen4-max", "reasoning_effort": None, "max_tokens": 768},
    {"role": "CN-ByteDance", "model_id": "seed-2-0-pro", "reasoning_effort": None, "max_tokens": 768},
    {"role": "CN-Moonshot", "model_id": "kimi-k3", "reasoning_effort": None, "max_tokens": 1024},
)


def fetch_live_models(base_url: str, api_key: str) -> tuple[bool, list[str], str]:
    """Query GET /v1/models and return (ok, model_ids, error_text)."""
    url = f"{base_url.rstrip('/')}/models"
    try:
        with httpx.Client(timeout=httpx.Timeout(connect=CONNECT_TIMEOUT_SEC, read=6.0, write=2.0, pool=1.5)) as http:
            resp = http.get(url, headers={"Authorization": f"Bearer {api_key}"})
        if resp.status_code != 200:
            return False, [], f"HTTP {resp.status_code}: {resp.text[:200]}"
        data = resp.json() or {}
        rows = data.get("data") if isinstance(data, dict) else data
        ids: list[str] = []
        for entry in list(rows or []):
            if isinstance(entry, dict) and entry.get("id"):
                ids.append(str(entry["id"]))
            elif isinstance(entry, str) and entry.strip():
                ids.append(entry.strip())
        return True, ids, ""
    except Exception as exc:
        return False, [], f"{type(exc).__name__}: {str(exc)[:160]}"


def resolve_live_model_id(
    candidate: str,
    live_ids: list[str],
    models_endpoint_ok: bool,
) -> str | None:
    """Resolve candidate strictly against GET /v1/models (no fuzzy substring guessing)."""
    if not models_endpoint_ok:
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
    return None


def load_arbiter_cards(
    set_a_dir: str | None = None,
    session_name: str | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Load 5 hardest default cards (A04, A05, A08, B01, B05) plus optional live --session cards."""
    cards: list[dict[str, Any]] = []
    skipped_notes: list[str] = []

    set_a_specs = (
        ("A04", "04.png", GROUND_TRUTH_SET_A[4]["answer"], "Olimpiade RI bulu tangkis"),
        ("A05", "05.png", GROUND_TRUTH_SET_A[5]["answer"], "5 Lilin ditiup"),
        ("A08", "08.png", GROUND_TRUTH_SET_A[8]["answer"], "Bahasa G cipher"),
    )
    for card_id, fname, expected, desc in set_a_specs:
        found = resolve_live_card_path(fname, benchmark_dir=set_a_dir)
        if found is None:
            skipped_notes.append(f"{card_id}: local PNG {fname} not found (skipped)")
            continue
        with Image.open(found) as im:
            img_bytes, crop_info = crop_and_encode(im, auto_crop=True)
        cards.append(
            {
                "id": card_id,
                "expected": expected,
                "desc": desc,
                "is_session": False,
                "source": f"{found.parent.name}/{found.name} [{crop_info}]",
                "img_bytes": img_bytes,
                "b64_img": base64.b64encode(img_bytes).decode("ascii"),
            }
        )

    set_b_by_id = {item["id"]: item for item in UNSEEN_SET_B}
    for card_id, desc in (("B01", "Tulus lyric"), ("B05", "KBBI Apotek")):
        item = set_b_by_id[card_id]
        screen = render_synthetic_shopee_screen(item)
        img_bytes, crop_info = crop_and_encode(screen, auto_crop=True)
        cards.append(
            {
                "id": card_id,
                "expected": item["answer"],
                "desc": desc,
                "is_session": False,
                "source": f"synthetic [{crop_info}]",
                "img_bytes": img_bytes,
                "b64_img": base64.b64encode(img_bytes).decode("ascii"),
            }
        )

    if session_name:
        s_dir = resolve_session_dir(session_name, set_a_dir)
        sess_cards = load_live_session_cards(s_dir)
        if not sess_cards:
            skipped_notes.append(f"session:{s_dir.name}: no graded cards loaded (skipped)")
        else:
            for sc in sess_cards:
                sc["is_session"] = True
                cards.append(sc)

    return cards, skipped_notes


def _collapse_line(text: str, limit: int = 160) -> str:
    cleaned = " ".join((text or "").split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 3] + "..."


def _estimate_cost_usd(model_id: str, in_tok: int, out_tok: int) -> float:
    spec = get_model_spec(model_id)
    return (
        in_tok * float(spec.get("est_in_per_1m", 0.30))
        + out_tok * float(spec.get("est_out_per_1m", 1.50))
    ) / 1_000_000.0


def probe_single_card(
    client: SumoPodClient,
    live_id: str,
    cfg: dict[str, Any],
    card: dict[str, Any],
    hard_timeout: float,
) -> dict[str, Any]:
    """Execute one streaming Reason-First JSON call capped at hard_timeout seconds."""
    effort = cfg["reasoning_effort"]
    # Keep thinking_enabled=True when reasoning_effort=None so non-DeepSeek models omit reasoning_effort.
    profile = {
        "thinking_enabled": True,
        "reasoning_effort": effort,
        "max_tokens": int(cfg["max_tokens"]),
        "stream": True,
        "image_detail": "high",
        "use_json_schema": False,
        "hard_deadline_sec": hard_timeout,
        "read_timeout_sec": hard_timeout,
    }
    prog = CallProgress(model_id=live_id)
    t0 = time.time()
    deadline = t0 + hard_timeout

    pool = ThreadPoolExecutor(max_workers=1)
    fut = pool.submit(
        client.complete_quiz,
        model_id=live_id,
        img_bytes=card["img_bytes"],
        profile=profile,
        search_mode="off",
        hard_deadline=deadline,
        fresh_connection=False,
        b64_img=card["b64_img"],
        progress=prog,
    )

    try:
        parsed = fut.result(timeout=hard_timeout + 0.15)
        ms = int(round((time.time() - t0) * 1000))
        pool.shutdown(wait=False)
        letter = str(parsed.get("letter") or "?").strip().upper()
        status = "PASS" if letter == card["expected"] else "FAIL"
        return {
            "card_id": card["id"],
            "expected": card["expected"],
            "is_session": bool(card.get("is_session")),
            "status": status,
            "letter": letter,
            "ms": ms,
            "thoughts": int(parsed.get("thoughts", 0) or 0),
            "in_tok": int(parsed.get("in_tok", 0) or 0),
            "out_tok": int(parsed.get("out_tok", 0) or 0),
            "reasoning": str(parsed.get("reasoning") or parsed.get("text") or "").strip(),
            "confidence_tier": str(parsed.get("confidence_tier") or ""),
            "ocr_fallback": bool(parsed.get("ocr_fallback", False)),
            "truncated_recovery": bool(parsed.get("truncated_recovery", False)),
            "vision_unsupported": not get_model_caps(live_id).vision,
            "err": "",
        }
    except (FuturesTimeoutError, TimeoutError, httpx.TimeoutException, openai.APITimeoutError) as exc:
        prog.abort_stream()
        pool.shutdown(wait=False, cancel_futures=True)
        ms = min(int(hard_timeout * 1000) + 150, int(round((time.time() - t0) * 1000)))
        snap = prog.snapshot()
        partial = extract_partial_stream_answer(snap["content_buf"], snap["reasoning_buf"])
        p_letter = (partial or {}).get("letter") or "?"
        p_reason = snap["content_buf"].strip() or snap["reasoning_buf"].strip() or str(exc)
        return {
            "card_id": card["id"],
            "expected": card["expected"],
            "is_session": bool(card.get("is_session")),
            "status": "TO",
            "letter": p_letter,
            "ms": ms,
            "thoughts": 0,
            "in_tok": 0,
            "out_tok": 0,
            "reasoning": _collapse_line(p_reason),
            "confidence_tier": "TIMEOUT",
            "ocr_fallback": False,
            "truncated_recovery": False,
            "vision_unsupported": False,
            "err": f"Timeout>{hard_timeout:.1f}s: {str(exc)}",
        }
    except Exception as exc:
        prog.abort_stream()
        pool.shutdown(wait=False, cancel_futures=True)
        ms = int(round((time.time() - t0) * 1000))
        snap = prog.snapshot()
        is_deadline_stall = ms >= int((hard_timeout - 0.30) * 1000) or "deadline" in str(exc).lower()
        if is_deadline_stall:
            partial = extract_partial_stream_answer(snap["content_buf"], snap["reasoning_buf"])
            p_letter = (partial or {}).get("letter") or "?"
            p_reason = snap["content_buf"].strip() or snap["reasoning_buf"].strip() or str(exc)
            return {
                "card_id": card["id"],
                "expected": card["expected"],
                "is_session": bool(card.get("is_session")),
                "status": "TO",
                "letter": p_letter,
                "ms": ms,
                "thoughts": 0,
                "in_tok": 0,
                "out_tok": 0,
                "reasoning": _collapse_line(p_reason),
                "confidence_tier": "TIMEOUT",
                "ocr_fallback": False,
                "truncated_recovery": False,
                "vision_unsupported": False,
                "err": f"Deadline@{ms}ms: {str(exc)}",
            }
        http_code = extract_status_code(exc)
        err_prefix = f"HTTP {http_code}" if http_code else type(exc).__name__
        err_msg = f"{err_prefix}: {str(exc)}"
        low_err = err_msg.lower()
        vis_unsp = (not get_model_caps(live_id).vision) or any(
            k in low_err for k in ("vision", "image_url", "multimodal", "does not support image")
        )
        return {
            "card_id": card["id"],
            "expected": card["expected"],
            "is_session": bool(card.get("is_session")),
            "status": "ERR",
            "letter": "!",
            "ms": ms,
            "thoughts": 0,
            "in_tok": 0,
            "out_tok": 0,
            "reasoning": _collapse_line(err_msg),
            "confidence_tier": "NO-VIS" if vis_unsp else "ERROR",
            "ocr_fallback": False,
            "truncated_recovery": False,
            "vision_unsupported": vis_unsp,
            "err": err_msg,
        }


def _format_card_cell(res: dict[str, Any] | None) -> str:
    if res is None:
        return "SKIP"
    st = res["status"]
    if st in ("PASS", "FAIL"):
        tags = ""
        if res.get("ocr_fallback"):
            tags += "~OCR"
        if res.get("truncated_recovery"):
            tags += "*"
        return f"{st} {res['letter']}{tags} {res['ms']}ms"
    if st == "TO":
        hint = f"({res['letter']})" if res["letter"] in ("A", "B", "C", "D") else "?"
        return f"TO {hint} {res['ms']}ms"
    if res.get("vision_unsupported"):
        return f"NO-VIS {res['ms']}ms"
    return f"ERR {res['ms']}ms"


def run_probe_arbiter_seat(
    configs: tuple[dict[str, Any], ...] = CANDIDATE_CONFIGS,
    set_a_dir: str | None = None,
    session_name: str | None = None,
    hard_timeout: float = 7.5,
    delay_sec: float = 0.35,
    allow_interactive: bool = True,
) -> dict[str, Any]:
    """Run Arbiter-Seat shootout comparing Gemini, Anthropic, and China frontier models."""
    api_key = load_api_key(allow_interactive=allow_interactive)

    print("=" * 144, flush=True)
    print("ARBITER-SEAT FRONTIER SHOOTOUT (Replacement Search for 5.59s Gemini-4-Argon)", flush=True)
    print(
        f"Runtime: {'Google Colab' if is_colab() else 'Localhost'} | Base URL: {SUMOPOD_BASE_URL} | "
        f"Hard Timeout: {hard_timeout:.1f}s | Session: {session_name or 'None'}",
        flush=True,
    )
    print("=" * 144, flush=True)

    models_ok, live_ids, models_err = fetch_live_models(SUMOPOD_BASE_URL, api_key)
    if models_ok:
        gem_ids = [m for m in live_ids if "gemini" in m.lower()]
        cld_ids = [m for m in live_ids if "claude" in m.lower() or "anthropic" in m.lower()]
        cn_ids = [
            m
            for m in live_ids
            if any(k in m.lower() for k in ("qwen", "seed", "doubao", "kimi", "moonshot"))
        ]
        print(
            f"[MODELS] Live={len(live_ids)} | Gemini={gem_ids} | Claude={cld_ids} | China={cn_ids}",
            flush=True,
        )
    else:
        print(
            f"[MODELS] WARNING: GET /v1/models failed ({models_err}); attempting raw candidate IDs.",
            flush=True,
        )

    cards, skipped_notes = load_arbiter_cards(set_a_dir=set_a_dir, session_name=session_name)
    for note in skipped_notes:
        print(f"[CARD-SKIP] {note}", flush=True)
    if not cards:
        raise RuntimeError("No shootout cards loaded.")
    card_summary = " | ".join(f"{c['id']}(exp={c['expected']}, {c['source']})" for c in cards)
    print(f"[CARDS] ({len(cards)} total) {card_summary}", flush=True)

    client = SumoPodClient(
        api_key=api_key,
        base_url=SUMOPOD_BASE_URL,
        user_info_url=SUMOPOD_USER_INFO_URL,
    )

    try:
        warm_ok, warm_codes, warm_ms, bal_before = client.warmup_pool(concurrency=3)
        if bal_before is None or bal_before.get("spend") is None:
            try:
                bal_before = client.fetch_balance(timeout=5.0)
            except Exception:
                bal_before = bal_before or {"ok": False}

        start_bal = bal_before.get("balance") if isinstance(bal_before, dict) else None
        start_spend = bal_before.get("spend") if isinstance(bal_before, dict) else None
        bal_str = f"${float(start_bal):.4f}" if start_bal is not None else "N/A"
        print(f"[WARMUP] ok={warm_ok} codes={warm_codes} {warm_ms}ms | Start Balance={bal_str}\n", flush=True)

        rows: list[dict[str, Any]] = []
        error_details: list[str] = []
        alasan_audit: list[tuple[str, dict[str, Any]]] = []
        total_cards = len(cards)
        total_in_tok = 0
        total_out_tok = 0
        total_thoughts_tok = 0
        total_est_usd = 0.0

        for cfg in configs:
            cand_id = cfg["model_id"]
            effort_lbl = str(cfg["reasoning_effort"] or "-")
            live_id = resolve_live_model_id(cand_id, live_ids, models_ok)
            if live_id is None:
                print(f"-> SKIP {cand_id}: NOT_LISTED in GET /v1/models", flush=True)
                rows.append(
                    {
                        "role": cfg["role"],
                        "model": cand_id,
                        "live_id": "NOT_LISTED",
                        "effort": effort_lbl,
                        "vision_mode": "SKIP",
                        "skipped": True,
                        "pass_count": 0,
                        "total_cards": total_cards,
                        "avg_ms": 999_999,
                        "max_ms": 0,
                        "err_count": 0,
                        "results": {},
                    }
                )
                continue

            reset_model_caps(live_id)
            print(
                f"-> Probing [{cfg['role']}] {live_id} (effort={effort_lbl}, max_tok={cfg['max_tokens']})",
                flush=True,
            )

            per_card: dict[str, dict[str, Any]] = {}
            latencies: list[int] = []
            pass_count = 0
            err_count = 0
            vision_mode = "VIS"

            for idx, card in enumerate(cards):
                if idx > 0 and delay_sec > 0:
                    time.sleep(delay_sec)
                res = probe_single_card(
                    client=client,
                    live_id=live_id,
                    cfg=cfg,
                    card=card,
                    hard_timeout=hard_timeout,
                )
                per_card[card["id"]] = res
                latencies.append(res["ms"])
                if res["ocr_fallback"]:
                    vision_mode = "OCR-FB"
                if res["status"] == "PASS":
                    pass_count += 1
                if res["status"] in ("ERR", "TO"):
                    err_count += 1
                if res.get("err"):
                    error_details.append(f"[{live_id}][{card['id']}] {res['err']}")

                total_in_tok += res["in_tok"]
                total_out_tok += res["out_tok"]
                total_thoughts_tok += res["thoughts"]
                total_est_usd += _estimate_cost_usd(live_id, res["in_tok"], res["out_tok"])

                if res["status"] != "PASS" or res.get("is_session") or card["id"] in ("B01", "A08", "B05"):
                    alasan_audit.append((live_id, res))

                print(
                    f"   [{card['id']}] exp={card['expected']} got={res['letter']} "
                    f"status={res['status']} {res['ms']}ms think={res['thoughts']}"
                    + (" [OCR-FB]" if res["ocr_fallback"] else ""),
                    flush=True,
                )

                if res["status"] == "ERR" and res.get("vision_unsupported") and get_model_caps(live_id).disabled:
                    vision_mode = "NO-VIS"
                    print(
                        f"   [SKIP-REST] {live_id} disabled after unrecoverable Vision error; skipping remaining cards.",
                        flush=True,
                    )
                    break

            avg_ms = int(round(sum(latencies) / len(latencies))) if latencies else 0
            max_ms = max(latencies) if latencies else 0
            rows.append(
                {
                    "role": cfg["role"],
                    "model": cand_id,
                    "live_id": live_id,
                    "effort": effort_lbl,
                    "vision_mode": vision_mode,
                    "skipped": False,
                    "pass_count": pass_count,
                    "total_cards": total_cards,
                    "avg_ms": avg_ms,
                    "max_ms": max_ms,
                    "err_count": err_count,
                    "results": per_card,
                }
            )

        rows.sort(
            key=lambda r: (
                1 if r["skipped"] else 0,
                -r["pass_count"],
                r["avg_ms"],
            )
        )

        card_ids = [c["id"] for c in cards]
        header = (
            f"{'Model':<29} {'Effort':<7} {'Vis':<7} {'Score':<6} {'Avg ms':<7} {'Max ms':<7} "
            + " ".join(f"{cid:<16}" for cid in card_ids)
            + " Errs"
        )
        sep = "=" * len(header)
        print("\n" + sep)
        print("ARBITER-SEAT RANKING (Sorted by Score DESC, Avg ms ASC)")
        print("-" * len(header))
        print(header)
        print("-" * len(header))
        for row in rows:
            if row["skipped"]:
                print(
                    f"{row['model'][:28]:<29} {row['effort'][:6]:<7} {'SKIP':<7} {'SKIP':<6} {'-':<7} {'-':<7} "
                    f"NOT_LISTED in GET /v1/models",
                    flush=True,
                )
                continue
            score_str = f"{row['pass_count']}/{row['total_cards']}"
            cells = " ".join(f"{_format_card_cell(row['results'].get(cid))[:15]:<16}" for cid in card_ids)
            print(
                f"{row['live_id'][:28]:<29} {row['effort'][:6]:<7} {row['vision_mode'][:6]:<7} {score_str:<6} "
                f"{row['avg_ms']:<7} {row['max_ms']:<7} {cells} {row['err_count']}",
                flush=True,
            )
        print(sep)

        bal_after: dict[str, Any] = {}
        try:
            bal_after = client.fetch_balance(timeout=5.0)
        except Exception:
            pass
        end_spend = bal_after.get("spend")
        end_bal = bal_after.get("balance")
        actual_spend_delta: float | None = None
        if start_spend is not None and end_spend is not None:
            actual_spend_delta = round(max(0.0, float(end_spend) - float(start_spend)), 6)

        spend_str = f"${actual_spend_delta:.6f}" if actual_spend_delta is not None else "N/A"
        end_bal_str = f"${float(end_bal):.4f}" if end_bal is not None else "N/A"
        print(
            f"Actual Spend Delta: {spend_str} | End Balance: {end_bal_str} | "
            f"Est Cost: ${total_est_usd:.6f} | Tokens: in={total_in_tok} out={total_out_tok} think={total_thoughts_tok}\n",
            flush=True,
        )

        if error_details:
            print("--- ERROR DETAILS (FULL, NON-TRUNCATED) ---")
            for idx, msg in enumerate(error_details, start=1):
                print(f"{idx}. {msg}")
            print("-------------------------------------------\n", flush=True)

        if alasan_audit:
            print("--- ALASAN & HALLUCINATION AUDIT (B01/A08/B05 + Session + FAIL/TO/ERR) ---")
            for mid, res in alasan_audit:
                reason_line = _collapse_line(res.get("reasoning") or res.get("err") or "(empty)")
                tier = res.get("confidence_tier") or "-"
                print(
                    f"  [{mid}] {res['card_id']} {res['status']} "
                    f"(got={res['letter']}, exp={res['expected']}, {res['ms']}ms, think={res['thoughts']}, {tier}): "
                    f"{reason_line}",
                    flush=True,
                )
            print("--------------------------------------------------------------------------\n", flush=True)

        return {
            "cards": card_ids,
            "rows": rows,
            "error_details": error_details,
            "actual_spend_delta_usd": actual_spend_delta,
            "estimated_cost_usd": round(total_est_usd, 6),
        }
    finally:
        client.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Arbiter-Seat Frontier Shootout on SumoPod AI (Google/Anthropic/China Candidates)"
    )
    parser.add_argument(
        "--set-a-dir",
        default=None,
        help="Root benchmark_soal directory (contains 04.png, 05.png, 08.png and session folders)",
    )
    parser.add_argument(
        "--session",
        default=None,
        help="Optional daily live session subfolder (e.g. 2026-12-01_2012) to include in shootout",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=7.5,
        help="Hard per-card timeout in seconds (default: 7.5)",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.35,
        help="Delay between card calls in seconds (default: 0.35)",
    )
    parser.add_argument(
        "--non-interactive",
        action="store_true",
        help="Fail immediately instead of prompting if SUMOPOD_API_KEY is unset",
    )
    args = parser.parse_args()
    run_probe_arbiter_seat(
        set_a_dir=args.set_a_dir,
        session_name=args.session,
        hard_timeout=float(args.timeout),
        delay_sec=float(args.delay),
        allow_interactive=not args.non_interactive,
    )


if __name__ == "__main__":
    main()
