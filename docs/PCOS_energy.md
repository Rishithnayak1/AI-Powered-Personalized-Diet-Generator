# PCOS reference weeks and supplied energy ranges

The PCOS reference form accepts an optional pair of daily energy bounds. Both fields blank retain maintenance mode. Entering bounds and confirming uses the saved fitness goal for ranking within the supplied interval. The applied range is shown with the generated plan. Regeneration keeps it while the view stays mounted. Full custom nutrient review remains a separate form and does not inherit the reference interval.

Every selected day must satisfy the interval, general adult reference checks and diet rules. For weight loss the solver penalises candidate days at or above estimated expenditure. For weight gain and combined muscle and weight gain it penalises days at or below expenditure. The other goals receive no directional preference. The solver also retains existing food quality preferences. An interval entirely incompatible with the requested direction triggers a validation error. With a compatible range, the direction remains a preference, and the dashboard reports whether the weekly mean achieved it. A match does not predict weight change. No automatic deficit or surplus is prescribed.

## Software comparison

Use the PCOS reference endpoint with a synthetic 25-year-old female profile, 165 cm, 65 kg, medium activity, no food exclusions and each diet type. Confirm eligibility for the test profile. Test maintenance with no supplied range, then set pcos_energy_range to [1850, 2450] for both weight_loss and weight_gain, changing the saved fitness goal between runs. The interval is a software fixture. For each week check seven days, sodium below 2,000 mg, fibre at least 25 g, energy shares of 45–75% available carbohydrate, 10–35% protein, 15–30% fat, saturated fat at most 10%, and the three-use cap.

The accompanying CSV records nine test weeks using simulated profile storage and the real planner. Its energy values describe scheduled meals. This is a feasibility comparison on one synthetic profile. It provides no clinical outcome or insulin resistance measurements.
