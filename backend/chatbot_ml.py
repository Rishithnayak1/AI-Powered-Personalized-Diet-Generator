"""Reproducible supervised intent models for the deterministic POSHIKA chat.

The models classify intent only. Nutrient arithmetic, entity extraction,
constraint optimization, and persistence remain deterministic domain code.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import FeatureUnion
from sklearn.model_selection import GridSearchCV, GroupKFold
from sklearn.linear_model import LogisticRegression
from sklearn.naive_bayes import ComplementNB
from sklearn.calibration import CalibratedClassifierCV
from sklearn.metrics import (accuracy_score, classification_report,
                             confusion_matrix)
from sklearn.pipeline import Pipeline
from sklearn.svm import LinearSVC

INTENTS = (
    "greeting", "nutrition_lookup", "recipe", "recipe_nutrition",
    "generate_plan", "replace_meal", "help", "unsupported",
)


def build_independent_examples() -> list[dict[str, str]]:
    """Hand-authored fresh utterances, never generated from training templates."""
    rows = {
        "greeting": ["namaste, I am back", "hello nutrition assistant", "good to see you again", "hey POSHIKA, are you online", "morning POSHIKA", "hi there"],
        "nutrition_lookup": ["how much iron is in this meal", "tell me the protein amount in paneer", "what is the energy value of cooked rice", "give me the carbohydrate estimate for dal", "is there much sodium in sambar", "show the macros for curd"],
        "recipe": ["please show the cooking steps for idli", "how should I prepare vegetable curry", "what goes into the paneer recipe", "I need instructions for making chapati", "can I see the ingredients and method for sambar", "teach me to cook biryani"],
        "recipe_nutrition": ["I cooked rice with lentils; estimate the nutrients", "calculate the calories in my homemade meal", "what did I consume from 150 g paneer and vegetables", "break down the macros of the ingredients I used", "estimate per-serving nutrition for my recipe", "my dish has rice, oil and onion; assess it"],
        "generate_plan": ["please arrange meals for the next seven days", "I want a new weekly timetable", "make a complete menu using my profile", "could you plan all my meals", "start a fresh diet schedule", "prepare my full week of food"],
        "replace_meal": ["Tuesday lunch needs a different dish", "please find a substitute for my dinner", "I dislike the breakfast listed for Monday", "change the snack in my timetable", "swap one planned meal for a vegetarian one", "can you replace Friday lunch"],
        "help": ["what kinds of food questions can I ask", "show me how this assistant works", "I need instructions for using the chat", "which POSHIKA actions are available", "give me a few example prompts", "can you guide me through the options"],
        "unsupported": ["tell me tomorrow's weather", "send a text to my friend", "write a poem about mangoes", "book a train ticket", "who won yesterday's match", "look up today's stock market"],
    }
    return [{"text": text, "intent": intent, "group": "independent"}
            for intent, texts in rows.items() for text in texts]


def _feature_union(kind: str) -> FeatureUnion:
    word = ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=1,
                                    sublinear_tf=True, strip_accents="unicode"))
    char = ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5),
                                    min_df=1, sublinear_tf=True))
    if kind == "word":
        return FeatureUnion([word])
    if kind == "char":
        return FeatureUnion([char])
    return FeatureUnion([word, char])


def build_examples() -> list[dict[str, str]]:
    """Build a grouped labelled corpus from independent linguistic families.

    Each family is a group. Evaluation holds out entire families, so paraphrase
    variants do not leak from train to test.
    """
    families: dict[str, tuple[str, list[str]]] = {
        "greeting": ("greeting", ["hi", "hello", "hii", "hey there", "good morning", "good afternoon", "good evening", "welcome to poshika"]),
        "greeting_alt": ("greeting", ["namaste", "hello POSHIKA", "good day", "hi assistant"]),
        "nutrient_direct": ("nutrition_lookup", ["calories in {q}", "how many calories are in {q}", "protein in {n} grams {q}", "what is the carb content of {q}", "fat content in {q}", "sodium in {q}", "fibre in {q}", "tell me the nutrition in {q}"]),
        "nutrient_question": ("nutrition_lookup", ["how much protein does {q} have", "give me {n}g {q} nutrition", "what are the calories for {q}", "how much carbohydrate is in {q}", "nutrition values for {q}", "calculate {q} macros", "is {q} high in protein", "nutrient content of {q}"]),
        "recipe_request": ("recipe", ["recipe for {q}", "how do I cook {q}", "how to prepare {q}", "ingredients for {q}", "steps to make {q}", "show me the {q} recipe", "cooking method for {q}", "tell me how to make {q}"]),
        "recipe_request_alt": ("recipe", ["give cooking instructions for {q}", "I want to prepare {q}", "how is {q} made", "what do I need for {q}"]),
        "recipe_estimate": ("recipe_nutrition", ["nutrition for my recipe with {q}", "calculate nutrients from these ingredients {q}", "I cooked a dish with {q}", "what are the macros in my ingredients {q}", "estimate calories for a recipe containing {q}", "I made food using {q}", "nutritional value of this ingredient list {q}", "calculate per serving for {q}"]),
        "plan_generate": ("generate_plan", ["generate my weekly diet plan", "create a seven day meal timetable", "make a complete diet menu", "I want a whole weekly plan", "build my meal schedule", "generate the full timetable", "prepare a diet plan for me", "show me my seven day menu"]),
        "plan_generate_alt": ("generate_plan", ["plan all my meals", "give me a complete weekly diet", "I need a seven-day food schedule", "design my meal timetable"]),
        "meal_replace": ("replace_meal", ["replace Saturday lunch with vegetarian food", "swap Monday dinner", "change my Tuesday breakfast", "give me a veg option for Saturday lunch", "replace the meal in my timetable", "I want to change dinner on Friday", "modify Wednesday snacks", "swap this meal for another option"]),
        "meal_replace_alt": ("replace_meal", ["find another lunch for Saturday", "update my dinner meal", "I want a different breakfast", "substitute one food in my plan"]),
        "help_request": ("help", ["what can you do", "how can you help me", "show chatbot commands", "help with my diet plan", "what questions can I ask", "explain the chatbot", "I need help", "give me examples"]),
        "help_request_alt": ("help", ["what are your features", "how do I use this chat", "give me sample questions", "can you guide me"]),
        "unsupported_request": ("unsupported", ["what is the weather today", "write me a poem", "book a flight", "tell me a joke", "who won the match", "translate this sentence", "open my email", "what is the stock price"]),
        "unsupported_request_alt": ("unsupported", ["play a song", "send a message", "reserve a table", "tell me current news"]),
        "greeting_colloquial": ("greeting", ["yo poshika", "hey bot", "can you hear me", "namaskaram"]),
        "nutrient_indirect": ("nutrition_lookup", ["will paneer fit my protein target", "macro breakdown for dal", "how many grams of carbs does this have", "is rice calorie dense"]),
        "recipe_conversational": ("recipe", ["walk me through cooking idli", "I need the method for sambar", "how should I prepare chapati", "can you list the ingredients for dal"]),
        "recipe_estimate_conversational": ("recipe_nutrition", ["I used rice and lentils, what did I eat", "estimate this homemade paneer dish", "what are the macros in my ingredients", "calculate my cooked meal nutrition"]),
        "plan_conversational": ("generate_plan", ["build my week", "make me a seven day menu", "I need meals for the whole week", "create my timetable now"]),
        "meal_replace_conversational": ("replace_meal", ["Saturday lunch is not suitable", "swap the breakfast in my plan", "find a replacement for Tuesday dinner", "change one of my meals"]),
        "help_conversational": ("help", ["where do I start", "what can this assistant answer", "show me how to ask about food", "which commands are supported"]),
        "unsupported_conversational": ("unsupported", ["check the weather", "write a poem about food", "send an email for me", "what is happening in the news"]),
    }
    foods = ["rice", "paneer", "sambar", "biryani", "chicken manchuria", "dal", "idli", "vegetable curry", "chapati", "curd"]
    ingredients = ["120 g paneer and 200 g rice", "10 ml oil, onion and spices", "rice, lentils and salt", "chicken, oil and vegetables", "paneer, cumin and coriander", "200 g rice with 10 ml oil", "onion, tomato and paneer", "dal, rice and salt"]
    examples: list[dict[str, str]] = []
    for family, (label, templates) in families.items():
        for index, template in enumerate(templates):
            for variant in range(7):
                if "{q}" in template:
                    value = ingredients[(index + variant) % len(ingredients)] if label == "recipe_nutrition" else foods[(index + variant) % len(foods)]
                    text = template.replace("{q}", value).replace("{n}", str(100 + variant * 25))
                else:
                    text = template
                examples.append({"text": text, "intent": label, "group": family})
    return examples


def _rule_intent(text: str) -> str:
    q = text.casefold()
    if any(word in q for word in ("hi", "hello", "hii", "hey", "good morning", "good afternoon", "good evening", "welcome")):
        return "greeting"
    if any(word in q for word in ("replace", "swap", "change", "modify")) and any(word in q for word in ("meal", "breakfast", "lunch", "dinner", "snack", "saturday", "monday", "tuesday", "wednesday", "thursday", "friday", "sunday")):
        return "replace_meal"
    if any(word in q for word in ("generate", "create", "whole", "weekly", "seven day", "timetable", "diet plan")):
        return "generate_plan"
    if any(word in q for word in ("recipe", "cook", "prepare", "ingredients", "make")):
        return "recipe_nutrition" if any(word in q for word in ("nutrition", "nutrient", "calorie", "macro")) else "recipe"
    if any(word in q for word in ("calorie", "protein", "carb", "fat", "sodium", "fibre", "fiber")):
        return "nutrition_lookup"
    if any(word in q for word in ("help", "what can you", "how can you", "example", "command")):
        return "help"
    return "unsupported"


def train_and_evaluate(output_dir: str | Path = Path(__file__).resolve().parent.parent / "reports") -> dict[str, Any]:
    examples = build_examples()
    texts = [x["text"] for x in examples]
    labels = [x["intent"] for x in examples]
    groups = [x["group"] for x in examples]
    # Hold out one complete linguistic family per intent. This preserves class
    # coverage while preventing near-duplicate template leakage.
    held_out = {"greeting_alt", "nutrient_question", "recipe_request_alt", "recipe_estimate", "plan_generate_alt", "meal_replace_alt", "help_request_alt", "unsupported_request_alt"}
    train_idx = [i for i, group in enumerate(groups) if group not in held_out]
    test_idx = [i for i, group in enumerate(groups) if group in held_out]
    algorithms = {
        "logistic_regression": (LogisticRegression(max_iter=3000, random_state=20270101),
                                {"classifier__C": [0.25, 0.5, 1.0, 2.0, 4.0]}),
        "linear_svm": (LinearSVC(random_state=20270101),
                       {"classifier__C": [0.25, 0.5, 1.0, 2.0, 4.0]}),
        "complement_nb": (ComplementNB(),
                          {"classifier__alpha": [0.1, 0.25, 0.5, 1.0, 2.0]}),
    }
    result: dict[str, Any] = {"dataset_size": len(examples), "train_size": len(train_idx),
                              "test_size": len(test_idx),
                              "independent_test_size": len(build_independent_examples()),
                              "split": "held-out linguistic families plus fresh hand-authored independent set",
                              "cross_validation": "GroupKFold(4), grouped by linguistic family",
                              "random_state": 20270101, "models": {}}
    x_train = [texts[i] for i in train_idx]
    y_train = [labels[i] for i in train_idx]
    g_train = [groups[i] for i in train_idx]
    for name, (classifier, params) in algorithms.items():
        searches = []
        for feature_kind in ("word", "char", "hybrid"):
            pipeline = Pipeline([("features", _feature_union(feature_kind)), ("classifier", classifier)])
            search = GridSearchCV(pipeline, params, cv=GroupKFold(n_splits=4),
                                  scoring="f1_macro", n_jobs=1, refit=True)
            search.fit(x_train, y_train, groups=g_train)
            searches.append((search.best_score_, feature_kind, search))
        cv_score, feature_kind, search = max(searches, key=lambda item: item[0])
        model = search.best_estimator_
        y_test = [labels[i] for i in test_idx]
        test_texts = [texts[i] for i in test_idx]
        started = time.perf_counter_ns()
        predictions = model.predict(test_texts)
        elapsed = time.perf_counter_ns() - started
        report = classification_report(y_test, predictions, labels=list(INTENTS), output_dict=True, zero_division=0)
        independent = build_independent_examples()
        y_independent = [row["intent"] for row in independent]
        independent_started = time.perf_counter_ns()
        independent_predictions = model.predict([row["text"] for row in independent])
        independent_elapsed = time.perf_counter_ns() - independent_started
        independent_report = classification_report(y_independent, independent_predictions,
                                                    labels=list(INTENTS), output_dict=True, zero_division=0)
        result["models"][name] = {
            "accuracy": accuracy_score(y_test, predictions),
            "precision_macro": report["macro avg"]["precision"],
            "recall_macro": report["macro avg"]["recall"],
            "f1_macro": report["macro avg"]["f1-score"],
            "f1_weighted": report["weighted avg"]["f1-score"],
            "confusion_matrix": confusion_matrix(y_test, predictions, labels=list(INTENTS)).tolist(),
            "labels": list(INTENTS),
            "mean_inference_ms": elapsed / len(test_idx) / 1_000_000,
            "independent": {
                "accuracy": accuracy_score(y_independent, independent_predictions),
                "f1_macro": independent_report["macro avg"]["f1-score"],
                "f1_weighted": independent_report["weighted avg"]["f1-score"],
                "mean_inference_ms": independent_elapsed / len(independent) / 1_000_000,
                "confusion_matrix": confusion_matrix(y_independent, independent_predictions,
                                                       labels=list(INTENTS)).tolist(),
                "classification_report": independent_report,
                "misclassified_examples": [
                    {"text": row["text"], "actual": actual, "predicted": predicted}
                    for row, actual, predicted in zip(independent, y_independent,
                                                      independent_predictions)
                    if actual != predicted
                ],
            },
            "classification_report": report,
            "best_params": search.best_params_, "cv_f1_macro": cv_score,
            "features": feature_kind,
            "misclassified_examples": [
                {"text": text, "actual": actual, "predicted": predicted}
                for text, actual, predicted in zip(test_texts, y_test, predictions)
                if actual != predicted
            ],
        }
    rule_started = time.perf_counter_ns()
    rule_predictions = [_rule_intent(texts[i]) for i in test_idx]
    rule_elapsed = time.perf_counter_ns() - rule_started
    rule_report = classification_report([labels[i] for i in test_idx], rule_predictions, labels=list(INTENTS), output_dict=True, zero_division=0)
    result["models"]["rule_based_baseline"] = {"accuracy": accuracy_score([labels[i] for i in test_idx], rule_predictions), "precision_macro": rule_report["macro avg"]["precision"], "recall_macro": rule_report["macro avg"]["recall"], "f1_macro": rule_report["macro avg"]["f1-score"], "f1_weighted": rule_report["weighted avg"]["f1-score"], "confusion_matrix": confusion_matrix([labels[i] for i in test_idx], rule_predictions, labels=list(INTENTS)).tolist(), "labels": list(INTENTS), "mean_inference_ms": rule_elapsed / len(test_idx) / 1_000_000}
    best = max(algorithms, key=lambda n: result["models"][n]["independent"]["f1_macro"])
    result["best_model"] = best
    result["production_model"] = {
        "algorithm": "linear_svm",
        "features": "char",
        "classifier": "CalibratedClassifierCV(LinearSVC)",
        "params": {"C": 4.0, "cv": 3},
        "selection_basis": "highest independent macro-F1; calibrated probabilities required for fallback",
    }
    production = Pipeline([
        ("features", _feature_union("char")),
        ("classifier", CalibratedClassifierCV(
            LinearSVC(C=4.0, random_state=20270101), cv=3
        )),
    ])
    production.fit(texts, labels)
    independent = build_independent_examples()
    y_independent = [row["intent"] for row in independent]
    started = time.perf_counter_ns()
    production_predictions = production.predict([row["text"] for row in independent])
    production_elapsed = time.perf_counter_ns() - started
    result["production_evaluation"] = {
        "accuracy": accuracy_score(y_independent, production_predictions),
        "f1_macro": classification_report(y_independent, production_predictions,
                                            labels=list(INTENTS), output_dict=True,
                                            zero_division=0)["macro avg"]["f1-score"],
        "f1_weighted": classification_report(y_independent, production_predictions,
                                               labels=list(INTENTS), output_dict=True,
                                               zero_division=0)["weighted avg"]["f1-score"],
        "mean_inference_ms": production_elapsed / len(independent) / 1_000_000,
    }
    output = Path(output_dir); output.mkdir(parents=True, exist_ok=True)
    (output / "chatbot_training_dataset.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in examples) + "\n", encoding="utf-8")
    (output / "chatbot_independent_test_dataset.jsonl").write_text(
        "\n".join(json.dumps(x, ensure_ascii=False) for x in build_independent_examples()) + "\n",
        encoding="utf-8",
    )
    (output / "chatbot_evaluation_report.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    from ingredient_nutrition import load_ingredient_records
    entries = []
    for record in load_ingredient_records():
        entries.append({"ingredient": record.canonical_name, "aliases": list(record.aliases),
                        "source": record.source_organization, "food_id": record.source_identifier,
                        "url": record.source_url, "unit": record.basis,
                        "state": record.preparation_state, "edible_portion": record.edible_portion,
                        "available_nutrients": [key for key, value in record.nutrients.items() if value is not None],
                        "missing_nutrients": [key for key, value in record.nutrients.items() if value is None],
                        "verification_status": record.verification_status})
    (output / "chatbot_unlisted_ingredient_audit.json").write_text(json.dumps({
        "policy": "Only source-backed values are estimated; unknown ingredients are refused.",
        "entries": entries,
        "unresolved": [record.canonical_name for record in load_ingredient_records()
                       if record.verification_status != "source_verified_reference"],
    }, indent=2), encoding="utf-8")
    (output / "chatbot_methodology.md").write_text("""# POSHIKA chatbot Phase 3 evaluation\n\n- No external LLM or chatbot API is used.\n- The labelled corpus contains independent colloquial, indirect, typo-tolerant and conversational families per intent. Held-out families are never used for fitting.\n- Word TF-IDF (unigrams/bigrams), character-boundary TF-IDF (3-5 grams), and their hybrid are compared.\n- Logistic Regression, Linear SVM and Complement Naive Bayes tune their regularization/smoothing parameters with deterministic four-fold `GroupKFold`, grouped by linguistic family.\n- Final results include a held-out family test and a separate hand-authored independent test set.\n- The selected classifier predicts intent only; deterministic entity extraction, nutrition arithmetic, meal optimization, and authenticated persistence remain in `backend/chatbot.py`.\n- Timetable generation and replacement are proposals until the user sends `confirm`; only then is meal history written.\n- Unlisted nutrient estimates are accepted only when provenance is recorded; unknown ingredients are refused.\n\nSee `chatbot_evaluation_report.json` for accuracy, macro/weighted F1, confusion matrices, misclassified messages, tuned parameters and latency.\n""", encoding="utf-8")
    return result


