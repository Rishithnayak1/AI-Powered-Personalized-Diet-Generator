"""Run the Phase 6 classifier evaluation on a separate, labelled dataset.

The rows below are reviewer-authored synthetic prompts, not production user
conversations. They are deliberately kept outside chatbot_ml.py training data.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from sklearn.metrics import accuracy_score, classification_report

from chatbot_ml import INTENTS, classify_intent_details


CASES = {
    "greeting": [
        "namaste POSHIKA", "hello there", "good evening assistant", "hey, are you available",
        "hi nutrition coach", "morning", "good to see you", "hello again", "hii bot",
        "can you hear me", "namaskaram", "hey POSHIKA", "I am back", "good afternoon",
        "hello nutrition helper", "hi there", "greetings", "are you online", "morning POSHIKA",
        "hello friend", "hey assistant", "good day", "start chat", "hi again", "namaste bot",
        "hello, let us begin",
    ],
    "nutrition_lookup": [
        "calories in 200 g rice", "protein in paneer", "how much fibre does dal have", "sodium in sambar",
        "carbs in cooked rice", "fat content of curd", "energy value of idli", "show paneer macros",
        "what is the protein amount in chicken", "nutrients in 150 g tofu", "is rice high in calories",
        "how many carbs are in chapati", "tell me the sodium value of soup", "what are the fats in egg",
        "give nutrition for 100 g lentils", "how much protein does this food contain", "calorie value of oats",
        "fibre content of apple", "macro breakdown for beans", "is paneer protein rich", "nutrition in cooked dal",
        "how much energy is in curd", "grams of fat in a dosa", "protein amount for 250 g fish", "sodium per serving",
        "what calories does this ingredient have",
    ],
    "recipe": [
        "recipe for idli", "how do I cook sambar", "show the ingredients for chapati", "prepare vegetable curry",
        "what is the method for dal", "give me paneer cooking steps", "how should I make rice", "recipe instructions for dosa",
        "teach me to cook beans", "ingredients in chicken curry", "how is curd rice prepared", "walk me through making soup",
        "show cooking instructions for tofu", "what goes into an omelette", "method for making pulao", "how to prepare oats",
        "can I see a recipe for fish", "list ingredients for salad", "how do I make roti", "cooking method for vegetables",
        "tell me how to make lentils", "recipe and preparation for upma", "what do I need for curry", "steps for cooking quinoa",
        "prepare a simple breakfast", "show me the food recipe",
    ],
    "recipe_nutrition": [
        "estimate nutrition for rice and lentils", "calculate calories in my homemade paneer dish", "macros for ingredients I cooked",
        "what nutrients did I eat from rice and oil", "estimate per serving nutrition", "break down my recipe ingredients",
        "I cooked dal with vegetables, assess it", "nutrition for a dish with tofu and rice", "calculate my homemade meal calories",
        "what did I consume from chicken and vegetables", "estimate this ingredient list", "show recipe nutrition per serving",
        "how many macros are in the meal I made", "I used oats and milk, calculate nutrients", "assess my cooked lentil dish",
        "nutrition estimate for soup ingredients", "calculate nutrients from 200 g rice and beans", "per serving values for my recipe",
        "what is the nutrition of this homemade food", "estimate calories from my ingredients", "macros in the dish I prepared",
        "break down a meal made with paneer", "evaluate my cooked ingredients", "nutrition estimate for vegetables and oil",
        "calculate the food I made", "ingredient nutrition for my meal",
    ],
    "generate_plan": [
        "generate my weekly plan", "create a seven day timetable", "make a complete menu", "plan all my meals",
        "build my food schedule", "prepare a full diet plan", "show my weekly meal timetable", "start a fresh meal plan",
        "arrange meals for the next week", "design a seven day menu", "create my diet schedule", "generate a full week of food",
        "I need a weekly timetable", "make meals for every day", "prepare my personalized menu", "plan breakfast lunch and dinner",
        "give me a new weekly diet", "build a complete meal schedule", "organize my meals this week", "generate the full plan",
        "create my food calendar", "make a timetable using my profile", "plan my meals for seven days", "show a new weekly menu",
        "set up my diet timetable", "I want a complete food plan",
    ],
    "replace_meal": [
        "replace Saturday lunch", "swap Monday dinner", "change Tuesday breakfast", "find another Friday snack",
        "give me a vegetarian option for lunch", "replace the meal in my timetable", "I dislike the Wednesday dinner",
        "substitute my breakfast", "change Saturday lunch to vegetarian", "swap tomorrow's breakfast", "update my planned dinner",
        "find a different meal for Sunday", "replace lunch with a high fibre option", "make Saturday vegetarian", "change the food scheduled tonight",
        "give me another option for dinner", "modify the snack on Thursday", "replace my non vegetarian lunch", "swap the meal without exceeding sodium",
        "I need a different dish for Tuesday lunch", "change my meal plan", "find a replacement for breakfast", "replace dinner under 500 calories",
        "make the planned meal higher in protein", "switch Saturday lunch to veg", "choose another scheduled food",
    ],
    "help": [
        "what can you do", "how do I use this chatbot", "show me examples", "which questions can I ask",
        "help with my meal plan", "explain the available commands", "guide me through POSHIKA", "what features are supported",
        "how can you help with nutrition", "give me sample prompts", "where should I start", "show chatbot instructions",
        "can you explain the options", "what actions are available", "help me ask a food question", "how does this assistant work",
        "tell me the chat commands", "I need help using the planner", "what can be checked here", "give guidance for the chat",
        "help me understand the timetable", "how do I request a replacement", "what information can you provide", "show me how to ask about recipes",
        "I need usage help", "can you guide me",
    ],
    "unsupported": [
        "what is the weather today", "write a poem", "book a train ticket", "send a message to my friend",
        "who won yesterday's match", "tell me the latest news", "play a song", "open my email",
        "what is the stock price", "translate this sentence", "set an alarm", "find a hotel",
        "call my doctor", "order groceries", "show a movie trailer", "what is the capital of France",
        "schedule a meeting", "give me a joke", "search social media", "reserve a restaurant",
        "calculate my taxes", "find a flight", "turn on the lights", "write a letter", "look up a phone number",
        "tell me a sports score",
    ],
}


def main() -> None:
    rows = [{"text": text, "intent": intent, "source": "reviewer-authored synthetic; not real user conversations"}
            for intent, texts in CASES.items() for text in texts]
    assert len(rows) == 208, len(rows)
    expected = [row["intent"] for row in rows]
    predictions, confidences, latencies = [], [], []
    for row in rows:
        start = time.perf_counter_ns()
        predicted, confidence, _, _ = classify_intent_details(row["text"])
        latencies.append((time.perf_counter_ns() - start) / 1_000_000)
        predictions.append(predicted)
        confidences.append(confidence)
    report = classification_report(expected, predictions, labels=list(INTENTS), output_dict=True, zero_division=0)
    bins = []
    for lower in (0.0, 0.2, 0.4, 0.6, 0.8):
        selected = [i for i, value in enumerate(confidences) if lower <= value < lower + 0.2 or (lower == 0.8 and value <= 1.0)]
        if selected:
            bins.append({"lower": lower, "upper": lower + 0.2, "count": len(selected), "confidence": sum(confidences[i] for i in selected) / len(selected), "accuracy": sum(expected[i] == predictions[i] for i in selected) / len(selected)})
    output = Path(__file__).resolve().parent.parent / "reports" / "phase6_independent_208"
    output.mkdir(parents=True, exist_ok=True)
    (output / "dataset.jsonl").write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n", encoding="utf-8")
    (output / "report.json").write_text(json.dumps({
        "dataset_size": len(rows), "dataset_source": "reviewer-authored synthetic; not real user conversations",
        "accuracy": accuracy_score(expected, predictions), "macro_f1": report["macro avg"]["f1-score"],
        "weighted_f1": report["weighted avg"]["f1-score"], "clarification_proxy_rate_below_0_55": sum(v < 0.55 for v in confidences) / len(confidences),
        "mean_latency_ms": sum(latencies) / len(latencies), "p95_latency_ms": sorted(latencies)[int(len(latencies) * .95) - 1],
        "confidence_bins": bins, "classification_report": report,
    }, indent=2), encoding="utf-8")
    print(json.dumps({"dataset_size": len(rows), "accuracy": accuracy_score(expected, predictions), "macro_f1": report["macro avg"]["f1-score"], "weighted_f1": report["weighted avg"]["f1-score"], "clarification_proxy_rate": sum(v < 0.55 for v in confidences) / len(confidences), "mean_latency_ms": sum(latencies) / len(latencies), "p95_latency_ms": sorted(latencies)[int(len(latencies) * .95) - 1]}))


if __name__ == "__main__":
    main()
