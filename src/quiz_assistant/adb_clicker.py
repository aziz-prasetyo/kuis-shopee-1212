"""Ultra-fast 3-tier ADB auto-tap engine (monkey TCP daemon -> shell pipe -> exec)."""

from __future__ import annotations

import atexit
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import random
import re
import shutil
import socket
import subprocess
import threading
import time
from typing import Any

_SIZE_RE = re.compile(r"(\d{3,5})\s*x\s*(\d{3,5})", re.I)

_COMMON_ADB_LOCATIONS = (
    "/usr/bin/adb",
    "/usr/local/bin/adb",
    str(Path.home() / "Android" / "Sdk" / "platform-tools" / "adb"),
    str(Path.home() / "platform-tools" / "adb"),
    "/mnt/c/scrcpy/adb.exe",
    "/mnt/c/platform-tools/adb.exe",
    "/mnt/c/Android/platform-tools/adb.exe",
)


def _resolve_monkey_port(explicit_port: int | None = None) -> int:
    raw = explicit_port if explicit_port is not None else os.getenv("QUIZ_ADB_MONKEY_PORT", "1080")
    try:
        val = int(str(raw or "1080").strip())
    except (TypeError, ValueError):
        val = 1080
    return max(1024, min(65535, val))


class AdbClicker:
    """Thread-safe 3-tier ADB tapper: persistent monkey TCP (~10ms), shell pipe, and exec fallback."""

    def __init__(
        self,
        *,
        adb_path: str = "",
        serial: str = "",
        jitter_px: int = 4,
        monkey_port: int | None = None,
    ) -> None:
        self._explicit_adb_path = str(adb_path or "").strip()
        self._explicit_serial = str(serial or "").strip()
        self._jitter_px = max(0, min(8, int(jitter_px)))
        self._monkey_port = _resolve_monkey_port(monkey_port)
        self._lock = threading.Lock()
        self._transport_lock = threading.RLock()
        self._cached_sizes: dict[tuple[str, str], tuple[int, int]] = {}
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="adb-tap")
        self._monkey_sock: socket.socket | None = None
        self._monkey_proc: subprocess.Popen[Any] | None = None
        self._monkey_bridge_proc: subprocess.Popen[str] | None = None
        self._monkey_serial: str = ""
        self._monkey_disabled: bool = False
        self._monkey_diag_logged: bool = False
        self._shell_proc: subprocess.Popen[str] | None = None
        self._shell_serial: str = ""
        self._shell_pipe_disabled: bool = False
        self._active_transport: str = "exec"
        self._closed = False
        atexit.register(self.close)

    def close(self) -> None:
        """Cleanly close persistent monkey TCP socket, daemon process, and shell pipe."""
        with self._transport_lock:
            self._closed = True
            self._close_monkey_locked()
            self._close_shell_locked()
        try:
            self._executor.shutdown(wait=False)
        except Exception:
            pass

    def _close_monkey_locked(self) -> None:
        # Clean shutdown: tell the active monkey bridge to quit before closing pipes/sockets.
        if self._monkey_bridge_proc is not None:
            b_stdin = getattr(self._monkey_bridge_proc, "stdin", None)
            if b_stdin is not None:
                try:
                    b_stdin.write("quit\n")
                    b_stdin.flush()
                except (BrokenPipeError, OSError, ValueError):
                    pass
        if self._monkey_sock is not None:
            try:
                self._monkey_sock.sendall(b"quit\n")
            except (BrokenPipeError, OSError, ValueError):
                pass
            try:
                self._monkey_sock.close()
            except Exception:
                pass
            self._monkey_sock = None
        if self._monkey_bridge_proc is not None:
            for stream_name in ("stdin", "stdout", "stderr"):
                stream = getattr(self._monkey_bridge_proc, stream_name, None)
                if callable(getattr(stream, "close", None)):
                    try:
                        stream.close()
                    except (BrokenPipeError, OSError, ValueError):
                        pass
            try:
                self._monkey_bridge_proc.terminate()
                self._monkey_bridge_proc.wait(timeout=0.4)
            except (BrokenPipeError, OSError, ValueError, Exception):
                try:
                    self._monkey_bridge_proc.kill()
                except Exception:
                    pass
            self._monkey_bridge_proc = None
        if self._monkey_proc is not None:
            for stream_name in ("stdout", "stderr"):
                stream = getattr(self._monkey_proc, stream_name, None)
                if callable(getattr(stream, "close", None)):
                    try:
                        stream.close()
                    except (BrokenPipeError, OSError, ValueError):
                        pass
            try:
                self._monkey_proc.terminate()
                self._monkey_proc.wait(timeout=0.5)
            except (BrokenPipeError, OSError, ValueError, Exception):
                try:
                    self._monkey_proc.kill()
                except Exception:
                    pass
            self._monkey_proc = None
        self._monkey_serial = ""

    def _close_shell_locked(self) -> None:
        if self._shell_proc is not None:
            for stream_name in ("stdin", "stdout", "stderr"):
                stream = getattr(self._shell_proc, stream_name, None)
                if callable(getattr(stream, "close", None)):
                    try:
                        stream.close()
                    except (BrokenPipeError, OSError, ValueError):
                        pass
            try:
                self._shell_proc.terminate()
                self._shell_proc.wait(timeout=0.5)
            except (BrokenPipeError, OSError, ValueError, Exception):
                try:
                    self._shell_proc.kill()
                except Exception:
                    pass
            self._shell_proc = None
        self._shell_serial = ""

    @staticmethod
    def _is_windows_adb(adb_bin: str) -> bool:
        """Return True when invoking Windows adb.exe (e.g., from WSL2)."""
        return str(adb_bin or "").strip().lower().endswith(".exe")

    def _shell_pipe_allowed(self, adb_bin: str) -> bool:
        """Bypass shell_pipe by default on Windows adb.exe unless explicitly opted in."""
        if self._shell_pipe_disabled:
            return False
        if self._is_windows_adb(adb_bin) and os.getenv("QUIZ_ADB_ENABLE_SHELL_PIPE", "").strip() != "1":
            return False
        return True

    def discover_adb_binary(self) -> str:
        """Locate adb executable via env/explicit config, PATH, or common SDK/scrcpy folders."""
        candidates = [
            self._explicit_adb_path,
            str(os.getenv("QUIZ_ADB_PATH", "") or "").strip(),
            shutil.which("adb") or "",
            shutil.which("adb.exe") or "",
            *_COMMON_ADB_LOCATIONS,
        ]
        for cand in candidates:
            if not cand:
                continue
            found = shutil.which(cand)
            if found:
                return found
            p = Path(cand).expanduser()
            if p.is_file() and os.access(p, os.X_OK):
                return str(p)
        return ""

    def _adb_cmd_timeout(self, adb_bin: str, base: float = 1.2) -> float:
        """Windows adb.exe via WSL can take seconds to cold-start; give it a longer budget."""
        return 4.0 if self._is_windows_adb(adb_bin) else base

    @staticmethod
    def _short_subproc_error(prefix: str, exc: BaseException) -> str:
        """Short sanitized subprocess error (never leak the full command/path into the UI)."""
        if isinstance(exc, subprocess.TimeoutExpired):
            return f"{prefix} timed out"
        return f"{prefix} failed: {type(exc).__name__}"

    def resolve_device(self, adb_bin: str) -> tuple[str, str]:
        """Return (serial, error) for target or single connected online ADB device."""
        target = self._explicit_serial or str(os.getenv("QUIZ_ADB_SERIAL", "") or "").strip()
        if not adb_bin:
            return "", "ADB binary not found"
        try:
            res = subprocess.run(
                [adb_bin, "devices"],
                capture_output=True,
                text=True,
                timeout=self._adb_cmd_timeout(adb_bin),
                check=False,
            )
        except Exception as exc:
            return "", self._short_subproc_error("adb devices", exc)
        online: list[str] = []
        for raw_ln in (res.stdout or "").splitlines():
            ln = raw_ln.strip()
            if not ln or ln.lower().startswith("list of devices"):
                continue
            parts = ln.split()
            if len(parts) >= 2 and parts[1] == "device":
                online.append(parts[0])
        if target:
            if target in online or ":" in target:
                return target, ""
            return "", f"ADB device '{target}' is not online"
        if not online:
            return "", "No ADB device connected"
        return online[0], ""

    def query_screen_size(self, adb_bin: str, serial: str) -> tuple[int, int, str]:
        """Return cached or freshly queried (width, height, error) via `adb shell wm size`."""
        key = (adb_bin, serial)
        with self._lock:
            cached = self._cached_sizes.get(key)
        if cached is not None:
            return cached[0], cached[1], ""
        try:
            cmd = [adb_bin]
            if serial:
                cmd.extend(["-s", serial])
            cmd.extend(["shell", "wm", "size"])
            res = subprocess.run(
                cmd, capture_output=True, text=True, timeout=self._adb_cmd_timeout(adb_bin), check=False
            )
            out = f"{res.stdout or ''}\n{res.stderr or ''}"
        except Exception as exc:
            return 0, 0, self._short_subproc_error("wm size", exc)

        override_sz: tuple[int, int] | None = None
        physical_sz: tuple[int, int] | None = None
        for ln in out.splitlines():
            m = _SIZE_RE.search(ln)
            if not m:
                continue
            w_val, h_val = int(m.group(1)), int(m.group(2))
            if w_val <= 0 or h_val <= 0:
                continue
            low = ln.lower()
            if "override" in low:
                override_sz = (w_val, h_val)
            elif "physical" in low:
                physical_sz = (w_val, h_val)
            elif physical_sz is None:
                physical_sz = (w_val, h_val)
        chosen = override_sz or physical_sz
        if not chosen:
            return 0, 0, "Screen resolution (wm size) unreadable"
        with self._lock:
            self._cached_sizes[key] = chosen
        return chosen[0], chosen[1], ""

    @staticmethod
    def _monkey_send_cmd(sock: socket.socket, cmd_line: str) -> str:
        """Send a single monkey protocol line and read one newline-terminated reply."""
        payload = cmd_line if cmd_line.endswith("\n") else (cmd_line + "\n")
        sock.sendall(payload.encode("ascii"))
        chunks: list[bytes] = []
        while True:
            part = sock.recv(128)
            if not part:
                break
            chunks.append(part)
            if b"\n" in part:
                break
        return b"".join(chunks).decode("utf-8", errors="replace").strip()

    def _probe_monkey_socket(self, sock: socket.socket) -> bool:
        """Verify monkey daemon health safely without tapping screen."""
        try:
            reply = self._monkey_send_cmd(sock, "getvar display.width\n")
            return reply.startswith("OK")
        except Exception:
            return False

    def _connect_monkey_socket(self) -> socket.socket | None:
        try:
            sock = socket.create_connection(("127.0.0.1", self._monkey_port), timeout=0.45)
            try:
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except Exception:
                pass
            if self._probe_monkey_socket(sock):
                return sock
            try:
                sock.close()
            except Exception:
                pass
        except Exception:
            pass
        return None

    @staticmethod
    def _monkey_bridge_send_cmd(proc: subprocess.Popen[str], cmd_line: str) -> str:
        """Send a single monkey command over persistent shell-nc bridge and read reply."""
        if proc.stdin is None or proc.stdout is None:
            raise RuntimeError("bridge stdio unavailable")
        payload = cmd_line if cmd_line.endswith("\n") else (cmd_line + "\n")
        proc.stdin.write(payload)
        proc.stdin.flush()
        reply = proc.stdout.readline()
        return str(reply or "").strip()

    def _probe_monkey_bridge(self, proc: subprocess.Popen[str]) -> bool:
        """Verify toybox/nc monkey bridge health safely without tapping screen."""
        try:
            if proc.poll() is not None:
                return False
            reply = self._monkey_bridge_send_cmd(proc, "getvar display.width\n")
            return reply.startswith("OK")
        except Exception:
            return False

    def _open_monkey_bridge(self, adb_bin: str, serial: str) -> subprocess.Popen[str] | None:
        """Open a WSL2-safe non-PTY `adb shell -T` bridge to local device monkey port."""
        for nc_cmd in (
            f"toybox nc 127.0.0.1 {self._monkey_port}",
            f"nc 127.0.0.1 {self._monkey_port}",
        ):
            cmd = [adb_bin]
            if serial:
                cmd.extend(["-s", serial])
            cmd.extend(["shell", "-T", nc_cmd])
            proc: subprocess.Popen[str] | None = None
            try:
                proc = subprocess.Popen(
                    cmd,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1,
                )
                if proc.poll() is None and self._probe_monkey_bridge(proc):
                    return proc
            except Exception:
                pass
            if proc is not None:
                try:
                    proc.terminate()
                    proc.wait(timeout=0.3)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
        return None

    def _probe_warm_monkey_nc(self, adb_bin: str, serial: str) -> bool:
        """One-shot warm-daemon probe: `adb shell -T toybox nc 127.0.0.1 <port>` + getvar -> OK:<width>."""
        for nc_cmd in (
            f"toybox nc 127.0.0.1 {self._monkey_port}",
            f"nc 127.0.0.1 {self._monkey_port}",
        ):
            cmd = [adb_bin]
            if serial:
                cmd.extend(["-s", serial])
            cmd.extend(["shell", "-T", nc_cmd])
            try:
                res = subprocess.run(
                    cmd, input="getvar display.width\n", capture_output=True, text=True, timeout=0.6, check=False
                )
            except Exception:
                continue
            out = f"{res.stdout or ''}\n{res.stderr or ''}"
            if "OK:" in out:
                return True
        return False

    def _kill_stale_monkey(self, adb_bin: str, serial: str) -> None:
        """Kill any stale on-device `monkey --port` daemon holding the port (daemon_exit:251 recovery)."""
        cmd = [adb_bin]
        if serial:
            cmd.extend(["-s", serial])
        cmd.extend(["shell", "pkill -f 'monkey --port' 2>/dev/null || true"])
        try:
            subprocess.run(cmd, capture_output=True, text=True, timeout=0.8, check=False)
        except Exception:
            pass

    def _forward_monkey_port(self, adb_bin: str, serial: str) -> None:
        port_str = f"tcp:{self._monkey_port}"
        try:
            fwd_cmd = [adb_bin]
            if serial:
                fwd_cmd.extend(["-s", serial])
            fwd_cmd.extend(["forward", port_str, port_str])
            subprocess.run(fwd_cmd, capture_output=True, text=True, timeout=1.0, check=False)
        except Exception:
            pass

    def _ensure_monkey_daemon(self, adb_bin: str, serial: str) -> bool:
        """Ensure Tier-1 persistent monkey daemon (TCP forward or WSL2 toybox nc bridge) is warm."""
        with self._transport_lock:
            if self._closed or self._monkey_disabled:
                return False
            if self._monkey_serial == serial:
                if self._monkey_sock is not None:
                    if self._probe_monkey_socket(self._monkey_sock):
                        self._active_transport = "monkey"
                        return True
                    self._close_monkey_locked()
                elif self._monkey_bridge_proc is not None:
                    if self._probe_monkey_bridge(self._monkey_bridge_proc):
                        self._active_transport = "monkey"
                        return True
                    self._close_monkey_locked()
            elif self._monkey_sock is not None or self._monkey_bridge_proc is not None:
                self._close_monkey_locked()

            base_port = self._monkey_port
            self._forward_monkey_port(adb_bin, serial)

            # 1) Reuse a warm daemon first: local TCP probe, then one-shot `toybox nc` probe.
            sock = self._connect_monkey_socket()
            if sock is not None:
                self._monkey_sock = sock
                self._monkey_serial = serial
                self._active_transport = "monkey"
                self._monkey_diag_logged = False
                return True
            if self._probe_warm_monkey_nc(adb_bin, serial):
                bridge = self._open_monkey_bridge(adb_bin, serial)
                if bridge is not None:
                    self._monkey_bridge_proc = bridge
                    self._monkey_serial = serial
                    self._active_transport = "monkey"
                    self._monkey_diag_logged = False
                    return True

            fail_reason = "tcp_unreachable"
            # 2) Spawn with stale-cleanup + port rotation on daemon_exit (e.g. 251 BindException).
            for attempt in range(4):
                self._monkey_port = base_port + attempt
                if attempt > 0:
                    self._kill_stale_monkey(adb_bin, serial)
                    self._forward_monkey_port(adb_bin, serial)
                try:
                    m_cmd = [adb_bin]
                    if serial:
                        m_cmd.extend(["-s", serial])
                    m_cmd.extend(["shell", "monkey", "--port", str(self._monkey_port)])
                    self._monkey_proc = subprocess.Popen(
                        m_cmd,
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                    )
                except Exception as exc:
                    self._monkey_proc = None
                    self._monkey_disabled = True
                    fail_reason = f"spawn_err:{type(exc).__name__}"
                    if not self._monkey_diag_logged:
                        self._monkey_diag_logged = True
                        fallback_name = "shell_pipe" if self._shell_pipe_allowed(adb_bin) else "direct exec"
                        print(f"[ADB-TRANSPORT] monkey unavailable ({fail_reason}) -> using {fallback_name}", flush=True)
                    return False

                daemon_exited = False
                deadline = time.perf_counter() + 1.5
                while time.perf_counter() < deadline:
                    if self._monkey_proc.poll() is not None:
                        fail_reason = f"daemon_exit:{self._monkey_proc.returncode}"
                        daemon_exited = True
                        self._close_monkey_locked()
                        break
                    sock = self._connect_monkey_socket()
                    if sock is not None:
                        self._monkey_sock = sock
                        self._monkey_serial = serial
                        self._active_transport = "monkey"
                        self._monkey_diag_logged = False
                        return True
                    time.sleep(0.15)

                if daemon_exited:
                    if attempt < 3:
                        self._kill_stale_monkey(adb_bin, serial)
                        continue
                    break

                if self._monkey_proc is not None and self._monkey_proc.poll() is None:
                    bridge = self._open_monkey_bridge(adb_bin, serial)
                    if bridge is not None:
                        self._monkey_bridge_proc = bridge
                        self._monkey_serial = serial
                        self._active_transport = "monkey"
                        self._monkey_diag_logged = False
                        return True
                    fail_reason = "tcp+toybox_nc_unreachable"
                break

            self._close_monkey_locked()
            self._monkey_disabled = True
            if not self._monkey_diag_logged:
                self._monkey_diag_logged = True
                fallback_name = "shell_pipe" if self._shell_pipe_allowed(adb_bin) else "direct exec"
                print(f"[ADB-TRANSPORT] monkey blocked/unavailable ({fail_reason}) -> using {fallback_name}", flush=True)
            return False

    def _ensure_shell_pipe(self, adb_bin: str, serial: str) -> subprocess.Popen[str] | None:
        """Ensure Tier-2 persistent non-PTY `adb shell -T` pipe is running for fast shell tap fallback."""
        with self._transport_lock:
            if self._closed or self._shell_pipe_disabled:
                return None
            if self._shell_proc is not None and self._shell_serial == serial and self._shell_proc.poll() is None:
                return self._shell_proc
            self._close_shell_locked()
            try:
                cmd = [adb_bin]
                if serial:
                    cmd.extend(["-s", serial])
                cmd.extend(["shell", "-T"])
                proc = subprocess.Popen(
                    cmd,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1,
                )
                if proc.poll() is not None or proc.stdin is None or proc.stdout is None:
                    return None
                self._shell_proc = proc
                self._shell_serial = serial
                if self._active_transport != "monkey":
                    self._active_transport = "shell_pipe"
                return proc
            except Exception:
                return None

    def warmup(self) -> dict[str, Any]:
        """Pre-initialize ADB device resolution, screen size, and Tier-1/Tier-2 fast transport."""
        adb_bin = self.discover_adb_binary()
        if adb_bin:
            serial, dev_err = self.resolve_device(adb_bin)
            if serial and not dev_err:
                self.query_screen_size(adb_bin, serial)
                if not self._ensure_monkey_daemon(adb_bin, serial):
                    if self._shell_pipe_allowed(adb_bin):
                        self._ensure_shell_pipe(adb_bin, serial)
        return self.get_adb_status()

    def get_adb_status(self) -> dict[str, Any]:
        """Inspect ADB availability, connected device serial, screen size, and active transport."""
        adb_bin = self.discover_adb_binary()
        if not adb_bin:
            return {
                "available": False,
                "connected": False,
                "serial": "",
                "width": 0,
                "height": 0,
                "adb_path": "",
                "transport": "exec",
                "error": "ADB not detected on this system",
            }
        serial, dev_err = self.resolve_device(adb_bin)
        if dev_err or not serial:
            return {
                "available": True,
                "connected": False,
                "serial": "",
                "width": 0,
                "height": 0,
                "adb_path": adb_bin,
                "transport": self._active_transport,
                "error": dev_err or "No active ADB phone",
            }
        w_px, h_px, sz_err = self.query_screen_size(adb_bin, serial)
        if (
            w_px > 0
            and h_px > 0
            and self._monkey_sock is None
            and (self._monkey_bridge_proc is None or self._monkey_bridge_proc.poll() is not None)
            and not self._monkey_disabled
        ):
            self._ensure_monkey_daemon(adb_bin, serial)
        monkey_ready = (
            self._monkey_serial == serial
            and (
                self._monkey_sock is not None
                or (self._monkey_bridge_proc is not None and self._monkey_bridge_proc.poll() is None)
            )
        )
        shell_ready = (
            self._shell_pipe_allowed(adb_bin)
            and self._shell_proc is not None
            and self._shell_proc.poll() is None
            and self._shell_serial == serial
        )
        transport = "monkey" if monkey_ready else ("shell_pipe" if shell_ready else "exec")
        self._active_transport = transport
        return {
            "available": True,
            "connected": bool(w_px > 0 and h_px > 0),
            "serial": serial,
            "width": w_px,
            "height": h_px,
            "adb_path": adb_bin,
            "transport": transport,
            "error": sz_err,
        }

    def compute_option_pixel_coords(
        self,
        letter: str,
        option_norm_boxes: dict[str, Any],
        *,
        width: int,
        height: int,
        viewport_norm: dict[str, Any] | None = None,
        jitter_px: int | None = None,
    ) -> tuple[int, int]:
        """Map option A-D normalized box (or card layout dict) into physical Android pixels."""
        ltr = str(letter or "").strip().upper()[:1]
        if ltr not in ("A", "B", "C", "D"):
            raise ValueError(f"Invalid option letter for ADB tap: {letter!r}")
        if width <= 0 or height <= 0:
            raise ValueError("Invalid screen dimensions for ADB coordinate mapping")

        box = option_norm_boxes.get(ltr) if isinstance(option_norm_boxes, dict) else None
        if isinstance(box, (list, tuple)) and len(box) >= 4:
            x1, y1, x2, y2 = (float(box[0]), float(box[1]), float(box[2]), float(box[3]))
        elif isinstance(box, dict):
            x1 = float(box.get("x1", box.get("left", 0.08)))
            y1 = float(box.get("y1", box.get("top", 0.40)))
            x2 = float(box.get("x2", box.get("right", 0.92)))
            y2 = float(box.get("y2", box.get("bottom", 0.48)))
        elif isinstance(option_norm_boxes, dict) and "optStartPct" in option_norm_boxes:
            top_f = float(option_norm_boxes.get("topPct", 26.0)) / 100.0
            bot_f = float(option_norm_boxes.get("botPct", 69.0)) / 100.0
            left_f = float(option_norm_boxes.get("leftPct", 4.0)) / 100.0
            right_f = float(option_norm_boxes.get("rightPct", 96.0)) / 100.0
            opt_s_f = float(option_norm_boxes.get("optStartPct", 36.0)) / 100.0
            opt_e_f = float(option_norm_boxes.get("optEndPct", 96.0)) / 100.0
            card_h = max(0.05, bot_f - top_f)
            card_w = max(0.10, right_f - left_f)
            row_top_0 = top_f + card_h * opt_s_f
            row_bot_3 = top_f + card_h * opt_e_f
            row_h = max(0.01, (row_bot_3 - row_top_0) / 4.0)
            row_idx = {"A": 0, "B": 1, "C": 2, "D": 3}[ltr]
            x1 = left_f + 0.04 * card_w
            x2 = x1 + 0.92 * card_w
            y1 = row_top_0 + row_idx * row_h
            y2 = y1 + row_h
        else:
            raise ValueError(f"Missing normalized bounds for option {ltr}")

        cx_vp = x1 + 0.45 * (x2 - x1)
        cy_vp = y1 + 0.50 * (y2 - y1)

        vp = viewport_norm if isinstance(viewport_norm, dict) else {}
        vx = float(vp.get("x", 0.0) or 0.0)
        vy = float(vp.get("y", 0.0) or 0.0)
        vw = float(vp.get("w", 1.0) or 1.0)
        vh = float(vp.get("h", 1.0) or 1.0)
        norm_x = max(0.02, min(0.98, vx + cx_vp * vw))
        norm_y = max(0.02, min(0.98, vy + cy_vp * vh))

        jit = self._jitter_px if jitter_px is None else max(0, int(jitter_px))
        dx = random.randint(-jit, jit) if jit > 0 else 0
        dy = random.randint(-jit, jit) if jit > 0 else 0
        px = max(12, min(width - 12, int(round(norm_x * width)) + dx))
        py = max(12, min(height - 12, int(round(norm_y * height)) + dy))
        return px, py

    def _tap_via_monkey(self, adb_bin: str, serial: str, px: int, py: int) -> bool:
        for attempt in range(2):
            with self._transport_lock:
                warm_already = (
                    attempt == 0
                    and self._monkey_serial == serial
                    and (
                        self._monkey_sock is not None
                        or (self._monkey_bridge_proc is not None and self._monkey_bridge_proc.poll() is None)
                    )
                )
            if not warm_already:
                if not self._ensure_monkey_daemon(adb_bin, serial):
                    return False
            with self._transport_lock:
                try:
                    if self._monkey_sock is not None:
                        reply = self._monkey_send_cmd(self._monkey_sock, f"tap {px} {py}\n")
                    elif self._monkey_bridge_proc is not None:
                        reply = self._monkey_bridge_send_cmd(self._monkey_bridge_proc, f"tap {px} {py}\n")
                    else:
                        reply = ""
                    if reply.startswith("OK"):
                        self._active_transport = "monkey"
                        return True
                except Exception:
                    pass
                self._close_monkey_locked()
            if attempt == 0:
                continue
        return False

    def _tap_via_shell_pipe(self, adb_bin: str, serial: str, px: int, py: int) -> bool:
        proc = self._ensure_shell_pipe(adb_bin, serial)
        if proc is None or proc.stdin is None or proc.stdout is None:
            return False
        marker = "__TAP_OK__"
        with self._transport_lock:
            try:
                proc.stdin.write(f"input tap {px} {py} && echo {marker}\n")
                proc.stdin.flush()
                deadline = time.perf_counter() + 0.9
                while time.perf_counter() < deadline:
                    ln = proc.stdout.readline()
                    if not ln:
                        self._close_shell_locked()
                        return False
                    if marker in ln:
                        self._active_transport = "shell_pipe"
                        return True
            except Exception:
                self._close_shell_locked()
                return False
        return False

    def tap_option(
        self,
        letter: str,
        option_norm_boxes: dict[str, Any],
        viewport_norm: dict[str, Any] | None = None,
        *,
        jitter_px: int | None = None,
    ) -> dict[str, Any]:
        """Resolve ADB device + map coords + tap option A-D via 3-tier fast transport."""
        t0 = time.perf_counter()
        adb_bin = self.discover_adb_binary()
        if not adb_bin:
            return {"ok": False, "letter": letter, "x": 0, "y": 0, "ms": 0, "transport": "exec", "error": "ADB not detected"}
        serial, dev_err = self.resolve_device(adb_bin)
        if dev_err or not serial:
            return {"ok": False, "letter": letter, "x": 0, "y": 0, "ms": 0, "transport": "exec", "error": dev_err or "ADB device not ready"}
        w_px, h_px, sz_err = self.query_screen_size(adb_bin, serial)
        if sz_err or w_px <= 0 or h_px <= 0:
            return {"ok": False, "letter": letter, "x": 0, "y": 0, "ms": 0, "serial": serial, "transport": "exec", "error": sz_err or "invalid wm size"}
        px, py = self.compute_option_pixel_coords(
            letter,
            option_norm_boxes,
            width=w_px,
            height=h_px,
            viewport_norm=viewport_norm,
            jitter_px=jitter_px,
        )

        # Tier 1: Persistent monkey TCP daemon (~5-20ms)
        if not self._monkey_disabled and self._tap_via_monkey(adb_bin, serial, px, py):
            ms = int(round((time.perf_counter() - t0) * 1000))
            return {"ok": True, "letter": str(letter).upper()[:1], "x": px, "y": py, "ms": ms, "serial": serial, "transport": "monkey", "error": ""}

        # Tier 2: Persistent non-PTY adb shell -T pipe (bypassed on Windows adb.exe; auto-demote if > 500ms)
        if self._shell_pipe_allowed(adb_bin):
            t_pipe_0 = time.perf_counter()
            if self._tap_via_shell_pipe(adb_bin, serial, px, py):
                pipe_ms = int(round((time.perf_counter() - t_pipe_0) * 1000))
                if pipe_ms > 500:
                    self._shell_pipe_disabled = True
                    with self._transport_lock:
                        self._close_shell_locked()
                        self._active_transport = "exec"
                    print(f"[ADB-TRANSPORT] shell_pipe slow ({pipe_ms}ms > 500ms) -> auto-demoting to exec", flush=True)
                ms = int(round((time.perf_counter() - t0) * 1000))
                return {"ok": True, "letter": str(letter).upper()[:1], "x": px, "y": py, "ms": ms, "serial": serial, "transport": "shell_pipe", "error": ""}

        # Tier 3: Direct adb shell input tap fallback (zero pipe buffering)
        exec_timeout = self._adb_cmd_timeout(adb_bin)

        def _exec_tap() -> tuple[int, str]:
            cmd = [adb_bin, "-s", serial, "shell", "input", "tap", str(px), str(py)]
            proc = subprocess.run(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                timeout=exec_timeout,
                check=False,
            )
            return proc.returncode, (proc.stderr or "").strip()

        try:
            rc, msg = self._executor.submit(_exec_tap).result(timeout=exec_timeout + 0.15)
        except Exception as exc:
            ms = int(round((time.perf_counter() - t0) * 1000))
            tap_err = "adb tap timed out" if isinstance(exc, (subprocess.TimeoutExpired, TimeoutError)) else self._short_subproc_error("adb tap", exc)
            return {"ok": False, "letter": letter, "x": px, "y": py, "ms": ms, "serial": serial, "transport": "exec", "error": tap_err}
        ms = int(round((time.perf_counter() - t0) * 1000))
        if rc != 0:
            return {"ok": False, "letter": letter, "x": px, "y": py, "ms": ms, "serial": serial, "transport": "exec", "error": msg or f"adb exit {rc}"}
        self._active_transport = "exec"
        return {"ok": True, "letter": str(letter).upper()[:1], "x": px, "y": py, "ms": ms, "serial": serial, "transport": "exec", "error": ""}


