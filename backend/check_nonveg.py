"""Offline smoke test for the corrected 270-food catalogue. No real account required."""

import csv
import json
import os
import tempfile
from collections import Counter
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient

sample = dict(
    age=25,
    sex="female",
    height_cm=165,
    weight_kg=65,
    activity_level="medium",
    goal="weight_loss",
    condition="healthy",
    diet_type="nonveg",
    allow_extra_staple=True,
    single_serving=False,
)


def test():
    from nonveg_api import app, expand
    from sessions import get_current_user
    from food_preferences import Preferences, select_foods
    from poshika_weekly import ingredient_groups
    from meal_planner import PORTIONS, MEALS
    import catalogue
    import poshika_preview

    groups = ingredient_groups()
    sides = json.loads(Path(__file__).with_name("nonveg_sides.json").read_text())
    with (catalogue.ROOT / catalogue.BASE).open(encoding="utf-8-sig") as file:
        source = {r["food_id"]: r for r in csv.DictReader(file)}
    prefs = Preferences(allergies=[], preferred=[], excluded=["liver"])
    chosen, _ = select_foods(
        [x for x in catalogue.refined() if x["diet_type"] == "nonveg"], prefs
    )
    assert all(groups[x["base_id"]] != "liver" for x in expand(chosen, False))
    client = TestClient(app)
    root = "/api/weekly-preview/nonveg"
    assert client.post(root, json=sample).status_code == 401
    with patch.dict(
        app.dependency_overrides, {get_current_user: lambda: {"id": 1}}
    ), patch.object(poshika_preview, "read_preferences", return_value=(None, 0)):
        assert (
            client.post(
                root, json=sample, headers={"Origin": "https://untrusted.example"}
            ).status_code
            == 403
        )
        for change in [
            dict(condition="diabetes"),
            dict(condition="pcos"),
            dict(diet_type="veg"),
            dict(diet_type="omnivore"),
            dict(allow_extra_staple=False),
        ]:
            assert client.post(root, json={**sample, **change}).status_code == 422
        print(
            "Sign-in, origin, diet, condition, exclusion and explicit opt-in checks passed"
        )
        for single in (False, True):
            result = client.post(root, json=dict(sample, single_serving=single))
            if single and result.status_code == 422:
                print("One-serving mode returned no plan:", result.json()["detail"])
                continue
            assert result.status_code == 200, result.text[:300]
            obj = result.json()
            plan = obj["plan"]
            assert obj["saved"] is False and len(plan["days"]) == 7
            ids = Counter()
            freq = Counter()
            assert plan["summary"]["nonvegetarian_meals"] == 28
            for day, audit in zip(
                plan["days"], plan["nutrition_audit"]["days"], strict=True
            ):
                totals = Counter()
                assert [m["meal"] for m in day["meals"]] == list(MEALS)
                for m in day["meals"]:
                    i = m["food_id"]
                    x = source[i]
                    ids[i] += 1
                    freq[groups[i]] += 1
                    assert (
                        x["diet_type"] == "nonveg" and x["food_category"] == m["meal"]
                    )
                    lo, hi = PORTIONS[m["meal"]]
                    base = m["base_portion_g"]
                    side = m["extra_staple"]
                    g = m["portion_g"]
                    assert lo <= base <= g <= hi
                    if single:
                        assert g <= float(x["serving_size_g"])
                    assert g == base + (side["grams"] if side else 0)
                    if side:
                        k = side["component_id"]
                        z = sides[k]
                        ix = x["component_ids"].split("; ").index(k)
                        assert (
                            x["ingredients"].split(" | ")[ix]
                            == z["label"] + ": " + z["ingredients"]
                        )
                        assert side["grams"] / z["serving_g"] in (0.5, 1.0)
                    for name in (
                        "calories",
                        "sodium_mg",
                        "protein",
                        "fibre",
                        "fats",
                        "carbs",
                        "saturated_fat_g",
                        "added_sugars_g",
                    ):
                        total = float(x[name + "_per_100g"]) * base / 100
                        if side:
                            total += (
                                z["nutrients"][name] * side["grams"] / z["serving_g"]
                            )
                        totals[name] += total
                for name, amount in totals.items():
                    assert (
                        abs(
                            audit["estimated_nutrients"][name]["estimated_total"]
                            - amount
                        )
                        < 0.00011
                    )
                assert totals["sodium_mg"] < 2000 and totals["fibre"] >= 25
                print(
                    day["day"],
                    round(totals["calories"], 1),
                    "kcal",
                    round(totals["sodium_mg"], 2),
                    "mg sodium",
                )
            assert max(ids.values()) <= 3 and max(freq.values()) <= 3
            print(plan["summary"])
            if os.getenv("EXPORT_NONVEG_TEST") == "1" and not single:
                Path("sample_plan.json").write_text(
                    json.dumps(obj, indent=2, ensure_ascii=False)
                )
    print("PASS")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to enable tests.")
    with tempfile.TemporaryDirectory() as d, patch(
        "database.DB_PATH", Path(d) / "test.db"
    ):
        test()
