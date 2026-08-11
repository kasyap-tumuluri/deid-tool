"""Resume a partially-reviewed session from its saved report.

A quit-early review writes a partial report (instrument.metrics); this module
rebuilds the ReviewState from the latest such report so the reviewer continues
at the next undecided highlight instead of re-reviewing from zero. Re-review
would also contaminate the timing measurement with repeat exposures.

Every prior decision is validated against the current detection cache (span
offsets and text must match), so a report from a stale or different detection
run can never silently attach to the wrong highlights.
"""
from __future__ import annotations

import glob
import json
import os
from typing import Optional, Sequence

from instrument.detection import Highlight
from instrument.session import Decision, ReviewState, resume_session


def latest_report_path(doc_id: str, *, output_dir: str) -> Optional[str]:
    """Newest saved review report for the document, or None.

    Report filenames embed a fixed-width UTC timestamp (metrics.write_report),
    and that writer never reuses a stamp, so the lexicographically greatest path
    is always the most recent.
    """
    paths = glob.glob(os.path.join(output_dir, f"{doc_id}.review-*.json"))
    return max(paths) if paths else None


def state_from_report(report: dict, highlights: Sequence[Highlight]) -> ReviewState:
    """Rebuild the session state recorded in a report, validated against the
    current highlights. Raises ValueError if they do not correspond."""
    total = report["totals"]["highlights"]
    if total != len(highlights):
        raise ValueError(
            f"report has {total} highlights but detection cache has {len(highlights)}"
        )

    decisions = []
    for saved in report["decisions"]:
        h = highlights[saved["index"]]
        if (saved["start"], saved["end"], saved["text"]) != (h.start, h.end, h.text):
            raise ValueError(
                f"decision {saved['index']} does not match the cached highlight "
                f"(report span {saved['start']}-{saved['end']} {saved['text']!r}); "
                "the report is from a different detection run"
            )
        decisions.append(
            Decision(index=saved["index"], verdict=saved["verdict"], seconds=saved["seconds"])
        )
    return resume_session(total=total, decisions=tuple(decisions))


def load_resume_state(
    doc_id: str, highlights: Sequence[Highlight], *, output_dir: str
) -> Optional[ReviewState]:
    """State from the latest saved report, or None if no report exists."""
    path = latest_report_path(doc_id, output_dir=output_dir)
    if path is None:
        return None
    with open(path, "r", encoding="utf-8") as f:
        report = json.load(f)
    return state_from_report(report, highlights)
