"""NeuroDrive live EEG dashboard.

The server starts even when the Muse is switched off. The launcher can create
the recording automatically when the Muse stream appears; a browser session can
also name the recording. Raw EEG is recorded continuously, segment markers are
accepted from the dashboard, and the LSL worker reconnects automatically after a
Bluetooth or OpenMuse interruption.
"""

from __future__ import annotations

import io
import json
import os
import threading
import time
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Tuple

from flask import Flask, jsonify, render_template, request, send_file
from flask_socketio import SocketIO, emit

from neurodrive.live_session import LiveSessionManager, SessionError
from neurodrive.protocol import ProtocolError

APP_NAME = "NeuroDrive"
DATA_DIR_NAME = "data"
DASHBOARD_URL = "http://127.0.0.1:5000"
CSV_PREFIX = "neurodrive_session"

app = Flask(__name__)
app.config["SECRET_KEY"] = "neurodrive_secret_key"
socketio = SocketIO(app, cors_allowed_origins="*")

try:
    from static import register_static_routes

    register_static_routes(app)
except Exception:
    pass

manager: LiveSessionManager | None = None
_shutdown_lock = threading.Lock()
_shutdown_requested = False


def request_shutdown() -> None:
    """Stop the local dashboard after the save response has been sent."""
    global _shutdown_requested
    with _shutdown_lock:
        if _shutdown_requested:
            return
        _shutdown_requested = True

    def _stop() -> None:
        time.sleep(0.8)
        os._exit(0)

    print("Dashboard shutdown requested; session data are saved.")
    threading.Thread(target=_stop, name="neurodrive-shutdown", daemon=True).start()


def _error(message: str, status: int = 400):
    return jsonify({"ok": False, "error": message}), status


def _manager() -> LiveSessionManager:
    if manager is None:
        raise SessionError("The session manager is not initialized.")
    return manager


@app.route("/")
def index():
    return render_template("fypdashboard.html")


@app.route("/hud")
def hud_overlay():
    """Compact HUD rendered inside the always-on-top game overlay."""
    return render_template("hud_overlay.html")


@app.route("/stage-overlay")
def stage_overlay():
    """Full-screen dark protocol prompt/media layer for the overlay window."""
    return render_template("stage_overlay.html")


@app.route("/api/state")
def get_state():
    try:
        return jsonify(_manager().get_state())
    except Exception as exc:
        return _error(str(exc), 500)


@app.route("/api/session/start", methods=["POST"])
def start_session():
    payload = request.get_json(silent=True) or {}
    session_name = str(payload.get("session_id") or payload.get("session_name") or "").strip()
    display_name = str(payload.get("display_name") or session_name).strip()
    try:
        state = _manager().start_session(
            session_id=session_name,
            display_name=display_name,
            participant=str(payload.get("participant") or ""),
            condition=str(payload.get("condition") or ""),
            notes=str(payload.get("notes") or ""),
        )
        return jsonify(state)
    except SessionError as exc:
        return _error(str(exc), 409)
    except Exception as exc:
        return _error(str(exc), 500)


@app.route("/api/session/end", methods=["POST"])
def end_session():
    try:
        return jsonify(_manager().end_session())
    except Exception as exc:
        return _error(str(exc), 500)


@app.route("/api/session/close", methods=["POST"])
def close_session():
    try:
        state = _manager().end_session()
        request_shutdown()
        return jsonify(state)
    except Exception as exc:
        return _error(str(exc), 500)


@app.route("/api/segment/start", methods=["POST"])
def start_segment():
    payload = request.get_json(silent=True) or {}
    try:
        return jsonify(
            _manager().start_segment(
                condition=str(payload.get("condition") or "CALM"),
                label=str(payload.get("label") or ""),
            )
        )
    except SessionError as exc:
        return _error(str(exc), 409)
    except Exception as exc:
        return _error(str(exc), 500)


@app.route("/api/segment/end", methods=["POST"])
def end_segment():
    try:
        return jsonify(_manager().end_segment())
    except SessionError as exc:
        return _error(str(exc), 409)
    except Exception as exc:
        return _error(str(exc), 500)


@app.route("/api/marker", methods=["POST"])
def add_marker():
    payload = request.get_json(silent=True) or {}
    try:
        return jsonify(
            _manager().add_marker(
                marker=str(payload.get("marker") or ""),
                label=str(payload.get("label") or ""),
            )
        )
    except SessionError as exc:
        return _error(str(exc), 409)
    except Exception as exc:
        return _error(str(exc), 500)


@app.route("/api/sessions")
def get_sessions():
    try:
        return jsonify({"sessions": _manager().list_sessions()})
    except Exception:
        return jsonify({"sessions": []})


