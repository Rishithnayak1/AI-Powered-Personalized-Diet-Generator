"""Step 4E.6A: audit existing composition/recipe ledger against the refined CSV.

Read-only research audit. Does not generate variants, change food data, or
derive nutritional targets. The original refined workbook is an explicit input.
"""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
import math
from pathlib import Path

from catalogue import ROOT, refined
from benchmark_cpsat import common_pool, make_cases

# Existing CSV rates use four decimal decimal places; allow half a final
# displayed unit plus a small numerical tolerance. Ledger entries carry
# spreadsheet floating-point precision.
CSV_TOL = 0.000051
LEDGER_TOL = 1e-7
HEADERS = {
    "Ledger": ("Component ID","Component","Ingredient","Input g","Consumed fraction","Retention code","Composition code"),
    "Components": ("Component ID","Recipe component","Meals using","Method","Edible inputs (g)","Original g","Refined g"),
    "Rates": ("Ingredient","Previous food code","Composition item","Source keys","Original page / ID","Composition methodology","Fibre methodology"),
    "Retention": ("Code","Preparation group","Na","K","Ca","Fe","B12","Folate"),
    "References": ("Key","Reference","Evidence / scope","Source URL"),
}

def number(v, label):
    if isinstance(v,bool) or v is None or v=="":
        raise ValueError(f"Missing or invalid {label}")
    n=float(v)
    if not math.isfinite(n) or n<0:
        raise ValueError(f"Invalid {label}")
    return n


def same(left,right,tol,label):
    if abs(number(left,label)-number(right,label))>tol:
        raise ValueError(f"Reconciliation failed: {label}: {left} != {right}")


def unique(rows,key,label):
    out={}
    for r in rows:
        if not r[key] and r[key]!=0:
            raise ValueError(f"Missing {label} ID")
        if r[key] in out:
            raise ValueError(f"Duplicate {label} ID: {r[key]}")
        out[r[key]]=r
    return out


def workbook_tables(path):
    from openpyxl import load_workbook
    wb=load_workbook(path,read_only=True,data_only=True)
    tables={}
    try:
        for sheet,headers in HEADERS.items():
            if sheet not in wb.sheetnames:
                raise ValueError(f"Workbook missing required sheet {sheet}")
            rows=[]
            started=False
            for row in wb[sheet].values:
                if not started:
                    if tuple(row[1:1+len(headers)])==headers:
                        started=True
                    continue
                if len(row)>1 and row[1] is not None:
                    rows.append(row)
            if not started or not rows:
                raise ValueError(f"Required workbook header or rows missing: {sheet}")
            tables[sheet]=rows
    finally:
        wb.close()
    return tables


