"""Deterministic nutrition assistant for POSHIKA.

This module intentionally does not call an external LLM. It parses a bounded set
of nutrition and timetable intents, performs calculations from the POSHIKA
catalogue, and labels estimates when a food is outside that catalogue.
"""
from __future__ import annotations

import json
import re
import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from database import get_db
from food_loader import load_foods, load_supplementary_foods
from ingredient_nutrition import find_ingredient, load_ingredient_records, parse_quantity
from food_preferences import read_preferences, select_foods
from meal_planner import PORTIONS, build_weekly_plan, nutrients_for_portion
from meal_planner import validate_plan
from meal_revision import revise
from personalized_plan_routes import save_meal_history
from sessions import get_current_user
from chatbot_ml import classify_intent_details

router = APIRouter(prefix="/api/chat", tags=["chatbot"])

DAY_NAMES = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
MEALS = ("breakfast", "lunch", "snacks", "dinner")
NUTRIENTS = {
    "calories": ("calories_per_100g", "kcal"),
    "energy": ("calories_per_100g", "kcal"),
    "protein": ("protein_per_100g", "g"),
    "carb": ("carbs_per_100g", "g"),
    "carbs": ("carbs_per_100g", "g"),
    "carbohydrate": ("carbs_per_100g", "g"),
    "fat": ("fats_per_100g", "g"),
    "fats": ("fats_per_100g", "g"),
    "fibre": ("fibre_per_100g", "g"),
    "fiber": ("fibre_per_100g", "g"),
    "sodium": ("sodium_mg_per_100g", "mg"),
}

# Only source-backed unlisted ingredients may be estimated here. Values are
# copied from the existing supplementary evidence row (USDA SR Legacy match),
# not invented. Unknown ingredients are refused rather than assigned a value.
def _verified_ingredients() -> tuple[dict[str, dict[str, float]], dict[str, dict[str, str]]]:
    """Load disabled, source-backed plain ingredients without touching the 270 foods."""
    values, sources = {}, {}
    for ingredient in load_ingredient_records():
        record = {
            f"{key}_per_100g": value for key, value in ingredient.nutrients.items()
            if key != "sodium_mg"
        }
        provenance = ingredient.source
        for name in (ingredient.canonical_name, *ingredient.aliases):
            values.setdefault(name.casefold(), record)
            sources.setdefault(name.casefold(), provenance)
    return values, sources


FALLBACK, UNLISTED_SOURCES = _verified_ingredients()


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class ChatResponse(BaseModel):
    success: bool = True
    reply: str
    intent: str
    data: dict[str, Any] | None = None


# A small cache avoids repeated reads during one request, while the database is
# the source of truth. Keys are authenticated user IDs and the table has a
# foreign key, so context cannot cross users and survives process restarts.
CHAT_MEMORY: dict[int, dict[str, Any]] = {}
IST = timezone(timedelta(hours=5, minutes=30))
PROPOSAL_TTL = timedelta(minutes=15)


def _memory(user_id: int) -> dict[str, Any]:
    if user_id not in CHAT_MEMORY:
        with get_db() as db:
            row = db.execute(
                "SELECT payload, updated_at FROM chat_memory WHERE user_id=?", (user_id,)
            ).fetchone()
        try:
            value = json.loads(row["payload"]) if row else {}
        except (TypeError, json.JSONDecodeError):
            value = {}
        updated = row["updated_at"] if row else None
        try:
            parsed_updated = datetime.fromisoformat(updated.replace("Z", "+00:00")) if updated else None
            if parsed_updated and parsed_updated.tzinfo is None:
                parsed_updated = parsed_updated.replace(tzinfo=IST)
            stale = bool(parsed_updated and parsed_updated < datetime.now(IST) - timedelta(hours=24))
        except (TypeError, ValueError):
            stale = False
        CHAT_MEMORY[user_id] = {
            "turns": value.get("turns", [])[-12:],
            "last_food": None if stale else value.get("last_food"),
            "last_quantity": None if stale else value.get("last_quantity"),
            "last_unit": None if stale else value.get("last_unit"),
            "last_nutrient": None if stale else value.get("last_nutrient"),
            "selected_day": None if stale else value.get("selected_day"),
            "selected_date": None if stale else value.get("selected_date"),
            "selected_meal": None if stale else value.get("selected_meal"),
            "requested_bounds": None if stale else value.get("requested_bounds"),
            "temporary_preferences": None if stale else value.get("temporary_preferences"),
            "pending": None if stale else value.get("pending"),
        }
    return CHAT_MEMORY[user_id]


