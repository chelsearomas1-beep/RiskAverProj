"""Risk-aversion quiz logic: estimating CRRA gamma from gamble choices."""

import math

GAMMA_MIN = 0.0
GAMMA_MAX = 50.0
_LOG_TOLERANCE = 1e-9  # treat |1 - g| below this as the log-utility case


def crra_utility(c, g):
    """Evaluate CRRA utility at consumption/income c for risk aversion g.

    Uses U(c) = c**(1-g) / (1-g) for g != 1 and U(c) = ln(c) for g = 1.

    Args:
        c: Income or consumption level (must be > 0).
        g: Coefficient of relative risk aversion (gamma), >= 0.

    Returns:
        The utility value as a float.

    Raises:
        ValueError: if c is not positive or g is negative.
    """
    if c <= 0 or g < 0:
        raise ValueError("c must be positive and g must be non-negative")
    if abs(1 - g) < _LOG_TOLERANCE:
        return math.log(c)
    return c ** (1 - g) / (1 - g)


def gamble_advantage(g, gain, loss):
    """Expected utility of the 50/50 gamble minus utility of a certain income of 1.

    h(g) = 0.5*U(1+gain) + 0.5*U(1+loss) - U(1). A positive value means the
    gamble is preferred; zero means indifference.

    Args:
        g: Coefficient of relative risk aversion (gamma).
        gain: Proportional gain in the good outcome, as a decimal (0.33 = +33%).
        loss: Proportional loss in the bad outcome, as a negative decimal (-0.21).

    Returns:
        h(g) as a float.
    """
    return (
        0.5 * crra_utility(1 + gain, g)
        + 0.5 * crra_utility(1 + loss, g)
        - crra_utility(1, g)
    )


def gamma_from_gamble(gain, loss, tol=1e-10):
    """Find the CRRA gamma that makes a person indifferent to a 50/50 gamble.

    The person is indifferent between a certain income of 1 and a 50/50 gamble
    between (1 + gain) and (1 + loss). Solved by bisection on [0, 50]; the
    g = 1 case uses the log formula (via crra_utility), avoiding the spurious
    root of the naive equation (1+gain)**(1-g) + (1+loss)**(1-g) = 2.

    Args:
        gain: Proportional gain, as a decimal (0.58 = +58%).
        loss: Proportional loss, as a negative decimal (-0.21 = -21%).
        tol: Bisection stopping width for gamma.

    Returns:
        The indifference gamma, a float in [0, 50].

    Raises:
        ValueError: if loss is not in (-1, 0), gain is not positive, or if no root exists in [0, 50]
            (e.g. the gamble is unfavorable even at gamma = 0, or the person
            would still accept it at gamma = 50).
    """
    if not -1 < loss < 0:
        raise ValueError(
            "loss must be a negative decimal greater than -1 (-0.21 means -21%); "
            "did you pass a percent?"
        )
    if gain <= 0:
        raise ValueError("gain must be a positive decimal (0.58 means +58%)")

    lo, hi = GAMMA_MIN, GAMMA_MAX
    h_lo = gamble_advantage(lo, gain, loss)
    h_hi = gamble_advantage(hi, gain, loss)
    if abs(h_lo) < 1e-12:
        return lo
    if h_lo < 0 or h_hi > 0:
        raise ValueError("no indifference gamma exists in [0, 50] for this gamble")

    while hi - lo > tol:
        mid = (lo + hi) / 2
        if gamble_advantage(mid, gain, loss) > 0:
            lo = mid  # gamble still preferred -> need more risk aversion
        else:
            hi = mid
    return (lo + hi) / 2


# (gain, loss) pairs from the lecture table, ordered least to most attractive.
# Row i is the gamble a person with gamma == GAMBLE_GAMMAS[i] is indifferent to,
# so accepting it implies gamma <= GAMBLE_GAMMAS[i]; rejecting implies gamma >
# GAMBLE_GAMMAS[i].
QUIZ_GAMBLES = [
    (0.33, -0.33),
    (0.41, -0.29),
    (0.50, -0.25),
    (0.58, -0.21),
    (0.65, -0.17),
    (0.71, -0.15),
    (0.75, -0.12),
    (0.79, -0.11),
    (0.81, -0.09),
]


def gamble_gammas():
    """Indifference gamma for each quiz gamble, in QUIZ_GAMBLES order.

    Returns:
        List of floats, increasing, one per (gain, loss) pair in QUIZ_GAMBLES.
    """
    return [gamma_from_gamble(gain, loss) for gain, loss in QUIZ_GAMBLES]


