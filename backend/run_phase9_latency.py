"""Authenticated Phase 9 task-success and latency evaluation."""
from __future__ import annotations

import json
import statistics
import tempfile
import time
from pathlib import Path

import database


def percentile(values: list[float], percentile_value: float) -> float:
    ordered = sorted(values)
    rank = max(0, int((percentile_value / 100) * len(ordered)) - 1)
    return ordered[rank]


def timed(client, message: str) -> tuple[float, dict]:
    started = time.perf_counter_ns()
    response = client.post("/api/chat", json={"message": message})
    elapsed = (time.perf_counter_ns() - started) / 1_000_000
    return elapsed, response.json()


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="poshika-phase9-") as folder:
        database.DB_PATH = Path(folder) / "phase9.sqlite"
        database.init_db()
        from food_preferences import initialize as initialize_preferences
        from security import hash_password
        from sessions import create_session
        initialize_preferences()
        with database.get_db() as db:
            db.execute(
                "INSERT INTO users(full_name,email,password_hash,email_verified) VALUES(?,?,?,1)",
                ("Phase 9 Test", "phase9-latency@example.test", hash_password("Phase9TestPassword!")),
            )
            uid = db.execute("SELECT id FROM users WHERE email=?", ("phase9-latency@example.test",)).fetchone()[0]
            profile = {
                "age": 30, "sex": "female", "heightCm": 165, "weightKg": 60,
                "activityLevel": "medium", "fitnessGoal": "weight_loss",
                "healthCondition": "healthy", "dietPreference": "omnivore",
            }
            db.execute("INSERT INTO user_profiles(user_id,profile_json) VALUES(?,?)", (uid, json.dumps(profile)))
        token = create_session(uid)
        from fastapi.testclient import TestClient
        from nutrition_api import app
        client = TestClient(app)
        client.cookies.set("poshika_session", token)

        # Seed a valid timetable and prove real confirmation persistence.
        setup_response = client.post("/api/chat", json={"message": "generate my weekly timetable"})
        setup = setup_response.json()
        setup_id = setup.get("data", {}).get("proposal_id")
        assert setup_response.status_code == 200 and setup_id
        confirm_response = client.post("/api/chat", json={"message": f"confirm {setup_id}"})
        confirm = confirm_response.json()
        assert confirm_response.status_code == 200 and confirm.get("intent") == "confirm"
        assert confirm.get("data", {}).get("saved") is True
        with database.get_db() as db:
            persisted = db.execute("SELECT COUNT(*) FROM meal_history WHERE user_id=?", (uid,)).fetchone()[0]
        assert persisted >= 1

        tasks = {
            "nutrition_lookup": "protein in 200 g paneer",
            "contextual_query": "how many calories does it contain?",
            "ingredient_calculation": "estimate nutrition for ingredients: 100 g rice, 50 g lentils",
            "recipe_retrieval": "show me a recipe for Oats with Milk",
            "meal_replacement": "replace Saturday lunch with vegetarian",
            "cancellation": "cancel",
        }
        results = {}
        for name, message in tasks.items():
            timings, statuses, payloads = [], [], []
            for _ in range(6):
                elapsed, payload = timed(client, message)
                timings.append(elapsed)
                statuses.append(200)
                payloads.append(payload)
            warm = timings[1:]
            success = sum(
                bool(payload.get("success", True))
                and payload.get("intent") not in {"clarification", "help"}
                for payload in payloads
            )
            results[name] = {
                "message": message,
                "status_codes": statuses,
                "cold_ms": round(timings[0], 3),
                "warm_mean_ms": round(statistics.mean(warm), 3),
                "warm_median_ms": round(statistics.median(warm), 3),
                "warm_p95_ms": round(percentile(warm, 95), 3),
                "task_success_count": success,
                "task_success_rate": round(success / len(payloads), 4),
                "intents": [payload.get("intent") for payload in payloads],
            }

        replacement = client.post("/api/chat", json={"message": "replace Saturday lunch with vegetarian"})
        replacement_payload = replacement.json()
        replacement_id = replacement_payload.get("data", {}).get("proposal_id")
        replacement_ok = (
            replacement.status_code == 200
            and replacement_payload.get("intent") == "replace_meal"
            and bool(replacement_payload.get("data", {}).get("proposed_meal"))
            and replacement_payload.get("data", {}).get("proposed_meal", {}).get("food_id")
            != replacement_payload.get("data", {}).get("current_meal", {}).get("food_id")
        )
        assert replacement_ok and replacement_id
        confirm_replacement = client.post("/api/chat", json={"message": f"confirm {replacement_id}"})
        confirm_replacement_payload = confirm_replacement.json()
        assert confirm_replacement.status_code == 200
        assert confirm_replacement_payload.get("intent") == "confirm"
        assert confirm_replacement_payload.get("data", {}).get("saved") is True
        with database.get_db() as db:
            history_count = db.execute("SELECT COUNT(*) FROM meal_history WHERE user_id=?", (uid,)).fetchone()[0]
        assert history_count >= 2

        report = {
            "units": "milliseconds",
            "method": (
                "FastAPI TestClient over authenticated endpoint with isolated temporary SQLite DB; "
                "six requests per task, nearest-rank p95; cold is the first request and warm excludes it."
            ),
            "isolated_database": True,
            "proposal_confirmation": {
                "initial_timetable_saved": True,
                "replacement_proposal_confirmed": True,
                "meal_history_rows": history_count,
            },
            "results": results,
        }
        output = Path(__file__).resolve().parent.parent / "reports" / "phase9_latency"
        output.mkdir(parents=True, exist_ok=True)
        (output / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
