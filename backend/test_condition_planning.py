"""Synthetic software checks only. None of the test bounds are recommendations."""
import json
import unittest
from unittest.mock import MagicMock, patch

import numpy as np
from fastapi import HTTPException
from pydantic import ValidationError

import personalized_plan_routes as api
from carb_ranges import CarbRanges
from diabetes_carb_sugar import BASIS
from food_loader import MEALS, load_foods
from meal_planner import pcos_quality_cost


def bounds():
    return dict(basis=BASIS, daily=[100, 240], meals=[
        dict(meal=slot, carb_basis=BASIS, minimum=2, maximum=90) for slot in MEALS
    ])


class ConditionPlanning(unittest.TestCase):
    def request(self, diet, condition, mode, carbs=None):
        saved = dict(age=25, sex="female", heightCm=165, weightKg=65,
                     activityLevel="medium", fitnessGoal="weight_loss",
                     healthCondition=condition, dietPreference=diet)
        db = MagicMock()
        db.return_value.__enter__.return_value.execute.return_value.fetchone.return_value = {
            "profile_json": json.dumps(saved)}
        review = dict(calories=(800, 2600), carbs=(90, 260), protein=(20, 190), fats=(10, 130))
        profile = api.UserProfile(age=25, sex="female", height_cm=165, weight_kg=65,
                                  activity_level="medium", goal="weight_loss", diet_type=diet,
                                  condition=condition, carb_ranges=carbs, pcos_reference_confirmed=True,
                                  review_ranges=review if mode == "target_review" else None)
        with patch.object(api, "get_db", db), patch.object(api, "read_preferences", return_value=(None, 0)):
            return api.generate_personalized_plan(profile, user={"id": 1}, mode=mode)["plan"]

    def test_weeks(self):
        import csv
        from catalogue import ROOT, ADDITIONS
        extra = ROOT / ADDITIONS
        count = 270
        if extra.exists():
            with extra.open(encoding="utf-8-sig", newline="") as stream:
                count += len(list(csv.DictReader(stream)))
        self.assertEqual(len(load_foods()), count)
        for diet in ("vegetarian", "non_vegetarian", "omnivore"):
            for mode in ("reference_menu", "target_review", "pcos_reference"):
                with self.subTest(diet=diet, mode=mode):
                    pcos = mode == "pcos_reference"
                    plan = self.request(diet, "pcos" if pcos else "diabetes", mode,
                                        None if pcos else bounds())
                    self.assertEqual(len(plan["days"]), 7)
                    for day in plan["days"]:
                        totals = day["selected_meal_totals"]
                        self.assertEqual([m["meal"] for m in day["meals"]], list(MEALS))
                        self.assertLess(totals["sodium_mg"], 2000)
                        if pcos:
                            self.assertTrue(plan["quality_preferences"])
                            self.assertGreaterEqual(totals["fibre"], 25)
                            self.assertLessEqual(9 * totals["saturated_fat_g"], .1 * totals["calories"])
                        else:
                            self.assertGreaterEqual(totals["fibre"], .014 * totals["calories"])
                            values = [m["nutrition"]["carbs"] for m in day["meals"]]
                            self.assertTrue(all(2 <= v <= 90 for v in values))
                            self.assertTrue(100 <= sum(values) <= 240)
                            self.assertAlmostEqual(totals["carbs"], sum(values))

    def test_reject_bad_ranges(self):
        for change in (dict(daily=[120, 110]), dict(daily=[0, 7]), dict(basis="total"),
                       dict(meals=[bounds()["meals"][0]] * 2)):
            with self.assertRaises(ValidationError):
                CarbRanges(**(bounds() | change))
        with self.assertRaises(ValueError):
            CarbRanges(**bounds()).intersection((250, 300))

    def test_no_silent_fallback(self):
        for condition, mode in (("diabetes", "reference_menu"), ("pcos", "pcos_reference")):
            invalid = dict(basis=BASIS, meals=[dict(meal="breakfast", carb_basis=BASIS, minimum=9999)])
            with self.assertRaises(HTTPException) as caught:
                self.request("vegetarian", condition, mode, invalid)
            self.assertEqual(caught.exception.status_code, 422)

    def test_optional_ranges(self):
        plan = self.request("vegetarian", "diabetes", "reference_menu")
        self.assertIsNone(plan["carb_ranges"])
        plan = self.request("vegetarian", "pcos", "target_review")
        self.assertTrue(plan["quality_preferences"])

    def test_exact_bounds(self):
        food = dict(food_category="breakfast", serving_size_g=50, carbs_per_100g=20,
                    carb_basis="Available carbohydrate estimate")
        targets = CarbRanges(basis=BASIS, daily=(10,10), meals=[
            dict(meal="breakfast", carb_basis=BASIS, minimum=10, maximum=10)])
        self.assertEqual(targets.verify([food]), [10])
        self.assertFalse(targets.accepts(food | {"carb_basis": None}))
        self.assertFalse(targets.accepts(food | {"carbs_per_100g": 20.001}))

    def test_pcos_ranking(self):
        cost = pcos_quality_cost(np.array([0, 0, 0, 1, 0]), np.array([1, 2, 5, 2, 2]),
                                 np.array([0, 0, 0, 0, 1]))
        self.assertLess(cost[1], cost[0])
        self.assertEqual(cost[1], cost[2])
        self.assertLess(cost[1], cost[3])
        self.assertLess(cost[4], cost[1])
