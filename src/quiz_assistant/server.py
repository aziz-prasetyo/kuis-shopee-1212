"""Flask D-Day web server exposing /, /warmup, /balance, /solve, and /health."""

from __future__ import annotations

import base64
import io
import json
import logging
import queue
import secrets
import sys
import threading
import time
from collections import deque
from typing import Any

import flask.cli
from flask import Flask, Response, jsonify, render_template, request, stream_with_context
from PIL import Image

from .adb_clicker import AdbClicker, get_adb_status, tap_option
from .config import (
    BACKUP_MODEL,
    CAPTURE_POLL_MS,
    DEFAULT_ADB_PATH,
    DEFAULT_ADB_SERIAL,
    DEFAULT_AUTO_CLICK,
    DEFAULT_NIGHT_TURBO,
    DEFAULT_PROFILE,
    DEFAULT_SEARCH_MODE,
    DEFAULT_STOP_ON_SPECTATOR,
    MODEL_PROFILES,
    NIGHT_TURBO_MODEL,
    PRIMARY_MODEL,
    STABLE_CONSECUTIVE_FRAMES,
    is_night_turbo_window,
    load_api_key,
    resolve_profile_key,
    resolve_option_settle_ms,
    resolve_transition_settle_ms,
)
from .solver import QuizSolver
from .sumopod_client import SumoPodClient, get_model_caps

flask.cli.show_server_banner = lambda *args: None
logging.getLogger("werkzeug").setLevel(logging.ERROR)


def _decode_binary_image(raw_bytes: bytes) -> Image.Image | None:
    """Decode raw binary WebP/JPEG bytes directly via cv2 (when available) or Pillow with zero Base64 tax."""
    if not raw_bytes:
        return None
    try:
        import cv2  # type: ignore[import-not-found]
        import numpy as np

        arr = np.frombuffer(raw_bytes, np.uint8)
        bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if bgr is not None and bgr.size > 0:
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            return Image.fromarray(rgb, mode="RGB")
    except Exception:
        pass
    try:
        with Image.open(io.BytesIO(raw_bytes)) as im:
            return im.convert("RGB")
    except Exception:
        return None


class QuizEventBus:
    """Thread-safe monotonic event ring buffer & pub/sub bus for SSE streaming."""

    def __init__(self, maxlen: int = 400) -> None:
        self._lock = threading.Lock()
        self._seq = 0
        self._buffer: deque[dict[str, Any]] = deque(maxlen=maxlen)
        self._subscribers: set[queue.Queue[dict[str, Any] | None]] = set()
        self._last_state: dict[str, Any] = {}

    def emit(self, event_type: str, data: dict[str, Any]) -> dict[str, Any]:
        payload_data = dict(data or {})
        with self._lock:
            self._seq += 1
            ev = {
                "seq": self._seq,
                "event": str(event_type or "log"),
                "data": payload_data,
                "ts": round(time.time(), 3),
            }
            self._buffer.append(ev)
            if ev["event"] == "state":
                self._last_state.update(payload_data)
            subs = list(self._subscribers)
        for q in subs:
            try:
                q.put_nowait(ev)
            except queue.Full:
                try:
                    q.get_nowait()
                except queue.Empty:
                    pass
                try:
                    q.put_nowait(ev)
                except queue.Full:
                    pass
        return ev

    def snapshot_since(self, last_seq: int = 0) -> list[dict[str, Any]]:
        with self._lock:
            return [ev for ev in self._buffer if int(ev.get("seq", 0)) > last_seq]

    def last_state(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._last_state)

    def current_seq(self) -> int:
        with self._lock:
            return self._seq

    def subscribe(self) -> queue.Queue[dict[str, Any] | None]:
        q: queue.Queue[dict[str, Any] | None] = queue.Queue(maxsize=256)
        with self._lock:
            self._subscribers.add(q)
        return q

    def unsubscribe(self, q: queue.Queue[dict[str, Any] | None]) -> None:
        with self._lock:
            self._subscribers.discard(q)


