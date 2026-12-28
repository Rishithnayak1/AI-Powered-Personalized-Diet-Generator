import hashlib
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from catalogue import BASE, PILOT, ROOT, refined, pilot
from food_loader import (
    load_foods,
    load_supplementary_foods,
    get_foods
)


class CatalogueTest(unittest.TestCase):

    def test_migration(self):
        new = load_foods()

        fields = (
            "food_id",
            "food_item",
            "diet_type",
            "food_category"
        )

        rows = sorted(
            tuple(r[k] for k in fields)
            for r in new
        )

        signature = hashlib.sha256(
            json.dumps(rows).encode()
        ).hexdigest()

        self.assertEqual(
            signature,
            "c2ba0604eac2a659868aa4e8c60e28bbc2ad22f340bafae88eb5f00ac05117e9",
            "Food identities have changed"
        )

        self.assertEqual(len(new), 270)

        self.assertEqual(
            len(get_foods(diet_type="veg")), 150
        )

        self.assertEqual(
            len(get_foods(diet_type="nonveg")), 120
        )

        for key, n in [
            ("added_sugars_g", 9),
            ("soluble_fibre_g", 3),
            ("insoluble_fibre_g", 3)
        ]:
            self.assertEqual(
                sum(
                    r[key + "_per_100g"] is None
                    for r in new
                ),
                n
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