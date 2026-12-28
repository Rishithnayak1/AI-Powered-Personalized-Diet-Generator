"""Reproduce six synthetic CP-SAT smoke trials; no actual meal plans printed."""
import json

from catalogue import refined
from cpsat_meal_optimizer import solve_research_day
from personalized_constraint_engine import CONTEXT_FLAGS


def main():
    bands = {"calories": (1800, 2000, 2200), "protein": (60, 85, 130),
             "carbs": (160, 250, 330), "fats": (35, 60, 95), "fibre": (18, 28, 50)}
    scenario = {"synthetic": True,
                "bands": {k: dict(zip(("min", "target", "max"), v)) for k, v in bands.items()}}
    prefs = {"allergies": [], "excluded": [], "preferred": []}
    foods = refined()
    print("Synthetic research smoke trials only. Not diet recommendations.", flush=True)
    for diet in ("veg", "nonveg", "omnivore"):
        profile = {"age": 35, "condition": "healthy", "diet_type": diet,
                   "research_context": {k: False for k in CONTEXT_FLAGS}}
        for mode in ("macro_only", "reference_constrained"):
            r = solve_research_day(profile, scenario, prefs, foods=foods, mode=mode,
                                   max_time_seconds=5)
            checks = {x["rule_id"]: x for x in r["audit"]["checks"]} if r["audit"] else {}
            print(json.dumps({
                "diet": diet, "mode": mode, "solver_status": r["solver_status"],
                "status": r["status"], "plan_present": bool(r["plan"]),
                "candidate_count": r.get("candidate_count"),
                "solver_wall_time_s": r["solver_wall_time_s"],
                "estimated_sodium_mg": checks.get("REF_SODIUM", {}).get("observed"),
                "enforced_refs": r.get("enforced_reference_ids"),
            }, allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
