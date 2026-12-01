import math

import pytest

from risk_aversion import crra_utility, gamble_advantage, gamma_from_gamble

LECTURE_TABLE = [
    (0.33, -0.33, 0),
    (0.41, -0.29, 1),
    (0.50, -0.25, 2),
    (0.58, -0.21, 3),
    (0.65, -0.17, 4),
    (0.71, -0.15, 5),
    (0.75, -0.12, 6),
    (0.79, -0.11, 7),
    (0.81, -0.09, 8),
]


def test_gamma_from_gamble_zero_row_exact():
    """The gamma = 0 row (fair 50/50 gamble) is exact: no rounding interval needed."""
    assert gamma_from_gamble(0.33, -0.33) == 0


# The lecture table rounds gain and loss to the nearest 1 percentage point, so each
# row's true (gain, loss) lies within +/-0.005 of the printed values. Implied gamma
# is very sensitive to that rounding at high gamma, so a fixed tolerance is the wrong
# check. Instead, verify the table's gamma is consistent with the rounding: it must
# lie between the gammas implied by the two extreme roundings of the row.
@pytest.mark.parametrize(
    "gain, loss, table_gamma", [row for row in LECTURE_TABLE if row[2] >= 1]
)
def test_gamma_from_gamble_consistent_with_lecture_rounding(gain, loss, table_gamma):
    """table_gamma lies within the gamma interval implied by +/-0.005 rounding."""
    eps = 1e-9
    a = gamma_from_gamble(gain + 0.005, loss - 0.005)
    b = gamma_from_gamble(gain - 0.005, loss + 0.005)
    low, high = min(a, b), max(a, b)
    assert low - eps <= table_gamma <= high + eps


def test_gamma_from_gamble_rejects_bad_loss():
    """loss must be negative and above -1."""
    with pytest.raises(ValueError):
        gamma_from_gamble(0.5, 0.1)
    with pytest.raises(ValueError):
        gamma_from_gamble(0.5, -1.0)


def test_gamma_from_gamble_no_root():
    """An unfavorable gamble (negative h at gamma 0) has no root in [0, 50]."""
    with pytest.raises(ValueError):
        gamma_from_gamble(0.1, -0.5)


def test_crra_utility_log_case():
    """At g = 1, utility is the natural log."""
    assert crra_utility(2.0, 1) == pytest.approx(math.log(2.0))


def test_crra_utility_power_case():
    """At g = 3, U(2) = 2**-2 / -2 = -0.125."""
    assert crra_utility(2.0, 3) == pytest.approx(-0.125)


def test_gamble_advantage_zero_at_root():
    """h is ~0 at the gamma returned by gamma_from_gamble."""
    g = gamma_from_gamble(0.58, -0.21)
    assert gamble_advantage(g, 0.58, -0.21) == pytest.approx(0, abs=1e-8)


def test_gamble_advantage_log_case_not_spurious_root():
    """At g = 1, h = 0.5*ln(1+gain) + 0.5*ln(1+loss), nonzero for the (0.41, -0.29) row."""
    h = gamble_advantage(1, 0.41, -0.29)
    assert h == pytest.approx(0.5 * math.log(1.41) + 0.5 * math.log(0.71))
    assert h != 0


from risk_aversion import GAMBLE_GAMMAS, QUIZ_GAMBLES, estimate_gamma, gamble_gammas


def test_gamble_gammas_increasing_and_matches_gambles():
    """One gamma per gamble, strictly increasing from ~0 to ~8."""
    gammas = gamble_gammas()
    assert len(gammas) == len(QUIZ_GAMBLES)
    assert gammas == sorted(gammas)
    assert gammas[0] == pytest.approx(0, abs=0.01)
    assert gammas[-1] == pytest.approx(8, abs=0.3)
    assert gammas == GAMBLE_GAMMAS


def test_estimate_gamma_interior():
    """Reject 3, accept from 4th gamble on: gamma between rows 2 and 3."""
    r = estimate_gamma([False] * 3 + [True] * 6)
    assert r["gamma_low"] == pytest.approx(GAMBLE_GAMMAS[2])
    assert r["gamma_high"] == pytest.approx(GAMBLE_GAMMAS[3])
    assert r["gamma_mid"] == pytest.approx((GAMBLE_GAMMAS[2] + GAMBLE_GAMMAS[3]) / 2)
    assert r["consistent"] is True
    assert r["case"] == "interior"


