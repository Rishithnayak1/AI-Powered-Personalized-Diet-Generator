"""Run in the app venv; no database writes or real user credentials."""
import importlib.util
import unittest

APP_DEPS = ("fastapi", "httpx", "pwdlib", "email_validator", "dotenv")
READY = all(importlib.util.find_spec(p) for p in APP_DEPS)
PATH = "/api/nutrition/condition-conflicts"
PAYLOAD = {
    "target_origin": "synthetic_research",
    "groups": [
        {"condition": "diabetes", "targets": [{"nutrient": "carbs", "maximum": 5}]},
        {"condition": "pcos", "targets": [{"nutrient": "carbs", "minimum": 10}]},
    ],
}


@unittest.skipUnless(READY, "requires normal application dependencies")
class ConflictEndpointTests(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient
        from nutrition_api import app, get_current_user
        self.app = app
        self.auth = get_current_user
        self.original_overrides = dict(app.dependency_overrides)
        self.addCleanup(self.restore)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def restore(self):
        self.app.dependency_overrides.clear()
        self.app.dependency_overrides.update(self.original_overrides)

    def authenticate(self):
        self.app.dependency_overrides[self.auth] = lambda: {"id": -1}

    def test_authentication_required(self):
        self.app.dependency_overrides.pop(self.auth, None)
        self.assertEqual(self.client.post(PATH, json=PAYLOAD).status_code, 401)

    def test_untrusted_origin_rejected(self):
        self.authenticate()
        response = self.client.post(PATH, json=PAYLOAD,
                                    headers={"Origin": "https://invalid.example"})
        self.assertEqual(response.status_code, 403)

    def test_conflict_result_and_no_cache(self):
        self.authenticate()
        response = self.client.post(PATH, json=PAYLOAD,
                                    headers={"Origin": "http://localhost:5173"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["cache-control"])
        result = response.json()
        self.assertEqual(result["status"], "conflicting_supplied_bounds")
        self.assertFalse(result["automated_therapeutic_plan_enabled"])

    def test_bad_request(self):
        self.authenticate()
        response = self.client.post(PATH, json=dict(PAYLOAD, groups=PAYLOAD["groups"][:1]))
        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
