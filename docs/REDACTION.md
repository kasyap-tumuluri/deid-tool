# Redaction output

Produces a **de-identified transcript** from a completed human review. This is the
product deliverable: the reviewer decides in the TUI, and `redact` turns those
decisions into a redacted document — plain `.txt` always, plus a
structure-preserving `.docx` when the source was `.docx`.

## Command

```
python review.py redact data/transcripts/foo.txt
```

Loads the newest **complete** review report for the transcript
(`output/<doc_id>.review-<ts>.json`), then writes
`output/<doc_id>.redacted.txt` — and, for a `.docx` source,
`output/<doc_id>.redacted.docx` alongside it.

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

## Output format follows the source

| source  | output                                          |
|---------|-------------------------------------------------|
| `.txt`  | `.redacted.txt`                                  |
| `.docx` | `.redacted.txt` **and** `.redacted.docx`         |
| `.pdf`  | `.redacted.txt` only (see below)                 |

A researcher who hands over a `.docx` oral history should get a document back, not
a flattened blob — headings, paragraph structure, and per-run formatting (bold
speaker labels, italics) all survive. The flat `.txt` is still written in every
case: it stays the **canonical artifact** the audit trail hashes, and it is what a
verifier can diff or grep.

### How the offsets line up (`instrument/redact_docx.py`)

The trap: review offsets index the **derived text** that ingest built
(`"\n".join` of non-blank paragraphs), while python-docx stores a paragraph's text
in formatting **runs** that a single detected span can straddle. So the mapping is
derived offset → paragraph → run:

- `derived_text` / `paragraph_windows` mirror `ingest._read_docx` exactly — blank
  paragraphs occupy no derived offsets, and each join consumes one newline. If this
  drifted from ingest, every offset after the first blank paragraph would be wrong.
- `split_spans_by_paragraph` clips each span into the paragraph(s) it touches, so a
  span straddling a paragraph boundary is redacted in both halves.
- `apply_spans_to_runs` puts the label in the **first** run a span touches (so the
  placeholder inherits that run's formatting) and removes only the covered
  characters from the runs after it.

These are pure functions, unit-tested in `tests/test_redact_docx.py`; only
`write_redacted_docx` touches the filesystem. It reads a fresh `Document` and writes
a **new** file — the source document is never modified.

### PDF is deliberately not round-tripped

A `.pdf` source produces only the `.redacted.txt`. Editing text in place in a PDF
means re-flowing a fixed-layout format, and a redaction that merely *draws over*
text leaves the original characters recoverable in the file — the exact failure mode
this tool exists to prevent. Plain text is the honest output until a real PDF
redaction path is measured and built.

## Guards

- A **partial** review is refused — finish it (`review --resume`) before redacting,
  so nothing ships half-redacted.
- Each KEEP decision's recorded text is verified against the live transcript slice;
  a report from a stale or different detection run is refused rather than
  mis-redacting.
- For `.docx`, the document on disk must still derive to the reviewed text, or the
  offsets are stale and the structured copy is refused (the `.txt` is still written
  and the failure is recorded in the audit trail).
- A paragraph holding text outside its runs (e.g. inside a hyperlink) is refused
  rather than spliced by offsets that may not line up.

## Boundaries

Pure local text splicing (`instrument/redact.py`, `instrument/redact_docx.py`)
— **no detector, no network**
(ABSOLUTE RULE). It consumes the review report only; it never re-runs detection and
never edits the pinned pipeline. Redaction is a product feature, not a DECISION GATE
measurement, so it is documented here rather than in `findings/tool/FINDINGS.md`.
