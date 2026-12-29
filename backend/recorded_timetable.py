"""Store user-reported dietitian timetables verbatim; no meal or target generation."""
import json
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from database import get_db
from condition_target_comparison import TargetBound

Condition = Literal["diabetes", "thyroid", "pcos"]
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
SLOTS = ("breakfast", "lunch", "snacks", "dinner")


class ProfileMismatch(ValueError):
    pass


class VersionConflict(ValueError):
    pass


class RecordedDay(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    day: Literal["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    breakfast: str = Field(max_length=500)
    lunch: str = Field(max_length=500)
    snacks: str = Field(max_length=500)
    dinner: str = Field(max_length=500)


class TimetableInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    condition: Condition
    source: Literal["self_reported_dietitian_plan"]
    expected_version: int = Field(ge=0, strict=True)
    days: list[RecordedDay] = Field(min_length=7, max_length=7)
    targets: list[TargetBound] = Field(default_factory=list, max_length=13)

    @model_validator(mode="after")
    def validate_plan(self):
        if tuple(d.day for d in self.days) != DAYS:
            raise ValueError("Enter each weekday once in order.")
        if not any(getattr(day, slot) for day in self.days for slot in SLOTS):
            raise ValueError("Enter at least one meal from your existing timetable.")
        if any(t.basis != "daily_total" for t in self.targets):
            raise ValueError("Only explicit daily totals can be recorded here.")
        if len({t.nutrient for t in self.targets}) != len(self.targets):
            raise ValueError("Each daily nutrient target may be entered once.")
        return self


class DeleteTimetable(BaseModel):
    model_config = ConfigDict(extra="forbid")
    condition: Condition
    expected_version: int = Field(ge=1, strict=True)


def initialize_recorded_timetables():
    with get_db() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS recorded_condition_timetables (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            condition TEXT NOT NULL CHECK(condition IN ('diabetes','thyroid','pcos')),
            payload TEXT,
            version INTEGER NOT NULL CHECK(version >= 1),
            updated_at TEXT NOT NULL,
            PRIMARY KEY (user_id, condition)
        )""")


def _check_profile(db, user_id, condition):
    # The authenticated account's saved profile, never a caller-supplied user ID.
    row = db.execute("SELECT profile_json FROM user_profiles WHERE user_id=?",
                     (user_id,)).fetchone()
    if not row or json.loads(row["profile_json"]).get("healthCondition") != condition:
        raise ProfileMismatch("Save the matching health profile before editing its timetable.")


def _row(db, user_id, condition):
    return db.execute("""SELECT payload, version, updated_at
        FROM recorded_condition_timetables WHERE user_id=? AND condition=?""",
        (user_id, condition)).fetchone()


def _response(row):
    if row is None:
        return {"version": 0, "timetable": None, "updated_at": None}
    return {"version": row["version"],
            "timetable": json.loads(row["payload"]) if row["payload"] is not None else None,
            "updated_at": row["updated_at"]}


def read_timetable(user_id, condition):
    with get_db() as db:
        db.execute("BEGIN")
        _check_profile(db, user_id, condition)
        return _response(_row(db, user_id, condition))


def save_timetable(user_id, plan):
    with get_db() as db:
        db.execute("BEGIN IMMEDIATE")
        _check_profile(db, user_id, plan.condition)
        old = _row(db, user_id, plan.condition)
        current = old["version"] if old else 0
        if current != plan.expected_version:
            raise VersionConflict("The timetable changed. Reload before saving.")
        payload = plan.model_dump(mode="json", exclude={"expected_version"})
        payload.update(source_verification="not_verified", generated_by_poshika=False)
        db.execute("""INSERT INTO recorded_condition_timetables
            (user_id, condition, payload, version, updated_at)
            VALUES (?, ?, ?, ?, ?) ON CONFLICT(user_id, condition) DO UPDATE SET
            payload=excluded.payload, version=excluded.version, updated_at=excluded.updated_at""",
            (user_id, plan.condition, json.dumps(payload, allow_nan=False),
             current + 1, datetime.now(timezone.utc).isoformat()))
        return _response(_row(db, user_id, plan.condition))


def delete_timetable(user_id, request):
    with get_db() as db:
        db.execute("BEGIN IMMEDIATE")
        _check_profile(db, user_id, request.condition)
        old = _row(db, user_id, request.condition)
        if old is None or old["version"] != request.expected_version or old["payload"] is None:
            raise VersionConflict("The timetable changed. Reload before deleting.")
        # Retain a version tombstone so an old tab cannot accidentally recreate
        # a deleted plan without noticing the concurrent modification.
        db.execute("""UPDATE recorded_condition_timetables
            SET payload=NULL, version=version+1, updated_at=?
            WHERE user_id=? AND condition=?""",
            (datetime.now(timezone.utc).isoformat(), user_id, request.condition))
        return _response(_row(db, user_id, request.condition))
