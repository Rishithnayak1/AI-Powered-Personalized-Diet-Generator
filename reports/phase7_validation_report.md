# Phase 7 validation report

Date: 2027-01-02 (IST)

## Scope and environment

- Python interpreter: `.venv/bin/python`, Python 3.13.14.
- Installed validation dependencies: pytest 9.2.0, scikit-learn 1.10.0, numpy 2.6.0.
- The dependency pins are recorded in [`backend/requirements-chatbot.txt`](../backend/requirements-chatbot.txt).
- No production database, approved catalogue record, or GitHub repository was modified.

## Implemented integration changes

- [`backend/chatbot.py`](../backend/chatbot.py) now extracts structured entities, resolves IST-relative days, avoids routing weekly-plan generation to progress lookup, and sends diabetes reference planning through the existing `build_weekly_plan(..., mode="reference_menu")` path. PCOS remains behind the existing dashboard clinical-review/reference workflow.
- [`backend/personalized_plan_routes.py`](../backend/personalized_plan_routes.py) makes meal-history persistence and pending-memory clearing one SQLite transaction when confirmation is successful.
- The active runtime loader returns 383 timetable records from the base catalogue plus approved additions; supplementary ingredient records remain separate and are not timetable candidates. No hardcoded 270-record chatbot assumption remains.
- Added synthetic, reviewer-authored evaluation tooling and outputs in [`backend/run_phase6_eval.py`](../backend/run_phase6_eval.py), [`backend/run_phase7_entities.py`](../backend/run_phase7_entities.py), [`reports/phase6_independent_208/`](../reports/phase6_independent_208/), [`reports/phase7_entities/`](../reports/phase7_entities/), and [`reports/phase7_model_manifest.json`](../reports/phase7_model_manifest.json).

## Test results

### Focused chatbot and clinical integration

Command: `python -m pytest -q test_chatbot_phase2.py test_chatbot_phase3.py test_chatbot_phase5.py test_condition_planning.py test_pcos_reference.py test_pcos_energy.py test_fast_resume.py test_backend_integration.py`

**38 passed, 20 subtests passed, 64 warnings.**

The direct planner workflow was exercised for all nine condition/diet combinations:

| Condition | Vegetarian | Non-vegetarian | Omnivore |
|---|---:|---:|---:|
| Healthy | PASS | PASS | PASS |
| Diabetes reference workflow | PASS | PASS | PASS |
| PCOS reference workflow | PASS | PASS | PASS |

The diabetes cases use the authorized non-therapeutic reference-menu mode. PCOS chatbot requests remain clinical-review/reference-form gated; the direct PCOS reference generator was used only to verify the authorized dashboard-equivalent workflow.

### Full backend suite

**237 passed, 22 failed, 59 subtests passed, 64 warnings, 104.36 seconds.**

The 22 failures reproduce the existing baseline and are not chatbot regressions:

- **Dataset/contract drift (11):** old tests still require 270 rows or the previous catalogue/evidence hash, while the active loader has 383 records; this affects added-sugar, catalogue migration, condition readiness, diabetes coverage, ingredient separation, and recipe-variant evidence tests.
- **Optimizer numeric contract (6):** benchmark/CPSAT paths reject newly precise calorie values such as `122.196104` under their integer-scale contract.
- **Daily-limit contract (4):** stale boundary expectations and a missing `saturated_fat_g_lt` key in the current limits interface.
- **Reference metadata contract (1):** live audit version is 4 while the test expects 2.

Tests were not weakened and no catalogue or evidence files were rewritten.

### Frontend

`npm run build` passed: TypeScript compilation and Vite production build completed successfully (`2160 modules transformed`).

The local Vite application loaded successfully in the browser. Unauthenticated API calls returned expected 401 responses. Authenticated chatbot interactions were **not executed** because no shared authenticated test account/session was available. Therefore nutrition cards, controls, theme switching, and dashboard refresh remain browser-level validation gaps; the production build is not being presented as interaction validation.

## NLP and entity benchmarks

### Independent intent benchmark

The preserved 48-query independent set is hashed and recorded in [`reports/phase7_model_manifest.json`](./phase7_model_manifest.json). The training corpus hash is unchanged. The frozen calibrated Linear SVM configuration is char-wb TF-IDF `(3,5)`, `C=4.0`, `CalibratedClassifierCV(cv=3)`, seed `20270101`.

- Production frozen-model evaluation: accuracy **89.58%**, macro F1 **89.12%**, weighted F1 **89.12%**.
- Tuned-model table evaluation: accuracy **85.42%**, macro F1 **84.10%**. This discrepancy is reproducible and reflects two different evaluation paths: the production model is trained from the full training corpus, while the tuned table is selected/evaluated within the training/evaluation routine. It is not evidence that the frozen model changed.
- The 208-query synthetic benchmark: accuracy **86.06%**, macro/weighted F1 **86.16%**, clarification proxy **12.98%**, mean classifier-call latency **1.212 ms**, p95 **0.874 ms**. These are reviewer-authored synthetic queries, not real user conversations.
- The 1.212 ms figure is classifier-call latency including first-use overhead in the benchmark. It is not end-to-end API latency. End-to-end response latency was not measured.

### Entity extraction benchmark

The separate 16-case reviewer-authored entity set is in [`reports/phase7_entities/report.json`](./phase7_entities/report.json). Results are exploratory because the sample is small:

| Entity | Precision | Recall | F1 |
|---|---:|---:|---:|
| Food | 1.000 | 0.400 | 0.571 |
| Quantity | 0.833 | 1.000 | 0.909 |
| Unit | 0.833 | 1.000 | 0.909 |
| Nutrient | 0.556 | 0.833 | 0.667 |
| Bounds | 1.000 | 0.800 | 0.889 |
| Day/date | 0.714 | 0.833 | 0.769 |
| Meal | 1.000 | 1.000 | 1.000 |
| Dietary preference | 0.667 | 0.667 | 0.667 |
| Contextual reference | 1.000 | 0.500 | 0.667 |

Complete-query extraction accuracy was **25.0%**. This identifies a remaining reliability limitation, especially for contextual references and compound requests; the benchmark must be expanded before claiming production-grade extraction quality.

## Reliability and remaining limitations

- Focused confirmation, cancellation, stale-profile/preference checks, duplicate-safe confirmation, and persistence regressions pass.
- Multi-turn task completion rate was not assigned a defensible percentage: the focused suite validates routing and state transitions, but no sufficiently large labelled task-success corpus was executed.
- Confirmation reliability was 100% on the exercised focused cases (all passed), not a production reliability estimate; high-contention concurrent confirmation was not run.
- User isolation and backend restart coverage are present in the existing focused integration tests, but high-contention browser-level concurrency was not run.
- A real rollback/failure-injection test across SQLite history and memory should still be added before final demonstration.
- Authenticated browser automation, end-to-end latency measurement, and a larger human-written entity benchmark remain open.
- The full-suite baseline must be reconciled with the active 383-record dataset, current precision contract, daily-limit schema, and evidence versions by the parallel backend/data work; these are not safe chatbot-local fixes.

## Readiness

The chatbot integration is suitable for focused demonstration of healthy/diabetes reference planning, PCOS clinical-review gating, multi-turn parsing, and confirmation safeguards. It is **not yet final-demo ready** for claims of complete backend regression health or authenticated browser interaction coverage until the listed baseline contracts and browser test account are resolved.
