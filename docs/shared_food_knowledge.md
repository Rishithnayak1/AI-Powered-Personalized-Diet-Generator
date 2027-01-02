# POSHIKA supplemental food reference catalogue

## Scope
This is a research/reference-only expansion of Ask POSHIKA and the Nutrition Calculator.
The 415 rows comprise 414 source-specific USDA SR Legacy records and one ICMR-NIN paneer reference, not 415 unique Indian recipes.
The existing approved timetable catalogue, dietary conditions and preference rules, recipe
standardisation, planner optimization, meal replacement, and historical ingredient data are unchanged.
The new entries must never be inserted into or passed as candidates to the timetable generator.
The original `GET /api/foods` endpoint is unchanged.

## Dataset and reproducibility
- File: `datasets/chatbot_food_knowledge.csv` (415 rows, 18 columns).
- Sources: USDA Agricultural Research Service, FoodData Central, SR Legacy (April 2018); ICMR-NIN Indian Food Composition Tables 2017, L003.
- Download: https://fdc.nal.usda.gov/download-datasets/
- Exact public-domain CSV ZIP:
  https://fdc.nal.usda.gov/fdc-datasets/FoodData_Central_sr_legacy_food_csv_2018-04.zip
- Archive SHA-256: `b80817294b8850530aaedf2e515c02593b1824f763a0ff356e5c2081643e6fd0`.
- USDA licensing statement: https://fdc.nal.usda.gov/ (CC0 1.0; attribution requested).
- Rebuild locally: `python3 scripts/build_food_knowledge.py /path/to/sr_legacy.zip`.
- Source IDs were curated by reading the official description table, grouped for common
  foods of interest to Indian users. The names and amounts come directly from USDA
  `food.csv` and `food_nutrient.csv`. USDA units are checked against `nutrient.csv`.
- No website dataset, recipe estimates, brand claims or nutrient assumptions were copied from
  Kalyan Fitness. Generic US prepared foods, such as commercial naan, are labelled as such;
  they are not substitutes for a POSHIKA standardised homemade Indian recipe.
- The dataset has 367 alias entries for food and preparation selection (not training examples).
  Where raw and cooked references share a generic alias, the assistant requests clarification.

| Group | Records |
|---|---:|
| Grains and flour | 48 |
| Pulses and soya | 41 |
| Fruits | 45 |
| Vegetables | 88 |
| Nuts and seeds | 31 |
| Dairy and eggs | 28 |
| Meat, poultry and seafood | 49 |
| Oils spices and seasonings | 34 |
| Breads and snacks | 28 |
| Sweets and drinks | 23 |
| **Total** | **415** |

## Nutrient accounting
Reference amount: 100 g edible portion (raw, cooked or commercial as identified by the source).
Scaled nutrient = source nutrient × requested grams ÷ 100.
The calculator and direct chatbot expanded-lookup path both use `scale_reference()`
in `backend/food_knowledge.py`. Source ID, preparation state, basis and carb definition
are returned. The USDA carbohydrate-by-difference field includes dietary fibre, unlike
POSHIKA's available-carbohydrate estimate for the standardised meal catalogue.

All 415 rows have kcal, protein, carbohydrate, fat and sodium. Of these, 392 also report fibre.
23 fibre, 78 total-sugars and 14 saturated-fat cells are blank. Missing values stay null (not
zero). Source-reported zero is kept. Total sugar is not added or free sugar. No unsupported
volume conversion, raw-to-cooked conversion or medical-condition suitability claims are made.
The existing chatbot's older ingredient recipe calculation and planner paths are not expanded.

## Paneer: IFCT 2017 L003
Plain paneer regional mean (6 regions), per 100 g edible portion. This is not a paneer curry,
fried preparation, or measurement from a particular brand.

- [IFCT Table 1, PDF p.57](https://www.nin.res.in/ebooks/IFCT2017_16122024.pdf#page=57):
  1278 kJ (305.449 kcal after conversion by 4.184), 18.86 g protein,
  24.78 g total fat, 2.41 g available carbohydrate by difference. Fibre blank.
- [IFCT Table 5, PDF p.184](https://www.nin.res.in/ebooks/IFCT2017_16122024.pdf#page=184):
  sodium 18.04 mg.
- [IFCT Table 7, PDF p.260](https://www.nin.res.in/ebooks/IFCT2017_16122024.pdf#page=260):
  total saturated fatty acids 8851 mg (8.851 g).
- [IFCT Table 6, PDF p.224](https://www.nin.res.in/ebooks/IFCT2017_16122024.pdf#page=224):
  reports 12.01 g available carbohydrate and 11.57 g total free sugars. These
  conflict with Table 1's 2.41 g available carbohydrate. Preserve Table 1 as the
  primary proximate basis; leave total sugars blank pending reconciliation.
  The source's free-sugar label is not treated as total sugar or WHO free sugar.
- The verified reference replaces the prior undigitized IFCT-L003 placeholder
  in the **combined lookup view only**. The historical ingredient JSON and
  legacy ingredient recipe calculation remain unchanged.
- Both modules return 37.72 g protein for 200 g plain paneer from IFCT L003.
  No American cottage cheese value is substituted.
- All 414 USDA rows are unchanged byte for byte.

## Integration
- `GET /api/nutrition/lookup-foods`: combined read-only view of approved recipes, the legacy
  ingredient records and the new reference-only rows.
- `POST /api/nutrition/lookup-calculate`: accepts a selected food ID and edible weight in grams
  (greater than zero and at most 5000); returns scaled nutrient values and provenance.
- Existing calculator retains approved recipe choices and can additionally select
  the new USDA and IFCT descriptions or unambiguous aliases. Multiple matches require explicit selection.
- Ask POSHIKA recognises new exact USDA and IFCT names/aliases for nutritional lookup; it keeps the
  old lookup fallback when no exact new reference matches. Different source variants
  may have different composition values; the same ID and weight produce identical values.

## Validation
- 414 unique USDA IDs; source descriptions and all 3312 targeted nutrient cells, including
  blanks, independently cross-checked against the downloaded archive.
- Eight focused tests passed using the real reference CSV, original legacy JSON records,
  and FastAPI TestClient with an isolated mocked approved meal catalogue.
- Modified Python modules compiled successfully. No production database was used.
- Full POSHIKA backend regression and frontend production build have not been run in this
  workspace (only relevant source files were fetched from GitHub). Run them on the project Mac
  before committing; don't update historical benchmark figures without rerunning them.
- Example: 200 g dry regular/quick oats, FDC 173904, gives 758 kcal, 26.3 g protein,
  135.4 g carbohydrates, 13.04 g fat, 20.2 g fibre and 12 mg sodium in both lookup paths.

## Suggested smoke tests
1. Calculator: type `raw oats`, select the corresponding USDA record and enter 200 g.
2. Chat: `How much protein is in 200 g raw oats?` (26.3 g), then `macros in 200 g raw oats`.
3. Chat: `protein in 200 g oats` should ask dry versus cooked; `protein in raw oats` must request weight.
4. Both interfaces: use a source with unreported fibre and verify it remains not reported.
5. Confirm the original timetable and meal replacements still use only approved food IDs.

6. Calculator: select Paneer and enter 200 g; chatbot: `Protein in 200 g paneer`; both should report 37.72 g. Confirm the source is ICMR-NIN, not USDA.
