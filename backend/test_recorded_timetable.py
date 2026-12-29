"""Temporary database tests; no patient data or real diet recommendations."""
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import database
from recorded_timetable import (
    DAYS, TimetableInput, DeleteTimetable, ProfileMismatch, VersionConflict,
    initialize_recorded_timetables, read_timetable, save_timetable, delete_timetable,
)


def payload(condition="diabetes", version=0):
    return {"condition": condition, "source": "self_reported_dietitian_plan",
            "expected_version": version, "days": [
                {"day": day, "breakfast": "Provided entry A", "lunch": "Provided entry B",
                 "snacks": "", "dinner": "Provided entry C"} for day in DAYS],
            "targets": [{"nutrient": "carbs", "minimum": "123", "maximum": "124"}]}


class RecordedTimetableTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        mock = patch.object(database, "DB_PATH", Path(tmp.name) / "test.db")
        mock.start()
        self.addCleanup(mock.stop)
        database.init_db()
        initialize_recorded_timetables()
        with database.get_db() as db:
            for uid in (1, 2):
                db.execute("INSERT INTO users(id,full_name,email,password_hash) VALUES (?,?,?,?)",
                           (uid, "Fixture", f"fixture{uid}@example.test", "not-a-password"))
                db.execute("INSERT INTO user_profiles(user_id,profile_json) VALUES (?,?)",
                           (uid, '{"healthCondition":"diabetes"}'))

    def save(self, uid=1, **changes):
        return save_timetable(uid, TimetableInput.model_validate(dict(payload(), **changes)))

    def test_all_conditions_roundtrip(self):
        import json
        for condition in ("diabetes", "thyroid", "pcos"):
            with database.get_db() as db:
                db.execute("UPDATE user_profiles SET profile_json=? WHERE user_id=1",
                           (json.dumps({"healthCondition": condition}),))
            self.assertIsNone(read_timetable(1, condition)["timetable"])
            result = save_timetable(1, TimetableInput.model_validate(payload(condition)))
            self.assertEqual(result, read_timetable(1, condition))
            self.assertEqual(result["version"], 1)
            saved = result["timetable"]
            self.assertEqual(saved["days"], payload(condition)["days"])
            self.assertEqual(saved["targets"][0]["minimum"], "123")
            self.assertEqual(saved["source_verification"], "not_verified")
            self.assertFalse(saved["generated_by_poshika"])

    def test_account_isolation_and_wrong_condition(self):
        self.save()
        self.assertIsNone(read_timetable(2, "diabetes")["timetable"])
        self.save(uid=2)
        self.assertEqual(read_timetable(1, "diabetes")["version"], 1)
        with self.assertRaises(ProfileMismatch):
            read_timetable(1, "thyroid")
        with self.assertRaises(ProfileMismatch):
            self.save(condition="pcos")

    def test_versions_and_delete(self):
        self.save()
        with self.assertRaises(VersionConflict):
            self.save()
        updated = self.save(expected_version=1)
        self.assertEqual(updated["version"], 2)
        deleted = delete_timetable(1, DeleteTimetable(condition="diabetes", expected_version=2))
        self.assertEqual(deleted["version"], 3)
        self.assertIsNone(deleted["timetable"])
        with self.assertRaises(VersionConflict):
            self.save(expected_version=2)
        self.assertEqual(self.save(expected_version=3)["version"], 4)

    def test_invalid_inputs(self):
        for changes in (
            {"days": payload()["days"][:6]},
            {"days": [payload()["days"][0]] * 7},
            {"source": "clinically_verified"},
            {"expected_version": True},
            {"targets": [{"nutrient": "carbs", "minimum": 3, "maximum": 1}]},
            {"targets": [{"nutrient": "carbs", "minimum": 1}] * 2},
            {"targets": [{"nutrient": "carbs", "basis": "energy_fraction", "minimum": ".2"}]},
            {"user_id": 2}, {"condition": "healthy"},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                TimetableInput.model_validate(dict(payload(), **changes))
        with self.assertRaises(ValueError):
            TimetableInput.model_validate(dict(payload(), days=[
                dict(d, breakfast="", lunch="", snacks="", dinner="") for d in payload()["days"]]))

    def test_profile_change_blocks_old_tab(self):
        self.save()
        with database.get_db() as db:
            db.execute("UPDATE user_profiles SET profile_json=? WHERE user_id=1",
                       ('{"healthCondition":"healthy"}',))
        with self.assertRaises(ProfileMismatch):
            self.save(expected_version=1)
        with self.assertRaises(ProfileMismatch):
            delete_timetable(1, DeleteTimetable(condition="diabetes", expected_version=1))


APP_DEPS = ("fastapi", "httpx", "pwdlib", "email_validator", "dotenv")
@unittest.skipUnless(all(importlib.util.find_spec(p) for p in APP_DEPS),
                     "requires application dependencies")
class RecordedTimetableApiTests(unittest.TestCase):
    def test_auth_origin_and_no_cache(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from recorded_timetable_routes import router
        from sessions import get_current_user
        app = FastAPI()
        app.include_router(router)
        with TestClient(app) as client:
            path = "/api/nutrition/recorded-timetable"
            self.assertEqual(client.get(path, params={"condition": "diabetes"}).status_code, 401)
            app.dependency_overrides[get_current_user] = lambda: {"id": 22}
            self.assertEqual(client.post(path, json=payload(), headers={"Origin": "https://invalid.example"}).status_code, 403)
            with patch("recorded_timetable_routes.read_timetable", return_value={"version": 0, "timetable": None}) as read:
                r = client.get(path, params={"condition": "diabetes"})
            self.assertEqual(r.status_code, 200)
            self.assertIn("no-store", r.headers["cache-control"])
            read.assert_called_once_with(22, "diabetes")
            self.assertEqual(client.post(path, json=dict(payload(), user_id=23)).status_code, 422)


if __name__ == "__main__":
    unittest.main()
