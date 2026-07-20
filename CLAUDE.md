# CLAUDE.md — Product Phase (deid-tool)
Read through all docs to get a full understanding of repository. All tasks should be documented. A task/feature/idea is not complete until it is documented.

## PURPOSE
Validation is complete (see deid-validation). This repo builds the product: a
human-in-the-loop reviewer aid that surfaces identifiers in interview transcripts,
fully offline. The tool highlights; the human decides. Combination reasoning was
measured and failed — the tool does NOT judge which spans jointly re-identify.

## ABSOLUTE RULE (unchanged, never negotiable)
No transcript text ever leaves the machine. No cloud API, no hosted inference, no
telemetry. This is the product's reason to exist, not a constraint on it.

## PIPELINE
`vendor/pipeline` is pinned to v2.1 (`3cb56cf`). Detection logic is NOT edited from
this repo. If product use reveals a detection problem, it is logged as a finding and
fixed in deid-pipeline with a pre-registered measurement — never tweaked because the
UI looks noisy.

## IN SCOPE
File handling (.docx, PDF, txt), the review interface, redaction/replacement output,
IRB audit trail, progress/latency handling for long transcripts.

## OUT OF SCOPE
Cloud anything. Combination/risk-cluster reasoning (measured negative). Confidence
scores or sorting that hide low-confidence spans behind a UI affordance — if precision
is bad, cut patterns knowingly; do not launder recall loss through the interface.

## DECISION GATE (fixed now, before any UI exists — do not renegotiate)
The tool is only trustworthy if reviewers stay alert. The failure mode is learned
dismissal: the reviewer's prior flips from "probably real" to "probably noise," at
which point the tool manufactures false confidence.

- False-positive rate on real interview text must be <= 40% of shown highlights.
- If measured FP rate exceeds 40%, the response is to CUT PATTERNS and take a known
  recall hit, or accept the load explicitly — NOT to add UI to hide it.
- The tool must instrument dismissal rate per document from day one. That telemetry
  stays local (ABSOLUTE RULE), and it is the only path to the interview-domain
  precision number that does not currently exist.

## KNOWN OPEN ITEMS
- >=95% direct recall has never been externally cleared on interview transcripts. No
  gold-label source exists for that domain.
- Reference-code regex: 0 unique catches on ai4privacy, 31 on nemotron. OPEN, not cut.
- External precision is ~51%/67% on out-of-domain corpora; true reviewer load on
  interview text is UNKNOWN.
