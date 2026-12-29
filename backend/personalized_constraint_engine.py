"""Offline reference evaluator for POSHIKA. Never generates or prescribes a diet.

The registry supplies population benchmarks, not individualized clinical limits.
This module resolves applicability and evaluates an entire supplied research plan.
It has no API, database, food selection, or live meal-generation side effects.
"""
from decimal import Decimal, InvalidOperation
import json
import math
from pathlib import Path
from catalogue import added_sugar_reference_rate

ROOT = Path(__file__).resolve().parents[1] / "datasets"
REGISTRY = "personalized_constraints_v2.json"
SLOTS = {"breakfast", "lunch", "snacks", "dinner"}
CONDITION_ALIASES = {
    "healthy": "healthy", "diabetes": "diabetes", "diabetic": "diabetes",
    "pcos": "pcos", "pcod": "pcos", "pcos/pcod": "pcos", "pcod/pcos": "pcos",
    "thyroid": "thyroid",
}
CONTEXT_FLAGS = (
    "pregnant_or_lactating", "medical_nutrition_needs",
    "eating_disorder_risk", "special_activity_context",
)
BASES = {
    "daily_total", "energy_fraction_4kcal_per_g",
    "energy_fraction_9kcal_per_g", "density_g_per_1000_kcal",
}
STATUSES = {
    "estimate_ready", "partial_data", "proxy_only", "conditional_review",
    "clinical_review", "data_blocked",
}
ENERGY = "calories_per_100g"


def decimal_value(value, label):
    if isinstance(value, bool):
        raise ValueError(f"Invalid {label}")
    try:
        d = Decimal(str(value))
        finite = d.is_finite() and math.isfinite(float(d))
    except (InvalidOperation, ValueError, TypeError, OverflowError):
        raise ValueError(f"Invalid {label}") from None
    if not finite or d < 0:
        raise ValueError(f"Invalid {label}")
    return d


def as_number(value):
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("Calculated value outside supported numeric range")
    return result


def load_registry(root=ROOT):
    with (Path(root) / REGISTRY).open(encoding="utf-8") as stream:
        r = json.load(stream)
    if (r.get("schema_version") != 2 or r.get("production_enabled") is not False
            or r.get("status") != "offline_research_only"):
        raise ValueError("Expected disabled version 2 research registry")
    if r["scope"]["research_comparison_age_range"] != [19, 60]:
        raise ValueError("Unsupported research age scope")
    rules = r["numeric_references"]
    reviews = r["context_reviews"]
    ids = [x["rule_id"] for x in rules + reviews]
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("Empty or duplicate rule IDs")
    conditions = set(CONDITION_ALIASES.values()) | {"all"}
    for item in rules + reviews:
        if (item["source_id"] not in r["sources"]
                or item["condition"] not in conditions
                or not item["limitations"]):
            raise ValueError("Invalid evidence metadata")
        if not r["sources"][item["source_id"]]["url"].startswith("https://"):
            raise ValueError("Invalid source URL")
    for rule in rules:
        threshold = decimal_value(rule["threshold"], "reference threshold")
        basis = rule["basis"]
        fields = rule["required_columns"]
        if (rule["mode"] != "advisory_research_only"
                or rule["status"] not in STATUSES or basis not in BASES
                or rule["operator"] not in {"<", "<=", ">="}
                or threshold <= 0 or not isinstance(fields, list)
                or not fields or len(set(fields)) != len(fields)):
            raise ValueError("Invalid numerical reference")
        if basis == "daily_total":
            if len(fields) != 1 or rule["unit"] not in {"g/day", "mg/day"}:
                raise ValueError("Invalid daily total reference")
        else:
            if len(fields) != 2 or fields[0] == ENERGY or fields[1] != ENERGY:
                raise ValueError("Invalid energy denominator")
            if basis.startswith("energy_fraction"):
                if threshold > 1 or rule["unit"] != "fraction":
                    raise ValueError("Invalid energy-fraction reference")
            elif rule["unit"] != "g/1000 kcal":
                raise ValueError("Invalid density reference")
    return r


