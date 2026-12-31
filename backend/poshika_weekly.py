"""Weekly menu selection. Does not infer condition-specific targets."""

import csv
from collections import Counter
from itertools import combinations
from math import isfinite
import numpy as np
from scipy.optimize import linprog, milp, Bounds, LinearConstraint
from scipy.sparse import csc_matrix
import catalogue
from daily_limits import margins, vector, verify, STRICT
from meal_planner import (
    MEALS,
    DAYS,
    PORTIONS,
    food_key,
    nutrients_for_portion,
    totals_for,
    validate_plan,
)


def ingredient_groups():
    with (catalogue.ROOT / catalogue.BASE).open(encoding="utf-8-sig") as stream:
        groups = {}
        for row in csv.DictReader(stream):
            value = row["primary_ingredient"].casefold().strip()
            if not value:
                raise ValueError("Primary ingredient missing: " + row["food_id"])
            if "liver" in (value + " " + row["food_item"].casefold()):
                value = "liver"
            elif value.startswith("chicken "):
                value = "chicken"
            elif value.startswith("goat "):
                value = "goat"
            elif value in {"whole chana", "whole moong", "small prawn", "red amaranth"}:
                value = value.split(" ", 1)[1]
            elif value == "boiled egg":
                value = "egg"
            groups[row["food_id"]] = value
        return groups


def pool(foods, kcal, protein, single_serving):
    candidates, rows, slots = [], [], []
    for x in foods:
        cat = x["food_category"]
        low, high = PORTIONS[cat]
        if vector(x, 1) is None or x["calories_per_100g"] <= 0:
            continue
        size = x["serving_size_g"]
        if not isfinite(size) or size <= 0 or (single_serving and size < low):
            continue
        cap = min(high, size) if single_serving else high
        for grams in sorted({*range(low, int(cap) + 1, 25), cap}):
            v = vector(x, grams)
            t = nutrients_for_portion(x, grams)
            p = x["protein_per_100g"] * grams / 100
            rows.append(
                [
                    *margins(v, kcal / 4, 0.25),
                    v[0] - kcal * 0.95 / 4,
                    kcal * 1.05 / 4 - v[0],
                    p - protein * 0.95 / 4,
                    t["calories"] - kcal * 0.95 / 4,
                    kcal * 1.05 / 4 - t["calories"],
                    t["protein"] - protein * 0.95 / 4,
                ]
            )
            slots.append(MEALS.index(cat))
            candidates.append((x["food_id"], grams))
    if len(set(slots)) != 4:
        raise ValueError("At least one slot lacks eligible, fully measured portions.")
    return candidates, np.array(rows), np.array(slots)


def weekly_bound(choices, R, slots, index, diet):
    # Fractional relaxation. Dropping per-day limits can only lower the
    # minimum mean sodium, so a bound above the cap proves infeasibility.
    ids = [i for i, g in choices]
    names = [food_key(index[i]) for i in ids]
    eq = [slots == s for s in range(4)]
    rhs = [7] * 4
    if diet == "omnivore":
        eq.append([index[i]["diet_type"] == "veg" for i in ids])
        rhs.append(14)
    mult = np.array([[k == q for q in names] for k in sorted(set(names))])
    res = linprog(
        -R[:, 0],
        A_ub=csc_matrix(np.vstack((-R[:, 1:].T, mult))),
        b_ub=[0] * (R.shape[1] - 1) + [3] * len(mult),
        A_eq=eq,
        b_eq=rhs,
    )
    if res.status == 2:
        raise ValueError(
            "No week meets the serving, variety and macro constraints even before sodium."
        )
    if not res.success:
        raise ValueError("Weekly feasibility check inconclusive: " + res.message)
    limit = margins([0] * 6, 1)[0]
    floor = limit + res.fun / 7
    if floor > limit + 1e-5:
        raise ValueError(
            f"No {diet} week fits these portions. Estimated mean sodium lower bound is about "
            f"{floor:.1f} mg/day with this menu pool (limit <{limit:g})."
        )
    return floor


