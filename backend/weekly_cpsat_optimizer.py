"""Rolling-horizon weekly CP-SAT research experiment.

Reuses the existing one-day solver; never claims joint weekly optimality or
clinical suitability. Failed partial weeks are not returned as plans.
"""
from collections import Counter
import math

from catalogue import refined
from meal_planner import DAYS, MEALS, PORTIONS, food_key, validate_plan
from personalized_constraint_engine import ROOT, load_registry, resolve_profile

MODES = {"macro_only", "reference_constrained"}
DIET_ALIASES = {"veg": "veg", "vegetarian": "veg", "nonveg": "nonveg",
                "non_veg": "nonveg", "nonvegetarian": "nonveg",
                "non_vegetarian": "nonveg", "omnivore": "omnivore"}
MAX_REPETITIONS = 3
REFERENCE_IDS = ("REF_SODIUM", "REF_ADDED_SUGAR", "REF_SAT_FAT")


def _run_daily_solver(*args, **kwargs):
    # The production application does not need OR-Tools installed.
    from cpsat_meal_optimizer import solve_research_day
    return solve_research_day(*args, **kwargs)


def _diet(profile):
    values = []
    for name in ("diet_type", "dietPreference"):
        if profile.get(name) is not None:
            key = str(profile[name]).strip().lower().replace("-", "_").replace(" ", "_")
            if key not in DIET_ALIASES:
                raise ValueError("Unknown diet")
            values.append(DIET_ALIASES[key])
    if not values or len(set(values)) != 1:
        raise ValueError("Specify one unambiguous diet")
    return values[0]


def _verify_day(selected, available, diet, mode, daily):
    lookup = {f["food_id"]: f for f in available}
    if not isinstance(selected, list) or len(selected) != 4 or {m["meal"] for m in selected} != set(MEALS):
        raise AssertionError("Daily solution must contain each of the four meal slots")
    meals = []
    for meal in selected:
        food = lookup.get(meal["food_id"])
        if (food is None or food["food_category"] != meal["meal"]
                or food["diet_type"] != meal["diet_type"]
                or food["food_id"].startswith("PLAIN")):
            raise AssertionError("Daily solution used an ineligible catalogue food")
        low, high = PORTIONS[meal["meal"]]
        grams = meal["portion_g"]
        if isinstance(grams, bool) or not isinstance(grams, int) or not low <= grams <= high or grams % 25:
            raise AssertionError("Daily solution violated the portion grid")
        meals.append(dict(meal, food_item=food["food_item"]))
    if len({food_key(m) for m in meals}) != 4:
        raise AssertionError("Repeated equivalent dish in a day")
    veg = sum(m["diet_type"] == "veg" for m in meals)
    if (diet == "omnivore" and veg != 2 or diet == "veg" and veg != 4
            or diet == "nonveg" and veg != 0):
        raise AssertionError("Daily diet structure violated")
    audit = daily.get("audit") or {}
    if audit.get("plan_status") != "research_only_not_validated":
        raise AssertionError("Missing independent daily research audit")
    if mode == "reference_constrained":
        statuses = {x["rule_id"]: x["status"] for x in audit.get("checks", [])}
        if any(statuses.get(key) != "within_reference_estimate" for key in REFERENCE_IDS):
            raise AssertionError("Enforced research reference not independently verified")
    return meals


def solve_research_week(profile, scenario, preferences, *, foods=None,
                        mode="reference_constrained", max_time_seconds=5, root=ROOT):
    """Find a week via seven sequential daily solves under one synthetic scenario.

    Equivalent dishes have a maximum of three appearances across the week.
    Local failure can be caused by earlier choices: it is never a proof that
    the joint seven-day model is infeasible. No fallback or relaxation.
    """
    if mode not in MODES:
        raise ValueError("Unknown experimental mode")
    if not isinstance(scenario, dict) or scenario.get("synthetic") is not True:
        raise ValueError("Only an explicitly synthetic research scenario is supported")
    if (isinstance(max_time_seconds, bool) or not isinstance(max_time_seconds, (int, float))
            or not math.isfinite(max_time_seconds) or not .05 <= max_time_seconds <= 60):
        raise ValueError("Invalid per-day solver time limit")
    scope = resolve_profile(profile, preferences, load_registry(root))
    result = {
        "algorithm": "Sequential daily CP-SAT with weekly repetition tracking",
        "experiment_mode": mode, "synthetic_research_only": True,
        "production_enabled": False, "clinical_compliance": "not_assessed",
        "joint_weekly_optimality": "not_assessed",
        "joint_weekly_infeasibility": "not_assessed",
        "status": "profile_review_required", "scope": scope,
        "plan": None, "daily_results": [], "completed_days": 0,
        "failed_day": None, "summary": None,
        "notes": ["Offline synthetic research only; not a diet recommendation.",
                  "Daily solver results do not prove a globally optimal week.",
                  "A partial failure does not establish joint weekly infeasibility.",
                  "No pilot promotion, reference relaxation or missing-data imputation."],
    }
    if scope["scope_status"] != "research_comparison_only":
        return result
    diet = _diet(profile)
    source = list(refined(root) if foods is None else foods)
    if len({f["food_id"] for f in source}) != len(source):
        raise ValueError("Duplicate catalogue ID")
    counts = Counter()
    days = []
    for day in DAYS:
        available = [f for f in source if counts[food_key(f)] < MAX_REPETITIONS]
        daily = _run_daily_solver(profile, scenario, preferences, foods=available,
                                  mode=mode, max_time_seconds=max_time_seconds, root=root)
        result["daily_results"].append({
            "day": day, "status": daily["status"],
            "solver_status": daily.get("solver_status"),
            "solver_wall_time_s": daily.get("solver_wall_time_s"),
            "candidate_count": daily.get("candidate_count"),
        })
        if daily.get("plan") is None or daily.get("solver_status") not in {"OPTIMAL", "FEASIBLE"}:
            result["status"] = "incomplete_week_no_plan"
            result["failed_day"] = day
            return result
        meals = _verify_day(daily["plan"]["meals"], available, diet, mode, daily)
        counts.update(food_key(m) for m in meals)
        if max(counts.values()) > MAX_REPETITIONS:
            raise AssertionError("Weekly repetition limit exceeded")
        days.append({"day": day, "meals": meals, "macro_totals": daily["macro_totals"],
                     "audit": daily["audit"]})
        result["completed_days"] = len(days)

    result["summary"] = validate_plan(days, diet)
    result["status"] = "feasible_research_week"
    result["plan"] = {"diet_type": diet, "days": days}
    return result
