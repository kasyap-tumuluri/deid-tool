"""Tests for the immutable review-session state machine."""
from __future__ import annotations

import pytest

from instrument.session import (
    DISMISS,
    KEEP,
    Decision,
    ReviewState,
    current_index,
    decide,
    is_done,
    new_session,
    resume_session,
    undo,
)


def test_new_session_starts_at_zero():
    s = new_session(total=3)

    assert current_index(s) == 0
    assert not is_done(s)
    assert s.decisions == ()


def test_decide_appends_and_advances_without_mutating_original():
    s0 = new_session(total=2)

    s1 = decide(s0, KEEP, seconds=1.5)

    assert s0.decisions == ()  # immutability: original untouched
    assert s1.decisions == (Decision(index=0, verdict=KEEP, seconds=1.5),)
    assert current_index(s1) == 1


def test_full_pass_reaches_done():
    s = new_session(total=2)
    s = decide(s, KEEP, seconds=0.8)
    s = decide(s, DISMISS, seconds=2.1)

    assert is_done(s)
    assert [d.verdict for d in s.decisions] == [KEEP, DISMISS]


def test_decide_rejects_unknown_verdict_and_done_state():
    s = new_session(total=1)
    with pytest.raises(ValueError, match="verdict"):
        decide(s, "maybe", seconds=1.0)

    s = decide(s, KEEP, seconds=1.0)
    with pytest.raises(ValueError, match="complete"):
        decide(s, KEEP, seconds=1.0)


def test_decide_rejects_negative_seconds():
    s = new_session(total=1)
    with pytest.raises(ValueError, match="seconds"):
        decide(s, KEEP, seconds=-0.1)


def test_undo_steps_back_and_is_noop_at_start():
    s = new_session(total=2)
    s = decide(s, DISMISS, seconds=1.0)

    back = undo(s)
    assert back.decisions == ()
    assert current_index(back) == 0

    assert undo(back) == back  # no-op at the beginning


def test_new_session_rejects_nonpositive_total():
    with pytest.raises(ValueError, match="total"):
        new_session(total=0)


def test_resume_session_continues_where_left_off():
    prior = (
        Decision(index=0, verdict=KEEP, seconds=1.0),
        Decision(index=1, verdict=DISMISS, seconds=2.0),
    )

    s = resume_session(total=4, decisions=prior)

    assert current_index(s) == 2
    assert not is_done(s)
    s = decide(s, KEEP, seconds=0.5)
    assert s.decisions[-1] == Decision(index=2, verdict=KEEP, seconds=0.5)


def test_resume_session_rejects_more_decisions_than_total():
    prior = (Decision(index=0, verdict=KEEP, seconds=1.0),)
    with pytest.raises(ValueError, match="total"):
        resume_session(total=0, decisions=prior)


def test_resume_session_rejects_noncontiguous_indices():
    prior = (
        Decision(index=0, verdict=KEEP, seconds=1.0),
        Decision(index=2, verdict=KEEP, seconds=1.0),
    )
    with pytest.raises(ValueError, match="contiguous"):
        resume_session(total=4, decisions=prior)


def test_resume_session_rejects_invalid_verdict():
    prior = (Decision(index=0, verdict="maybe", seconds=1.0),)
    with pytest.raises(ValueError, match="verdict"):
        resume_session(total=2, decisions=prior)
