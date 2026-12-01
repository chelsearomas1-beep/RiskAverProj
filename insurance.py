"""Insurance calculator logic. Takes a CRRA gamma and returns coverage recommendations."""


MAX_PLAUSIBLE_MARKUP = 10.0  # 1000%; above this the caller almost surely passed percent


def optimal_coverage(markup, gamma, loss, wealth):
    """Compute the optimal fraction of a loss to insure under CRRA utility.

    Uses: fraction_insured = 1 - (markup / gamma) / (loss / wealth), clamped to [0, 1].

    Args:
        markup: Proportional markup over the actuarially fair premium, as a
            decimal (0.30 means a 30% markup).
        gamma: Coefficient of relative risk aversion (>= 0). Gamma = 0 is a
            risk-neutral person; see Returns for how it is handled.
        loss: Dollar size of the potential loss (must be > 0).
        wealth: Total wealth in dollars, including the present value of future
            earnings (must be > 0).

    Returns:
        dict with:
            raw_fraction: unclamped fraction from the formula (can be negative);
                None when gamma == 0, where the formula divides by zero.
            fraction_insured: raw_fraction clamped to [0, 1].
            dollar_coverage: fraction_insured * loss, in dollars.
            min_gamma_for_coverage: markup / (loss / wealth), the smallest gamma
                at which any positive coverage is recommended.
            note: None, except when gamma == 0 (risk-neutral). Then a positive
                markup gives fraction_insured 0, dollar_coverage 0 and a note
                that a risk-neutral person should not pay a markup. A zero
                markup (fair premium) gives fraction_insured 1, the limit as
                gamma approaches 0, with a note that they are indifferent.

    Raises:
        ValueError: if gamma is negative; if loss or wealth is not positive; if markup is
            negative or above MAX_PLAUSIBLE_MARKUP (a likely percent-instead-of-
            decimal slip, e.g. 30 for 0.30); or if loss >= wealth (the formula
            assumes the loss leaves some wealth, otherwise CRRA utility is
            undefined).
    """
    if gamma < 0 or loss <= 0 or wealth <= 0:
        raise ValueError("gamma must be non-negative; loss and wealth must be positive")
    if not 0 <= markup <= MAX_PLAUSIBLE_MARKUP:
        raise ValueError(
            f"markup must be a decimal between 0 and {MAX_PLAUSIBLE_MARKUP:g} "
            "(0.30 means 30%); did you pass a percent?"
        )
    if loss >= wealth:
        raise ValueError("loss must be smaller than total wealth")

    loss_share = loss / wealth
    min_gamma = markup / loss_share
    if gamma == 0:
        if markup > 0:
            fraction, note = 0.0, ("A risk-neutral person (gamma = 0) should not pay a "
                                   "markup for insurance.")
        else:
            fraction, note = 1.0, ("A risk-neutral person is indifferent at a fair "
                                   "premium (no markup); full coverage costs nothing extra.")
        return {
            "raw_fraction": None,
            "fraction_insured": fraction,
            "dollar_coverage": fraction * loss,
            "min_gamma_for_coverage": min_gamma,
            "note": note,
        }

    raw_fraction = 1 - (markup / gamma) / loss_share
    fraction_insured = min(1.0, max(0.0, raw_fraction))
    return {
        "raw_fraction": raw_fraction,
        "fraction_insured": fraction_insured,
        "dollar_coverage": fraction_insured * loss,
        "min_gamma_for_coverage": min_gamma,
        "note": None,
    }


# Default proportional markups over the actuarially fair premium, as decimals.
# None means "custom": the user chooses the markup.
INSURANCE_DEFAULT_MARKUPS = {
    "Travel insurance": 1.17,
    "Phone / gadget insurance": 1.78,
    "TV extended warranty": 2.13,
    "Term life insurance": 0.30,
    "Other / custom": None,
}

HEAVY_INSURANCE_THRESHOLD = 0.75


def coverage_verdict(fraction_insured):
    """Classify a recommended insured fraction into a plain-English verdict.

    Args:
        fraction_insured: Recommended fraction of the loss to insure, as a
            decimal in [0, 1].

    Returns:
        "don't insure" if the fraction is 0, "insure heavily" if it is at least
        HEAVY_INSURANCE_THRESHOLD (0.75), otherwise "partially insure".
    """
    if fraction_insured <= 0:
        return "don't insure"
    if fraction_insured >= HEAVY_INSURANCE_THRESHOLD:
        return "insure heavily"
    return "partially insure"


def coverage_curve(gamma, loss, wealth, markups):
    """Recommended insured fraction at each markup, for a fixed gamma.

    Args:
        gamma: Coefficient of relative risk aversion (>= 0).
        loss: Dollar size of the potential loss (> 0).
        wealth: Total wealth in dollars (> 0).
        markups: Iterable of proportional markups, as decimals (0.30 = 30%).

    Returns:
        List of clamped fractions insured in [0, 1], one per markup, in order.
    """
    return [optimal_coverage(m, gamma, loss, wealth)["fraction_insured"] for m in markups]
