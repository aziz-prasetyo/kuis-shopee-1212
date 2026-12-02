#!/usr/bin/env python3
"""Run the Shopee 12.12 Quiz Assistant web server locally (or with optional Cloudflare tunnel)."""

from __future__ import annotations

import argparse
import socket
import sys
import threading
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from quiz_assistant.config import (
    CAPTURE_POLL_MS,
    DEFAULT_PROFILE,
    DEFAULT_SEARCH_MODE,
    MODEL_PROFILES,
    SEARCH_MODES,
    STABLE_CONSECUTIVE_FRAMES,
    TRANSITION_SETTLE_MS,
    load_api_key,
    resolve_profile_key,
)
from quiz_assistant.server import create_app
from quiz_assistant.solver import QuizSolver
from quiz_assistant.sumopod_client import SumoPodClient
from quiz_assistant.tunnel import run_cloudflare_tunnel


def _pick_free_port(requested: int) -> int:
    if requested > 0:
        return requested
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def main() -> None:
    parser = argparse.ArgumentParser(description="Start Kuis Shopee 12.12 Assistant web server")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=5000, help="Port (0 for ephemeral free port)")
    parser.add_argument(
        "--profile",
        default=DEFAULT_PROFILE,
        choices=list(MODEL_PROFILES.keys()),
        help="Default quiz profile (eco_smart | pay_to_win)",
    )
    parser.add_argument(
        "--search-mode",
        default=DEFAULT_SEARCH_MODE,
        choices=list(SEARCH_MODES),
        help="Default web search policy",
    )
    parser.add_argument(
        "--tunnel",
        action="store_true",
        help="Also start a Cloudflare Quick Tunnel (HTTPS public URL)",
    )
    args = parser.parse_args()

    api_key = load_api_key(allow_interactive=True)
    client = SumoPodClient(api_key=api_key)
    solver = QuizSolver(client=client)

    try:
        ok_w, codes_w, ms_w, bal = client.warmup_pool()
    except Exception as exc:
        ok_w, codes_w, ms_w, bal = False, [type(exc).__name__], 0, None
    bal_str = (
        f"${float(bal['balance']):.4f} (budget=${bal.get('max_budget')}, spend=${bal.get('spend')})"
        if (isinstance(bal, dict) and bal.get("balance") is not None)
        else "N/A"
    )
    warm_status = "OK" if ok_w else f"WARN ({codes_w})"
    print(f"[WARMUP] TLS Pool: {warm_status} ({ms_w}ms) | Saldo SumoPod: {bal_str}", flush=True)

    prof_key = resolve_profile_key(args.profile)
    port = _pick_free_port(args.port)
    app, token, _ = create_app(
        solver=solver,
        default_profile=prof_key,
        default_search_mode=args.search_mode,
    )

    local_url = f"http://{args.host}:{port}/?t={token}"
    print("\n============================================================", flush=True)
    print("ASISTEN KUIS 12.12 — SUMOPOD MULTI-MODEL AI (LOCAL SERVER)", flush=True)
    print(f"Profil Default : {prof_key} ({MODEL_PROFILES[prof_key]['label']})", flush=True)
    print(f"Search Mode    : {args.search_mode}", flush=True)
    print(
        f"Settle Window  : {TRANSITION_SETTLE_MS}ms ({STABLE_CONSECUTIVE_FRAMES} frames @ {CAPTURE_POLL_MS}ms)",
        flush=True,
    )
    print(f"Buka di browser:\n{local_url}", flush=True)
    print("============================================================\n", flush=True)

    if args.tunnel:
        threading.Thread(
            target=lambda: app.run(host="127.0.0.1", port=port, threaded=True, use_reloader=False),
            daemon=True,
        ).start()
        run_cloudflare_tunnel(
            port=port,
            session_token=token,
            profile_label=MODEL_PROFILES[prof_key]["label"],
        )
    else:
        try:
            app.run(host=args.host, port=port, threaded=True, use_reloader=False)
        except KeyboardInterrupt:
            print("\nServer dihentikan.", flush=True)
        finally:
            client.close()


if __name__ == "__main__":
    main()
