"""Offline synthetic one-day CP-SAT experiment; never a diet prescription.

Inputs are explicitly synthetic target bands, not computed patient requirements.
No linkage to API, database, user sessions, current planner, or saved plans.
"""
from collections import defaultdict
from decimal import Decimal
from fractions import Fraction
import math

from ortools.sat.python import cp_model

from catalogue import refined, added_sugar_reference_rate
from food_preferences import Preferences, select_foods
from meal_planner import MEALS, PORTIONS, MEAL_SHARES, food_key
from personalized_constraint_engine import (
    ROOT, decimal_value, evaluate_day, load_registry, resolve_profile,
)

GRID_G = 25
# Each published main-food rate has at most four decimal places per 100 g.
# 25 g/100 g * 40,000 = 10,000: exact integer coefficients on this grid.
SCALE = 40_000
NORMALIZER = 100_000
CORE = ("calories", "protein", "carbs", "fats", "fibre")
COLUMNS = {key: key + "_per_100g" for key in CORE}
COLUMNS.update(sodium="sodium_mg_per_100g",
               added_sugar="added_sugars_g_per_100g",
               saturated_fat="saturated_fat_g_per_100g")
ACTIVE_RULES = {
    "REF_SODIUM": ("sodium", "daily_total", "estimate_ready"),
    "REF_ADDED_SUGAR": ("added_sugar", "energy_fraction_4kcal_per_g", "estimate_ready"),
    "REF_SAT_FAT": ("saturated_fat", "energy_fraction_9kcal_per_g", "estimate_ready"),
}
MODES = {"macro_only", "reference_constrained"}
DIET_ALIASES = {"veg": "veg", "vegetarian": "veg", "nonveg": "nonveg",
                "non_veg": "nonveg", "nonvegetarian": "nonveg", "non_vegetarian": "nonveg",
                "omnivore": "omnivore"}
# Computational domain guard only, not a nutrition limit.
MAX_TEST_VALUE = Decimal(100_000)


def _exact_int(value, factor, label):
    n = decimal_value(value, label)
    if n > MAX_TEST_VALUE:
        raise ValueError(f"{label}: outside supported numeric domain")
    d = n * factor
    if d != d.to_integral_value():
        raise ValueError(f"{label}: more precision than the integer model supports")
    return int(d)


def _diet(profile):
    values = []
    for name in ("diet_type", "dietPreference"):
        if profile.get(name) is not None:
            raw = str(profile[name]).strip().lower().replace("-", "_").replace(" ", "_")
            if raw not in DIET_ALIASES:
                raise ValueError("Unknown dietary preference")
            values.append(DIET_ALIASES[raw])
    if not values or len(set(values)) != 1:
        raise ValueError("Specify one unambiguous dietary preference")
    return values[0]


def _bands(scenario):
    if not isinstance(scenario, dict) or scenario.get("synthetic") is not True:
        raise ValueError("Only explicitly synthetic research scenarios are supported")
    bands = scenario.get("bands")
    if not isinstance(bands, dict) or set(bands) != set(CORE):
        raise ValueError("Supply explicit min, target and max for all five test metrics")
    result = {}
    for key, triplet in bands.items():
        if not isinstance(triplet, dict) or set(triplet) != {"min", "target", "max"}:
            raise ValueError(f"Invalid {key} test band")
        lo, mid, hi = (_exact_int(triplet[k], SCALE, key) for k in ("min", "target", "max"))
        if not 0 < lo <= mid <= hi:
            raise ValueError(f"Invalid {key} test band")
        result[key] = (lo, mid, hi)
    return result


def _registry_rules(registry):
    by_id = {r["rule_id"]: r for r in registry["numeric_references"]}
    refs = {}
    for key, (metric, basis, status) in ACTIVE_RULES.items():
        rule = by_id.get(key)
        fields = [COLUMNS[metric]] + ([] if basis == "daily_total" else [COLUMNS["calories"]])
        if (not rule or rule["condition"] != "all" or rule["basis"] != basis
                or rule["status"] != status or rule["required_columns"] != fields
                or rule["operator"] not in {"<", "<="}):
            raise ValueError(f"Unexpected registry rule: {key}; review implementation")
        refs[key] = rule
    return refs


