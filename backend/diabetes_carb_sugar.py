"""Population sugar/fat references and externally supplied meal carbohydrate bounds.

No personal carbohydrate or sugar allowance is derived. Nutrient accounting
uses available carbohydrate estimates, not total carbohydrate or glucose response.
"""
from decimal import Decimal
from fractions import Fraction
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from condition_target_comparison import TargetBound, compare_bounds
from personalized_constraint_engine import decimal_value

BASIS = "available_carbohydrate_estimate"


class MealCarbBound(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    meal: Literal["breakfast", "lunch", "snacks", "dinner"]
    carb_basis: Literal["available_carbohydrate_estimate"]
    minimum: Decimal | None = Field(default=None, ge=0, le=100000)
    maximum: Decimal | None = Field(default=None, ge=0, le=100000)

    @model_validator(mode="after")
    def validate_bounds(self):
        self.as_target()  # Reuse validated inclusive daily-total interval arithmetic.
        return self

    def as_target(self):
        return TargetBound(nutrient="carbs", minimum=self.minimum, maximum=self.maximum)


def validate_meal_targets(targets):
    if len({t.meal for t in targets}) != len(targets):
        raise ValueError("Duplicate meal carbohydrate target")


class SyntheticMealCarbExperiment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target_origin: Literal["synthetic_research"]
    targets: list[MealCarbBound] = Field(min_length=1, max_length=4)

    @model_validator(mode="after")
    def validate_experiment(self):
        validate_meal_targets(self.targets)
        for t in self.targets:
            for v in (t.minimum, t.maximum):
                if v is not None and v * 10000 != (v * 10000).to_integral_value():
                    raise ValueError("Synthetic meal bounds support up to four decimal places")
        return self


# Only reviewed existing registry rules, with explicit population scope.
POPULATION_RULES = {
    "REF_ADDED_SUGAR": ("added_sugars_g", 4, Decimal("0.05"), "<", "NIN_DGI_2024", "estimate_ready"),
    "REF_SAT_FAT": ("saturated_fat_g", 9, Decimal("0.1"), "<=", "WHO_SFA_2023", "estimate_ready"),
    "REF_FREE_SUGAR": ("free_sugars_g", 4, Decimal("0.1"), "<", "WHO_SUGAR_2015", "data_blocked"),
}


def population_comparisons(registry, totals, missing, *, complete_day):
    output = []
    for rule_id, (nutrient, factor, threshold, operator, source_id, data_status) in POPULATION_RULES.items():
        rules = [r for r in registry["numeric_references"] if r["rule_id"] == rule_id]
        if len(rules) != 1:
            raise ValueError("Missing or duplicate population reference")
        rule = rules[0]
        if (rule["condition"] != "all" or rule["source_id"] != source_id or
            rule["operator"] != operator or rule["status"] != data_status or
            rule["basis"] != f"energy_fraction_{factor}kcal_per_g" or
            rule["required_columns"] != [nutrient + "_per_100g", "calories_per_100g"] or
            decimal_value(rule["threshold"], "population reference") != threshold):
            raise ValueError("Population reference changed; review implementation")
        missing_ids = sorted(set(missing.get(nutrient, [])) | set(missing.get("calories", [])))
        row = {
            "rule_id": rule_id, "source": registry["sources"][source_id],
            "reference_scope": "general_population_not_personal_diabetes_limit",
            "nutrient": nutrient, "unit": "fraction_of_observed_energy",
            "reference_threshold": float(threshold), "operator": operator,
            "observed_fraction": None, "known_subtotal_fraction": None,
            "missing_food_ids": missing_ids, "clinical_compliance": "not_assessed",
            "status": "complete_day_required", "limitations": rule["limitations"],
        }
        output.append(row)
        if not complete_day:
            continue
        if data_status == "data_blocked":
            row["status"] = "registry_data_blocked"
            continue
        energy, amount = totals.get("calories"), totals.get(nutrient)
        if energy is None or energy <= 0 or missing.get("calories") or amount is None:
            row["status"] = "not_evaluable_missing_data"
            continue
        numerator = amount * factor
        passes = numerator < threshold * energy if operator == "<" else numerator <= threshold * energy
        row["known_subtotal_fraction"] = float(numerator / energy)
        if missing_ids:
            row["status"] = ("not_evaluable_missing_data" if passes else
                             "known_subtotal_outside_upper_reference")
            continue
        row["observed_fraction"] = float(numerator / energy)
        row["status"] = "within_reference_estimate" if passes else "outside_reference_estimate"
    return output


def compare_meal_carbs(selected, source_by_id, targets, origin):
    """Recalculate each targeted slot from raw catalogue values. No imputation."""
    checks = []
    for target in targets:
        meals = [m for m in selected if m["meal"] == target.meal]
        known, absent = [], []
        for meal in meals:
            food = source_by_id[meal["food_id"]]
            value = food.get("carbs_per_100g")
            if value in (None, "") or food.get("carb_basis") != "Available carbohydrate estimate":
                absent.append(meal["food_id"])
                continue
            known.append(decimal_value(value, "available carbohydrate") *
                         decimal_value(meal["portion_g"], "portion") / 100)
        result = compare_bounds([target.as_target()],
            {"carbs": sum(known, Decimal(0)) if known else None},
            {"carbs": absent}, origin)
        check = result["checks"][0]
        check.update(meal=target.meal, unit="g/meal", basis=BASIS)
        checks.append(check)
    statuses = {c["status"] for c in checks}
    summary = ("outside_at_least_one_supplied_bound" if statuses & {
        "above_supplied_maximum", "below_supplied_minimum", "known_subtotal_above_supplied_maximum"}
        else "incomplete_data" if "not_evaluable" in statuses
        else "within_all_supplied_bounds_estimate")
    return {"target_origin": origin, "target_verification": "not_verified",
            "comparison_status": summary, "clinical_compliance": "not_assessed",
            "checks": checks}


def enforce_meal_carbs(model, day_vars, experiment, scale):
    """Exact linear inequalities, with a separate sum for each requested meal."""
    for target in experiment.targets:
        total = sum(rates["carbs"] * q for food, rates, _, q in day_vars
                    if food["food_category"] == target.meal)
        for value, lower in ((target.minimum, True), (target.maximum, False)):
            if value is None:
                continue
            bound = Fraction(value)
            lhs, rhs = bound.denominator * total, bound.numerator * scale
            model.add(lhs >= rhs if lower else lhs <= rhs)