def _alias(profile, *keys):
    values = [profile[k] for k in keys if profile.get(k) is not None]
    if not values:
        return None
    normalized = [str(v).strip().lower().replace("-", "_").replace(" ", "_") for v in values]
    if len(set(normalized)) != 1:
        raise ValueError(f"Conflicting profile fields: {keys}")
    return normalized[0]


def resolve_profile(profile, preferences, registry):
    """Select scope and applicable rules without estimating energy or clinical limits.

    preferences is the separate explicit preference object, not a guessed default.
    research_context flags must be answered explicitly for offline comparisons.
    """
    if not isinstance(profile, dict):
        raise ValueError("Expected a profile object")
    age = decimal_value(profile.get("age"), "age")
    if age != age.to_integral_value():
        raise ValueError("Age must be a whole number")
    condition = _alias(profile, "condition", "healthCondition")
    if condition is not None and condition not in CONDITION_ALIASES:
        raise ValueError("Unknown condition; do not infer healthy")
    condition = CONDITION_ALIASES.get(condition)
    low, high = registry["scope"]["research_comparison_age_range"]
    reasons = []
    if not low <= age <= high:
        reasons.append("age_outside_research_scope")
    if condition is None:
        reasons.append("condition_not_stated")
    elif condition != "healthy":
        reasons.append("condition_requires_clinical_context")
    context = profile.get("research_context")
    if not isinstance(context, dict):
        context = {}
    for field in CONTEXT_FLAGS:
        value = context.get(field)
        if value is True:
            reasons.append(f"{field}_requires_review")
        elif value is not False:
            reasons.append(f"{field}_not_assessed")
    if not isinstance(preferences, dict) or not isinstance(preferences.get("allergies"), list):
        reasons.append("allergy_status_not_assessed")
    else:
        allergies = preferences["allergies"]
        if any(not isinstance(x, str) or not x.strip() for x in allergies):
            raise ValueError("Invalid allergy entries")
        if allergies:
            reasons.append("allergen_safety_requires_review")
    # Existing activity and goal factors are not reapplied by this evaluator.
    activity = _alias(profile, "activity_level", "activityLevel")
    goal = _alias(profile, "goal", "fitnessGoal")
    return {
        "condition": condition,
        "scope_status": "review_required" if reasons else "research_comparison_only",
        "review_reasons": reasons,
        "activity_level": activity,
        "goal": goal,
        "energy_calculation_status": "existing_target_estimator_requires_reconciliation",
        "preference_status": "separate_food_eligibility_and_allergy_filter_required",
        "clinical_clearance": False,
    }


def _applies(rule, scope):
    return rule["condition"] in {"all", scope["condition"]}


def _source(registry, item):
    r = registry["sources"][item["source_id"]]
    return {k: r[k] for k in ("title", "organization", "year", "url", "reference_location")}


def _reference(registry, rule):
    return {
        "rule_id": rule["rule_id"],
        "condition": rule["condition"],
        "metric": rule["metric"],
        "operator": rule["operator"],
        "threshold": rule["threshold"],
        "unit": rule["unit"],
        "reference_type": rule["status"],
        "source": _source(registry, rule),
        "limitations": rule["limitations"],
        "observed": None,
        "reference_grams_at_planned_energy": None,
        "missing_food_ids": [],
        "status": "not_evaluated",
    }


def _validated_meals(day, foods):
    if not isinstance(day, dict) or not isinstance(day.get("meals"), list):
        raise ValueError("Expected a planned day with a meals list")
    lookup = {}
    for food in foods:
        key = food.get("food_id")
        if not isinstance(key, str) or not key or key in lookup:
            raise ValueError("Missing or duplicate catalogue food ID")
        lookup[key] = food
    prepared = []
    seen = set()
    for meal in day["meals"]:
        key = meal.get("food_id")
        slot = meal.get("meal")
        grams = decimal_value(meal.get("portion_g"), "portion weight")
        if not isinstance(key, str) or not key or slot not in SLOTS or grams <= 0:
            raise ValueError("Invalid meal slot, food ID, or portion")
        if (slot, key) in seen:
            raise ValueError("Duplicate food in same meal slot; combine portions explicitly")
        seen.add((slot, key))
        food = lookup.get(key)
        if (food is not None and not key.startswith("PLAIN")
                and food.get("food_category") not in (None, slot)):
            raise ValueError("Food category and meal slot mismatch")
        if key.startswith("PLAIN") and food is not None:
            if food.get("auto_use") is not False:
                raise ValueError("Pilot food must remain disabled for automatic use")
            eligible = food.get("eligible_meals")
            if not isinstance(eligible, str) or slot not in eligible.split("|"):
                raise ValueError("Pilot meal eligibility mismatch")
        prepared.append((slot, key, grams, food))
    return prepared


