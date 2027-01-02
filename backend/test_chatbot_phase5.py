"""Regression tests for Phase 5 chatbot proposal and matching safeguards.

These tests use synthetic plans and mocked persistence boundaries. They do not
modify the project database or claim to represent real user conversations.
"""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

import chatbot
import database
import pytest


@pytest.fixture(autouse=True)
def isolated_chat_memory(tmp_path, monkeypatch):
    """Initialize an isolated database for each test."""
    monkeypatch.setattr(
        database, "DB_PATH",
        tmp_path / "phase5.sqlite"
    )
    monkeypatch.setattr(chatbot, "CHAT_MEMORY", {})
    database.init_db()


IST = timezone(timedelta(hours=5, minutes=30))


def _plan():
    return {
        "diet_type": "vegetarian",
        "days": [{"day": "Monday", "meals": [], "totals": {}} for _ in range(7)],
    }


def _pending(**overrides):
    now = datetime.now(IST)
    value = {
        "proposal_id": "abc123def456",
        "expires_at": (now + timedelta(minutes=10)).isoformat(),
        "base_history_id": 7,
        "profile_fingerprint": chatbot._fingerprint({}),
        "preference_revision": 1,
        "plan": _plan(),
    }
    value.update(overrides)
    return value


def _prefs():
    return SimpleNamespace(model_dump=lambda: {"allergies": [], "excluded": [], "preferred": []})


def test_catalogue_matching_rejects_ambiguous_partial_name():
    foods = [{"food_item": "Basmati rice"}, {"food_item": "Brown rice"}]
    assert chatbot._catalogue_match("rice", foods) is None
    assert chatbot._catalogue_match("brown rice", foods) == foods[1]


def test_quantity_does_not_default_to_100g_and_supports_kg():
    assert chatbot._quantity("protein in paneer") == (None, None)
    assert chatbot._quantity("protein in 1.5 kg paneer") == (1500.0, "kg")


def test_expired_proposal_is_rejected_without_persistence():
    chatbot.CHAT_MEMORY.clear()
    chatbot.CHAT_MEMORY[11] = {"pending": _pending(expires_at=(datetime.now(IST) - timedelta(seconds=1)).isoformat())}
    with patch.object(chatbot, "_persist_memory"), patch.object(chatbot, "save_meal_history") as save:
        reply = chatbot._confirm_pending(11)
    assert "expired" in reply.casefold()
    save.assert_not_called()


def test_profile_or_preference_change_stales_proposal():
    chatbot.CHAT_MEMORY.clear()
    chatbot.CHAT_MEMORY[12] = {"pending": _pending()}
    with patch.object(chatbot, "_profile", return_value={"changed": True}), patch.object(chatbot, "read_preferences", return_value=(_prefs(), 1)), patch.object(chatbot, "_persist_memory"):
        reply = chatbot._confirm_pending(12)
    assert "stale" in reply.casefold()


def test_cancel_clears_pending_without_writing_history():
    chatbot.CHAT_MEMORY.clear()
    chatbot.CHAT_MEMORY[13] = {"pending": _pending()}
    with patch.object(chatbot, "_persist_memory"):
        reply = chatbot._cancel_pending(13)
    assert "cancelled" in reply.casefold()
    assert chatbot.CHAT_MEMORY[13]["pending"] is None


def test_confirmation_is_atomic_from_chatbot_boundary_and_duplicate_safe():
    chatbot.CHAT_MEMORY.clear()
    chatbot.CHAT_MEMORY[14] = {"pending": _pending()}
    with patch.object(chatbot, "_profile", return_value={}), patch.object(chatbot, "read_preferences", return_value=(_prefs(), 1)), patch.object(chatbot, "_latest_plan", return_value=(7, _plan())), patch.object(chatbot, "validate_plan"), patch.object(chatbot, "save_meal_history", return_value=8), patch.object(chatbot, "_persist_memory"):
        assert "confirmed" in chatbot._confirm_pending(14).casefold()
    assert chatbot.CHAT_MEMORY[14]["pending"] is None
    assert chatbot.CHAT_MEMORY[14]["last_confirmed_proposal"] == "abc123def456"


