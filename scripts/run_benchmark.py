#!/usr/bin/env python3
"""Run the Dual Benchmark Suite (Set A recorded cards + Set B 15 unseen synthetic cards)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from quiz_assistant.benchmark import run_dual_benchmark
from quiz_assistant.config import (
    DEFAULT_PROFILE,
    DEFAULT_SEARCH_MODE,
    MODEL_PROFILES,
    PROFILE_ALIASES,
    SEARCH_MODES,
    load_api_key,
    resolve_profile_key,
)
from quiz_assistant.solver import QuizSolver
from quiz_assistant.sumopod_client import SumoPodClient


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Shopee 12.12 Dual Benchmark Suite")
    parser.add_argument("--set", dest="which", choices=["a", "b", "both"], default="both")
    parser.add_argument(
        "--profile",
        default=DEFAULT_PROFILE,
        choices=list(MODEL_PROFILES.keys()) + list(PROFILE_ALIASES.keys()),
    )
    parser.add_argument(
        "--search-mode",
        default=DEFAULT_SEARCH_MODE,
        choices=list(SEARCH_MODES),
    )
    parser.add_argument("--set-a-dir", default=None, help="Directory with Set A screenshots")
    parser.add_argument("--delay", type=float, default=1.5, help="Delay between benchmark cards (seconds)")
    parser.add_argument("--no-crop", action="store_true", help="Disable white-card auto-crop")
    parser.add_argument("--no-smoke-test", action="store_true", help="Skip 1-card smoke test")
    args = parser.parse_args()

    api_key = load_api_key(allow_interactive=True)
    client = SumoPodClient(api_key=api_key)
    solver = QuizSolver(client=client)
    try:
        run_dual_benchmark(
            solver=solver,
            which=args.which,
            profile_key=resolve_profile_key(args.profile),
            search_mode=args.search_mode,
            benchmark_dir=args.set_a_dir,
            auto_crop=not args.no_crop,
            delay_sec=args.delay,
            smoke_test=not args.no_smoke_test,
        )
    finally:
        client.close()


if __name__ == "__main__":
    main()
