# POSHIKA Phase 10 Project Readiness Report

## Status

Phase 10 stabilization and demonstration preparation is substantially complete. Core chatbot, authenticated persistence, browser, and frontend flows are reproducible. Full backend suite execution is reproducible in an isolated Python 3.12 environment, but remaining failures are genuine active-dataset/schema contract drift and must be coordinated with backend development.

## Environment

The application itself should not be migrated in place. Use a separate environment:

```bash
brew install python@3.12
/opt/homebrew/bin/python3.12 -m venv /tmp/poshika-py312
/tmp/poshika-py312/bin/python -m pip install -r backend/requirements-cpsat.txt
/tmp/poshika-py312/bin/python -m pip install pytest fastapi uvicorn python-multipart email-validator passlib bcrypt pwdlib argon2-cffi resend jinja2 python-dotenv sqlalchemy scikit-learn pandas numpy httpx
```

OR-Tools 9.14.6206 imports and solves a minimal CP-SAT model successfully under Python 3.12. The same package installed under Python 3.13.9 reproduces a native segmentation fault during `ortools.sat.python.cp_model` import.

## Reproducible commands

```bash
cd backend
/tmp/poshika-py312/bin/python -c "from ortools.sat.python import cp_model; m=cp_model.CpModel(); x=m.NewIntVar(0,10,'x'); m.Add(x>=1); s=cp_model.CpSolver(); print(s.Solve(m), s.Value(x))"
/tmp/poshika-py312/bin/python -m pytest -q
python run_phase9_entities.py
python run_phase9_latency.py
python run_phase9_integration.py
python -m pytest -q test_chatbot_phase2.py test_chatbot_phase3.py test_chatbot_phase5.py test_chatbot_phase10_constraints.py
cd ../frontend && npm run build
```

## Actual results

- Focused chatbot suite: 17 passed.
- Phase 9 independent strict entity benchmark: 84.375% complete-query accuracy; historical Phase 8 100-case result preserved.
- Intent evaluation: 89.58% accuracy, 89.12% macro-F1.
- Authenticated benchmark: 100% task success.
- All nine condition/diet workflow outcomes validated.
- Authenticated browser numerical lookup, contextual lookup and recipe interaction were exercised.
- Frontend production build passed.
- Python 3.12 full backend suite: 239 passed, 22 failed, 64 warnings, 59 subtests passed, 6 skipped.

## Genuine remaining contract issues

The remaining full-suite failures are reproducible and not resolved by weakening tests:

- Active catalogue contains 383 rows while tests and evidence expect 270.
- Added-sugar refinement and diabetes coverage retain 270-row assumptions.
- Daily-limit tests expect older saturated-fat/fat contract keys.
- Live-reference audit tests expect audit version 2 while active audit version is 4.
- Recipe-variant source register hashes do not match the active CSV.
- Pilot/CP-SAT tests encode older catalogue and exact-metric assumptions.

These require coordinated backend/dataset owner review. No approved food values or evidence hashes were changed.

## OR-Tools limitation

The Python 3.13.9 native crash is reproducible in a minimal isolated import/test and is not a repository logic failure. Python 3.12.16 is the compatible, reproducible environment for OR-Tools 9.14.6206.

## Remaining limitations

- Exact authoritative paneer nutrient transcription is unavailable, so values remain unavailable rather than fabricated.
- The independent entity benchmark remains below 100%.
- Browser testing covered the specified core flows, but not every frontend control.
- Full backend suite is not green until active dataset/schema contracts are coordinated and approved.
- No external LLM, production database write, approved-food modification, commit or push was used.
