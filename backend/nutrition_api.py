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
    healthCondition: Literal["healthy", "diabetes", "thyroid", "pcos"]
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
    bmi = profile.weightKg / ((profile.heightCm / 100) ** 2)

    if profile.age < 18:
        return {
            "bmi": round(bmi, 1),
            "bmiCategory": "Age-specific assessment required",
            "bmr": None,
            "tdee": None,
            "dailyCalories": None,
            "proteinGrams": None,
            "carbsGrams": None,
            "fatsGrams": None,
            "calculationStatus": "age_specific_review_required",
            "notes": [
                "BMI requires age- and sex-specific interpretation.",
                "Adult calorie formulas are not applied below age 18."
            ]
        }

    if profile.age < 20:
        category = "Age-specific assessment required"
    elif bmi < 18.5:
        category = "Underweight"
    elif bmi < 25:
        category = "Healthy range"
    elif bmi < 30:
        category = "Overweight"
    else:
        category = "Obesity range"

    bmr = (
        10 * profile.weightKg
        + 6.25 * profile.heightCm
        - 5 * profile.age
        + (5 if profile.sex == "male" else -161)
    )

    activity_factors = {
        "basic": 1.2,
        "medium": 1.55,
        "intense": 1.725
    }

    goal_factors = {
        "weight_loss": 0.90,
        "weight_gain": 1.10,
        "muscle_gain": 1.05,
        "muscle_gain_fat_loss": 1.00,
        "muscle_gain_weight_gain": 1.10
    }

    tdee = bmr * activity_factors[profile.activityLevel]
    goal_factor = goal_factors[profile.fitnessGoal]

    notes = [
        "These values are preliminary estimates, not medical advice.",
        "Activity and goal factors are initial planning assumptions."
    ]

    if profile.fitnessGoal == "weight_loss" and bmi < 18.5:
        goal_factor = 1.0
        notes.append("No calorie deficit assigned at BMI below 18.5.")

    calories = round(tdee * goal_factor)

    muscle_goals = {
        "muscle_gain",
        "muscle_gain_fat_loss",
        "muscle_gain_weight_gain"
    }

    protein = round(
        profile.weightKg
        * (1.6 if profile.fitnessGoal in muscle_goals else 1.2)
    )

    fats = round(calories * 0.25 / 9)
    remaining = calories - protein * 4 - fats * 9

    if remaining < 0:
        return {
            "bmi": round(bmi, 1),
            "bmiCategory": category,
            "bmr": round(bmr, 1),
            "tdee": round(tdee, 1),
            "dailyCalories": None,
            "proteinGrams": None,
            "carbsGrams": None,
            "fatsGrams": None,
            "calculationStatus": "review_required",
            "notes": notes + ["Macronutrient allocation requires review."]
        }

    if profile.healthCondition != "healthy":
        notes.append(
            "Condition-specific nutritional adjustments are not yet implemented."
        )

    return {
        "bmi": round(bmi, 1),
        "bmiCategory": category,
        "bmr": round(bmr, 1),
        "tdee": round(tdee, 1),
        "dailyCalories": calories,
        "proteinGrams": protein,
        "carbsGrams": round(remaining / 4),
        "fatsGrams": fats,
        "calculationStatus": "estimated",
        "notes": notes
    }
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

    return {
        "success": True,
        "profile": (
            UserProfile.model_validate_json(
                record["profile_json"]
            )
            if record else None
        )
    }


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
