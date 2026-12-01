"""Streamlit front end: adaptive risk-personality quiz, then insurance calculator.

All math lives in the modules (risk_aversion, quiz_engine, quiz_summary, insurance);
this file is UI only. Percentages are decimals in the modules and converted to
percent only for display.

Screen flow, tracked in st.session_state["stage"]:
    welcome -> question (one per screen) -> results -> calculator
"""

import altair as alt
import pandas as pd
import streamlit as st

from insurance import (INSURANCE_DEFAULT_MARKUPS, coverage_curve, coverage_verdict,
                       optimal_coverage)
from quiz_engine import SECTION_CERTAIN_LOSS, SECTION_GAIN_LOSS, AdaptiveQuiz
from quiz_summary import (DEFAULT_INCOME, classify_results, combined_range,
                          describe_question, format_section_estimate, gamma_label,
                          is_near_top, progress_caption, progress_fraction)

VERDICT_STYLE = {
    "don't insure": ("error", "Don't insure"),
    "partially insure": ("warning", "Partially insure"),
    "insure heavily": ("success", "Insure heavily"),
}

# Everything the quiz stores in session_state; "Start over" clears exactly these.
QUIZ_STATE_KEYS = ("quiz", "stage", "income", "gamma", "gamma_source", "picked_section")

SECTION_NAMES = {
    SECTION_GAIN_LOSS: "Coin-flip questions",
    SECTION_CERTAIN_LOSS: "Guaranteed-loss questions",
}


# ---------------------------------------------------------------------------
# Callbacks (run before the next render, so no st.rerun is needed)
# ---------------------------------------------------------------------------

def start_quiz():
    """Begin the quiz: save the income from the welcome screen and create the quiz."""
    st.session_state.income = st.session_state.welcome_income
    st.session_state.quiz = AdaptiveQuiz()
    st.session_state.stage = "question"


def choose(choice):
    """Record the answer to the current question; go to results when the quiz is done.

    Args:
        choice: "A" (accept) or "B".
    """
    quiz = st.session_state.quiz
    quiz.answer(choice)
    if quiz.is_done():
        st.session_state.stage = "results"


def start_over():
    """Clear all quiz state in session_state and return to the welcome screen."""
    for key in QUIZ_STATE_KEYS:
        st.session_state.pop(key, None)


def go_manual():
    """Go to the calculator with no quiz gamma, so the user enters gamma manually."""
    st.session_state.gamma = None
    st.session_state.gamma_source = "manual"
    st.session_state.stage = "calculator"


def continue_with(gamma, source):
    """Carry a chosen gamma into the calculator.

    Args:
        gamma: The gamma to use (>= 0).
        source: Short description such as "quiz" or "section".
    """
    st.session_state.gamma = gamma
    st.session_state.gamma_source = source
    st.session_state.stage = "calculator"


def continue_with_picked_section(results):
    """Carry the midpoint of the section the user picked into the calculator.

    Args:
        results: dict from AdaptiveQuiz.results().
    """
    picked = st.session_state.picked_section
    continue_with(results[picked]["gamma_mid"], "section")


def apply_default_markup():
    """Set the markup slider to the selected insurance type's default.

    Callback for the insurance-type dropdown. Does nothing for custom, so the
    user's current slider value is kept.
    """
    default = INSURANCE_DEFAULT_MARKUPS[st.session_state.insurance_type]
    if default is not None:
        st.session_state.markup_pct = round(default * 100)


# ---------------------------------------------------------------------------
# Quiz screens
# ---------------------------------------------------------------------------

def render_welcome():
    """Render the welcome screen: title, explanation, optional income, Start button."""
    st.title("Risk Personality Quiz")
    st.write("A few quick choices about your income reveal how much risk you are "
             "comfortable with, and we use that to tailor an insurance calculator.")
    st.number_input("Your annual income ($), optional", min_value=1, value=DEFAULT_INCOME,
                    step=1_000, key="welcome_income",
                    help="Only used to show dollar amounts next to the percentages.")
    st.button("Start", on_click=start_quiz, type="primary")
    st.button("Skip the quiz and enter gamma manually", on_click=go_manual)


