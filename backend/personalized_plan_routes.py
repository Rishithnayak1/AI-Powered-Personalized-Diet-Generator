from review_week import ReviewRanges, review_week, PcosLimits
from pcos_reference import generate_pcos_reference
from food_preferences import read_preferences, compatible

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
import json
import sqlite3

from datetime import datetime, timezone, timedelta
from fastapi import Depends, Response
from fastapi.encoders import jsonable_encoder

from database import get_db
from sessions import get_current_user


from meal_planner import build_weekly_plan
from meal_revision import revise
from typing import Literal

router = APIRouter()


from nutrition_assessment import estimate, normalize as normalize_value


class UserProfile(BaseModel):
    pcos_reference_confirmed: bool = False
    pcos_limits: PcosLimits | None = None
    review_ranges: ReviewRanges | None = None
    age: int = Field(ge=8, le=60)
    sex: str
    height_cm: float = Field(ge=80, le=250)
    weight_kg: float = Field(ge=15, le=300)

    activity_level: str
    goal: str
    diet_type: str
    condition: str = "healthy"


def calculate_nutrition(profile):
    assessment_condition = profile.condition
    if normalize_value(profile.condition) in ("pcos","pcod","pcod/pcos","pcos/pcod"):
        raise ValueError("Use target review with individualized PCOS ranges.")
    result = estimate(age=profile.age, sex=profile.sex,
                      height_cm=profile.height_cm, weight_kg=profile.weight_kg,
                      activity=profile.activity_level, goal=profile.goal,
                      condition=assessment_condition)
    if result["calculationStatus"] != "estimated":
        raise ValueError(" ".join(result["notes"]))
    return {
        "bmr": result["bmr"], "tdee": result["tdee"],
        "activity_level": result["activity_level"],
        "activity_factor": result["activity_factor"],
        "goal": result["goal"],
        "goal_adjustment_percent": result["goal_adjustment_percent"],
        "target_calories": result["dailyCalories"],
        "target_protein": result["proteinGrams"],
        "target_carbs": result["carbsGrams"],
        "target_fats": result["fatsGrams"],
        "policy_version": result["policy_version"],
    }


def build_personalized_response(profile: UserProfile, preferences=None):
    try:
        assessment = calculate_nutrition(profile)

        diet_aliases = {
            "vegetarian": "veg",
            "veg": "veg",
            "non_vegetarian": "nonveg",
            "non_veg": "nonveg",
            "nonveg": "nonveg",
            "omnivore": "omnivore",
        }

        condition_aliases = {
            "healthy": "healthy",
            "diabetic": "diabetes",
            "diabetes": "diabetes",
            "pcod": "pcos",
            "pcos": "pcos",
            "pcod/pcos": "pcos",
            "pcos/pcod": "pcos",
        }

        diet = diet_aliases.get(
            normalize_value(profile.diet_type)
        )

        condition = condition_aliases.get(
            normalize_value(profile.condition)
        )

        if diet is None:
            raise ValueError("Invalid dietary preference")

        if condition is None:
            raise ValueError("Invalid health condition")

        plan = build_weekly_plan(
            preferences=preferences,
            diet_type=diet,
            condition=condition,
            target_calories=assessment["target_calories"],
            target_protein=assessment["target_protein"],
        )
        plan["condition"] = condition

        notices = [
            "Nutritional values are development estimates.",
            "Activity and goal adjustments are configurable "
            "adult starting estimates, not prescriptions.",
            "The planner does not guarantee that every "
            "daily nutrition target is reached.",
        ]

        if condition != "healthy":
            notices.append(
                "Condition-related guidance is preliminary. "
                "Medication, allergies and individual clinical "
                "requirements need separate review."
            )

        return {
            "success": True,
            "message": "Personalized weekly plan generated",
            "assessment": assessment,
            "plan": plan,
            "notices": notices,
        }

    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail=str(error)
        )