def _candidates(foods, diet, prefs, mode):
    required = CORE + (tuple(v[0] for v in ACTIVE_RULES.values())
                       if mode == "reference_constrained" else ())
    base, seen = [], set()
    excluded_pilot = []
    for food in foods:
        key = food.get("food_id")
        if not isinstance(key, str) or not key or key in seen:
            raise ValueError("Invalid or duplicate food ID")
        seen.add(key)
        if key.startswith("PLAIN") or food.get("food_category") == "supplementary":
            excluded_pilot.append(key)
            continue
        if (food.get("food_category") not in MEALS or food.get("diet_type") not in ("veg", "nonveg")
                or food.get("carb_basis") != "Available carbohydrate estimate"
                or not isinstance(food.get("food_item"), str) or not food["food_item"].strip()):
            raise ValueError("Invalid main-food catalogue row")
        if diet == "omnivore" or food["diet_type"] == diet:
            base.append(food)
    allowed, favorites = select_foods(base, prefs)
    allowed_ids = {f["food_id"] for f in allowed}
    preference_exclusions = sorted(f["food_id"] for f in base if f["food_id"] not in allowed_ids)
    missing_data = {}
    result = []
    for food in sorted(allowed, key=lambda f: f["food_id"]):
        absent = sorted(COLUMNS[k] for k in required if food.get(COLUMNS[k]) in (None, ""))
        if absent:
            missing_data[food["food_id"]] = absent
            continue
        rates = {k: _exact_int(added_sugar_reference_rate(food) if k == "added_sugar" else food[COLUMNS[k]], SCALE * GRID_G // 100, COLUMNS[k])
                 for k in required}
        if rates["calories"] <= 0:
            raise ValueError("Nonpositive energy rate")
        result.append((food, rates))
    return (result, favorites, {"pilot_not_in_pool": sorted(excluded_pilot),
                                "preference_excluded_ids": preference_exclusions,
                                "missing_required_fields": missing_data})


def _add_reference(model, totals, rule, metric):
    threshold = Fraction(Decimal(str(rule["threshold"])))
    if rule["basis"] == "daily_total":
        lhs = threshold.denominator * totals[metric]
        rhs = threshold.numerator * SCALE
    else:
        factor = 4 if rule["basis"] == "energy_fraction_4kcal_per_g" else 9
        lhs = threshold.denominator * factor * totals[metric]
        rhs = threshold.numerator * totals["calories"]
    model.add(lhs <= rhs - (1 if rule["operator"] == "<" else 0))


def _weight(target_scaled):
    # Approximate equal relative-error weights, using integer coefficients.
    return max(1, min(NORMALIZER, round(NORMALIZER * SCALE / target_scaled)))


def _base_result(mode, scope, status):
    return {
        "algorithm": "CP-SAT (Google OR-Tools)", "experiment_mode": mode,
        "synthetic_research_only": True, "production_enabled": False,
        "clinical_compliance": "not_assessed", "status": status,
        "scope": scope, "plan": None, "audit": None, "solver_status": None,
        "solver_objective": None, "solver_best_bound": None, "solver_wall_time_s": None,
        "notes": [
            "Synthetic test model, not a diet recommendation or validated plan.",
            "No recipe change, pilot promotion, missing-as-zero assumption or silent reference relaxation.",
            "The model is one day only; clinical, ingredient cross-contact, and weekly validation remain separate.",
        ],
    }


def solve_research_day(profile, scenario, preferences, *, foods=None,
                       mode="reference_constrained", max_time_seconds=8, root=ROOT):
    """Choose one main food and 25 g-grid portion per slot from a supplied catalogue.

    Macro bands are mandatory artificial test inputs, never derived from profile.
    The stricter mode additionally tests three evaluable population references.
    A failed, unknown or infeasible solve returns no plan; no automatic fallback.
    """
    if mode not in MODES:
        raise ValueError("Unknown experimental mode")
    bands = _bands(scenario)
    if (isinstance(max_time_seconds, bool) or not isinstance(max_time_seconds, (int, float))
            or not math.isfinite(max_time_seconds) or not .05 <= max_time_seconds <= 60):
        raise ValueError("Use a bounded solver time of 0.05–60 seconds")
    registry = load_registry(root)
    scope = resolve_profile(profile, preferences, registry)
    result = _base_result(mode, scope, "profile_review_required")
    if scope["scope_status"] != "research_comparison_only":
        return result
    diet = _diet(profile)
    # An explicitly supplied preferences object is mandatory; the profile gate
    # disallows nonempty allergy sets or unknown allergy status.
    prefs = Preferences.model_validate(preferences)
    refs = _registry_rules(registry)
    source_foods = list(refined(root) if foods is None else foods)
    candidates, favorites, exclusions = _candidates(source_foods, diet, prefs, mode)
    result.update(diet_type=diet, candidate_count=len(candidates),
                  exclusion_report=exclusions,
                  enforced_reference_ids=list(refs) if mode == "reference_constrained" else [],
                  non_enforced_reference_ids=[r["rule_id"] for r in registry["numeric_references"]
                                              if r["condition"] == "all" and
                                              (mode == "macro_only" or r["rule_id"] not in refs)])
    counts = {slot: sum(f["food_category"] == slot for f, _ in candidates) for slot in MEALS}
    result["candidates_per_slot"] = counts
    if not all(counts.values()):
        result["status"] = "no_eligible_food_for_slot"
        return result

    model = cp_model.CpModel()
    vars_ = []
    slots = defaultdict(list)
    equivalent = defaultdict(list)
    veg = []
    metrics = list(CORE) + ([v[0] for v in ACTIVE_RULES.values()] if mode == "reference_constrained" else [])
    for i, (food, rates) in enumerate(candidates):
        slot = food["food_category"]
        lo, hi = PORTIONS[slot]
        if lo % GRID_G or hi % GRID_G:
            raise ValueError("Meal portion ranges do not match grid")
        x = model.new_bool_var(f"choose_{i}")
        q = model.new_int_var(0, hi // GRID_G, f"units_{i}")
        model.add(q >= (lo // GRID_G) * x)
        model.add(q <= (hi // GRID_G) * x)
        vars_.append((food, rates, x, q))
        slots[slot].append(x)
        equivalent[food_key(food)].append(x)
        if food["diet_type"] == "veg":
            veg.append(x)
    for slot in MEALS:
        model.add(sum(slots[slot]) == 1)
    for xs in equivalent.values():
        model.add(sum(xs) <= 1)
    if diet == "omnivore":
        model.add(sum(veg) == 2)

    totals = {}
    objective = []
    for key in metrics:
        expr = sum(rates[key] * q for _, rates, _, q in vars_)
        # One food per slot, so use the sum of that slot's maximum contributions.
        upper = sum(max(rates[key] * (PORTIONS[slot][1] // GRID_G)
                        for food, rates, _, _ in vars_ if food["food_category"] == slot)
                    for slot in MEALS)
        total = model.new_int_var(0, upper, f"total_{key}")
        model.add(total == expr)
        totals[key] = total
        if key in bands:
            lo, target, hi = bands[key]
            model.add(total >= lo)
            model.add(total <= hi)
            deviation = model.new_int_var(0, max(target, upper), f"abs_dev_{key}")
            model.add_abs_equality(deviation, total - target)
            objective.append(_weight(target) * deviation)
    if mode == "reference_constrained":
        for key, rule in refs.items():
            _add_reference(model, totals, rule, ACTIVE_RULES[key][0])

    # Nonclinical engineering objective: approximate the existing meal-energy
    # shares in addition to daily macro/fibre target balance.
    day_target = bands["calories"][1]
    for slot in MEALS:
        target = round(day_target * MEAL_SHARES[slot])
        terms = [(rates["calories"], q) for food, rates, _, q in vars_
                 if food["food_category"] == slot]
        upper = max(rate * PORTIONS[slot][1] // GRID_G for rate, _ in terms)
        dev = model.new_int_var(0, max(upper, target), f"slot_energy_dev_{slot}")
        model.add_abs_equality(dev, sum(rate * q for rate, q in terms) - target)
        objective.append(max(1, _weight(target) // 4) * dev)

    # Small preference bonus; never overrides hard bands or reference constraints.
    bonus = round(.025 * NORMALIZER * SCALE)
    for food, _, x, _ in vars_:
        if food["food_id"] in favorites:
            objective.append(-bonus * x)
    model.minimize(sum(objective))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = float(max_time_seconds)
    # This exact-scaled model triggered prolonged presolve in the isolated
    # environment. Disable presolve/symmetry and bound deterministic search too.
    # These are engineering choices, not guarantees of a hard wall-clock cutoff.
    solver.parameters.cp_model_presolve = False
    solver.parameters.symmetry_level = 0
    solver.parameters.max_deterministic_time = min(2.0, float(max_time_seconds) / 10)
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 42
    status = solver.solve(model)
    result["solver_status"] = solver.status_name(status)
    result["solver_wall_time_s"] = solver.wall_time
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        result["status"] = {
            cp_model.INFEASIBLE: "infeasible",
            cp_model.UNKNOWN: "unknown_no_solution",
            cp_model.MODEL_INVALID: "model_invalid",
        }.get(status, "solver_no_solution")
        return result

    selected = []
    for food, _, x, q in vars_:
        if solver.value(x):
            selected.append({
                "meal": food["food_category"], "food_id": food["food_id"],
                "diet_type": food["diet_type"], "portion_g": GRID_G * solver.value(q),
            })
    selected.sort(key=lambda m: MEALS.index(m["meal"]))
    plan = {"meals": selected}
    audit = evaluate_day(profile, plan, source_foods, preferences, root=root)
    if audit["plan_status"] != "research_only_not_validated":
        raise AssertionError("Independent evaluator rejected synthetic plan")
    by_rule = {x["rule_id"]: x for x in audit["checks"]}
    if mode == "reference_constrained" and any(by_rule[k]["status"] != "within_reference_estimate"
                                               for k in refs):
        raise AssertionError("Independent evaluator rejected enforced reference")
    # Independently recompute the five band totals from the selected catalogue
    # rows and portion grid; do not trust only the CP-SAT total variables.
    chosen = {f["food_id"]: (f, rates) for f, rates in candidates}
    if (len(selected) != len(MEALS) or {m["meal"] for m in selected} != set(MEALS)
            or len({food_key(chosen[m["food_id"]][0]) for m in selected}) != len(MEALS)
            or (diet == "omnivore" and sum(m["diet_type"] == "veg" for m in selected) != 2)
            or (diet != "omnivore" and any(m["diet_type"] != diet for m in selected))):
        raise AssertionError("Model solution violates meal or diet structure")
    recomputed = dict.fromkeys(CORE, 0)
    for meal in selected:
        grams = meal["portion_g"]
        lo, hi = PORTIONS[meal["meal"]]
        if not lo <= grams <= hi or grams % GRID_G:
            raise AssertionError("Model solution violates portion grid")
        for key in CORE:
            recomputed[key] += chosen[meal["food_id"]][1][key] * (grams // GRID_G)
    for k, (lo, _, hi) in bands.items():
        if not lo <= recomputed[k] <= hi or recomputed[k] != solver.value(totals[k]):
            raise AssertionError("Recomputed total violates supplied synthetic band")
    exact_totals = {k: recomputed[k] / SCALE for k in CORE}
    result.update(
        status="optimal_research_solution" if status == cp_model.OPTIMAL else "feasible_research_solution",
        plan=plan, audit=audit, macro_totals=exact_totals,
        solver_objective=solver.objective_value, solver_best_bound=solver.best_objective_bound,
    )
    return result
