"""Condition-aware nutritional information; no diagnosis or therapeutic clearance."""
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from food_loader import load_foods
from personalized_constraint_engine import decimal_value, load_registry
from condition_target_comparison import SLOTS, TargetBound, compare_bounds
from diabetes_reference import SOURCE_ID, diabetes_rule, compare_diabetes_fibre
from diabetes_carb_sugar import (MealCarbBound, validate_meal_targets,
                                 population_comparisons, compare_meal_carbs)
from thyroid_reference import (ThyroidReferenceContext, ThyroidTimingRecord,
                               thyroid_nutrient_comparisons, thyroid_timing_comparisons)

Answer = Literal["yes", "no", "unknown"]
SUBTYPES = {
    "diabetes": {"type_1", "type_2", "prediabetes", "gestational", "other", "unknown"},
    "thyroid": {"hypothyroidism", "hyperthyroidism", "other", "unknown"},
    "pcos": {"unknown"},
}
MEDICATION = {
    "diabetes": {"insulin", "insulin_and_other", "other", "none", "unknown"},
    "thyroid": {"levothyroxine", "other", "none", "unknown"},
    "pcos": {"prescribed", "none", "unknown"},
}
METRICS = {
    "diabetes": ("calories", "carbs", "fibre", "total_sugars_g",
                 "added_sugars_g", "free_sugars_g", "protein", "sodium_mg", "saturated_fat_g"),
    "thyroid": ("calories", "protein", "fibre", "calcium_mg", "iron_mg",
                "iodine_ug"),
    "pcos": ("calories", "carbs", "protein", "fibre", "total_sugars_g",
             "added_sugars_g", "saturated_fat_g"),
}
BLOCKED = {"free_sugars_g", "iodine_ug"}
CORE = ("calories", "protein", "carbs", "fats", "fibre")


