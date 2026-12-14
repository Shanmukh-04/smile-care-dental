# 🦷 Smile Care Dental

A mobile-friendly website for a dental clinic with a chat assistant that answers from a knowledge
base, an appointment request form and a WhatsApp button.

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3-000000?logo=flask&logoColor=white)
![JavaScript](https://img.shields.io/badge/JavaScript-vanilla-F7DF1E?logo=javascript&logoColor=black)
![Vercel](https://img.shields.io/badge/Deploy-Vercel-000000?logo=vercel&logoColor=white)

> **Demo project.** The doctors, prices, address and phone numbers are made-up sample data.
> Edit `knowledge_base.json` before using it for a real clinic.

## Demo screenshots

The chat replies shown are from basic mode, which needs no API key.

| Home | Chat assistant |
|---|---|
| ![Home page](docs/screenshots/home.jpg) | ![Chat assistant answering about prices and timings](docs/screenshots/chat.jpg) |
| **Services and prices** | **Appointment form** |
| ![Services and prices](docs/screenshots/services.jpg) | ![Appointment booking form](docs/screenshots/booking.jpg) |

<p align="center">
  <img src="docs/screenshots/mobile-home.jpg" alt="Home page on a phone" width="260">
  &nbsp;&nbsp;
  <img src="docs/screenshots/mobile-chat.jpg" alt="Chat assistant on a phone" width="260">
</p>

## Features

- **Chat assistant** for services, timings, prices and doctors, with quick-question buttons
- **Grounded answers** from one knowledge base file, with a "call us" reply when basic mode has no answer
- **Two chat modes:** Claude AI when an API key is set, keyword matching when it isn't or the API fails
- **Appointment form** with name, phone, date and service, validated on the server
- **WhatsApp** floating button and a prefilled booking message
- **Booking delivery** to a webhook (such as Google Sheets), or to a CSV file locally
- **Responsive UI** in plain HTML, CSS and JavaScript, with no build step
- **Automated tests** and zero-config Vercel deployment

## How it works

```mermaid
flowchart LR
    V[Visitor] --> F[HTML / CSS / JS]
    F -->|/api/chat| C{API key set?}
    C -->|yes| AI[Claude]
    C -->|no or error| B[Keyword matching]
    KB[(knowledge_base.json)] --> AI
    KB --> B
    F -->|/api/book| D[Webhook or CSV]
    F --> W[WhatsApp]
```

| Endpoint | Purpose |
|---|---|
| `GET /api/clinic` | Clinic details, services, doctors and hours |
| `POST /api/chat` | `{"message", "history"}` returns `{"reply", "mode"}` |
| `POST /api/book` | `{"name", "phone", "date", "service"}` returns `{"saved", "whatsapp_url"}` |

## Run locally

Needs Git and Python 3.10 or newer.

```bash
git clone https://github.com/Shanmukh-04/smile-care-dental.git
cd smile-care-dental
```

Then, in that folder:

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python app.py
```

macOS / Linux:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Open <http://localhost:5000>.

## Turn on AI replies (optional)

The bot works with no setup, using keyword answers from the knowledge base ("basic mode").
For natural conversation with Claude:

1. Create an API key at <https://platform.claude.com>.
2. Copy `.env.example` to `.env` and set `ANTHROPIC_API_KEY`.
3. Restart the app.

If an AI request fails, the bot falls back to basic mode and logs the error. To check which mode
answered, look at the `mode` field of the `/api/chat` response (`ai` or `basic`).

**Cost and privacy**

- Each AI reply is billed. The default model is `claude-opus-5-5`; set `CLINIC_MODEL=claude-haiku-5-5`
  for a much cheaper one.
- Chat messages are sent to Anthropic. Booking form details are not.
- The chat endpoint is public and this app has no rate limiting. Before launch, set a spend limit
  in the Claude Console and add a rate-limit rule for `/api/chat` in the Vercel Firewall.
- The instructions tell the model to answer only from the knowledge base. That greatly reduces
  invented answers but cannot guarantee it, so try your own questions before launch.

## Edit clinic information

Everything the site and the bot say about the clinic is in `knowledge_base.json`:

| Key | What to change |
|---|---|
| `clinic` | Address, phone, email, currency, timezone offset in minutes |
| `clinic.whatsapp_number` | Country code + number, digits only (for example `91` followed by 10 digits) |
| `hours` | Use `"Closed"` for days off; the booking form rejects those days |
| `services`, `doctors`, `faqs` | `keywords` are what basic mode matches on |
| `sample_data` | Set to `false` to remove the "Demo site" banner |

Restart (or redeploy) after editing. The clinic name in the page heading, title and footer is in
`public/index.html`.

## Receiving bookings

| Where it runs | What happens to a booking |
|---|---|
| Your computer | Added to `bookings.csv` |
| With `BOOKING_WEBHOOK_URL` set | Sent there as JSON |
| Vercel without a webhook | **Not stored.** The visitor is asked to send it on WhatsApp |

Vercel cannot keep files, so set up a webhook for production. A free option is Google Sheets:

1. Create a Sheet, then open **Extensions > Apps Script** and paste:

   ```javascript
   function doPost(e) {
     var b = JSON.parse(e.postData.contents);
     var safe = function (v) { return /^[=+\-@]/.test(v) ? "'" + v : v; };
     SpreadsheetApp.getActiveSpreadsheet().getSheets()[0].appendRow(
       [b.received_at, b.name, b.phone, b.date, b.service].map(safe));
     return ContentService.createTextOutput(JSON.stringify({ ok: true }))
       .setMimeType(ContentService.MimeType.JSON);
   }
   ```

2. **Deploy > New deployment > Web app**. Execute as *Me*, access *Anyone*.
3. Put the web app URL in `BOOKING_WEBHOOK_URL`. Treat the URL as a secret.
4. Submit a test booking and confirm that a row appears.

## Deploy to Vercel

Vercel detects the Flask app in `app.py` and serves `public/` from its CDN. No build settings
or `vercel.json` are needed.

**Option A: command line** (needs [Node.js](https://nodejs.org))

```powershell
npx vercel
```

```powershell
npx vercel --prod
```

**Option B: GitHub.** Push this folder to a repository, then import it at
<https://vercel.com/new>.

Then add `ANTHROPIC_API_KEY` and `BOOKING_WEBHOOK_URL` under
**Project Settings > Environment Variables**, and redeploy.

## Tests

```powershell
.venv\Scripts\python -m unittest discover -s tests
```

## Project structure

```
app.py               API routes and booking handling
chatbot.py           AI and basic-mode answers
knowledge_base.json  All clinic data
public/              index.html, style.css, script.js
docs/screenshots/    Images used in this README
tests/               Automated tests
```
