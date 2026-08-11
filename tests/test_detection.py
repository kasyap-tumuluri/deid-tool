"""Tests for detection orchestration: merge, chunked LLM drive, cache round-trip.

The frozen detectors are injected as fakes here — unit tests must not depend on
spaCy inference or a running Ollama. The real wiring is exercised by the CLI.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

import pytest

from instrument.detection import (
    DetectionRun,
    Highlight,
    load_run,
    merge_spans,
    run_detection,
    save_run,
)
from instrument.ingest import Transcript


@dataclass(frozen=True)
class FakeSpan:
    """Mirrors the frozen pipeline's Span fields."""

    start: int
    end: int
    text: str
    type: str
    source: str


def _transcript(text: str) -> Transcript:
    return Transcript(path="/x/doc.txt", doc_id="doc-deadbeef", text=text)


# --- merge_spans -----------------------------------------------------------


def test_merge_unions_types_and_sources_on_identical_span():
    spans = [
        FakeSpan(48, 58, "2024-03-01", "DATE", "spacy:DATE"),
        FakeSpan(48, 58, "2024-03-01", "DATE", "regex:DATE"),
    ]

    merged = merge_spans(spans)

    assert len(merged) == 1
    h = merged[0]
    assert (h.start, h.end) == (48, 58)
    assert h.types == ("DATE",)
    assert h.sources == ("regex:DATE", "spacy:DATE")


def test_merge_keeps_overlapping_but_distinct_spans_separate():
    spans = [FakeSpan(0, 10, "0123456789", "ID", "regex:ID"), FakeSpan(5, 15, "56789abcde", "NAME", "spacy:PERSON")]

    merged = merge_spans(spans)

    assert [(h.start, h.end) for h in merged] == [(0, 10), (5, 15)]


def test_merge_sorts_by_position():
    spans = [FakeSpan(30, 44, "b", "PHONE", "regex:PHONE"), FakeSpan(4, 17, "a", "NAME", "spacy:PERSON")]

    merged = merge_spans(spans)

    assert [h.start for h in merged] == [4, 30]


# --- run_detection ---------------------------------------------------------


def test_runs_direct_on_whole_text_and_llm_per_chunk_with_offset_shift():
    text = "A" * 30
    calls = {"direct": [], "llm": []}

    def fake_detect(t):
        calls["direct"].append(t)
        return [FakeSpan(0, 1, "A", "NAME", "spacy:PERSON")]

    def fake_chunk(t):
        return [(0, t[:20]), (10, t[10:])]

    def fake_llm(t):
        calls["llm"].append(t)
        return [FakeSpan(2, 4, t[2:4], "QUASI", "llm:test")]

    run = run_detection(
        _transcript(text), detect_fn=fake_detect, detect_llm_fn=fake_llm, chunk_fn=fake_chunk
    )

    assert calls["direct"] == [text]  # whole document, frozen behaviour
    assert len(calls["llm"]) == 2  # one call per chunk
    starts = [(h.start, h.end) for h in run.highlights]
    assert (0, 1) in starts  # direct
    assert (2, 4) in starts  # llm chunk 1 (offset 0)
    assert (12, 14) in starts  # llm chunk 2 shifted by offset 10
    assert run.llm_chunks == 2


def test_llm_duplicates_from_overlap_collapse_by_exact_offsets():
    text = "B" * 30

    def fake_chunk(t):
        return [(0, t[:20]), (5, t[5:])]

    def fake_llm(t):
        # Both chunks report the same document region: (10, 12).
        if len(t) == 20:
            return [FakeSpan(10, 12, t[10:12], "QUASI", "llm:test")]
        return [FakeSpan(5, 7, t[5:7], "QUASI", "llm:test")]

    run = run_detection(
        _transcript(text), detect_fn=lambda t: [], detect_llm_fn=fake_llm, chunk_fn=fake_chunk
    )

    assert [(h.start, h.end) for h in run.highlights] == [(10, 12)]


def test_progress_callback_reports_each_chunk():
    seen = []

    def fake_chunk(t):
        return [(0, t), (0, t)]

    run_detection(
        _transcript("hello"),
        detect_fn=lambda t: [],
        detect_llm_fn=lambda t: [],
        chunk_fn=fake_chunk,
        progress=lambda done, total: seen.append((done, total)),
    )

    assert seen == [(1, 2), (2, 2)]


# --- cache round-trip ------------------------------------------------------


def test_save_and_load_run_round_trips(tmp_path):
    t = _transcript("round trip body")
    run = run_detection(
        t,
        detect_fn=lambda x: [FakeSpan(0, 5, "round", "NAME", "spacy:PERSON")],
        detect_llm_fn=lambda x: [],
        chunk_fn=lambda x: [(0, x)],
    )

    path = save_run(run, t, output_dir=str(tmp_path))
    loaded = load_run(t, output_dir=str(tmp_path))

    assert path.endswith(".detections.json")
    assert isinstance(loaded, DetectionRun)
    assert loaded.highlights == run.highlights
    assert loaded.highlights[0] == Highlight(0, 5, "round", ("NAME",), ("spacy:PERSON",))


def test_load_run_returns_none_when_absent_or_stale(tmp_path):
    t = _transcript("original body")
    run = run_detection(t, detect_fn=lambda x: [], detect_llm_fn=lambda x: [], chunk_fn=lambda x: [(0, x)])
    save_run(run, t, output_dir=str(tmp_path))

    assert load_run(_transcript("no cache yet"), output_dir=str(tmp_path)) is None

    stale = Transcript(path=t.path, doc_id=t.doc_id, text="content changed since cache")
    assert load_run(stale, output_dir=str(tmp_path)) is None


# --- an unusable cache means re-detect, not a traceback -------------------------


def _cache(tmp_path, transcript, body: str):
    path = tmp_path / f"{transcript.doc_id}.detections.json"
    path.write_text(body, encoding="utf-8")
    return path


def test_load_run_returns_none_for_a_corrupt_cache(tmp_path):
    # A cache half-written by an interrupted save must not brick the document:
    # treat it as unusable and re-detect.
    t = Transcript(path="x.txt", doc_id="doc-abc123", text="hello")
    _cache(tmp_path, t, '{"doc_id": "doc-abc1')

    assert load_run(t, output_dir=str(tmp_path)) is None


def test_load_run_returns_none_for_a_cache_missing_fields(tmp_path):
    # Schema drift from an older build: valid JSON, wrong shape.
    t = Transcript(path="x.txt", doc_id="doc-abc123", text="hello")
    sha = hashlib.sha256(b"hello").hexdigest()
    _cache(tmp_path, t, json.dumps({"text_sha256": sha}))

    assert load_run(t, output_dir=str(tmp_path)) is None
