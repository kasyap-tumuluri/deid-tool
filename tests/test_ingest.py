"""Tests for transcript ingestion (plain .txt only, validated at the boundary)."""
from __future__ import annotations

import pytest

from instrument.ingest import Transcript, load_transcript


def _write(tmp_path, name: str, body: str, encoding: str = "utf-8"):
    p = tmp_path / name
    p.write_bytes(body.encode(encoding))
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


def test_rejects_non_txt_extension(tmp_path):
    p = _write(tmp_path, "interview.docx", "not really a docx")
    with pytest.raises(ValueError, match=r"\.txt"):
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