def _persist_memory(user_id: int) -> None:
    payload = json.dumps(_memory(user_id), separators=(",", ":"), ensure_ascii=False)
    with get_db() as db:
        db.execute(
            """INSERT INTO chat_memory(user_id, payload, updated_at)
               VALUES (?, ?, CURRENT_TIMESTAMP)
               ON CONFLICT(user_id) DO UPDATE SET
                 payload=excluded.payload, updated_at=CURRENT_TIMESTAMP""",
            (user_id, payload),
        )


def _remember(user_id: int, role: str, text: str) -> None:
    memory = _memory(user_id)
    memory["turns"] = (memory["turns"] + [{"role": role, "text": text}])[-12:]
    _persist_memory(user_id)


def _norm(value: str) -> str:
    return re.sub(r"[^a-z0-9 ]", " ", value.casefold()).strip()


def _catalogue_match(name: str, foods: list[dict]) -> dict | None:
    q = _norm(name)
    exact = [f for f in foods if _norm(f["food_item"]) == q]
    if exact:
        return exact[0]
    # Substring matches are unsafe (for example, "rice" can match several
    # preparation states). Only accept a unique whole-token match.
    matches = [f for f in foods if re.search(rf"\b{re.escape(q)}\b", _norm(f["food_item"]))]
    return matches[0] if len(matches) == 1 else None


def _quantity(text: str) -> tuple[float | None, str | None]:
    lowered = text.casefold()
    found = None
    for candidate in re.finditer(r"(\d+(?:\.\d+)?)\s*(kg|kgs|kilograms?|g|gm|grams?)\b", lowered):
        prefix = lowered[:candidate.start()].rstrip()
        if re.search(r"(?:at least|minimum|min|less than|under|maximum|max|not more than)\s*$", prefix):
            continue
        found = candidate
        break
    if found is None:
        return None, None
    amount = float(found.group(1))
    unit = found.group(2).casefold()
    return (amount * 1000 if unit.startswith("kg") or unit.startswith("kilo") else amount), unit


