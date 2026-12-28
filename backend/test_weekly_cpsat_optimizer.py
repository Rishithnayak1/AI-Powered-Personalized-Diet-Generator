"""Wrapper/control-flow tests; the actual OR-Tools smoke is separate."""
import unittest
from unittest.mock import patch

from personalized_constraint_engine import CONTEXT_FLAGS
from weekly_cpsat_optimizer import solve_research_week

P = {"age": 35, "condition": "healthy", "diet_type": "veg",
     "research_context": {key: False for key in CONTEXT_FLAGS}}
PREFS = {"allergies": [], "excluded": [], "preferred": []}
SCENARIO = {"synthetic": True}  # mocked daily solver; not a real numerical fixture
SLOTS = ("breakfast", "lunch", "snacks", "dinner")
FOODS = [
    {"food_id": f"{slot}-{n}", "food_item": f"{slot} dish {n}",
     "food_category": slot, "diet_type": "veg"}
    for slot in SLOTS for n in range(3)
]


def fake_daily(*args, foods, **kwargs):
    meals = []
    for slot in SLOTS:
        available = [f for f in foods if f["food_category"] == slot]
        if not available:
            return {"status": "no_eligible_food_for_slot", "plan": None}
        f = available[0]
        meals.append({"food_id": f["food_id"], "meal": slot, "diet_type": "veg",
                      "portion_g": 150})
    return {
        "status": "optimal_research_solution", "solver_status": "OPTIMAL",
        "plan": {"meals": meals}, "macro_totals": {},
        "audit": {"plan_status": "research_only_not_validated",
                  "checks": [{"rule_id": key, "status": "within_reference_estimate"}
                             for key in ("REF_SODIUM", "REF_ADDED_SUGAR", "REF_SAT_FAT")]},
    }


class WeeklyTests(unittest.TestCase):
    def test_repetition_and_full_week(self):
        with patch("weekly_cpsat_optimizer._run_daily_solver", side_effect=fake_daily):
            r = solve_research_week(P, SCENARIO, PREFS, foods=FOODS)
        self.assertEqual(r["status"], "feasible_research_week")
        self.assertEqual(r["summary"]["total_meals"], 28)
        self.assertEqual(r["summary"]["maximum_food_repetitions"], 3)
        self.assertEqual(r["joint_weekly_optimality"], "not_assessed")

    def test_incomplete_week_does_not_return_partial_menu(self):
        with patch("weekly_cpsat_optimizer._run_daily_solver", side_effect=fake_daily):
            r = solve_research_week(P, SCENARIO, PREFS, foods=FOODS[:2])
        self.assertEqual(r["status"], "incomplete_week_no_plan")
        self.assertIsNone(r["plan"])
        self.assertEqual(r["joint_weekly_infeasibility"], "not_assessed")

    def test_unknown_after_valid_day(self):
        sequence = [fake_daily(foods=FOODS),
                    {"status": "unknown_no_solution", "solver_status": "UNKNOWN", "plan": None}]
        with patch("weekly_cpsat_optimizer._run_daily_solver", side_effect=sequence):
            r = solve_research_week(P, SCENARIO, PREFS, foods=FOODS)
        self.assertEqual(r["completed_days"], 1)
        self.assertIsNone(r["plan"])
        self.assertEqual(r["failed_day"], "Tuesday")

    def test_clinical_scope_block(self):
        with patch("weekly_cpsat_optimizer._run_daily_solver") as daily:
            r = solve_research_week(dict(P, condition="diabetes"), SCENARIO, PREFS, foods=FOODS)
        self.assertEqual(r["status"], "profile_review_required")
        daily.assert_not_called()

    def test_bad_reference_blocks_result(self):
        x = fake_daily(foods=FOODS)
        x["audit"]["checks"][0]["status"] = "outside_reference_estimate"
        with patch("weekly_cpsat_optimizer._run_daily_solver", return_value=x):
            with self.assertRaises(AssertionError):
                solve_research_week(P, SCENARIO, PREFS, foods=FOODS)


if __name__ == "__main__":
    unittest.main()
