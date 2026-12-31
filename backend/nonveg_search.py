"""Weekly menu selection. Does not infer condition-specific targets."""

from collections import Counter
from math import isfinite
import numpy as np
from scipy.optimize import linprog, milp, Bounds, LinearConstraint
from scipy.sparse import csc_matrix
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


from poshika_weekly import ingredient_groups, weekly_bound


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
        for grams in (
            [x["plate_g"]]
            if "plate_g" in x
            else sorted({*range(low, int(cap) + 1, 25), cap})
        ):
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


def build(foods, diet, kcal, protein, favorites=(), seed=42, single_serving=False):
    if diet != "nonveg":
        raise ValueError("Unknown diet")
    foods = sorted(
        (x for x in foods if x["diet_type"] == diet), key=lambda x: x["food_id"]
    )
    index = {x["food_id"]: x for x in foods}
    original = ingredient_groups()
    groups = {x["food_id"]: original[x["base_id"]] for x in foods}
    choices, R, slots = pool(foods, kcal, protein or 0, single_serving)
    weekly_bound(choices, R, slots, index, diet)
    names = {i: food_key(x) for i, x in index.items()}
    # seed retained for compatibility. Input order and sampling no longer drive the pool.
    options = {}
    thresholds = np.zeros(R.shape[1])
    thresholds[list(STRICT)] = 1e-4
    sets = [np.flatnonzero(slots == s) for s in range(4)]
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
        raise ValueError("No qualifying day found within the search limits.")
    rc = np.zeros(len(R))
    rc[ids] = np.maximum(0, sol.lower.marginals)
    budget = -sol.fun + 1e-5

    def pairs(a, b):
        j, k = np.where(rc[a, None] + rc[b] <= budget)
        return a[j], b[k]

    a, b = pairs(sets[0], sets[2])
    c, d = pairs(sets[1], sets[3])
    if not len(a) or not len(c):
        raise ValueError("No candidate pairs under these limits.")
    # Index the lunch/dinner pool by energy. Check all pairs within
    # the energy window for each scheduled breakfast and snack.
    order = np.argsort(R[c, 10] + R[d, 10], kind="stable")
    c, d = c[order], d[order]
    energy = R[c, 10] + R[d, 10]
    salt = R[c, 0] + R[d, 0]
    # Each breakfast/snack identity gets its own queue of portion sizes.
    # First test the lowest reduced cost and then more typical portions.
    from collections import defaultdict

    queues = defaultdict(list)
    gnames = {q: j for j, q in enumerate(sorted(set(groups.values())))}
    labels = np.array([gnames[groups[f]] for f, g in choices])
    ids_by_key = [names[f] for f, g in choices]
    by_side = np.array([int("plate_g" in index[f]) for f, g in choices])
    gram_cost = np.array(
        [
            0.05 * side
            + 0.15 * (groups[f] == "liver")
            - 0.01 * (index[f]["base_id"] in favorites)
            + 0.12 * max(0, g / index[f]["serving_size_g"] - 1) ** 2
            + 0.07 * (g > index[f]["serving_size_g"])
            for (f, g), side in zip(choices, by_side)
        ]
    )
    for i, j in zip(a, b):
        if ids_by_key[i] == ids_by_key[j]:
            continue
        queues[(ids_by_key[i], ids_by_key[j])].append((i, j))
    for q in queues.values():
        q.sort(key=lambda ij: (round(float(rc[ij[0]] + rc[ij[1]]), 5), ij))
    pairs_by_group = labels[c] * len(gnames) + labels[d]
    for attempt in range(3):
        for q in queues.values():
            if not q:
                continue
            if attempt == 0:
                i, j = q.pop(0)
            elif attempt == 1:
                t = min(
                    range(len(q)),
                    key=lambda p: abs(R[q[p][0], 10] + R[q[p][1], 10] + 0.075 * kcal),
                )
                i, j = q.pop(t)
            else:
                i, j = q[len(q) // 2]
            need = thresholds - R[i] - R[j]
            lo = int(np.searchsorted(energy, need[10] - 1e-8))
            hi = int(
                np.searchsorted(energy, 0.05 * kcal - need[11] + 1e-8, side="right")
            )
            if hi <= lo:
                continue
            z = np.flatnonzero(salt[lo:hi] >= need[0] - 1e-9) + lo
            # Filter selective inequalities before the full check.
            for col in (5, 7, 1, 12):
                z = z[R[c[z], col] + R[d[z], col] >= need[col] - 1e-9]
                if not len(z):
                    break
            if not len(z):
                continue
            z = z[np.all(R[c[z]] + R[d[z]] >= need - 1e-9, axis=1)]
            if not len(z):
                continue
            scores = (
                gram_cost[i]
                + gram_cost[j]
                + gram_cost[c[z]]
                + gram_cost[d[z]]
                + np.abs(energy[z] - need[10] - 0.05 * kcal) / kcal
                - 0.0002 * (salt[z] - need[0])
            )
            # Preserve rare primary ingredient pairings instead of taking
            # twelve arbitrary portions of potentially identical dishes.
            seen = set()
            for pos in np.argsort(scores, kind="stable"):
                k = z[pos]
                code = pairs_by_group[k]
                if code in seen:
                    continue
                picks = (i, c[k], j, d[k])
                identity = tuple(ids_by_key[t] for t in picks)
                if len(set(identity)) != 4:
                    continue
                seen.add(code)
                score = float(scores[pos])
                if identity not in options or score < options[identity][0]:
                    options[identity] = (score, tuple(choices[t] for t in picks))
    # Three different daily menus with the same group counts exhaust at
    # least one weekly group limit. Retain the three best when a dish
    # identity maps to exactly one primary group.
    if len({(names[f], groups[f]) for f in names}) == len(set(names.values())):
        seen = Counter()
        reduced = {}
        for identity, (cost, menu) in sorted(options.items(), key=lambda kv: kv[1][0]):
            signature = tuple(sorted(groups[f] for f, g in menu))
            if seen[signature] < 3:
                reduced[identity] = (cost, menu)
                seen[signature] += 1
        options = reduced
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
    if answer.x is None and answer.status != 2:
        raise ValueError("Weekly search incomplete. Feasibility unknown.")
    if answer.x is None:
        raise ValueError(
            f"Weekly search v2: {len(menus)} shortlisted menus from "
            f"{len({x['base_id'] for x in foods})} eligible nonveg foods and "
            f"{len(set(groups.values()))} primary groups. No qualifying week found. "
            "Nutrient limits, preferences and both repetition caps were kept."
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
