"""Adaptive risk-aversion quiz: pure Python, no Streamlit.

Two sections, each a binary search over a ladder of nine rows, one question at a
time. Ask the middle remaining row, narrow the range from the answer, stop when the
threshold is pinned down (at most 4 questions per section).

Option A is always the choice that "accepts" the row, in both sections.

SECTION 1: gain/loss gambles (the nine lecture rows, QUIZ_GAMBLES)
    Row i is a 50/50 gamble between (1 + gain) and (1 + loss) versus a certain 1;
    GAMBLE_GAMMAS[i] is the gamma at which a person is indifferent. Rows go from
    least to most attractive. A person ACCEPTS the gamble when it is attractive
    enough, so acceptance is monotone toward the LOW-gamma end:
        accepting row i  =>  gamma <= GAMBLE_GAMMAS[i]
        rejecting row i  =>  gamma >  GAMBLE_GAMMAS[i]
    Answers over the ladder look like  reject ... reject accept ... accept.
    The threshold is the FIRST accepted row k, so gamma is in
    (GAMBLE_GAMMAS[k-1], GAMBLE_GAMMAS[k]].
        - Accepts every gamble (k = 0): gamma <= first row (~0): risk-neutral or
          risk-seeking.
        - Rejects every gamble (k = 9): gamma > last row.

SECTION 2: certain-loss choices (LOSS_QUIZ_LADDER)
    Option A is a guaranteed permanent loss of x of income; Option B is a p chance
    of losing y, otherwise no loss. x rises along the ladder (25% = p*y first).
    LOSS_ROW_GAMMAS[j] is the gamma at which a person is indifferent at row j. A
    person ACCEPTS the guaranteed loss when it is small enough, so acceptance is
    monotone toward the HIGH-gamma end:
        accepting row j  =>  gamma >= LOSS_ROW_GAMMAS[j]
        rejecting row j  =>  gamma <  LOSS_ROW_GAMMAS[j]
    Answers as x rises look like  accept ... accept reject ... reject.
    The threshold is the LAST accepted row m, so gamma is in
    [LOSS_ROW_GAMMAS[m], LOSS_ROW_GAMMAS[m+1]).
        - Accepts every certain loss (m = 8): gamma >= last row.
        - Rejects even the first row (x = p*y = 25%): gamma ~ 0 (or below):
          risk-neutral or risk-seeking.

Both sections reduce to one search: find the first row where the answer "flips"
(first accept in section 1, first reject in section 2). If that index is `idx`,
the interval is [thr[idx - 1], thr[idx]] where thr is the section's ascending gamma
thresholds. Open-ended intervals are capped at 0 and at the top row's gamma and
flagged with at_boundary.

Percentages are decimals everywhere; option texts convert them for display only.
"""

import math

from risk_aversion import (
    GAMBLE_GAMMAS,
    GAMMA_MIN,
    LOSS_QUIZ_LADDER,
    LOSS_QUIZ_P,
    LOSS_QUIZ_Y,
    QUIZ_GAMBLES,
    gamma_from_loss_choice,
)

FRAMING_GAP_THRESHOLD = 2.0

SECTION_GAIN_LOSS = "gain_loss"
SECTION_CERTAIN_LOSS = "certain_loss"
SECTIONS = (SECTION_GAIN_LOSS, SECTION_CERTAIN_LOSS)

# Ascending gamma threshold per row of each ladder.
LOSS_ROW_GAMMAS = [gamma_from_loss_choice(LOSS_QUIZ_P, LOSS_QUIZ_Y, x)
                   for x, _ in LOSS_QUIZ_LADDER]

_ACCEPT_CHOICES = {"A": True, "B": False}


def max_questions_per_section(n_rows):
    """Most questions a binary search over n_rows rows can ask.

    Args:
        n_rows: Number of ladder rows (there are n_rows + 1 possible outcomes).

    Returns:
        The integer ceil(log2(n_rows + 1)).
    """
    return math.ceil(math.log2(n_rows + 1))


class _Search:
    """Binary search for the first row where the answer flips.

    Section 1 stops on accept (first accepted row); section 2 stops on reject
    (first rejected row). The index n means "never flipped".
    """

    def __init__(self, n_rows, flips_on_accept):
        """Set up a search over n_rows rows.

        Args:
            n_rows: Number of ladder rows.
            flips_on_accept: True if the first accepted row is the threshold
                (section 1), False if the first rejected row is (section 2).
        """
        self.n = n_rows
        self.flips_on_accept = flips_on_accept
        self.lo = 0
        self.hi = n_rows
        self.history = []  # (row_index, accepted)

    def is_done(self):
        """Return True once the threshold index is pinned down."""
        return self.lo >= self.hi

    def current_row(self):
        """Return the middle remaining row to ask about."""
        return (self.lo + self.hi) // 2

    def record(self, accepted):
        """Record the answer to current_row() and narrow the range.

        Args:
            accepted: True if the respondent accepted the current row.
        """
        row = self.current_row()
        self.history.append((row, accepted))
        if accepted == self.flips_on_accept:
            self.hi = row          # flip is at this row or earlier
        else:
            self.lo = row + 1      # flip is strictly later

    def index(self):
        """Return the pinned-down threshold index in [0, n]."""
        return self.lo


