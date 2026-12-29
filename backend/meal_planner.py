from food_preferences import select_foods
from nutrition_assessment import require_nonclinical
from plan_nutrient_audit import audit_week

import random
import re
from collections import Counter
from health_filter import filter_foods


DAYS = [
    "Monday", "Tuesday", "Wednesday",
    "Thursday", "Friday", "Saturday", "Sunday"
]

MEALS = ("breakfast", "lunch", "snacks", "dinner")

MEAL_SHARES = {
    "breakfast": 0.25,
    "lunch": 0.35,
    "snacks": 0.15,
    "dinner": 0.25,
}

NUTRIENTS = {
    "calories": "calories_per_100g",
    "protein": "protein_per_100g",
    "carbs": "carbs_per_100g",
    "fats": "fats_per_100g",
    "fibre": "fibre_per_100g",
}

# Development serving ranges in grams
PORTIONS = {
    "breakfast": (100, 400),
    "lunch": (150, 450),
    "snacks": (75, 250),
    "dinner": (150, 400),
}

# Equivalent dishes must share one repetition count.
FOOD_ALIASES = {
    "puttu with kadala curry": "kadala curry with puttu",
    "kadala curry with puttu": "kadala curry with puttu",
}


def food_key(food):
    """
    Return a consistent identity for equivalent dishes.
    Used for daily and weekly repetition checks.
    """
    name = food["food_item"].lower().strip()
    name = re.sub(r"[^a-z0-9]+", " ", name).strip()

    return FOOD_ALIASES.get(name, name)


def nutrients_for_portion(food, grams):
    """Calculate estimated nutrients for a serving."""
    factor = grams / 100.0

    return {
        name: round(float(food[column]) * factor, 1)
        for name, column in NUTRIENTS.items()
    }


def choose_portion(food, meal, target_calories):
    """Choose an approximate portion for the meal target."""
    energy = float(food["calories_per_100g"])

    if energy <= 0:
        raise ValueError(
            f"Invalid calories for {food['food_item']}"
        )

    minimum, maximum = PORTIONS[meal]

    proposed = (target_calories / energy) * 100
    grams = round(proposed / 25) * 25

    return max(minimum, min(maximum, grams))


def validate_plan(weekly_plan, diet_type):
    """
    Enforce:
    1. Four meals every day.
    2. No equivalent dish twice in one day.
    3. No equivalent dish more than 3 times weekly.
    4. Omnivore balance: 2 veg + 2 nonveg daily.
    """
    weekly_counts = Counter()
    veg_total = 0
    nonveg_total = 0

    for day in weekly_plan:
        meals = day["meals"]

        if len(meals) != 4:
            raise AssertionError(
                f"{day['day']} must have 4 meals"
            )

        keys = [food_key(food) for food in meals]

        if len(keys) != len(set(keys)):
            raise AssertionError(
                f"Duplicate food on {day['day']}"
            )

        weekly_counts.update(keys)

        veg_today = sum(
            food["diet_type"] == "veg"
            for food in meals
        )

        nonveg_today = sum(
            food["diet_type"] == "nonveg"
            for food in meals
        )

        veg_total += veg_today
        nonveg_total += nonveg_today

        if diet_type == "omnivore":
            if veg_today != 2 or nonveg_today != 2:
                raise AssertionError(
                    f"Omnivore balance failed on {day['day']}"
                )

    if any(count > 3 for count in weekly_counts.values()):
        raise AssertionError(
            "A food exceeded 3 appearances per week"
        )

    if diet_type == "omnivore":
        if veg_total != 14 or nonveg_total != 14:
            raise AssertionError(
                "Weekly omnivore balance failed"
            )

    return {
        "total_meals": sum(
            len(day["meals"]) for day in weekly_plan
        ),
        "vegetarian_meals": veg_total,
        "nonvegetarian_meals": nonveg_total,
        "maximum_food_repetitions": max(
            weekly_counts.values(), default=0
        ),
    }


def totals_for(items):
    return {k: round(sum(m["nutrition"][k] for m in items), 1) for k in NUTRIENTS}


def balance_cost(values, calories, protein, fibre_reference):
    """Relative errors. Weights are tuning parameters, not clinical limits."""
    cost = 3 * abs(values["calories"] / calories - 1)
    if protein:
        fat = round(calories * .25 / 9)
        carbs = round((calories - 4 * protein - 9 * fat) / 4)
        for key, target, weight in (("protein", protein, 1.2),
                                    ("carbs", carbs, 1), ("fats", fat, 1)):
            if target > 0:
                delta = values[key] / target - 1
                cost += weight * abs(delta) + .5 * max(0, delta) ** 2
    # Discourage fibre losses relative to the starting plan.
    if fibre_reference > 0:
        cost += .25 * max(0, 1 - values["fibre"] / fibre_reference)
    return cost


