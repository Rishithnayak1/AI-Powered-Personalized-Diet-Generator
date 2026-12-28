# POSHIKA – Step 4E.4B: Supplementary pilot evidence and feasibility

**Research release: 27 December 2026.** Offline synthetic engineering experiment only; not a clinical recommendation, medical validation, personalized target, or production meal-plan output.

## 1. Objective and preserved baseline

Keep all 270 refined meals and the seven-row original supplementary pilot CSV intact. Improve the feasibility of the research CP-SAT model by allowing explicitly plain, source-matched supplementary accompaniments, rather than removing dishes merely because they contain salt, sugar or fat. The existing candidate pool's complete-data and preference checks still apply for the strict benchmark. Production loaders, API, plan generation, registry thresholds and user data are not changed. The pilot remains disabled for automatic use.

## 2. Source-matched nutrient evidence

Official USDA Agricultural Research Service FoodData Central SR Legacy records (published 2019). Source cup weights and source IDs were reconciled against the seven original pilot entries. All values below per 100 g of the source prepared food; cup weight is the reference portion, not a prescribed serving.

| Pilot | Food | FDC | Source cup g | kcal | Protein g | Total carbohydrate g | Fat g | Fibre g | Sodium mg | Total sugars g | Saturated fat g |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| PLAIN001 | Parboiled long-grain rice | 169759 | 158 | 123 | 2.91 | 26.05 | .37 | .9 | 2 | .11 | .074 |
| PLAIN002 | Mung beans | 174257 | 202 | 105 | 7.02 | 19.15 | .38 | 7.6 | 2 | 2 | .116 |
| PLAIN003 | Lentils | 172421 | 198 | 116 | 9.02 | 20.13 | .38 | 7.9 | 2 | 1.8 | .053 |
| PLAIN004 | Chickpeas | 173757 | 164 | 164 | 8.86 | 27.42 | 2.59 | 7.6 | 7 | 4.8 | .269 |
| PLAIN005 | Cowpeas | 173759 | 171 | 116 | 7.73 | 20.76 | .53 | 6.5 | 4 | 3.3 | .138 |
| PLAIN006 | Soybeans | 174271 | 172 | 172 | 18.21 | 8.36 | 8.97 | 6 | 1 | 3 | 1.297 |
| PLAIN007 | Red kidney beans | 175194 | 177 | 127 | 8.67 | 22.8 | .50 | 7.4 | 2 | .32 | .072 |

- Source-backed sodium, total sugars and saturated-fat coverage are each seven out of seven pilot entries. This is traceability/coverage, not a measured accuracy rate and not evidence that 90% of the entire catalogue is verified.
- Source exact published macros supersede earlier rounded values only inside the research overlay. Kidney bean sodium is 2 mg/100 g in the official source, correcting the earlier experimental value of 1. No old CSV is overwritten.
- Available carbohydrate is estimated as total carbohydrate by difference minus total dietary fibre, not an additional laboratory measurement. Original source energy is retained.
- Added sugar is zero only by the explicitly specified water-only pilot recipe (no sugar-containing addition). USDA does not provide a separately quantified added-sugar result for this recipe. Free sugars remain unknown; total sugars are not interchangeable with added or free sugars.
- Six bean records report zero trans fat with USDA derivation Z; rice has no trans-fat result. Do not treat missing values as zero. These values are not used in this feasibility model.
- Rice source describes cooked parboiled unenriched rice, but does not explicitly state no salt; water-only preparation is POSHIKA's recipe assumption. The six legumes explicitly describe boiled without salt. Reference prepared foods are not lab measurements of local recipes.

Retain source nutrient IDs, units, exact descriptions, cup weights, derivation metadata, data-point counts where present and raw-response digest in `datasets/pilot_usda_sr_legacy_evidence.json`. The loader verifies original CSV digest, exact matching source IDs, recipe, preparation, source description, units and cup weights.

### References

