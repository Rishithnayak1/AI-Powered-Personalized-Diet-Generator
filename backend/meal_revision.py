from food_preferences import select_foods
from nutrition_assessment import require_nonclinical
from plan_nutrient_audit import audit_week
import random

from collections import Counter
from copy import deepcopy
from itertools import product

from health_filter import filter_foods

from meal_planner import (
    MEALS,
    MEAL_SHARES,
    NUTRIENTS,
    PORTIONS,
    choose_portion,
    food_key,
    nutrients_for_portion,
    validate_plan,
    balance_cost, refine_day, totals_for,
)


# ==========================================
# FIND SUITABLE FOOD ALTERNATIVES
# ==========================================

def alternatives(old, catalog, counts, calories, full_range=False, diet_type=None):

    slot = old["meal"]

    for food in catalog:

        # Maintain meal category
        if food["food_category"] != slot:
            continue

        # Maintain dietary preference
        if food["diet_type"] != (diet_type or old["diet_type"]):
            continue

        # Exclude the current food
        if food_key(food) == food_key(old):
            continue

        # Prevent excessive weekly repetition
        if counts[food_key(food)] >= 3:
            continue

        if float(food["calories_per_100g"]) <= 0:
            continue

        # Calculate suitable serving size
        ideal = choose_portion(
            food,
            slot,
            calories * MEAL_SHARES[slot]
        )

        low, high = PORTIONS[slot]

        # Evaluate multiple portion sizes
        for grams in range(
            low if full_range else max(low, ideal - 50),
            high + 1 if full_range else min(high, ideal + 50) + 1,
            25
        ):

            yield {
                "meal": slot,
                "food_id": food["food_id"],
                "food_item": food["food_item"],
                "diet_type": food["diet_type"],
                "portion_g": grams,
                "ingredients": food["ingredients"],
                "preparation_method": food[
                    "preparation_method"
                ],
                "nutrition": nutrients_for_portion(
                    food, grams
                ),
                "health_warnings": food.get(
                    "health_warnings", []
                ),
            }


# ==========================================
# MEAL REGENERATION ENGINE
# ==========================================

