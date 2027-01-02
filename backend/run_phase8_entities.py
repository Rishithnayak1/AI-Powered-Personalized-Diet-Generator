"""Evaluate the Phase 8 structured entity parser on a held-out 100-case set.

The cases are reviewer-authored synthetic examples, separate from intent
training and the historical 16-case Phase 7 benchmark. Gold labels contain
only entities asserted by that utterance; extra structured output is not a
false positive unless the utterance asserted that field incorrectly.
"""
from __future__ import annotations

import json
from pathlib import Path

from chatbot import extract_chat_entities


CASES: list[dict] = []


def add(text: str, expected: dict, context: dict | None = None, category: str = "general") -> None:
    CASES.append({"text": text, "expected": expected, "context": context or {}, "category": category})


# Single-entity and quantity-based nutrition requests.
for text, expected in [
    ("protein in 200 g paneer", {"food": "paneer", "quantity_g": 200.0, "unit": "g", "nutrient": "protein"}),
    ("calories in 1 kg paneer", {"food": "paneer", "quantity_g": 1000.0, "unit": "kg", "nutrient": "calories"}),
    ("how much sodium is in 150 gm tomato", {"food": None, "quantity_g": 150.0, "unit": "gm", "nutrient": "sodium"}),
    ("show fibre for 75 grams oats", {"food": "Oats with Milk", "quantity_g": 75.0, "unit": "grams", "nutrient": "fibre"}),
    ("what are the carbs in 2 kilograms rice", {"quantity_g": 2000.0, "unit": "kilograms", "nutrient": "carbs"}),
    ("fat in 100g cottage cheese", {"food": "paneer", "quantity_g": 100.0, "unit": "g", "nutrient": "fat"}),
    ("energy for 250 g curd", {"quantity_g": 250.0, "unit": "g", "nutrient": "energy"}),
    ("protein amount in 120 g moong dal", {"food": "whole mung beans", "quantity_g": 120.0, "unit": "g", "nutrient": "protein"}),
    ("sugar in 50 grams apples", {"food": "apple", "quantity_g": 50.0, "unit": "grams", "nutrient": "sugar"}),
    ("how much protein does 300 g chana have", {"food": "chickpeas", "quantity_g": 300.0, "unit": "g", "nutrient": "protein"}),
]:
    add(text, expected, category="quantity_nutrition")

# Bounds, including multiple constraints and contradictory bounds.
for text, expected in [
    ("dinner under 500 calories", {"meal": "dinner", "nutrient": "calories", "bounds": {"calories_max": 500.0}}),
    ("lunch with at least 25 g protein", {"meal": "lunch", "nutrient": "protein", "bounds": {"protein_min": 25.0}}),
    ("Saturday lunch below 1500 mg sodium", {"day_index": 5, "meal": "lunch", "nutrient": "sodium", "bounds": {"sodium_max": 1500.0}}),
    ("breakfast more than 8 g fibre", {"meal": "breakfast", "nutrient": "fibre", "bounds": {"fibre_min": 8.0}}),
    ("dinner less than 12 g fat and at least 30 g protein", {"meal": "dinner", "bounds": {"fat_max": 12.0, "protein_min": 30.0}}),
    ("Saturday lunch at least 25g protein and under 500 calories", {"day_index": 5, "meal": "lunch", "bounds": {"protein_min": 25.0, "calories_max": 500.0}}),
    ("keep calories between 400 and 600 for dinner", {"meal": "dinner", "bounds": {"calories_min": 400.0, "calories_max": 600.0}}),
    ("sodium <= 1200 mg and fibre >= 20 g for Monday lunch", {"day_index": 0, "meal": "lunch", "bounds": {"sodium_max": 1200.0, "fibre_min": 20.0}}),
    ("not more than 15 g added sugar and more than 20 g protein", {"bounds": {"sugar_max": 15.0, "protein_min": 20.0}}),
    ("saturated fat under 10 g, calories below 700 at dinner", {"meal": "dinner", "bounds": {"saturated_fat_max": 10.0, "calories_max": 700.0}}),
    ("protein minimum 30g and carbs maximum 50g in lunch", {"meal": "lunch", "bounds": {"protein_min": 30.0, "carbs_max": 50.0}}),
    ("fibre at least 10 g but less than 30 g in breakfast", {"meal": "breakfast", "bounds": {"fibre_min": 10.0, "fibre_max": 30.0}}),
    ("calories greater than 300 and under 800", {"nutrient": "calories", "bounds": {"calories_min": 300.0, "calories_max": 800.0}}),
    ("fat below 20g and sodium below 1000mg for Friday dinner", {"day_index": 4, "meal": "dinner", "bounds": {"fat_max": 20.0, "sodium_max": 1000.0}}),
    ("at least 40 g protein for tomorrow's lunch", {"meal": "lunch", "bounds": {"protein_min": 40.0}}),
]:
    add(text, expected, category="constraints")

