"""Synthetic inputs for exercising the solver, not intake recommendations."""
from unittest import TestCase
from pydantic import ValidationError
from carb_ranges import CarbRanges
from diabetes_carb_sugar import BASIS
import test_condition_planning as helpers
from test_condition_planning import bounds
from review_week import ReviewRanges
from food_loader import load_foods


class DailyRangeTests(TestCase):
    def test_validation(self):
        for value in [(0, 90), (4, 2), (8, float("inf"))]:
            with self.assertRaises(ValidationError):
                CarbRanges(basis=BASIS, daily_protein_g=value)
        CarbRanges(basis=BASIS, daily_kcal=(1100, 2300))
        CarbRanges(basis=BASIS, daily_protein_g=(40, 140))

    def test_merge(self):
        review = ReviewRanges(calories=(1200, 2200), protein=(60, 100),
                              carbs=(100, 230), fats=(20, 100))
        c = CarbRanges(**bounds(), daily_kcal=(1350, 2400), daily_protein_g=(40, 85))
        merged = c.merge_review(review)
        self.assertEqual(merged.calories, (1350, 2200))
        self.assertEqual(merged.protein, (60, 85))
        with self.assertRaises(ValueError):
            CarbRanges(basis=BASIS, daily_kcal=(2300, 2400)).merge_review(review)

    def test_infeasible(self):
        from fastapi import HTTPException
        with self.assertRaises(HTTPException) as err:
            helpers.ConditionPlanning().request("vegetarian", "diabetes", "reference_menu",
                                        dict(basis=BASIS, daily_protein_g=(5000, 6000)))
        self.assertEqual(err.exception.status_code, 422)

    def test_weeks_with_all_ranges(self):
        foods = {f["food_id"]: f for f in load_foods()}
        request = dict(bounds(), daily_kcal=(1500, 2100), daily_protein_g=(60, 125))
        for diet in ("vegetarian", "non_vegetarian", "omnivore"):
            with self.subTest(diet=diet):
                plan = helpers.ConditionPlanning().request(diet, "diabetes", "reference_menu", request)
                self.assertEqual(len(plan["days"]), 7)
                for day in plan["days"]:
                    totals = day["selected_meal_totals"]
                    for k, lo, hi in [("calories",1500,2100), ("protein",60,125), ("carbs",100,240)]:
                        value = sum(foods[m["food_id"]][k+"_per_100g"] *
                                    m["reference_serving_g"]/100 for m in day["meals"])
                        self.assertTrue(lo <= value <= hi)
                        self.assertAlmostEqual(value, totals[k])
                    self.assertLess(totals["sodium_mg"], 2000)
                    self.assertGreaterEqual(totals["fibre"], .014 * totals["calories"])
                    self.assertTrue(all(2 <= m["nutrition"]["carbs"] <= 90 for m in day["meals"]))
