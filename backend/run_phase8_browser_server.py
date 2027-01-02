"""Start a browser-test server with a pre-verified isolated test account."""
import json
from pathlib import Path

import database

database.DB_PATH = Path("/tmp/poshika-phase8-browser.sqlite")
database.init_db()

from food_preferences import initialize  # noqa: E402
from security import hash_password  # noqa: E402
from sessions import create_session  # noqa: E402
from nutrition_api import app  # noqa: E402

initialize()
profile = {
    "age": 30, "sex": "female", "heightCm": 165, "weightKg": 60,
    "activityLevel": "medium", "fitnessGoal": "weight_loss",
    "healthCondition": "healthy", "dietPreference": "vegetarian",
}
with database.get_db() as db:
    db.execute(
        "INSERT OR IGNORE INTO users(full_name,email,password_hash,email_verified) VALUES(?,?,?,1)",
        ("Phase 8 Browser", "phase8-browser@example.test", hash_password("Phase8BrowserPassword!")),
    )
    uid = db.execute("SELECT id FROM users WHERE email=?", ("phase8-browser@example.test",)).fetchone()[0]
    db.execute("INSERT OR REPLACE INTO user_profiles(user_id,profile_json) VALUES(?,?)", (uid, json.dumps(profile)))
token = create_session(uid)
print("TEST_SESSION_TOKEN=" + token, flush=True)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")
