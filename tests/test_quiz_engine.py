import random

import pytest

from quiz_engine import (
    FRAMING_GAP_THRESHOLD,
    LOSS_ROW_GAMMAS,
    SECTION_CERTAIN_LOSS,
    SECTION_GAIN_LOSS,
    AdaptiveQuiz,
    max_questions_per_section,
)
from risk_aversion import GAMBLE_GAMMAS, crra_utility

TIE = 1e-12  # exact ties (e.g. gamma 0 at x = p*y) count as accept


def crra_choice(question, gamma):
    """Answer like a CRRA person: accept whenever EU(accept) >= EU(reject)."""
    n = question["numbers"]
    if question["section"] == SECTION_GAIN_LOSS:
        eu_accept = (0.5 * crra_utility(1 + n["gain"], gamma)
                     + 0.5 * crra_utility(1 + n["loss"], gamma))
        eu_reject = crra_utility(1, gamma)
    else:
        eu_accept = crra_utility(1 - n["x"], gamma)
        eu_reject = (n["p"] * crra_utility(1 - n["y"], gamma)
                     + (1 - n["p"]) * crra_utility(1, gamma))
    return "A" if eu_accept >= eu_reject - TIE else "B"


def run_quiz(respond):
    """Run a full quiz; respond(question) returns the choice. Returns the quiz."""
    quiz = AdaptiveQuiz()
    guard = 0
    while not quiz.is_done():
        quiz.answer(respond(quiz.next_question()))
        guard += 1
        assert guard <= 20, "quiz did not terminate"
    return quiz


@pytest.mark.parametrize("gamma", [0, 1, 2, 3, 5, 8])
def test_simulated_crra_respondent_interval_contains_true_gamma(gamma):
    """Each section's interval contains the true gamma (0.5 slack), <= 5 questions
    per section, and the combined estimate is within 1.0."""
    quiz = run_quiz(lambda q: crra_choice(q, gamma))
    r = quiz.results()
    for section in (SECTION_GAIN_LOSS, SECTION_CERTAIN_LOSS):
        sec = r[section]
        assert sec["gamma_low"] - 0.5 <= gamma <= sec["gamma_high"] + 0.5
        assert sec["questions_asked"] <= 5
    assert abs(r["combined"] - gamma) <= 1.0
    assert r["questions_asked"] == (r[SECTION_GAIN_LOSS]["questions_asked"]
                                    + r[SECTION_CERTAIN_LOSS]["questions_asked"])


def test_max_questions_per_section():
    """Binary search over 9 rows needs at most 4 questions."""
    assert max_questions_per_section(9) == 4
    assert max_questions_per_section(1) == 1
    assert max_questions_per_section(7) == 3


def test_always_accept_lands_at_opposite_ends():
    """Always accepting: ~0 (risk-neutral) in section 1, top row in section 2."""
    r = run_quiz(lambda q: "A").results()
    s1, s2 = r[SECTION_GAIN_LOSS], r[SECTION_CERTAIN_LOSS]
    assert s1["at_boundary"] and s1["boundary"] == "low"
    assert s1["gamma_low"] == 0 and s1["gamma_high"] == pytest.approx(GAMBLE_GAMMAS[0])
    assert "risk-neutral or risk-seeking" in s1["note"]
    assert s2["at_boundary"] and s2["boundary"] == "high"
    assert s2["gamma_low"] == s2["gamma_high"] == pytest.approx(LOSS_ROW_GAMMAS[-1])
    assert s1["gamma_mid"] < 0.5 < LOSS_ROW_GAMMAS[-1] - 1 < s2["gamma_mid"]
    assert r["framing_gap"] is True


def test_always_reject_lands_at_opposite_ends():
    """Always rejecting: top row in section 1, ~0 (risk-neutral) in section 2."""
    r = run_quiz(lambda q: "B").results()
    s1, s2 = r[SECTION_GAIN_LOSS], r[SECTION_CERTAIN_LOSS]
    assert s1["at_boundary"] and s1["boundary"] == "high"
    assert s1["gamma_low"] == s1["gamma_high"] == pytest.approx(GAMBLE_GAMMAS[-1])
    assert s2["at_boundary"] and s2["boundary"] == "low"
    assert s2["gamma_low"] == 0 and s2["gamma_high"] == pytest.approx(LOSS_ROW_GAMMAS[0])
    assert s2["gamma_mid"] < 0.5 < GAMBLE_GAMMAS[-1] - 1 < s1["gamma_mid"]
    assert r["framing_gap"] is True


def test_random_respondent_always_terminates():
    """Random (inconsistent) answers terminate in <= 8 questions with valid output."""
    rng = random.Random(1234)
    for _ in range(300):
        quiz = run_quiz(lambda q: rng.choice(["A", "B"]))
        r = quiz.results()
        assert r["questions_asked"] <= 8
        for section in (SECTION_GAIN_LOSS, SECTION_CERTAIN_LOSS):
            sec = r[section]
            assert 0 <= sec["gamma_low"] <= sec["gamma_mid"] <= sec["gamma_high"]
        assert isinstance(r["framing_gap"], bool)


