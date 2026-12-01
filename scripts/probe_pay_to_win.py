#!/usr/bin/env python3
"""Pay-to-Win Cross-Provider Frontier Shootout Probe (Google, Anthropic, OpenAI on 5 hardest cards)."""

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
    render_synthetic_shopee_screen,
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
    reset_model_caps,
)

CANDIDATE_CONFIGS: tuple[dict[str, Any], ...] = (
    # Google (baseline + frontier; excludes >6.5s stalling 3.7-flash / 3.8-flash)
    {"provider": "google", "model_id": "gemini/gemini-3-flash-preview", "reasoning_effort": "low", "max_tokens": 768},
    {"provider": "google", "model_id": "gemini/gemini-4-argon", "reasoning_effort": "low", "max_tokens": 1024},
    {"provider": "google", "model_id": "gemini/gemini-3.5-flash", "reasoning_effort": "low", "max_tokens": 768},
    # Anthropic (no response_format json_object, no reasoning_effort; 1024 tokens avoids length truncation)
    {"provider": "anthropic", "model_id": "claude-sonnet-5-5", "reasoning_effort": None, "max_tokens": 1024},
    {"provider": "anthropic", "model_id": "claude-haiku-4-5", "reasoning_effort": None, "max_tokens": 320},
    # OpenAI
    {"provider": "openai", "model_id": "gpt-5.4", "reasoning_effort": "none", "max_tokens": 320},
    {"provider": "openai", "model_id": "gpt-5.4-mini", "reasoning_effort": "none", "max_tokens": 320},
    {"provider": "openai", "model_id": "gpt-4o", "reasoning_effort": None, "max_tokens": 320},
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


def _find_first_existing(paths: list[Path]) -> Path | None:
    for path in paths:
        if path.exists() and path.is_file():
            return path
    return None


def load_shootout_cards(set_a_dir: str | None = None) -> tuple[list[dict[str, Any]], list[str]]:
    """Load the 5 hardest diagnostic cards: A04, A05, A08 (if present) + synthetic B01, B05."""
    cards: list[dict[str, Any]] = []
    skipped_notes: list[str] = []

    set_a_specs = (
        ("A04", "04.png", GROUND_TRUTH_SET_A[4]["answer"], "Olimpiade RI bulu tangkis"),
        ("A05", "05.png", GROUND_TRUTH_SET_A[5]["answer"], "5 Lilin ditiup"),
        ("A08", "08.png", GROUND_TRUTH_SET_A[8]["answer"], "Bahasa G cipher"),
    )
    for card_id, fname, expected, desc in set_a_specs:
        search_paths: list[Path] = []
        if set_a_dir:
            search_paths.append(Path(set_a_dir) / fname)
        search_paths.extend(
            [
                ROOT_DIR / "benchmark_soal" / fname,
                Path("/content/benchmark_soal") / fname,
            ]
        )
        found = _find_first_existing(search_paths)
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
                "source": f"{found.name} [{crop_info}]",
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
                "source": f"synthetic [{crop_info}]",
                "img_bytes": img_bytes,
                "b64_img": base64.b64encode(img_bytes).decode("ascii"),
            }
        )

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
    """Execute one streaming Reason-First JSON vision call capped at hard_timeout seconds."""
    effort = cfg["reasoning_effort"]
    profile = {
        "thinking_enabled": bool(effort and str(effort).lower() != "none"),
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
            "status": status,
            "letter": letter,
            "ms": ms,
            "thoughts": int(parsed.get("thoughts", 0) or 0),
            "in_tok": int(parsed.get("in_tok", 0) or 0),
            "out_tok": int(parsed.get("out_tok", 0) or 0),
            "reasoning": str(parsed.get("reasoning") or parsed.get("text") or "").strip(),
            "confidence_tier": str(parsed.get("confidence_tier") or ""),
            "truncated_recovery": bool(parsed.get("truncated_recovery", False)),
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
            "status": "TO",
            "letter": p_letter,
            "ms": ms,
            "thoughts": 0,
            "in_tok": 0,
            "out_tok": 0,
            "reasoning": _collapse_line(p_reason),
            "confidence_tier": "TIMEOUT",
            "truncated_recovery": False,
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
                "status": "TO",
                "letter": p_letter,
                "ms": ms,
                "thoughts": 0,
                "in_tok": 0,
                "out_tok": 0,
                "reasoning": _collapse_line(p_reason),
                "confidence_tier": "TIMEOUT",
                "truncated_recovery": False,
                "err": f"Deadline@{ms}ms: {str(exc)}",
            }
        http_code = extract_status_code(exc)
        err_prefix = f"HTTP {http_code}" if http_code else type(exc).__name__
        err_msg = f"{err_prefix}: {str(exc)}"
        return {
            "card_id": card["id"],
            "expected": card["expected"],
            "status": "ERR",
            "letter": "!",
            "ms": ms,
            "thoughts": 0,
            "in_tok": 0,
            "out_tok": 0,
            "reasoning": _collapse_line(err_msg),
            "confidence_tier": "ERROR",
            "truncated_recovery": False,
            "err": err_msg,
        }


def _format_card_cell(res: dict[str, Any]) -> str:
    st = res["status"]
    if st in ("PASS", "FAIL"):
        flag = "*" if res.get("truncated_recovery") else ""
        return f"{st} {res['letter']}{flag} {res['ms']}ms"
    if st == "TO":
        hint = f"({res['letter']})" if res["letter"] in ("A", "B", "C", "D") else "?"
        return f"TO {hint} {res['ms']}ms"
    return f"ERR {res['ms']}ms"


