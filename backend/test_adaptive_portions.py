"""Synthetic solver checks, not dietary recommendations."""
from collections import Counter
from unittest import TestCase
from unittest.mock import patch

from carb_ranges import CarbRanges
from diabetes_carb_sugar import BASIS
from food_loader import MEALS, load_foods
from food_preferences import Preferences
from meal_planner import (build_weekly_plan, food_key, reference_choices,
                          _portion_options, _NoReferenceWeek)


def narrow():
    return CarbRanges(basis=BASIS, daily=(140, 200), meals=[
        dict(meal=slot, minimum=5, maximum=75, carb_basis=BASIS) for slot in MEALS
    ])


def generate(diet, limits, prefs=None):
    return build_weekly_plan(diet, "diabetes", None, None, seed=42,
                             mode="reference_menu", carb_ranges=limits, preferences=prefs)


class AdaptiveTests(TestCase):
    def test_narrow_week(self):
        foods = {f["food_id"]: f for f in load_foods()}
        plan = generate("nonveg", narrow())
        self.assertEqual(len(plan["days"]), 7)
        counts = Counter()
        adjusted = 0
        for day in plan["days"]:
            totals = Counter()
            self.assertEqual([m["meal"] for m in day["meals"]], list(MEALS))
            for m in day["meals"]:
                f = foods[m["food_id"]]
                counts[food_key(f)] += 1
                self.assertEqual(f["diet_type"], "nonveg")
                self.assertEqual(m["catalogue_serving_g"], f["serving_size_g"])
                scale = m["portion_scale"]
                self.assertIn(scale, (0.75, 1, 1.25))
                adjusted += scale != 1
                grams = m["reference_serving_g"]
                self.assertEqual(grams, round(f["serving_size_g"] * scale, 2))
                for k in ("carbs", "calories", "fibre", "sodium_mg", "protein", "fats",
                          "added_sugars_g", "total_sugars_g", "saturated_fat_g"):
                    v = f[k + "_per_100g"] * grams / 100
                    totals[k] += v
                    self.assertAlmostEqual(v, m["nutrition"][k], delta=0.050001)
                self.assertTrue(5 <= m["nutrition"]["carbs"] <= 75)
            self.assertTrue(140 <= totals["carbs"] <= 200)
            self.assertLess(totals["sodium_mg"], 2000)
            self.assertGreaterEqual(totals["fibre"], 0.014 * totals["calories"])
        self.assertLessEqual(max(counts.values()), 3)
        self.assertEqual(plan["scaled_meals"], adjusted)
        self.assertGreater(adjusted, 0)

    def test_fixed_first(self):
        with patch("meal_planner._portion_options", side_effect=AssertionError):
            self.assertEqual(generate("veg", narrow())["scaled_meals"], 0)

    def test_timeout_does_not_retry(self):
        with patch("meal_planner._solve_reference", side_effect=ValueError("timeout")) as solve:
            with self.assertRaisesRegex(ValueError, "timeout"):
                reference_choices([{}], "veg", set(), None, narrow())
            self.assertEqual(solve.call_count, 1)

    def test_no_bounds_no_expansion(self):
        with patch("meal_planner._solve_reference", side_effect=_NoReferenceWeek()) as solve:
            with self.assertRaises(_NoReferenceWeek):
                reference_choices([{}], "veg", set(), None)
            self.assertEqual(solve.call_count, 1)

    def test_reconsider_after_scaling(self):
        f = dict(food_category="lunch", serving_size_g=100, carbs_per_100g=80,
                 carb_basis="Available carbohydrate estimate")
        self.assertEqual([v["serving_size_g"] for v in _portion_options([f])
                          if narrow().accepts(v)], [75])
        self.assertEqual(f["serving_size_g"], 100)
        self.assertTrue(all(v["serving_size_g"] <= 1000
                            for v in _portion_options([dict(f, serving_size_g=900)])))

    def test_exclusions_survive_retry(self):
        from meal_planner import _solve_reference
        prefs = Preferences(allergies=["prawn"], excluded=["chicken majestic"], preferred=[])
        with patch("meal_planner._solve_reference", wraps=_solve_reference) as solve:
            plan = generate("nonveg", narrow(), prefs)
            self.assertEqual(solve.call_count, 2)
        for day in plan["days"]:
            for meal in day["meals"]:
                self.assertNotIn("prawn", meal["ingredients"].lower())
                self.assertNotEqual(meal["food_id"], "NV061")
