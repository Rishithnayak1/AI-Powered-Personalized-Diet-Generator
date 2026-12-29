"""Synthetic arithmetic fixtures and clinical-route safety tests."""
import importlib.util
import unittest

from condition_conflict_engine import ConditionConflictRequest, review_conflicts
from joint_weekly_cpsat import solve_joint_week
from test_joint_weekly_cpsat import PROFILE, PREFS, FOODS, SCENARIO
from test_condition_weekly_research import experiment


def group(condition, nutrient, **bound):
    return {"condition": condition, "targets": [{"nutrient": nutrient, **bound}]}


def review(*groups, origin="synthetic_research", available="unknown"):
    return review_conflicts(ConditionConflictRequest(
        target_origin=origin, clinician_targets_available=available, groups=list(groups)))


class ConflictReviewTests(unittest.TestCase):
    def test_direct_conflict_with_provenance(self):
        r = review(group("diabetes", "carbs", maximum=5), group("pcos", "carbs", minimum=10))
        self.assertEqual(r["status"], "conflicting_supplied_bounds")
        c = r["conflicts"][0]
        self.assertEqual(c["minimum_from"], ["pcos"])
        self.assertEqual(c["maximum_from"], ["diabetes"])
        self.assertFalse(r["automated_therapeutic_plan_enabled"])

    def test_inclusive_intersection_and_tied_provenance(self):
        r = review(group("diabetes", "protein", minimum=1, maximum=2),
                   group("thyroid", "protein", minimum=2, maximum=3),
                   group("pcos", "protein", minimum=2))
        self.assertEqual(r["status"], "no_direct_interval_conflict")
        b = r["intervals"][0]
        self.assertEqual((b["effective_minimum"], b["effective_maximum"]), ("2", "2"))
        self.assertEqual(b["minimum_from"], ["pcos", "thyroid"])

    def test_mixed_bases_not_compared(self):
        r = review(group("diabetes", "carbs", maximum=1),
                   group("pcos", "carbs", basis="energy_fraction", minimum="0.2"))
        self.assertEqual(r["status"], "no_direct_interval_conflict")
        self.assertEqual(r["mixed_basis_nutrients"], ["carbs"])
        self.assertEqual(len(r["intervals"]), 2)
        self.assertEqual(r["clinical_compliance"], "not_assessed")

    def test_blocked_metric_not_certified(self):
        r = review(group("thyroid", "iodine_ug", minimum=1),
                   group("pcos", "fibre", maximum=1))
        self.assertEqual(r["status"], "condition_nutrient_data_blocked")
        self.assertEqual(r["blocked_nutrients"], ["iodine_ug"])

    def test_invalid_duplicate_and_reported_origin(self):
        g = group("pcos", "protein", maximum=1)
        with self.assertRaises(ValueError):
            review(g, g)
        with self.assertRaises(ValueError):
            review(g, group("thyroid", "protein", minimum=1), origin="reported_clinician")
        r = review(g, group("thyroid", "protein", minimum=1),
                   origin="reported_clinician", available="yes")
        self.assertFalse(r["clinical_targets_verified"])

    def test_conflict_prevents_solver_import(self):
        r = solve_joint_week(PROFILE, SCENARIO, PREFS,
            condition_experiments=[experiment("diabetes", "carbs", maximum=5),
                                   experiment("pcos", "carbs", minimum=10)])
        self.assertEqual(r["status"], "conflicting_supplied_bounds")
        self.assertIsNone(r["solver_status"])
        self.assertIsNone(r["plan"])

    def test_multiple_conditions_do_not_bypass_clinical_gate(self):
        r = solve_joint_week(dict(PROFILE, condition="thyroid"), SCENARIO, PREFS,
            condition_experiments=[experiment("thyroid", "protein", minimum=1),
                                   experiment("pcos", "protein", maximum=5)])
        self.assertEqual(r["status"], "profile_review_required")
        self.assertIsNone(r["plan"])

    def test_reject_nonsynthetic_group(self):
        with self.assertRaises(ValueError):
            solve_joint_week(PROFILE, SCENARIO, PREFS,
                condition_experiments=[dict(experiment("thyroid", "protein", minimum=1),
                                            target_origin="reported_clinician"),
                                       experiment("pcos", "protein", maximum=5)])

    def test_blocked_prevents_solver(self):
        r = solve_joint_week(PROFILE, SCENARIO, PREFS,
            condition_experiments=[experiment("thyroid", "iodine_ug", minimum=1),
                                   experiment("pcos", "fibre", maximum=5)])
        self.assertEqual(r["status"], "condition_nutrient_data_blocked")
        self.assertIsNone(r["solver_status"])


@unittest.skipUnless(importlib.util.find_spec("ortools"), "requires pinned research OR-Tools")
class ConflictSolverTests(unittest.TestCase):
    def test_three_group_joint_feasibility(self):
        foods = [dict(f, calcium_mg_per_100g=10) for f in FOODS]
        r = solve_joint_week(PROFILE, SCENARIO, PREFS, foods=foods, max_time_seconds=10,
            condition_experiments=[experiment("diabetes", "added_sugars_g", maximum=0),
                                   experiment("thyroid", "calcium_mg", minimum=1),
                                   experiment("pcos", "protein", basis="energy_fraction",
                                              minimum="0.2", maximum="0.2")])
        self.assertEqual(r["status"], "feasible_joint_research_week", r)
        self.assertEqual(r["summary"]["total_meals"], 28)
        for d in r["plan"]["days"]:
            self.assertEqual(d["condition_target_comparison"]["comparison_status"],
                             "within_all_supplied_bounds_estimate")

    def test_not_direct_conflict_still_can_be_infeasible(self):
        r = solve_joint_week(PROFILE, SCENARIO, PREFS, foods=FOODS, max_time_seconds=10,
            condition_experiments=[experiment("diabetes", "carbs", maximum=1),
                                   experiment("pcos", "protein", minimum=1)])
        self.assertEqual(r["condition_conflict_review"]["status"], "no_direct_interval_conflict")
        self.assertEqual(r["status"], "joint_model_infeasible")
        self.assertIsNone(r["plan"])


if __name__ == "__main__":
    unittest.main()
