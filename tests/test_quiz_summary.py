import pytest

from quiz_engine import SECTION_CERTAIN_LOSS, SECTION_GAIN_LOSS, AdaptiveQuiz
from quiz_summary import (
    NEAR_TOP_GAMMA,
    classify_results,
    combined_range,
    describe_question,
    format_dollars,
    format_percent,
    format_section_estimate,
    gamma_label,
    is_near_top,
    progress_caption,
    progress_fraction,
    section_max_questions,
)
from tests.test_quiz_engine import crra_choice, run_quiz


def test_format_percent_and_dollars():
    """Decimals become tidy percents; dollars are rounded with separators."""
    assert format_percent(0.295) == "29.5%"
    assert format_percent(0.58) == "58%"
    assert format_percent(0.5) == "50%"
    assert format_percent(0.29) == "29%"
    assert format_dollars(17_700) == "$17,700"
    assert format_dollars(60_000 * 0.295) == "$17,700"
    assert format_dollars(0) == "$0"


def test_describe_question_gain_loss_has_percents_and_dollars():
    """Gain/loss text: 50% chance rises/falls with percent and dollar amounts."""
    q = {"section": SECTION_GAIN_LOSS, "numbers": {"gain": 0.58, "loss": -0.21}}
    v = describe_question(q, 60_000)
    assert v["scenario"] == "Your income is $60,000 per year for the rest of your life."
    assert v["option_a"] == (
        "Take a coin flip: 50% chance your income rises 58% (up $34,800 a year), "
        "50% chance it falls 21% (down $12,600 a year)."
    )
    assert v["option_b"] == "Keep your income as it is ($60,000 a year)."


def test_describe_question_certain_loss_has_percents_and_dollars():
    """Loss text matches the spec example: 29.5% is $17,700 a year on $60,000."""
    q = {"section": SECTION_CERTAIN_LOSS, "numbers": {"p": 0.5, "y": 0.5, "x": 0.295}}
    v = describe_question(q, 60_000)
    assert v["option_a"] == ("A guaranteed permanent loss of 29.5% of your income "
                             "($17,700 a year).")
    assert v["option_b"] == ("A 50% chance of permanently losing 50% of your income "
                             "($30,000 a year), otherwise no loss.")


def test_progress_caption_fraction_and_section_max():
    """Caption names section and question number and the per-section max, no fixed total."""
    q = AdaptiveQuiz().next_question()
    assert progress_caption(q) == "Section 1 of 2 · Question 1 (up to 4 per section)"
    assert progress_fraction(q) == 0
    assert section_max_questions(SECTION_GAIN_LOSS) == 4
    assert section_max_questions(SECTION_CERTAIN_LOSS) == 4
    quiz = AdaptiveQuiz()
    quiz.answer("A")
    q2 = quiz.next_question()
    assert progress_caption(q2) == "Section 1 of 2 · Question 2 (up to 4 per section)"
    assert 0 < progress_fraction(q2) < 1


@pytest.mark.parametrize("gamma, label", [
    (0.0, "roughly risk-neutral or risk-seeking"),
    (0.99, "roughly risk-neutral or risk-seeking"),
    (1.0, "moderately risk-averse"),
    (3.06, "moderately risk-averse"),
    (4.0, "moderately risk-averse"),
    (4.5, "highly risk-averse"),
    (5.9, "highly risk-averse"),
    (6.0, "highly risk-averse (about 6 or higher)"),
    (8.2, "highly risk-averse (about 6 or higher)"),
])
def test_gamma_label_bands(gamma, label):
    """Label bands: <1, 1 to 4, >4, and near the top of the ladder."""
    assert gamma_label(gamma) == label


def test_is_near_top():
    """Near-top starts at NEAR_TOP_GAMMA."""
    assert is_near_top(NEAR_TOP_GAMMA) and not is_near_top(NEAR_TOP_GAMMA - 0.01)


def test_classify_results_cases():
    """Always-A is a boundary conflict; gamma 3 is normal; mixed gammas hit framing_gap."""
    assert classify_results(run_quiz(lambda q: "A").results()) == "boundary_conflict"
    assert classify_results(run_quiz(lambda q: "B").results()) == "boundary_conflict"
    assert classify_results(run_quiz(lambda q: crra_choice(q, 3)).results()) == "normal"

    def mixed(q):
        g = 1.5 if q["section"] == SECTION_GAIN_LOSS else 5.0
        return crra_choice(q, g)

    assert classify_results(run_quiz(mixed).results()) == "framing_gap"


def test_classify_results_consistent_boundaries_are_normal():
    """Both sections at the high end agree (no gap), so it is not a conflict."""
    results = {
        "framing_gap": False,
        "gain_loss": {"at_boundary": True},
        "certain_loss": {"at_boundary": True},
    }
    assert classify_results(results) == "normal"


def test_combined_range_averages_lows_and_highs():
    """Combined range is the mean of the section lows and highs."""
    results = {
        "gain_loss": {"gamma_low": 2.0, "gamma_high": 4.0},
        "certain_loss": {"gamma_low": 1.0, "gamma_high": 3.0},
    }
    assert combined_range(results) == (1.5, 3.5)


def test_format_section_estimate_cases():
    """Interior ranges, low boundary and high boundary read plainly."""
    interior = {"gamma_low": 2.0, "gamma_high": 3.2, "gamma_mid": 2.6, "boundary": None}
    assert format_section_estimate(interior) == "2.0 to 3.2 (about 2.6)"
    low = {"gamma_low": 0, "gamma_high": 0, "gamma_mid": 0, "boundary": "low"}
    assert format_section_estimate(low) == "about 0 (risk-neutral or risk-seeking)"
    high = {"gamma_low": 8.2, "gamma_high": 8.2, "gamma_mid": 8.2, "boundary": "high"}
    assert format_section_estimate(high) == "about 8.2 or higher"
