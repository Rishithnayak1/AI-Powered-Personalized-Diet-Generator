"""Offline research-only pilot evidence and feasibility checks."""
from copy import deepcopy
from pathlib import Path
import hashlib
import json
import shutil
import tempfile
import unittest

from benchmark_cpsat import make_cases
from catalogue import ROOT, refined
from pilot_feasibility_optimizer import solve_pilot_case, summary
from pilot_reference import EVIDENCE, load_pilot_evidence


class PilotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.foods = refined()
        cls.case = make_cases()[0]

    def test_exact_source_coverage_and_distinct_sugar_bases(self):
        rows = load_pilot_evidence()
        self.assertEqual(len(rows), 7)
        self.assertEqual([r["sodium_mg_per_100g"] for r in rows], [2, 2, 2, 7, 4, 1, 2])
        self.assertEqual([r["saturated_fat_g_per_100g"] for r in rows], [.074,.116,.053,.269,.138,1.297,.072])
        self.assertEqual([r["total_sugars_g_per_100g"] for r in rows], [.11,2,1.8,4.8,3.3,3,.32])
        self.assertEqual([int(r["fdc_id"]) for r in rows], [169759,174257,172421,173757,173759,174271,175194])
        for r in rows:
            self.assertIs(r["auto_use"],False)
            self.assertIs(r["research_only"],True)
            self.assertEqual(r["added_sugars_g_per_100g"],0)
            self.assertIn("not a separately measured",r["added_sugar_basis"])
            self.assertIsNone(r["free_sugars_g_per_100g"])
            self.assertAlmostEqual(r["carbs_per_100g"],r["total_carbs_per_100g"]-r["fibre_per_100g"])
        self.assertIsNone(rows[0]["trans_fat_g_per_100g"])

    def test_incomplete_or_wrong_unit_source_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            shutil.copyfile(ROOT/"supplementary_foods_pilot.csv", root/"supplementary_foods_pilot.csv")
            evidence = json.loads((ROOT/EVIDENCE).read_text())
            for modification in ("missing","unit"):
                bad = deepcopy(evidence)
                nutrients = bad["records"][0]["food_nutrients"]
                if modification == "missing":
                    bad["records"][0]["food_nutrients"] = [n for n in nutrients if n["nutrient"]["id"] != 1093]
                else:
                    next(n for n in nutrients if n["nutrient"]["id"] == 1093)["nutrient"]["unitName"]="g"
                (root/EVIDENCE).write_text(json.dumps(bad))
                with self.assertRaises(ValueError):
                    load_pilot_evidence(root)

    def test_changed_original_release_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            shutil.copyfile(ROOT/EVIDENCE,root/EVIDENCE)
            (root/"supplementary_foods_pilot.csv").write_bytes((ROOT/"supplementary_foods_pilot.csv").read_bytes()+b"\n")
            with self.assertRaises(ValueError):
                load_pilot_evidence(root)

    def test_profile_review_gates(self):
        for update in ("condition","age","allergy","context"):
            case = deepcopy(self.case)
            if update=="condition": case["profile"]["condition"]="diabetes"
            elif update=="age": case["profile"]["age"]=16
            elif update=="allergy": case["preferences"]["allergies"]=["soy"]
            else: del case["profile"]["research_context"]
            result = solve_pilot_case(case,self.foods,max_sides=1)
            self.assertFalse(result["returned_plan"])
            self.assertEqual(result["status"],"profile_review_required")
            self.assertIsNone(result["solver_status"])

    def test_no_unsupported_mode_or_non_synthetic_target(self):
        with self.assertRaises(ValueError):
            solve_pilot_case(self.case,self.foods,max_sides=3)
        case=deepcopy(self.case)
        case["scenario"]["synthetic"]=False
        with self.assertRaises(ValueError):
            solve_pilot_case(case,self.foods,max_sides=1)

    def test_real_catalogue_research_case(self):
        case=next(c for c in make_cases() if c["case_id"]=="nonveg-A-none")
        original=deepcopy(self.foods)
        before={p: hashlib.sha256((ROOT/p).read_bytes()).hexdigest()
                for p in ("POSHIKA_270_Refined.csv","supplementary_foods_pilot.csv",EVIDENCE)}
        result=solve_pilot_case(case,self.foods,max_sides=1)
        self.assertEqual(original,self.foods)
        self.assertIs(result["production_enabled"],False)
        self.assertEqual(result["clinical_compliance"],"not_assessed")
        self.assertNotIn("plan",result)
        self.assertIn(result["solver_status"],("OPTIMAL","FEASIBLE","UNKNOWN"))
        if result["returned_plan"]:
            self.assertLessEqual(result["side_count"],1)
            self.assertGreater(result["side_count"],0)
            self.assertEqual(len(result["side_ids"]),result["side_count"])
            self.assertLess(result["reference_values"]["REF_SODIUM"],2000)
            self.assertLessEqual(result["reference_values"]["REF_SAT_FAT"],.10)
            for key,value in result["macro_totals"].items():
                band=case["scenario"]["bands"][key]
                self.assertLessEqual(band["min"],value)
                self.assertLessEqual(value,band["max"])
        self.assertEqual(before,{p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in before})

    def test_summary_keeps_no_solution_cases(self):
        rows=[dict(max_sides=1,solver_status=s,returned_plan=False,side_count=None)
              for s in ("INFEASIBLE","UNKNOWN")]
        stats=summary(rows)["1"]
        self.assertEqual(stats["attempts"],2)
        self.assertEqual(stats["returned"],0)
        self.assertEqual(stats["infeasible"],1)
        self.assertEqual(stats["unknown"],1)
        self.assertIsNone(stats["mean_sodium_mg_returned"])


if __name__=="__main__":
    unittest.main()
