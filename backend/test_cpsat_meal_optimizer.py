"""Synthetic model tests, not user-specific dietary recommendations."""
from copy import deepcopy
from decimal import Decimal
import json
import unittest

from catalogue import refined, pilot
from cpsat_meal_optimizer import CORE, GRID_G, SCALE, _exact_int, solve_research_day
from meal_planner import MEALS, PORTIONS
from personalized_constraint_engine import CONTEXT_FLAGS


def sample(diet="veg"):
    # Fabricated uniform rates and test bands to exercise exact solver boundaries.
    profile = {"age": 35, "condition": "healthy", "diet_type": diet,
               "research_context": {key: False for key in CONTEXT_FLAGS}}
    prefs = {"allergies": [], "excluded": [], "preferred": []}
    rows = [dict(food_id=f"T{i}", food_item=f"Test food {i}", ingredients="test plain",
                 food_category=slot, diet_type="veg", carb_basis="Available carbohydrate estimate",
                 calories_per_100g=400, protein_per_100g=20, carbs_per_100g=55,
                 fats_per_100g=11, fibre_per_100g=7, sodium_mg_per_100g=100,
                 added_sugars_g_per_100g=1, saturated_fat_g_per_100g=2)
            for i, slot in enumerate(MEALS)]
    values = (2000, 100, 275, 55, 35)
    scenario = dict(synthetic=True, bands={k: dict(min=v, target=v, max=v) for k, v in zip(CORE, values)})
    return profile, scenario, prefs, rows


def solve(profile, scenario, prefs, rows, **kwargs):
    return solve_research_day(profile, scenario, prefs, foods=rows,
                              max_time_seconds=kwargs.pop("max_time_seconds", 4), **kwargs)


def by_rule(result):
    return {r["rule_id"]: r for r in result["audit"]["checks"]}


