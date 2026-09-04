"""Immutable review-session state: one KEEP/DISMISS verdict per highlight.

Pure logic, no I/O and no curses — the TUI drives this and the metrics module
reads it, which keeps the measurement core independently testable.
"""
from __future__ import annotations

from dataclasses import dataclass

KEEP = "keep"
DISMISS = "dismiss"
_VERDICTS = (KEEP, DISMISS)


@dataclass(frozen=True)
class Decision:
    index: int
    verdict: str
    seconds: float


@dataclass(frozen=True)
class ReviewState:
    total: int
    decisions: tuple


def new_session(total: int) -> ReviewState:
    if total < 1:
        raise ValueError(f"total must be positive, got {total}")
    return ReviewState(total=total, decisions=())


def resume_session(*, total: int, decisions: tuple) -> ReviewState:
    """Rebuild a session from previously saved decisions (see instrument.resume).

    The prior decisions must be a contiguous 0..n-1 prefix with valid verdicts;
    anything else means the saved report is corrupt or from another run.
    """
    if total < 1 or len(decisions) > total:
        raise ValueError(f"{len(decisions)} decisions do not fit total {total}")
    for position, decision in enumerate(decisions):
        if decision.index != position:
            raise ValueError(f"decision indices are not contiguous at position {position}")
        if decision.verdict not in _VERDICTS:
            raise ValueError(f"Unknown verdict {decision.verdict!r}; expected one of {_VERDICTS}")
        if decision.seconds < 0:
            raise ValueError(f"seconds must be non-negative, got {decision.seconds}")
    return ReviewState(total=total, decisions=tuple(decisions))


def current_index(state: ReviewState) -> int:
    return len(state.decisions)


def is_done(state: ReviewState) -> bool:
    return len(state.decisions) >= state.total


def decide(state: ReviewState, verdict: str, *, seconds: float) -> ReviewState:
    """Record the verdict for the current highlight; returns a new state."""
    if verdict not in _VERDICTS:
        raise ValueError(f"Unknown verdict {verdict!r}; expected one of {_VERDICTS}")
    if is_done(state):
        raise ValueError("Session is already complete")
    if seconds < 0:
        raise ValueError(f"seconds must be non-negative, got {seconds}")

    decision = Decision(index=current_index(state), verdict=verdict, seconds=seconds)
    return ReviewState(total=state.total, decisions=state.decisions + (decision,))


def undo(state: ReviewState) -> ReviewState:
    """Step back one decision; no-op at the start."""
    if not state.decisions:
        return state
    return ReviewState(total=state.total, decisions=state.decisions[:-1])