def _totals(meals, columns, registry):
    total = {key: Decimal(0) for key in columns}
    missing = {key: set() for key in columns}
    pilot_cov = registry["data_snapshot"]["supplementary_foods_pilot.csv"]["nonblank_values"]
    main_cov = registry["data_snapshot"]["POSHIKA_270_Refined.csv"]["nonblank_values"]
    # Zero coverage in the audited catalogue overrides unverified enriched values
    # supplied by a prior experimental transformation.
    for _, key, grams, food in meals:
        for field in columns:
            value = None if food is None else food.get(field)
            if food is not None and field == "added_sugars_g_per_100g":
                value = added_sugar_reference_rate(food)
            coverage = pilot_cov if key.startswith("PLAIN") else main_cov
            if not coverage.get(field, 0):
                value = None
            if value is None or value == "":
                missing[field].add(key)
                continue
            total[field] += grams * decimal_value(value, field) / 100
    return total, missing


def _compares(numerator, denominator, operator, threshold):
    # Cross-multiply instead of comparing a rounded display ratio.
    rhs = threshold * denominator
    return numerator < rhs if operator == "<" else (
        numerator <= rhs if operator == "<=" else numerator >= rhs)


def _finalize(result):
    result["comparison_summary"] = {
        "outside_reference_ids": [c["rule_id"] for c in result["checks"]
                                  if c["status"] in {"outside_reference_estimate",
                                                     "known_subtotal_outside_upper_reference"}],
        "unevaluated_ids": [c["rule_id"] for c in result["checks"]
                           if c["observed"] is None],
        "review_only_ids": [c["rule_id"] for c in result["checks"]
                            if c["reference_type"] in {"conditional_review", "proxy_only",
                                                       "clinical_review"}],
    }
    return result


