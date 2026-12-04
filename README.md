# Offline De-Identification Tool

A fully offline tool for de-identifying research interview transcripts. It is built for IRB-restricted data that cannot be sent to cloud AI services.

It runs a frozen detection pipeline ([deid-pipeline](https://github.com/kasyap-tumuluri/deid-pipeline)) over a transcript. A human reviewer then confirms or dismisses each highlighted span in a keyboard-driven terminal UI, and the tool writes a redacted copy along with a tamper-evident audit trail.

**No transcript text ever leaves the machine.** Detection uses spaCy in-process and a local LLM (Llama 3.1 8B) through Ollama on `127.0.0.1`. There are no cloud APIs and no telemetry.

## Workflow

```bash
python review.py detect data/transcripts/foo.txt   # run the pipeline and cache highlights
python review.py review data/transcripts/foo.txt   # review highlights in the TUI (k=keep, d=dismiss, u=undo, q=quit)
python review.py run    data/transcripts/foo.txt   # detect (cache-aware), then review
python review.py redact data/transcripts/foo.txt   # write the de-identified output
python review.py verify                             # check the audit trail's hash chain
```

- **Input:** `.txt`, `.docx`, or `.pdf`, parsed offline with python-docx and pypdf.
- **Output:** a redacted `.txt` with type-tagged placeholders (`[NAME]`, `[DATE]`, ...), plus a structure-preserving `.docx` when the source was `.docx`.
- **Audit trail:** `output/audit_trail.jsonl` is an append-only, hash-chained record of detection, review, and redaction events. It stores counts and the pipeline version, never transcript text.
- **Resume:** a review you quit early picks up at the next undecided highlight.

## Layout

| Path | Purpose |
| --- | --- |
| `review.py` | CLI entry point |
| `instrument/` | ingestion, detection orchestration, review session, TUI, redaction, audit trail, metrics |
| `pipeline_shim.py` | imports the pinned pipeline unchanged |
| `vendor/pipeline` | git submodule pinned to [deid-pipeline](https://github.com/kasyap-tumuluri/deid-pipeline) |
| `scripts/council/` | local multi-model LLM council used to score detection cuts against a Safe Harbor rubric |
| `docs/` | method docs: redaction, audit trail, review rubric, transcript corpus, cut preregistration |
| `tests/` | unit tests for every instrument module |

## Setup

```bash
git clone --recurse-submodules https://github.com/kasyap-tumuluri/deid-tool
cd deid-tool
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r vendor/pipeline/requirements.txt
python -m spacy download en_core_web_lg
ollama pull llama3.1:8b
pytest
```

## Results

- **Feasibility test:** the measurements were taken on a small synthetic corpus written by the author. Direct-identifier recall was 97.6% (80/82). Indirect-identifier recall with the local LLM was 89.8% (53/59), compared with 28.8% for rule-based detection. See [deid-pipeline](https://github.com/kasyap-tumuluri/deid-pipeline).
- **External validation:** the pipeline was scored on externally labeled public PII datasets. Direct recall was 75.4% and 81.2% before fixes, and 87.5% and 93.4% on a sealed held-out set afterward. See [deid-validation](https://github.com/kasyap-tumuluri/deid-validation).
- **Real transcripts:** the corpus is public-domain NPS and Library of Congress oral histories. The text is downloaded locally and never committed. See [`docs/TRANSCRIPTS.md`](docs/TRANSCRIPTS.md).
