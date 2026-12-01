"""Display-side helpers for the adaptive quiz: wording, labels and result cases.

Pure functions (no Streamlit). Percentages come in as decimals; they are converted
to percent strings only inside the format_* helpers.
"""

from quiz_engine import SECTION_GAIN_LOSS, SECTIONS, max_questions_per_section
from risk_aversion import LOSS_QUIZ_LADDER, QUIZ_GAMBLES

NEAR_TOP_GAMMA = 6.0  # combined estimates at or above this are shown as "about 6 or higher"
DEFAULT_INCOME = 60_000


def format_percent(x):
    """Format a decimal share as a percent string without trailing zeros.

    Args:
        x: Decimal share, e.g. 0.295.

    Returns:
        String like "29.5%" or "58%".
    """
    return f"{x * 100:.1f}".rstrip("0").rstrip(".") + "%"


def format_dollars(amount):
    """Format a dollar amount rounded to the nearest dollar, e.g. "$17,700".

    Args:
        amount: Dollar amount.

    Returns:
        String with a dollar sign and thousands separators.
    """
    return f"${round(amount):,}"


def describe_question(question, income):
    """Turn an AdaptiveQuiz question into on-screen text with percents and dollars.

    Option A is always the accept choice (take the flip / take the guaranteed loss).

    Args:
        question: dict from AdaptiveQuiz.next_question().
        income: Annual income in dollars (> 0) used for the dollar amounts.

    Returns:
        dict with scenario, question, option_a and option_b strings.
    """
    n = question["numbers"]
    scenario = f"Your income is {format_dollars(income)} per year for the rest of your life."
    if question["section"] == SECTION_GAIN_LOSS:
        gain, loss = n["gain"], n["loss"]
        return {
            "scenario": scenario,
            "question": "A coin flip could change it permanently. Would you take the flip?",
            "option_a": (
                f"Take a coin flip: 50% chance your income rises {format_percent(gain)} "
                f"(up {format_dollars(income * gain)} a year), 50% chance it falls "
                f"{format_percent(-loss)} (down {format_dollars(income * -loss)} a year)."
            ),
            "option_b": f"Keep your income as it is ({format_dollars(income)} a year).",
        }
    p, y, x = n["p"], n["y"], n["x"]
    return {
        "scenario": scenario,
        "question": "Which would you choose?",
        "option_a": (f"A guaranteed permanent loss of {format_percent(x)} of your income "
                     f"({format_dollars(income * x)} a year)."),
        "option_b": (f"A {format_percent(p)} chance of permanently losing {format_percent(y)} "
                     f"of your income ({format_dollars(income * y)} a year), otherwise no loss."),
    }


def section_max_questions(section):
    """Most questions the binary search can ask in a section.

    Args:
        section: SECTION_GAIN_LOSS or SECTION_CERTAIN_LOSS.

    Returns:
        Integer maximum (4 for the nine-row ladders).
    """
    rows = QUIZ_GAMBLES if section == SECTION_GAIN_LOSS else LOSS_QUIZ_LADDER
    return max_questions_per_section(len(rows))


def progress_caption(question):
    """Caption like "Section 1 of 2 · Question 2 (up to 4 per section)".

    Does not claim a fixed total, because the quiz can stop early.

    Args:
        question: dict from AdaptiveQuiz.next_question().

    Returns:
        The caption string.
    """
    return (f"Section {SECTIONS.index(question['section']) + 1} of {len(SECTIONS)} · "
            f"Question {question['round_in_section']} "
            f"(up to {section_max_questions(question['section'])} per section)")


def progress_fraction(question):
    """Progress bar value in [0, 1): questions answered over the maximum possible.

    Args:
        question: dict from AdaptiveQuiz.next_question().

    Returns:
        Float below 1, since the question being asked is not yet answered.
    """
    return (question["round"] - 1) / question["estimated_total_rounds"]


def gamma_label(gamma):
    """Plain-English label for a gamma estimate.

    Bands: under 1 roughly risk-neutral or risk-seeking; 1 to 4 moderately
    risk-averse; above 4 highly risk-averse; NEAR_TOP_GAMMA and above says
    "about 6 or higher" instead of a precise decimal.

    Args:
        gamma: Gamma estimate (>= 0).

    Returns:
        Label string.
    """
    if gamma >= NEAR_TOP_GAMMA:
        return "highly risk-averse (about 6 or higher)"
    if gamma > 4:
        return "highly risk-averse"
    if gamma >= 1:
        return "moderately risk-averse"
    return "roughly risk-neutral or risk-seeking"


def is_near_top(gamma):
    """Return True if gamma is near the top of the ladder (show no precise decimal)."""
    return gamma >= NEAR_TOP_GAMMA


def classify_results(results):
    """Pick which results screen applies.

    Args:
        results: dict from AdaptiveQuiz.results().

    Returns:
        "boundary_conflict" if framing_gap and at least one section is at a
        boundary (no single headline gamma); "framing_gap" if the sections
        disagree without a boundary; otherwise "normal".
    """
    if results["framing_gap"]:
        if results["gain_loss"]["at_boundary"] or results["certain_loss"]["at_boundary"]:
            return "boundary_conflict"
        return "framing_gap"
    return "normal"


def combined_range(results):
    """Range for the combined gamma: the averages of the sections' lows and highs.

    Args:
        results: dict from AdaptiveQuiz.results().

    Returns:
        (low, high) tuple of floats.
    """
    a, b = results["gain_loss"], results["certain_loss"]
    return ((a["gamma_low"] + b["gamma_low"]) / 2, (a["gamma_high"] + b["gamma_high"]) / 2)


def format_section_estimate(section_result):
    """Describe one section's gamma estimate in words.

    Args:
        section_result: results["gain_loss"] or results["certain_loss"].

    Returns:
        "about 0 (risk-neutral or risk-seeking)" at the low boundary,
        "about 8.2 or higher" at the high boundary, otherwise "2.0 to 3.1 (about 2.5)".
    """
    low, high, mid = (section_result[k] for k in ("gamma_low", "gamma_high", "gamma_mid"))
    if section_result["boundary"] == "low":
        return "about 0 (risk-neutral or risk-seeking)"
    if section_result["boundary"] == "high":
        return f"about {low:.1f} or higher"
    return f"{low:.1f} to {high:.1f} (about {mid:.1f})"
