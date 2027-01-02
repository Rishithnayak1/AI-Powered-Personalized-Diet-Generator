# POSHIKA Final-Year Demonstration and Viva Guide

## Five-minute demonstration

1. Sign in with the isolated demonstration account.
2. Show the authenticated dashboard and current nutritional targets.
3. Ask: `protein in 200 g rice`.
4. Follow with: `how many calories does it contain?`
5. Ask: `show me a recipe for Oats with Milk`.
6. Ask: `generate my weekly timetable`.
7. Confirm the returned proposal ID.
8. Ask: `replace Saturday lunch with vegetarian`.
9. Confirm or cancel the returned proposal, explaining that proposal confirmation is required.
10. Show the dashboard/meals updating after confirmation.

## Example conversations

### Numeric nutrition

- `protein in 200 g rice`
- `how many calories does it contain?`
- `sodium in 150 gm tomato`

### Recipe

- `show me a recipe for Oats with Milk`
- `recipe for parboiled white rice`

### Timetable

- `generate my weekly timetable`
- `replace Saturday lunch with vegetarian`
- `replace Saturday dinner under 700 calories and at least 30g protein`

### Constraint handling

- `lunch with at least 25g protein`
- `dinner under 500 calories`
- `avoid paneer and rice in Wednesday lunch`
- `less than 500 calories but at least 800 calories`

The final contradictory example should be explained as rejected rather than silently satisfied.

## Viva points

- POSHIKA does not use an external LLM.
- Intent classification predicts an intent; deterministic code performs entity extraction and calculations.
- Synthetic conversational datasets are grouped by linguistic family to prevent near-paraphrase leakage.
- Character TF-IDF and calibrated LinearSVC are used in the production-equivalent classifier.
- Supplementary ingredients are separate from the approved timetable catalogue.
- Missing values remain unavailable rather than zero.
- Meal changes are proposals until explicit confirmation.
- Clinical workflows are fail-closed.
- Database changes are authenticated and user-isolated.

## Safe demonstration limits

Use the isolated test database. Do not enter production credentials or use real health records. Explain that current nutritional values are development/reference estimates and not medical advice.
