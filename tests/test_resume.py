"""Tests for resuming a partially-reviewed session from its saved report."""
from __future__ import annotations

import json
import os

import pytest

from instrument.detection import Highlight
from instrument.resume import latest_report_path, load_resume_state, state_from_report
from instrument.session import DISMISS, KEEP, Decision, current_index, is_done

HIGHLIGHTS = (
    Highlight(start=0, end=4, text="Rosa", types=("NAME",), sources=("spacy:PERSON",)),
    Highlight(start=10, end=20, text="03/04/1951", types=("DATE",), sources=("regex:DATE",)),
    Highlight(start=30, end=35, text="Bexar", types=("LOCATION",), sources=("spacy:GPE",)),
)


def _report(decisions, total=len(HIGHLIGHTS)):
    return {
        "doc": {"doc_id": "doc-abc12345", "path": "x.txt", "chars": 100},
        "totals": {"highlights": total},
        "complete": len(decisions) >= total,
        "decisions": [
            {
                "index": i,
                "verdict": verdict,
                "seconds": 1.5,
                "start": HIGHLIGHTS[i].start,
                "end": HIGHLIGHTS[i].end,
                "text": HIGHLIGHTS[i].text,
            }
            for i, verdict in enumerate(decisions)
        ],
    }


def test_state_from_report_rebuilds_partial_state():
    state = state_from_report(_report([KEEP, DISMISS]), HIGHLIGHTS)

    assert state.total == 3
    assert current_index(state) == 2
    assert not is_done(state)
    assert state.decisions == (
        Decision(index=0, verdict=KEEP, seconds=1.5),
        Decision(index=1, verdict=DISMISS, seconds=1.5),
    )


def test_state_from_report_rejects_highlight_count_mismatch():
    with pytest.raises(ValueError, match="highlight"):
        state_from_report(_report([KEEP]), HIGHLIGHTS[:2])


def test_state_from_report_rejects_span_mismatch():
    report = _report([KEEP])
    report["decisions"][0]["start"] = 99  # stale report from different detections

    with pytest.raises(ValueError, match="match"):
        state_from_report(report, HIGHLIGHTS)


def test_latest_report_path_picks_newest_stamp(tmp_path):
    doc_id = "doc-abc12345"
    old = tmp_path / f"{doc_id}.review-20260101T000000Z.json"
    new = tmp_path / f"{doc_id}.review-20260102T000000Z.json"
    other = tmp_path / "otherdoc-ffffffff.review-20260103T000000Z.json"
    for p in (old, new, other):
        p.write_text("{}")

    assert latest_report_path(doc_id, output_dir=str(tmp_path)) == str(new)


def test_latest_report_path_none_when_absent(tmp_path):
    assert latest_report_path("doc-abc12345", output_dir=str(tmp_path)) is None


def test_load_resume_state_roundtrip(tmp_path):
    report = _report([KEEP, DISMISS])
    path = os.path.join(str(tmp_path), "doc-abc12345.review-20260101T000000Z.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(report, f)

    state = load_resume_state("doc-abc12345", HIGHLIGHTS, output_dir=str(tmp_path))

    assert state is not None
    assert current_index(state) == 2


def test_load_resume_state_none_without_reports(tmp_path):
    assert load_resume_state("doc-abc12345", HIGHLIGHTS, output_dir=str(tmp_path)) is None
