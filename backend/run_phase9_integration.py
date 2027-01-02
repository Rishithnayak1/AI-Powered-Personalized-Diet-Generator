"""Authenticated Phase 9 integration matrix for condition/diet workflows."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

import database


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="poshika-phase9-integration-") as folder:
        database.DB_PATH = Path(folder) / "phase9.sqlite"
        database.init_db()
        from food_preferences import initialize
        from security import hash_password
        from sessions import create_session
        initialize()
        from fastapi.testclient import TestClient
        from nutrition_api import app
        client = TestClient(app)

        outcomes = []
        tokens = {}
        for condition in ("healthy", "diabetes", "pcos"):
            for diet in ("vegetarian", "non_vegetarian", "omnivore"):
                email = f"{condition}-{diet}@example.test"
                with database.get_db() as db:
                    db.execute("INSERT INTO users(full_name,email,password_hash,email_verified) VALUES(?,?,?,1)", ("Phase 9", email, hash_password("Phase9TestPassword!")))
                    uid = db.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()[0]
                    profile = {
                        "age": 30, "sex": "female", "heightCm": 165, "weightKg": 60,
                        "activityLevel": "medium", "fitnessGoal": "weight_loss",
                        "healthCondition": condition, "dietPreference": diet,
                    }
                    db.execute("INSERT INTO user_profiles(user_id,profile_json) VALUES(?,?)", (uid, json.dumps(profile)))
                token = create_session(uid)
                tokens[(condition, diet)] = token
                scoped = TestClient(app)
                scoped.cookies.set("poshika_session", token)
                response = scoped.post("/api/chat", json={"message": "generate my weekly timetable"})
                payload = response.json()
                expected = "clinical_review_required" if condition == "pcos" else "proposal"
                outcomes.append({
                    "condition": condition,
                    "diet": diet,
                    "status": response.status_code,
                    "intent": payload.get("intent"),
                    "clinical_review_required": bool(payload.get("data", {}).get("clinical_review_required")),
                    "proposal": bool(payload.get("data", {}).get("proposal_id")),
                    "classification": expected,
                })

        healthy = TestClient(app)
        healthy.cookies.set("poshika_session", tokens[("healthy", "omnivore")])
        lookup = healthy.post("/api/chat", json={"message": "protein in 200 g paneer"})
        follow_up = healthy.post("/api/chat", json={"message": "how many calories does it contain?"})
        assert lookup.status_code == follow_up.status_code == 200
        assert follow_up.json().get("data", {}).get("food") == "paneer"

        isolation = TestClient(app)
        isolation.cookies.set("poshika_session", tokens[("healthy", "vegetarian")])
        isolated_lookup = isolation.post("/api/chat", json={"message": "how many calories does it contain?"})
        assert isolated_lookup.status_code == 200
        assert isolated_lookup.json().get("data", {}).get("food") != "paneer"

        report = {
            "workflow_outcomes": outcomes,
            "contextual_lookup": {
                "status": follow_up.status_code,
                "intent": follow_up.json().get("intent"),
                "food": follow_up.json().get("data", {}).get("food"),
            },
            "user_isolation": isolated_lookup.status_code == 200,
        }
        output = Path(__file__).resolve().parent.parent / "reports" / "phase9_integration"
        output.mkdir(parents=True, exist_ok=True)
        (output / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
