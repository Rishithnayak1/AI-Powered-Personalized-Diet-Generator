import unittest
from copy import deepcopy
from unittest.mock import patch

from food_loader import load_foods, load_supplementary_foods
from food_preferences import Preferences
from meal_planner import PORTIONS, build_weekly_plan
from portion_optimizer import KEYS, SODIUM, normalized_side, optimize_day


class PortionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.foods=load_foods()
        cls.sides=load_supplementary_foods()
        cls.week=build_weekly_plan("veg","healthy",2000,100)
        cls.lookup={f["food_id"]:f for f in cls.foods+cls.sides}

    def test_side_conversion(self):
        for f in self.sides:
            before=deepcopy(f)
            s=normalized_side(f)
            self.assertEqual(before,f)
            self.assertFalse(s["auto_use"])
            self.assertAlmostEqual(s["carbs_per_100g"],f["carbs_per_100g"]-f["fibre_per_100g"])
            self.assertEqual(s["sodium_mg_per_100g"],SODIUM[str(f["fdc_id"])][0])

    def test_day_math_and_guards(self):
        original=deepcopy(self.week)
        for day in self.week["days"]:
            r=optimize_day(day,self.foods,self.sides,2000,100)
            self.assertTrue(r["shadow_only"])
            self.assertFalse(r["free_sugar_evaluable"])
            b=r["baseline"]
            for mode in ("main_only","with_pilot"):
                t=r[mode]
                self.assertLessEqual(t["cost"],b["cost"]+1e-7)
                self.assertLessEqual(t["values"]["sodium_mg"],b["values"]["sodium_mg"]+1e-7)
                self.assertGreaterEqual(t["values"]["fibre"],b["values"]["fibre"]-1e-7)
                for name,target in r["goals"].items():
                    self.assertLessEqual(abs(t["values"][name]-target),
                                         abs(b["values"][name]-target)+1e-7)
                for i,(m,g) in enumerate(zip(day["meals"],t["grams"])):
                    lo,hi=PORTIONS[m["meal"]]
                    self.assertGreaterEqual(g,lo)
                    self.assertLessEqual(g,hi)
                    self.assertLessEqual(abs(g-m["portion_g"]),min(50,m["portion_g"]*.30)+1e-7)
                for k in KEYS:
                    expected=sum(float(self.lookup[m["food_id"]].get(k+"_per_100g") or 0)*g/100
                                 for m,g in zip(day["meals"],t["grams"]))
                    if t["side_id"]:
                        f=self.lookup[t["side_id"]]
                        v=(f["carbs_per_100g"]-f["fibre_per_100g"] if k=="carbs" else
                           SODIUM[str(f["fdc_id"])][0] if k=="sodium_mg" else
                           0 if k=="added_sugars_g" else f[k+"_per_100g"])
                        expected+=v*t["side_g"]/100
                        i=next(i for i,m in enumerate(day["meals"]) if m["meal"]==t["slot"])
                        self.assertLessEqual(t["grams"][i]+t["side_g"],PORTIONS[t["slot"]][1])
                        self.assertLess(t["grams"][i],day["meals"][i]["portion_g"])
                        self.assertIn(t["slot"],f["eligible_meals"].split("|"))
                    self.assertAlmostEqual(expected,t["values"][k],places=6)
            self.assertLessEqual(r["with_pilot"]["cost"],r["main_only"]["cost"]+1e-7)
        self.assertEqual(self.week,original)

    def test_block_clinical_trials_and_filter_pilot(self):
        with self.assertRaises(ValueError):
            optimize_day(self.week["days"][0],self.foods,self.sides,2000,100,"diabetes")
        # Verify actual preference filter rejects soy before any candidate
        # search; no allergy safety claim is inferred from text screening.
        from food_preferences import select_foods
        prefs=Preferences(allergies=["soy"],excluded=["chickpeas"],preferred=[])
        ids={f["food_id"] for f in select_foods([normalized_side(s) for s in self.sides],prefs)[0]}
        self.assertNotIn("PLAIN006",ids)
        self.assertNotIn("PLAIN004",ids)


if __name__=="__main__":
    unittest.main()