# Spelling variations, verified aliases, and regional terms.
for text, expected in [
    ("protein in 200g panneer", {"food": "paneer", "quantity_g": 200.0, "unit": "g", "nutrient": "protein"}),
    ("calories in 100g cottage cheese", {"food": "paneer", "quantity_g": 100.0, "unit": "g", "nutrient": "calories"}),
    ("protein in 100g moong", {"food": "whole mung beans", "quantity_g": 100.0, "unit": "g", "nutrient": "protein"}),
    ("calories in 100g channa", {"food": "chickpeas", "quantity_g": 100.0, "unit": "g", "nutrient": "calories"}),
    ("protein in 100g rajma", {"food": "red kidney beans", "quantity_g": 100.0, "unit": "g", "nutrient": "protein"}),
    ("nutrition in 100g local tomato", {"food": "ripe tomato local", "quantity_g": 100.0, "unit": "g"}),
    ("show calories in 100g Oats with Milk", {"food": "Oats with Milk", "quantity_g": 100.0, "unit": "g", "nutrient": "calories"}),
    ("what is the protein in 100g green gram", {"food": "whole mung beans", "quantity_g": 100.0, "unit": "g", "nutrient": "protein"}),
    ("how much protein in 100g garbanzo", {"food": "chickpeas", "quantity_g": 100.0, "unit": "g", "nutrient": "protein"}),
    ("nutrition for 100g tomato", {"food": "ripe tomato hybrid", "quantity_g": 100.0, "unit": "g"}),
]:
    add(text, expected, category="aliases_and_spelling")

# Relative dates and meal normalization.
for text, expected in [
    ("replace tomorrow breakfast", {"meal": "breakfast"}),
    ("plan today's lunch", {"meal": "lunch"}),
    ("change Monday dinner", {"day_index": 0, "meal": "dinner"}),
    ("make Tuesday tea time lower sodium", {"day_index": 1, "meal": "snacks", "nutrient": "sodium"}),
    ("Saturday snacks", {"day_index": 5, "meal": "snacks"}),
    ("Sunday morning breakfast", {"day_index": 6, "meal": "breakfast"}),
    ("Friday evening dinner", {"day_index": 4, "meal": "dinner"}),
    ("include paneer in tomorrow's lunch", {"food": "paneer", "meal": "lunch"}),
    ("schedule oats for next Monday breakfast", {"food": None, "meal": "breakfast"}),
    ("what is scheduled for tonight's dinner", {"meal": "dinner"}),
]:
    add(text, expected, category="dates_and_meals")

# Preferences, exclusions, and negation.
for text, expected in [
    ("keep it vegetarian for this request", {"dietary_preference": "vegetarian", "temporary_preferences": ["vegetarian"]}),
    ("keep this non-vegetarian", {"dietary_preference": "non_vegetarian", "temporary_preferences": ["non_vegetarian"]}),
    ("make Saturday lunch veg", {"day_index": 5, "meal": "lunch", "dietary_preference": "vegetarian"}),
    ("make Friday dinner non veg", {"day_index": 4, "meal": "dinner", "dietary_preference": "non_vegetarian"}),
    ("use an omnivore menu", {"dietary_preference": "omnivore"}),
    ("avoid paneer in dinner", {"meal": "dinner", "excluded_foods": ["paneer"]}),
    ("exclude rice from lunch", {"meal": "lunch", "excluded_foods": ["parboiled white rice"]}),
    ("no chana for Saturday", {"day_index": 5, "excluded_foods": ["chickpeas"]}),
    ("without cottage cheese in breakfast", {"meal": "breakfast", "excluded_foods": ["paneer"]}),
    ("do not include paneer or rice", {"excluded_foods": ["paneer", "parboiled white rice"]}),
]:
    add(text, expected, category="preferences_and_negation")

