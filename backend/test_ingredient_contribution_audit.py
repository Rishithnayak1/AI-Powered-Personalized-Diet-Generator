"""Synthetic consistency fixtures, not nutrition claims."""
from copy import deepcopy
import unittest

from ingredient_contribution_audit import audit, summarize


def row(length, values):
    r=[None]*length
    for k,v in values.items():
        r[k]=v
    return r


def fixture():
    rates=[
        row(24,{1:"salt",2:"SALT",4:"WH",15:0,16:40000}),
        row(24,{1:"oil",2:"T005",4:"IF",15:18.94,16:0}),
        row(24,{1:"curd",2:"C01",4:"IF",15:2,16:50}),
    ]
    ledger=[
        row(24,{1:"C1",2:"fixture",3:"salt",4:1,5:1,6:0,7:"SALT",15:0,16:400}),
        row(24,{1:"C1",2:"fixture",3:"oil",4:5,5:1,6:0,7:"T005",15:.947,16:0}),
        row(24,{1:"C1",2:"fixture",3:"curd",4:100,5:1,6:0,7:"C01",15:2,16:50}),
    ]
    tables={"Rates":rates,"Ledger":ledger,
            "Retention":[row(9,{1:0,3:1})],
            "Components":[row(32,{1:"C1",7:106,8:"Project yield estimate",23:2.947,24:450})],
            "References":[row(5,{1:"WH"}),row(5,{1:"IF"})]}
    food=dict(food_id="F",food_item="fixture",diet_type="veg",food_category="lunch",
              component_ids="C1",cooked_yield_g="106",serving_size_g="106",salt_added_g="1",
              sodium_mg_per_serving="450",saturated_fat_g_per_serving="2.947",
              sodium_mg_per_100g=str(round(450*100/106,4)),saturated_fat_g_per_100g=str(round(2.947*100/106,4)),
              unconfirmed_yield_component_ids="C1",recipe_evidence_scope="synthetic estimate")
    return tables,[dict(food,food_id=f"F{i}") for i in range(270)]


class IngredientAuditTests(unittest.TestCase):
    def test_reconciliation_and_classification(self):
        tables,foods=fixture()
        original=deepcopy((tables,foods))
        result=audit(tables,foods,{"F0":["nonveg-C-none"]})
        r=result[0]
        self.assertEqual(len(result),270)
        self.assertEqual(r["estimated_sodium_from_explicit_salt_mg"],400)
        self.assertEqual(r["estimated_sodium_from_other_ingredients_mg"],50)
        self.assertEqual(r["estimated_sfa_from_modeled_oil_g"],.947)
        self.assertEqual(r["estimated_sfa_from_other_ingredients_g"],2)
        self.assertEqual(r["largest_sfa_ingredient"],"curd")
        self.assertEqual(r["variant_status"],"research_candidate_only_not_created")
        self.assertFalse(r["production_enabled"])
        self.assertEqual(original,(tables,foods))
        self.assertEqual(summarize(result,tables)["unresolved_case_candidate_union"]["foods"],1)

    def test_rate_and_ledger_disagreement_rejected(self):
        t,f=fixture(); t["Ledger"][0][16]=399.9
        with self.assertRaises(ValueError):
            audit(t,f,{})

    def test_missing_source_mapping_rejected(self):
        t,f=fixture(); t["Rates"][0][4]="unknown"
        with self.assertRaises(ValueError):
            audit(t,f,{})

    def test_csv_arithmetic_and_yield_mismatches_rejected(self):
        for field,value in (("sodium_mg_per_serving","449"),("unconfirmed_yield_component_ids",""),("cooked_yield_g","107")):
            t,f=fixture();f[0][field]=value
            with self.assertRaises(ValueError):
                audit(t,f,{})

    def test_do_not_silently_accept_missing_food(self):
        t,f=fixture()
        with self.assertRaises(ValueError):
            audit(t,f[:-1],{})


if __name__=="__main__":
    unittest.main()
