"""Tests for fallback search using synthetic constraints and catalogue records."""
from collections import Counter
from unittest import TestCase
from unittest.mock import patch
from daily_limits import solve, verify
from food_loader import load_foods, MEALS
from general_portions import variants, resolve, options, note
from meal_planner import food_key
from nutrition_constraints import audit_day


class GeneralPortionsTests(TestCase):
    def setUp(self):
        self.catalogue = load_foods()
        self.plate = next(f for f in self.catalogue
                          if any(v["staple_code"] == "C037" for v in variants(f)))

    def test_existing_ingredient_and_identity(self):
        f = self.plate
        v = resolve(f, {"staple_code":"C037"})
        self.assertEqual(food_key(f), food_key(v))
        self.assertEqual(f["food_id"], v["food_id"])
        self.assertNotIn("staple_code", f)
        self.assertAlmostEqual(v["serving_size_g"], f["serving_size_g"] + 195.5)
        self.assertAlmostEqual(v["calories_per_100g"] * v["serving_size_g"] / 100,
                               f["calories_per_100g"] * f["serving_size_g"] / 100 + 231.63240919)
        with self.assertRaises(ValueError):
            resolve(dict(f, ingredients="rice"), {"staple_code":"C037"})

    def test_missing_is_not_zero(self):
        f = dict(self.plate, sodium_mg_per_100g=None)
        self.assertIsNone(resolve(f, {"staple_code":"C037"})["sodium_mg_per_100g"])

    def test_fixed_slot_and_advisory(self):
        meal = dict(food_id=self.plate["food_id"], staple_code="C037", portion_g=350)
        (v, grams), = options(self.plate, meal, False)
        self.assertEqual(grams, 350)
        self.assertIn("Steamed rice", note(v, grams))
        audit = audit_day({"meals":[meal]}, "healthy", [self.plate])
        self.assertAlmostEqual(audit["planned_energy_kcal"], v["calories_per_100g"] * 3.5)

    def test_bounded_retry(self):
        # Only four recipes, with no new staple possible. The recorded grid
        # cannot reach 2,400 kcal. Enlarging the permitted portions can.
        foods = [dict(food_id=slot,food_item=slot,food_category=slot,diet_type="veg",
                      ingredients="test",preparation_method="test",serving_size_g=400,
                      calories_per_100g=120, protein_per_100g=5,carbs_per_100g=19,
                      fibre_per_100g=2,fats_per_100g=2.5,saturated_fat_g_per_100g=0.5,
                      sodium_mg_per_100g=50,added_sugars_g_per_100g=0) for slot in MEALS]
        entry = dict(day="Monday", meals=[dict(f, meal=f["food_category"]) for f in foods])
        counts = Counter(map(food_key, entry["meals"]))
        solve(entry, foods, counts, set(), 2400, (0, 80), None, None,
              dict(calories=2400, protein=100, carbs=380, fats=50))
        self.assertEqual(entry["totals"]["calories"], 2400)
        verify(entry["meals"], {f["food_id"]:f for f in foods}, 2400)
        self.assertEqual(max(counts.values()), 1)

    def test_timeout_not_relabelled_infeasible(self):
        from types import SimpleNamespace
        with patch("scipy.optimize.milp", return_value=SimpleNamespace(x=None,status=1)) as solver:
            old = [dict(next(f for f in self.catalogue if f["food_category"]==s
                             and f["diet_type"]=="veg"),meal=s) for s in MEALS]
            with self.assertRaisesRegex(ValueError, "timed out"):
                solve(dict(day="Monday", meals=old), self.catalogue, Counter(map(food_key,old)),
                      set(), 2000, (100, 70), None, None,
                      dict(calories=2000, protein=80, carbs=270, fats=60))
            self.assertEqual(solver.call_count, 4)