class _StdoutEventTee(io.TextIOBase):
    """Forward writes to wrapped stdout immediately and mirror lines to QuizEventBus."""

    def __init__(self, wrapped: Any, bus: QuizEventBus) -> None:
        self._wrapped = wrapped
        self._bus = bus
        self._lock = threading.Lock()
        self._buf = ""

    def write(self, s: str) -> int:
        res = self._wrapped.write(s)
        if not s:
            return res
        lines_to_emit: list[str] = []
        with self._lock:
            self._buf += s
            while "\n" in self._buf:
                line, self._buf = self._buf.split("\n", 1)
                clean = line.rstrip("\r")
                if clean.strip():
                    lines_to_emit.append(clean)
        for line in lines_to_emit:
            low = line.lower()
            lvl = (
                "error"
                if ("[error" in low or "gagal" in low or "traceback" in low)
                else ("warn" if ("[warn" in low or "perlu cek" in low or "fallback" in low) else "info")
            )
            self._bus.emit("log", {"line": line, "level": lvl})
        return res

    def flush(self) -> None:
        self._wrapped.flush()

    @property
    def encoding(self) -> str:
        return getattr(self._wrapped, "encoding", "utf-8")


def serve_app(app: Flask, host: str, port: int, threads: int = 16) -> None:
    """Run Flask app via multi-threaded Waitress WSGI (graceful Werkzeug fallback if absent)."""
    bus = app.extensions.get("quiz_event_bus") if hasattr(app, "extensions") else None
    orig_stdout = sys.stdout
    if isinstance(bus, QuizEventBus) and not isinstance(orig_stdout, _StdoutEventTee):
        sys.stdout = _StdoutEventTee(orig_stdout, bus)
    try:
        if not callable(app) and hasattr(app, "run"):
            app.run(host=host, port=int(port), threaded=True, use_reloader=False)
            return
        try:
            from waitress import serve as _waitress_serve

            _waitress_serve(
                app,
                host=host,
                port=int(port),
                threads=max(16, int(threads)),
                send_bytes=1,
                channel_timeout=30,
                cleanup_interval=15,
                _quiet=True,
            )
            return
        except ImportError:
            pass
        app.run(host=host, port=int(port), threaded=True, use_reloader=False)
    finally:
        if sys.stdout is not orig_stdout:
            sys.stdout = orig_stdout