GAMBLE_GAMMAS = gamble_gammas()


def estimate_gamma(answers):
    """Estimate a gamma range from the user's quiz answers.

    Finds the first accepted gamble (index k). Gamma lies in
    (GAMBLE_GAMMAS[k-1], GAMBLE_GAMMAS[k]].

    Edge cases:
        - Accepts every gamble (k == 0): gamma <= GAMBLE_GAMMAS[0], so the range
          is [GAMMA_MIN, GAMBLE_GAMMAS[0]].
        - Rejects every gamble: gamma > GAMBLE_GAMMAS[-1] with no upper bound
          from the quiz. gamma_high and the case are reported as open-ended:
          gamma_high is None and gamma_mid is the lower bound (conservative).
        - Inconsistent answers (a rejection after the first acceptance): flagged
          via consistent=False; the first accepted gamble is still used.

    Args:
        answers: List of bools, one per gamble in QUIZ_GAMBLES; True means the
            user accepts the gamble.

    Returns:
        dict with:
            gamma_low: lower bound on gamma.
            gamma_high: upper bound on gamma (None if rejects all).
            gamma_mid: midpoint of the range (gamma_low if rejects all).
            consistent: False if the answers were not monotone.
            case: "interior", "accepts_all", or "rejects_all".

    Raises:
        ValueError: if len(answers) != len(QUIZ_GAMBLES).
    """
    if len(answers) != len(QUIZ_GAMBLES):
        raise ValueError(f"expected {len(QUIZ_GAMBLES)} answers, got {len(answers)}")

    first = next((i for i, accepted in enumerate(answers) if accepted), None)

    if first is None:
        low = GAMBLE_GAMMAS[-1]
        return {
            "gamma_low": low,
            "gamma_high": None,
            "gamma_mid": low,
            "consistent": True,
            "case": "rejects_all",
        }

    consistent = all(answers[first:])
    low = GAMMA_MIN if first == 0 else GAMBLE_GAMMAS[first - 1]
    high = GAMBLE_GAMMAS[first]
    if first == 0 and consistent:
        case = "accepts_all"
    else:
        case = "interior"
    return {
        "gamma_low": low,
        "gamma_high": high,
        "gamma_mid": (low + high) / 2,
        "consistent": consistent,
        "case": case,
    }


def interpret_gamma(gamma):
    """Describe a gamma value in one plain-English sentence.

    Args:
        gamma: Coefficient of relative risk aversion (>= 0).

    Returns:
        A one-sentence interpretation. Bands: < 1 low, 1 to < 3 moderate,
        3 to < 6 high, 6 and above very high risk aversion.
    """
    if gamma < 1:
        return ("You are close to risk-neutral: you care mostly about the average "
                "outcome and will take fair gambles with little worry.")
    if gamma < 3:
        return ("You are moderately risk averse: you dislike big swings in income "
                "but will accept a gamble if the upside is generous enough.")
    if gamma < 6:
        return ("You are quite risk averse: you need a large expected payoff "
                "before you will put a steady income at risk.")
    return ("You are very risk averse: even gambles with a big expected gain "
            "feel too risky when your whole income is on the line.")


# ---------------------------------------------------------------------------
# Loss-framed question: "Option A: a guaranteed permanent loss of x% of your
# income. Option B: a p chance of permanently losing y% of your income,
# otherwise no loss." All of p, y, x are decimals (0.25 = 25%).
# ---------------------------------------------------------------------------

LOSS_QUIZ_P = 0.5
LOSS_QUIZ_Y = 0.50
LOSS_LADDER_TARGET_GAMMAS = list(range(0, 9))
LOSS_ROUNDING_STEP = 0.005  # ladder x values are rounded to the nearest 0.5%


def loss_choice_advantage(g, p, y, x):
    """Utility of the certain loss minus expected utility of the risky loss.

    h(g) = U(1 - x) - [p*U(1 - y) + (1 - p)*U(1)]. Positive means the certain
    loss (Option A) is preferred; zero means indifference. Increasing in g.

    Args:
        g: Coefficient of relative risk aversion (gamma), >= 0.
        p: Probability of the risky loss, as a decimal in (0, 1).
        y: Size of the risky loss, as a decimal share of income in (0, 1).
        x: Size of the certain loss, as a decimal share of income in (0, 1).

    Returns:
        h(g) as a float.
    """
    return crra_utility(1 - x, g) - (
        p * crra_utility(1 - y, g) + (1 - p) * crra_utility(1, g)
    )


