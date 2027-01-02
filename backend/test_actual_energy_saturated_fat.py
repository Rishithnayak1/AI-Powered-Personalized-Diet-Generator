"""Synthetic regression tests for the general-mode estimated saturated-fat bound.
These inputs are engineering fixtures, not nutritional advice."""
from collections import Counter
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch
from daily_limits import solve, verify
from meal_planner import MEALS, food_key


def fixture(slot, label, saturated, energy=400):
    return dict(food_id=f"{slot}-{label}", food_item=f"{slot} {label}",
                food_category=slot, diet_type="veg", ingredients="synthetic",
                preparation_method="synthetic", serving_size_g=100,
                calories_per_100g=energy, protein_per_100g=22,
                carbs_per_100g=55, fats_per_100g=12, fibre_per_100g=7,
                sodium_mg_per_100g=100, saturated_fat_g_per_100g=saturated,
                added_sugars_g_per_100g=0)


def entry_for(foods):
    return dict(day="Monday", meals=[dict(f, meal=f["food_category"],
                                          portion_g=100) for f in foods])


class ActualEnergySaturatedFatTests(TestCase):
    def test_target_pass_actual_fail(self):
        foods = [fixture(slot, "higher", 5) for slot in MEALS]
        self.assertRaisesRegex(ValueError, "Daily limits violated", verify,
                               entry_for(foods)["meals"],
                               {f["food_id"]: f for f in foods}, 2000)

    def test_exact_actual_energy_boundary_is_inclusive(self):
        foods = [fixture(slot, "boundary", 4, energy=360) for slot in MEALS]
        verify(entry_for(foods)["meals"], {f["food_id"]: f for f in foods}, 1800)

    def test_target_cap_remains_enforced(self):
        foods = [fixture(slot, "target-fail", 5, energy=500) for slot in MEALS]
        self.assertRaisesRegex(ValueError, "Daily limits violated", verify,
                               entry_for(foods)["meals"],
                               {f["food_id"]: f for f in foods}, 1600)

    def test_optimizer_selects_valid_alternatives(self):
        high = [fixture(slot, "higher", 5) for slot in MEALS]
        low = [fixture(slot, "lower", 3) for slot in MEALS]
        catalog = high + low
        entry = entry_for(high)
        count = Counter(map(food_key, entry["meals"]))
        with patch("meal_planner.PORTIONS", {slot: (100, 100) for slot in MEALS}):
            solve(entry, catalog, count, {f["food_id"] for f in high},
                  2000, (450, 80), None, None)
        chosen = entry["meals"]
        self.assertGreaterEqual(sum(m["food_id"].endswith("-lower") for m in chosen), 2)
        verify(chosen, {f["food_id"]: f for f in catalog}, 2000)
        self.assertLessEqual(sum({f["food_id"]: f for f in catalog}[m["food_id"]]["saturated_fat_g_per_100g"] * 9
                                 for m in chosen), .10 * 1600 + 1e-8)

    def test_no_silent_relaxation(self):
        high = [fixture(slot, "higher", 5) for slot in MEALS]
        entry = entry_for(high)
        count = Counter(map(food_key, entry["meals"]))
        old_entry, old_count = deepcopy(entry), count.copy()
        with patch("meal_planner.PORTIONS", {slot: (100, 100) for slot in MEALS}):
            with self.assertRaisesRegex(ValueError, "No matching portions"):
                solve(entry, high, count, set(), 2000, (450, 80), None, None)
        self.assertEqual(entry, old_entry)
        self.assertEqual(count, old_count)
