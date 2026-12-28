"""One-day POSHIKA synthetic research benchmark; never a user meal plan."""
from collections import Counter, defaultdict
from decimal import Decimal
import argparse
import hashlib
import json
import math
from pathlib import Path
import platform
import random
from statistics import mean, median
from time import perf_counter

import ortools
from ortools.sat.python import cp_model
from catalogue import refined
from cpsat_meal_optimizer import (ACTIVE_RULES, CORE, COLUMNS, GRID_G, SCALE,
                                   _add_reference, _bands, _candidates, _exact_int, _registry_rules, solve_research_day)
from food_preferences import Preferences
from meal_planner import (
    MEALS, MEAL_SHARES, PORTIONS, choose_portion, food_key, nutrients_for_portion,
    refine_day, totals_for,
)
from personalized_constraint_engine import CONTEXT_FLAGS, ROOT, evaluate_day, load_registry

METHODS = ("greedy_daily", "cpsat_macro_only", "cpsat_reference_constrained")
DIETS = ("veg", "nonveg", "omnivore")
# Controlled first-day omnivore pattern from the current production heuristic.
PATTERN = dict(zip(MEALS, ("veg", "nonveg", "veg", "nonveg")))
SEED = 42


def _fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def make_cases():
    """Predefined synthetic engineering scenarios; not individualized nutrition targets."""
    cases = []
    # Macros are chosen from the existing greedy score formula so its internally
    # derived carb/fat targets equal the explicit CP-SAT fixture targets.
    for diet in DIETS:
        for code, kcal, protein, fibre in (
            ("A", 1800, 80, 25), ("B", 2000, 100, 28), ("C", 2400, 120, 32),
        ):
            fat = round(kcal * .25 / 9)
            carb = round((kcal - 4 * protein - 9 * fat) / 4)
            targets = dict(zip(CORE, (kcal, protein, carb, fat, fibre)))
            # Engineering test tolerances, not medical requirements.
            ranges = dict(calories=(.90, 1.10), protein=(.80, 1.20),
                          carbs=(.80, 1.20), fats=(.75, 1.25), fibre=(.70, 1.60))
            bands = {k: {"min": math.floor(v * ranges[k][0]), "target": v,
                          "max": math.ceil(v * ranges[k][1])}
                     for k, v in targets.items()}
            for name, excluded, preferred in (
                ("none", [], []), ("preference_test", ["peanut"], ["moong"]),
            ):
                cases.append({
                    "case_id": f"{diet}-{code}-{name}", "diet": diet, "fixture": code,
                    "preference_case": name,
                    "profile": {"age": 35, "condition": "healthy", "diet_type": diet,
                                "research_context": {k: False for k in CONTEXT_FLAGS}},
                    "scenario": {"synthetic": True, "bands": bands},
                    "preferences": {"allergies": [], "excluded": excluded, "preferred": preferred},
                })
    return cases


def common_pool(foods, case):
    """Exactly the same known-rate, preference-filtered and slot-eligible rows for all methods."""
    prefs = Preferences.model_validate(case["preferences"])
    candidates, favorites, omissions = _candidates(
        foods, case["diet"], prefs, "reference_constrained"
    )
    rows = [f for f, _ in candidates]
    if case["diet"] == "omnivore":
        rows = [f for f in rows if f["diet_type"] == PATTERN[f["food_category"]]]
    rows.sort(key=lambda f: f["food_id"])
    return rows, (favorites & {f["food_id"] for f in rows}), omissions


