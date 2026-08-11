"""Tests for instrument.redact_docx — de-identified .docx output.

A .docx transcript must come back as a .docx, not a flattened .txt: paragraph
structure and per-run formatting survive redaction. The offset trap is that
review offsets index the DERIVED text (ingest's "\n".join of non-empty
paragraphs), while python-docx stores text in formatting runs that one span
can straddle. All local, no network.
"""
from __future__ import annotations

import pytest
from docx import Document

from instrument.redact import RedactionSpan
from instrument.redact_docx import (
    ParagraphWindow,
    apply_spans_to_runs,
    derived_text,
    paragraph_windows,
    split_spans_by_paragraph,
    write_redacted_docx,
)


# --- derived_text / paragraph_windows: mirror ingest exactly --------------------

def test_derived_text_matches_ingest_join_rule():
    # ingest._read_docx keeps only non-blank paragraphs and joins with "\n".
    texts = ["First line", "   ", "", "Second line"]
    assert derived_text(texts) == "First line\nSecond line"


def test_paragraph_windows_skip_blanks_and_account_for_newline():
    texts = ["abc", "", "de"]
    windows = paragraph_windows(texts)

    # "abc\nde" -> abc is [0,3); de is [4,6). The blank paragraph is absent.
    assert windows == (
        ParagraphWindow(index=0, start=0, end=3),
        ParagraphWindow(index=2, start=4, end=6),
    )


def test_paragraph_windows_indices_point_at_original_paragraphs():
    # Index must address document.paragraphs (including the blanks), or the
    # writer edits the wrong paragraph.
    texts = ["", "only real one"]
    assert paragraph_windows(texts) == (ParagraphWindow(index=1, start=0, end=13),)


def test_windows_are_consistent_with_derived_text():
    texts = ["Alice spoke", "", "Bob replied in 1990"]
    text = derived_text(texts)
    for w in paragraph_windows(texts):
        assert text[w.start : w.end] == texts[w.index]


# --- split_spans_by_paragraph: global offsets -> paragraph-local ----------------

def test_span_maps_into_its_paragraph_local_offsets():
    texts = ["Hi Alice", "", "Bye Bob"]  # derived: "Hi Alice\nBye Bob"
    windows = paragraph_windows(texts)
    spans = (RedactionSpan(3, 8, "[NAME]"), RedactionSpan(13, 16, "[NAME]"))

    by_para = split_spans_by_paragraph(spans, windows)

    assert by_para[0] == ((3, 8, "[NAME]"),)   # "Alice" local to paragraph 0
    assert by_para[2] == ((4, 7, "[NAME]"),)   # "Bob" local to paragraph 2


def test_span_straddling_a_paragraph_boundary_splits_into_both():
    texts = ["Alice", "Bob"]  # derived: "Alice\nBob"; span 3-7 crosses the "\n"
    windows = paragraph_windows(texts)

    by_para = split_spans_by_paragraph((RedactionSpan(3, 7, "[NAME]"),), windows)

    assert by_para[0] == ((3, 5, "[NAME]"),)
    assert by_para[1] == ((0, 1, "[NAME]"),)


def test_paragraphs_without_spans_are_absent():
    texts = ["Alice", "untouched"]
    windows = paragraph_windows(texts)
    by_para = split_spans_by_paragraph((RedactionSpan(0, 5, "[NAME]"),), windows)
    assert 1 not in by_para


# --- apply_spans_to_runs: the run-straddling core -------------------------------

def test_span_inside_one_run_is_replaced_in_place():
    runs = ["Hi Alice."]
    assert apply_spans_to_runs(runs, ((3, 8, "[NAME]"),)) == ("Hi [NAME].",)


def test_span_straddling_runs_puts_label_in_first_and_clears_rest():
    # "Ali" | "ce spoke" — the name crosses the run boundary. The label lands in
    # the first affected run (keeping its formatting); the tail run loses only
    # the covered characters.
    runs = ["Ali", "ce spoke"]
    assert apply_spans_to_runs(runs, ((0, 5, "[NAME]"),)) == ("[NAME]", " spoke")


