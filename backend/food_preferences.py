"""Per-user recipe filters. Ingredient text is not an allergen certification."""
import re
import unicodedata
from pydantic import BaseModel, ConfigDict, Field, field_validator
from database import get_db

GROUPS = [
    "milk|dairy|curd|yoghurt|yogurt|paneer|ghee|butter|cheese|cream|whey|buttermilk|casein|khoya|dahi",
    "peanut|groundnut|ground nut|peanut butter|moongphali",
    "soy|soya|soybean|soya bean|tofu|soyabean",
    "wheat|atta|maida|semolina|suji|sooji|rava|chapati|roti|bread|naan|vermicelli",
    "sesame|til|gingelly", "egg|eggs|albumen|yolk",
    "shellfish|prawn|shrimp|crab|lobster|clam|mussel",
    "fish|rohu|pomfret|tuna|salmon|mackerel|sardine",
    "tree nut|almond|cashew|pistachio|walnut|hazelnut|pecan|badam|kaju",
]
GROUPS = [g.split("|") for g in GROUPS]
GROUPS.append(["nut", *GROUPS[1], *GROUPS[-1]])
GROUPS.append(["gluten", "barley", "rye", *GROUPS[3]])


def clean(value):
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", value).casefold()))


def matcher(value, allergy=False, literal=False):
    terms = [value]
    for group in ([] if literal else GROUPS):
        if value in group or any(value == word + "s" for word in group):
            if allergy or group[0] in ("peanut", "soy", "sesame") or value == group[0]:
                terms = group
            break
    def pattern(term):
        if term.endswith("s") and not term.endswith("ss"):
            term = term[:-1]
        return re.escape(term) + "(?:es|s)?"
    return re.compile(r"\b(?:" + "|".join(map(pattern, terms)) + r")\b").search


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid")
    allergies: list[str] = Field(max_length=50)
    excluded: list[str] = Field(max_length=50)
    preferred: list[str] = Field(max_length=50)

    @field_validator("allergies", "excluded", "preferred")
    @classmethod
    def normalize(cls, values):
        names = list(dict.fromkeys(clean(v) for v in values))
        if any(not 2 <= len(v) <= 120 or not any(c.isalpha() for c in v) for v in names):
            raise ValueError("Use food names of 2 to 120 characters.")
        return names


def select_foods(foods, prefs):
    if prefs is None:
        return foods, set()
    blocked = [matcher(v, True) for v in prefs.allergies] + [matcher(v) for v in prefs.excluded]
    wanted = [matcher(v, literal=True) for v in prefs.preferred]
    allowed, favorites = [], set()
    for food in foods:
        ingredients = clean(food.get("ingredients") or "")
        if blocked and ingredients in ("", "unknown", "na", "n a", "none"):
            continue
        text = clean(food["food_item"]) + " " + ingredients
        if any(test(text) for test in blocked):
            continue
        allowed.append(food)
        if any(test(ingredients) for test in wanted):
            favorites.add(food["food_id"])
    return allowed, favorites


def compatible(plan, prefs):
    meals = [m for d in plan["days"] for m in d["meals"]]
    return len(select_foods(meals, prefs)[0]) == len(meals)


def initialize():
    with get_db() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS food_preferences (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            settings TEXT NOT NULL, revision INTEGER NOT NULL)""")


def read_preferences(uid):
    with get_db() as db:
        row = db.execute("SELECT settings, revision FROM food_preferences WHERE user_id=?", (uid,)).fetchone()
    if row:
        return Preferences.model_validate_json(row["settings"]), row["revision"]
    return Preferences(allergies=[], excluded=[], preferred=[]), 0


def save_preferences(uid, prefs):
    with get_db() as db:
        db.execute("""INSERT INTO food_preferences VALUES (?, ?, 1)
            ON CONFLICT(user_id) DO UPDATE SET settings=excluded.settings,
            revision=food_preferences.revision+1""", (uid, prefs.model_dump_json()))
