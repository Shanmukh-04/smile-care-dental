import os
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app as server  # noqa: E402
import chatbot  # noqa: E402


def next_day(weekday):
    """Next date (from tomorrow) falling on weekday, Monday = 0."""
    day = server.clinic_today() + timedelta(days=1)
    while day.weekday() != weekday:
        day += timedelta(days=1)
    return day.isoformat()


class Base(unittest.TestCase):
    def setUp(self):
        # Never call the real API or webhook from tests.
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        for name in ("ANTHROPIC_API_KEY", "BOOKING_WEBHOOK_URL", "VERCEL"):
            os.environ.pop(name, None)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.csv = Path(tmp.name) / "bookings.csv"
        patch = mock.patch.object(server, "BOOKINGS_FILE", self.csv)
        patch.start()
        self.addCleanup(patch.stop)
        self.client = server.app.test_client()

    def ask(self, text):
        return self.client.post("/api/chat", json={"message": text}).get_json()["reply"]

    def book(self, **changes):
        data = {"name": "Test Patient", "phone": "+91 00000 00000", "date": next_day(0)}
        data.update(changes)
        return self.client.post("/api/book", json=data)


class ChatTests(Base):
    def test_price_comes_from_knowledge_base(self):
        self.assertIn("₹3,500 - ₹7,000", self.ask("How much is a root canal?"))

    def test_timings_and_doctors(self):
        self.assertIn("Sunday: Closed", self.ask("Are you open on Sunday?"))
        self.assertIn("Dr. Rahul Mehta", self.ask("who are your doctors"))

    def test_unknown_question_is_not_invented(self):
        reply = self.ask("Do you sell laptops?")
        self.assertIn("don't have that information", reply)

    def test_unlisted_price_says_so(self):
        self.assertIn("If a treatment isn't on it", self.ask("price of botox"))

    def test_keywords_match_whole_words_only(self):
        self.assertNotIn("Hello", self.ask("this"))

    def test_bad_input(self):
        self.assertEqual(self.client.post("/api/chat", json={"message": ""}).status_code, 400)
        self.assertEqual(self.client.post("/api/chat", json={"message": "a" * 501}).status_code, 400)
        self.assertEqual(self.client.post("/api/chat", data="nope").status_code, 400)

    def test_api_failure_falls_back_to_basic(self):
        os.environ["ANTHROPIC_API_KEY"] = "test-not-a-real-key"
        with mock.patch.object(chatbot, "ai_answer", side_effect=RuntimeError), \
                self.assertLogs("chatbot", "ERROR"):
            data = self.client.post("/api/chat", json={"message": "timings"}).get_json()
        self.assertEqual(data["mode"], "basic")


class BookingTests(Base):
    def test_valid_booking_is_saved(self):
        response = self.book(name="=HYPERLINK(1)".replace("1", "x"))
        self.assertTrue(response.get_json()["saved"])
        self.assertIn("'=HYPERLINK", self.csv.read_text(encoding="utf-8"))
        self.assertIn("https://wa.me/", response.get_json()["whatsapp_url"])

    def test_invalid_fields(self):
        errors = self.book(name="", phone="123", date="2000-01-01").get_json()["errors"]
        self.assertEqual(set(errors), {"name", "phone", "date"})

    def test_closed_day_rejected(self):
        self.assertIn("closed", self.book(date=next_day(6)).get_json()["errors"]["date"])

    def test_vercel_without_webhook_is_not_reported_as_saved(self):
        os.environ["VERCEL"] = "1"
        self.assertFalse(self.book().get_json()["saved"])
        self.assertFalse(self.csv.exists())


class PageTests(Base):
    def test_pages_load(self):
        for path in ("/", "/style.css", "/script.js", "/api/clinic"):
            with self.client.get(path) as response:
                self.assertEqual(response.status_code, 200, path)

    def test_private_files_are_not_served(self):
        for path in ("/.env", "/bookings.csv", "/app.py", "/../app.py"):
            self.assertEqual(self.client.get(path).status_code, 404, path)


if __name__ == "__main__":
    unittest.main()
