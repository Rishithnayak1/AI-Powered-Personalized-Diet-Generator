from pathlib import Path
import csv
import hashlib
import json
import shutil
import tempfile
import unittest

from catalogue import ROOT, BASE, refined
from benchmark_cpsat import common_pool, make_cases
from recipe_variant_candidates import REGISTER,EVIDENCE,RECONCILIATION,UNAVAILABLE,load_candidates


class VariantCandidateTests(unittest.TestCase):
    def test_source_candidate_scope_and_unknown_yield(self):
        rows=load_candidates()
        self.assertEqual(len(rows),8)
        self.assertEqual(len({r["indb_recipe_code"] for r in rows}),7)
        self.assertEqual(sum(r["candidate_status"]=="priority_review" for r in rows),4)
        self.assertEqual(sum(r["candidate_status"]=="identity_review_required" for r in rows),4)
        self.assertTrue(all(r["auto_use"]=="false" and all(r[k]=="" for k in UNAVAILABLE) for r in rows))

    def test_source_salt_is_a_model_value_not_cooked_rate(self):
        rows=load_candidates()
        tomato=[r for r in rows if r["indb_recipe_code"]=="BFP216"]
        self.assertEqual({r["parent_food_id"] for r in tomato},{"NV017","NV118"})
        self.assertTrue(all(float(r["source_modeled_salt_g_per_declared_serving"])==.34 for r in tomato))
        self.assertTrue(all(r["sodium_mg_per_100g"]=="" for r in tomato))

    def test_tampered_numeric_or_auto_use_rejected_even_with_new_digest(self):
        for key,value in (("auto_use","true"),("sodium_mg_per_100g","0"),("candidate_cooked_yield_g","100")):
            with tempfile.TemporaryDirectory() as d:
                root=Path(d)
                shutil.copyfile(ROOT/BASE,root/BASE)
                with (ROOT/REGISTER).open(newline="",encoding="utf-8") as f:
                    reader=csv.DictReader(f); rows=list(reader); fields=reader.fieldnames
                rows[0][key]=value
                with (root/REGISTER).open("w",newline="",encoding="utf-8") as f:
                    w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
                ev=json.loads((ROOT/EVIDENCE).read_text())
                ev["candidate_csv_sha256"]=hashlib.sha256((root/REGISTER).read_bytes()).hexdigest()
                (root/EVIDENCE).write_text(json.dumps(ev))
                reconciliation=json.loads((ROOT/RECONCILIATION).read_text())
                reconciliation["candidate_csv_sha256"]=ev["candidate_csv_sha256"]
                (root/RECONCILIATION).write_text(json.dumps(reconciliation))
                with self.assertRaisesRegex(ValueError, "Candidate nutrients/yield"):
                    load_candidates(root)

    def test_parent_links_relate_to_four_historical_case_ids(self):
        rows=load_candidates()
        foods=refined()
        cases={c["case_id"]:c for c in make_cases() if c["fixture"]=="C" and c["diet"] in ("nonveg","omnivore")}
        eligible={k:{f["food_id"] for f in common_pool(foods,c)[0]} for k,c in cases.items()}
        for row in rows:
            actual={k for k,pool in eligible.items() if row["parent_food_id"] in pool}
            self.assertTrue(actual)
            self.assertEqual(actual,set(row["unresolved_case_candidate_ids"].split(";")))

    def test_changed_catalogue_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for name in (REGISTER,EVIDENCE,RECONCILIATION):
                shutil.copyfile(ROOT/name,root/name)
            (root/BASE).write_bytes((ROOT/BASE).read_bytes()+b"\n")
            with self.assertRaisesRegex(ValueError, "Unreviewed file version"):
                load_candidates(root)

    def test_current_release_requires_explicit_reconciliation(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for name in (BASE, REGISTER, EVIDENCE):
                shutil.copyfile(ROOT/name,root/name)
            with self.assertRaisesRegex(ValueError, "Unreviewed file version"):
                load_candidates(root)

    def test_changed_compared_component_rejected_even_with_new_digest(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for name in (REGISTER, EVIDENCE):
                shutil.copyfile(ROOT/name,root/name)
            with (ROOT/BASE).open(newline="",encoding="utf-8-sig") as f:
                reader=csv.DictReader(f)
                rows=list(reader)
                fields=reader.fieldnames
            parent=next(r for r in rows if r["food_id"]=="NV004")
            parent["ingredients"]=parent["ingredients"].replace("salt 0.7 g", "salt 0.8 g")
            with (root/BASE).open("w",newline="",encoding="utf-8") as f:
                writer=csv.DictWriter(f,fieldnames=fields)
                writer.writeheader()
                writer.writerows(rows)
            review=json.loads((ROOT/RECONCILIATION).read_text())
            review["current_catalogue_sha256"]=hashlib.sha256((root/BASE).read_bytes()).hexdigest()
            (root/RECONCILIATION).write_text(json.dumps(review))
            with self.assertRaisesRegex(ValueError, "Compared parent component has changed"):
                load_candidates(root)


if __name__=="__main__":
    unittest.main()
