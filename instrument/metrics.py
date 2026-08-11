"""The DECISION GATE report: dismissal rate, breakdowns, local JSON log.

The dismissal rate here IS the false-positive-rate measurement the charter
gates the product on. Telemetry stays local (ABSOLUTE RULE) — this module
writes only to a local directory, which is gitignored.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from statistics import mean, median
from typing import Optional, Sequence

from instrument.detection import Highlight
from instrument.session import DISMISS, KEEP, ReviewState

# Charter: false-positive rate on real interview text must be <= 40% of shown
# highlights. Fixed before any UI existed — do not renegotiate here.
FP_GATE = 0.40


def _bucket(shown: int, kept: int, dismissed: int) -> dict:
    return {
        "shown": shown,
        "kept": kept,
        "dismissed": dismissed,
        "dismissal_rate": round(dismissed / shown, 4) if shown else 0.0,
    }


def _breakdown(highlights: Sequence[Highlight], state: ReviewState, key_fn) -> dict:
    """Per-key shown/kept/dismissed counts; a multi-key highlight counts toward
    every key it carries (a dismissal indicts each contributing source/type)."""
    counts = {}
    for decision in state.decisions:
        for key in key_fn(highlights[decision.index]):
            shown, kept, dismissed = counts.get(key, (0, 0, 0))
            counts[key] = (
                shown + 1,
                kept + (decision.verdict == KEEP),
                dismissed + (decision.verdict == DISMISS),
            )
    return {key: _bucket(*vals) for key, vals in sorted(counts.items())}


def build_report(
    *,
    doc_id: str,
    doc_path: str,
    doc_chars: int,
    highlights: Sequence[Highlight],
    state: ReviewState,
    detection_meta: dict,
) -> dict:
    """Assemble the per-document measurement record (charter DECISION GATE)."""
    keeps = sum(1 for d in state.decisions if d.verdict == KEEP)
    dismisses = sum(1 for d in state.decisions if d.verdict == DISMISS)
    reviewed = len(state.decisions)
    seconds = [d.seconds for d in state.decisions]
    dismissal_rate = round(dismisses / reviewed, 4) if reviewed else 0.0

    return {
        "doc": {"doc_id": doc_id, "path": doc_path, "chars": doc_chars},
        "reviewed_at": datetime.now(timezone.utc).isoformat(),
        "complete": reviewed >= state.total,
        "totals": {
            "highlights": state.total,
            "keeps": keeps,
            "dismisses": dismisses,
            "dismissal_rate": dismissal_rate,
        },
        "gate": {"threshold": FP_GATE, "exceeded": dismissal_rate > FP_GATE},
        "per_source": _breakdown(highlights, state, lambda h: h.sources),
        "per_type": _breakdown(highlights, state, lambda h: h.types),
        "timing": {
            "review_seconds_total": round(sum(seconds), 3),
            "seconds_per_highlight_mean": round(mean(seconds), 3) if seconds else 0.0,
            "seconds_per_highlight_median": round(median(seconds), 3) if seconds else 0.0,
        },
        "detection": detection_meta,
        "decisions": [
            {
                "index": d.index,
                "verdict": d.verdict,
                "seconds": round(d.seconds, 3),
                "start": highlights[d.index].start,
                "end": highlights[d.index].end,
                "text": highlights[d.index].text,
                "types": list(highlights[d.index].types),
                "sources": list(highlights[d.index].sources),
            }
            for d in state.decisions
        ],
    }


# Fixed-width UTC stamp, microsecond resolution. Fixed width matters: it is what
# makes lexicographic filename order equal chronological order, which
# resume.latest_report_path relies on when it picks the newest report by max().
REPORT_STAMP_FORMAT = "%Y%m%dT%H%M%S%fZ"


def _report_path(output_dir: str, doc_id: str, when: datetime) -> str:
    return os.path.join(output_dir, f"{doc_id}.review-{when.strftime(REPORT_STAMP_FORMAT)}.json")


def write_report(report: dict, *, output_dir: str, now: Optional[datetime] = None) -> str:
    """Write the report as local JSON; returns the file path.

    A report is measurement data, so an existing one is never overwritten: if the
    stamp is already taken, the filename advances by a microsecond until it is
    free. That keeps every report both unique AND in chronological filename order
    (second-resolution stamps silently clobbered a same-second predecessor).

    The filename is an ordering key, not the record of when the review happened —
    the authoritative time is ``reviewed_at`` in the body. ``now`` is injectable so
    the path is deterministic in tests.
    """
    os.makedirs(output_dir, exist_ok=True)
    doc_id = report["doc"]["doc_id"]
    when = now or datetime.now(timezone.utc)

    path = _report_path(output_dir, doc_id, when)
    while os.path.exists(path):
        when += timedelta(microseconds=1)
        path = _report_path(output_dir, doc_id, when)

    with open(path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    return path