# Contextual follow-ups.
context = {"last_food": "paneer", "last_quantity": 200.0, "last_unit": "g", "last_nutrient": "protein", "selected_meal": "lunch"}
for text, expected in [
    ("what about 150g?", {"food": "paneer", "quantity_g": 150.0, "unit": "g", "nutrient": "protein", "contextual_reference": True}),
    ("how many calories does it contain?", {"food": "paneer", "nutrient": "calories", "contextual_reference": True}),
    ("how much protein does this have?", {"food": "paneer", "nutrient": "protein", "contextual_reference": True}),
    ("include it in tomorrow's lunch", {"food": "paneer", "meal": "lunch", "contextual_reference": True}),
    ("show another option", {"contextual_reference": True}),
    ("make it lower in calories", {"food": "paneer", "nutrient": "calories", "contextual_reference": True}),
    ("keep it vegetarian", {"food": "paneer", "dietary_preference": "vegetarian", "temporary_preferences": ["vegetarian"], "contextual_reference": True}),
    ("change that to 100 grams", {"food": "paneer", "quantity_g": 100.0, "unit": "grams", "contextual_reference": True}),
    ("does it fit tomorrow's dinner?", {"food": "paneer", "meal": "dinner", "contextual_reference": True}),
    ("cancel this proposal", {"contextual_reference": True}),
]:
    add(text, expected, context=context, category="multi_turn")

# Ambiguous, unsupported, and contradictory requests must expose uncertainty.
for text, expected in [
    ("show another option", {"contextual_reference": True}),
    ("replace my meal", {}),
    ("how much protein?", {"nutrient": "protein"}),
    ("give me a low sodium meal", {"nutrient": "sodium"}),
    ("rice", {}),
    ("make it healthy", {}),
    ("less than 500 calories but at least 800 calories", {"nutrient": "calories", "bounds": {"calories_max": 500.0, "calories_min": 800.0}}),
    ("no more than 10g fat and no less than 30g protein", {"bounds": {"fat_max": 10.0, "protein_min": 30.0}}),
    ("replace tomorrow's lunch with a high fibre vegetarian option", {"meal": "lunch", "dietary_preference": "vegetarian", "nutrient": "fibre"}),
    ("make Saturday dinner vegetarian, under 600 calories, over 25g protein", {"day_index": 5, "meal": "dinner", "dietary_preference": "vegetarian", "bounds": {"calories_max": 600.0, "protein_min": 25.0}}),
]:
    add(text, expected, category="ambiguity_and_conflict")

# Additional compound requests covering planner-facing combinations.
for text, expected in [
    ("replace Monday lunch with vegetarian food under 600 calories", {"day_index": 0, "meal": "lunch", "dietary_preference": "vegetarian", "bounds": {"calories_max": 600.0}}),
    ("replace Tuesday dinner with at least 35g protein and less than 900mg sodium", {"day_index": 1, "meal": "dinner", "bounds": {"protein_min": 35.0, "sodium_max": 900.0}}),
    ("make tomorrow breakfast non-vegetarian with more than 20g protein", {"meal": "breakfast", "dietary_preference": "non_vegetarian", "bounds": {"protein_min": 20.0}}),
    ("keep Saturday lunch veg and fibre above 12g", {"day_index": 5, "meal": "lunch", "dietary_preference": "vegetarian", "bounds": {"fibre_min": 12.0}}),
    ("avoid paneer, keep sodium below 1000mg for dinner", {"meal": "dinner", "excluded_foods": ["paneer"], "bounds": {"sodium_max": 1000.0}}),
    ("include 150g paneer in tomorrow's lunch", {"food": "paneer", "quantity_g": 150.0, "unit": "g", "meal": "lunch"}),
    ("show a different vegetarian dinner under 500 kcal", {"meal": "dinner", "dietary_preference": "vegetarian", "bounds": {"calories_max": 500.0}}),
    ("what are calories and protein in 200g paneer", {"food": "paneer", "quantity_g": 200.0, "unit": "g", "nutrient": "calories"}),
    ("Saturday lunch must have at least 25g protein, 10g fibre, and under 1500mg sodium", {"day_index": 5, "meal": "lunch", "bounds": {"protein_min": 25.0, "fibre_min": 10.0, "sodium_max": 1500.0}}),
    ("replace Friday dinner with no rice and no paneer", {"day_index": 4, "meal": "dinner", "excluded_foods": ["parboiled white rice", "paneer"]}),
    ("how many carbs are in 250g cooked rice", {"food": "parboiled white rice", "quantity_g": 250.0, "unit": "g", "nutrient": "carbs"}),
    ("protein in 0.5 kilograms chickpeas", {"food": "chickpeas", "quantity_g": 500.0, "unit": "kilograms", "nutrient": "protein"}),
    ("make tonight's snacks vegetarian and below 300 calories", {"meal": "snacks", "dietary_preference": "vegetarian", "bounds": {"calories_max": 300.0}}),
    ("keep breakfast between 300 and 500 kcal with at least 15g protein", {"meal": "breakfast", "bounds": {"calories_min": 300.0, "calories_max": 500.0, "protein_min": 15.0}}),
    ("do not use tomato in Monday lunch", {"day_index": 0, "meal": "lunch", "excluded_foods": ["ripe tomato hybrid"]}),
    ("show an omnivore option for Saturday dinner", {"day_index": 5, "meal": "dinner", "dietary_preference": "omnivore"}),
    ("less than 8g saturated fat and less than 20g sugar for lunch", {"meal": "lunch", "bounds": {"saturated_fat_max": 8.0, "sugar_max": 20.0}}),
    ("more than 30g protein but below 50g carbs", {"nutrient": "protein", "bounds": {"protein_min": 30.0, "carbs_max": 50.0}}),
    ("tomorrow's lunch should exclude chana", {"meal": "lunch", "excluded_foods": ["chickpeas"]}),
    ("change Sunday breakfast to vegetarian, fibre at least 8g", {"day_index": 6, "meal": "breakfast", "dietary_preference": "vegetarian", "bounds": {"fibre_min": 8.0}}),
    ("nutrition for 100g masoor dal", {"food": "lentils", "quantity_g": 100.0, "unit": "g"}),
    ("sodium in 100g black eyed beans", {"food": "cowpeas", "quantity_g": 100.0, "unit": "g", "nutrient": "sodium"}),
    ("include 1 kg rice in Monday lunch", {"food": "parboiled white rice", "quantity_g": 1000.0, "unit": "kg", "meal": "lunch", "day_index": 0}),
    ("keep this vegetarian and avoid cottage cheese", {"dietary_preference": "vegetarian", "temporary_preferences": ["vegetarian"], "excluded_foods": ["paneer"]}),
    ("replace Saturday dinner with a nonveg meal under 700 calories and at least 30g protein", {"day_index": 5, "meal": "dinner", "dietary_preference": "non_vegetarian", "bounds": {"calories_max": 700.0, "protein_min": 30.0}}),
]:
    add(text, expected, category="compound_planning")


