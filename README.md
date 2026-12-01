# Risk Aversion & Insurance Calculator

A Streamlit app for a personal finance course project.

1. **Quiz:** an adaptive quiz (one question per screen, at most 4 per section) estimates your coefficient of relative risk aversion (gamma) under CRRA utility, reported as a range. Section 1 asks about coin flips with gains and losses; section 2 asks about guaranteed versus risky permanent income losses. If the two sections point in opposite directions (for example, always picking Option A), the app shows both estimates instead of one number and lets you retake the quiz, enter gamma manually, or choose a section estimate.
2. **Insurance calculator:** uses gamma to recommend what fraction of a loss to insure.
3. **Sensitivity chart and comparison mode:** coverage vs. markup, and a side-by-side view of a low-gamma and a high-gamma person.

## Setup

Requires Python 3.9+.

```
cd risk-insurance-tool
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run the app

```
streamlit run app.py
```

It opens at http://localhost:8501.

## Run the tests

```
pytest
```

The lecture-table test checks that each table gamma (1 to 8) lies within the interval implied by rounding gain and loss by ±0.005, since the lecture rounds to whole percentage points.

## Project layout

| File | Purpose |
|---|---|
| `risk_aversion.py` | CRRA utility, `gamma_from_gamble` and `gamma_from_loss_choice` (bisection), the quiz ladders, `estimate_gamma`, `interpret_gamma` |
| `quiz_engine.py` | `AdaptiveQuiz`: binary-search quiz over the two ladders, no Streamlit |
| `quiz_summary.py` | Question wording with dollar amounts, gamma labels, result classification |
| `insurance.py` | `optimal_coverage`, `coverage_curve`, `coverage_verdict`, default markups |
| `app.py` | Streamlit UI only; no financial logic |
| `tests/` | pytest tests for every function (app tested with Streamlit's `AppTest`) |
| `CLAUDE.md` | Project plan and conventions |

## The formulas

**Optimal coverage:** `fraction_insured = 1 - (markup / gamma) / (loss / wealth)`, clamped to [0, 1].
- `markup` is the proportional markup over the actuarially fair premium (1.17 = 117%).
- `wealth` is total wealth: financial wealth plus the present value of future earnings.
- Minimum gamma for any coverage = `markup / (loss / wealth)`.

**Quiz:** `gamma_from_gamble(gain, loss)` finds the gamma at which a person is indifferent between a certain income of 1 and a 50/50 gamble between 1+gain and 1+loss, using `U(c) = c**(1-g)/(1-g)` (and `ln(c)` at g = 1). `estimate_gamma` finds the first gamble accepted; gamma lies between that row's gamma and the previous row's.

## Conventions and input rules

- Percentages are stored as decimals (0.30, not 30). Only `app.py` converts to percent for display.
- The modules raise `ValueError` for: non-positive loss or wealth; negative gamma; negative markup; markup above 10 (1000%, almost certainly a percent passed as a decimal); loss at or above total wealth; a gamble loss outside (-1, 0) or non-positive gain.
- Gamma = 0 (risk-neutral) is allowed: with a markup it returns no coverage and a note that a risk-neutral person should not pay a markup.
- The app shows an error instead of a result if the loss is not smaller than total wealth.

## Interpreting results

- Quiz gamma is a range, and the app uses its midpoint. If you reject every gamble, the quiz only says gamma is above about 8.3, so the lower bound is used.
- Verdicts: 0% coverage is "don't insure", under 75% is "partially insure", 75% and above is "insure heavily".
- The coverage formula is a simplified one-risk model from the course. It does not account for deductibles, multiple risks, or liquidity constraints.
