"""Answers patient questions using ONLY the data in knowledge_base.json.

Two modes:
  * AI mode    - used when ANTHROPIC_API_KEY is set. Claude gets the knowledge
                 base as its only source of truth.
  * Basic mode - keyword matching over the same file. No key, no cost, and it
                 cannot invent anything. Also the fallback if the API call fails.
"""

import json
import logging
import os
import re
from pathlib import Path

log = logging.getLogger(__name__)

KB = json.loads((Path(__file__).parent / "knowledge_base.json").read_text(encoding="utf-8"))
CLINIC = KB["clinic"]
DAYS = list(KB["hours"])
DEFAULT_MODEL = "claude-opus-5-5"

SYSTEM_PROMPT = f"""You are the website chat assistant for {CLINIC['name']}, a dental clinic.

Answer using only the clinic data between the <clinic_data> tags. That data is the single source of truth.
- If the answer is not in the data, say you don't have that information and give the clinic phone number. Never guess or estimate a price, time, doctor, service, offer or policy.
- Do not diagnose or recommend medicines. For symptoms, suggest booking a consultation and use the emergency guidance in the data when it applies.
- You cannot book, change or cancel appointments. Point the visitor to the booking form on this page or the WhatsApp button.
- Keep answers short and friendly, in plain text without markdown headings or tables.
- Stay on topics about this clinic and dental visits.

<clinic_data>
{json.dumps(KB, ensure_ascii=False, indent=2)}
</clinic_data>"""


def _has(text, keywords):
    """True if any keyword appears in text as a whole word or phrase."""
    return any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", text) for k in keywords)


def _hours_text():
    return "\n".join(f"{day.title()}: {hours}" for day, hours in KB["hours"].items())


def _service_text(s):
    return f"{s['name']}: {s['price']} ({s['duration']}). {s['description']}"


def _doctor_text(d):
    return f"{d['name']}, {d['role']} ({d['qualification']}). {d['speciality']}. Available {d['days']}."


def basic_answer(message):
    text = message.lower().strip()
    services = [s for s in KB["services"] if _has(text, s["keywords"])]
    named = [d for d in KB["doctors"] if _has(text, d["keywords"])]
    asks_price = _has(text, ["price", "prices", "pricing", "cost", "costs", "fee", "fees",
                             "charge", "charges", "how much", "rate", "rates"])
    asks_doctor = _has(text, ["doctor", "doctors", "dentist", "dentists", "specialist", "who"])
    asks_hours = _has(text, ["time", "times", "timing", "timings", "hour", "hours", "open",
                             "opening", "close", "closed", "closing", "today", "tomorrow", *DAYS])
    asks_book = _has(text, ["book", "booking", "appointment", "schedule", "slot"])
    asks_where = _has(text, ["address", "location", "where", "located", "directions"])
    asks_contact = _has(text, ["contact", "phone", "number", "call", "email", "whatsapp"])

    parts = [f["answer"] for f in KB["faqs"] if _has(text, f["keywords"])]

    if named:
        parts += [_doctor_text(d) for d in named]
    elif asks_doctor:
        parts.append("Our doctors:\n" + "\n".join(_doctor_text(d) for d in KB["doctors"]))

    if services:
        parts += [_service_text(s) for s in services]
    elif asks_price:
        listing = "\n".join(f"- {s['name']}: {s['price']}" for s in KB["services"])
        parts.append("Here is our price list. If a treatment isn't on it, I don't have a price "
                     f"for it, so please call {CLINIC['phone']}.\n{listing}")

    if asks_hours and not named:
        parts.append("Our timings:\n" + _hours_text())
    if asks_book:
        parts.append("You can request an appointment with the booking form on this page, "
                     "or message us with the WhatsApp button.")
    if asks_where:
        parts.append(f"Our address: {CLINIC['address']}")
    if asks_contact:
        parts.append(f"Phone: {CLINIC['phone']}\nEmail: {CLINIC['email']}")

    if not parts and _has(text, ["service", "services", "treatment", "treatments", "offer", "provide"]):
        names = "\n".join(f"- {s['name']}" for s in KB["services"])
        parts.append(f"We offer:\n{names}\nAsk me about any of these for prices and details.")

    if parts:
        return "\n\n".join(parts)
    if _has(text, ["hi", "hii", "hello", "hey", "namaste", "good morning", "good afternoon", "good evening"]):
        return (f"Hello! Welcome to {CLINIC['name']}. Ask me about our services, timings, "
                "prices or doctors.")
    if _has(text, ["thanks", "thank you", "thank", "bye"]):
        return "You're welcome. Have a healthy smile!"
    return (f"Sorry, I don't have that information. Please call us on {CLINIC['phone']}. "
            "I can help with services, timings, prices and doctors.")


def ai_answer(message, history):
    import anthropic

    client = anthropic.Anthropic(timeout=25.0, max_retries=1)
    model = os.environ.get("CLINIC_MODEL", DEFAULT_MODEL)
    request = {
        "model": model,
        "max_tokens": 16000,
        "system": [{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
        "messages": history + [{"role": "user", "content": message}],
    }
    if model == DEFAULT_MODEL:
        request["output_config"] = {"effort": "low"}
        # If a safety check declines a request, let the API retry it on a fallback model.
        request["betas"] = ["server-side-fallback-2026-07-01"]
        request["fallbacks"] = "default"

    response = client.beta.messages.create(**request)
    if response.stop_reason == "refusal":
        return None
    return "".join(b.text for b in response.content if b.type == "text").strip() or None


def answer(message, history=()):
    """Return (reply, mode) where mode is "ai" or "basic"."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        try:
            reply = ai_answer(message, list(history))
            if reply:
                return reply, "ai"
        except Exception:
            log.exception("AI reply failed; using the basic answer")
    return basic_answer(message), "basic"
