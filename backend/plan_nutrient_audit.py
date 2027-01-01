"""Independent catalogue-based, nonclinical nutrient accounting for live plans."""
import math
from general_portions import resolve
from daily_limits import targets as daily_limits
from nutrition_constraints import audit_day

CORE = ("calories", "protein", "carbs", "fats", "fibre")
EXTRA = ("total_sugars_g", "added_sugars_g", "free_sugars_g",
         "sodium_mg", "saturated_fat_g", "trans_fat_g")

import os

AUDIT_VERSION = (
    5
    if os.getenv("POSHIKA_HALF_SALT") == "1"
    else 4
)

def quantity(value, name):
    if isinstance(value, bool):
        raise ValueError(f"Invalid {name}")
    try:
        value = float(value)
    except (ValueError, TypeError):
        raise ValueError(f"Invalid {name}") from None
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"Invalid {name}")
    return value


def audit_week(days, foods, target_calories, target_protein=None):
    """Recompute each day; missing optional nutrients never become zero.

    Core values must match the saved per-meal display values. Differences
    indicate stale or inconsistent data and require regeneration.
    Target deviations are engineering observations, not adequacy decisions.
    """
    index = {f["food_id"]: f for f in foods}
    if len(index) != len(foods):
        raise ValueError("Duplicate catalogue ID")
    if len(days) != 7 or len({d["day"] for d in days}) != 7:
        raise ValueError("Expected seven distinct planned days")
    report = []
    advisory_warnings = []
    for day in days:
        entries = day["meals"]
        if len(entries) != 4 or {m["meal"] for m in entries} != {
            "breakfast", "lunch", "snacks", "dinner"
        }:
            raise ValueError("Expected four distinct meal slots")
        known = {key: [] for key in CORE + EXTRA}
        missing = {key: set() for key in CORE + EXTRA}
        for meal in entries:
            food_id = meal["food_id"]
            food = index.get(food_id)
            if food is None:
                raise ValueError("Food data changed. Regenerate the entire week.")
            food = resolve(food, meal)
            if food["food_category"] != meal["meal"] or food["diet_type"] != meal["diet_type"]:
                raise ValueError("Food category data changed. Regenerate the entire week.")
            grams = quantity(meal["portion_g"], "portion")
            if grams <= 0:
                raise ValueError("Portion must be positive")
            for key in CORE + EXTRA:
                raw = food.get(key + "_per_100g")
                # These two fields have no approved source coverage in V2.
                if key in ("free_sugars_g", "trans_fat_g") or raw is None or raw == "":
                    if key in CORE:
                        raise ValueError("Missing essential catalogue nutrient")
                    missing[key].add(food_id)
                    continue
                contribution = quantity(raw, key) * (grams / 100)
                if not math.isfinite(contribution):
                    raise ValueError("Invalid nutrient contribution")
                if key in CORE and not math.isclose(
                    round(contribution, 1), quantity(meal["nutrition"].get(key), key),
                    rel_tol=0, abs_tol=1e-8
                ):
                    raise ValueError("Meal nutrient data changed. Regenerate the entire week.")
                known[key].append(contribution)
        for key in CORE:
            displayed_sum = round(sum(float(m["nutrition"][key]) for m in entries), 1)
            if not math.isclose(displayed_sum, quantity(day["totals"].get(key), key),
                                rel_tol=0, abs_tol=1e-8):
                raise ValueError("Daily nutrient totals changed. Regenerate the entire week.")
        estimates = {}
        for key in CORE + EXTRA:
            complete = not missing[key]
            subtotal = math.fsum(known[key]) if known[key] else None
            estimates[key] = {
                "estimated_total": round(subtotal, 4) if complete and subtotal is not None else None,
                "known_subtotal": round(subtotal, 4) if subtotal is not None else None,
                "complete": complete,
                "missing_food_ids": sorted(missing[key]),
            }
        deviations = {}
        for key, target in (("calories", target_calories), ("protein", target_protein)):
            if target is None:
                continue
            target = quantity(target, "target")
            if target <= 0:
                raise ValueError("Target must be positive")
            # Use source-rate totals; rounded legacy display totals stay intact.
            observed = math.fsum(known[key])
            deviations[key] = {
                "target": target,
                "observed": round(observed, 4),
                "signed_difference": round(observed - target, 4),
                "absolute_relative_error_percent": round(abs(observed - target) / target * 100, 4),
            }
        # V1 is explicitly advisory; V2 remains restricted to offline research.
        # Do not infer clinical targets or use the disabled research constraints.
        advisory = audit_day(day, "healthy", foods)
        for check in advisory["checks"]:
            if check["status"] in {"review_possible_exceedance", "at_or_above_reference"}:
                advisory_warnings.append({"day": day["day"],
                                          "rule_id": check["rule_id"],
                                          "metric": check["metric"],
                                          "status": check["status"],
                                          "source_url": check["source_url"]})
        report.append({"day": day["day"], "estimated_nutrients": estimates,
                       "target_deviations": deviations,
                       "population_reference_review": advisory})
    return {"audit_version": AUDIT_VERSION,
            "daily_limits": daily_limits(target_calories),
            "clinical_compliance": "not_assessed",
            "constraint_compliance": "not_assessed",
            "status": "estimated_nutrient_accounting",
            "days": report,
            "population_reference_summary": {
                "warning_count": len(advisory_warnings),
                "warnings": advisory_warnings,
                "free_sugar_compliance": "not_evaluable",
                "scope": "general_population_advisory_only",
            },
            "notes": ["Missing values are not zero.",
                      "Deviations compare existing software targets, not clinical adequacy.",
                      "Catalogue rates are estimates, not measured intake.",
                      "Population reference warnings are not medical advice or clinical clearance."]}
