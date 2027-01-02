# POSHIKA chatbot Phase 3 evaluation

- No external LLM or chatbot API is used.
- The labelled corpus contains independent colloquial, indirect, typo-tolerant and conversational families per intent. Held-out families are never used for fitting.
- Word TF-IDF (unigrams/bigrams), character-boundary TF-IDF (3-5 grams), and their hybrid are compared.
- Logistic Regression, Linear SVM and Complement Naive Bayes tune their regularization/smoothing parameters with deterministic four-fold `GroupKFold`, grouped by linguistic family.
- Final results include a held-out family test and a separate hand-authored independent test set.
- The selected classifier predicts intent only; deterministic entity extraction, nutrition arithmetic, meal optimization, and authenticated persistence remain in `backend/chatbot.py`.
- Timetable generation and replacement are proposals until the user sends `confirm`; only then is meal history written.
- Unlisted nutrient estimates are accepted only when provenance is recorded; unknown ingredients are refused.

See `chatbot_evaluation_report.json` for accuracy, macro/weighted F1, confusion matrices, misclassified messages, tuned parameters and latency.
