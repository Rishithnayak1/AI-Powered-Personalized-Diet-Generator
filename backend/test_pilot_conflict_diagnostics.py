"""Synthetic conflict diagnostics regression checks; no clinical claims."""
from copy import deepcopy
import hashlib
import unittest
from unittest.mock import patch

from benchmark_cpsat import make_cases
from catalogue import ROOT, refined
from pilot_conflict_diagnostics import ALL_REFS, MODES, diagnose_case
from pilot_reference import EVIDENCE, load_pilot_evidence


class ConflictDiagnosticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.foods=refined()
        cls.case=next(c for c in make_cases() if c["case_id"]=="veg-C-none")

    def test_modes_preserve_strict_rules(self):
        for k in ("strict_two_sides","strict_three_sides","strict_four_sides"):
            self.assertEqual(MODES[k][1],ALL_REFS)
            self.assertEqual(MODES[k][2],"satisfy")
        self.assertEqual(MODES["sodium_floor_macro"][1],())
        self.assertNotIn("REF_SODIUM",MODES["sodium_floor_other_refs"][1])
        self.assertEqual(MODES["energy_ceiling_strict_refs"][1],ALL_REFS)
        self.assertEqual(MODES["energy_ceiling_strict_refs"][2],"max_energy")

    def test_pilot_slot_scope_makes_four_equivalent_to_three(self):
        eligible=set().union(*(set(f["eligible_meals"].split("|")) for f in load_pilot_evidence()))
        self.assertEqual(eligible,{"breakfast","lunch","dinner"})

    def test_gate_before_diagnostic_solving(self):
        for field in ("age","condition","allergy","context"):
            case=deepcopy(self.case)
            if field=="age":case["profile"]["age"]=15
            elif field=="condition":case["profile"]["condition"]="diabetes"
            elif field=="allergy":case["preferences"]["allergies"]=["soy"]
            else:case["profile"]["research_context"]={}
            r=diagnose_case(case,self.foods,"strict_three_sides")
            self.assertEqual(r["status"],"profile_review_required")
            self.assertIsNone(r["solver_status"])
            self.assertFalse(r["feasible_witness"])
            self.assertFalse(r["production_enabled"])

    def test_reject_non_synthetic_or_unbounded_mode(self):
        case=deepcopy(self.case)
        case["scenario"]["synthetic"]=False
        with self.assertRaises(ValueError):
            diagnose_case(case,self.foods,"strict_three_sides")
        with self.assertRaises(ValueError):
            diagnose_case(self.case,self.foods,"relax_all")
        with self.assertRaises(ValueError):
            diagnose_case(self.case,self.foods,"strict_three_sides",max_time_seconds=100)

    def test_strict_three_verified_without_exposing_menu(self):
        before=deepcopy(self.foods)
        names=("POSHIKA_270_Refined.csv","supplementary_foods_pilot.csv",EVIDENCE,"personalized_constraints_v2.json")
        digests={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in names}
        r=diagnose_case(self.case,self.foods,"strict_three_sides",max_time_seconds=8)
        self.assertEqual(before,self.foods)
        self.assertEqual(digests,{n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in names})
        self.assertIn(r["solver_status"],("OPTIMAL","FEASIBLE","UNKNOWN"))
        self.assertEqual(r["enforced_references"],list(ALL_REFS))
        self.assertFalse(r["removed_energy_lower_bound"])
        self.assertNotIn("plan",r)
        self.assertNotIn("side_ids",r)
        if r["feasible_witness"]:
            self.assertTrue(r["independent_witness_verified"])
            self.assertEqual(r["side_count"],3)

    def test_sodium_conflict_floor_with_two_sides(self):
        r=diagnose_case(self.case,self.foods,"sodium_floor_macro",max_time_seconds=8)
        self.assertEqual(r["enforced_references"],[])
        self.assertIn(r["solver_status"],("OPTIMAL","FEASIBLE","UNKNOWN"))
        if r["solver_status"]=="OPTIMAL":
            self.assertIsNotNone(r["optimum"])
            self.assertEqual(
                r["proven_conflict"],
                r["optimum"] >= r["comparison_threshold"]
            )
            self.assertTrue(r["independent_witness_verified"])
        else:
            self.assertFalse(r["proven_conflict"])
            self.assertIsNone(r["optimum"])


    def test_sodium_conflict_known_synthetic_boundaries(self):
        case = deepcopy(self.case)

        values = dict(
            calories=2000, protein=100,
            carbs=275, fats=55, fibre=35
        )

        case["scenario"]["bands"] = {
            k: dict(min=v, target=v, max=v)
            for k, v in values.items()
        }

        rows = [
            dict(
                food_id=f"TEST-SOD-{i}",
                food_item=f"Synthetic food {i}",
                ingredients="synthetic",
                food_category=slot,
                diet_type="veg",
                carb_basis="Available carbohydrate estimate",
                calories_per_100g=400,
                protein_per_100g=20,
                carbs_per_100g=55,
                fats_per_100g=11,
                fibre_per_100g=7,
                added_sugars_g_per_100g=1,
                saturated_fat_g_per_100g=2,
                sodium_mg_per_100g=0
            )
            for i, slot in enumerate(
                ("breakfast", "lunch", "snacks", "dinner")
            )
        ]

        with patch(
            "pilot_conflict_diagnostics.load_pilot_evidence",
            return_value=[]
        ):
            for rate, expected, conflict in (
                (399.999999, 1999.999995, False),
                (400, 2000.0, True),
                (400.000001, 2000.000005, True)
            ):
                with self.subTest(rate=rate):
                    for row in rows:
                        row["sodium_mg_per_100g"] = rate

                    r = diagnose_case(
                        case, rows, "sodium_floor_macro",
                        max_time_seconds=8
                    )

                    self.assertEqual(
                        r["solver_status"], "OPTIMAL"
                    )
                    self.assertAlmostEqual(
                        r["optimum"], expected, places=6
                    )
                    self.assertEqual(
                        r["proven_conflict"], conflict
                    )
                    self.assertTrue(
                        r["independent_witness_verified"]
                    )
                    self.assertNotIn("plan", r)


if __name__=="__main__":
    unittest.main()
