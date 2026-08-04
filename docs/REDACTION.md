# Redaction output

Produces a **de-identified transcript** from a completed human review. This is the
product deliverable: the reviewer decides in the TUI, and `redact` turns those
decisions into a redacted `.txt`.

## Command

```
python review.py redact data/transcripts/foo.txt
```

Loads the newest **complete** review report for the transcript
(`output/<doc_id>.review-<ts>.json`), then writes
`output/<doc_id>.redacted.txt`.

## What it does

- **Only KEEP spans are redacted.** A KEEP verdict is the reviewer confirming a
  span is a real identifier; that span is replaced with a type-tagged placeholder
  (`[NAME]`, `[DATE]`, `[LOCATION]`, …). A merged multi-type span joins its types
  (`[DATE+QUASI]`); an untyped span falls back to `[REDACTED]`.
- **DISMISS spans are left untouched.** The reviewer judged them noise, so the
  original text stays. This is deliberate: the tool never redacts on detector
  output alone — the human decides (charter: "The tool highlights; the human
  decides").
- **Overlapping KEEP spans merge** into one placeholder (types unioned), so output
  never double-redacts or corrupts offsets.

## Guards

- A **partial** review is refused — finish it (`review --resume`) before redacting,
  so nothing ships half-redacted.
- Each KEEP decision's recorded text is verified against the live transcript slice;
  a report from a stale or different detection run is refused rather than
  mis-redacting.

## Boundaries

Pure local text splicing (`instrument/redact.py`) — **no detector, no network**
(ABSOLUTE RULE). It consumes the review report only; it never re-runs detection and
never edits the pinned pipeline. Redaction is a product feature, not a DECISION GATE
measurement, so it is documented here rather than in `findings/tool/FINDINGS.md`.