# ==========================================
# MEAL PLAN HISTORY
# ==========================================
def save_meal_history(user_id, result):

    # Indian Standard Time
    ist = timezone(timedelta(hours=5, minutes=30))

    created = datetime.now(ist).isoformat()

    payload = json.dumps(
        jsonable_encoder(result),
        sort_keys=True,
        allow_nan=False
    )

    with get_db() as conn:

        conn.execute("BEGIN IMMEDIATE")

        # Retrieve the latest saved plan

        previous = conn.execute("""

            SELECT id, created, payload
            FROM meal_history
            WHERE user_id = ?
            ORDER BY id DESC
            LIMIT 1

        """, (user_id,)).fetchone()

        # Prevent consecutive duplicate plans

        if previous:

            if (
                previous["created"][:10] == created[:10]
                and previous["payload"] == payload
            ):

                return previous["id"]

        # Save the new meal plan

        cursor = conn.execute("""

            INSERT INTO meal_history (
                user_id,
                created,
                payload
            )

            VALUES (?, ?, ?)

        """, (
            user_id,
            created,
            payload
        ))

        # Return the newly generated history ID

        return cursor.lastrowid

# ==========================================
# GENERATE AND AUTOMATICALLY SAVE PLAN
# ==========================================

@router.post("/api/personalized-plan/generate")
def generate_personalized_plan(
    profile: UserProfile,
    user: dict = Depends(get_current_user),
    resume: bool = False,
    mode: Literal[
        "personalized", "reference_menu", "target_review", "pcos_reference"
    ] = "personalized",
):

    prefs, version = read_preferences(user["id"])
    if mode in ("reference_menu", "target_review", "pcos_reference"):

        with get_db() as conn:
            row = conn.execute(
                "SELECT profile_json FROM user_profiles WHERE user_id = ?",
                (user["id"],),
            ).fetchone()

        saved = json.loads(row["profile_json"]) if row else {}

        condition = normalize_value(profile.condition)
        if condition not in ("diabetes","pcos") or saved.get("healthCondition") != condition:
            raise HTTPException(409,"Save a matching profile first.")
        if condition == "pcos" and mode not in ("target_review", "pcos_reference"):
            raise HTTPException(422,"PCOS requires daily ranges.")
        if mode == "pcos_reference" and (condition != "pcos" or not profile.pcos_reference_confirmed):
            raise HTTPException(422,"Confirm eligibility for the PCOS reference menu first.")
        if condition != "pcos" and profile.pcos_limits is not None:
            raise HTTPException(422,"PCOS limits require a PCOS profile.")
        if not 19 <= saved.get("age", 0) <= 60:
            raise HTTPException(
                422,
                "Reference menu is available for the adult profile scope only"
            )

        diet = {
            "vegetarian": "veg",
            "non_vegetarian": "nonveg",
            "omnivore": "omnivore",
        }.get(saved.get("dietPreference"))

        if diet is None:
            raise HTTPException(
                422,
                "Save a valid dietary preference first"
            )

        try:
            if mode == "pcos_reference":
                return {"success": True, "mode": mode,
                        "plan": generate_pcos_reference(saved, diet, prefs)}
            if mode == "target_review":
                if profile.review_ranges is None:
                    raise ValueError("Supply all four daily ranges.")
                from nutrition_assessment import (
                    _energy_estimates,
                    ACTIVITY_FACTORS,
                )

                                # CALCULATE ENERGY EXPENDITURE

                activity = normalize_value(
                    saved["activityLevel"]
                )

                resting, expenditure = _energy_estimates(

                    saved["age"],

                    normalize_value(saved["sex"]),

                    saved["heightCm"],

                    saved["weightKg"],

                    activity,
                )

                # GOAL-BASED MEAL OPTIMIZATION

                plan = review_week(

                    profile.review_ranges,

                    diet,

                    prefs,

                    goal_context=(
                        normalize_value(
                            saved["fitnessGoal"]
                        ),
                        expenditure,
                    ),

                    pcos=(
                        profile.pcos_limits
                        or PcosLimits()
                    )
                    if condition == "pcos"
                    else None,
                )
                plan["energy_context"] = {

                    "resting_kcal_estimate": round(
                        resting, 1
                    ),

                    "expenditure_kcal_estimate": round(
                        expenditure, 1
                    ),

                    "activity_factor":
                        ACTIVITY_FACTORS[activity],

                    "is_intake_target": False,
                }
                                # ===================================
                # PERSONALIZED GOAL EVALUATION
                # ===================================

                goal = normalize_value(
                    saved["fitnessGoal"]
                )

                days = plan["days"]

                average = sum(

                    day["selected_meal_totals"]["calories"]

                    for day in days

                ) / len(days)

                # DAILY ENERGY BALANCE

                delta = round(
                    average - expenditure,
                    1,
                )

                direction = (

                    "below"

                    if delta < 0

                    else "above"

                    if delta > 0

                    else "equal"
                )

                # EXPECTED ENERGY DIRECTION

                expected = {

                    "weight_loss": "below",

                    "weight_gain": "above",

                    "muscle_gain_weight_gain": "above",

                }.get(goal)

                # GOAL EVALUATION RESPONSE

                plan["goal_review"] = {

                    "goal": goal,

                    "average_kcal": round(
                        average,
                        1,
                    ),

                    "difference_kcal": delta,

                    "direction_matches": (

                        direction == expected

                        if expected

                        else None
                    ),
                }

                return {

                    "success": True,

                    "mode": mode,

                    "plan": plan,
                }
            plan = build_weekly_plan(
                diet_type=diet,
                condition="diabetes",
                target_calories=None,
                target_protein=None,
                preferences=prefs,
                seed=None,
                mode="reference_menu",
            )

        except ValueError as exc:

            raise HTTPException(
                422,
                str(exc)
            ) from exc

        assessment = estimate(
            age=saved["age"],
            sex=saved["sex"],
            height_cm=saved["heightCm"],
            weight_kg=saved["weightKg"],
            activity=saved["activityLevel"],
            goal=saved["fitnessGoal"],
            condition="diabetes",
        )

        plan["energy_context"] = assessment.get(
            "energy_context"
        )

        return {
            "success": True,
            "mode": "reference_menu",
            "plan": plan,
        }
    result = build_personalized_response(profile, prefs)
    result["preference_version"] = version

    try:

        # Restore the latest matching meal plan

        if resume:

            with get_db() as conn:

                row = conn.execute("""

                    SELECT id, payload
                    FROM meal_history
                    WHERE user_id = ?
                    ORDER BY id DESC
                    LIMIT 1

                """, (user["id"],)).fetchone()

            if row:

                saved = json.loads(row["payload"])

                if (
                    saved.get("assessment")
                    == result["assessment"]

                    and saved["plan"].get("condition")
                    == result["plan"]["condition"]

                    and saved["plan"].get("diet_type")
                    == result["plan"]["diet_type"]
                    and saved["plan"].get("nutrition_audit", {}).get("audit_version")
                    == result["plan"]["nutrition_audit"]["audit_version"]
                    and saved.get("preference_version", 0) == version
                    and compatible(saved["plan"], prefs)
                ):

                    from food_loader import load_foods
                    from plan_nutrient_audit import audit_week
                    try:
                        saved["plan"]["nutrition_audit"] = audit_week(
                            saved["plan"]["days"], load_foods(),
                            saved["plan"]["target_calories"], saved["plan"]["target_protein"],
                        )
                    except (ValueError, KeyError):
                        saved = None
                    if saved is not None:
                        return {
                            **saved,
                            "history_id": row["id"]
                        }

        # Automatically save newly generated plan

        result["history_id"] = save_meal_history(
            user["id"],
            result
        )

    except sqlite3.Error:

        result["history_failed"] = True

    return result

