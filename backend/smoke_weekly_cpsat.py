"""Real-catalogue sequential CP-SAT smoke, reporting outcomes not menus."""
import argparse
import json

from catalogue import refined
from personalized_constraint_engine import CONTEXT_FLAGS
from weekly_cpsat_optimizer import solve_research_week


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--diet", choices=("veg", "nonveg", "omnivore"), default="veg")
    parser.add_argument("--mode", choices=("macro_only", "reference_constrained"),
                        default="reference_constrained")
    args = parser.parse_args()
    # Same explicitly artificial fixture as the existing daily smoke test.
    bands = {"calories": (1800, 2000, 2200), "protein": (60, 85, 130),
             "carbs": (160, 250, 330), "fats": (35, 60, 95), "fibre": (18, 28, 50)}
    scenario = {"synthetic": True,
                "bands": {k: dict(zip(("min", "target", "max"), v)) for k, v in bands.items()}}
    profile = {"age": 35, "condition": "healthy", "diet_type": args.diet,
               "research_context": {k: False for k in CONTEXT_FLAGS}}
    prefs = {"allergies": [], "excluded": [], "preferred": []}
    r = solve_research_week(profile, scenario, prefs, foods=refined(),
                            mode=args.mode, max_time_seconds=5)
    print(json.dumps({k: r[k] for k in (
        "status", "completed_days", "failed_day", "summary", "daily_results",
        "joint_weekly_optimality", "joint_weekly_infeasibility", "clinical_compliance"
    )}, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
