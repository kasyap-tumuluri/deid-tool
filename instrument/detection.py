"""Detection orchestration over the pinned v2.1 pipeline.

Runs the frozen detectors exactly as the pipeline defines them:
  * ``detect`` on the whole document (frozen behaviour; spaCy handles long text),
  * ``detect_llm`` driven per frozen ``chunk()`` so long transcripts get live
    progress; each chunk fits the model budget, so ``detect_llm(chunk_text)``
    is a single model call and the per-chunk drive is byte-identical to the
    frozen internal loop (same chunker, same exact-offset de-dup).

No detection logic lives here — only orchestration, merging, and a local JSON
cache so a reviewed document never pays for inference twice.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Iterable, Optional

from instrument.ingest import Transcript

CACHE_SUFFIX = ".detections.json"


@dataclass(frozen=True)
class Highlight:
    """One reviewable span; identical (start, end) spans are merged."""

    start: int
    end: int
    text: str
    types: tuple
    sources: tuple


@dataclass(frozen=True)
class DetectionRun:
    doc_id: str
    text_sha256: str
    detected_at: str
    direct_seconds: float
    llm_seconds: float
    llm_chunks: int
    highlights: tuple


def merge_spans(spans: Iterable) -> tuple:
    """Merge pipeline spans into Highlights: exact (start, end) matches collapse,
    unioning their types and sources; overlapping-but-distinct spans stay separate."""
    grouped = {}
    for s in spans:
        key = (s.start, s.end)
        types, sources, text = grouped.get(key, (set(), set(), s.text))
        grouped[key] = (types | {s.type}, sources | {s.source}, text)

    return tuple(
        Highlight(start, end, text, tuple(sorted(types)), tuple(sorted(sources)))
        for (start, end), (types, sources, text) in sorted(grouped.items())
    )


@dataclass(frozen=True)
class _DocSpan:
    start: int
    end: int
    text: str
    type: str
    source: str


def run_detection(
    transcript: Transcript,
    *,
    detect_fn: Optional[Callable] = None,
    detect_llm_fn: Optional[Callable] = None,
    chunk_fn: Optional[Callable] = None,
    progress: Optional[Callable[[int, int], None]] = None,
) -> DetectionRun:
    """Run both frozen detectors and merge their spans into review highlights.

    ``progress(done, total)`` is called after each LLM chunk so long documents
    show liveness (charter: progress/latency handling is in scope).
    """
    filter_quasi_fn = None
    if detect_fn is None or detect_llm_fn is None or chunk_fn is None:
        import pipeline_shim as ps  # lazy: pulls spaCy + model only when real

        detect_fn = detect_fn or ps.detect
        detect_llm_fn = detect_llm_fn or ps.detect_llm
        chunk_fn = chunk_fn or ps.chunk
        filter_quasi_fn = ps.filter_quasi

    text = transcript.text

    t0 = time.monotonic()
    direct_spans = list(detect_fn(text))
    direct_seconds = time.monotonic() - t0

    chunks = list(chunk_fn(text))
    llm_spans = []
    seen = set()
    t0 = time.monotonic()
    for i, (offset, chunk_text) in enumerate(chunks):
        for span in detect_llm_fn(chunk_text):
            start, end = span.start + offset, span.end + offset
            if (start, end) in seen:
                continue  # overlap duplicate — same exact-offset de-dup as frozen detect_llm
            seen.add((start, end))
            llm_spans.append(_DocSpan(start, end, span.text, span.type, span.source))
        if progress is not None:
            progress(i + 1, len(chunks))
    llm_seconds = time.monotonic() - t0

    # Safe Harbor QUASI keep-filter (pinned pipeline rule; wired here because the
    # direct+llm merge is the only point that has BOTH span sets). Drops llm QUASI
    # spans that carry no direct identifier. The RULE lives in vendor/pipeline
    # (quasi_filter.filter_quasi) — this is orchestration only. Skipped on the fake
    # detector path (custom detect_fn), where filter_quasi_fn is None.
    if filter_quasi_fn is not None:
        llm_spans = list(filter_quasi_fn(llm_spans, direct_spans))

    return DetectionRun(
        doc_id=transcript.doc_id,
        text_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        detected_at=datetime.now(timezone.utc).isoformat(),
        direct_seconds=round(direct_seconds, 3),
        llm_seconds=round(llm_seconds, 3),
        llm_chunks=len(chunks),
        highlights=merge_spans(direct_spans + llm_spans),
    )


def _cache_path(transcript: Transcript, output_dir: str) -> str:
    return os.path.join(output_dir, f"{transcript.doc_id}{CACHE_SUFFIX}")


def save_run(run: DetectionRun, transcript: Transcript, *, output_dir: str) -> str:
    """Persist a detection run as local JSON; returns the file path."""
    os.makedirs(output_dir, exist_ok=True)
    path = _cache_path(transcript, output_dir)
    payload = {
        "doc_id": run.doc_id,
        "text_sha256": run.text_sha256,
        "detected_at": run.detected_at,
        "direct_seconds": run.direct_seconds,
        "llm_seconds": run.llm_seconds,
        "llm_chunks": run.llm_chunks,
        "highlights": [
            {"start": h.start, "end": h.end, "text": h.text, "types": list(h.types), "sources": list(h.sources)}
            for h in run.highlights
        ],
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return path


def load_run(transcript: Transcript, *, output_dir: str) -> Optional[DetectionRun]:
    """Load a cached run for this exact transcript content; None if unusable.

    Unusable means absent, stale (content changed), corrupt (an interrupted
    write), or written by an older schema. All of those resolve the same way —
    re-detect — so none of them should surface as a traceback: the cache is an
    optimisation, never a source of truth.
    """
    path = _cache_path(transcript, output_dir)
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            payload = json.load(f)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None

    text_sha = hashlib.sha256(transcript.text.encode("utf-8")).hexdigest()
    if not isinstance(payload, dict) or payload.get("text_sha256") != text_sha:
        return None  # transcript content changed since this cache was written

    try:
        return _run_from_payload(payload)
    except (KeyError, TypeError):
        return None  # written by an older/different schema


def _run_from_payload(payload: dict) -> DetectionRun:
    return DetectionRun(
        doc_id=payload["doc_id"],
        text_sha256=payload["text_sha256"],
        detected_at=payload["detected_at"],
        direct_seconds=payload["direct_seconds"],
        llm_seconds=payload["llm_seconds"],
        llm_chunks=payload["llm_chunks"],
        highlights=tuple(
            Highlight(h["start"], h["end"], h["text"], tuple(h["types"]), tuple(h["sources"]))
            for h in payload["highlights"]
        ),
    )
