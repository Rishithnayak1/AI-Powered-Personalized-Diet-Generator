"""Test the same artificial fixture as the sequential weekly experiment."""
import argparse
import json

from catalogue import refined
from joint_weekly_cpsat import solve_joint_week
from personalized_constraint_engine import CONTEXT_FLAGS


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--diet", choices=("veg", "nonveg", "omnivore"), default="veg")
    parser.add_argument("--mode", choices=("reference_constrained", "macro_only"),
                        default="reference_constrained")
    parser.add_argument("--seconds", type=float, default=30)
    parser.add_argument("--evidence-condition", choices=("diabetes",), default=None)
    args = parser.parse_args()
    bands = {"calories": (1800, 2000, 2200), "protein": (60, 85, 130),
             "carbs": (160, 250, 330), "fats": (35, 60, 95), "fibre": (18, 28, 50)}
    fixture = {"synthetic": True,
               "bands": {k: dict(zip(("min", "target", "max"), v)) for k, v in bands.items()}}
    profile = {"age": 35, "condition": "healthy", "diet_type": args.diet,
               "research_context": {k: False for k in CONTEXT_FLAGS}}
    prefs = {"allergies": [], "excluded": [], "preferred": []}
    result = solve_joint_week(profile, fixture, prefs, foods=refined(), mode=args.mode,
                              max_time_seconds=args.seconds, evidence_condition=args.evidence_condition)
    out = {k: result[k] for k in ("status", "solver_status", "solver_wall_time_s",
                                 "summary", "candidate_count", "joint_weekly_optimality",
                                 "joint_weekly_infeasibility", "clinical_compliance")}
    out["plan_present"] = result["plan"] is not None
    if result["plan"]:
        out["daily_reference_status"] = [
            {"day": d["day"], "checks": {
                x["rule_id"]: x["status"] for x in d["audit"]["checks"]
                if x["rule_id"] in ("REF_SODIUM", "REF_ADDED_SUGAR", "REF_SAT_FAT")
            }} for d in result["plan"]["days"]
        ]
    if args.evidence_condition:
        out["evidence_condition"] = result.get("evidence_condition")
        out["enforced_reference_ids"] = result.get("enforced_reference_ids", [])
        if result["plan"]:
            out["daily_evidence_status"] = [
                {"day": d["day"], "checks": [
                    {"rule_id": c["rule_id"], "status": c["status"]}
                    for c in d["evidence_comparisons"]]}
                for d in result["plan"]["days"]
            ]
    print(json.dumps(out, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