def create_app(
    solver: QuizSolver | None = None,
    session_token: str | None = None,
    default_profile: str = DEFAULT_PROFILE,
    default_search_mode: str = DEFAULT_SEARCH_MODE,
    transition_settle_ms: int | None = None,
    option_settle_ms: int | None = None,
    default_stop_on_spectator: bool | None = None,
    default_night_turbo: bool | None = None,
) -> tuple[Flask, str, QuizSolver]:
    """Create and configure the Flask app, session token, and QuizSolver."""
    default_profile = resolve_profile_key(default_profile)
    settle_ms = resolve_transition_settle_ms(transition_settle_ms)
    opt_settle_ms = resolve_option_settle_ms(option_settle_ms, transition_settle_ms=settle_ms)
    effective_poll_ms = min(
        CAPTURE_POLL_MS,
        max(50, settle_ms // max(1, STABLE_CONSECUTIVE_FRAMES)),
    )
    if solver is None:
        api_key = load_api_key(allow_interactive=True)
        client = SumoPodClient(api_key=api_key)
        solver = QuizSolver(client=client)
    if default_stop_on_spectator is not None:
        solver.set_spectator_stopped(bool(default_stop_on_spectator))
    elif DEFAULT_STOP_ON_SPECTATOR:
        solver.set_spectator_stopped(True)
    _fallback_night_turbo = bool(DEFAULT_NIGHT_TURBO)

    def _get_night_turbo() -> bool:
        if not is_night_turbo_window():
            return False
        fn = getattr(solver, "is_night_turbo", None)
        return bool(fn()) if callable(fn) else _fallback_night_turbo

    def _set_night_turbo(val: bool) -> bool:
        nonlocal _fallback_night_turbo
        eff_val = bool(val) and is_night_turbo_window()
        _fallback_night_turbo = eff_val
        fn = getattr(solver, "set_night_turbo", None)
        return bool(fn(eff_val)) if callable(fn) else _fallback_night_turbo

    def _get_spectator_stopped() -> bool:
        fn = getattr(solver, "is_spectator_stopped", None)
        return bool(fn()) if callable(fn) else False

    last_tls_ms: list[int] = [0]
    _auto_click_lock = threading.Lock()
    _auto_click_enabled = [bool(DEFAULT_AUTO_CLICK)]
    _auto_clicked_keys: deque[str] = deque(maxlen=64)
    _adb_clicker = AdbClicker(adb_path=DEFAULT_ADB_PATH, serial=DEFAULT_ADB_SERIAL)

    def _get_auto_click() -> bool:
        with _auto_click_lock:
            return bool(_auto_click_enabled[0])

    def _set_auto_click(val: bool) -> bool:
        with _auto_click_lock:
            _auto_click_enabled[0] = bool(val)
            return bool(_auto_click_enabled[0])

    if default_night_turbo is not None:
        _set_night_turbo(bool(default_night_turbo))
    elif DEFAULT_NIGHT_TURBO:
        _set_night_turbo(True)

    token = session_token or secrets.token_urlsafe(16)
    app = Flask(__name__, template_folder="templates")
    app.json.compact = True
    app.json.sort_keys = False
    event_bus = QuizEventBus(maxlen=400)
    app.extensions["quiz_event_bus"] = event_bus
    if hasattr(solver, "set_event_emitter"):
        solver.set_event_emitter(event_bus.emit)
    if getattr(solver, "client", None) is not None and hasattr(solver.client, "set_event_hook"):
        solver.client.set_event_hook(event_bus.emit)
    solver.client.start_keepalive_heartbeat()

    def _emit_route_log(line: str, level: str = "info") -> None:
        if not isinstance(sys.stdout, _StdoutEventTee):
            event_bus.emit("log", {"line": line, "level": level})

    def _is_authorized() -> bool:
        return (
            request.args.get("t") == token
            or request.headers.get("X-Session-Token") == token
        )

    @app.route("/health")
    def health() -> tuple[Any, int]:
        return jsonify(
            {
                "ok": True,
                "default_profile": default_profile,
                "primary_model": PRIMARY_MODEL,
                "backup_model": BACKUP_MODEL,
                "night_turbo": _get_night_turbo(),
                "night_turbo_allowed": is_night_turbo_window(),
                "night_turbo_model": NIGHT_TURBO_MODEL,
                "profiles": list(MODEL_PROFILES.keys()),
                "transition_settle_ms": settle_ms,
            "option_settle_ms": opt_settle_ms,
                "capture_poll_ms": CAPTURE_POLL_MS,
                "effective_poll_ms": effective_poll_ms,
                "stable_consecutive_frames": STABLE_CONSECUTIVE_FRAMES,
                "stop_on_spectator": _get_spectator_stopped(),
                "auto_click": _get_auto_click(),
                "tls_ms": last_tls_ms[0],
            }
        ), 200

    @app.route("/config", methods=["GET", "POST"])
    def config_endpoint() -> tuple[Any, int]:
        if not _is_authorized():
            return jsonify({"error": "unauthorized"}), 403
        allowed = is_night_turbo_window()
        note = ""
        if request.method == "POST":
            payload = request.get_json(silent=True) or {}
            if "night_turbo" in payload:
                requested = bool(payload.get("night_turbo"))
                enabled = _set_night_turbo(requested)
                if requested and not allowed:
                    note = "Turbo Malam nonaktif otomatis di luar 20:00-08:00 WIB."
                    msg = "[CONFIG] Turbo Malam: OFF (di luar jendela 20:00-08:00 WIB)"
                else:
                    msg = (
                        f"[CONFIG] Turbo Malam: ON ({NIGHT_TURBO_MODEL} untuk TEXT-ONLY)"
                        if enabled
                        else "[CONFIG] Turbo Malam: OFF (Stack Standar)"
                    )
                print(msg, flush=True)
                _emit_route_log(msg, "info")
                event_bus.emit(
                    "state",
                    {
                        "night_turbo": enabled,
                        "night_turbo_allowed": allowed,
                        "night_turbo_model": NIGHT_TURBO_MODEL,
                    },
                )
            if "auto_click" in payload:
                ac_enabled = _set_auto_click(bool(payload.get("auto_click")))
                ac_msg = f"[CONFIG] Auto-Klik ADB: {'ON' if ac_enabled else 'OFF'}"
                print(ac_msg, flush=True)
                _emit_route_log(ac_msg, "info")
                event_bus.emit("state", {"auto_click": ac_enabled})
                if ac_enabled and hasattr(_adb_clicker, "warmup"):
                    threading.Thread(target=_adb_clicker.warmup, daemon=True).start()
            if payload.get("reset_auto_click_history"):
                with _auto_click_lock:
                    _auto_clicked_keys.clear()
        resp_body: dict[str, Any] = {
            "ok": True,
            "night_turbo": _get_night_turbo(),
            "night_turbo_allowed": allowed,
            "night_turbo_model": NIGHT_TURBO_MODEL,
            "stop_on_spectator": _get_spectator_stopped(),
            "auto_click": _get_auto_click(),
            "default_profile": default_profile,
            "default_search_mode": default_search_mode,
            "transition_settle_ms": settle_ms,
            "option_settle_ms": opt_settle_ms,
        }
        if note:
            resp_body["night_turbo_note"] = note
        return jsonify(resp_body), 200

    @app.route("/events")
    def events_stream() -> Response | tuple[Any, int]:
        if not _is_authorized():
            return jsonify({"error": "unauthorized"}), 403
        raw_since = request.headers.get("Last-Event-ID") or request.args.get("since") or "0"
        try:
            since_seq = max(0, int(raw_since))
        except (TypeError, ValueError):
            since_seq = 0
        once_only = str(request.args.get("once") or "").strip().lower() in ("1", "true", "yes")

        def _format_sse(seq: int, ev_name: str, data_obj: dict[str, Any]) -> str:
            return f"id: {seq}\nevent: {ev_name}\ndata: {json.dumps(data_obj, ensure_ascii=False)}\n\n"

        @stream_with_context
        def _gen():
            sub_q = event_bus.subscribe()
            sent_seq = since_seq
            try:
                init_state = {
                    **event_bus.last_state(),
                    "tls_ms": last_tls_ms[0],
                    "night_turbo": _get_night_turbo(),
                    "night_turbo_allowed": is_night_turbo_window(),
                    "night_turbo_model": NIGHT_TURBO_MODEL,
                    "spectator_stopped": _get_spectator_stopped(),
                    "default_profile": default_profile,
                }
                yield _format_sse(max(sent_seq, event_bus.current_seq()), "state", init_state)
                for ev in event_bus.snapshot_since(sent_seq):
                    ev_seq = int(ev.get("seq", 0))
                    if ev_seq > sent_seq:
                        sent_seq = ev_seq
                        yield _format_sse(ev_seq, str(ev.get("event") or "log"), dict(ev.get("data") or {}))
                if once_only:
                    return
                while True:
                    try:
                        ev = sub_q.get(timeout=10.0)
                    except queue.Empty:
                        yield ": keepalive\n\n"
                        continue
                    if ev is None:
                        break
                    ev_seq = int(ev.get("seq", 0))
                    if ev_seq <= sent_seq:
                        continue
                    sent_seq = ev_seq
                    yield _format_sse(ev_seq, str(ev.get("event") or "log"), dict(ev.get("data") or {}))
            finally:
                event_bus.unsubscribe(sub_q)

        resp = Response(_gen(), mimetype="text/event-stream")
        resp.headers["Cache-Control"] = "no-cache, no-transform"
        resp.headers["X-Accel-Buffering"] = "no"
        return resp

    @app.route("/")
    def index() -> Response:
        if request.args.get("t") != token:
            return Response(
                "Akses ditolak. Gunakan URL bertoken dari output terminal/Colab.",
                status=403,
            )
        html = render_template(
            "index.html",
            session_token=token,
            profiles=MODEL_PROFILES,
            default_profile=default_profile,
            default_search_mode=default_search_mode,
            transition_settle_ms=settle_ms,
            option_settle_ms=opt_settle_ms,
            capture_poll_ms=CAPTURE_POLL_MS,
            effective_poll_ms=effective_poll_ms,
            stable_consecutive_frames=STABLE_CONSECUTIVE_FRAMES,
            default_stop_on_spectator=_get_spectator_stopped(),
            default_auto_click=_get_auto_click(),
            default_night_turbo=_get_night_turbo(),
            night_turbo_allowed=is_night_turbo_window(),
            night_turbo_model=NIGHT_TURBO_MODEL,
        )
        return Response(html, mimetype="text/html")

    @app.route("/reset", methods=["POST"])
    def reset_session_endpoint() -> tuple[Any, int]:
        if not _is_authorized():
            return jsonify({"error": "unauthorized"}), 403
        solver.clear_cache()
        with _auto_click_lock:
            _auto_clicked_keys.clear()
        payload = request.get_json(silent=True) or {}
        reason = str(payload.get("reason") or "session_reset").strip() or "session_reset"
        event_bus.emit(
            "state",
            {
                "phase": "IDLE",
                "question_no": 0,
                "spectator": False,
                "night_turbo": _get_night_turbo(),
            },
        )
        msg = f"[RESET] Sesi direset ({reason}): cache & auto-click history dibersihkan."
        print(msg, flush=True)
        _emit_route_log(msg, "info")
        return jsonify({"ok": True, "reason": reason}), 200

    @app.route("/adb/status", methods=["GET"])
    def adb_status() -> tuple[Any, int]:
        if not _is_authorized():
            return jsonify({"error": "unauthorized"}), 403
        st = _adb_clicker.get_adb_status()
        st["auto_click"] = _get_auto_click()
        return jsonify(st), 200

    @app.route("/adb/tap", methods=["POST"])
    def adb_tap() -> tuple[Any, int]:
        if not _is_authorized():
            return jsonify({"error": "unauthorized"}), 403
        payload = request.get_json(silent=True) or {}
        if not _get_auto_click():
            return jsonify({"ok": False, "skipped": True, "reason": "auto_click_off"}), 200
        session_mode = str(payload.get("session_mode") or "").strip().upper()
        if session_mode and session_mode not in ("ACTIVE", "PRACTICE", "SPECTATOR"):
            session_mode = "ACTIVE"
        if session_mode == "SPECTATOR" or bool(payload.get("is_spectator")):
            return jsonify({"ok": False, "skipped": True, "reason": "spectator_mode_blocked"}), 200
        if bool(payload.get("is_answer_reveal")) or bool(payload.get("is_selected")):
            return jsonify({"ok": False, "skipped": True, "reason": "non_selectable_state"}), 200

        letter = str(payload.get("letter") or "").strip().upper()[:1]
        if letter not in ("A", "B", "C", "D"):
            return jsonify({"ok": False, "skipped": True, "reason": "invalid_letter"}), 400
        q_key = str(payload.get("question_key") or "").strip()
        if q_key:
            with _auto_click_lock:
                if q_key in _auto_clicked_keys:
                    return jsonify({"ok": False, "skipped": True, "reason": "already_tapped_question"}), 200
                _auto_clicked_keys.append(q_key)

        opt_boxes = payload.get("option_norm_boxes") or {}
        vp_norm = payload.get("viewport_norm")
        res = _adb_clicker.tap_option(letter, opt_boxes, viewport_norm=vp_norm)
        if res.get("ok"):
            tr_tag = str(res.get("transport") or "exec")
            msg = f"[AUTO-CLICK:{tr_tag}] Tap {res['letter']} ({res['x']},{res['y']}) in {res['ms']}ms"
            print(msg, flush=True)
            _emit_route_log(msg, "info")
        elif res.get("error"):
            err_msg = f"[AUTO-CLICK-ERR] {letter}: {res['error']}"
            print(err_msg, flush=True)
            _emit_route_log(err_msg, "warn")
        return jsonify(res), (200 if res.get("ok") else 500)

    @app.route("/warmup", methods=["POST"])
    def warmup() -> tuple[Any, int]:
        if not _is_authorized():
            return jsonify({"error": "unauthorized"}), 403
        try:
            ok, codes, ms, bal = solver.client.warmup_pool()
            if _get_auto_click() and hasattr(_adb_clicker, "warmup"):
                threading.Thread(target=_adb_clicker.warmup, daemon=True).start()
            if ok and isinstance(ms, (int, float)) and int(ms) > 0:
                last_tls_ms[0] = int(round(float(ms)))
                event_bus.emit("state", {"tls_ms": last_tls_ms[0]})
            return jsonify({"ok": ok, "ms": ms, "tls_ms": last_tls_ms[0], "codes": codes, "balance": bal}), (200 if ok else 400)
        except Exception as exc:
            return jsonify({"ok": False, "error": str(exc)}), 500

    @app.route("/balance", methods=["GET"])
    def balance() -> tuple[Any, int]:
        if not _is_authorized():
            return jsonify({"error": "unauthorized"}), 403
        try:
            bal = solver.client.fetch_balance()
            caps_map: dict[str, dict[str, Any]] = {}
            for prof in MODEL_PROFILES.values():
                candidate_ids: list[str] = [
                    m_id
                    for m_id in (
                        prof.get("primary_model"),
                        prof.get("verifier_model"),
                        prof.get("riddle_primary_model"),
                        prof.get("riddle_verifier_model"),
                        prof.get("cipher_verifier_model"),
                        prof.get("lyric_verifier_model"),
                        prof.get("fast_hedge_model"),
                        prof.get("emergency_rescue_model"),
                        prof.get("vision_fallback_model"),
                        prof.get("vision_secondary_fallback_model"),
                        prof.get("backup_model"),
                    )
                    if m_id
                ]
                for ens_member in prof.get("ensemble_models") or []:
                    if isinstance(ens_member, dict):
                        if ens_member.get("model_id"):
                            candidate_ids.append(str(ens_member["model_id"]))
                        if ens_member.get("vision_fallback_model"):
                            candidate_ids.append(str(ens_member["vision_fallback_model"]))
                for m_id in candidate_ids:
                    if m_id not in caps_map:
                        caps_map[m_id] = get_model_caps(m_id).to_dict()
            bal["model_caps"] = caps_map
            return jsonify(bal), 200
        except Exception as exc:
            return jsonify({"ok": False, "error": str(exc)}), 500

    @app.route("/control/spectator", methods=["POST"])
    def control_spectator() -> tuple[Any, int]:
        if not _is_authorized():
            return jsonify({"error": "unauthorized"}), 403
        payload = request.get_json(silent=True) or {}
        action = str(payload.get("action") or "").strip().lower()
        if action in ("stop", "pause", "disable", "off"):
            stopped = solver.set_spectator_stopped(True)
            cancelled = solver.cancel_inflight(spectator_only=True)
            msg_stop = f"[SPECTATOR-CONTROL] action=stop cancelled={cancelled}"
            print(msg_stop, flush=True)
            _emit_route_log(msg_stop, "warn")
            event_bus.emit("state", {"phase": "SPECTATOR_PAUSED", "spectator": True, "spectator_stopped": stopped})
            return jsonify(
                {
                    "ok": True,
                    "action": "stop",
                    "stop_on_spectator": stopped,
                    "cancelled": cancelled,
                }
            ), 200
        if action in ("start", "resume", "enable", "on"):
            stopped = solver.set_spectator_stopped(False)
            print("[SPECTATOR-CONTROL] action=start", flush=True)
            _emit_route_log("[SPECTATOR-CONTROL] action=start", "info")
            event_bus.emit("state", {"spectator_stopped": stopped})
            return jsonify(
                {
                    "ok": True,
                    "action": "start",
                    "stop_on_spectator": stopped,
                    "cancelled": 0,
                }
            ), 200
        return jsonify({"error": "action harus 'stop' atau 'start'"}), 400

    @app.route("/cancel", methods=["POST"])
    def cancel_requests() -> tuple[Any, int]:
        if not _is_authorized():
            return jsonify({"error": "unauthorized"}), 403
        payload = request.get_json(silent=True) or {}
        spectator_only = bool(payload.get("spectator_only", True))
        cancelled = solver.cancel_inflight(spectator_only=spectator_only)
        return jsonify(
            {
                "ok": True,
                "spectator_only": spectator_only,
                "cancelled": cancelled,
            }
        ), 200

    @app.route("/solve", methods=["POST"])
    def solve() -> tuple[Any, int]:
        if not _is_authorized():
            return jsonify({"error": "unauthorized"}), 403

        img_bytes = b""
        raw_card_img: Image.Image | None = None
        mime_type = "image/jpeg"
        payload: dict[str, Any] = {}

        if "image" in request.files:
            file_obj = request.files["image"]
            img_bytes = file_obj.read()
            mime_type = str(file_obj.mimetype or "image/webp")
            meta_raw = request.form.get("meta") or ""
            if meta_raw:
                try:
                    parsed_meta = json.loads(meta_raw)
                    if isinstance(parsed_meta, dict):
                        payload.update(parsed_meta)
                except Exception:
                    pass
            for k in ("source", "profile", "search_mode", "stop_on_spectator", "lock_ms", "lock_q_ms", "lock_opt_ms", "force_vision"):
                if k in request.form and k not in payload:
                    payload[k] = request.form.get(k)
            if not img_bytes:
                return jsonify({"error": "Data gambar kosong"}), 400
            raw_card_img = _decode_binary_image(img_bytes)
        elif str(request.content_type or "").lower().startswith("image/"):
            mime_type = str(request.content_type).split(";", 1)[0].strip().lower() or "image/webp"
            img_bytes = request.get_data() or b""
            hdr_meta = request.headers.get("X-Quiz-Meta") or ""
            if hdr_meta:
                try:
                    parsed_hdr = json.loads(hdr_meta)
                    if isinstance(parsed_hdr, dict):
                        payload.update(parsed_hdr)
                except Exception:
                    pass
            if not img_bytes:
                return jsonify({"error": "Data gambar kosong"}), 400
            raw_card_img = _decode_binary_image(img_bytes)
        else:
            payload = request.get_json(silent=True) or {}
            if "image" not in payload:
                return jsonify({"error": "Data gambar kosong"}), 400
            raw_image = str(payload["image"])
            if raw_image.startswith("data:") and ";" in raw_image:
                mime_type = raw_image[5:].split(";", 1)[0].strip() or "image/jpeg"
            b64_img = raw_image.split(",", 1)[1] if "," in raw_image else raw_image
            img_bytes = base64.b64decode(b64_img)

        raw_lock_ms = payload.get("lock_ms")
        raw_lock_q_ms = payload.get("lock_q_ms")
        raw_lock_opt_ms = payload.get("lock_opt_ms")
        lock_opt_ms_val: int | None = None
        if raw_lock_opt_ms is not None:
            try:
                lock_opt_ms_val = max(0, int(round(float(raw_lock_opt_ms))))
            except (TypeError, ValueError):
                lock_opt_ms_val = None
        if raw_lock_q_ms is not None or raw_lock_opt_ms is not None:
            try:
                parts_log: list[str] = []
                if raw_lock_q_ms is not None:
                    parts_log.append(f"lock_q_ms={max(0, int(round(float(raw_lock_q_ms))))}ms")
                if raw_lock_opt_ms is not None:
                    parts_log.append(f"lock_opt_ms={max(0, int(round(float(raw_lock_opt_ms))))}ms")
                if parts_log:
                    target_str = (
                        f"(target_q={settle_ms}ms target_opt={opt_settle_ms}ms)"
                        if lock_opt_ms_val is not None
                        else f"(target={settle_ms}ms)"
                    )
                    print(
                        f"[AUTO-LOCK] {' '.join(parts_log)} {target_str}",
                        flush=True,
                    )
            except (TypeError, ValueError):
                pass
        elif raw_lock_ms is not None:
            try:
                lock_ms_int = max(0, int(round(float(raw_lock_ms))))
                print(
                    f"[AUTO-LOCK] Card settled in {lock_ms_int}ms (target={settle_ms}ms)",
                    flush=True,
                )
            except (TypeError, ValueError):
                pass

        raw_stop_spec = payload.get("stop_on_spectator")
        if isinstance(raw_stop_spec, str):
            stop_spec_arg: bool | None = raw_stop_spec.strip().lower() in ("1", "true", "yes")
        else:
            stop_spec_arg = None if raw_stop_spec is None else bool(raw_stop_spec)
        force_vis_raw = payload.get("force_vision", False)
        force_vis = (
            force_vis_raw.strip().lower() in ("1", "true", "yes")
            if isinstance(force_vis_raw, str)
            else bool(force_vis_raw)
        )
        card_box_raw = payload.get("card_box")
        card_box_hint = card_box_raw if isinstance(card_box_raw, dict) else None
        try:
            body, status = solver.solve_card_image(
                img_bytes=img_bytes,
                source=str(payload.get("source", "manual")),
                profile_key=payload.get("profile", default_profile),
                search_mode=payload.get("search_mode", default_search_mode),
                stop_on_spectator=stop_spec_arg,
                bypass_cache=(str(payload.get("source", "manual")) != "auto"),
                mime_type=mime_type,
                raw_card_img=raw_card_img,
                force_vision=force_vis,
                card_box_hint=card_box_hint,
                lock_opt_ms=lock_opt_ms_val,
            )
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        if isinstance(body, dict) and status == 200:
            llm_ms_val = int(body.get("llm_ms") or 0)
            if llm_ms_val > 0 and last_tls_ms[0] <= 0:
                last_tls_ms[0] = min(999, llm_ms_val)
            if last_tls_ms[0] > 0:
                body.setdefault("tls_ms", last_tls_ms[0])

            # Direct zero-round-trip backend ADB auto-click dispatch
            ltr_tap = str(body.get("letter") or "").strip().upper()[:1]
            eff_smode = str(payload.get("session_mode") or body.get("session_mode") or "").strip().upper()
            if not eff_smode:
                eff_smode = "SPECTATOR" if body.get("spectator") else "ACTIVE"
            opts_neutral = payload.get("options_neutral", True)
            if isinstance(opts_neutral, str):
                opts_neutral = opts_neutral.strip().lower() not in ("0", "false", "no")
            opt_boxes_arg = payload.get("option_boxes") or payload.get("option_norm_boxes")
            vp_norm_arg = payload.get("viewport_norm")
            if (
                _get_auto_click()
                and ltr_tap in ("A", "B", "C", "D")
                and not body.get("ignored")
                and not body.get("skip")
                and not body.get("already_solved")
                and body.get("phase") != "QUESTION_ONLY"
                and eff_smode in ("ACTIVE", "PRACTICE")
                and not body.get("spectator")
                and bool(opts_neutral)
                and isinstance(opt_boxes_arg, dict)
                and bool(opt_boxes_arg)
            ):
                q_tap_key = str(body.get("question_key") or body.get("question") or "").strip()[:64]
                do_direct_tap = False
                with _auto_click_lock:
                    if (not q_tap_key) or (q_tap_key not in _auto_clicked_keys):
                        if q_tap_key:
                            _auto_clicked_keys.append(q_tap_key)
                        do_direct_tap = True
                if do_direct_tap:
                    tap_done_ev = threading.Event()
                    tap_out: dict[str, Any] = {}

                    def _run_direct_tap() -> None:
                        try:
                            res_t = _adb_clicker.tap_option(ltr_tap, opt_boxes_arg, viewport_norm=vp_norm_arg)
                            tap_out.update(res_t or {})
                            if res_t and res_t.get("ok"):
                                tr_t = str(res_t.get("transport") or "exec")
                                t_msg = f"[AUTO-CLICK:{tr_t}] Tap {res_t['letter']} ({res_t['x']},{res_t['y']}) in {res_t['ms']}ms"
                                print(t_msg, flush=True)
                                _emit_route_log(t_msg, "info")
                            elif res_t and res_t.get("error"):
                                e_msg = f"[AUTO-CLICK-ERR] {ltr_tap}: {res_t['error']}"
                                print(e_msg, flush=True)
                                _emit_route_log(e_msg, "warn")
                        except Exception as exc_tap:
                            tap_out["error"] = str(exc_tap)
                        finally:
                            tap_done_ev.set()

                    threading.Thread(target=_run_direct_tap, daemon=True, name="adb-direct-tap").start()
                    if (_adb_clicker._monkey_disabled is not True) and tap_done_ev.wait(timeout=0.06):
                        if tap_out.get("ok"):
                            body["auto_clicked"] = True
                            body["auto_click_ms"] = int(tap_out.get("ms") or 0)
                            body["auto_click_transport"] = str(tap_out.get("transport") or "monkey")
                        else:
                            body["auto_clicked"] = False
                            if q_tap_key:
                                with _auto_click_lock:
                                    if q_tap_key in _auto_clicked_keys:
                                        _auto_clicked_keys.remove(q_tap_key)
                    else:
                        body["auto_clicked"] = True
                        body["auto_click_ms"] = 0
                        body["auto_click_transport"] = "async"
        if isinstance(body, dict) and not isinstance(sys.stdout, _StdoutEventTee):
            phase_b = str(body.get("phase") or "")
            if phase_b == "FULL_CARD":
                _emit_route_log(
                    f"[{body.get('decision', 'SOLVED')} | {body.get('payload_mode', 'TEXT-ONLY')}] "
                    f"{body.get('model', '')} -> JAWABAN: {body.get('answer', '')}",
                    "warn" if body.get("needs_check") else "info",
                )
            elif phase_b == "QUESTION_ONLY":
                _emit_route_log(
                    f"[PRESOLVE | {body.get('decision', 'PREDICTED')}] {body.get('predicted_answer', '')}",
                    "info",
                )
        return jsonify(body), status

    return app, token, solver
