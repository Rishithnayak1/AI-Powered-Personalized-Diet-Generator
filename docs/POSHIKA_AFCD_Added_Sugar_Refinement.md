# POSHIKA official-source added sugar reference refinement
AFCD release 3, Food Standards Australia New Zealand (FSANZ), retrieved 2026-12-29:
- F001463 white bread, 3.1 g total sugar, 0 g added sugar per 100 g.
- F008065 generic commercial soy sauce, 2.3 g total, 1.4 g added per 100 mL; published specific gravity 1.05 (100 mL corresponds approximately to 105 g).
Source records and original workbook ledger rows are in datasets/added_sugar_evidence.json.

For nine recipes only: multiply the reference added sugar per gram by the original ingredient mass, add any explicitly added recipe sugar, then normalize by cooked serving weight. This is an alternative generic reference-food scenario. It is NOT the same composition as the original UK reference, especially for soy sauce (original total sugar 16.4 g/100 g). Preserve the original nutrient profile and total sugar rather than silently replacing the whole ingredient profile or treating the alternative reference value as measured. The nine values are tagged proxies. A zero value for the reference bread does not establish absence of sugar additions to any actual bread. No direct manufacturer data is used. Review full ingredient composition before treating these proxies as more than research reference estimates.

All 270 main rows have numeric total and added sugar estimates (nine proxy values); free sugar remains unavailable. The offline reference-constrained solver and its evaluator use estimated whole-dish total sugar for proxy rows as a conservative model bound, not a measured maximum for real meals. Logged food summaries identify reference proxy IDs. The reference engine does not establish clinical compliance or prescribe personal dietary limits.
