"""Opt-in endpoints. No saved profile, preferences or meal history writes."""

from collections import Counter
from threading import Lock
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from sessions import get_current_user
from food_preferences import read_preferences, select_foods
from health_filter import filter_foods
from meal_planner import validate_plan, build_target_review_week, MEALS
from nutrition_assessment import estimate
from plan_nutrient_audit import audit_week
from condition_review import ConditionReviewRequest, review_condition
from condition_target_comparison import TargetBound
from diabetes_carb_sugar import MealCarbBound
from poshika_weekly import build, ingredient_groups

router = APIRouter(prefix="/api/weekly-preview", tags=["Weekly preview"])
lock = Lock()
Diet = Literal["veg", "nonveg", "omnivore"]


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    age: int = Field(ge=19, le=60)
    sex: Literal["female", "male"]
    height_cm: float = Field(ge=80, le=250)
    weight_kg: float = Field(ge=15, le=300)
    activity_level: Literal["basic", "medium", "intense"]
    goal: str
    diet_type: Diet
    condition: Literal["healthy"]
    single_serving: bool = False


def healthy(profile, prefs):
    p = estimate(
        age=profile.age,
        sex=profile.sex,
        height_cm=profile.height_cm,
        weight_kg=profile.weight_kg,
        activity=profile.activity_level,
        goal=profile.goal,
        condition=profile.condition,
    )
    if profile.condition != "healthy" or p["calculationStatus"] != "estimated":
        raise ValueError("No eligible healthy assessment for this profile.")
    diet = profile.diet_type
    kcal, protein = p["dailyCalories"], p["proteinGrams"]
    catalog = filter_foods(condition="healthy", diet_type=diet)["eligible_foods"]
    foods, fav = select_foods(catalog, prefs)
    days = build(foods, diet, kcal, protein, fav, single_serving=profile.single_serving)
    audit = audit_week(days, foods, kcal, protein)
    groups = ingredient_groups()
    summary = validate_plan(days, diet)
    summary["primary_ingredient_counts"] = Counter(
        groups[m["food_id"]] for day in days for m in day["meals"]
    )
    summary["above_recorded_serving"] = sum(
        m["portion_g"] > m["reference_serving_g"] for day in days for m in day["meals"]
    )
    summary["largest_serving_ratio"] = max(
        m["serving_ratio"] for day in days for m in day["meals"]
    )
    return {
        "mode": "weekly_preview",
        "saved": False,
        "assessment": p,
        "single_serving": profile.single_serving,
        "plan": {
            "days": days,
            "summary": summary,
            "nutrition_audit": audit,
            "diet_type": diet,
            "condition": "healthy",
        },
    }


class Portion(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    food_id: str = Field(min_length=1, max_length=64)
    portion_g: float = Field(gt=0, le=1000)


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid")
    context: ConditionReviewRequest
    diet_type: Diet
    complete_day_confirmed: bool = False
    weekly_target_origin: Literal["reported_clinician"] | None = None
    daily_targets: list[TargetBound] = Field(default_factory=list, max_length=20)
    meal_carb_targets: list[MealCarbBound] = Field(default_factory=list, max_length=4)
    approved_options: dict[str, list[Portion]] = Field(
        default_factory=dict, max_length=4
    )


def review(condition, data, prefs):
    ctx = data.context
    if ctx.condition != condition:
        raise ValueError("Condition does not match this endpoint.")
    if not data.approved_options:
        if data.daily_targets or data.meal_carb_targets:
            raise ValueError("Weekly targets require approved options.")
        return review_condition(ctx)
    if (
        ctx.foods
        or not data.complete_day_confirmed
        or set(data.approved_options) != set(MEALS)
    ):
        raise ValueError("Supply only complete approved choices for all four slots.")
    if any(not 1 <= len(v) <= 60 for v in data.approved_options.values()):
        raise ValueError("Supply 1 to 60 approved options per slot.")
    if (
        not data.weekly_target_origin
        or not data.daily_targets
        or ctx.clinician_targets_available != "yes"
    ):
        raise ValueError(
            "Externally established targets are required for weekly review."
        )
    options = {s: [x.model_dump() for x in v] for s, v in data.approved_options.items()}
    if condition == "pcos" and data.meal_carb_targets:
        raise ValueError("Meal carbohydrate bounds belong to diabetes review.")
    base = ctx.model_dump()
    base.update(
        selection_scope="declared_complete_day",
        target_origin="reported_clinician",
        targets=data.daily_targets,
        meal_carbohydrate_targets=data.meal_carb_targets,
    )
    # Validate target and context schema against the supplied slot structure.
    ConditionReviewRequest.model_validate(
        dict(base, foods=[dict(meal=k, **v[0]) for k, v in options.items()])
    )
    result = build_target_review_week(

        options,

        data.daily_targets,

        diet_type=data.diet_type,

        complete_day_confirmed=True,

        meal_carb_targets=data.meal_carb_targets,

        diabetes_limits=(
            condition == "diabetes"
        ),

        preferences=prefs,
    )
    for day in result["days"]:
        selections = [
            dict(
                meal=m["meal"], food_id=m["food_id"], portion_g=m["approved_portion_g"]
            )
            for m in day["meals"]
        ]
        payload = base.copy()
        payload.update(foods=selections, selection_scope="declared_complete_day")
        day["review"] = review_condition(ConditionReviewRequest.model_validate(payload))
    return dict(
        result,
        condition=condition,
        automated_therapeutic_plan_enabled=False,
        requires_professional_review=True,
        saved=False,
    )


def execute(fn, data, user, response):
    response.headers["Cache-Control"] = "no-store"
    if not lock.acquire(blocking=False):
        raise HTTPException(429, "A weekly search is already running.")
    try:
        prefs, _ = read_preferences(user["id"])
        return fn(data, prefs)
    except ValueError as err:
        raise HTTPException(422, str(err)) from err
    finally:
        lock.release()


@router.post("/healthy")
def healthy_route(
    data: Profile, response: Response, user: dict = Depends(get_current_user)
):
    return execute(healthy, data, user, response)


@router.post("/diabetes")
def diabetes_route(
    data: Review, response: Response, user: dict = Depends(get_current_user)
):
    return execute(lambda d, p: review("diabetes", d, p), data, user, response)


@router.post("/pcos")
def pcos_route(
    data: Review, response: Response, user: dict = Depends(get_current_user)
):
    return execute(lambda d, p: review("pcos", d, p), data, user, response)
