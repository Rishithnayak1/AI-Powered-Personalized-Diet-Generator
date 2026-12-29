"""Thyroid review: adult population reference estimates and observed timing checks.

Neither an RDA comparison nor an observed interval comparison establishes
clinical suitability. This module never proposes drug timing/dose changes,
supplement doses, iodine restriction, or automatic exclusions of foods.
"""
from datetime import timedelta
from decimal import Decimal
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from condition_target_comparison import TargetBound, compare_bounds
from personalized_constraint_engine import ROOT, decimal_value

NIN_SOURCE = {
    "title": "A Brief Note on Nutrient Requirements for Indians, RDA and EAR, ICMR-NIN 2020",
    "organization": "ICMR-NIN", "year": 2020,
    "url": "https://www.nin.res.in/rdabook/brief_note.pdf",
    "reference_location": "Tables 3 and 4: adult male and female RDAs",
}
NUTRIENT_IDS = {"calcium_mg": "THYROID_POP_CALCIUM", "iron_mg": "THYROID_POP_IRON"}
# Adult group references, not thyroid-specific targets. Restrict the module's
# comparison scope to 19–50, nonpregnant/nonlactating, with no reported comorbidity.
ADULT_RDA = {"male": {"calcium_mg": 1000, "iron_mg": 19},
             "female": {"calcium_mg": 1000, "iron_mg": 29}}
# ETA Table 1 specifically describes LT4 preceding each event. The calcium
# interval is a range in the source rather than a universal exact threshold.
ETA_INTERVALS = {"coffee": (60, 60), "iron_salt_supplement": (240, 240),
                 "calcium_salt_supplement": (240, 360)}


class ThyroidReferenceContext(BaseModel):
    model_config = ConfigDict(extra="forbid")
    age: int = Field(ge=1, le=120, strict=True)
    reference_sex: Literal["male", "female"]


class RecordedInteractionEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event: Literal["coffee", "iron_salt_supplement", "calcium_salt_supplement"]
    recorded_at: AwareDatetime


class ThyroidTimingRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    formulation: Literal["oral_tablet"]
    medication_taken_at: AwareDatetime
    events: list[RecordedInteractionEvent] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def validate_events(self):
        keys = [(e.event, e.recorded_at) for e in self.events]
        if len(keys) != len(set(keys)):
            raise ValueError("Duplicate recorded interaction event")
        return self


def thyroid_reference_targets(context):
    if not 19 <= context.age <= 50:
        raise ValueError("Outside the selected adult population reference scope")
    return [TargetBound(nutrient=key, minimum=amount)
            for key, amount in ADULT_RDA[context.reference_sex].items()]


def thyroid_nutrient_comparisons(context, totals, missing, *, complete_day,
                                 pregnancy, comorbidity):
    applicable = (context is not None and 19 <= context.age <= 50
                  and pregnancy == "no" and comorbidity == "no")
    references = ADULT_RDA[context.reference_sex] if applicable else {}
    checks = []
    for nutrient, rule_id in NUTRIENT_IDS.items():
        threshold = references.get(nutrient)
        row = {
            "rule_id": rule_id, "nutrient": nutrient, "unit": "mg/day",
            "reference_threshold": threshold, "source": dict(NIN_SOURCE),
            "reference_scope": "general_adult_reference_not_thyroid_treatment",
            "observed": None, "missing_food_ids": sorted(missing.get(nutrient, [])),
            "status": "reference_context_required" if not applicable else "complete_day_required",
            "clinical_compliance": "not_assessed",
        }
        if applicable and complete_day:
            value = totals.get(nutrient)
            if value is None or row["missing_food_ids"]:
                row["status"] = "not_evaluable_missing_data"
            else:
                row["observed"] = float(value)
                row["status"] = ("at_or_above_reference_estimate" if value >= threshold
                                 else "below_reference_estimate")
        checks.append(row)
    checks.append({"rule_id": "THYROID_IODINE_DATA", "nutrient": "iodine_ug",
                   "status": "registry_data_blocked", "observed": None,
                   "reference_threshold": None, "unit": "ug/day",
                   "clinical_compliance": "not_assessed",
                   "note": "A thyroid-specific iodine target cannot be inferred or evaluated from this catalogue."})
    return checks


def thyroid_timing_comparisons(record, registry):
    source = registry["sources"]["ETA_2025"]
    if source["year"] != 2025 or source["url"] != "https://pmc.ncbi.nlm.nih.gov/articles/PMC12323320/":
        raise ValueError("Thyroid interaction evidence changed; review the implementation")
    checks = []
    for event in record.events:
        # A timezone-aware subtraction also handles a date boundary correctly.
        interval = event.recorded_at - record.medication_taken_at
        low, high = ETA_INTERVALS[event.event]
        if interval < timedelta(0):
            status = "event_precedes_recorded_dose_not_evaluated"
        elif interval >= timedelta(days=1):
            status = "outside_recorded_dose_window_not_evaluated"
        elif interval < timedelta(minutes=low):
            status = "below_published_interval_review"
        elif interval < timedelta(minutes=high):
            status = "within_published_interval_range_review"
        else:
            status = "at_or_above_published_interval_estimate"
        checks.append({"event": event.event, "observed_elapsed_minutes": interval.total_seconds()/60,
                       "reference_interval_minutes": [low, high],
                       "status": status, "source": source,
                       "clinical_compliance": "not_assessed"})
    return {"status": "recorded_intervals_compared", "checks": checks,
            "medication_changes_recommended": False,
            "clinical_compliance": "not_assessed",
            "note": "Retrospective comparisons of explicit events only; no schedule or dose change is proposed."}


def solve_thyroid_research_week(profile, scenario, preferences, *, reference_context,
                                subtype, foods=None, mode="reference_constrained",
                                max_time_seconds=30, root=ROOT):
    """Use the existing solver for a synthetic adult-RDA feasibility experiment.

    The subtype is a research label only; the underlying healthy-profile gate
    remains in force. Medication events are never converted into suggested
    meal schedules. Iodine is not enforced because the catalogue lacks values.
    """
    from joint_weekly_cpsat import solve_joint_week
    if subtype not in ("hypothyroidism", "hyperthyroidism"):
        raise ValueError("Select an explicit synthetic thyroid subtype")
    context = ThyroidReferenceContext.model_validate(reference_context)
    targets = thyroid_reference_targets(context)
    age = decimal_value(profile.get("age"), "age")
    if age != context.age:
        raise ValueError("Reference age and synthetic profile age must agree")
    result = solve_joint_week(profile, scenario, preferences, foods=foods, mode=mode,
                             max_time_seconds=max_time_seconds, root=root,
                             condition_experiment={
                                 "condition": "thyroid", "target_origin": "synthetic_research",
                                 "targets": [t.model_dump(mode="json") for t in targets]})
    result["thyroid_subtype_label"] = subtype
    result["population_reference_scope"] = "synthetic_adult_rda_feasibility_only"
    result["thyroid_reference_source"] = dict(NIN_SOURCE)
    result["iodine_constraint"] = "data_blocked_not_enforced"
    result["medication_timing_enforced"] = False
    return result