def revise(original, day=None, meal=None, *, rng=None, preferences=None, replacement_diet_type=None):

    rng = rng or random.Random()

    # Preserve the original meal plan
    require_nonclinical(original["condition"])
    plan = deepcopy(original)

    days = plan["days"]

    # Validate requested day and meal
    if day is not None and day not in range(7):
        raise ValueError("Invalid day selected.")

    if meal is not None and (
        day is None or meal not in MEALS
    ):
        raise ValueError("Invalid meal selected.")

    # Apply existing health restrictions
    result = filter_foods(
        condition=plan["condition"],
        diet_type=plan["diet_type"]
    )

    catalog, favorites = select_foods(result["eligible_foods"], preferences)
    replacement_catalog = catalog
    replacement_favorites = favorites
    if replacement_diet_type:
        replacement_result = filter_foods(
            condition=plan["condition"],
            diet_type=replacement_diet_type,
        )
        replacement_catalog, replacement_favorites = select_foods(
            replacement_result["eligible_foods"], preferences
        )
    revision_catalog = {
        food["food_id"]: food
        for food in [*catalog, *replacement_catalog]
    }

    calories = plan["target_calories"]
    protein = plan["target_protein"]

    counts = Counter()

    eligible = {
        food["food_id"]
        for food in catalog
    }

    # Count foods that remain unchanged
    for i, entry in enumerate(days):

        for item in entry["meals"]:

            if (
                (day is not None and i != day)
                or (meal and item["meal"] != meal)
            ):

                if item["food_id"] not in eligible:
                    raise ValueError(
                        "Food eligibility changed. "
                        "Regenerate the entire week."
                    )

                counts[food_key(item)] += 1


    # ======================================
    # GENERATE REPLACEMENT CANDIDATES
    # ======================================

    for i, entry in enumerate(days):

        if day is not None and day != i:
            continue

        pools = []

        for old in entry["meals"]:

            if meal and old["meal"] != meal:

                pools.append([old])

            else:

                pools.append(
                    list(
                        alternatives(
                            old,
                            replacement_catalog,
                            counts,
                            calories, full_range=bool(meal),
                            diet_type=replacement_diet_type,
                        )
                    )
                )

        # Individual food replacement
        if meal:

            candidates = product(*pools)

        # Daily or weekly regeneration
        elif all(pools):

            candidates = (
                [
                    rng.choice(pool)
                    for pool in pools
                ]
                for _ in range(3000)
            )

        else:

            candidates = ()


        # ==================================
        # NUTRITIONAL TARGET VALIDATION
        # ==================================

        best = None
        score = float("inf")

        fallback = None
        nearest = float("inf")
        previous = entry["totals"]

        energy_limit = max(
            0.05 * calories,
            abs(previous["calories"] - calories)
        )

        protein_floor = min(
            0.95 * protein,
            previous["protein"]
        )


        # ==================================
        # WEIGHTED HEURISTIC SCORING
        # ==================================

        for items in candidates:

            energy = round(
                sum(
                    item["nutrition"]["calories"]
                    for item in items
                ),
                1
            )

            grams = round(
                sum(
                    item["nutrition"]["protein"]
                    for item in items
                ),
                1
            )

            keys = [
                food_key(item)
                for item in items
            ]

            # Prevent duplicate foods in a day
            if len(set(keys)) != len(items):
                continue

            # Keep a starting point for local repair if sampling misses the limits.
            gap = (max(0, abs(energy - calories) - energy_limit) / calories
                   + max(0, protein_floor - grams) / protein)
            if gap:
                if gap < nearest:
                    nearest, fallback = gap, list(items)
                continue

            repetition_penalty = (
                0.015 * sum(
                    counts[key]
                    for key in keys
                )
            )

            variation = rng.random() * 0.012

            cost = (
                balance_cost(totals_for(items), calories, protein, previous["fibre"])
                + repetition_penalty
                + variation
                - 0.025 * sum(item["food_id"] in replacement_favorites for item in items)
            )

            if cost < score:

                score = cost
                best = list(items)


        # ==================================
        # HANDLE UNAVAILABLE ALTERNATIVES
        # ==================================

        if best is None:
            best = fallback
        if best is None:

            raise ValueError(
                f"No suitable alternative found "
                f"for {entry['day']}. "
                "Your original plan remains unchanged. "
                "Try another meal or regenerate "
                "the entire day."
            )


        # ==================================
        # UPDATE MEALS AND NUTRITION
        # ==================================

        counts.update(food_key(item) for item in best)
        # Unchanged meals were already counted before the candidate search.
        if meal:
            counts.subtract(food_key(m) for m in best if m["meal"] != meal)
        original_meals = entry["meals"]
        entry["meals"] = best
        refine_day(entry, list(revision_catalog.values()), counts, replacement_favorites, calories, protein,
                   replaced=original_meals, slot=meal,
                   limits=(energy_limit, protein_floor))
        totals = entry["totals"]

        if (
            abs(totals["calories"] - calories) > energy_limit
            or totals["protein"] < protein_floor
        ):
            raise ValueError(
                f"No suitable replacement for {entry['day']}. "
                "Your original plan remains unchanged."
            )

        # Daily nutrient second optimization pass
        refine_day(
            entry,
            list(revision_catalog.values()),
            counts,
            replacement_favorites,
            calories,
            protein,
            replaced=original_meals,
            slot=meal,
            limits=(
                energy_limit,
                protein_floor
            ),
            enforce_limits=True,
            macro_targets=plan.get("macro_targets"),
        )

        # Verify nutritional tolerances after refinement
        totals = entry["totals"]

        if (
            abs(totals["calories"] - calories)
            > energy_limit + 1e-8

            or totals["protein"]
            < protein_floor - 1e-8
        ):
            raise ValueError(
                f"No suitable replacement for {entry['day']}. "
                "Your original plan remains unchanged."
            )

    # ======================================
    # FINAL WEEKLY PLAN VALIDATION
    # ======================================

    from daily_limits import verify
    index = revision_catalog
    for entry in days:
        verify(entry["meals"], index, calories)
    plan["summary"] = validate_plan(
        days,
        plan["diet_type"]
    )

    plan["nutrition_audit"] = audit_week(days, catalog, calories, protein)
    return plan
