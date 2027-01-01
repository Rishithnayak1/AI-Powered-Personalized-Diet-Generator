"""Phase 3 chatbot API checks: auth isolation and durable conversational context."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient


class ChatbotPhase3Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="poshika-chat-")
        import database
        cls.db_patch = patch.object(database, "DB_PATH", Path(cls.tmp.name) / "chat.sqlite")
        cls.db_patch.start()
        database.init_db()
        from nutrition_api import app
        from sessions import COOKIE_NAME, create_session
        cls.app, cls.cookie = app, COOKIE_NAME
        cls.create_session = staticmethod(create_session)
        with database.get_db() as db:
            row = db.execute(
                "INSERT INTO users(full_name,email,password_hash,email_verified) VALUES(?,?,?,1)",
                ("Chat test", "chat-phase3@example.invalid", "unused"),
            )
            cls.user_id = row.lastrowid

    @classmethod
    def tearDownClass(cls):
        cls.db_patch.stop()
        cls.tmp.cleanup()

    def setUp(self):
        import chatbot
        chatbot.CHAT_MEMORY.clear()
        self.client = TestClient(self.app, base_url="https://testserver")
        self.client.cookies.set(self.cookie, self.create_session(self.user_id))

    def tearDown(self):
        self.client.close()

    def test_requires_authentication(self):
        client = TestClient(self.app, base_url="https://testserver")
        try:
            self.assertEqual(client.post("/api/chat", json={"message": "hello"}).status_code, 401)
        finally:
            client.close()

    def test_context_survives_cache_reset(self):
        first = self.client.post("/api/chat", json={"message": "calories in rice"})
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.json()["intent"], "nutrition_lookup")

        import chatbot
        chatbot.CHAT_MEMORY.clear()
        second = self.client.post("/api/chat", json={"message": "how much protein"})
        self.assertEqual(second.status_code, 200, second.text)
        body = second.json()
        self.assertEqual(body["intent"], "nutrition_lookup")
        self.assertIn("rice", body["data"]["food"].casefold())

        import database
        with database.get_db() as db:
            payload = db.execute(
                "SELECT payload FROM chat_memory WHERE user_id=?", (self.user_id,)
            ).fetchone()[0]
        self.assertIn("calories in rice", payload)

    def test_low_confidence_message_clarifies(self):
        response = self.client.post("/api/chat", json={"message": "qwerty blah"})
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["intent"], "clarification")
        self.assertLess(body["data"]["confidence"], 0.55)
        self.assertGreaterEqual(len(body["data"]["alternatives"]), 2)

    def test_ingredient_estimate_reports_sources_and_missing_values(self):
        response = self.client.post(
            "/api/chat",
            json={"message": "estimate ingredients: 200 g rice, 1 cup mung beans"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["intent"], "recipe_nutrition")
        self.assertIn("FDC 169759", body["reply"])
        self.assertIn("FDC 174257", body["reply"])
        self.assertIn("sodium", body["reply"])
        self.assertIn("sodium_mg", body["data"]["missing_nutrients"])

    def test_ifct_reference_without_digitized_values_is_not_fabricated(self):
        response = self.client.post(
            "/api/chat", json={"message": "protein in 100 g paneer"}
        )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertIn("does not provide protein", body["reply"])
        self.assertIsNone(body["data"]["value"])


if __name__ == "__main__":
    unittest.main()
