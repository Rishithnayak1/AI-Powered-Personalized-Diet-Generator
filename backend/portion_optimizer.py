"""Offline portion refinement for POSHIKA. Never modifies saved or live plans."""
from itertools import combinations, product
from math import isfinite
import re

from food_preferences import select_foods
from meal_planner import PORTIONS, balance_cost
from nutrition_constraints import rules_for

KEYS = ("calories", "protein", "carbs", "fats", "fibre", "sodium_mg", "added_sugars_g")
CARB_REFERENCE = "https://www.fao.org/4/i3089e/i3089e.pdf#page=23"
# USDA SR Legacy sodium, mg per 100 g edible food. Match the exact pilot FDC ID.
SODIUM = {
    "169759": (2, "https://foodai.com.ua/en/food/169759/"),
    "174257": (2, "https://batchbase.com.au/usda-foods/174257"),
    "172421": (2, "https://whatyoueat.io/foods/172421"),
    "173757": (7, "https://batchbase.com.au/usda-foods/173757"),
    "173759": (4, "https://batchbase.com.au/usda-foods/173759"),
    "174271": (1, "https://www.logixpathchef.com/lpac/food/getfoodnutrition?fdcid=174271"),
    "175194": (2, "https://healthyfastfood.org/grocery/item/beans-kidney-red-mature-seeds-cooked-boiled-without-salt-175194"),
}


def normalized_side(food):
    """Derived values for the experiment only. Original CSV values stay unchanged."""
    side = dict(food)
    if side["auto_use"] is not False or side["validation_status"] != "prepared_reference_only":
        raise ValueError("This experiment requires the disabled seven-food pilot.")
    if side["carb_basis"] != "Carbohydrate by difference includes fibre":
        raise ValueError("Unexpected pilot carbohydrate basis")
    fdc = str(side["fdc_id"])
    sodium, mirror = SODIUM[fdc]
    side["total_carbs_per_100g"] = side["carbs_per_100g"]
    side["carbs_per_100g"] = float(side["carbs_per_100g"]) - float(side["fibre_per_100g"])
    if side["carbs_per_100g"] < 0:
        raise ValueError("Invalid side carbohydrate conversion")
    side["total_carbs_g_per_serving"] = side["carbs_g_per_serving"]
    side["carbs_g_per_serving"] = side["carbs_per_100g"] * float(side["serving_g"]) / 100
    side["carb_basis"] = "Available carbohydrate by difference estimate"
    side["carb_conversion_reference"] = CARB_REFERENCE
    side["sodium_mg_per_100g"] = sodium
    side["sodium_source_url"] = f"https://fdc.nal.usda.gov/food-details/{fdc}/nutrients"
    side["sodium_snapshot_reference"] = mirror
    # Recipe declares plain boiled, water only. Zero added sugar is a recipe
    # assumption, not a measured free-sugar value.
    side["added_sugars_g_per_100g"] = 0.0
    side["added_sugar_basis"] = "No sugar added in specified plain recipe"
    return side


def rates(food):
    values=[]
    for k in KEYS:
        v=food.get(k+"_per_100g")
        # Added sugar is incomplete in nine main records. Sum known amounts
        # and carry a missing-ID flag in the report; never declare compliance.
        if v in (None, "") and k=="added_sugars_g":
            v=0
        else:
            v=float(v)
        if not isfinite(v) or v<0:
            raise ValueError("Invalid nutrient rate")
        values.append(v/100)
    return tuple(values)


def scaled(vec, grams):
    return tuple(v*grams for v in vec)


def plus(a,b):
    return tuple(x+y for x,y in zip(a,b))


def minus(a,b):
    return tuple(x-y for x,y in zip(a,b))


def summed(vectors):
    return tuple(sum(v[i] for v in vectors) for i in range(len(KEYS)))


def mapping(v):
    return dict(zip(KEYS,v))


def targets_for(calories, protein):
    if not (isfinite(calories) and isfinite(protein) and calories>0 and protein>0):
        raise ValueError("Positive finite test targets required")
    fat=round(calories*.25/9)
    carb=round((calories-protein*4-fat*9)/4)
    if min(fat,carb)<=0:
        raise ValueError("Unsupported macro target")
    return (calories,protein,carb,fat)


