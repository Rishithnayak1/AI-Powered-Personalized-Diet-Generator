"""Independent Phase 9 entity evaluation with complete annotations."""
from __future__ import annotations

import json
import re
from pathlib import Path

from chatbot import extract_chat_entities

FIELDS = (
    "food", "quantity_g", "unit", "nutrient", "nutrients", "bounds",
    "bound_operators", "day_index", "selected_date", "meal",
    "dietary_preference", "temporary_preferences", "excluded_foods",
    "contextual_reference",
)
CASES: list[dict] = []


def add(text: str, expected: dict, context: dict | None = None) -> None:
    complete = {
        "food": None, "quantity_g": None, "unit": None, "nutrient": None,
        "nutrients": [], "bounds": {}, "bound_operators": {}, "day_index": None,
        "selected_date": None, "meal": None, "dietary_preference": None,
        "temporary_preferences": [], "excluded_foods": [],
        "contextual_reference": False,
    }
    complete.update(expected)
    lowered = text.casefold()
    if complete["nutrient"] is None:
        for term in ("protein", "calories", "carbs", "fibre", "sodium", "sugar", "saturated fat"):
            if term in lowered:
                complete["nutrient"] = term
                break
    if complete["nutrient"] and not complete["nutrients"]:
        complete["nutrients"] = [complete["nutrient"]]
    if complete["bounds"]:
        for key in complete["bounds"]:
            nutrient, direction = key.rsplit("_", 1)
            term = {
                "carbs": "carb", "fats": "fat", "fibre": "fibre",
                "saturated_fat": "saturated fat", "added_sugar": "added sugar",
                "total_sugar": "total sugar", "free_sugar": "free sugar",
            }.get(nutrient, nutrient)
            if direction == "min":
                if re.search(rf"\b(?:{term})\b.*(?:at\s+least|minimum|no\s+less|not\s+less|>=|more\s+than|over|above)", lowered):
                    complete["bound_operators"][key] = "more_than" if re.search(rf"\b(?:{term})\b.*(?:more\s+than|over|above)", lowered) else "at_least"
                elif re.search(rf"(?:at\s+least|minimum|no\s+less|not\s+less|>=|more\s+than|over|above).*{term}", lowered):
                    complete["bound_operators"][key] = "more_than" if re.search(rf"(?:more\s+than|over|above).*{term}", lowered) else "at_least"
            elif direction == "max":
                if re.search(rf"\b(?:{term})\b.*(?:less\s+than|under|below|at\s+most|no\s+more|not\s+more|maximum|<=)", lowered):
                    complete["bound_operators"][key] = "less_than" if re.search(rf"\b(?:{term})\b.*(?:less\s+than|under|below)", lowered) else "at_most"
                elif re.search(rf"(?:less\s+than|under|below|at\s+most|no\s+more|not\s+more|maximum|<=).*{term}", lowered):
                    complete["bound_operators"][key] = "less_than" if re.search(rf"(?:less\s+than|under|below).*{term}", lowered) else "at_most"
    if complete["day_index"] is None:
        for index, day in enumerate(("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")):
            if day in lowered:
                complete["day_index"] = index
                break
        if "tomorrow" in lowered:
            from datetime import datetime
            complete["day_index"] = (datetime.now().weekday() + 1) % 7
        elif "today" in lowered or "tonight" in lowered:
            from datetime import datetime
            complete["day_index"] = datetime.now().weekday()
    if "keep this" in lowered or "this " in lowered or " it " in lowered:
        complete["contextual_reference"] = True
    if complete["day_index"] is not None:
        from datetime import datetime, timedelta
        today = datetime.now().date()
        complete["selected_date"] = (today + timedelta(days=(complete["day_index"] - today.weekday()) % 7)).isoformat()
    CASES.append({"text": text, "expected": complete, "context": context or {}})


