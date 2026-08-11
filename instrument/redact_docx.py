"""Redaction output for .docx transcripts — a .docx in, a .docx out.

`instrument.redact` flattens to plain text, which is right for a .txt source but
throws away the document a researcher actually handed over. Here the redacted
transcript keeps its paragraphs and per-run formatting, so the de-identified copy
is still an archivable document.

The offset trap: review offsets index the DERIVED text that `instrument.ingest`
built ("\n".join of non-blank paragraphs), while python-docx stores a paragraph's
text in formatting *runs* that a single detected span can straddle. So the
mapping is derived offset -> paragraph -> run, and it must mirror ingest's join
rule exactly or every offset after the first blank paragraph is wrong.

The mapping/splicing functions are pure and unit-tested; only `write_redacted_docx`
touches the filesystem. It reads a fresh Document and writes a NEW file — the
source is never modified. Local file I/O only, no network (ABSOLUTE RULE).
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Dict, Sequence, Tuple

import docx

from instrument.redact import RedactionSpan

REDACTED_DOCX_SUFFIX = ".redacted.docx"

LocalSpan = Tuple[int, int, str]  # (start, end, label), paragraph-local offsets


@dataclass(frozen=True)
class ParagraphWindow:
    """A paragraph's [start, end) span in the derived text.

    ``index`` addresses ``document.paragraphs`` — including the blank paragraphs
    the derived text skips — so the writer edits the paragraph the offsets
    actually came from.
    """

    index: int
    start: int
    end: int


def derived_text(paragraph_texts: Sequence[str]) -> str:
    """The text ingest would have produced: non-blank paragraphs joined by newline.

    Must stay identical to ``instrument.ingest._read_docx`` — it is the string the
    review offsets index.
    """
    return "\n".join(t for t in paragraph_texts if t.strip())


def paragraph_windows(paragraph_texts: Sequence[str]) -> Tuple[ParagraphWindow, ...]:
    """Where each non-blank paragraph lives in the derived text."""
    windows = []
    cursor = 0
    for index, text in enumerate(paragraph_texts):
        if not text.strip():
            continue  # skipped by ingest, so it occupies no derived offsets
        windows.append(ParagraphWindow(index=index, start=cursor, end=cursor + len(text)))
        cursor += len(text) + 1  # +1 for the joining newline
    return tuple(windows)


def split_spans_by_paragraph(
    spans: Sequence[RedactionSpan], windows: Sequence[ParagraphWindow]
) -> Dict[int, Tuple[LocalSpan, ...]]:
    """Global derived-text spans -> paragraph-local spans, keyed by paragraph index.

    A span that straddles a paragraph boundary is clipped into each paragraph it
    touches, so both halves get redacted. Paragraphs with no spans are absent.
    """
    by_paragraph: Dict[int, list] = {}
    for span in spans:
        for window in windows:
            start = max(span.start, window.start)
            end = min(span.end, window.end)
            if start >= end:
                continue
            local = (start - window.start, end - window.start, span.label)
            by_paragraph.setdefault(window.index, []).append(local)
    return {
        index: tuple(sorted(locals_, key=lambda s: s[0]))
        for index, locals_ in by_paragraph.items()
    }


def apply_spans_to_runs(
    run_texts: Sequence[str], spans: Sequence[LocalSpan]
) -> Tuple[str, ...]:
    """Replace each paragraph-local span across the runs it covers.

    The label lands in the FIRST run the span touches (keeping that run's
    formatting); later covered runs simply lose the covered characters. Spans are
    applied right-to-left so earlier offsets stay valid without recomputing.
    """
    total = sum(len(r) for r in run_texts)
    for start, end, _ in spans:
        if not (0 <= start <= end <= total):
            raise ValueError(
                f"span {start}-{end} out of bounds for paragraph of length {total}"
            )

    out = tuple(run_texts)
    for start, end, label in sorted(spans, key=lambda s: s[0], reverse=True):
        out = _splice_runs(out, start, end, label)
    return out


def _splice_runs(run_texts: Tuple[str, ...], start: int, end: int, label: str) -> Tuple[str, ...]:
    """One span applied across runs; returns a new tuple (no mutation)."""
    spliced = []
    cursor = 0
    placed = False
    for text in run_texts:
        run_start, run_end = cursor, cursor + len(text)
        cursor = run_end
        overlap_start = max(start, run_start)
        overlap_end = min(end, run_end)
        if overlap_start >= overlap_end:
            spliced.append(text)
            continue
        head = text[: overlap_start - run_start]
        tail = text[overlap_end - run_start :]
        spliced.append(head + (label if not placed else "") + tail)
        placed = True
    return tuple(spliced)


def write_redacted_docx(
    source_path: str,
    doc_id: str,
    spans: Sequence[RedactionSpan],
    *,
    output_dir: str,
    expected_text: str,
) -> str:
    """Write a de-identified .docx beside the report; returns the path.

    ``expected_text`` is the transcript the review was scored against. If the
    document on disk no longer derives to it, the offsets are stale and we refuse
    rather than splice the wrong characters.
    """
    document = docx.Document(source_path)
    paragraph_texts = [p.text for p in document.paragraphs]

    actual = derived_text(paragraph_texts)
    if actual != expected_text:
        raise ValueError(
            f"{source_path!r} no longer matches the reviewed transcript "
            f"({len(actual)} chars vs {len(expected_text)} reviewed) — "
            "re-run detection and review before redacting"
        )

    windows = paragraph_windows(paragraph_texts)
    for index, local_spans in split_spans_by_paragraph(spans, windows).items():
        paragraph = document.paragraphs[index]
        run_texts = [r.text for r in paragraph.runs]
        if "".join(run_texts) != paragraph.text:
            raise ValueError(
                f"paragraph {index} holds text outside its runs (e.g. a hyperlink); "
                "refusing to redact it rather than risk mis-splicing"
            )
        for run, new_text in zip(paragraph.runs, apply_spans_to_runs(run_texts, local_spans)):
            if run.text != new_text:
                run.text = new_text

    os.makedirs(output_dir, exist_ok=True)
    path = os.path.join(output_dir, f"{doc_id}{REDACTED_DOCX_SUFFIX}")
    document.save(path)
    return path
