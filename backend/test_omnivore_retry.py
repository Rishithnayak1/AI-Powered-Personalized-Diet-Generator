"""Small deterministic fixtures for daily diet allocation on retry."""
from collections import Counter
from unittest import TestCase

from daily_limits import solve, verify
from food_loader import MEALS
from meal_planner import food_key


class OmnivoreRetryTests(TestCase):
    def setUp(self):
        self.foods = []
        for i, slot in enumerate(MEALS):
            self.foods.append(dict(
                food_id=slot, food_item=slot, food_category=slot,
                diet_type="veg" if i % 2 else "nonveg",
                ingredients="fixture", preparation_method="fixture",
                serving_size_g=400, calories_per_100g=120,
                protein_per_100g=5, carbs_per_100g=19, fibre_per_100g=2,
                fats_per_100g=2.5, saturated_fat_g_per_100g=0.5,
                sodium_mg_per_100g=50, added_sugars_g_per_100g=0))
        self.old = [dict(f, meal=f["food_category"], portion_g=200,
                         diet_type="veg" if i < 2 else "nonveg",
                         food_id="old"+str(i), food_item="original"+str(i))
                    for i, f in enumerate(self.foods)]
        self.entry = dict(day="Monday", meals=self.old)
        self.counts = Counter(map(food_key, self.old))

    def retry(self):
        solve(self.entry, self.foods, self.counts, set(), 2400, (0, 80),
              None, None, dict(calories=2400, protein=100, carbs=380, fats=50),
              expanded=True)

    def test_can_move_slots(self):
        self.retry()
        chosen = self.entry["meals"]
        self.assertEqual(Counter(m["diet_type"] for m in chosen), {"veg":2, "nonveg":2})
        self.assertEqual(self.counts, Counter(map(food_key, chosen)))
        verify(chosen, {f["food_id"]:f for f in self.foods}, 2400)

    def test_cannot_accept_three_vegetarian(self):
        self.foods[0]["diet_type"] = "veg"
        before = self.counts.copy()
        with self.assertRaises(ValueError):
            self.retry()
        self.assertEqual(self.counts, before)
        self.assertIs(self.entry["meals"], self.old)

    def test_vegetarian_plan_stays_vegetarian(self):
        for meal in self.old:
            meal["diet_type"] = "veg"
        with self.assertRaises(ValueError):
            self.retry()
