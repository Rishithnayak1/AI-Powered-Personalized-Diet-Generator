import json
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch

from catalogue import BASE, PILOT, ROOT, refined
from food_loader import load_health_rules
from health_filter import filter_foods
from nutrition_constraints import REGISTRY, audit_day


class ConstraintTests(unittest.TestCase):
    def test_registry_and_filter_without_legacy_csvs(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for filename in (BASE, PILOT, REGISTRY):
                (root / filename).write_bytes((ROOT / filename).read_bytes())
            with patch("food_loader.DATASET_DIR", root):
                for c, n in (("healthy", 2), ("diabetes", 5), ("pcos", 4),
                             ("pcod", 4), ("thyroid", 5)):
                    self.assertEqual(len(load_health_rules(c)), n)
                    r = filter_foods(condition=c, diet_type="veg")
                    self.assertEqual(r["total_eligible"], 150)
                    self.assertEqual(r["total_excluded"], 0)
                self.assertTrue(any(w["source_url"] for f in
                      filter_foods(condition="thyroid")["eligible_foods"]
                      for w in f["health_warnings"]))
                with self.assertRaises(ValueError):
                    load_health_rules("invalid")
                (root / REGISTRY).unlink()
                with self.assertRaises(FileNotFoundError):
                    load_health_rules("diabetes")

    def test_numeric_benchmarks(self):
        f = dict(food_id="synthetic", calories_per_100g=200,
                 added_sugars_g_per_100g=5, sodium_mg_per_100g=250,
                 fibre_per_100g=2.8)
        day = {"meals": [{"food_id": "synthetic", "portion_g": 1000}]}
        def evaluate():
            result = audit_day(day, "diabetes", [f])
            json.dumps(result, allow_nan=False)
            return {x["rule_id"]: x for x in result["checks"]}
        r = evaluate()
        self.assertEqual(r["GEN_001"]["status"], "review_possible_exceedance")
        self.assertEqual(r["GEN_002"]["status"], "at_or_above_reference")
        self.assertEqual(r["DIAB_001"]["status"], "at_or_above_reference_estimate")
        f["added_sugars_g_per_100g"] = None
        r = evaluate()
        self.assertEqual(r["GEN_001"]["status"], "free_sugars_not_evaluable")
        self.assertEqual(r["GEN_001"]["missing_food_ids"], ["synthetic"])
        f["sodium_mg_per_100g"] = None
        self.assertEqual(evaluate()["GEN_002"]["status"], "not_evaluable")
        f["added_sugars_g_per_100g"] = 1
        self.assertEqual(evaluate()["GEN_001"]["status"], "free_sugars_not_evaluable")

    def test_refined_foods(self):
        foods = refined()
        example = next(f for f in foods if f["added_sugar_proxy"])
        example["added_sugars_g_per_100g"] = None
        r = audit_day({"meals": [{"food_id": example["food_id"], "portion_g": 200}]},
                      "healthy", foods)
        self.assertTrue(r["advisory_only"])
        self.assertEqual(r["checks"][0]["missing_food_ids"], [example["food_id"]])


if __name__ == "__main__":
    unittest.main()