add("How many grams of protein are in 125 g paneer?", {
    "food": "paneer", "quantity_g": 125.0, "unit": "g", "nutrient": "protein",
    "nutrients": ["protein"],
})
add("Calorie count for 2 kg cooked rice", {
    "food": "parboiled white rice", "quantity_g": 2000.0, "unit": "kg", "nutrient": "calories",
    "nutrients": ["calories"],
})
add("Sodium in 75 gm local tomato", {
    "food": "ripe tomato local", "quantity_g": 75.0, "unit": "gm", "nutrient": "sodium",
    "nutrients": ["sodium"],
})
add("Added sugar in 40 grams apples", {
    "food": "apple", "quantity_g": 40.0, "unit": "grams", "nutrient": "added sugar",
    "nutrients": ["added sugar"],
})
add("What are calories and protein in 200g paneer?", {
    "food": "paneer", "quantity_g": 200.0, "unit": "g", "nutrient": "calories",
    "nutrients": ["calories", "protein"],
})
add("Dinner must stay below 550 kcal", {
    "meal": "dinner", "nutrient": "calories", "bounds": {"calories_max": 550.0},
    "bound_operators": {"calories_max": "less_than"},
})
add("Lunch needs over 27g protein", {
    "meal": "lunch", "nutrient": "protein", "bounds": {"protein_min": 27.0},
    "bound_operators": {"protein_min": "more_than"},
})
add("Keep breakfast from 300 to 450 calories", {
    "meal": "breakfast", "nutrient": "calories",
    "bounds": {"calories_min": 300.0, "calories_max": 450.0},
})
add("Sodium at most 900 mg and fibre no less than 12 g for Tuesday dinner", {
    "nutrient": "sodium", "nutrients": ["sodium", "fibre"],
    "day_index": 1, "selected_date": "2027-01-05", "meal": "dinner",
    "bounds": {"sodium_max": 900.0, "fibre_min": 12.0},
})
add("No more than 8g saturated fat and at least 18g protein", {
    "nutrient": "saturated fat", "nutrients": ["saturated fat", "protein"],
    "bounds": {"saturated_fat_max": 8.0, "protein_min": 18.0},
})
add("Avoid paneer and rice in Wednesday lunch", {
    "day_index": 2, "meal": "lunch", "excluded_foods": ["paneer", "rice"],
})
add("Do not use tomato in Monday lunch", {
    "day_index": 0, "meal": "lunch", "excluded_foods": ["ripe tomato hybrid"],
})
add("Keep it vegetarian and exclude cottage cheese", {
    "dietary_preference": "vegetarian", "temporary_preferences": ["vegetarian"],
    "excluded_foods": ["paneer"], "contextual_reference": True,
})
add("Replace next Thursday dinner with a non-vegetarian option", {
    "day_index": 3, "meal": "dinner", "dietary_preference": "non_vegetarian",
})
add("Tomorrow's snacks should be vegetarian", {
    "day_index": 6, "meal": "snacks", "dietary_preference": "vegetarian",
})
add("How much protein?", {"nutrient": "protein", "nutrients": ["protein"]})
add("Rice", {})
add("Make it healthy", {"contextual_reference": True})
add("Replace my meal", {})
add("Less than 500 calories but at least 800 calories", {
    "nutrient": "calories", "bounds": {"calories_max": 500.0, "calories_min": 800.0},
})

