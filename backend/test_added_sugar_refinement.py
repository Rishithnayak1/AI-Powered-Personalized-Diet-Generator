import csv
import json
import unittest
from decimal import Decimal as D, ROUND_HALF_UP
from catalogue import BASE, ROOT, refined, added_sugar_reference_rate

class AddedSugarRefinementTests(unittest.TestCase):
    def test_coverage_and_reproducibility(self):
        all_rows = {f["food_id"]: f for f in refined()}
        self.assertEqual(len(all_rows), 383)
        with (ROOT / BASE).open(encoding="utf-8-sig", newline="") as stream:
            base_ids = {r["food_id"] for r in csv.DictReader(stream)}
        rows = {key: all_rows[key] for key in base_ids}
        self.assertEqual(len(rows), 270)
        self.assertEqual(
            {key for key, f in all_rows.items() if f["added_sugars_g_per_100g"] is None},
            {"RND-BFP042", "RND-ASC042"}
        )
        for key in ("RND-BFP042", "RND-ASC042"):
            self.assertIsNone(all_rows[key]["added_sugars_g_per_serving"])
            self.assertIsNone(added_sugar_reference_rate(all_rows[key]))
        self.assertTrue(all(f["total_sugars_g_per_100g"] is not None and
                            f["added_sugars_g_per_100g"] is not None for f in rows.values()))
        evidence = json.loads((ROOT / "added_sugar_evidence.json").read_text())
        self.assertEqual({k for k, f in all_rows.items() if f["added_sugar_proxy"]},
                         {"V021","NV003","NV010","NV011","NV062","NV067","NV075","NV076","NV078"})
        self.assertEqual(len(evidence["foods"]), 9)
        for e in evidence["foods"]:
            f = rows[e["food_id"]]
            s = evidence["sources"][e["ingredient"]]
            rate = D(s["reference_added_sugar_g"]) * 100 / D(s["reference_mass_g"])
            point = rate * D(e["ingredient_g"]) / 100 + D(e["explicit_added_sugars_g_per_serving"])
            self.assertEqual(D(str(f["added_sugars_g_per_serving"])), point.quantize(D(".0001"), rounding=ROUND_HALF_UP))
            self.assertEqual(D(str(f["added_sugars_g_per_100g"])), (point * 100 / D(e["serving_size_g"])).quantize(D(".0001"), rounding=ROUND_HALF_UP))
            self.assertLessEqual(f["added_sugars_g_per_100g"], f["total_sugars_g_per_100g"])
            self.assertEqual(added_sugar_reference_rate(f), f["total_sugars_g_per_100g"])
            self.assertIsNone(added_sugar_reference_rate(dict(f, added_sugars_g_per_100g=None)))
        for f in all_rows.values():
            if not f["added_sugar_proxy"]:
                self.assertEqual(added_sugar_reference_rate(f), f["added_sugars_g_per_100g"])

if __name__ == "__main__":
    unittest.main()
