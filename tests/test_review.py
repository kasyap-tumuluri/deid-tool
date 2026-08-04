"""CLI-level tests for review.py — the `verify` command (audit-chain integrity).

These drive main() directly; they need no transcript, detector, or terminal.
"""
from __future__ import annotations

import json

from instrument.audit import AUDIT_FILENAME, append_event
from review import main

_SHA = "c" * 64


def _seed(output_dir, n=2):
    for i in range(n):
        append_event(
            output_dir=output_dir,
            event="review",
            doc_id="doc-abc123",
            text_sha256=_SHA,
            details={"keeps": i},
            timestamp=f"2026-08-04T00:00:0{i}+00:00",
        )


def test_verify_reports_ok_for_intact_trail(tmp_path, capsys):
    _seed(str(tmp_path), n=2)
    rc = main(["verify", "--output-dir", str(tmp_path)])
    out = capsys.readouterr().out
    assert rc == 0
    assert "2 event" in out
    assert "OK" in out


def test_verify_ok_when_no_trail(tmp_path, capsys):
    rc = main(["verify", "--output-dir", str(tmp_path)])
    out = capsys.readouterr().out
    assert rc == 0
    assert "0 event" in out


def test_verify_detects_tampering(tmp_path, capsys):
    _seed(str(tmp_path), n=2)
    path = tmp_path / AUDIT_FILENAME
    lines = path.read_text().splitlines()
    tampered = json.loads(lines[0])
    tampered["details"]["keeps"] = 999
    lines[0] = json.dumps(tampered)
    path.write_text("\n".join(lines) + "\n")

    rc = main(["verify", "--output-dir", str(tmp_path)])
    err = capsys.readouterr().err
    assert rc == 1
    assert "BROKEN" in err


def test_non_verify_command_requires_transcript(tmp_path, capsys):
    rc = main(["detect", "--output-dir", str(tmp_path)])
    err = capsys.readouterr().err
    assert rc == 2
    assert "transcript" in err.lower()
