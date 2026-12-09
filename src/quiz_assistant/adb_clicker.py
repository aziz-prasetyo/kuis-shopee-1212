"""Ultra-fast ADB auto-tap engine (Active-Player gated, zero PC mouse hijack)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import random
import re
import shutil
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


class AdbClicker:
    """Thread-safe ADB discovery, wm-size caching, coordinate mapping, and non-blocking tapper."""

    def __init__(self, *, adb_path: str = "", serial: str = "", jitter_px: int = 4) -> None:
        self._explicit_adb_path = str(adb_path or "").strip()
        self._explicit_serial = str(serial or "").strip()
        self._jitter_px = max(0, min(8, int(jitter_px)))
        self._lock = threading.Lock()
        self._cached_sizes: dict[tuple[str, str], tuple[int, int]] = {}
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="adb-tap")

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

    def resolve_device(self, adb_bin: str) -> tuple[str, str]:
        """Return (serial, error) for target or single connected online ADB device."""
        target = self._explicit_serial or str(os.getenv("QUIZ_ADB_SERIAL", "") or "").strip()
        if not adb_bin:
            return "", "ADB binary tidak ditemukan"
        try:
            res = subprocess.run(
                [adb_bin, "devices"],
                capture_output=True,
                text=True,
                timeout=1.2,
                check=False,
            )
        except Exception as exc:
            return "", f"adb devices gagal: {exc}"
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
            return "", f"Perangkat ADB '{target}' tidak online"
        if not online:
            return "", "Tidak ada perangkat ADB terhubung"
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
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=1.2, check=False)
            out = f"{res.stdout or ''}\n{res.stderr or ''}"
        except Exception as exc:
            return 0, 0, f"wm size gagal: {exc}"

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
            return 0, 0, "Resolusi wm size tidak terbaca"
        with self._lock:
            self._cached_sizes[key] = chosen
        return chosen[0], chosen[1], ""

    def get_adb_status(self) -> dict[str, Any]:
        """Inspect ADB availability, connected device serial, and screen dimensions."""
        adb_bin = self.discover_adb_binary()
        if not adb_bin:
            return {
                "available": False,
                "connected": False,
                "serial": "",
                "width": 0,
                "height": 0,
                "adb_path": "",
                "error": "ADB tidak terdeteksi di sistem",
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
                "error": dev_err or "Tidak ada HP ADB aktif",
            }
        w_px, h_px, sz_err = self.query_screen_size(adb_bin, serial)
        return {
            "available": True,
            "connected": bool(w_px > 0 and h_px > 0),
            "serial": serial,
            "width": w_px,
            "height": h_px,
            "adb_path": adb_bin,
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

        # Target x = optLeft + 0.45 * optWidth, y = rowTop + 0.50 * rowHeight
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

    def tap_option(
        self,
        letter: str,
        option_norm_boxes: dict[str, Any],
        viewport_norm: dict[str, Any] | None = None,
        *,
        jitter_px: int | None = None,
    ) -> dict[str, Any]:
        """Resolve ADB device + map coords + tap option A-D inside worker thread."""
        t0 = time.perf_counter()
        adb_bin = self.discover_adb_binary()
        if not adb_bin:
            return {"ok": False, "letter": letter, "x": 0, "y": 0, "ms": 0, "error": "ADB tidak terdeteksi"}
        serial, dev_err = self.resolve_device(adb_bin)
        if dev_err or not serial:
            return {"ok": False, "letter": letter, "x": 0, "y": 0, "ms": 0, "error": dev_err or "Perangkat ADB tidak siap"}
        w_px, h_px, sz_err = self.query_screen_size(adb_bin, serial)
        if sz_err or w_px <= 0 or h_px <= 0:
            return {"ok": False, "letter": letter, "x": 0, "y": 0, "ms": 0, "serial": serial, "error": sz_err or "wm size tidak valid"}
        px, py = self.compute_option_pixel_coords(
            letter,
            option_norm_boxes,
            width=w_px,
            height=h_px,
            viewport_norm=viewport_norm,
            jitter_px=jitter_px,
        )

        def _exec_tap() -> tuple[int, str]:
            cmd = [adb_bin, "-s", serial, "shell", "input", "tap", str(px), str(py)]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=1.2, check=False)
            return proc.returncode, (proc.stderr or proc.stdout or "").strip()

        try:
            rc, msg = self._executor.submit(_exec_tap).result(timeout=1.35)
        except Exception as exc:
            ms = int(round((time.perf_counter() - t0) * 1000))
            return {"ok": False, "letter": letter, "x": px, "y": py, "ms": ms, "serial": serial, "error": str(exc)}
        ms = int(round((time.perf_counter() - t0) * 1000))
        if rc != 0:
            return {"ok": False, "letter": letter, "x": px, "y": py, "ms": ms, "serial": serial, "error": msg or f"adb exit {rc}"}
        return {"ok": True, "letter": str(letter).upper()[:1], "x": px, "y": py, "ms": ms, "serial": serial, "error": ""}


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
    """Return ADB readiness dict {available, connected, serial, width, height, error}."""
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
    """Execute non-blocking ADB tap on mapped option coordinates."""
    if adb_path or serial:
        clicker = AdbClicker(adb_path=adb_path, serial=serial)
    else:
        clicker = get_default_adb_clicker()
    return clicker.tap_option(letter, option_norm_boxes, viewport_norm=viewport_norm, jitter_px=jitter_px)
