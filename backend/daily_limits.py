"""
POSHIKA - Daily Nutritional Constraint Engine

Reference Guidelines:
WHO Healthy Diet
https://www.who.int/news-room/fact-sheets/detail/healthy-diet

ICMR-NIN Dietary Guidelines for Indians 2024
https://nin.res.in/downloads/DGI_Booklet_English_CMYK.pdf

Added sugar measurements cannot establish
complete free sugar compliance.
"""

import math
from general_portions import note, options, resolve

from catalogue import added_sugar_reference_rate


# ==========================================
# STRICT NUTRITIONAL CONSTRAINTS
# ==========================================

# Strict inequalities for sodium and
# added sugar based on target and actual energy.

STRICT = {0, 3, 6}


# ==========================================
# DAILY NUTRITIONAL TARGET CALCULATION
# ==========================================

def targets(kcal):

    if not math.isfinite(kcal) or kcal <= 0:

        raise ValueError(
            "Expected positive finite daily energy"
        )

    return {

        # Sodium below 2000 mg per day
        "sodium_mg_lt": 2000,

        # Added sugar below 5% of daily energy
        "added_sugars_g_lt": kcal * 0.05 / 4,

        # Saturated fat at most 10% of daily energy
        "saturated_fat_g_lte": kcal * 0.10 / 9,

        # Minimum dietary fibre
        "fibre_g_min": 25,

        # Minimum total fat of 15% daily energy
        "fat_g_min": kcal * 0.10 / 9,

        # Maximum total fat of 30% daily energy
        "fat_g_lte": kcal * 0.30 / 9,
    }


# ==========================================
# PORTION-BASED NUTRIENT CALCULATION
# ==========================================

def vector(food, grams):

    rates = [

        food.get(key + "_per_100g")

        for key in (

            "calories",

            "sodium_mg",

            "saturated_fat_g",

            "fibre",

            "fats",
        )
    ]

    # Obtain added sugar reference values
    # using the existing catalogue methodology.

    rates.append(
        added_sugar_reference_rate(food)
    )

    # Missing or invalid nutrient values
    # must never be assumed to be zero.

    if any(

        type(value) not in (float, int)

        or not math.isfinite(value)

        or value < 0

        for value in rates

    ):

        return None

    return tuple(

        value * grams / 100

        for value in rates
    )


# ==========================================
# NUTRITIONAL CONSTRAINT MARGINS
# ==========================================

def margins(values, kcal, share=1):

    """
    Positive margins for strict upper limits.

    Nonnegative margins for inclusive
    upper and lower limits.
    """

    energy, sodium, sat, fibre, fat, sugar = values

    t = targets(kcal)

    return (

        # 0 - Sodium upper limit
        t["sodium_mg_lt"] * share - sodium,

        # 1 - Saturated fat upper limit
        t["saturated_fat_g_lte"] - sat,

        # 2 - Total fat upper limit
        t["fat_g_lte"] - fat,

        # 3 - Added sugar upper limit
        t["added_sugars_g_lt"] - sugar,

        # 4 - Saturated fat based on actual energy
        energy * 0.10 - sat * 9,

        # 5 - Total fat based on actual energy
        energy * 0.35 - fat * 9,

        # 6 - Added sugar based on actual energy
        energy * 0.05 - sugar * 4,

        # 7 - Minimum dietary fibre
        fibre - t["fibre_g_min"] * share,

        # 8 - Minimum total fat
        fat - t["fat_g_min"],

        # 9 - Minimum fat based on actual energy
        fat * 9 - energy * 0.05,
    )


# ==========================================
# FINAL NUTRITIONAL VALIDATION
# ==========================================

def verify(items, index, kcal):

    rows = [

        vector(

            resolve(index[item["food_id"]], item),

            item["portion_g"]

        )

        for item in items
    ]

    # Reject incomplete nutritional information.

    if None in rows:

        raise ValueError(

            "Missing nutrient data. "
            "Regenerate the week."
        )

    # Calculate complete daily nutrient totals.

    totals = tuple(

        map(

            math.fsum,

            zip(*rows)
        )
    )

    # Evaluate nutritional constraint margins.

    slack = margins(

        totals,

        kcal
    )

    # Validate strict and inclusive limits.

    if any(

        value <= 1e-9

        if i in STRICT

        else value < -1e-9

        for i, value in enumerate(slack)

        if i != 4
    ):

        raise ValueError(

            "Daily limits violated. "
            "Regenerate the week."
        )


# ==========================================
# MIXED-INTEGER LINEAR PROGRAMMING
# DAILY MEAL OPTIMISATION ENGINE
# ==========================================

