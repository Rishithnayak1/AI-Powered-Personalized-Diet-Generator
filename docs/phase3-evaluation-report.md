# POSHIKA Phase 3 evaluation report

## Scope

Phase 3 preserves the 270-food catalogue, the existing diet planner, adaptive
portion search, supplied carbohydrate constraints and health-condition gates.
No catalogue row, nutrient constraint or dataset evidence digest was rewritten.

## Backend failure investigation

The original full backend run reported 11 failures:

| Area | Count | Root cause | Disposition |
| --- | ---: | --- | --- |
| `test_daily_limits.py` | 4 | Compatibility expectations used the former `saturated_fat_g_lt` name and thresholds that do not match the current inclusive/energy-based rules. | Not weakened or changed. The current strict and inclusive constraints remain intact. |
| `test_food_preferences.py` | 1 | Soft variety filtering could exhaust candidates and incorrectly report infeasibility. | Fixed: bounded recovery retries with the same hard nutrient constraints and may relax only the soft repetition preference. |
| `test_live_reference_audit.py` | 1 | Test expects audit version 2 while the implementation emits version 4. | Not changed; version 4 reflects the current audit schema. |
| `test_pilot_conflict_diagnostics.py` | 2 | Diagnostic tests assume an exact side count and a proven conflict, while the solver mode declares a maximum side count and returned a feasible witness. | Not changed; production constraints are not altered for a synthetic diagnostic expectation. |
| `test_recipe_variant_candidates.py` | 3 | The recorded catalogue digest no longer matches the current 270-food file. | Preserved as a dataset-integrity failure; no automatic digest rewrite or catalogue edit. |

## Chatbot

- Added colloquial, indirect and conversational training families.
- Added word-boundary and character-boundary TF-IDF features.
- Tuned Logistic Regression and Linear SVM `C` over `{0.5, 1, 2, 4}` with deterministic four-fold cross-validation.
- Held-out evaluation: 280 examples from independent linguistic families.
- Best model: Logistic Regression, 80.36% accuracy and 0.813 macro-F1.
- The classifier remains intent-only; nutrition arithmetic, entity extraction and
  planner operations remain deterministic.

## Nutrition evidence

Chatbot-only ingredient estimates now use seven disabled, source-backed plain
ingredient rows from the supplementary evidence table: rice, mung beans,
lentils, chickpeas, cowpeas, soybeans and kidney beans. They are not candidates
for automatic meal planning. Unknown ingredients continue to be refused.
Source records and URLs are in `reports/chatbot_unlisted_ingredient_audit.json`.

## Authenticated conversational memory

Chat context is stored in the authenticated user's `chat_memory` row, keyed by
the existing user foreign key. It stores only the bounded recent turns, the
last nutrition food context and pending confirmation payload. The API still
requires the existing session dependency, and deletion of a user cascades to
the memory row. End-to-end tests verify authentication, cache-reset recovery
and user-scoped persistence.

## Validation

Focused Phase 3 tests pass, including carbohydrate ranges, meal regeneration,
intent training and authenticated chatbot persistence. The remaining full-suite
failures are the compatibility/version/dataset-integrity cases listed above;
the catalogue digest mismatch remains intentionally unresolved pending a
human decision about which exact data release is authoritative.

## Limitations

The classifier evaluation is synthetic and held out by linguistic family; it
is not a production traffic benchmark. USDA ingredient values describe the
specified cooked/plain states and are not individualized medical advice. The
chat memory payload is durable but does not yet provide user-facing deletion or
export controls.
