"""Benchmark protocol checks; deliberately synthetic, not health recommendations."""
from copy import deepcopy
import unittest

from benchmark_cpsat import (
    METHODS, PATTERN, common_pool, diagnose_sodium_floor, greedy_daily, make_cases, measure, run_case, summarize,
)
from catalogue import refined
from cpsat_meal_optimizer import CORE, COLUMNS, ACTIVE_RULES
from meal_planner import MEALS
from personalized_constraint_engine import evaluate_day


class BenchmarkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.foods = refined()
        cls.cases = make_cases()

    def test_predeclared_cases_and_same_greedy_macro_targets(self):
        self.assertEqual(len(self.cases), 18)
        self.assertEqual(len({x["case_id"] for x in self.cases}), 18)
        self.assertTrue(all(x["scenario"]["synthetic"] for x in self.cases))
        for c in self.cases:
            b = c["scenario"]["bands"]
            kcal, protein = b["calories"]["target"], b["protein"]["target"]
            fat = round(kcal * .25 / 9)
            self.assertEqual(b["fats"]["target"], fat)
            self.assertEqual(b["carbs"]["target"], round((kcal-4*protein-9*fat)/4))

    def test_common_pool_data_and_fixed_pattern(self):
        for case in self.cases:
            pool, favorites, omission = common_pool(self.foods, case)
            self.assertTrue(pool)
            self.assertTrue(favorites <= {f["food_id"] for f in pool})
            for f in pool:
                self.assertFalse(f["food_id"].startswith("PLAIN"))
                for k in CORE + tuple(v[0] for v in ACTIVE_RULES.values()):
                    self.assertNotIn(f.get(COLUMNS[k]), (None, ""))
                expected = PATTERN[f["food_category"]] if case["diet"] == "omnivore" else case["diet"]
                self.assertEqual(f["diet_type"], expected)

    def test_daily_greedy_and_common_exact_metrics(self):
        case = next(c for c in self.cases if c["diet"] == "omnivore")
        pool, favorites, _ = common_pool(self.foods, case)
        original = deepcopy(pool)
        plan = greedy_daily(case, pool, favorites)
        audit = evaluate_day(case["profile"], plan, pool, case["preferences"])
        m = measure(case, plan, pool, audit)
        self.assertEqual(len(plan["meals"]), len(MEALS))
        self.assertEqual(pool, original)
        self.assertEqual(m["clinical_compliance"], "not_assessed")
        self.assertTrue(m["meal_structure_valid"])
        self.assertEqual(m["totals"]["calories"], audit["plan_energy_kcal"])
        self.assertAlmostEqual(m["mean_absolute_relative_error_pct"],
                         sum(m["relative_errors_pct"].values())/len(CORE))

    def test_summary_counts_no_solution_in_denominator(self):
        records = []
        for method in METHODS:
            for j in range(2):
                records.append({"method": method, "case_id": str(j), "returned_plan": False,
                                "status": "unknown_no_solution", "end_to_end_seconds": .1, "metrics": None})
        summary = summarize(records)
        for method in METHODS:
            r = summary["methods"][method]
            self.assertEqual(r["attempts"], 2)
            self.assertEqual(r["returned"], 0)
            self.assertEqual(r["joint_experimental_success"], 0)
            self.assertIsNone(r["mean_absolute_relative_error_pct_returned"])

    def test_single_real_catalogue_case_shared_pool_and_three_methods(self):
        case = self.cases[0]
        records = run_case(case, self.foods, max_time_seconds=2)
        self.assertEqual(tuple(r["method"] for r in records), METHODS)
        self.assertEqual(len({r["candidate_pool_sha256"] for r in records}), 1)
        self.assertEqual(len({r["candidate_count"] for r in records}), 1)
        for r in records:
            if r["returned_plan"]:
                self.assertTrue(r["metrics"]["meal_structure_valid"])
        strict = records[-1]
        if strict["returned_plan"]:
            self.assertTrue(strict["metrics"]["joint_experimental_success"])
        else:
            self.assertIn(strict["status"], ("infeasible","unknown_no_solution","no_eligible_food_for_slot"))

    def test_sodium_floor_returns_no_menu(self):
        case = self.cases[0]
        pool, _, _ = common_pool(self.foods, case)
        r = diagnose_sodium_floor(case, pool, max_time_seconds=2)
        self.assertIn(r["solver_status"], ("OPTIMAL","FEASIBLE","UNKNOWN"))
        self.assertNotIn("plan", r)
        if r["sodium_alone_incompatible_proven"]:
            self.assertEqual(r["solver_status"], "OPTIMAL")
            self.assertGreaterEqual(r["minimum_sodium_mg"], r["reference_mg"])
        also = diagnose_sodium_floor(case, pool, max_time_seconds=2, extra_reference_ids=("REF_SAT_FAT",))
        self.assertEqual(also["additional_enforced_reference_ids"], ["REF_SAT_FAT"])
        self.assertFalse(also["sodium_alone_incompatible_proven"])
        self.assertNotIn("plan", also)


if __name__ == "__main__":
    unittest.main()
