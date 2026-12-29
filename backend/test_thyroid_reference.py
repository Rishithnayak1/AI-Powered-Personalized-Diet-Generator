"""Population-reference and recorded-event comparisons, not clinical treatment tests."""
import importlib.util
import unittest
from decimal import Decimal

from catalogue import refined
from condition_review import ConditionReviewRequest, review_condition
from thyroid_reference import (ThyroidReferenceContext, ThyroidTimingRecord,
    thyroid_reference_targets, thyroid_nutrient_comparisons, thyroid_timing_comparisons,
    solve_thyroid_research_week)
from personalized_constraint_engine import load_registry
from test_joint_weekly_cpsat import PROFILE, PREFS, FOODS, SCENARIO

CTX = {"age": 35, "reference_sex": "male"}
TIMING = {"formulation": "oral_tablet", "medication_taken_at": "2026-01-01T04:00:00+05:30",
          "events": [
              {"event": "coffee", "recorded_at": "2026-01-01T05:00:00+05:30"},
              {"event": "iron_salt_supplement", "recorded_at": "2026-01-01T05:00:00+05:30"},
              {"event": "calcium_salt_supplement", "recorded_at": "2026-01-01T09:00:00+05:30"},
              {"event": "coffee", "recorded_at": "2026-01-01T03:00:00+05:30"}]}


class ThyroidReferenceTests(unittest.TestCase):
    def test_population_age_and_reference_sex(self):
        for sex, iron in (("male", 19), ("female", 29)):
            targets = thyroid_reference_targets(ThyroidReferenceContext(age=35, reference_sex=sex))
            self.assertEqual({t.nutrient: t.minimum for t in targets}, {"calcium_mg": 1000, "iron_mg": iron})
        with self.assertRaises(ValueError):
            thyroid_reference_targets(ThyroidReferenceContext(age=18, reference_sex="male"))

    def test_exact_reference_and_missing_iodine(self):
        context = ThyroidReferenceContext(**CTX)
        r = thyroid_nutrient_comparisons(context, {"calcium_mg": Decimal(1000), "iron_mg": Decimal("18.99")},
                                        {}, complete_day=True, pregnancy="no", comorbidity="no")
        self.assertEqual(r[0]["status"], "at_or_above_reference_estimate")
        self.assertEqual(r[1]["status"], "below_reference_estimate")
        self.assertEqual(r[2]["status"], "registry_data_blocked")
        self.assertEqual(r[0]["clinical_compliance"], "not_assessed")

    def test_incomplete_and_unknown_context(self):
        ctx = ThyroidReferenceContext(**CTX)
        for preg, comorb, complete, expected in (
                ("unknown", "no", True, "reference_context_required"),
                ("no", "yes", True, "reference_context_required"),
                ("no", "no", False, "complete_day_required"),
                ("no", "no", True, "not_evaluable_missing_data")):
            r = thyroid_nutrient_comparisons(ctx, {"calcium_mg": Decimal(1000)},
                   {"calcium_mg": ["unknown"]}, complete_day=complete, pregnancy=preg, comorbidity=comorb)
            self.assertEqual(r[0]["status"], expected)

    def test_actual_catalogue_and_both_subtypes(self):
        foods = refined()
        self.assertEqual(len(foods), 270)
        self.assertTrue(all(f["calcium_mg_per_100g"] is not None and
                            f["iron_mg_per_100g"] is not None for f in foods))
        self.assertTrue(all(f.get("iodine_ug_per_100g") is None for f in foods))
        rows = [next(f for f in foods if f["food_category"] == s)
                for s in ("breakfast", "lunch", "snacks", "dinner")]
        portions = [{"food_id": f["food_id"], "meal": f["food_category"], "portion_g": 100}
                    for f in rows]
        for subtype in ("hypothyroidism", "hyperthyroidism"):
            r = review_condition(ConditionReviewRequest(condition="thyroid", subtype=subtype,
                pregnant_or_lactating="no", other_medical_conditions="no",
                selection_scope="declared_complete_day", foods=portions,
                thyroid_reference_context=CTX), foods)
            self.assertFalse(r["automated_therapeutic_plan_enabled"])
            self.assertAlmostEqual(r["evidence_comparisons"][0]["observed"],
                                   sum(f["calcium_mg_per_100g"] for f in rows))
            self.assertIsNone(r["thyroid_timing_comparison"])

    def test_timing_retrospective_and_directional(self):
        r = thyroid_timing_comparisons(ThyroidTimingRecord(**TIMING), load_registry())
        self.assertEqual([c["status"] for c in r["checks"]], [
            "at_or_above_published_interval_estimate", "below_published_interval_review",
            "within_published_interval_range_review", "event_precedes_recorded_dose_not_evaluated"])
        self.assertFalse(r["medication_changes_recommended"])

    def test_timing_only_for_explicit_hypothyroid_lt4_context(self):
        for subtype, medication, diagnosis in (("hyperthyroidism", "levothyroxine", "yes"),
                ("hypothyroidism", "none", "yes"), ("hypothyroidism", "levothyroxine", "unknown")):
            with self.assertRaises(ValueError):
                ConditionReviewRequest(condition="thyroid", subtype=subtype, medication=medication,
                    diagnosis_confirmed=diagnosis, thyroid_timing_record=TIMING)
        r = review_condition(ConditionReviewRequest(condition="thyroid", subtype="hypothyroidism",
            diagnosis_confirmed="yes", medication="levothyroxine", thyroid_timing_record=TIMING))
        self.assertEqual(r["thyroid_timing_comparison"]["status"], "recorded_intervals_compared")
        self.assertFalse(r["clinical_targets_verified"])

    def test_no_real_profile_optimizer_and_age_consistency(self):
        r = solve_thyroid_research_week(dict(PROFILE, condition="thyroid"), SCENARIO, PREFS,
                                       subtype="hypothyroidism", reference_context=CTX)
        self.assertEqual(r["status"], "profile_review_required")
        self.assertIsNone(r["plan"])
        with self.assertRaises(ValueError):
            solve_thyroid_research_week(PROFILE, SCENARIO, PREFS, subtype="hypothyroidism",
                                       reference_context=dict(CTX, age=36))


@unittest.skipUnless(importlib.util.find_spec("ortools"), "requires pinned research OR-Tools")
class ThyroidResearchSolverTests(unittest.TestCase):
    def test_population_reference_experiment(self):
        # Artificial mineral rates exercise mathematical feasibility only.
        foods = [dict(f, calcium_mg_per_100g=150, iron_mg_per_100g=4) for f in FOODS]
        r = solve_thyroid_research_week(PROFILE, SCENARIO, PREFS, subtype="hypothyroidism",
                                       reference_context=CTX, foods=foods, max_time_seconds=10)
        self.assertEqual(r["status"], "feasible_joint_research_week", r)
        self.assertFalse(r["medication_timing_enforced"])
        self.assertEqual(r["iodine_constraint"], "data_blocked_not_enforced")
        for day in r["plan"]["days"]:
            self.assertEqual(day["condition_target_comparison"]["comparison_status"],
                             "within_all_supplied_bounds_estimate")


if __name__ == "__main__":
    unittest.main()
