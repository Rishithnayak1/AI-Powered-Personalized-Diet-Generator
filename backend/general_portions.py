"""Bounded general-plan fallback. Never add a new ingredient or change recipe identity."""
from functools import lru_cache
import json
from pathlib import Path


@lru_cache(maxsize=1)
def _sides():
    return json.loads(Path(__file__).with_name("nonveg_sides.json").read_text())


def portion_limit(food, usual):
    # Engineering search ceiling. Keep the original grid even for small
    # catalogue portions. Limit additional weight to 50% of either basis.
    return max(usual, min(1.5 * usual, 1.5 * food["serving_size_g"]))


def variants(food):
    if food["food_category"] not in ("lunch", "dinner"):
        return
    for code, side in _sides().items():
        line = side["label"] + ": " + side["ingredients"]
        if line not in food["ingredients"].split(" | "):
            continue
        extra = side["serving_g"]
        base = food["serving_size_g"]
        v = dict(food, staple_code=code, serving_size_g=base + extra,
                 extra_g=extra, staple=side["label"])
        for col, value in food.items():
            if not col.endswith("_per_100g"):
                continue
            amount = side["nutrients"].get(col.removesuffix("_per_100g"))
            v[col] = (None if value is None or amount is None else
                      (value * base + 100 * amount) / (base + extra))
        yield v


def resolve(food, item):
    """Reconstruct from the current catalogue, never from saved nutrient values."""
    code = item.get("staple_code")
    if code is None:
        return food
    for v in variants(food):
        if v["staple_code"] == code:
            return v
    raise ValueError("The selected staple is no longer available for this recipe.")


def note(food, grams):
    if "staple_code" not in food:
        return None
    extra = grams * food["extra_g"] / food["serving_size_g"]
    return (f'{grams - extra:.1f} g of the original plate plus {extra:.1f} g extra '
            f'from the {food["staple"]} component. Total weight includes the extra portion.')


def options(food, fixed, expanded):
    from meal_planner import PORTIONS
    low, high = PORTIONS[food["food_category"]]
    if fixed is not None:
        yield resolve(food, fixed), fixed["portion_g"]
        return
    choices = [food, *variants(food)] if expanded else [food]
    for v in choices:
        top = int(portion_limit(v, high)) if expanded else high
        for grams in range(low, top + 1, 25):
            if "staple_code" not in v or v["extra_g"] < grams <= v["serving_size_g"]:
                yield v, grams
