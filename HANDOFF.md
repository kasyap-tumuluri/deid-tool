# HANDOFF — continue in a new session

Snapshot for `/clear` + resume. Read this, `CLAUDE.md` (charter), and
`FINDINGS.md` (the measurement log) first.

## Where things stand (2026-07-15)

The measurement instrument is **built, tested, committed, and proven** on real
transcripts. Two findings are logged in `FINDINGS.md`:

- **F1** — machine dry-pass of the FP-gate review on `nps_vasquez` (726
  highlights): **69.6% dismissal (false-positive) rate — gate (40%) EXCEEDED.**
  The `NAME` detector is clean (3% FP); the failure is non-person entity
  over-detection (`spacy:ORG` 100% FP, LLM `QUASI` 84%, broad `LOCATION`/`DATE`).
- **F2** — an independent judge council (3 cloud Claude + 3 local Ollama, same
  rubric, 86-item stratified sample) **reproduces F1**: cloud & local majority
  both **79.1%** FP; cloud Fleiss κ **0.931**, local **0.590** (a 3B model is the
  weak link). Establishes reproducibility/inter-rater reliability — **not** human
  ground truth. The credible external number still needs a human labeler.

Nothing edits the frozen pipeline (v2.1, `3cb56cf`). No transcript text has left
the machine except public-domain NPS text sent to the cloud judges in F2 (a
validation-only step, explicitly not a product-valid method).

## Pending — what you said you'll do next session

### 1. Add gemma2:9b as a 4th local judge (already pulled)
```
.venv/bin/python scripts/council/add_local_judge.py gemma2:9b
.venv/bin/python scripts/council/analyze.py          # folds gemma in automatically
```
`analyze.py` auto-discovers every `output/council/{cloud,local}_*.json`, so the
new judge is picked up on re-run. Expect the local council κ to rise above 0.590
if gemma is a stronger judge than `qwen2.5:3b`. Then update `FINDINGS.md` F2 with
the new local κ / majority rate.

### 2. Detect nps_daniel and nps_hanna — SEQUENTIALLY, not concurrently
Concurrent detection **failed this session**: two `llama3.1:8b` jobs on one GPU
serialize, each chunk's latency ~doubles, and the cold first chunk blew even the
1200s timeout. Run them one at a time, machine kept awake:
```
DEID_LLM_TIMEOUT_S=1200 caffeinate -i .venv/bin/python review.py detect data/transcripts/nps_daniel.txt
DEID_LLM_TIMEOUT_S=1200 caffeinate -i .venv/bin/python review.py detect data/transcripts/nps_hanna.txt
```
Each caches to `output/<doc_id>.detections.json` (keyed by text SHA-256, paid
once). daniel ≈ 84k chars / ~8 chunks, hanna ≈ 68k / ~7 chunks. Warm throughput
~40–60s/chunk → ~15–25 min total when run one-at-a-time.

### 3. (The real goal) human FP-gate review
The instrument is ready. A human review pass is the credible external number:
```
.venv/bin/python review.py review data/transcripts/nps_vasquez.txt   # 726
.venv/bin/python review.py review data/transcripts/nps_luff.txt      # 878; q to quit, --resume to continue
```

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
