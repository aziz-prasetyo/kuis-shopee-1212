#!/usr/bin/env python3
"""Low-cost 7-card Text-First shootout across 15 cheap & discounted SumoPod models (< $0.025)."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Any

import httpx
from PIL import Image

ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from quiz_assistant.benchmark import (
    UNSEEN_SET_B,
    render_synthetic_shopee_screen,
    resolve_live_card_path,
)
from quiz_assistant.config import (
    CONNECT_TIMEOUT_SEC,
    SUMOPOD_BASE_URL,
    SUMOPOD_USER_INFO_URL,
    get_model_spec,
    is_sumopod_night_window,
    load_api_key,
    resolve_time_aware_model,
)
from quiz_assistant.ocr_guard import extract_structured_card_ocr
from quiz_assistant.prompts import build_text_quiz_user_prompt
from quiz_assistant.sumopod_client import (
    CallProgress,
    SumoPodClient,
    extract_partial_stream_answer,
    extract_status_code,
    reset_model_caps,
)

# 15 Cheap & Discounted Candidates across Tiers A, B, and C
CHEAP_SMART_CANDIDATES: tuple[dict[str, Any], ...] = (
    # Tier A: Pro/Flagship Discounted
    {"tier": "A", "model_id": "hy4", "effort": None, "max_tokens": 512, "in_1m": 0.417, "out_1m": 1.25},
    {"tier": "A", "model_id": "qwen4-max", "effort": None, "max_tokens": 512, "in_1m": 0.75, "out_1m": 2.25},
    {"tier": "A", "model_id": "deepseek-v4-pro", "effort": None, "max_tokens": 512, "in_1m": 0.66, "out_1m": 1.98},
    {
        "tier": "A",
        "model_id": "gemini/gemini-3-flash-preview",
        "effort": "low",
        "max_tokens": 512,
        "in_1m": 0.50,
        "out_1m": 3.00,
    },
    {"tier": "A", "model_id": "seed-2-0-pro", "effort": None, "max_tokens": 512, "in_1m": 0.50, "out_1m": 3.00},
    {"tier": "A", "model_id": "mimo-v2.6-pro", "effort": None, "max_tokens": 512, "in_1m": 0.435, "out_1m": 0.87},
    {"tier": "A", "model_id": "qwen3.7-plus", "effort": None, "max_tokens": 512, "in_1m": 0.32, "out_1m": 1.28},
    # Tier B: Fast & Cheap
    {"tier": "B", "model_id": "claude-haiku-5-5", "effort": None, "max_tokens": 512, "in_1m": 0.10, "out_1m": 0.50},
    {
        "tier": "B",
        "model_id": "deepseek-v4.1-flash:auto",
        "effort": "low",
        "max_tokens": 512,
        "in_1m": 0.15,
        "out_1m": 0.60,
    },
    {"tier": "B", "model_id": "qwen3.8-flash", "effort": None, "max_tokens": 384, "in_1m": 0.15, "out_1m": 0.47},
    {"tier": "B", "model_id": "MiniMax-M3.1-Flash", "effort": None, "max_tokens": 384, "in_1m": 0.15, "out_1m": 0.60},
    {"tier": "B", "model_id": "gpt-5.6-luna", "effort": "low", "max_tokens": 512, "in_1m": 0.20, "out_1m": 1.20},
    {
        "tier": "B",
        "model_id": "gemini/gemini-3.1-flash-lite",
        "effort": "low",
        "max_tokens": 512,
        "in_1m": 0.25,
        "out_1m": 1.50,
    },
    # Tier C: Ultra-Cheap Wildcards
    {"tier": "C", "model_id": "hy4-flash", "effort": None, "max_tokens": 384, "in_1m": 0.035, "out_1m": 0.14},
    {"tier": "C", "model_id": "glm-5.3-flash", "effort": None, "max_tokens": 384, "in_1m": 0.015, "out_1m": 0.25},
)


def fetch_live_model_ids(api_key: str) -> tuple[bool, list[str], str]:
    """Fetch GET /v1/models cleanly so missing models can be skipped without erroring."""
    url = f"{SUMOPOD_BASE_URL}/models"
    try:
        with httpx.Client(timeout=httpx.Timeout(connect=CONNECT_TIMEOUT_SEC, read=5.0, write=2.0, pool=2.0)) as http:
            resp = http.get(url, headers={"Authorization": f"Bearer {api_key}"})
        if resp.status_code != 200:
            return False, [], f"HTTP {resp.status_code}: {resp.text[:160]}"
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
        return False, [], f"{type(exc).__name__}: {str(exc)[:140]}"


def resolve_live_model_id(
    candidate: str,
    live_ids: list[str],
    models_endpoint_ok: bool,
) -> str | None:
    """Resolve time-aware candidate ID against live /v1/models."""
    resolved = resolve_time_aware_model(candidate)
    if not models_endpoint_ok:
        return resolved
    if resolved in live_ids:
        return resolved
    low_map = {m.lower(): m for m in live_ids}
    if resolved.lower() in low_map:
        return low_map[resolved.lower()]
    tail = resolved.split("/")[-1].lower()
    for mid in live_ids:
        if mid.lower().split("/")[-1] == tail:
            return mid
    return None


def load_cheap_smart_cards(set_a_dir: str | None = None) -> tuple[list[dict[str, Any]], list[str]]:
    """Load the 7 hardest Text-First diagnostic cards (L04, L05, L08, L06, L10, B01, B05)."""
    cards: list[dict[str, Any]] = []
    skipped: list[str] = []

    live_specs = (
        ("L04", "2026-11-30_1212", "04.png", "A", "Olimpiade RI bulu tangkis"),
        ("L05", "2026-11-30_1212", "05.png", "C", "5 Lilin ditiup"),
        ("L08", "2026-11-30_1212", "08.png", "D", "Bahasa G cipher"),
        ("L06", "2026-12-01_2012", "06.png", "C", "Tumbuhan rendah hati (Akar)"),
        ("L10", "2026-12-01_2012", "10.png", "C", "Rp50.000 / 16 lembar"),
    )
    for card_id, pref_sess, fname, expected, desc in live_specs:
        found = resolve_live_card_path(fname, preferred_session=pref_sess, benchmark_dir=set_a_dir)
        if found is None:
            skipped.append(f"{card_id}: {pref_sess}/{fname} not found")
            continue
        with Image.open(found) as im:
            rgb = im.convert("RGB")
            struct = extract_structured_card_ocr(rgb)
        if not (struct.question and all(struct.options.get(k) for k in ("A", "B", "C", "D"))):
            skipped.append(f"{card_id}: incomplete OCR ({struct.question[:40]})")
            continue
        text_prompt = build_text_quiz_user_prompt(struct.question, struct.options)
        cards.append(
            {
                "id": card_id,
                "expected": expected,
                "desc": desc,
                "source": f"{found.parent.name}/{found.name}",
                "text_prompt": text_prompt,
                "ocr_ms": struct.ocr_ms,
            }
        )

    set_b_by_id = {item["id"]: item for item in UNSEEN_SET_B}
    for card_id, desc in (("B01", "Lirik Tulus"), ("B05", "KBBI Apotek")):
        item = set_b_by_id[card_id]
        screen = render_synthetic_shopee_screen(item)
        struct = extract_structured_card_ocr(screen)
        q_txt = struct.question or item["question"]
        opts = struct.options if all(struct.options.get(k) for k in ("A", "B", "C", "D")) else item["options"]
        text_prompt = build_text_quiz_user_prompt(q_txt, opts)
        cards.append(
            {
                "id": card_id,
                "expected": item["answer"],
                "desc": desc,
                "source": "synthetic",
                "text_prompt": text_prompt,
                "ocr_ms": struct.ocr_ms,
            }
        )

    return cards, skipped


def _estimate_card_cost(spec_entry: dict[str, Any], in_tok: int, out_tok: int) -> float:
    in_p = float(spec_entry.get("in_1m", 0.30))
    out_p = float(spec_entry.get("out_1m", 1.50))
    in_t = in_tok if in_tok > 0 else 420
    out_t = out_tok if out_tok > 0 else 45
    return (in_t * in_p + out_t * out_p) / 1_000_000.0


def run_probe_cheap_smart(
    set_a_dir: str | None = None,
    hard_timeout: float = 6.5,
    allow_interactive: bool = True,
) -> dict[str, Any]:
    """Execute the 15-model x 7-card Text-First shootout with fault-tolerant spend tracking."""
    cards, skipped_cards = load_cheap_smart_cards(set_a_dir=set_a_dir)
    if skipped_cards:
        print(f"[WARN] Skipped cards: {skipped_cards}", flush=True)
    if not cards:
        raise RuntimeError("No target cards loaded for probe_cheap_smart.")

    api_key = load_api_key(allow_interactive=allow_interactive)
    night_flag = is_sumopod_night_window()
    models_ok, live_ids, models_err = fetch_live_model_ids(api_key)
    print(
        f"[CATALOG] GET /v1/models: {'OK (' + str(len(live_ids)) + ' models)' if models_ok else 'FAIL (' + models_err + ')'} "
        f"| WIB Night Window (20:05-07:55): {night_flag}",
        flush=True,
    )

    client = SumoPodClient(
        api_key=api_key,
        base_url=SUMOPOD_BASE_URL,
        user_info_url=SUMOPOD_USER_INFO_URL,
    )
    try:
        warm_ok, warm_codes, warm_ms, bal_before = client.warmup_pool(concurrency=2)
        if bal_before is None or bal_before.get("balance") is None:
            try:
                bal_before = client.fetch_balance(timeout=5.0)
            except Exception:
                bal_before = bal_before or {}
        start_bal = float(bal_before["balance"]) if (isinstance(bal_before, dict) and bal_before.get("balance") is not None) else None
        start_spend = float(bal_before["spend"]) if (isinstance(bal_before, dict) and bal_before.get("spend") is not None) else None
        bal_str = f"${start_bal:.4f}" if start_bal is not None else "N/A"
        print(f"[WARMUP] ok={warm_ok} codes={warm_codes} {warm_ms}ms | Start Balance={bal_str}\n", flush=True)

        summary_rows: list[dict[str, Any]] = []
        skipped_models: list[str] = []
        audit_cards = {"B01", "L08", "L06", "L10"}

        for cand in CHEAP_SMART_CANDIDATES:
            raw_id = cand["model_id"]
            live_id = resolve_live_model_id(raw_id, live_ids, models_ok)
            if live_id is None:
                skipped_models.append(f"{raw_id} (absent from /v1/models)")
                print(f"[SKIP] {raw_id} not listed in /v1/models", flush=True)
                continue

            reset_model_caps(live_id)
            spec = get_model_spec(live_id)
            effort = cand.get("effort")
            profile = {
                "thinking_enabled": bool(spec.get("supports_thinking_extra_body", False)) and ("v4-pro" not in live_id.lower()),
                "reasoning_effort": effort,
                "max_tokens": int(cand["max_tokens"]),
                "use_json_schema": False,
                "stream": True,
                "read_timeout_sec": hard_timeout,
                "hard_deadline_sec": hard_timeout,
            }

            print(
                f"=== Probing [{cand['tier']}] {live_id} (${cand['in_1m']:.3f}/${cand['out_1m']:.2f} per 1M) ===",
                flush=True,
            )
            card_marks: list[str] = []
            latencies: list[int] = []
            card_costs: list[float] = []
            audits: list[str] = []
            score = 0
            errs = 0

            for idx_c, card in enumerate(cards):
                prog = CallProgress(model_id=live_id)
                t0 = time.time()
                got = "ERR"
                reason = ""
                err_msg = ""
                in_tok = 0
                out_tok = 0
                try:
                    res = client.complete_quiz(
                        model_id=live_id,
                        img_bytes=None,
                        profile=profile,
                        search_mode="off",
                        hard_deadline=t0 + hard_timeout,
                        fresh_connection=(idx_c == 0),
                        progress=prog,
                        text_prompt=card["text_prompt"],
                    )
                    got = str(res.get("letter") or "ERR")
                    reason = str(res.get("reasoning") or "")
                    in_tok = int(res.get("in_tok") or 0)
                    out_tok = int(res.get("out_tok") or 0)
                except Exception as exc:
                    snap = prog.snapshot()
                    partial = extract_partial_stream_answer(snap["content_buf"], snap["reasoning_buf"])
                    if partial and partial.get("letter") in ("A", "B", "C", "D"):
                        got = str(partial["letter"])
                        reason = str(partial.get("reasoning") or "partial-recovery")
                    else:
                        code = extract_status_code(exc)
                        err_msg = f"{code or type(exc).__name__}: {str(exc)[:80]}"
                        errs += 1

                ms = int((time.time() - t0) * 1000)
                latencies.append(ms)
                card_costs.append(_estimate_card_cost(cand, in_tok, out_tok))
                passed = got == card["expected"]
                if passed:
                    score += 1
                    mark = f"{card['id']}:{got}"
                elif got == "ERR":
                    mark = f"{card['id']}:ERR"
                else:
                    mark = f"{card['id']}:{got}!"
                card_marks.append(mark)
                print(
                    f"  {card['id']} exp={card['expected']} got={got} ({'PASS' if passed else ('ERR' if got == 'ERR' else 'FAIL')}) "
                    f"{ms}ms | {err_msg or reason[:90]}",
                    flush=True,
                )
                if (card["id"] in audit_cards) or (not passed):
                    note = err_msg if got == "ERR" else (reason or "-")
                    audits.append(f"  - {card['id']} ({got}/{card['expected']}): {note[:110]}")
                time.sleep(0.15)

            avg_ms = int(round(sum(latencies) / max(1, len(latencies))))
            max_ms = max(latencies) if latencies else 0
            est_35 = sum(card_costs) / max(1, len(card_costs)) * 35.0
            summary_rows.append(
                {
                    "model": live_id,
                    "raw_id": raw_id,
                    "price_str": f"${cand['in_1m']:.3f}/{cand['out_1m']:.2f}",
                    "score": score,
                    "total": len(cards),
                    "avg_ms": avg_ms,
                    "max_ms": max_ms,
                    "est_35": est_35,
                    "marks": " ".join(card_marks),
                    "errs": errs,
                    "audits": audits,
                }
            )

        summary_rows.sort(key=lambda r: (-r["score"], r["avg_ms"], r["est_35"]))

        print("\n" + "=" * 140)
        print("CHEAP & DISCOUNTED TEXT-FIRST SHOOTOUT (7 HARDEST CARDS)")
        print("-" * 140)
        print(
            f"{'Model':<30} {'$/1M(In/Out)':<14} {'Score':<8} {'Avg ms':<8} {'Max ms':<8} "
            f"{'Est$/35Q':<10} {'7 Card Results':<48} {'Errs'}"
        )
        print("-" * 140)
        for r in summary_rows:
            score_str = f"{r['score']}/{r['total']}"
            est_str = f"${r['est_35']:.4f}"
            print(
                f"{r['model'][:29]:<30} {r['price_str']:<14} {score_str:<8} "
                f"{r['avg_ms']:<8} {r['max_ms']:<8} {est_str:<10} {r['marks'][:47]:<48} {r['errs']}"
            )
        print("=" * 140)

        print("\n--- 1-LINE ALASAN AUDIT (B01, L08, L06, L10, + FAIL/ERR) ---")
        for r in summary_rows:
            print(f"[{r['model']}] ({r['score']}/{r['total']}, avg={r['avg_ms']}ms):")
            for line in r["audits"]:
                print(line)

        if skipped_models:
            print("\nSkipped (not in /v1/models): " + ", ".join(skipped_models))

        end_bal: float | None = None
        end_spend: float | None = None
        try:
            bal_after = client.fetch_balance(timeout=5.0)
            if isinstance(bal_after, dict):
                if bal_after.get("balance") is not None:
                    end_bal = float(bal_after["balance"])
                if bal_after.get("spend") is not None:
                    end_spend = float(bal_after["spend"])
        except Exception:
            pass

        if start_spend is not None and end_spend is not None:
            delta = max(0.0, end_spend - start_spend)
            print(f"\nActual Spend Delta: ${delta:.5f} (StartBal={bal_str}, EndBal={'$' + f'{end_bal:.4f}' if end_bal is not None else 'N/A'})")
        elif start_bal is not None and end_bal is not None:
            delta = max(0.0, start_bal - end_bal)
            print(f"\nActual Spend Delta: ${delta:.5f} (Start=${start_bal:.4f}, End=${end_bal:.4f})")
        else:
            print("\nActual Spend Delta: N/A (/v2/user/info unavailable)")

        return {
            "cards": len(cards),
            "ranked": summary_rows,
            "skipped_models": skipped_models,
        }
    finally:
        client.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Cheap & Discounted Text-First SumoPod Shootout (15 Candidates x 7 Hardest Cards)"
    )
    parser.add_argument("--set-a-dir", default=None, help="Root benchmark_soal directory")
    parser.add_argument("--timeout", type=float, default=6.5, help="Per-card hard timeout seconds (default: 6.5)")
    parser.add_argument(
        "--dry-run-cards",
        action="store_true",
        help="Verify all 7 target cards load with clean Text-First prompts without calling API",
    )
    args = parser.parse_args()

    if args.dry_run_cards:
        cards, skipped = load_cheap_smart_cards(set_a_dir=args.set_a_dir)
        print(f"[DRY-RUN-CARDS] Loaded {len(cards)}/7 cards | skipped={skipped}", flush=True)
        for c in cards:
            one_line = " | ".join(c["text_prompt"].splitlines())
            print(f"  {c['id']} ({c['source']}, exp={c['expected']}, ocr={c['ocr_ms']}ms): {one_line}", flush=True)
        return

    run_probe_cheap_smart(set_a_dir=args.set_a_dir, hard_timeout=args.timeout, allow_interactive=True)


if __name__ == "__main__":
    main()
