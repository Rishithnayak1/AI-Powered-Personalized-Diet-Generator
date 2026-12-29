"""Isolated synthetic timetable demo. Never reads patient profiles or saves plans."""
from collections import Counter
from typing import Literal

from pydantic import BaseModel, ConfigDict

from catalogue import refined
from food_preferences import Preferences, select_foods
from joint_weekly_cpsat import solve_joint_week
from meal_planner import DAYS, MEALS, food_key
from personalized_constraint_engine import CONTEXT_FLAGS


CASE = {
    "vegetarian": ("veg", [], []),
    "omnivore": ("omnivore", [], []),
    "vegetarian_exclusions": ("veg", ["peanut"], ["mushroom"]),
}
REFS = ("REF_SODIUM", "REF_ADDED_SUGAR", "REF_SAT_FAT", "REF_DIAB_FIBRE")


class DemoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenario: Literal["vegetarian", "omnivore", "vegetarian_exclusions"]


def demo_inputs(scenario):
    diet, allergies, excluded = CASE[scenario]
    profile = {"age": 35, "condition": "healthy", "diet_type": diet,
               "research_context": {k: False for k in CONTEXT_FLAGS}}
    # Fixed software test data inherited from smoke_joint_weekly_cpsat.
    # These are not estimated from, or assigned to, the signed-in user.
    bands = {"calories": (1800, 2000, 2200), "protein": (60, 85, 130),
             "carbs": (160, 250, 330), "fats": (35, 60, 95), "fibre": (18, 28, 50)}
    fixture = {"synthetic": True, "bands": {
        k: dict(zip(("min", "target", "max"), v)) for k, v in bands.items()}}
    prefs = {"allergies": list(allergies), "excluded": list(excluded), "preferred": []}
    # Arbitrary software fixture bound, not a clinical target.
    meal_test = {"target_origin": "synthetic_research", "targets": [
        {"meal": "breakfast", "carb_basis": "available_carbohydrate_estimate",
         "maximum": 120}]}
    return profile, fixture, prefs, meal_test


def run_demo(scenario):
    profile, fixture, prefs, meal_test = demo_inputs(scenario)
    foods = refined()
    result = solve_joint_week(
        profile, fixture, prefs, foods=foods, mode="reference_constrained",
        max_time_seconds=30, evidence_condition="diabetes",
        meal_carb_experiment=meal_test,
    )
    out = {"scenario": scenario, "synthetic_research_only": True,
           "personalized": False, "clinical_compliance": "not_assessed",
           "status": result["status"], "solver_status": result["solver_status"],
           "candidate_count": result["candidate_count"], "timetable": None,
           "checks": None}
    if result["plan"] is None:
        return out
    if result["status"] != "feasible_joint_research_week":
        raise AssertionError("Unexpected solver plan status")
    if result["synthetic_research_only"] is not True or result["production_enabled"] is not False:
        raise AssertionError("Unexpected solver scope")
    days = result["plan"]["days"]
    if [d["day"] for d in days] != list(DAYS):
        raise AssertionError("Invalid demo week")
    available = {f["food_id"]: f for f in select_foods(
        foods, Preferences.model_validate(prefs))[0]}
    counts = Counter()
    timetable = []
    for day in days:
        if len(day["meals"]) != 4 or set(m["meal"] for m in day["meals"]) != set(MEALS):
            raise AssertionError("Invalid demo meal slots")
        checks = {x["rule_id"]: x["status"] for x in
                  day["audit"]["checks"] + day["evidence_comparisons"]}
        if not all(checks.get(r) == "within_reference_estimate" for r in REFS):
            raise AssertionError("Demo reference check failed")
        if day["meal_carbohydrate_comparison"]["comparison_status"] != "within_all_supplied_bounds_estimate":
            raise AssertionError("Demo meal bound check failed")
        names = {}
        diets = Counter()
        for meal in day["meals"]:
            row = available[meal["food_id"]]
            if row["food_category"] != meal["meal"]:
                raise AssertionError("Demo slot mismatch")
            diets[row["diet_type"]] += 1
            names[meal["meal"]] = row["food_item"]
            counts[food_key(row)] += 1
        if (profile["diet_type"] == "omnivore" and diets != {"veg": 2, "nonveg": 2}
                or profile["diet_type"] == "veg" and diets != {"veg": 4}):
            raise AssertionError("Demo diet mix mismatch")
        # An illustrative timetable only: no servings, personal calorie
        # targets, doses, or nutrition recommendation is returned to the UI.
        timetable.append({"day": day["day"], "meals": names})
    if max(counts.values()) > 3:
        raise AssertionError("Demo variety check failed")
    out.update(timetable=timetable, checks={
        "complete_days": len(days), "total_meals": sum(counts.values()),
        "max_repetitions": max(counts.values()), "reference_checks_passed": True,
        "synthetic_meal_bound_passed": True, "ingredient_text_filter_passed": True,
        "diet_mix_passed": True})
    return out