def refine_day(entry, catalog, counts, favorites, calories, protein,
               *, replaced=None, slot=None, limits=None):
    """Greedy local search. Counts include the whole current week."""
    meals = entry["meals"]
    reference = entry["totals"]["fibre"]

    def score(items):
        totals = totals_for(items)
        penalty = 0
        if limits:
            excess = max(0, abs(totals["calories"] - calories) - limits[0])
            deficit = max(0, limits[1] - totals["protein"])
            if excess or deficit:
                penalty = 100 + 100 * (excess / calories + deficit / protein)
        share_error = sum(abs(m["nutrition"]["calories"] / calories
                              - MEAL_SHARES[m["meal"]]) for m in items)
        return (penalty + balance_cost(totals, calories, protein, reference)
                + .35 * share_error
                - .025 * sum(m["food_id"] in favorites for m in items))

    for _ in range(3):
        changed = False
        for i, old in enumerate(meals):
            category = old["meal"]
            if slot and category != slot:
                continue
            counts[food_key(old)] -= 1
            used = {food_key(m) for j, m in enumerate(meals) if j != i}
            if replaced:
                used.add(food_key(replaced[i]))
            best = old
            best_cost = score(meals) + .035 * counts[food_key(old)]
            low, high = PORTIONS[category]
            for food in catalog:
                if (food["food_category"] != category or food["diet_type"] != old["diet_type"]
                        or float(food["calories_per_100g"]) <= 0):
                    continue
                key = food_key(food)
                if key in used or counts[key] >= 3:
                    continue
                candidate = {k: food[k] for k in ("food_id", "food_item", "diet_type",
                                                   "ingredients", "preparation_method")}
                candidate.update(meal=category, health_warnings=food.get("health_warnings", []))
                for grams in range(low, high + 1, 25):
                    option = dict(candidate, portion_g=grams,
                                  nutrition=nutrients_for_portion(food, grams))
                    meals[i] = option
                    cost = score(meals) + .035 * counts[key]
                    if cost < best_cost:
                        best, best_cost = option, cost
            meals[i] = best
            counts[food_key(best)] += 1
            changed |= best is not old
        if not changed:
            break
    entry["totals"] = totals_for(meals)