def evaluate_day(profile, day, foods, preferences=None, root=ROOT):
    """Evaluate an already selected complete four-slot day, using catalogue rates.

    Numeric comparisons are permitted only for eligible offline research
    scenarios. Incomplete, blocked, conditional and proxy states are explicit.
    Output is never a plan, dietary prescription or compliance certification.
    """
    registry = load_registry(root)
    scope = resolve_profile(profile, preferences, registry)
    rules = [r for r in registry["numeric_references"] if _applies(r, scope)]
    checks = [_reference(registry, r) for r in rules]
    context_reviews = [
        dict(rule_id=r["rule_id"], action=r["action"], evidence=r["evidence"],
             source=_source(registry, r), required_context=list(r["required_context"]),
             limitations=r["limitations"])
        for r in registry["context_reviews"] if _applies(r, scope)
    ]
    result = {
        "scope": scope, "registry_version": 2, "advisory_only": True,
        "production_enabled": False, "clinical_compliance": "not_assessed",
        "plan_status": "research_only_not_validated", "plan_energy_kcal": None,
        "checks": checks, "context_reviews": context_reviews,
        "unknown_food_ids": [], "explicit_pilot_food_ids": [],
        "missing_meal_slots": [], "known_nutrient_totals": {},
        "notes": [
            "Observed values use estimated catalogue rates and planned portions, not actual intake.",
            "Energy-dependent comparisons use actual plan energy; no new personal energy target is calculated.",
            "Food selection, allergy verification, energy adequacy and clinical suitability are outside this evaluator.",
        ],
    }
    if scope["scope_status"] == "review_required":
        for c in checks:
            c["status"] = "profile_review_required"
        result["plan_status"] = "profile_review_required"
        return _finalize(result)
    meals = _validated_meals(day, foods)
    result["missing_meal_slots"] = sorted(SLOTS - {m[0] for m in meals})
    result["unknown_food_ids"] = sorted({key for _, key, _, food in meals if food is None})
    result["explicit_pilot_food_ids"] = sorted({key for _, key, _, _ in meals if key.startswith("PLAIN")})
    if result["explicit_pilot_food_ids"]:
        result["notes"].append("Explicit pilot insertion is hypothetical only; unpublished pilot nutrient fields remain missing.")
    if result["missing_meal_slots"]:
        for c in checks:
            c["status"] = "incomplete_day_not_evaluable"
        result["plan_status"] = "incomplete_day_not_evaluable"
        return _finalize(result)

    columns = {col for r in rules for col in r["required_columns"]} | {ENERGY}
    totals, missing = _totals(meals, columns, registry)
    proxy_ids = sorted({key for _, key, _, food in meals if food and food.get("added_sugar_proxy")})
    if proxy_ids:
        result["notes"].append("For official generic-food added-sugar proxies, the offline reference comparison uses estimated whole-dish total sugar as a conservative model bound, not an intake estimate.")
    energy = totals[ENERGY]
    energy_ok = not missing[ENERGY] and energy > 0
    all_ids = {key for _, key, _, _ in meals}
    result["known_nutrient_totals"] = {
        field.removesuffix("_per_100g"): {
            "known_subtotal": as_number(totals[field]) if all_ids - missing[field] else None,
            "complete": not missing[field],
            "missing_food_ids": sorted(missing[field]),
        } for field in sorted(columns)
    }
    result["plan_energy_kcal"] = as_number(energy) if energy_ok else None
    if not energy_ok:
        result["plan_status"] = "plan_energy_not_evaluable"

    for rule, check in zip(rules, checks):
        if rule["rule_id"] == "REF_ADDED_SUGAR":
            check["proxy_food_ids"] = proxy_ids
            check["comparison_basis"] = "estimated_total_sugar_bound_for_proxy_rows" if proxy_ids else "catalogue_added_sugar_estimate"
        fields = rule["required_columns"]
        metric_field = fields[0]
        missed = set().union(*(missing[x] for x in fields))
        check["missing_food_ids"] = sorted(missed)
        threshold = decimal_value(rule["threshold"], "threshold")
        basis = rule["basis"]

        if rule["status"] == "data_blocked":
            check["status"] = "registry_data_blocked"
            continue
        if rule["status"] == "clinical_review":
            check["status"] = "clinical_review_required"
            continue
        if not energy_ok:
            check["status"] = "plan_energy_not_evaluable"
            continue

        if basis == "daily_total":
            numerator, denominator = totals[metric_field], Decimal(1)
        elif basis.startswith("energy_fraction"):
            kcal_per_g = Decimal(4 if basis == "energy_fraction_4kcal_per_g" else 9)
            numerator, denominator = totals[metric_field] * kcal_per_g, energy
            check["reference_grams_at_planned_energy"] = as_number(threshold * energy / kcal_per_g)
        else:
            numerator, denominator = totals[metric_field] * 1000, energy
            check["reference_grams_at_planned_energy"] = as_number(threshold * energy / 1000)

        meets = _compares(numerator, denominator, rule["operator"], threshold)
        if missed:
            # Numerator is a known nonnegative subtotal. An exceeded upper
            # reference can be signaled, but missing data never proves compliance.
            check["known_subtotal_observed"] = (as_number(numerator / denominator)
                                               if all_ids - missing[metric_field] else None)
            check["status"] = (
                "known_subtotal_outside_upper_reference"
                if rule["operator"] in {"<", "<="} and not meets
                else "not_evaluable_missing_data"
            )
            continue
        check["observed"] = as_number(numerator / denominator)
        if rule["status"] == "proxy_only":
            check["status"] = "proxy_at_reference_estimate" if meets else "proxy_outside_reference_estimate"
        elif rule["status"] == "conditional_review":
            check["status"] = "conditional_at_reference_estimate" if meets else "conditional_outside_reference_estimate"
        else:
            check["status"] = "within_reference_estimate" if meets else "outside_reference_estimate"
    return _finalize(result)
