import pyarrow as pa
import pytest
from streamlit.testing.v1 import AppTest

from quiz_engine import SECTION_GAIN_LOSS
from tests.test_quiz_engine import crra_choice


def fresh_app():
    """Load app.py in Streamlit's headless test runner at the welcome screen."""
    at = AppTest.from_file("app.py", default_timeout=30)
    at.run()
    return at


def calculator_app(gamma=3.0, source="quiz"):
    """Load app.py directly on the calculator page with a gamma already carried over."""
    at = AppTest.from_file("app.py", default_timeout=30)
    at.session_state["stage"] = "calculator"
    at.session_state["gamma"] = gamma
    at.session_state["gamma_source"] = source
    at.run()
    return at


def click(at, label):
    """Click the first button with this label and rerun."""
    next(b for b in at.button if b.label == label).click()
    at.run()


def run_through_quiz(at, chooser):
    """Start the quiz from the welcome screen and answer until results appear.

    chooser(question) returns "A" or "B" for the question on screen.
    """
    click(at, "Start")
    guard = 0
    while at.session_state["stage"] == "question":
        choice = chooser(at.session_state["quiz"].next_question())
        click(at, f"Choose Option {choice}")
        guard += 1
        assert guard <= 8
    assert not at.exception


def metric_labels(at):
    """Return the labels of all st.metric elements."""
    return [m.label for m in at.metric]


# --- (a) welcome screen starts the quiz -----------------------------------

def test_welcome_screen_contents_and_start():
    """Welcome shows the title, an income input defaulting to $60,000, and Start begins the quiz."""
    at = fresh_app()
    assert at.title[0].value == "Risk Personality Quiz"
    assert at.session_state["stage"] == "welcome"
    assert at.number_input[0].value == 60_000 and at.number_input[0].min == 1
    click(at, "Start")
    assert not at.exception
    assert at.session_state["stage"] == "question"
    assert at.session_state["income"] == 60_000
    assert at.session_state["quiz"].next_question()["round"] == 1


def test_question_screen_cards_progress_and_dollars():
    """Question screen: progress caption, scenario with dollars, A/B cards, Start over."""
    at = fresh_app()
    at.number_input[0].set_value(80_000)
    click(at, "Start")
    assert at.caption[0].value == "Section 1 of 2 · Question 1 (up to 4 per section)"
    text = " ".join(m.value for m in at.markdown)
    assert "Your income is $80,000 per year" in text
    assert "Option A" in text and "Option B" in text
    assert "up $52,000 a year" in text  # middle row: +65% of $80,000
    assert [b.label for b in at.button] == ["Choose Option A", "Choose Option B", "Start over"]


def test_skip_quiz_goes_to_manual_gamma_calculator():
    """Skipping the quiz opens the calculator with the manual gamma box ticked."""
    at = fresh_app()
    click(at, "Skip the quiz and enter gamma manually")
    assert at.session_state["stage"] == "calculator"
    assert at.session_state["gamma"] is None
    assert any(n.label == "Gamma" for n in at.number_input)
    assert not at.exception


# --- (b) always-A respondent: boundary results, no single headline gamma ----

def test_always_a_reaches_boundary_screen_without_headline_gamma():
    """Always choosing A: opposite-direction boundary screen, three buttons, no metric."""
    at = fresh_app()
    run_through_quiz(at, lambda q: "A")
    assert at.session_state["stage"] == "results"
    assert metric_labels(at) == []
    assert any("opposite directions" in w.value for w in at.warning)
    labels = [b.label for b in at.button]
    assert labels == ["Retake the quiz", "Enter gamma manually",
                      "Continue with the selected estimate"]
    assert at.button[2].disabled  # nothing picked yet


