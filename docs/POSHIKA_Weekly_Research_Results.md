# Seven-day CP-SAT research results — 28 December 2026

The following observations are the team-reported MacBook Air runs using the
existing refined catalogue and the synthetic smoke fixture. These are engineering
experiments, not measured intake, clinical validation or production diet plans.
All source estimates and missing fields retain their original limitations.

| Experiment | Candidate count | Completed days | Solver status | Model solve time (s) |
|---|---:|---:|---|---:|
| Sequential vegetarian, reference-constrained | 149 initially, 141 on Sunday | 6 | Sunday INFEASIBLE | 0.485 summed |
| Joint vegetarian, reference-constrained | 149 | 7 | OPTIMAL (feasibility) | 4.593363 |
| Joint nonvegetarian, reference-constrained | 112 | 0 (no week) | INFEASIBLE | 0.045536 |
| Joint omnivore, reference-constrained | 261 | 7 | OPTIMAL (feasibility) | 4.970210 |
| Joint nonvegetarian, macro-only | 120 | 7 | OPTIMAL (feasibility) | 0.036429 |

In the two successful reference-constrained joint cases, all three enforced
estimated reference checks succeeded for all seven days (21 observations
per week), with 28 meals and a maximum of three appearances per equivalent
dish. The omnivore case maintained 14 vegetarian and 14 nonvegetarian meals.
The feasibility model has no target-deviation objective; OPTIMAL does not
establish clinical validity or the best nutritional match.

The nonvegetarian macro-only case returned a week but exceeded the estimated
sodium reference on all seven days. Added-sugar estimates were within the
experimental reference on all seven, and saturated fat was outside on Sunday.
The strict candidate pool is smaller (112 vs 120). This diagnostic demonstrates
that the broader macro-only model can solve; it does not isolate sodium as the
sole cause of strict infeasibility or establish that a nonvegetarian diet is
inherently unsuitable.

The joint research optimizer remains offline. The live nonclinical planner
uses its existing greedy heuristic with independent nutrient accounting and V1
population-reference warning metadata; the V2 research registry remains disabled
for production. Clinical targets, free-sugar compliance and individual dietary
adequacy are not assessed by these experiments. No dataset expansion, clinical
claim, missing-as-zero imputation or automatic constraint-relaxation fallback
was introduced.
