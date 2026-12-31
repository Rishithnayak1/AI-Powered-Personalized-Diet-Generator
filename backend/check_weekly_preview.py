"""Offline smoke tests. All target-range fixtures are artificial, for code tests only."""

from unittest.mock import patch
from fastapi.testclient import TestClient
from sessions import get_current_user
from catalogue import refined
from meal_planner import MEALS, PORTIONS
from poshika_weekly import ingredient_groups
from daily_limits import verify
from collections import Counter


def run():
    from weekly_api import app

    profile = dict(
        age=25,
        sex="female",
        height_cm=165,
        weight_kg=65,
        activity_level="medium",
        goal="weight_loss",
        condition="healthy",
    )
    client = TestClient(app)
    root = "/api/weekly-preview/"
    assert (
        client.post(root + "healthy", json=dict(profile, diet_type="veg")).status_code
        == 401
    )
    print("Unauthenticated request rejected")
    catalog = {f["food_id"]: f for f in refined()}
    groups = ingredient_groups()
    assert groups["NV099"] == groups["NV100"] == "liver"
    with patch.dict(
        app.dependency_overrides, {get_current_user: lambda: {"id": 1}}
    ), patch("poshika_preview.read_preferences", return_value=(None, 0)):
        assert (
            client.post(
                root + "healthy",
                json=dict(profile, diet_type="veg"),
                headers={"Origin": "https://invalid.example"},
            ).status_code
            == 403
        )
        for single in (False, True):
            for diet in ("veg", "omnivore", "nonveg"):
                r = client.post(
                    root + "healthy",
                    json=dict(profile, diet_type=diet, single_serving=single),
                )
                if r.status_code != 200:
                    print(
                        diet,
                        "single_serving",
                        single,
                        r.status_code,
                        r.json()["detail"],
                    )
                    assert r.status_code == 422 and (single or diet == "nonveg")
                    continue
                result = r.json()
                plan = result["plan"]
                week = plan["days"]
                assert len(week) == 7 and result["saved"] is False
                counts = Counter()
                for day in week:
                    meals = day["meals"]
                    assert [m["meal"] for m in meals] == list(MEALS)
                    verify(meals, catalog, result["assessment"]["dailyCalories"])
                    assert (
                        sum(m["diet_type"] == "veg" for m in meals)
                        == {"veg": 4, "nonveg": 0, "omnivore": 2}[diet]
                    )
                    for m in meals:
                        counts[groups[m["food_id"]]] += 1
                        lo, hi = PORTIONS[m["meal"]]
                        assert lo <= m["portion_g"] <= hi
                        if single:
                            assert (
                                m["portion_g"]
                                <= catalog[m["food_id"]]["serving_size_g"]
                            )
                assert max(counts.values()) <= 3
                na = [
                    d["estimated_nutrients"]["sodium_mg"]["estimated_total"]
                    for d in plan["nutrition_audit"]["days"]
                ]
                assert len(na) == 7 and max(na) < 2000
                print(
                    diet,
                    "single_serving",
                    single,
                    "days",
                    len(week),
                    "sodium",
                    na,
                    "primary",
                    dict(counts),
                    "portions above one serving",
                    plan["summary"]["above_recorded_serving"],
                    "largest ratio",
                    plan["summary"]["largest_serving_ratio"],
                )
        for condition in ("diabetes", "pcos"):
            assert (
                client.post(
                    root + "healthy",
                    json=dict(profile, condition=condition, diet_type="veg"),
                ).status_code
                == 422
            )
            data = {"diet_type": "veg", "context": {"condition": condition}}
            response = client.post(root + condition, json=data)
            assert (
                response.json()["status"] == "clinical_review_required"
            ), response.text[:260]
            print(condition, "review required without supplied targets")
            data["approved_options"] = {
                s: [
                    {"food_id": x["food_id"], "portion_g": 100}
                    for x in catalog.values()
                    if x["food_category"] == s and x["diet_type"] == "veg"
                ][:4]
                for s in MEALS
            }
            assert client.post(root + condition, json=data).status_code == 422
            # Synthetic test fixtures exercising validation. Never use as dietary guidance.
            data.update(
                complete_day_confirmed=True,
                weekly_target_origin="reported_clinician",
                daily_targets=[
                    dict(nutrient=k, minimum=0, maximum=10000)
                    for k in ("calories", "protein", "carbs", "fats")
                ],
            )
            data["context"]["clinician_targets_available"] = "yes"
            response = client.post(root + condition, json=data)
            assert response.status_code == 200, response.text[:420]
            obj = response.json()
            assert (
                obj["requires_professional_review"]
                and not obj["automated_therapeutic_plan_enabled"]
            )
            assert len(obj["days"]) == 7, obj["status"]
            assert all(d["review"]["condition"] == condition for d in obj["days"])
            print(condition, "synthetic review test", obj["status"])
    print("PASS")


if __name__ == "__main__":
    from tempfile import TemporaryDirectory
    from pathlib import Path

    with TemporaryDirectory() as folder, patch(
        "database.DB_PATH", Path(folder) / "test.db"
    ):
        run()
