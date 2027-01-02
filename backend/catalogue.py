"""Read POSHIKA catalogue releases. Pilot sides never enter the meal pool."""
import csv
import math
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "datasets"
BASE = "POSHIKA_270_Refined.csv"
PILOT = "supplementary_foods_pilot.csv"
ADDITIONS = "POSHIKA_approved_additions.csv"
MACROS = ("calories", "protein", "carbs", "fats", "fibre")
EXTRA = ("total_sugars_g", "added_sugars_g", "saturated_fat_g", "sodium_mg",
         "potassium_mg", "calcium_mg", "iron_mg", "vitamin_b12_ug", "folate_ug",
         "soluble_fibre_g", "insoluble_fibre_g")
OPTIONAL = {"added_sugars_g", "soluble_fibre_g", "insoluble_fibre_g"}
SLOTS = ("breakfast", "lunch", "snacks", "dinner")
COUNTS = {(diet, slot): count for diet, counts in
          [("veg", (37,43,34,36)), ("nonveg", (12,45,28,35))]
          for slot, count in zip(SLOTS, counts)}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_table(path, size, width, required):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames or []
        require(len(fields) == len(set(fields)) == width and required <= set(fields),
                f"{path.name}: invalid column schema")
        rows = list(reader)
    if size is not None:
        require(len(rows) == size, f"{path.name}: expected {size} rows")
    seen = set()
    for n, row in enumerate(rows, 2):
        require(None not in row and None not in row.values(), f"{path.name}:{n}: bad row")
        key = row["food_id"]
        require(key and key.strip() == key and key not in seen and all(row[k].strip()
                for k in ("food_item", "ingredients", "preparation_method")),
                f"{path.name}:{n}: missing fields or duplicate ID")
        seen.add(key)
    return rows


def number(row, key, optional=False):
    raw = row.get(key)
    if optional and raw == "":
        return None
    require(raw is not None, f"Missing column {key}")
    value = float(raw)
    require(math.isfinite(value) and value >= 0, f"{row['food_id']}: invalid {key}")
    return value


COMMON = {"food_id", "food_item", "food_category", "diet_type", "ingredients",
          "preparation_method", "validation_status", "carb_basis"}


PROXY_PREFIX = "Official generic food proxy"

def added_sugar_reference_rate(food):
    """Conservative bound within the estimated catalogue, not measured composition."""
    point = food.get("added_sugars_g_per_100g")
    if point in (None, ""):
        return None
    return food.get("total_sugars_g_per_100g") if food.get("added_sugar_proxy") else point


def _name_key(name):
    return re.sub(r"[\W_]+", "", name.casefold())


def _approved_additions(root, base_rows):
    """A separate release file for reviewed, complete meal entries."""
    path = root / ADDITIONS
    if not path.exists():
        return []
    required = set(base_rows[0])
    rows = read_table(path, None, len(required), required)
    ids = {r["food_id"].casefold() for r in base_rows}
    names = {_name_key(r["food_item"]) for r in base_rows}
    for row in rows:
        key = row["food_id"]
        name = _name_key(row["food_item"])
        require(key.casefold() not in ids and name and name not in names,
                f"{key}: duplicate meal ID or name")
        require(not key.upper().startswith("PLAIN") and not key.upper().endswith("-HS1"),
                f"{key}: reserved ID")
        require((row["diet_type"], row["food_category"]) in COUNTS,
                f"{key}: invalid diet or meal category")
        require(row["validation_status"] == "Reference-based computational estimate",
                f"{key}: unsupported validation status")
        for field in ("recipe_reference", "nutrition_source", "yield_method",
                      "primary_ingredient"):
            require(row[field].strip(), f"{key}: missing {field}")
        # Unknown added salt must not be treated as zero by the half-salt variant.
        number(row, "salt_added_g")
        ids.add(key.casefold())
        names.add(name)
    return rows