def _interval(idx, thresholds, low_note, high_note):
    """Convert a threshold index into a gamma interval with boundary flags.

    Args:
        idx: Threshold index in [0, len(thresholds)].
        thresholds: Ascending gamma threshold per row.
        low_note: Description used when idx == 0 (gamma about 0).
        high_note: Description used when idx == len(thresholds) (above top row).

    Returns:
        dict with gamma_low, gamma_high, gamma_mid, at_boundary, boundary
        ("low", "high" or None) and note.
    """
    n = len(thresholds)
    if idx == 0:
        low, high, boundary, note = GAMMA_MIN, thresholds[0], "low", low_note
    elif idx == n:
        low = high = thresholds[-1]
        boundary, note = "high", high_note
    else:
        low, high, boundary, note = thresholds[idx - 1], thresholds[idx], None, ""
    return {
        "gamma_low": low,
        "gamma_high": high,
        "gamma_mid": (low + high) / 2,
        "at_boundary": boundary is not None,
        "boundary": boundary,
        "note": note,
    }


def _pct(x):
    """Format a decimal share as a display percentage, e.g. 0.295 -> '29.5%'."""
    return f"{x * 100:.1f}".rstrip("0").rstrip(".") + "%"


class AdaptiveQuiz:
    """Two-section adaptive quiz. Ask with next_question(), reply with answer()."""

    def __init__(self):
        """Start a fresh quiz at section 1, round 1."""
        self._searches = {
            SECTION_GAIN_LOSS: _Search(len(QUIZ_GAMBLES), flips_on_accept=True),
            SECTION_CERTAIN_LOSS: _Search(len(LOSS_QUIZ_LADDER), flips_on_accept=False),
        }
        self._asked = 0
        self._estimated_total = (
            max_questions_per_section(len(QUIZ_GAMBLES))
            + max_questions_per_section(len(LOSS_QUIZ_LADDER))
        )

    def _current_section(self):
        """Return the section being asked now, or None if the quiz is done."""
        for name in SECTIONS:
            if not self._searches[name].is_done():
                return name
        return None

    def is_done(self):
        """Return True when both sections have pinned down their thresholds."""
        return self._current_section() is None

    def next_question(self):
        """Return the current question without advancing, or None when done.

        Returns:
            dict with: section, round (1-based across the whole quiz),
            round_in_section, estimated_total_rounds (an upper bound),
            row_index, prompt, option_a (the accepting choice), option_b, and
            numbers (decimals: gain/loss, or p/y/x).
        """
        section = self._current_section()
        if section is None:
            return None
        search = self._searches[section]
        row = search.current_row()
        question = {
            "section": section,
            "round": self._asked + 1,
            "round_in_section": len(search.history) + 1,
            "estimated_total_rounds": self._estimated_total,
            "row_index": row,
        }
        if section == SECTION_GAIN_LOSS:
            gain, loss = QUIZ_GAMBLES[row]
            question.update(
                prompt=("Your income is X per year for the rest of your life. A coin "
                        "flip could instead change it permanently."),
                option_a=(f"Take the flip: heads, your income rises {_pct(gain)} "
                          f"forever; tails, it falls {_pct(-loss)} forever."),
                option_b="Keep your income as it is.",
                numbers={"gain": gain, "loss": loss},
            )
        else:
            x, _ = LOSS_QUIZ_LADDER[row]
            p, y = LOSS_QUIZ_P, LOSS_QUIZ_Y
            question.update(
                prompt="Your income is X per year for the rest of your life.",
                option_a=f"A guaranteed permanent loss of {_pct(x)} of your income.",
                option_b=(f"A {_pct(p)} chance of permanently losing {_pct(y)} of "
                          "your income, otherwise no loss."),
                numbers={"p": p, "y": y, "x": x},
            )
        return question

    def answer(self, choice):
        """Answer the current question.

        Args:
            choice: "A" (accept: take the flip / take the guaranteed loss), "B",
                or a bool where True means accept. Case-insensitive for strings.

        Raises:
            RuntimeError: if the quiz is already done.
            ValueError: if choice is not "A", "B", True or False.
        """
        section = self._current_section()
        if section is None:
            raise RuntimeError("the quiz is already finished")
        if isinstance(choice, bool):
            accepted = choice
        elif isinstance(choice, str) and choice.upper() in _ACCEPT_CHOICES:
            accepted = _ACCEPT_CHOICES[choice.upper()]
        else:
            raise ValueError("choice must be 'A', 'B', True or False")
        self._searches[section].record(accepted)
        self._asked += 1

    def results(self):
        """Return the gamma estimates once the quiz is done.

        Returns:
            dict with: gain_loss and certain_loss (each gamma_low, gamma_high,
            gamma_mid, at_boundary, boundary, note, questions_asked), combined
            (average of the two mids), framing_gap (True if the mids differ by
            more than FRAMING_GAP_THRESHOLD) and questions_asked.

        Raises:
            RuntimeError: if the quiz is not finished.
        """
        if not self.is_done():
            raise RuntimeError("the quiz is not finished")
        s1 = self._searches[SECTION_GAIN_LOSS]
        s2 = self._searches[SECTION_CERTAIN_LOSS]
        gain_loss = _interval(
            s1.index(), GAMBLE_GAMMAS,
            "accepts every gamble: gamma at or below the first row (~0), "
            "risk-neutral or risk-seeking",
            "rejects every gamble: gamma above the last row",
        )
        certain_loss = _interval(
            s2.index(), LOSS_ROW_GAMMAS,
            "rejects even x = p*y: gamma about 0 or below, risk-neutral or "
            "risk-seeking",
            "accepts every certain loss: gamma at or above the last row",
        )
        gain_loss["questions_asked"] = len(s1.history)
        certain_loss["questions_asked"] = len(s2.history)
        mid1, mid2 = gain_loss["gamma_mid"], certain_loss["gamma_mid"]
        return {
            "gain_loss": gain_loss,
            "certain_loss": certain_loss,
            "combined": (mid1 + mid2) / 2,
            "framing_gap": abs(mid1 - mid2) > FRAMING_GAP_THRESHOLD,
            "questions_asked": self._asked,
        }
