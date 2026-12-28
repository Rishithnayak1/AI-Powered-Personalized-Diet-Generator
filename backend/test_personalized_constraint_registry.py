"""Offline evidence register checks; not an individual nutrition assessment."""
import csv
import json
import math
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "datasets"


class PersonalizedRegistryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = json.loads((ROOT / "personalized_constraints_v2.json").read_text())
        cls.legacy = json.loads((ROOT / "nutritional_constraints.json").read_text())

    def test_research_only(self):
        r = self.registry
        self.assertEqual(r["schema_version"], 2)
        self.assertFalse(r["production_enabled"])
        self.assertEqual(r["status"], "offline_research_only")
        self.assertTrue(r["integration_blockers"])

    def test_source_metadata_and_legacy_coverage(self):
        r = self.registry
        items = r["numeric_references"] + r["context_reviews"]
        ids = [x["rule_id"] for x in items]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(r["numeric_references"]), 8)
        self.assertEqual(len(r["context_reviews"]), 4)
        self.assertEqual(len(r["sources"]), 10)
        for item in items:
            self.assertIn(item["source_id"], r["sources"])
            self.assertTrue(item["limitations"])
            self.assertIn(item["condition"], {"all", "diabetes", "pcos", "thyroid"})
        for source in r["sources"].values():
            self.assertTrue(source["url"].startswith("https://"))
            self.assertTrue(source["reference_location"] and source["title"])
        covered = [key for item in items for key in item["legacy_rule_ids"]]
        self.assertCountEqual(covered, [x["rule_id"] for x in self.legacy["rules"]])

    def test_reference_units_and_bounds(self):
        expected = {
            "REF_SODIUM": ("<", 2000, "mg/day", "daily_total"),
            "REF_FREE_SUGAR": ("<", .10, "fraction", "energy_fraction_4kcal_per_g"),
            "REF_ADDED_SUGAR": ("<", .05, "fraction", "energy_fraction_4kcal_per_g"),
            "REF_SAT_FAT": ("<=", .10, "fraction", "energy_fraction_9kcal_per_g"),
            "REF_FIBRE": (">=", 25, "g/day", "daily_total"),
            "REF_TOTAL_FAT": ("<=", .30, "fraction", "energy_fraction_9kcal_per_g"),
            "REF_TRANS_FAT": ("<=", .01, "fraction", "energy_fraction_9kcal_per_g"),
            "REF_DIAB_FIBRE": (">=", 14, "g/1000 kcal", "density_g_per_1000_kcal"),
        }
        for rule in self.registry["numeric_references"]:
            self.assertEqual(
                (rule["operator"], rule["threshold"], rule["unit"], rule["basis"]),
                expected.pop(rule["rule_id"]),
            )
            self.assertEqual(rule["mode"], "advisory_research_only")
            self.assertTrue(math.isfinite(rule["threshold"]) and rule["threshold"] > 0)
            if rule["basis"] != "daily_total":
                self.assertIn("calories_per_100g", rule["required_columns"])
            if rule["unit"] == "fraction":
                self.assertLessEqual(rule["threshold"], 1)
        self.assertFalse(expected)

    def test_catalogue_coverage_snapshot(self):
        for fn, coverage in self.registry["data_snapshot"].items():
            with (ROOT / fn).open(encoding="utf-8-sig", newline="") as file:
                reader = csv.DictReader(file)
                rows = list(reader)
                self.assertEqual(len(reader.fieldnames), coverage["columns"])
            self.assertEqual(len(rows), coverage["rows"])
            for field, count in coverage["nonblank_values"].items():
                self.assertEqual(sum(r.get(field) not in ("", None) for r in rows), count,
                                 f"{fn}: {field} coverage changed; refresh registry snapshot")
            if fn == "supplementary_foods_pilot.csv":
                self.assertTrue(all(r["auto_use"] == "false" for r in rows))

    def test_missing_and_review_statuses(self):
        r = self.registry
        by_id = {x["rule_id"]: x for x in r["numeric_references"]}
        main = r["data_snapshot"]["POSHIKA_270_Refined.csv"]
        for rule in by_id.values():
            counts = [main["nonblank_values"].get(f, 0) for f in rule["required_columns"]]
            if rule["status"] == "data_blocked":
                self.assertIn(0, counts)
            elif rule["status"] == "partial_data":
                self.assertTrue(0 < min(counts) < main["rows"])
            else:
                self.assertTrue(all(c == main["rows"] for c in counts))
        self.assertEqual(by_id["REF_FIBRE"]["status"], "proxy_only")
        self.assertEqual(by_id["REF_TOTAL_FAT"]["status"], "conditional_review")
        self.assertEqual(by_id["REF_DIAB_FIBRE"]["status"], "clinical_review")
        self.assertTrue(all(x["action"] == "clinical_review_required"
                            for x in r["context_reviews"] if x["condition"] != "all"))
        self.assertIn("not evaluable", r["evaluation_contract"]["missing"])


if __name__ == "__main__":
    unittest.main()