def greedy_daily(case, foods, favorites):
    """Current greedy initial score and actual refine_day function in a one-day harness.

    No earlier/later days compete for dishes; this is deliberately NOT timing
    or evaluating the seven-day production function against a one-day solver.
    """
    scenario = case["scenario"]
    if scenario.get("synthetic") is not True:
        raise ValueError("Synthetic benchmark only")
    kcal = scenario["bands"]["calories"]["target"]
    protein = scenario["bands"]["protein"]["target"]
    rng = random.Random(SEED)
    counts = Counter()
    day = {"meals": []}
    for slot in MEALS:
        candidates = [f for f in foods if f["food_category"] == slot
                      and not counts[food_key(f)]]
        if not candidates:
            return None
        rng.shuffle(candidates)
        meal_target = kcal * MEAL_SHARES[slot]
        protein_target = protein * MEAL_SHARES[slot]
        scored = []
        for food in candidates:
            grams = choose_portion(food, slot, meal_target)
            n = nutrients_for_portion(food, grams)
            # Identical initial per-slot greedy weights; prior-week repetition is absent.
            score = (abs(n["calories"] - meal_target) / meal_target
                     + .30 * max(0, protein_target - n["protein"]) / protein_target
                     + .15 * counts[food_key(food)]
                     - (.025 if food["food_id"] in favorites else 0))
            scored.append((score, food, grams, n))
        _, food, grams, nutrients = min(scored, key=lambda x: x[0])
        counts[food_key(food)] += 1
        day["meals"].append({
            "meal": slot, "food_id": food["food_id"], "food_item": food["food_item"],
            "diet_type": food["diet_type"], "ingredients": food["ingredients"],
            "preparation_method": food["preparation_method"], "portion_g": grams,
            "nutrition": nutrients, "health_warnings": food.get("health_warnings", []),
        })
    day["totals"] = totals_for(day["meals"])
    # Reuse the existing three-pass local search, with counts for this day only.
    refine_day(day, foods, counts, favorites, kcal, protein)
    return day


def measure(case, plan, pool, audit):
    """Common independent metrics for the returned daily plans; no nutritional prescription."""
    ids = {f["food_id"]: f for f in pool}
    meals = plan["meals"]
    if len(meals) != len(MEALS) or {m["meal"] for m in meals} != set(MEALS):
        raise AssertionError("Plan has wrong meal slots")
    if len({food_key(ids[m["food_id"]]) for m in meals}) != len(MEALS):
        raise AssertionError("Equivalent dish repeated")
    if audit["plan_status"] != "research_only_not_validated":
        raise AssertionError("Independent audit could not evaluate the benchmark plan")
    totals = {k: Decimal(0) for k in CORE}
    signature = []
    for m in sorted(meals, key=lambda m: MEALS.index(m["meal"])):
        food = ids[m["food_id"]]
        lo, hi = PORTIONS[m["meal"]]
        grams = m["portion_g"]
        expected_diet = PATTERN[m["meal"]] if case["diet"] == "omnivore" else case["diet"]
        if (food["food_category"] != m["meal"] or food["diet_type"] != expected_diet
                or not lo <= grams <= hi or grams % GRID_G):
            raise AssertionError("Plan violates common food/portion/diet rules")
        for name in CORE:
            totals[name] += Decimal(str(food[COLUMNS[name]])) * Decimal(str(grams)) / 100
        signature.append((m["meal"], m["food_id"], grams))
    bands = case["scenario"]["bands"]
    abs_errors = {k: float(abs(v - Decimal(str(bands[k]["target"])))) for k, v in totals.items()}
    rel_errors = {k: 100 * abs_errors[k] / bands[k]["target"] for k in CORE}
    inside = {k: Decimal(str(bands[k]["min"])) <= v <= Decimal(str(bands[k]["max"]))
              for k, v in totals.items()}
    checks = {c["rule_id"]: c for c in audit["checks"]}
    ref_status = {k: checks[k]["status"] for k in ACTIVE_RULES}
    ref_value = {k: checks[k]["observed"] for k in ACTIVE_RULES}
    ref_met = {k: v == "within_reference_estimate" for k, v in ref_status.items()}
    return {
        "meal_structure_valid": True,
        "clinical_compliance": "not_assessed",
        "menu_signature": _fingerprint(signature),  # No meal recommendations emitted.
        "totals": {k: float(v) for k, v in totals.items()},
        "absolute_errors": abs_errors,
        "relative_errors_pct": rel_errors,
        "mean_absolute_relative_error_pct": mean(rel_errors.values()),
        "bands_met": inside, "all_bands_met": all(inside.values()),
        "reference_status": ref_status, "reference_value": ref_value,
        "reference_met": ref_met, "all_three_references_met": all(ref_met.values()),
        "joint_experimental_success": all(inside.values()) and all(ref_met.values()),
    }


