# POSHIKA Phase 9 Final Chatbot Validation

## Summary

Phase 9 completed focused constraint integration, an independent strict entity evaluation, corrected authenticated latency/persistence benchmarking, authenticated integration coverage, browser interaction checks, and frontend/backend regression validation.

No external LLM was introduced, no approved food record was modified, no production database was used, and no commit or push was performed.

## Intent classification

The production-equivalent classifier evaluation reported:

- Accuracy: 89.5833%
- Macro-F1: 89.12296%
- Weighted-F1: 89.12296%
- Mean inference time: 0.06199 ms

## Strict entity extraction

The independent 64-case Phase 9 dataset contains complete annotations and was not used to tune the parser. It reported:

- Strict complete-query accuracy: 84.375%
- Food: precision 100%, recall 87.5%, F1 93.33%
- Quantity: precision/recall/F1 100%
- Unit: precision/recall/F1 100%
- Nutrient: precision/recall/F1 91.43%
- Multiple nutrients: precision/recall/F1 85.71%
- Numerical bounds: precision 100%, recall 94.12%, F1 96.97%
- Strict/inclusive operator metadata: precision/recall/F1 73.33%
- Exact day and resolved date: precision/recall/F1 100%
- Meal, diet preference, temporary preference and exclusions: 100%
- Contextual reference: 100%

The preserved Phase 8 100-case annotation-agreement benchmark remains 100% complete-query agreement in [the Phase 8 report](/Users/rishithnaik/Desktop/POSHIKA/reports/phase8_entities/report.json). It is a historical agreement benchmark, not the independent strict Phase 9 evaluation.

## Constraint and multi-turn reliability

- Authenticated contextual lookup: 6/6 successful.
- Authenticated meal replacement proposals: 6/6 successful.
- Constraint violation observed in validated replacement proposals: 0/6.
- Multi-turn task success rate in the authenticated benchmark: 100%.
- Contradictory numerical constraints are rejected.
- Strict and inclusive bounds are tracked separately.
- Temporary exclusions are combined with permanent preferences/allergies.
- Replacement candidates must differ from the existing meal.
- Unavailable planner nutrient categories are rejected rather than silently ignored.

## Confirmation and persistence

The isolated authenticated latency benchmark:

- Generated and confirmed a real initial timetable proposal.
- Confirmed a real replacement proposal using its returned proposal ID.
- Verified two persisted meal-history rows.
- Measured cancellation separately.
- Used nearest-rank p95 with cold requests excluded from warm statistics.

## Authenticated latency

Warm p95 values in milliseconds:

- Nutrition lookup: 35.871
- Contextual query: 22.921
- Ingredient calculation: 34.481
- Recipe retrieval: 84.034
- Meal replacement: 185.729
- Cancellation: 1.797

All benchmark tasks returned HTTP 200 and achieved a 100% task-success rate.

## Condition/diet workflows

All nine healthy/diabetes/PCOS by vegetarian/non-vegetarian/omnivore combinations were exercised:

- Healthy: 3/3 generated authorized timetable proposals.
- Diabetes: 3/3 generated authorized reference timetable proposals.
- PCOS: 3/3 returned expected clinical-review-required outcomes without bypassing the workflow.
- Contextual authenticated lookup succeeded.
- Authenticated user isolation was verified.

## Browser interaction

An actual browser login and authenticated chatbot interaction passed against the isolated test server:

- `protein in 200 g paneer`: visible response shown.
- `how many calories does it contain?`: visible contextual response shown.

The browser correctly exposed unavailable verified nutrient values rather than fabricating zero.

## Regression tests

- Focused chatbot tests: 16 passed.
- Frontend production build: passed.
- Non-CP-SAT backend regression run: 151 passed, 7 failed.
- Full backend suite could not complete because the installed OR-Tools 9.14 native extension segfaulted under Python 3.13.

The 7 reproducible non-CP-SAT failures are pre-existing dataset/schema drift:

- Catalogue contains 383 records while tests expect 270 and an older identity signature.
- Added-sugar refinement coverage expects 270 records.
- Daily-limit tests expect older saturated-fat key/bound behavior.
- Live-reference audit test expects audit version 2 while the active audit reports version 4.

## Remaining limitations

- The independent entity benchmark is 84.375% strict complete-query accuracy; the parser is not yet at 100%.
- Ambiguous short food names such as bare `rice` are intentionally not silently resolved.
- Verified paneer protein/calorie values remain unavailable in the active record.
- CP-SAT tests remain blocked in this Python 3.13 environment by an OR-Tools native segfault.
- The browser run covered authenticated login, dashboard load, and two chatbot interactions; it did not exercise every frontend control.
