# POSHIKA food catalog: 270 prepared meals

## Replacement scope
Eight food CSVs only. This package does not modify the GitHub repository or replace the existing diabetes, thyroid, or PCOS guidance CSVs. Copy the eight files into the repository's datasets folder after review. Do not delete the existing health-guidance files. The docs folder contains the corresponding 270-record audit and references.

| Category | Vegetarian | Non-vegetarian |
| --- | ---: | ---: |
| Breakfast | 37 | 12 |
| Lunch | 43 | 45 |
| Snacks | 34 | 28 |
| Dinner | 36 | 35 |
| Total | 150 | 120 |

## Backend schema
The eight CSVs use the exact 10 columns in the repository's food_loader.py, in the existing column order. Diet type is inferred from the filename; food_category is lowercase. IDs are the IDs of the new 270-meal dataset (P, V, NV prefixes), not the old catalog IDs.

Nutrition columns represent *100 g of the complete prepared dish or meal combination*, not 100 g of raw ingredients. Conversion:
    nutrient_per_100g = nutrient_per_serving * 100 / proposed_cooked_weight_g
All nutrient values are retained to four decimal places for computation. Available carbohydrate excludes dietary fibre. Ingredient amounts and preparation methods describe the full standard serving, not a 100 g recipe. Each component's recipe is separated by a vertical bar in the backend files; the original component and serving labels appear in the companion file.

## Documentation
- RECIPE_ASSUMPTIONS_AUDIT.csv: food ID, proposed cooked yield, aggregated ingredient input grams, nutritional provenance. Whole aromatics used for flavour but removed are recorded in inputs; use the corresponding recipe to distinguish them from eaten ingredients.
- SERVING_AND_RECIPE_REFERENCES.csv: original 270-meal serving values, portion components, preparation, recipe-base reference tags and links, prior recipe leads (not independently verified), and energy plausibility screen.
- REFERENCES.csv: reference names, clean source URLs and source limitations.

## Reliability and clinical scope
The original computed meal nutrients and portions were not changed. This release is a recipe-calculated development dataset, not a clinically or laboratory-validated dataset. IFCT 2017 is the primary composition source, with UK CoFID, USDA FNDDS and ICAR-IIMR data where required. Exact regional recipes, cooking yields and nutrient retention were not independently measured for all meals. Four original entries have an energy-factor discrepancy above 10% and remain flagged in the companion file. This is a project review flag, not a clinical threshold. Do not prescribe diet plans or infer clinical suitability from these estimates alone.

## Integration note
The existing loader can read all eight files unchanged. Its planner currently scales per-100-g values to an arbitrary gram portion; it does not read the standard-serving records in docs. For natural portion units and ingredient quantity scaling, update the backend to use the serving reference records. Review any app state that refers to old food IDs. Health-guidance files are not included in this replacement package.
