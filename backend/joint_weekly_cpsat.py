"""Joint seven-day CP-SAT feasibility experiment, not a clinical planner.

All days share the same explicitly synthetic test bands. The joint solver
enforces repetition across days instead of locking in earlier daily choices.
A solution is feasible for the mathematical model only.
"""
from collections import Counter, defaultdict
import math

from catalogue import refined
from meal_planner import DAYS, MEALS, PORTIONS, food_key, validate_plan
from personalized_constraint_engine import ROOT, evaluate_day, load_registry, resolve_profile
from weekly_cpsat_optimizer import MAX_REPETITIONS, MODES, REFERENCE_IDS, _diet


def solve_joint_week(profile, scenario, preferences, *, foods=None,
                     mode="reference_constrained", max_time_seconds=30,
                     root=ROOT, condition_experiment=None, condition_experiments=None,
                     evidence_condition=None, meal_carb_experiment=None):
    if evidence_condition not in (None, "diabetes"):
        raise ValueError("Unsupported evidence condition for this research solver")
    if mode not in MODES:
        raise ValueError("Unknown experimental mode")
    if not isinstance(scenario, dict) or scenario.get("synthetic") is not True:
        raise ValueError("Only explicitly synthetic research scenarios are supported")
    if (isinstance(max_time_seconds, bool) or not isinstance(max_time_seconds, (int, float))
            or not math.isfinite(max_time_seconds) or not .05 <= max_time_seconds <= 120):
        raise ValueError("Use a total solver limit of 0.05–120 seconds")
    registry = load_registry(root)
    scope = resolve_profile(profile, preferences, registry)
    result = {
        "algorithm": "Joint seven-day CP-SAT feasibility model",
        "experiment_mode": mode, "synthetic_research_only": True,
        "production_enabled": False, "clinical_compliance": "not_assessed",
        "status": "profile_review_required", "scope": scope,
        "solver_status": None, "solver_wall_time_s": None, "plan": None,
        "summary": None, "candidate_count": None,
        "joint_weekly_optimality": "not_assessed",
        "joint_weekly_infeasibility": "not_assessed",
        "notes": ["Offline synthetic experiment; not a diet recommendation.",
                  "This is feasibility only: it has no clinical or target-deviation objective.",
                  "UNKNOWN is not proof of infeasibility. No constraints are silently relaxed."],
    }
    if scope["scope_status"] != "research_comparison_only":
        return result

    # Condition labels select a test metric group, not a patient's diagnosis.
    # The existing clinical profile guard above remains mandatory.
    experiment = None
    if condition_experiment is not None and condition_experiments is not None:
        raise ValueError("Use either single or multiple condition experiments")
    if condition_experiments is not None:
        from condition_weekly_research import ConditionExperiment
        from condition_conflict_engine import (
            CombinedExperiment, ConditionConflictRequest, intersect_groups,
        )
        if not isinstance(condition_experiments, list) or not 2 <= len(condition_experiments) <= 3:
            raise ValueError("Supply two or three distinct synthetic condition experiments")
        groups = [ConditionExperiment.model_validate(g) for g in condition_experiments]
        validated = ConditionConflictRequest.model_validate({
            "target_origin": "synthetic_research",
            "groups": [{"condition": g.condition, "targets": g.targets} for g in groups],
        })
        report, merged = intersect_groups(validated.groups, validated.target_origin)
        result["condition_conflict_review"] = report
        if report["status"] != "no_direct_interval_conflict":
            result["status"] = report["status"]
            return result
        experiment = CombinedExperiment(merged)
    if condition_experiment is not None:
        from condition_weekly_research import ConditionExperiment
        from condition_review import BLOCKED
        experiment = ConditionExperiment.model_validate(condition_experiment)
        result["condition_experiment"] = {
            "condition_label": experiment.condition,
            "target_origin": "synthetic_research",
            "clinical_targets_verified": False,
            "bounds": [b.model_dump(mode="json") for b in experiment.targets],
        }
        blocked = sorted({b.nutrient for b in experiment.targets} & BLOCKED)
        if blocked:
            result["status"] = "condition_nutrient_data_blocked"
            result["blocked_nutrients"] = blocked
            return result

    evidence_rule = None
    if evidence_condition == "diabetes":
        from diabetes_reference import (
            SOURCE_ID, diabetes_rule, enforce_diabetes_fibre, audit_diabetes_selection,
        )
        evidence_rule = diabetes_rule(registry)
        result["evidence_condition"] = "diabetes"
        result["evidence_reference_ids"] = [evidence_rule["rule_id"]]

    meal_experiment = None
    if meal_carb_experiment is not None:
        if evidence_condition != "diabetes":
            raise ValueError("Enable the diabetes evidence experiment for meal carbohydrate bounds")
        from diabetes_carb_sugar import (SyntheticMealCarbExperiment, enforce_meal_carbs,
                                         compare_meal_carbs)
        meal_experiment = SyntheticMealCarbExperiment.model_validate(meal_carb_experiment)
        result["meal_carb_experiment"] = meal_experiment.model_dump(mode="json")

    # Import OR-Tools only for the offline experiment.
    from ortools.sat.python import cp_model
    from food_preferences import Preferences
    from cpsat_meal_optimizer import (CORE, GRID_G, SCALE, ACTIVE_RULES, _bands,
                                      _registry_rules, _candidates, _add_reference)
    diet = _diet(profile)
    bands = _bands(scenario)
    refs = _registry_rules(registry)
    reference_mode = mode == "reference_constrained"
    prefs = Preferences.model_validate(preferences)
    source = list(refined(root) if foods is None else foods)
    candidates, _, exclusions = _candidates(source, diet, prefs, mode)
    extra_metrics = []
    if experiment is not None:
        from condition_weekly_research import extend_candidates, add_bounds, audit_selection
        from cpsat_meal_optimizer import _exact_int
        candidates, missing, extra_metrics = extend_candidates(
            candidates, experiment, _exact_int, SCALE, GRID_G)
        exclusions["missing_condition_fields"] = missing
    result.update(candidate_count=len(candidates), exclusion_report=exclusions,
                  enforced_reference_ids=(list(refs) if reference_mode else []) +
                  ([evidence_rule["rule_id"]] if evidence_rule else []))
    by_slot = {slot: [(i, row, rates) for i, (row, rates) in enumerate(candidates)
                      if row["food_category"] == slot] for slot in MEALS}
    result["candidates_per_slot"] = {slot: len(items) for slot, items in by_slot.items()}
    if not all(by_slot.values()):
        result["status"] = "no_eligible_food_for_slot"
        return result

    model = cp_model.CpModel()
    all_day_vars, all_totals = [], []
    weekly_equiv = defaultdict(list)
    breakfasts = []
    metrics = list(CORE) + ([v[0] for v in ACTIVE_RULES.values()] if reference_mode else [])
    metrics += extra_metrics
    for day_index in range(len(DAYS)):
        vars_ = []
        slot_vars = defaultdict(list)
        daily_equiv = defaultdict(list)
        veg = []
        for i, (food, rates) in enumerate(candidates):
            slot = food["food_category"]
            low, high = PORTIONS[slot]
            if low % GRID_G or high % GRID_G:
                raise ValueError("Unsupported portion grid")
            x = model.new_bool_var(f"x_{day_index}_{i}")
            q = model.new_int_var(0, high // GRID_G, f"q_{day_index}_{i}")
            model.add(q >= (low // GRID_G) * x)
            model.add(q <= (high // GRID_G) * x)
            vars_.append((food, rates, x, q))
            slot_vars[slot].append(x)
            key = food_key(food)
            daily_equiv[key].append(x)
            weekly_equiv[key].append(x)
            if food["diet_type"] == "veg":
                veg.append(x)
        for slot in MEALS:
            model.add(sum(slot_vars[slot]) == 1)
        for xs in daily_equiv.values():
            model.add(sum(xs) <= 1)
        if diet == "omnivore":
            model.add(sum(veg) == 2)

        totals = {}
        for key in metrics:
            upper = sum(max(rates[key] * (PORTIONS[slot][1] // GRID_G)
                            for _, _, rates in by_slot[slot]) for slot in MEALS)
            total = model.new_int_var(0, upper, f"total_{day_index}_{key}")
            model.add(total == sum(rates[key] * q for _, rates, _, q in vars_))
            totals[key] = total
            if key in bands:
                lo, _, hi = bands[key]
                model.add(total >= lo)
                model.add(total <= hi)
        if reference_mode:
            for key, rule in refs.items():
                _add_reference(model, totals, rule, ACTIVE_RULES[key][0])

        if experiment is not None:
            add_bounds(model, totals, experiment, SCALE)
        if evidence_rule is not None:
            enforce_diabetes_fibre(model, totals, evidence_rule)
        if meal_experiment is not None:
            enforce_meal_carbs(model, vars_, meal_experiment, SCALE)

        # Days have identical hard constraints; ordering breakfast IDs removes
        # some day permutation symmetry without removing any feasible week.
        breakfasts.append(sum((i + 1) * x for i, (food, _, x, _) in enumerate(vars_)
                              if food["food_category"] == "breakfast"))
        all_day_vars.append(vars_)
        all_totals.append(totals)

    for xs in weekly_equiv.values():
        model.add(sum(xs) <= MAX_REPETITIONS)
    for earlier, later in zip(breakfasts, breakfasts[1:]):
        model.add(earlier <= later)

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = float(max_time_seconds)
    solver.parameters.max_deterministic_time = min(15.0, float(max_time_seconds) / 2)
    solver.parameters.cp_model_presolve = False
    solver.parameters.symmetry_level = 0
    solver.parameters.num_search_workers = 4
    solver.parameters.random_seed = 42
    status = solver.solve(model)
    result["solver_status"] = solver.status_name(status)
    result["solver_wall_time_s"] = solver.wall_time
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        result["status"] = {
            cp_model.INFEASIBLE: "joint_model_infeasible",
            cp_model.UNKNOWN: "unknown_no_week",
            cp_model.MODEL_INVALID: "model_invalid",
        }.get(status, "solver_no_week")
        if status == cp_model.INFEASIBLE:
            result["joint_weekly_infeasibility"] = "proved_for_this_synthetic_model"
        return result

    days = []
    source_by_id = {food["food_id"]: food for food in source}
    weekly_counts = Counter()
    for day, vars_, totals in zip(DAYS, all_day_vars, all_totals):
        selected = []
        recomputed = dict.fromkeys(metrics, 0)
        for food, rates, x, q in vars_:
            if solver.value(x):
                grams = GRID_G * solver.value(q)
                slot = food["food_category"]
                lo, hi = PORTIONS[slot]
                if not lo <= grams <= hi or grams % GRID_G:
                    raise AssertionError("Joint solution violated portion range")
                selected.append({"food_id": food["food_id"], "food_item": food["food_item"],
                                 "diet_type": food["diet_type"], "meal": slot, "portion_g": grams})
                for key in metrics:
                    recomputed[key] += rates[key] * (grams // GRID_G)
        selected.sort(key=lambda m: MEALS.index(m["meal"]))
        if len(selected) != 4 or {m["meal"] for m in selected} != set(MEALS):
            raise AssertionError("Joint solution violated meal slots")
        if diet != "omnivore" and any(m["diet_type"] != diet for m in selected):
            raise AssertionError("Joint solution violated diet")
        for key in metrics:
            if recomputed[key] != solver.value(totals[key]):
                raise AssertionError("Recomputed quantity differs from model")
        for key, (lo, _, hi) in bands.items():
            if not lo <= recomputed[key] <= hi:
                raise AssertionError("Recomputed nutrient violated synthetic band")
        entry = {"day": day, "meals": selected,
                 "macro_totals": {k: recomputed[k] / SCALE for k in CORE}}
        audit = evaluate_day(profile, entry, source, preferences, root=root)
        if audit["plan_status"] != "research_only_not_validated":
            raise AssertionError("Independent evaluator rejected returned day")
        if reference_mode:
            statuses = {x["rule_id"]: x["status"] for x in audit["checks"]}
            if any(statuses.get(k) != "within_reference_estimate" for k in REFERENCE_IDS):
                raise AssertionError("Independent evaluator rejected reference comparison")
        entry["audit"] = audit
        if experiment is not None:
            comparison = audit_selection(selected, source_by_id, experiment)
            if comparison["comparison_status"] != "within_all_supplied_bounds_estimate":
                raise AssertionError("Independent evaluator rejected synthetic condition bounds")
            entry["condition_target_comparison"] = comparison
        if evidence_rule is not None:
            comparison = audit_diabetes_selection(
                selected, source_by_id, evidence_rule, registry["sources"][SOURCE_ID])
            if comparison["status"] != "within_reference_estimate":
                raise AssertionError("Independent evaluator rejected the evidence density comparison")
            entry["evidence_comparisons"] = [comparison]
        if meal_experiment is not None:
            comparison = compare_meal_carbs(selected, source_by_id, meal_experiment.targets,
                                             "synthetic_research")
            if comparison["comparison_status"] != "within_all_supplied_bounds_estimate":
                raise AssertionError("Independent evaluator rejected synthetic meal carbohydrate bounds")
            entry["meal_carbohydrate_comparison"] = comparison
        weekly_counts.update(food_key(m) for m in selected)
        days.append(entry)
    if max(weekly_counts.values()) > MAX_REPETITIONS:
        raise AssertionError("Joint solution violated weekly repetitions")
    result["summary"] = validate_plan(days, diet)
    result["status"] = "feasible_joint_research_week"
    result["joint_weekly_infeasibility"] = "disproved_for_this_synthetic_model"
    result["plan"] = {"diet_type": diet, "days": days}
    return result
