"""Synthetic and catalogue-backed offline tests; no dietary recommendations."""
from copy import deepcopy
import json
import tempfile
import unittest
from pathlib import Path

from catalogue import refined, pilot
from personalized_constraint_engine import (
    CONTEXT_FLAGS, REGISTRY, ROOT, evaluate_day, load_registry,
)

SLOTS = ("breakfast", "lunch", "snacks", "dinner")


def sample():
    # Deliberately fabricated values to exercise exact numerical boundaries.
    foods = [
        dict(food_id=f"T{i}", food_category=slot, calories_per_100g=450,
             sodium_mg_per_100g=500, added_sugars_g_per_100g=5.625,
             saturated_fat_g_per_100g=5, fats_per_100g=15, fibre_per_100g=6.25)
        for i, slot in enumerate(SLOTS)
    ]
    day = {"meals": [{"food_id": f["food_id"], "meal": f["food_category"],
                      "portion_g": 100} for f in foods]}
    profile = {
        "age": 35, "condition": "healthy", "activity_level": "basic", "goal": "muscle_gain",
        "research_context": {key: False for key in CONTEXT_FLAGS},
    }
    return profile, day, foods


def run(profile, day, foods, preferences=None):
    # An empty, explicitly stated allergy list is a synthetic test assumption,
    # not a food-safety certification.
    return evaluate_day(profile, day, foods,
                        preferences={"allergies": []} if preferences is None else preferences)


def checks(result):
    return {x["rule_id"]: x for x in result["checks"]}