def render_question():
    """Render one question screen: progress, scenario, two option cards, Start over."""
    quiz = st.session_state.quiz
    question = quiz.next_question()
    view = describe_question(question, st.session_state.income)

    st.progress(progress_fraction(question))
    st.caption(progress_caption(question))
    st.subheader(SECTION_NAMES[question["section"]])
    st.write(f"{view['scenario']} {view['question']}")

    col_a, col_b = st.columns(2)
    for col, letter, text in ((col_a, "A", view["option_a"]), (col_b, "B", view["option_b"])):
        with col, st.container(border=True):
            st.markdown(f"#### Option {letter}")
            st.write(text)
            st.button(f"Choose Option {letter}", key=f"choose_{letter}_{question['round']}",
                      on_click=choose, args=(letter,), use_container_width=True)
    st.button("Start over", on_click=start_over)


def render_section_estimates(results):
    """Show both section estimates side by side.

    Args:
        results: dict from AdaptiveQuiz.results().
    """
    col1, col2 = st.columns(2)
    for col, section in ((col1, SECTION_GAIN_LOSS), (col2, SECTION_CERTAIN_LOSS)):
        with col, st.container(border=True):
            st.markdown(f"**{SECTION_NAMES[section]}**")
            st.write(f"Gamma {format_section_estimate(results[section])}")


def render_boundary_conflict(results):
    """Results when the sections disagree and one hit a boundary: no single gamma.

    Args:
        results: dict from AdaptiveQuiz.results().
    """
    st.warning(
        "Your answers pointed in opposite directions, so we can't give you one "
        "reliable number. This usually happens when the same side is chosen every "
        "time (for example always Option A): that means 'take any gamble' in the "
        "coin-flip questions but 'take any guaranteed loss' in the loss questions, "
        "which can't both describe the same person."
    )
    render_section_estimates(results)
    labels = {s: f"{SECTION_NAMES[s]}: gamma {format_section_estimate(results[s])}"
              for s in (SECTION_GAIN_LOSS, SECTION_CERTAIN_LOSS)}
    st.radio("Which estimate should we use?", list(labels), format_func=labels.get,
             index=None, key="picked_section")
    c1, c2, c3 = st.columns(3)
    c1.button("Retake the quiz", on_click=start_over, use_container_width=True)
    c2.button("Enter gamma manually", on_click=go_manual, use_container_width=True)
    c3.button("Continue with the selected estimate", on_click=continue_with_picked_section,
              args=(results,), disabled=st.session_state.get("picked_section") is None,
              type="primary", use_container_width=True)


def render_normal_results(results, case):
    """Results with a single headline gamma, range, label and both section estimates.

    Args:
        results: dict from AdaptiveQuiz.results().
        case: "normal" or "framing_gap".
    """
    combined = results["combined"]
    low, high = combined_range(results)
    if is_near_top(combined):
        st.metric("Estimated risk aversion (gamma)", "about 6 or higher")
    else:
        st.metric("Estimated risk aversion (gamma)", f"{combined:.1f}")
        st.caption(f"Likely range: {low:.1f} to {high:.1f}")
    st.success(f"You are **{gamma_label(combined)}**.")
    render_section_estimates(results)
    if case == "framing_gap":
        st.info(
            "The two sections gave different estimates. People often behave "
            "differently when a choice is framed as a loss rather than a gamble on "
            "gains and losses (prospect theory), so the two estimates can disagree. "
            "The headline number averages them."
        )
    st.button("Continue to the insurance calculator", on_click=continue_with,
              args=(combined, "quiz"), type="primary")


def render_results():
    """Render the results screen for a finished quiz."""
    results = st.session_state.quiz.results()
    case = classify_results(results)
    st.header("Your results")
    if case == "boundary_conflict":
        render_boundary_conflict(results)
    else:
        render_normal_results(results, case)
        st.button("Start over", on_click=start_over)


# ---------------------------------------------------------------------------
# Insurance calculator
# ---------------------------------------------------------------------------

