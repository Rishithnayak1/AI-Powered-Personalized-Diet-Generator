"""Synthetic condition-labelled constraint experiments, never patient planning."""
from decimal import Decimal
from fractions import Fraction
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from condition_review import BLOCKED, CORE, METRICS
from condition_target_comparison import ENERGY_FACTORS, TargetBound, compare_bounds
from personalized_constraint_engine import decimal_value


class ConditionExperiment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    condition: Literal["diabetes", "thyroid", "pcos"]
    target_origin: Literal["synthetic_research"]
    targets: list[TargetBound] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def validate_targets(self):
        allowed = set(CORE) | set(METRICS[self.condition])
        keys = [(b.nutrient, b.basis) for b in self.targets]
        if len(keys) != len(set(keys)):
            raise ValueError("Duplicate synthetic bound")
        for b in self.targets:
            if b.nutrient not in allowed:
                raise ValueError("Unsupported metric for condition experiment")
            for v in (b.minimum, b.maximum):
                if v is not None and v * 10000 != (v * 10000).to_integral_value():
                    raise ValueError("Synthetic bounds support up to four decimal places")
        return self


def extend_candidates(candidates, experiment, exact_int, scale, grid):
    """Use original catalogue units; never impute nutrient values."""
    metrics = sorted({b.nutrient for b in experiment.targets} - set(CORE))
    if any(k in BLOCKED for k in metrics):
        raise ValueError("Blocked nutrient passed data gate")
    accepted, missing = [], {}
    for food, rates in candidates:
        absent = [k for k in metrics if food.get(k + "_per_100g") in (None, "")]
        if absent:
            missing[food["food_id"]] = absent
            continue
        extra = {k: exact_int(food[k + "_per_100g"], scale * grid // 100, k)
                 for k in metrics}
        accepted.append((food, dict(rates, **extra)))
    return accepted, missing, metrics


def add_bounds(model, totals, experiment, scale):
    """Compile inclusive rational comparisons into integer linear constraints."""
    for b in experiment.targets:
        for value, lower in ((b.minimum, True), (b.maximum, False)):
            if value is None:
                continue
            threshold = Fraction(value)
            lhs = threshold.denominator * totals[b.nutrient]
            if b.basis == "energy_fraction":
                lhs = int(ENERGY_FACTORS[b.nutrient]) * lhs
                rhs = threshold.numerator * totals["calories"]
            else:
                rhs = threshold.numerator * scale
            model.add(lhs >= rhs if lower else lhs <= rhs)


def audit_selection(selected, source_by_id, experiment):
    """Recompute from original food rows, independently of solver coefficients."""
    metrics = {b.nutrient for b in experiment.targets} | {"calories"}
    totals, missing = {}, {}
    for nutrient in metrics:
        known, absent = [], []
        for meal in selected:
            food = source_by_id[meal["food_id"]]
            value = food.get(nutrient + "_per_100g")
            if nutrient in BLOCKED or value in (None, ""):
                absent.append(meal["food_id"])
                continue
            known.append(decimal_value(value, nutrient) *
                         decimal_value(meal["portion_g"], "portion") / Decimal(100))
        totals[nutrient] = sum(known, Decimal(0)) if known else None
        missing[nutrient] = absent
    return compare_bounds(experiment.targets, totals, missing, "synthetic_research")
