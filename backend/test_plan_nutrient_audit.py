import copy
import random
import unittest
from food_loader import load_foods
from meal_planner import build_weekly_plan
from meal_revision import revise
from plan_nutrient_audit import audit_week


class PlanNutrientAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.foods = load_foods()
        cls.plan = build_weekly_plan("veg", target_protein=75)

    def test_real_week_has_coverage_and_deviation(self):
        audit = self.plan["nutrition_audit"]
        self.assertEqual(len(audit["days"]), 7)
        for day in audit["days"]:
            nutrients = day["estimated_nutrients"]
            self.assertIsNone(nutrients["free_sugars_g"]["estimated_total"])
            self.assertIsNone(nutrients["trans_fat_g"]["estimated_total"])
            self.assertTrue(nutrients["calories"]["complete"])
            self.assertEqual(day["target_deviations"]["calories"]["target"], 2000)
        self.assertEqual(audit["clinical_compliance"], "not_assessed")

    def test_partial_sugar_not_zero(self):
        foods = copy.deepcopy(self.foods)
        food_id = self.plan["days"][0]["meals"][0]["food_id"]
        for f in foods:
            if f["food_id"] == food_id:
                f["added_sugars_g_per_100g"] = None
        a = audit_week(self.plan["days"], foods, 2000, 75)
        sugar = a["days"][0]["estimated_nutrients"]["added_sugars_g"]
        self.assertIsNone(sugar["estimated_total"])
        self.assertIn(food_id, sugar["missing_food_ids"])

    def test_tampered_totals_rejected(self):
        days = copy.deepcopy(self.plan["days"])
        days[0]["meals"][0]["nutrition"]["calories"] += 10
        with self.assertRaisesRegex(ValueError, "Regenerate"):
            audit_week(days, self.foods, 2000, 75)

    def test_tampered_daily_totals_rejected(self):
        days = copy.deepcopy(self.plan["days"])
        days[0]["totals"]["protein"] += 10
        with self.assertRaisesRegex(ValueError, "Regenerate"):
            audit_week(days, self.foods, 2000, 75)

    def test_regeneration_refreshes_audit(self):
        changed = revise(self.plan, 0, rng=random.Random(42))
        expected = audit_week(changed["days"], self.foods, 2000, 75)
        self.assertEqual(changed["nutrition_audit"], expected)


if __name__ == "__main__":
    unittest.main()
