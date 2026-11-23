from streamlit.testing.v1 import AppTest


def fresh_app():
    """Load app.py in Streamlit's headless test runner."""
    at = AppTest.from_file("app.py", default_timeout=30)
    at.run()
    return at


def answer_quiz(at, answers):
    """Select Yes/No for each of the 9 quiz radios and submit the form."""
    for radio, yes in zip(at.radio, answers):
        radio.set_value("Yes" if yes else "No")
    at.button[0].click()
    at.run()


def test_main_renders_all_steps_without_error():
    """main/render_quiz/render_calculator run cleanly with no quiz answers."""
    at = fresh_app()
    assert not at.exception
    assert len(at.radio) == 9
    assert [h.value for h in at.header] == [
        "Step 1: How risk averse are you?",
        "Step 2: Should you buy the insurance?",
        "Step 3: Compare two people",
    ]


def test_render_quiz_stores_gamma_in_session_state():
    """Answering the quiz saves the result and shows the range and interpretation."""
    at = fresh_app()
    answer_quiz(at, [False] * 3 + [True] * 6)
    assert not at.exception
    assert at.session_state["quiz_result"]["case"] == "interior"
    assert "Estimated gamma" in at.success[0].value


def test_render_quiz_requires_all_answers():
    """Submitting with unanswered questions shows an error and stores nothing."""
    at = fresh_app()
    at.button[0].click()
    at.run()
    assert at.error[0].value == "Please answer every question."
    assert "quiz_result" not in at.session_state


def test_render_calculator_uses_quiz_gamma_and_verdict():
    """Quiz gamma carries over; term life (30%) with gamma ~2.5 gives a verdict."""
    at = fresh_app()
    answer_quiz(at, [False] * 3 + [True] * 6)
    at.selectbox(key="insurance_type").set_value("Term life insurance")
    at.run()
    assert at.session_state["markup_pct"] == 30
    assert not at.exception
    banners = list(at.success) + list(at.warning) + list(at.error)
    assert any("Verdict" in b.value for b in banners)


def test_apply_default_markup_prefills_slider():
    """Slider is pre-filled on load, follows the dropdown, and custom keeps the value."""
    at = fresh_app()
    assert at.session_state["markup_pct"] == 117  # first option pre-filled on load
    at.selectbox(key="insurance_type").set_value("Phone / gadget insurance")
    at.run()
    assert at.session_state["markup_pct"] == 178
    at.selectbox(key="insurance_type").set_value("Other / custom")
    at.run()
    assert at.session_state["markup_pct"] == 178


def test_sensitivity_chart_and_comparison_render():
    """After the quiz, the sensitivity chart and both comparison columns render."""
    at = fresh_app()
    answer_quiz(at, [False] * 3 + [True] * 6)
    assert not at.exception
    assert len(at.get("arrow_vega_lite_chart")) == 2  # sensitivity + comparison
    assert len(at.metric) == 3 + 6  # step 2 plus two comparison columns


def test_comparison_low_vs_high_gamma_differ():
    """Low-gamma person gets less coverage than the high-gamma person."""
    at = fresh_app()
    at.selectbox(key="insurance_type").set_value("Term life insurance")
    at.run()
    metrics = [m.value for m in at.metric]
    low, high = float(metrics[-6].rstrip("%")), float(metrics[-3].rstrip("%"))
    assert low < high
    assert not at.exception


def test_curve_frame_and_coverage_chart_data():
    """curve_frame gives 101 markup points per person; chart adds a markup rule."""
    import pyarrow as pa
    at = fresh_app()
    answer_quiz(at, [False] * 3 + [True] * 6)
    proto = at.get("arrow_vega_lite_chart")[1].proto
    tables = [pa.ipc.open_stream(d.data.data).read_all() for d in proto.datasets]
    curves = next(t for t in tables if "Person" in t.column_names).to_pydict()
    assert len(curves["Markup"]) == 202
    assert set(curves["Person"]) == {"Low risk aversion (1.0)", "High risk aversion (5.0)"}
    assert set(curves["Markup"]) == set(range(101))
    assert len(tables) == 2  # curves + current-markup rule


def test_render_calculator_loss_above_wealth_shows_error_not_crash():
    """Loss larger than total wealth shows an error and hides the later steps' results."""
    at = fresh_app()
    at.number_input[0].set_value(3_000_000.0)  # loss > $2M total wealth
    at.run()
    assert not at.exception
    assert any("smaller than your total wealth" in e.value for e in at.error)
    assert len(at.metric) == 0
