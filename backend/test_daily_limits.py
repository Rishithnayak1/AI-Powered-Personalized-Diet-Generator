import unittest
from daily_limits import targets, verify, vector


class DailyLimitsTest(unittest.TestCase):
    def test_scaling(self):
        self.assertEqual(targets(2000)["added_sugars_g_lt"], 25)
        self.assertEqual(targets(1600)["sodium_mg_lt"], 2000)
        self.assertAlmostEqual(targets(1800)["saturated_fat_g_lt"], 14)

    def test_boundaries(self):
        food = dict(calories_per_100g=2000, sodium_mg_per_100g=1999,
                    saturated_fat_g_per_100g=15, fats_per_100g=50,
                    fibre_per_100g=25, added_sugars_g_per_100g=24)
        items = [dict(food_id="x", portion_g=100)]
        verify(items, {"x": food}, 2000)
        for field, value in (("sodium_mg", 2000), ("sodium_mg", None),
                             ("saturated_fat_g", 140/9), ("fibre", 24.99),
                             ("added_sugars_g", 25), ("fats", 600/9), ("fats", 33),
                             ("calories", 1800)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify(items, {"x": {**food, field+"_per_100g": value}}, 2000)
        self.assertIsNone(vector(dict(food, added_sugar_proxy=True), 100))

    def test_week(self):
        from meal_planner import build_weekly_plan
        p = build_weekly_plan("veg", target_calories=1600, target_protein=50)
        for d in p["nutrition_audit"]["days"]:
            n = d["estimated_nutrients"]
            self.assertLess(n["sodium_mg"]["estimated_total"], 2000)
            self.assertGreaterEqual(n["fibre"]["estimated_total"], 25)
            self.assertFalse(n["free_sugars_g"]["complete"])