def run_case(case, foods, max_time_seconds=5):
    pool, favorites, omissions = common_pool(foods, case)
    pool_ids = [f["food_id"] for f in pool]
    pool_hash = _fingerprint(pool_ids)
    by_slot = dict(Counter(f["food_category"] for f in pool))
    records = []
    for method in METHODS:
        start = perf_counter()
        if method == "greedy_daily":
            plan = greedy_daily(case, pool, favorites)
            audit = (evaluate_day(case["profile"], plan, pool, case["preferences"])
                     if plan is not None else None)
            status = "greedy_returned" if plan is not None else "greedy_no_candidate"
            solver_fields = {}
        else:
            mode = "macro_only" if method == "cpsat_macro_only" else "reference_constrained"
            solved = solve_research_day(case["profile"], case["scenario"], case["preferences"],
                                         foods=pool, mode=mode, max_time_seconds=max_time_seconds)
            if solved.get("candidate_count") != len(pool):
                raise AssertionError("CP-SAT candidate pool differs from controlled pool")
            plan, audit, status = solved["plan"], solved["audit"], solved["status"]
            solver_fields = {k: solved.get(k) for k in ("solver_status", "solver_wall_time_s",
                                                       "solver_objective", "solver_best_bound")}
            # Bound measured on that solver's own objective; never compare across
            # greedy and CP-SAT objectives.
            obj, bound = solver_fields["solver_objective"], solver_fields["solver_best_bound"]
            solver_fields["relative_objective_gap_pct"] = (
                100 * abs(obj-bound) / max(1, abs(obj)) if obj is not None and bound is not None else None
            )
        elapsed = perf_counter() - start
        record = {"case_id": case["case_id"], "diet": case["diet"], "fixture": case["fixture"],
                  "preference_case": case["preference_case"], "method": method,
                  "candidate_count": len(pool), "candidate_pool_sha256": pool_hash,
                  "slot_candidates": by_slot, "exclusion_report": omissions,
                  "status": status, "returned_plan": plan is not None,
                  "end_to_end_seconds": elapsed, **solver_fields}
        record["metrics"] = measure(case, plan, pool, audit) if plan is not None else None
        records.append(record)
    return records



