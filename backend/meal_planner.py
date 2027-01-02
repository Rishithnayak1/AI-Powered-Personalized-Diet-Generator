from food_preferences import select_foods
from nutrition_assessment import require_nonclinical
from plan_nutrient_audit import audit_week
from health_filter import filter_foods

import random
import re
from collections import Counter


# ==========================================
# CONSTANTS
# ==========================================

DAYS = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday"
]

MEALS = (
    "breakfast",
    "lunch",
    "snacks",
    "dinner"
)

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

FOOD_ALIASES = {
    "puttu with kadala curry": "kadala curry with puttu",
    "kadala curry with puttu": "kadala curry with puttu",
}


# ==========================================
# FOOD IDENTIFICATION
# ==========================================

def food_key(food):
    """
    Return a consistent identity for equivalent dishes.
    Used for daily and weekly repetition checks.
    """

    name = food["food_item"].lower().strip()

    name = re.sub(
        r"[^a-z0-9]+",
        " ",
        name
    ).strip()

    return FOOD_ALIASES.get(name, name)


# ==========================================
# PORTION NUTRITION CALCULATION
# ==========================================

def nutrients_for_portion(food, grams):

    factor = grams / 100.0

    return {
        name: round(float(food[column]) * factor, 1)
        for name, column in NUTRIENTS.items()
    }


# ==========================================
# PORTION SELECTION
# ==========================================

def choose_portion(food, meal, target_calories):

    energy = float(food["calories_per_100g"])

    if energy <= 0:
        raise ValueError(
            f"Invalid calories for {food['food_item']}"
        )

    minimum, maximum = PORTIONS[meal]

    proposed = (
        target_calories / energy
    ) * 100

    grams = round(proposed / 25) * 25

    return max(
        minimum,
        min(maximum, grams)
    )


# ==========================================
# WEEKLY PLAN VALIDATION
# ==========================================

def validate_plan(weekly_plan, diet_type):

    weekly_counts = Counter()

    veg_total = 0
    nonveg_total = 0

    for day in weekly_plan:

        meals = day["meals"]

        if len(meals) != 4:
            raise AssertionError(
                f"{day['day']} must have 4 meals"
            )

        keys = [
            food_key(food)
            for food in meals
        ]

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
                    f"Omnivore balance failed "
                    f"on {day['day']}"
                )

    if any(
        count > 3
        for count in weekly_counts.values()
    ):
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
            len(day["meals"])
            for day in weekly_plan
        ),
        "vegetarian_meals": veg_total,
        "nonvegetarian_meals": nonveg_total,
        "maximum_food_repetitions": max(
            weekly_counts.values(),
            default=0
        ),
    }


# ==========================================
# NUTRITIONAL TOTALS
# ==========================================

def totals_for(items):

    return {
        key: round(
            sum(
                meal["nutrition"][key]
                for meal in items
            ),
            1
        )
        for key in NUTRIENTS
    }


# ==========================================
# NUTRITIONAL BALANCE COST FUNCTION
# ==========================================

def balance_cost(
    values,
    calories,
    protein,
    fibre_reference
):
    """
    Relative-error scoring.

    Weights are engineering tuning parameters,
    not clinical nutrient limits.
    """

    cost = 3 * abs(
        values["calories"] / calories - 1
    )

    if protein:

        fat = round(
            calories * 0.25 / 9
        )

        carbs = round(
            (
                calories
                - 4 * protein
                - 9 * fat
            ) / 4
        )

        targets = (
            ("protein", protein, 1.2),
            ("carbs", carbs, 1),
            ("fats", fat, 1),
        )

        for key, target, weight in targets:

            if target > 0:

                delta = (
                    values[key] / target - 1
                )

                cost += (
                    weight * abs(delta)
                    + 0.5 * max(0, delta) ** 2
                )

    # Discourage fibre losses during refinement.
    if fibre_reference > 0:

        cost += 0.25 * max(
            0,
            1 - values["fibre"] / fibre_reference
        )

    return cost


# ==========================================
# LOCAL SEARCH AND SODIUM-AWARE REFINEMENT
# ==========================================
def adult_check(catalog, calories):

    from decimal import Decimal

    energy = Decimal(str(calories))

    fields = (
        "sodium_mg",
        "added_sugars_g",
        "saturated_fat_g",
        "fibre",
        "fats",
    )

    rates = {}

    for food in catalog:

        if food.get("added_sugar_proxy"):
            continue

        values = [
            food.get(key + "_per_100g")
            for key in fields
        ]

        if all(
            type(value) in (int, float, Decimal)
            and Decimal(str(value)).is_finite()
            and value >= 0
            for value in values
        ):

            rates[food["food_id"]] = tuple(
                Decimal(str(value))
                for value in values
            )

    def check(items):

        totals = [Decimal(0)] * 5

        for item in items:

            row = rates.get(item["food_id"])

            if row is None:

                return 1000000, [
                    "Missing or unverified nutrient data"
                ]

            factor = (
                Decimal(str(item["portion_g"]))
                / Decimal(100)
            )

            for i, value in enumerate(row):

                totals[i] += value * factor

        sodium, sugar, sat, fibre, fat = totals

        tests = [

            # Sodium below 2000 mg
            ("Sodium", sodium, 2000, True),

            # Added sugar below 5% energy
            ("Added sugar", sugar * 80, energy, True),

            # Saturated fat at most 10% energy
            ("Saturated fat", sat * 90, energy, False),

            # Fibre at least 25 grams
            ("Low fibre", 25 - fibre, 0, False),

            # Total fat at least 15% energy
            ("Low fat", energy - fat * 60, 0, False),

            # Total fat at most 30% energy
            ("High fat", fat * 30, energy, False),
        ]

        errors = []

        cost = 0.0

        for name, value, limit, strict in tests:

            if value > limit or (
                strict and value == limit
            ):

                errors.append(name)

                scale = limit or (
                    25 if name == "Low fibre"
                    else energy
                )

                cost += 100 + 100 * float(
                    (value - limit) / scale
                )

        return cost, errors

    return check
