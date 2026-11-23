"""Streamlit front end: risk-aversion quiz, then insurance calculator.

All math lives in risk_aversion.py and insurance.py; this file is UI only.
Percentages are decimals in the modules and converted to percent here.
"""

import altair as alt
import pandas as pd
import streamlit as st

from insurance import (INSURANCE_DEFAULT_MARKUPS, coverage_curve, coverage_verdict,
                       optimal_coverage)
from risk_aversion import QUIZ_GAMBLES, estimate_gamma, interpret_gamma

VERDICT_STYLE = {
    "don't insure": ("error", "Don't insure"),
    "partially insure": ("warning", "Partially insure"),
    "insure heavily": ("success", "Insure heavily"),
}


def apply_default_markup():
    """Set the markup slider to the selected insurance type's default.

    Callback for the insurance-type dropdown. Does nothing for custom, so the
    user's current slider value is kept.
    """
    default = INSURANCE_DEFAULT_MARKUPS[st.session_state.insurance_type]
    if default is not None:
        st.session_state.markup_pct = round(default * 100)


def render_quiz():
    """Render step 1 (the quiz) and store the result in session_state."""
    st.header("Step 1: How risk averse are you?")
    st.write(
        "Imagine your income for the rest of your life is **X every year**. "
        "A coin flip could instead give you **X × (1 + gain) forever** if heads, "
        "or **X × (1 + loss) forever** if tails. Would you take the flip?"
    )
    with st.form("quiz"):
        choices = []
        for i, (gain, loss) in enumerate(QUIZ_GAMBLES, start=1):
            choices.append(
                st.radio(
                    f"{i}. Heads: income {gain * 100:+.0f}%, tails: income "
                    f"{loss * 100:+.0f}%. Take the flip?",
                    ["Yes", "No"],
                    index=None,
                    horizontal=True,
                    key=f"q{i}",
                )
            )
        submitted = st.form_submit_button("Estimate my risk aversion")

    if submitted:
        if None in choices:
            st.error("Please answer every question.")
        else:
            st.session_state.quiz_result = estimate_gamma([c == "Yes" for c in choices])

    result = st.session_state.get("quiz_result")
    if result is None:
        return
    low, high, mid = result["gamma_low"], result["gamma_high"], result["gamma_mid"]
    if result["case"] == "rejects_all":
        st.success(f"Estimated gamma: **above {low:.1f}** (using {mid:.1f} below).")
    else:
        st.success(f"Estimated gamma: **{low:.1f} to {high:.1f}** (midpoint {mid:.1f}).")
    st.write(interpret_gamma(mid))
    if not result["consistent"]:
        st.warning(
            "Your answers weren't consistent (you accepted a flip, then rejected a "
            "more attractive one), so the estimate uses your first accepted flip."
        )


def render_calculator():
    """Render step 2 (the insurance calculator).

    Returns:
        dict with loss, wealth, markup_pct (percent, 0-400) and gamma (None if
        no usable gamma yet), or None if loss or wealth is not positive.
    """
    st.header("Step 2: Should you buy the insurance?")
    result = st.session_state.get("quiz_result")
    quiz_gamma = result["gamma_mid"] if result else None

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
        st.info("Take the quiz in step 1 to get your gamma, or enter one manually.")
    override = st.checkbox("Enter gamma manually", value=quiz_gamma is None)
    if override:
        gamma = st.number_input("Gamma", min_value=0.1, max_value=50.0,
                                value=min(50.0, max(0.1, float(quiz_gamma or 3.0))), step=0.1)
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
    if gamma <= 0:
        st.info("Quiz gamma is 0 (risk-neutral); enter a manual gamma above 0 to continue.")
        shared["gamma"] = None
        return shared

    out = optimal_coverage(markup_pct / 100, gamma, loss, wealth)
    verdict = coverage_verdict(out["fraction_insured"])
    kind, label = VERDICT_STYLE[verdict]
    getattr(st, kind)(f"**Verdict: {label}**")

    m1, m2, m3 = st.columns(3)
    m1.metric("Fraction insured", f"{out['fraction_insured'] * 100:.1f}%")
    m2.metric("Dollar coverage", f"${out['dollar_coverage']:,.0f}")
    m3.metric("Min gamma for any coverage", f"{out['min_gamma_for_coverage']:.2f}")
    st.caption(
        f"Unclamped formula value: {out['raw_fraction'] * 100:.1f}%. Any positive "
        f"coverage is recommended only if your gamma exceeds "
        f"{out['min_gamma_for_coverage']:.2f}."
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
        st.info("Complete step 2 (with a gamma above 0) to see the chart.")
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
        g = col.number_input(f"{name}: gamma", min_value=0.1, max_value=50.0,
                             value=default, step=0.1, key=key)
        out = optimal_coverage(shared["markup_pct"] / 100, g, shared["loss"],
                               shared["wealth"])
        kind, label = VERDICT_STYLE[coverage_verdict(out["fraction_insured"])]
        getattr(col, kind)(f"**{label}**")
        col.metric("Fraction insured", f"{out['fraction_insured'] * 100:.1f}%")
        col.metric("Dollar coverage", f"${out['dollar_coverage']:,.0f}")
        col.metric("Min gamma for any coverage", f"{out['min_gamma_for_coverage']:.2f}")
        people[f"{name} ({g:.1f})"] = g
    st.altair_chart(
        coverage_chart(people, shared["loss"], shared["wealth"], shared["markup_pct"]),
        use_container_width=True,
    )


def main():
    """Configure the page and render all steps."""
    st.set_page_config(page_title="Risk Aversion & Insurance", page_icon="🛡️")
    st.title("Risk Aversion & Insurance Calculator")
    render_quiz()
    st.divider()
    shared = render_calculator()
    render_sensitivity(shared)
    st.divider()
    render_comparison(shared)


main()
