"""Diabetes reference ranges. Keep the existing carb_ranges API field compatible."""
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from diabetes_carb_sugar import MealCarbBound, validate_meal_targets


class CarbRanges(BaseModel):
    model_config = ConfigDict(extra="forbid")
    basis: Literal["available_carbohydrate_estimate"]
    daily_kcal: tuple[Decimal, Decimal] | None = None
    daily_protein_g: tuple[Decimal, Decimal] | None = None
    daily: tuple[Decimal, Decimal] | None = None
    meals: list[MealCarbBound] = Field(default_factory=list, max_length=4)

    @model_validator(mode="after")
    def check(self):
        validate_meal_targets(self.meals)
        for key, pair in self.extra_ranges().items():
            if not 0 < pair[0] <= pair[1] <= 100000:
                raise ValueError(f"Check the daily {key} range.")
        if not self.daily and not self.meals and not self.extra_ranges():
            raise ValueError("Supply at least one nutrition range.")
        if self.daily and not 0 <= self.daily[0] <= self.daily[1] <= 100000:
            raise ValueError("Invalid daily available carbohydrate range.")
        self.intersection(None)
        return self

    def extra_ranges(self):
        return {key: pair for key, pair in (
            ("calories", self.daily_kcal), ("protein", self.daily_protein_g)
        ) if pair is not None}

    def merge_review(self, ranges):
        updates = {"carbs": tuple(map(float, self.intersection(ranges.carbs)))}
        for key, (lo, hi) in self.extra_ranges().items():
            a, b = map(lambda v: Decimal(str(v)), getattr(ranges, key))
            if max(lo, a) > min(hi, b):
                raise ValueError(f"Daily {key} ranges do not overlap.")
            updates[key] = (float(max(lo, a)), float(min(hi, b)))
        return ranges.model_copy(update=updates)

    def verify_extra(self, foods):
        values = {}
        for key, (lo, hi) in self.extra_ranges().items():
            amounts = [Decimal(str(f[key + "_per_100g"])) *
                       Decimal(str(f["serving_size_g"])) / 100 for f in foods]
            if not lo <= sum(amounts) <= hi:
                raise ValueError(f"Daily {key} verification failed.")
            values[key] = amounts
        return values

    def intersection(self, review):
        ranges = [r for r in (self.daily, review) if r]
        if not ranges:
            return None
        low = max(Decimal(str(r[0])) for r in ranges)
        high = min(Decimal(str(r[1])) for r in ranges)
        if (low > high or sum(t.minimum or 0 for t in self.meals) > high
                or (len(self.meals) == 4 and all(t.maximum is not None for t in self.meals)
                    and sum(t.maximum for t in self.meals) < low)):
            raise ValueError("Daily and meal carbohydrate ranges conflict.")
        return low, high

    def accepts(self, food):
        if food.get("carb_basis") != "Available carbohydrate estimate":
            return False
        grams = Decimal(str(food["serving_size_g"]))
        value = Decimal(str(food["carbs_per_100g"])) * grams / 100
        return all((t.minimum is None or value >= t.minimum)
                   and (t.maximum is None or value <= t.maximum)
                   for t in self.meals if t.meal == food["food_category"])

    def verify(self, foods):
        if not all(self.accepts(f) for f in foods):
            raise ValueError("Meal carbohydrate verification failed.")
        values = [Decimal(str(f["carbs_per_100g"])) *
                  Decimal(str(f["serving_size_g"])) / 100 for f in foods]
        if self.daily and not self.daily[0] <= sum(values) <= self.daily[1]:
            raise ValueError("Daily carbohydrate verification failed.")
        return values