def run_probe_pay_to_win(
    configs: tuple[dict[str, Any], ...] = CANDIDATE_CONFIGS,
    set_a_dir: str | None = None,
    hard_timeout: float = 7.5,
    delay_sec: float = 0.35,
    allow_interactive: bool = True,
) -> dict[str, Any]:
    """Run the 5-card cross-provider Pay-to-Win frontier shootout on SumoPod AI."""
    api_key = load_api_key(allow_interactive=allow_interactive)

    print("=" * 144, flush=True)
    print("PAY-TO-WIN FRONTIER TRI-ENSEMBLE SHOOTOUT (5 Hardest Cards | search_mode='off')", flush=True)
    print(
        f"Runtime: {'Google Colab' if is_colab() else 'Localhost'} | Base URL: {SUMOPOD_BASE_URL} | "
        f"Hard Timeout: {hard_timeout:.1f}s",
        flush=True,
    )
    print("=" * 144, flush=True)

    models_ok, live_ids, models_err = fetch_live_models(SUMOPOD_BASE_URL, api_key)
    if models_ok:
        gem_ids = [m for m in live_ids if "gemini" in m.lower()]
        cld_ids = [m for m in live_ids if "claude" in m.lower() or "anthropic" in m.lower()]
        gpt_ids = [m for m in live_ids if "gpt" in m.lower() or m.lower().startswith("o")]
        print(
            f"[MODELS] Live={len(live_ids)} | Google={gem_ids} | Anthropic={cld_ids} | OpenAI={gpt_ids}",
            flush=True,
        )
    else:
        print(
            f"[MODELS] WARNING: GET /v1/models failed ({models_err}); attempting candidate IDs directly.",
            flush=True,
        )

    cards, skipped_notes = load_shootout_cards(set_a_dir=set_a_dir)
    for note in skipped_notes:
        print(f"[CARD-SKIP] {note}", flush=True)
    if not cards:
        raise RuntimeError("No shootout cards loaded.")
    card_summary = " | ".join(f"{c['id']}(exp={c['expected']}, {c['source']})" for c in cards)
    print(f"[CARDS] {card_summary}", flush=True)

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
                        "model": cand_id,
                        "live_id": "NOT_LISTED",
                        "effort": effort_lbl,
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
            print(f"-> Probing [{cfg['provider']}] {live_id} (effort={effort_lbl}, max_tok={cfg['max_tokens']})", flush=True)

            per_card: dict[str, dict[str, Any]] = {}
            latencies: list[int] = []
            pass_count = 0
            err_count = 0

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

                if res["status"] != "PASS" or card["id"] in ("B01", "A08", "B05"):
                    alasan_audit.append((live_id, res))

                print(
                    f"   [{card['id']}] exp={card['expected']} got={res['letter']} "
                    f"status={res['status']} {res['ms']}ms think={res['thoughts']}",
                    flush=True,
                )

            avg_ms = int(round(sum(latencies) / len(latencies))) if latencies else 0
            max_ms = max(latencies) if latencies else 0
            rows.append(
                {
                    "model": cand_id,
                    "live_id": live_id,
                    "effort": effort_lbl,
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

        card_ids = [c["id"] for c in cards]
        header = (
            f"{'Model':<30} {'Effort':<7} {'Score':<6} {'Avg ms':<7} {'Max ms':<7} "
            + " ".join(f"{cid:<16}" for cid in card_ids)
            + " Errs"
        )
        sep = "=" * len(header)
        print("\n" + sep)
        print("PAY-TO-WIN FRONTIER RANKING (Sorted by Score DESC, Avg ms ASC)")
        print("-" * len(header))
        print(header)
        print("-" * len(header))
        for row in rows:
            if row["skipped"]:
                print(
                    f"{row['model'][:29]:<30} {row['effort'][:6]:<7} {'SKIP':<6} {'-':<7} {'-':<7} "
                    f"NOT_LISTED in GET /v1/models",
                    flush=True,
                )
                continue
            score_str = f"{row['pass_count']}/{row['total_cards']}"
            cells = " ".join(f"{_format_card_cell(row['results'][cid])[:15]:<16}" for cid in card_ids)
            print(
                f"{row['live_id'][:29]:<30} {row['effort'][:6]:<7} {score_str:<6} "
                f"{row['avg_ms']:<7} {row['max_ms']:<7} {cells} {row['err_count']}",
                flush=True,
            )
        print(sep)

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
            print("--- ALASAN & HALLUCINATION AUDIT (B01/A08/B05 + FAIL/TO/ERR) ---")
            for mid, res in alasan_audit:
                reason_line = _collapse_line(res.get("reasoning") or res.get("err") or "(empty)")
                tier = res.get("confidence_tier") or "-"
                print(
                    f"  [{mid}] {res['card_id']} {res['status']} "
                    f"(got={res['letter']}, exp={res['expected']}, {res['ms']}ms, think={res['thoughts']}, {tier}): "
                    f"{reason_line}",
                    flush=True,
                )
            print("----------------------------------------------------------------\n", flush=True)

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
        description="Pay-to-Win Cross-Provider Frontier Shootout on SumoPod AI (5 Hardest Cards)"
    )
    parser.add_argument(
        "--set-a-dir",
        default=None,
        help="Optional directory containing benchmark_soal PNGs (04.png, 05.png, 08.png)",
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
    run_probe_pay_to_win(
        set_a_dir=args.set_a_dir,
        hard_timeout=float(args.timeout),
        delay_sec=float(args.delay),
        allow_interactive=not args.non_interactive,
    )


if __name__ == "__main__":
    main()
