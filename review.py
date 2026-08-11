"""CLI for the DECISION GATE instrument.

    python review.py detect data/transcripts/foo.txt   # run pipeline, cache highlights
    python review.py review data/transcripts/foo.txt   # review cached highlights (TUI)
    python review.py run    data/transcripts/foo.txt   # detect (cache-aware) + review
    python review.py redact data/transcripts/foo.txt   # write de-identified output from the review
    python review.py verify                             # check the audit trail's chain integrity

Everything reads and writes locally. ABSOLUTE RULE: no transcript text leaves
the machine — detection is spaCy in-process plus Ollama on 127.0.0.1.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time

from instrument.audit import append_event, read_trail, verify_trail
from instrument.detection import DetectionRun, load_run, run_detection, save_run
from instrument.ingest import Transcript, load_transcript
from instrument.metrics import build_report, write_report
from instrument.provenance import pipeline_pin
from instrument.redact import redact_report, spans_from_decisions, write_redacted
from instrument.redact_docx import write_redacted_docx
from instrument.resume import latest_report_path, load_resume_state
from instrument.session import KEEP, ReviewState, is_done

DEFAULT_OUTPUT_DIR = "output"


def _detect(transcript: Transcript, output_dir: str) -> DetectionRun:
    cached = load_run(transcript, output_dir=output_dir)
    if cached is not None:
        print(f"Using cached detections for {transcript.doc_id}")
        return cached

    started = time.monotonic()

    def progress(done: int, total: int) -> None:
        elapsed = time.monotonic() - started
        print(f"\r  LLM chunk {done}/{total} ({elapsed:6.1f}s elapsed)", end="", flush=True)

    print(f"Detecting on {transcript.doc_id} ({len(transcript.text)} chars)…")
    run = run_detection(transcript, progress=progress)
    print()
    path = save_run(run, transcript, output_dir=output_dir)
    append_event(
        output_dir=output_dir,
        event="detect",
        doc_id=transcript.doc_id,
        text_sha256=run.text_sha256,
        details={
            "highlights": len(run.highlights),
            "direct_seconds": run.direct_seconds,
            "llm_seconds": run.llm_seconds,
            "llm_chunks": run.llm_chunks,
            "pipeline_pin": pipeline_pin(),
            "cache_path": path,
        },
    )
    print(
        f"  {len(run.highlights)} highlights"
        f" (direct {run.direct_seconds}s, llm {run.llm_seconds}s over {run.llm_chunks} chunks)"
    )
    print(f"  cached -> {path}")
    return run


def _resume_state(transcript: Transcript, run: DetectionRun, output_dir: str):
    """Prior partial state for --resume, or None to start fresh."""
    try:
        state = load_resume_state(transcript.doc_id, run.highlights, output_dir=output_dir)
    except ValueError as e:
        raise SystemExit(f"error: cannot resume — {e}") from e
    if state is None:
        print("No saved review to resume — starting fresh.")
        return None
    if is_done(state):
        raise SystemExit(
            "error: the latest saved review is already complete — nothing to resume"
        )
    print(f"Resuming at highlight {len(state.decisions) + 1}/{state.total}.")
    return state


def _review(transcript: Transcript, run: DetectionRun, output_dir: str, *, resume: bool) -> int:
    if not run.highlights:
        print("0 highlights — nothing to review; writing an empty report.")
        state, aborted = ReviewState(total=0, decisions=()), False
    else:
        from instrument.tui import run_review  # lazy: curses needs a real terminal

        prior = _resume_state(transcript, run, output_dir) if resume else None
        state, aborted = run_review(transcript, run, prior)

    report = build_report(
        doc_id=transcript.doc_id,
        doc_path=transcript.path,
        doc_chars=len(transcript.text),
        highlights=run.highlights,
        state=state,
        detection_meta={
            "detected_at": run.detected_at,
            "direct_seconds": run.direct_seconds,
            "llm_seconds": run.llm_seconds,
            "llm_chunks": run.llm_chunks,
        },
    )
    path = write_report(report, output_dir=output_dir)

    totals, gate = report["totals"], report["gate"]
    append_event(
        output_dir=output_dir,
        event="review",
        doc_id=transcript.doc_id,
        text_sha256=run.text_sha256,
        details={
            "complete": report["complete"],
            "highlights": totals["highlights"],
            "keeps": totals["keeps"],
            "dismisses": totals["dismisses"],
            "dismissal_rate": totals["dismissal_rate"],
            "gate_exceeded": gate["exceeded"],
            "report_path": path,
            "pipeline_pin": pipeline_pin(),
        },
    )
    print(f"\n{'PARTIAL ' if aborted else ''}review of {transcript.doc_id}:")
    print(f"  highlights {totals['highlights']}  kept {totals['keeps']}  dismissed {totals['dismisses']}")
    print(f"  dismissal rate {totals['dismissal_rate']:.1%}  (gate {gate['threshold']:.0%}: "
          f"{'EXCEEDED' if gate['exceeded'] else 'within'})")
    _print_source_breakdown(report["per_source"])
    print(f"  report -> {path}")
    return 0


def _print_source_breakdown(per_source: dict) -> None:
    """Worst dismissal offenders first — this is what 'cut patterns' acts on."""
    rows = sorted(
        per_source.items(), key=lambda kv: (-kv[1]["dismissal_rate"], -kv[1]["dismissed"])
    )
    if not rows:
        return
    print("  per source (dismissal-heavy first):")
    for source, b in rows:
        print(
            f"    {source:<24} shown {b['shown']:>4}  kept {b['kept']:>4}"
            f"  dismissed {b['dismissed']:>4}  ({b['dismissal_rate']:.1%})"
        )


def _load_complete_report(doc_id: str, output_dir: str):
    """The newest COMPLETE review report, or (None, exit_code) with the reason printed."""
    path = latest_report_path(doc_id, output_dir=output_dir)
    if path is None:
        print("error: no review report for this transcript — run `review` first", file=sys.stderr)
        return None, None
    with open(path, encoding="utf-8") as f:
        report = json.load(f)
    if not report.get("complete"):
        print(
            "error: the latest review is incomplete — finish the review "
            "(`review --resume`) before redacting",
            file=sys.stderr,
        )
        return None, None
    return report, path


def _write_docx_copy(transcript: Transcript, report: dict, output_dir: str) -> str:
    """A .docx source deserves a .docx deliverable — same redactions, structure kept.

    The flat .txt stays the canonical hashed artifact; this is the archivable copy."""
    return write_redacted_docx(
        transcript.path,
        transcript.doc_id,
        spans_from_decisions(report.get("decisions", ())),
        output_dir=output_dir,
        expected_text=transcript.text,
    )


def _redact(transcript: Transcript, output_dir: str) -> int:
    """Write a de-identified transcript from the latest COMPLETE review.

    Only KEEP verdicts (identifiers the human confirmed) are replaced; a partial
    review is refused so nothing ships half-redacted. A .docx source also gets a
    structure-preserving .docx alongside the plain-text output."""
    report, path = _load_complete_report(transcript.doc_id, output_dir)
    if report is None:
        return 2

    try:
        redacted = redact_report(report, transcript.text)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    out = write_redacted(redacted, transcript.doc_id, output_dir=output_dir)
    kept = sum(1 for d in report["decisions"] if d["verdict"] == KEEP)
    details = {
        "kept_spans": kept,
        "output_path": out,
        "output_sha256": hashlib.sha256(redacted.encode("utf-8")).hexdigest(),
        "source_report": path,
        "pipeline_pin": pipeline_pin(),
    }

    docx_error = None
    if transcript.path.lower().endswith(".docx"):
        try:
            details["docx_path"] = _write_docx_copy(transcript, report, output_dir)
        except ValueError as e:
            docx_error = str(e)
            details["docx_error"] = docx_error

    append_event(
        output_dir=output_dir,
        event="redact",
        doc_id=transcript.doc_id,
        text_sha256=hashlib.sha256(transcript.text.encode("utf-8")).hexdigest(),
        details=details,
    )
    print(f"redacted {kept} kept span(s) -> {out}")
    if "docx_path" in details:
        print(f"  structured copy -> {details['docx_path']}")
    if docx_error:
        # The .txt is written and recorded; only the structured copy failed.
        print(f"error: .docx copy failed — {docx_error}", file=sys.stderr)
        return 2
    return 0


def _verify(output_dir: str) -> int:
    """Report audit-trail integrity for a run (chain intact / tampered)."""
    ok, reason = verify_trail(output_dir)  # never raises; a corrupt line is a verdict
    try:
        print(f"audit trail: {len(read_trail(output_dir))} event(s)")
    except ValueError as e:
        print(f"audit trail: unreadable — {e}", file=sys.stderr)
    if ok:
        print("  chain OK — no tampering detected")
        return 0
    print(f"  CHAIN BROKEN — {reason}", file=sys.stderr)
    return 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="DECISION GATE measurement instrument")
    parser.add_argument("command", choices=("detect", "review", "run", "redact", "verify"))
    parser.add_argument(
        "transcript",
        nargs="?",
        help="path to a plain .txt transcript (not needed for `verify`)",
    )
    parser.add_argument("--output-dir", default=DEFAULT_OUTPUT_DIR)
    parser.add_argument(
        "--resume",
        action="store_true",
        help="continue from the latest saved (partial) review of this transcript",
    )
    args = parser.parse_args(argv)

    if args.command == "verify":
        return _verify(args.output_dir)

    if args.transcript is None:
        print(f"error: `{args.command}` requires a transcript path", file=sys.stderr)
        return 2

    try:
        transcript = load_transcript(args.transcript)
    except (FileNotFoundError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    if args.command == "detect":
        _detect(transcript, args.output_dir)
        return 0

    if args.command == "redact":
        return _redact(transcript, args.output_dir)

    if args.command == "review":
        run = load_run(transcript, output_dir=args.output_dir)
        if run is None:
            print("error: no cached detections for this transcript — run `detect` first", file=sys.stderr)
            return 2
        return _review(transcript, run, args.output_dir, resume=args.resume)

    run = _detect(transcript, args.output_dir)
    return _review(transcript, run, args.output_dir, resume=args.resume)


if __name__ == "__main__":
    raise SystemExit(main())
