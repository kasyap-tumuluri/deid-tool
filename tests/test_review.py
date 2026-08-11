"""CLI-level tests for review.py — `verify` (audit-chain integrity) and the
`redact` command's format handling (a .docx source also yields a .docx).

These drive main() directly; they need no detector or terminal.
"""
from __future__ import annotations

import json

from docx import Document

from instrument.audit import AUDIT_FILENAME, append_event, read_trail
from instrument.ingest import load_transcript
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


# --- redact: output format follows the source format ---------------------------


def _complete_report(tmp_path, transcript, decisions):
    """A minimal COMPLETE review report on disk, as `redact` expects to find it."""
    report = {
        "doc": {"doc_id": transcript.doc_id, "path": transcript.path},
        "complete": True,
        "decisions": decisions,
    }
    path = tmp_path / f"{transcript.doc_id}.review-20260805T000000Z.json"
    path.write_text(json.dumps(report), encoding="utf-8")
    return report


def _keep(index, start, end, text, types):
    return {
        "index": index,
        "verdict": "keep",
        "start": start,
        "end": end,
        "text": text,
        "types": list(types),
    }


def _docx_transcript(tmp_path, paragraphs):
    src = tmp_path / "interview.docx"
    doc = Document()
    for para in paragraphs:
        doc.add_paragraph(para)
    doc.save(str(src))
    return str(src), load_transcript(str(src))


def test_redact_docx_source_writes_a_redacted_docx(tmp_path, capsys):
    src, transcript = _docx_transcript(tmp_path, ["Alice spoke", "", "Bob replied in 1990"])
    _complete_report(tmp_path, transcript, [_keep(0, 0, 5, "Alice", ["NAME"])])

    rc = main(["redact", src, "--output-dir", str(tmp_path)])

    assert rc == 0
    out_docx = tmp_path / f"{transcript.doc_id}.redacted.docx"
    assert out_docx.exists()
    assert [p.text for p in Document(str(out_docx)).paragraphs][0] == "[NAME] spoke"
    assert "structured copy" in capsys.readouterr().out


def test_redact_docx_also_writes_the_canonical_txt(tmp_path):
    # The flat .txt stays the hashed, greppable artifact; the .docx is additive.
    src, transcript = _docx_transcript(tmp_path, ["Alice spoke"])
    _complete_report(tmp_path, transcript, [_keep(0, 0, 5, "Alice", ["NAME"])])

    main(["redact", src, "--output-dir", str(tmp_path)])

    txt = tmp_path / f"{transcript.doc_id}.redacted.txt"
    assert txt.read_text(encoding="utf-8") == "[NAME] spoke"


def test_redact_records_the_docx_path_in_the_audit_trail(tmp_path):
    src, transcript = _docx_transcript(tmp_path, ["Alice spoke"])
    _complete_report(tmp_path, transcript, [_keep(0, 0, 5, "Alice", ["NAME"])])

    main(["redact", src, "--output-dir", str(tmp_path)])

    details = read_trail(str(tmp_path))[-1]["details"]
    assert details["docx_path"].endswith(".redacted.docx")
    assert details["kept_spans"] == 1


def test_redact_txt_source_writes_no_docx(tmp_path):
    src = tmp_path / "interview.txt"
    src.write_text("Alice spoke", encoding="utf-8")
    transcript = load_transcript(str(src))
    _complete_report(tmp_path, transcript, [_keep(0, 0, 5, "Alice", ["NAME"])])

    rc = main(["redact", str(src), "--output-dir", str(tmp_path)])

    assert rc == 0
    assert not (tmp_path / f"{transcript.doc_id}.redacted.docx").exists()
