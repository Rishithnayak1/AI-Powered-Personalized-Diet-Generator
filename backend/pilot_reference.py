"""Verifiable source-backed pilot food rates for explicit offline experiments."""
from decimal import Decimal
import hashlib
import json
from pathlib import Path

from catalogue import ROOT, pilot
from personalized_constraint_engine import decimal_value

EVIDENCE = "pilot_usda_sr_legacy_evidence.json"
# USDA FDC nutrient IDs, not textual fuzzy matches.
NUTRIENTS = {
    1008: ("calories_per_100g", "kcal"),
    1003: ("protein_per_100g", "g"),
    1004: ("fats_per_100g", "g"),
    1005: ("total_carbs_per_100g", "g"),
    1079: ("fibre_per_100g", "g"),
    1093: ("sodium_mg_per_100g", "mg"),
    1258: ("saturated_fat_g_per_100g", "g"),
    2000: ("total_sugars_g_per_100g", "g"),
}
OPTIONAL_NUTRIENTS = {1257: ("trans_fat_g_per_100g", "g")}


def load_pilot_evidence(root=ROOT):
    root = Path(root)
    evidence = json.loads((root / EVIDENCE).read_text(encoding="utf-8"))
    if (evidence.get("schema_version") != 2 or evidence.get("research_only") is not True
            or evidence.get("production_enabled") is not False):
        raise ValueError("Expected disabled research pilot source register")
    original_path = root / "supplementary_foods_pilot.csv"
    if hashlib.sha256(original_path.read_bytes()).hexdigest() != evidence.get("original_pilot_sha256"):
        raise ValueError("Original pilot release differs from reviewed evidence snapshot")
    originals = pilot(root)
    by_id = {x["food_id"]: x for x in evidence["records"]}
    if len(by_id) != len(evidence["records"]) or set(by_id) != {r["food_id"] for r in originals}:
        raise ValueError("Evidence IDs do not match original pilot release")
    result = []
    for original in originals:
        e = by_id[original["food_id"]]
        if (e["fdc_id"] != int(original["fdc_id"]) or e["data_type"] != "SR Legacy"
                or e["source_url"] != original["source_url"]
                or not e["description"] or original["auto_use"] is not False
                or e["approved_recipe_ingredients"] != original["ingredients"]
                or e["approved_preparation"] != original["preparation_method"]
                or not original["ingredients"].endswith(" and water only")
                or "Exclude oil, salt, spices and gravy" not in original["preparation_method"]):
            raise ValueError("Prepared food source/recipe mismatch; review required")
        cup = e["source_cup"]
        if (cup.get("modifier") != "cup" or cup.get("amount") != 1
                or decimal_value(cup["gramWeight"],"source cup") != decimal_value(original["source_cup_g"],"pilot cup")):
            raise ValueError("Source serving mismatch")
        if not source_description_matches(e):
            raise ValueError("Unexpected SR Legacy food description")
        nutrients = {}
        for n in e["food_nutrients"]:
            num = n["nutrient"]["id"]
            if num in nutrients:
                raise ValueError("Duplicate USDA nutrient")
            nutrients[num] = n
        for num, (_, unit) in {**NUTRIENTS, **OPTIONAL_NUTRIENTS}.items():
            if num not in nutrients:
                if num in NUTRIENTS:
                    raise ValueError("Missing required USDA nutrient")
                continue
            if nutrients[num]["nutrient"]["unitName"] != unit:
                raise ValueError("Unexpected nutrient unit")
        row = dict(original)
        for num, (field, _) in NUTRIENTS.items():
            row[field] = float(decimal_value(nutrients[num]["amount"], field))
        # Preserve original USDA total carbohydrate and actual energy estimates.
        available = Decimal(str(row["total_carbs_per_100g"])) - Decimal(str(row["fibre_per_100g"]))
        if available < 0:
            raise ValueError("Invalid available-carbohydrate conversion")
        row["carbs_per_100g"] = float(available)
        row["carb_basis"] = "Available carbohydrate by difference estimate (USDA total less fibre)"
        row["macro_source_basis"] = "USDA SR Legacy exact published amounts"
        # Explicit recipe-based inference, not a missing-is-zero substitution.
        row["added_sugars_g_per_100g"] = 0.0
        row["added_sugar_basis"] = evidence["added_sugar_method"]
        row["free_sugars_g_per_100g"] = None
        row["trans_fat_g_per_100g"] = (float(decimal_value(nutrients[1257]["amount"], "trans fat"))
                                     if 1257 in nutrients else None)
        row["research_only"] = True
        row["auto_use"] = False
        row["validation_status"] = "prepared_reference_evidence_v2_research_only"
        serving = Decimal(str(row["serving_g"]))
        mapping = {"calories_per_100g":"calories_per_serving","protein_per_100g":"protein_g_per_serving",
                   "carbs_per_100g":"carbs_g_per_serving","total_carbs_per_100g":"total_carbs_g_per_serving",
                   "fats_per_100g":"fats_g_per_serving","fibre_per_100g":"fibre_g_per_serving",
                   "sodium_mg_per_100g":"sodium_mg_per_serving",
                   "saturated_fat_g_per_100g":"saturated_fat_g_per_serving",
                   "total_sugars_g_per_100g":"total_sugars_g_per_serving",
                   "added_sugars_g_per_100g":"added_sugars_g_per_serving"}
        for field, served in mapping.items():
            row[served] = float(Decimal(str(row[field])) * serving / 100)
        result.append(row)
    return result


def source_description_matches(e):
    # Lock the exact item IDs and descriptions to the seven reviewed SR Legacy foods.
    expected = {
        169759: "Rice, white, long-grain, parboiled, unenriched, cooked",
        174257: "Mung beans, mature seeds, cooked, boiled, without salt",
        172421: "Lentils, mature seeds, cooked, boiled, without salt",
        173757: "Chickpeas (garbanzo beans, bengal gram), mature seeds, cooked, boiled, without salt",
        173759: "Cowpeas, common (blackeyes, crowder, southern), mature seeds, cooked, boiled, without salt",
        174271: "Soybeans, mature cooked, boiled, without salt",
        175194: "Beans, kidney, red, mature seeds, cooked, boiled, without salt",
    }
    return expected.get(e["fdc_id"]) == e["description"]