FIELDS = ("food", "quantity_g", "unit", "nutrient", "bounds", "day_index", "meal", "dietary_preference", "temporary_preferences", "excluded_foods", "contextual_reference")


def main() -> None:
    assert len(CASES) >= 100, len(CASES)
    counts = {field: {"tp": 0, "fp": 0, "fn": 0} for field in FIELDS}
    rows = []
    complete = 0
    for case in CASES:
        actual = extract_chat_entities(case["text"], case["context"])
        row_ok = True
        for field in FIELDS:
            if field not in case["expected"]:
                continue
            expected = case["expected"][field]
            predicted = actual.get(field)
            predicted_present = predicted is not None and predicted != {} and predicted != "" and predicted != [] and predicted is not False
            expected_present = expected is not None and expected != {} and expected != "" and expected != [] and expected is not False
            if predicted == expected or (not predicted_present and not expected_present):
                counts[field]["tp"] += 1
            elif predicted_present:
                counts[field]["fp"] += 1
                row_ok = False
            else:
                counts[field]["fn"] += 1
                row_ok = False
        complete += row_ok
        rows.append({**case, "actual": actual, "complete_match": row_ok})
    metrics = {}
    for field, count in counts.items():
        precision = count["tp"] / (count["tp"] + count["fp"]) if count["tp"] + count["fp"] else 1.0
        recall = count["tp"] / (count["tp"] + count["fn"]) if count["tp"] + count["fn"] else 1.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        metrics[field] = {"precision": precision, "recall": recall, "f1": f1, **count}
    output = Path(__file__).resolve().parent.parent / "reports" / "phase8_entities"
    output.mkdir(parents=True, exist_ok=True)
    (output / "dataset.jsonl").write_text("\n".join(json.dumps({k: v for k, v in case.items() if k != "context"}) for case in CASES) + "\n", encoding="utf-8")
    report = {"dataset_size": len(CASES), "source": "reviewer-authored synthetic; not real user conversations", "scoring": "only explicitly labelled fields are scored; extra safe structured fields are not penalized", "complete_query_accuracy": complete / len(CASES), "entity_metrics": metrics, "cases": rows}
    (output / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"dataset_size": len(CASES), "complete_query_accuracy": report["complete_query_accuracy"], "entity_metrics": metrics}))


if __name__ == "__main__":
    main()
