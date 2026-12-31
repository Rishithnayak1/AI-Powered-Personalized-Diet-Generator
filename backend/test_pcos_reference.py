
import unittest
from pcos_reference import generate_pcos_reference
from review_week import ReviewRanges, PcosLimits, review_week

FIXTURE=dict(age=35,sex="female",heightCm=160,weightKg=60,
             activityLevel="basic",fitnessGoal="weight_loss")

class PcosReferenceTests(unittest.TestCase):
    def test_catalogue_reference(self):
        for diet in ("veg","omnivore"):
            with self.subTest(diet=diet):
                p=generate_pcos_reference(FIXTURE,diet,None)
                self.assertEqual(p["summary"]["total_meals"],28)
                self.assertLessEqual(p["summary"]["maximum_food_repetitions"],3)
                self.assertFalse(p["energy_context"]["is_intake_target"])
                energy=p["energy_context"]["expenditure_kcal_estimate"]
                for day in p["days"]:
                    t=day["selected_meal_totals"]
                    self.assertGreaterEqual(t["calories"],energy)
                    self.assertLess(t["sodium_mg"],2000)
                    self.assertGreaterEqual(t["fibre"],25)
                    self.assertLessEqual(900*t["saturated_fat_g"]/t["calories"],10)
                    for k,f,lo,hi in (("carbs",4,45,75),("protein",4,10,35),("fats",9,15,30)):
                        self.assertTrue(lo<=100*f*t[k]/t["calories"]<=hi)

    def test_underweight_and_adolescent_gate(self):
        for fields in ({"age":18},{"weightKg":40}):
            with self.assertRaises(ValueError):
                generate_pcos_reference(dict(FIXTURE,**fields),"veg",None)

    def test_manual_path_remains_available(self):
        r=ReviewRanges(**{k:(1,9999) for k in ("calories","carbs","protein","fats")})
        p=review_week(r,"nonveg",None,pcos=PcosLimits())
        self.assertEqual(p["summary"]["total_meals"],28)

if __name__=="__main__": unittest.main()
