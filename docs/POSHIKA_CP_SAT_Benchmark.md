# POSHIKA — Step 4E.4 Algorithm benchmark
27 December 2026 | Offline synthetic research only

## Executive finding

The CP-SAT macro-only model satisfied all five synthetic target bands in all 18 scenarios and improved the common five-metric relative-deviation measure compared with the adapted daily greedy heuristic. The strict reference-constrained model returned six solutions and proved 12 infeasible. This is a feasibility result for our catalogue and specific test model, not a medical recommendation, clinical accuracy claim, or justification for silently relaxing constraints.

## Experimental protocol

- 18 distinct predefined scenario combinations: 3 diet categories × 3 artificial target fixtures × 2 preference settings. These are software fixtures, not diets or participant data.
- 54 primary method attempts: 18 adapted daily greedy, 18 CP-SAT macro-only, 18 CP-SAT reference-constrained. Additionally, 12 minimum-sodium diagnostics and four one-reference-retained diagnostics were run on failed strict cases.
- Input: the existing 270 main-food catalogue with complete-case eligibility. The nine records without quantified added sugar are excluded from all three benchmark pools only, not from the dataset. The seven disabled pilots are not selected.
- Identical diet eligibility, preference exclusions, four meal slots, equivalent-dish uniqueness and 25 g portion grid across methods. Omnivore uses the existing first-day pattern: veg, nonveg, veg, nonveg, for all three methods.
- The adapted one-day greedy method reuses the existing per-slot weighted score, choose_portion function, and actual three-pass refine_day implementation, without prior-week repetition counts. It is NOT the deployed seven-day planner benchmark. The original local-score fat/carbohydrate targets match the synthetic targets used by CP-SAT.
- CP-SAT macro-only enforces the five artificial target bands. Reference-constrained adds the three research-evaluable comparisons: sodium, added sugars and saturated fat. The greedy method does not enforce those bands/references: we independently audit the same comparisons after its selections. Objectives differ, so raw solver objective values cannot be compared to the heuristic score.
- Bands are engineering tolerances, not clinical prescriptions. Medical, allergy and unsupported-scope profiles remain review-gated. Free sugars and trans fat remain unevaluable and are not counted as compliant. Total dietary fibre is a proxy for the naturally occurring fibre guideline. All estimates remain recipe-derived, not laboratory measurements.
- Solver uses one worker, fixed seed, configured five-second wall-clock limit and deterministic search limit. Times are end-to-end method call times after common pool preparation, including audit; environment-dependent and not a production latency guarantee. No automatic fallback.

Dataset SHA-256: `33054921c7e39a2fad00b76b2c8d450442360c46d63c38e33b329a944e88af2b`
Run: Python 3.12.16; OR-Tools 9.14.6206; Linux-6.18.64-x86_64-with-glibc2.41.

## Outcome counts (denominator = 18 attempted cases per method)

| Method | Returned | All 5 bands met | All 3 references met | Both bands and references met | Distinct returned menus |
|---|---:|---:|---:|---:|---:|
| Greedy daily | 18/18 | 2/18 | 0/18 | 0/18 | 14 |
| CP-SAT macro-only | 18/18 | 18/18 | 0/18 | 0/18 | 15 |
| CP-SAT reference-constrained | 6/18 | 6/18 | 6/18 | 6/18 | 3 |

CP-SAT macro-only: 18 OPTIMAL model solutions. Reference-constrained: 6 OPTIMAL, 12 INFEASIBLE. No UNKNOWN in this run. The greedy method returned all 18 without a mathematical feasibility certificate. The six strict successful cases correspond to only three distinct menu signatures; results from different scenarios are not independent clinical observations.

### By diet category (joint experimental success / six cases)

| Diet | Greedy | CP-SAT macro-only | CP-SAT constrained |
|---|---:|---:|---:|
| veg | 0/6 | 0/6 | 4/6 |
| nonveg | 0/6 | 0/6 | 0/6 |
| omnivore | 0/6 | 0/6 | 2/6 |

### Common nutritional target deviation (comparisons on all 18 returned plans)

For each plan, compute the five absolute percentage errors |estimated total − synthetic target| / target × 100, then average the five with equal weight. Average this value across returned plans. It is an engineering deviation metric, not a percentage of clinical accuracy.

| Metric | Greedy (18) | CP-SAT macro-only (18) |
|---|---:|---:|
| Mean absolute calories error (kcal) | 9.05 | 54.52 |
| Mean absolute protein error (g) | 2.76 | 7.65 |
| Mean absolute carbs error (g) | 26.54 | 34.46 |
| Mean absolute fats error (g) | 5.73 | 6.00 |
| Mean absolute fibre error (g) | 14.92 | 3.26 |
| Mean five-metric absolute relative error | 15.09% | 8.77% |

CP-SAT macro-only reduced the composite deviation by 41.9% relative to greedy, and had lower composite deviation in 18/18 paired scenarios. However, greedy achieved lower mean absolute energy, protein, carbohydrate and fat errors individually; CP-SAT substantially improved fibre error and enforced the entire target band. Do not say CP-SAT had lower error on every individual nutrient.

