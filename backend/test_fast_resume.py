"""Check user-scoped restoration against a temporary history database."""
import json
import sqlite3
import unittest
from unittest.mock import patch

import personalized_plan_routes as api
from food_preferences import Preferences


class ResumeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile = api.UserProfile(age=25, sex="female", height_cm=165, weight_kg=65,
                                      activity_level="medium", goal="weight_loss",
                                      diet_type="vegetarian", condition="healthy")
        cls.saved = api.build_personalized_response(cls.profile)
        cls.saved["preference_version"] = 3

    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.execute("CREATE TABLE meal_history(id INTEGER PRIMARY KEY, user_id INTEGER, payload TEXT)")
        self.db.execute("INSERT INTO meal_history VALUES (1,7,?)", (json.dumps(self.saved),))
        self.db.commit()
        self.enterContext(patch.object(api, "get_db", return_value=self.db))
        self.enterContext(patch.object(api, "read_preferences", return_value=(None, 3)))

    def test_resume_skips_solver(self):
        with patch.object(api, "build_weekly_plan", side_effect=AssertionError("unnecessary generation")):
            response = api.generate_personalized_plan(self.profile, user={"id":7}, resume=True)
        self.assertEqual(response["history_id"], 1)
        self.assertEqual(response["plan"]["days"], self.saved["plan"]["days"])

    def test_new_request_skips_history(self):
        with patch.object(api, "_resume_general") as restore, \
             patch.object(api, "build_personalized_response", return_value={}), \
             patch.object(api, "save_meal_history", return_value=2):
            result = api.generate_personalized_plan(self.profile, user={"id":7}, resume=False)
        restore.assert_not_called()
        self.assertEqual(result["history_id"], 2)

    def test_scope_and_preferences(self):
        self.assertIsNone(api._resume_general(8, self.profile, None, 3))
        self.assertIsNone(api._resume_general(7, self.profile, None, 4))
        for updates in ({"weight_kg": 80}, {"diet_type":"omnivore"}):
            self.assertIsNone(api._resume_general(7, self.profile.model_copy(update=updates), None, 3))
        dish = self.saved["plan"]["days"][0]["meals"][0]["food_item"]
        prefs = Preferences(allergies=[], excluded=[dish], preferred=[])
        self.assertIsNone(api._resume_general(7, self.profile, prefs, 3))

    def test_bad_history_regenerates(self):
        bad = json.loads(json.dumps(self.saved))
        bad["plan"]["days"][0]["meals"][0]["nutrition"]["protein"] += 1
        for payload in (json.dumps(bad), "broken"):
            self.db.execute("UPDATE meal_history SET payload=?", (payload,))
            with patch.object(api, "build_personalized_response", return_value={}) as build, \
                 patch.object(api, "save_meal_history", return_value=2):
                result = api.generate_personalized_plan(self.profile, user={"id":7}, resume=True)
            build.assert_called_once()
            self.assertEqual(result["history_id"], 2)


class ReviewFallbackTests(unittest.TestCase):
    def test_fixed_portion_retry(self):
        import review_week as review
        original = review.build_target_review_week
        def force_retry(*args, **kwargs):
            if kwargs["flexible_review"]:
                return {"status": "weekly_search_limit"}
            return original(*args, **kwargs)
        bounds = review.ReviewRanges(calories=(500, 3500), protein=(1, 300),
                                     carbs=(1, 600), fats=(1, 250))
        with patch.object(review, "build_target_review_week", side_effect=force_retry):
            plan = review.review_week(bounds, "veg", None)
        self.assertEqual(len(plan["days"]), 7)
        self.assertLessEqual(plan["summary"]["maximum_food_repetitions"], 3)
        for day in plan["days"]:
            totals = day["selected_meal_totals"]
            self.assertLess(totals["sodium_mg"], 2000)
            self.assertGreaterEqual(totals["fibre"], 0.014 * totals["calories"])
