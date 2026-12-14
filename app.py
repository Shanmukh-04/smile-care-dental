"""Smile Care Dental - Flask backend. Vercel picks up the `app` object automatically."""

import csv
import json
import logging
import os
import re
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

from flask import Flask, jsonify, request, send_from_directory

import chatbot

ROOT = Path(__file__).parent
PUBLIC = ROOT / "public"
BOOKINGS_FILE = ROOT / "bookings.csv"
MAX_MESSAGE = 500
MAX_HISTORY = 10
MAX_DAYS_AHEAD = 90

log = logging.getLogger(__name__)
app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 32 * 1024


def clinic_today():
    offset = timedelta(minutes=chatbot.CLINIC["utc_offset_minutes"])
    return datetime.now(timezone(offset)).date()


def _body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def _text(data, key):
    value = data.get(key)
    return value.strip() if isinstance(value, str) else ""


@app.get("/api/clinic")
def clinic():
    kb = chatbot.KB
    today = clinic_today()
    return jsonify(
        sample_data=kb.get("sample_data", False),
        clinic=kb["clinic"],
        hours=kb["hours"],
        services=[{k: s[k] for k in ("name", "price", "duration", "description")} for s in kb["services"]],
        doctors=[{k: d[k] for k in ("name", "role", "qualification", "speciality", "days")} for d in kb["doctors"]],
        min_date=today.isoformat(),
        max_date=(today + timedelta(days=MAX_DAYS_AHEAD)).isoformat(),
    )


@app.post("/api/chat")
def chat():
    data = _body()
    message = _text(data, "message")
    if not message:
        return jsonify(error="Please type a message."), 400
    if len(message) > MAX_MESSAGE:
        return jsonify(error=f"Please keep messages under {MAX_MESSAGE} characters."), 400

    history = []
    raw = data.get("history")
    for item in raw[-MAX_HISTORY:] if isinstance(raw, list) else []:
        if isinstance(item, dict) and item.get("role") in ("user", "assistant"):
            content = _text(item, "content")[:2000]
            if content:
                history.append({"role": item["role"], "content": content})
    while history and history[0]["role"] != "user":
        history.pop(0)

    reply, mode = chatbot.answer(message, history)
    return jsonify(reply=reply, mode=mode)


def validate_booking(data):
    """Return (booking, errors)."""
    errors = {}

    name = " ".join(_text(data, "name").split())
    if not 2 <= len(name) <= 80 or any(c.isdigit() for c in name):
        errors["name"] = "Please enter your name."

    phone = _text(data, "phone")
    digits = re.sub(r"\D", "", phone)
    if not re.fullmatch(r"\+?[\d\s\-()]+", phone) or not 10 <= len(digits) <= 15:
        errors["phone"] = "Please enter a valid phone number (10 to 15 digits)."

    day = None
    try:
        day = date.fromisoformat(_text(data, "date"))
    except ValueError:
        errors["date"] = "Please choose a date."
    if day:
        today = clinic_today()
        if day < today:
            errors["date"] = "That date is in the past."
        elif day > today + timedelta(days=MAX_DAYS_AHEAD):
            errors["date"] = f"Please choose a date within {MAX_DAYS_AHEAD} days."
        elif chatbot.KB["hours"][chatbot.DAYS[day.weekday()]].lower() == "closed":
            errors["date"] = f"We are closed on {day.strftime('%A')}s. Please pick another day."

    service = _text(data, "service")
    if service and service not in [s["name"] for s in chatbot.KB["services"]]:
        errors["service"] = "Please choose a service from the list."

    booking = {"name": name, "phone": phone, "date": day.isoformat() if day else "", "service": service}
    return booking, errors


def whatsapp_link(booking):
    lines = [
        f"Hello {chatbot.CLINIC['name']}, I would like an appointment.",
        f"Name: {booking['name']}",
        f"Phone: {booking['phone']}",
        f"Date: {booking['date']}",
    ]
    if booking["service"]:
        lines.append(f"Service: {booking['service']}")
    return f"https://wa.me/{chatbot.CLINIC['whatsapp_number']}?text={quote(chr(10).join(lines))}"


def deliver_booking(booking):
    """Send the booking to the clinic. Returns False if it was not stored anywhere."""
    record = {"received_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), **booking}

    webhook = os.environ.get("BOOKING_WEBHOOK_URL")
    if webhook:
        req = urllib.request.Request(
            webhook,
            data=json.dumps(record).encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=8) as resp:
                # A login or error page can come back as HTTP 200, so HTML is not a success.
                return "text/html" not in resp.headers.get("Content-Type", "")
        except (OSError, ValueError):
            log.exception("Booking webhook failed")
            return False

    if os.environ.get("VERCEL"):  # Vercel's disk is read-only and temporary.
        return False

    # Stop spreadsheet apps from treating a value as a formula.
    safe = {k: f"'{v}" if v.startswith(("=", "+", "-", "@")) else v for k, v in record.items()}
    is_new = not BOOKINGS_FILE.exists()
    with BOOKINGS_FILE.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(safe))
        if is_new:
            writer.writeheader()
        writer.writerow(safe)
    return True


@app.post("/api/book")
def book():
    data = _body()
    booking, errors = validate_booking(data)
    if errors:
        return jsonify(errors=errors), 400
    saved = deliver_booking(booking)
    return jsonify(saved=saved, whatsapp_url=whatsapp_link(booking))


# Local development only: on Vercel, files in public/ are served by the CDN.
@app.get("/")
def index():
    return send_from_directory(PUBLIC, "index.html")


@app.get("/<path:filename>")
def static_files(filename):
    return send_from_directory(PUBLIC, filename)


if __name__ == "__main__":
    app.run(port=int(os.environ.get("PORT", 5000)))