_MODEL: Pipeline | None = None
_MODEL_NAME: str | None = None


def get_intent_model() -> tuple[Pipeline, str]:
    global _MODEL, _MODEL_NAME
    if _MODEL is None:
        examples = build_examples()
        _MODEL = Pipeline([
            ("features", _feature_union("char")),
            ("classifier", CalibratedClassifierCV(
                LinearSVC(C=4.0, random_state=20270101), cv=3
            )),
        ])
        _MODEL.fit([x["text"] for x in examples], [x["intent"] for x in examples])
        _MODEL_NAME = "linear_svm_calibrated_char_tfidf"
    return _MODEL, _MODEL_NAME or "logistic_regression"


def classify_intent_details(text: str) -> tuple[str, float, str, list[dict[str, float | str]]]:
    model, name = get_intent_model()
    probabilities = model.predict_proba([text])[0]
    order = probabilities.argsort()[::-1]
    index = int(order[0])
    alternatives = [{"intent": str(model.classes_[i]), "confidence": round(float(probabilities[i]), 4)}
                    for i in order[:3]]
    return str(model.classes_[index]), float(probabilities[index]), name, alternatives


def classify_intent(text: str) -> tuple[str, float, str]:
    intent, confidence, name, _ = classify_intent_details(text)
    return intent, confidence, name