# ==========================================
# GET ALL SAVED MEAL PLANS
# ==========================================

@router.get("/api/meal-history")
def get_meal_history(
    response: Response,
    user: dict = Depends(get_current_user)
):

    response.headers["Cache-Control"] = "private, no-store"

    with get_db() as conn:

        rows = conn.execute("""

            SELECT id, created
            FROM meal_history
            WHERE user_id = ?
            ORDER BY id DESC

        """, (user["id"],)).fetchall()

    return [
        dict(row) for row in rows
    ]


# ==========================================
# VIEW A PARTICULAR SAVED MEAL PLAN
# ==========================================

@router.get("/api/meal-history/{plan_id}")
def get_saved_meal_plan(
    plan_id: int,
    response: Response,
    user: dict = Depends(get_current_user)
):

    response.headers["Cache-Control"] = "private, no-store"

    with get_db() as conn:

        row = conn.execute("""

            SELECT payload
            FROM meal_history
            WHERE id = ?
            AND user_id = ?

        """, (
            plan_id,
            user["id"]
        )).fetchone()

    if row is None:

        raise HTTPException(
            status_code=404,
            detail="Meal plan not found"
        )

    saved = json.loads(row["payload"])
    if saved.get("plan", {}).get("condition", "healthy") != "healthy":
        saved["notices"] = list(saved.get("notices", [])) + [
            "Historical unvalidated record only. Do not use as a therapeutic plan."
        ]
        saved["clinical_status"] = "review_required"
    return saved


