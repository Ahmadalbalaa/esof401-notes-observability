"""Notes service - a small REST API used for the ESOF401 deploy-and-observe assignment.

Business endpoints : GET/POST /notes, GET/DELETE /notes/<id>
Operational        : GET /health, GET /metrics
Demo helpers       : GET /simulate/slow, GET /simulate/error (used to generate interesting traffic)
"""
import os
import random
import re
import threading
import time
import uuid
from datetime import datetime, timezone

from flask import Flask, Response, g, jsonify, request
from werkzeug.exceptions import HTTPException

from .logging_config import setup_logger
from .metrics import Metrics

MAX_TITLE = 100
MAX_BODY = 1000
MAX_NOTES = 1000


def create_app(config=None):
    app = Flask(__name__)
    app.config.update(
        STUDENT_NAME=os.getenv("STUDENT_NAME", "Ahmad Al Balaa"),
        STUDENT_ID=os.getenv("STUDENT_ID", "20232022829"),
        LOG_LEVEL=os.getenv("LOG_LEVEL", "INFO"),
        VERSION="1.0.0",
    )
    if config:
        app.config.update(config)

    student = {"student_name": app.config["STUDENT_NAME"], "student_id": app.config["STUDENT_ID"]}
    log = setup_logger(app.config["LOG_LEVEL"], static_fields={"service": "notes-service", **student})
    metrics = Metrics(app_info={**student, "version": app.config["VERSION"]})
    metrics.set_gauge("notes_stored", "Number of notes currently stored.", 0)
    started = time.time()

    notes = {}
    lock = threading.Lock()
    counter = {"next_id": 1}

    app.extensions["metrics"] = metrics

    # ----- request lifecycle: timing, metrics and access log -----
    @app.before_request
    def start_timer():
        g.start = time.perf_counter()
        g.request_id = request.headers.get("X-Request-ID", uuid.uuid4().hex[:12])

    @app.after_request
    def record(response):
        duration = time.perf_counter() - g.start
        endpoint = re.sub(r"<[^:>]+:", "<", request.url_rule.rule) if request.url_rule else "unmatched"
        metrics.observe_request(request.method, endpoint, response.status_code, duration)
        response.headers["X-Request-ID"] = g.request_id

        fields = {
            "request_id": g.request_id,
            "method": request.method,
            "path": request.path,
            "status": response.status_code,
            "duration_ms": round(duration * 1000, 2),
        }
        if endpoint in ("/health", "/metrics"):
            log.debug("request completed", extra={"fields": fields})  # avoid log noise from polling
        elif response.status_code >= 500:
            log.error("request failed", extra={"fields": fields})
        elif response.status_code >= 400:
            log.warning("request rejected", extra={"fields": fields})
        else:
            log.info("request completed", extra={"fields": fields})
        return response

    # ----- error handlers: always answer with JSON -----
    @app.errorhandler(HTTPException)
    def handle_http_error(err):
        return jsonify(error=err.name, message=err.description), err.code

    @app.errorhandler(Exception)
    def handle_unexpected(err):
        log.error("unhandled exception", exc_info=err,
                  extra={"fields": {"request_id": getattr(g, "request_id", None), "path": request.path}})
        return jsonify(error="Internal Server Error", message="Something went wrong."), 500

    # ----- operational endpoints -----
    @app.get("/health")
    def health():
        return jsonify(
            status="ok",
            service="notes-service",
            version=app.config["VERSION"],
            uptime_seconds=round(time.time() - started, 1),
            student=student,
        )

    @app.get("/metrics")
    def metrics_endpoint():
        return Response(metrics.render(), mimetype="text/plain; version=0.0.4; charset=utf-8")

    # ----- business endpoints -----
    @app.get("/notes")
    def list_notes():
        with lock:
            return jsonify(list(notes.values()))

    @app.post("/notes")
    def create_note():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify(error="Bad Request", message="Body must be a JSON object."), 400
        title, body = data.get("title"), data.get("body", "")
        if not isinstance(title, str) or not title.strip():
            return jsonify(error="Bad Request", message="'title' is required."), 400
        if not isinstance(body, str):
            return jsonify(error="Bad Request", message="'body' must be a string."), 400
        if len(title) > MAX_TITLE or len(body) > MAX_BODY:
            return jsonify(error="Bad Request",
                           message=f"title max {MAX_TITLE} chars, body max {MAX_BODY} chars."), 400
        with lock:
            if len(notes) >= MAX_NOTES:
                return jsonify(error="Too Many Requests", message="Note limit reached."), 429
            note_id = counter["next_id"]
            counter["next_id"] += 1
            note = {"id": note_id, "title": title.strip(), "body": body,
                    "created_at": datetime.now(timezone.utc).isoformat()}
            notes[note_id] = note
            metrics.set_gauge("notes_stored", "Number of notes currently stored.", len(notes))
        log.info("note created", extra={"fields": {"note_id": note_id, "request_id": g.request_id}})
        return jsonify(note), 201

    @app.get("/notes/<int:note_id>")
    def get_note(note_id):
        with lock:
            note = notes.get(note_id)
        if note is None:
            return jsonify(error="Not Found", message=f"Note {note_id} does not exist."), 404
        return jsonify(note)

    @app.delete("/notes/<int:note_id>")
    def delete_note(note_id):
        with lock:
            note = notes.pop(note_id, None)
            metrics.set_gauge("notes_stored", "Number of notes currently stored.", len(notes))
        if note is None:
            return jsonify(error="Not Found", message=f"Note {note_id} does not exist."), 404
        log.info("note deleted", extra={"fields": {"note_id": note_id, "request_id": g.request_id}})
        return "", 204

    # ----- demo helpers (for generating traffic during the demonstration) -----
    @app.get("/simulate/slow")
    def simulate_slow():
        try:
            seconds = float(request.args.get("seconds", random.uniform(0.5, 2.0)))
        except ValueError:
            return jsonify(error="Bad Request", message="'seconds' must be a number."), 400
        seconds = max(0.0, min(seconds, 5.0))
        log.warning("slow operation started", extra={"fields": {"sleep_seconds": round(seconds, 2)}})
        time.sleep(seconds)
        return jsonify(status="done", slept_seconds=round(seconds, 2))

    @app.get("/simulate/error")
    def simulate_error():
        raise RuntimeError("Simulated failure for the monitoring demo")

    return app
