"""Real FastAPI routes, cookie sessions, catalogue and isolated SQLite database.

Run this module in the application venv as a separate command. It never
uses existing user accounts, sends email, or modifies the actual database.
The test targets/portions are arithmetic fixtures, not food recommendations.
"""
import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from food_loader import load_foods

ORIGIN = {"Origin": "http://localhost:5173"}
REVIEW = "/api/nutrition/condition-review"
CONFLICT = "/api/nutrition/condition-conflicts"
READINESS = "/api/nutrition/constraint-readiness"
ASSESS = "/api/nutrition/assess"
PERSONAL = "/api/personalized-plan/generate"
BASIC = "/api/meal-plan/generate"
CONDITIONS = ("diabetes", "pcos")
SLOTS = ("breakfast", "lunch", "snacks", "dinner")
ASSESS_PROFILE = {"age": 30, "sex": "female", "heightCm": 165, "weightKg": 65,
                  "activityLevel": "medium", "fitnessGoal": "muscle_gain",
                  "dietPreference": "vegetarian", "healthCondition": "healthy"}
PLAN_PROFILE = {"age": 30, "sex": "female", "height_cm": 165, "weight_kg": 65,
                "activity_level": "medium", "goal": "muscle_gain",
                "diet_type": "veg", "condition": "healthy"}