def gamma_from_loss_choice(p, y, x, tol=1e-10):
    """Find the CRRA gamma at which Option A (certain loss x) and Option B are equal.

    Solves U(1 - x) = p*U(1 - y) + (1 - p)*U(1) by bisection on [0, 50], using
    crra_utility (log at gamma == 1). Gamma is never allowed to be negative: if
    x <= p*y the certain loss is no worse than the expected loss even for a
    risk-neutral person, so no gamma >= 0 makes them indifferent.

    Args:
        p: Probability of the risky loss, decimal in (0, 1) (0.5 = 50%).
        y: Size of the risky loss, decimal in (0, 1) (0.50 = 50% of income).
        x: Size of the certain loss, decimal in (0, y) (0.30 = 30% of income).
        tol: Bisection stopping width for gamma.

    Returns:
        The indifference gamma, a float in [0, 50].

    Raises:
        ValueError: if p, y, or x is outside its range (all must be decimals,
            not percents), if x >= y, or if no gamma in [0, 50] gives
            indifference (x < p*y, or x so close to y that gamma exceeds 50).
    """
    if not 0 < p < 1:
        raise ValueError("p must be a decimal strictly between 0 and 1 (0.5 means 50%)")
    if not 0 < y < 1:
        raise ValueError("y must be a decimal strictly between 0 and 1 "
                         "(0.50 means 50%, not 50); did you pass a percent?")
    if not 0 < x < 1:
        raise ValueError("x must be a decimal strictly between 0 and 1 "
                         "(0.30 means 30%, not 30); did you pass a percent?")
    if x >= y:
        raise ValueError("x must be smaller than y: a certain loss at least as big as "
                         "the worst case makes the question meaningless")

    lo, hi = GAMMA_MIN, GAMMA_MAX
    h_lo = loss_choice_advantage(lo, p, y, x)
    h_hi = loss_choice_advantage(hi, p, y, x)
    if abs(h_lo) < 1e-12:
        return lo
    if h_lo > 0:
        raise ValueError("no gamma >= 0 gives indifference: x is below the expected "
                         "loss p*y, so even a risk-neutral person prefers the certain loss")
    if h_hi < 0:
        raise ValueError("no gamma in [0, 50] gives indifference: x is too close to y")

    while hi - lo > tol:
        mid = (lo + hi) / 2
        if loss_choice_advantage(mid, p, y, x) < 0:
            lo = mid  # still prefers the gamble -> needs more risk aversion
        else:
            hi = mid
    return (lo + hi) / 2


def loss_for_gamma(g, p, y):
    """Certain-loss share x at which a person with risk aversion g is indifferent.

    Closed form of the indifference condition: 1 - x is the certainty
    equivalent, (p*(1-y)**(1-g) + (1-p))**(1/(1-g)) for g != 1 and
    (1-y)**p for g = 1 (log utility).

    Args:
        g: Coefficient of relative risk aversion (gamma), >= 0.
        p: Probability of the risky loss, decimal in (0, 1).
        y: Size of the risky loss, decimal in (0, 1).

    Returns:
        The certain loss x as a decimal share of income.

    Raises:
        ValueError: if g < 0 or p or y is outside (0, 1) / (0, 1).
    """
    if g < 0:
        raise ValueError("gamma must be non-negative")
    if not (0 < p < 1 and 0 < y < 1):
        raise ValueError("p and y must be decimals strictly between 0 and 1")
    if abs(1 - g) < _LOG_TOLERANCE:
        certainty_equivalent = (1 - y) ** p
    else:
        certainty_equivalent = (p * (1 - y) ** (1 - g) + (1 - p)) ** (1 / (1 - g))
    return 1 - certainty_equivalent


def loss_ladder(p=LOSS_QUIZ_P, y=LOSS_QUIZ_Y, gammas=None, step=LOSS_ROUNDING_STEP):
    """Build the loss-framed quiz ladder: certain-loss values rounded to `step`.

    Args:
        p: Probability of the risky loss, decimal in (0, 1).
        y: Size of the risky loss, decimal in (0, 1).
        gammas: Target gammas, one per rung (default 0 through 8).
        step: Rounding step for x as a decimal (0.005 = nearest 0.5%).

    Returns:
        List of (x_rounded, target_gamma) pairs, x increasing with gamma.
    """
    if gammas is None:
        gammas = LOSS_LADDER_TARGET_GAMMAS
    return [(round(round(loss_for_gamma(g, p, y) / step) * step, 6), g) for g in gammas]


LOSS_QUIZ_LADDER = loss_ladder()
