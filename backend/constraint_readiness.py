"""Report actual catalogue coverage, not clinical readiness or plan compliance."""
from food_loader import load_foods
from nutrition_assessment import condition_key
from personalized_constraint_engine import load_registry


def constraint_readiness(condition, foods=None):
    key = condition_key(condition)
    foods = load_foods() if foods is None else foods
    registry = load_registry()
    applicable = [r for r in registry["numeric_references"]
                  if r["condition"] in {"all", key}]
    fields = sorted({f for r in applicable for f in r["required_columns"]})
    coverage = {}
    for field in fields:
        available = sum(f.get(field) is not None and f.get(field) != "" for f in foods)
        coverage[field] = {"present": available, "missing": len(foods) - available}
    rules = [
        {"rule_id": r["rule_id"], "metric": r["metric"],
         "reference_status": r["status"],
         "required_columns": r["required_columns"],
         "limitations": r["limitations"],
         "source": registry["sources"][r["source_id"]]}
        for r in applicable
    ]
    context = [
        {"rule_id": r["rule_id"], "required_context": r["required_context"],
         "action": r["action"], "limitations": r["limitations"],
         "source": registry["sources"][r["source_id"]]}
        for r in registry["context_reviews"] if r["condition"] in {"all", key}
    ]
    return {"condition": key, "catalogue_count": len(foods),
            "coverage": coverage, "rules": rules, "context_reviews": context,
            "registry_version": registry["schema_version"],
            "production_enabled": False, "clinical_compliance": "not_assessed",
            "status": "clinical_review_required" if key != "healthy" else "research_only",
            "note": "Nonblank estimates are not verified clinical nutrient values."}
