"""Evaluate deterministic chatbot entity extraction on held-out labels.

Cases are reviewer-authored synthetic examples, not real user conversations and
are separate from the intent training/evaluation corpora.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from chatbot import extract_chat_entities


CASES = [
    ("protein in 200 g paneer", {"food": "paneer", "quantity_g": 200, "unit": "g", "nutrient": "protein"}),
    ("what about 1.5 kg rice", {"food": None, "quantity_g": 1500, "unit": "kg", "nutrient": None}),
    ("Replace Saturday lunch with at least 25g protein", {"day_index": 5, "meal": "lunch", "dietary_preference": None, "nutrient": "protein", "bounds": {"protein_min": 25.0}}),
    ("Replace tomorrow's breakfast with a vegetarian option", {"meal": "breakfast", "dietary_preference": "vegetarian"}),
    ("Give me dinner under 500 calories", {"meal": "dinner", "bounds": {"calories_max": 500.0}}),
    ("Make Friday snacks non-vegetarian", {"day_index": 4, "meal": "snacks", "dietary_preference": "non_vegetarian"}),
    ("How much sodium is in 100 gm brown rice?", {"food": None, "quantity_g": 100, "unit": "gm", "nutrient": "sodium"}),
    ("What about 150g?", {"quantity_g": 150, "unit": "g", "contextual_reference": True}),
    ("include it in tomorrow's lunch", {"food": "paneer", "day_index": None, "meal": "lunch", "contextual_reference": True}),
    ("replace Monday dinner below 10 g fat", {"day_index": 0, "meal": "dinner", "bounds": {"fat_max": 10.0}}),
    ("create a weekly timetable", {}),
    ("replace Sunday breakfast with a high fibre option", {"day_index": 6, "meal": "breakfast"}),
    ("calories in 2 kilograms oats", {"food": None, "quantity_g": 2000, "unit": "kilograms", "nutrient": "calories"}),
    ("sodium less than 1500 mg for Saturday lunch", {"day_index": 5, "meal": "lunch", "bounds": {"sodium_max": 1500.0}}),
    ("protein at least 30 g in dinner", {"meal": "dinner", "nutrient": "protein", "bounds": {"protein_min": 30.0}}),
    ("swap Tuesday lunch for veg", {"day_index": 1, "meal": "lunch", "dietary_preference": "vegetarian"}),
]


FIELDS = ("food", "quantity_g", "unit", "nutrient", "day_index", "meal", "dietary_preference", "bounds", "contextual_reference")


def main() -> None:
    results = []
    counts = {field: {"tp": 0, "fp": 0, "fn": 0} for field in FIELDS}
    complete = 0
    for text, expected in CASES:
        actual = extract_chat_entities(text, {"last_food": "paneer"} if re.search(r"\bit\b", text.casefold()) else None)
        row_ok = True
        for field in FIELDS:
            gold_present = field in expected
            pred_present = field in actual and actual[field] not in (None, {}, "", False)
            correct = gold_present and pred_present and actual[field] == expected[field]
            if correct:
                counts[field]["tp"] += 1
            elif pred_present:
                counts[field]["fp"] += 1
                row_ok = False
            elif gold_present:
                counts[field]["fn"] += 1
                row_ok = False
        complete += row_ok
        results.append({"text": text, "expected": expected, "actual": actual, "complete_match": row_ok})
    metrics = {}
    for field, count in counts.items():
        precision = count["tp"] / (count["tp"] + count["fp"]) if count["tp"] + count["fp"] else 1.0
        recall = count["tp"] / (count["tp"] + count["fn"]) if count["tp"] + count["fn"] else 1.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        metrics[field] = {"precision": precision, "recall": recall, "f1": f1, **count}
    output = Path(__file__).resolve().parent.parent / "reports" / "phase7_entities"
    output.mkdir(parents=True, exist_ok=True)
    (output / "dataset.jsonl").write_text("\n".join(json.dumps({"text": text, "expected": expected, "source": "reviewer-authored synthetic; not real user conversations"}) for text, expected in CASES) + "\n", encoding="utf-8")
    report = {"dataset_size": len(CASES), "source": "reviewer-authored synthetic; not real user conversations", "complete_query_accuracy": complete / len(CASES), "entity_metrics": metrics, "cases": results}
    (output / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"dataset_size": len(CASES), "complete_query_accuracy": report["complete_query_accuracy"], "entity_metrics": metrics}))


if __name__ == "__main__":
    main()
