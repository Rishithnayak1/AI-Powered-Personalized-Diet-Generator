# POSHIKA – Step 4E.5: Constraint conflict diagnosis

**27 December 2026. Offline synthetic engineering benchmark, not a diet prescription.**

## Goal

Diagnose the six infeasible cases from Step 4E.4B without removing any existing food, modifying the 270-row refined catalogue or seven-row supplementary CSV, relaxing any production reference, or enabling the pilot for automatic use.

The diagnostic reuses the exact same complete-data preference-filtered main pool, fixed omnivore pattern, four main meal slots, 25 g grid, distinct-item restrictions, existing main and combined-slot weight limits, exact pilot source rates and eligibility. It permits at most one optional accompaniment per eligible slot. The seven pilot foods are eligible as accompaniments only at breakfast, lunch and/or dinner; no pilot is eligible for snacks. Allowing four sides has therefore the same mathematical capacity as three. These are engineering configuration changes, not recommendations about how many foods or how much to eat.

The synthetic fixtures are identical to the 18 earlier benchmark cases (three diets × three test-band fixtures × two preference cases). All six failures are fixture C. The scripts retain the established profile-review gate: minors, clinical contexts, allergy review, missing research flags and other unsupported situations do not get solved. Neither user data, menus, nor computed individual targets are produced.

## Method

CP-SAT isolates constraints by constructing explicitly named diagnostic models:

- Strict two-side, three-side and four-side satisfaction models: all five macro bands and all three existing registry references.
- Sodium minimization with all macro bands, temporarily omitting numeric reference constraints only in the diagnostic model.
- Sodium minimization with the added-sugar and saturated-fat references still enforced, omitting sodium only in the diagnostic model.
- Energy maximization with all reference constraints and all other macro bands, temporarily omitting just the synthetic energy lower bound.
- Repeating sodium-floor tests under three-side capacity for the four remaining cases. For the omnivore pair, isolate saturated fat and added sugar individually.

Constraint removal is used solely to identify a mathematical conflict; no such result is returned as a plan. A sodium floor is declared proven only when the solver returns an OPTIMAL minimum at or beyond the strict sodium reference. Unknown statuses are not infeasibility proofs. Each feasible witness is independently recalculated using exact decimal rates for all selected main/side quantities. Checks also enforce selection, distinct identities, eligibility, duplicate-ingredient screen, portion bounds and active bands/references. No identities or quantities from witnesses are exported.

The previously recorded general-population reference registry is unchanged; its medical applicability is not asserted here. Source and method details are in the earlier research reports and registry.

## Results: original two-side model

The two synthetic preference cases produced the same minima within each diet. All six were proven infeasible with all references and two sides; sodium alone was sufficient to cause incompatibility in all six.

| Diet | Minimum modeled sodium with five bands, mg | Minimum with added-sugar + saturated-fat references also enforced, mg | Strict three-side status (two preference cases) |
|---|---:|---:|---|
| Vegetarian | 2086.76175 | 2107.274375 | Both feasible |
| Nonvegetarian | 2265.471025 | 2375.240975 | Both infeasible |
| Omnivore | 2044.751825 | 2230.146725 | Both infeasible |

Removing the energy lower bound alone (while leaving all other bands and references) permits a maximum estimated energy of 2005.0081 kcal in the two vegetarian fixture-C cases, below their synthetic lower band. For the nonvegetarian and omnivore fixture-C pairs, the resulting model is still infeasible; the energy lower bound is not the sole conflict. No personal energy requirements or changes to dietary intake are inferred from these values.

## Three-side model: all 18 original fixtures

| Diet | Strict solutions returned | Infeasible |
|---|---:|---:|
| Vegetarian | 6/6 | 0 |
| Nonvegetarian | 4/6 | 2 |
| Omnivore | 4/6 | 2 |
| Total | 14/18 (77.8%) | 4 |

For comparison: the earlier benchmark had 6/18 (33.3%) with no pilot, 10/18 (55.6%) with at most one, and 12/18 (66.7%) with at most two. All 12 previously feasible cases remain feasible. The additional two success cases are the vegetarian fixture-C pair. All 14 witnesses passed independent validation; these are satisfaction results, not a nutrition objective optimization or medical outcome. OR-Tools reports OPTIMAL for a solved satisfaction model even though no nutrition-quality objective is optimized. The main-food pool and references did not change. No new user-facing menu generation is enabled.

## Remaining four cases: conflict isolation with three sides

| Diet | Sodium minimum, five bands only (mg) | Sodium minimum, five bands plus both other references (mg) | Interpretation |
|---|---:|---:|---|
| Nonvegetarian (2 cases) | 2265.471025 | 2375.240975 | Sodium alone already conflicts |
| Omnivore (2 cases) | 1978.573525 | 2116.4429 | Sodium alone feasible; joint conflict |

In the omnivore pair, enforcing only saturated fat in addition to the five bands gives the same sodium minimum of 2116.4429 mg. Enforcing only added sugar gives 1978.573525 mg. Thus sodium and saturated fat are independently sufficient as a pair to produce the remaining omnivore conflict in this test model. This does not establish a medical diagnosis or imply that real users cannot meet their needs. It identifies a limitation of the tested recipe rates, admissible combinations and model structure.

## Next recommended work: component-level evidence audit

Target the four unresolved fixtures, first auditing sodium contributions and saturated-fat sources in the eligible recipe pool with exact component ingredient weights, cooked yields, source records and retained oils. Separate intrinsic sodium and added salt, and separate different contributing fats. Any new recipe variant must have explicit ingredient quantities, evidence and an independently recalculated cooked yield/nutrient record; do not simply multiply sodium values by an arbitrary factor, change a number without changing the associated recipe, or delete existing foods. Keep proposed variants separate and disabled until validated. Do not promise another percentage-point improvement before testing.

The present findings quantify synthetic engineering feasibility; they do not establish 90% whole-catalogue evidence coverage, clinical safety, or individual nutrition recommendations.

## Reproduction

Run from the project root with the existing isolated CP-SAT environment:

```bash
python3 backend/test_pilot_conflict_diagnostics.py
python3 backend/pilot_conflict_diagnostics.py --output conflict_matrix_local.json
python3 backend/pilot_conflict_diagnostics.py --all-three-side --output three_side_local.json
python3 backend/pilot_conflict_diagnostics.py --remaining-three-side --output remaining_local.json
python3 backend/pilot_conflict_diagnostics.py --omnivore-reference-isolation --output omnivore_isolation_local.json
```

Each command writes a new JSON report only (choose fresh filenames on repeat runs). The experiment produced 66 diagnostic attempts, including the 18-case strict three-side retest. All had proven OPTIMAL or INFEASIBLE statuses in this environment; different hardware/time limits may produce UNKNOWN instead. This patch adds offline code, regression tests and documentation only.