def audit(tables, food_rows, focus):
    rates=unique(tables["Rates"],1,"ingredient rate")
    comp=unique(tables["Components"],1,"component")
    retention=unique(tables["Retention"],1,"retention")
    references=unique(tables["References"],1,"reference")
    entries=defaultdict(list)
    rate_keys={}
    for name,rate in rates.items():
        keys={k.strip() for k in rate[4].split(",") if k.strip()}
        if not keys or not keys<=set(references):
            raise ValueError(f"Missing provenance key for {name}")
        rate_keys[name]=keys
    for r in tables["Ledger"]:
        cid,_,ingredient,grams,consumed,ret_code,comp_code=r[1:8]
        if cid not in comp or ingredient not in rates or ret_code not in retention:
            raise ValueError(f"Ledger link missing: {cid}/{ingredient}")
        rate=rates[ingredient]
        if rate[2]!=comp_code:
            raise ValueError(f"Ingredient composition code mismatch: {cid}/{ingredient}")
        g=number(grams,"grams")
        fraction=number(consumed,"consumed fraction")
        na_ret=number(retention[ret_code][3],"sodium retention")
        if fraction>1 or na_ret>1:
            raise ValueError("Unexpected retention or consumed fraction")
        # Existing project methodology: sodium applies consumed fraction and
        # retention factor; saturated fat uses consumed fraction (no additional
        # SFA retention factor was modeled in this release).
        same(r[16],number(rate[16],"sodium rate")*g*fraction*na_ret/100,LEDGER_TOL,f"{cid}/{ingredient} sodium")
        same(r[15],number(rate[15],"SFA rate")*g*fraction/100,LEDGER_TOL,f"{cid}/{ingredient} SFA")
        entries[cid].append(r)
    if set(entries)!=set(comp):
        raise ValueError("Component and ledger coverage mismatch")
    for cid,rows in entries.items():
        same(comp[cid][24],sum(number(r[16],"sodium") for r in rows),LEDGER_TOL,cid+" component sodium")
        same(comp[cid][23],sum(number(r[15],"SFA") for r in rows),LEDGER_TOL,cid+" component SFA")
    output=[]
    seen=set()
    for f in food_rows:
        fid=f["food_id"]
        if not fid or fid in seen:
            raise ValueError("Duplicate or empty food identifier")
        seen.add(fid)
        ids=[x.strip() for x in f["component_ids"].split(";") if x.strip()]
        if not ids or len(ids)!=len(set(ids)) or not set(ids)<=set(entries):
            raise ValueError(f"Invalid component list: {fid}")
        src=[r for cid in ids for r in entries[cid]]
        grams=sum(number(comp[cid][7],"cooked yield") for cid in ids)
        if grams<=0:
            raise ValueError(f"Invalid cooked yield: {fid}")
        same(grams,f["cooked_yield_g"],CSV_TOL,fid+" cooked yield")
        same(grams,f["serving_size_g"],CSV_TOL,fid+" serving size")
        sodium=defaultdict(float)
        sfa=defaultdict(float)
        salt_g=0.
        for r in src:
            name=r[3]
            sodium[name]+=number(r[16],"sodium contribution")
            sfa[name]+=number(r[15],"SFA contribution")
            if name=="salt":
                salt_g+=number(r[4],"salt grams")
        total_na=sum(sodium.values())
        total_sfa=sum(sfa.values())
        same(total_na,f["sodium_mg_per_serving"],CSV_TOL,fid+" sodium per serving")
        same(total_sfa,f["saturated_fat_g_per_serving"],CSV_TOL,fid+" SFA per serving")
        same(salt_g,f["salt_added_g"],CSV_TOL,fid+" salt grams")
        same(total_na*100/grams,f["sodium_mg_per_100g"],CSV_TOL,fid+" sodium per 100g")
        same(total_sfa*100/grams,f["saturated_fat_g_per_100g"],CSV_TOL,fid+" SFA per 100g")
        salt_na=sodium.get("salt",0.)
        oil_sfa=sfa.get("oil",0.)
        ghee_sfa=sfa.get("ghee",0.)
        other_na={k:v for k,v in sodium.items() if k!="salt" and v>0}
        pos_sfa={k:v for k,v in sfa.items() if v>0}
        keys=set().union(*(rate_keys[r[3]] for r in src))
        unconfirmed=[cid for cid in ids if comp[cid][8]=="Project yield estimate"]
        stored={x.strip() for x in f["unconfirmed_yield_component_ids"].split(";") if x.strip()}
        if set(unconfirmed)!=stored:
            raise ValueError(f"Cooked yield uncertainty mismatch: {fid}")
        # Do not call non-salt sodium intrinsic: processed food and condiment
        # sodium may include manufacturing-added salt. Oil is the workbook's
        # existing groundnut-oil retained-fat model.
        out=dict(food_id=fid,food_item=f["food_item"],diet_type=f["diet_type"],
                 meal_category=f["food_category"],component_ids=";".join(ids),ledger_entry_count=len(src),
                 serving_g=round(grams,4),explicit_salt_g=round(salt_g,4),
                 estimated_sodium_mg=round(total_na,4),estimated_sodium_from_explicit_salt_mg=round(salt_na,4),
                 estimated_sodium_from_other_ingredients_mg=round(total_na-salt_na,4),
                 sodium_from_explicit_salt_pct=round(100*salt_na/total_na,2) if total_na else None,
                 largest_other_sodium_ingredient=max(other_na,key=other_na.get) if other_na else None,
                 estimated_saturated_fat_g=round(total_sfa,4),estimated_sfa_from_modeled_oil_g=round(oil_sfa,4),
                 estimated_sfa_from_ghee_g=round(ghee_sfa,4),
                 estimated_sfa_from_other_ingredients_g=round(total_sfa-oil_sfa-ghee_sfa,4),
                 largest_sfa_ingredient=max(pos_sfa,key=pos_sfa.get) if pos_sfa else None,
                 mapped_composition_source_keys=";".join(sorted(keys)),
                 project_estimated_yield_components=";".join(unconfirmed),
                 recipe_evidence_scope=f["recipe_evidence_scope"],
                 unresolved_case_candidate_ids=";".join(sorted(focus.get(fid,[]))),
                 arithmetic_status="reconciled",source_mapping_status="mapped_not_independently_reverified",
                 variant_status="research_candidate_only_not_created",production_enabled=False)
        output.append(out)
    if len(output)!=270:
        raise ValueError(f"Expected all 270 original foods, found {len(output)}")
    return output