def render_calculator():
    """Render step 2 (the insurance calculator).

    Returns:
        dict with loss, wealth, markup_pct (percent, 0-400) and gamma, or None
        if loss or wealth is not positive, or the loss is not below total wealth.
    """
    st.header("Step 2: Should you buy the insurance?")
    quiz_gamma = st.session_state.get("gamma")

    if "markup_pct" not in st.session_state:
        st.session_state.insurance_type = next(iter(INSURANCE_DEFAULT_MARKUPS))
        apply_default_markup()

    st.selectbox(
        "Insurance type",
        list(INSURANCE_DEFAULT_MARKUPS),
        key="insurance_type",
        on_change=apply_default_markup,
    )
    col1, col2, col3 = st.columns(3)
    loss = col1.number_input("Dollar loss if it happens", min_value=0.0,
                             value=1_200_000.0, step=1_000.0, format="%.0f")
    financial = col2.number_input("Financial wealth ($)", min_value=0.0,
                                  value=500_000.0, step=1_000.0, format="%.0f")
    earnings = col3.number_input("PV of future earnings ($)", min_value=0.0,
                                 value=1_500_000.0, step=1_000.0, format="%.0f")
    wealth = financial + earnings
    st.caption(f"Total wealth: ${wealth:,.0f}")

    markup_pct = st.slider("Markup over the fair premium", 0, 400, key="markup_pct",
                           format="%d%%")

    if quiz_gamma is None:
        st.info("Take the quiz to get your gamma, or enter one manually.")
    override = st.checkbox("Enter gamma manually", value=quiz_gamma is None)
    if override:
        start = 3.0 if quiz_gamma is None else min(50.0, float(quiz_gamma))
        gamma = st.number_input("Gamma", min_value=0.0, max_value=50.0, value=start,
                                step=0.1)
    else:
        gamma = quiz_gamma
        st.caption(f"Using your quiz gamma: {gamma:.2f}")

    if loss <= 0 or wealth <= 0:
        st.info("Enter a loss and total wealth above zero.")
        return None
    if loss >= wealth:
        st.error("The loss must be smaller than your total wealth (financial wealth "
                 "plus PV of future earnings); the formula assumes you survive the loss.")
        return None
    shared = {"loss": loss, "wealth": wealth, "markup_pct": markup_pct, "gamma": gamma}

    out = optimal_coverage(markup_pct / 100, gamma, loss, wealth)
    verdict = coverage_verdict(out["fraction_insured"])
    kind, label = VERDICT_STYLE[verdict]
    getattr(st, kind)(f"**Verdict: {label}**")
    if out["note"]:
        st.info(out["note"])

    m1, m2, m3 = st.columns(3)
    m1.metric("Fraction insured", f"{out['fraction_insured'] * 100:.1f}%")
    m2.metric("Dollar coverage", f"${out['dollar_coverage']:,.0f}")
    m3.metric("Min gamma for any coverage", f"{out['min_gamma_for_coverage']:.2f}")
    raw = ("not defined at gamma = 0" if out["raw_fraction"] is None
           else f"{out['raw_fraction'] * 100:.1f}%")
    st.caption(
        f"Unclamped formula value: {raw}. Any positive coverage is recommended only "
        f"if your gamma exceeds {out['min_gamma_for_coverage']:.2f}."
    )
    return shared


def curve_frame(gammas, loss, wealth):
    """Build a long-format DataFrame of coverage vs markup for the chart.

    Args:
        gammas: dict mapping a series label to its gamma.
        loss: Dollar loss (> 0).
        wealth: Total wealth in dollars (> 0).

    Returns:
        DataFrame with columns Markup (percent, 0-100), Coverage (percent
        insured) and Person (series label).
    """
    pcts = list(range(0, 101))
    rows = []
    for label, g in gammas.items():
        fractions = coverage_curve(g, loss, wealth, [p / 100 for p in pcts])
        rows += [{"Markup": p, "Coverage": f * 100, "Person": label}
                 for p, f in zip(pcts, fractions)]
    return pd.DataFrame(rows)


