# POSHIKA — Step 4E.6B: Source-backed recipe variant candidate register

**27 December 2026. Research data only. No alternative is validated, enabled or recommended for a real user.**

## Objective

The previous 18-case synthetic benchmark returned 14 strict feasible witnesses. The remaining four cases motivate a preparation-level evidence audit rather than removal of foods or relaxation of constraints. This stage records candidate source formulations against their parent meals, to enable later full independent recalculation.

### Source

Vijayakumar A, Dubasi HB, Awasthi A, Jaacks LM. Development of an Indian Food Composition Database. *Current Developments in Nutrition* (2024), 8(7), 103790. [DOI](https://doi.org/10.1016/j.cdnut.2024.103790), [full article](https://pmc.ncbi.nlm.nih.gov/articles/PMC11277795/). The authors' [public source repository](https://github.com/lindsayjaacks/Indian-Nutrient-Databank-INDB-) provides [recipe ingredient records](https://github.com/lindsayjaacks/Indian-Nutrient-Databank-INDB-/blob/main/recipes.xlsx), [serving records](https://github.com/lindsayjaacks/Indian-Nutrient-Databank-INDB-/blob/main/recipes_servingsize.xlsx), [unit information](https://github.com/lindsayjaacks/Indian-Nutrient-Databank-INDB-/blob/main/Units.xlsx) and [conversion code](https://github.com/lindsayjaacks/Indian-Nutrient-Databank-INDB-/blob/main/INDB.do). The recipe and servings files were independently retrieved from the authors' repository; their hashes match the earlier project copies. All four source hashes are retained in the evidence JSON.

The INDB article identifies correction for cooking weight changes as future work. The downloaded recipe and serving tables do not contain confirmed cooked-yield weights or complete preparation steps for these candidates. Consequently, their raw input grams and source-declared servings cannot be substituted for cooked weights. No INDB per-100-g estimate is promoted to a POSHIKA cooked-food rate here.

## Seven comparator recipes, eight parent links

The original POSHIKA component workbook already identifies these INDB recipe codes as comparators; the following matches are selected from the four unresolved synthetic fixture candidate pools. They are not exact parent-recipe equivalents.

| Original component | INDB source recipe | Parent IDs | Review status |
|---|---|---|---|
| Egg bhurji (C170) | BFP052 Indian-style egg bhujia | NV004 | Priority review; original uses two eggs vs source one |
| Tomato chicken curry (C185) | BFP216 Tomato chicken | NV017, NV118 | Priority review; source maps skinless breast rather than original thigh |
| Chicken korma (C255) | BFP222 Chicken korma | NV086 | Priority review; different chicken cut, curd, oil, coconut, and seasoning amounts |
| Palak mutton (C195) | ASC228 Spinach mutton | NV027 | Protein-species identity review |
| Mutton korma (C262) | BFP194 Mutton korma | NV095 | Protein-species identity and dairy/cream review |
| Matar keema (C263) | ASC229 Pea keema curry | NV096 | Source lamb mince vs original goat; not equivalent |
| Mutton seekh kebab (C237) | BFP199 Mutton seekh kebab | NV068 | Protein-species review; source almond and unlinked tomato-colour ingredient |

The evidence JSON preserves all 120 source ingredient rows, including source-normalized quantities and units, original input fields, composition codes, source serving counts and original component ledger records. Duplicate ingredient entries present in source are retained rather than silently deduplicated. Four parent links representing three source recipes are prioritized for further review; the other four are identity-review candidates only.

### Evidence distinction

Amounts of salt remain recorded in their published source units (teaspoons). The authors' conversion code models G-series dry teaspoons at 2 g per teaspoon, including G528 (salt). This is a **source modeling assumption**, not a reliable physical measurement of salt in a teaspoon or an independently verified standard. The candidate register records source-standardized quantities and reproduces that conversion for traceability. It does not treat the resulting grams or raw input mass as actual weighed quantities. The missing composition code for tomato colour in BFP199 is retained; modeled total input mass for that source remains blank, and its variant is blocked.

Comparing source modeled salt per declared serving to the parent component's input salt is not a validated nutrient reduction because serving definitions, recipe quantities, composition, and cooked weight differ. The source formulations also differ in protein weight and cut, allergen-relevant ingredients, and cooking method. The exact old parent recipe is not overwritten.

## Data contract and safety

- `datasets/recipe_variants_pilot.csv`: 8 unique research-only candidate IDs, parent food ID, component to review, unchanged parent components, source recipe code, evidence limitations, explicit blockers, and all unknown cooked nutrient values left blank.
- `datasets/recipe_variant_indb_evidence.json`: 7 source formulations and complete source ingredient rows, hashes, exact source metadata and parent mappings.
- `backend/recipe_variant_candidates.py`: separate offline loader, checks the original release digest, candidate register digest, parent/component identity, source model arithmetic, blank nutrient and yield fields, and disabled flags. No API or production meal planner imports it.
- Automatic use and production use false for all rows. No original 270-food or seven-pilot CSV modification. No optimizer retest or performance improvement is claimed.
- Prior 14/18 synthetic result remains the engineering baseline. No clinical targets or recommendations are inferred.

## Next action: resolve evidence for the three priority source formulations

1. Obtain the original referenced preparation method or document an explicitly distinct team formulation. Record the actual ingredient weights in grams for all items, the chicken cut/protein mass, cooking oil type and retained amount, salt amount and other ingredients. Do not treat the source-modeled teaspoons as measured grams.
2. Conduct documented weighed cooked-yield verification (or obtain an exact matching published cooked-yield source). Record initial edible ingredient weights, final edible cooked batch weight, number and weights of servings, date, method, retained/discarded material and any deviation. Use repeat batches to evaluate reproducibility where practical. Distinguish estimates from measurements.
3. Resolve all ingredient composition IDs, retention factors and allergens (including source substitutions); independently calculate the final cooked per-100-g nutrient estimates from the documented recipe and yield, retaining source/assumptions and uncertainty.
4. Only then create a new versioned research-ready variant with numeric nutrient data, run a parent/variant exclusivity test and the same 18 synthetic CP-SAT scenarios. Do not substitute source species or regional names without explicit review. Keep clinical approval separate from engineering results.

## Local validation

From the project root, with the existing research environment:

```bash
python3 backend/test_recipe_variant_candidates.py
python3 backend/recipe_variant_candidates.py
```

The loader refuses changed catalogue/register digests or any pre-emptive promotion. Updating candidates requires a reviewed version; do not simply update hashes to bypass review.