def test_estimate_gamma_accepts_all():
    """Accepting everything means gamma <= the first row's value."""
    r = estimate_gamma([True] * 9)
    assert r["gamma_low"] == 0
    assert r["gamma_high"] == pytest.approx(GAMBLE_GAMMAS[0])
    assert r["gamma_mid"] == pytest.approx(GAMBLE_GAMMAS[0] / 2)
    assert r["consistent"] is True
    assert r["case"] == "accepts_all"


def test_estimate_gamma_rejects_all():
    """Rejecting everything means gamma > last row's value, open-ended."""
    r = estimate_gamma([False] * 9)
    assert r["gamma_low"] == pytest.approx(GAMBLE_GAMMAS[-1])
    assert r["gamma_high"] is None
    assert r["gamma_mid"] == pytest.approx(GAMBLE_GAMMAS[-1])
    assert r["consistent"] is True
    assert r["case"] == "rejects_all"


def test_estimate_gamma_inconsistent_uses_first_accept():
    """A rejection after the first acceptance is flagged; first accept is used."""
    answers = [False, False, True, False, True, True, True, True, True]
    r = estimate_gamma(answers)
    assert r["consistent"] is False
    assert r["gamma_low"] == pytest.approx(GAMBLE_GAMMAS[1])
    assert r["gamma_high"] == pytest.approx(GAMBLE_GAMMAS[2])
    assert r["case"] == "interior"


def test_estimate_gamma_accepts_first_but_inconsistent():
    """Accepting row 0 then rejecting later is flagged and not 'accepts_all'."""
    r = estimate_gamma([True, False] + [True] * 7)
    assert r["consistent"] is False
    assert r["gamma_high"] == pytest.approx(GAMBLE_GAMMAS[0])
    assert r["case"] == "interior"


def test_estimate_gamma_wrong_length():
    """Answer list must have one entry per quiz gamble."""
    with pytest.raises(ValueError):
        estimate_gamma([True] * 8)


from risk_aversion import interpret_gamma


@pytest.mark.parametrize("gamma", [0.5, 2, 4, 7])
def test_interpret_gamma_returns_distinct_sentences_per_band(gamma):
    """Each band returns a non-empty one-sentence string."""
    text = interpret_gamma(gamma)
    assert isinstance(text, str) and text.endswith(".")


def test_interpret_gamma_bands_differ():
    """The four bands produce four different messages."""
    assert len({interpret_gamma(g) for g in (0.5, 2, 4, 7)}) == 4


def test_crra_utility_rejects_invalid_inputs():
    """Non-positive income or negative gamma raise instead of returning nan/complex."""
    with pytest.raises(ValueError):
        crra_utility(0, 2)
    with pytest.raises(ValueError):
        crra_utility(-1, 2)
    with pytest.raises(ValueError):
        crra_utility(1, -0.5)


def test_gamma_from_gamble_rejects_percent_slips():
    """Passing 33/-33 instead of 0.33/-0.33 raises a clear error."""
    with pytest.raises(ValueError, match="percent"):
        gamma_from_gamble(33, -33)
    with pytest.raises(ValueError):
        gamma_from_gamble(0, -0.1)


from risk_aversion import (
    LOSS_LADDER_TARGET_GAMMAS,
    LOSS_QUIZ_LADDER,
    LOSS_QUIZ_P,
    LOSS_QUIZ_Y,
    gamma_from_loss_choice,
    loss_choice_advantage,
    loss_for_gamma,
    loss_ladder,
)


@pytest.mark.parametrize("g, expected_x", [(0, 0.25), (1, 0.293), (3, 0.368)])
def test_loss_for_gamma_checkpoints(g, expected_x):
    """Checkpoints from the spec: x ~ 25% at gamma 0, 29.3% at 1, 36.8% at 3."""
    assert loss_for_gamma(g, 0.5, 0.5) == pytest.approx(expected_x, abs=0.01)


def test_loss_for_gamma_log_branch_matches_formula():
    """At gamma = 1 (log utility), 1 - x = (1 - y)**p."""
    assert loss_for_gamma(1, 0.5, 0.5) == pytest.approx(1 - 0.5 ** 0.5)


def test_loss_for_gamma_rises_with_gamma_and_validates():
    """x rises with gamma; negative gamma and percent-style inputs raise."""
    xs = [loss_for_gamma(g, 0.5, 0.5) for g in range(9)]
    assert xs == sorted(xs) and len(set(xs)) == 9
    with pytest.raises(ValueError):
        loss_for_gamma(-0.5, 0.5, 0.5)
    with pytest.raises(ValueError):
        loss_for_gamma(2, 0.5, 50)