def refined(root=ROOT):
    root = Path(root)
    rows = read_table(root / BASE, 270, 81, COMMON | {"serving_size_g"})
    require(Counter((r["diet_type"], r["food_category"]) for r in rows) == COUNTS,
            "Unexpected diet or meal split")
    rows += _approved_additions(root, rows)
    result = []
    for row_index, r in enumerate(rows):
        require(r["carb_basis"] == "Available carbohydrate estimate" and
                not r["food_id"].startswith("PLAIN"), "Invalid main food basis or ID")
        g = number(r, "serving_size_g")
        require(g > 0, "Invalid serving weight")
        item = {k:r[k] for k in sorted(COMMON)}
        item["primary_ingredient"] = r.get("primary_ingredient", "").strip().lower()
        item["serving_size_g"] = g
        for name, label in zip(MACROS + EXTRA, ("kcal", "protein_g", "available_carbs_g",
                                               "fat_g", "fibre_g") + EXTRA):
            k, s = name+"_per_100g", label+"_per_serving"
            # Only supplementary releases may declare missing total sugar or B12.
            # Existing base completeness is unchanged, and both units must agree.
            declared = set(r.get("missing_nutrients", "").split(";"))
            optional = name in OPTIONAL or (
                row_index >= 270
                and name in {"total_sugars_g", "vitamin_b12_ug"}
                and name in declared
            )
            v, w = number(r,k,optional), number(r,s,optional)
            require((v is None and w is None) or (v is not None and w is not None and
                    abs(v*g/100-w) < .002), f"{r['food_id']}: serving mismatch for {k}")
            item[k], item[s] = v, w
        item["added_sugar_basis"] = r.get("added_sugar_basis", "")
                # ======================================
        # OPTIONAL REDUCED-SALT RECIPE VARIANT
        # ======================================

        import os

        if os.getenv("POSHIKA_HALF_SALT") == "1":

            salt = float(
                r["salt_added_g"] or 0
            )

            pattern = r"\bsalt (\d+(?:\.\d+)?) g\b"

            amounts = re.findall(
                pattern,
                item["ingredients"]
            )

            total = sum(
                map(float, amounts)
            )

            if (

                salt > 0

                and total > 0

                and abs(total - salt) < 0.01

                and item["sodium_mg_per_serving"]
                >= 393 * salt

            ):

                item["ingredients"] = re.sub(

                    pattern,

                    lambda m: (
                        f"salt {float(m[1]) / 2:g} g"
                    ),

                    item["ingredients"]
                )

                # Separate identity for modified recipes

                item["food_id"] += "-HS1"

                item["food_item"] += (
                    " (half added salt)"
                )

                item["preparation_method"] += (

                    " Use the listed reduced salt amounts."
                    " Keep cooked yield unchanged."
                )

                # Recalculate estimated sodium based
                # on the reduction in added salt.

                item["sodium_mg_per_serving"] -= (

                    390 * min(total, salt) / 2
                )

                item["sodium_mg_per_100g"] = (

                    item["sodium_mg_per_serving"]

                    * 100

                    / g
                )
        item["added_sugar_proxy"] = item["added_sugar_basis"].startswith(PROXY_PREFIX)
        if item["added_sugar_proxy"]:
            require(item["added_sugars_g_per_100g"] is not None and
                    item["total_sugars_g_per_100g"] is not None and
                    item["added_sugars_g_per_100g"] <= item["total_sugars_g_per_100g"],
                    f"{r['food_id']}: invalid sugar proxy")
        result.append(item)
    require(len({r["food_id"] for r in result}) == len(result),
            "Duplicate resulting meal ID")
    return result


def pilot(root=ROOT):
    rows = read_table(root / PILOT, 7, 34, COMMON |
                      {"auto_use", "eligible_meals", "source_cup_g", "serving_g"})
    require({r["food_id"] for r in rows} == {f"PLAIN{n:03}" for n in range(1,8)},
            "Unknown pilot IDs")
    for r in rows:
        g = number(r, "serving_g")
        require(r["auto_use"] == "false" and r["validation_status"] == "prepared_reference_only"
                and r["food_category"] == "supplementary" and r["diet_type"] == "veg"
                and r["carb_basis"] == "Carbohydrate by difference includes fibre"
                and set(r["eligible_meals"].split("|")) <= set(SLOTS)
                and 0 < 2*g == number(r, "source_cup_g"), "Invalid pilot metadata")
        r.update(auto_use=False, serving_g=g, source_cup_g=2*g)
        for name in MACROS:
            k = name+"_per_100g"
            s = name+("_per_serving" if name=="calories" else "_g_per_serving")
            v,w = number(r,k),number(r,s)
            require(abs(v*g/100-w)<.000001, "Incorrect pilot serving nutrient")
            r[k],r[s] = v,w
    return rows


if __name__ == "__main__":
    mains, sides = refined(), pilot()
    print(f"{len(mains)} main meals | {len(sides)} pilot sides | automatic sides disabled")