class CPSATTests(unittest.TestCase):
    def test_six_decimal_rate_is_exact(self):
        value = Decimal("194.701831")
        coefficient = _exact_int(
            value, SCALE * GRID_G // 100, "energy"
        )
        self.assertEqual(coefficient, 194_701_831)
        self.assertEqual(
            Decimal(coefficient) / SCALE,
            value * GRID_G / 100
        )

    def test_six_decimal_strict_sodium_boundary(self):
        p, s, prefs, rows = sample()

        for row in rows:
            row["sodium_mg_per_100g"] = 399.999999

        result = solve(p, s, prefs, rows)
        self.assertIn(
            result["solver_status"],
            ("OPTIMAL", "FEASIBLE")
        )
        self.assertEqual(
            by_rule(result)["REF_SODIUM"]["status"],
            "within_reference_estimate"
        )

        for row in rows:
            row["sodium_mg_per_100g"] = 400.000001

        result = solve(p, s, prefs, rows)
        self.assertEqual(
            result["solver_status"], "INFEASIBLE"
        )
        self.assertIsNone(result["plan"])

    def test_exact_scaled_integral_solution(self):
        p, s, prefs, rows = sample()
        frozen = deepcopy((p,s,prefs,rows))
        r = solve(p,s,prefs,rows)
        self.assertIn(r["solver_status"], ("OPTIMAL","FEASIBLE"))
        self.assertEqual(r["macro_totals"], {"calories":2000,"protein":100,"carbs":275,"fats":55,"fibre":35})
        self.assertEqual(len(r["plan"]["meals"]), 4)
        self.assertEqual(r["clinical_compliance"], "not_assessed")
        self.assertFalse(r["production_enabled"])
        self.assertEqual((p,s,prefs,rows), frozen)
        for m in r["plan"]["meals"]:
            self.assertEqual(m["portion_g"] % GRID_G, 0)
            self.assertTrue(PORTIONS[m["meal"]][0] <= m["portion_g"] <= PORTIONS[m["meal"]][1])
        for key in r["enforced_reference_ids"]:
            self.assertEqual(by_rule(r)[key]["status"], "within_reference_estimate")
        self.assertEqual(by_rule(r)["REF_FREE_SUGAR"]["status"], "registry_data_blocked")
        json.dumps(r, allow_nan=False)

    def test_strict_sodium_equality_and_no_fallback(self):
        p,s,prefs,rows=sample()
        for f in rows:
            f["sodium_mg_per_100g"] = 400  # exactly 2000 mg for the synthetic fixed totals
        strict = solve(p,s,prefs,rows)
        self.assertEqual(strict["solver_status"], "INFEASIBLE")
        self.assertIsNone(strict["plan"])
        self.assertEqual(strict["experiment_mode"], "reference_constrained")
        plain = solve(p,s,prefs,rows,mode="macro_only")
        self.assertIn(plain["solver_status"], ("OPTIMAL","FEASIBLE"))
        self.assertEqual(by_rule(plain)["REF_SODIUM"]["status"], "outside_reference_estimate")

    def test_strict_added_sugar_equality_and_saturated_fat_inclusive(self):
        p,s,prefs,rows=sample()
        for f in rows:
            f["added_sugars_g_per_100g"] = 5  # 25 g total; 5% of synthetic energy
        self.assertEqual(solve(p,s,prefs,rows)["solver_status"], "INFEASIBLE")
        for f in rows:
            f["added_sugars_g_per_100g"] = 1
            f["saturated_fat_g_per_100g"] = 4.4444 # just below inclusive 10% reference
        r=solve(p,s,prefs,rows)
        self.assertIn(r["solver_status"], ("OPTIMAL","FEASIBLE"))
        self.assertEqual(by_rule(r)["REF_SAT_FAT"]["status"], "within_reference_estimate")
        for f in rows:
            f["saturated_fat_g_per_100g"] = 4.4445 # just above
        self.assertEqual(solve(p,s,prefs,rows)["solver_status"], "INFEASIBLE")

    def test_missing_data_does_not_become_zero(self):
        p,s,prefs,rows=sample()
        rows[0]["added_sugars_g_per_100g"] = None
        strict=solve(p,s,prefs,rows)
        self.assertEqual(strict["status"], "no_eligible_food_for_slot")
        self.assertIn("T0", strict["exclusion_report"]["missing_required_fields"])
        self.assertIsNone(strict["plan"])
        plain=solve(p,s,prefs,rows,mode="macro_only")
        self.assertEqual(by_rule(plain)["REF_ADDED_SUGAR"]["status"], "not_evaluable_missing_data")

    def test_preference_exclusion_and_bonus(self):
        p,s,prefs,rows=sample()
        alternate=dict(rows[0], food_id="ALT", food_item="Test alternate", ingredients="banana")
        rows.append(alternate)
        prefs["preferred"]=["banana"]
        r=solve(p,s,prefs,rows)
        self.assertEqual(r["solver_status"], "OPTIMAL")
        self.assertIn("ALT", [m["food_id"] for m in r["plan"]["meals"]])
        prefs["excluded"]=["banana"]
        r=solve(p,s,prefs,rows)
        self.assertIn("ALT",r["exclusion_report"]["preference_excluded_ids"])
        self.assertNotIn("ALT",[m["food_id"] for m in r["plan"]["meals"]])

    def test_omnivore_and_duplicate_dish_constraints(self):
        p,s,prefs,rows=sample("omnivore")
        rows += [dict(f, food_id=f"N{i}", food_item=f"Test nonveg {i}", diet_type="nonveg")
                 for i,f in enumerate(rows)]
        r=solve(p,s,prefs,rows)
        self.assertEqual(sum(m["diet_type"]=="veg" for m in r["plan"]["meals"]),2)
        p,s,prefs,rows=sample()
        rows[1]["food_item"]=rows[0]["food_item"]
        self.assertEqual(solve(p,s,prefs,rows)["solver_status"],"INFEASIBLE")

    def test_profile_gate_rejects_clinical_or_unassessed_scope(self):
        p,s,prefs,rows=sample()
        p["condition"]="diabetes"
        r=solve(p,s,prefs,rows)
        self.assertEqual(r["status"],"profile_review_required")
        self.assertIsNone(r["plan"])
        p["condition"]="healthy"
        prefs["allergies"]=["milk"]
        self.assertEqual(solve(p,s,prefs,rows)["status"],"profile_review_required")
        prefs["allergies"]=[]
        p["age"]=17
        self.assertEqual(solve(p,s,prefs,rows)["status"],"profile_review_required")
        p["age"]=35
        del p["research_context"]
        self.assertEqual(solve(p,s,prefs,rows)["status"],"profile_review_required")

    def test_invalid_scenario_and_catalogue_do_not_solve(self):
        p,s,prefs,rows=sample()
        s["synthetic"]=False
        with self.assertRaises(ValueError): solve(p,s,prefs,rows)
        s["synthetic"]=True
        s["bands"]["calories"]["min"]=0
        with self.assertRaises(ValueError): solve(p,s,prefs,rows)
        p,s,prefs,rows=sample()
        rows[0]["sodium_mg_per_100g"]=-1
        with self.assertRaises(ValueError): solve(p,s,prefs,rows)
        rows[0]["sodium_mg_per_100g"]=100.0000001
        with self.assertRaises(ValueError): solve(p,s,prefs,rows)

    def test_actual_catalogue_and_disabled_pilots(self):
        p,s,prefs,_=sample("veg")
        # Broad synthetic benchmark bands only, not a target for a real person.
        values = {"calories": (1800,2000,2200),"protein": (60,85,130),
                  "carbs": (160,250,330),"fats": (35,60,95),"fibre": (18,28,50)}
        s["bands"] = {k:dict(zip(("min","target","max"),v)) for k,v in values.items()}
        rows=refined()+pilot()
        r=solve(p,s,prefs,rows,mode="macro_only",max_time_seconds=5)
        self.assertEqual(len(r["exclusion_report"]["pilot_not_in_pool"]),7)
        self.assertIn(r["solver_status"],("OPTIMAL","FEASIBLE","UNKNOWN","INFEASIBLE"))
        if r["plan"] is not None:
            self.assertTrue(all(not m["food_id"].startswith("PLAIN") for m in r["plan"]["meals"]))
            self.assertTrue(all(m["diet_type"]=="veg" for m in r["plan"]["meals"]))
            self.assertEqual(r["audit"]["clinical_compliance"],"not_assessed")
        else:
            self.assertIn(r["status"],("infeasible","unknown_no_solution"))
        json.dumps(r,allow_nan=False)


if __name__ == "__main__":
    unittest.main()
