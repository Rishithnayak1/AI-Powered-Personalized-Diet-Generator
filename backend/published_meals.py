"""Keep published batches separate from reviewed, portioned timetable meals."""
import json
from catalogue import MACROS, EXTRA, SLOTS, require


def append_reviewed(base, root):
    reviews = root / "published_meal_reviews.json"
    if not reviews.exists():
        return base
    data = json.loads(reviews.read_text(encoding="utf-8"))
    recipes = json.loads((root / "publishedRecipes.json").read_text(encoding="utf-8"))
    sources = {r["name"]: r for r in recipes}
    require(len(sources) == len(recipes) and set(data) == set(sources),
            "Published recipe review list mismatch")
    result = list(base)
    ids = {r["food_id"] for r in base}
    names = {r["food_item"].strip().casefold() for r in base}
    for name, review in data.items():
        if review is None:
            continue
        source = sources[name]
        key = review["food_id"]
        require(key.startswith("PUB-") and key not in ids and
                name.strip().casefold() not in names, f"Duplicate or invalid food: {name}")
        require(review["source_url"] == source["url"] and
                review["approved_for_timetable"] is True and
                review["food_category"] in SLOTS and review["diet_type"] in ("veg", "nonveg"),
                f"Unapproved meal: {name}")
        for field in ("primary_ingredient", "portion_evidence", "nutrition_evidence",
                      "sodium_evidence", "added_sugar_basis"):
            require(isinstance(review[field], str) and review[field].strip(),
                    f"{name}: missing {field}")

        def value(field):
            v = review[field]
            require(type(v) in (float, int) and 0 <= v < float("inf"),
                    f"{name}: invalid {field}")
            return v

        grams = value("serving_size_g")
        batch = value("cooked_yield_g")
        require(0 < grams <= batch, f"{name}: invalid cooked portion")
        item = {k: review[k] for k in ("food_id", "food_category", "diet_type",
                                      "primary_ingredient", "added_sugar_basis")}
        item.update(food_item=name, serving_size_g=grams, ingredients=source["ingredients"],
                    preparation_method=source["method"], validation_status="reviewed",
                    carb_basis="Available carbohydrate estimate", added_sugar_proxy=False)
        for nutrient, label in zip(MACROS + EXTRA, ("kcal", "protein_g", "available_carbs_g",
                                                   "fat_g", "fibre_g") + EXTRA):
            field = nutrient + "_per_100g"
            if nutrient in ("soluble_fibre_g", "insoluble_fibre_g") and review.get(field) is None:
                item[field] = item[label + "_per_serving"] = None
                continue
            item[field] = value(field)
            item[label + "_per_serving"] = item[field] * grams / 100
        require(item["calories_per_100g"] > 0 and
                item["added_sugars_g_per_100g"] <= item["total_sugars_g_per_100g"] and
                item["saturated_fat_g_per_100g"] <= item["fats_per_100g"],
                f"{name}: inconsistent nutrition")
        ids.add(key)
        names.add(name.strip().casefold())
        result.append(item)
    return result
