"""Verify the isolated demonstration and its application endpoint."""
import importlib.util
import unittest
from unittest.mock import patch

from catalogue import refined
from diabetes_demo import CASE, REFS, DemoRequest, demo_inputs, run_demo
from food_preferences import Preferences, select_foods
from meal_planner import DAYS, MEALS

NO_PLAN = {"status": "unknown_no_week", "solver_status": "UNKNOWN",
           "candidate_count": 149, "plan": None}


def fake_result(scenario="vegetarian"):
    _, _, prefs, _ = demo_inputs(scenario)
    allowed, _ = select_foods(refined(), Preferences.model_validate(prefs))
    days = []
    for i, day in enumerate(DAYS):
        meals = []
        for slot in MEALS:
            rows = [f for f in allowed if f["food_category"] == slot and f["diet_type"] == "veg"]
            row = rows[i]
            meals.append({"meal": slot, "food_id": row["food_id"], "portion_g": 100})
        days.append({"day": day, "meals": meals,
                     "audit": {"checks": [{"rule_id": r, "status": "within_reference_estimate"} for r in REFS[:3]]},
                     "evidence_comparisons": [{"rule_id": REFS[-1], "status": "within_reference_estimate"}],
                     "meal_carbohydrate_comparison": {"comparison_status": "within_all_supplied_bounds_estimate"}})
    return {"status": "feasible_joint_research_week", "solver_status": "OPTIMAL",
            "candidate_count": 149, "synthetic_research_only": True, "production_enabled": False,
            "plan": {"days": days}}


class DemoTests(unittest.TestCase):
    def test_reject_real_profile_and_nutrition_inputs(self):
        for extra in ({"age": 25}, {"profile": {}}, {"condition": "diabetes"}, {"calories": 1000}):
            with self.assertRaises(ValueError):
                DemoRequest.model_validate({"scenario": "vegetarian", **extra})
        with self.assertRaises(ValueError):
            DemoRequest(scenario="personalized")

    def test_fixed_inputs_and_demo_only_output(self):
        with patch("diabetes_demo.solve_joint_week", return_value=fake_result()) as solver:
            result = run_demo("vegetarian")
        profile, fixture, prefs = solver.call_args.args
        self.assertEqual(profile["condition"], "healthy")
        self.assertTrue(fixture["synthetic"])
        self.assertEqual(solver.call_args.kwargs["evidence_condition"], "diabetes")
        self.assertEqual(solver.call_args.kwargs["mode"], "reference_constrained")
        self.assertEqual(solver.call_args.kwargs["meal_carb_experiment"]["target_origin"], "synthetic_research")
        self.assertTrue(result["synthetic_research_only"])
        self.assertFalse(result["personalized"])
        self.assertEqual(result["checks"]["total_meals"], 28)
        self.assertEqual(len(result["timetable"]), 7)
        self.assertNotIn("portion_g", str(result))

    def test_unknown_is_not_infeasible_or_a_plan(self):
        with patch("diabetes_demo.solve_joint_week", return_value=NO_PLAN):
            result = run_demo("vegetarian")
        self.assertEqual(result["status"], "unknown_no_week")
        self.assertIsNone(result["timetable"])
        self.assertIsNone(result["checks"])

    def test_failed_reference_not_displayed(self):
        fake = fake_result()
        fake["plan"]["days"][0]["evidence_comparisons"][0]["status"] = "outside_reference_estimate"
        with patch("diabetes_demo.solve_joint_week", return_value=fake):
            with self.assertRaises(AssertionError):
                run_demo("vegetarian")

    def test_fixed_exclusions_checked(self):
        fake = fake_result("vegetarian_exclusions")
        with patch("diabetes_demo.solve_joint_week", return_value=fake):
            result = run_demo("vegetarian_exclusions")
        self.assertTrue(result["checks"]["ingredient_text_filter_passed"])
        _, _, prefs, _ = demo_inputs("vegetarian_exclusions")
        foods = refined()
        allowed, _ = select_foods(foods, Preferences.model_validate(prefs))
        allowed_ids = {f["food_id"] for f in allowed}
        blocked = next(f for f in foods if f["food_id"] not in allowed_ids and
                       f["food_category"] == "breakfast" and f["diet_type"] == "veg")
        fake["plan"]["days"][0]["meals"][0]["food_id"] = blocked["food_id"]
        with patch("diabetes_demo.solve_joint_week", return_value=fake):
            with self.assertRaises(KeyError):
                run_demo("vegetarian_exclusions")

    def test_repetition_protected(self):
        fake = fake_result()
        for day in fake["plan"]["days"][1:]:
            day["meals"][0] = fake["plan"]["days"][0]["meals"][0]
        with patch("diabetes_demo.solve_joint_week", return_value=fake):
            with self.assertRaises(AssertionError):
                run_demo("vegetarian")


@unittest.skipUnless(importlib.util.find_spec("ortools"), "requires pinned OR-Tools")
class DemoSolverTests(unittest.TestCase):
    def test_real_solver_with_artificial_food_fixture(self):
        from test_joint_weekly_cpsat import FOODS
        with patch("diabetes_demo.refined", return_value=FOODS):
            result = run_demo("vegetarian")
        self.assertEqual(result["status"], "feasible_joint_research_week", result)
        self.assertEqual(result["checks"]["total_meals"], 28)


APP_DEPS = ("fastapi", "httpx", "pwdlib", "email_validator", "dotenv")
@unittest.skipUnless(all(importlib.util.find_spec(p) for p in APP_DEPS),
                     "requires app dependencies")
class DemoApiTests(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient
        from nutrition_api import app, get_current_user
        self.app, self.auth = app, get_current_user
        original = dict(app.dependency_overrides)
        def restore():
            app.dependency_overrides.clear()
            app.dependency_overrides.update(original)
        self.addCleanup(restore)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_authenticated_only_and_nonpersonal_payload(self):
        path = "/api/nutrition/diabetes-demo"
        payload = {"scenario": "vegetarian"}
        self.app.dependency_overrides.pop(self.auth, None)
        self.assertEqual(self.client.post(path, json=payload).status_code, 401)
        self.app.dependency_overrides[self.auth] = lambda: {"id": -1}
        self.assertEqual(self.client.post(path, json=payload,
            headers={"Origin": "https://invalid.example"}).status_code, 403)
        self.assertEqual(self.client.post(path, json=dict(payload, profile={})).status_code, 422)
        with patch("nutrition_api.run_demo", return_value={"synthetic_research_only": True}):
            result = self.client.post(path, json=payload)
        self.assertEqual(result.status_code, 200)
        self.assertIn("no-store", result.headers["cache-control"])


if __name__ == "__main__":
    unittest.main()
