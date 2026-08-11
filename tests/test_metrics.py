"""Tests for the DECISION GATE report: dismissal rate, breakdowns, JSON log."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from instrument.detection import Highlight
from instrument.metrics import FP_GATE, build_report, write_report
from instrument.resume import latest_report_path
from instrument.session import DISMISS, KEEP, decide, new_session


HIGHLIGHTS = (
    Highlight(0, 4, "Rosa", ("NAME",), ("spacy:PERSON",)),
    Highlight(10, 20, "2024-03-01", ("DATE",), ("regex:DATE", "spacy:DATE")),
    Highlight(30, 35, "AB123", ("ID",), ("regex:ID",)),
    Highlight(40, 50, "the only b", ("QUASI",), ("llm:llama3.1:8b",)),
)


def _reviewed(verdicts, seconds=1.0):
    s = new_session(total=len(verdicts))
    for v in verdicts:
        s = decide(s, v, seconds=seconds)
    return s


def _report(verdicts=(KEEP, DISMISS, DISMISS, KEEP)):
    return build_report(
        doc_id="doc-deadbeef",
        doc_path="/x/doc.txt",
        doc_chars=100,
        highlights=HIGHLIGHTS,
        state=_reviewed(list(verdicts)),
        detection_meta={"direct_seconds": 2.0, "llm_seconds": 30.0, "llm_chunks": 3},
    )


def test_totals_and_dismissal_rate():
    r = _report()

    assert r["totals"] == {
        "highlights": 4,
        "keeps": 2,
        "dismisses": 2,
        "dismissal_rate": 0.5,
    }


def test_gate_verdict_against_40_percent_threshold():
    assert FP_GATE == 0.40

    over = _report((DISMISS, DISMISS, DISMISS, KEEP))
    under = _report((KEEP, KEEP, KEEP, DISMISS))

    assert over["gate"] == {"threshold": FP_GATE, "exceeded": True}
    assert under["gate"] == {"threshold": FP_GATE, "exceeded": False}


def test_per_source_breakdown_attributes_multisource_highlights_to_each():
    r = _report((KEEP, DISMISS, DISMISS, KEEP))

    per_source = r["per_source"]
    # Highlight 1 (dismissed) carries both regex:DATE and spacy:DATE.
    assert per_source["regex:DATE"] == {"shown": 1, "kept": 0, "dismissed": 1, "dismissal_rate": 1.0}
    assert per_source["spacy:DATE"] == {"shown": 1, "kept": 0, "dismissed": 1, "dismissal_rate": 1.0}
    assert per_source["spacy:PERSON"] == {"shown": 1, "kept": 1, "dismissed": 0, "dismissal_rate": 0.0}
    assert per_source["llm:llama3.1:8b"]["kept"] == 1


def test_per_type_breakdown():
    r = _report((KEEP, DISMISS, DISMISS, KEEP))

    assert r["per_type"]["ID"] == {"shown": 1, "kept": 0, "dismissed": 1, "dismissal_rate": 1.0}
    assert r["per_type"]["NAME"]["dismissed"] == 0


def test_timing_summary_and_per_decision_records():
    r = _report()

    assert r["timing"]["review_seconds_total"] == 4.0
    assert r["timing"]["seconds_per_highlight_mean"] == 1.0
    decisions = r["decisions"]
    assert len(decisions) == 4
    assert decisions[1] == {
        "index": 1,
        "verdict": DISMISS,
        "seconds": 1.0,
        "start": 10,
        "end": 20,
        "text": "2024-03-01",
        "types": ["DATE"],
        "sources": ["regex:DATE", "spacy:DATE"],
    }


def test_write_report_creates_json_file_locally(tmp_path):
    r = _report()

    path = write_report(r, output_dir=str(tmp_path))

    on_disk = json.loads((tmp_path / path.split("/")[-1]).read_text())
    assert on_disk["doc"]["doc_id"] == "doc-deadbeef"
    assert on_disk["totals"]["highlights"] == 4
    assert "doc-deadbeef" in path and path.endswith(".json")


# --- a report is measurement data: never overwrite one -------------------------


def test_two_reports_in_the_same_instant_do_not_overwrite(tmp_path):
    # Same clock reading for both writes — the second must not clobber the first.
    when = datetime(2026, 8, 5, 14, 30, 22, 847193, tzinfo=timezone.utc)

    first = write_report(_report((KEEP, KEEP, KEEP, KEEP)), output_dir=str(tmp_path), now=when)
    second = write_report(_report((DISMISS, DISMISS, DISMISS, DISMISS)), output_dir=str(tmp_path), now=when)

    assert first != second
    assert len(list(tmp_path.glob("doc-deadbeef.review-*.json"))) == 2
    assert json.loads(open(first).read())["totals"]["keeps"] == 4
    assert json.loads(open(second).read())["totals"]["dismisses"] == 4


def test_same_instant_reports_keep_chronological_filename_order(tmp_path):
    # latest_report_path picks the lexicographic max, so the later write must
    # sort after the earlier one even when the clock did not advance.
    when = datetime(2026, 8, 5, 14, 30, 22, 847193, tzinfo=timezone.utc)

    first = write_report(_report(), output_dir=str(tmp_path), now=when)
    second = write_report(_report(), output_dir=str(tmp_path), now=when)

    assert second > first
    assert latest_report_path("doc-deadbeef", output_dir=str(tmp_path)) == second


def test_report_filenames_sort_chronologically_across_seconds(tmp_path):
    earlier = datetime(2026, 8, 5, 14, 30, 22, 999999, tzinfo=timezone.utc)
    later = datetime(2026, 8, 5, 14, 30, 23, 0, tzinfo=timezone.utc)

    a = write_report(_report(), output_dir=str(tmp_path), now=earlier)
    b = write_report(_report(), output_dir=str(tmp_path), now=later)

    assert b > a
    assert latest_report_path("doc-deadbeef", output_dir=str(tmp_path)) == b
