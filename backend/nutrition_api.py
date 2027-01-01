import json
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi import Depends, Response
from sessions import get_current_user
from database import get_db
from auth_routes import check_origin
from fastapi.exception_handlers import (
    request_validation_exception_handler
)
from pydantic import BaseModel, Field
from typing import Literal


app = FastAPI(title="NutriAI Nutrition API", version="1.0.0")


@app.exception_handler(RequestValidationError)
async def validation_handler(
    request: Request,
    exc: RequestValidationError
):
    if request.url.path.startswith("/api/auth/"):
        return JSONResponse(
            status_code=422,
            content={"detail": "Invalid authentication details."}
        )

    return await request_validation_exception_handler(request, exc)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
        "http://localhost:5175",
        "http://127.0.0.1:5175",
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

class UserProfile(BaseModel):
    age: int = Field(ge=8, le=60)
    sex: Literal["male", "female"]
    heightCm: float = Field(ge=80, le=250)
    weightKg: float = Field(ge=15, le=300)
    dietPreference: Literal["vegetarian", "non_vegetarian", "omnivore"]
    healthCondition: Literal["healthy", "diabetes", "pcos"]
    fitnessGoal: Literal[
        "weight_loss", "weight_gain", "muscle_gain",
        "muscle_gain_fat_loss", "muscle_gain_weight_gain"
    ]
    activityLevel: Literal["basic", "medium", "intense"]


@app.get("/")
def home():
    return {"application": "NutriAI", "status": "running"}


@app.get("/api/health")
def health():
    return {"status": "healthy"}


@app.post(
    "/api/nutrition/assess",
    dependencies=[
        Depends(get_current_user),
        Depends(check_origin)
    ]
)
def assess_nutrition(profile: UserProfile):
    from nutrition_assessment import estimate

    return estimate(age=profile.age, sex=profile.sex,
                    height_cm=profile.heightCm, weight_kg=profile.weightKg,
                    activity=profile.activityLevel, goal=profile.fitnessGoal,
                    condition=profile.healthCondition)


from food_routes import router as food_router
app.include_router(food_router)
from meal_plan_routes import router as meal_plan_router
app.include_router(
    meal_plan_router,
    dependencies=[
        Depends(get_current_user),
        Depends(check_origin)
    ]
)
from personalized_plan_routes import router as personalized_router
app.include_router(
    personalized_router,
    dependencies=[
        Depends(get_current_user),
        Depends(check_origin)
    ]
)
from database import init_db
from auth_routes import router as auth_router

init_db()
app.include_router(auth_router)
from progress import router as progress_router
app.include_router(progress_router)
from fastapi import HTTPException
from food_loader import load_foods
from food_preferences import Preferences, initialize, read_preferences, save_preferences, clean, matcher

initialize()

from recorded_timetable import initialize_recorded_timetables
from recorded_timetable_routes import router as recorded_timetable_router
initialize_recorded_timetables()
app.include_router(recorded_timetable_router)
from chatbot import router as chatbot_router
app.include_router(chatbot_router)


@app.get("/api/profile/food-preferences")
def get_preferences(response: Response, user: dict = Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store"
    return read_preferences(user["id"])[0]


@app.post("/api/profile/food-preferences", dependencies=[Depends(check_origin)])
def update_preferences(settings: Preferences, response: Response, user: dict = Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store"
    foods = load_foods()
    for field in ("allergies", "excluded", "preferred"):
        for name in getattr(settings, field):
            match = matcher(name, field == "allergies", field == "preferred")
            if not any(match(clean(("" if field == "preferred" else f["food_item"] + " ") +
                                   f["ingredients"])) for f in foods):
                raise HTTPException(422, f'No recipe matches "{name}". Check spelling. Changes were not saved.')
    save_preferences(user["id"], settings)
    return settings


@app.get("/api/profile")
def load_profile(
    response: Response,
    user: dict = Depends(get_current_user)
):

    response.headers["Cache-Control"] = "no-store"

    with get_db() as conn:
        record = conn.execute("""
            SELECT profile_json
            FROM user_profiles
            WHERE user_id = ?
        """, (user["id"],)).fetchone()

    if not record:
        return {"success": True, "profile": None}

    saved = json.loads(record["profile_json"])
    if saved.get("healthCondition") not in ("healthy", "diabetes", "pcos"):
        # Reopen onboarding without rewriting a retired condition as healthy.
        return {"success": True, "profile": None, "profile_update_required": True}
    return {"success": True, "profile": UserProfile.model_validate(saved)}


@app.post("/api/profile")
def save_profile(
    profile: UserProfile,
    request: Request,
    response: Response,
    user: dict = Depends(get_current_user)
):

    check_origin(request)

    with get_db() as conn:
        conn.execute("""
            INSERT INTO user_profiles (
                user_id,
                profile_json
            )
            VALUES (?, ?)

            ON CONFLICT(user_id)
            DO UPDATE SET
                profile_json = excluded.profile_json,
                updated_at = CURRENT_TIMESTAMP

        """, (
            user["id"],
            profile.model_dump_json()
        ))

    response.headers["Cache-Control"] = "no-store"

    return {
        "success": True,
        "message": "Profile saved successfully",
        "profile": profile
    }


from condition_review import ConditionReviewRequest, review_condition
from condition_conflict_engine import ConditionConflictRequest, review_conflicts


@app.post("/api/nutrition/condition-review",
          dependencies=[Depends(get_current_user), Depends(check_origin)])
def nutrition_condition_review(request: ConditionReviewRequest, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return review_condition(request)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))
    except OSError as error:
        raise HTTPException(status_code=503, detail="Condition review data unavailable") from error


@app.post("/api/nutrition/condition-conflicts",
          dependencies=[Depends(get_current_user), Depends(check_origin)])
def nutrition_condition_conflicts(request: ConditionConflictRequest, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    return review_conflicts(request)


@app.get("/api/nutrition/constraint-readiness")
def nutrition_constraint_readiness(response: Response, condition: str = "healthy",
                                   user: dict = Depends(get_current_user)):
    from constraint_readiness import constraint_readiness
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return constraint_readiness(condition)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))
    except OSError as error:
        raise HTTPException(status_code=503, detail="Constraint data unavailable") from error


from diabetes_demo import DemoRequest, run_demo
from threading import Lock

_run_lock = Lock()
@app.post("/api/nutrition/diabetes-demo",
             dependencies=[Depends(get_current_user), Depends(check_origin)])
def nutrition_diabetes_demo(request: DemoRequest, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    if not _run_lock.acquire(blocking=False):
        raise HTTPException(429, "A demonstration is already running. Try again shortly.")
    try:
        return run_demo(request.scenario)
    except ModuleNotFoundError as exc:
        if exc.name and exc.name.startswith("ortools"):
            raise HTTPException(503, "Demonstration solver is not installed.") from exc
        raise
    except (OSError, ValueError, AssertionError, KeyError) as exc:
        raise HTTPException(503, "Demonstration verification unavailable.") from exc
    finally:
        _run_lock.release()
