from unittest import TestCase
from unittest.mock import patch
from meal_planner import build_weekly_plan
from personalized_plan_routes import UserProfile, build_personalized_response, calculate_nutrition

class GeneralTargets(TestCase):
    def setUp(self):
        self.profile = UserProfile(age=25, sex="female", height_cm=165, weight_kg=65,
                                   goal="weight_loss", activity_level="medium",
                                   diet_type="nonveg", condition="healthy")

    def test_rounding(self):
        for goal in ("weight_loss", "weight_gain", "muscle_gain", "muscle_gain_fat_loss"):
            t = calculate_nutrition(self.profile.model_copy(update={"goal": goal}))
            energy = 4 * (t["target_carbs"] + t["target_protein"]) + 9 * t["target_fats"]
            self.assertLessEqual(abs(t["target_calories"] - energy), 2.00001)

    def test_forwarded(self):
        with patch("personalized_plan_routes.build_weekly_plan", return_value={}) as fn:
            result = build_personalized_response(self.profile)
        for key in ("target_calories", "target_protein", "target_carbs", "target_fats"):
            self.assertEqual(fn.call_args.kwargs[key], result["assessment"][key])

    def test_incomplete_and_invalid(self):
        for value in (None, -1, 0, float("nan"), True):
            with self.assertRaises(ValueError):
                build_weekly_plan(target_protein=78, target_carbs=value, target_fats=54)

    def test_reference_is_separate(self):
        with self.assertRaises(ValueError):
            build_weekly_plan(condition="diabetes", mode="reference_menu", target_protein=78,
                              target_carbs=287, target_fats=54)

    def test_equal_energy_alternatives(self):
        from collections import Counter
        from daily_limits import solve
        from meal_planner import MEALS, food_key
        foods = []
        for i, slot in enumerate(MEALS):
            for carbs, fat in [(60, 8), (51, 12)]:
                foods.append(dict(food_id=f"{slot}{carbs}", food_item=f"{slot} {carbs}",
                                  diet_type="veg", food_category=slot, ingredients="test",
                                  preparation_method="test", calories_per_100g=400,
                                  carbs_per_100g=carbs, protein_per_100g=22, fats_per_100g=fat,
                                  sodium_mg_per_100g=100, fibre_per_100g=7,
                                  saturated_fat_g_per_100g=1, added_sugars_g_per_100g=0))
        for carbs, fat in [(240, 32), (204, 48)]:
            entry = dict(day="Monday", meals=foods[::2])
            entry["meals"] = [dict(f, meal=f["food_category"]) for f in entry["meals"]]
            with patch("meal_planner.PORTIONS", {slot: (100, 100) for slot in MEALS}):
                solve(entry, foods, Counter(map(food_key, entry["meals"])), set(), 1600,
                      (1, 80), None, None, dict(calories=1600, protein=88, carbs=carbs, fats=fat))
            self.assertEqual(entry["totals"]["carbs"], carbs)
            self.assertEqual(entry["totals"]["fats"], fat)
