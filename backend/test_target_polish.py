from collections import Counter
from unittest import TestCase

from daily_limits import solve, verify
from food_loader import MEALS
from meal_planner import food_key, nutrients_for_portion
from target_polish import refine_week, values


class TargetPolishTests(TestCase):
    def setUp(self):
        self.targets = dict(calories=2000, protein=100, carbs=300, fats=50)
        self.foods = [
            dict(food_id=slot, food_item=slot, food_category=slot,
                 diet_type="veg", ingredients="fixture", preparation_method="fixture",
                 serving_size_g=400, calories_per_100g=200, protein_per_100g=10,
                 carbs_per_100g=30, fibre_per_100g=4, fats_per_100g=5,
                 saturated_fat_g_per_100g=0.5, sodium_mg_per_100g=50,
                 added_sugars_g_per_100g=0)
            for slot in MEALS
        ]
        self.day = dict(day="Monday", meals=[
            dict(f, meal=f["food_category"], portion_g=200,
                 nutrition=nutrients_for_portion(f, 200)) for f in self.foods
        ])

    def test_closer_to_all_four_targets(self):
        refine_week([self.day], self.foods, set(), self.targets)
        for name, target in self.targets.items():
            self.assertAlmostEqual(self.day["totals"][name], target)
        verify(self.day["meals"], {f["food_id"]:f for f in self.foods}, 2000)

    def test_bad_data(self):
        for key in ("protein", "carbs", "sodium_mg"):
            self.assertIsNone(values(dict(self.foods[0], **{key+"_per_100g":None}), 100))

    def test_no_fourth_use_during_expansion(self):
        counts = Counter(map(food_key, self.day["meals"]))
        counts[food_key(self.foods[0])] = 4
        with self.assertRaises(ValueError):
            solve(self.day, self.foods, counts, set(), 2000, (200,80), None,
                  None, self.targets, expanded=True)

    def test_keeps_favourite_and_diet(self):
        extra = [dict(self.foods[0],food_id="other",food_item="other"),
                 dict(self.foods[1],food_id="wrong",food_item="wrong",diet_type="nonveg")]
        refine_week([self.day], self.foods+extra, {MEALS[0]}, self.targets)
        self.assertEqual(self.day["meals"][0]["food_id"], MEALS[0])
        self.assertTrue(all(m["diet_type"]=="veg" for m in self.day["meals"]))

    def test_recovery_preserves_in_band_day(self):
        import copy
        self.day["totals"] = {"calories":1600}
        before = copy.deepcopy(self.day)
        refine_week([self.day], self.foods, set(), dict(self.targets, calories=1700),
                    recovery_only=True)
        self.assertEqual(self.day, before)

    def test_actual_energy_saturated_fat_rejects_optional_candidate(self):
        # Synthetic solver values. Bad lunch improves the objective and
        # satisfies the target-energy cap, but not actual-energy saturated fat.
        from collections import defaultdict
        from meal_planner import totals_for
        from target_polish import _search
        import numpy as np
        foods = [dict(f, serving_size_g=100, calories_per_100g=400,
                     protein_per_100g=20, carbs_per_100g=60, fats_per_100g=10,
                     fibre_per_100g=7, saturated_fat_g_per_100g=4)
                 for f in self.foods]
        old = [dict(f, meal=f["food_category"], portion_g=100,
                    nutrition=nutrients_for_portion(f, 100)) for f in foods]
        bad = dict(foods[1], food_id="bad", food_item="bad",
                   calories_per_100g=600, protein_per_100g=30,
                   carbs_per_100g=90, fats_per_100g=15,
                   saturated_fat_g_per_100g=9)
        good = dict(foods[1], food_id="good", food_item="good",
                    calories_per_100g=500, protein_per_100g=25,
                    carbs_per_100g=75, fats_per_100g=12.5,
                    saturated_fat_g_per_100g=4)
        index = {f["food_id"]: f for f in foods + [bad, good]}
        choices = defaultdict(list)
        for f in (foods[0], bad, good):
            choices[f["food_category"], "veg"].append((f,100,food_key(f),values(f,100)))
        day = dict(day="Monday", meals=old, totals=totals_for(old))
        counts = Counter(map(food_key, old))
        verify(old, index, 2000)
        invalid = old.copy()
        invalid[1] = dict(old[1], food_id="bad")
        with self.assertRaisesRegex(ValueError, "Daily limits violated"):
            verify(invalid, index, 2000)
        _search([day], index, choices, counts, set(), 2000,
                np.array([100,300,50]), False)
        self.assertEqual(day["meals"][1]["food_id"], "good")
        self.assertEqual(counts, Counter(map(food_key,day["meals"])))
        verify(day["meals"], index, 2000)

    def test_rejected_optional_trial_leaves_verified_day_intact(self):
        from copy import deepcopy
        from meal_planner import totals_for
        from unittest.mock import patch
        self.day["totals"] = totals_for(self.day["meals"])
        before = deepcopy(self.day)
        held = [m["portion_g"] for m in before["meals"]]
        def reject_trial(items, index, kcal):
            if [m["portion_g"] for m in items] != held:
                raise ValueError("Synthetic rejected trial")
            return verify(items, index, kcal)
        with patch("target_polish.verify", side_effect=reject_trial):
            refine_week([self.day], self.foods, set(), self.targets)
        self.assertEqual(self.day, before)
        verify(self.day["meals"], {f["food_id"]: f for f in self.foods}, 2000)

    def test_joint_recovery(self):
        from meal_planner import totals_for
        self.day["totals"] = totals_for(self.day["meals"])
        # The only eligible breakfast and lunch are distinct alternatives.
        pool = [dict(f, food_id="alt"+f["food_id"], food_item="alt "+f["food_item"])
                if i < 2 else f for i, f in enumerate(self.foods)]
        from target_polish import _search
        from collections import defaultdict
        import numpy as np
        choices = defaultdict(list)
        for f, g in zip(pool[:2], (250,350)):
            choices[f["food_category"], "veg"].append((f,g,food_key(f),values(f,g)))
        counts = Counter(map(food_key,self.day["meals"]))
        index = {f["food_id"]:f for f in self.foods+pool}
        _search([self.day], index, choices, counts, set(), 2000,
                np.array([100,300,50]), True)
        self.assertEqual(self.day["totals"]["calories"], 2000)
        self.assertEqual(counts, Counter(map(food_key,self.day["meals"])))
        verify(self.day["meals"], index, 2000)
