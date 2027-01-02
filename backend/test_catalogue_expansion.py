"""Expansion tests use temporary, synthetic fixtures. No dataset writes."""
import csv
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import catalogue
import food_loader


class CatalogueExpansionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        shutil.copyfile(catalogue.ROOT / catalogue.BASE, self.root / catalogue.BASE)
        with (self.root / catalogue.BASE).open(encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            self.fields = reader.fieldnames
            self.base = list(reader)
        self.row = dict(self.base[0], food_id="TEST-ADD-01",
                        food_item="Synthetic expansion test fixture")
        env = patch.dict(os.environ, {"POSHIKA_HALF_SALT": "0"})
        env.start()
        self.addCleanup(env.stop)

    def write(self, *rows):
        with (self.root / catalogue.ADDITIONS).open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=self.fields)
            writer.writeheader()
            writer.writerows(rows)

    def test_no_release_unchanged(self):
        self.assertEqual(len(catalogue.refined(self.root)), 270)

    def test_extension_is_visible_to_food_loader_and_filter(self):
        self.write(self.row)
        with patch.object(food_loader, "DATASET_DIR", self.root):
            self.assertEqual(len(food_loader.load_foods()), 271)
            for diet in ("omnivore", self.row["diet_type"]):
                foods = food_loader.get_foods(self.row["food_category"], diet)
                self.assertIn(self.row["food_id"], {r["food_id"] for r in foods})

    def test_empty_release(self):
        self.write()
        self.assertEqual(len(catalogue.refined(self.root)), 270)

    def test_duplicates_and_invalid_meal_metadata(self):
        for change in (
            {"food_id": self.base[0]["food_id"]},
            {"food_item": self.base[0]["food_item"].upper()},
            {"food_category": "supplementary"},
            {"diet_type": "omnivore"},
            {"food_id": "PLAIN123"},
            {"food_id": "TEST-ADD-01-HS1"},
            {"validation_status": "pending"},
            {"recipe_reference": ""},
            {"salt_added_g": ""},
        ):
            with self.subTest(change=change):
                self.write(dict(self.row, **change))
                with self.assertRaises(ValueError):
                    catalogue.refined(self.root)

    def test_duplicate_extension_rows(self):
        self.write(self.row, self.row)
        with self.assertRaises(ValueError):
            catalogue.refined(self.root)

    def test_missing_or_invalid_nutrients_are_rejected(self):
        for change in (
            {"vitamin_b12_ug_per_100g": ""},
            {"total_sugars_g_per_100g": ""},
            {"sodium_mg_per_100g": "NaN"},
            {"kcal_per_serving": "-1"},
            {"protein_g_per_serving": "0"},
            {"serving_size_g": "0"},
        ):
            with self.subTest(change=change):
                self.write(dict(self.row, **change))
                with self.assertRaises(ValueError):
                    catalogue.refined(self.root)

    def test_original_row_count_guard_remains(self):
        path = self.root / catalogue.BASE
        with path.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=self.fields)
            w.writeheader()
            w.writerows(self.base[:-1])
        self.write(self.row)
        with self.assertRaisesRegex(ValueError, "expected 270 rows"):
            catalogue.refined(self.root)


if __name__ == "__main__":
    unittest.main()
