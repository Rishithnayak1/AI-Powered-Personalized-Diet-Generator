# POSHIKA Chatbot Methodology

## Scope

POSHIKA uses deterministic domain code and a supervised intent classifier. It does not call an external LLM. The chatbot is a bounded assistant for nutrition lookup, ingredient and recipe estimation, timetable planning, meal replacement, proposals, confirmation and cancellation.

## Synthetic conversational dataset

The training corpus is constructed from linguistic families and templates. Examples cover greetings, nutrition lookup, recipes, recipe nutrition, timetable generation, meal replacement, help and unsupported requests. Grouped held-out families prevent near-paraphrase leakage. A separate hand-authored independent set is used for final model selection. Training and independent examples are stored with reproducible generation code in `backend/chatbot_ml.py`.

## Text preprocessing

The classifier uses normalized raw text. The deterministic parser separately applies bounded regular expressions for quantities, nutrient aliases, meal names, weekdays, relative dates, preferences, exclusions, negations, contextual pronouns and numerical constraints. Unknown or ambiguous food references are not silently resolved.

## Feature extraction

Three feature views are compared:

- Word unigram/bigram TF-IDF.
- Character-boundary TF-IDF with 3-5 character n-grams.
- A FeatureUnion combining word and character views.

Sublinear term frequency and Unicode accent stripping are enabled.

## Model comparison

The evaluation compares Logistic Regression, Linear SVM and Complement Naive Bayes using GroupKFold cross-validation and macro-F1 model selection. The production-equivalent model uses character TF-IDF and calibrated LinearSVC probabilities for fallback and confidence reporting.

## Probability calibration

The production classifier wraps LinearSVC in `CalibratedClassifierCV` with deterministic three-fold calibration. Confidence is returned as a diagnostic alongside the selected intent; domain execution remains deterministic.

## Entity extraction

The parser returns structured fields for food, quantity/unit, nutrient(s), numerical bounds and strict/inclusive operators, exact date/day, meal, dietary preference, temporary preference, exclusions, contextual references and clarification requirements. Separate development examples cover strict and inclusive language. The 64-case Phase 9 independent benchmark remains unchanged and is reported separately.

## Conversational memory

Authenticated chat memory is stored per user in SQLite. It retains recent turns and selected food, quantity, nutrient, day/date, meal and requested bounds. Cache and database copies are isolated by authenticated user ID. Memory is stale after 24 hours.

## Nutritional computation and provenance

The 270-food timetable catalogue remains the planner source. Supplementary ingredient records are separate and are used only for explicit ingredient calculations. Calculations are quantity-scaled. Missing values remain unavailable rather than zero. Source organization, identifier, preparation state, basis and limitations are returned where available.

## Constraint planner integration

Meal replacement uses the existing revision and optimization interfaces. Extracted exclusions are combined with permanent preferences/allergies. Requested bounds are normalized to the planner nutrition schema and checked against replacement output. Strict bounds use exclusive comparisons; inclusive bounds use inclusive comparisons. Contradictory constraints are rejected. Replacement candidates must differ from the current meal.

## Condition-specific workflows

Healthy and diabetes timetable requests use authorized planning paths. PCOS generation remains clinical/reference review-required and does not infer a therapeutic target in chat. Clinical workflows are never bypassed.

## Confirmation and persistence

Generation and replacement produce proposals with a bounded expiry and proposal ID. The user must send `confirm <proposal_id>` or cancel. Confirmation revalidates profile, preferences, base history and plan constraints before atomic meal-history persistence. Cancellation is separate from confirmation.

## Experimental results

Latest reproducible results are recorded in:

- `phase9_intent/chatbot_evaluation_report.json`
- `phase9_entities/report.json`
- `phase9_latency/report.json`
- `phase9_integration/report.json`
- `phase9_browser/report.json`
- `phase10_environment/report.json`

The independent entity benchmark is 84.375% strict complete-query accuracy. The historical Phase 8 100-case annotation-agreement result is preserved separately.

## Evaluation limitations

- Synthetic examples do not replace live user-language evaluation.
- Bare ambiguous food names are intentionally unresolved.
- Exact IFCT paneer values remain unavailable unless authoritative table transcription is available.
- Browser testing is limited to the exercised flows.
- OR-Tools native compatibility is established only in the isolated Python 3.12 environment; Python 3.13 remains unsuitable for the CP-SAT native extension.
