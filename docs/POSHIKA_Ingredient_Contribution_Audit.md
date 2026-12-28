# POSHIKA — Step 4E.6A: Ingredient-level contribution audit

**Research audit, 27 December 2026.** No clinical recommendations, no new recipe variants, no production changes.

## Purpose

The Step 4E.5 research model returned 14 strict solutions from 18 synthetic fixtures. The remaining two nonvegetarian cases had a proven sodium conflict; the two omnivore cases had a joint sodium and saturated-fat conflict. Instead of excluding meals or adjusting constraints arbitrarily, identify the ingredient contributions in the existing catalogue.

The audit uses the project's original refined workbook (`POSHIKA_270_Refined.xlsx`, Ledger, Components, Rates, Retention, References sheets) and the exact currently integrated refined CSV. It covers all 270 food rows and marks membership in the four unresolved benchmark common pools (183 distinct main food candidates in total). It does not claim those recipes themselves caused the solver conflict or label them as unsafe.

## Method

1. Join each meal to its recorded component IDs, then each component to the ingredient ledger. Join the ingredient name/code to composition rates and the retention code to the retention table.
2. Independently recalculate each ingredient's estimated sodium as composition rate (mg/100 g) times edible grams / 100 times consumed fraction times the recorded sodium retention fraction.
3. Recalculate saturated fat using the model's composition rate (g/100 g) times edible grams / 100 times consumed fraction. The original project uses no additional saturated-fat retention multiplier.
4. Sum both nutrient contributions to each component and meal, including the exact recorded cooked yield. Reconcile component totals, CSV serving totals, per-100-g rates and explicit salt grams within the published rounding precision.
5. Separate **explicit recorded salt** from all other ingredient sodium. Other sodium is not automatically intrinsic: processed foods such as commercial sauces or breads may contain manufacturing-added salt.
6. Separate modeled retained cooking oil, ghee, and all remaining saturated-fat contributions. Identify the largest ingredient contributor to each nutrient (excluding explicit salt for other sodium).
7. Resolve every ingredient composition source key to the existing reference index. This is source mapping, not a fresh independent check of every underlying published food composition rate or recipe.
8. Keep the original cooked-yield uncertainty flags, source scope and all original food IDs. No variant is produced or enabled.

The source workbook models salt as 400 mg sodium per gram, supported by [WHO's sodium/salt conversion](https://www.who.int/news-room/fact-sheets/detail/sodium-reduction). The existing oil and ghee records use groundnut oil (T005) and ghee (T013) from [ICMR-NIN IFCT 2017 Table 12](https://www.nin.res.in/ebooks/IFCT2017_16122024.pdf#page=475). The published values are percentages of fatty acid methyl esters, so using them as a retained-fat mass fraction is the existing **modeling proxy**, not a directly measured gram-per-100-g equivalence. This audit verifies the reproduction of the existing model; it does not resolve that uncertainty or independently revalidate all rates.

## Audited coverage

| Item | Count |
|---|---:|
| Original food records reconciled | 270/270 |
| Component records reconciled | 279/279 |
| Ingredient ledger entries reconciled | 3,548/3,548 |
| Ingredient composition rates mapped to reference index | 108/108 |
| Distinct food candidates in four unresolved synthetic cases | 183 |
| Candidate foods with explicit added salt recorded | 182 |
| Candidate foods with majority of modeled sodium from explicit salt | 174/183 |
| Candidate foods with modeled retained oil contributing saturated fat | 182 |
| Candidate foods with ghee contributing saturated fat | 16 |

The two categories with positive explicit salt and positive retained oil can overlap; they are not independent groups or a ranking of harm. Among all 270 rows, explicit salt supplies the majority of estimated sodium in 256, with 269 containing a positive recorded salt amount. In the candidate union, largest saturated-fat ingredient counts include retained modeled cooking oil (64), curd (26), goat (22), boiled egg (16) and coconut (16). These counts are ingredient-attribution results, not food exclusions or proposed replacements.

## Evidence status and constraints

- **100% internal arithmetic reconciliation** of these two nutrient estimates is not 100% external evidence coverage or accuracy.
- All 270 recipes carry the workbook's project-adaptation evidence scope. 271 of 279 components have a project-estimated cooked yield, and 269 of 270 foods contain at least one such component. All 183 unresolved-case candidate foods contain such a component. A modeled yield is not a direct laboratory or weighed-cooking measurement.
- All 108 composition records have keys resolving to the workbook source index; their exact underlying values were not independently reverified in this audit. The audit explicitly distinguishes this mapping from external validation.
- This is the first component audit before variants. No amount of salt, oil, ghee or another ingredient is changed, no alternative recipe is yet endorsed, and no automatic pilot or user-specific constraints are changed.

## Next step: source-backed variant pilot (Step 4E.6B)

Prioritize recipe comparators that expressly document a different salt quantity or preparation, and verify the full composition basis and cooked yield. Start with a small set of recipes relevant to the four unresolved cases and preserve the existing primary protein/meal identities and allergen metadata. Record an explicit variant ID and parent food ID, ingredient-level quantity deltas and source passages, recipe method, measured or documented yield evidence, composition and retention references, and independently recompute all affected nutrients from the new inputs. Flag any unconfirmed yield or recipe portion; do not present such a variant as validated or use it automatically. Test that selected parent/variant pairs remain mutually exclusive within a slot and that nutrient references are never relaxed.

Do not reduce the output sodium field by arbitrary percentages, substitute unknown values with zeros, treat estimated yields as verified, or claim feasibility improvements until the new model has been independently tested.

## Reproduction

The script reads the existing refined workbook and CSV and writes a fresh CSV audit plus companion JSON. Use the CP-SAT research environment with openpyxl installed. From the project root:

```bash
python3 backend/test_ingredient_contribution_audit.py
python3 backend/ingredient_contribution_audit.py --workbook "$HOME/Downloads/POSHIKA_270_Refined.xlsx" --output ingredient_audit_local.csv
```

Use the actual local path to the matching refined workbook and a fresh output filename. If the workbook has no required ledger sheets or the CSV does not reconcile, the audit fails rather than inventing information.
