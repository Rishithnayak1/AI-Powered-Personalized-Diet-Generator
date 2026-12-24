"""Authenticated food diary. All calendar boundaries use India time."""
import json
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from auth_routes import check_origin
from database import get_db
from food_loader import load_foods
from meal_planner import DAYS, NUTRIENTS, nutrients_for_portion
from sessions import get_current_user

router = APIRouter(prefix="/api/progress")
IST = timezone(timedelta(hours=5, minutes=30))


class Entry(BaseModel):
    day: date
    food_id: str = Field(min_length=1, max_length=128)
    grams: float = Field(gt=0, le=5000, allow_inf_nan=False)


def today():
    return datetime.now(IST).date()


def schedule(db, uid, day):
    row = db.execute("""
        SELECT payload FROM meal_history WHERE user_id=? AND substr(created,1,10)<=?
        ORDER BY id DESC LIMIT 1
    """, (uid, day.isoformat())).fetchone()
    if not row:
        return None
    saved = json.loads(row["payload"])
    meals = next((d["meals"] for d in saved["plan"]["days"]
                  if d["day"] == DAYS[day.weekday()]), [])
    if not meals:
        return None
    a = saved["assessment"]
    kcal, protein = a["target_calories"], a["target_protein"]
    fats = round(kcal * .25 / 9)
    targets = dict(calories=kcal, protein=protein, fats=fats,
                   carbs=max(0, round((kcal - protein*4 - fats*9)/4)),
                   fibre=round(sum(m["nutrition"]["fibre"] for m in meals), 1))
    return {"targets": targets, "meals": [
        {"id": str(m["food_id"]), "name": m["food_item"], "grams": m["portion_g"],
         "slot": m["meal"]} for m in meals]}


@router.post("", dependencies=[Depends(check_origin)], status_code=201)
def record(entry: Entry, user=Depends(get_current_user)):
    if entry.day > today():
        raise HTTPException(422, "Choose today or an earlier date.")
    food = next((f for f in load_foods() if str(f["food_id"]) == entry.food_id), None)
    if not food:
        raise HTTPException(422, "Select a food from the catalogue.")
    uid = user["id"]
    with get_db() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT snapshot FROM intake WHERE user_id=? AND day=? LIMIT 1",
                         (uid, entry.day.isoformat())).fetchone()
        snapshot = row[0] if row else json.dumps(schedule(db, uid, entry.day))
        result = db.execute("""
            INSERT INTO intake(user_id,day,food_id,name,grams,nutrients,snapshot)
            VALUES(?,?,?,?,?,?,?)
        """, (uid, entry.day.isoformat(), entry.food_id, food["food_item"], entry.grams,
              json.dumps(nutrients_for_portion(food, entry.grams)), snapshot))
        return {"id": result.lastrowid}


@router.post("/{entry_id}/delete", dependencies=[Depends(check_origin)])
def remove(entry_id: int, user=Depends(get_current_user)):
    with get_db() as db:
        if not db.execute("DELETE FROM intake WHERE user_id=? AND id=?",
                          (user["id"], entry_id)).rowcount:
            raise HTTPException(404, "Entry unavailable.")
    return {"success": True}


def summarize(db, uid, day):
    entries = [dict(r) for r in db.execute(
        "SELECT * FROM intake WHERE user_id=? AND day=? ORDER BY id",
        (uid, day.isoformat()))]
    plan = json.loads(entries[0]["snapshot"]) if entries else schedule(db, uid, day)
    totals = dict.fromkeys(NUTRIENTS, 0)
    eaten = {}
    for e in entries:
        e.pop("snapshot")
        e.pop("user_id")
        for key, value in json.loads(e.pop("nutrients")).items():
            totals[key] += value
        key = e["food_id"]
        eaten[key] = eaten.get(key, 0) + e["grams"]
    shares = []
    for meal in plan["meals"] if plan else []:
        key = meal["id"]
        used = min(eaten.get(key, 0), meal["grams"])
        eaten[key] = eaten.get(key, 0) - used
        shares.append(used / meal["grams"])
    return dict(day=day, entries=entries, plan=plan,
                totals={k: round(v, 1) for k, v in totals.items()},
                adherence=round(100*sum(shares)/len(shares), 1) if entries and shares else None)


@router.get("")
def progress(response: Response, day: date | None = None, user=Depends(get_current_user)):
    response.headers["Cache-Control"] = "private, no-store"
    now = today()
    end = day or now
    if end > now or end < date(1, 1, 7):
        raise HTTPException(422, "Invalid diary date.")
    with get_db() as db:
        week = [summarize(db, user["id"], end-timedelta(days=i)) for i in range(6,-1,-1)]
    return dict(today=now, week=week, foods=[
        dict(id=str(f["food_id"]), name=f["food_item"]) for f in load_foods()])
