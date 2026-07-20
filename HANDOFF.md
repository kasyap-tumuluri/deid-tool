# HANDOFF — continue in a new session

Snapshot for `/clear` + resume. Read this, `CLAUDE.md` (charter), and
`FINDINGS.md` (the measurement log) first.

## Where things stand (2026-07-20)

The measurement instrument is **built, tested (87 passing), committed, and
proven** on real transcripts. **Direction decided: the LLM council IS the
measurement — no human labeler.** The policy is fixed (HIPAA Safe Harbor,
`docs/REVIEW_RUBRIC.md`). Three findings in `FINDINGS.md`:

- **F1** — machine dry-pass on `nps_vasquez` (726): **69.6% FP — gate EXCEEDED**
  (old personal-identifier-only rubric). `NAME` clean (3% FP); failure is
  `spacy:ORG` 100% FP, LLM `QUASI` 84%, broad `LOCATION`/`DATE`.
- **F2** — 6-judge council (3 cloud + 3 local Ollama, old rubric, 86-item sample)
  reproduces F1: both majorities **79.1%** FP; cloud κ **0.931**, local **0.590**.
- **F3** — **Safe Harbor** local-only council (4 local judges incl. new
  `gemma2:9b`, 86-item sample): local majority **72.1% FP — gate still EXCEEDED**;
  κ **0.660**. The policy shift (cities→KEEP) dropped it only ~7 pts from F2. Fail
  is **policy-robust**, driven by `spacy:ORG` + `QUASI` (~40% of corpus load).

Nothing edits the frozen pipeline (v2.1, `3cb56cf`). All F3 judging is **local
only** (product-valid). Cloud text left the machine only in F2 (public-domain
NPS, validation-only, explicitly not product-valid).

## Pending — next steps (council-based, no human)

Superseded: "add gemma2:9b" (done in F3) and "human FP-gate review" (dropped —
the council is the measurement). Detecting daniel/hanna was human-review prep, now
low priority; caches still absent.

### 1. Full-corpus Safe Harbor council (the credible document-level number)
F3 is on the 86-item **stratified** sample, which over-weights noisy types. The
document-level rate needs the council over **all** highlights of a cache. The
judging path already supports `--sample`/`--out-dir`/`--rubric-file`; what's
missing is a builder that turns a `*.detections.json` cache into a
`council_sample.json`-shaped file (fields: `id, text, left_context,
right_context, types, sources`) with context windows. Then, **one Ollama job at a
time** (single GPU — never concurrent with detection):
```
.venv/bin/python scripts/council/build_full_sample.py output/nps_vasquez-80d1954a.detections.json --out-dir output/council_vasquez_full   # TODO: this builder
for m in llama3.1:8b mistral:7b qwen2.5:3b gemma2:9b; do
  .venv/bin/python scripts/council/add_local_judge.py "$m" --rubric-file scripts/council/rubric_safe_harbor.txt --out-dir output/council_vasquez_full; done
.venv/bin/python scripts/council/analyze.py --council-dir output/council_vasquez_full
```

### 2. The cut (only after the number is settled) — in deid-pipeline, not here
F1/F2/F3 all point at the same cut-list (`docs/REVIEW_RUBRIC.md`): `spacy:ORG`
(whole source), `llm` QUASI phrase-noise, relative/bare-year `spacy:DATE`,
`regex:ID` shape-collisions. `spacy:GPE` is NOT a clean cut (carries real cities).
Cuts happen in **`deid-pipeline` under pre-registered measurement**, then arrive
here as a new reviewed pin — never edited from this repo, never via UI.

### 3. (Optional) widen the corpus
Detect daniel/hanna sequentially (`DEID_LLM_TIMEOUT_S=1200 caffeinate -i
.venv/bin/python review.py detect data/transcripts/nps_daniel.txt`, then hanna) to
run the full-corpus council on more than vasquez. Low priority.

## Where everything lives

- **Detection caches (persistent, gitignored):** `output/*.detections.json` —
  `nps_luff` (878) and `nps_vasquez` (726) are cached; daniel/hanna are NOT.
- **Council artifacts (persistent, gitignored):** `output/council/` —
  `council_sample.json` (seeded 86-item sample, seed 20260715, has withheld
  `_my_verdict`), `council_blind.json` (judges' input), `cloud_{opus,sonnet,haiku}.json`,
  `local_{llama31_8b,qwen25_3b,mistral_7b}.json`, `council_results.json`.
- **Council method (committed):** `scripts/council/add_local_judge.py`,
  `scripts/council/analyze.py`. The dry-pass + sample-builder logic used to
  generate F1/the sample lived in the prior session's ephemeral scratchpad; the
  rubric and exception sets are transcribed verbatim into `FINDINGS.md` (F1
  rubric) and the two committed scripts, so both are reproducible.
- **Machine dry-pass report (persistent, gitignored):**
  `output/nps_vasquez-80d1954a.machine-drypass-*.json` — deliberately NOT a
  `review-*` name, so a human `review --resume` never picks up machine verdicts.

## Gotchas that cost time this session

- **Sequential, never concurrent** local LLM detection (one GPU). See pending #2.
- macOS idle-sleep stalls long Ollama calls overnight → always wrap with
  `caffeinate -i`.
- Cold `llama3.1:8b` first chunk can exceed the frozen 120s default →
  `DEID_LLM_TIMEOUT_S` (600 warm-ish, 1200 to be safe). It's an env override
  built into the frozen code, not a pipeline edit.
- **GateGuard** denies the first Bash of a session and the first Write/Edit per
  file: state importers/callers, affected API, data schemas, and the user's
  verbatim instruction, then retry identically. (`ECC_GATEGUARD=off` disables.)
- Scratchpad is session-specific and vanishes on `/clear` — anything that must
  survive goes to `output/` (gitignored, persistent) or the committed tree.

## Not done / out of scope (unchanged)

daniel/hanna caches; human review numbers; other transcripts (luff dry-pass not
run). Product work (redaction output, audit trail, file-format handling,
packaging) remains OUT of scope until the gate is settled — see `CLAUDE.md`.
