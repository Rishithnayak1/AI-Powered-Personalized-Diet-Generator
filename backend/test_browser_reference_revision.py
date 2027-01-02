"""Synthetic regression fixtures for reference-draft revisions and chat context."""
import unittest
from unittest.mock import patch

import chatbot
from food_preferences import Preferences, compatible
from meal_planner import build_weekly_plan
from pcos_reference import generate_pcos_reference
from reference_revision import ReferenceRevision
from review_week import ReviewRanges, PcosLimits, review_week

PROFILE = dict(age=25, sex="female", heightCm=165, weightKg=65,
               activityLevel="medium", fitnessGoal="weight_loss")
PREFS = Preferences(allergies=[], excluded=["mushroom"], preferred=[])


def revision(plan, scope, day=None, meal=None):
    return ReferenceRevision(scope=scope, day=day, meal=meal, previous_meals=[
        dict(day=d, meal=m["meal"], food_id=m["food_id"], portion_g=m["reference_serving_g"])
        for d, entry in enumerate(plan["days"]) for m in entry["meals"]
    ])


class BrowserReferenceTests(unittest.TestCase):
    def check_plan(self, plan, condition, diet):
        self.assertTrue(compatible(plan, PREFS))
        self.assertEqual(len(plan["days"]), 7)
        self.assertEqual(plan["summary"]["total_meals"], 28)
        self.assertLessEqual(plan["summary"]["maximum_food_repetitions"], 3)
        for d in plan["days"]:
            t = d["selected_meal_totals"]
            if diet == "omnivore":
                self.assertEqual(sum(m["diet_type"] == "veg" for m in d["meals"]), 2)
            self.assertLess(t["sodium_mg"], 2000)
            if condition == "diabetes":
                self.assertGreaterEqual(t["fibre"] * 1000, 14 * t["calories"])
            else:
                lo, hi = plan["energy_range_kcal"]
                self.assertTrue(lo <= t["calories"] <= hi)
                self.assertGreaterEqual(t["fibre"], 25)
                for k, f, low, high in [("carbs",4,45,75), ("protein",4,10,35),
                                            ("fats",9,15,30), ("saturated_fat_g",9,0,10)]:
                    self.assertTrue(low <= 100*f*t[k]/t["calories"] <= high)

    def test_reference_revisions(self):
        for condition in ("diabetes", "pcos"):
            for diet in ("veg", "nonveg", "omnivore"):
                with self.subTest(condition=condition, diet=diet):
                    if condition == "diabetes":
                        def solve(change):
                            return build_weekly_plan(diet, "diabetes", None, None,
                                preferences=PREFS, mode="reference_menu", seed=42,
                                reference_revision=change)
                    else:
                        def solve(change):
                            return generate_pcos_reference(PROFILE, diet, PREFS,
                                                           reference_revision=change)
                    old = solve(None)
                    change = revision(old, "meal", 0, "lunch")
                    result = solve(change)
                    change.verify(result["days"])
                    self.check_plan(result, condition, diet)
                    change = revision(old, "week")
                    result = solve(change)
                    change.verify(result["days"])
                    self.check_plan(result, condition, diet)

    def test_supplied_range_revision(self):
        # Wide synthetic ranges exercise the independently supplied review path.
        ranges = ReviewRanges(calories=(1300, 2400), protein=(40, 160),
                              carbs=(100, 350), fats=(20, 100))
        limits = PcosLimits(fibre_min_g=25, sodium_max_mg=2000)
        old = review_week(ranges, "veg", PREFS, pcos=limits)
        change = revision(old, "meal", 0, "lunch")
        result = review_week(ranges, "veg", PREFS, pcos=limits, reference_revision=change)
        change.verify(result["days"])
        for d in result["days"]:
            for key, (lo, hi) in ranges.model_dump().items():
                self.assertTrue(lo <= d["selected_meal_totals"][key] <= hi)

    def test_authenticated_reference_route_and_mode_gate(self):
        import json
        from unittest.mock import MagicMock
        from fastapi import HTTPException
        import personalized_plan_routes as api
        saved = dict(PROFILE, healthCondition="diabetes", dietPreference="vegetarian")
        profile = api.UserProfile(
            age=PROFILE["age"], sex=PROFILE["sex"], height_cm=PROFILE["heightCm"],
            weight_kg=PROFILE["weightKg"], activity_level=PROFILE["activityLevel"],
            goal=PROFILE["fitnessGoal"], diet_type="vegetarian", condition="diabetes")
        db = MagicMock()
        db.return_value.__enter__.return_value.execute.return_value.fetchone.return_value = {
            "profile_json": json.dumps(saved)}
        with patch.object(api, "get_db", db), patch.object(api, "read_preferences", return_value=(PREFS, 0)):
            original = api.generate_personalized_plan(profile, user={"id": 1}, mode="reference_menu")["plan"]
            change = revision(original, "meal", 0, "lunch")
            updated = profile.model_copy(update={"reference_revision": change})
            result = api.generate_personalized_plan(updated, user={"id": 1}, mode="reference_menu")
            change.verify(result["plan"]["days"])
            with self.assertRaises(HTTPException) as caught:
                api.generate_personalized_plan(updated, user={"id": 1}, mode="personalized")
            self.assertEqual(caught.exception.status_code, 422)

    def test_impossible_lock_is_rejected(self):
        plan = build_weekly_plan("veg", "diabetes", None, None, mode="reference_menu", seed=42)
        change = revision(plan, "meal", 0, "lunch")
        # The unchanged breakfast is no longer an approved food; the solver
        # must refuse the entire revision rather than modifying that breakfast.
        change.previous_meals[0].food_id = "UNAVAILABLE"
        with self.assertRaises(ValueError):
            build_weekly_plan("veg", "diabetes", None, None, mode="reference_menu",
                              seed=42, reference_revision=change)
        self.assertNotEqual(plan["days"][0]["meals"][0]["food_id"], "UNAVAILABLE")


class ChatWeightFollowupTests(unittest.TestCase):
    def test_weight_reply_keeps_original_food_and_nutrient(self):
        with patch.object(chatbot, "CHAT_MEMORY", {17: {"turns": []}, 18: {"turns": []}}), \
             patch.object(chatbot, "_persist_memory"), \
             patch.object(chatbot, "classify_intent_details", return_value=("unsupported", 0, "test", [])):
            def send(message, user=17):
                return chatbot.chat(chatbot.ChatRequest(message=message), user={"id": user})
            first = send("paneer protein ?")
            self.assertTrue(first.data["needs_quantity"])
            other = send("50g", user=18)
            self.assertNotEqual(other.intent, "nutrition_lookup")
            answer = send("50g")
            self.assertEqual(answer.data["food_id"], "IFCT-L003")
            self.assertEqual(answer.data["nutrient"], "protein")
            self.assertAlmostEqual(answer.data["value"], 9.43)
            self.assertEqual(answer.data["grams"], 50)
            self.assertFalse(chatbot.CHAT_MEMORY[17]["awaiting_food_weight"])
            self.assertAlmostEqual(send("protein in 250g paneer").data["value"], 47.15)

    def test_macros_followup(self):
        with patch.object(chatbot, "CHAT_MEMORY", {17: {"turns": []}}), \
             patch.object(chatbot, "_persist_memory"), \
             patch.object(chatbot, "classify_intent_details", return_value=("unsupported", 0, "test", [])):
            def send(message):
                return chatbot.chat(chatbot.ChatRequest(message=message), user={"id": 17})
            self.assertTrue(send("macros in raw oats").data["needs_quantity"])
            self.assertEqual(send("0.2 kg").data["nutrients"]["protein"], 26.3)