def test_replacement_diet_mismatch_never_returns_successful_proposal():
    profile = {
        "dietPreference": "omnivore", "healthCondition": "healthy", "age": 30,
        "sex": "female", "heightCm": 165, "weightKg": 60,
        "activityLevel": "moderate", "fitnessGoal": "maintenance",
    }
    original = _plan()
    original["diet_type"] = "omnivore"
    original["days"][5]["meals"] = [{"meal": "lunch", "diet_type": "nonveg", "food_id": "old", "food_item": "Old", "portion_g": 200, "nutrition": {"calories": 500}}]
    updated = _plan()
    updated["diet_type"] = "omnivore"
    updated["days"][5]["meals"] = [{"meal": "lunch", "diet_type": "nonveg", "food_id": "new", "food_item": "New", "portion_g": 200, "nutrition": {"calories": 500}}]
    with patch.object(chatbot, "_profile", return_value=profile), patch.object(chatbot, "_latest_plan", return_value=(4, original)), patch.object(chatbot, "read_preferences", return_value=(_prefs(), 1)), patch("nutrition_assessment.estimate", return_value={"dailyCalories": 2000, "proteinGrams": 100, "carbsGrams": 200, "fatsGrams": 60}), patch.object(chatbot, "revise", return_value=updated):
        _, intent, data = chatbot._plan_answer("Replace Saturday lunch with vegetarian", 15)
    assert intent == "replace_meal"
    assert data is None


def test_replacement_rejects_contradictory_bounds():
    profile = {
        "dietPreference": "omnivore", "healthCondition": "healthy", "age": 30,
        "sex": "female", "heightCm": 165, "weightKg": 60,
        "activityLevel": "moderate", "fitnessGoal": "maintenance",
    }
    plan = _plan()
    plan["diet_type"] = "omnivore"
    plan["days"][5]["meals"] = [{"meal": "lunch", "diet_type": "nonveg", "food_id": "old", "food_item": "Old", "portion_g": 200, "nutrition": {"calories": 500}}]
    with patch.object(chatbot, "_profile", return_value=profile), patch.object(chatbot, "_latest_plan", return_value=(4, plan)), patch("nutrition_assessment.estimate", return_value={"dailyCalories": 2000, "proteinGrams": 100, "carbsGrams": 200, "fatsGrams": 60}):
        reply, intent, data = chatbot._plan_answer("Replace Saturday lunch under 400 calories and at least 500 calories", 16)
    assert "contradictory" in reply.casefold()
    assert intent == "replace_meal"
    assert data is None


def test_replacement_uses_permanent_preferences_and_temporary_exclusions():
    profile = {
        "dietPreference": "omnivore", "healthCondition": "healthy", "age": 30,
        "sex": "female", "heightCm": 165, "weightKg": 60,
        "activityLevel": "moderate", "fitnessGoal": "maintenance",
    }
    plan = _plan()
    plan["diet_type"] = "omnivore"
    plan["days"][5]["meals"] = [{"meal": "lunch", "diet_type": "nonveg", "food_id": "old", "food_item": "Old", "portion_g": 200, "nutrition": {"calories": 500}}]
    updated = _plan()
    updated["diet_type"] = "omnivore"
    updated["days"][5]["meals"] = [{"meal": "lunch", "diet_type": "nonveg", "food_id": "new", "food_item": "New", "portion_g": 200, "nutrition": {"calories": 500}}]
    preferences = SimpleNamespace(model_dump=lambda: {"allergies": ["peanut"], "excluded": ["milk"], "preferred": []}, allergies=["peanut"], excluded=["milk"], preferred=[], model_copy=lambda update: SimpleNamespace(model_dump=lambda: {**{"allergies": ["peanut"], "excluded": ["milk"], "preferred": []}, **update}, **{**{"allergies": ["peanut"], "excluded": ["milk"], "preferred": []}, **update}))
    with patch.object(chatbot, "_profile", return_value=profile), patch.object(chatbot, "_latest_plan", return_value=(4, plan)), patch.object(chatbot, "read_preferences", return_value=(preferences, 1)), patch("nutrition_assessment.estimate", return_value={"dailyCalories": 2000, "proteinGrams": 100, "carbsGrams": 200, "fatsGrams": 60}), patch.object(chatbot, "revise", return_value=updated) as revise, patch.object(chatbot, "_persist_memory"):
        _, intent, data = chatbot._plan_answer("Replace Saturday lunch and avoid rice", 17)
    assert intent == "replace_meal"
    assert data is not None
    effective = revise.call_args.kwargs["preferences"]
    assert "peanut" in effective.allergies
    assert "milk" in effective.excluded
    assert "rice" in effective.excluded
