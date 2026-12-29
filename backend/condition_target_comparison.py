"""Arithmetic comparisons against supplied targets, not target prescriptions."""
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SLOTS = {"breakfast", "lunch", "snacks", "dinner"}
ENERGY_FACTORS = {
    "carbs": Decimal(4), "protein": Decimal(4), "fats": Decimal(9),
    "total_sugars_g": Decimal(4), "added_sugars_g": Decimal(4),
    "free_sugars_g": Decimal(4), "saturated_fat_g": Decimal(9),
}
UNITS = {"calories": "kcal/day", "protein": "g/day", "carbs": "g/day",
         "fats": "g/day", "fibre": "g/day", "total_sugars_g": "g/day",
         "added_sugars_g": "g/day", "free_sugars_g": "g/day",
         "saturated_fat_g": "g/day", "sodium_mg": "mg/day",
         "calcium_mg": "mg/day", "iron_mg": "mg/day", "iodine_ug": "ug/day"}


class TargetBound(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    nutrient: str
    basis: Literal["daily_total", "energy_fraction"] = "daily_total"
    minimum: Decimal | None = Field(default=None, ge=0, le=100000)
    maximum: Decimal | None = Field(default=None, ge=0, le=100000)

    @model_validator(mode="after")
    def check_bounds(self):
        if self.nutrient not in UNITS:
            raise ValueError("Unsupported nutrient target")
        if self.minimum is None and self.maximum is None:
            raise ValueError("Supply at least one explicit bound")
        if self.minimum is not None and self.maximum is not None and self.minimum > self.maximum:
            raise ValueError("Minimum must not exceed maximum")
        if self.basis == "energy_fraction":
            if self.nutrient not in ENERGY_FACTORS:
                raise ValueError("Unsupported energy-share nutrient")
            if any(x is not None and x > 1 for x in (self.minimum, self.maximum)):
                raise ValueError("Energy fractions must be between 0 and 1")
        return self


def compare_bounds(bounds, exact_totals, missing, origin):
    """Compare exact known amounts. Unknown values never certify compliance.

    The caller has already required a declared complete day. Bounds are
    inclusive and supplied externally; no medical recommendation is inferred.
    """
    comparisons = []
    for b in bounds:
        numerator = exact_totals.get(b.nutrient)
        missing_ids = set(missing.get(b.nutrient, []))
        incomplete = bool(missing_ids) or numerator is None
        observed = None
        known = None
        comparison_numerator = None
        comparison_denominator = Decimal(1)
        status = "not_evaluable"
        if numerator is not None:
            if b.basis == "energy_fraction":
                energy = exact_totals.get("calories")
                missing_ids.update(missing.get("calories", []))
                if energy is None or energy <= 0 or missing.get("calories"):
                    incomplete = True
                else:
                    comparison_numerator = ENERGY_FACTORS[b.nutrient] * numerator
                    comparison_denominator = energy
                    known = comparison_numerator / comparison_denominator
            else:
                comparison_numerator = numerator
                known = numerator
            if known is not None:
                if incomplete:
                    # With a complete denominator, a known nonnegative
                    # subtotal can already exceed an upper bound.
                    if b.maximum is not None and comparison_numerator > b.maximum * comparison_denominator:
                        status = "known_subtotal_above_supplied_maximum"
                else:
                    observed = known
                    if b.maximum is not None and comparison_numerator > b.maximum * comparison_denominator:
                        status = "above_supplied_maximum"
                    elif b.minimum is not None and comparison_numerator < b.minimum * comparison_denominator:
                        status = "below_supplied_minimum"
                    else:
                        status = "within_supplied_bounds"
        comparisons.append({
            "nutrient": b.nutrient, "basis": b.basis,
            "unit": "fraction_of_planned_energy" if b.basis == "energy_fraction" else UNITS[b.nutrient],
            "minimum": float(b.minimum) if b.minimum is not None else None,
            "maximum": float(b.maximum) if b.maximum is not None else None,
            "estimated_observation": float(observed) if observed is not None else None,
            "known_subtotal": float(known) if known is not None else None,
            "missing_food_ids": sorted(missing_ids),
            "status": status,
        })
    statuses = {r["status"] for r in comparisons}
    if statuses & {"known_subtotal_above_supplied_maximum", "above_supplied_maximum",
                   "below_supplied_minimum"}:
        summary = "outside_at_least_one_supplied_bound"
    elif "not_evaluable" in statuses:
        summary = "incomplete_data"
    else:
        summary = "within_all_supplied_bounds_estimate"
    return {
        "target_origin": origin,
        "target_verification": "not_verified",
        "comparison_status": summary,
        "clinical_compliance": "not_assessed",
        "checks": comparisons,
        "notes": [
            "Only the explicitly supplied bounds are compared. No personal limits are derived.",
            "A reported clinician target is not authenticated by this endpoint.",
            "A within-bound result is not a finding of dietary adequacy or clinical safety.",
        ],
    }
