"""Opt-in strict non-vegetarian healthy preview. Original handlers are unchanged."""

import csv
import json
import math
import os
from pathlib import Path
from typing import Literal
from collections import Counter

import catalogue
from fastapi import Depends, Response
from weekly_api import app
from sessions import get_current_user
from auth_routes import check_origin
from poshika_preview import Profile, execute
from nutrition_assessment import estimate
from food_preferences import select_foods
from meal_planner import PORTIONS, validate_plan
from poshika_weekly import ingredient_groups
from plan_nutrient_audit import audit_week
from health_filter import filter_foods
from nonveg_search import build

SIDES = json.loads(Path(__file__).with_name("nonveg_sides.json").read_text())


class StrictProfile(Profile):
    diet_type: Literal["nonveg"]
    allow_extra_staple: Literal[True]


def expand(foods, single):
    with (catalogue.ROOT / catalogue.BASE).open(encoding="utf-8-sig") as stream:
        source = {row["food_id"]: row for row in csv.DictReader(stream)}
    result = [dict(f, base_id=f["food_id"]) for f in foods]
    for f in foods:
        i = f["food_id"]
        if f["diet_type"] != "nonveg":
            raise ValueError("Expected a nonveg catalogue")
        lower, upper = PORTIONS[f["food_category"]]
        if single:
            upper = min(upper, f["serving_size_g"])
        for key, line in zip(
            source[i]["component_ids"].split("; "),
            f["ingredients"].split(" | "),
            strict=True,
        ):
            side = SIDES.get(key)
            if not side or line != side["label"] + ": " + side["ingredients"]:
                continue
            for portion in (0.5, 1):
                extra = side["serving_g"] * portion
                for grams in range(
                    lower, int(min(upper - extra, f["serving_size_g"])) + 1, 25
                ):
                    total = grams + extra
                    item = dict(
                        f,
                        food_id=f"{i}+{key}-{grams}-{extra}",
                        base_id=i,
                        serving_size_g=f["serving_size_g"] + (0 if single else extra),
                        base_g=grams,
                        plate_g=total,
                        extra_g=extra,
                        side_key=key,
                    )
                    for nutrient, amount in side["nutrients"].items():
                        col = nutrient + "_per_100g"
                        rate = f.get(col)
                        item[col] = (
                            None
                            if rate is None
                            else (rate * grams + amount * portion * 100) / total
                        )
                        if nutrient + "_per_serving" in item:
                            item[nutrient + "_per_serving"] = (
                                None
                                if rate is None
                                else rate * grams / 100 + amount * portion
                            )
                    result.append(item)
    return result


def strict(profile, prefs):
    if (
        profile.condition != "healthy"
        or profile.diet_type != "nonveg"
        or not profile.allow_extra_staple
    ):
        raise ValueError("This preview requires explicit nonveg staple options.")
    if os.getenv("POSHIKA_HALF_SALT") == "1":
        raise ValueError("The corrected catalogue is required without half-salt mode.")
    p = estimate(
        age=profile.age,
        sex=profile.sex,
        height_cm=profile.height_cm,
        weight_kg=profile.weight_kg,
        activity=profile.activity_level,
        goal=profile.goal,
        condition="healthy",
    )
    if p["calculationStatus"] != "estimated":
        raise ValueError("No eligible healthy profile")
    kcal, protein = p["dailyCalories"], p["proteinGrams"]
    foods, fav = select_foods(
        filter_foods(condition="healthy", diet_type="nonveg")["eligible_foods"], prefs
    )
    base = {x["food_id"]: x for x in foods}
    choices = expand(foods, profile.single_serving)
    idx = {x["food_id"]: x for x in choices}
    if len(idx) != len(choices):
        raise ValueError("Duplicate portion identifier")
    days = build(
        choices, "nonveg", kcal, protein, fav, single_serving=profile.single_serving
    )
    audit = audit_week(days, choices, kcal, protein)
    groups = ingredient_groups()
    used = Counter()
    extras = Counter()
    for day, check in zip(days, audit["days"], strict=True):
        totals = Counter()
        for m in day["meals"]:
            spec = idx[m["food_id"]]
            fid = spec["base_id"]
            x = base[fid]
            original = spec.get("base_g", m["portion_g"])
            added = spec.get("extra_g", 0)
            side = SIDES.get(spec.get("side_key"))
            low, high = PORTIONS[m["meal"]]
            if (
                original < low
                or original + added != m["portion_g"]
                or m["portion_g"] > high
                or x["diet_type"] != "nonveg"
            ):
                raise ValueError("Invalid nonveg portion")
            used[groups[fid]] += 1
            m.update(
                portion_option_id=m["food_id"],
                food_id=fid,
                base_portion_g=original,
                reference_serving_g=x["serving_size_g"],
                serving_ratio=round(m["portion_g"] / x["serving_size_g"], 4),
                base_serving_ratio=round(original / x["serving_size_g"], 4),
                extra_staple=None,
            )
            if side:
                extras[spec["side_key"]] += 1
                m["extra_staple"] = dict(
                    component_id=spec["side_key"],
                    name=side["label"],
                    grams=added,
                    serving_fraction=added / side["serving_g"],
                    reference_ingredients=side["ingredients"],
                    reference_serving_g=side["serving_g"],
                )
            for key in (
                "calories",
                "protein",
                "carbs",
                "fats",
                "fibre",
                "sodium_mg",
                "saturated_fat_g",
                "total_sugars_g",
                "added_sugars_g",
            ):
                value = x[key + "_per_100g"] * original / 100
                if side:
                    value += side["nutrients"][key] * added / side["serving_g"]
                totals[key] += value
        for key, v in totals.items():
            actual = check["estimated_nutrients"][key]["estimated_total"]
            if actual is None or not math.isclose(actual, v, abs_tol=0.0001):
                raise ValueError("Nutrient readback failed for " + key)
        if (
            totals["sodium_mg"] >= 2000
            or not 0.95 * kcal - 1e-6 <= totals["calories"] <= 1.05 * kcal + 1e-6
            or totals["protein"] < 0.95 * protein - 1e-6
        ):
            raise ValueError("Daily totals outside requested limits.")
    summary = validate_plan(days, "nonveg")
    if summary["nonvegetarian_meals"] != 28 or max(used.values()) > 3:
        raise ValueError("Invalid weekly selection")
    summary.update(
        primary_ingredient_counts=used,
        extra_staples=extras,
        above_recorded_serving=sum(
            m["portion_g"] > m["reference_serving_g"] for d in days for m in d["meals"]
        ),
    )
    return dict(
        mode="strict_nonveg_preview",
        saved=False,
        assessment=p,
        single_serving=profile.single_serving,
        plan=dict(
            days=days,
            diet_type="nonveg",
            condition="healthy",
            summary=summary,
            nutrition_audit=audit,
        ),
    )


@app.post(
    "/api/weekly-preview/nonveg",
    tags=["Weekly preview"],
    dependencies=[Depends(check_origin)],
)
def nonveg_route(
    data: StrictProfile, response: Response, user: dict = Depends(get_current_user)
):
    return execute(strict, data, user, response)
