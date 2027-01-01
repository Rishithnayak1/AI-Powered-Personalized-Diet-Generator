# Diabetes daily ranges

In the weekly timetable, expand **Daily energy, protein and available carbohydrate ranges**. Enter minimum and maximum values for any applicable rows and choose **Apply and generate**. Daily totals cover the four selected meals. Regeneration retains the applied settings until this view is closed. The fields are optional and are not saved to the profile. Clear each form separately to remove its constraints.

Use individually supplied ranges. The application does not infer diabetes targets or adjust medication. The existing API field carb_ranges now accepts daily_kcal and daily_protein_g pairs alongside daily (available carbohydrate in grams) and meals. Use basis available_carbohydrate_estimate. Energy and protein bounds must be finite, positive and ordered. Daily and meal carbohydrate bounds retain their previous validation.

Automatic reference generation tries the original serving sizes before adaptive portions. The extra bounds are inclusive and apply to every day. The backend rechecks selected weights against per-100-g values before returning the week. In target review, overlapping bounds from My Nutritional Ranges are intersected with these controls. A disjoint interval fails validation. No requested limit is silently widened.

## Evaluation scope

The attached results cover two reference generations and one target review per diet for one synthetic profile. The test intervals are 1500–2100 kcal, 60–125 g protein, 100–240 g available carbohydrate per day and 2–90 g available carbohydrate per meal. These are programming fixtures, not dietary recommendations. The test harness uses the real planner with simulated profile storage. Repeat runs need not represent distinct menus or independent participants. The CSV reports estimates for the four scheduled meals. It does not measure glucose response or clinical outcomes.