def test_boundary_screen_pick_section_continues_with_its_estimate():
    """Picking a section estimate carries that section's midpoint into the calculator."""
    at = fresh_app()
    run_through_quiz(at, lambda q: "A")
    results = at.session_state["quiz"].results()
    at.radio(key="picked_section").set_value("certain_loss")
    at.run()
    click(at, "Continue with the selected estimate")
    assert at.session_state["stage"] == "calculator"
    assert at.session_state["gamma"] == pytest.approx(results["certain_loss"]["gamma_mid"])
    assert at.session_state["gamma_source"] == "section"
    assert not at.exception


def test_boundary_screen_manual_and_retake_buttons():
    """Enter gamma manually opens the calculator with no gamma; retake resets to welcome."""
    at = fresh_app()
    run_through_quiz(at, lambda q: "A")
    click(at, "Enter gamma manually")
    assert at.session_state["stage"] == "calculator" and at.session_state["gamma"] is None
    at = fresh_app()
    run_through_quiz(at, lambda q: "B")
    click(at, "Retake the quiz")
    assert at.session_state["stage"] == "welcome"


# --- (c) moderate respondent: normal results -------------------------------

def test_gamma_three_respondent_gets_normal_results_moderately_risk_averse():
    """True gamma 3: headline metric, range, moderate label, both sections, Continue button."""
    at = fresh_app()
    run_through_quiz(at, lambda q: crra_choice(q, 3))
    assert at.session_state["stage"] == "results"
    assert metric_labels(at) == ["Estimated risk aversion (gamma)"]
    assert float(at.metric[0].value) == pytest.approx(3.1, abs=0.1)
    assert "moderately risk-averse" in at.success[0].value
    assert any(c.value.startswith("Likely range:") for c in at.caption)
    assert not any("prospect theory" in i.value for i in at.info)
    assert "Continue to the insurance calculator" in [b.label for b in at.button]


def test_framing_gap_without_boundary_shows_prospect_theory_note():
    """Sections that disagree without a boundary show a headline plus a framing note."""
    def mixed(q):
        g = 1.5 if q["section"] == SECTION_GAIN_LOSS else 5.0
        return crra_choice(q, g)

    at = fresh_app()
    run_through_quiz(at, mixed)
    assert len(at.metric) == 1
    assert any("prospect theory" in i.value for i in at.info)


def test_high_gamma_respondent_shows_about_six_or_higher_not_a_decimal():
    """Near the top of the ladder the headline says 'about 6 or higher'."""
    at = fresh_app()
    run_through_quiz(at, lambda q: crra_choice(q, 8))
    assert at.metric[0].value == "about 6 or higher"
    assert "about 6 or higher" in at.success[0].value


# --- (d) Start over clears state -------------------------------------------

def test_start_over_clears_quiz_state_mid_quiz_and_on_results():
    """Start over removes all quiz keys and returns to the welcome screen."""
    at = fresh_app()
    click(at, "Start")
    click(at, "Choose Option A")
    assert "quiz" in at.session_state
    click(at, "Start over")
    for key in ("quiz", "income", "gamma", "gamma_source", "picked_section"):
        assert key not in at.session_state
    assert at.session_state["stage"] == "welcome"
    assert at.title[0].value == "Risk Personality Quiz"

    run_through_quiz(at, lambda q: crra_choice(q, 3))
    click(at, "Start over")
    assert "quiz" not in at.session_state and at.session_state["stage"] == "welcome"


# --- (e) gamma carries into the calculator ---------------------------------

def test_quiz_gamma_carries_into_calculator_and_can_be_overridden():
    """Continue sends the combined gamma to step 2; the manual checkbox overrides it."""
    at = fresh_app()
    run_through_quiz(at, lambda q: crra_choice(q, 3))
    combined = at.session_state["quiz"].results()["combined"]
    click(at, "Continue to the insurance calculator")
    assert at.session_state["stage"] == "calculator"
    assert at.session_state["gamma"] == pytest.approx(combined)
    assert any(c.value == f"Using your quiz gamma: {combined:.2f}" for c in at.caption)
    assert not at.exception and len(at.metric) >= 3
    at.checkbox[0].check()
    at.run()
    gamma_box = next(n for n in at.number_input if n.label == "Gamma")
    assert gamma_box.value == pytest.approx(combined)
    gamma_box.set_value(1.0)
    at.run()
    assert not at.exception


