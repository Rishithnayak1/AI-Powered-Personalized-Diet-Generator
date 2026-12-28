"""Step 4E.5: offline synthetic conflict diagnosis, not a planner.

Never emits selected food IDs, portions or meals. In diagnostic objectives,
selected constraints are removed only to quantify a mathematical conflict.
No reference or portion rule is changed in the production application.
"""
import argparse
from collections import defaultdict
from decimal import Decimal
import hashlib
import json
import math
from pathlib import Path
import re

from ortools.sat.python import cp_model
from benchmark_cpsat import common_pool, make_cases
from catalogue import ROOT, refined
from cpsat_meal_optimizer import (
    ACTIVE_RULES, CORE, COLUMNS, GRID_G, SCALE, _add_reference, _bands,
    _exact_int, _registry_rules,
)
from food_preferences import Preferences, select_foods
from meal_planner import MEALS, PORTIONS, food_key
from personalized_constraint_engine import load_registry, resolve_profile
from pilot_reference import EVIDENCE, load_pilot_evidence

ALL_REFS = tuple(ACTIVE_RULES)
OTHER_REFS = tuple(r for r in ALL_REFS if r != "REF_SODIUM")
MODES = {
    # Standard original model with up to two distinct optional sides.
    "strict_two_sides": (2, ALL_REFS, "satisfy"),
    # Minimize sodium with mandatory macro bands, deliberately ignoring references.
    "sodium_floor_macro": (2, (), "min_sodium"),
    "sodium_floor_other_refs": (2, OTHER_REFS, "min_sodium"),
    # Diagnostic only: remove the synthetic energy lower bound; maximize energy.
    "energy_ceiling_strict_refs": (2, ALL_REFS, "max_energy"),
    # Model-structure sensitivity only; all nutrient/weight rules still enforced.
    "strict_three_sides": (3, ALL_REFS, "satisfy"),
    "strict_four_sides": (4, ALL_REFS, "satisfy"),
    "sodium_floor_three_macro": (3, (), "min_sodium"),
    "sodium_floor_three_other_refs": (3, OTHER_REFS, "min_sodium"),
    "sodium_floor_three_saturated_fat": (3, ("REF_SAT_FAT",), "min_sodium"),
    "sodium_floor_three_added_sugar": (3, ("REF_ADDED_SUGAR",), "min_sodium"),
}


