#!/usr/bin/env python3
"""Run Multi-Session Shopee 12.12 Regression Suite or scaffold session manifests."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from quiz_assistant.benchmark import init_session_manifest, print_stability_report, run_dual_benchmark
from quiz_assistant.config import (
    DEFAULT_PROFILE,
    DEFAULT_SEARCH_MODE,
    MODEL_PROFILES,
    SEARCH_MODES,
    load_api_key,
    resolve_profile_key,
)
from quiz_assistant.solver import QuizSolver
from quiz_assistant.sumopod_client import SumoPodClient


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Shopee 12.12 Multi-Session Regression Suite")
    parser.add_argument(
        "--set",
        dest="which",
        choices=["all", "a", "b", "both", "live"],
        default="all",
        help="Suite to run (default: all = Set A live sessions + Set B; a/live = Set A live sessions; b = Set B synthetic; both/all = Set A + Set B)",
    )
    parser.add_argument(
        "--session",
        default=None,
        help="Run only one daily live session folder (e.g. 2026-12-01_2012 or full path)",
    )
    parser.add_argument(
        "--init-manifest",
        dest="init_manifest",
        default=None,
        help="Scaffold/top up manifest.json with OCR previews for a session folder and exit",
    )
    parser.add_argument(
        "--profile",
        default=DEFAULT_PROFILE,
        choices=list(MODEL_PROFILES.keys()),
        help="Quiz profile (valid: eco_smart | pay_to_win)",
    )
    parser.add_argument(
        "--search-mode",
        default=DEFAULT_SEARCH_MODE,
        choices=list(SEARCH_MODES),
    )
    parser.add_argument("--set-a-dir", default=None, help="Root benchmark_soal directory")
    parser.add_argument("--delay", type=float, default=1.5, help="Delay between benchmark cards (seconds)")
    parser.add_argument("--no-crop", action="store_true", help="Disable white-card auto-crop")
    parser.add_argument("--no-smoke-test", action="store_true", help="Skip 1-card smoke test")
    parser.add_argument(
        "--dump-crops",
        dest="dump_crops",
        default=None,
        help="Optional directory to save cropped/enhanced Vision JPEGs for inspection",
    )
    parser.add_argument(
        "--dry-run-crops",
        action="store_true",
        help="Run ONLY crop + contrast enhancement + local OCR guard without calling SumoPod API",
    )
    parser.add_argument(
        "--force-vision",
        action="store_true",
        help="Force multimodal VISION payload on all cards even when OCR is complete (disables Text-First)",
    )
    parser.add_argument(
        "--repeat",
        type=int,
        default=1,
        help="Run benchmark N back-to-back times and report run-to-run Flip Rate (default: 1)",
    )
    parser.add_argument(
        "--stability-check",
        action="store_true",
        help="Shortcut for --repeat 2 to verify run-to-run stability and Flip Rate",
    )
    args = parser.parse_args()

    if args.init_manifest:
        init_session_manifest(args.init_manifest)
        return

    if args.dry_run_crops:
        run_dual_benchmark(
            solver=None,
            which=args.which,
            profile_key=resolve_profile_key(args.profile),
            search_mode=args.search_mode,
            benchmark_dir=args.set_a_dir,
            auto_crop=not args.no_crop,
            delay_sec=0.0,
            smoke_test=False,
            session_name=args.session,
            dump_crops_dir=args.dump_crops,
            dry_run_crops=True,
        )
        return

    repeat_runs = max(1, int(args.repeat or 1))
    if args.stability_check:
        repeat_runs = max(repeat_runs, 2)

    api_key = load_api_key(allow_interactive=True)
    client = SumoPodClient(api_key=api_key)
    solver = QuizSolver(client=client)
    try:
        run_summaries: list[dict] = []
        for pass_idx in range(1, repeat_runs + 1):
            if repeat_runs > 1:
                print(f"\n[STABILITY PASS {pass_idx}/{repeat_runs}]", flush=True)
            res = run_dual_benchmark(
                solver=solver,
                which=args.which,
                profile_key=resolve_profile_key(args.profile),
                search_mode=args.search_mode,
                benchmark_dir=args.set_a_dir,
                auto_crop=not args.no_crop,
                delay_sec=args.delay,
                smoke_test=(not args.no_smoke_test) and (pass_idx == 1),
                session_name=args.session,
                dump_crops_dir=args.dump_crops if pass_idx == 1 else None,
                dry_run_crops=False,
                force_vision=args.force_vision,
            )
            run_summaries.append(res)
        if repeat_runs >= 2:
            print_stability_report(run_summaries)
    finally:
        client.close()


if __name__ == "__main__":
    main()
