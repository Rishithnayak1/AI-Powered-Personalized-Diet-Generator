"""Regression coverage for a synthetic, high-expenditure reference profile."""
import unittest
from collections import Counter
from pcos_reference import generate_pcos_reference


class DiversityTests(unittest.TestCase):
    def test_nonveg_reference_week(self):
        profile = dict(age=24, heightCm=172, weightKg=68, sex="female",
                       activityLevel="intense", fitnessGoal="muscle_gain_weight_gain")
        plan = generate_pcos_reference(profile, "nonveg", None)
        self.assertEqual(len(plan["days"]), 7)
        counts = Counter()
        for day in plan["days"]:
            self.assertEqual(len(day["meals"]), 4)
            counts.update(m["food_id"].split("+")[0] for m in day["meals"])
            t = day["selected_meal_totals"]
            lo, hi = plan["energy_range_kcal"]
            self.assertTrue(lo <= t["calories"] <= hi)
            self.assertLess(t["sodium_mg"], 2000)
            self.assertGreaterEqual(t["fibre"], 25)
        self.assertLessEqual(max(counts.values()), 3)

    def test_scope_guard(self):
        profile = dict(age=48, heightCm=158, weightKg=58, sex="female",
                       activityLevel="basic", fitnessGoal="weight_gain")
        with self.assertRaisesRegex(ValueError, "outside the supported reference"):
            generate_pcos_reference(profile, "nonveg", None)
