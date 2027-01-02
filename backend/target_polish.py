"""Bounded pairwise search on verified general-mode weeks only."""
from collections import Counter, defaultdict
from itertools import combinations
import math

import numpy as np

from daily_limits import STRICT, margins, vector, verify, targets as limits
from general_portions import options, note, resolve


def values(food, grams):
    row = vector(food, grams)
    extra = [food.get(k + "_per_100g") for k in ("protein", "carbs")]
    if not row or row[0] <= 0 or any(
        not isinstance(x, (int, float)) or not math.isfinite(x) or x < 0 for x in extra
    ):
        return None
    return (*row, *(x * grams / 100 for x in extra))


def refine_week(days, catalog, favorites, targets, *, recovery_only=False):
    from meal_planner import food_key
    index = {f["food_id"]: f for f in catalog}
    counts = Counter(food_key(m) for d in days for m in d["meals"])
    kcal = targets["calories"]
    macros = np.array([targets[k] for k in ("protein", "carbs", "fats")])
    pool = defaultdict(list)
    for base in catalog:
        for food, grams in options(base, None, True):
            row = values(food, grams)
            if row:
                pool[food["food_category"], food["diet_type"]].append(
                    (food, grams, food_key(food), row))

    if not recovery_only:
        _search(days, index, pool, counts, favorites, kcal, macros, False)
    _search(days, index, pool, counts, favorites, kcal, macros, True)


def _search(days, index, pool, counts, favorites, kcal, macros, recovery_only):
    from meal_planner import food_key, nutrients_for_portion, totals_for, MEAL_SHARES
    for day in days:
        floor = min(.95 * macros[0], sum(m["nutrition"]["protein"] for m in day["meals"]))
        current = list(day["meals"])
        if recovery_only and day["totals"]["calories"] >= .90*kcal + .2:
            continue
        for i, j in combinations(range(4), 2):
            pair = [current[i], current[j]]
            rows = np.array([values(resolve(index[m["food_id"]], m), m["portion_g"])
                             for m in current])
            total = rows.sum(axis=0)
            fixed = total - rows[i] - rows[j]
            remaining = counts.copy()
            remaining.subtract(map(food_key, pair))
            blocked = {food_key(current[k]) for k in range(4) if k not in (i, j)}
            choices = []
            for m in pair:
                same = m["food_id"] in favorites
                choices.append([v for v in pool[m["meal"], m["diet_type"]]
                                if v[2] not in blocked and remaining[v[2]] < 3
                                and (not same or v[0]["food_id"] == m["food_id"])])
            if not all(choices):
                continue
            # First pass retains one dish. On days still below 90% of the
            # energy target, allow both dishes to change together.
            if recovery_only and total[0] >= .90*kcal:
                break
            for side in ((0,) if recovery_only else (0, 1)):
                a, b = side, 1-side
                left = [v for v in choices[a] if v[0]["food_id"] == pair[a]["food_id"]]
                right = choices[b]
                if recovery_only:
                    left = choices[a]
                if not left:
                    continue
                x = np.asarray([v[3] for v in left])
                y = np.asarray([v[3] for v in right])
                # Screen pairs before constructing the full nutrient matrix.
                keep = x[:, None, 1] + y[None, :, 1] < limits(kcal)["sodium_mg_lt"] - fixed[1]
                if recovery_only:
                    keep &= x[:, None, 0] + y[None, :, 0] > total[0] - fixed[0]
                ix, iy = np.nonzero(keep)
                if not len(ix):
                    continue
                t = (fixed + x[ix] + y[iy]).T
                energy_error = abs(t[0] - kcal)
                macro_error = sum(abs(t[k]/target - 1) for k, target in zip((6,7,4), macros))
                old_energy = abs(total[0] - kcal)
                old_macro = np.abs(total[[6,7,4]]/macros - 1).sum()
                valid = (energy_error <= old_energy + 1e-8) & (macro_error <= old_macro + 1e-8)
                valid &= (t[6] >= floor) & (t[6] >= min(total[6], macros[0]) - 1e-8)
                valid &= np.asarray([v[2] for v in left])[ix] != np.asarray([v[2] for v in right])[iy]
                # Screen every hard limit, including saturated fat relative
                # to the actual generated energy (margin 4).
                for k, slack in enumerate(margins(t[:6], kcal)):
                    valid &= slack >= (1e-5 if k in STRICT else 1e-8)
                if not valid.any():
                    continue
                # Avoid trading target accuracy for highly uneven meal sizes.
                shares = [MEAL_SHARES[m["meal"]] for m in pair]
                deviation = abs(x[ix, 0]/kcal-shares[a]) + abs(y[iy,0]/kcal-shares[b])
                old_dev = sum(abs(rows[p,0]/kcal-s) for p,s in zip((i,j),shares))
                score = 4*energy_error/kcal + macro_error + .4*deviation
                if recovery_only:
                    valid &= energy_error < old_energy - 1e-6
                    valid &= (deviation <= max(.20, old_dev))
                score[~valid] = np.inf
                best = score.argmin()
                u, v = ix[best], iy[best]
                if score[best] >= 4*old_energy/kcal + old_macro + .4*old_dev - 1e-6:
                    continue
                trial = current.copy()
                for p, (f,g,_,_) in (((i,j)[a],left[u]), ((i,j)[b],right[v])):
                    m = {key:f[key] for key in ("food_id","food_item","diet_type","ingredients","preparation_method")}
                    m.update(meal=current[p]["meal"], portion_g=g,
                             health_warnings=f.get("health_warnings", []),
                             nutrition=nutrients_for_portion(f,g))
                    if "staple_code" in f:
                        m.update(staple_code=f["staple_code"], portion_note=note(f,g))
                    trial[p] = m
                if sum(m["nutrition"]["protein"] for m in trial) < floor:
                    continue
                try:
                    verify(trial, index, kcal)
                except ValueError:
                    # Optional polishing may reject a numerically marginal
                    # candidate; keep the last verified day instead of losing
                    # the entire week. No counts or meals have changed.
                    continue
                counts.subtract(map(food_key, current))
                counts.update(map(food_key, trial))
                current = trial
                break
        verify(current, index, kcal)
        day.update(meals=current, totals=totals_for(current))