def refine_day(
    entry,
    catalog,
    counts,
    favorites,
    calories,
    protein,
    *,
    replaced=None,
    slot=None,
    limits=None,
    macro_targets=None,
    enforce_limits=False
):

    if enforce_limits:
        from daily_limits import solve
        return solve(entry, catalog, counts, favorites, calories, limits, replaced, slot, macro_targets)

    meals = entry["meals"]
    reference = entry["totals"]["fibre"]

    def score(items):

        totals = totals_for(items)

        penalty = 0

        if limits:

            excess = max(
                0,
                abs(
                    totals["calories"] - calories
                ) - limits[0]
            )

            deficit = max(
                0,
                limits[1] - totals["protein"]
            )

            if (
                excess > 1e-8
                or deficit > 1e-8
            ):


                penalty = 100 + 100 * (
                    excess / calories
                    + (
                        deficit / protein
                        if protein else 0
                    )
                )

        share_error = sum(
            abs(
                m["nutrition"]["calories"]
                / calories
                - MEAL_SHARES[m["meal"]]
            )
            for m in items
        )

        return (
            penalty
            + balance_cost(
                totals,
                calories,
                protein,
                reference
            )
            + 0.35 * share_error
            - 0.025 * sum(
                m["food_id"] in favorites
                for m in items
            )
        )

    # ======================================
    # GREEDY LOCAL SEARCH
    # ======================================

    for _ in range(3):

        changed = False

        for i, old in enumerate(meals):

            category = old["meal"]

            if slot and category != slot:
                continue

            counts[food_key(old)] -= 1

            used = {
                food_key(m)
                for j, m in enumerate(meals)
                if j != i
            }

            if replaced:
                used.add(
                    food_key(replaced[i])
                )

            best = old

            best_cost = (
                score(meals)
                + 0.035 * counts[food_key(old)]
            )

            low, high = PORTIONS[category]

            for food in catalog:

                if (
                    food["food_category"] != category
                    or food["diet_type"] != old["diet_type"]
                    or float(food["calories_per_100g"]) <= 0
                ):
                    continue

                key = food_key(food)

                if (
                    key in used
                    or counts[key] >= 3
                ):
                    continue

                candidate = {
                    k: food[k]
                    for k in (
                        "food_id",
                        "food_item",
                        "diet_type",
                        "ingredients",
                        "preparation_method"
                    )
                }

                candidate.update(
                    meal=category,
                    health_warnings=food.get(
                        "health_warnings",
                        []
                    )
                )

                for grams in range(
                    low,
                    high + 1,
                    25
                ):

                    option = dict(
                        candidate,
                        portion_g=grams,
                        nutrition=nutrients_for_portion(
                            food,
                            grams
                        )
                    )

                    meals[i] = option

                    cost = (
                        score(meals)
                        + 0.035 * counts[key]
                    )

                    if cost < best_cost:

                        best = option
                        best_cost = cost

            meals[i] = best

            counts[
                food_key(best)
            ] += 1

            changed |= best is not old

        if not changed:
            break

    entry["totals"] = totals_for(meals)


# ==========================================
# WEEKLY MEAL GENERATION ENGINE
# ==========================================


class _NoReferenceWeek(ValueError):
    """A proven infeasible search, distinct from timeout or verification failure."""


def _portion_options(catalog):
    # The same scale set as diabetes target review. Keep each recipe's
    # identity and per-100-g rates, so all portions share repetition limits.
    for food in catalog:
        base = food["serving_size_g"]
        yield food
        for scale in (0.75, 1.25):
            grams = round(base * scale, 2)
            if 0 < grams <= 1000 and grams != base:
                yield dict(food, serving_size_g=grams, catalogue_serving_g=base,
                           portion_scale=scale)


def reference_choices(catalog, diet, favorites, rng, carb_ranges=None, reference_revision=None):
    """Try recorded servings first. Never relax supplied limits."""
    if not catalog:
        raise ValueError("No eligible reference recipes.")
    try:
        return _solve_reference(catalog, diet, favorites, rng, carb_ranges, reference_revision)
    except _NoReferenceWeek:
        if not carb_ranges:
            raise
    # Expand the original eligible pool before testing portion-specific carbs.
    try:
        return _solve_reference(list(_portion_options(catalog)), diet, favorites,
                                rng, carb_ranges, reference_revision)
    except _NoReferenceWeek as exc:
        raise ValueError(
            "No week fits the available portions, nutrient ranges and variety limits."
        ) from exc