### Paired constrained comparisons (only six cases where both returned)

| Metric | Greedy on those same six cases | CP-SAT constrained (six) |
|---|---:|---:|
| Mean five-metric absolute relative error | 16.63% | 10.14% |
| Mean estimated sodium (mg/day) | 3400.14 | 1985.69 |

This conditional comparison is not an all-case average; the remaining 12 strict attempts returned no plan and must be counted in feasibility. Neither the daily greedy nor the macro-only CP-SAT method can establish sodium compliance merely by returning a model solution. Across all 18 attempts, zero daily greedy or macro-only plans met the sodium reference in this run.

### Speed (seconds, after common pool preparation)

| Method | Median all attempts | Median returned solutions only | Maximum all attempts |
|---|---:|---:|---:|
| Greedy daily | 0.094 | 0.094 | 0.202 |
| CP-SAT macro-only | 0.509 | 0.509 | 3.322 |
| CP-SAT reference-constrained | 0.180 | 1.061 | 1.446 |

The greedy routine is faster on this machine. The median across all strict attempts is influenced by rapidly proved infeasible cases. Do not interpret it as typical successful strict plan generation latency.

## Why did 12 strict cases fail?

We minimized sodium while retaining the exact common food pool, four meal slots, portion grid, and five synthetic target bands, omitting the three extra reference constraints for this diagnostic. Every minimum below is proved optimal by CP-SAT. This counterfactual analysis emitted no meal plan and is not an automatic fallback.

| Infeasible diet/fixture | Cases | Minimum estimated sodium with bands (mg) | Sodium alone incompatible? |
|---|---:|---:|---|
| veg-C | 2 | 2400.87 | Yes |
| nonveg-A | 2 | 2023.16 | Yes |
| nonveg-B | 2 | 2108.90 | Yes |
| nonveg-C | 2 | 2607.16 | Yes |
| omnivore-B | 2 | 1712.53 | No |
| omnivore-C | 2 | 2285.26 | Yes |

Ten of 12 failed cases are impossible on sodium alone with the five fixed bands. In the two omnivore-B scenarios, the model can achieve an estimated minimum 1,712.53 mg without the other two extra references. Retaining added sugar leaves that minimum unchanged; retaining the saturated-fat reference instead raises the proven minimum to 2,010.94 mg. This isolates a sodium–saturated-fat trade-off in those specific cases, without changing or dropping any reference in the strict solver.

These mathematical floors depend on the exact recipe values, selected test bands, grid, one-main-per-slot structure and fixed omnivore pattern. The small excess values and all nutrient observations are model estimates. Different reviewed portion combinations or available foods could change the result. This is not evidence that the physical dishes or any diet category are inherently unsuitable.

## Recommendation before production integration

1. Keep all 270 foods and the seven pilot foods intact. Do not silently relax evidence-based references or exclude all foods containing salt/sugar.
2. Resolve coverage and source-backed recipe/portion uncertainty, especially shared components and quantification gaps. Research feasible multi-component portions and the pilot data rather than removing dishes. Keep any variants separate, verifiable and clearly identified.
3. Reconcile the differing existing energy assessment logic, validate all actual user target derivations and clinical review gates, and test a full week including repetition and variety. The present benchmarks are one-day synthetic comparisons only.
4. Repeat the controlled benchmark when the feasible search space changes. Monitor both returned-plan quality and no-plan counts; treat solver UNKNOWN differently from proven infeasible.
5. Defer activating CP-SAT in production until the infeasibility/reporting behavior, evidence coverage, target applicability, nutrition adequacy and weekly functionality are validated.

## Reproduce

Use the separate CP-SAT research environment created in Step 4E.3. From the project root:

```bash
python3 backend/test_benchmark_cpsat.py
python3 backend/benchmark_cpsat.py --output POSHIKA_benchmark_local.json
```

The JSON output contains scenario definitions, 54 primary records, method and paired summaries, candidate-pool and menu hashes, all 12 sodium-floor and four additional-reference diagnostics. It intentionally omits recommended meal lists; the benchmark can be rerun locally. All 6 new protocol tests and 34 existing tests passed (40 total) in the isolated research environment. No dataset or production application code changed.

### Source methodology

- Existing POSHIKA greedy functions in backend/meal_planner.py; offline CP-SAT module and v2 constraint registry from Step 4E.1–4E.3.
- [Google OR-Tools CP-SAT](https://developers.google.com/optimization/cp/cp_solver/) for integer model and status definitions.
- [WHO sodium guideline, 2012](https://www.who.int/publications/i/item/9789241504836), [ICMR-NIN Dietary Guidelines for Indians, 2024](https://www.nin.res.in/dietaryguidelines/pdfjs/locale/DGI24thJune2024fin.pdf) and [WHO saturated fatty acid and trans-fatty acid guidance, 2023](https://www.who.int/publications/i/item/9789240073630) are already registered as population reference sources in the project; numerical comparisons here are synthetic experiments, not individualized advice.
