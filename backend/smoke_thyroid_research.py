"""Print only synthetic feasibility and evidence comparison statuses."""
import argparse
import json

from personalized_constraint_engine import CONTEXT_FLAGS
from thyroid_reference import solve_thyroid_research_week


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--diet", choices=("veg", "nonveg", "omnivore"), default="veg")
    p.add_argument("--reference-sex", choices=("male", "female"), required=True)
    p.add_argument("--subtype", choices=("hypothyroidism", "hyperthyroidism"), required=True)
    p.add_argument("--seconds", type=float, default=30)
    args = p.parse_args()
    fixture = {"synthetic": True, "bands": {
        k: dict(zip(("min", "target", "max"), v))
        for k, v in {"calories": (1800, 2000, 2200), "protein": (60, 85, 130),
                     "carbs": (160, 250, 330), "fats": (35, 60, 95),
                     "fibre": (18, 28, 50)}.items()}}
    profile = {"age": 35, "condition": "healthy", "diet_type": args.diet,
               "research_context": {k: False for k in CONTEXT_FLAGS}}
    prefs = {"allergies": [], "excluded": [], "preferred": []}
    r = solve_thyroid_research_week(profile, fixture, prefs,
        subtype=args.subtype, reference_context={"age": 35, "reference_sex": args.reference_sex},
        max_time_seconds=args.seconds)
    out = {k: r.get(k) for k in ("status", "solver_status", "summary", "candidate_count",
                                  "population_reference_scope", "thyroid_subtype_label",
                                  "iodine_constraint", "medication_timing_enforced", "clinical_compliance")}
    if r["plan"]:
        out["daily_reference_status"] = [
            {"day": d["day"], "checks": {c["nutrient"]: c["status"]
             for c in d["condition_target_comparison"]["checks"]}}
            for d in r["plan"]["days"]]
    print(json.dumps(out, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