@app.route("/api/session/<session_id>")
def get_session_data(session_id: str):
    """Return metadata for a new session, or legacy CSV rows for old files."""
    data_dir = Path(__file__).resolve().parent / DATA_DIR_NAME
    legacy = data_dir / session_id
    if session_id.startswith(CSV_PREFIX) and legacy.exists() and legacy.suffix == ".csv":
        records = []
        with legacy.open("r", encoding="utf-8", errors="replace") as handle:
            import csv

            for row in csv.DictReader(handle):
                records.append(row)
        return jsonify({"records": records[-1000:]})
    try:
        return jsonify(_manager().get_session_metadata(session_id))
    except SessionError as exc:
        return _error(str(exc), 404)
    except Exception as exc:
        return _error(str(exc), 500)


@app.route("/api/session/<session_id>/download")
def download_session(session_id: str):
    try:
        content, filename = _manager().build_session_zip(session_id)
        return send_file(
            io.BytesIO(content),
            mimetype="application/zip",
            as_attachment=True,
            download_name=filename,
        )
    except SessionError as exc:
        return _error(str(exc), 404)
    except Exception as exc:
        return _error(str(exc), 500)


@app.route("/api/status")
def get_status():
    """Compatibility endpoint for older dashboards and the demo app."""
    try:
        state = _manager().get_state()
    except Exception:
        return jsonify({"status": "Not initialized", "is_running": False})
    return jsonify(
        {
            "status": state["stream"]["detail"],
            "is_running": state["session"]["active"],
            "stream_name": state["stream"]["name"],
            "sequence": state["counts"]["features"],
            "latest_payload": state["latest"],
            "state": state,
        }
    )


@app.route("/api/stream/probe")
def probe_stream():
    """Report whether an EEG stream is advertising, without recording."""
    try:
        return jsonify({"ok": True, "stream": _manager().probe_stream()})
    except Exception as exc:
        return _error(str(exc), 500)


@app.route("/api/questionnaire-schema")
def questionnaire_schema_api():
    from neurodrive.questionnaires import questionnaire_schema

    return jsonify({"ok": True, "schema": questionnaire_schema()})


@app.route("/api/protocol/config")
def protocol_config():
    """Central protocol configuration (durations, prompts, media paths)."""
    try:
        from neurodrive.questionnaires import questionnaire_schema

        return jsonify(
            {
                "ok": True,
                "config": _manager().protocol_config(),
                "questionnaire_schema": questionnaire_schema(),
            }
        )
    except Exception as exc:
        return _error(str(exc), 500)


@app.route("/api/questionnaire", methods=["POST"])
def save_live_questionnaire():
    """Save the currently due live questionnaire gate or log an explicit skip."""
    payload = request.get_json(silent=True) or {}
    timepoint = str(payload.get("timepoint") or "").strip()
    skip_reason = payload.get("skip_reason")
    answers = payload.get("answers")
    try:
        state = _manager().save_questionnaire(
            timepoint,
            answers if isinstance(answers, dict) else {},
            skip_reason=skip_reason if skip_reason is not None else None,
        )
        return jsonify(state)
    except ProtocolError as exc:
        return _error(str(exc), 409)
    except SessionError as exc:
        return _error(str(exc), 409)
    except Exception as exc:
        return _error(str(exc), 500)


@app.route("/api/protocol/start-scenario", methods=["POST"])
def protocol_start_scenario():
    """Resume from the manual simulator setup gate (Start Scenario 1/2)."""
    payload = request.get_json(silent=True) or {}
    gate = (
        payload.get("gate")
        or payload.get("stage_id")
        or payload.get("scenario")
        or payload.get("stage")
    )
    try:
        state = _manager().start_protocol_scenario(gate)
        return jsonify(state)
    except ProtocolError as exc:
        return _error(str(exc), 409)
    except SessionError as exc:
        return _error(str(exc), 409)
    except Exception as exc:
        return _error(str(exc), 500)


@app.route("/api/protocol/start-anyway", methods=["POST"])
def protocol_start_anyway():
    """Override the preflight signal gate and start the protocol."""
    try:
        return jsonify(_manager().override_signal_check())
    except ProtocolError as exc:
        return _error(str(exc), 409)
    except SessionError as exc:
        return _error(str(exc), 409)
    except Exception as exc:
        return _error(str(exc), 500)


@app.route("/api/protocol/pause", methods=["POST"])
def protocol_pause():
    try:
        return jsonify(_manager().pause_protocol())
    except ProtocolError as exc:
        return _error(str(exc), 409)
    except SessionError as exc:
        return _error(str(exc), 409)
    except Exception as exc:
        return _error(str(exc), 500)


@app.route("/api/protocol/resume", methods=["POST"])
def protocol_resume():
    try:
        return jsonify(_manager().resume_protocol())
    except ProtocolError as exc:
        return _error(str(exc), 409)
    except SessionError as exc:
        return _error(str(exc), 409)
    except Exception as exc:
        return _error(str(exc), 500)


@app.route("/api/protocol/next-stage", methods=["POST"])
def protocol_next_stage():
    try:
        return jsonify(_manager().next_protocol_stage())
    except ProtocolError as exc:
        return _error(str(exc), 409)
    except SessionError as exc:
        return _error(str(exc), 409)
    except Exception as exc:
        return _error(str(exc), 500)


