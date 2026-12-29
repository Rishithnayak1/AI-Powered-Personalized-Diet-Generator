"""Validate evidence arithmetic, fail-closed behaviour and synthetic solver linkage."""
import copy
import importlib.util
import unittest
from decimal import Decimal

from catalogue import refined
from condition_review import ConditionReviewRequest, review_condition
from diabetes_reference import (RULE_ID, SOURCE_ID, compare_diabetes_fibre,
                                diabetes_rule, enforce_diabetes_fibre)
from joint_weekly_cpsat import solve_joint_week
from personalized_constraint_engine import load_registry
from test_joint_weekly_cpsat import PROFILE, PREFS, FOODS, SCENARIO


class DiabetesReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = load_registry()
        cls.rule = diabetes_rule(cls.registry)
        cls.source = cls.registry["sources"][SOURCE_ID]

    def compare(self, fibre, energy, missing=None, complete=True):
        return compare_diabetes_fibre(self.rule, self.source,
            {"fibre": Decimal(str(fibre)), "calories": Decimal(str(energy))},
            missing or {}, complete_day=complete)

    def test_reviewed_reference_and_exact_inclusive_boundary(self):
        self.assertEqual(self.rule["rule_id"], RULE_ID)
        for fibre, status in (("14", "within_reference_estimate"),
                              ("13.9999", "outside_reference_estimate")):
            r = self.compare(fibre, 1000)
            self.assertEqual(r["status"], status)
            self.assertEqual(r["equivalent_fibre_at_observed_energy_g"], 14)
            self.assertEqual(r["clinical_compliance"], "not_assessed")

    def test_missing_incomplete_or_zero_energy(self):
        for r in (self.compare(14, 0), self.compare(14, 1000, {"fibre": ["missing"]}),
                  self.compare(14, 1000, {"calories": ["missing"]})):
            self.assertEqual(r["status"], "not_evaluable_missing_or_invalid_data")
            self.assertIsNone(r["observed_density"])
        self.assertEqual(self.compare(14, 1000, complete=False)["status"], "complete_day_required")

    def test_changed_reference_rejected(self):
        registry = copy.deepcopy(self.registry)
        next(r for r in registry["numeric_references"] if r["rule_id"] == RULE_ID)["threshold"] = 15
        with self.assertRaises(ValueError):
            diabetes_rule(registry)

    def test_exact_integer_constraint(self):
        class Model:
            def __init__(self):
                self.checks = []
            def add(self, relation):
                self.checks.append(relation)
        for fibre, expected in ((140000, True), (139999, False)):
            m = Model()
            enforce_diabetes_fibre(m, {"fibre": fibre, "calories": 10000000}, self.rule)
            self.assertEqual(m.checks, [expected])

    def test_catalogue_arithmetic_without_supplied_personal_bounds(self):
        foods = refined()
        self.assertEqual(len(foods), 270)
        self.assertTrue(all(f["fibre_per_100g"] is not None and
                            f["calories_per_100g"] is not None for f in foods))
        slots = ("breakfast", "lunch", "snacks", "dinner")
        rows = [next(f for f in foods if f["food_category"] == slot) for slot in slots]
        selection = [{"food_id": f["food_id"], "meal": f["food_category"], "portion_g": 100}
                     for f in rows]
        payload = {"condition": "diabetes", "selection_scope": "declared_complete_day", "foods": selection}
        r = review_condition(ConditionReviewRequest(**payload), foods)
        result = r["evidence_comparisons"][0]
        fibre = sum(Decimal(str(f["fibre_per_100g"])) for f in rows)
        kcal = sum(Decimal(str(f["calories_per_100g"])) for f in rows)
        self.assertAlmostEqual(result["observed_density"], float(fibre * 1000 / kcal))
        self.assertIsNone(r["target_comparison"])
        self.assertFalse(r["automated_therapeutic_plan_enabled"])
        with self.assertRaises(ValueError):
            ConditionReviewRequest(**dict(payload, foods=selection[:3]))

    def test_other_conditions_do_not_inherit_diabetes_rule(self):
        for c in ("thyroid", "pcos"):
            r = review_condition(ConditionReviewRequest(condition=c))
            self.assertNotIn(RULE_ID, [check["rule_id"] for check in r["evidence_comparisons"]])

    def test_real_clinical_profile_still_blocked(self):
        r = solve_joint_week(dict(PROFILE, condition="diabetes"), SCENARIO, PREFS,
                             evidence_condition="diabetes")
        self.assertEqual(r["status"], "profile_review_required")
        self.assertIsNone(r["plan"])


@unittest.skipUnless(importlib.util.find_spec("ortools"), "requires pinned research OR-Tools")
class DiabetesReferenceSolverTests(unittest.TestCase):
    def test_evidence_rule_active_for_all_seven_days(self):
        r = solve_joint_week(PROFILE, SCENARIO, PREFS, foods=FOODS,
                             evidence_condition="diabetes", max_time_seconds=10)
        self.assertEqual(r["status"], "feasible_joint_research_week", r)
        self.assertIn(RULE_ID, r["enforced_reference_ids"])
        self.assertEqual(len(r["plan"]["days"]), 7)
        for day in r["plan"]["days"]:
            self.assertEqual(day["evidence_comparisons"][0]["status"], "within_reference_estimate")

    def test_density_constraint_can_make_week_infeasible(self):
        # Keep the other synthetic macro bands compatible with these artificial rows.
        foods = [dict(f, fibre_per_100g=2) for f in FOODS]
        scenario = copy.deepcopy(SCENARIO)
        scenario["bands"]["fibre"] = {"min": 15, "target": 20, "max": 25}
        baseline = solve_joint_week(PROFILE, scenario, PREFS, foods=foods,
                                    mode="macro_only", max_time_seconds=10)
        self.assertEqual(baseline["status"], "feasible_joint_research_week", baseline)
        r = solve_joint_week(PROFILE, scenario, PREFS, foods=foods, mode="macro_only",
                             evidence_condition="diabetes", max_time_seconds=10)
        self.assertEqual(r["status"], "joint_model_infeasible", r)
        self.assertIsNone(r["plan"])


if __name__ == "__main__":
    unittest.main()
