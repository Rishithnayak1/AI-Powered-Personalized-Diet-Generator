"""Read-only Step 4E.6B candidate register; never a production food loader."""
import csv
import hashlib
import json
from decimal import Decimal
from pathlib import Path

from catalogue import ROOT, BASE

REGISTER="recipe_variants_pilot.csv"
EVIDENCE="recipe_variant_indb_evidence.json"
UNAVAILABLE=("candidate_cooked_yield_g","calories_per_100g","protein_per_100g",
             "carbs_per_100g","fats_per_100g","fibre_per_100g","sodium_mg_per_100g",
             "saturated_fat_g_per_100g","added_sugars_g_per_100g")
REVIEW_STATES={"priority_review","identity_review_required"}
REQUIRED_BLOCKERS={"unverified_actual_cooked_yield",
                   "source_preparation_steps_not_present_in_downloaded_table",
                   "quantity_conversion_and_retention_review",
                   "full_composition_and_allergen_review",
                   "all_candidate_nutrients_pending"}

def dec(v):
    if isinstance(v,bool) or v in (None,""):
        raise ValueError("Missing evidence numeric value")
    d=Decimal(str(v))
    if not d.is_finite() or d<0:
        raise ValueError("Invalid evidence numeric value")
    return d


def ids(v):
    return [x.strip() for x in v.split(";") if x.strip()]


def table(path):
    with path.open(newline="",encoding="utf-8-sig") as f:
        dr=csv.DictReader(f)
        if not dr.fieldnames or len(dr.fieldnames)!=len(set(dr.fieldnames)):
            raise ValueError(f"Invalid CSV header: {path.name}")
        rows=list(dr)
        if any(None in r or None in r.values() for r in rows):
            raise ValueError(f"Invalid CSV record: {path.name}")
        return rows


def load_candidates(root=ROOT):
    root=Path(root)
    evidence=json.loads((root/EVIDENCE).read_text(encoding="utf-8"))
    if evidence.get("schema_version")!=1 or evidence.get("research_only") is not True or evidence.get("production_enabled") is not False:
        raise ValueError("Unreviewed source register")
    for name,key in ((BASE,"catalogue_sha256"),(REGISTER,"candidate_csv_sha256")):
        if hashlib.sha256((root/name).read_bytes()).hexdigest()!=evidence.get(key):
            raise ValueError(f"Unreviewed file version: {name}")
    parents=table(root/BASE)
    by_parent={r["food_id"]:r for r in parents}
    if len(parents)!=270 or len(by_parent)!=270:
        raise ValueError("Expected original 270 food release")
    sources=evidence["source_recipes"]
    if len(sources)!=7 or len({x["component_id"] for x in sources})!=7:
        raise ValueError("Expected seven reviewed source comparators")
    lookup={x["component_id"]:x for x in sources}
    expected=set()
    for record in sources:
        if record["review_status"] not in REVIEW_STATES or not REQUIRED_BLOCKERS<=set(record["blockers"]):
            raise ValueError("Source review blockers absent")
        if record["review_status"]=="identity_review_required" and "primary_protein_species_or_mapping_review" not in record["blockers"]:
            raise ValueError("Missing protein identity review blocker")
        if not record["identity_and_preparation_review"] or dec(record["source_servings"])<=0:
            raise ValueError("Missing source review or serving count")
        items=record["ingredients"]
        if not items:
            raise ValueError("Missing source ingredients")
        salt=[i for i in items if i["food_code"]=="G528"]
        if not salt or any(i["standardized_unit"]!="tsp" or dec(i["indb_model_grams_factor"])!=2 for i in salt):
            raise ValueError("Unexpected INDB salt unit or source-model conversion")
        tsp=sum(dec(i["standardized_amount"]) for i in salt)
        if (tsp!=dec(record["source_salt_tsp_batch"]) or tsp*2!=dec(record["source_modeled_salt_g_batch"])
                or tsp*2/dec(record["source_servings"])!=dec(record["source_modeled_salt_g_per_declared_serving"])):
            raise ValueError("Source salt model does not reconcile")
        grams=Decimal(0)
        missing=[]
        for i in items:
            d=dec(i["standardized_amount"])
            factor=i["indb_model_grams_factor"]
            mass=i["indb_modeled_input_g"]
            if factor is None or mass is None:
                if factor is not None or mass is not None:
                    raise ValueError("Partial source input conversion")
                missing.append(i["ingredient_original"])
            elif d*dec(factor)!=dec(mass):
                raise ValueError("Source modeled raw input arithmetic mismatch")
            else:
                grams+=dec(mass)
        if missing!=record["unmapped_ingredients"]:
            raise ValueError("Missing ingredient mapping not disclosed")
        if missing:
            if record["source_modeled_input_mass_g"] is not None or "unmapped_ingredient_or_unit" not in record["blockers"]:
                raise ValueError("Incomplete source input mass must be unknown")
        elif grams!=dec(record["source_modeled_input_mass_g"]):
            raise ValueError("Source raw input mass mismatch")
        for fid in record["parent_food_ids"]:
            if fid not in by_parent or record["component_id"] not in ids(by_parent[fid]["component_ids"]):
                raise ValueError("Parent/component mapping mismatch")
            key=(fid,record["component_id"])
            if key in expected:
                raise ValueError("Duplicate parent/component mapping")
            expected.add(key)
    rows=table(root/REGISTER)
    if len(rows)!=8:
        raise ValueError("Expected eight disabled parent candidate records")
    seen=set()
    for r in rows:
        link=(r["parent_food_id"],r["component_to_review"])
        if link not in expected or link in seen:
            raise ValueError("Unexpected or duplicate variant link")
        seen.add(link)
        parent=by_parent[link[0]]
        src=lookup[link[1]]
        if (r["variant_id"]!="RVC"+link[0]+"_"+link[1] or
                r["parent_food_item"]!=parent["food_item"] or
                r["diet_type"]!=parent["diet_type"] or r["meal_category"]!=parent["food_category"] or
                ids(r["unchanged_parent_components"])!=[c for c in ids(parent["component_ids"]) if c!=link[1]] or
                r["original_component_name"]!=src["original_component_name"] or
                r["indb_recipe_code"]!=src["source_recipe_code"] or r["indb_recipe_name"]!=src["source_recipe_name"] or
                r["source_manual"]!=src["source_manual"] or
                r["candidate_status"]!=src["review_status"] or r["identity_and_preparation_review"]!=src["identity_and_preparation_review"] or
                ids(r["blockers"])!=src["blockers"]):
            raise ValueError("Candidate identity or review mismatch")
        for k in ("source_servings","original_component_salt_g","source_salt_tsp_batch",
                  "source_modeled_salt_g_batch","source_modeled_salt_g_per_declared_serving"):
            if dec(r[k])!=dec(src[k]):
                raise ValueError(f"Candidate source mismatch: {k}")
        v=src["source_modeled_input_mass_g"]
        if (v is None and r["source_modeled_input_mass_g"]!="") or (v is not None and dec(r["source_modeled_input_mass_g"])!=dec(v)):
            raise ValueError("Candidate modeled input mass mismatch")
        if (r["auto_use"]!="false" or r["research_only"]!="true" or r["production_enabled"]!="false"
                or r["candidate_nutrient_status"]!="not_calculated" or any(r[k]!="" for k in UNAVAILABLE)):
            raise ValueError("Candidate nutrients/yield must remain unknown and automatic use disabled")
    if seen!=expected:
        raise ValueError("Candidate mapping incomplete")
    return rows


if __name__=="__main__":
    rows=load_candidates()
    print(f"{len(rows)} candidate records across seven source recipes; all blocked from production.")
