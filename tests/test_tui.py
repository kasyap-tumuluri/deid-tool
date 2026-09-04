"""Tests for the TUI's pure layout helpers (curses rendering stays thin)."""
from __future__ import annotations

from instrument.tui import (
    eta_seconds,
    format_duration,
    layout_lines,
    progress_bar,
    window_bounds,
)


def test_window_bounds_clamps_to_document():
    assert window_bounds(text_len=100, start=5, end=10, ctx=20) == (0, 30)
    assert window_bounds(text_len=100, start=90, end=95, ctx=20) == (70, 100)
    assert window_bounds(text_len=10, start=2, end=4, ctx=50) == (0, 10)


def test_layout_marks_highlight_segments():
    text = "before HIGHLIGHT after"
    lines = layout_lines(text, hl_start=7, hl_end=16, width=80, ctx=100)

    flat = [(seg, mark) for line in lines for seg, mark in line]
    assert ("HIGHLIGHT", True) in flat
    assert all(not mark for seg, mark in flat if seg in ("before ", " after"))
    assert "".join(seg for seg, _ in flat) == text


def test_layout_wraps_to_width_and_keeps_highlight_across_wrap():
    text = "x" * 10 + "HIGH" + "y" * 10
    lines = layout_lines(text, hl_start=10, hl_end=14, width=12, ctx=100)

    assert all(sum(len(seg) for seg, _ in line) <= 12 for line in lines)
    marked = "".join(seg for line in lines for seg, mark in line if mark)
    assert marked == "HIGH"


def test_layout_respects_newlines():
    text = "line one\nNAME here\nline three"
    lines = layout_lines(text, hl_start=9, hl_end=13, width=80, ctx=100)

    rendered = ["".join(seg for seg, _ in line) for line in lines]
    assert rendered == ["line one", "NAME here", "line three"]
    assert [any(mark for _, mark in line) for line in lines] == [False, True, False]


def test_progress_bar_fills_proportionally():
    assert progress_bar(0, 10, 12) == "[" + "-" * 10 + "]"
    assert progress_bar(10, 10, 12) == "[" + "#" * 10 + "]"
    half = progress_bar(5, 10, 12)
    assert half == "[" + "#" * 5 + "-" * 5 + "]"
    assert len(half) == 12


def test_progress_bar_clamps_and_degrades():
    assert progress_bar(3, 0, 12) == "[" + "-" * 10 + "]"  # no total → empty bar
    assert progress_bar(99, 10, 12) == "[" + "#" * 10 + "]"  # never overfills
    assert progress_bar(5, 10, 2) == ""  # too narrow to draw


def test_eta_uses_median_time_and_ignores_zeros():
    # median of [2,4,6] = 4s; 10 remaining → 40s
    assert eta_seconds([2.0, 4.0, 6.0], 10) == 40.0
    # zero-second (instant/undecided) samples are excluded from the pace
    assert eta_seconds([0.0, 0.0, 4.0], 5) == 20.0


def test_eta_none_when_unmeasurable():
    assert eta_seconds([], 10) is None  # nothing timed yet
    assert eta_seconds([3.0], 0) is None  # nothing remaining
    assert eta_seconds([0.0, 0.0], 5) is None  # only zero samples


def test_format_duration_compact():
    assert format_duration(45.0) == "~45s"
    assert format_duration(200.0) == "~3m20s"
    assert format_duration(3600.0) == "~1h0m"
