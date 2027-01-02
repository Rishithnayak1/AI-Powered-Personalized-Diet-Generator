"""Measure authenticated chatbot endpoint latency on an isolated temporary DB."""
from __future__ import annotations

import json
import statistics
import tempfile
import time
from pathlib import Path

import database


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="poshika-phase8-") as folder:
        database.DB_PATH = Path(folder) / "phase8.sqlite"
        database.init_db()
        from food_preferences import initialize as initialize_preferences
        from security import hash_password
        from sessions import create_session

        initialize_preferences()
        with database.get_db() as db:
            db.execute("INSERT INTO users(full_name,email,password_hash,email_verified) VALUES(?,?,?,1)", ("Phase 8 Test", "phase8-latency@example.test", hash_password("Phase8TestPassword!")))
            user_id = db.execute("SELECT id FROM users WHERE email=?", ("phase8-latency@example.test",)).fetchone()[0]
            profile = {"age": 30, "sex": "female", "heightCm": 165, "weightKg": 60, "activityLevel": "medium", "fitnessGoal": "weight_loss", "healthCondition": "healthy", "dietPreference": "vegetarian"}
            db.execute("INSERT INTO user_profiles(user_id,profile_json) VALUES(?,?)", (user_id, json.dumps(profile)))
        token = create_session(user_id)

        from fastapi.testclient import TestClient
        from nutrition_api import app

        client = TestClient(app)
        client.cookies.set("poshika_session", token)
        requests = {
            "greeting_help": "hello",
            "intent_classification": "what can you do",
            "nutrition_lookup": "protein in 200 g paneer",
            "ingredient_calculation": "estimate nutrition for ingredients: 100 g rice, 50 g lentils",
            "recipe_retrieval": "show me a recipe for Oats with Milk",
            "meal_replacement": "replace Saturday lunch with vegetarian",
            "weekly_timetable": "generate my weekly timetable",
            "confirmation_persistence": "cancel",
        }
        results = {}
        for name, message in requests.items():
            timings = []
            statuses = []
            for _ in range(6):
                started = time.perf_counter_ns()
                response = client.post("/api/chat", json={"message": message})
                elapsed = (time.perf_counter_ns() - started) / 1_000_000
                timings.append(elapsed)
                statuses.append(response.status_code)
            warm = timings[1:]
            results[name] = {
                "message": message,
                "status_codes": statuses,
                "cold_ms": round(timings[0], 3),
                "warm_mean_ms": round(statistics.mean(warm), 3),
                "warm_median_ms": round(statistics.median(warm), 3),
                "warm_p95_ms": round(sorted(warm)[max(0, int(len(warm) * 0.95) - 1)], 3),
            }
        output = Path(__file__).resolve().parent.parent / "reports" / "phase8_latency"
        output.mkdir(parents=True, exist_ok=True)
        report = {"units": "milliseconds", "method": "FastAPI TestClient over authenticated endpoint with isolated temporary SQLite DB; six requests per operation, first request reported as cold and remaining five as warm", "results": results}
        (output / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report))


if __name__ == "__main__":
    main()
