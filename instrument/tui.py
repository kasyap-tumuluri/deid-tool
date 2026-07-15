"""Keyboard-driven curses review: k=keep, d=dismiss, u=undo, q=quit early.

A measurement instrument, not a polished UI. The layout helpers are pure so
they are unit-testable; the curses layer just paints their output and times
each verdict (monotonic clock from render to keypress).
"""
from __future__ import annotations

import curses
import time
from typing import List, Tuple

from instrument.detection import DetectionRun
from instrument.ingest import Transcript
from instrument.session import DISMISS, KEEP, ReviewState, current_index, decide, is_done, new_session, undo

CONTEXT_CHARS = 300

Segment = Tuple[str, bool]  # (text, is_highlight)


def window_bounds(*, text_len: int, start: int, end: int, ctx: int = CONTEXT_CHARS) -> Tuple[int, int]:
    """Document slice to display around a highlight, clamped to the text."""
    return max(0, start - ctx), min(text_len, end + ctx)


def layout_lines(
    text: str, *, hl_start: int, hl_end: int, width: int, ctx: int = CONTEXT_CHARS
) -> List[List[Segment]]:
    """Wrap the context window into width-bounded lines of (segment, marked) pairs.

    Offsets are preserved exactly: joining every segment reproduces the window
    verbatim, and marked segments cover precisely [hl_start, hl_end).
    """
    w0, w1 = window_bounds(text_len=len(text), start=hl_start, end=hl_end, ctx=ctx)
    window = text[w0:w1]

    lines: List[List[Segment]] = []
    pos = 0  # offset within window
    for raw_line in window.split("\n"):
        for i in range(0, max(len(raw_line), 1), width):
            piece = raw_line[i : i + width]
            abs_start = w0 + pos + i
            segments = _mark(piece, abs_start, hl_start, hl_end)
            lines.append(segments)
            if not raw_line:
                break
        pos += len(raw_line) + 1  # +1 for the newline consumed by split
    return lines


def _mark(piece: str, abs_start: int, hl_start: int, hl_end: int) -> List[Segment]:
    """Split one visual line into plain/highlighted segments."""
    segments: List[Segment] = []
    cut_a = max(0, min(len(piece), hl_start - abs_start))
    cut_b = max(0, min(len(piece), hl_end - abs_start))
    if piece[:cut_a]:
        segments.append((piece[:cut_a], False))
    if piece[cut_a:cut_b]:
        segments.append((piece[cut_a:cut_b], True))
    if piece[cut_b:]:
        segments.append((piece[cut_b:], False))
    return segments or [("", False)]


def _paint(stdscr, transcript: Transcript, run: DetectionRun, state: ReviewState) -> None:
    stdscr.erase()
    height, width = stdscr.getmaxyx()
    h = run.highlights[current_index(state)]
    keeps = sum(1 for d in state.decisions if d.verdict == KEEP)
    dismisses = len(state.decisions) - keeps

    header = (
        f" {transcript.doc_id} | highlight {current_index(state) + 1}/{state.total}"
        f" | kept {keeps} dismissed {dismisses}"
    )
    meta = f" {' / '.join(h.types)} via {', '.join(h.sources)}"
    footer = " [k] keep   [d] dismiss   [u] undo   [q] quit (save partial)"

    _safe_add(stdscr, 0, header[: width - 1], curses.A_BOLD)
    _safe_add(stdscr, 1, meta[: width - 1], curses.A_DIM)

    row = 3
    for segments in layout_lines(
        transcript.text, hl_start=h.start, hl_end=h.end, width=width - 2
    ):
        if row >= height - 2:
            break
        col = 1
        for seg, marked in segments:
            attr = curses.A_REVERSE | curses.A_BOLD if marked else curses.A_NORMAL
            try:
                stdscr.addstr(row, col, seg, attr)
            except curses.error:
                break
            col += len(seg)
        row += 1

    _safe_add(stdscr, height - 1, footer[: width - 1], curses.A_BOLD)
    stdscr.refresh()


def _safe_add(stdscr, row: int, text: str, attr: int) -> None:
    try:
        stdscr.addstr(row, 0, text, attr)
    except curses.error:
        pass  # smaller terminal than the line; clipping is acceptable here


def _loop(
    stdscr, transcript: Transcript, run: DetectionRun, initial: ReviewState
) -> Tuple[ReviewState, bool]:
    curses.curs_set(0)
    state = initial

    while not is_done(state):
        _paint(stdscr, transcript, run, state)
        shown_at = time.monotonic()
        key = stdscr.getkey()
        elapsed = time.monotonic() - shown_at
        if key in ("k", "K"):
            state = decide(state, KEEP, seconds=elapsed)
        elif key in ("d", "D"):
            state = decide(state, DISMISS, seconds=elapsed)
        elif key in ("u", "U"):
            state = undo(state)
        elif key in ("q", "Q"):
            return state, True
    return state, False


def run_review(
    transcript: Transcript, run: DetectionRun, state: ReviewState = None
) -> Tuple[ReviewState, bool]:
    """Review every highlight in a curses session.

    ``state`` resumes a prior partial session (instrument.resume); omitted, a
    fresh session starts at the first highlight. Returns (state, aborted).
    ``aborted`` means the reviewer quit early; the partial decisions are still
    real measurements and are reported as such.
    """
    if not run.highlights:
        raise ValueError("No highlights to review")
    initial = state if state is not None else new_session(total=len(run.highlights))
    return curses.wrapper(_loop, transcript, run, initial)
