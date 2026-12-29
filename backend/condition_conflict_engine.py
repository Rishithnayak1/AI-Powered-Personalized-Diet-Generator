"""Intersect supplied target intervals; no diagnosis, target inference or treatment."""
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from condition_review import BLOCKED, CORE, METRICS
from condition_target_comparison import TargetBound, UNITS


class ConditionTargetGroup(BaseModel):
    model_config = ConfigDict(extra="forbid")
    condition: Literal["diabetes", "thyroid", "pcos"]
    targets: list[TargetBound] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def validate_group(self):
        allowed = set(CORE) | set(METRICS[self.condition])
        keys = [(b.nutrient, b.basis) for b in self.targets]
        if len(keys) != len(set(keys)):
            raise ValueError("Duplicate condition target")
        if any(b.nutrient not in allowed for b in self.targets):
            raise ValueError("Unsupported nutrient for condition group")
        return self


class ConditionConflictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target_origin: Literal["synthetic_research", "reported_clinician"]
    clinician_targets_available: Literal["yes", "no", "unknown"] = "unknown"
    groups: list[ConditionTargetGroup] = Field(min_length=2, max_length=3)

    @model_validator(mode="after")
    def validate_request(self):
        if len({g.condition for g in self.groups}) != len(self.groups):
            raise ValueError("Each condition must appear exactly once")
        if self.target_origin == "reported_clinician" and self.clinician_targets_available != "yes":
            raise ValueError("Confirm availability of externally supplied clinician targets")
        return self


@dataclass(frozen=True)
class CombinedExperiment:
    """Internal solver adapter; instantiated only from validated synthetic groups."""
    targets: tuple[TargetBound, ...]


def intersect_groups(groups, origin):
    """Compare bounds only when units/bases match; retain original provenance."""
    grouped = {}
    for g in groups:
        for b in g.targets:
            grouped.setdefault((b.nutrient, b.basis), []).append((g.condition, b))

    conflicts, merged, details = [], [], []
    blocked = sorted({nutrient for nutrient, _ in grouped} & BLOCKED)
    mixed_bases = sorted({nutrient for nutrient, basis in grouped
                         if (nutrient, "daily_total") in grouped
                         and (nutrient, "energy_fraction") in grouped})
    for (nutrient, basis), items in sorted(grouped.items()):
        low = max((b.minimum for _, b in items if b.minimum is not None), default=None)
        high = min((b.maximum for _, b in items if b.maximum is not None), default=None)
        row = {
            "nutrient": nutrient, "basis": basis,
            "unit": UNITS[nutrient] if basis == "daily_total" else "fraction_of_planned_energy",
            "effective_minimum": str(low) if low is not None else None,
            "effective_maximum": str(high) if high is not None else None,
            "minimum_from": sorted(c for c, b in items if low is not None and b.minimum == low),
            "maximum_from": sorted(c for c, b in items if high is not None and b.maximum == high),
            "supplied_bounds": [{"condition": c, **b.model_dump(mode="json")}
                                for c, b in items],
        }
        if low is not None and high is not None and low > high:
            row["status"] = "conflicting_bounds"
            conflicts.append(row)
        else:
            row["status"] = "interval_intersection"
            merged.append(TargetBound(nutrient=nutrient, basis=basis, minimum=low, maximum=high))
        details.append(row)

    return {
        "status": ("conflicting_supplied_bounds" if conflicts else
                   "condition_nutrient_data_blocked" if blocked else
                   "no_direct_interval_conflict"),
        "conditions": sorted(g.condition for g in groups),
        "target_origin": origin,
        "clinical_targets_verified": False,
        "clinical_compliance": "not_assessed",
        "automated_therapeutic_plan_enabled": False,
        "intervals": details,
        "conflicts": conflicts,
        "blocked_nutrients": blocked,
        "mixed_basis_nutrients": mixed_bases,
        "notes": [
            "Only matching nutrient and basis intervals were intersected.",
            "Different bases are retained separately; joint feasibility has not been established.",
            "No limits are inferred, prioritized, averaged or silently relaxed.",
            "An interval intersection is not a clinically safe or nutritionally adequate plan.",
            "Other catalogue gaps, meal and portion constraints require separate feasibility checks.",
        ],
    }, tuple(merged)


def review_conflicts(request):
    report, _ = intersect_groups(request.groups, request.target_origin)
    return report
