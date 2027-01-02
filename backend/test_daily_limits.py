import unittest
from daily_limits import targets, verify, vector


class DailyLimitsTest(unittest.TestCase):
    def test_scaling(self):
        self.assertEqual(targets(2000)["added_sugars_g_lt"], 25)
        self.assertEqual(targets(1600)["sodium_mg_lt"], 2000)
        self.assertAlmostEqual(targets(1800)["saturated_fat_g_lte"], 20)
        self.assertAlmostEqual(targets(1800)["fat_g_min"], 30)
        self.assertAlmostEqual(targets(1800)["fat_g_lte"], 60)

    def test_boundaries(self):
        food = dict(calories_per_100g=2000, sodium_mg_per_100g=1999,
                    saturated_fat_g_per_100g=15, fats_per_100g=50,
                    fibre_per_100g=25, added_sugars_g_per_100g=24)
        items = [dict(food_id="x", portion_g=100)]
        verify(items, {"x": food}, 2000)
        # Inclusive fat boundaries must pass; sodium and added sugar remain strict.
        for field, value in (("saturated_fat_g", 200/9), ("fats", 300/9),
                             ("fats", 600/9)):
            with self.subTest(inclusive_field=field, value=value):
                verify(items, {"x": {**food, field+"_per_100g": value}}, 2000)
        for field, value in (("sodium_mg", 2000), ("sodium_mg", None),
                             ("saturated_fat_g", 200/9 + .01), ("fibre", 24.99),
                             ("added_sugars_g", 25), ("added_sugars_g", None),
                             ("fats", 600/9 + .01), ("fats", 300/9 - .01),
                             ("calories", 1800)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify(items, {"x": {**food, field+"_per_100g": value}}, 2000)
        self.assertIsNone(vector(dict(food, added_sugar_proxy=True), 100))

    def test_total_fat_target_and_actual_energy_are_independent(self):
        # Synthetic arithmetic fixtures, not recommended food compositions.
        food = dict(sodium_mg_per_100g=1000, saturated_fat_g_per_100g=15,
                    fibre_per_100g=25, added_sugars_g_per_100g=20)
        items = [dict(food_id="x", portion_g=100)]
        for energy, fats, expected in (
            (1900, 1900*.30/9, True),  # actual-energy upper equality
            (2100, 2100*.15/9, True),  # actual-energy lower equality
            (1900, 65, False),        # actual ceiling fails, target passes
            (2100, 34, False),        # actual floor fails, target passes
            (2100, 68, False),        # target ceiling fails, actual passes
            (1900, 32, False),        # target floor fails, actual passes
        ):
            with self.subTest(energy=energy, fats=fats):
                row = dict(food, calories_per_100g=energy, fats_per_100g=fats)
                if expected:
                    verify(items, {"x": row}, 2000)
                else:
                    with self.assertRaises(ValueError):
                        verify(items, {"x": row}, 2000)

    def test_week(self):
        from meal_planner import build_weekly_plan
        p = build_weekly_plan("veg", target_calories=1600, target_protein=50)
        from food_loader import load_foods
        index = {f["food_id"]: f for f in load_foods()}
        for day in p["days"]:
            verify(day["meals"], index, 1600)
        for d in p["nutrition_audit"]["days"]:
            n = d["estimated_nutrients"]
            self.assertLess(n["sodium_mg"]["estimated_total"], 2000)
            self.assertGreaterEqual(n["fibre"]["estimated_total"], 25)
            self.assertFalse(n["free_sugars_g"]["complete"])
