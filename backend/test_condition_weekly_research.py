"""Artificial test values only; no patient targets or disease recommendation."""
import importlib.util
import unittest
from decimal import Decimal

from condition_weekly_research import ConditionExperiment, add_bounds, audit_selection, extend_candidates
from joint_weekly_cpsat import solve_joint_week
from test_joint_weekly_cpsat import PROFILE, PREFS, FOODS, SCENARIO


def experiment(condition, nutrient, **kwargs):
    return {"condition": condition, "target_origin": "synthetic_research",
            "targets": [{"nutrient": nutrient, **kwargs}]}


class ConditionWeeklyGateTests(unittest.TestCase):
    def test_real_condition_gate_unchanged(self):
        for condition in ("diabetes", "thyroid", "pcos"):
            r = solve_joint_week(dict(PROFILE, condition=condition), SCENARIO, PREFS,
                                 condition_experiment=experiment(condition, "protein", minimum=1))
            self.assertEqual(r["status"], "profile_review_required")
            self.assertIsNone(r["plan"])

    def test_unavailable_fields_block(self):
        for condition, nutrient in (("diabetes", "free_sugars_g"), ("thyroid", "iodine_ug")):
            r = solve_joint_week(PROFILE, SCENARIO, PREFS,
                                 condition_experiment=experiment(condition, nutrient, maximum=1))
            self.assertEqual(r["status"], "condition_nutrient_data_blocked")
            self.assertEqual(r["blocked_nutrients"], [nutrient])
            self.assertIsNone(r["plan"])

    def test_reject_reported_clinician_targets(self):
        with self.assertRaises(ValueError):
            solve_joint_week(PROFILE, SCENARIO, PREFS, condition_experiment=dict(
                experiment("diabetes", "carbs", maximum=1), target_origin="reported_clinician"))

    def test_reject_unsupported_and_excess_precision(self):
        for e in (experiment("thyroid", "total_sugars_g", maximum=1),
                  experiment("pcos", "protein", maximum=Decimal("0.00001"))):
            with self.assertRaises(ValueError):
                ConditionExperiment.model_validate(e)

    def test_integer_bound_compilation(self):
        class Model:
            def __init__(self):
                self.checks = []
            def add(self, comparison):
                self.checks.append(comparison)
        e = ConditionExperiment.model_validate(
            experiment("pcos", "protein", basis="energy_fraction",
                       minimum=Decimal("0.2"), maximum=Decimal("0.2")))
        for protein, expected in ((100, [True, True]), (101, [True, False]),
                                   (99, [False, True])):
            m = Model()
            add_bounds(m, {"protein": protein, "calories": 2000}, e, 1)
            self.assertEqual(m.checks, expected)
        e = ConditionExperiment.model_validate(
            experiment("thyroid", "calcium_mg", minimum=Decimal("0.1234")))
        for value, expected in ((4936, True), (4935, False)):
            m = Model()
            add_bounds(m, {"calcium_mg": value}, e, 40000)
            self.assertEqual(m.checks, [expected])

    def test_extra_candidate_missing_not_imputed(self):
        e = ConditionExperiment.model_validate(experiment("thyroid", "calcium_mg", minimum=1))
        rows = [({"food_id": "a", "calcium_mg_per_100g": 1.2345}, {}),
                ({"food_id": "b"}, {})]
        def exact(value, factor, label):
            n = Decimal(str(value)) * factor
            self.assertEqual(n, n.to_integral_value())
            return int(n)
        candidates, missing, metrics = extend_candidates(rows, e, exact, 40000, 25)
        self.assertEqual(metrics, ["calcium_mg"])
        self.assertEqual(missing, {"b": ["calcium_mg"]})
        self.assertEqual(candidates[0][1]["calcium_mg"], 12345)
        self.assertEqual(len(candidates), 1)

    def test_independent_audit_and_missing(self):
        e = ConditionExperiment.model_validate(experiment("pcos", "protein", maximum=10))
        meals = [{"food_id": "test", "portion_g": 100}]
        for row, expected in (({"protein_per_100g": 10}, "within_all_supplied_bounds_estimate"),
                              ({}, "incomplete_data"),
                              ({"protein_per_100g": 11}, "outside_at_least_one_supplied_bound")):
            r = audit_selection(meals, {"test": row}, e)
            self.assertEqual(r["comparison_status"], expected)


@unittest.skipUnless(importlib.util.find_spec("ortools"), "requires pinned research OR-Tools")
class ConditionWeeklySolverTests(unittest.TestCase):
    def test_all_three_test_groups(self):
        foods = [dict(f, calcium_mg_per_100g=10) for f in FOODS]
        for e in (experiment("diabetes", "added_sugars_g", maximum=0),
                  experiment("thyroid", "calcium_mg", minimum=1),
                  experiment("pcos", "protein", basis="energy_fraction",
                             minimum=Decimal("0.2"), maximum=Decimal("0.2"))):
            with self.subTest(condition=e["condition"]):
                r = solve_joint_week(PROFILE, SCENARIO, PREFS, foods=foods,
                                     condition_experiment=e, max_time_seconds=10)
                self.assertEqual(r["status"], "feasible_joint_research_week", r)
                self.assertEqual(r["summary"]["total_meals"], 28)
                self.assertFalse(r["production_enabled"])
                for d in r["plan"]["days"]:
                    self.assertEqual(d["condition_target_comparison"]["comparison_status"],
                                     "within_all_supplied_bounds_estimate")

    def test_impossible_bound(self):
        r = solve_joint_week(PROFILE, SCENARIO, PREFS, foods=FOODS,
                             condition_experiment=experiment("diabetes", "carbs", maximum=1))
        self.assertEqual(r["status"], "joint_model_infeasible", r)
        self.assertIsNone(r["plan"])

    def test_missing_data_no_plan(self):
        r = solve_joint_week(PROFILE, SCENARIO, PREFS, foods=FOODS,
                             condition_experiment=experiment("thyroid", "calcium_mg", minimum=1))
        self.assertEqual(r["status"], "no_eligible_food_for_slot", r)
        self.assertEqual(len(r["exclusion_report"]["missing_condition_fields"]), len(FOODS))
        self.assertIsNone(r["plan"])


if __name__ == "__main__":
    unittest.main()