def diagnose_case(case, foods, mode, *, root=ROOT, max_time_seconds=8):
    if mode not in MODES:
        raise ValueError("Unknown diagnostic mode")
    if (isinstance(max_time_seconds, bool) or not isinstance(max_time_seconds, (float,int))
            or not math.isfinite(max_time_seconds) or not .05 <= max_time_seconds <= 60):
        raise ValueError("Bounded diagnostic time required")
    cap_sides, ref_ids, objective = MODES[mode]
    bands = _bands(case["scenario"])
    registry = load_registry(root)
    scope = resolve_profile(case["profile"], case["preferences"], registry)
    result = dict(case_id=case["case_id"], diet=case["diet"], mode=mode,
                  research_only=True, production_enabled=False, clinical_compliance="not_assessed",
                  profile_scope=scope["scope_status"], max_sides=cap_sides,
                  enforced_references=list(ref_ids), removed_energy_lower_bound=objective=="max_energy",
                  solver_status=None, status="profile_review_required", objective=objective,
                  optimum=None, best_bound=None, best_found=None, unit=None,
                  proven_conflict=False, feasible_witness=False)
    if scope["scope_status"] != "research_comparison_only":
        return result
    if case["profile"].get("diet_type") != case["diet"]:
        raise ValueError("Case/profile diet mismatch")
    pool, _, _ = common_pool(foods, case)
    side_pool, _ = select_foods(load_pilot_evidence(root), Preferences.model_validate(case["preferences"]))
    result.update(main_candidates=len(pool), side_candidates=len(side_pool))
    if any(not any(f["food_category"] == slot for f in pool) for slot in MEALS):
        result["status"]="no_eligible_main_for_slot"
        return result
    refs = _registry_rules(registry)
    metrics = CORE + tuple(v[0] for v in ACTIVE_RULES.values())
    model = cp_model.CpModel()
    mains, sides = [], []
    main_slots, slot_side, slot_units, duplicate_mains, duplicate_sides = (
        defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list))
    for i, f in enumerate(pool):
        slot=f["food_category"]
        lo,hi=PORTIONS[slot]
        x=model.new_bool_var(f"main_{i}")
        q=model.new_int_var(0,hi//GRID_G,f"main_units_{i}")
        model.add(q >= lo//GRID_G*x)
        model.add(q <= hi//GRID_G*x)
        rates={k:_exact_int(f[COLUMNS[k]],SCALE*GRID_G//100,COLUMNS[k]) for k in metrics}
        mains.append((f,slot,rates,x,q,hi//GRID_G))
        main_slots[slot].append(x)
        slot_units[slot].append(q)
        duplicate_mains[food_key(f)].append(x)
    for i,f in enumerate(side_pool):
        if f["auto_use"] is not False or f["research_only"] is not True:
            raise ValueError("Only disabled source-matched pilot sides")
        cap=int(Decimal(str(f["serving_g"]))//GRID_G)
        rates={k:_exact_int(f[COLUMNS[k]],SCALE*GRID_G//100,COLUMNS[k]) for k in metrics}
        for slot in MEALS:
            if cap < 1 or slot not in f["eligible_meals"].split("|"):
                continue
            x=model.new_bool_var(f"side_{i}_{slot}")
            q=model.new_int_var(0,cap,f"side_units_{i}_{slot}")
            model.add(q>=x)
            model.add(q<=cap*x)
            sides.append((f,slot,rates,x,q,cap))
            slot_side[slot].append(x)
            slot_units[slot].append(q)
            duplicate_sides[f["food_id"]].append(x)
            pattern=re.compile(f["ingredient_screen"], re.I)
            for main,mslot,_,mx,_,_ in mains:
                if mslot==slot and pattern.search(main["food_item"]+" "+main["ingredients"]):
                    model.add(mx+x<=1)
    for slot in MEALS:
        lo,hi=PORTIONS[slot]
        model.add(sum(main_slots[slot])==1)
        model.add(sum(slot_side[slot])<=1)
        model.add(sum(slot_units[slot])>=lo//GRID_G)
        model.add(sum(slot_units[slot])<=hi//GRID_G)
    for group in (*duplicate_mains.values(),*duplicate_sides.values()):
        model.add(sum(group)<=1)
    model.add(sum(v[3] for v in sides)<=cap_sides)
    totals = {}
    for k in metrics:
        variables=mains+sides
        upper=sum(r[k]*cap for _,_,r,_,_,cap in variables)
        t=model.new_int_var(0,upper,f"total_{k}")
        model.add(t==sum(r[k]*q for _,_,r,_,q,_ in variables))
        totals[k]=t
        if k in bands:
            lo,_,hi=bands[k]
            if not (k=="calories" and objective=="max_energy"):
                model.add(t>=lo)
            model.add(t<=hi)
    for r in ref_ids:
        _add_reference(model,totals,refs[r],ACTIVE_RULES[r][0])
    if objective=="min_sodium":
        model.minimize(totals["sodium"])
        result.update(unit="mg", comparison_threshold=float(refs["REF_SODIUM"]["threshold"]))
    elif objective=="max_energy":
        model.maximize(totals["calories"])
        result.update(unit="kcal", comparison_threshold=bands["calories"][0]/SCALE)
    solver=cp_model.CpSolver()
    solver.parameters.max_time_in_seconds=float(max_time_seconds)
    solver.parameters.num_search_workers=1
    solver.parameters.random_seed=42
    # Default presolve and search improvements permitted in this diagnostic.
    state=solver.solve(model)
    name=solver.status_name(state)
    result.update(solver_status=name, status=name.lower(), solver_seconds=solver.wall_time)
    has_witness=state in (cp_model.OPTIMAL,cp_model.FEASIBLE)
    result["feasible_witness"]=has_witness
    if has_witness:
        # Independently verify the witness using exact source rates, without
        # returning identities or portions. Applies to relaxed diagnoses too.
        chosen_mains=[(f,slot,solver.value(q)*GRID_G) for f,slot,_,x,q,_ in mains if solver.value(x)]
        chosen_sides=[(f,slot,solver.value(q)*GRID_G) for f,slot,_,x,q,_ in sides if solver.value(x)]
        if (len(chosen_mains)!=len(MEALS) or {s for _,s,_ in chosen_mains}!=set(MEALS)
                or len({food_key(f) for f,_,_ in chosen_mains})!=len(MEALS)
                or len(chosen_sides)>cap_sides
                or len({f["food_id"] for f,_,_ in chosen_sides})!=len(chosen_sides)
                or len({slot for _,slot,_ in chosen_sides})!=len(chosen_sides)):
            raise AssertionError("Invalid diagnostic selection")
        for main,slot,grams in chosen_mains:
            lo,hi=PORTIONS[slot]
            attached=[(f,g) for f,s,g in chosen_sides if s==slot]
            if not lo<=grams<=hi or grams%GRID_G or grams+sum(g for _,g in attached)>hi:
                raise AssertionError("Invalid diagnostic portion")
            for f,g in attached:
                if (not 0<g<=f["serving_g"] or g%GRID_G
                        or slot not in f["eligible_meals"].split("|")
                        or re.search(f["ingredient_screen"],main["food_item"]+" "+main["ingredients"],re.I)):
                    raise AssertionError("Invalid diagnostic accompaniment")
        values={k:sum(Decimal(str(f[COLUMNS[k]]))*g/100
                      for f,_,g in chosen_mains+chosen_sides) for k in metrics}
        for k,v in values.items():
            if v*SCALE!=solver.value(totals[k]):
                raise AssertionError("Exact nutrient calculation disagrees with model")
            if k in bands:
                lo,_,hi=bands[k]
                if v*SCALE>hi or (not (k=="calories" and objective=="max_energy") and v*SCALE<lo):
                    raise AssertionError("Diagnostic band violated")
        ref_values={"REF_SODIUM":values["sodium"],
                    "REF_ADDED_SUGAR":4*values["added_sugar"]/values["calories"],
                    "REF_SAT_FAT":9*values["saturated_fat"]/values["calories"]}
        for r in ref_ids:
            threshold=Decimal(str(refs[r]["threshold"]))
            v=ref_values[r]
            if not (v<threshold if refs[r]["operator"]=="<" else v<=threshold):
                raise AssertionError("Diagnostic reference violated")
        result["independent_witness_verified"]=True
        result["side_count"]=len(chosen_sides)
    if objective!="satisfy" and has_witness:
        value=solver.value(totals["sodium" if objective=="min_sodium" else "calories"])
        result["best_found"]=value/SCALE
        result["best_bound"]=solver.best_objective_bound/SCALE
        if state==cp_model.OPTIMAL:
            result["optimum"]=value/SCALE
            if objective=="max_energy":
                result["proven_conflict"]=value < bands["calories"][0]
            else:
                limit=_exact_int(refs["REF_SODIUM"]["threshold"],SCALE,"sodium reference")
                result["proven_conflict"]=value>=limit if refs["REF_SODIUM"]["operator"]=="<" else value>limit
    # No plan, menus, selected food IDs, serving weights or recommended limits.
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=Path("POSHIKA_pilot_conflicts.json"))
    p.add_argument("--time-limit",type=float,default=8)
    selection=p.add_mutually_exclusive_group()
    selection.add_argument("--all-three-side",action="store_true",help="Verify the strict three-side model across all 18 original fixtures")
    selection.add_argument("--remaining-three-side",action="store_true",help="Diagnose sodium floors in the four unresolved three-side fixtures")
    selection.add_argument("--omnivore-reference-isolation",action="store_true",help="Isolate the remaining omnivore reference interaction")
    args=p.parse_args()
    if args.output.exists():
        p.error("Choose a new output file")
    foods=refined()
    cases=make_cases() if args.all_three_side else [c for c in make_cases() if c["fixture"]=="C"]
    modes=["strict_three_sides"] if args.all_three_side else list(MODES)[:6]
    if args.remaining_three_side:
        cases=[c for c in cases if c["diet"] in ("nonveg","omnivore")]
        modes=["sodium_floor_three_macro","sodium_floor_three_other_refs"]
    if args.omnivore_reference_isolation:
        cases=[c for c in cases if c["diet"]=="omnivore"]
        modes=["sodium_floor_three_saturated_fat","sodium_floor_three_added_sugar"]
    results=[]
    for c in cases:
        for mode in modes:
            r=diagnose_case(c,foods,mode,max_time_seconds=args.time_limit)
            results.append(r)
            print(c["case_id"],mode,r["solver_status"],r["optimum"],flush=True)
    report=dict(synthetic_research_only=True,production_enabled=False,clinical_compliance="not_assessed",
                cases=[c["case_id"] for c in cases],modes=modes,records=results,
                dataset_sha256=hashlib.sha256((ROOT/"POSHIKA_270_Refined.csv").read_bytes()).hexdigest(),
                evidence_sha256=hashlib.sha256((ROOT/EVIDENCE).read_bytes()).hexdigest(),
                registry_sha256=hashlib.sha256((ROOT/"personalized_constraints_v2.json").read_bytes()).hexdigest(),
                time_limit_seconds=args.time_limit)
    with args.output.open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2,allow_nan=False)
        f.write("\n")


if __name__=="__main__":
    main()