def test_span_covering_a_whole_middle_run_empties_it():
    runs = ["Meet ", "Alice", " today"]
    assert apply_spans_to_runs(runs, ((5, 10, "[NAME]"),)) == ("Meet ", "[NAME]", " today")


def test_span_spanning_three_runs():
    runs = ["A", "li", "ce!"]
    assert apply_spans_to_runs(runs, ((0, 5, "[NAME]"),)) == ("[NAME]", "", "!")


def test_untouched_runs_keep_their_exact_text():
    runs = ["bold intro ", "Alice", " normal tail"]
    out = apply_spans_to_runs(runs, ((11, 16, "[NAME]"),))
    assert out[0] == "bold intro " and out[2] == " normal tail"


def test_multiple_spans_in_one_paragraph_all_applied():
    runs = ["Alice met Bob"]
    out = apply_spans_to_runs(runs, ((0, 5, "[NAME]"), (10, 13, "[NAME]")))
    assert out == ("[NAME] met [NAME]",)


def test_no_spans_returns_runs_unchanged():
    runs = ["untouched", " text"]
    assert apply_spans_to_runs(runs, ()) == ("untouched", " text")


def test_out_of_bounds_span_raises():
    with pytest.raises(ValueError):
        apply_spans_to_runs(["short"], ((2, 99, "[X]"),))


# --- write_redacted_docx: real .docx round-trip ---------------------------------

def _docx(tmp_path, name, paragraphs):
    p = tmp_path / name
    doc = Document()
    for para in paragraphs:
        doc.add_paragraph(para)
    doc.save(str(p))
    return str(p)


def test_writes_docx_with_kept_spans_replaced(tmp_path):
    src = _docx(tmp_path, "t.docx", ["Alice spoke", "", "Bob replied in 1990"])
    text = derived_text(["Alice spoke", "", "Bob replied in 1990"])
    spans = (RedactionSpan(0, 5, "[NAME]"), RedactionSpan(27, 31, "[DATE]"))

    out = write_redacted_docx(
        src, "doc-abc123", spans, output_dir=str(tmp_path), expected_text=text
    )

    assert out.endswith("doc-abc123.redacted.docx")
    paras = [p.text for p in Document(out).paragraphs]
    assert paras[0] == "[NAME] spoke"
    assert paras[2] == "Bob replied in [DATE]"


def test_source_document_is_never_modified(tmp_path):
    src = _docx(tmp_path, "t.docx", ["Alice spoke"])
    before = open(src, "rb").read()

    write_redacted_docx(
        src, "d", (RedactionSpan(0, 5, "[NAME]"),),
        output_dir=str(tmp_path), expected_text="Alice spoke",
    )

    assert open(src, "rb").read() == before


def test_run_formatting_survives_redaction(tmp_path):
    # A paragraph whose name sits in its own bold run: the surrounding runs must
    # keep their formatting after the splice.
    p = tmp_path / "fmt.docx"
    doc = Document()
    para = doc.add_paragraph()
    para.add_run("Meet ")
    para.add_run("Alice").bold = True
    para.add_run(" today")
    doc.save(str(p))

    out = write_redacted_docx(
        str(p), "d", (RedactionSpan(5, 10, "[NAME]"),),
        output_dir=str(tmp_path), expected_text="Meet Alice today",
    )

    runs = Document(out).paragraphs[0].runs
    assert [r.text for r in runs] == ["Meet ", "[NAME]", " today"]
    assert runs[1].bold is True


def test_refuses_when_document_text_does_not_match_the_review(tmp_path):
    # Guard: the .docx on disk changed since the review was scored. Refuse
    # rather than splice by stale offsets.
    src = _docx(tmp_path, "t.docx", ["Totally different text"])
    with pytest.raises(ValueError):
        write_redacted_docx(
            src, "d", (RedactionSpan(0, 5, "[NAME]"),),
            output_dir=str(tmp_path), expected_text="Alice spoke",
        )
