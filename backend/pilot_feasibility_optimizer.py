"""Offline synthetic pilot-accompaniment feasibility experiment.

One main per slot, at most one explicit side per slot, up to two per day.
No dataset, production route, saved plan or user-specific target is modified.
"""
from collections import defaultdict
from decimal import Decimal
from fractions import Fraction
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
from statistics import mean
from time import perf_counter

from ortools.sat.python import cp_model

from benchmark_cpsat import common_pool, make_cases
from catalogue import ROOT, refined
from cpsat_meal_optimizer import (
    CORE, ACTIVE_RULES, COLUMNS, GRID_G, SCALE, NORMALIZER,
    _add_reference, _bands, _exact_int, _registry_rules, _weight, solve_research_day,
)
from food_preferences import Preferences, select_foods
from meal_planner import MEALS, MEAL_SHARES, PORTIONS, food_key
from personalized_constraint_engine import load_registry, resolve_profile
from pilot_reference import EVIDENCE, load_pilot_evidence


def _status(result, status, solver_status=None):
    result.update(status=status, solver_status=solver_status)
    return result


def solve_pilot_case(case, main_foods, *, max_sides, root=ROOT, max_time_seconds=5):
    """Compare optional side capacity in a strictly synthetic benchmark case."""
    if type(max_sides) is not int or max_sides not in (1, 2):
        raise ValueError("Explicit research side limit must be 1 or 2")
    if (isinstance(max_time_seconds, bool) or not isinstance(max_time_seconds, (int, float))
            or not math.isfinite(max_time_seconds) or not .05 <= max_time_seconds <= 60):
        raise ValueError("Invalid bounded solver time")
    bands = _bands(case["scenario"])
    registry = load_registry(root)
    scope = resolve_profile(case["profile"], case["preferences"], registry)
    result = dict(case_id=case["case_id"], diet=case["diet"], fixture=case["fixture"],
                  preference_case=case["preference_case"], max_sides=max_sides,
                  research_only=True, production_enabled=False,
                  clinical_compliance="not_assessed", solver_status=None, side_count=None,
                  source_rates="USDA SR Legacy exact pilot reference and refined main estimates",
                  status="profile_review_required", returned_plan=False,
                  reference_values=None, macro_totals=None, solver_seconds=None,
                  menu_signature=None, objective=None, best_bound=None)
    if scope["scope_status"] != "research_comparison_only":
        return result
    if case["profile"].get("diet_type") != case["diet"]:
        raise ValueError("Case and profile diet mismatch")
    pool, favorites, _ = common_pool(main_foods, case)
    prefs = Preferences.model_validate(case["preferences"])
    allowed_sides, side_favorites = select_foods(load_pilot_evidence(root), prefs)
    refs = _registry_rules(registry)
    metrics = CORE + tuple(v[0] for v in ACTIVE_RULES.values())
    result["main_candidates"] = len(pool)
    result["side_candidates"] = len(allowed_sides)
    if any(not any(f["food_category"] == slot for f in pool) for slot in MEALS):
        return _status(result, "no_eligible_main_for_slot")
    model = cp_model.CpModel()
    main_vars, side_vars = [], []
    slot_main, slot_sides, equivalents, distinct_sides = (
        defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list))
    slot_units = defaultdict(list)
    for i, food in enumerate(pool):
        slot = food["food_category"]
        lo, hi = PORTIONS[slot]
        x = model.new_bool_var(f"main_{i}")
        q = model.new_int_var(0, hi // GRID_G, f"main_units_{i}")
        model.add(q >= lo // GRID_G * x)
        model.add(q <= hi // GRID_G * x)
        rates = {k: _exact_int(food[COLUMNS[k]], SCALE * GRID_G // 100, COLUMNS[k])
                 for k in metrics}
        main_vars.append((food, slot, rates, x, q, hi // GRID_G))
        slot_main[slot].append(x)
        equivalents[food_key(food)].append(x)
        slot_units[slot].append(q)
    for i, side in enumerate(allowed_sides):
        if side["auto_use"] is not False or side["research_only"] is not True:
            raise ValueError("Pilot must remain research-only")
        cap = int(Decimal(str(side["serving_g"])) // GRID_G)
        if cap < 1:
            continue
        rates = {k: _exact_int(side[COLUMNS[k]], SCALE * GRID_G // 100, COLUMNS[k])
                 for k in metrics}
        for slot in MEALS:
            if slot not in side["eligible_meals"].split("|"):
                continue
            y = model.new_bool_var(f"side_{i}_{slot}")
            q = model.new_int_var(0, cap, f"side_units_{i}_{slot}")
            model.add(q >= y)
            model.add(q <= cap * y)
            slot_sides[slot].append(y)
            distinct_sides[side["food_id"]].append(y)
            slot_units[slot].append(q)
            side_vars.append((side, slot, rates, y, q, cap))
            # Original pilot's conservative duplicate-ingredient screen.
            pattern = re.compile(side["ingredient_screen"], re.I)
            for main, mslot, _, x, _, _ in main_vars:
                if mslot == slot and pattern.search(main["food_item"] + " " + main["ingredients"]):
                    model.add(x + y <= 1)
    for slot in MEALS:
        lo, hi = PORTIONS[slot]
        model.add(sum(slot_main[slot]) == 1)
        model.add(sum(slot_sides[slot]) <= 1)
        model.add(sum(slot_units[slot]) >= lo // GRID_G)
        model.add(sum(slot_units[slot]) <= hi // GRID_G)
    for xs in equivalents.values():
        model.add(sum(xs) <= 1)
    for ys in distinct_sides.values():
        model.add(sum(ys) <= 1)
    model.add(sum(v[3] for v in side_vars) <= max_sides)
    # Common pool already fixes the main dish diet and exact omnivore slot pattern.
    all_vars = main_vars + side_vars
    totals = {}
    objective = []
    for key in metrics:
        # Safe upper bound based on all variable domains. Exact coefficients.
        upper = sum(rates[key] * cap for _, _, rates, _, _, cap in all_vars)
        total = model.new_int_var(0, upper, f"total_{key}")
        model.add(total == sum(rates[key] * q for _, _, rates, _, q, _ in all_vars))
        totals[key] = total
        if key in bands:
            lo, target, hi = bands[key]
            model.add(total >= lo)
            model.add(total <= hi)
            dev = model.new_int_var(0, max(target, upper), f"dev_{key}")
            model.add_abs_equality(dev, total - target)
            objective.append(_weight(target) * dev)
    for key, rule in refs.items():
        _add_reference(model, totals, rule, ACTIVE_RULES[key][0])
    target_energy = bands["calories"][1]
    for slot in MEALS:
        target = round(target_energy * MEAL_SHARES[slot])
        terms = [(r["calories"], q, cap) for _, s, r, _, q, cap in all_vars if s == slot]
        upper = sum(rate * cap for rate, _, cap in terms)
        dev = model.new_int_var(0, max(upper, target), f"slot_dev_{slot}")
        model.add_abs_equality(dev, sum(rate * q for rate, q, _ in terms) - target)
        objective.append(max(1, _weight(target) // 4) * dev)
    bonus = round(.025 * NORMALIZER * SCALE)
    # Preserve existing main preference bonus. Explicit side preference is
    # equivalent; small side-use penalty discourages needless additions.
    for food, _, _, x, _, _ in main_vars:
        if food["food_id"] in favorites:
            objective.append(-bonus * x)
    side_use_penalty = round(.01 * NORMALIZER * SCALE)
    for food, _, _, y, _, _ in side_vars:
        objective.append(side_use_penalty * y)
        if food["food_id"] in side_favorites:
            objective.append(-bonus * y)
    model.minimize(sum(objective))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = float(max_time_seconds)
    solver.parameters.max_deterministic_time = min(2.0, float(max_time_seconds) / 10)
    solver.parameters.cp_model_presolve = False
    solver.parameters.symmetry_level = 0
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 42
    state = solver.solve(model)
    result["solver_seconds"] = solver.wall_time
    solver_status = solver.status_name(state)
    if state not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return _status(result, {
            cp_model.INFEASIBLE: "infeasible", cp_model.UNKNOWN: "unknown_no_solution",
            cp_model.MODEL_INVALID: "model_invalid"}.get(state, "solver_no_solution"), solver_status)

    # Independent exact-decimal check using the source-backed research rates.
    selected_main = [(f, slot, GRID_G * solver.value(q)) for f, slot, _, x, q, _ in main_vars if solver.value(x)]
    selected_side = [(f, slot, GRID_G * solver.value(q)) for f, slot, _, y, q, _ in side_vars if solver.value(y)]
    all_selected = selected_main + selected_side
    if (len(selected_main) != 4 or {x[1] for x in selected_main} != set(MEALS)
            or len({food_key(x[0]) for x in selected_main}) != 4
            or len(selected_side) > max_sides
            or len({f["food_id"] for f, _, _ in selected_side}) != len(selected_side)
            or len({slot for _, slot, _ in selected_side}) != len(selected_side)):
        raise AssertionError("Selection constraints not met")
    for slot in MEALS:
        main, _, grams = next(x for x in selected_main if x[1] == slot)
        lo, hi = PORTIONS[slot]
        if not lo <= grams <= hi or grams % GRID_G:
            raise AssertionError("Main portion constraint not met")
        added = [(f, g) for f, s, g in selected_side if s == slot]
        if grams + sum(g for _, g in added) > hi:
            raise AssertionError("Combined portion limit violated")
        for f, g in added:
            if (not 0 < g <= f["serving_g"] or g % GRID_G or slot not in f["eligible_meals"].split("|")
                    or re.search(f["ingredient_screen"], main["food_item"] + " " + main["ingredients"], re.I)):
                raise AssertionError("Pilot portion or duplicate-screen rule violated")

    values = {k: Decimal(0) for k in metrics}
    for f, _, grams in all_selected:
        for k in metrics:
            values[k] += Decimal(str(f[COLUMNS[k]])) * grams / 100
    for k in metrics:
        if values[k] * SCALE != solver.value(totals[k]):
            raise AssertionError("Source-backed daily totals disagree with solver")
    for k, (lo, _, hi) in bands.items():
        if not lo <= values[k] * SCALE <= hi:
            raise AssertionError("Synthetic band violated")
    energy = values["calories"]
    ref_values = {"REF_SODIUM": values["sodium"], "REF_ADDED_SUGAR": 4 * values["added_sugar"] / energy,
                  "REF_SAT_FAT": 9 * values["saturated_fat"] / energy}
    for k, ref in refs.items():
        threshold = Decimal(str(ref["threshold"]))
        v = ref_values[k]
        if not (v < threshold if ref["operator"] == "<" else v <= threshold):
            raise AssertionError("Independently recomputed reference violated")
    result.update(returned_plan=True, side_count=len(selected_side),
                  macro_totals={k: float(values[k]) for k in CORE},
                  reference_values={k: float(v) for k,v in ref_values.items()},
                  enforced_reference_ids=list(refs),
                  menu_signature=hashlib.sha256(json.dumps(sorted((slot,f["food_id"],grams) for f,slot,grams in all_selected)).encode()).hexdigest(),
                  side_ids=sorted(f["food_id"] for f,_,_ in selected_side),
                  objective=solver.objective_value,best_bound=solver.best_objective_bound)
    return _status(result, "optimal_research_solution" if state == cp_model.OPTIMAL
                   else "feasible_research_solution", solver_status)


def _baseline(case, foods, max_time_seconds):
    pool, _, _ = common_pool(foods, case)
    r = solve_research_day(case["profile"], case["scenario"], case["preferences"], foods=pool,
                            mode="reference_constrained", max_time_seconds=max_time_seconds)
    checks = {x["rule_id"]: x for x in r["audit"]["checks"]} if r["audit"] else {}
    return dict(case_id=case["case_id"], diet=case["diet"], fixture=case["fixture"],
                preference_case=case["preference_case"], max_sides=0,
                research_only=True, clinical_compliance="not_assessed", production_enabled=False,
                status=r["status"], solver_status=r["solver_status"], returned_plan=bool(r["plan"]),
                side_count=0 if r["plan"] else None, macro_totals=r.get("macro_totals"),
                reference_values={k:checks[k]["observed"] for k in ACTIVE_RULES} if r["plan"] else None,
                solver_seconds=r["solver_wall_time_s"], main_candidates=r.get("candidate_count"),
                side_candidates=0)


def summary(records):
    out = {}
    for mode in (0,1,2):
        group = [r for r in records if r["max_sides"] == mode]
        returned = [r for r in group if r["returned_plan"]]
        out[str(mode)] = dict(attempts=len(group), returned=len(returned),
                              optimal=sum(r["solver_status"]=="OPTIMAL" for r in group),
                              feasible_only=sum(r["solver_status"]=="FEASIBLE" for r in group),
                              infeasible=sum(r["solver_status"]=="INFEASIBLE" for r in group),
                              unknown=sum(r["solver_status"]=="UNKNOWN" for r in group),
                              returned_with_side=sum(r["side_count"]>0 for r in returned),
                              mean_sodium_mg_returned=mean(r["reference_values"]["REF_SODIUM"] for r in returned) if returned else None)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=Path("POSHIKA_pilot_feasibility.json"))
    p.add_argument("--time-limit", type=float, default=5)
    args=p.parse_args()
    if args.output.exists():
        p.error("Output already exists; choose a new filename")
    if not math.isfinite(args.time_limit) or not .05 <= args.time_limit <= 60:
        p.error("Unsupported solver time limit")
    foods=refined()
    records=[]
    for case in make_cases():
        for mode in (0,1,2):
            start=perf_counter()
            r=(_baseline(case,foods,args.time_limit) if mode==0 else
               solve_pilot_case(case,foods,max_sides=mode,max_time_seconds=args.time_limit))
            r["elapsed_s"]=perf_counter()-start
            records.append(r)
            print(case["case_id"], "max sides", mode, r["status"], "used", r["side_count"],flush=True)
    result=dict(synthetic_research_only=True, production_enabled=False,
                research_design="same 18 Step 4E.4 fixtures; four mains unchanged; optional sides within original meal slot maximums; verified reference-rate overlay",
                dataset_sha256=hashlib.sha256((ROOT/"POSHIKA_270_Refined.csv").read_bytes()).hexdigest(),
                evidence_sha256=hashlib.sha256((ROOT/EVIDENCE).read_bytes()).hexdigest(),
                source_cup_fraction="up to half source cup rounded down to 25 g grid",
                cases=make_cases(), records=records, summary=summary(records),
                solver_time_limit_seconds=args.time_limit, clinical_compliance="not_assessed")
    with args.output.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2,ensure_ascii=False,allow_nan=False)
        f.write("\n")
    print(json.dumps(result["summary"],indent=2),flush=True)


if __name__=="__main__":
    main()