def _solve_reference(catalog, diet, favorites, rng, carb_ranges, reference_revision=None):

    import numpy as np

    from scipy.optimize import (
        milp,
        LinearConstraint,
        Bounds,
    )

    from scipy.sparse import csr_matrix

    if carb_ranges:
        catalog = [f for f in catalog if carb_ranges.accepts(f)]
        if not catalog:
            raise _NoReferenceWeek("No eligible portions match the carbohydrate ranges.")
    n = len(catalog)

    keys = [
        food_key(food)
        for food in catalog
    ]

    groups = {
        key: [
            i
            for i, value in enumerate(keys)
            if value == key
        ]
        for key in set(keys)
    }

    rows = []
    cols = []
    vals = []
    lo = []
    hi = []

    # ==========================================
    # CONSTRAINT MATRIX CONSTRUCTION
    # ==========================================

    def add(indices, low, high, values=None):

        for j in indices:

            rows.append(len(lo))

            cols.append(j)

            vals.append(
                1
                if values is None
                else values[j % n]
            )

        lo.append(low)

        hi.append(high)

    # ==========================================
    # NUTRIENTS PER RECORDED SERVING
    # ==========================================

    def amounts(key):

        return np.array([
            food[key + "_per_100g"]
            * food["serving_size_g"]
            / 100

            for food in catalog
        ])

    kcal, fibre, sodium, sugar = map(
        amounts,
        (
            "calories",
            "fibre",
            "sodium_mg",
            "added_sugars_g",
        ),
    )

    # ==========================================
    # SEVEN-DAY CONSTRAINTS
    # ==========================================

    for d in range(7):

        day = range(
            d * n,
            (d + 1) * n
        )

        if carb_ranges and carb_ranges.daily:
            low, high = carb_ranges.daily
            add(day, float(low), float(high), amounts("carbs"))

        if carb_ranges:
            for key, (low, high) in carb_ranges.extra_ranges().items():
                add(day, float(low), float(high), amounts(key))

        # Exactly one recipe per meal category

        for slot in MEALS:

            add(
                [
                    j
                    for j in day

                    if catalog[j % n]["food_category"]
                    == slot
                ],
                1,
                1,
            )

        # Omnivore users receive two vegetarian
        # and two non-vegetarian meals each day.

        if diet == "omnivore":

            add(
                [
                    j
                    for j in day

                    if catalog[j % n]["diet_type"]
                    == "veg"
                ],
                2,
                2,
            )

        # Prevent identical recipes on the same day.

        for ids in groups.values():

            if len(ids) > 1:

                add(
                    [
                        d * n + i
                        for i in ids
                    ],
                    0,
                    1,
                )

        # ======================================
        # DAILY SODIUM CONSTRAINT
        # ======================================

        # Small numerical margin below 2000 mg
        # to accommodate rounding.

        add(
            day,
            0,
            1999.997,
            sodium,
        )

        # ======================================
        # DAILY FIBRE DENSITY CONSTRAINT
        # ======================================

        # Fibre >= 14 g per 1000 kcal

        add(
            day,
            0,
            np.inf,
            fibre - 0.014 * kcal,
        )

        # Verify rounded display values as well.

        add(
            day,
            0,
            np.inf,
            np.round(fibre, 1)
            - 0.014 * np.round(kcal, 1),
        )

    # ==========================================
    # WEEKLY REPETITION CONSTRAINT
    # ==========================================

    for ids in groups.values():

        add(
            [
                d * n + i

                for d in range(7)

                for i in ids
            ],
            0,
            3,
        )

    # ==========================================
    # SPARSE CONSTRAINT MATRIX
    # ==========================================

    upper = np.ones(7 * n)
    if reference_revision:
        from reference_revision import base_id
        if reference_revision.scope == "meal":
            positions = reference_revision.positions()
            names = {f["food_id"]: food_key(f) for f in catalog}
            upper = np.array([
                float(reference_revision.allows(d, f["food_category"], f["food_id"],
                                                f["serving_size_g"], positions, names))
                for d in range(7) for f in catalog
            ])
        else:
            old_ids = reference_revision.old_ids()
            add([d*n+i for d in range(7) for i, f in enumerate(catalog)
                 if base_id(f["food_id"]) not in old_ids], 1, np.inf)

    matrix = csr_matrix(
        (
            vals,
            (rows, cols),
        ),
        shape=(len(lo), 7 * n),
    )

    # ==========================================
    # OPTIMIZATION OBJECTIVE
    # ==========================================

    # Prefer lower added-sugar density.
    # Include preference and variety weights.

    cost = [

        rng.random()

        # A scaled portion costs one additional unit, the width of the
        # random variety term. This is a preference, never a hard limit.
        + int("portion_scale" in food)
        + sugar[i] / kcal[i] * 100

        - 0.25 * (
            food["food_id"] in favorites
        )

        for d in range(7)

        for i, food in enumerate(catalog)
    ]

    # ==========================================
    # MIXED INTEGER LINEAR PROGRAMMING
    # ==========================================

    result = milp(

        cost,

        integrality=1,

        bounds=Bounds(
            0,
            upper,
        ),

        constraints=LinearConstraint(
            matrix,
            lo,
            hi,
        ),

        options={
            "time_limit": 10,
        },
    )

    # ==========================================
    # INFEASIBILITY HANDLING
    # ==========================================

    if result.x is None:

        if result.status == 2:

            raise _NoReferenceWeek(
                "No week fits the reference servings, "
                "nutrient ranges and variety limits."
            )

        raise ValueError(
            "Weekly search incomplete. Please retry."
        )

    # ==========================================
    # SOLUTION VERIFICATION
    # ==========================================

    x = (
        result.x > 0.5
    ).astype(int)

    if (

        np.any(x > upper)
        or np.any(
            matrix @ x
            < np.array(lo) - 1e-7
        )

        or np.any(
            matrix @ x
            > np.array(hi) + 1e-7
        )
    ):

        raise ValueError(
            "Reference week failed verification."
        )

    # ==========================================
    # RETURN SELECTED RECIPES
    # ==========================================

    return {

        (
            j // n,
            catalog[j % n]["food_category"],
        ): catalog[j % n]

        for j in np.flatnonzero(x)
    }


