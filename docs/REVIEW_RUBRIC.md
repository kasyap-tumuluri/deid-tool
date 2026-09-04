# REVIEW RUBRIC — HIPAA Safe Harbor (the FP-gate review policy)

**Decided:** 2026-07-19. **Status:** fixed. This is the policy the DECISION GATE
is measured against and the rubric a human reviewer applies KEEP/DISMISS with.
It supersedes the *personal-identifier-only* rubric used in F1/F2 (see
[Relationship to F1/F2](#relationship-to-f1f2) — those numbers are **not** the
Safe Harbor number).

## Why Safe Harbor

- It is the **de-identification standard IRBs actually reference** — the exact
  wedge the product exists for (IRB-restricted interview data).
- It is a **mechanical, per-span list of 18 identifier categories** — no
  combination / joint re-identification reasoning, which the charter measured and
  ruled OUT of scope. One span, one verdict.
- It is an **external, defensible line**, not a rubric reverse-engineered to make
  the gate pass or fail.

Reference: 45 CFR §164.514(b)(2) — the 18 Safe Harbor identifiers.

## The rubric, mapped to pipeline detector sources

Each row is what a reviewer (and the eventual `deid-pipeline` cut) does with a
highlight from that detector. `type` is the pipeline's label; `source` is the
detector that fired.

| source            | type     | KEEP (Safe Harbor identifier)                                   | DISMISS (not an identifier under Safe Harbor)                          |
|-------------------|----------|----------------------------------------------------------------|-----------------------------------------------------------------------|
| `spacy:PERSON`    | NAME     | any real person's name (SH #1)                                 | non-person tokens mis-tagged PERSON (place/case/title)                |
| `spacy:GPE`       | LOCATION | **city, town, county, precinct, ZIP** (SH #2, sub-state)       | **state, region, country** (SH excludes units ≥ state)                |
| `spacy:LOC`       | LOCATION | a granular locality functioning as an address                  | broad natural/regional features (valleys, mountain ranges)            |
| `spacy:FAC`       | ADDRESS  | an actual **street address** (SH #2)                           | public facility / park / building names (not an address)             |
| `spacy:DATE`      | DATE     | **specific dates** — month+day or full date (SH #3)            | **bare year alone**, relative/generic time, decades, bare month names |
| `regex:ID`        | ID       | real personal IDs — SSN, MRN, account, record # (SH #7–18)    | shape-collisions: pay grades (`GS-15`), decades (`1920s`)             |
| `spacy:ORG`       | ORG      | *(none under Safe Harbor)*                                     | **all** — public agencies, foundations, schools, fonts, doc titles    |
| `llm:llama3.1:8b` | QUASI    | only when the span **contains** a KEEP above (name / city / specific date / ID) | generic narrative phrases, bare job titles, standalone quasi-descriptors |

### The three decisions that differ from the old rubric

1. **Cities/towns flip DISMISS → KEEP.** Safe Harbor treats geographic units
   *smaller than a state* as identifiers. "Topeka", "Los Alamos", "Nicodemus"
   are KEEP; "Kansas", "New Mexico", "the Southwest" remain DISMISS. This is the
   single biggest driver lowering the measured FP rate vs. F1/F2.
2. **Bare year alone is DISMISS; only more-specific dates KEEP.** Safe Harbor
   redacts date *elements* finer than year. "2004" alone → DISMISS;
   "June 20, 2020" / "February 18, 2006" → KEEP.
3. **QUASI is not a Safe Harbor category.** Safe Harbor is a direct-identifier
   list; quasi-identifiers belong to the *expert-determination* method, which is
   out of scope. A QUASI highlight is KEEP only when it physically carries a
   Safe Harbor identifier inside its span, else DISMISS.

`spacy:ORG` stays 100% DISMISS (no generic-org category in Safe Harbor), and
`spacy:PERSON`/NAME stays KEEP-all — both unchanged from F1/F2.

## Implied cut-list for deid-pipeline (do NOT cut yet)

Under this policy the concentrated over-detection is: **`spacy:ORG`** (whole
source), **`spacy:DATE`** restricted to relative/bare-year firings, **`regex:ID`**
shape-collisions, and **`llm` QUASI** phrase-noise. `spacy:GPE` is NOT a clean
cut anymore — it now carries real KEEPs (cities), so any GPE change must
distinguish sub-state from state, not drop the source.

Cuts still happen **only** in `deid-pipeline`, under pre-registered measurement,
**after** a human FP-gate number under this policy exists — never here, never by
UI suppression (charter).

## Relationship to F1/F2

F1 (69.6%) and F2 (~79%) were scored under the *personal-identifier-only* rubric,
which dismissed **all** geography including cities. They remain valid as an
instrument shakedown and a reproducibility/inter-rater result, but they are **not
the Safe Harbor gate number**. The credible gate verdict requires a fresh **human**
review under this policy. Expect the Safe Harbor FP rate to be lower than 79%
(cities flip to KEEP), but whether it clears 40% is exactly the open question the
human pass answers.

## Open edge cases (reviewer applies judgment, log the call)

- A city named for a person, or a person named for a place ("Nicodemus"): decide
  by referent-in-context, not by the NER tag.
- Institutional names that embed a place ("Brown v. Board of Education NHS"): the
  public-institution reading dominates → DISMISS unless a sub-state locality is
  the operative token.
- Ages 90+ are a Safe Harbor identifier (#3); the current detectors do not emit
  an AGE type, so this is a known coverage gap, not a review decision.