def build(foods, diet, kcal, protein, favorites=(), seed=42, single_serving=False):
    if diet not in ("veg", "nonveg", "omnivore"):
        raise ValueError("Unknown diet")
    foods = [x for x in foods if diet == "omnivore" or x["diet_type"] == diet]
    index = {x["food_id"]: x for x in foods}
    groups = ingredient_groups()
    choices, R, slots = pool(foods, kcal, protein or 0, single_serving)
    weekly_bound(choices, R, slots, index, diet)
    names = {i: food_key(x) for i, x in index.items()}
    rng = np.random.default_rng(seed)
    options = {}
    isveg = np.array([index[f]["diet_type"] == "veg" for f, g in choices])
    thresholds = np.zeros(R.shape[1])
    thresholds[list(STRICT)] = 1e-4
    patterns = (
        list(combinations(range(4), 2))
        if diet == "omnivore"
        else [range(4) if diet == "veg" else ()]
    )
    for pattern in patterns:
        start_count = len(options)
        sets = [
            np.flatnonzero((slots == s) & (isveg == (s in pattern))) for s in range(4)
        ]
        if any(not len(z) for z in sets):
            continue
        # Choose two pairs. LP lower-bound pricing discards combinations
        # which cannot have a positive sodium margin even fractionally.
        ids = np.concatenate(sets)
        sol = linprog(
            -R[ids, 0],
            A_ub=-R[ids].T,
            b_ub=-thresholds,
            A_eq=np.eye(4)[slots[ids]].T,
            b_eq=np.ones(4),
        )
        if not sol.success:
            continue
        rc = np.zeros(len(R))
        rc[ids] = np.maximum(0, sol.lower.marginals)
        budget = -sol.fun + 1e-5

        def pairs(a, b):
            j, k = np.where(rc[a, None] + rc[b] <= budget)
            return a[j], b[k]

        a, b = pairs(sets[0], sets[2])
        c, d = pairs(sets[1], sets[3])
        if not len(a) or not len(c):
            continue
        subtotal = R[c] + R[d]
        price = rc[c] + rc[d]
        order = np.argsort(price)
        price = price[order]
        c = c[order]
        d = d[order]
        subtotal = subtotal[order]
        # Bound request work. A limited search must not claim infeasibility.
        cutoffs = np.searchsorted(price, budget - rc[a] - rc[b], side="right")
        work = 0
        for p in rng.permutation(len(a)):
            i, j = a[p], b[p]
            stop = int(cutoffs[p])
            work += stop
            if work > (18000000 if diet == "veg" else 6000000) or len(
                options
            ) - start_count >= (5000 if diet == "veg" else 1600):
                break
            if stop == 0:
                continue
            need = thresholds - R[i] - R[j]
            block = subtotal[:stop]
            viable = np.flatnonzero(
                (block[:, 0] >= need[0] - 1e-9)
                & (block[:, 10] >= need[10] - 1e-9)
                & (block[:, 11] >= need[11] - 1e-9)
            )
            matches = viable[np.all(block[viable] >= need - 1e-9, axis=1)]
            if diet != "veg" and len(matches) > 12:
                matches = rng.choice(matches, 12, replace=False)
            for k in matches:
                picks = (i, c[k], j, d[k])
                menu = tuple(choices[t] for t in picks)
                identity = tuple(names[f] for f, g in menu)
                if len(set(identity)) != 4:
                    continue
                slack = block[k] - need
                score = (
                    abs(slack[10] - 0.05 * kcal) / kcal
                    - 0.0002 * slack[0]
                    - 0.01 * sum(f in favorites for f, g in menu)
                    + 0.12
                    * sum(
                        max(0, g / index[f]["serving_size_g"] - 1) ** 2 for f, g in menu
                    )
                    + 0.07 * sum(g > index[f]["serving_size_g"] for f, g in menu)
                )
                if identity not in options or score < options[identity][0]:
                    options[identity] = (score, menu)
    if not options:
        raise ValueError(
            "No qualifying days in the search pool. No limits were relaxed."
        )
    identities = list(options)
    menus = [options[k][1] for k in identities]
    meal_counts = [Counter(t) for t in identities]
    primary = [Counter(groups[f] for f, g in menu) for menu in menus]
    rows = [[1] * len(menus)]
    for family in [meal_counts, primary]:
        for k in sorted(set().union(*family)):
            rows.append([x[k] for x in family])
    answer = milp(
        [options[t][0] for t in identities],
        integrality=1,
        bounds=Bounds(0, 1),
        constraints=LinearConstraint(
            csc_matrix(rows), [7] + [0] * (len(rows) - 1), [7] + [3] * (len(rows) - 1)
        ),
        options={"time_limit": 4, "mip_rel_gap": 0.01},
    )
    if answer.x is None:
        raise ValueError(
            f"No week selected from {len(menus)} daily menus. "
            "Check primary ingredient variety, portions and targets."
        )
    selected = [menu for menu, v in zip(menus, answer.x) if v > 0.5]
    if len(selected) != 7:
        raise ValueError("Incomplete weekly solution")
    last = set()
    week = []
    counter = Counter()
    for day in DAYS:
        menu = min(selected, key=lambda m: sum(groups[i] in last for i, g in m))
        selected.remove(menu)
        last = {groups[i] for i, g in menu}
        meals = []
        for cat, (i, g) in zip(MEALS, menu):
            food = index[i]
            counter[groups[i]] += 1
            if (
                (single_serving and g > food["serving_size_g"])
                or g > PORTIONS[cat][1]
                or food["food_category"] != cat
            ):
                raise ValueError("Invalid portion or meal slot")
            item = {
                k: food[k]
                for k in (
                    "food_id",
                    "food_item",
                    "ingredients",
                    "preparation_method",
                    "diet_type",
                )
            }
            item.update(
                meal=cat,
                portion_g=g,
                reference_serving_g=food["serving_size_g"],
                serving_ratio=round(g / food["serving_size_g"], 4),
                nutrition=nutrients_for_portion(food, g),
                health_warnings=food.get("health_warnings", []),
            )
            meals.append(item)
        verify(meals, index, kcal)
        week.append(dict(day=day, meals=meals, totals=totals_for(meals)))
    if max(counter.values()) > 3:
        raise ValueError("Ingredient limit exceeded")
    validate_plan(week, diet)
    return week
