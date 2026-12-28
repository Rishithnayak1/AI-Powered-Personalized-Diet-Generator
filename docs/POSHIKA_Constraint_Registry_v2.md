# POSHIKA Step 4E.1 — Evidence-based personalized constraint registry
27 December 2026 | Offline research release

## Design decision

Retain the 270 standardized foods and 7 separate pilot foods. Keep the current version 1 advisory registry and production code unchanged. This step adds a separate version 2 research registry; it is not an optimizer, treatment system, or clinical certification. The new test validates schema, source metadata, legacy rule mapping, coverage, and encoded comparisons, not independently measured nutrient accuracy or clinical outcomes.

## General references and applicability

| Metric | Reference comparison | Data readiness | Source |
|---|---|---|---|
| Total sodium | below 2,000 mg/day | estimated, 270/270 main rows | WHO (2012) |
| Saturated fat | no more than 10% of plan energy | estimated, 270/270 | WHO (2023) |
| Dietary fibre | at least 25 g/day naturally occurring in food | 270/270 total fibre; proxy, not specifically verified naturally occurring fibre | WHO (2023) |
| Added sugars | below 5% of energy | 261/270; unknown selected values prevent evaluation | ICMR-NIN (2024) |
| Free sugars | below 10% of energy | 0/270; cannot evaluate | WHO (2015) |
| Total fat | no more than 30% of energy | conditional population suggestion; 270/270 | WHO (2023) |
| Trans fat | no more than 1% of energy | 0/270; cannot evaluate | WHO (2023) |
| Diabetes fibre density | at least 14 g per 1,000 kcal | estimated, clinical-context review only | ADA (2026), recommendation 5.24 |

These are adult population or guideline references, not universal required personal caps, and may be inappropriate for particular people. The system must not create a diet plan for unsuitable or unsupported users by silently applying these values. The offline comparison scope of ages 19–60 is a conservative project decision, reflecting the current app profile range and original Mifflin study population, not a universal medical age boundary.

A missing value cannot be interpreted as zero; selected incomplete data makes a metric not evaluable. Added sugar cannot be substituted for free sugar. The earlier sodium audit supports internal calculation consistency, not independent confirmation of assigned salt quantities. All seven pilot foods lack the sodium, added sugar and saturated fat fields; do not automatically use them in a constrained plan. Available carbohydrate estimates for main foods and carbohydrate by difference for pilots are not directly interchangeable.

## Personalization

- Age, sex, height, weight and activity influence the supported energy estimation workflow; review the existing equations and factors before applying them.
- Goal is an input for a reviewed energy assessment, not permission to assign an unsupported dietary restriction. The existing two routes disagree about the weight-loss energy adjustment. Unify their calculations and verify applicability before deriving personalized energy-linked nutrient references. The Mifflin-St Jeor original study estimates resting energy expenditure in healthy adults, not personalized TDEE factors or a weight-loss prescription.
- Food preference and lifestyle influence ranking; user exclusions and allergies remain separate from nutrient limits. Missing ingredient and cross-contact evidence must not be represented as safe.
- For condition-specific rules, collect appropriate clinical context only if the application can handle it securely and with clinical oversight. Diabetes type/treatment, thyroid subtype and levothyroxine status, and individual nutrition targets are not provided by current broad condition labels. Do not infer them.

The ADA diabetes guideline supports individualized care and fibre-rich carbohydrate sources. The PCOS guideline does not establish one universally superior diet; the ETA thyroid guideline discusses medication-food interactions in hypothyroidism treatment. None supports banning all foods containing sugar, salt, soy or milk in all users with these labels. No new disease-specific dietary prescription is introduced.

## Calculation and constraint workflow (next step)

For each food, multiply each nutrient rate per 100 g by the chosen portion in grams, then divide by 100. Sum over all foods in the complete day. Use the **actual planned energy**, not the target, when comparing nutrient energy fractions. Use 4 kcal/g for sugars and 9 kcal/g for fats. Positive plan energy is required. A future optimizer can use algebraically equivalent comparisons while ensuring sufficient nutrition, feasible portions, and all mandatory exclusions. Do not silently relax constraints or claim complete nutrition when the model has missing data. Clearly report infeasible plans or unavailable assessments.

## References

See the structured source register for exact guide titles and sections.

- [WHO Sodium, 2012](https://www.who.int/publications/i/item/9789241504836)
- [WHO Sugars, 2015](https://www.who.int/publications/i/item/9789241549028)
- [ICMR-NIN Dietary Guidelines for Indians, 2024](https://www.nin.res.in/dietaryguidelines/pdfjs/locale/DGI24thJune2024fin.pdf)
- [WHO Saturated and trans fatty acids, 2023](https://www.who.int/publications/i/item/9789240073630)
- [WHO Carbohydrate quality, 2023](https://www.who.int/publications/i/item/9789240073593)
- [WHO Total fat, 2023](https://www.who.int/publications/i/item/9789240073654)
- [ADA Standards of Care in Diabetes, 2026, section 5](https://doi.org/10.2337/dc26-S005)
- [International PCOS guideline, 2023](https://pmc.ncbi.nlm.nih.gov/articles/PMC10477934/)
- [European Thyroid Association levothyroxine guideline, 2025](https://pmc.ncbi.nlm.nih.gov/articles/PMC12323320/)
- [Mifflin et al., 1990](https://pubmed.ncbi.nlm.nih.gov/2305711/)

## Verification

From project root, run `python3 backend/test_personalized_constraint_registry.py`. The reference test checks both datasets against their recorded row and column counts and field coverage, all 11 existing rule ID mappings, reference values/units, and whether data and clinical-context limitations are retained. A source link check here means source metadata is present; it does not replace the evidence assessment or verify a live website each time. File SHA-256 values document the audited snapshot and are not enforced to avoid byte-level line-ending differences across systems.

No API, recipe, optimizer or frontend changes are included. Next: Step 4E.2 implement an offline constraint engine with explicit applicability and missing-data states; reconcile profile assessment logic before any production integration.
