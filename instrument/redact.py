"""Redaction output: a de-identified transcript from a COMPLETED review.

The human decides in review; this consumes only the KEEP verdicts — the spans
the reviewer CONFIRMED are identifiers — and replaces each with a type-tagged
placeholder (``[NAME]``, ``[DATE]``, ...). DISMISS spans, judged noise by the
reviewer, are left in the text untouched. Nothing here runs a detector or touches
the network: it splices local text and writes a local file (ABSOLUTE RULE).
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Sequence

from instrument.session import KEEP

REDACTED_SUFFIX = ".redacted.txt"
_FALLBACK_LABEL = "REDACTED"


@dataclass(frozen=True)
class RedactionSpan:
    """A resolved region to replace: [start, end) of the original text -> label."""

    start: int
    end: int
    label: str


def _label(types: Sequence[str]) -> str:
    """Placeholder for a kept span: its types, bracketed. A merged multi-type
    highlight joins its types with ``+`` (e.g. ``[DATE+QUASI]``); an untyped span
    falls back to ``[REDACTED]``."""
    kinds = "+".join(sorted(t for t in types if t)) or _FALLBACK_LABEL
    return f"[{kinds}]"


def spans_from_decisions(decisions: Sequence[dict]) -> tuple:
    """KEEP decisions -> non-overlapping RedactionSpans, in document order.

    Overlapping kept spans are merged into one region (types unioned) so the
    output never double-redacts or corrupts offsets. Adjacent-but-distinct spans
    (``end == next start``) stay separate. DISMISS decisions are ignored.
    """
    kept = sorted(
        (
            (int(d["start"]), int(d["end"]), tuple(d.get("types", ())))
            for d in decisions
            if d.get("verdict") == KEEP
        ),
        key=lambda s: (s[0], s[1]),
    )

    merged: list = []
    for start, end, types in kept:
        if merged and start < merged[-1][1]:  # true overlap with the open region
            prev_start, prev_end, prev_types = merged[-1]
            merged[-1] = (
                prev_start,
                max(prev_end, end),
                tuple(sorted(set(prev_types) | set(types))),
            )
        else:
            merged.append((start, end, tuple(types)))

    return tuple(RedactionSpan(s, e, _label(t)) for s, e, t in merged)


def redact_text(text: str, spans: Sequence[RedactionSpan]) -> str:
    """Replace each span [start, end) of ``text`` with its label.

    Spans index the ORIGINAL text; splicing right-to-left keeps every remaining
    offset valid without recomputing. Callers pass non-overlapping spans
    (see ``spans_from_decisions``)."""
    out = text
    for span in sorted(spans, key=lambda s: s.start, reverse=True):
        if not (0 <= span.start <= span.end <= len(text)):
            raise ValueError(
                f"span {span.start}-{span.end} out of bounds for text of length {len(text)}"
            )
        out = out[: span.start] + span.label + out[span.end :]
    return out


def redact_report(report: dict, text: str) -> str:
    """De-identified text for a completed review report against its transcript.

    Each KEEP decision's recorded text is verified against the live transcript
    slice first, so a report from a stale or different detection run is refused
    rather than silently mis-redacting."""
    for d in report.get("decisions", ()):
        if d.get("verdict") != KEEP:
            continue
        start, end, recorded = int(d["start"]), int(d["end"]), d.get("text", "")
        if text[start:end] != recorded:
            raise ValueError(
                f"report decision {d.get('index')} text {recorded!r} does not match "
                f"transcript slice {text[start:end]!r} — the report is from a different run"
            )
    return redact_text(text, spans_from_decisions(report.get("decisions", ())))


def write_redacted(redacted: str, doc_id: str, *, output_dir: str) -> str:
    """Write the de-identified transcript as local plain text; returns the path."""
    os.makedirs(output_dir, exist_ok=True)
    path = os.path.join(output_dir, f"{doc_id}{REDACTED_SUFFIX}")
    with open(path, "w", encoding="utf-8") as f:
        f.write(redacted)
    return path
