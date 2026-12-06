"""Unified CLI launcher for the Kuis Shopee 12.12 Quiz Assistant."""

from __future__ import annotations

import argparse
import errno
import logging
import os
import platform
import re
import shutil
import socket
import subprocess
import threading
import webbrowser
from typing import Any

import flask.cli
from dotenv import load_dotenv

from .config import (
    DEFAULT_PROFILE,
    DEFAULT_SEARCH_MODE,
    MODEL_PROFILES,
    VALID_PROFILES,
    load_api_key,
    resolve_profile_key,
    resolve_transition_settle_ms,
)
from .server import create_app, serve_app
from .solver import QuizSolver
from .sumopod_client import SumoPodClient
from .tunnel import run_cloudflare_tunnel


def _sanitize_status_codes(codes: list[Any] | None) -> str:
    """Keep only HTTP status integers or short alphanumeric exception names."""
    if not codes:
        return "ERR"
    safe: list[str] = []
    for item in codes[:4]:
        if isinstance(item, int):
            safe.append(str(item))
            continue
        txt = str(item).strip()
        if not txt or "@" in txt or "=" in txt or " " in txt:
            continue
        cleaned = re.sub(r"[^A-Za-z0-9_.\-]", "", txt)
        if cleaned:
            safe.append(cleaned[:32])
    return ",".join(safe) if safe else "ERR"


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser for the unified quiz server CLI."""
    parser = argparse.ArgumentParser(
        prog="quiz",
        description="Start the SumoPod Kuis Shopee 12.12 AI Assistant server.",
    )
    parser.add_argument(
        "--dday",
        action="store_true",
        help="Shortcut for --profile pay_to_win (Live D-Day 3-Vendor Ensemble).",
    )
    parser.add_argument(
        "-p",
        "--profile",
        choices=list(VALID_PROFILES),
        default=None,
        help="Override active quiz profile (eco_smart | pay_to_win).",
    )
    parser.add_argument(
        "-s",
        "--search",
        choices=["off", "auto"],
        default=None,
        help="Override web search mode (off | auto).",
    )
    parser.add_argument(
        "--settle-ms",
        type=int,
        default=None,
        help="Override card transition settle window in ms (clamped to 150-500).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=5000,
        help="Local HTTP port (default: 5000; 0 picks an ephemeral free port).",
    )
    parser.add_argument(
        "--host",
        default="0.0.0.0",
        help="Bind host (default: 0.0.0.0 for WSL2 -> Windows forwarding).",
    )
    parser.add_argument(
        "--tunnel",
        action="store_true",
        help="Expose local server via Cloudflare Quick Tunnel (HTTPS).",
    )
    parser.add_argument(
        "--no-warmup",
        action="store_true",
        help="Skip TLS pool warmup and balance check on startup.",
    )
    parser.add_argument(
        "--open",
        action="store_true",
        help="Best-effort open the tokenized URL in your default browser.",
    )
    return parser


def parse_cli_args(
    argv: list[str] | None = None,
    *,
    load_env: bool = True,
) -> argparse.Namespace:
    """Parse CLI flags merged with .env defaults and safety clamps."""
    if load_env:
        load_dotenv(override=False)

    env_profile = (os.getenv("QUIZ_DEFAULT_PROFILE", DEFAULT_PROFILE) or "").strip()
    if env_profile not in VALID_PROFILES:
        env_profile = DEFAULT_PROFILE

    env_search = (os.getenv("QUIZ_SEARCH_MODE", DEFAULT_SEARCH_MODE) or "off").strip().lower()
    if env_search not in ("off", "auto"):
        env_search = "off"

    env_stop_spec = (os.getenv("QUIZ_STOP_ON_SPECTATOR", "false") or "false").strip().lower() in (
        "1",
        "true",
        "yes",
    )

    parser = build_parser()
    args = parser.parse_args(argv)

    if args.dday:
        args.profile = "pay_to_win"
    else:
        args.profile = resolve_profile_key(args.profile or env_profile)

    args.search = args.search or env_search
    args.settle_ms = resolve_transition_settle_ms(args.settle_ms)
    args.stop_on_spectator = env_stop_spec
    return args


def build_local_url(port: int, session_token: str, host: str = "localhost") -> str:
    """Return tokenized browser URL matching server.py's '?t=' session query parameter."""
    clean_host = (host or "").strip()
    if clean_host in ("", "0.0.0.0", "::", "[::]", "127.0.0.1", "localhost"):
        display_host = "localhost"
    else:
        display_host = clean_host
    return f"http://{display_host}:{int(port)}/?t={session_token}"


def format_warmup_banner(
    ok: bool,
    codes: list[Any] | None,
    ms: int,
    bal: dict[str, Any] | None,
    *,
    profile_key: str,
    search_mode: str,
    settle_ms: int,
) -> str:
    """Format a clean single-line warmup summary without raw account metadata or emails."""
    bal_str = "N/A"
    if isinstance(bal, dict) and bal.get("balance") is not None:
        try:
            bal_str = f"${float(bal['balance']):.4f}"
        except (TypeError, ValueError):
            bal_str = "N/A"

    status = "OK" if ok else f"WARN ({_sanitize_status_codes(codes)})"
    return (
        f"[WARMUP] {status} ({int(ms)}ms) | Saldo: {bal_str} | "
        f"Profile: {profile_key} | Search: {search_mode} | Settle: {int(settle_ms)}ms"
    )