def optimize_day(day, foods, sides, calories, protein, condition="healthy", preferences=None):
    """Compare a bounded main-portion search with one hypothetical side exchange.

    The search has no database/API effects. The fixed main IDs preserve dietary
    slots and repetition limits. Side evaluation is restricted to healthy test
    scenarios, and pilot use is explicitly hypothetical.
    """
    if condition != "healthy":
        raise ValueError("Pilot research comparison currently uses healthy synthetic scenarios only")
    goals=targets_for(calories,protein)
    benchmark=next(
        r["threshold"] for r in rules_for(condition) if r.get("metric")=="sodium_mg")
    lookup={f["food_id"]:f for f in foods}
    meals=day["meals"]
    if len(meals)!=4 or set(m["meal"] for m in meals)!=set(PORTIONS):
        raise ValueError("Expected one main in each of four meal slots")
    if len({m["food_id"] for m in meals})!=4:
        raise ValueError("Duplicate main ID")
    main=[lookup[m["food_id"]] for m in meals]
    if any(f["carb_basis"]!="Available carbohydrate estimate" or
           f["diet_type"]!=m["diet_type"] or f["food_category"]!=m["meal"]
           for f,m in zip(main,meals)):
        raise ValueError("Main catalogue mismatch")
    if len(select_foods(main,preferences)[0])!=4:
        raise ValueError("Main food preferences changed")
    missing=[f["food_id"] for f in main if f["added_sugars_g_per_100g"] is None]
    original=tuple(float(m["portion_g"]) for m in meals)
    vecs=[rates(f) for f in main]
    if any(not isfinite(g) or not PORTIONS[m["meal"]][0]<=g<=PORTIONS[m["meal"]][1]
           for g,m in zip(original,meals)):
        raise ValueError("Initial portions outside planner range")
    initial=summed([scaled(v,g) for v,g in zip(vecs,original)])
    errors=tuple(abs(a-b) for a,b in zip(initial[:4],goals))
    known_sugar_fraction=initial[6]*4/initial[0] if initial[0]>0 else 0
    def score(v):
        # Retain existing experimental weights; add one equally scaled sodium
        # excess penalty. Tuning choice, not a clinical rule.
        return balance_cost(mapping(v), calories, protein, initial[4])+max(0,v[5]/benchmark-1)
    def acceptable(v):
        return (all(abs(a-b)<=e+1e-7 for a,b,e in zip(v[:4],goals,errors))
                and v[4]>=initial[4]-1e-7 and v[5]<=initial[5]+1e-7
                and v[0]>0 and 4*v[6]/v[0]<=known_sugar_fraction+1e-9)
    def packing(vec, grams, side=None, side_g=0, slot=None):
        return dict(values=mapping(vec), grams=list(grams), side_id=side,
                    side_g=side_g, slot=slot, cost=score(vec))
    baseline=packing(initial,original)
    best=baseline
    ranges=[]
    for g,m in zip(original,meals):
        lo,hi=PORTIONS[m["meal"]]
        limit=min(50,int(g*.30)//5*5)
        ranges.append([d for d in range(-limit,limit+1,5) if lo<=g+d<=hi])
    # One or two adjustments, with 5 g grid, within ±50 g and ±30% of the original.
    # Enumerate the finite neighbourhood rather than choosing a food by intuition.
    for indices in [(i,) for i in range(4)]+list(combinations(range(4),2)):
        for deltas in product(*(ranges[i] for i in indices)):
            if 0 in deltas:
                continue
            grams=list(original)
            v=initial
            for i,d in zip(indices,deltas):
                grams[i]+=d
                v=plus(v,scaled(vecs[i],d))
            if acceptable(v) and score(v)<best["cost"]-1e-9:
                best=packing(v,grams)
    # At most one side. Compare exchanges from the baseline and the best
    # main-only trial; never add an extra visible meal slot.
    joint=best
    allowed=select_foods([normalized_side(s) for s in sides],preferences)[0]
    for start in (baseline,best):
        for i,(m,f) in enumerate(zip(meals,main)):
            for side in allowed:
                if m["meal"] not in side["eligible_meals"].split("|"):
                    continue
                if re.search(side["ingredient_screen"], f["food_item"]+" "+f["ingredients"],re.I):
                    continue
                for delta in ranges[i]:
                    grams_i=original[i]+delta
                    if grams_i>=start["grams"][i]:
                        continue
                    grams=start["grams"].copy()
                    grams[i]=grams_i
                    for portion in (.5,1):
                        side_g=side["serving_g"]*portion
                        if grams_i+side_g>PORTIONS[m["meal"]][1]:
                            continue
                        v=plus(minus(tuple(start["values"][k] for k in KEYS),
                                     scaled(vecs[i],start["grams"][i]-grams_i)),
                               scaled(rates(side),side_g))
                        if acceptable(v) and score(v)<joint["cost"]-1e-9:
                            joint=packing(v,grams,side["food_id"],side_g,m["meal"])
    return dict(baseline=baseline,main_only=best,with_pilot=joint,
                goals=dict(zip(KEYS[:4],goals)), sodium_reference_mg=benchmark,
                known_added_sugar_missing_ids=missing, free_sugar_evaluable=False,
                shadow_only=True)
