import pytest

from insurance import optimal_coverage


def test_optimal_coverage_base_case():
    """30% markup, gamma 3, $1.2M loss, $2M wealth."""
    r = optimal_coverage(markup=0.30, gamma=3, loss=1_200_000, wealth=2_000_000)
    assert r["fraction_insured"] == pytest.approx(0.8333, abs=1e-4)
    assert r["dollar_coverage"] == pytest.approx(1_000_000)


def test_optimal_coverage_higher_markup():
    """60% markup lowers coverage."""
    r = optimal_coverage(markup=0.60, gamma=3, loss=1_200_000, wealth=2_000_000)
    assert r["fraction_insured"] == pytest.approx(0.6667, abs=1e-4)
    assert r["dollar_coverage"] == pytest.approx(800_000)


def test_optimal_coverage_clamped_to_zero():
    """Small loss relative to wealth: raw fraction is negative, clamped to 0."""
    r = optimal_coverage(markup=0.30, gamma=3, loss=1_000, wealth=500_000)
    assert r["raw_fraction"] == pytest.approx(-49)
    assert r["fraction_insured"] == 0
    assert r["dollar_coverage"] == 0
    assert r["min_gamma_for_coverage"] == pytest.approx(150)


def test_optimal_coverage_clamped_to_one():
    """Zero markup (fair price) gives full insurance; raw fraction is exactly 1."""
    r = optimal_coverage(markup=0.0, gamma=3, loss=100, wealth=1_000)
    assert r["fraction_insured"] == 1
    assert r["dollar_coverage"] == pytest.approx(100)


def test_optimal_coverage_rejects_nonpositive_inputs():
    """Negative gamma and non-positive loss or wealth raise (gamma = 0 is allowed)."""
    with pytest.raises(ValueError):
        optimal_coverage(0.30, -1, 1_000, 10_000)
    with pytest.raises(ValueError):
        optimal_coverage(0.30, 3, 0, 10_000)
    with pytest.raises(ValueError):
        optimal_coverage(0.30, 3, 1_000, -1)


from insurance import INSURANCE_DEFAULT_MARKUPS, coverage_verdict


def test_coverage_verdict_bands():
    """0 -> don't insure; below 0.75 -> partial; 0.75 and up -> heavily."""
    assert coverage_verdict(0) == "don't insure"
    assert coverage_verdict(0.3) == "partially insure"
    assert coverage_verdict(0.7499) == "partially insure"
    assert coverage_verdict(0.75) == "insure heavily"
    assert coverage_verdict(1) == "insure heavily"


def test_default_markups_are_decimals():
    """Markups are stored as decimals (1.17 = 117%), custom is None."""
    assert INSURANCE_DEFAULT_MARKUPS["Travel insurance"] == 1.17
    assert INSURANCE_DEFAULT_MARKUPS["Term life insurance"] == 0.30
    assert INSURANCE_DEFAULT_MARKUPS["Other / custom"] is None


from insurance import coverage_curve


def test_coverage_curve_matches_optimal_coverage_and_is_nonincreasing():
    """Curve points equal optimal_coverage's fractions; coverage falls as markup rises."""
    markups = [0.0, 0.3, 0.6, 5.0]
    curve = coverage_curve(3, 1_200_000, 2_000_000, markups)
    assert curve[0] == 1
    assert curve[1] == pytest.approx(0.8333, abs=1e-4)
    assert curve[2] == pytest.approx(0.6667, abs=1e-4)
    assert curve[3] == 0
    assert curve == sorted(curve, reverse=True)


def test_optimal_coverage_rejects_percent_slip_and_negative_markup():
    """markup=30 (meant 0.30) and negative markups are rejected, not silently clamped."""
    with pytest.raises(ValueError, match="percent"):
        optimal_coverage(30, 3, 1_000, 10_000)
    with pytest.raises(ValueError):
        optimal_coverage(-0.1, 3, 1_000, 10_000)


def test_optimal_coverage_rejects_loss_at_or_above_wealth():
    """Loss >= wealth makes the formula meaningless, so it raises."""
    with pytest.raises(ValueError, match="smaller than total wealth"):
        optimal_coverage(0.30, 3, 2_000, 1_000)
    with pytest.raises(ValueError):
        optimal_coverage(0.30, 3, 1_000, 1_000)


def test_optimal_coverage_gamma_zero_positive_markup():
    """Risk-neutral (gamma 0) with a markup: no coverage, raw None, explanatory note."""
    r = optimal_coverage(markup=0.30, gamma=0, loss=1_200_000, wealth=2_000_000)
    assert r["fraction_insured"] == 0
    assert r["dollar_coverage"] == 0
    assert r["raw_fraction"] is None
    assert r["min_gamma_for_coverage"] == pytest.approx(0.5)
    assert "risk-neutral" in r["note"] and "should not pay a markup" in r["note"]


def test_optimal_coverage_gamma_zero_fair_premium():
    """Gamma 0 at a fair premium returns the gamma -> 0 limit (full coverage) with a note."""
    r = optimal_coverage(markup=0.0, gamma=0, loss=100, wealth=1_000)
    assert r["fraction_insured"] == 1
    assert r["dollar_coverage"] == pytest.approx(100)
    assert r["raw_fraction"] is None
    assert "indifferent" in r["note"]


def test_optimal_coverage_positive_gamma_has_no_note_and_coverage_curve_gamma_zero():
    """Positive gamma gives note None; the curve at gamma 0 is full at 0% markup, then 0."""
    assert optimal_coverage(0.30, 3, 1_200_000, 2_000_000)["note"] is None
    assert coverage_curve(0, 100, 1_000, [0.0, 0.1, 1.0]) == [1.0, 0.0, 0.0]
