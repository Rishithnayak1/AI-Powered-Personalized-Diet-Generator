"""Run from project root: python3 backend/benchmark_portions.py --output results.csv"""
import argparse
import csv
from pathlib import Path
from statistics import mean

from food_loader import load_foods, load_supplementary_foods
from meal_planner import build_weekly_plan
from portion_optimizer import optimize_day, KEYS


def run(output):
    main=load_foods()
    pilot=load_supplementary_foods()
    print(f"Main meals: {len(main)}; pilot sides: {len(pilot)}",flush=True)
    rows=[]
    for diet in ("veg","nonveg","omnivore"):
        for kcal,protein in ((1600,65),(2000,100),(2400,130)):
            for seed in (1,2,3,4,42):
                week=build_weekly_plan(diet_type=diet,condition="healthy",
                                       target_calories=kcal,target_protein=protein,seed=seed)
                for d in week["days"]:
                    r=optimize_day(d,main,pilot,kcal,protein)
                    record=dict(diet=diet,seed=seed,day=d["day"],
                                menu="|".join(f'{m["food_id"]}@{m["portion_g"]}' for m in d["meals"]),
                                targets_kcal=kcal,targets_protein=protein,
                                targets_carbs=r["goals"]["carbs"],targets_fats=r["goals"]["fats"],
                                sodium_reference_mg=r["sodium_reference_mg"],
                                known_added_sugar_missing_ids="|".join(r["known_added_sugar_missing_ids"]))
                    for mode in ("baseline","main_only","with_pilot"):
                        trial=r[mode]
                        record[mode+"_cost"]=trial["cost"]
                        record[mode+"_portion_g"]="|".join(str(g) for g in trial["grams"])
                        record[mode+"_side"]=trial["side_id"] or ""
                        record[mode+"_side_g"]=trial["side_g"]
                        record[mode+"_slot"]=trial["slot"] or ""
                        record.update({mode+"_"+k:v for k,v in trial["values"].items()})
                    rows.append(record)
            print(diet,kcal,"complete",flush=True)
    with output.open("x",encoding="utf-8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    distinct=list({(r["diet"],r["targets_kcal"],r["targets_protein"],r["menu"]):r for r in rows}.values())
    for label,group in (("all",rows),("distinct",distinct)):
        print(label,len(group))
        for mode in ("baseline","main_only","with_pilot"):
            print(mode,"cost",round(mean(r[mode+"_cost"] for r in group),4),
                  "improved",sum(r[mode+"_cost"]<r["baseline_cost"]-1e-9 for r in group),
                  "side used",sum(bool(r[mode+"_side"]) for r in group),
                  "sodium mg",round(mean(r[mode+"_sodium_mg"] for r in group),2),
                  "sodium >= reference",sum(r[mode+"_sodium_mg"]>=r["sodium_reference_mg"] for r in group))
            print("  MAEs",*[round(mean(abs(r[mode+"_"+k]-r["targets_"+("kcal" if k=="calories" else k)]) for r in group),3)
                              for k in KEYS[:4]],"fibre mean",round(mean(r[mode+"_fibre"] for r in group),3))
    print("Research simulation only. No application or saved plan is changed.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,default=Path("portion_benchmark.csv"))
    run(p.parse_args().output)