class ConditionBackendE2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Import application only AFTER redirecting the database; the app
        # initializes its SQLite tables at import time.
        cls.tmp = tempfile.TemporaryDirectory(prefix="poshika-e2e-")
        cls.addClassCleanup(cls.tmp.cleanup)
        import database
        redirect = patch.object(database, "DB_PATH", Path(cls.tmp.name) / "test.sqlite")
        redirect.start()
        cls.addClassCleanup(redirect.stop)

        from fastapi.testclient import TestClient
        from nutrition_api import app
        from food_preferences import initialize
        from sessions import COOKIE_NAME, create_session
        database.init_db()
        initialize()
        cls.session_cookie = COOKIE_NAME
        cls.create_session = staticmethod(create_session)
        cls.db = staticmethod(database.get_db)
        cls.client_factory = TestClient
        cls.app = app
        # Ensure no mocked authentication from another test can be reused.
        cls.assert_no_overrides()
        cls.foods = load_foods()
        cls.rows = [next(f for f in cls.foods if f["food_category"] == slot
                         and f["diet_type"] == "veg"
                         and f["added_sugars_g_per_100g"] is not None)
                    for slot in SLOTS]
        cls.portions = [{"food_id": f["food_id"], "portion_g": 100, "meal": f["food_category"]}
                        for f in cls.rows]

    @classmethod
    def assert_no_overrides(cls):
        if cls.app.dependency_overrides:
            raise RuntimeError("Run E2E tests separately with no dependency overrides")

    def setUp(self):
        with self.db() as db:
            row = db.execute(
                "INSERT INTO users(full_name,email,password_hash,email_verified) VALUES(?,?,?,1)",
                ("Synthetic test user", self._testMethodName + "@example.invalid", "unused-fixture"))
            self.uid = row.lastrowid
        self.client = self.client_factory(self.app, base_url="https://testserver")
        self.addCleanup(self.client.close)
        self.client.cookies.set(self.session_cookie, self.create_session(self.uid))

    def post(self, path, payload):
        response = self.client.post(path, json=payload, headers=ORIGIN)
        return response

    def body(self, response, code=200):
        self.assertEqual(response.status_code, code, response.text)
        return response.json()

    def history_count(self):
        with self.db() as db:
            return db.execute("SELECT count(*) FROM meal_history WHERE user_id=?",
                              (self.uid,)).fetchone()[0]

    def review_payload(self, condition, targets):
        return {"condition": condition, "selection_scope": "declared_complete_day",
                "foods": self.portions, "target_origin": "synthetic_research",
                "targets": targets}

    def test_01_real_session_and_unauthorized_routes(self):
        self.assertEqual(self.body(self.client.get("/api/auth/me"))["user"]["id"], self.uid)
        self.client.cookies.clear()
        self.assertEqual(self.client.get(READINESS).status_code, 401)
        self.assertEqual(self.post(REVIEW, {"condition": "diabetes"}).status_code, 401)
        # Valid conflict payload ensures request shape cannot explain the rejection.
        group = lambda c: {"condition": c, "targets": [{"nutrient": "protein", "minimum": 1}]}
        self.assertEqual(self.post(CONFLICT, {"target_origin": "synthetic_research",
            "groups": [group("diabetes"), group("pcos")]}).status_code, 401)

    def test_02_screening_and_catalogue_coverage(self):
        rules = {"diabetes": "DIAB_CONTEXT", "pcos": "PCOS_CONTEXT"}
        for condition in CONDITIONS:
            with self.subTest(condition=condition):
                r = self.body(self.post(REVIEW, {"condition": condition}))
                self.assertEqual(r["status"], "clinical_review_required")
                self.assertFalse(r["clinical_targets_verified"])
                self.assertFalse(r["automated_therapeutic_plan_enabled"])
                self.assertIn(rules[condition], [v["rule_id"] for v in r["context_rules"]])
                c = self.body(self.client.get(READINESS, params={"condition": condition}))
                self.assertEqual(len(self.foods), 383)
                self.assertEqual(c["catalogue_count"], len(self.foods))
                self.assertFalse(c["production_enabled"])
        self.assertEqual(self.history_count(), 0)

    def test_03_actual_catalogue_arithmetic(self):
        for condition, nutrient in (("diabetes", "carbs"),
                                    ("pcos", "fibre")):
            with self.subTest(condition=condition):
                expected = sum((Decimal(str(f[nutrient + "_per_100g"])) for f in self.rows),
                               Decimal(0))
                r = self.body(self.post(REVIEW, self.review_payload(condition,
                    [{"nutrient": nutrient, "minimum": str(expected), "maximum": str(expected)}])))
                comparison = r["target_comparison"]
                self.assertEqual(comparison["comparison_status"], "within_all_supplied_bounds_estimate")
                self.assertEqual(comparison["checks"][0]["estimated_observation"], float(expected))
                self.assertFalse(r["automated_therapeutic_plan_enabled"])
        self.assertEqual(self.history_count(), 0)

    def test_04_unknown_nutrients_and_invalid_day(self):
        for condition, nutrient in (("diabetes", "free_sugars_g"),):
            r = self.body(self.post(REVIEW, self.review_payload(condition,
                [{"nutrient": nutrient, "maximum": 1}])))
            self.assertEqual(r["target_comparison"]["comparison_status"], "incomplete_data")
            self.assertIsNone(r["target_comparison"]["checks"][0]["estimated_observation"])
        bad = self.review_payload("pcos", [{"nutrient": "protein", "minimum": 1}])
        bad["foods"] = self.portions[:3]
        self.assertEqual(self.post(REVIEW, bad).status_code, 422)

    def test_05_multiple_condition_conflict(self):
        payload = {"target_origin": "synthetic_research", "groups": [
            {"condition": "diabetes", "targets": [{"nutrient": "carbs", "maximum": 5}]},
            {"condition": "pcos", "targets": [{"nutrient": "carbs", "minimum": 10}]},
        ]}
        r = self.body(self.post(CONFLICT, payload))
        self.assertEqual(r["status"], "conflicting_supplied_bounds")
        self.assertEqual(r["conflicts"][0]["maximum_from"], ["diabetes"])
        self.assertEqual(r["conflicts"][0]["minimum_from"], ["pcos"])
        self.assertFalse(r["automated_therapeutic_plan_enabled"])
        payload["groups"][1]["targets"][0]["minimum"] = 5
        r = self.body(self.post(CONFLICT, payload))
        self.assertEqual(r["status"], "no_direct_interval_conflict")
        self.assertEqual(r["clinical_compliance"], "not_assessed")
        self.assertEqual(self.history_count(), 0)

    def test_06_all_clinical_planning_paths_fail_closed(self):
        for condition in CONDITIONS:
            with self.subTest(condition=condition):
                r = self.body(self.post(ASSESS, dict(ASSESS_PROFILE, healthCondition=condition)))
                self.assertEqual(r["calculationStatus"], "clinical_review_required")
                self.assertIsNone(r["dailyCalories"])
                self.assertEqual(self.post(PERSONAL, dict(PLAN_PROFILE, condition=condition)).status_code, 422)
                self.assertEqual(self.post(BASIC, {"diet_type": "veg", "condition": condition,
                    "target_calories": 2000, "target_protein": 85}).status_code, 400)
        self.assertEqual(self.history_count(), 0)

    def test_07_healthy_plan_and_history_regression(self):
        a = self.body(self.post(ASSESS, ASSESS_PROFILE))
        self.assertEqual(a["calculationStatus"], "estimated")
        r = self.body(self.post(PERSONAL, PLAN_PROFILE))
        self.assertTrue(r["success"])
        self.assertNotIn("history_failed", r)
        self.assertEqual(r["assessment"]["target_calories"], a["dailyCalories"])
        self.assertEqual(r["plan"]["summary"]["total_meals"], 28)
        self.assertEqual(len(r["plan"]["days"]), 7)
        self.assertEqual(self.history_count(), 1)
        saved = self.body(self.client.get("/api/meal-history/" + str(r["history_id"])))
        self.assertEqual(saved["assessment"], r["assessment"])

    def test_retired_profile_requires_new_selection(self):
        retired = dict(ASSESS_PROFILE, healthCondition="thyroid")
        self.assertEqual(self.post("/api/profile", retired).status_code, 422)
        self.assertEqual(self.post(REVIEW, {"condition": "thyroid"}).status_code, 422)
        with self.db() as db:
            db.execute("INSERT INTO user_profiles(user_id,profile_json) VALUES(?,?)",
                       (self.uid, json.dumps(retired)))
        result = self.body(self.client.get("/api/profile"))
        self.assertIsNone(result["profile"])
        self.assertTrue(result["profile_update_required"])
        with self.db() as db:
            raw = db.execute("SELECT profile_json FROM user_profiles WHERE user_id=?",
                             (self.uid,)).fetchone()[0]
            self.assertEqual(json.loads(raw), retired)
        self.body(self.post("/api/profile", dict(ASSESS_PROFILE, healthCondition="pcos")))
        self.assertEqual(self.body(self.client.get("/api/profile"))["profile"]["healthCondition"], "pcos")

    def test_08_legacy_clinical_history_not_regenerable(self):
        with self.db() as db:
            insert = db.execute("INSERT INTO meal_history(user_id,created,payload) VALUES(?,?,?)",
                (self.uid, "2000-01-01", json.dumps({"plan": {"condition": "thyroid"}})))
            plan_id = insert.lastrowid
        r = self.body(self.client.get(f"/api/meal-history/{plan_id}"))
        self.assertEqual(r["clinical_status"], "review_required")
        self.assertEqual(self.post(f"/api/meal-history/{plan_id}/revise",
                                   {"scope": "week"}).status_code, 422)
        self.assertEqual(self.history_count(), 1)

    def test_09_untrusted_origin_rejected(self):
        r = self.client.post(REVIEW, json={"condition": "diabetes"},
                             headers={"Origin": "https://invalid.example"})
        self.assertEqual(r.status_code, 403)


if __name__ == "__main__":
    unittest.main()
