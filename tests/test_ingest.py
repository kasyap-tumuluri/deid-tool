"""Tests for transcript ingestion: .txt, .docx, .pdf, validated at the boundary."""
from __future__ import annotations

import pytest
from docx import Document

from instrument.ingest import Transcript, load_transcript


def _write(tmp_path, name: str, body: str, encoding: str = "utf-8"):
    p = tmp_path / name
    p.write_bytes(body.encode(encoding))
    return p


def _write_docx(tmp_path, name: str, paragraphs: list[str]):
    p = tmp_path / name
    doc = Document()
    for para in paragraphs:
        doc.add_paragraph(para)
    doc.save(str(p))
    return p


def _minimal_pdf_bytes(lines: list[str]) -> bytes:
    """Build a minimal single-page PDF with the given text lines, by hand.

    pypdf can read PDFs but has no simple text-writing API, so the fixture
    is a hand-built minimal PDF (one page, Helvetica, literal Tj strings) —
    no extra dependency needed for tests.
    """
    content_ops = ["BT", "/F1 12 Tf", "72 720 Td", "14 TL"]
    for i, line in enumerate(lines):
        escaped = line.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
        if i > 0:
            content_ops.append("T*")
        content_ops.append(f"({escaped}) Tj")
    content_ops.append("ET")
    content_stream = "\n".join(content_ops).encode("latin-1")

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length %d >>\nstream\n" % len(content_stream)
        + content_stream
        + b"\nendstream",
    ]

    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for i, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode("latin-1") + body + b"\nendobj\n"

    xref_offset = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode("latin-1")
    out += b"0000000000 65535 f \n"
    for off in offsets[1:]:
        out += f"{off:010d} 00000 n \n".encode("latin-1")
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF"
    ).encode("latin-1")
    return bytes(out)


def _write_pdf(tmp_path, name: str, lines: list[str]):
    p = tmp_path / name
    p.write_bytes(_minimal_pdf_bytes(lines))
    return p


def test_loads_utf8_txt_and_returns_frozen_transcript(tmp_path):
    # Arrange
    p = _write(tmp_path, "interview.txt", "MRS. DOE: I was born in 1931.\n")

    # Act
    t = load_transcript(str(p))

    # Assert
    assert isinstance(t, Transcript)
    assert t.text == "MRS. DOE: I was born in 1931.\n"
    assert t.path == str(p)
    with pytest.raises(Exception):
        t.text = "mutated"  # frozen dataclass


def test_doc_id_is_stem_plus_content_hash_prefix(tmp_path):
    p = _write(tmp_path, "interview.txt", "some transcript body\n")

    t = load_transcript(str(p))

    stem, sep, digest = t.doc_id.rpartition("-")
    assert stem == "interview" and sep == "-"
    assert len(digest) == 8 and all(c in "0123456789abcdef" for c in digest)


def test_same_content_same_doc_id_different_content_differs(tmp_path):
    a = _write(tmp_path, "a.txt", "identical body")
    b = _write(tmp_path, "b.txt", "identical body")
    c = _write(tmp_path, "c.txt", "different body")

    ida = load_transcript(str(a)).doc_id.rpartition("-")[2]
    idb = load_transcript(str(b)).doc_id.rpartition("-")[2]
    idc = load_transcript(str(c)).doc_id.rpartition("-")[2]

    assert ida == idb
    assert ida != idc


def test_rejects_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_transcript(str(tmp_path / "nope.txt"))


def test_rejects_unsupported_extension(tmp_path):
    p = _write(tmp_path, "interview.rtf", "not a supported format")
    with pytest.raises(ValueError, match=r"\.txt.*\.docx.*\.pdf"):
        load_transcript(str(p))


def test_rejects_empty_or_whitespace_only(tmp_path):
    p = _write(tmp_path, "empty.txt", "   \n\n  ")
    with pytest.raises(ValueError, match="empty"):
        load_transcript(str(p))


def test_rejects_non_utf8_bytes(tmp_path):
    p = tmp_path / "latin.txt"
    p.write_bytes("café habitué".encode("latin-1"))
    with pytest.raises(ValueError, match="UTF-8"):
        load_transcript(str(p))


def test_loads_docx_joining_paragraphs_with_newlines(tmp_path):
    p = _write_docx(
        tmp_path,
        "interview.docx",
        ["MRS. DOE: I was born in 1931.", "INTERVIEWER: Where?"],
    )

    t = load_transcript(str(p))

    assert isinstance(t, Transcript)
    assert t.text == "MRS. DOE: I was born in 1931.\nINTERVIEWER: Where?"
    assert t.path == str(p)


def test_docx_doc_id_uses_stem_and_content_hash(tmp_path):
    p = _write_docx(tmp_path, "session.docx", ["hello"])

    t = load_transcript(str(p))

    stem, sep, digest = t.doc_id.rpartition("-")
    assert stem == "session" and sep == "-"
    assert len(digest) == 8 and all(c in "0123456789abcdef" for c in digest)


def test_docx_skips_empty_paragraphs(tmp_path):
    p = _write_docx(tmp_path, "interview.docx", ["first line", "", "second line"])

    t = load_transcript(str(p))

    assert t.text == "first line\nsecond line"


def test_rejects_empty_docx(tmp_path):
    p = _write_docx(tmp_path, "empty.docx", [])

    with pytest.raises(ValueError, match="empty"):
        load_transcript(str(p))


def test_rejects_corrupt_docx(tmp_path):
    p = _write(tmp_path, "corrupt.docx", "this is not a real docx zip")

    with pytest.raises(ValueError, match="docx"):
        load_transcript(str(p))


def test_loads_pdf_joining_page_text(tmp_path):
    p = _write_pdf(tmp_path, "interview.pdf", ["MRS. DOE: I was born in 1931."])

    t = load_transcript(str(p))

    assert isinstance(t, Transcript)
    assert "MRS. DOE: I was born in 1931." in t.text
    assert t.path == str(p)


def test_pdf_doc_id_uses_stem_and_content_hash(tmp_path):
    p = _write_pdf(tmp_path, "session.pdf", ["hello"])

    t = load_transcript(str(p))

    stem, sep, digest = t.doc_id.rpartition("-")
    assert stem == "session" and sep == "-"
    assert len(digest) == 8 and all(c in "0123456789abcdef" for c in digest)


def test_rejects_empty_pdf_text(tmp_path):
    p = _write_pdf(tmp_path, "empty.pdf", [])

    with pytest.raises(ValueError, match="empty"):
        load_transcript(str(p))


def test_rejects_corrupt_pdf(tmp_path):
    p = _write(tmp_path, "corrupt.pdf", "this is not a real pdf")

    with pytest.raises(ValueError, match="pdf"):
        load_transcript(str(p))