_DEFAULT_CLICKER: AdbClicker | None = None
_DEFAULT_CLICKER_LOCK = threading.Lock()


def get_default_adb_clicker() -> AdbClicker:
    global _DEFAULT_CLICKER
    with _DEFAULT_CLICKER_LOCK:
        if _DEFAULT_CLICKER is None:
            _DEFAULT_CLICKER = AdbClicker(
                adb_path=str(os.getenv("QUIZ_ADB_PATH", "") or "").strip(),
                serial=str(os.getenv("QUIZ_ADB_SERIAL", "") or "").strip(),
            )
        return _DEFAULT_CLICKER


def get_adb_status(adb_path: str = "", serial: str = "") -> dict[str, Any]:
    """Return ADB readiness dict {available, connected, serial, width, height, transport, error}."""
    if adb_path or serial:
        return AdbClicker(adb_path=adb_path, serial=serial).get_adb_status()
    return get_default_adb_clicker().get_adb_status()


def tap_option(
    letter: str,
    option_norm_boxes: dict[str, Any],
    viewport_norm: dict[str, Any] | None = None,
    *,
    adb_path: str = "",
    serial: str = "",
    jitter_px: int | None = None,
) -> dict[str, Any]:
    """Execute non-blocking 3-tier ADB tap on mapped option coordinates."""
    if adb_path or serial:
        clicker = AdbClicker(adb_path=adb_path, serial=serial)
    else:
        clicker = get_default_adb_clicker()
    return clicker.tap_option(letter, option_norm_boxes, viewport_norm=viewport_norm, jitter_px=jitter_px)
