# Planner runtime evaluation

## Restoring a general plan

The dashboard already requests resume=true. The backend now looks up the latest history entry for the authenticated user before invoking the weekly solver. It checks the current assessment, diet, targets, preference version, recipe eligibility, saved portions, nutrient limits, variety and audit. A failed check falls back to generation. A fresh request with resume=false bypasses restoration. Explicit meal changes still use the revision workflow. No database migration or shared response cache is required.

For timing, use a synthetic female profile aged 25, height 165 cm, weight 65 kg, medium activity and weight loss. Preload one seven-day plan per diet in separate in-memory SQLite databases. Use the same valid saved payload on both versions, no preferences and version 0. Measure generate_personalized_plan with resume=True using time.perf_counter. Assert the history ID and seven returned days match. POSHIKA_resume_times.csv records one prior call and five updated calls per diet. This is a local route benchmark with simulated preference access. Timings exclude HTTP transport, authentication, disk latency and browser rendering. They cannot be used as fresh solve times.

## Fresh review generation

The review solver now builds the large seven-day constraint matrix only in the fixed-serving fallback. In the sampled search, it screens energy before summing the remaining nutrients, then applies the full checks once. Candidate ordering, solver budgets, quality scores and post-solve verification are unchanged. The general planner's first solve and automatic diabetes reference solver are unchanged.

POSHIKA_fresh_review_times.csv records three paired fresh PCOS calls per diet for the same profile with synthetic energy bounds of 1,850 to 2,450 kcal/day. Each call uses generate_pcos_reference with no preferences. The earlier implementation runs first on trials one and three, second on trial two. Compare all returned days, meals and nutrient estimates for equality. Use per-diet median seconds and keep both raw timings. The first call includes library startup. Local timings can vary with hardware and concurrent work. No claim about other profiles, clinical outcomes or production latency follows from this experiment.

## Regression tests

Run the following from backend with the project environment activated.

    python -m unittest -v test_fast_resume test_pcos_energy test_diabetes_daily_ranges test_general_targets test_backend_integration test_condition_review test_condition_target_comparison test_condition_planning test_adaptive_portions
