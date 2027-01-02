"""Population benchmarks and synthetic meal bounds; never prescriptions."""
import importlib.util
import unittest
from decimal import Decimal

from catalogue import refined
from condition_review import ConditionReviewRequest, review_condition
from diabetes_carb_sugar import (MealCarbBound, SyntheticMealCarbExperiment,
                                  compare_meal_carbs, enforce_meal_carbs, population_comparisons)
from joint_weekly_cpsat import solve_joint_week
from personalized_constraint_engine import load_registry
from test_joint_weekly_cpsat import FOODS, PROFILE, PREFS, SCENARIO


def target(meal="breakfast", **bounds):
    return {"meal": meal, "carb_basis": "available_carbohydrate_estimate", **bounds}


class DiabetesCarbSugarTests(unittest.TestCase):
    def population(self, sugar, sat, missing=None):
        return {r["rule_id"]: r for r in population_comparisons(
            load_registry(), {"calories": Decimal(1000), "added_sugars_g": Decimal(sugar),
                              "saturated_fat_g": Decimal(sat), "free_sugars_g": Decimal(0)},
            missing or {}, complete_day=True)}

    def test_strict_sugar_boundary_and_free_sugar_blocked(self):
        self.assertEqual(self.population("12.5", "10")["REF_ADDED_SUGAR"]["status"],
                         "outside_reference_estimate")
        self.assertEqual(self.population("12.4999", "10")["REF_ADDED_SUGAR"]["status"],
                         "within_reference_estimate")
        self.assertEqual(self.population("0", "0")["REF_FREE_SUGAR"]["status"],
                         "registry_data_blocked")

    def test_partial_sugar_not_compliance_and_known_subtotal(self):
        miss = {"added_sugars_g": ["unknown"]}
        self.assertEqual(self.population("0", "0", miss)["REF_ADDED_SUGAR"]["status"],
                         "not_evaluable_missing_data")
        r = self.population("12.5", "0", miss)["REF_ADDED_SUGAR"]
        self.assertEqual(r["status"], "known_subtotal_outside_upper_reference")
        self.assertIsNone(r["observed_fraction"])

    def test_saturated_fat_inclusive_boundary_and_energy_missing(self):
        self.assertEqual(self.population("0", "11.11")["REF_SAT_FAT"]["status"],
                         "within_reference_estimate")
        self.assertEqual(self.population("0", "11.12")["REF_SAT_FAT"]["status"],
                         "outside_reference_estimate")
        self.assertEqual(self.population("0", "0", {"calories": ["unknown"]})["REF_ADDED_SUGAR"]["status"],
                         "not_evaluable_missing_data")

    def test_actual_catalogue_coverage(self):
        foods = refined()
        self.assertEqual(len(foods), 383)
        self.assertEqual(sum(f["added_sugars_g_per_100g"] is not None for f in foods), 381)
        self.assertEqual(sum(f["saturated_fat_g_per_100g"] is not None for f in foods), 383)
        self.assertEqual(
            {f["food_id"] for f in foods if f["added_sugars_g_per_100g"] is None},
            {"RND-BFP042", "RND-ASC042"}
        )
        self.assertTrue(all(f["carb_basis"] == "Available carbohydrate estimate" for f in foods))
        rows = [next(f for f in foods if f["food_category"] == s and f["added_sugars_g_per_100g"] is not None)
                for s in ("breakfast", "lunch", "snacks", "dinner")]
        selection = [{"food_id": f["food_id"], "meal": f["food_category"], "portion_g": 100}
                     for f in rows]
        result = review_condition(ConditionReviewRequest(
            condition="diabetes", selection_scope="declared_complete_day", foods=selection,
            target_origin="synthetic_research",
            meal_carbohydrate_targets=[target(maximum="100000")]), foods)
        self.assertEqual(result["meal_carbohydrate_comparison"]["checks"][0]["estimated_observation"],
                         rows[0]["carbs_per_100g"])
        self.assertEqual({r["rule_id"] for r in result["evidence_comparisons"]},
                         {"REF_DIAB_FIBRE", "REF_ADDED_SUGAR", "REF_SAT_FAT", "REF_FREE_SUGAR"})
        self.assertFalse(result["automated_therapeutic_plan_enabled"])

    def test_meal_bound_comparison_no_wrong_basis(self):
        t = MealCarbBound.model_validate(target(minimum=10, maximum=10))
        food = {"food_id": "f", "carbs_per_100g": 10, "carb_basis": "Available carbohydrate estimate"}
        selected = [{"food_id": "f", "meal": "breakfast", "portion_g": 100}]
        r = compare_meal_carbs(selected, {"f": food}, [t], "reported_clinician")
        self.assertEqual(r["checks"][0]["unit"], "g/meal")
        self.assertEqual(r["comparison_status"], "within_all_supplied_bounds_estimate")
        self.assertEqual(r["target_verification"], "not_verified")
        r = compare_meal_carbs(selected, {"f": dict(food, carb_basis="Total carbohydrate")}, [t],
                               "synthetic_research")
        self.assertEqual(r["comparison_status"], "incomplete_data")

    def test_validate_basis_and_duplicates_and_real_target_origin(self):
        with self.assertRaises(ValueError):
            MealCarbBound.model_validate({"meal": "breakfast", "carb_basis": "total_carbohydrate", "minimum": 1})
        with self.assertRaises(ValueError):
            SyntheticMealCarbExperiment.model_validate({"target_origin": "synthetic_research",
                "targets": [target(minimum=1), target(maximum=2)]})
        with self.assertRaises(ValueError):
            SyntheticMealCarbExperiment.model_validate({"target_origin": "reported_clinician",
                "targets": [target(minimum=1)]})
        with self.assertRaises(ValueError):
            ConditionReviewRequest(condition="pcos", meal_carbohydrate_targets=[target(minimum=1)])

    def test_reported_target_requires_confirmation_and_no_daily_target(self):
        selection = [{"food_id": s, "meal": s, "portion_g": 100}
                     for s in ("breakfast", "lunch", "snacks", "dinner")]
        payload = {"condition": "diabetes", "selection_scope": "declared_complete_day",
                   "foods": selection, "target_origin": "reported_clinician",
                   "meal_carbohydrate_targets": [target(minimum=1)]}
        with self.assertRaises(ValueError):
            ConditionReviewRequest(**payload)
        request = ConditionReviewRequest(**dict(payload, clinician_targets_available="yes"))
        self.assertEqual(request.targets, [])
        self.assertEqual(len(request.meal_carbohydrate_targets), 1)
        with self.assertRaises(ValueError):
            ConditionReviewRequest(**dict(payload, clinician_targets_available="yes",
                meal_carbohydrate_targets=[target(minimum=1), target(maximum=2)]))

    def test_exact_meal_integer_expression(self):
        class Model:
            def __init__(self):
                self.checks = []
            def add(self, relation):
                self.checks.append(relation)
        experiment = SyntheticMealCarbExperiment.model_validate({"target_origin": "synthetic_research",
            "targets": [target(minimum=10, maximum=10)]})
        m = Model()
        enforce_meal_carbs(m, [({"food_category": "breakfast"}, {"carbs": 10}, 1, 1),
                               ({"food_category": "lunch"}, {"carbs": 50}, 1, 1)], experiment, 1)
        self.assertEqual(m.checks, [True, True])

    def test_real_profile_guard_and_non_synthetic_targets(self):
        exp = {"target_origin": "synthetic_research", "targets": [target(minimum=1)]}
        r = solve_joint_week(dict(PROFILE, condition="diabetes"), SCENARIO, PREFS,
                            evidence_condition="diabetes", meal_carb_experiment=exp)
        self.assertIsNone(r["plan"])
        self.assertEqual(r["status"], "profile_review_required")
        with self.assertRaises(ValueError):
            solve_joint_week(PROFILE, SCENARIO, PREFS, evidence_condition="diabetes",
                             meal_carb_experiment=dict(exp, target_origin="reported_clinician"))


