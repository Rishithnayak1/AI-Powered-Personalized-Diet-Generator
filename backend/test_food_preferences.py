import random
import unittest
from food_preferences import Preferences, compatible, select_foods
from meal_planner import build_weekly_plan
from meal_revision import revise


class PreferenceTests(unittest.TestCase):
    def setUp(self):
        self.p = Preferences(allergies=[" Peanut ", "peanut"], excluded=["mushroom"],
                             preferred=["paneer", "peanut"])

    def test_side_dish_alias_and_priority(self):
        rows = [dict(food_id=i, food_item="Dosa", ingredients=text)
                for i, text in enumerate(["chutney: groundnuts", "peanut", "mushrooms",
                                         "paneer", "", "rice"])]
        allowed, favorites = select_foods(rows, self.p)
        self.assertEqual([x["food_id"] for x in allowed], [3, 5])
        self.assertEqual(favorites, {3})

    def test_regeneration(self):
        for diet in ("veg", "nonveg", "omnivore"):
            plan = build_weekly_plan(diet, target_protein=75, preferences=self.p)
            self.assertTrue(compatible(plan, self.p))
            for scope in ((0, "breakfast"), (0,), ()):
                updated = revise(plan, *scope, preferences=self.p, rng=random.Random(42))
                self.assertTrue(compatible(updated, self.p))
                self.assertNotEqual(plan, updated)

    def test_no_fallback(self):
        from unittest.mock import patch
        food = dict(food_item="Chutney", ingredients="peanuts", food_id="1")
        with patch("meal_planner.filter_foods", return_value={"eligible_foods": [food]}):
            with self.assertRaisesRegex(ValueError, "No eligible"):
                build_weekly_plan("veg", target_protein=75, preferences=self.p)
