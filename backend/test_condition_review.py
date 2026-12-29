import unittest
from pydantic import ValidationError

from condition_review import ConditionReviewRequest, review_condition
from food_loader import load_foods


class ConditionReviewTests(unittest.TestCase):
    def test_all_three_use_distinct_evidence_context(self):
        for condition, rule in (("diabetes", "DIAB_CONTEXT"),
                                ("thyroid", "THYROID_CONTEXT"), ("pcos", "PCOS_CONTEXT")):
            out = review_condition(ConditionReviewRequest(condition=condition))
            self.assertIn(rule, [r["rule_id"] for r in out["context_rules"]])
            self.assertFalse(out["automated_therapeutic_plan_enabled"])
            self.assertFalse(out["clinical_targets_verified"])
            self.assertEqual(out["status"], "clinical_review_required")

    def test_diabetes_portion_and_missing_free_sugar(self):
        food = load_foods()[0]
        out = review_condition(ConditionReviewRequest(
            condition="diabetes", subtype="type_2",
            foods=[{"food_id": food["food_id"], "portion_g": 150}]))
        self.assertAlmostEqual(out["estimated_nutrients"]["carbs"]["estimated_total"],
                               food["carbs_per_100g"] * 1.5, places=3)
        self.assertIsNone(out["estimated_nutrients"]["free_sugars_g"]["estimated_total"])

    def test_thyroid_levothyroxine_is_contextual_not_a_food_ban(self):
        out = review_condition(ConditionReviewRequest(
            condition="thyroid", subtype="hypothyroidism", medication="levothyroxine"))
        self.assertIn("food_medication_interaction_review_required", out["review_flags"])
        self.assertFalse(out["automated_therapeutic_plan_enabled"])

    def test_reported_complete_pcos_does_not_unlock_treatment(self):
        out = review_condition(ConditionReviewRequest(
            condition="pcos", diagnosis_confirmed="yes", medication="none",
            clinician_targets_available="yes", pregnant_or_lactating="no",
            other_medical_conditions="no"))
        self.assertTrue(out["context_complete_by_self_report"])
        self.assertFalse(out["clinical_targets_verified"])
        self.assertFalse(out["automated_therapeutic_plan_enabled"])

    def test_wrong_subtype_and_unknown_food_rejected(self):
        with self.assertRaises(ValidationError):
            ConditionReviewRequest(condition="thyroid", subtype="type_1")
        with self.assertRaises(ValueError):
            review_condition(ConditionReviewRequest(
                condition="pcos", foods=[{"food_id": "not-found", "portion_g": 100}]))

    def test_missing_added_sugar_not_zero(self):
        catalogue = load_foods()
        food = next(f for f in catalogue if f["added_sugar_proxy"])
        food["added_sugars_g_per_100g"] = None
        out = review_condition(ConditionReviewRequest(
            condition="diabetes", foods=[{"food_id": food["food_id"], "portion_g": 100}]),
            catalogue)
        self.assertIsNone(out["estimated_nutrients"]["added_sugars_g"]["estimated_total"])
        self.assertFalse(out["estimated_nutrients"]["added_sugars_g"]["complete"])


if __name__ == "__main__":
    unittest.main()