def build_weekly_plan(
    diet_type="omnivore",
    condition="healthy",
    target_calories=2000,
    target_protein=None,
    seed=42,
    preferences=None,
    mode="personalized",
    carb_ranges=None,
    target_carbs=None,
    target_fats=None,
    reference_revision=None,
):

    from math import isfinite, fsum

    diet_type = diet_type.lower().strip()

    condition = condition.lower().strip()

    reference_menu = (
        mode == "reference_menu"
    )

    macro_targets = None
    if target_carbs is not None or target_fats is not None:
        amounts = (target_calories, target_protein, target_carbs, target_fats)
        if reference_menu or any(
            not isinstance(x, (float, int)) or isinstance(x, bool)
            or not isfinite(x) or x <= 0 for x in amounts
        ):
            raise ValueError("Supply four positive finite targets for general planning.")
        macro_targets = dict(zip(("calories", "protein", "carbs", "fats"), amounts))

    if reference_revision and not reference_menu:
        raise ValueError("Reference revisions require reference menu mode.")

    if carb_ranges and not reference_menu:
        raise ValueError("Carbohydrate ranges require a diabetes reference menu.")

    if mode not in (
        "personalized",
        "reference_menu"
    ):
        raise ValueError(
            "Invalid planning mode"
        )

    # ======================================
    # PLANNING MODE VALIDATION
    # ======================================

    if reference_menu:

        if condition != "diabetes":
            raise ValueError(
                "Reference menu currently "
                "supports diabetes profiles"
            )

        if (
            target_calories is not None
            or target_protein is not None
        ):
            raise ValueError(
                "Reference menu does not accept "
                "personal intake targets"
            )

    else:

        require_nonclinical(condition)

        if (
            target_calories is None
            or target_calories <= 0
        ):
            raise ValueError(
                "Calories must be positive"
            )

        if (
            target_protein is not None
            and target_protein <= 0
        ):
            raise ValueError(
                "Protein target must be positive"
            )

    if diet_type not in (
        "veg",
        "nonveg",
        "omnivore"
    ):
        raise ValueError(
            "Invalid dietary preference"
        )

    # ======================================
    # HEALTH AND PREFERENCE FILTERING
    # ======================================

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

    # ======================================
    # DIABETES DATA ELIGIBILITY CONSTRAINTS
    # ======================================

    if reference_menu:

        required = list(NUTRIENTS.values()) + [
            k + "_per_100g"
            for k in extra
        ]

        catalog = [
            food
            for food in catalog

            if all(
                valid_number(food.get(k))
                for k in required
            )

            and not food.get("added_sugar_proxy")

            and food["calories_per_100g"] > 0

            and valid_number(
                food.get("serving_size_g")
            )

            and food["serving_size_g"] > 0

            and food["added_sugars_g_per_100g"]
                <= food["total_sugars_g_per_100g"]
        ]

    # ======================================
    # FOOD CATEGORY GROUPING
    # ======================================

    food_groups = {
        (meal, diet): []
        for meal in MEALS
        for diet in ("veg", "nonveg")
    }

    for food in catalog:

        key = (
            food["food_category"],
            food["diet_type"]
        )

        if key in food_groups:

            food_groups[key].append(food)

    rng = random.Random(seed)

    if reference_menu:

        choices = reference_choices(
            catalog,
            diet_type,
            favorites,
            rng,
            carb_ranges,
            reference_revision,
        )

    weekly_counts = Counter()

    weekly_plan = []

    # ======================================
    # SEVEN-DAY TIMETABLE GENERATION
    # ======================================

    for day_index, day_name in enumerate(DAYS):

        today_used = set()

        day_meals = []

        daily_totals = dict.fromkeys(
            NUTRIENTS,
            0.0
        )

        # ==================================
        # DIETARY PATTERN
        # ==================================

        if diet_type == "omnivore":

            patterns = [
                (
                    "veg",
                    "nonveg",
                    "veg",
                    "nonveg"
                ),
                (
                    "nonveg",
                    "veg",
                    "nonveg",
                    "veg"
                ),
                (
                    "veg",
                    "nonveg",
                    "nonveg",
                    "veg"
                ),
                (
                    "nonveg",
                    "veg",
                    "veg",
                    "nonveg"
                ),
            ]

            daily_diets = patterns[
                day_index % len(patterns)
            ]

        else:

            daily_diets = (
                diet_type,
            ) * 4

        # ==================================
        # INDIVIDUAL MEAL SELECTION
        # ==================================

        for meal, required_diet in zip(
            MEALS,
            daily_diets
        ):

            if reference_menu:

                selected = choices[
                    day_index,
                    meal
                ]

                grams = selected[
                    "serving_size_g"
                ]

                nutrition = nutrients_for_portion(
                    selected,
                    grams,
                )

            else:

                available = [
                    food
                    for food in food_groups[
                        (meal, required_diet)
                    ]

                    if food_key(food)
                        not in today_used

                    and weekly_counts[
                        food_key(food)
                    ] < 3

                    and float(
                        food["calories_per_100g"]
                    ) > 0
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


                    meal_target = (
                        target_calories
                        * MEAL_SHARES[meal]
                    )

                    grams = choose_portion(
                        food,
                        meal,
                        meal_target
                    )

                    nutrition = nutrients_for_portion(
                        food,
                        grams
                    )

                    calorie_gap = (
                        abs(
                            nutrition["calories"]
                            - meal_target
                        ) / meal_target
                    )

                    protein_gap = 0.0

                    if target_protein is not None:

                        protein_target = (
                            target_protein
                            * MEAL_SHARES[meal]
                        )

                        protein_gap = max(
                            0,

                            protein_target
                            - nutrition["protein"]

                        ) / protein_target

                    score = (
                        calorie_gap

                        + 0.30 * protein_gap

                        + weekly_counts[
                            food_key(food)
                        ] * 0.15

                        - (
                            0.025

                            if food["food_id"]
                            in favorites

                            else 0
                        )
                    )

                    scored.append(
                        (
                            score,
                            food,
                            grams,
                            nutrition
                        )
                    )

                # ==============================
                # SELECT BEST CANDIDATE
                # ==============================

                _, selected, grams, nutrition = min(
                    scored,
                    key=lambda item: item[0]
                )

            selected_key = food_key(
                selected
            )

            today_used.add(
                selected_key
            )

            weekly_counts[
                selected_key
            ] += 1

            entry = {
                "meal": meal,

                "food_id": selected[
                    "food_id"
                ],

                "food_item": selected[
                    "food_item"
                ],

                "diet_type": selected[
                    "diet_type"
                ],

                "ingredients": selected[
                    "ingredients"
                ],

                "preparation_method": selected[
                    "preparation_method"
                ],

                "nutrition": nutrition,

                "health_warnings": selected.get(
                    "health_warnings",
                    []
                ),
            }

            # ==============================
            # REFERENCE SERVING CALCULATIONS
            # ==============================

            if reference_menu:

                entry[
                    "reference_serving_g"
                ] = grams
                entry["catalogue_serving_g"] = selected.get("catalogue_serving_g", grams)
                entry["portion_scale"] = selected.get("portion_scale", 1.0)

                for key in extra:

                    nutrition[key] = round(
                        selected[
                            key + "_per_100g"
                        ] * grams / 100,
                        3
                    )

                entry[
                    "added_sugar_proxy_g"
                ] = None

                if selected.get(
                    "added_sugar_proxy"
                ):

                    entry[
                        "added_sugar_proxy_g"
                    ] = nutrition[
                        "added_sugars_g"
                    ]

                    nutrition[
                        "added_sugars_g"
                    ] = None

            else:

                entry[
                    "portion_g"
                ] = grams

                for key in NUTRIENTS:

                    daily_totals[key] += (
                        nutrition[key]
                    )

            day_meals.append(entry)

        # ==================================
        # DAILY NUTRITION SUMMARY
        # ==================================

        day = {
            "day": day_name,
            "meals": day_meals,
        }

        if reference_menu:

            if carb_ranges:
                selected_day = [choices[day_index, slot] for slot in MEALS]
                carb_values = carb_ranges.verify(selected_day)
                supplied = carb_ranges.verify_extra(selected_day)
                if "calories" in supplied:
                    # Preserve the display check and verify full precision as well.
                    from decimal import Decimal
                    fibre = [Decimal(str(f["fibre_per_100g"])) *
                             Decimal(str(f["serving_size_g"])) / 100 for f in selected_day]
                    supplied["fibre"] = fibre
            keys = (
                *NUTRIENTS,
                *extra,
                "free_sugars_g"
            )

            totals = {}

            coverage = {}

            for key in keys:

                values = [
                    meal["nutrition"].get(key)
                    for meal in day_meals
                ]

                known = [
                    value
                    for value in values
                    if value is not None
                ]

                totals[key] = (

                    round(fsum(known), 3)

                    if len(known) == len(day_meals)

                    else None
                )

                coverage[key] = {

                    "known_meals": len(known),

                    "selected_meals": len(day_meals),

                    "known_subtotal": (
                        round(fsum(known), 3)
                        if known
                        else None
                    ),
                }

            if (

                totals["sodium_mg"] >= 2000

                or totals["fibre"] * 1000
                < 14 * totals["calories"]

            ):

                raise ValueError(
                    "Daily reference limits failed verification."
                )

            if carb_ranges:
                for key, amounts in dict(supplied, carbs=carb_values).items():
                    for item, amount in zip(day_meals, amounts):
                        item["nutrition"][key] = float(amount)
                    totals[key] = float(sum(amounts))
                    coverage[key]["known_subtotal"] = totals[key]
                if totals["fibre"] * 1000 < 14 * totals["calories"]:
                    raise ValueError("Daily fibre density verification failed.")
            day[
                "selected_meal_totals"
            ] = totals

            day[
                "nutrient_coverage"
            ] = coverage

        else:

            day["totals"] = {

                key: round(value, 1)

                for key, value
                in daily_totals.items()
            }

        weekly_plan.append(day)

    # ======================================
    # RETURN DIABETES REFERENCE TIMETABLE
    # ======================================

    if reference_menu:

        if reference_revision:
            reference_revision.verify(weekly_plan, {f["food_id"]: food_key(f) for f in catalog})
        return {
            "mode": "reference_menu",
            "scaled_meals": sum(
                item["portion_scale"] != 1 for day in weekly_plan for item in day["meals"]
            ),
            "carb_ranges": carb_ranges.model_dump(mode="json") if carb_ranges else None,

            "diet_type": diet_type,

            "condition": condition,

            "days": weekly_plan,

            "summary": validate_plan(
                weekly_plan,
                diet_type
            ),

            "personal_targets_inferred": False,

            "complete_daily_intake": False,
        }

    # ======================================
    # ORIGINAL NUTRITIONAL REFINEMENT
    # ======================================

    for entry in weekly_plan:

        refine_day(
            entry,
            catalog,
            weekly_counts,
            favorites,
            target_calories,
            target_protein,
        )

    # ======================================
    # DAILY NUTRIENT LIMITS
    # ======================================

    for entry in weekly_plan:

        baseline = entry["totals"]

        energy_limit = max(

            0.10 * target_calories,

            abs(
                baseline["calories"]
                - target_calories
            )
        )

        protein_floor = (

            min(

                0.95 * target_protein,

                baseline["protein"]
            )

            if target_protein

            else 0.0
        )

        refine_day(
            entry,
            catalog,
            weekly_counts,
            favorites,
            target_calories,
            target_protein,

            limits=(
                energy_limit,
                protein_floor
            ),

            enforce_limits=True,
            macro_targets=macro_targets,
        )

    if macro_targets and condition == "healthy":
        from target_polish import refine_week
        refine_week(weekly_plan, catalog, favorites, macro_targets)

    # ======================================
    # FINAL HEALTHY USER RESPONSE
    # ======================================

    return {

        "diet_type": diet_type,

        "condition": condition,

        "target_calories": target_calories,

        "target_protein": target_protein,
        "macro_targets": macro_targets,

        "days": weekly_plan,

        "summary": validate_plan(
            weekly_plan,
            diet_type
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


# ==========================================
# TARGET-BASED PORTION REVIEW ENGINE
# ==========================================

PCOS_PREFERRED_INGREDIENTS = frozenset({
    "chana", "whole chana", "whole moong", "moong", "toor", "cowpea",
    "horsegram", "field beans", "oats", "bajra", "foxtail millet", "jowar", "ragi",
})


def pcos_quality_cost(sugar, fibre, preferred):
    """Scale each density to its candidate range. These weights are engineering choices."""
    import numpy as np

    def scale(values):
        span = np.ptp(values)
        return (values - values.min()) / span if span else np.zeros_like(values)

    # Stop rewarding additional fibre at the candidate median. This is
    # a ranking heuristic, never an intake limit or a clinical threshold.
    capped = np.minimum(fibre, np.median(fibre))
    return (scale(sugar) - scale(capped) - preferred) / 256


def build_target_review_week(
    approved_options,
    daily_targets,
    *,
    diet_type,
    complete_day_confirmed,
    meal_carb_targets=(),
    preferences=None,
    foods=None,
    diabetes_limits=False,
    pcos_review=False,
    population_reference=False,
    guided_retry=False,
    flexible_review=False,
    goal_context=None,
    reference_revision=None,
):
    """
    Arrange externally established food and portion
    options against supplied nutrition bounds.

    Returns a candidate timetable for professional review.
    Does not infer therapeutic nutrition targets.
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

    from personalized_constraint_engine import (
        decimal_value
    )

    # ======================================
    # INPUT VALIDATION
    # ======================================

    if complete_day_confirmed is not True:

        raise ValueError(
            "Supply approved options "
            "covering complete days"
        )

    if diet_type not in (
        "veg",
        "nonveg",
        "omnivore"
    ):
        raise ValueError(
            "Invalid dietary preference"
        )

    if set(approved_options) != set(MEALS):

        raise ValueError(
            "Supply approved choices "
            "for all four meal slots"
        )

    targets = [
        TargetBound.model_validate(t)
        for t in daily_targets
    ]

    if any(
        t.basis != "daily_total"
        for t in targets
    ):
        raise ValueError(
            "Explicit daily-total ranges "
            "are required"
        )

    by_nutrient = {
        t.nutrient: t
        for t in targets
    }

    if len(by_nutrient) != len(targets):

        raise ValueError(
            "Duplicate nutrient target"
        )

    for key in (
        "calories",
        "carbs",
        "protein",
        "fats"
    ):

        bound = by_nutrient.get(key)

        if (
            bound is None
            or bound.minimum is None
            or bound.maximum is None
        ):
            raise ValueError(
                "Supply established energy "
                "and macronutrient ranges"
            )

    meal_bounds = [

        MealCarbBound.model_validate(t)

        for t in meal_carb_targets
    ]

    validate_meal_targets(
        meal_bounds
    )

    per_meal = {

        t.meal: t

        for t in meal_bounds
    }

    source = (

        load_foods()

        if foods is None

        else foods
    )

    source_index = {

        f["food_id"]: f

        for f in source
    }

    if len(source_index) != len(source):

        raise ValueError(
            "Duplicate food ID"
        )

    allowed, _ = select_foods(
        source,
        preferences
    )

    allowed_ids = {

        f["food_id"]

        for f in allowed
    }

    keys = tuple(by_nutrient)

    # DIABETES NUTRIENT ACCOUNTING

    if diabetes_limits:

        keys = tuple(
            dict.fromkeys(
                (
                    *keys,
                    "sodium_mg",
                    "fibre",
                )
            )
        )

    if pcos_review:
        keys = tuple(dict.fromkeys((*keys, "fibre", "added_sugars_g")))

    if population_reference:
        if not pcos_review or diabetes_limits:
            raise ValueError("Population reference requires PCOS review mode.")
        keys = tuple(dict.fromkeys((*keys, "fibre", "sodium_mg", "saturated_fat_g")))

    pools = {

        slot: []

        for slot in MEALS
    }

    excluded_unknown = 0

    # ======================================
    # STATUS RESPONSE
    # ======================================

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

    # ======================================
    # ELIGIBLE PORTION POOL
    # ======================================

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
                    "Unsupported supplied "
                    "portion amount"
                )

            identity = (
                food_id,
                grams
            )

            if identity in seen:
                continue

            seen.add(identity)

            food = source_index.get(
                food_id
            )

            if (
                food is None

                or food["food_category"]
                != slot
            ):

                raise ValueError(
                    "Approved food ID "
                    "or meal category mismatch"
                )

            if food_id not in allowed_ids:
                continue

            if (
                diet_type != "omnivore"

                and food["diet_type"]
                != diet_type
            ):
                continue

            contributions = {}

            # ==============================
            # EXACT NUTRIENT ACCOUNTING
            # ==============================

            for key in keys:

                raw = food.get(
                    key + "_per_100g"
                )

                if (
                    raw in (None, "")

                    or key in (
                        "free_sugars_g",
                        "iodine_ug",
                    )

                    or (
                        key == "added_sugars_g"

                        and food.get(
                            "added_sugar_proxy"
                        )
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

            if len(contributions) != len(keys) or (pcos_review and contributions["calories"] <= 0):

                excluded_unknown += 1

                continue

            # ==============================
            # MEAL CARBOHYDRATE BOUNDS
            # ==============================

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

                    "food_item": food[
                        "food_item"
                    ],

                    "diet_type": food[
                        "diet_type"
                    ],

                    "approved_portion_g": float(
                        grams
                    ),
                },

                contributions
            ))

    if reference_revision and not (diabetes_limits or pcos_review):
        raise ValueError("Reference revisions require a condition-specific optimizer.")

    if not all(pools.values()):

        return stop(
            "no_evaluable_choices_for_slot"
        )


    # ==========================================
    # DIABETES WEEKLY MILP OPTIMIZATION
    # ==========================================

    if diabetes_limits or pcos_review:

        import numpy as np

        from scipy.optimize import (
            Bounds,
            LinearConstraint,
            milp,
        )

        from scipy.sparse import (
            block_diag,
            csr_matrix,
            hstack,
            vstack,
        )

        # ======================================
        # ELIGIBLE RECIPE AND PORTION OPTIONS
        # ======================================

        options = [
            item
            for slot in MEALS
            for item in pools[slot]
        ]

        meals, nutrients = zip(*options)
        if pcos_review:
            preferred = np.array([
                source_index[m["food_id"]].get("primary_ingredient") in PCOS_PREFERRED_INGREDIENTS
                for m in meals
            ], dtype=float)

        names = [
            food_key(m)
            for m in meals
        ]

        n = len(options)

        # WEEKLY MILP SOLVER
        # ======================================

        if (population_reference or flexible_review) and not (
            reference_revision and reference_revision.scope == "meal"
        ):
            # Screen candidate days in vectorized batches before selecting a
            # week via MILP. Sampling is bounded; failure is not infeasibility.
            from types import SimpleNamespace
            rng=np.random.default_rng(None if reference_revision else 42)
            columns=np.array([[float(v[k]) for k in keys] for v in nutrients])
            idx={k:i for i,k in enumerate(keys)}
            slots=[np.array([i for i,m in enumerate(meals) if m["meal"]==slot]) for slot in MEALS]
            isveg=np.array([m["diet_type"]=="veg" for m in meals])
            name_index={k:i for i,k in enumerate(sorted(set(names)))}
            name_ids=np.array([name_index[k] for k in names])
            candidates={}
            if guided_retry and population_reference and diet_type == "nonveg":
                # Bias sampling toward feasible aggregate nutrient totals.
                from scipy.optimize import minimize
                from scipy.special import logsumexp, softmax
                energy = columns[:,idx["calories"]]
                features = np.column_stack((
                    energy/600, columns[:,idx["sodium_mg"]]/500,
                    (9*columns[:,idx["fats"]]-.30*energy)/100,
                    columns[:,idx["fibre"]]/6,
                ))
                target = np.array([float(by_nutrient["calories"].minimum)/600, 4, 0, 25/6])
                def loss(w):
                    score = features @ w
                    return sum(logsumexp(score[p]) for p in slots) - target @ w + .001*(w @ w)
                fit = minimize(loss, np.zeros(4), bounds=[(0,80),(-80,0),(-80,0),(0,80)])
                guided = features @ fit.x if np.isfinite(fit.x).all() else None
            else:
                guided = None
            for attempt in range(36):
                # Mix unbiased options with low sodium-density options.
                pick=[]
                for pool in slots:
                    prob=None
                    if attempt%2 and "sodium_mg" in idx:
                        weights=1/(1+columns[pool,idx["sodium_mg"]]/300)**2
                        prob=weights/weights.sum()
                    if guided is not None and attempt % 3 != 0:
                        prob = softmax(guided[pool] * (1 if attempt % 3 == 1 else 1.6))
                    pick.append(rng.choice(pool,65536,p=prob))
                q=np.stack(pick,axis=1)
                ids=name_ids[q]
                ok=(np.diff(np.sort(ids,axis=1),axis=1)!=0).all(axis=1)
                if diet_type=="omnivore": ok &= isveg[q].sum(axis=1)==2
                # Filter by energy first. Keep candidate order and repeat the
                # full checks below, including exact post-solve verification.
                energy_bound = by_nutrient["calories"]
                energy = columns[:, idx["calories"]][q].sum(axis=1)
                if energy_bound.minimum is not None:
                    ok &= energy >= float(energy_bound.minimum) - 1e-8
                if energy_bound.maximum is not None:
                    ok &= energy <= float(energy_bound.maximum) + 1e-8
                q = q[ok]
                ok = np.ones(len(q), dtype=bool)
                totals=columns[q].sum(axis=1)
                energy=totals[:,idx["calories"]]
                for t in targets:
                    v=totals[:,idx[t.nutrient]]
                    if t.minimum is not None: ok &= v>=float(t.minimum)
                    if t.maximum is not None: ok &= v<=float(t.maximum)
                                # PCOS POPULATION REFERENCE

                if population_reference:

                    for key, factor, lo, hi in (

                        ("carbs", 4, 45, 75),
                        ("protein", 4, 10, 35),
                        ("fats", 9, 15, 30),
                        ("saturated_fat_g", 9, 0, 10),

                    ):

                        v = (
                            100
                            * factor
                            * totals[:, idx[key]]
                        )

                        ok &= (
                            (v >= lo * energy)
                            & (v <= hi * energy)
                        )

                    ok &= (
                        totals[:, idx["fibre"]] >= 25
                    )

                    ok &= (
                        totals[:, idx["sodium_mg"]]
                        <= 1999.99
                    )

                # DIABETES PERSONALIZED CONSTRAINTS

                if diabetes_limits:

                    ok &= (
                        totals[:, idx["sodium_mg"]]
                        < 2000
                    )

                    ok &= (
                        1000 * totals[:, idx["fibre"]]
                        >= 14 * energy
                    )
                for row in q[ok]:
                    candidates.setdefault(tuple(name_ids[row]),tuple(map(int,row)))
                if len(candidates)>=1200: break
            if len(candidates)<7: return stop("weekly_search_limit")
            day_options=list(candidates.values())
            # A column represents a complete candidate day, selected at most once.
            rr=[];cc=[]
            for j,row in enumerate(day_options):
                for i in row:
                    rr.append(name_ids[i]);cc.append(j)
            used=csr_matrix((np.ones(len(rr)),(rr,cc)),shape=(len(name_index),len(day_options)))
            week_matrix=vstack([csr_matrix(np.ones((1,len(day_options)))),used],format="csc")
                        # GOAL-BASED MILP OBJECTIVE

            costs = np.zeros(len(day_options))

            if goal_context and (flexible_review or population_reference):

                goal, expenditure = goal_context

                daily_kcal = columns[
                    np.asarray(day_options),
                    idx["calories"]
                ].sum(axis=1)

                if goal == "weight_loss":

                    costs = (
                        daily_kcal >= expenditure
                    ).astype(float)

                elif goal in (
                    "weight_gain",
                    "muscle_gain_weight_gain",
                ):

                    costs = (
                        daily_kcal <= expenditure
                    ).astype(float)
                                # ======================================
            # NUTRITIONAL RANGE MIDPOINT OPTIMIZATION
            # ======================================

            if flexible_review and not population_reference:

                distances = []

                rows_by_day = np.asarray(day_options)

                for key in (
                    "calories",
                    "protein",
                    "carbs",
                    "fats",
                ):

                    bound = by_nutrient[key]

                    lo = float(bound.minimum)

                    hi = float(bound.maximum)

                    # Exact equality constraints
                    # need no midpoint penalty.

                    if hi <= lo:
                        continue

                    midpoint = (lo + hi) / 2

                    half_range = (hi - lo) / 2

                    values = columns[
                        rows_by_day,
                        idx[key]
                    ].sum(axis=1)

                    deviation = (
                        np.abs(values - midpoint)
                        / half_range
                    )

                    distances.append(deviation)

                # Preserve the existing goal preference.
                # Use midpoint proximity as a secondary
                # optimization objective.

                if distances:

                    costs += (
                        np.mean(distances, axis=0)
                        / 8
                    )

            if pcos_review:
                # Equal-weight, bounded preferences, subordinate to the goal penalty.
                def density_cost(key):
                    amounts = columns[np.asarray(day_options), idx[key]].sum(axis=1)
                    energy = columns[np.asarray(day_options), idx["calories"]].sum(axis=1)
                    return amounts / energy

                costs += pcos_quality_cost(
                    density_cost("added_sugars_g"), density_cost("fibre"),
                    preferred[np.asarray(day_options)].mean(axis=1),
                )

            week_low = [7]+[0]*len(name_index)
            week_high = [7]+[3]*len(name_index)
            if reference_revision:
                from reference_revision import base_id
                old_ids = reference_revision.old_ids()
                new_counts = np.array([sum(base_id(meals[i]["food_id"]) not in old_ids
                                           for i in row) for row in day_options])
                week_matrix = vstack([week_matrix, csr_matrix(new_counts.reshape(1, -1))], format="csc")
                week_low.append(1)
                week_high.append(28)
            r = milp(
                costs,
                integrality=1,
                bounds=Bounds(0,1),
                constraints=LinearConstraint(week_matrix,week_low,week_high),
                options={"time_limit":8},
            )
            if r.x is None: return stop("weekly_search_limit")
            rows=np.zeros((7,n))
            chosen_days=np.flatnonzero(r.x>0.5)
            if len(chosen_days)!=7: return stop("verification_failed")
            for d,j in enumerate(chosen_days): rows[d,list(day_options[j])]=1
            result=SimpleNamespace(x=rows.ravel(),status=0)
        else:
            # Only the fixed-portion fallback needs the full seven-day matrix.
            rows = []
            low = []
            high = []

            # ======================================
            # CONSTRAINT CONSTRUCTION
            # ======================================

            def add(row, minimum, maximum):

                rows.append(row)

                low.append(
                    -np.inf
                    if minimum is None
                    else float(minimum)
                )

                high.append(
                    np.inf
                    if maximum is None
                    else float(maximum)
                )

            # ======================================
            # EXACTLY FOUR MEALS PER DAY
            # ======================================

            for slot in MEALS:

                add(
                    [
                        m["meal"] == slot
                        for m in meals
                    ],
                    1,
                    1,
                )

            # ======================================
            # OMNIVORE DIETARY BALANCE
            # ======================================

            if diet_type == "omnivore":

                add(
                    [
                        m["diet_type"] == "veg"
                        for m in meals
                    ],
                    2,
                    2,
                )

            # ======================================
            # FOOD IDENTITY GROUPING
            # ======================================

            groups = [

                [
                    name == key
                    for name in names
                ]

                for key in sorted(set(names))
            ]

            # Prevent duplicate foods within a day.

            for row in groups:

                add(
                    row,
                    0,
                    1,
                )

            # ======================================
            # INDIVIDUAL NUTRITIONAL TARGETS
            # ======================================

            for t in targets:

                add(
                    [
                        v[t.nutrient]
                        for v in nutrients
                    ],
                    t.minimum,
                    t.maximum,
                )

            # ======================================
            # DAILY SODIUM CONSTRAINT
            # ======================================

            if diabetes_limits:
                add(
                    [
                        v["sodium_mg"]
                        for v in nutrients
                    ],
                    0,
                    1999.999999,
                )

                # ======================================
                # DAILY FIBRE DENSITY CONSTRAINT
                # ======================================

                add(
                    [
                        1000 * v["fibre"]
                        - 14 * v["calories"]

                        for v in nutrients
                    ],
                    0,
                    None,
                )

                # ======================================
            if population_reference:
                for nutrient, factor, lo_fraction, hi_fraction in (
                    ("carbs",4,45,75), ("protein",4,10,35), ("fats",9,15,30),
                    ("saturated_fat_g",9,0,10),
                ):
                    add([100*factor*v[nutrient]-lo_fraction*v["calories"] for v in nutrients],0,None)
                    add([100*factor*v[nutrient]-hi_fraction*v["calories"] for v in nutrients],None,0)
                add([v["fibre"] for v in nutrients],25,None)
                add([v["sodium_mg"] for v in nutrients],0,1999.99)

            # SPARSE MATRIX CONSTRUCTION
            # ======================================

            daily = csr_matrix(
                np.array(
                    rows,
                    dtype=float,
                )
            )

            repeat = csr_matrix(
                np.array(
                    groups,
                    dtype=float,
                )
            )

            matrix = vstack(
                [
                    block_diag(
                        [daily] * 7
                    ),

                    hstack(
                        [repeat] * 7
                    ),
                ],
                format="csc",
            )

            # ======================================
            # WEEKLY REPETITION CONSTRAINT
            # ======================================

            week_low = low * 7 + [0] * len(groups)
            week_high = high * 7 + [3] * len(groups)
            upper = np.ones(7 * n)
            if reference_revision:
                from reference_revision import base_id
                if reference_revision.scope == "meal":
                    positions = reference_revision.positions()
                    names_by_id = {f["food_id"]: food_key(f) for f in source}
                    upper = np.array([
                        float(reference_revision.allows(d, m["meal"], m["food_id"],
                                                        m["approved_portion_g"], positions, names_by_id))
                        for d in range(7) for m in meals
                    ])
                else:
                    old_ids = reference_revision.old_ids()
                    new = [float(base_id(m["food_id"]) not in old_ids) for m in meals]
                    matrix = vstack([matrix, csr_matrix(np.tile(new, 7).reshape(1,-1))], format="csc")
                    week_low.append(1)
                    week_high.append(28)
            constraints = LinearConstraint(matrix, week_low, week_high)

            costs = np.zeros(n)
            if pcos_review:
                # Fixed-serving fallback uses the same preferences per meal.
                def density(key):
                    return np.array([float(v[key] / v["calories"]) for v in nutrients])

                costs = pcos_quality_cost(density("added_sugars_g"), density("fibre"), preferred)
            result = milp(

                np.tile(costs, 7),

            integrality=1,

            bounds=Bounds(
                0,
                upper,
            ),

            constraints=constraints,

            options={
                "time_limit": 10,
            },
        )

        # ======================================
        # SOLVER STATUS HANDLING
        # ======================================

        if result.x is None:

            return stop(

                "no_matching_week"

                if result.status == 2

                else "weekly_search_limit"

                if result.status == 1

                else "solver_error"
            )

        # ======================================
        # EXTRACT SEVEN-DAY TIMETABLE
        # ======================================

        week = []

        for day, selection in zip(

            DAYS,

            result.x.reshape(7, n),
        ):

            ids = np.flatnonzero(
                selection > 0.5
            )

            chosen = [
                dict(meals[i])
                for i in ids
            ]

            # Verify meal categories.

            if tuple(
                m["meal"]
                for m in chosen
            ) != tuple(MEALS):

                return stop(
                    "verification_failed"
                )

            # Exact nutrient recalculation.

            totals = {

                key: sum(
                    nutrients[i][key]
                    for i in ids
                )

                for key in keys
            }

            # ==================================
            if population_reference:
                for nutrient, factor, lo_fraction, hi_fraction in (
                    ("carbs",4,45,75), ("protein",4,10,35), ("fats",9,15,30),
                    ("saturated_fat_g",9,0,10),
                ):
                    amount=100*factor*totals[nutrient]
                    energy=totals["calories"]
                    if not lo_fraction*energy <= amount <= hi_fraction*energy:
                        return stop("verification_failed")
                if totals["fibre"] < 25 or totals["sodium_mg"] >= 2000:
                    return stop("verification_failed")

            # FINAL NUTRIENT VERIFICATION
            # ==================================

            if (

                (diabetes_limits and (
                    totals["sodium_mg"] >= 2000

                    or 1000 * totals["fibre"]
                    < 14 * totals["calories"]

                ))
                or any(

                    (
                        t.minimum is not None

                        and totals[t.nutrient]
                        < t.minimum
                    )

                    or (

                        t.maximum is not None

                        and totals[t.nutrient]
                        > t.maximum
                    )

                    for t in targets
                )
            ):

                return stop(
                    "verification_failed"
                )

            # ==================================
            # STORE VERIFIED DAY
            # ==================================

            week.append({

                "day": day,

                "meals": chosen,

                "estimated_target_nutrients": {

                    key: float(value)

                    for key, value
                    in totals.items()
                },
            })

        # ======================================
        # FINAL WEEKLY VALIDATION
        # ======================================

        output = stop(
            "matching_week_for_review"
        )

        output["summary"] = validate_plan(
            week,
            diet_type,
        )

        output["days"] = week

        return output
    # ======================================
    # COMPUTATIONAL SEARCH LIMIT
    # ======================================

    if prod(
        len(pools[s])
        for s in MEALS
    ) > 20000:

        return stop(
            "daily_search_limit"
        )

    candidates = []

    # ======================================
    # DAILY CONSTRAINT SEARCH
    # ======================================

    for combination in product(
        *(pools[s] for s in MEALS)
    ):

        meals = [
            entry[0]
            for entry in combination
        ]

        identities = [
            food_key(m)
            for m in meals
        ]

        if len(set(identities)) != 4:
            continue

        if diet_type == "omnivore" and sum(

            m["diet_type"] == "veg"

            for m in meals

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

                # DIABETES DAILY NUTRITIONAL CONSTRAINTS

        if diabetes_limits and (

            totals["sodium_mg"] >= 2000

            or totals["fibre"] * 1000
            < 14 * totals["calories"]

        ):
            continue

        # PERSONALIZED TARGET COMPARISON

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

    # ======================================
    # WEEKLY REPETITION-CONSTRAINED SEARCH
    # ======================================

    used = Counter()

    week = []

    nodes = 0

    exhausted = False

    deadline = monotonic() + 2

    def search(day_index):

        nonlocal nodes, exhausted

        if day_index == len(DAYS):

            return True

        if (
            nodes >= 2000

            or monotonic() >= deadline
        ):

            exhausted = True

            return False

        nodes += 1

        ordered = sorted(

            candidates,

            key=lambda c: sum(

                used[k]

                for k in c[1]
            )
        )

        for meals, identities, totals in ordered:

            if any(

                used[k] >= 3

                for k in identities
            ):

                continue

            used.update(
                identities
            )

            week.append({

                "day": DAYS[day_index],

                "meals": [
                    dict(m)
                    for m in meals
                ],

                "estimated_target_nutrients": {

                    k: float(v)

                    for k, v in totals.items()
                },
            })

            if search(day_index + 1):

                return True

            week.pop()

            used.subtract(
                identities
            )

            if exhausted:

                return False

        return False

    if not search(0):

        return stop(

            "weekly_search_limit"

            if exhausted

            else "no_matching_week"
        )

    # ======================================
    # TARGET REVIEW RESULT
    # ======================================

    output = stop(
        "matching_week_for_review"
    )

    output["days"] = week

    output["summary"] = validate_plan(
        week,
        diet_type
    )

    return output


# ==========================================
# LOCAL SMOKE TEST
# ==========================================

if __name__ == "__main__":

    plan = build_weekly_plan(
        diet_type="omnivore",
        condition="healthy",
        target_calories=2000,
        target_protein=100,
    )

    print(
        "NutriAI - Seven-Day Meal Planner"
    )

    print(
        "--------------------------------"
    )

    for day in plan["days"]:

        print(
            f"\n{day['day']}"
        )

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