@pytest.mark.parametrize("k", range(10))
def test_section1_threshold_is_first_accepted_row(k):
    """Accept rows >= k (first accepted = k): gamma in (GAMBLE_GAMMAS[k-1], [k]]."""
    def respond(q):
        if q["section"] == SECTION_GAIN_LOSS:
            return "A" if q["row_index"] >= k else "B"
        return "A"
    s = run_quiz(respond).results()[SECTION_GAIN_LOSS]
    assert s["questions_asked"] <= 4
    if k == 0:
        assert (s["gamma_low"], s["boundary"]) == (0, "low")
        assert s["gamma_high"] == pytest.approx(GAMBLE_GAMMAS[0])
    elif k == 9:
        assert (s["gamma_low"], s["boundary"]) == (pytest.approx(GAMBLE_GAMMAS[8]), "high")
        assert s["gamma_high"] == pytest.approx(GAMBLE_GAMMAS[8])
    else:
        assert s["gamma_low"] == pytest.approx(GAMBLE_GAMMAS[k - 1])
        assert s["gamma_high"] == pytest.approx(GAMBLE_GAMMAS[k])
        assert s["boundary"] is None and s["at_boundary"] is False


@pytest.mark.parametrize("m", range(-1, 9))
def test_section2_threshold_is_last_accepted_row(m):
    """Accept rows <= m (last accepted = m): gamma in [LOSS_ROW_GAMMAS[m], [m+1])."""
    def respond(q):
        if q["section"] == SECTION_CERTAIN_LOSS:
            return "A" if q["row_index"] <= m else "B"
        return "A"
    s = run_quiz(respond).results()[SECTION_CERTAIN_LOSS]
    assert s["questions_asked"] <= 4
    if m == -1:
        assert (s["gamma_low"], s["boundary"]) == (0, "low")
        assert s["gamma_high"] == pytest.approx(LOSS_ROW_GAMMAS[0])
    elif m == 8:
        assert s["boundary"] == "high"
        assert s["gamma_low"] == s["gamma_high"] == pytest.approx(LOSS_ROW_GAMMAS[8])
    else:
        assert s["gamma_low"] == pytest.approx(LOSS_ROW_GAMMAS[m])
        assert s["gamma_high"] == pytest.approx(LOSS_ROW_GAMMAS[m + 1])
        assert s["boundary"] is None


def test_next_question_contents_and_does_not_advance():
    """First question: middle gain/loss row, texts and decimals; repeat call is identical."""
    quiz = AdaptiveQuiz()
    q = quiz.next_question()
    assert q == quiz.next_question()
    assert q["section"] == SECTION_GAIN_LOSS
    assert (q["round"], q["round_in_section"], q["estimated_total_rounds"]) == (1, 1, 8)
    assert q["row_index"] == 4
    assert q["numbers"] == {"gain": 0.65, "loss": -0.17}
    assert "65%" in q["option_a"] and "17%" in q["option_a"]
    assert "Keep your income" in q["option_b"]
    assert "rest of your life" in q["prompt"]


def test_section_two_question_contents_and_round_numbers():
    """After section 1 finishes, questions switch to certain-loss with global round count."""
    quiz = AdaptiveQuiz()
    asked = 0
    while quiz.next_question()["section"] == SECTION_GAIN_LOSS:
        quiz.answer("B")
        asked += 1
    q = quiz.next_question()
    assert q["section"] == SECTION_CERTAIN_LOSS
    assert q["round"] == asked + 1 and q["round_in_section"] == 1
    assert q["numbers"]["p"] == 0.5 and q["numbers"]["y"] == 0.50
    assert q["numbers"]["x"] == pytest.approx(0.395)  # middle row, gamma 4
    assert "39.5%" in q["option_a"] and "50% chance" in q["option_b"]


def test_answer_accepts_bool_and_lowercase_and_rejects_garbage():
    """answer() takes 'A'/'B' (any case) or bool; anything else raises."""
    quiz = AdaptiveQuiz()
    quiz.answer("a")
    quiz.answer(False)
    quiz.answer("B")
    with pytest.raises(ValueError):
        quiz.answer("C")
    with pytest.raises(ValueError):
        quiz.answer(1)


def test_is_done_results_and_next_question_lifecycle():
    """results() before the end raises; at the end next_question is None and answer raises."""
    quiz = AdaptiveQuiz()
    assert quiz.is_done() is False
    with pytest.raises(RuntimeError):
        quiz.results()
    run = run_quiz(lambda q: "A")
    assert run.is_done() is True
    assert run.next_question() is None
    with pytest.raises(RuntimeError):
        run.answer("A")


def test_results_combined_and_framing_gap_threshold():
    """combined is the mean of the mids; framing_gap uses a strict > 2.0 test."""
    r = run_quiz(lambda q: crra_choice(q, 3)).results()
    mids = (r[SECTION_GAIN_LOSS]["gamma_mid"], r[SECTION_CERTAIN_LOSS]["gamma_mid"])
    assert r["combined"] == pytest.approx(sum(mids) / 2)
    assert r["framing_gap"] == (abs(mids[0] - mids[1]) > FRAMING_GAP_THRESHOLD)
    assert r["framing_gap"] is False


def test_loss_row_gammas_ascending_and_start_at_zero():
    """Section 2 thresholds start at gamma 0 (x = p*y) and rise."""
    assert LOSS_ROW_GAMMAS[0] == 0
    assert LOSS_ROW_GAMMAS == sorted(LOSS_ROW_GAMMAS)
    assert len(LOSS_ROW_GAMMAS) == 9