@app.route("/api/protocol/exit", methods=["POST"])
def protocol_exit():
    try:
        return jsonify(_manager().exit_protocol())
    except ProtocolError as exc:
        return _error(str(exc), 409)
    except SessionError as exc:
        return _error(str(exc), 409)
    except Exception as exc:
        return _error(str(exc), 500)


@app.route("/api/eeg/recent")
def eeg_recent():
    """Recent raw EEG samples for the live multi-channel graph."""
    try:
        seconds_raw = request.args.get("seconds", "10")
        try:
            seconds = float(seconds_raw)
        except (TypeError, ValueError):
            seconds = 10.0
        seconds = max(0.5, min(30.0, seconds))
        filtered = str(request.args.get("filtered", "")).strip().lower() in {"1", "true", "yes", "on"}
        return jsonify({"ok": True, **_manager().recent_eeg(seconds, filtered=filtered)})
    except Exception as exc:
        return _error(str(exc), 500)


MUSE_METADATA_DIR = Path(__file__).resolve().parent / "data" / "metadata"
MUSE_STATUS_PATH = MUSE_METADATA_DIR / "muse_status.json"
MUSE_RECONNECT_FLAG = MUSE_METADATA_DIR / "muse_reconnect.flag"


@app.route("/api/muse/status")
def muse_status():
    """Connection state written by the session supervisor (OpenMuse watchdog)."""
    try:
        if MUSE_STATUS_PATH.exists():
            data = json.loads(MUSE_STATUS_PATH.read_text(encoding="utf-8", errors="replace"))
            state = str(data.get("state") or "")
            if state in {"stopped", "idle"}:
                return jsonify({"ok": True, "available": False, "status": None})
            updated = str(data.get("updated_at") or "")
            stale = False
            if updated:
                try:
                    age = (datetime.now() - datetime.fromisoformat(updated)).total_seconds()
                    stale = age > 15
                except ValueError:
                    stale = False
            if not stale:
                return jsonify({"ok": True, "available": True, "status": data})
    except Exception:
        pass
    return jsonify({"ok": True, "available": False, "status": None})


@app.route("/api/muse/reconnect", methods=["POST"])
def muse_reconnect():
    """Ask the supervisor to restart the OpenMuse / Muse S Athena connection."""
    try:
        MUSE_METADATA_DIR.mkdir(parents=True, exist_ok=True)
        MUSE_RECONNECT_FLAG.write_text(datetime.now().isoformat(), encoding="utf-8")
        return jsonify({"ok": True, "message": "Reconnect requested"})
    except Exception as exc:
        return _error(str(exc), 500)


@app.route("/api/start", methods=["POST"])
def legacy_start():
    """Compatibility helper: start a timestamped session without a modal."""
    try:
        instance = _manager()
        if instance.active:
            return jsonify({"success": False, "message": "Already running"})
        session_id = f"SESSION_{datetime.now():%Y%m%d_%H%M%S}"
        instance.start_session(session_id=session_id, display_name=session_id)
        return jsonify({"success": True, "message": "Session started"})
    except Exception as exc:
        return jsonify({"success": False, "message": str(exc)}), 500


@app.route("/api/stop", methods=["POST"])
def legacy_stop():
    try:
        _manager().end_session()
        return jsonify({"success": True, "message": "Session stopped"})
    except Exception as exc:
        return jsonify({"success": False, "message": str(exc)}), 500


@socketio.on("connect")
def handle_connect():
    emit("connected", {"message": "Connected to NeuroDrive"})
    try:
        emit("state_update", _manager().get_state())
    except Exception:
        pass


@socketio.on("disconnect")
def handle_disconnect():
    print("Dashboard client disconnected")


def build_app_paths() -> Tuple[Path, Path]:
    root = Path(__file__).resolve().parent
    return root, root / DATA_DIR_NAME


def open_dashboard() -> None:
    if os.environ.get("NEURODRIVE_NO_BROWSER", "").strip().lower() in {"1", "true", "yes"}:
        return
    try:
        webbrowser.open(DASHBOARD_URL)
    except Exception as exc:
        print(f"Could not open browser automatically: {exc}")


def main() -> int:
    global manager

    root, data_dir = build_app_paths()
    manager = LiveSessionManager(data_dir=data_dir, socketio=socketio)
    manager.set_shutdown_callback(request_shutdown)

    print("=" * 64)
    print("NEURODRIVE - live EEG session dashboard")
    print("=" * 64)
    print("The dashboard starts immediately and waits for the Muse stream.")
    print(f"Dashboard: {DASHBOARD_URL}")
    print("Use START_NEURODRIVE.bat for automatic start, or start a session in the browser.")
    print("Press Ctrl+C to stop the server.")
    print()

    defer_browser = os.environ.get("NEURODRIVE_DEFER_BROWSER", "").strip().lower() in {"1", "true", "yes"}
    if not defer_browser:
        threading.Timer(1.0, open_dashboard).start()

    try:
        socketio.run(
            app,
            host="0.0.0.0",
            port=5000,
            debug=False,
            allow_unsafe_werkzeug=True,
        )
    except KeyboardInterrupt:
        pass
    finally:
        if manager is not None:
            manager.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
