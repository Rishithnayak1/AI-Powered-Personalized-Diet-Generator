"""Source-backed ingredient nutrition records and conservative quantity parsing.

This database is deliberately separate from the 270-food timetable catalogue.
Records are only usable for calculations when their source-backed nutrient value
and preparation basis are present. Missing nutrients remain ``None``.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any


DATA_PATH = Path(__file__).resolve().parent.parent / "datasets" / "ingredient_nutrition_records.json"
NUTRIENTS = ("calories", "protein", "carbs", "fats", "fibre", "sodium_mg")
_UNIT_RE = re.compile(r"^\s*(?P<amount>\d+(?:\.\d+)?)\s*(?P<unit>kg|kgs|kilograms?|g|gm|grams?|ml|millilit(?:re|er)s?|cup|cups|tbsp|tablespoons?|tsp|teaspoons?)\s+(?P<name>.+?)\s*$", re.I)


@dataclass(frozen=True)
class IngredientRecord:
    record_id: str
    canonical_name: str
    aliases: tuple[str, ...]
    category: str
    source_priority: int
    source_organization: str
    source_title: str
    source_url: str
    source_identifier: str
    preparation_state: str
    edible_portion: str
    basis: str
    nutrients: dict[str, float | None]
    household_measures: dict[str, float]
    density_g_per_ml: float | None
    verification_status: str
    limitations: tuple[str, ...]

    @property
    def source(self) -> dict[str, Any]:
        return {
            "organization": self.source_organization,
            "title": self.source_title,
            "identifier": self.source_identifier,
            "url": self.source_url,
            "preparation_state": self.preparation_state,
            "edible_portion": self.edible_portion,
            "basis": self.basis,
            "verification_status": self.verification_status,
        }


def _normalise(value: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", " ", value.casefold()).strip()


def _record(raw: dict[str, Any]) -> IngredientRecord:
    nutrients = {name: raw.get("nutrients", {}).get(name) for name in NUTRIENTS}
    return IngredientRecord(
        record_id=raw["record_id"],
        canonical_name=raw["canonical_name"],
        aliases=tuple(raw.get("aliases", [])),
        category=raw["category"],
        source_priority=int(raw["source_priority"]),
        source_organization=raw["source_organization"],
        source_title=raw["source_title"],
        source_url=raw["source_url"],
        source_identifier=str(raw["source_identifier"]),
        preparation_state=raw["preparation_state"],
        edible_portion=raw["edible_portion"],
        basis=raw["basis"],
        nutrients=nutrients,
        household_measures={k: float(v) for k, v in raw.get("household_measures", {}).items()},
        density_g_per_ml=raw.get("density_g_per_ml"),
        verification_status=raw["verification_status"],
        limitations=tuple(raw.get("limitations", [])),
    )


def load_ingredient_records() -> list[IngredientRecord]:
    with DATA_PATH.open(encoding="utf-8") as handle:
        payload = json.load(handle)
    return [_record(item) for item in payload["records"]]


def find_ingredient(name: str, records: list[IngredientRecord] | None = None) -> IngredientRecord | None:
    query = _normalise(name)
    records = records or load_ingredient_records()
    exact = [r for r in records if query == _normalise(r.canonical_name)]
    exact += [r for r in records if query in {_normalise(a) for a in r.aliases}]
    if exact:
        unique = {r.record_id: r for r in exact}
        return sorted(unique.values(), key=lambda r: r.source_priority)[0] if len(unique) == 1 else None
    fuzzy = [r for r in records if query and (query in _normalise(r.canonical_name) or _normalise(r.canonical_name) in query)]
    unique = {r.record_id: r for r in fuzzy}
    # Ambiguous partial names must be clarified instead of selecting a record.
    return sorted(unique.values(), key=lambda r: r.source_priority)[0] if len(unique) == 1 else None


def parse_quantity(text: str, record: IngredientRecord) -> tuple[float | None, str | None]:
    """Return edible grams or a precise user-facing error; never guess a quantity."""
    match = _UNIT_RE.match(text)
    if not match:
        return None, f"Please provide a quantity for {record.canonical_name} (for example, 100 g)."
    try:
        amount = Decimal(match.group("amount"))
    except InvalidOperation:
        return None, f"The quantity for {record.canonical_name} is not valid."
    unit = match.group("unit").casefold()
    if unit in {"g", "gm", "gram", "grams"}:
        grams = amount
    elif unit in {"kg", "kgs", "kilogram", "kilograms"}:
        grams = amount * Decimal("1000")
    elif unit in {"ml", "millilitre", "millilitres", "milliliter", "milliliters"}:
        if record.density_g_per_ml is None:
            return None, f"I cannot convert ml to edible grams for {record.canonical_name}: this record has no source-backed density."
        grams = amount * Decimal(str(record.density_g_per_ml))
    else:
        measure = "cup" if unit in {"cup", "cups"} else "tbsp" if unit in {"tbsp", "tablespoon", "tablespoons"} else "tsp"
        grams_per_measure = record.household_measures.get(measure)
        if grams_per_measure is None:
            return None, f"I cannot convert {unit} for {record.canonical_name}: no documented household conversion is available."
        grams = amount * Decimal(str(grams_per_measure))
    return float(grams), None


def coverage(records: list[IngredientRecord] | None = None) -> dict[str, Any]:
    records = records or load_ingredient_records()
    complete = [r for r in records if all(r.nutrients[n] is not None for n in ("calories", "protein", "carbs", "fats", "fibre"))]
    pending = [r for r in records if r not in complete]
    return {"total_records": len(records), "complete_calculation_records": len(complete), "reference_identified_pending_digitization": len(pending), "categories": sorted({r.category for r in records})}
