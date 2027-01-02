import copy
import os
import unittest

from food_loader import load_foods
from meal_planner import build_weekly_plan
from nutrition_constraints import audit_day
from plan_nutrient_audit import audit_week


class LiveReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.foods = load_foods()
        cls.plan = build_weekly_plan("veg", target_protein=75)

    def test_live_reference_sources_and_scope(self):
        audit = self.plan["nutrition_audit"]
        expected_version = 5 if os.getenv("POSHIKA_HALF_SALT") == "1" else 4
        self.assertEqual(audit["audit_version"], expected_version)
        self.assertIn("saturated_fat_g_lte", audit["daily_limits"])
        self.assertIn("fat_g_min", audit["daily_limits"])
        self.assertIn("fat_g_lte", audit["daily_limits"])
        self.assertEqual(audit["population_reference_summary"]["free_sugar_compliance"],
                         "not_evaluable")
        self.assertEqual(audit["constraint_compliance"], "not_assessed")
        self.assertEqual(audit["clinical_compliance"], "not_assessed")
        for entry in audit["days"]:
            review = entry["population_reference_review"]
            self.assertTrue(review["advisory_only"])
            self.assertEqual({c["rule_id"] for c in review["checks"]}, {"GEN_001", "GEN_002"})
            self.assertTrue(all(c["source_url"].startswith("https://") for c in review["checks"]))

    def test_known_sugar_never_certifies_free_sugar(self):
        day = self.plan["days"][0]
        review = audit_day(day, "healthy", self.foods)
        sugar = next(c for c in review["checks"] if c["rule_id"] == "GEN_001")
        self.assertIn(sugar["status"], {"free_sugars_not_evaluable", "review_possible_exceedance"})

    def test_missing_sugar_is_not_zero(self):
        foods = copy.deepcopy(self.foods)
        for f in foods:
            f["added_sugars_g_per_100g"] = None
        review = audit_day(self.plan["days"][0], "healthy", foods)
        sugar = next(c for c in review["checks"] if c["rule_id"] == "GEN_001")
        self.assertIsNone(sugar["observed"])
        self.assertEqual(sugar["status"], "free_sugars_not_evaluable")

    def test_sodium_warning_is_recorded_not_clinical_clearance(self):
        foods = copy.deepcopy(self.foods)
        for f in foods:
            f["sodium_mg_per_100g"] = 5000  # artificial test value only
        review = audit_week(self.plan["days"], foods, 2000, 75)
        warnings = review["population_reference_summary"]["warnings"]
        self.assertEqual(sum(w["rule_id"] == "GEN_002" for w in warnings), 7)
        self.assertEqual(review["clinical_compliance"], "not_assessed")


if __name__ == "__main__":
    unittest.main()
