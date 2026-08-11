"""Tests for instrument.audit — the append-only, tamper-evident IRB trail.

The trail records WHAT happened (event, doc fingerprint, counts, artifact hashes)
without ever storing transcript text (ABSOLUTE RULE). Entries chain by hash so a
later edit to any line is detectable.
"""
from __future__ import annotations

import json
import os

import pytest

from instrument.audit import (
    AUDIT_FILENAME,
    GENESIS,
    append_event,
    read_trail,
    verify_trail,
)

_SHA = "a" * 64


def _append(output_dir, event="review", doc_id="doc-abc123", details=None, ts="2026-08-04T00:00:00+00:00"):
    return append_event(
        output_dir=output_dir,
        event=event,
        doc_id=doc_id,
        text_sha256=_SHA,
        details=details or {"keeps": 3, "dismisses": 2},
        timestamp=ts,
    )


# --- append + read --------------------------------------------------------------

def test_first_append_creates_jsonl_with_genesis_prev(tmp_path):
    entry = _append(str(tmp_path))
    assert (tmp_path / AUDIT_FILENAME).is_file()
    assert entry["seq"] == 0
    assert entry["prev"] == GENESIS
    assert entry["doc_id"] == "doc-abc123"
    assert entry["text_sha256"] == _SHA


def test_read_trail_returns_entries_in_order(tmp_path):
    _append(str(tmp_path), event="review")
    _append(str(tmp_path), event="redact")
    trail = read_trail(str(tmp_path))
    assert [e["event"] for e in trail] == ["review", "redact"]
    assert [e["seq"] for e in trail] == [0, 1]


def test_read_trail_empty_when_no_file(tmp_path):
    assert read_trail(str(tmp_path)) == []


def test_append_is_append_only(tmp_path):
    _append(str(tmp_path))
    first_line = (tmp_path / AUDIT_FILENAME).read_text().splitlines()[0]
    _append(str(tmp_path))
    lines = (tmp_path / AUDIT_FILENAME).read_text().splitlines()
    assert len(lines) == 2
    assert lines[0] == first_line  # earlier entry untouched


# --- hash chain -----------------------------------------------------------------

def test_second_entry_links_to_first(tmp_path):
    _append(str(tmp_path))
    second = _append(str(tmp_path))
    assert second["seq"] == 1
    assert second["prev"] != GENESIS


def test_verify_trail_ok_for_intact_chain(tmp_path):
    _append(str(tmp_path))
    _append(str(tmp_path))
    _append(str(tmp_path))
    ok, reason = verify_trail(str(tmp_path))
    assert ok, reason


def test_verify_trail_ok_when_empty(tmp_path):
    ok, _ = verify_trail(str(tmp_path))
    assert ok


def test_verify_trail_detects_tampering(tmp_path):
    _append(str(tmp_path))
    _append(str(tmp_path))
    path = tmp_path / AUDIT_FILENAME
    lines = path.read_text().splitlines()
    tampered = json.loads(lines[0])
    tampered["details"]["keeps"] = 999  # forge a count in a committed entry
    lines[0] = json.dumps(tampered)
    path.write_text("\n".join(lines) + "\n")
    ok, reason = verify_trail(str(tmp_path))
    assert not ok
    assert reason


def test_verify_trail_detects_deleted_entry(tmp_path):
    _append(str(tmp_path))
    _append(str(tmp_path))
    _append(str(tmp_path))
    path = tmp_path / AUDIT_FILENAME
    lines = path.read_text().splitlines()
    del lines[1]  # excise a middle entry
    path.write_text("\n".join(lines) + "\n")
    ok, _ = verify_trail(str(tmp_path))
    assert not ok


# --- ABSOLUTE RULE: no transcript text in the trail -----------------------------

def test_entry_carries_only_counts_not_text(tmp_path):
    entry = _append(str(tmp_path), details={"keeps": 1, "output_sha256": "b" * 64})
    assert "output_sha256" in entry["details"]
    # a fingerprint and counts are fine; the raw span text never appears
    assert "text" not in entry["details"]


# --- corrupt lines are tampering evidence, not a crash -------------------------


def _corrupt_last_line(output_dir, keep_fraction=0.5):
    path = os.path.join(output_dir, AUDIT_FILENAME)
    lines = open(path, encoding="utf-8").read().splitlines()
    lines[-1] = lines[-1][: int(len(lines[-1]) * keep_fraction)]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def test_verify_reports_broken_chain_for_a_corrupt_line(tmp_path):
    # The crudest tamper — truncating a line — must be REPORTED, not raised.
    # `verify` exists to detect tampering; a traceback reads as "tool broken".
    d = str(tmp_path)
    append_event(output_dir=d, event="detect", doc_id="x", text_sha256="a" * 64, details={})
    append_event(output_dir=d, event="review", doc_id="x", text_sha256="a" * 64, details={})
    _corrupt_last_line(d)

    ok, reason = verify_trail(d)

    assert ok is False
    assert "line 1" in reason


def test_read_trail_raises_a_clear_error_on_a_corrupt_line(tmp_path):
    d = str(tmp_path)
    append_event(output_dir=d, event="detect", doc_id="x", text_sha256="a" * 64, details={})
    _corrupt_last_line(d)

    with pytest.raises(ValueError) as excinfo:
        read_trail(d)
    assert "line 0" in str(excinfo.value)
