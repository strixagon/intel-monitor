#!/usr/bin/env python3
"""
Strixagon Monitor — Flask server (port 8081)
"""

import json
import queue
import threading
import uuid

import os
from flask import Flask, Response, jsonify, render_template, request, send_file

from monitor_core import run_monitor
from pdf_report import generate as generate_pdf
import monitors as mon_store
import scheduler as sched
from email_alerts import load_config, save_config, send_test_email

app = Flask(__name__)

jobs: dict = {}
jobs_lock = threading.Lock()


def _run_job(job_id: str, query: str):
    q = jobs[job_id]["queue"]

    def progress_cb(msg: str):
        q.put({"type": "progress", "msg": msg})

    try:
        data = run_monitor(query, progress_cb)
        with jobs_lock:
            jobs[job_id]["data"] = data
        q.put({"type": "done", "data": data})
    except Exception as e:
        q.put({"type": "error", "msg": str(e)})


# ── Pages ──────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


# ── Scan (manual) ──────────────────────────────────────────────────────────────

@app.route("/scan", methods=["POST"])
def start_scan():
    body = request.json or {}
    query = (body.get("query") or "").strip()
    if not query:
        return jsonify({"error": "query required"}), 400
    job_id = str(uuid.uuid4())
    with jobs_lock:
        jobs[job_id] = {"queue": queue.Queue(), "data": None}
    t = threading.Thread(target=_run_job, args=(job_id, query), daemon=True)
    t.start()
    return jsonify({"job_id": job_id})


@app.route("/stream/<job_id>")
def stream(job_id):
    with jobs_lock:
        if job_id not in jobs:
            return "Not Found", 404

    def generate():
        q = jobs[job_id]["queue"]
        while True:
            try:
                item = q.get(timeout=1)
            except queue.Empty:
                yield ": keep-alive\n\n"
                continue
            yield f"data: {json.dumps(item, ensure_ascii=False)}\n\n"
            if item["type"] in ("done", "error"):
                break

    return Response(
        generate(),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ── Monitors API ───────────────────────────────────────────────────────────────

@app.route("/monitors", methods=["GET"])
def get_monitors():
    return jsonify(mon_store.list_monitors())


@app.route("/monitors", methods=["POST"])
def create_monitor():
    body = request.json or {}
    name = (body.get("name") or "").strip()
    frequency = body.get("frequency", 1)
    if not name:
        return jsonify({"error": "name required"}), 400
    try:
        frequency = int(frequency)
        if frequency not in (1, 6, 24):
            frequency = 1
    except (ValueError, TypeError):
        frequency = 1
    m = mon_store.add_monitor(name, frequency)
    sched.schedule_monitor(m)
    return jsonify(m), 201


@app.route("/monitors/<monitor_id>", methods=["DELETE"])
def delete_monitor(monitor_id):
    sched.unschedule_monitor(monitor_id)
    ok = mon_store.delete_monitor(monitor_id)
    if not ok:
        return jsonify({"error": "not found"}), 404
    return jsonify({"ok": True})


@app.route("/monitors/<monitor_id>", methods=["PATCH"])
def patch_monitor(monitor_id):
    body = request.json or {}
    if "active" in body:
        active = bool(body["active"])
        mon_store.update_monitor(monitor_id, active=active)
        m = mon_store.get_monitor(monitor_id)
        if m:
            if active:
                sched.schedule_monitor(m)
            else:
                sched.unschedule_monitor(monitor_id)
    return jsonify({"ok": True})


# ── Settings API ───────────────────────────────────────────────────────────────

@app.route("/settings", methods=["GET"])
def get_settings():
    cfg = load_config()
    email = cfg.get("email", {})
    return jsonify({
        "email": {
            "sender": email.get("sender", ""),
            "password": "••••••••" if email.get("password") else "",
            "recipient": email.get("recipient", ""),
        }
    })


@app.route("/settings", methods=["POST"])
def save_settings():
    body = request.json or {}
    email = body.get("email", {})
    cfg = load_config()
    existing_pwd = cfg.get("email", {}).get("password", "")
    # Remove ALL whitespace — App Passwords are pasted as "xxxx xxxx xxxx xxxx"
    new_pwd = "".join((email.get("password") or "").split())
    cfg["email"] = {
        "sender": (email.get("sender") or "").strip(),
        "recipient": (email.get("recipient") or "").strip(),
        "password": new_pwd if new_pwd and not new_pwd.startswith("•") else existing_pwd,
    }
    save_config(cfg)
    return jsonify({"ok": True})


@app.route("/test-email", methods=["POST"])
def test_email():
    ok, msg = send_test_email()
    return jsonify({"ok": ok, "msg": msg})


# ── PDF Export ─────────────────────────────────────────────────────────────────

REPORTS_DIR = os.path.join(os.path.dirname(__file__), "reports")


@app.route("/export-pdf", methods=["POST"])
def export_pdf():
    data = request.json
    if not data or not data.get("query"):
        return jsonify({"error": "scan data required"}), 400
    try:
        path = generate_pdf(data, REPORTS_DIR)
        filename = os.path.basename(path)
        return jsonify({"ok": True, "url": f"/reports/{filename}", "filename": filename})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/reports/<filename>")
def serve_report(filename):
    # Prevent directory traversal
    safe = os.path.basename(filename)
    path = os.path.join(REPORTS_DIR, safe)
    if not os.path.exists(path):
        return "Not Found", 404
    return send_file(path, mimetype="application/pdf",
                     as_attachment=True, download_name=safe)


# ── Start background scheduler ─────────────────────────────────────────────────

sched.start(mon_store.list_monitors())


if __name__ == "__main__":
    app.run(debug=False, host="0.0.0.0", port=8081)
