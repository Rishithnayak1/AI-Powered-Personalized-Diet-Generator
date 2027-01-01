"""Synthetic software fixtures only."""
import unittest
from unittest.mock import patch
from pcos_reference import generate_pcos_reference
from personalized_plan_routes import UserProfile, generate_personalized_plan
from fastapi import HTTPException

PROFILE = dict(age=25, sex="female", heightCm=165, weightKg=65,
               activityLevel="medium", fitnessGoal="weight_loss")


class PcosEnergyTests(unittest.TestCase):
    def test_reference_unchanged(self):
        p = generate_pcos_reference(PROFILE, "veg", None)
        self.assertEqual(p["reference_scope"], "general_adult_maintenance_reference")
        self.assertIsNone(p["goal_review"]["direction_matches"])

    def test_invalid_bounds(self):
        for limits in [(2000, 1800), (0, 1800), (2300, 2600), (1500, float("nan"))]:
            with self.assertRaises(ValueError):
                generate_pcos_reference(PROFILE, "veg", None, limits)
        with self.assertRaises(ValueError):
            generate_pcos_reference(dict(PROFILE, fitnessGoal="weight_gain"), "veg", None, (1700,1900))

    def test_mode_guard(self):
        profile = UserProfile(age=25, sex="female", height_cm=165, weight_kg=65,
                              activity_level="medium", goal="weight_loss", diet_type="veg",
                              condition="healthy", pcos_energy_range=(1700, 2100))
        with patch("personalized_plan_routes.read_preferences", return_value=(None, 0)):
            with self.assertRaises(HTTPException) as exc:
                generate_personalized_plan(profile, user={"id":1})
            self.assertEqual(exc.exception.status_code, 422)

    def test_goals(self):
        for diet in ("veg","nonveg","omnivore"):
            for goal, bounds in (("weight_loss",(1700,2100)), ("weight_gain",(2200,2550))):
                with self.subTest(diet=diet, goal=goal):
                    p=generate_pcos_reference(dict(PROFILE,fitnessGoal=goal),diet,None,bounds)
                    self.assertEqual(len(p["days"]),7)
                    self.assertTrue(p["goal_review"]["direction_matches"])
                    self.assertEqual(p["energy_range_kcal"],list(bounds))
                    self.assertLessEqual(p["summary"]["maximum_food_repetitions"],3)
                    for day in p["days"]:
                        t=day["selected_meal_totals"]
                        e=t["calories"]
                        self.assertTrue(bounds[0]<=e<=bounds[1])
                        self.assertTrue(t["sodium_mg"]<2000 and t["fibre"]>=25)
                        for k,f,lo,hi in (("carbs",4,45,75),("protein",4,10,35),
                                          ("fats",9,15,30),("saturated_fat_g",9,0,10)):
                            self.assertTrue(lo<=100*f*t[k]/e<=hi)
