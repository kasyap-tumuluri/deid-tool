# CUT PRE-REGISTRATION — sealed once-only scoring of the ORG/QUASI/DATE cut

**Recorded in advance: 2026-07-20.** Fixed before the sample is drawn or the cut is
written, so the cut cannot be tuned to the test. Scored **exactly once**. Same
discipline as the deid-pipeline NER filters.

## What is being cut (defined here, implemented in deid-pipeline — not this repo)

Per `docs/REVIEW_RUBRIC.md`, in the frozen pipeline (a new reviewed pin, never
edited from deid-tool):
- **`spacy:ORG`** — remove the source entirely (not a Safe Harbor identifier).
- **`llm` QUASI** — drop QUASI spans that do not contain a Safe Harbor identifier
  (name / sub-state place / specific date / ID).
- **`spacy:DATE`** — drop relative/generic and bare-year-alone spans; keep dates
  more precise than a year.
- **Untouched:** `spacy:PERSON`/NAME, `spacy:GPE` (carries sub-state cities → KEEP),
  `spacy:LOC`/`FAC`, `regex:ID`.

## Reference standard (stated plainly)

The labels are the **10-model local council majority** under `docs/REVIEW_RUBRIC.md`
(Safe Harbor). **These are model verdicts, NOT human.** Council-vs-human agreement
on this task is UNMEASURED (see the centralized `deid/findings/tool/FINDINGS.md`
Provenance section). This scores the cut
against the same standard that justifies it; it does **not** measure the charter
gate.

## The sealed sample (drawn AFTER this file is committed)

- **Seed: `20260721`** (registered here; distinct from F2 `20260715` and the
  spot-check `20260720`).
- **Frame:** all cached highlights of `nps_vasquez` (726) + `nps_luff` (878).
- **Stratification:** by type, **all types** (not only the cut types), so recall
  loss on KEEP-heavy types (esp. NAME) is measured, not assumed. Per-type cap 20
  (fewer if a type has fewer spans).
- **Sealed:** the drawn sample is council-labeled once and **not inspected or tuned
  against** before scoring. Scored one time after the cut is implemented.

## Metrics (both reported, computed once)

Let KEEP = council-majority KEEP, DISMISS = council-majority DISMISS, over the
sealed sample.
- **Recall loss** = fraction of **KEEP** spans that the cut REMOVES.
  Recall-first: a removed identifier is the dangerous error. Target **≈ 0%**.
- **Precision gain** = precision(surviving highlights) − precision(all highlights),
  where precision = KEEP / shown. Reported as before → after and the delta.
- Also reported: per-pattern removed counts, and every KEEP span the cut removed
  (the recall-loss cases, named individually).

## Pre-registered decision rule

- **Accept** the cut if **recall loss ≤ 2%** (at most incidental KEEP removal) AND
  precision gain is positive and material.
- **Reject / revise** if recall loss exceeds 2% — a cut that drops real identifiers
  fails the recall-first charter regardless of precision gain.
- The 2% bound and "material" are set **now**, before the number is seen.

## What this does and does not establish

- **Does:** whether the cut removes the noise the council flags without dropping
  identifiers the council keeps — a valid, once-scored test of the cut against the
  council standard.
- **Does NOT:** measure the charter DECISION GATE (instrumented **human** dismissal
  rate on a full real document), which remains UNMEASURED and is untouched by this.