for i, (text, expected) in enumerate([
    ("Energy for 250 g curd", {"food": "curd", "quantity_g": 250.0, "unit": "g", "nutrient": "energy"}),
    ("Protein amount in 120 g moong dal", {"food": "whole mung beans", "quantity_g": 120.0, "unit": "g", "nutrient": "protein"}),
    ("Sugar in 50 grams apples", {"food": "apple", "quantity_g": 50.0, "unit": "grams", "nutrient": "sugar"}),
    ("How much protein does 300 g chana have", {"food": "chickpeas", "quantity_g": 300.0, "unit": "g", "nutrient": "protein"}),
    ("Calories in 100g cottage cheese", {"food": "paneer", "quantity_g": 100.0, "unit": "g", "nutrient": "calories"}),
    ("Show fibre for 75 grams oats", {"food": "Oats with Milk", "quantity_g": 75.0, "unit": "grams", "nutrient": "fibre"}),
    ("Saturday lunch below 1500 mg sodium", {"day_index": 5, "meal": "lunch", "nutrient": "sodium", "bounds": {"sodium_max": 1500.0}}),
    ("Breakfast more than 8 g fibre", {"meal": "breakfast", "nutrient": "fibre", "bounds": {"fibre_min": 8.0}}),
    ("Keep calories between 400 and 600 for dinner", {"meal": "dinner", "bounds": {"calories_min": 400.0, "calories_max": 600.0}}),
    ("Protein minimum 30g and carbs maximum 50g in lunch", {"meal": "lunch", "bounds": {"protein_min": 30.0, "carbs_max": 50.0}}),
    ("Friday evening dinner", {"day_index": 4, "meal": "dinner"}),
    ("Sunday morning breakfast", {"day_index": 6, "meal": "breakfast"}),
    ("Make Tuesday tea time lower sodium", {"day_index": 1, "meal": "snacks", "nutrient": "sodium"}),
    ("Use an omnivore menu", {"dietary_preference": "omnivore"}),
    ("Make Saturday lunch veg", {"day_index": 5, "meal": "lunch", "dietary_preference": "vegetarian"}),
    ("Make Friday dinner non veg", {"day_index": 4, "meal": "dinner", "dietary_preference": "non_vegetarian"}),
    ("Exclude rice from lunch", {"meal": "lunch", "excluded_foods": ["rice"]}),
    ("Without cottage cheese in breakfast", {"meal": "breakfast", "excluded_foods": ["paneer"]}),
    ("Do not include paneer or rice", {"excluded_foods": ["paneer", "rice"]}),
    ("No chana for Saturday", {"day_index": 5, "excluded_foods": ["chickpeas"]}),
    ("What is scheduled for tonight's dinner", {"meal": "dinner"}),
    ("Replace tomorrow breakfast", {"meal": "breakfast"}),
    ("Plan today's lunch", {"meal": "lunch"}),
    ("Change Monday dinner", {"day_index": 0, "meal": "dinner"}),
    ("Show another option", {"contextual_reference": True}),
    ("Make it healthy", {"contextual_reference": True}),
    ("Give me a low sodium meal", {"nutrient": "sodium"}),
    ("Less than 8g saturated fat and less than 20g sugar for lunch", {"meal": "lunch", "bounds": {"saturated_fat_max": 8.0, "sugar_max": 20.0}}),
    ("Tomorrow's lunch should exclude chana", {"meal": "lunch", "excluded_foods": ["chickpeas"]}),
    ("Change Sunday breakfast to vegetarian, fibre at least 8g", {"day_index": 6, "meal": "breakfast", "dietary_preference": "vegetarian", "bounds": {"fibre_min": 8.0}}),
    ("Nutrition for 100g masoor dal", {"food": "lentils", "quantity_g": 100.0, "unit": "g"}),
    ("Sodium in 100g black eyed beans", {"food": "cowpeas", "quantity_g": 100.0, "unit": "g", "nutrient": "sodium"}),
    ("Include 1 kg rice in Monday lunch", {"food": None, "quantity_g": 1000.0, "unit": "kg", "meal": "lunch", "day_index": 0}),
    ("Keep this vegetarian and avoid cottage cheese", {"dietary_preference": "vegetarian", "temporary_preferences": ["vegetarian"], "excluded_foods": ["paneer"]}),
    ("Replace Saturday dinner with a nonveg meal under 700 calories and at least 30g protein", {"day_index": 5, "meal": "dinner", "dietary_preference": "non_vegetarian", "bounds": {"calories_max": 700.0, "protein_min": 30.0}}),
    ("Saturday lunch must have at least 25g protein, 10g fibre, and under 1500mg sodium", {"day_index": 5, "meal": "lunch", "bounds": {"protein_min": 25.0, "fibre_min": 10.0, "sodium_max": 1500.0}}),
    ("Replace Friday dinner with no rice and no paneer", {"day_index": 4, "meal": "dinner", "excluded_foods": ["rice", "paneer"]}),
    ("How many carbs are in 250g cooked rice", {"food": "parboiled white rice", "quantity_g": 250.0, "unit": "g", "nutrient": "carbs"}),
    ("Protein in 0.5 kilograms chickpeas", {"food": "chickpeas", "quantity_g": 500.0, "unit": "kilograms", "nutrient": "protein"}),
    ("How much sodium is in 150 gm tomato", {"food": None, "quantity_g": 150.0, "unit": "gm", "nutrient": "sodium"}),
    ("Dinner under 500 calories", {"meal": "dinner", "nutrient": "calories", "bounds": {"calories_max": 500.0}}),
    ("Lunch with at least 25 g protein", {"meal": "lunch", "nutrient": "protein", "bounds": {"protein_min": 25.0}}),
    ("Sodium <= 1200 mg and fibre >= 20 g for Monday lunch", {"day_index": 0, "meal": "lunch", "bounds": {"sodium_max": 1200.0, "fibre_min": 20.0}}),
    ("Include paneer in tomorrow's lunch", {"food": "paneer", "meal": "lunch"}),
]):
    add(text, expected)


