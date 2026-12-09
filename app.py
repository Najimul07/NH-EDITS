"""NH EDITS contact backend with conservative security defaults.

Run locally with: python app.py
Production: use a WSGI server (e.g. gunicorn) behind HTTPS; never use Flask's dev server.
"""
from __future__ import annotations

import csv
import os
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from flask import Flask, abort, jsonify, request, send_file
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge

BASE = Path(__file__).resolve().parent
DATA_DIR = BASE / "data"
DATA_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
CSV_FILE = DATA_DIR / "enquiries.csv"

app = Flask(__name__, static_folder=None)
app.config.update(
    MAX_CONTENT_LENGTH=16 * 1024,  # 16 KB max request body
    JSON_AS_ASCII=False,
    PROPAGATE_EXCEPTIONS=False,
)

# Contact form allowlist. Unknown fields/interests are not trusted.
ALLOWED_INTERESTS = {
    "Video editing", "Reels / Shorts", "3D animation / VFX",
    "Social media content", "Brand promotion", "Collaboration",
    "Website / creative project", "Other",
}
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[A-Za-z]{2,}$")
PHONE_RE = re.compile(r"^[+0-9() .-]{7,25}$")
WRITE_LOCK = threading.Lock()
RATE_LOCK = threading.Lock()
RATE_BUCKETS: dict[str, list[float]] = {}
RATE_WINDOW_SECONDS = 15 * 60
RATE_MAX_REQUESTS = 5


def _safe_csv(value: str) -> str:
    """Prevent spreadsheet formula execution when an admin opens the CSV."""
    value = value.replace("\x00", "")
    if value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


def _rate_limited(client_key: str) -> bool:
    now = time.monotonic()
    cutoff = now - RATE_WINDOW_SECONDS
    with RATE_LOCK:
        recent = [t for t in RATE_BUCKETS.get(client_key, []) if t > cutoff]
        if len(recent) >= RATE_MAX_REQUESTS:
            RATE_BUCKETS[client_key] = recent
            return True
        recent.append(now)
        RATE_BUCKETS[client_key] = recent
        # Bound memory usage if many different clients hit the endpoint.
        if len(RATE_BUCKETS) > 5000:
            for key in list(RATE_BUCKETS)[:1000]:
                RATE_BUCKETS.pop(key, None)
    return False


@app.after_request
def add_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    response.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: https:; font-src 'self' data: https:; "
        "connect-src 'self'; frame-src https://www.facebook.com https://www.facebook.com; "
        "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'; upgrade-insecure-requests",
    )
    if request.is_secure:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


@app.get("/")
def home():
    # Only the public homepage is served. Private Python/data files are never exposed.
    return send_file(BASE / "index.html", mimetype="text/html")


@app.get("/health")
def health():
    # Minimal liveness response; no paths, versions, or environment details.
    return jsonify(status="ok")


@app.route("/<path:filename>", methods=["GET", "HEAD"])
def deny_unlisted_files(filename: str):
    # This project is a self-contained HTML page. Deny all other paths by default.
    abort(404)


@app.post("/api/contact")
def contact():
    if request.mimetype != "application/json":
        return jsonify(error="JSON requests only."), 415

    # Browsers send Origin on cross-origin form/fetch requests. Reject mismatches.
    origin = request.headers.get("Origin")
    if origin:
        expected = f"{request.scheme}://{request.host}"
        if origin.rstrip("/").lower() != expected.rstrip("/").lower():
            return jsonify(error="Request origin not allowed."), 403

    client_key = request.remote_addr or "unknown"
    if _rate_limited(client_key):
        response = jsonify(error="Too many requests. Please try again later.")
        response.status_code = 429
        response.headers["Retry-After"] = str(RATE_WINDOW_SECONDS)
        return response

    data: Any = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="Invalid request."), 400

    # Honeypot: quietly discard bot submissions.
    if str(data.get("website", "")).strip():
        return jsonify(ok=True, message="Enquiry received")

    name = str(data.get("name", "")).strip()
    email = str(data.get("email", "")).strip()
    phone = str(data.get("phone", "")).strip()
    country = str(data.get("country", "")).strip()
    message = str(data.get("message", "")).strip()
    interests = data.get("interests")

    if not name or len(name) > 100 or any(ord(c) < 32 for c in name):
        return jsonify(error="Enter a valid name (maximum 100 characters)."), 400
    if len(email) > 254 or not EMAIL_RE.fullmatch(email):
        return jsonify(error="Enter a valid email address."), 400
    if not PHONE_RE.fullmatch(phone):
        return jsonify(error="Enter a valid phone / WhatsApp number."), 400
    if len(country) > 80 or len(message) > 2000:
        return jsonify(error="One of the fields is too long."), 400
    if not isinstance(interests, list) or not 1 <= len(interests) <= 8:
        return jsonify(error="Select between 1 and 8 interests."), 400
    if any(not isinstance(item, str) or item not in ALLOWED_INTERESTS for item in interests):
        return jsonify(error="Invalid interest selection."), 400

    row = {
        "received_utc": datetime.now(timezone.utc).isoformat(),
        "name": _safe_csv(name),
        "email": _safe_csv(email),
        "phone": _safe_csv(phone),
        "country": _safe_csv(country),
        "interests": _safe_csv(", ".join(interests)),
        "message": _safe_csv(message),
    }
    fields = list(row.keys())
    try:
        with WRITE_LOCK:
            new_file = not CSV_FILE.exists()
            # Restrict newly created private data file permissions on Unix.
            fd = os.open(CSV_FILE, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            with os.fdopen(fd, "a", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=fields)
                if new_file:
                    writer.writeheader()
                writer.writerow(row)
        return jsonify(ok=True, message="Enquiry received")
    except OSError:
        app.logger.exception("Could not save contact enquiry")
        return jsonify(error="The enquiry could not be saved right now. Please try again later."), 503


@app.errorhandler(RequestEntityTooLarge)
def too_large(_error):
    return jsonify(error="Request is too large."), 413


@app.errorhandler(HTTPException)
def handle_http_error(error: HTTPException):
    # Keep API/server errors JSON so the browser never receives Flask's HTML error page.
    return jsonify(error=error.description or "Request failed."), error.code or 500


@app.errorhandler(Exception)
def handle_unexpected_error(error: Exception):
    app.logger.exception("Unexpected application error")
    return jsonify(error="The server could not process this request. Please try again later."), 500


if __name__ == "__main__":
    # Local-only development server. For public hosting use a production WSGI server.
    app.run(host="127.0.0.1", port=5000, debug=False)