class EngineTests(unittest.TestCase):
    def test_boundary_comparisons_and_sources(self):
        p, d, f = sample()
        r = run(p, d, f)
        c = checks(r)
        self.assertEqual(r["plan_energy_kcal"], 1800)
        self.assertEqual(c["REF_SODIUM"]["observed"], 2000)
        self.assertEqual(c["REF_SODIUM"]["status"], "outside_reference_estimate")
        self.assertEqual(c["REF_ADDED_SUGAR"]["status"], "outside_reference_estimate")
        self.assertEqual(c["REF_ADDED_SUGAR"]["reference_grams_at_planned_energy"], 22.5)
        self.assertEqual(c["REF_SAT_FAT"]["observed"], .1)
        self.assertEqual(c["REF_SAT_FAT"]["status"], "within_reference_estimate")
        self.assertEqual(c["REF_FIBRE"]["status"], "proxy_at_reference_estimate")
        self.assertEqual(c["REF_TOTAL_FAT"]["status"], "conditional_at_reference_estimate")
        self.assertEqual(r["clinical_compliance"], "not_assessed")
        for item in c.values():
            self.assertTrue(item["source"]["url"].startswith("https://"))
        json.dumps(r, allow_nan=False)

    def test_energy_dependent_values_change_but_sodium_does_not(self):
        p, d, f = sample()
        a = checks(run(p, d, f))
        p["activity_level"] = "intense"
        p["goal"] = "weight_gain"
        b = checks(run(p, d, f))
        self.assertEqual(a, b)  # Profile labels alone do not change evidence.
        for item in f:
            item["calories_per_100g"] = 500
        c = checks(run(p, d, f))
        self.assertEqual(c["REF_ADDED_SUGAR"]["reference_grams_at_planned_energy"], 25)
        self.assertEqual(c["REF_SODIUM"]["threshold"], a["REF_SODIUM"]["threshold"])
        self.assertEqual(c["REF_SODIUM"]["observed"], a["REF_SODIUM"]["observed"])

    def test_missing_added_sugar_not_zero_and_known_excess(self):
        p, d, f = sample()
        f[0]["added_sugars_g_per_100g"] = None
        a = checks(run(p, d, f))["REF_ADDED_SUGAR"]
        self.assertIsNone(a["observed"])
        self.assertEqual(a["status"], "not_evaluable_missing_data")
        self.assertEqual(a["missing_food_ids"], ["T0"])
        f[1]["added_sugars_g_per_100g"] = 30
        b = checks(run(p, d, f))["REF_ADDED_SUGAR"]
        self.assertEqual(b["status"], "known_subtotal_outside_upper_reference")
        self.assertIsNone(b["observed"])
        for row in f:
            row["added_sugars_g_per_100g"] = None
        r = run(p, d, f)
        self.assertIsNone(r["known_nutrient_totals"]["added_sugars_g"]["known_subtotal"])

    def test_blocked_free_sugar_and_trans_fat_even_if_injected(self):
        p, d, f = sample()
        for row in f:
            row.update(free_sugars_g_per_100g=0, trans_fat_g_per_100g=0)
        r = run(p, d, f)
        c = checks(r)
        self.assertIsNone(r["known_nutrient_totals"]["free_sugars_g"]["known_subtotal"])
        self.assertIsNone(r["known_nutrient_totals"]["trans_fat_g"]["known_subtotal"])
        for key in ("REF_FREE_SUGAR", "REF_TRANS_FAT"):
            self.assertEqual(c[key]["status"], "registry_data_blocked")
            self.assertIsNone(c[key]["observed"])

    def test_missing_energy_and_unknown_food(self):
        p, d, f = sample()
        f.pop()
        r = run(p, d, f)
        self.assertEqual(r["unknown_food_ids"], ["T3"])
        self.assertIsNone(r["plan_energy_kcal"])
        self.assertEqual(r["plan_status"], "plan_energy_not_evaluable")
        self.assertIsNone(checks(r)["REF_SODIUM"]["observed"])
        self.assertEqual(checks(r)["REF_SODIUM"]["missing_food_ids"], ["T3"])

    def test_partial_day_not_a_daily_comparison(self):
        p, d, f = sample()
        d["meals"].pop()
        r = run(p, d, f)
        self.assertEqual(r["missing_meal_slots"], ["dinner"])
        self.assertEqual(r["plan_status"], "incomplete_day_not_evaluable")
        self.assertTrue(all(x["observed"] is None for x in r["checks"]))

    def test_profile_scope_and_special_contexts(self):
        p, d, f = sample()
        for age in (16, 18, 61):
            p["age"] = age
            r = run(p, d, f)
            self.assertIn("age_outside_research_scope", r["scope"]["review_reasons"])
            self.assertTrue(all(x["observed"] is None for x in r["checks"]))
        p["age"] = 35
        for flag in CONTEXT_FLAGS:
            p["research_context"][flag] = True
            r = run(p, d, f)
            self.assertIn(f"{flag}_requires_review", r["scope"]["review_reasons"])
            p["research_context"][flag] = False
        del p["research_context"][CONTEXT_FLAGS[0]]
        self.assertEqual(run(p, d, f)["plan_status"], "profile_review_required")

    def test_condition_review_not_automatic_food_bans(self):
        p, d, f = sample()
        for condition, expected in (("diabetes", "DIAB_CONTEXT"), ("pcod", "PCOS_CONTEXT"),
                                     ("thyroid", "THYROID_CONTEXT")):
            p["condition"] = condition
            r = run(p, d, f)
            self.assertEqual(r["plan_status"], "profile_review_required")
            self.assertIn(expected, [x["rule_id"] for x in r["context_reviews"]])
            self.assertTrue(all(x["observed"] is None for x in r["checks"]))
            self.assertFalse(r["scope"]["clinical_clearance"])
            self.assertEqual("REF_DIAB_FIBRE" in checks(r), condition == "diabetes")

    def test_alias_and_allergy_review(self):
        p, d, f = sample()
        p["healthCondition"] = p.pop("condition")
        p["activityLevel"] = p.pop("activity_level")
        p["fitnessGoal"] = p.pop("goal")
        a = run(p, d, f)
        self.assertEqual(a["scope"]["scope_status"], "research_comparison_only")
        r = run(p, d, f, {"allergies": ["milk"]})
        self.assertIn("allergen_safety_requires_review", r["scope"]["review_reasons"])
        r = evaluate_day(p, d, f)
        self.assertIn("allergy_status_not_assessed", r["scope"]["review_reasons"])
        p["condition"] = "thyroid"
        with self.assertRaises(ValueError):
            run(p, d, f)

    def test_reject_invalid_numeric_and_duplicate_input(self):
        p, d, f = sample()
        for value in (0, -5, float("nan"), float("inf"), True):
            d["meals"][0]["portion_g"] = value
            with self.assertRaises(ValueError):
                run(p, d, f)
        d["meals"][0]["portion_g"] = 100
        f[0]["sodium_mg_per_100g"] = -1
        with self.assertRaises(ValueError):
            run(p, d, f)
        f[0]["sodium_mg_per_100g"] = 500
        with self.assertRaises(ValueError):
            run(p, d, f + [f[0]])
        d["meals"].append(deepcopy(d["meals"][0]))
        with self.assertRaises(ValueError):
            run(p, d, f)

    def test_catalogue_plan_and_explicit_pilot_missing_fields(self):
        p, _, _ = sample()
        foods = refined()
        sides = pilot()
        chosen = [next(x for x in foods if x["food_category"] == slot) for slot in SLOTS]
        day = {"meals": [{"meal": x["food_category"], "food_id": x["food_id"],
                          "portion_g": x["serving_size_g"]} for x in chosen]}
        old = deepcopy((p, day, foods))
        r = run(p, day, foods)
        self.assertEqual((p, day, foods), old)
        self.assertIsNotNone(r["plan_energy_kcal"])
        self.assertIsNotNone(checks(r)["REF_SODIUM"]["observed"])
        side = deepcopy(sides[0])
        slot = side["eligible_meals"].split("|")[0]
        day["meals"].append({"meal": slot, "food_id": side["food_id"],
                             "portion_g": side["serving_g"]})
        side["sodium_mg_per_100g"] = 0  # Unapproved derived value must be ignored.
        r = run(p, day, foods + [side])
        self.assertEqual(r["explicit_pilot_food_ids"], [side["food_id"]])
        self.assertIsNone(checks(r)["REF_SODIUM"]["observed"])
        self.assertIn(side["food_id"], checks(r)["REF_SODIUM"]["missing_food_ids"])
        self.assertIsNone(checks(r)["REF_SAT_FAT"]["observed"])
        json.dumps(r, allow_nan=False)

    def test_refuses_registry_with_production_enabled(self):
        registry = load_registry()
        registry["production_enabled"] = True
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / REGISTRY).write_text(json.dumps(registry))
            with self.assertRaises(ValueError):
                load_registry(root)


if __name__ == "__main__":
    unittest.main()
