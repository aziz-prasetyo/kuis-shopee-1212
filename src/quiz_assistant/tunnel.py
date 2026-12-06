"""Cloudflare Quick Tunnel launcher with QUIC -> HTTP/2 fallback and auto-recovery."""

from __future__ import annotations

import os
import platform
import random
import re
import shutil
import socket
import subprocess
import time
from typing import Any
from urllib.parse import urlparse

import httpx

from .config import MODEL_PROFILES, resolve_profile_key


def ensure_cloudflared(binary_path: str = "cloudflared") -> str:
    """Return path to cloudflared binary, downloading Linux release via httpx if needed."""
    found = shutil.which(binary_path)
    if found:
        return found
    if os.path.exists(binary_path):
        os.chmod(binary_path, 0o755)
        return os.path.abspath(binary_path)

    arch = platform.machine().lower()
    cf_arch = "arm64" if arch in ("aarch64", "arm64") else "amd64"
    url = f"https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-{cf_arch}"
    print(f"[TUNNEL] Mengunduh cloudflared ({cf_arch})...", flush=True)
    with httpx.Client(follow_redirects=True, timeout=60.0) as client:
        with client.stream("GET", url) as resp:
            resp.raise_for_status()
            with open(binary_path, "wb") as f:
                for chunk in resp.iter_bytes():
                    f.write(chunk)
    os.chmod(binary_path, 0o755)
    return os.path.abspath(binary_path)


def _start_tunnel_once(
    binary: str,
    port: int,
    protocol: str,
    log_path: str,
) -> tuple[subprocess.Popen[bytes], Any, str | None]:
    log_f = open(log_path, "w", encoding="utf-8")
    proc = subprocess.Popen(
        [
            binary,
            "tunnel",
            "--url",
            f"http://127.0.0.1:{port}",
            "--protocol",
            protocol,
            "--no-autoupdate",
        ],
        stdout=log_f,
        stderr=subprocess.STDOUT,
    )
    url: str | None = None
    for _ in range(25):
        time.sleep(1)
        if proc.poll() is not None:
            break
        with open(log_path, "r", encoding="utf-8", errors="ignore") as f:
            match = re.search(r"https://[a-zA-Z0-9-]+\.trycloudflare\.com", f.read())
            if match:
                url = match.group(0)
                break
    return proc, log_f, url


_RATE_LIMIT_RE = re.compile(r"(?:\b429\b|Tunnelstore request failed)", re.I)
_BACKOFF_STEPS_SEC = (3, 6, 10)


def _read_log_tail(log_path: str, lines: int = 8) -> str:
    """Return the last N lines of a tunnel log file safely."""
    with open(log_path, "r", encoding="utf-8", errors="ignore") as f:
        return "\n".join(f.read().splitlines()[-lines:])


def _next_retry_delay(tail: str, rate_limit_hits: int) -> tuple[float, int]:
    """Compute retry delay, applying progressive jittered backoff on Cloudflare 429 rate limits."""
    if _RATE_LIMIT_RE.search(tail):
        base = _BACKOFF_STEPS_SEC[min(rate_limit_hits, len(_BACKOFF_STEPS_SEC) - 1)]
        return float(base) + random.uniform(0.0, 1.0), rate_limit_hits + 1
    return 3.0, rate_limit_hits


def run_cloudflare_tunnel(
    port: int,
    session_token: str,
    profile_label: str = "",
    max_attempts: int = 4,
    log_path: str = "cloudflared.log",
    *,
    default_profile: str = "",
) -> None:
    """Launch Cloudflare Quick Tunnel with QUIC primary, HTTP/2 fallback, and auto-recovery."""
    resolved_key = resolve_profile_key(default_profile) if default_profile else ""
    effective_label = (
        str(MODEL_PROFILES[resolved_key]["label"])
        if resolved_key
        else (profile_label or str(MODEL_PROFILES[resolve_profile_key(None)]["label"]))
    )
    binary = ensure_cloudflared()
    subprocess.run(["pkill", "-x", "cloudflared"], stderr=subprocess.DEVNULL)
    time.sleep(0.3)

    tunnel_proc: subprocess.Popen[bytes] | None = None
    rate_limit_hits = 0
    try:
        attempt = 0
        while True:
            attempt += 1
            proto = "quic" if attempt % 2 == 1 else "http2"
            tunnel_proc, log_file, public_url = _start_tunnel_once(binary, port, proto, log_path)

            if not public_url or tunnel_proc.poll() is not None:
                code = tunnel_proc.poll()
                if code is None:
                    tunnel_proc.terminate()
                log_file.close()
                tail = _read_log_tail(log_path)
                print(f"[TUNNEL] Gagal start (proto={proto}, exit={code}). Log:\n{tail}\n", flush=True)
                if attempt >= max_attempts:
                    print(f"[TUNNEL] Berhenti setelah {max_attempts} kali gagal.", flush=True)
                    break
                delay, rate_limit_hits = _next_retry_delay(tail, rate_limit_hits)
                print(f"[TUNNEL] Mencoba ulang dalam {delay:.1f} detik...", flush=True)
                time.sleep(delay)
                continue

            time.sleep(2)
            if tunnel_proc.poll() is not None:
                code = tunnel_proc.poll()
                log_file.close()
                tail = _read_log_tail(log_path)
                print(f"[TUNNEL] Putus sesaat setelah aktif (proto={proto}, exit={code}). Retry...\n{tail}\n", flush=True)
                if attempt >= max_attempts:
                    break
                delay, rate_limit_hits = _next_retry_delay(tail, rate_limit_hits)
                time.sleep(delay)
                continue

            rate_limit_hits = 0
            host = urlparse(public_url).hostname
            if host:
                for _ in range(8):
                    try:
                        socket.getaddrinfo(host, 443)
                        break
                    except socket.gaierror:
                        time.sleep(1)

            secure_link = f"{public_url}/?t={session_token}"
            prof_tag = f" [{resolved_key}]" if resolved_key else ""
            print("\n============================================================", flush=True)
            print(f"ASISTEN KUIS 12.12 — SUMOPOD MULTI-MODEL AI (PROTO: {proto.upper()} | AKTIF)", flush=True)
            print(f"Profil Aktif: {effective_label}{prof_tag} | Protokol: {proto.upper()}", flush=True)
            print(f"Buka link aman ini:\n{secure_link}", flush=True)
            print("============================================================\n", flush=True)

            exit_code = tunnel_proc.wait()
            log_file.close()
            tail = _read_log_tail(log_path)
            print(f"[TUNNEL] Terputus mendadak (exit={exit_code}). Log terakhir:\n{tail}", flush=True)
            if attempt >= max_attempts:
                print("[TUNNEL] Batas restart otomatis tercapai.", flush=True)
                break
            delay, rate_limit_hits = _next_retry_delay(tail, rate_limit_hits)
            print(f"[TUNNEL] Memulai ulang tunnel dalam {delay:.1f} detik...", flush=True)
            time.sleep(delay)
    except KeyboardInterrupt:
        if tunnel_proc and tunnel_proc.poll() is None:
            tunnel_proc.terminate()
        print("Tunnel & server dihentikan.", flush=True)