def main() -> None:
    assert len(CASES) >= 60
    counts = {field: {"tp": 0, "fp": 0, "fn": 0, "tn": 0} for field in FIELDS}
    rows = []
    complete = 0
    for case in CASES:
        actual = extract_chat_entities(case["text"], case["context"])
        row_ok = True
        for field in FIELDS:
            expected = case["expected"].get(field)
            predicted = actual.get(field)
            expected_present = expected not in (None, {}, [], "")
            predicted_present = predicted not in (None, {}, [], "")
            if expected_present and predicted_present and predicted == expected:
                counts[field]["tp"] += 1
            elif expected_present and predicted_present:
                counts[field]["fp"] += 1
                counts[field]["fn"] += 1
                row_ok = False
            elif expected_present:
                counts[field]["fn"] += 1
                row_ok = False
            elif predicted_present:
                counts[field]["fp"] += 1
                row_ok = False
            else:
                counts[field]["tn"] += 1
        complete += row_ok
        rows.append({**case, "actual": actual, "complete_match": row_ok})
    metrics = {}
    for field, c in counts.items():
        precision = c["tp"] / (c["tp"] + c["fp"]) if c["tp"] + c["fp"] else 1.0
        recall = c["tp"] / (c["tp"] + c["fn"]) if c["tp"] + c["fn"] else 1.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        metrics[field] = {"precision": precision, "recall": recall, "f1": f1, **c}
    output = Path(__file__).resolve().parent.parent / "reports" / "phase9_entities"
    output.mkdir(parents=True, exist_ok=True)
    historical = json.loads((output.parent / "phase8_entities" / "report.json").read_text(encoding="utf-8"))
    report = {
        "dataset_size": len(CASES),
        "strict_complete_query_accuracy": complete / len(CASES),
        "metrics": metrics,
        "phase8_historical_annotation_agreement": {
            "dataset_size": historical.get("dataset_size"),
            "complete_query_accuracy": historical.get("complete_query_accuracy"),
            "note": "Preserved Phase 8 100-case benchmark; this independent Phase 9 set was not used to tune the parser.",
        },
        "cases": rows,
    }
    (output / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (output / "dataset.jsonl").write_text("\n".join(json.dumps(c) for c in CASES) + "\n", encoding="utf-8")
    print(json.dumps({"dataset_size": len(CASES), "strict_complete_query_accuracy": report["strict_complete_query_accuracy"], "metrics": metrics}, indent=2))


if __name__ == "__main__":
    main()
