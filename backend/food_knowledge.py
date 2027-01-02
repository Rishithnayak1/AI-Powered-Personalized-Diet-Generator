"""Read-only, shared nutritional lookup for chatbot and calculator.

This is not a planner food loader. Supplementary data never enters load_foods().
"""
from __future__ import annotations
import csv
import math
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

DATA_PATH = Path(__file__).resolve().parents[1] / "datasets" / "chatbot_food_knowledge.csv"
# API keys match the approved catalogue's field names without the /100g suffix.
FIELDS = {
    "calories": "calories_kcal",
    "protein": "protein_g",
    "carbs": "carbohydrates_g",
    "fats": "fat_g",
    "fibre": "fibre_g",
    "sodium_mg": "sodium_mg",
    "total_sugars_g": "total_sugars_g",
    "saturated_fat_g": "saturated_fat_g",
}
UNITS = {key: "kcal" if key == "calories" else "mg" if key == "sodium_mg" else "g" for key in FIELDS}

def normalize(name: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", name.casefold()).split())

def _number(value: Any) -> float | None:
    if value is None or value == "":
        return None
    result = float(value)
    if not math.isfinite(result) or result < 0:
        raise ValueError("Invalid nutrient in nutritional reference")
    return result

@lru_cache(maxsize=1)
def expanded_foods() -> tuple[dict, ...]:
    result = []
    seen = set()
    with DATA_PATH.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        expected = {"food_id","food_name","aliases","category","preparation_state","reference_g",
                    *FIELDS.values(),"carb_basis","source_identifier","source_url","evidence_type"}
        if set(reader.fieldnames or ()) != expected:
            raise ValueError("Supplementary nutrition catalogue has an invalid schema")
        for row in reader:
            ident = row["food_id"]
            match = re.fullmatch(r"FDC-(\d+)", ident)
            if ident in seen or row["reference_g"] != "100" or not row["food_name"].strip():
                raise ValueError("Bad supplementary reference identity or basis")
            if match:
                fdc_id = match.group(1)
                if row["source_identifier"] != f"FDC {fdc_id}" or row["source_url"] != f"https://fdc.nal.usda.gov/food-details/{fdc_id}/nutrients":
                    raise ValueError("Bad FDC reference provenance")
                organization = "USDA Agricultural Research Service"
                source_extra = {}
            elif ident == "IFCT-L003":
                # Whitelist the single reviewed IFCT reference; never silently
                # treat arbitrary non-FDC rows as USDA source data.
                if (row["source_identifier"] != "IFCT 2017 L003"
                    or row["source_url"] != "https://www.nin.res.in/ebooks/IFCT2017_16122024.pdf#page=57"
                    or row["food_name"] != "Paneer"
                    or row["carb_basis"] != "Available carbohydrate by difference (IFCT Table 1)"
                    or row["fibre_g"] or row["total_sugars_g"]):
                    raise ValueError("Bad IFCT paneer provenance or unsupported nutrient value")
                organization = "ICMR-National Institute of Nutrition"
                source_extra = {
                    "additional_sources": {
                        "sodium": "https://www.nin.res.in/ebooks/IFCT2017_16122024.pdf#page=184",
                        "saturated_fat": "https://www.nin.res.in/ebooks/IFCT2017_16122024.pdf#page=260",
                        "sugar_inconsistency": "https://www.nin.res.in/ebooks/IFCT2017_16122024.pdf#page=224",
                    },
                    "notes": "Energy from 1278 kJ / 4.184. Fibre blank. Total sugars not assigned: IFCT Table 6 free sugars conflict with Table 1 available carbohydrate.",
                }
            else:
                raise ValueError("Unknown supplementary reference identity")
            seen.add(ident)
            nutrients = {key: _number(row[column]) for key,column in FIELDS.items()}
            result.append({
                "food_id": ident, "food_item": row["food_name"],
                "aliases": [x.strip() for x in row["aliases"].split("|") if x.strip()],
                "category": row["category"], "nutrients_per_100g": nutrients,
                "source": {"organization":organization,
                           "identifier":row["source_identifier"],"url":row["source_url"],
                           "preparation_state":row["preparation_state"],"basis":"per 100 g edible portion",
                           "carb_basis":row["carb_basis"],"evidence_type":row["evidence_type"], **source_extra},
                "scope": "reference_only",
            })
    if not result:
        raise ValueError("Empty supplementary nutrition catalogue")
    return tuple(result)

def expanded_matches(name: str) -> list[dict]:
    """Exact canonical or alias lookup only; never guess raw/cooked or species."""
    query = normalize(name)
    if not query:
        return []
    records = expanded_foods()
    canonical = [r for r in records if normalize(r["food_item"]) == query]
    if canonical:
        return canonical
    return [r for r in records if query in {normalize(a) for a in r["aliases"]}]

def scale_reference(food: dict, grams: float) -> dict[str, float | None]:
    """One calculation path for both callers; unavailable values stay None."""
    if not math.isfinite(grams) or not 0 < grams <= 5000:
        raise ValueError("Enter a quantity between 0 and 5000 grams.")
    return {key: None if value is None else round(value*grams/100, 3)
            for key,value in food["nutrients_per_100g"].items()}

def lookup_catalogue() -> list[dict]:
    """Combined read-only view; all planner IDs remain in the planner catalogue only.

    Exact sources stay separate rather than blending unlike recipes/carb bases.
    Legacy ingredient files remain untouched; reviewed replacements take precedence.
    """
    from food_loader import load_foods
    from ingredient_nutrition import load_ingredient_records
    result = []
    for food in load_foods():
        result.append({
            "food_id":food["food_id"], "food_item":food["food_item"], "aliases":[],
            "category":food["food_category"],"scope":"approved_recipe",
            "nutrients_per_100g":{k:_number(food.get(k+"_per_100g")) for k in FIELDS},
            "source":{"organization":"POSHIKA approved food catalogue",
                      "identifier":food["food_id"],"url":None,
                      "preparation_state":"POSHIKA recipe as catalogued",
                      "basis":"per 100 g cooked recipe",
                      "carb_basis":food.get("carb_basis","Available carbohydrate estimate"),
                      "evidence_type":food.get("validation_status","Catalogue estimate")},
        })
    # The prior undigitized IFCT-L003 placeholder stays in the historical JSON
    # but is not offered twice. Its verified record is now the shared reference.
    expanded = expanded_foods()
    superseded_ids = {r["food_id"] for r in expanded if r["food_id"] == "IFCT-L003"}
    for food in load_ingredient_records():
        if food.record_id in superseded_ids:
            continue
        result.append({
            "food_id":food.record_id, "food_item":food.canonical_name + " (legacy reference)",
            "aliases":list(food.aliases), "category":food.category, "scope":"reference_only",
            "nutrients_per_100g":{k:_number(food.nutrients.get(k)) for k in FIELDS},
            "source":{**food.source,"carb_basis":"Carbohydrate by difference" if food.source_organization.startswith("USDA") else "Source basis not digitized",
                      "evidence_type":food.verification_status},
        })
    result.extend(expanded)
    ids = [r["food_id"] for r in result]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate nutrition lookup IDs")
    return result

def calculate_lookup(food_id: str, grams: float) -> dict:
    food = next((r for r in lookup_catalogue() if r["food_id"] == food_id), None)
    if food is None:
        raise KeyError(food_id)
    return {"food":food, "grams":grams, "nutrients":scale_reference(food, grams)}

_QUANTITY = re.compile(r"(?<![\w.])([+-]?\d+(?:\.\d+)?)\s*(kg|kgs|kilograms?|g|gm|grams?)\b", re.I)
_VOLUME = re.compile(r"\d+(?:\.\d+)?\s*(?:ml|millilit(?:er|re)s?|cups?|tbsp|tsp|tablespoons?|teaspoons?)\b", re.I)

def query_matches(message: str, parsed_phrase: str, context_food: str | None = None) -> list[dict]:
    # Preserve words such as sugar and fat in actual food names after a lookup
    # preposition; existing generic parser may remove those nutrient terms.
    after = re.search(r"\b(?:in|of|for)\s+(.+)$", message, re.I)
    candidates = []
    if after:
        cleaned = _VOLUME.sub(" ", _QUANTITY.sub(" ", after.group(1)))
        cleaned = re.sub(r"^\s*(?:a|the)\s+", "", cleaned, flags=re.I)
        cleaned = re.sub(r"\s+(?:contain|contains|have|has)\s*$", "", cleaned, flags=re.I)
        candidates.append(cleaned.strip(" ?.,"))
    candidates.append(re.sub(r"\b(?:macros?|nutrients?)\b", " ", parsed_phrase, flags=re.I).strip())
    for phrase in candidates:
        matches = expanded_matches(phrase)
        if matches:
            return matches
    if context_food and (re.search(r"\b(?:it|its|this|that|same)\b", message, re.I)
                         or _QUANTITY.fullmatch(message.strip(" ?.,!"))):
        return expanded_matches(context_food)
    return []

def expanded_answer(message: str, parsed_phrase: str, metric: tuple[str, str, str] | None,
                    context_food: str | None = None, context_quantity: float | None = None):
    """Return an expanded reference response or None for unchanged legacy lookup."""
    matches = query_matches(message, parsed_phrase, context_food)
    if not matches:
        return None
    if len(matches)>1:
        choices = [r["food_item"] for r in matches]
        return ("Please specify which food preparation you mean: " + "; ".join(choices) + ".",
                {"matched":False,"choices":choices})
    food = matches[0]
    name, source = food["food_item"],food["source"]
    quantity = _QUANTITY.search(message)
    if quantity:
        grams = float(quantity.group(1)) * (1000 if quantity.group(2).casefold().startswith("k") else 1)
    elif _VOLUME.search(message):
        return ("This reference has no documented volume conversion. Please give the edible weight in grams.",
                {"matched":True,"food":name,"source":source,"needs_quantity":True,
                 "nutrient":metric[0] if metric else None})
    elif context_food == name and context_quantity is not None and re.search(r"\b(?:it|its|this|that|same)\b",message,re.I):
        grams = context_quantity
    else:
        return (f"Please provide the weight in grams or kilograms for {name}.",
                {"matched":True,"food":name,"source":source,"needs_quantity":True,
                 "nutrient":metric[0] if metric else None})
    try:
        values = scale_reference(food, grams)
    except ValueError as error:
        return str(error), {"matched":True,"food":name,"source":source,"needs_quantity":True,
                 "nutrient":metric[0] if metric else None}
    # Numeric backend results and source metadata are identical to calculator.
    all_macros = bool(re.search(r"\b(?:macros?|nutrition(?:al)? (?:values?|information|facts))\b",message,re.I))
    if metric is None or all_macros:
        keys = list(FIELDS)
    else:
        key, column, _ = metric
        keys = ["total_sugars_g" if key=="sugar" else column.removesuffix("_per_100g")]
    labels={"calories":"Calories","protein":"Protein","carbs":"Carbohydrates",
            "fats":"Total fat","fibre":"Fibre","sodium_mg":"Sodium",
            "total_sugars_g":"Total sugars","saturated_fat_g":"Saturated fat",
            "added_sugars_g":"Added sugars","free_sugars_g":"Free sugars"}
    parts = []
    for k in keys:
        v=values.get(k)
        parts.append(f"{labels.get(k,k)}: {format(v, '.3f').rstrip('0').rstrip('.')} {UNITS.get(k,'g')}" if v is not None
                     else f"{labels.get(k,k)}: not reported")
    reply = f"{name} ({grams:g} g edible portion): " + "; ".join(parts) + ". "
    source_name = "USDA FoodData Central" if food["food_id"].startswith("FDC-") else source["organization"]
    reply += f"Source: {source_name}, {source['identifier']}. {source['url']}."
    if "carbs" in keys:
        if food["food_id"].startswith("FDC-"):
            reply += " USDA carbohydrate-by-difference includes dietary fibre; this differs from POSHIKA available carbohydrate estimates."
        else:
            reply += " Carbohydrates are available carbohydrate from IFCT Table 1."
    if food["food_id"] == "IFCT-L003" and any(k in keys for k in ("total_sugars_g","free_sugars_g")):
        reply += " Sugar was not assigned because IFCT Table 6 and Table 1 carbohydrate values do not reconcile."
    data={"matched":True,"food":name,"food_id":food["food_id"],"grams":grams,
          "source":source,"nutrients":{k:values.get(k) for k in keys},
          "missing_nutrients":[k for k in keys if values.get(k) is None]}
    if len(keys)==1:
        k=keys[0]
        data.update(nutrient=k,value=values.get(k),unit=UNITS.get(k,"g"))
    return reply,data
