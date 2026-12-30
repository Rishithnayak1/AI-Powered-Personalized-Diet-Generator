"""Shared estimator and clinical review gate for the existing demonstration API.

This consolidates the existing UI assessment factors; it does not establish
medical targets or activate the offline CP-SAT model.
"""
import math
from daily_limits import targets as daily_limits

from personalized_constraint_engine import CONDITION_ALIASES

POLICY_VERSION = "shared-estimator-v1"
ACTIVITY_FACTORS = {"basic": 1.20, "medium": 1.55, "intense": 1.725}
# Preserve existing /api/nutrition/assess factors (not clinical recommendations).
GOAL_ADJUSTMENTS = {
    "weight_loss": -0.10, "weight_gain": 0.10, "muscle_gain": 0.05,
    "muscle_gain_fat_loss": 0.00, "muscle_gain_weight_gain": 0.10,
}
PROTEIN_FACTORS = {
    "weight_loss": 1.2, "weight_gain": 1.2, "muscle_gain": 1.6,
    "muscle_gain_fat_loss": 1.6, "muscle_gain_weight_gain": 1.6,
}
REVIEW_MESSAGE = (
    "This condition requires individualized clinical nutrition review. "
    "POSHIKA has no validated therapeutic nutrient limits for this profile."
)


def normalize(value):
    return value.strip().lower().replace("-", "_").replace(" ", "_")


def condition_key(value):
    value = normalize(value)
    if value not in CONDITION_ALIASES:
        raise ValueError("Invalid health condition")
    return CONDITION_ALIASES[value]


def require_nonclinical(condition):
    if condition_key(condition) != "healthy":
        raise ValueError(REVIEW_MESSAGE)
def _energy_estimates(
    age, sex, height_cm, weight_kg, activity
):
    resting = (
        10 * weight_kg
        + 6.25 * height_cm
        - 5 * age
        + (5 if sex == "male" else -161)
    )

    expenditure = (
        resting * ACTIVITY_FACTORS[activity]
    )

    return resting, expenditure

def estimate(*, age, sex, height_cm, weight_kg,
             activity, goal, condition):

    sex, activity, goal = map(
        normalize, (sex, activity, goal)
    )

    condition = condition_key(condition)

    if sex not in {"male", "female"}:
        raise ValueError("Invalid sex")

    if (
        activity not in ACTIVITY_FACTORS
        or goal not in GOAL_ADJUSTMENTS
    ):
        raise ValueError("Invalid activity level or fitness goal")

    if not all(
        math.isfinite(x) for x in (height_cm, weight_kg)
    ) or not (
        80 <= height_cm <= 250
        and 15 <= weight_kg <= 300
    ):
        raise ValueError(
            "Measurements outside supported input range"
        )

    bmi = weight_kg / (height_cm / 100) ** 2

    category = (
        "Age-specific assessment required" if age < 20 else
        "Underweight" if bmi < 18.5 else
        "Healthy range" if bmi < 25 else
        "Overweight" if bmi < 30 else
        "Obesity range"
    )

    result = {
        "bmi": round(bmi, 1),
        "bmiCategory": category,
        "bmr": None,
        "tdee": None,
        "dailyCalories": None,
        "proteinGrams": None,
        "carbsGrams": None,
        "fatsGrams": None,
        "calculationStatus": "review_required",
        "policy_version": POLICY_VERSION,
        "notes": [
            "Development estimates, not a medical prescription."
        ],
    }

    # Age-specific protection
    if age < 19 or age > 60:

        result["calculationStatus"] = (
            "age_specific_review_required"
        )

        result["notes"].append(
            "Outside POSHIKA's current 19–60 research scope."
        )

        return result

    # Condition-specific assessment
    if condition != "healthy":

        if condition == "diabetes" and bmi >= 18.5:

            resting, expenditure = _energy_estimates(
                age,
                sex,
                height_cm,
                weight_kg,
                activity,
            )

            if resting > 0 and math.isfinite(expenditure):

                result["energy_context"] = {
                    "resting_kcal_estimate": round(resting, 1),
                    "expenditure_kcal_estimate": round(
                        expenditure, 1
                    ),
                    "activity_factor": ACTIVITY_FACTORS[activity],
                    "method": "Mifflin-St Jeor and configured activity factor",
                    "is_intake_target": False,
                }

        result["calculationStatus"] = (
            "clinical_review_required"
        )

        result["notes"].append(REVIEW_MESSAGE)

        return result

    # Underweight protection
    if bmi < 18.5:

        result["notes"].append(
            "Individual nutritional assessment required before automatic planning."
        )

        return result

    # Original healthy-user assessment
    bmr, tdee = _energy_estimates(
        age,
        sex,
        height_cm,
        weight_kg,
        activity,
    )

    adjustment = GOAL_ADJUSTMENTS[goal]
    calories = round(tdee * (1 + adjustment))

    protein = round(
        weight_kg * PROTEIN_FACTORS[goal], 1
    )

    fats = round(calories * .25 / 9)
    remaining = calories - 4 * protein - 9 * fats

    if not 1200 <= calories <= 6000 or remaining <= 0:

        result["notes"].append(
            "Estimated targets are outside the supported software range."
        )

        return result

    result.update(
        bmr=round(bmr, 1),
        tdee=round(tdee, 1),
        dailyCalories=calories,
        dailyLimits=daily_limits(calories),
        proteinGrams=protein,
        carbsGrams=round(remaining / 4),
        fatsGrams=fats,
        calculationStatus="estimated",
        activity_level=activity,
        activity_factor=ACTIVITY_FACTORS[activity],
        goal=goal,
        goal_adjustment_percent=round(
            adjustment * 100, 1
        ),
    )

    result["notes"].append(
        "Existing activity and goal factors are engineering assumptions."
    )

    return result