def summarize(rows,tables):
    def counts(group):
        return dict(foods=len(group),
                    explicit_salt_positive=sum(r["explicit_salt_g"]>0 for r in group),
                    salt_majority_of_estimated_sodium=sum(r["sodium_from_explicit_salt_pct"] is not None and r["sodium_from_explicit_salt_pct"]>50 for r in group),
                    positive_ghee_sfa=sum(r["estimated_sfa_from_ghee_g"]>0 for r in group),
                    positive_modeled_oil_sfa=sum(r["estimated_sfa_from_modeled_oil_g"]>0 for r in group),
                    top_sfa_ingredients=dict(Counter(r["largest_sfa_ingredient"] or "none" for r in group)),
                    foods_with_project_estimated_yield=sum(bool(r["project_estimated_yield_components"]) for r in group))
    return dict(audit_kind="arithmetic_reconciliation_and_source_mapping_not_independent_validation",
                research_only=True,production_enabled=False,
                ledger_rows=len(tables["Ledger"]),components=len(tables["Components"]),ingredient_rates=len(tables["Rates"]),
                all_foods=counts(rows),
                unresolved_case_candidate_union=counts([r for r in rows if r["unresolved_case_candidate_ids"]]),
                by_diet={d:counts([r for r in rows if r["diet_type"]==d]) for d in ("veg","nonveg")},
                unresolved_cases={case:counts([r for r in rows if case in r["unresolved_case_candidate_ids"].split(";")])
                                  for case in sorted({c for r in rows for c in r["unresolved_case_candidate_ids"].split(";") if c})},
                source_key_resolution="every ingredient rate source key resolves within the workbook reference index",
                yield_status_counts=dict(Counter(r[8] for r in tables["Components"])),
                limitations=["All nutrient values are existing modeled estimates, not laboratory measurements.",
                             "No independent re-verification of all 108 ingredient composition rates or original recipe comparators.",
                             "Non-salt sodium contains intrinsic and potentially processing-added sodium; not assumed intrinsic.",
                             "Oil and ghee saturated-fat values use the existing IFCT fatty-acid-profile percentage as a retained-fat modeling proxy, not direct grams-per-100g chemical equivalence.",
                             "No modifications to recipes, estimated cooked yields, nutrient reference registry, or production planner."])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workbook",type=Path,required=True)
    p.add_argument("--datasets",type=Path,default=ROOT)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    summary_file=args.output.with_suffix(".json")
    if args.output.suffix!=".csv" or args.output.exists() or summary_file.exists():
        p.error("Use a fresh .csv output filename; companion .json must also not exist")
    catalogue=args.datasets/"POSHIKA_270_Refined.csv"
    foods=refined(args.datasets)
    focus=defaultdict(list)
    for case in make_cases():
        if case["fixture"]=="C" and case["diet"] in ("nonveg","omnivore"):
            pool,_,_=common_pool(foods,case)
            for f in pool:
                focus[f["food_id"]].append(case["case_id"])
    with catalogue.open(newline="",encoding="utf-8-sig") as f:
        rows=list(csv.DictReader(f))
    tables=workbook_tables(args.workbook)
    result=audit(tables,rows,focus)
    report=summarize(result,tables)
    report.update(catalogue_sha256=hashlib.sha256(catalogue.read_bytes()).hexdigest(),
                  workbook_sha256=hashlib.sha256(args.workbook.read_bytes()).hexdigest())
    with args.output.open("x",newline="",encoding="utf-8") as f:
        writer=csv.DictWriter(f,fieldnames=list(result[0]))
        writer.writeheader();writer.writerows(result)
    with summary_file.open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2,allow_nan=False);f.write("\n")
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()
