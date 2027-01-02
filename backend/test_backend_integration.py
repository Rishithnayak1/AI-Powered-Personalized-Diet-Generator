import unittest
from unittest.mock import patch

from constraint_readiness import constraint_readiness
from nutrition_assessment import estimate, require_nonclinical
from personalized_plan_routes import UserProfile, calculate_nutrition, build_personalized_response
from meal_planner import build_weekly_plan
from meal_revision import revise
from fastapi import HTTPException


FIXTURE = dict(age=30, sex="male", height_cm=175, weight_kg=75,
               activity_level="medium", goal="weight_loss",
               diet_type="veg", condition="healthy")


class BackendIntegrationTests(unittest.TestCase):
    def test_assessment_and_plan_share_policy(self):
        p = UserProfile(**FIXTURE)
        a = estimate(age=p.age, sex=p.sex, height_cm=p.height_cm, weight_kg=p.weight_kg,
                     activity=p.activity_level, goal=p.goal, condition=p.condition)
        b = calculate_nutrition(p)
        for field, key in (("dailyCalories", "target_calories"),
                           ("proteinGrams", "target_protein"),
                           ("carbsGrams", "target_carbs"), ("fatsGrams", "target_fats")):
            self.assertEqual(a[field], b[key])
        self.assertEqual(a["policy_version"], b["policy_version"])

    def test_clinical_gate_all_paths(self):
        for condition in ("diabetes",):
            p = UserProfile(**dict(FIXTURE, condition=condition))
            with patch("personalized_plan_routes.build_weekly_plan") as generate:
                with self.assertRaises(HTTPException) as failure:
                    build_personalized_response(p)
                self.assertEqual(failure.exception.status_code, 422)
                generate.assert_not_called()
            with self.assertRaises(ValueError):
                build_weekly_plan(condition=condition)
            with self.assertRaises(ValueError):
                revise({"condition": condition})

        def test_pcos_prevents_healthy_fallback(self):
            p = UserProfile(
            **dict(FIXTURE, sex="female", condition="pcos")
        )

        with self.assertRaises(HTTPException) as failure:
            build_personalized_response(p)

        self.assertEqual(failure.exception.status_code, 422)

    def test_pcos_individualized_weekly_generation(self):
        from review_week import (
            ReviewRanges,
            PcosLimits,
            review_week,
        )

        # Synthetic software-testing ranges only.
        ranges = ReviewRanges(
            calories=(1, 9999),
            protein=(1, 9999),
            carbs=(1, 9999),
            fats=(1, 9999),
        )

        limits = PcosLimits()

        for diet in ("veg", "nonveg", "omnivore"):
            with self.subTest(diet=diet):
                plan = review_week(
                    ranges,
                    diet,
                    None,
                    pcos=limits,
                )

                self.assertEqual(plan["condition"], "pcos")
                self.assertEqual(len(plan["days"]), 7)

                for day in plan["days"]:
                    self.assertEqual(len(day["meals"]), 4)

    def test_age_and_underweight_review(self):
        for changes in ({"age": 17}, {"age": 18}, {"weight_kg": 45}):
            with self.assertRaises(ValueError):
                calculate_nutrition(UserProfile(**dict(FIXTURE, **changes)))

    def test_actual_catalogue_coverage_not_clinical_pass(self):
        report = constraint_readiness("diabetes")
        import csv
        from catalogue import ROOT, ADDITIONS
        additions = ROOT / ADDITIONS
        extra = []
        if additions.exists():
            with additions.open(encoding="utf-8-sig", newline="") as stream:
                extra = list(csv.DictReader(stream))
        count = 270 + len(extra)
        known = 270 + sum(bool(row["added_sugars_g_per_100g"].strip()) for row in extra)
        self.assertEqual(report["catalogue_count"], count)
        self.assertEqual(report["coverage"]["added_sugars_g_per_100g"], {"present": known, "missing": count - known})
        self.assertEqual(report["coverage"]["free_sugars_g_per_100g"], {"present": 0, "missing": count})
        self.assertEqual(report["coverage"]["trans_fat_g_per_100g"]["missing"], count)
        self.assertEqual(report["status"], "clinical_review_required")
        self.assertIs(report["production_enabled"], False)

    def test_healthy_planner_remains_operational(self):
        data = build_personalized_response(UserProfile(**FIXTURE))
        self.assertEqual(len(data["plan"]["days"]), 7)
        self.assertEqual(data["plan"]["summary"]["total_meals"], 28)
        self.assertEqual(data["assessment"]["target_calories"], data["plan"]["target_calories"])


if __name__ == "__main__":
    unittest.main()