def build_weekly_plan(
    diet_type="omnivore",
    condition="healthy",
    target_calories=2000,
    target_protein=None,
    seed=42,
    preferences=None,
    mode="personalized",
):
    from math import isfinite
    from catalogue import added_sugar_reference_rate

    diet_type = diet_type.lower().strip()
    condition = condition.lower().strip()

    reference_menu = mode == "reference_menu"

    if mode not in ("personalized", "reference_menu"):
        raise ValueError("Invalid planning mode")

    if reference_menu:
        if condition != "diabetes":
            raise ValueError(
                "Reference menu currently supports diabetes profiles"
            )

        if target_calories is not None or target_protein is not None:
            raise ValueError(
                "Reference menu does not accept personal intake targets"
            )
    else:
        require_nonclinical(condition)

        if target_calories is None or target_calories <= 0:
            raise ValueError("Calories must be positive")

        if target_protein is not None and target_protein <= 0:
            raise ValueError("Protein target must be positive")

    if diet_type not in ("veg", "nonveg", "omnivore"):
        raise ValueError("Invalid dietary preference")

    result = filter_foods(
        condition=condition,
        diet_type=diet_type,
    )

    catalog, favorites = select_foods(
        result["eligible_foods"],
        preferences,
    )

    extra = (
        "total_sugars_g",
        "added_sugars_g",
        "saturated_fat_g",
        "sodium_mg",
    )

    def valid_number(value):
        return (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and isfinite(value)
            and value >= 0
        )

    # Diabetes reference-menu data requirements
    if reference_menu:
        required = list(NUTRIENTS.values()) + [
            k + "_per_100g" for k in extra
        ]

        catalog = [
            food for food in catalog
            if all(
                valid_number(food.get(k))
                for k in required
                and not food.get("added_sugar_proxy")
and food["calories_per_100g"] > 0
            )
            and valid_number(food.get("serving_size_g"))
            and food["serving_size_g"] > 0
            and food["added_sugars_g_per_100g"]
                <= food["total_sugars_g_per_100g"]
        ]

    food_groups = {
        (meal, diet): []
        for meal in MEALS
        for diet in ("veg", "nonveg")
    }

    for food in catalog:
        key = food["food_category"], food["diet_type"]

        if key in food_groups:
            food_groups[key].append(food)

    rng = random.Random(seed)
    weekly_counts = Counter()
    weekly_plan = []

    for day_index, day_name in enumerate(DAYS):

        today_used = set()
        day_meals = []
        daily_totals = dict.fromkeys(NUTRIENTS, 0.0)

        if diet_type == "omnivore":
            patterns = [
                ("veg", "nonveg", "veg", "nonveg"),
                ("nonveg", "veg", "nonveg", "veg"),
                ("veg", "nonveg", "nonveg", "veg"),
                ("nonveg", "veg", "veg", "nonveg"),
            ]

            daily_diets = patterns[
                day_index % len(patterns)
            ]
        else:
            daily_diets = (diet_type,) * 4

        for meal, required_diet in zip(
            MEALS, daily_diets
        ):

            available = [
                food
                for food in food_groups[(meal, required_diet)]
                if food_key(food) not in today_used
                and weekly_counts[food_key(food)] < 3
                and float(food["calories_per_100g"]) > 0
            ]

            if not available:
                raise ValueError(
                    f"No eligible {required_diet} food "
                    f"for {meal} on {day_name}. "
                    "Too few recipes meet all restrictions "
                    "and repetition limits."
                )

            rng.shuffle(available)
            scored = []

            for food in available:

                if reference_menu:

                    grams = food["serving_size_g"]

                    nutrition = nutrients_for_portion(
                        food, grams
                        
                    )
                    fibre_density = (
                        1000 * food["fibre_per_100g"]
                        / food["calories_per_100g"]
                    )

                    sugar_density = (
                        1000 * food["added_sugars_g_per_100g"]
                        / food["calories_per_100g"]
                    )

                    sugar_rate = added_sugar_reference_rate(food)

                    fibre_rank = sum(
                        f["fibre_per_100g"]
                        < food["fibre_per_100g"]
                        for f in available
                    ) / len(available)

                    sugar_rank = sum(
                        added_sugar_reference_rate(f) > sugar_rate
                        for f in available
                    ) / len(available)

                    # Relative food-quality ranking.
                    # These weights are engineering priorities,
                    # not medical nutrient limits.
                    score = (
                        2 * weekly_counts[food_key(food)]
                        - 0.45 * fibre_rank
                        - 0.45 * sugar_rank
                        - 0.20 * (
                            food["food_id"] in favorites
                        )
                        - 0.60 * rng.random()
                    )

                else:

                    # Original healthy-user optimization
                    meal_target = (
                        target_calories * MEAL_SHARES[meal]
                    )

                    grams = choose_portion(
                        food, meal, meal_target
                    )

                    nutrition = nutrients_for_portion(
                        food, grams
                    )

                    calorie_gap = (
                        abs(
                            nutrition["calories"] - meal_target
                        ) / meal_target
                    )

                    protein_gap = 0.0

                    if target_protein is not None:
                        protein_target = (
                            target_protein * MEAL_SHARES[meal]
                        )

                        protein_gap = max(
                            0,
                            protein_target - nutrition["protein"]
                        ) / protein_target

                    score = (
                        calorie_gap
                        + 0.30 * protein_gap
                        + weekly_counts[food_key(food)] * 0.15
                        - (
                            0.025
                            if food["food_id"] in favorites
                            else 0
                        )
                    )

                scored.append(
                    (score, food, grams, nutrition)
                )

            _, selected, grams, nutrition = min(
                scored,
                key=lambda item: item[0]
            )

            selected_key = food_key(selected)

            today_used.add(selected_key)
            weekly_counts[selected_key] += 1

            entry = {
                "meal": meal,
                "food_id": selected["food_id"],
                "food_item": selected["food_item"],
                "diet_type": selected["diet_type"],
                "ingredients": selected["ingredients"],
                "preparation_method": selected[
                    "preparation_method"
                ],
                "nutrition": nutrition,
                "health_warnings": selected.get(
                    "health_warnings", []
                ),
            }

            if reference_menu:
                required = list(NUTRIENTS.values()) + [
            k + "_per_100g" for k in extra
        ]

        catalog = [
            food
            for food in catalog
            if all(valid_number(food.get(k)) for k in required)
            and not food.get("added_sugar_proxy")
            and food["calories_per_100g"] > 0
            and valid_number(food.get("serving_size_g"))
            and food["serving_size_g"] > 0
            and food["added_sugars_g_per_100g"]
                <= food["total_sugars_g_per_100g"]
        ]

        entry["added_sugar_proxy_g"] = None

        if selected.get("added_sugar_proxy"):
                    entry["added_sugar_proxy_g"] = (
                        nutrition["added_sugars_g"]
                    )

                    nutrition["added_sugars_g"] = None

        else:

                entry["portion_g"] = grams

                for key in NUTRIENTS:
                    daily_totals[key] += nutrition[key]

        day_meals.append(entry)

        day = {
            "day": day_name,
            "meals": day_meals,
        }

        if not reference_menu:
            day["totals"] = {
                key: round(value, 1)
                for key, value in daily_totals.items()
            }

        weekly_plan.append(day)

    if reference_menu:
        return {
            "mode": "reference_menu",
            "diet_type": diet_type,
            "condition": condition,
            "days": weekly_plan,
            "summary": validate_plan(
                weekly_plan, diet_type
            ),
            "personal_targets_inferred": False,
            "complete_daily_intake": False,
        }

    # Existing healthy-user refinement remains unchanged.
    for entry in weekly_plan:
        refine_day(
            entry,
            catalog,
            weekly_counts,
            favorites,
            target_calories,
            target_protein,
        )

    return {
        "diet_type": diet_type,
        "condition": condition,
        "target_calories": target_calories,
        "target_protein": target_protein,
        "days": weekly_plan,
        "summary": validate_plan(
            weekly_plan, diet_type
        ),
        "nutrition_audit": audit_week(
            weekly_plan,
            catalog,
            target_calories,
            target_protein,
        ),
        "disclaimer": (
            "Development meal plan using estimated "
            "nutritional values. Not a medically "
            "validated diet prescription."
        ),
    }

