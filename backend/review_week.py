from pydantic import BaseModel, ConfigDict, Field
from typing import Annotated
from food_loader import load_foods, MEALS
from meal_planner import build_target_review_week

Number = Annotated[float, Field(gt=0, le=100000, allow_inf_nan=False)]
Pair = tuple[Number, Number]

class ReviewRanges(BaseModel):
    model_config = ConfigDict(extra="forbid")
    calories: Pair
    carbs: Pair
    protein: Pair
    fats: Pair

class PcosLimits(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fibre_min_g: Number | None = None
    sodium_max_mg: Number | None = None
    saturated_fat_max_g: Number | None = None

def review_week(
    ranges,
    diet,
    prefs,
    *,
    pcos=None,
    population_reference=False,
    goal_context=None,
    meal_carb_targets=(),
    reference_revision=None,
):
    foods = load_foods()
        # ==========================================
    # PCOS NON-VEGETARIAN PORTION EXPANSION
    # ==========================================

    if population_reference:

        import json
        from pathlib import Path

        sides = json.loads(
            Path(__file__)
            .with_name("nonveg_sides.json")
            .read_text()
        )

        for f in list(foods):

            if f["food_category"] not in ("lunch", "dinner"):
                continue

            for code, side in sides.items():

                line = (
                    side["label"]
                    + ": "
                    + side["ingredients"]
                )

                # Only expand an existing staple.

                if line not in f["ingredients"].split(" | "):
                    continue

                base = f["serving_size_g"]

                extra = side["serving_g"]

                total = base + extra

                variant = dict(

                    f,

                    food_id=(
                        f["food_id"]
                        + "+"
                        + code
                    ),

                    serving_size_g=total,

                    base_g=base,

                    extra_g=extra,

                    side_name=side["label"],
                )

                # Recalculate nutrient density.

                for key, amount in side["nutrients"].items():

                    col = key + "_per_100g"

                    rate = f.get(col)

                    variant[col] = (

                        None

                        if rate is None

                        else (
                            rate * base
                            + 100 * amount
                        ) / total
                    )

                foods.append(variant)
    index = {f["food_id"]: f for f in foods}
    choices = {slot: [] for slot in MEALS}
    for f in foods:
        if not f.get("serving_size_g") or not 0 < f["serving_size_g"] <= 1000:
            continue
        scales = (0.75, 1.0, 1.25, 1.5) if population_reference else (0.75, 1.0, 1.25)
        if (population_reference and diet == "nonveg" and reference_revision
                and reference_revision.scope == "meal"):
            # Previously generated guided portions must remain lockable.
            scales = (*scales, 0.8, 0.9, 1.1, 1.2, 1.3, 1.4)
        for scale in scales:
            grams = round(f["serving_size_g"] * scale, 2)
            if 0 < grams <= 1000:
                choices[f["food_category"]].append(dict(food_id=f["food_id"], portion_g=grams))
    bounds = []
    for key, (lo, hi) in ranges.model_dump().items():
        if lo > hi:
            raise ValueError(f"Check the minimum and maximum for {key}.")
        bounds.append(dict(nutrient=key, minimum=lo, maximum=hi))
    if pcos is not None:
        for key, side, value in [
            ("fibre","minimum",pcos.fibre_min_g),
            ("sodium_mg","maximum",pcos.sodium_max_mg),
            ("saturated_fat_g","maximum",pcos.saturated_fat_max_g),
        ]:
            if value is not None:
                bounds.append({"nutrient":key,side:value})
        # ==========================================
    # PERSONALIZED WEEKLY OPTIMIZATION
    # ==========================================

    def solve(pool, flexible, guided_retry=False):

        return build_target_review_week(

            pool,

            bounds,

            diet_type=diet,

            complete_day_confirmed=True,

            diabetes_limits=pcos is None,
            meal_carb_targets=meal_carb_targets,

            pcos_review=pcos is not None,

            population_reference=population_reference,

            goal_context=goal_context,
            flexible_review=flexible,
            guided_retry=guided_retry,

            preferences=prefs,

            foods=foods,
            reference_revision=reference_revision,
        )

    plan = solve(
        choices,
        not population_reference,
    )

    if population_reference and pcos is not None and diet == "nonveg" and plan["status"] == "weekly_search_limit":
        # Keep the original serving endpoints and all eligibility checks.
        for food in foods:
            base = food.get("serving_size_g")
            if not base or not 0 < base <= 1000:
                continue
            for scale in (0.8, 0.9, 1.1, 1.2, 1.3, 1.4):
                grams = round(base * scale, 2)
                if 0 < grams <= 1000:
                    choices[food["food_category"]].append(
                        dict(food_id=food["food_id"], portion_g=grams)
                    )
        plan = solve(choices, False, guided_retry=True)

    # ==========================================
    # FIXED-SERVING FALLBACK
    # ==========================================

    if (
        not population_reference
        and plan["status"] == "weekly_search_limit"
    ):

        fixed = {
            slot: []
            for slot in MEALS
        }

        for food in foods:

            grams = food.get("serving_size_g")

            if grams and 0 < grams <= 1000:

                fixed[food["food_category"]].append(

                    dict(
                        food_id=food["food_id"],
                        portion_g=round(grams, 2),
                    )
                )

        plan = solve(
            fixed,
            False,
        )

        if plan["status"] == "no_matching_week":

            raise ValueError(
                "No week found within the "
                "flexible search budget."
            )
    if plan["status"] != "matching_week_for_review":
        raise ValueError({
            "no_matching_week":"No week fits these ranges and available servings. Check your entries and exclusions.",
            "weekly_search_limit":"Search timed out. Please retry.",
            "no_evaluable_choices_for_slot":"A meal has no eligible servings with complete data."
        }.get(plan["status"], "Unable to verify this week. No plan returned."))
    for day in plan["days"]:
        totals = day["estimated_target_nutrients"]
        day["selected_meal_totals"] = totals
        for m in day["meals"]:
            f = index[m["food_id"]]
            grams = m.pop("approved_portion_g")
            m.update(reference_serving_g=grams, ingredients=f["ingredients"],
                     preparation_method=f["preparation_method"], added_sugar_proxy_g=None, catalogue_serving_g=f["serving_size_g"],
                     nutrition={k:f[k+"_per_100g"]*grams/100 for k in totals})
                        # ==================================
            # DISPLAY ADDITIONAL STAPLE PORTION
            # ==================================

            if "side_name" in f:

                ratio = (
                    grams / f["serving_size_g"]
                )

                note = (
                    f'{ratio*f["base_g"]:.1f} g original plate + '
                    f'{ratio*f["extra_g"]:.1f} g extra staple '
                    f'({f["side_name"]})'
                )

                m["food_item"] += " · " + note

                m["ingredients"] = (
                    note
                    + ". Original recipe: "
                    + f["ingredients"]
                )

                m["catalogue_serving_g"] = f["base_g"]
        for key in ("total_sugars_g", "added_sugars_g"):
            values = []
            for m in day["meals"]:
                f = index[m["food_id"]]
                raw = f.get(key+"_per_100g")
                if raw is not None and not (key=="added_sugars_g" and f.get("added_sugar_proxy")):
                    values.append(raw*m["reference_serving_g"]/100)
                    m["nutrition"][key] = values[-1]
            totals[key] = sum(values) if len(values)==4 else None
    if reference_revision:
        from meal_planner import food_key
        reference_revision.verify(plan["days"], {f["food_id"]:food_key(f) for f in foods})
    if pcos is not None:
        plan["quality_preferences"] = ["lower_added_sugar_density", "capped_fibre_density", "pulse_or_selected_grain"]
    plan.update(condition="pcos" if pcos is not None else "diabetes", applied_bounds=bounds)
    return plan
