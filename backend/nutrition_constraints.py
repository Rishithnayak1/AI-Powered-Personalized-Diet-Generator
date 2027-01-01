"""Evidence registry and advisory daily assessment for estimated POSHIKA meals."""
import json
import math
from general_portions import resolve
from pathlib import Path

REGISTRY = "nutritional_constraints.json"
ROOT = Path(__file__).resolve().parents[1] / "datasets"
CONDITIONS = {"healthy", "diabetes", "pcos"}
METRICS = {
    "known_added_sugars_energy_fraction": "<",
    "sodium_mg": "<",
    "fibre_density_g_per_1000_kcal": ">=",
}


def normalize(condition):
    value = condition.strip().lower()
    if value == "pcod":
        value = "pcos"
    if value not in CONDITIONS:
        raise ValueError("Unknown health condition")
    return value


def rules_for(condition, root=ROOT):
    value = normalize(condition)
    with (root / REGISTRY).open(encoding="utf-8") as stream:
        data = json.load(stream)
    if data["schema_version"] != 1 or not data["rules"]:
        raise ValueError("Invalid nutrition constraints registry")
    seen = set()
    for r in data["rules"]:
        if (r["rule_id"] in seen or r["condition"] not in CONDITIONS | {"all"}
                or not r["source_url"].startswith("https://")
                or r["mode"] != "advisory"):
            raise ValueError("Invalid nutrition constraint")
        seen.add(r["rule_id"])
        if r["action"] == "DAY_REVIEW":
            if (r["metric"] not in METRICS or r["operator"] != METRICS[r["metric"]]
                    or not math.isfinite(r["threshold"]) or r["threshold"] <= 0):
                raise ValueError("Invalid daily benchmark")
    return [r for r in data["rules"] if r["condition"] in ("all", value)]


def audit_day(day, condition, foods, root=ROOT):
    """Evaluate a complete adult demonstration day against advisory references.

    Recompute from current catalogue rates and portion weights.
    Missing fields or unknown food IDs are explicit; no clinical pass is issued.
    """
    rows = {r["food_id"]: r for r in foods}
    meals = day["meals"]
    if not meals:
        raise ValueError("No planned meals to review")
    keys = ("calories", "added_sugars_g", "sodium_mg", "fibre")
    totals = dict.fromkeys(keys, 0.0)
    unknown = {key: [] for key in keys}
    for meal in meals:
        food = rows.get(meal["food_id"], {})
        if food:
            food = resolve(food, meal)
        grams = float(meal["portion_g"])
        if not math.isfinite(grams) or grams <= 0:
            raise ValueError("Invalid meal weight")
        for k in keys:
            v = food.get(k + "_per_100g")
            if v is None or v == "":
                unknown[k].append(meal["food_id"])
            else:
                v = float(v)
                if not math.isfinite(v) or v < 0:
                    raise ValueError("Invalid nutrient value")
                totals[k] += grams * v / 100
    energy = totals["calories"]
    energy_ok = not unknown["calories"] and energy > 0
    report = []
    for rule in rules_for(condition, root):
        if rule["action"] != "DAY_REVIEW":
            continue
        metric = rule["metric"]
        threshold = rule["threshold"]
        if metric == "known_added_sugars_energy_fraction":
            missing = unknown["calories"] + unknown["added_sugars_g"]
            # If every sugar value is missing there is no known subtotal.
            # A known zero differs from an entirely unknown nutrient.
            known_sugar_exists = len(unknown["added_sugars_g"]) < len(meals)
            observed = (4 * totals["added_sugars_g"] / energy
                        if energy_ok and known_sugar_exists else None)
            # Even with complete added sugar, free sugar is not measured.
            status = ("review_possible_exceedance" if observed is not None and
                      observed >= threshold else "free_sugars_not_evaluable")
        elif metric == "sodium_mg":
            missing = unknown["sodium_mg"]
            observed = None if missing else totals["sodium_mg"]
            status = ("not_evaluable" if observed is None else
                      "at_or_above_reference" if observed >= threshold else
                      "below_reference_estimate")
        else:
            missing = unknown["calories"] + unknown["fibre"]
            observed = totals["fibre"] * 1000 / energy if energy_ok and not missing else None
            status = ("not_evaluable" if observed is None else
                      "below_reference" if observed < threshold else
                      "at_or_above_reference_estimate")
        report.append(dict(rule_id=rule["rule_id"], metric=metric,
                           observed=observed, threshold=threshold, unit=rule["unit"],
                           status=status, missing_food_ids=sorted(set(missing)),
                           source_url=rule["source_url"], limitations=rule["limitations"]))
    return dict(condition=normalize(condition), estimated=True, advisory_only=True,
                planned_energy_kcal=energy if energy_ok else None, checks=report)
