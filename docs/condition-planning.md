# POSHIKA condition-aware meal planning

## Wording for the conference paper

POSHIKA selects weekly menus from a shared catalogue of 270 dishes. In the diabetes reference workflow, the system filters recorded portions by optional meal-specific available carbohydrate ranges and enforces a supplied daily range through mixed-integer linear programming. The planner checks each day's four selected meals against sodium and fibre-density constraints and favours lower added-sugar density. In the PCOS reference workflow, the system uses general adult maintenance references and ranks feasible combinations by estimated added-sugar density, fibre density and selected primary ingredients. These are software constraints and ranking preferences. Clinical outcomes and individual glycaemic responses were outside the evaluation.

## Using the controls

- For diabetes, open **Available carbohydrate ranges (g)**. Enter the minimum and maximum for each relevant row. Select **Apply and generate**. The displayed requested ranges persist across regeneration while this view remains mounted. Use **Clear carbohydrate ranges** to remove them. No ranges are inferred or stored in the profile.
- Use only bounds expressed as available carbohydrate, which excludes fibre. Total carbohydrate and available carbohydrate differ. All bounds are inclusive. The daily sum covers breakfast, lunch, snacks and dinner only. Values are checked before display rounding.
- **My Nutritional Ranges** enables the existing scaled-portion review workflow. For diabetes the two daily carbohydrate intervals must overlap. Both apply through their intersection. Meal bounds still apply. Resetting one form leaves the other form active.
- The PCOS maintenance reference remains based on estimated expenditure. The separate supplied-range review uses the existing energy goal preference and optional supplied limits. No automatic calorie deficit or surplus is introduced.
- A failed search returns no timetable. A timeout does not establish infeasibility. Never silently widen supplied bounds.

## Implementation and interpretation

Diabetes reference generation requires estimated sodium below 2,000 mg and fibre at least 14 g per 1,000 kcal for the selected day. It checks supplied carbohydrate ranges again using decimal arithmetic and the catalogue serving weights. The scaled review path filters portions with the existing per-meal comparator and verifies daily totals. The dashboard sends carb_ranges with basis available_carbohydrate_estimate, an optional daily pair and optional meals. Each meal uses the same carb_basis plus meal, minimum and maximum. Unknown carbohydrate bases are excluded when limits apply.

PCOS maintenance candidates retain the existing reference checks, including at least 25 g fibre, sodium below 2,000 mg and saturated fat at most 10% of energy. In custom review, the supplied bounds govern feasibility. Recipes need usable fibre and added-sugar estimates. The planner excludes proxy added sugar and missing required data.

For each candidate day compute added sugar and fibre in grams per kcal. Cap the fibre reward at the candidate median, then independently rescale both densities to the interval [0, 1]. A constant feature contributes zero. Let P be the fraction of meals whose original primary ingredient matches the pulse, oats or millet list in meal_planner.py. The solver adds (scaled sugar − scaled capped fibre − P) / 256 to the cost to minimise. The fixed-serving review fallback scores individual meals. The median and weights are engineering choices. The primary ingredient is a catalogue label and does not establish whole-grain content, processing level or glycaemic index. A diet with no matching ingredients receives no ingredient benefit.

The planner samples candidate days before weekly selection in flexible and maintenance reviews. Optimality over the entire recipe space is unproven. Diabetes generation does not calculate GI, GL or medication doses. PCOS ranking does not predict or treat insulin resistance.

## Verification

Run from backend with the project virtual environment active.

    python -m unittest -v test_condition_planning test_condition_review test_condition_target_comparison test_backend_integration

The new tests use synthetic ranges, mocked saved-profile access and the real catalogue and solver. They test software behaviour. They provide no evidence of clinical efficacy.

## References for interpretation

- [International evidence-based PCOS guideline, 2023](https://www.monash.edu/__data/assets/pdf_file/0003/3379521/Evidence-Based-Guidelines-2023.pdf), especially section 3.3 on sustainable dietary choices.
- [ADA Standards of Care in Diabetes, 2027, section 5](https://diabetesjournals.org/care/article/50/Supplement_1/S95/173034/5-Facilitating-Positive-Health-Behaviors-and-Well), for individualised nutrition planning.

Neither source establishes the specific ranking weights used in POSHIKA.

## Phase 5 · Adaptive diabetes portions

With supplied available carbohydrate ranges, automatic reference generation first tries recorded servings. Only a proven infeasible fixed search triggers a second search over 75%, 100% and 125% of the original serving. The alternate weights are rounded to two decimal places and limited to 1,000 g. Meal bounds are checked after scaling. Every recipe component is scaled proportionally. This is a software search range taken from the existing target-review workflow. It is not a clinical portion prescription.

The solver charges one extra objective unit per adjusted meal to favour catalogue portions. This penalty equals the width of the random variety term. It does not guarantee the fewest adjustments. The same recipe identity is used for all portions when enforcing the three-use weekly cap. The second search retains diet, exclusion, sodium, fibre density and carbohydrate requirements. A timeout is reported separately from infeasibility. Each solver call has its own ten-second search budget.

The API reports scaled_meals, reference_serving_g (selected weight), catalogue_serving_g (original weight) and portion_scale. For a plate named “2 jonna rotte + Telangana mutton curry” at 75%, serve 1.5 rotte and three quarters of the curry. Ingredient lists describe the original recipe.

### Reproducible software checks

From backend, run python -m unittest -v test_adaptive_portions test_condition_planning test_condition_review test_condition_target_comparison test_backend_integration.

For an exploratory comparison, the same fixed-serving and adaptive scenarios used seeds 42, 43 and 44, no individual exclusions, 140–200 g available carbohydrate per day and 5–75 g per meal. The values are synthetic test inputs. Fixed servings yielded three of three vegetarian weeks, zero of three non-vegetarian weeks and three of three omnivore weeks. With the fallback the planner returned all nine weeks. Each non-vegetarian week used one 75% portion in this run. The other six weeks used only original servings. Each of the 63 days met the tested carbohydrate, sodium, fibre and diet rules. Each week met the repetition cap. This experiment assesses feasibility for a single set of bounds, not health outcomes or performance across a patient population.
