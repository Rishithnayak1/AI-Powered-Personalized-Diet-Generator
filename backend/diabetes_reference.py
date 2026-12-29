"""ADA 2026 recommendation 5.24: an evidence-referenced fibre density comparison.

The catalogue contains estimated total dietary fibre, not a verified measure
of carbohydrate source quality. The arithmetic is descriptive, not a personal
clinical target. Only an explicitly synthetic solver may enforce this rule.
"""
from decimal import Decimal

from personalized_constraint_engine import decimal_value

RULE_ID = "REF_DIAB_FIBRE"
SOURCE_ID = "ADA_2026"
METRICS = ("fibre", "calories")


def diabetes_rule(registry):
    """Require the reviewed registry entry; do not silently substitute a threshold."""
    matches = [r for r in registry["numeric_references"] if r["rule_id"] == RULE_ID]
    if len(matches) != 1:
        raise ValueError("Missing or duplicate diabetes fibre reference")
    rule = matches[0]
    source = registry["sources"].get(SOURCE_ID, {})
    expected = {
        "condition": "diabetes", "metric": "fibre_density", "operator": ">=",
        "basis": "density_g_per_1000_kcal", "unit": "g/1000 kcal",
        "required_columns": ["fibre_per_100g", "calories_per_100g"],
        "source_id": SOURCE_ID, "status": "clinical_review",
        "mode": "advisory_research_only",
    }
    if (any(rule.get(k) != v for k, v in expected.items()) or
            decimal_value(rule["threshold"], "ADA fibre reference") != Decimal(14) or
            source.get("year") != 2026 or source.get("url") != "https://doi.org/10.2337/dc26-S005"):
        raise ValueError("Diabetes reference changed; review the evidence implementation")
    return rule


def compare_diabetes_fibre(rule, source, exact_totals, missing, *, complete_day):
    """Return an evidence comparison only, never clinical compliance."""
    missing_ids = sorted(set(missing.get("fibre", [])) | set(missing.get("calories", [])))
    out = {
        "rule_id": RULE_ID,
        "source": source,
        "unit": rule["unit"],
        "operator": rule["operator"],
        "reference_threshold": rule["threshold"],
        "observed_density": None,
        "equivalent_fibre_at_observed_energy_g": None,
        "missing_food_ids": missing_ids,
        "status": "complete_day_required",
        "applicability": "individual_clinical_review_required",
        "clinical_compliance": "not_assessed",
        "catalogue_measure": "estimated_total_dietary_fibre",
        "limitations": rule["limitations"],
        "note": "Density alone does not establish carbohydrate source quality or individualized suitability.",
    }
    if not complete_day:
        return out
    fibre, energy = exact_totals.get("fibre"), exact_totals.get("calories")
    if missing_ids or fibre is None or energy is None or energy <= 0:
        out["status"] = "not_evaluable_missing_or_invalid_data"
        return out
    threshold = decimal_value(rule["threshold"], "ADA fibre reference")
    numerator = fibre * 1000
    out["observed_density"] = float(numerator / energy)
    out["equivalent_fibre_at_observed_energy_g"] = float(threshold * energy / 1000)
    out["status"] = ("within_reference_estimate" if numerator >= threshold * energy
                     else "outside_reference_estimate")
    return out


def enforce_diabetes_fibre(model, totals, rule):
    """Linear exact-integer density inequality for the synthetic weekly model."""
    threshold = decimal_value(rule["threshold"], "ADA fibre reference")
    # diabetes_rule() validates the reviewed integer reference before this call.
    if threshold != Decimal(14):
        raise ValueError("Unexpected ADA reference")
    model.add(1000 * totals["fibre"] >= int(threshold) * totals["calories"])


def audit_diabetes_selection(selected, source_by_id, rule, source):
    """Recalculate from original catalogue rows rather than solver-scaled totals."""
    totals, missing = {}, {}
    for nutrient in METRICS:
        values, absent = [], []
        for meal in selected:
            food = source_by_id[meal["food_id"]]
            rate = food.get(nutrient + "_per_100g")
            if rate in (None, ""):
                absent.append(meal["food_id"])
                continue
            values.append(decimal_value(rate, nutrient) *
                          decimal_value(meal["portion_g"], "portion") / 100)
        totals[nutrient] = sum(values, Decimal(0)) if values else None
        missing[nutrient] = absent
    complete = {m["meal"] for m in selected} == {"breakfast", "lunch", "snacks", "dinner"}
    return compare_diabetes_fibre(rule, source, totals, missing, complete_day=complete)
