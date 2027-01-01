# General planner target matching

The existing estimator calculates protein from weight and the goal factor, rounds fat to 25% of estimated energy divided by 9, then rounds the remaining calories divided by 4 for available carbohydrate. The benchmark totals reconcile exactly at 1,946 kcal (78 g protein, 287 g available carbohydrate and 54 g fat). Rounding carbohydrate to whole grams can introduce up to 2 kcal of discrepancy. Catalogue energy is independently estimated, so matching every value exactly is not guaranteed.

For each day the MILP now minimises the sum of relative absolute deviations from these four targets. Energy has weight 4 and each macro has weight 1. The original per-item cost for meal energy share, favourites and repetitions has weight 0.65, plus 0.04 for each existing occurrence outside that day. These are engineering weights tuned on the demonstration profile. Hard limits and recipe eligibility are unchanged. This is a sequential daily search with weekly counts. It cannot establish a globally optimal week.

A search runs for up to 1.5 seconds per day with a 5% relative gap setting. An available feasible solution may be used on timeout. Without one on timeout, the prior scoring method is retried for up to 15 seconds with the same hard limits. Generation time and results may vary by hardware. Older saved plans are retained. Newly generated plans carry all four targets into revisions. Legacy calls without carbohydrate and fat targets retain the old behaviour.

## Benchmark protocol

Generate the general plan with age 25, female, 165 cm, 65 kg, medium activity, weight_loss and no preferences. Use each of veg, nonveg and omnivore with seed 42. Call build_weekly_plan with target_calories=1946 and target_protein=78. For the updated arm also supply target_carbs=287 and target_fats=54. Recompute daily totals from per-100-g values times selected grams divided by 100. Average absolute differences from the corresponding target over seven days per diet. Distinct recipes use the planner's food_key. The comparison CSV uses archived results for the earlier run. Timing is indicative because system load differed between runs.

The comparison covers one profile used for tuning. It is an exploratory software benchmark. A separate set of profiles is needed to measure generalisation.
