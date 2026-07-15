"""Tests for the TUI's pure layout helpers (curses rendering stays thin)."""
from __future__ import annotations

from instrument.tui import layout_lines, window_bounds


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
