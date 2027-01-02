"""Reference draft revision constraints; never trust client nutrient totals."""
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Slot = Literal["breakfast", "lunch", "snacks", "dinner"]
SLOTS = ("breakfast", "lunch", "snacks", "dinner")


def base_id(food_id):
    return food_id.split("+", 1)[0]


class PreviousMeal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    day: int = Field(ge=0, le=6, strict=True)
    meal: Slot
    food_id: str = Field(min_length=1, max_length=100)
    portion_g: float = Field(gt=0, le=1000, allow_inf_nan=False)


class ReferenceRevision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scope: Literal["meal", "week"]
    day: int | None = Field(default=None, ge=0, le=6, strict=True)
    meal: Slot | None = None
    previous_meals: list[PreviousMeal] = Field(min_length=28, max_length=28)

    @model_validator(mode="after")
    def validate_scope(self):
        if self.scope == "meal" and (self.day is None or self.meal is None):
            raise ValueError("Choose one day and meal to replace.")
        if self.scope == "week" and (self.day is not None or self.meal is not None):
            raise ValueError("A weekly revision does not select a meal.")
        if set(self.positions()) != {(d, m) for d in range(7) for m in SLOTS}:
            raise ValueError("Supply the complete current reference week.")
        return self

    def positions(self):
        return {(m.day, m.meal): m for m in self.previous_meals}

    def old_ids(self):
        return {base_id(m.food_id) for m in self.previous_meals}

    def allows(self, day, slot, food_id, grams, positions=None, name_by_id=None):
        if self.scope == "week":
            return True
        old = (positions if positions is not None else self.positions())[(day, slot)]
        if (day, slot) == (self.day, self.meal):
            if base_id(food_id) == base_id(old.food_id):
                return False
            # Recipe aliases must not count as a replacement of themselves.
            names = name_by_id or {}
            return names.get(food_id, food_id) != names.get(old.food_id, old.food_id)
        return (food_id == old.food_id
                and Decimal(str(grams)) == Decimal(str(old.portion_g)))

    def verify(self, days, names=None):
        if len(days) != 7 or any(len(d["meals"]) != 4 for d in days):
            raise ValueError("Incomplete revised reference week.")
        if self.scope == "week":
            if not any(base_id(m["food_id"]) not in self.old_ids()
                       for day in days for m in day["meals"]):
                raise ValueError("No new food was found. Your original week is unchanged.")
            return
        positions = self.positions()
        if not all(self.allows(d, m["meal"], m["food_id"], m["reference_serving_g"],
                               positions, names)
                   for d, day in enumerate(days) for m in day["meals"]):
            raise ValueError("The requested replacement could not be verified.")