@unittest.skipUnless(importlib.util.find_spec("ortools"), "requires pinned research OR-Tools")
class DiabetesMealSolverTests(unittest.TestCase):
    def test_joint_meal_bounds_verified(self):
        exp = {"target_origin": "synthetic_research", "targets": [target(minimum=1)]}
        r = solve_joint_week(PROFILE, SCENARIO, PREFS, foods=FOODS, evidence_condition="diabetes",
                             meal_carb_experiment=exp, max_time_seconds=10)
        self.assertEqual(r["status"], "feasible_joint_research_week", r)
        self.assertIn("REF_ADDED_SUGAR", r["enforced_reference_ids"])
        for day in r["plan"]["days"]:
            self.assertEqual(day["meal_carbohydrate_comparison"]["comparison_status"],
                             "within_all_supplied_bounds_estimate")

    def test_impossible_slot_bound(self):
        exp = {"target_origin": "synthetic_research", "targets": [target(maximum=0)]}
        r = solve_joint_week(PROFILE, SCENARIO, PREFS, foods=FOODS, evidence_condition="diabetes",
                             meal_carb_experiment=exp, max_time_seconds=10)
        self.assertEqual(r["status"], "joint_model_infeasible", r)
        self.assertIsNone(r["plan"])


if __name__ == "__main__":
    unittest.main()
