# POSHIKA Step 4E.2 — Offline personalized constraint engine

## Scope and intent
The evaluator resolves applicable research references from the existing version 2 evidence registry. It audits an already supplied four-slot synthetic or research day; it does not prescribe a diet, change food quantities, select foods, produce individualized clinical limits, or certify a plan as balanced or safe. Existing routes, meal planner, dataset and version 1/2 constraint registries remain unchanged. No database or frontend changes are included.

## Backend API (internal Python module only)
`backend/personalized_constraint_engine.py` exposes:
- `load_registry(root=ROOT)`: validates disabled v2 schema and evidence metadata.
- `resolve_profile(profile, preferences, registry)`: selects the research scope, condition rules and review reasons. Supports the snake_case and camelCase fields currently used in POSHIKA; rejects conflicting aliases.
- `evaluate_day(profile, day, foods, preferences=None, root=ROOT)`: returns a JSON-serializable audit with source titles/URLs, rule status, observed estimates, equivalent reference mass based on **actual planned energy**, unavailable data and a comparison summary.

For test inputs, profile requires age, known condition, and explicit research context flags (`pregnant_or_lactating`, `medical_nutrition_needs`, `eating_disorder_risk`, `special_activity_context`). Preferences must explicitly include an allergy list. These are **offline scope flags, not a new application intake form or self-certification**. Do not assume missing flags are false or assume unknown allergy status is safe. For unsupported age, a clinical condition, declared allergy, special context or unknown scope, the evaluator returns review-required states and does not evaluate numerical references. It retains applicable source-backed condition review metadata only; diabetes/PCOS/thyroid need clinical context before individualized nutrition rules could be used. The conservative existing research scope of 19–60 is used, not a universal clinical age range.

## Daily calculations
1. Validate all four existing meal slots (breakfast, lunch, snacks, dinner). Accept explicit portion weights, reject invalid weights and duplicate same-food entries within a slot. Use catalogue rates rather than client-supplied meal nutrient totals. Food ID missing or nutrient missing remains unknown.
2. For a metric with a complete data field, sum portion grams times nutrient amount per 100 g divided by 100. Known subtotals are labeled incomplete; if every value is missing, the subtotal is null, not zero.
3. Energy ratio checks compare nutrient energy (4 kcal/g for sugar, 9 kcal/g for fat) divided by energy actually summed across the selected day. For fibre density use 1000 times fibre grams divided by daily energy. The reference gram equivalence is calculated from actual planned energy for eligible ratios, not an intake prescription or recommended new target. Equality comparisons use decimals and cross-multiplication rather than rounded display ratios.
4. General sodium reference remains fixed. Activity, goal, sex, age and body measurements must not create unsupported nutrient thresholds. Existing energy estimation logic still requires reconciliation; this module introduces no new calorie target, BMR/TDEE multiplier, goal adjustment or protein factor.
5. Incomplete daily energy prevents numerical evaluation. Known partial upper-limit excess can be flagged when energy is complete; a missing value cannot establish compliance. Missing free sugars or trans fats remain blocked, even if externally inserted values are supplied without a revised registry. Proxy fibre and conditional total fat are labeled as such. An explicit disabled pilot can be inspected hypothetically, but no missing field is derived or auto-promoted, including when a previous trial supplied an unapproved derived value.

## Status interpretation
- `within_reference_estimate` / `outside_reference_estimate`: arithmetic comparison against a population reference, not overall nutritional quality or clinical suitability.
- `proxy_*` and `conditional_*`: evidence/data limitations retained. Not hard constraints.
- `known_subtotal_outside_upper_reference`: a known subtotal already falls outside the reference, with incomplete data. No complete observation issued.
- `not_evaluable_missing_data`, `registry_data_blocked`, `plan_energy_not_evaluable`, `incomplete_day_not_evaluable`: evidence or data unavailable.
- `profile_review_required`: no numerical evaluation due to unsupported or missing scope/clinical context.

The output always sets clinical compliance to not assessed. Food exclusions, preference scoring, true allergy/cross-contact assessment, energy adequacy, and medical appropriateness are separate requirements. No nutritional optimizer may interpret this research result as evidence that all requirements are met.

## Testing and next steps

Run from the project root:

```sh
python3 backend/test_personalized_constraint_engine.py
```

The twelve tests cover exact reference boundaries, energy-dependence, unchanged sodium reference, missing sugar and missing energy, the two blocked nutrients, incomplete day, age and special contexts, disease review, field aliases/allergy review, invalid rows and duplicates, actual catalogue plus explicit pilot, and refusal of a production-enabled registry. Synthetic test values are only software fixtures, not diet examples or recommendations.

The project still lacks free-sugar and trans-fat data, nine added-sugar records are incomplete, and all seven pilot foods lack sodium, sugars and saturated-fat fields. Recipe and yield estimates must not be represented as lab-verified. The two current profile routes use inconsistent goal factors and should be reconciled before integration. A separately benchmarked optimizer (Step 4E.3) can consume research comparison states, but a production solver needs validated energy and nutritional adequacy, feasible portion bounds, user preference exclusions, and clinical review gates. Any unevaluable or infeasible reference must be surfaced honestly. At least 90% defensible food-level source coverage is still a separate evidence audit goal; this module does not certify that threshold has been reached.