def build_target_review_week(
    approved_options,
    daily_targets,
    *,
    diet_type,
    complete_day_confirmed,
    meal_carb_targets=(),
    preferences=None,
    foods=None,
):
    """
    Select from externally approved food and portion options
    against supplied nutritional targets.

    Returns a candidate timetable for professional review.
    """

    from decimal import Decimal
    from itertools import product
    from math import prod
    from time import monotonic

    from food_loader import load_foods
    from condition_target_comparison import (
        TargetBound,
        compare_bounds,
    )
    from diabetes_carb_sugar import (
        MealCarbBound,
        validate_meal_targets,
    )
    from personalized_constraint_engine import decimal_value

    if complete_day_confirmed is not True:
        raise ValueError(
            "Supply approved options covering complete days"
        )

    if diet_type not in ("veg", "nonveg", "omnivore"):
        raise ValueError("Invalid dietary preference")

    if set(approved_options) != set(MEALS):
        raise ValueError(
            "Supply approved choices for all four meal slots"
        )

    targets = [
        TargetBound.model_validate(t)
        for t in daily_targets
    ]

    if any(t.basis != "daily_total" for t in targets):
        raise ValueError(
            "Explicit daily-total ranges are required"
        )

    by_nutrient = {
        t.nutrient: t for t in targets
    }

    if len(by_nutrient) != len(targets):
        raise ValueError("Duplicate nutrient target")

    for key in ("calories", "carbs", "protein", "fats"):

        bound = by_nutrient.get(key)

        if (
            bound is None
            or bound.minimum is None
            or bound.maximum is None
        ):
            raise ValueError(
                "Supply established energy and macronutrient ranges"
            )

    meal_bounds = [
        MealCarbBound.model_validate(t)
        for t in meal_carb_targets
    ]

    validate_meal_targets(meal_bounds)

    per_meal = {
        t.meal: t for t in meal_bounds
    }

    source = load_foods() if foods is None else foods

    source_index = {
        f["food_id"]: f for f in source
    }

    if len(source_index) != len(source):
        raise ValueError("Duplicate food ID")

    allowed, _ = select_foods(source, preferences)

    allowed_ids = {
        f["food_id"] for f in allowed
    }

    keys = tuple(by_nutrient)

    pools = {
        slot: [] for slot in MEALS
    }

    excluded_unknown = 0

    def stop(status):
        return {
            "status": status,
            "days": [],
            "summary": None,
            "requires_professional_review": True,
            "clinical_compliance": "not_assessed",
            "personal_targets_inferred": False,
            "target_verification": "not_verified",
            "excluded_unknown_options": excluded_unknown,
        }

    # Build the eligible portion pool.
    for slot in MEALS:

        seen = set()

        for option in approved_options[slot]:

            food_id = option["food_id"]

            grams = decimal_value(
                option["portion_g"],
                "approved portion"
            )

            if not Decimal(0) < grams <= Decimal(1000):
                raise ValueError(
                    "Unsupported supplied portion amount"
                )

            identity = (food_id, grams)

            if identity in seen:
                continue

            seen.add(identity)

            food = source_index.get(food_id)

            if (
                food is None
                or food["food_category"] != slot
            ):
                raise ValueError(
                    "Approved food ID or meal category mismatch"
                )

            if food_id not in allowed_ids:
                continue

            if (
                diet_type != "omnivore"
                and food["diet_type"] != diet_type
            ):
                continue

            contributions = {}

            for key in keys:

                raw = food.get(key + "_per_100g")

                if (
                    raw in (None, "")
                    or key in (
                        "free_sugars_g",
                        "iodine_ug",
                    )
                    or (
                        key == "added_sugars_g"
                        and food.get("added_sugar_proxy")
                    )
                    or (
                        key == "carbs"
                        and food.get("carb_basis")
                        != "Available carbohydrate estimate"
                    )
                ):
                    break

                contributions[key] = (
                    decimal_value(raw, key)
                    * grams
                    / Decimal(100)
                )

            if len(contributions) != len(keys):
                excluded_unknown += 1
                continue

            if slot in per_meal:

                bound = per_meal[slot]
                carbs = contributions["carbs"]

                if (
                    bound.minimum is not None
                    and carbs < bound.minimum
                ) or (
                    bound.maximum is not None
                    and carbs > bound.maximum
                ):
                    continue

            pools[slot].append((
                {
                    "meal": slot,
                    "food_id": food_id,
                    "food_item": food["food_item"],
                    "diet_type": food["diet_type"],
                    "approved_portion_g": float(grams),
                },
                contributions
            ))

    if not all(pools.values()):
        return stop(
            "no_evaluable_choices_for_slot"
        )

    # Computational search limit.
    if prod(len(pools[s]) for s in MEALS) > 20000:
        return stop("daily_search_limit")

    candidates = []

    # Find daily combinations satisfying the supplied bounds.
    for combination in product(
        *(pools[s] for s in MEALS)
    ):

        meals = [
            entry[0] for entry in combination
        ]

        identities = [
            food_key(m) for m in meals
        ]

        if len(set(identities)) != 4:
            continue

        if diet_type == "omnivore" and sum(
            m["diet_type"] == "veg" for m in meals
        ) != 2:
            continue

        totals = {
            key: sum(
                (
                    entry[1][key]
                    for entry in combination
                ),
                Decimal(0)
            )
            for key in keys
        }

        comparison = compare_bounds(
            targets,
            totals,
            {},
            "reported_clinician",
        )

        if comparison["comparison_status"] == (
            "within_all_supplied_bounds_estimate"
        ):
            candidates.append((
                meals,
                identities,
                totals,
            ))

    if not candidates:
        return stop(
            "no_matching_day_for_supplied_inputs"
        )

    used = Counter()
    week = []
    nodes = 0
    exhausted = False
    deadline = monotonic() + 2

    # Assemble a complete week with repetition prevention.
    def search(day_index):

        nonlocal nodes, exhausted

        if day_index == len(DAYS):
            return True

        if nodes >= 2000 or monotonic() >= deadline:
            exhausted = True
            return False

        nodes += 1

        ordered = sorted(
            candidates,
            key=lambda c: sum(
                used[k] for k in c[1]
            )
        )

        for meals, identities, totals in ordered:

            if any(
                used[k] >= 3 for k in identities
            ):
                continue

            used.update(identities)

            week.append({
                "day": DAYS[day_index],
                "meals": [
                    dict(m) for m in meals
                ],
                "estimated_target_nutrients": {
                    k: float(v)
                    for k, v in totals.items()
                },
            })

            if search(day_index + 1):
                return True

            week.pop()
            used.subtract(identities)

            if exhausted:
                return False

        return False

    if not search(0):
        return stop(
            "weekly_search_limit"
            if exhausted
            else "no_matching_week"
        )

    output = stop("matching_week_for_review")

    output["days"] = week
    output["summary"] = validate_plan(
        week, diet_type
    )

    return output

if __name__ == "__main__":

    plan = build_weekly_plan(
        diet_type="omnivore",
        condition="healthy",
        target_calories=2000,
        target_protein=100,
    )

    print("NutriAI - Seven-Day Meal Planner")
    print("--------------------------------")

    for day in plan["days"]:
        print(f"\n{day['day']}")

        for food in day["meals"]:
            print(
                f"  {food['meal'].title()}: "
                f"{food['food_item']} "
                f"({food['portion_g']} g)"
            )

        print(
            "  Daily nutrition:",
            day["totals"]
        )

    print(
        "\nWeekly summary:",
        plan["summary"]
    )
