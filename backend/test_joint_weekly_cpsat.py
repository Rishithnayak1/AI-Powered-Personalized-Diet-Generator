"""Gate tests run without OR-Tools; synthetic feasibility tests need research venv."""
import importlib.util
import unittest

from joint_weekly_cpsat import solve_joint_week
from personalized_constraint_engine import CONTEXT_FLAGS

PROFILE = {"age": 35, "condition": "healthy", "diet_type": "veg",
           "research_context": {k: False for k in CONTEXT_FLAGS}}
PREFS = {"allergies": [], "excluded": [], "preferred": []}
SLOTS = ("breakfast", "lunch", "snacks", "dinner")
# Deliberately artificial identical nutrient rows, not real food or intake targets.
FOODS = [
    {"food_id": f"{slot}-{n}", "food_item": f"{slot} fixture {n}",
     "food_category": slot, "diet_type": "veg", "carb_basis": "Available carbohydrate estimate",
     "ingredients": "fixture", "preparation_method": "fixture",
     "calories_per_100g": 200, "protein_per_100g": 10, "carbs_per_100g": 25,
     "fats_per_100g": 5, "fibre_per_100g": 3, "sodium_mg_per_100g": 50,
     "added_sugars_g_per_100g": 0, "saturated_fat_g_per_100g": 1}
    for slot in SLOTS for n in range(3)
]
SCENARIO = {"synthetic": True, "bands": {
    k: {"min": lo, "target": mid, "max": hi}
    for k, (lo, mid, hi) in {
        "calories": (1800, 2000, 2200), "protein": (80, 100, 120),
        "carbs": (220, 250, 280), "fats": (40, 50, 60), "fibre": (25, 30, 35)
    }.items()
}}


class JointGateTests(unittest.TestCase):
    def test_clinical_guard(self):
        r = solve_joint_week(dict(PROFILE, condition="diabetes"), SCENARIO, PREFS)
        self.assertEqual(r["status"], "profile_review_required")
        self.assertIsNone(r["plan"])

    def test_non_synthetic_rejected(self):
        with self.assertRaises(ValueError):
            solve_joint_week(PROFILE, {"synthetic": False}, PREFS)


@unittest.skipUnless(importlib.util.find_spec("ortools"), "requires pinned research OR-Tools")
class JointSolverTests(unittest.TestCase):
    def test_feasible_week(self):
        r = solve_joint_week(PROFILE, SCENARIO, PREFS, foods=FOODS, max_time_seconds=10)
        self.assertEqual(r["status"], "feasible_joint_research_week", r)
        self.assertEqual(r["summary"]["total_meals"], 28)
        self.assertLessEqual(r["summary"]["maximum_food_repetitions"], 3)
        self.assertEqual(r["clinical_compliance"], "not_assessed")
        self.assertEqual(r["joint_weekly_optimality"], "not_assessed")

    def test_repetition_proves_infeasible(self):
        # Only 2 equivalent foods per slot, capacity 6 < 7 days.
        foods = [f for f in FOODS if not f["food_id"].endswith("-2")]
        r = solve_joint_week(PROFILE, SCENARIO, PREFS, foods=foods, max_time_seconds=10)
        self.assertEqual(r["status"], "joint_model_infeasible", r)
        self.assertIsNone(r["plan"])
        self.assertEqual(r["joint_weekly_infeasibility"], "proved_for_this_synthetic_model")


if __name__ == "__main__":
    unittest.main()
