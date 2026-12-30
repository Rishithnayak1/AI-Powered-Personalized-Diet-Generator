"""Adult planning policy. https://www.who.int/news-room/fact-sheets/detail/healthy-diet
https://nin.res.in/downloads/DGI_Booklet_English_CMYK.pdf
7% saturated fat is a project choice. Added sugar cannot establish free sugar.
"""
import math
from catalogue import added_sugar_reference_rate


def targets(kcal):
    if not math.isfinite(kcal) or kcal <= 0:
        raise ValueError("Expected positive finite daily energy")
    return {"sodium_mg_lt": 2000, "added_sugars_g_lt": kcal * .05 / 4,
            "saturated_fat_g_lt": kcal * .07 / 9, "fibre_g_min": 25,
            "fat_g_min": kcal * .15 / 9, "fat_g_lt": kcal * .30 / 9}


def vector(food, grams):
    rates = [food.get(k + "_per_100g") for k in
             ("calories", "sodium_mg", "saturated_fat_g", "fibre", "fats")]
    rates.append(added_sugar_reference_rate(food))
    if any(type(x) not in (float, int) or not math.isfinite(x) or x < 0 for x in rates):
        return None
    return tuple(x * grams / 100 for x in rates)


def margins(values, kcal, share=1):
    """Positive slack for strict ceilings, nonnegative for floors."""
    energy, sodium, sat, fibre, fat, sugar = values
    t = targets(kcal)
    return (t["sodium_mg_lt"] * share - sodium, t["saturated_fat_g_lt"] - sat,
            t["fat_g_lt"] - fat, t["added_sugars_g_lt"] - sugar,
            energy * .07 - sat * 9, energy * .30 - fat * 9, energy * .05 - sugar * 4,
            fibre - t["fibre_g_min"] * share, fat - t["fat_g_min"], fat * 9 - energy * .15)


def verify(items, index, kcal):
    rows = [vector(index[m["food_id"]], m["portion_g"]) for m in items]
    if None in rows:
        raise ValueError("Missing nutrient data. Regenerate the week.")
    slack = margins(tuple(map(math.fsum, zip(*rows))), kcal)
    if min(slack[:7]) <= 1e-9 or min(slack[7:]) < -1e-9:
        raise ValueError("Daily limits violated. Regenerate the week.")


def solve(entry, catalog, counts, favorites, kcal, limits, replaced, slot):
    """Choose one portion per slot while preserving all other days."""
    import numpy as np
    from scipy.optimize import milp, Bounds, LinearConstraint
    from meal_planner import PORTIONS, MEAL_SHARES, food_key, nutrients_for_portion, totals_for

    meals = entry["meals"]
    outside = counts.copy()
    outside.subtract(map(food_key, meals))
    index = {f["food_id"]: f for f in catalog}
    choices = []
    for i, old in enumerate(meals):
        meal = old["meal"]
        fixed = slot and meal != slot
        low, high = PORTIONS[meal]
        for f in ([index[old["food_id"]]] if fixed else catalog):
            key = food_key(f)
            if (f["food_category"] != meal or f["diet_type"] != old["diet_type"]
                    or outside[key] >= 3 or (not fixed and replaced and key == food_key(replaced[i]))):
                continue
            for g in ([old["portion_g"]] if fixed else range(low, high + 1, 25)):
                v = vector(f, g)
                if v is None or v[0] <= 0:
                    continue
                item = {k: f[k] for k in ("food_id", "food_item", "diet_type",
                                          "ingredients", "preparation_method")}
                item.update(meal=meal, portion_g=g, health_warnings=f.get("health_warnings", []),
                            nutrition=nutrients_for_portion(f, g))
                cost = (abs(v[0] / kcal - MEAL_SHARES[meal]) + .035 * outside[key]
                        - .025 * (f["food_id"] in favorites))
                choices.append((i, key, item, v, cost))
    failure = f"No matching portions found for {entry['day']} under daily nutrient and variety limits."
    if len({c[0] for c in choices}) != 4:
        raise ValueError(failure)
    slots, keys, items, values, costs = zip(*choices)
    rows, lower, upper = [], [], []

    def add(row, lo, hi):
        rows.append(row)
        lower.append(lo)
        upper.append(hi)

    for i in range(4):
        add([s == i for s in slots], 1, 1)
    for key in sorted(set(keys)):
        if len({s for s, k in zip(slots, keys) if k == key}) > 1:
            add([k == key for k in keys], 0, 1)
    energy_error, protein_floor = limits
    add([m["nutrition"]["calories"] for m in items], kcal-energy_error, kcal+energy_error)
    add([m["nutrition"]["protein"] for m in items], protein_floor, np.inf)
    # Each of four selected portions carries one quarter of each constant.
    for j, row in enumerate(zip(*(margins(v, kcal/4, .25) for v in values))):
        add(row, (1e-5 if j < 7 else 0), np.inf)
    result = milp(costs, integrality=1, bounds=Bounds(0, 1),
                  constraints=LinearConstraint(rows, lower, upper), options={"time_limit": 3, "mip_rel_gap": .10})
    if result.x is None and result.status == 1:
        raise ValueError(f"Search timed out for {entry['day']}. No plan saved.")
    if result.x is None:
        raise ValueError(failure)
    chosen = [m for m, x in zip(items, result.x) if x > .5]
    if len(chosen) != 4:
        raise ValueError(failure)
    verify(chosen, index, kcal)
    counts.subtract(map(food_key, meals))
    counts.update(map(food_key, chosen))
    entry.update(meals=chosen, totals=totals_for(chosen))
