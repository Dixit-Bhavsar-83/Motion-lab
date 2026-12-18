import argparse
import logging
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from threading import Lock
from time import monotonic
from uuid import uuid4

import numpy as np
from flask import Flask, jsonify, request, send_from_directory
from PIL import Image, UnidentifiedImageError

from .engine import VisionEngine

ROOT = Path(__file__).resolve().parent.parent
MODEL_DIR = ROOT / "public" / "models"
MODEL_NAMES = ("face_landmarker.task", "hand_landmarker.task")
MAX_FRAME_BYTES = 1_000_000
SESSION_LIMIT = 6
IDLE_TIMEOUT = 300


@dataclass
class CameraSession:
    engine: VisionEngine
    last_seen: float = field(default_factory=monotonic)
    lock: Lock = field(default_factory=Lock)


def create_app(test_config=None):
    app = Flask(__name__, static_folder=None)
    app.config.update(
        MAX_CONTENT_LENGTH=MAX_FRAME_BYTES,
        MODEL_DIR=MODEL_DIR,
        BUILD_DIR=ROOT / "dist",
        TRUSTED_HOSTS=["127.0.0.1", "localhost", "[::1]"],
    )
    if test_config:
        app.config.update(test_config)

    sessions = {}
    registry_lock = Lock()
    closing = False

    def ready():
        return all((app.config["MODEL_DIR"] / name).is_file() for name in MODEL_NAMES)

    def prune_sessions():
        now = monotonic()
        for key, session in list(sessions.items()):
            if now - session.last_seen > IDLE_TIMEOUT and session.lock.acquire(blocking=False):
                try:
                    del sessions[key]
                    session.engine.close()
                finally:
                    session.lock.release()

    def close_all_sessions(timeout=1.0):
        nonlocal closing
        with registry_lock:
            closing = True
            remaining = list(sessions.values())
            sessions.clear()
        deadline = monotonic() + timeout
        released = True
        for session in remaining:
            if not session.lock.acquire(timeout=max(0, deadline - monotonic())):
                app.logger.error("A vision session was still busy at shutdown")
                released = False
                continue
            try:
                session.engine.close()
            except Exception:
                app.logger.exception("Failed to close a vision session at shutdown")
                released = False
            finally:
                session.lock.release()
        app.logger.info("Released local tracking sessions (clean=%s)", released)
        return released

    app.extensions["motionlab.close_sessions"] = close_all_sessions

    @app.before_request
    def same_origin_api():
        if not request.path.startswith("/api/"):
            return None
        origin = request.headers.get("Origin")
        if request.headers.get("Sec-Fetch-Site") in {"cross-site", "same-site"} or (
            origin is not None and origin != request.host_url.rstrip("/")
        ):
            return jsonify(error="The vision API can only be used from the local studio."), 403
        return None

    @app.after_request
    def local_privacy_headers(response):
        response.headers["Permissions-Policy"] = "camera=(self), microphone=()"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/health")
    def health():
        return jsonify(engine="motionlab-python", ready=ready())

    @app.post("/api/sessions")
    def create_session():
        if not ready():
            return jsonify(error="MediaPipe model files are missing."), 503
        with registry_lock:
            if closing:
                return jsonify(error="The vision service is shutting down."), 503
            prune_sessions()
            if len(sessions) >= SESSION_LIMIT:
                return jsonify(error="Too many active local camera sessions."), 429
            key = uuid4().hex
            sessions[key] = CameraSession(VisionEngine(app.config["MODEL_DIR"]))
        return jsonify(id=key), 201

    @app.post("/api/sessions/<key>/track")
    def track_frame(key):
        if request.mimetype != "image/jpeg":
            return jsonify(error="Send a JPEG camera frame."), 415
        with registry_lock:
            session = sessions.get(key)
            if session is None:
                return jsonify(error="Camera session not found."), 404
            if monotonic() - session.last_seen > IDLE_TIMEOUT:
                prune_sessions()
                return jsonify(error="Camera session expired."), 410
            if not session.lock.acquire(blocking=False):
                return jsonify(error="This session is already processing a frame."), 429
        try:
            session.last_seen = monotonic()
            try:
                with Image.open(BytesIO(request.get_data(cache=False))) as source:
                    if (source.format != "JPEG" or min(source.size) < 32
                            or max(source.size) > 1280):
                        return jsonify(error="Invalid JPEG frame dimensions or format."), 400
                    pixels = np.asarray(source.convert("RGB"))
            except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError):
                return jsonify(error="Invalid JPEG frame."), 400

            try:
                return jsonify(session.engine.detect(
                    pixels,
                    track_face=request.args.get("face", "1") == "1",
                    track_hands=request.args.get("hands", "1") == "1",
                ))
            except (RuntimeError, ValueError, OSError):
                app.logger.exception("Local tracking failed")
                return jsonify(error="The local tracking engine failed to process the frame."), 500
        finally:
            session.lock.release()

    @app.delete("/api/sessions/<key>")
    def close_session(key):
        with registry_lock:
            session = sessions.pop(key, None)
        if session:
            with session.lock:
                session.engine.close()
        return "", 204

    @app.get("/")
    def index():
        build = app.config["BUILD_DIR"]
        if not (build / "index.html").exists():
            return "Studio not built. From the project folder, run: npm ci && npm run build\n", 503
        return send_from_directory(build, "index.html")

    @app.get("/<path:path>")
    def asset(path):
        mimetype = "application/wasm" if path.endswith(".wasm") else None
        return send_from_directory(app.config["BUILD_DIR"], path, mimetype=mimetype)

    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run MotionLab on this computer only.")
    parser.add_argument("--port", type=int, default=8000, help="Local port (default: 8000)")
    args = parser.parse_args()
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    print(f"MotionLab developer web mode: http://127.0.0.1:{args.port}", flush=True)
    create_app().run(host="127.0.0.1", port=args.port, debug=False, threaded=True)