# ==========================================
# DELETE A SAVED MEAL PLAN
# ==========================================

@router.post("/api/meal-history/{plan_id}/delete")
def delete_meal_plan(
    plan_id: int,
    user: dict = Depends(get_current_user)
):

    with get_db() as conn:

        cursor = conn.execute("""

            DELETE FROM meal_history
            WHERE id = ?
            AND user_id = ?

        """, (
            plan_id,
            user["id"]
        ))

        if cursor.rowcount == 0:

            raise HTTPException(
                status_code=404,
                detail="Meal plan not found"
            )

    return {
        "success": True,
        "message": "Meal plan deleted successfully"
    }

    # ==========================================
# MEAL REGENERATION REQUEST MODEL
# ==========================================

class Revision(BaseModel):

    scope: Literal["week", "day", "meal"]

    day: int | None = Field(
        default=None,
        ge=0,
        le=6,
        strict=True
    )

    meal: str | None = None

    model_config = {
        "extra": "forbid"
    }


# ==========================================
# MEAL REGENERATION AND FOOD REPLACEMENT
# ==========================================

@router.post("/api/meal-history/{plan_id}/revise")
def revise_saved_plan(
    plan_id: int,
    change: Revision,
    response: Response,
    user: dict = Depends(get_current_user)
):

    # Validate regeneration request

    if (
        (change.day is not None)
        != (change.scope != "week")

        or

        (change.meal is not None)
        != (change.scope == "meal")
    ):

        raise HTTPException(
            status_code=422,
            detail="Invalid revision scope."
        )

    # Retrieve authenticated user's saved plan

    result = get_saved_meal_plan(
        plan_id,
        response,
        user
    )

    try:

        # Generate updated meal plan
        prefs, version = read_preferences(user["id"])
        if change.scope != "week" and result.get("preference_version", 0) != version:
            raise ValueError("Preferences changed. Reload your weekly plan.")
        result["preference_version"] = version

        result["plan"] = revise(
            result["plan"],
            change.day,
            change.meal, preferences=prefs
        )

        result["message"] = (
            "Updated meal plan saved successfully."
        )

        # Save the revised plan in meal history
        if not compatible(result["plan"], prefs):
            raise ValueError("Excluded food detected. Reload your weekly plan.")

        result["history_id"] = save_meal_history(
            user["id"],
            result
        )

    except ValueError as error:

        raise HTTPException(
            status_code=422,
            detail=str(error)
        )

    except sqlite3.Error as error:

        raise HTTPException(
            status_code=503,
            detail="Unable to save revised meal plan."
        )

    return result