def diagnose_sodium_floor(case, pool, max_time_seconds=5, extra_reference_ids=()):
    """Relax the sodium reference for a diagnostic, then minimize sodium.

    Same food/portion/band structure as benchmark. No plan or food IDs returned.
    An OPTIMAL minimum at/above the strict sodium threshold proves the sodium
    reference alone is incompatible with those bands, independently of other refs.
    """
    bands = _bands(case["scenario"])
    registry = load_registry()
    rule = next(r for r in registry["numeric_references"] if r["rule_id"] == "REF_SODIUM")
    if rule["operator"] != "<" or rule["basis"] != "daily_total":
        raise ValueError("Unexpected sodium reference semantics")
    threshold = _exact_int(rule["threshold"], SCALE, "sodium reference")
    model = cp_model.CpModel()
    slots = defaultdict(list)
    duplicates = defaultdict(list)
    quantities = []
    extra_reference_ids = tuple(extra_reference_ids)
    if (len(set(extra_reference_ids)) != len(extra_reference_ids) or
            not set(extra_reference_ids) <= {"REF_ADDED_SUGAR", "REF_SAT_FAT"}):
        raise ValueError("Unsupported diagnostic reference")
    refs = _registry_rules(registry)
    metrics = CORE + ("sodium",) + tuple(ACTIVE_RULES[k][0] for k in extra_reference_ids)
    for i, f in enumerate(pool):
        slot = f["food_category"]
        lo, hi = PORTIONS[slot]
        x = model.new_bool_var(f"select_{i}")
        q = model.new_int_var(0, hi // GRID_G, f"portion_{i}")
        model.add(q >= lo // GRID_G * x)
        model.add(q <= hi // GRID_G * x)
        rates = {k: _exact_int(f[COLUMNS[k]], SCALE * GRID_G // 100, COLUMNS[k])
                 for k in metrics}
        slots[slot].append(x)
        duplicates[food_key(f)].append(x)
        quantities.append((rates, q))
    for slot in MEALS:
        model.add(sum(slots[slot]) == 1)
    for xs in duplicates.values():
        model.add(sum(xs) <= 1)
    # Pool is already conditioned on exact diet-slot pattern.
    sums = {k: sum(r[k] * q for r, q in quantities) for k in metrics}
    for k, (lo, _, hi) in bands.items():
        model.add(sums[k] >= lo)
        model.add(sums[k] <= hi)
    for key in extra_reference_ids:
        _add_reference(model, sums, refs[key], ACTIVE_RULES[key][0])
    model.minimize(sums["sodium"])
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = float(max_time_seconds)
    solver.parameters.max_deterministic_time = min(2.0, float(max_time_seconds) / 10)
    solver.parameters.cp_model_presolve = False
    solver.parameters.symmetry_level = 0
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = SEED
    state = solver.solve(model)
    result = {"case_id": case["case_id"], "solver_status": solver.status_name(state),
              "model": "minimize_estimated_sodium_with_five_bands_and_common_pool",
              "additional_enforced_reference_ids": list(extra_reference_ids),
              "reference_mg": float(rule["threshold"]), "minimum_sodium_mg": None,
              "best_bound_mg": None, "sodium_alone_incompatible_proven": False,
              "sodium_plus_enforced_refs_incompatible_proven": False,
              "solver_wall_time_s": solver.wall_time}
    if state in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        value = solver.value(sums["sodium"])
        result["best_bound_mg"] = solver.best_objective_bound / SCALE
        if state == cp_model.OPTIMAL:
            result["minimum_sodium_mg"] = value / SCALE
            result["sodium_alone_incompatible_proven"] = not extra_reference_ids and value >= threshold
            result["sodium_plus_enforced_refs_incompatible_proven"] = value >= threshold
        else:
            result["best_found_sodium_mg"] = value / SCALE
    return result

def summarize(records):
    """No-plan cases count in denominators; errors/sodium are conditional on returned plans."""
    summaries = {}
    for method in METHODS:
        group = [r for r in records if r["method"] == method]
        returned = [r for r in group if r["returned_plan"]]
        metrics = [r["metrics"] for r in returned]
        times = [r["end_to_end_seconds"] for r in group]
        def avg(values):
            values = list(values)
            return mean(values) if values else None
        summaries[method] = {
            "attempts": len(group), "returned": len(returned),
            "status_counts": dict(Counter(r["status"] for r in group)),
            "all_bands_met": sum(m["all_bands_met"] for m in metrics),
            "all_three_references_met": sum(m["all_three_references_met"] for m in metrics),
            "joint_experimental_success": sum(m["joint_experimental_success"] for m in metrics),
            "references_met_by_id": {k: sum(m["reference_met"][k] for m in metrics) for k in ACTIVE_RULES},
            "mean_absolute_relative_error_pct_returned": avg(
                m["mean_absolute_relative_error_pct"] for m in metrics),
            "mean_absolute_error_returned": {k: avg(m["absolute_errors"][k] for m in metrics) for k in CORE},
            "mean_sodium_mg_returned": avg(m["reference_value"]["REF_SODIUM"] for m in metrics
                                           if m["reference_value"]["REF_SODIUM"] is not None),
            "median_end_to_end_s_all_attempts": median(times) if times else None,
            "max_end_to_end_s_all_attempts": max(times) if times else None,
            "median_end_to_end_s_returned": median(r["end_to_end_seconds"] for r in returned) if returned else None,
            "distinct_returned_menu_signatures": len({m["menu_signature"] for m in metrics}),
        }
    # Paired comparison only where both the daily greedy and a CP-SAT method return.
    paired = {}
    base = {r["case_id"]: r for r in records if r["method"] == "greedy_daily" and r["returned_plan"]}
    for method in METHODS[1:]:
        pairs = [(base[r["case_id"]]["metrics"], r["metrics"]) for r in records
                 if r["method"] == method and r["returned_plan"] and r["case_id"] in base]
        paired[method] = {
            "paired_cases": len(pairs),
            "mean_relative_error_greedy_pct": mean(a["mean_absolute_relative_error_pct"] for a,b in pairs) if pairs else None,
            "mean_relative_error_cpsat_pct": mean(b["mean_absolute_relative_error_pct"] for a,b in pairs) if pairs else None,
            "mean_sodium_greedy_mg": mean(a["reference_value"]["REF_SODIUM"] for a,b in pairs) if pairs else None,
            "mean_sodium_cpsat_mg": mean(b["reference_value"]["REF_SODIUM"] for a,b in pairs) if pairs else None,
            "cpsat_lower_relative_error": sum(b["mean_absolute_relative_error_pct"] < a["mean_absolute_relative_error_pct"] for a,b in pairs),
            "cpsat_lower_sodium": sum(b["reference_value"]["REF_SODIUM"] < a["reference_value"]["REF_SODIUM"] for a,b in pairs),
        }
    return {"methods": summaries, "paired_vs_greedy": paired}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("POSHIKA_cpsat_benchmark.json"))
    parser.add_argument("--time-limit", type=float, default=5)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Output already exists; choose a new filename")
    if not math.isfinite(args.time_limit) or not .05 <= args.time_limit <= 60:
        parser.error("Use a time limit in the supported range 0.05–60 seconds")
    foods = refined()
    cases = make_cases()
    records = []
    diagnostics = []
    ablations = []
    print(f"Synthetic research: {len(foods)} main records; {len(cases)} cases × {len(METHODS)} methods", flush=True)
    for case in cases:
        group = run_case(case, foods, args.time_limit)
        records.extend(group)
        print(case["case_id"], " | ".join(f'{r["method"]}: {r["status"]}' for r in group), flush=True)
        if group[-1]["solver_status"] == "INFEASIBLE":
            pool, _, _ = common_pool(foods, case)
            diagnostic = diagnose_sodium_floor(case, pool, args.time_limit)
            diagnostics.append(diagnostic)
            print("  Sodium floor diagnostic:", diagnostic["solver_status"],
                  diagnostic["minimum_sodium_mg"], flush=True)
            if (diagnostic["solver_status"] == "OPTIMAL"
                    and not diagnostic["sodium_alone_incompatible_proven"]):
                for extra in ("REF_ADDED_SUGAR", "REF_SAT_FAT"):
                    ablation = diagnose_sodium_floor(case, pool, args.time_limit, (extra,))
                    ablations.append(ablation)
                    print("  Retain", extra, ablation["solver_status"],
                          ablation["minimum_sodium_mg"], flush=True)
    dataset_file = ROOT / "POSHIKA_270_Refined.csv"
    outcome = {
        "synthetic_research_only": True, "clinical_compliance": "not_assessed",
        "benchmark_protocol": "one-day common complete-data pool, fixed omnivore pattern, 25 g grid",
        "dataset_sha256": hashlib.sha256(dataset_file.read_bytes()).hexdigest(),
        "ortools_version": ortools.__version__, "python_version": platform.python_version(),
        "platform": platform.platform(), "solver_time_limit_seconds": args.time_limit, "seed": SEED,
        "cases": cases, "records": records, "sodium_floor_diagnostics": diagnostics,
        "additional_reference_diagnostics": ablations,
        "summary": summarize(records),
    }
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(outcome, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")
    print(json.dumps(outcome["summary"], indent=2), flush=True)
    print("Offline research only. No dataset or production meal plan changed.", flush=True)


if __name__ == "__main__":
    main()