class SelectedPortion(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    food_id: str = Field(min_length=1, max_length=64)
    portion_g: float = Field(gt=0, le=1000)
    meal: Literal["breakfast", "lunch", "snacks", "dinner"] | None = None


class ConditionReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    condition: Literal["diabetes", "thyroid", "pcos"]
    diagnosis_confirmed: Answer = "unknown"
    subtype: str = "unknown"
    medication: str = "unknown"
    clinician_targets_available: Answer = "unknown"
    pregnant_or_lactating: Answer = "unknown"
    other_medical_conditions: Answer = "unknown"
    foods: list[SelectedPortion] = Field(default_factory=list, max_length=28)
    selection_scope: Literal["food_selection", "declared_complete_day"] = "food_selection"
    target_origin: Literal["reported_clinician", "synthetic_research"] | None = None
    targets: list[TargetBound] = Field(default_factory=list, max_length=20)
    meal_carbohydrate_targets: list[MealCarbBound] = Field(default_factory=list, max_length=4)
    thyroid_reference_context: ThyroidReferenceContext | None = None
    thyroid_timing_record: ThyroidTimingRecord | None = None

    @model_validator(mode="after")
    def validate_context(self):
        if self.subtype not in SUBTYPES[self.condition]:
            raise ValueError("Unsupported diagnosis subtype for selected condition")
        if self.medication not in MEDICATION[self.condition]:
            raise ValueError("Unsupported medication category for selected condition")
        if self.thyroid_reference_context is not None and self.condition != "thyroid":
            raise ValueError("Thyroid reference context belongs only to thyroid review")
        if self.thyroid_timing_record is not None and (
            self.condition != "thyroid" or self.subtype != "hypothyroidism"
            or self.medication != "levothyroxine" or self.diagnosis_confirmed != "yes"
        ):
            raise ValueError("Recorded timing comparison requires reported hypothyroidism and levothyroxine use")
        if self.selection_scope == "declared_complete_day":
            if {item.meal for item in self.foods} != SLOTS:
                raise ValueError("All four meal slots must be present for daily comparisons")
            pairs = [(item.meal, item.food_id) for item in self.foods]
            if len(pairs) != len(set(pairs)):
                raise ValueError("Duplicate food within a meal; combine the portion quantities")
        if self.meal_carbohydrate_targets:
            if self.condition != "diabetes":
                raise ValueError("Meal carbohydrate targets are supported in diabetes review only")
            validate_meal_targets(self.meal_carbohydrate_targets)
        if self.targets or self.meal_carbohydrate_targets:
            if self.target_origin is None:
                raise ValueError("Declare the origin of the supplied targets")
            if self.target_origin == "reported_clinician" and self.clinician_targets_available != "yes":
                raise ValueError("Confirm that externally supplied clinician targets are available")
            if self.selection_scope != "declared_complete_day":
                raise ValueError("Daily target comparisons require a declared complete day")
            keys = [(b.nutrient, b.basis) for b in self.targets]
            if len(keys) != len(set(keys)):
                raise ValueError("Duplicate target bound")
            allowed = set(CORE) | set(METRICS[self.condition])
            if any(b.nutrient not in allowed for b in self.targets):
                raise ValueError("Target nutrient is outside this condition review's supported metrics")
        elif self.target_origin is not None:
            raise ValueError("Supply explicit targets when declaring a target origin")
        return self


def review_condition(request, foods=None):
    registry = load_registry()
    condition = request.condition
    reviews = [r for r in registry["context_reviews"]
               if r["condition"] in {"all", condition}]
    relevant_refs = [r for r in registry["numeric_references"]
                     if r["condition"] in {"all", condition}]

    missing = []
    if request.diagnosis_confirmed != "yes":
        missing.append("diagnosis_confirmation")
    if condition != "pcos" and request.subtype == "unknown":
        missing.append("diagnosis_subtype")
    if request.medication == "unknown":
        missing.append("medication_context")
    if request.clinician_targets_available != "yes":
        missing.append("clinician_nutrition_targets")
    if request.pregnant_or_lactating == "unknown":
        missing.append("pregnancy_or_lactation_context")
    if request.other_medical_conditions == "unknown":
        missing.append("coexisting_conditions_context")

    flags = []
    if request.diagnosis_confirmed != "yes":
        flags.append("diagnosis_not_confirmed_by_report")
    if request.pregnant_or_lactating == "yes":
        flags.append("special_life_stage_review_required")
    if request.other_medical_conditions == "yes":
        flags.append("coexisting_conditions_review_required")
    if condition == "diabetes":
        if request.medication in {"insulin", "insulin_and_other"}:
            flags.append("insulin_related_carbohydrate_review_required")
        if request.subtype in {"type_1", "gestational"}:
            flags.append("specialist_diabetes_review_required")
        flags.append("personal_carbohydrate_and_sugar_targets_not_inferred")
    elif condition == "thyroid":
        if request.medication == "levothyroxine":
            flags.append("food_medication_interaction_review_required")
        flags.append("iodine_requirement_not_inferred")
    else:
        flags.append("no_automatic_carb_dairy_or_gluten_exclusion")

    # User-selected foods are evaluated, never prescribed or selected by the model.
    totals = {}
    exact_totals = {}
    missing_by_metric = {}
    if request.foods:
        catalogue = load_foods() if foods is None else foods
        lookup = {f["food_id"]: f for f in catalogue}
        if len(lookup) != len(catalogue):
            raise ValueError("Duplicate catalogue ID")
        selected = []
        for item in request.foods:
            food = lookup.get(item.food_id)
            if food is None or item.food_id.startswith("PLAIN"):
                raise ValueError("Unknown or unsupported food ID")
            if request.selection_scope == "declared_complete_day" and food.get("food_category") != item.meal:
                raise ValueError("Selected food does not match its catalogue meal category")
            selected.append((food, decimal_value(item.portion_g, "portion")))
        for key in dict.fromkeys(CORE + METRICS[condition]):
            values = []
            unknown = set()
            for food, grams in selected:
                raw = food.get(key + "_per_100g")
                if key in BLOCKED or raw is None or raw == "":
                    unknown.add(food["food_id"])
                else:
                    values.append(decimal_value(raw, key) * grams / Decimal(100))
            exact_totals[key] = sum(values, Decimal(0)) if values else None
            missing_by_metric[key] = unknown
            subtotal = float(exact_totals[key]) if exact_totals[key] is not None else None
            totals[key] = {
                "estimated_total": round(subtotal, 4) if subtotal is not None and not unknown else None,
                "known_subtotal": round(subtotal, 4) if subtotal is not None else None,
                "missing_food_ids": sorted(unknown), "complete": not unknown,
            }

    comparisons = (compare_bounds(request.targets, exact_totals, missing_by_metric,
                                  request.target_origin) if request.targets else None)

    meal_comparison = None
    if request.meal_carbohydrate_targets:
        meal_comparison = compare_meal_carbs(
            [m.model_dump() for m in request.foods], lookup,
            request.meal_carbohydrate_targets, request.target_origin)

    evidence_comparisons = []
    if condition == "diabetes":
        evidence_comparisons.append(compare_diabetes_fibre(
            diabetes_rule(registry), registry["sources"][SOURCE_ID], exact_totals,
            missing_by_metric, complete_day=request.selection_scope == "declared_complete_day"))
        evidence_comparisons.extend(population_comparisons(
            registry, exact_totals, missing_by_metric,
            complete_day=request.selection_scope == "declared_complete_day"))

    timing_comparison = None
    if condition == "thyroid":
        evidence_comparisons.extend(thyroid_nutrient_comparisons(
            request.thyroid_reference_context, exact_totals, missing_by_metric,
            complete_day=request.selection_scope == "declared_complete_day",
            pregnancy=request.pregnant_or_lactating, comorbidity=request.other_medical_conditions))
        if request.thyroid_timing_record is not None:
            timing_comparison = thyroid_timing_comparisons(request.thyroid_timing_record, registry)

    return {
        "condition": condition,
        "status": "clinical_review_required",
        "context_complete_by_self_report": not missing,
        "missing_context": missing,
        "review_flags": flags,
        "clinical_targets_verified": False,
        "automated_therapeutic_plan_enabled": False,
        "clinical_compliance": "not_assessed",
        "numeric_reference_ids": [r["rule_id"] for r in relevant_refs],
        "context_rules": [
            {"rule_id": r["rule_id"], "required_context": r["required_context"],
             "limitations": r["limitations"], "source": registry["sources"][r["source_id"]]}
            for r in reviews
        ],
        "selected_food_count": len(request.foods),
        "estimated_nutrients": totals,
        "selection_scope": request.selection_scope,
        "target_comparison": comparisons,
        "meal_carbohydrate_comparison": meal_comparison,
        "evidence_comparisons": evidence_comparisons,
        "thyroid_timing_comparison": timing_comparison,
        "notes": [
            "Self-reported context is not clinical verification.",
            "These estimates describe user-selected foods, not recommended portions.",
            "Unknown nutrients are not zero; no therapeutic thresholds or medication changes are supplied.",
            "Clinical care requires individualized review by a qualified professional.",
        ],
    }