- [USDA FoodData Central API guide](https://fdc.nal.usda.gov/api-guide/)
- Source data: [rice](https://fdc.nal.usda.gov/food-details/169759/nutrients), [mung](https://fdc.nal.usda.gov/food-details/174257/nutrients), [lentils](https://fdc.nal.usda.gov/food-details/172421/nutrients), [chickpeas](https://fdc.nal.usda.gov/food-details/173757/nutrients), [cowpeas](https://fdc.nal.usda.gov/food-details/173759/nutrients), [soybeans](https://fdc.nal.usda.gov/food-details/174271/nutrients), [red kidney beans](https://fdc.nal.usda.gov/food-details/175194/nutrients).
- [FAO food energy calculation methods](https://www.fao.org/fileadmin/templates/food_composition/images/Fenergymethods.pdf#page=19).
- General population references already recorded in `datasets/personalized_constraints_v2.json`: WHO Sodium 2012, ICMR-NIN Dietary Guidelines for Indians 2024 (added sugar reference in adult sample menus), WHO Saturated Fatty Acid and Trans-Fatty Acid Intake 2023. These are unchanged and used for synthetic comparisons, not therapeutic targets.

## 3. Experimental design

Exactly the same 18 predefined synthetic scenarios as Step 4E.4: 3 diets × 3 engineering macro-band fixtures × 2 preference cases. Run the reference-constrained CP-SAT model in three configurations, for 54 attempts. Every configuration has the same main candidate pool, original four meal slots, main food portion grids, minimum and maximum portion limits, mandatory macro bands and reference constraints. The new configurations add at most one optional side per slot, maximum one or two distinct sides per day. A side is limited to half its source cup rounded down to the 25 g grid, and the combined main/side weight respects the existing slot maximum. No ingredient-duplicate side beside a main matching the existing conservative ingredient screen. No secret recipe modification. Nonvegetarian/omnivore pattern applies to main dishes; vegetarian accompaniments may be associated with a nonvegetarian main. User preference checks still apply. Cases requiring clinical or allergy review are gated before solving.

Reference constraints are unchanged from the prior registry (sodium total, added sugar energy fraction, saturated fat energy fraction). In the pilot experiment, an explicitly separate evaluator uses exact decimal recalculation of the main and pilot rates; these pilot rates do not enter the production registry. Every returned solution passes independent checks of slot placement, portion weights, distinct items, nutrient bands, and reference constraints. No user menus are emitted in results. A small side-use objective penalty (0.01 normalized engineering weight) discourages unnecessary additions; equivalent preference bonuses apply. Neither the penalty nor the synthetic tolerance bands are medical standards.

## 4. Results

| Maximum optional sides per day | Attempts | Valid returned | Optimal | Feasible (not proven optimal) | Proven infeasible | Unknown |
|---:|---:|---:|---:|---:|---:|---:|
| 0 (baseline) | 18 | 6 (33.3%) | 6 | 0 | 12 | 0 |
| 1 | 18 | 10 (55.6%) | 9 | 1 | 8 | 0 |
| 2 | 18 | 12 (66.7%) | 11 | 1 | 6 | 0 |

Allowing two optional sides doubles the returned strict solution count (6 to 12), an increase of 33.3 percentage points. All six previously returned cases remain feasible, and six previously infeasible cases return a valid solution. Remaining six cases correspond to fixture C for all diets and both preference scenarios. This diagnoses a limitation in the tested model/candidate pool, not proof that such user-level needs are inherently impossible. No threshold was relaxed; no eligibility change to the main dataset. These are engineering feasibility rates, not clinical outcome or population generalization statistics. Solver statuses can vary on different machines within the bounded time limit.

The next research step is to diagnose the remaining six cases using the existing source-backed recipe data and explicit preparation variants where evidence permits, independently examine portion structure, and assess coverage before production integration. Do not falsely mark incomplete data as verified or loosen constraints to manufacture success.

## 5. Run locally

From project root, activate the environment containing the previous CP-SAT dependency, then:

```bash
python3 backend/test_pilot_feasibility.py
python3 backend/pilot_feasibility_optimizer.py --output POSHIKA_pilot_feasibility_local.json
```

Use a fresh output filename on repeat runs. The experimental script writes only its new JSON file. Keep clinical suitability separate from engineering feasibility.
