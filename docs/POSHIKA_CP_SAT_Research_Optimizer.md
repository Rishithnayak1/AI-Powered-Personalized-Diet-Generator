# POSHIKA Step 4E.3 — Constraint-aware CP-SAT optimizer
Offline synthetic model, not a clinical meal planner. No live integration or user-specific dietary prescriptions.

## What was implemented

The new CP-SAT module chooses a main food and an integer 25 g portion quantity for each of the existing four daily meal slots. All 270 main-food records remain available in the catalogue; the seven supplementary pilot foods are excluded from automatic candidate selection. No recipe, production route, history, preference database or current greedy planner was modified. This is a one-day model; weekly repetition and diversity integration is pending.

The method is **Constraint Programming with a Boolean satisfiability (SAT)-based solver (CP-SAT)** using Google OR-Tools version 9.14.6206. It searches a combinatorial food-and-portion decision space subject to hard mathematical requirements. It is not a trained ML model. [Google CP-SAT documentation](https://developers.google.com/optimization/cp/cp_solver/).

## Decision variables and exact scaling

For each eligible food i, x_i is a Boolean selection variable; q_i is an integer number of 25 g portion units. Enforce q_i between the slot minimum multiplied by x_i and slot maximum multiplied by x_i (in portion units), one food in each meal slot, no equivalent dish twice in a day, and the existing diet rules: vegetarian only, non-vegetarian only, or two of each for omnivore. Reuse the current preference screening and equivalent-dish identity functions. Profiles with a declared allergy, unknown allergy status, unsupported ages, medical conditions or missing/special research context remain review-required and do not solve. Food ingredient screening alone is not an allergen certification.

For the published main-food CSV fields, which have four decimal places per 100 g, the scaled contribution of one 25 g unit is exactly rate_per_100g × 10,000. Total daily nutrients are therefore represented in units of 1/40,000 of the native unit. The solver requires integer coefficients and rejects rates with unsupported precision. Strict inequality uses the next lower scaled integer; energy-ratio constraints are cross-multiplied to avoid floating-point threshold rounding.

## Two explicit research modes

Both modes require manually specified, explicitly synthetic positive min/target/max bands for the five tested metrics: energy, protein, available carbohydrate, total fat, and fibre. No new BMR, TDEE, calorie goal, disease restriction, or real user target calculation is performed.

- **macro_only:** enforce synthetic bands and food-selection constraints; audit but do not enforce the population nutrient references. This is a controlled comparison mode, not a recommended fallback.
- **reference_constrained:** additionally enforce the three currently research-evaluable reference comparisons from v2: estimated sodium, saturated-fat energy share, and known added-sugar energy share. These are experimental model constraints, not clinical prescriptions. Only records with complete required data enter this mode's candidate pool. The nine missing added-sugar records are not deleted or permanently excluded; their IDs and fields are reported. No values are imputed. Free sugar and trans fat remain unassessable, fibre's WHO naturally occurring reference is only proxy data, and total-fat population guidance is conditional. These are not silently enforced or declared met.

Reference constraints operate on daily sums, not on the presence of a specific ingredient in a food. Example mathematical form: 9 × total saturated fat grams <= reference energy fraction × total energy kcal. The estimated sodium comparison is strict and not raised with physical activity. The existing section 4E.2 evaluator independently verifies the three enforced reference comparisons on any returned candidate solution. It does not assess clinical compliance.

## Objective and solver semantics

Minimize integer-weighted relative absolute deviations from the five supplied synthetic targets; add smaller penalties for deviation from the existing meal energy shares; give a small bonus to preferred ingredients. Coefficients are engineering choices, not medically validated weights. All mandatory selection, band, and active reference constraints are applied before objective comparisons. A selected plan's portions, diet structure, equivalent dishes, and all five macro/fibre totals are independently rechecked against the supplied data.

The CP-SAT solver uses one worker, fixed seed, time and deterministic-search limits, with presolve and symmetry detection disabled: an initial large-catalogue experiment was stopped because presolve did not return promptly in the isolated environment. This tuning improved the subsequent smoke test; limits are solver settings and do not guarantee an operating-system hard cutoff. Use a separate process/watchdog for large benchmark runs if needed.

- OPTIMAL: proved best for the defined mathematical test objective and model.
- FEASIBLE: a valid model solution found; optimality not proved.
- INFEASIBLE: proved no solution exists for this particular model and supplied bands.
- UNKNOWN: no conclusion available within the search limits. Not proof of infeasibility.
- MODEL_INVALID: configuration/implementation error; no plan returned.

Before solver execution, if a required meal has no eligible candidate, report that explicitly. In all failed or inconclusive cases output no plan and never automatically relax requirements or rerun a different mode. A research solution is not “nutritionally balanced”, safe, or clinically approved.

## Run locally without changing the app's venv

Use a separate environment outside the repository, with compatible Python (the pinned release has macOS ARM64 wheels; consult release compatibility if your interpreter is newer):
```sh
python3 -m venv "$HOME/.venvs/poshika-cpsat"
source "$HOME/.venvs/poshika-cpsat/bin/activate"
python3 -m pip install -r backend/requirements-cpsat.txt
python3 backend/test_cpsat_meal_optimizer.py
```
Do not start the production API using this research environment. Existing app uses its original .venv. [Pinned OR-Tools release](https://pypi.org/project/ortools/9.14.6206/).

Nine tests cover exact scaling, strict sodium and added-sugar boundaries, saturated fat threshold precision, missing data handling, preference exclusions and bonuses, omnivore/equivalent-dish structure, profile review gates, malformed inputs, and a real-catalogue synthetic smoke test. All numerical example target bands are fabricated software fixtures; they are not intended for actual users.

## Remaining work
Step 4E.4: compare the daily experimental solver with the greedy heuristic under equal synthetic targets, eligibility and portion constraints; compare many cases, solve time/status, optimality gap and common scoring/target deviations. Account for infeasible and unknown results, distinguish duplicated menus from unique evaluations, and do not claim CP-SAT is superior before the benchmark. Current clinical constraints, real user energy adequacy, the inconsistent existing API goal factors, complete food-level evidence coverage (90% goal), missing nutrient fields and weekly constraints remain separate review/integration tasks.

## Initial full-catalogue smoke results — 27 December 2026

One explicitly artificial test scenario was run for each supported diet category, first with macro bands only, then with the additional three research references. Results below are sodium estimates from the model, not measured or personalized limits.

| Diet category | Macro-only solution / sodium estimate | Reference-constrained solution / sodium estimate |
|---|---:|---:|
| Vegetarian | OPTIMAL / 2,320.87 mg | OPTIMAL / 1,933.18 mg |
| Non-vegetarian | OPTIMAL / 3,680.61 mg | OPTIMAL / 1,998.83 mg |
| Omnivore | FEASIBLE / 3,892.44 mg | FEASIBLE / 1,876.12 mg |

All six trials returned a model solution, and the three reference-constrained trials independently passed the three enforced reference comparisons. The omnivore solutions were feasible, but optimality was not established. Model solve time was approximately 0.28–2.65 seconds in this test environment after adjusting presolve. This is not a comparison against the existing greedy algorithm, and the six runs do not establish general performance or clinical compliance.

The script `python3 backend/smoke_cpsat.py` reproduces the trials; solver outcomes and elapsed times can differ by machine. The nine new tests and 25 existing tests passed (34 total).
