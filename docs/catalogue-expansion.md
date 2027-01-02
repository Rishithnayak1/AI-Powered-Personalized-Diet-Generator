# Expanding the POSHIKA meal catalogue

The original `datasets/POSHIKA_270_Refined.csv` remains unchanged, with its existing 270-row and meal-count checks. To release additional reviewed complete meals, create a separate `datasets/POSHIKA_approved_additions.csv` using the same 81 column names. Without the additional file, the application loads exactly the original release.

Use the additional file only after recipe, serving, ingredient, nutrient and meal category review. Use stable unique food IDs and names. Names are compared ignoring case and punctuation. Culinary duplicates, translations and components of existing meals still need review. Supply documented reference-based estimates, including the recipe and nutrition references, serving weight and yield method. The same nutrient and serving consistency checks used by the original catalogue apply. Unknown mandatory nutrients cannot be represented as zero. Quantified added salt is required for the additional rows. The existing optional nutrient fields can remain blank where appropriate. Sides need a complete meal pairing and nutrient recalculation before inclusion.

This change does not validate the 98 offline candidates or activate any new food. Creating the approved file is a release action. Do not rename the offline candidate files to the approved filename. No clinical constraints or web components are changed.

To verify the loader and existing integration behavior from the backend directory, run:

```bash
../.venv/bin/python -m unittest -v test_catalogue_expansion test_backend_integration
```

The expansion test uses a synthetic row in a temporary directory only. It tests the loader and meal filters. Generation with real added foods requires a subsequent test using the completed release.
