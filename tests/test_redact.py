"""Tests for instrument.redact — de-identified output from a completed review.

The reviewer's KEEP verdicts (confirmed identifiers) become type-tagged
placeholders; DISMISS verdicts (noise) are left untouched. All local, no network.
"""
from __future__ import annotations

import pytest

from instrument.redact import (
    RedactionSpan,
    redact_report,
    redact_text,
    spans_from_decisions,
    write_redacted,
)


def _decision(index, verdict, start, end, text, types):
    return {
        "index": index,
        "verdict": verdict,
        "start": start,
        "end": end,
        "text": text,
        "types": list(types),
    }


# --- redact_text: pure splicing -------------------------------------------------

def test_redacts_single_span_with_label():
    text = "Hi Alice."
    spans = (RedactionSpan(3, 8, "[NAME]"),)
    assert redact_text(text, spans) == "Hi [NAME]."


def test_redacts_multiple_spans_preserving_surrounding_text():
    text = "Alice met Bob in 1990."
    spans = (
        RedactionSpan(0, 5, "[NAME]"),
        RedactionSpan(10, 13, "[NAME]"),
        RedactionSpan(17, 21, "[DATE]"),
    )
    assert redact_text(text, spans) == "[NAME] met [NAME] in [DATE]."


def test_empty_spans_returns_text_unchanged():
    text = "nothing to redact"
    assert redact_text(text, ()) == text


def test_span_out_of_bounds_raises():
    with pytest.raises(ValueError):
        redact_text("short", (RedactionSpan(2, 99, "[X]"),))


def test_inverted_span_raises():
    with pytest.raises(ValueError):
        redact_text("abcdef", (RedactionSpan(4, 2, "[X]"),))


# --- spans_from_decisions: KEEP only, overlap merge, labels ---------------------

def test_only_keep_decisions_become_spans():
    decisions = [
        _decision(0, "keep", 0, 5, "Alice", ["NAME"]),
        _decision(1, "dismiss", 10, 13, "Bob", ["NAME"]),
    ]
    spans = spans_from_decisions(decisions)
    assert spans == (RedactionSpan(0, 5, "[NAME]"),)


def test_multi_type_label_joins_sorted_types():
    decisions = [_decision(0, "keep", 0, 4, "2004", ["QUASI", "DATE"])]
    assert spans_from_decisions(decisions)[0].label == "[DATE+QUASI]"


def test_untyped_keep_falls_back_to_redacted_label():
    decisions = [_decision(0, "keep", 0, 3, "xyz", [])]
    assert spans_from_decisions(decisions)[0].label == "[REDACTED]"


def test_overlapping_keep_spans_merge_and_union_types():
    # Two kept spans overlap (0-8 and 4-12); they collapse to one region 0-12
    # with both types, so the output never double-redacts or corrupts offsets.
    decisions = [
        _decision(0, "keep", 0, 8, "Ernie Qu", ["NAME"]),
        _decision(1, "keep", 4, 12, "e Quintan", ["QUASI"]),
    ]
    spans = spans_from_decisions(decisions)
    assert spans == (RedactionSpan(0, 12, "[NAME+QUASI]"),)


def test_adjacent_but_non_overlapping_spans_stay_separate():
    decisions = [
        _decision(0, "keep", 0, 5, "Alice", ["NAME"]),
        _decision(1, "keep", 5, 8, "Bob", ["NAME"]),
    ]
    spans = spans_from_decisions(decisions)
    assert len(spans) == 2


def test_spans_returned_in_document_order():
    decisions = [
        _decision(0, "keep", 17, 21, "1990", ["DATE"]),
        _decision(1, "keep", 0, 5, "Alice", ["NAME"]),
    ]
    starts = [s.start for s in spans_from_decisions(decisions)]
    assert starts == sorted(starts)


# --- redact_report: end-to-end + stale-report guard -----------------------------

def test_redact_report_applies_keep_decisions():
    text = "Alice met Bob in 1990."
    report = {
        "decisions": [
            _decision(0, "keep", 0, 5, "Alice", ["NAME"]),
            _decision(1, "dismiss", 10, 13, "Bob", ["NAME"]),
            _decision(2, "keep", 17, 21, "1990", ["DATE"]),
        ]
    }
    assert redact_report(report, text) == "[NAME] met Bob in [DATE]."


def test_redact_report_rejects_span_text_mismatch():
    # Report says span 0-5 is "Alice" but the transcript slice is "Xxxxx" —
    # the report is from a different run; refuse rather than mis-redact.
    text = "Xxxxx met Bob."
    report = {"decisions": [_decision(0, "keep", 0, 5, "Alice", ["NAME"])]}
    with pytest.raises(ValueError):
        redact_report(report, text)


# --- write_redacted: local file only --------------------------------------------

def test_write_redacted_writes_local_txt(tmp_path):
    path = write_redacted("de-identified body", "doc-abc123", output_dir=str(tmp_path))
    assert path.endswith("doc-abc123.redacted.txt")
    with open(path, encoding="utf-8") as f:
        assert f.read() == "de-identified body"