# --- calculator behavior (carried over from the previous version) ----------

def test_calculator_page_renders_all_steps_without_error():
    """Calculator page shows step 2, the sensitivity chart and step 3."""
    at = calculator_app()
    assert not at.exception
    assert [h.value for h in at.header] == [
        "Step 2: Should you buy the insurance?",
        "Step 3: Compare two people",
    ]
    assert len(at.get("arrow_vega_lite_chart")) == 2
    assert len(at.metric) == 3 + 6


def test_apply_default_markup_prefills_slider():
    """Slider is pre-filled on load, follows the dropdown, and custom keeps the value."""
    at = calculator_app()
    assert at.session_state["markup_pct"] == 117
    at.selectbox(key="insurance_type").set_value("Phone / gadget insurance")
    at.run()
    assert at.session_state["markup_pct"] == 178
    at.selectbox(key="insurance_type").set_value("Other / custom")
    at.run()
    assert at.session_state["markup_pct"] == 178


def test_calculator_verdict_for_term_life():
    """Term life (30% markup) with gamma 3 shows a verdict banner."""
    at = calculator_app(gamma=3.0)
    at.selectbox(key="insurance_type").set_value("Term life insurance")
    at.run()
    assert at.session_state["markup_pct"] == 30
    banners = list(at.success) + list(at.warning) + list(at.error)
    assert any("Verdict" in b.value for b in banners)


def test_comparison_low_vs_high_gamma_differ():
    """Low-gamma person gets less coverage than the high-gamma person."""
    at = calculator_app()
    at.selectbox(key="insurance_type").set_value("Term life insurance")
    at.run()
    metrics = [m.value for m in at.metric]
    assert float(metrics[-6].rstrip("%")) < float(metrics[-3].rstrip("%"))


def test_curve_frame_and_coverage_chart_data():
    """curve_frame gives 101 markup points per person; chart adds a markup rule."""
    at = calculator_app()
    proto = at.get("arrow_vega_lite_chart")[1].proto
    tables = [pa.ipc.open_stream(d.data.data).read_all() for d in proto.datasets]
    curves = next(t for t in tables if "Person" in t.column_names).to_pydict()
    assert len(curves["Markup"]) == 202
    assert set(curves["Person"]) == {"Low risk aversion (1.0)", "High risk aversion (5.0)"}
    assert set(curves["Markup"]) == set(range(101))
    assert len(tables) == 2  # curves + current-markup rule


def test_calculator_loss_above_wealth_shows_error_not_crash():
    """Loss larger than total wealth shows an error and no results."""
    at = calculator_app()
    at.number_input[0].set_value(3_000_000.0)  # loss > $2M total wealth
    at.run()
    assert not at.exception
    assert any("smaller than your total wealth" in e.value for e in at.error)
    assert len(at.metric) == 0


def test_gamma_zero_shows_risk_neutral_note_instead_of_error():
    """Quiz gamma 0 (risk-neutral): no coverage, a note, no exception."""
    at = calculator_app(gamma=0.0)
    assert not at.exception
    assert any("should not pay a markup" in i.value for i in at.info)
    assert at.metric[0].value == "0.0%" and at.metric[1].value == "$0"
    assert any("not defined at gamma = 0" in c.value for c in at.caption)


def test_manual_gamma_zero_in_calculator_and_comparison():
    """Typing gamma 0 manually works in step 2 and in a comparison column."""
    at = calculator_app(gamma=None, source="manual")
    next(n for n in at.number_input if n.label == "Gamma").set_value(0.0)
    at.run()
    assert not at.exception
    at.number_input(key="cmp_low").set_value(0.0)
    at.run()
    assert not at.exception
    assert sum("should not pay a markup" in i.value for i in at.info) == 2