def solve(
    entry,
    catalog,
    counts,
    favorites,
    kcal,
    limits,
    replaced,
    slot,
    macro_targets=None,
    *, expanded=False,
):

    """
    Select one suitable portion for each
    meal category while preserving other days,
    nutritional limits and food variety.
    """

    import numpy as np

    from scipy.optimize import (

        milp,

        Bounds,

        LinearConstraint,
    )

    from meal_planner import (



        MEAL_SHARES,

        food_key,

        nutrients_for_portion,

        totals_for,
    )


    # ======================================
    # INITIALISE EXISTING MEAL INFORMATION
    # ======================================

    meals = entry["meals"]
    # Only full-day omnivore retries can rearrange the two vegetarian slots.
    flexible_mix = (expanded and not slot and not replaced
                    and sorted(m["diet_type"] for m in meals)
                    == ["nonveg", "nonveg", "veg", "veg"])

    outside = counts.copy()

    outside.subtract(

        map(food_key, meals)
    )

    index = {

        food["food_id"]: food

        for food in catalog
    }

    choices = []


    # ======================================
    # GENERATE ELIGIBLE FOOD AND PORTION
    # COMBINATIONS
    # ======================================

    for i, old in enumerate(meals):

        meal = old["meal"]

        fixed = slot and meal != slot



        eligible_foods = (

            [index[old["food_id"]]]

            if fixed

            else catalog
        )

        for food in eligible_foods:

            key = food_key(food)

            # Preserve meal category,
            # dietary preference and variety.

            if (

                food["food_category"] != meal

                or ((not flexible_mix and food["diet_type"] != old["diet_type"]) or food["diet_type"] not in ("veg", "nonveg"))

                # Complete macro-targeted weeks must satisfy validate_plan,
                # including on expanded searches. Keep repair paths unchanged.
                or (outside[key] >= 3 and (
                    not expanded or (macro_targets and not slot and not replaced)
                ))

                or (

                    not fixed

                    and replaced

                    and key == food_key(replaced[i])
                )

            ):

                continue


            # ==================================
            # PORTION SIZE GENERATION
            # ==================================

            for food, grams in options(food, old if fixed else None, expanded):
                values = vector(

                    food,

                    grams
                )

                # Exclude foods with incomplete
                # or invalid nutritional data.

                if values is None or values[0] <= 0:

                    continue


                # ==============================
                # CONSTRUCT MEAL CANDIDATE
                # ==============================

                item = {

                    key_name: food[key_name]

                    for key_name in (

                        "food_id",

                        "food_item",

                        "diet_type",

                        "ingredients",

                        "preparation_method",
                    )
                }

                item.update(

                    meal=meal,

                    portion_g=grams,

                    health_warnings=food.get(

                        "health_warnings",

                        []
                    ),

                    nutrition=nutrients_for_portion(

                        food,

                        grams
                    )
                )


                # ==============================
                # OPTIMISATION OBJECTIVE
                # ==============================

                if "staple_code" in food:
                    item["staple_code"] = food["staple_code"]
                    item["portion_note"] = note(food, grams)

                cost = (

                    abs(

                        values[0] / kcal

                        - MEAL_SHARES[meal]
                    )

                    # Penalise repeated foods.

                    + 0.035 * outside[key]

                    # Prefer favourite foods.

                    - 0.025 * (

                        food["food_id"] in favorites
                    )
                )

                choices.append(

                    (

                        i,

                        key,

                        item,

                        values,

                        cost,
                    )
                )


    # ======================================
    # CHECK CANDIDATE AVAILABILITY
    # ======================================

    failure = (

        f"No matching portions found for "

        f"{entry['day']} under daily nutrient "

        "and variety limits."
    )

    if len({

        choice[0]

        for choice in choices

    }) != 4:

        if not expanded:
            return solve(entry, catalog, counts, favorites, kcal, limits,
                         replaced, slot, macro_targets, expanded=True)
        if slot:
            # A single-slot repair can be mathematically impossible when the
            # other three meals leave no feasible nutrient combination. Keep
            # every hard limit and re-optimise the complete day as the final
            # recovery, instead of returning a false infeasibility.
            return solve(entry, catalog, counts, favorites, kcal, limits,
                         replaced, None, macro_targets, expanded=True)

        raise ValueError(failure)


    # ======================================
    # PREPARE OPTIMISATION VARIABLES
    # ======================================

    slots, keys, items, values, costs = zip(

        *choices
    )

    rows = []

    lower = []

    upper = []


    # ======================================
    # LINEAR CONSTRAINT BUILDER
    # ======================================

    def add(row, lo, hi):

        rows.append(row)

        lower.append(lo)

        upper.append(hi)


    # ======================================
    # EXACTLY ONE FOOD PER MEAL CATEGORY
    # ======================================

    for i in range(4):

        add(

            [

                current_slot == i

                for current_slot in slots
            ],

            1,

            1
        )


    # ======================================
    # FOOD REPETITION PREVENTION
    # ======================================

    if flexible_mix:
        add([item["diet_type"] == "veg" for item in items], 2, 2)
    for key in sorted(set(keys)):

        matching_slots = {

            current_slot

            for current_slot, current_key

            in zip(slots, keys)

            if current_key == key
        }

        if len(matching_slots) > 1:

            add(

                [

                    current_key == key

                    for current_key in keys
                ],

                0,

                1
            )


    # ======================================
    # CALORIE AND PROTEIN CONSTRAINTS
    # ======================================

    energy_error, protein_floor = limits

    # Daily calorie requirement.

    add(

        [

            item["nutrition"]["calories"]

            for item in items
        ],

        kcal - energy_error,

        kcal + energy_error
    )

    # Daily protein requirement.

    add(

        [

            item["nutrition"]["protein"]

            for item in items
        ],

        protein_floor,

        np.inf
    )


    # ======================================
    # DAILY NUTRITIONAL CONSTRAINTS
    # ======================================

    # Each of the four selected meals
    # contributes one quarter of the
    # constant daily constraint values.

    nutrient_rows = zip(

        *(

            margins(

                value,

                kcal / 4,

                0.25
            )

            for value in values
        )
    )

    for j, row in enumerate(nutrient_rows):

        # The saturated-fat/energy ratio is already covered by the
        # absolute saturated-fat upper limit.  Removing this duplicate
        # constraint avoids rejecting otherwise valid days with a
        # different meal mix.
        if j == 4:

            continue

        add(

            row,

            1e-5 if j in STRICT else 0,

            np.inf
        )


    # ======================================
    # MILP OPTIMISATION SOLVER
    # ======================================

    n = len(items)
    result = None
    if macro_targets:
        # Keep the original binary meal choices and append four continuous
        # relative errors. For each total x and target t, e >= |x/t - 1|.
        names = ("calories", "protein", "carbs", "fats")
        rates = np.array([
            [resolve(index[item["food_id"]], item)[name + "_per_100g"] * item["portion_g"]
             / (100 * macro_targets[name]) for item in items]
            for name in names
        ])
        A = np.vstack((
            np.pad(np.asarray(rows, dtype=float), ((0, 0), (0, 4))),
            np.column_stack((rates, -np.eye(4))),
            np.column_stack((-rates, -np.eye(4))),
        ))
        # Retain meal shares, preferred foods and variety as secondary costs.
        food_costs = 0.65 * np.asarray(costs) + 0.04 * np.array([outside[k] for k in keys])
        # Give energy the same importance as four units of relative macro error.
        result = milp(
            np.r_[food_costs, 4.0, 1.0, 1.0, 1.0],
            integrality=np.r_[np.ones(n), np.zeros(4)],
            bounds=Bounds(0, np.r_[np.ones(n), np.full(4, np.inf)]),
            constraints=LinearConstraint(
                A, lower + [-np.inf] * 8, upper + [1.] * 4 + [-1.] * 4
            ),
            options={"time_limit": 1.5, "mip_rel_gap": 0.05},
        )

    # If the bounded search timed out without an incumbent, retry the
    # original objective with the identical hard constraints.
    if result is None or (result.x is None and result.status == 1):
        result = milp(
            costs, integrality=1, bounds=Bounds(0, 1),
            constraints=LinearConstraint(rows, lower, upper),
            options={"time_limit": 15, "mip_rel_gap": 0.10},
        )

    # ======================================
    # HANDLE SOLVER TIMEOUT
    # ======================================

    if result.x is None and result.status == 1:
        if not expanded and macro_targets:
            # A timeout does not prove infeasibility. Try the superset once
            # with the same hard limits, without committing partial meals.
            return solve(entry, catalog, counts, favorites, kcal, limits,
                         replaced, slot, macro_targets, expanded=True)

        raise ValueError(

            f"Search timed out for "

            f"{entry['day']}. "

            "No plan saved."
        )


    # ======================================
    # HANDLE INFEASIBLE MEAL COMBINATIONS
    # ======================================

    if result.x is None:
        if result.status == 2 and not expanded and macro_targets:
            # Nothing has been committed. Retry the same day and all its
            # original bounds, with additional eligible portions only.
            return solve(entry, catalog, counts, favorites, kcal, limits,
                         replaced, slot, macro_targets, expanded=True)
        if result.status == 2 and slot:
            return solve(entry, catalog, counts, favorites, kcal, limits,
                         replaced, None, macro_targets, expanded=True)
        raise ValueError(failure)


    # ======================================
    # EXTRACT SELECTED MEALS
    # ======================================

    chosen = [

        item

        for item, selected

        in zip(items, result.x[:n])

        if selected > 0.5
    ]

    if flexible_mix and sum(m["diet_type"] == "veg" for m in chosen) != 2:
        raise ValueError(failure)
    if len(chosen) != 4:

        raise ValueError(failure)


    # ======================================
    # FINAL NUTRITIONAL VERIFICATION
    # ======================================

    verify(

        chosen,

        index,

        kcal
    )


    # ======================================
    # UPDATE WEEKLY FOOD REPETITION COUNTS
    # ======================================

    counts.subtract(

        map(food_key, meals)
    )

    counts.update(

        map(food_key, chosen)
    )


    # ======================================
    # UPDATE FINALISED DAILY MEAL PLAN
    # ======================================

    entry.update(

        meals=chosen,

        totals=totals_for(chosen)
    )
