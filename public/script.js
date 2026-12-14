"use strict";

const $ = (selector) => document.querySelector(selector);

// Always build elements with textContent so no data is ever parsed as HTML.
function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (className) node.className = className;
  return node;
}

async function api(path, body) {
  const options = body
    ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }
    : {};
  const response = await fetch(path, options);
  const data = await response.json();
  return { ok: response.ok, data };
}

/* ---------- Page content from the knowledge base ---------- */

async function loadClinic() {
  const { ok, data } = await api("/api/clinic");
  if (!ok) throw new Error("Could not load clinic data");
  const { clinic } = data;

  $("#sample-banner").hidden = !data.sample_data;

  for (const s of data.services) {
    const card = el("article", "", "card");
    card.append(el("h3", s.name), el("p", s.description), el("p", s.price, "price"), el("p", s.duration));
    $("#service-list").append(card);
    $("#booking-form").elements.service.append(new Option(s.name, s.name));
  }

  for (const d of data.doctors) {
    const card = el("article", "", "card");
    card.append(el("h3", d.name), el("p", d.role, "price"), el("p", d.qualification),
                el("p", d.speciality), el("p", d.days));
    $("#doctor-list").append(card);
  }

  for (const [day, hours] of Object.entries(data.hours)) {
    const row = el("tr");
    const header = el("th", day[0].toUpperCase() + day.slice(1));
    header.scope = "row";
    row.append(header, el("td", hours));
    $("#hours-table").append(row);
  }

  $("#address").textContent = clinic.address;
  Object.assign($("#phone-link"), { textContent: clinic.phone, href: "tel:" + clinic.phone.replace(/\s/g, "") });
  Object.assign($("#email-link"), { textContent: clinic.email, href: "mailto:" + clinic.email });

  const whatsapp = $("#whatsapp-button");
  whatsapp.href = `https://wa.me/${clinic.whatsapp_number}?text=` +
    encodeURIComponent(`Hello ${clinic.name}, I have a question.`);
  whatsapp.hidden = false;

  const date = $("#booking-form").elements.date;
  date.min = data.min_date;
  date.max = data.max_date;
}

/* ---------- Chat ---------- */

const chat = $("#chat");
const log = $("#chat-log");
const input = $("#chat-input");
const history = [];
let busy = false;

function addMessage(text, who) {
  const node = el("div", text, "msg " + who);
  log.append(node);
  log.scrollTop = log.scrollHeight;
  return node;
}

function setChat(open) {
  chat.hidden = !open;
  $("#chat-toggle").setAttribute("aria-expanded", String(open));
  if (open) {
    if (!log.childElementCount) {
      addMessage("Hi! I can answer questions about our services, timings, prices and doctors.", "bot");
    }
    input.focus();
  }
}

async function send(text) {
  const message = text.trim();
  if (!message || busy) return;
  busy = true;
  input.value = "";
  addMessage(message, "user");
  const typing = addMessage("Typing…", "bot");
  try {
    const { ok, data } = await api("/api/chat", { message, history: history.slice(-10) });
    typing.textContent = ok ? data.reply : data.error;
    if (ok) {
      history.push({ role: "user", content: message }, { role: "assistant", content: data.reply });
    }
  } catch {
    typing.textContent = "Sorry, I couldn't reach the server. Please try again.";
  }
  log.scrollTop = log.scrollHeight;
  busy = false;
}

$("#chat-toggle").addEventListener("click", () => setChat(chat.hidden));
$("#chat-close").addEventListener("click", () => setChat(false));
document.querySelectorAll("[data-open-chat]").forEach((b) => b.addEventListener("click", () => setChat(true)));
document.addEventListener("keydown", (e) => { if (e.key === "Escape") setChat(false); });
$("#chat-form").addEventListener("submit", (e) => { e.preventDefault(); send(input.value); });
$("#chat-chips").addEventListener("click", (e) => {
  if (e.target.tagName === "BUTTON") send(e.target.textContent);
});

/* ---------- Booking ---------- */

const form = $("#booking-form");
const status = $("#booking-status");

function showStatus(lines, warn, link) {
  status.replaceChildren(...lines.map((line) => el("p", line)));
  status.classList.toggle("warn", warn);
  if (link) {
    const a = el("a", "Send on WhatsApp", "button small");
    Object.assign(a, { href: link, target: "_blank", rel: "noopener" });
    status.append(a);
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = form.querySelector("button[type=submit]");
  form.querySelectorAll("[data-error]").forEach((e) => (e.textContent = ""));
  status.replaceChildren();
  button.disabled = true;
  try {
    const { ok, data } = await api("/api/book", Object.fromEntries(new FormData(form)));
    if (!ok) {
      for (const [field, message] of Object.entries(data.errors || {})) {
        form.querySelector(`[data-error="${field}"]`).textContent = message;
      }
    } else if (data.saved) {
      showStatus(["Request received. We will contact you to confirm your appointment."], false, data.whatsapp_url);
      form.reset();
    } else {
      showStatus(["Your request has not been sent yet.",
                  "Tap the button below and press send in WhatsApp to reach the clinic."], true, data.whatsapp_url);
    }
  } catch {
    showStatus(["Something went wrong. Please call us or try again."], true);
  }
  button.disabled = false;
});

loadClinic().catch(() => {
  $("#service-list").append(el("p", "Could not load clinic details. Please refresh the page."));
});
