import csv
import hashlib
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from catalogue import ADDITIONS, BASE, PILOT, ROOT, refined, pilot
from food_loader import (
    load_foods,
    load_supplementary_foods,
    get_foods
)


class CatalogueTest(unittest.TestCase):

    def test_migration(self):
        new = load_foods()

        fields = ("food_id", "food_item", "diet_type", "food_category")

        def signature(foods):
            rows = sorted(tuple(r[k] for k in fields) for r in foods)
            return hashlib.sha256(json.dumps(rows).encode()).hexdigest()

        def release_ids(filename):
            with (ROOT / filename).open(encoding="utf-8-sig", newline="") as stream:
                return {row["food_id"] for row in csv.DictReader(stream)}

        base_ids = release_ids(BASE)
        addition_ids = release_ids(ADDITIONS)
        self.assertEqual(len(base_ids), 270)
        self.assertEqual(len(addition_ids), 113)
        self.assertFalse(base_ids & addition_ids)
        self.assertEqual(len(new), 383)
        self.assertEqual({r["food_id"] for r in new}, base_ids | addition_ids)

        self.assertEqual(
            signature([r for r in new if r["food_id"] in base_ids]),
            "c2ba0604eac2a659868aa4e8c60e28bbc2ad22f340bafae88eb5f00ac05117e9",
            "Original 270 food identities have changed"
        )
        self.assertEqual(
            signature([r for r in new if r["food_id"] in addition_ids]),
            "374bff55e9f13372f9d45efc9ef083fe598b5f3e9cb86fac7f79a9b4b5564523",
            "Approved addition identities have changed"
        )
        self.assertEqual(
            signature(new),
            "f6bac91106d1b6c3b90563330861122cf477cd300b192f5a4372b9916b968b95",
            "Active 383 food identities have changed"
        )

        self.assertEqual(len(get_foods(diet_type="veg")), 263)
        self.assertEqual(len(get_foods(diet_type="nonveg")), 120)

        for key, n in [
            ("added_sugars_g", 2),
            ("total_sugars_g", 70),
            ("saturated_fat_g", 0),
            ("soluble_fibre_g", 116),
            ("insoluble_fibre_g", 116),
            ("vitamin_b12_ug", 83),
        ]:
            self.assertEqual(sum(r[key + "_per_100g"] is None for r in new), n)

        self.assertEqual(
            {r["food_id"] for r in new if r["added_sugars_g_per_100g"] is None},
            {"RND-BFP042", "RND-ASC042"}
        )

        sides = load_supplementary_foods()

        self.assertEqual(len(sides), 7)

        self.assertTrue(
            all(r["auto_use"] is False for r in sides)
        )

        self.assertFalse(
            {r["food_id"] for r in new}
            & {r["food_id"] for r in sides}
        )

    def test_reject_bad_release(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)

            for file, loader, a, b in [
                (BASE, refined, "P001,", "P002,"),
                (PILOT, pilot, ",false", ",true")
            ]:
                raw = (ROOT / file).read_text(
                    encoding="utf-8-sig"
                )

                self.assertIn(a, raw)

                (root / file).write_text(
                    raw.replace(a, b, 1),
                    encoding="utf-8"
                )

                with self.assertRaises(ValueError):
                    loader(root)


if __name__ == "__main__":
    unittest.main()