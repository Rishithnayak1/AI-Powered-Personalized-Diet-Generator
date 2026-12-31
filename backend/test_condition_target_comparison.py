import unittest
from pydantic import ValidationError

from condition_review import ConditionReviewRequest, review_condition

SLOTS = ("breakfast", "lunch", "snacks", "dinner")
# Artificial catalogue fixtures only; these are not foods or recommended targets.
FOODS = [
    dict(food_id=f"fixture-{i}", food_category=slot, calories_per_100g=100,
         carbs_per_100g=10, protein_per_100g=5, fats_per_100g=2,
carb_basis="Available carbohydrate estimate",
         fibre_per_100g=3, added_sugars_g_per_100g=1,
         total_sugars_g_per_100g=2, calcium_mg_per_100g=10, iron_mg_per_100g=1)
    for i, slot in enumerate(SLOTS)
]
PORTIONS = [{"food_id": f"fixture-{i}", "meal": slot, "portion_g": 100}
            for i, slot in enumerate(SLOTS)]


def request(condition="diabetes", targets=None, **changes):
    if targets is None:
        targets = [{"nutrient":"carbs", "minimum":40, "maximum":40}]
    payload = {"condition": condition, "foods": PORTIONS, "targets": targets,
               "selection_scope": "declared_complete_day",
               "target_origin": "synthetic_research"}
    payload.update(changes)
    return ConditionReviewRequest(**payload)


class ConditionTargetTests(unittest.TestCase):
    def test_exact_boundary_and_no_clinical_clearance(self):
        out = review_condition(request(), FOODS)
        check = out["target_comparison"]["checks"][0]
        self.assertEqual(check["status"], "within_supplied_bounds")
        self.assertEqual(check["estimated_observation"], 40)
        self.assertFalse(out["automated_therapeutic_plan_enabled"])

    def test_energy_fraction(self):
        out = review_condition(request(targets=[{
            "nutrient":"carbs", "basis":"energy_fraction", "maximum":"0.4"
        }]), FOODS)
        self.assertEqual(out["target_comparison"]["checks"][0]["status"], "within_supplied_bounds")

    def test_free_sugar_unavailable(self):
        for condition, nutrient in (("diabetes", "free_sugars_g"),):
            out = review_condition(request(condition, [{"nutrient":nutrient, "maximum":1}]), FOODS)
            c = out["target_comparison"]["checks"][0]
            self.assertEqual(c["status"], "not_evaluable")
            self.assertIsNone(c["estimated_observation"])

    def test_missing_data_subtotal_can_flag_excess(self):
        foods = [dict(f) for f in FOODS]
        foods[0]["added_sugars_g_per_100g"] = None
        out = review_condition(request(targets=[{"nutrient":"added_sugars_g", "maximum":2}]), foods)
        c = out["target_comparison"]["checks"][0]
        self.assertEqual(c["status"], "known_subtotal_above_supplied_maximum")
        self.assertIsNone(c["estimated_observation"])

    def test_declared_complete_day_required(self):
        with self.assertRaises(ValidationError):
            request(foods=PORTIONS[:3])
        with self.assertRaises(ValidationError):
            request(selection_scope="food_selection")

    def test_reported_clinician_not_verified(self):
        out = review_condition(request("pcos", [{"nutrient":"protein", "minimum":20}],
                                       target_origin="reported_clinician", clinician_targets_available="yes"), FOODS)
        self.assertEqual(out["target_comparison"]["target_verification"], "not_verified")
        self.assertFalse(out["clinical_targets_verified"])

    def test_invalid_target_rejected(self):
        with self.assertRaises(ValidationError):
            request(targets=[{"nutrient":"carbs", "minimum":10, "maximum":5}])
        with self.assertRaises(ValidationError):
            request(targets=[{"nutrient":"carbs","basis":"energy_fraction","maximum":2}])


if __name__ == "__main__":
    unittest.main()
