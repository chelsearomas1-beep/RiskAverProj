# Risk Aversion & Insurance Tool

Final project for a personal finance course. Two parts:

1. **Risk-aversion quiz** – a short quiz that estimates the user's coefficient of relative risk aversion (gamma) under CRRA utility.
2. **Insurance calculator** – uses that gamma to evaluate insurance decisions (e.g., certainty equivalents, willingness to pay for coverage, whether a given policy is worth buying).

## Tech stack

- Python
- Streamlit for the front end (added later)
- pytest for tests

## Project structure

```
risk_aversion.py        # CRRA utility, gamma solvers, quiz ladders (pure functions, no I/O)
quiz_engine.py          # AdaptiveQuiz: binary-search quiz over the two ladders (no Streamlit)
quiz_summary.py         # display helpers: question wording, labels, result classification
insurance.py            # insurance calculator logic that takes gamma as input
app.py                  # Streamlit UI only (welcome -> one question per screen -> results -> calculator)
tests/
  test_risk_aversion.py
  test_quiz_engine.py
  test_quiz_summary.py
  test_insurance.py
  test_app.py           # Streamlit AppTest
requirements.txt        # streamlit, pytest
```

## Architecture rules

- All financial/math logic lives in `risk_aversion.py` and `insurance.py`, never in `app.py`.
- `app.py` is a thin UI layer: it collects inputs, calls module functions, and displays results.
- Module functions are pure and testable: no Streamlit imports, no `input()`/`print()`, no global state.

## Conventions

- **Percentages are stored as decimals** (0.30, not 30). Convert to a percent only at the display layer in `app.py`.
- **Every function has a docstring** describing purpose, parameters (including units/ranges), and return value.
- **Every function has a pytest test** in the matching `tests/test_<module>.py` file.

## Commands

- Install: `pip install -r requirements.txt`
- Test: `pytest`
- Run app (once `app.py` exists): `streamlit run app.py`

## Status

Quiz (adaptive, two sections), insurance calculator, sensitivity chart and comparison mode are built and tested.
