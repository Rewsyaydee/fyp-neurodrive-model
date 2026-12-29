#!/usr/bin/env python3
"""NeuroDrive Session Library & Review dashboard.

Standalone local Flask app (http://127.0.0.1:8000) that reads saved session
files in data/ and labels in data/labels/. It does not need the Muse, OpenMuse,
or the game. It can label sessions, store questionnaires, export the frozen
study dataset, run the pre-registered analysis, and display model results.
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import threading
import time
import uuid
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from flask import Flask, jsonify, render_template, request, send_from_directory  # noqa: E402

from neurodrive import session_catalog as catalog  # noqa: E402
from neurodrive.questionnaires import questionnaire_schema, score_session  # noqa: E402

DATA_DIR = ROOT / "data"
MODEL_OUT = ROOT / "artifacts" / "models" / "study_v1"
JOBS_DIR = DATA_DIR / "metadata" / "jobs"
HOST = "127.0.0.1"
PORT = 8000
URL = f"http://{HOST}:{PORT}"

app = Flask(
    __name__,
    template_folder=str(ROOT / "templates"),
    static_folder=str(ROOT / "review_assets"),
    static_url_path="/assets",
)
app.config["JSON_SORT_KEYS"] = False
app.jinja_env.trim_blocks = True
app.jinja_env.lstrip_blocks = True


# ----------------------------------------------------------------------
# Pages
# ----------------------------------------------------------------------
@app.route("/")
def library_page():
    return render_template("review_library.html", active_page="library")


@app.route("/session/<session_id>")
def session_page(session_id: str):
    return render_template("review_session.html", active_page="library", session_id=session_id)


@app.route("/assets/questionnaire.js")
def questionnaire_shared_js():
    """Serve the shared questionnaire renderer used by live + Review."""
    return send_from_directory(ROOT / "static", "questionnaire.js")


@app.route("/assets/neurodrive-theme.css")
def shared_theme_css():
    """Serve the shared OpenDyslexic/Hermes-inspired theme for both dashboards."""
    return send_from_directory(ROOT / "static", "neurodrive-theme.css")


@app.route("/assets/fonts/opendyslexic/<path:filename>")
def shared_font_file(filename: str):
    """Serve bundled OpenDyslexic WOFF2 files to the Review dashboard."""
    return send_from_directory(ROOT / "static" / "fonts" / "opendyslexic", filename)


@app.route("/compare")
def compare_page():
    return render_template("review_compare.html", active_page="compare")


@app.route("/results")
def results_page():
    return render_template("review_results.html", active_page="results")


@app.route("/api/health")
def health():
    return jsonify({"ok": True, "app": "neurodrive-review", "version": 1, "time": datetime.now().isoformat(timespec="seconds")})


# ----------------------------------------------------------------------
# Catalog / labels API
# ----------------------------------------------------------------------
@app.route("/api/taxonomy")
def taxonomy_api():
    return jsonify({"ok": True, "taxonomy": catalog.load_taxonomy()})


@app.route("/api/questionnaire-schema")
def questionnaire_schema_api():
    return jsonify({"ok": True, "schema": questionnaire_schema()})


@app.route("/api/sessions")
def sessions_api():
    try:
        manifest = catalog.build_manifest(data_dir=DATA_DIR, write=True)
        legacy = catalog.legacy_summary(DATA_DIR)
        return jsonify({"ok": True, "manifest": manifest, "legacy": legacy})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/session/<session_id>")
def session_api(session_id: str):
    try:
        detail = catalog.session_detail(session_id, data_dir=DATA_DIR)
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500
    if detail is None:
        return jsonify({"ok": False, "error": "session not found"}), 404
    return jsonify({"ok": True, **detail})


@app.route("/api/session/<session_id>/labels", methods=["POST"])
def save_labels_api(session_id: str):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"ok": False, "errors": ["invalid JSON payload"]}), 400
    taxonomy = catalog.load_taxonomy()
    try:
        cleaned, errors = catalog.save_labels(session_id, payload, taxonomy, labels_dir=DATA_DIR / "labels")
    except Exception as exc:
        return jsonify({"ok": False, "errors": [str(exc)]}), 500
    if errors:
        return jsonify({"ok": False, "errors": errors}), 400
    manifest = catalog.build_manifest(data_dir=DATA_DIR, write=True)
    summary = next((item for item in manifest["sessions"] if item["id"] == session_id), None)
    detail = catalog.session_detail(session_id, data_dir=DATA_DIR)
    return jsonify({"ok": True, "summary": summary, "detail": detail, "saved": cleaned})


def _compare_rows(manifest: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    raw_dir = DATA_DIR / "raw"
    labels_dir = DATA_DIR / "labels"
    for summary in manifest["sessions"]:
        if summary["status"] != "ready":
            continue
        session_id = summary["id"]
        labels = catalog.load_labels(session_id, labels_dir)
        features = catalog.load_features(session_id, raw_dir)
        scores = score_session(labels.get("questionnaires") or {})
        segments = labels.get("segments") or []
        row: Dict[str, Any] = {
            "display_name": summary.get("display_name") or summary.get("id") or summary["alias"],
            "alias": summary["alias"],
            "started_at": summary.get("started_at"),
            "duration_s": summary.get("duration_s"),
            "condition_order": labels.get("condition_order") or "",
            "tags": labels.get("session_tags") or [],
        }
        for condition, timepoint in (("CALM", "post_calm"), ("STRESS", "post_stress")):
            cond_segments = [seg for seg in segments if str(seg.get("condition")).upper() == condition]
            inside = [
                item
                for item in features
                if any(
                    float(seg["start_lsl_s"]) <= item["timestamp_lsl_s"] <= float(seg["end_lsl_s"])
                    for seg in cond_segments
                )
            ]
            anxieties = [item["anxiety"] for item in inside if item.get("anxiety") is not None]
            qualities = [item["signal_quality"] for item in inside if item.get("signal_quality") is not None]
            good = sum(1 for value in qualities if value >= catalog.MIN_GOOD_FEATURE_PCT)
            valid = sum(1 for item in inside if catalog._feature_is_valid(item))
            duration = sum(max(0.0, float(seg["end_lsl_s"]) - float(seg["start_lsl_s"])) for seg in cond_segments)
            key = condition.lower()
            row[f"{key}_duration_s"] = round(duration, 1)
            row[f"{key}_anxiety_mean"] = round(sum(anxieties) / len(anxieties), 1) if anxieties else None
            row[f"{key}_anxiety_max"] = round(max(anxieties), 1) if anxieties else None
            row[f"{key}_quality_good_pct"] = round(good / len(qualities) * 100.0, 1) if qualities else None
            row[f"{key}_quality_valid_pct"] = round(valid / len(inside) * 100.0, 1) if inside else None
            q_scores = scores.get(timepoint, {}).get("instruments", {})
            stai = q_scores.get("stai6", {})
            sam = q_scores.get("sam", {})
            tlx = q_scores.get("nasa_tlx", {})
            row[f"{key}_stai6_raw"] = stai.get("raw")
            row[f"{key}_stai6_normalized"] = stai.get("normalized")
            row[f"{key}_sam_arousal"] = sam.get("arousal")
            row[f"{key}_sam_valence"] = sam.get("valence")
            row[f"{key}_nasa_tlx_mean"] = tlx.get("mean")
            post = q_scores.get("post_condition", {})
            row[f"{key}_stress_rating"] = post.get("stress_rating")
        rows.append(row)
    return rows


@app.route("/api/compare")
def compare_api():
    try:
        manifest = catalog.build_manifest(data_dir=DATA_DIR, write=True)
        rows = _compare_rows(manifest)
        return jsonify(
            {
                "ok": True,
                "sessions": rows,
                "counts": manifest["counts"],
                "note": "Only sessions with status Ready are included in comparisons.",
            }
        )
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


# ----------------------------------------------------------------------
# Results
# ----------------------------------------------------------------------
@app.route("/api/results")
def results_api():
    metrics_path = MODEL_OUT / "metrics.json"
    if not metrics_path.exists():
        return jsonify(
            {
                "ok": True,
                "available": False,
                "message": "No study model results yet. Export the dataset and run the study analysis.",
            }
        )
    try:
        metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500
    images = sorted(path.name for path in MODEL_OUT.glob("*.png"))
    manipulation_md = ""
    md_path = MODEL_OUT / "manipulation_check.md"
    if md_path.exists():
        manipulation_md = md_path.read_text(encoding="utf-8", errors="replace")
    manifest_path = MODEL_OUT / "run_manifest.json"
    run_manifest = {}
    if manifest_path.exists():
        try:
            run_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return jsonify(
        {
            "ok": True,
            "available": True,
            "metrics": metrics,
            "images": images,
            "manipulation_md": manipulation_md,
            "run_manifest": run_manifest,
        }
    )


@app.route("/model-asset/<path:filename>")
def model_asset(filename: str):
    return send_from_directory(MODEL_OUT, filename, max_age=0)


# ----------------------------------------------------------------------
# Background jobs (dataset export / study analysis)
# ----------------------------------------------------------------------
_jobs_lock = threading.Lock()
_jobs: Dict[str, Dict[str, Any]] = {}
_current_job: Optional[str] = None

JOB_SCRIPTS = {
    "export": ["analysis/export_study_dataset.py"],
    "train": ["analysis/train_study_model.py"],
}


def _run_job(job_id: str, kind: str) -> None:
    global _current_job
    script = JOB_SCRIPTS[kind]
    JOBS_DIR.mkdir(parents=True, exist_ok=True)
    log_path = JOBS_DIR / f"{job_id}.log"
    job = _jobs[job_id]
    job["log_path"] = str(log_path)
    try:
        environment = os.environ.copy()
        environment["PYTHONUTF8"] = "1"
        environment["PYTHONUNBUFFERED"] = "1"
        with log_path.open("w", encoding="utf-8", errors="replace") as log_file:
            process = subprocess.Popen(
                [sys.executable, *script],
                cwd=str(ROOT),
                env=environment,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            assert process.stdout is not None
            for line in process.stdout:
                line = line.rstrip("\n")
                log_file.write(line + "\n")
                log_file.flush()
                with _jobs_lock:
                    job["log"].append(line)
                    if len(job["log"]) > 4000:
                        job["log"] = job["log"][-4000:]
            return_code = process.wait()
        with _jobs_lock:
            job["return_code"] = return_code
            job["status"] = "ok" if return_code == 0 else "error"
            job["finished_at"] = datetime.now().isoformat(timespec="seconds")
    except Exception as exc:
        with _jobs_lock:
            job["status"] = "error"
            job["error"] = str(exc)
            job["finished_at"] = datetime.now().isoformat(timespec="seconds")
            job["log"].append(f"ERROR: {exc}")
    finally:
        with _jobs_lock:
            if _current_job == job_id:
                _current_job = None
        try:
            (JOBS_DIR / f"{job_id}.json").write_text(
                json.dumps(
                    {key: value for key, value in job.items() if key != "log"},
                    indent=2,
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
        except Exception:
            pass


def _start_job(kind: str):
    global _current_job
    if kind not in JOB_SCRIPTS:
        return jsonify({"ok": False, "error": f"unknown job type: {kind}"}), 400
    with _jobs_lock:
        if _current_job is not None:
            running = _jobs.get(_current_job)
            if running and running.get("status") == "running":
                return jsonify({"ok": False, "error": "A study pipeline job is already running.", "job": _public_job(running)}), 409
        job_id = datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:6]
        job = {
            "id": job_id,
            "kind": kind,
            "status": "running",
            "started_at": datetime.now().isoformat(timespec="seconds"),
            "finished_at": None,
            "return_code": None,
            "log": [],
        }
        _jobs[job_id] = job
        _current_job = job_id
    thread = threading.Thread(target=_run_job, args=(job_id, kind), daemon=True, name=f"review-job-{kind}")
    thread.start()
    return jsonify({"ok": True, "job": _public_job(job)})


def _public_job(job: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": job["id"],
        "kind": job["kind"],
        "status": job["status"],
        "started_at": job.get("started_at"),
        "finished_at": job.get("finished_at"),
        "return_code": job.get("return_code"),
        "error": job.get("error"),
        "log": "\n".join(job.get("log") or []),
    }


@app.route("/api/jobs/export", methods=["POST"])
def job_export():
    return _start_job("export")


@app.route("/api/jobs/train", methods=["POST"])
def job_train():
    return _start_job("train")


@app.route("/api/jobs/<job_id>")
def job_status(job_id: str):
    with _jobs_lock:
        job = _jobs.get(job_id)
        if job is None:
            return jsonify({"ok": False, "error": "job not found"}), 404
        return jsonify({"ok": True, "job": _public_job(job)})


@app.route("/api/jobs")
def jobs_list():
    with _jobs_lock:
        jobs = [_public_job(job) for job in sorted(_jobs.values(), key=lambda item: item["started_at"])]
    return jsonify({"ok": True, "jobs": jobs[-10:], "running": next((j["id"] for j in jobs if j["status"] == "running"), None)})


# ----------------------------------------------------------------------
# Entry point
# ----------------------------------------------------------------------
def _port_in_use(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description="NeuroDrive Session Library & Review dashboard")
    parser.add_argument("--host", default=HOST)
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()

    url = f"http://{args.host}:{args.port}"
    if _port_in_use(args.host, args.port):
        print(f"Review dashboard already running at {url}")
        if not args.no_browser and os.environ.get("NEURODRIVE_NO_BROWSER", "").strip().lower() not in ("1", "true", "yes"):
            try:
                webbrowser.open(url)
            except Exception:
                pass
        return 0

    print("=" * 64)
    print("NeuroDrive - Session Library & Review")
    print("=" * 64)
    print(f"URL: {url}")
    print("Reads data/raw, data/labels, data/processed and artifacts/models/study_v1.")
    print("No Muse, OpenMuse, or game is required. Press Ctrl+C to stop.")
    print()
    if not args.no_browser and os.environ.get("NEURODRIVE_NO_BROWSER", "").strip().lower() not in ("1", "true", "yes"):
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    app.run(host=args.host, port=args.port, debug=args.debug, threaded=True, use_reloader=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