def coverage_chart(gammas, loss, wealth, markup_pct):
    """Line chart of recommended coverage vs markup, with a marker at the current markup.

    Args:
        gammas: dict mapping a series label to its gamma (one or two entries).
        loss: Dollar loss (> 0).
        wealth: Total wealth in dollars (> 0).
        markup_pct: The user's current markup in percent, drawn as a rule if 0-100.

    Returns:
        An Altair chart.
    """
    df = curve_frame(gammas, loss, wealth)
    lines = alt.Chart(df).mark_line(strokeWidth=2).encode(
        x=alt.X("Markup:Q", title="Markup over fair premium (%)",
                scale=alt.Scale(domain=[0, 100])),
        y=alt.Y("Coverage:Q", title="Recommended coverage (% of loss)",
                scale=alt.Scale(domain=[0, 100])),
        color=alt.Color("Person:N", sort=list(gammas), legend=alt.Legend(title=None,
                        orient="top")),
        tooltip=["Person", "Markup", alt.Tooltip("Coverage:Q", format=".1f")],
    )
    rule = alt.Chart(pd.DataFrame({"Markup": [markup_pct]})).mark_rule(
        strokeDash=[4, 4], color="gray").encode(x="Markup:Q")
    return (lines + rule).properties(height=300)


def render_sensitivity(shared):
    """Render the sensitivity chart for the user's gamma.

    Args:
        shared: dict returned by render_calculator, or None.
    """
    st.subheader("Sensitivity: coverage vs markup")
    if not shared or shared["gamma"] is None:
        st.info("Complete step 2 to see the chart.")
        return
    g = shared["gamma"]
    st.altair_chart(
        coverage_chart({f"Your gamma ({g:.2f})": g}, shared["loss"], shared["wealth"],
                       shared["markup_pct"]),
        use_container_width=True,
    )
    st.caption("The dashed line marks your current markup. Coverage hits zero at "
               "the markup where the curve reaches the bottom.")


def render_comparison(shared):
    """Render step 3: two gammas side by side with the same loss, wealth and markup.

    Args:
        shared: dict returned by render_calculator, or None.
    """
    st.header("Step 3: Compare two people")
    if not shared:
        st.info("Enter a loss and total wealth above zero in step 2.")
        return
    st.caption(f"Same loss (${shared['loss']:,.0f}), total wealth "
               f"(${shared['wealth']:,.0f}) and markup ({shared['markup_pct']}%) "
               "as step 2; only gamma differs.")
    left, right = st.columns(2)
    people = {}
    for col, name, default, key in ((left, "Low risk aversion", 1.0, "cmp_low"),
                                    (right, "High risk aversion", 5.0, "cmp_high")):
        g = col.number_input(f"{name}: gamma", min_value=0.0, max_value=50.0,
                             value=default, step=0.1, key=key)
        out = optimal_coverage(shared["markup_pct"] / 100, g, shared["loss"],
                               shared["wealth"])
        kind, label = VERDICT_STYLE[coverage_verdict(out["fraction_insured"])]
        getattr(col, kind)(f"**{label}**")
        if out["note"]:
            col.info(out["note"])
        col.metric("Fraction insured", f"{out['fraction_insured'] * 100:.1f}%")
        col.metric("Dollar coverage", f"${out['dollar_coverage']:,.0f}")
        col.metric("Min gamma for any coverage", f"{out['min_gamma_for_coverage']:.2f}")
        people[f"{name} ({g:.1f})"] = g
    st.altair_chart(
        coverage_chart(people, shared["loss"], shared["wealth"], shared["markup_pct"]),
        use_container_width=True,
    )


def render_calculator_page():
    """Render the calculator page: calculator, sensitivity chart and comparison."""
    st.title("Risk Aversion & Insurance Calculator")
    st.button("Retake the quiz", on_click=start_over)
    shared = render_calculator()
    render_sensitivity(shared)
    st.divider()
    render_comparison(shared)


def main():
    """Configure the page and render the screen for the current stage."""
    st.set_page_config(page_title="Risk Aversion & Insurance", page_icon="🛡️")
    stage = st.session_state.setdefault("stage", "welcome")
    if stage == "question":
        render_question()
    elif stage == "results":
        render_results()
    elif stage == "calculator":
        render_calculator_page()
    else:
        render_welcome()


main()