def resolve_bind_port(host: str, requested_port: int) -> int:
    """Validate port availability and allocate an ephemeral port when requested_port == 0."""
    port_num = int(requested_port)
    if not (0 <= port_num <= 65535):
        raise ValueError(f"Port tidak valid: {port_num}. Gunakan 0 atau 1-65535.")

    bind_addr = (host or "").strip() or "0.0.0.0"
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((bind_addr, port_num))
        return int(sock.getsockname()[1])


def _is_wsl_env() -> bool:
    """Return True if running under Windows Subsystem for Linux."""
    if os.environ.get("WSL_DISTRO_NAME") or os.environ.get("WSL_INTEROP"):
        return True
    if "microsoft" in platform.release().lower():
        return True
    return os.path.exists("/proc/sys/fs/binfmt_misc/WSLInterop")


def open_browser_best_effort(url: str) -> bool:
    """Best-effort open url in browser (supporting WSL -> Windows) without crashing."""
    try:
        if _is_wsl_env():
            wslview = shutil.which("wslview")
            if wslview:
                subprocess.Popen([wslview, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return True
            cmd_exe = shutil.which("cmd.exe")
            if cmd_exe:
                subprocess.Popen(
                    [cmd_exe, "/c", "start", "", url],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return True
        return bool(webbrowser.open(url))
    except Exception:
        return False


def _is_addr_in_use(exc: OSError) -> bool:
    return getattr(exc, "errno", None) == errno.EADDRINUSE or "address already in use" in str(exc).lower()


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for starting the SumoPod quiz assistant server."""
    args = parse_cli_args(argv)

    try:
        api_key = load_api_key(allow_interactive=True)
    except KeyboardInterrupt:
        print("\n[STOP] Dibatalkan.", flush=True)
        return 130
    except Exception as exc:
        print(f"[ERROR] {exc}", flush=True)
        return 1

    flask.cli.show_server_banner = lambda *a, **kw: None
    logging.getLogger("werkzeug").setLevel(logging.ERROR)

    client = SumoPodClient(api_key=api_key)
    solver = QuizSolver(client=client)
    try:
        bind_host = "127.0.0.1" if args.tunnel else args.host
        try:
            port = resolve_bind_port(bind_host, args.port)
        except ValueError as exc:
            print(f"[ERROR] {exc}", flush=True)
            return 1
        except OSError as exc:
            if _is_addr_in_use(exc):
                print(
                    f"[ERROR] Port {args.port} sudah dipakai proses lain. "
                    "Coba lagi dengan --port 5050 (atau --port 0 untuk port otomatis).",
                    flush=True,
                )
            else:
                print(f"[ERROR] Gagal bind {bind_host}:{args.port} ({type(exc).__name__}).", flush=True)
            return 1

        if args.no_warmup:
            print(
                f"[WARMUP] SKIPPED | Profile: {args.profile} | Search: {args.search} | Settle: {args.settle_ms}ms",
                flush=True,
            )
        else:
            try:
                ok_w, codes_w, ms_w, bal = client.warmup_pool()
            except Exception as exc:
                ok_w, codes_w, ms_w, bal = False, [type(exc).__name__], 0, None
            print(
                format_warmup_banner(
                    ok_w,
                    codes_w,
                    ms_w,
                    bal,
                    profile_key=args.profile,
                    search_mode=args.search,
                    settle_ms=args.settle_ms,
                ),
                flush=True,
            )

        app, token, _ = create_app(
            solver=solver,
            default_profile=args.profile,
            default_search_mode=args.search,
            transition_settle_ms=args.settle_ms,
            default_stop_on_spectator=args.stop_on_spectator,
        )

        local_url = build_local_url(port, token, host=bind_host)
        mode_tag = "TUNNEL + LOCAL" if args.tunnel else "LOCAL"
        prof_label = MODEL_PROFILES[args.profile]["label"]
        print(
            f"[SERVER] {mode_tag} | {args.profile} ({prof_label})\n"
            f"[URL]    {local_url}\n"
            "[INFO]   Tekan Ctrl+C untuk berhenti.",
            flush=True,
        )

        if args.tunnel:
            threading.Thread(
                target=lambda: serve_app(app, host="127.0.0.1", port=port),
                daemon=True,
            ).start()
            if args.open:
                threading.Timer(0.4, open_browser_best_effort, args=(local_url,)).start()
            try:
                run_cloudflare_tunnel(
                    port=port,
                    session_token=token,
                    profile_label=prof_label,
                    default_profile=args.profile,
                )
            except KeyboardInterrupt:
                print("\n[STOP] Server & tunnel dihentikan.", flush=True)
            return 0

        if args.open:
            threading.Timer(0.4, open_browser_best_effort, args=(local_url,)).start()
        try:
            serve_app(app, host=bind_host, port=port)
        except KeyboardInterrupt:
            print("\n[STOP] Server dihentikan.", flush=True)
        except OSError as exc:
            if _is_addr_in_use(exc):
                print(
                    f"[ERROR] Port {port} sudah dipakai proses lain. "
                    "Coba lagi dengan --port 5050 (atau --port 0 untuk port otomatis).",
                    flush=True,
                )
                return 1
            print(f"[ERROR] Gagal menjalankan server ({type(exc).__name__}).", flush=True)
            return 1
        return 0
    finally:
        client.close()
