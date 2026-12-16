# Poshika frontend — preliminary source-code audit
Date: 2026-11-28
Scope: User-uploaded `poshika-frontend-review.zip` containing seven TS/TSX implementation files, CSS and assets. No backend code or complete frontend project configuration supplied.

## Findings

| Priority | Location | Observation | Recommendation |
|---|---|---|---|
| High | `components/Onboarding.tsx:83-92` | Onboarding permits 8–60 years, while the previously described personalized-plan backend rejects ages under 18. | Make frontend and backend eligibility consistent, and do not apply adult energy targets to children. |
| High | `services/nutrition.ts:17` | Base URL is fixed at `http://127.0.0.1:8000`, unlike `services/personalizedPlan.ts:64-67` which reads `VITE_API_BASE_URL`. | Use one shared environment-driven API client for both services. |
| High | `components/Dashboard.tsx:220-235,475-497` | Calorie/protein target may come from personalized plan while carb/fat target comes from separate assessment. There is already a discrepancy warning. | Provide a unified target definition from a common backend nutrition engine. |
| Medium | `App.tsx:99-104` | Login button lacks action. | Disable or label coming soon until implemented. |
| Medium | `App.tsx:28-35,249-251` | Diet assistant and tracking capabilities are advertised, but not currently usable according to Dashboard 'Soon' state. | Clearly mark planned features, avoid claims of implemented functionality. |
| Medium | `App.tsx:44`, `services/nutrition.ts:45` | Debug logs include user profile and nutrition assessment information. | Remove sensitive debug logging before deployment. |
| Low | `App.tsx:176` | Legacy text 'WHY NUTRIAI?' remains. | Change to 'WHY POSHIKA?'. |
| Medium | `App.tsx:39-51` | Profile is held in transient React component state. | Add secure persistent storage only when authentication/privacy controls are in place. |
| Medium | `components/Onboarding.tsx:25-34` | UserProfile contains no allergy data. | Add allergy fields and backend safe-ingredient validation in a later feature phase. |
| Medium | `services/personalizedPlan.ts:98-105` | Validation errors with structured `detail` objects may collapse to a generic HTTP error. | Extract safe human-readable details from FastAPI 422 responses. |

## Scope and limitations

This is a static review, not a verified TypeScript build, an end-to-end test, or a comprehensive source-code similarity scan against public/private repositories. The ZIP does not include `package.json` or the FastAPI backend. No quantified plagiarism score, AI authorship assessment or acceptance guarantee is possible from this inspection.

## Publication/research integrity recommendations

- Attribute external code and datasets according to licenses and your conference's rules.
- Retain development commits, experiments, tests, and documented design decisions.
- Write your research claims from actual code and measured evaluations, not unverified claims.
- Check the selected venue's AI-use disclosure requirements. IEEE requires disclosure of AI-generated article content, including code; ACM has its own current authorship policy and conference-specific requirements.
- Use a university-approved similarity checker where available; investigate matches rather than optimize for an arbitrary score.

## Next audit inputs

Upload the backend code and `frontend/package.json`, `package-lock.json`, `tsconfig*.json` and `vite.config.*` for a full cross-stack check. Do not upload `.env`, tokens, API secrets or `.venv`/`node_modules`.