@pytest.mark.parametrize("g", [0, 0.5, 1, 2, 3, 5, 8])
def test_gamma_from_loss_choice_round_trip(g):
    """Solver recovers gamma from the exact (unrounded) certain loss."""
    x = loss_for_gamma(g, 0.5, 0.5)
    assert gamma_from_loss_choice(0.5, 0.5, x) == pytest.approx(g, abs=1e-6)


def test_gamma_from_loss_choice_round_trip_other_gamble():
    """Round trip also works for a different p and y (p=0.25, y=0.8)."""
    x = loss_for_gamma(4, 0.25, 0.8)
    assert gamma_from_loss_choice(0.25, 0.8, x) == pytest.approx(4, abs=1e-6)


def test_loss_choice_advantage_zero_at_root_and_signed():
    """h is ~0 at the solved gamma; certain loss preferred above it, gamble below."""
    x = 0.37
    g = gamma_from_loss_choice(0.5, 0.5, x)
    assert loss_choice_advantage(g, 0.5, 0.5, x) == pytest.approx(0, abs=1e-8)
    assert loss_choice_advantage(g + 1, 0.5, 0.5, x) > 0
    assert loss_choice_advantage(g - 1, 0.5, 0.5, x) < 0


@pytest.mark.parametrize(
    "p, y, x",
    [
        (0, 0.5, 0.3), (1, 0.5, 0.3), (50, 0.5, 0.3),   # p not in (0, 1)
        (0.5, 50, 0.3), (0.5, 0, 0.3), (0.5, 1, 0.3),   # y percent / out of range
        (0.5, 0.5, 30), (0.5, 0.5, 0), (0.5, 0.5, -0.1),  # x percent / non-positive
        (0.5, 0.5, 0.5), (0.5, 0.5, 0.6),               # x must be less than y
    ],
)
def test_gamma_from_loss_choice_rejects_invalid_inputs(p, y, x):
    """Out-of-range inputs raise ValueError."""
    with pytest.raises(ValueError):
        gamma_from_loss_choice(p, y, x)


def test_gamma_from_loss_choice_percent_message_and_no_negative_gamma():
    """Percent slips mention percents; x below p*y raises instead of returning gamma < 0."""
    with pytest.raises(ValueError, match="percent"):
        gamma_from_loss_choice(0.5, 0.5, 30)
    with pytest.raises(ValueError, match="no gamma >= 0"):
        gamma_from_loss_choice(0.5, 0.5, 0.20)
    with pytest.raises(ValueError, match="too close to y"):
        gamma_from_loss_choice(0.5, 0.5, 0.4999999)


def test_loss_ladder_shape_rounding_and_monotone():
    """Ladder has one rung per gamma 0-8, x on a 0.5% grid, rising with gamma."""
    ladder = loss_ladder()
    assert ladder == LOSS_QUIZ_LADDER
    assert [g for _, g in ladder] == LOSS_LADDER_TARGET_GAMMAS
    xs = [x for x, _ in ladder]
    assert xs == sorted(xs) and len(set(xs)) == len(xs)
    for x in xs:
        assert x / 0.005 == pytest.approx(round(x / 0.005), abs=1e-6)
    assert xs[0] == pytest.approx(0.25)
    assert xs[1] == pytest.approx(0.295)


def test_loss_ladder_gamma_zero_row_exact():
    """The gamma = 0 rung (x = p*y) is exact: no rounding interval needed."""
    x, g = LOSS_QUIZ_LADDER[0]
    assert g == 0
    assert gamma_from_loss_choice(LOSS_QUIZ_P, LOSS_QUIZ_Y, x) == 0


# Ladder x values are rounded to the nearest 0.5 percentage point, so the exact x for
# each target gamma lies within +/-0.0025 of the printed value, and implied gamma is
# sensitive to that rounding at high gamma. Check consistency with the rounding: the
# target gamma must lie between the gammas implied by the two extreme roundings.
@pytest.mark.parametrize("x, target_gamma", [r for r in LOSS_QUIZ_LADDER if r[1] >= 1])
def test_loss_ladder_consistent_with_rounding(x, target_gamma):
    """target_gamma lies within the gamma interval implied by x +/- 0.0025."""
    eps = 1e-9
    a = gamma_from_loss_choice(LOSS_QUIZ_P, LOSS_QUIZ_Y, x - 0.0025)
    b = gamma_from_loss_choice(LOSS_QUIZ_P, LOSS_QUIZ_Y, x + 0.0025)
    assert min(a, b) - eps <= target_gamma <= max(a, b) + eps
