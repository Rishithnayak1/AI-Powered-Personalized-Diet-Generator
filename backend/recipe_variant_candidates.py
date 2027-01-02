"""Read-only Step 4E.6B candidate register; never a production food loader."""
import csv
import hashlib
import json
import re
from decimal import Decimal
from pathlib import Path

from catalogue import ROOT, BASE

REGISTER="recipe_variants_pilot.csv"
EVIDENCE="recipe_variant_indb_evidence.json"
RECONCILIATION="recipe_variant_catalogue_reconciliation.json"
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


def _reconciled_links(root, evidence, catalogue_digest):
    """Only accept an explicitly reconciled base release; keep the old hash."""
    if catalogue_digest == evidence.get("catalogue_sha256"):
        return None
    path = root / RECONCILIATION
    if not path.is_file():
        raise ValueError(f"Unreviewed file version: {BASE}")
    review = json.loads(path.read_text(encoding="utf-8"))
    if (review.get("schema_version") != 1
            or review.get("scope") != "historical_research_parent_component_links_only"
            or review.get("research_only") is not True
            or review.get("production_enabled") is not False
            or review.get("reviewed_catalogue_sha256") != evidence.get("catalogue_sha256")
            or review.get("current_catalogue_sha256") != catalogue_digest
            or review.get("candidate_csv_sha256") != evidence.get("candidate_csv_sha256")):
        raise ValueError(f"Unreviewed file version: {BASE}")
    records = review.get("parent_component_checks", [])
    checks = {(r["parent_food_id"], r["component_id"]): r for r in records}
    if len(records) != 8 or len(checks) != 8:
        raise ValueError("Invalid reconciled parent component links")
    return checks


def _verify_reconciled_parent(parent, component_id, original_salt_g, check):
    components = ids(parent["component_ids"])
    ingredients = parent["ingredients"].split(" | ")
    if (check is None or len(components) != len(ingredients)
            or components.count(component_id) != 1
            or components != check.get("component_ids")
            or any(parent[key] != check.get(key)
                   for key in ("food_item", "food_category", "diet_type"))):
        raise ValueError("Reconciled parent identity or component mapping changed")
    component = ingredients[components.index(component_id)]
    if (hashlib.sha256(component.encode("utf-8")).hexdigest()
            != check.get("component_ingredients_sha256")
            or hashlib.sha256(parent["preparation_method"].encode("utf-8")).hexdigest()
            != check.get("preparation_method_sha256")):
        raise ValueError("Compared parent component has changed")
    amounts = re.findall(r"\bsalt (\d+(?:\.\d+)?) g\b", component)
    if (len(amounts) != 1 or dec(amounts[0]) != dec(original_salt_g)
            or dec(check.get("original_component_salt_g")) != dec(original_salt_g)):
        raise ValueError("Compared parent component salt evidence changed")


def load_candidates(root=ROOT):
    root=Path(root)
    evidence=json.loads((root/EVIDENCE).read_text(encoding="utf-8"))
    if evidence.get("schema_version")!=1 or evidence.get("research_only") is not True or evidence.get("production_enabled") is not False:
        raise ValueError("Unreviewed source register")
    catalogue_digest = hashlib.sha256((root / BASE).read_bytes()).hexdigest()
    if hashlib.sha256((root / REGISTER).read_bytes()).hexdigest() != evidence.get("candidate_csv_sha256"):
        raise ValueError(f"Unreviewed file version: {REGISTER}")
    reconciled = _reconciled_links(root, evidence, catalogue_digest)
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
            if reconciled is not None:
                _verify_reconciled_parent(
                    by_parent[fid], record["component_id"],
                    record["original_component_salt_g"], reconciled.get(key))
            expected.add(key)
    if reconciled is not None and set(reconciled) != expected:
        raise ValueError("Reconciled component link set differs from original evidence")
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