def _fingerprint(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def _proposal(user_id: int, result: dict[str, Any], action: str, base_history_id: int | None) -> dict[str, Any]:
    profile = _profile(user_id) or {}
    prefs, revision = read_preferences(user_id)
    proposal_id = uuid.uuid4().hex[:12]
    now = datetime.now(IST)
    proposal = {
        "proposal_id": proposal_id,
        "action": action,
        "created_at": now.isoformat(),
        "expires_at": (now + PROPOSAL_TTL).isoformat(),
        "base_history_id": base_history_id,
        "profile_fingerprint": _fingerprint(profile),
        "preference_revision": revision,
        "preference_fingerprint": _fingerprint(prefs.model_dump()),
        **result,
    }
    _memory(user_id)["pending"] = proposal
    _persist_memory(user_id)
    return proposal


def _extract_bounds(message: str) -> dict[str, float | str]:
    bounds: dict[str, float | str] = {}
    metric = _nutrient(message)
    if not metric:
        return bounds
    key = metric[0]
    match = re.search(r"(?:at least|minimum|min)\s+(\d+(?:\.\d+)?)\s*(?:g|grams?|mg|kcal|calories)?", message, re.I)
    if match:
        bounds[f"{key}_min"] = float(match.group(1))
    match = re.search(r"(?:less than|under|maximum|max|not more than)\s+(\d+(?:\.\d+)?)\s*(?:g|grams?|mg|kcal|calories)?", message, re.I)
    if match:
        bounds[f"{key}_max"] = float(match.group(1))
    return bounds


def _day_index(message: str) -> int | None:
    lowered = message.casefold()
    named = next((i for i, day in enumerate(DAY_NAMES) if re.search(rf"\b{day}\b", lowered)), None)
    if named is not None:
        return named
    today = datetime.now(IST).date()
    if re.search(r"\btomorrow\b", lowered):
        return (today + timedelta(days=1)).weekday()
    if re.search(r"\btoday\b|\btonight\b", lowered):
        return today.weekday()
    return None


def extract_chat_entities(message: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
    """Extract non-clinical request entities without selecting a food silently."""
    lowered = message.casefold()
    quantity, unit = _quantity(message)
    nutrient = _nutrient(message)
    preference = (
        "vegetarian" if re.search(r"\bvegetarian\b|\bveg\b", lowered)
        else "non_vegetarian" if re.search(r"\bnon[ -]?vegetarian\b|\bnon[ -]?veg\b", lowered)
        else None
    )
    meal = next((m for m in MEALS if re.search(rf"\b{m}\b", lowered)), None)
    food_phrase = _food_phrase(message)
    catalogue_food = _catalogue_match(food_phrase, load_foods()) if food_phrase else None
    ingredient = find_ingredient(food_phrase) if food_phrase else None
    food = catalogue_food["food_item"] if catalogue_food else ingredient.canonical_name if ingredient else None
    if not food and context:
        food = context.get("last_food")
    return {
        "food": food or None,
        "quantity_g": quantity,
        "unit": unit,
        "nutrient": nutrient[0] if nutrient else None,
        "bounds": _extract_bounds(message),
        "day_index": _day_index(message),
        "meal": meal,
        "dietary_preference": preference,
        "contextual_reference": bool(re.search(r"\b(it|this|that|same|another)\b", lowered)),
    }


def _nutrient(text: str) -> tuple[str, str, str] | None:
    for key, (column, unit) in NUTRIENTS.items():
        if re.search(rf"\b{re.escape(key)}\b", text.casefold()):
            return key, column, unit
    return None


def _food_phrase(text: str) -> str:
    cleaned = re.sub(r"\b(?:what are|what is|how much|how many|does|have|this|that|it|my|content|in|of|for|give me|calculate|nutrition|nutritional|value|values|per|grams?|g|calories|energy|protein|carbs?|carbohydrates?|fat|fats|fibre|fiber|sodium)\b", " ", text.casefold())
    cleaned = re.sub(r"\b\d+(?:\.\d+)?\b", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip(" ?.,")


def _nutrition_answer(message: str, context_food: str | None = None, context_quantity: float | None = None) -> tuple[str, dict[str, Any]]:
    foods = load_foods()
    metric = _nutrient(message)
    if not metric:
        metric = ("calories", "calories_per_100g", "kcal")
    key, column, unit = metric
    phrase = _food_phrase(message) or (context_food or "")
    ingredient = find_ingredient(phrase)
    if ingredient:
        quantity_match = re.search(r"(\d+(?:\.\d+)?)\s*(kg|kgs|kilograms?|g|gm|grams?|ml|millilit(?:re|er)s?|cup|cups|tbsp|tablespoons?|tsp|teaspoons?)\b", message, re.I)
        if not quantity_match:
            return (f"Please provide a quantity for {ingredient.canonical_name}; I will not assume a serving size.", {"matched": True, "food": ingredient.canonical_name, "source": ingredient.source})
        quantity_text = f"{quantity_match.group(1)} {quantity_match.group(2)} {ingredient.canonical_name}"
        amount, error = parse_quantity(quantity_text, ingredient)
        if error:
            return error, {"matched": True, "food": ingredient.canonical_name, "source": ingredient.source, "assumptions": [error]}
        value = ingredient.nutrients.get(key)
        if value is None:
            return (f"The verified record for {ingredient.canonical_name} does not provide {key}; unavailable is not treated as zero.", {"matched": True, "food": ingredient.canonical_name, "grams": amount, "nutrient": key, "value": None, "source": ingredient.source, "missing_nutrients": [key]})
        scaled = round(float(value) * amount / 100, 1)
        return (f"{ingredient.canonical_name} ({amount:g} g edible portion) has approximately {scaled:g} {unit} of {key}. Source: {ingredient.source_organization}, {ingredient.source_identifier}; basis: {ingredient.basis}; state: {ingredient.preparation_state}.", {"food": ingredient.canonical_name, "grams": amount, "nutrient": key, "value": scaled, "unit": unit, "source": ingredient.source})
    amount, unit = _quantity(message)
    if amount is None and context_quantity and context_food:
        amount, unit = context_quantity, "g"
    if amount is None:
        # Keep the resolved food in context, but never silently assign 100 g.
        return (f"I identified {phrase}, but need a quantity in grams or kilograms before calculating {key}.",
                {"matched": True, "food": phrase, "nutrient": key, "needs_quantity": True})
    fallback_key = next((k for k in FALLBACK if phrase == k or phrase.startswith(k + " ")), None)
    food = None if fallback_key else _catalogue_match(phrase, foods)
    source = "POSHIKA 270-food catalogue"
    if food is None:
        fallback_key = fallback_key or next((k for k in FALLBACK if k in phrase), None)
        if fallback_key is None:
            return (f"I could not identify “{phrase or 'that food'}”. Please provide a more specific food name. Timetable replacements are limited to the approved POSHIKA timetable catalogue.", {"matched": False})
        food = FALLBACK[fallback_key] | {"food_item": fallback_key}
        source = f"{UNLISTED_SOURCES.get(fallback_key, {}).get('authority', 'verified local evidence')} supplementary evidence"
    value = food.get(column)
    if value is None:
        return (f"The catalogue does not contain {key} for {food['food_item']}.", {"matched": True, "food": food["food_item"]})
    scaled = round(float(value) * amount / 100, 1)
    qualifier = "source-backed estimate" if source != "POSHIKA 270-food catalogue" else "catalogue estimate"
    provenance = UNLISTED_SOURCES.get(food.get("food_item"), {})
    return (f"{food['food_item']} ({amount:g} g) has approximately {scaled:g} {unit} of {key}. Source: {source}; {qualifier}.", {"food": food["food_item"], "grams": amount, "nutrient": key, "value": scaled, "unit": unit, "source": source, "provenance": provenance})


def _ingredient_recipe_answer(message: str) -> tuple[str, dict[str, Any]] | None:
    """Estimate a user-described recipe without adding it to the catalogue."""
    if not re.search(r"\b(?:ingredients?|cooked|made|with)\b", message.casefold()):
        return None
    pieces = re.split(r"[,;\n]+", re.sub(r"^.*?\b(?:ingredients?|with)\b\s*[:\-]?", "", message, flags=re.I))
    totals = {key: 0.0 for key in ("calories", "protein", "carbs", "fats", "fibre", "sodium_mg")}
    unavailable = {key: False for key in totals}
    used, assumptions, sources = [], [], []
    records = load_ingredient_records()
    for piece in pieces:
        part = piece.strip(" .")
        if not part:
            continue
        match = re.match(r"(?:\d+(?:\.\d+)?\s*(?:kg|kgs|kilograms?|g|gm|grams?|ml|millilit(?:re|er)s?|cup|cups|tbsp|tablespoons?|tsp|teaspoons?)\s+)?(.+)", part, re.I)
        if not match:
            continue
        name = match.group(1).strip()
        ingredient = find_ingredient(name, records)
        if not ingredient:
            assumptions.append(f"{name} was omitted because no verified supplementary ingredient record is available")
            continue
        grams, error = parse_quantity(part, ingredient)
        if error:
            assumptions.append(error)
            continue
        for key in totals:
            value = ingredient.nutrients.get(key)
            if value is None:
                unavailable[key] = True
            else:
                totals[key] += float(value) * grams / 100
        used.append(f"{ingredient.canonical_name} ({grams:g} g edible portion)")
        sources.append(ingredient.source)
    if not used:
        return None
    serving_match = re.search(r"(?:serves?|servings?)\s*(\d+)", message.casefold())
    servings = int(serving_match.group(1)) if serving_match else 1
    per = {key: None if unavailable[key] else round(value / servings, 1) for key, value in totals.items()}
    note = "; ".join(assumptions) if assumptions else "all quantities supplied; no unverified serving conversion used"
    display = lambda key, unit: f"{per[key]:g} {unit}" if per[key] is not None else f"unavailable {key}"
    reply = (f"Estimated recipe nutrition per serving ({servings} serving{'s' if servings != 1 else ''}): "
             f"{display('calories', 'kcal')}, protein {display('protein', 'g')}, carbs {display('carbs', 'g')}, "
             f"fat {display('fats', 'g')}, fibre {display('fibre', 'g')}, sodium {display('sodium_mg', 'mg')}. "
             f"Sources: {', '.join(sorted({s['identifier'] for s in sources}))}. Assumptions: {note}. "
             "This is an ingredient estimate and does not create or modify a CSV food.")
    return reply, {"servings": servings, "ingredients": used, "nutrition_per_serving": per, "assumptions": assumptions, "sources": sources, "missing_nutrients": [key for key, missing in unavailable.items() if missing]}


def _profile(user_id: int) -> dict[str, Any] | None:
    with get_db() as db:
        row = db.execute("SELECT profile_json FROM user_profiles WHERE user_id=?", (user_id,)).fetchone()
    return json.loads(row["profile_json"]) if row else None


def _latest_plan(user_id: int) -> tuple[int, dict] | None:
    with get_db() as db:
        row = db.execute("SELECT id, payload FROM meal_history WHERE user_id=? ORDER BY id DESC LIMIT 1", (user_id,)).fetchone()
    return (int(row["id"]), json.loads(row["payload"])) if row else None


def _progress_answer(message: str, user_id: int) -> tuple[str, str, dict[str, Any]] | None:
    lowered = message.casefold()
    if not re.search(r"\b(consumed|remaining|met my targets|progress|scheduled)\b|\b(today|yesterday)\b|\bweekly\s+(?:nutritional\s+)?progress\b", lowered):
        return None
    from progress import summarize, today, schedule
    end = today()
    if "yesterday" in lowered:
        end -= timedelta(days=1)
    with get_db() as db:
        if "weekly" in lowered or "progress" in lowered:
            rows = [summarize(db, user_id, end - timedelta(days=i)) for i in range(6, -1, -1)]
            totals = {key: round(sum(row["totals"][key] for row in rows), 1) for key in rows[0]["totals"]}
            return "Weekly nutritional progress is based on recorded intake only; scheduled meals are shown separately.", "progress", {"period": "weekly", "days": rows, "totals": totals}
        row = summarize(db, user_id, end)
        if "scheduled" in lowered:
            planned = row.get("plan") or schedule(db, user_id, end)
            return f"Scheduled meals for {end.isoformat()} are shown below. They are not counted as consumed until recorded.", "scheduled_meals", {"date": end.isoformat(), "scheduled": planned, "consumed": row["totals"]}
        target = (row.get("plan") or {}).get("targets") or {}
        remaining = {key: round(max(0, float(target.get(key, 0)) - float(row["totals"].get(key, 0))), 1) for key in target}
        return f"Recorded intake for {end.isoformat()} is shown below. Scheduled meals are not treated as consumed.", "progress", {"date": end.isoformat(), "consumed": row["totals"], "targets": target, "remaining": remaining, "adherence": row.get("adherence")}


def _plan_answer(message: str, user_id: int) -> tuple[str, str, dict[str, Any] | None]:
    ingredient_answer = _ingredient_recipe_answer(message)
    if ingredient_answer:
        return ingredient_answer[0], "recipe_nutrition", ingredient_answer[1]
    progress_answer = _progress_answer(message, user_id)
    if progress_answer:
        return progress_answer
    profile = _profile(user_id)
    if not profile:
        return "Please complete your nutrition profile first, then I can generate a personalized timetable.", "plan", None
    diet = {"vegetarian": "veg", "non_vegetarian": "nonveg", "omnivore": "omnivore"}.get(profile.get("dietPreference"), "omnivore")
    condition = profile.get("healthCondition", "healthy")
    from nutrition_assessment import estimate
    assessment = estimate(age=profile["age"], sex=profile["sex"], height_cm=profile["heightCm"], weight_kg=profile["weightKg"], activity=profile["activityLevel"], goal=profile["fitnessGoal"], condition=condition)
    if re.search(r"\b(generate|create|make)\b.*\b(plan|menu|timetable|diet)\b|whole diet|weekly plan", message.casefold()):
        preferences = read_preferences(user_id)[0]
        if condition == "diabetes":
            # This is the same non-therapeutic reference-menu path used by the
            # dashboard. It deliberately does not infer personal intake targets.
            plan = build_weekly_plan(
                preferences=preferences, diet_type=diet, condition="diabetes",
                target_calories=None, target_protein=None, carb_ranges=None,
                mode="reference_menu", seed=None,
            )
            plan["condition"] = "diabetes"
            result = {"success": True, "message": "Diabetes reference timetable generated by the authorized dashboard workflow", "mode": "reference_menu", "assessment": assessment, "plan": plan, "notices": ["This is a non-therapeutic reference menu and still requires professional review."]}
        elif condition == "pcos":
            # The dashboard requires an explicit PCOS reference confirmation and
            # optional energy range. Do not infer either state in chat.
            return ("PCOS planning follows the dashboard’s clinical/reference workflow. Open Weekly Timetable, choose the PCOS reference form, supply or confirm the energy range, and then return here for chat-based changes.", "generate_plan", {"success": False, "clinical_review_required": True, "workflow": "/api/personalized-plan/generate?mode=pcos_reference"})
        else:
            plan = build_weekly_plan(preferences=preferences, diet_type=diet, condition=condition, target_calories=assessment["dailyCalories"], target_protein=assessment["proteinGrams"], target_carbs=assessment.get("carbsGrams"), target_fats=assessment.get("fatsGrams"))
            result = {"success": True, "message": "Weekly meal plan generated by POSHIKA chat", "assessment": assessment, "plan": plan, "notices": ["Nutritional values are development estimates."]}
        proposal = _proposal(user_id, result, "generate_plan", _latest_plan(user_id)[0] if _latest_plan(user_id) else None)
        return f"Your seven-day timetable is ready for review (proposal {proposal['proposal_id']}). Reply “confirm {proposal['proposal_id']}” to save it, or cancel it.", "generate_plan", proposal
    if re.search(r"\b(recipe|how do i cook|how to make|prepare)\b", message.casefold()):
        foods = load_foods(); phrase = _food_phrase(message); food = _catalogue_match(phrase, foods)
        if not food:
            return f"I do not have a catalogue recipe for {phrase or 'that food'}.", "recipe", None
        return f"Recipe for {food['food_item']}:\nIngredients: {food['ingredients']}\nPreparation: {food['preparation_method']}", "recipe", {"food": food["food_item"], "ingredients": food["ingredients"], "preparation_method": food["preparation_method"]}
    if re.search(r"\b(replace|swap|change)\b", message.casefold()):
        current = _latest_plan(user_id)
        day_match = _day_index(message)
        meal = next((m for m in MEALS if m in message.casefold()), None)
        requested_diet = "veg" if re.search(r"\bveg(etarian)?\b", message.casefold()) else "nonveg" if re.search(r"\bnon[ -]?veg", message.casefold()) else None
        bounds = _extract_bounds(message)
        if current is None or day_match is None or meal is None:
            return "Tell me the day and meal, for example: “replace Saturday lunch with a vegetarian option”.", "replace_meal", None
        plan_id, plan = current
        try:
            # The existing optimizer remains the source of truth for nutritional fit.
            revision_plan = deepcopy(plan)
            if requested_diet:
                target = next(m for m in revision_plan["days"][day_match]["meals"] if m["meal"] == meal)
                target["diet_type"] = requested_diet
            updated = revise(revision_plan, day=day_match, meal=meal, preferences=read_preferences(user_id)[0])
            replacement = next(m for m in updated["days"][day_match]["meals"] if m["meal"] == meal)
            if requested_diet and replacement["diet_type"] != requested_diet:
                raise ValueError("No constraint-safe replacement satisfies the requested dietary preference.")
            for bound, value in bounds.items():
                nutrient, direction = bound.rsplit("_", 1)
                actual_value = replacement["nutrition"].get(nutrient)
                if actual_value is None:
                    raise ValueError(f"The planner has no verified {nutrient} value for this replacement; it was not proposed.")
                actual = float(actual_value)
                violates = actual < value if direction == "min" else actual > value
                if violates:
                    raise ValueError(f"No constraint-safe replacement satisfies {bound.replace('_', ' ')}.")
            result = {"success": True, "message": "Meal replaced by the POSHIKA constraint-based planner", "plan": updated, "current_meal": next(m for m in plan["days"][day_match]["meals"] if m["meal"] == meal), "proposed_meal": replacement, "requested_bounds": bounds}
            proposal = _proposal(user_id, result, "replace_meal", plan_id)
            _memory(user_id).update({"selected_day": DAY_NAMES[day_match], "selected_meal": meal, "requested_bounds": bounds})
            _persist_memory(user_id)
            return f"I prepared the {DAY_NAMES[day_match].title()} {meal} replacement for review (proposal {proposal['proposal_id']}). Reply “confirm {proposal['proposal_id']}” to save it, or cancel it.", "replace_meal", proposal
        except (ValueError, KeyError) as exc:
            return str(exc), "replace_meal", None
    bounds = _extract_bounds(message)
    meal_request = next((m for m in MEALS if re.search(rf"\b{m}\b", message.casefold())), None)
    if meal_request and (bounds or re.search(r"\bhigh[- ]?fibr|low[- ]?sodium|low[- ]?sugar", message.casefold())):
        return (f"I parsed this as a {meal_request} portion/constraint request, not a nutrition lookup. "
                "Please specify the day or say “replace tomorrow’s dinner” so the existing constraint planner can validate it.",
                "portion_adjustment", {"meal": meal_request, "requested_bounds": bounds, "needs_day": True})
    return "I can answer nutrition questions, estimate ingredient recipes, generate a weekly timetable, provide catalogue recipes, or replace a day’s meal. Try “protein in 200 g paneer” or “replace Saturday lunch with vegetarian”.", "help", None


def _confirm_pending(user_id: int) -> str | None:
    pending = _memory(user_id).get("pending")
    if not pending:
        return None
    now = datetime.now(IST)
    try:
        if now >= datetime.fromisoformat(pending["expires_at"]):
            _memory(user_id)["pending"] = None
            _persist_memory(user_id)
            return "This proposal has expired. Please generate a new proposal."
    except (KeyError, ValueError):
        _memory(user_id)["pending"] = None
        _persist_memory(user_id)
        return "This proposal is stale. Please generate a new proposal."
    current_profile = _profile(user_id) or {}
    prefs, revision = read_preferences(user_id)
    if _fingerprint(current_profile) != pending.get("profile_fingerprint") or revision != pending.get("preference_revision"):
        _memory(user_id)["pending"] = None
        _persist_memory(user_id)
        return "This proposal is stale because your profile or food preferences changed. Please generate it again."
    current = _latest_plan(user_id)
    if pending.get("base_history_id") is not None and (current is None or current[0] != pending["base_history_id"]):
        _memory(user_id)["pending"] = None
        _persist_memory(user_id)
        return "This proposal is stale because the timetable changed. Please generate it again."
    if pending.get("base_history_id") is None and current is not None:
        _memory(user_id)["pending"] = None
        _persist_memory(user_id)
        return "This proposal is stale because a timetable was saved while it was pending. Please generate it again."
    try:
        validate_plan(pending["plan"]["days"], pending["plan"]["diet_type"])
    except (KeyError, AssertionError, ValueError) as exc:
        _memory(user_id)["pending"] = None
        _persist_memory(user_id)
        return f"This proposal failed final constraint validation and was not saved: {exc}"
    if pending.get("confirmed_at"):
        return "This proposal was already confirmed."
    pending["confirmed_at"] = now.isoformat()
    # Meal history and the consumed pending state are persisted in the same
    # BEGIN IMMEDIATE transaction. Keep the in-process cache unchanged if the
    # database write fails.
    next_memory = deepcopy(_memory(user_id))
    next_memory["pending"] = None
    next_memory["last_confirmed_proposal"] = pending.get("proposal_id")
    history_id = save_meal_history(user_id, pending, memory_payload=next_memory)
    _memory(user_id).clear()
    _memory(user_id).update(next_memory)
    return f"Confirmed and saved to meal history (version {history_id})."


def _cancel_pending(user_id: int) -> str | None:
    pending = _memory(user_id).get("pending")
    if not pending:
        return None
    proposal_id = pending.get("proposal_id", "")
    _memory(user_id)["pending"] = None
    _persist_memory(user_id)
    return f"Cancelled proposal {proposal_id}. No timetable changes were saved."


@router.post("", response_model=ChatResponse)
def chat(request: ChatRequest, user: dict = Depends(get_current_user)):
    message = request.message.strip()
    lowered = message.casefold()
    user_id = int(user["id"])
    _remember(user_id, "user", message)
    if re.fullmatch(r"(?:cancel|discard|reject)(?:\s+[a-f0-9]{6,12})?[!. ]*", lowered):
        cancelled = _cancel_pending(user_id)
        return ChatResponse(reply=cancelled or "There is no pending timetable change to cancel.", intent="cancel", data={"cancelled": bool(cancelled)})
    confirm_match = re.fullmatch(r"(?:confirm|apply|save|yes)(?:\s+([a-f0-9]{6,12}))?[!. ]*", lowered)
    if confirm_match:
        pending = _memory(user_id).get("pending")
        requested_id = confirm_match.group(1)
        if pending and requested_id and requested_id != pending.get("proposal_id"):
            return ChatResponse(reply="That proposal identifier does not match the pending proposal.", intent="confirm", data={"saved": False})
        if not pending:
            if requested_id and requested_id == _memory(user_id).get("last_confirmed_proposal"):
                return ChatResponse(reply="This proposal was already confirmed; duplicate confirmation did not create another timetable version.", intent="confirm", data={"saved": False, "duplicate": True})
            return ChatResponse(reply="There is no pending timetable change to confirm.", intent="confirm")
        confirmed = _confirm_pending(user_id)
        if confirmed:
            _remember(user_id, "assistant", confirmed)
            return ChatResponse(reply=confirmed, intent="confirm", data={"saved": confirmed.startswith("Confirmed"), "proposal_id": pending.get("proposal_id")})
        return ChatResponse(reply="There is no pending timetable change to confirm.", intent="confirm")
    if re.fullmatch(r"(?:hi|hello|hey|hii|good morning|good afternoon|good evening)[!. ]*", lowered):
        return ChatResponse(reply="Hello! Welcome to POSHIKA. Ask me about nutrition, recipes, or your meal timetable.", intent="greeting")
    try:
        predicted_intent, confidence, model_name, alternatives = classify_intent_details(message)
    except Exception:
        predicted_intent, confidence, model_name, alternatives = "unsupported", 0.0, "unavailable", []
    explicit_action = bool(re.search(r"\b(replace|swap|change|generate|create|make)\b|\b(timetable|weekly plan|portion)\b", lowered))
    explicit_action = explicit_action or bool(re.search(r"\b(breakfast|lunch|snacks?|dinner)\b", lowered) and _extract_bounds(message))
    direct_nutrition = _nutrient(message) and not explicit_action and not re.search(r"\bmy\b|\bweekly\b|\btimetable\b|\b(today|yesterday|consumed|remaining)\b", lowered)
    if direct_nutrition or (predicted_intent == "nutrition_lookup" and not explicit_action):
        context_food = _memory(user_id).get("last_food")
        reply, data = _nutrition_answer(message, context_food, _memory(user_id).get("last_quantity"))
        if data.get("matched") is not False and data.get("food"):
            _memory(user_id)["last_food"] = data["food"]
            _memory(user_id)["last_quantity"] = data.get("grams")
            _memory(user_id)["last_unit"] = "g" if data.get("grams") is not None else None
            _memory(user_id)["last_nutrient"] = data.get("nutrient")
            _persist_memory(user_id)
        response = ChatResponse(reply=reply, intent="nutrition_lookup", data={**data, "classifier": model_name, "confidence": round(confidence, 4), "alternatives": alternatives})
        _remember(user_id, "assistant", reply)
        return response
    if confidence < 0.55 and predicted_intent in {"unsupported", "help", "recipe", "recipe_nutrition"} and not explicit_action:
        reply = "I’m not sure what you want to do. Do you want a nutrient lookup, recipe, ingredient nutrition estimate, weekly timetable, or meal replacement?"
        _remember(user_id, "assistant", reply)
        return ChatResponse(reply=reply, intent="clarification", data={"confidence": round(confidence, 4), "classifier": model_name, "alternatives": alternatives})
    reply, intent, data = _plan_answer(message, user_id)
    _remember(user_id, "assistant", reply)
    return ChatResponse(reply=reply, intent=intent,
                        data={**(data or {}), "classifier": model_name,
                              "confidence": round(confidence, 4),
                              "alternatives": alternatives})
