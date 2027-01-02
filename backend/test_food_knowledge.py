"""Regression tests for shared reference data; no production user DB required."""
import copy
import unittest
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from food_knowledge import (
    expanded_foods, expanded_matches, expanded_answer, scale_reference, lookup_catalogue,
)
from food_routes import router

APPROVED = {
    "food_id": "APPROVED-DEMO", "food_item": "Demo approved cooked recipe",
    "food_category": "lunch", "calories_per_100g": 123,
    "protein_per_100g": 4, "carbs_per_100g": 23, "fats_per_100g": 2,
    "fibre_per_100g": 1, "carb_basis": "Available carbohydrate estimate",
}
class SharedFoodKnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.app=FastAPI()
        self.app.include_router(router)
        self.client=TestClient(self.app)

    def test_source_identity_and_count(self):
        data=expanded_foods()
        self.assertEqual(len(data),415)
        self.assertEqual(len({r["food_id"] for r in data}),415)
        self.assertTrue(all(r["scope"]=="reference_only" for r in data))
        usda = [r for r in data if r["food_id"].startswith("FDC-")]
        self.assertEqual(len(usda),414)
        self.assertTrue(all(r["source"]["url"].endswith("/"+r["food_id"][4:]+"/nutrients") for r in usda))

    def test_quantity_and_provenance(self):
        food=expanded_matches("raw oats")[0]
        self.assertEqual(food["food_id"],"FDC-173904")
        self.assertEqual(food["nutrients_per_100g"]["protein"],13.15)
        self.assertEqual(scale_reference(food,200)["protein"],26.3)
        self.assertEqual(scale_reference(food,200)["calories"],758)
        self.assertEqual(scale_reference(food,1000)["protein"],131.5)
        self.assertEqual(food["source"]["basis"],"per 100 g edible portion")
        self.assertEqual(food["source"]["identifier"],"FDC 173904")

    def test_ambiguous_preparations_never_silently_selected(self):
        self.assertEqual(len(expanded_matches("oats")),2)
        self.assertEqual(len(expanded_matches("raw apple")),2)
        reply,data=expanded_answer("protein in 200 g oats","oats",("protein","protein_per_100g","g"))
        self.assertFalse(data["matched"])
        self.assertIn("specify",reply)
        self.assertNotIn("value", data)

    def test_missing_nutrients_and_invalid_quantities(self):
        food=next(r for r in expanded_foods() if r["nutrients_per_100g"]["fibre"] is None)
        self.assertIsNone(scale_reference(food,50)["fibre"])
        for amount in (0,-2,float("nan"),float("inf"),5001):
            with self.assertRaises(ValueError): scale_reference(food,amount)
        _,data=expanded_answer("added sugar in 100 g raw oats","raw oats",("added sugar","added_sugars_g_per_100g","g"))
        self.assertIsNone(data["value"])
        self.assertIn("added_sugars_g",data["missing_nutrients"])
        _,data=expanded_answer("protein in -50 g raw oats","raw oats",("protein","protein_per_100g","g"))
        self.assertTrue(data["needs_quantity"])

    def test_missing_weight_and_volume(self):
        _,data=expanded_answer("protein in raw oats","raw oats",("protein","protein_per_100g","g"))
        self.assertTrue(data["needs_quantity"])
        _,data=expanded_answer("protein in 1 cup raw oats","raw oats",("protein","protein_per_100g","g"))
        # Without a documented cup weight, either a quantity clarification or
        # a fallback is appropriate; never give a numerical result.
        self.assertTrue(data["needs_quantity"])

    def test_one_shared_nutrition_calculation(self):
        with patch("food_loader.load_foods", return_value=[copy.deepcopy(APPROVED)]):
            result=self.client.post("/api/nutrition/lookup-calculate",json={"food_id":"FDC-173904","grams":200})
            self.assertEqual(result.status_code,200)
            calc=result.json()
            _,chat=expanded_answer("protein in 200 g raw oats","raw oats",("protein","protein_per_100g","g"))
            self.assertEqual(calc["nutrients"]["protein"],chat["value"])
            self.assertEqual(calc["food"]["source"],chat["source"])
            _,chat_all=expanded_answer("macros in 200 g raw oats","raw oats",None)
            self.assertEqual(calc["nutrients"],chat_all["nutrients"])
            _,context=expanded_answer("what are its calories?", "", ("calories","calories_per_100g","kcal"),chat["food"],200)
            self.assertEqual(context["value"],758)
            self.assertEqual(self.client.post("/api/nutrition/lookup-calculate",json={"food_id":"missing","grams":100}).status_code,404)
            self.assertEqual(self.client.post("/api/nutrition/lookup-calculate",json={"food_id":"FDC-173904","grams":0}).status_code,422)

    def test_lookup_api_separate_from_approved_foods(self):
        fixture=copy.deepcopy(APPROVED)
        with patch("food_loader.load_foods", return_value=[fixture]), patch("food_routes.get_foods",return_value=[fixture]):
            self.assertEqual(self.client.get("/api/foods").json()["total"],1)
            payload=self.client.get("/api/nutrition/lookup-foods").json()
            self.assertEqual(payload["total"],429) # one fake approved + 13 unsuperseded legacy + 415 reference rows
            self.assertEqual(fixture,APPROVED)
            self.assertEqual(len([r for r in payload["foods"] if r["scope"]=="approved_recipe"]),1)
            paneer = [row for row in payload["foods"] if row["food_id"]=="IFCT-L003"]
            self.assertEqual(len(paneer),1)
            self.assertEqual(paneer[0]["nutrients_per_100g"]["protein"],18.86)
            self.assertEqual(paneer[0]["scope"],"reference_only")
            self.assertEqual(self.client.post("/api/nutrition/lookup-calculate",json={"food_id":APPROVED["food_id"],"grams":200}).json()["nutrients"]["calories"],246)

    def test_ifct_paneer_values_and_shared_calculation(self):
        with patch("food_loader.load_foods",return_value=[copy.deepcopy(APPROVED)]):
            food=expanded_matches("paneer")[0]
            self.assertEqual(food["food_id"],"IFCT-L003")
            self.assertEqual(expanded_matches("plain paneer"),[food])
            self.assertEqual(expanded_matches("indian paneer"),[food])
            n=food["nutrients_per_100g"]
            self.assertEqual(n["calories"],round(1278/4.184,3))
            self.assertEqual(n["protein"],18.86)
            self.assertEqual(n["carbs"],2.41)
            self.assertEqual(n["fats"],24.78)
            self.assertEqual(n["sodium_mg"],18.04)
            self.assertEqual(n["saturated_fat_g"],8.851)
            self.assertIsNone(n["fibre"])
            self.assertIsNone(n["total_sugars_g"])
            calc=self.client.post("/api/nutrition/lookup-calculate",json={"food_id":"IFCT-L003","grams":200})
            self.assertEqual(calc.status_code,200)
            reply,chat=expanded_answer("macros in 200 g paneer","paneer",None)
            self.assertEqual(calc.json()["nutrients"],chat["nutrients"])
            self.assertEqual(chat["nutrients"]["protein"],37.72)
            self.assertEqual(chat["source"],calc.json()["food"]["source"])
            self.assertIn("ICMR-National Institute of Nutrition",reply)
            self.assertNotIn("USDA carbohydrate",reply)
            self.assertIn("available carbohydrate",reply)
            self.assertIsNone(chat["nutrients"]["total_sugars_g"])
            _,query=expanded_answer("protein in 200 g paneer","paneer",("protein","protein_per_100g","g"))
            self.assertEqual(query["value"],37.72)


if __name__=="__main__":
    unittest.main()
