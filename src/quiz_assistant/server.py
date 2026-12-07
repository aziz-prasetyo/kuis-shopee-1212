"""Flask D-Day web server exposing /, /warmup, /balance, /solve, and /health."""

from __future__ import annotations

import base64
import io
import json
import logging
import secrets
from typing import Any

import flask.cli
from flask import Flask, Response, jsonify, render_template, request
from PIL import Image

from .config import (
    BACKUP_MODEL,
    CAPTURE_POLL_MS,
    DEFAULT_PROFILE,
    DEFAULT_SEARCH_MODE,
    DEFAULT_STOP_ON_SPECTATOR,
    MODEL_PROFILES,
    PRIMARY_MODEL,
    STABLE_CONSECUTIVE_FRAMES,
    load_api_key,
    resolve_profile_key,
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


def serve_app(app: Flask, host: str, port: int, threads: int = 8) -> None:
    """Run Flask app via multi-threaded Waitress WSGI (graceful Werkzeug fallback if absent)."""
    if not callable(app) and hasattr(app, "run"):
        app.run(host=host, port=int(port), threaded=True, use_reloader=False)
        return
    try:
        from waitress import serve as _waitress_serve

        _waitress_serve(
            app,
            host=host,
            port=int(port),
            threads=max(4, int(threads)),
            channel_timeout=30,
            cleanup_interval=15,
            _quiet=True,
        )
        return
    except ImportError:
        pass
    app.run(host=host, port=int(port), threaded=True, use_reloader=False)


def create_app(
    solver: QuizSolver | None = None,
    session_token: str | None = None,
    default_profile: str = DEFAULT_PROFILE,
    default_search_mode: str = DEFAULT_SEARCH_MODE,
    transition_settle_ms: int | None = None,
    default_stop_on_spectator: bool | None = None,
) -> tuple[Flask, str, QuizSolver]:
    """Create and configure the Flask app, session token, and QuizSolver."""
    default_profile = resolve_profile_key(default_profile)
    settle_ms = resolve_transition_settle_ms(transition_settle_ms)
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

    token = session_token or secrets.token_urlsafe(16)
    app = Flask(__name__, template_folder="templates")
    app.json.compact = True
    app.json.sort_keys = False
    solver.client.start_keepalive_heartbeat()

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
                "profiles": list(MODEL_PROFILES.keys()),
                "transition_settle_ms": settle_ms,
                "capture_poll_ms": CAPTURE_POLL_MS,
                "effective_poll_ms": effective_poll_ms,
                "stable_consecutive_frames": STABLE_CONSECUTIVE_FRAMES,
                "stop_on_spectator": solver.is_spectator_stopped(),
            }
        ), 200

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
            capture_poll_ms=CAPTURE_POLL_MS,
            effective_poll_ms=effective_poll_ms,
            stable_consecutive_frames=STABLE_CONSECUTIVE_FRAMES,
            default_stop_on_spectator=solver.is_spectator_stopped(),
        )
        return Response(html, mimetype="text/html")

    @app.route("/warmup", methods=["POST"])
    def warmup() -> tuple[Any, int]:
        if not _is_authorized():
            return jsonify({"error": "unauthorized"}), 403
        try:
            ok, codes, ms, bal = solver.client.warmup_pool()
            return jsonify({"ok": ok, "ms": ms, "codes": codes, "balance": bal}), (200 if ok else 400)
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
            print(f"[SPECTATOR-CONTROL] action=stop cancelled={cancelled}", flush=True)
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
                    print(
                        f"[AUTO-LOCK] {' '.join(parts_log)} (target={settle_ms}ms)",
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
        return jsonify(body), status

    return app, token, solver
