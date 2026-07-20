# FINDINGS — DECISION GATE measurement

Running log of what the instrument measures on real interview text. The charter
gates the product on the **false-positive (dismissal) rate ≤ 40%**. A rate over
the gate is a **finding, not a bug** — the response is to **cut patterns** in the
pipeline (in `deid-pipeline`, with pre-registered measurement), never to hide
detections behind the UI.

The frozen pipeline is imported unchanged (v2.1, `3cb56cf`). Nothing here edits
detection logic.

---

## Provenance — what has and has NOT been measured (read first)

**The charter's DECISION GATE is a _human_ number, and it remains UNMEASURED.**
The gate (`CLAUDE.md`) is the **instrumented dismissal rate of a human reviewer**
on real interview text; its failure mode is *learned dismissal* — a human's prior
flipping from "probably real" to "probably noise." That quantity requires a person
pressing keep/dismiss in the `review.py` TUI. **No human has done so.** Zero
highlights in this repo carry a human KEEP/DISMISS verdict.

**Every finding below is model-generated, not human.** F1's 726-span result was
produced by **Claude (a cloud LLM)** applying a rubric. F2 and F3 are **LLM
council** verdicts (F2: 3 cloud Claude + 3 local Ollama; F3: 4 local Ollama
models). They measure **model-vs-model agreement on a rubric** (reproducibility,
inter-rater κ) — real and useful, but a *proxy*. An LLM council standing in for the
reviewer is a deliberate offline/no-human design choice; it tells us how a model
would dismiss, **not** how a human reviewer would. So, plainly:

- **(a) charter gate — instrumented _human_ dismissal rate on real interview text: UNMEASURED.** No human verdicts exist.
- **(b) what this session measured — _model-generated_ dismissal rate under the Safe Harbor rubric: 72.1% local-council majority on an 86-span sample (F3), plus F1's 726-span Claude dry-pass (69.6%) and F2's council (79.1%).**

(b) failing the gate by a wide margin — robustly across two policies and four model
families — is strong evidence the pipeline over-flags. But it is **model** evidence,
not the human gate. **No pattern is cut in `deid-pipeline` on (b) alone.**

---

## Policy decision — HIPAA Safe Harbor (2026-07-19)

The labeling policy the gate is measured against is now fixed: **HIPAA Safe
Harbor** (45 CFR §164.514(b)(2)). See [`docs/REVIEW_RUBRIC.md`](docs/REVIEW_RUBRIC.md)
for the per-detector rubric. This resolves F1 caveat 2 (policy-sensitivity):
reviews from here on apply Safe Harbor, not the personal-identifier-only rubric.
(The reviewer is the LLM council, not a human — see Provenance above.)

**F1 and F2 below predate this decision** — they were scored under the
personal-identifier-only rubric (which dismissed *all* geography, cities
included). They stand as an instrument shakedown and a reproducibility/κ result,
but the **~79% is not the Safe Harbor number**. Under Safe Harbor, cities/towns
flip DISMISS→KEEP, so the FP rate is expected lower; whether it clears the 40%
gate is what the Safe Harbor council (F3) measured — as a model proxy, not the
human gate.

---

## F1 — spaCy `ORG` and the LLM `QUASI` detector over-flag spoken prose (nps_vasquez)

**Date:** 2026-07-15
**Transcript:** `nps_vasquez` (74,546 chars; NPS oral history, public domain)
**Detections:** 726 highlights (direct 8.48s, llm 338.74s / 8 chunks)
**Reviewer:** ⚠️ **MACHINE DRY-PASS (Claude, rubric-based) — NOT the external
measurement.** The judge is an LLM, not a human labeler. Treat the number as an
instrument shakedown and a pattern map, not the gate verdict. See "Reviewer
rubric" and "Caveats" below.
**Artifact:** `output/nps_vasquez-80d1954a.machine-drypass-20260715T145113Z.json`

### Result: 505 / 726 dismissed = **69.6% FP rate — gate (40%) EXCEEDED**

Per detection source, dismissal-heavy first (the cut-list, in priority order):

| source            | type     | shown | dismissed | FP rate |
|-------------------|----------|------:|----------:|--------:|
| `spacy:ORG`       | ORG      |   187 |       187 |   100%  |
| `spacy:FAC`       | ADDRESS  |    16 |        16 |   100%  |
| `spacy:LOC`       | LOCATION |    15 |        15 |   100%  |
| `regex:ID`        | ID       |     2 |         2 |   100%  |
| `spacy:GPE`       | LOCATION |    78 |        76 |    97%  |
| `spacy:DATE`      | DATE     |    69 |        60 |    87%  |
| `llm:llama3.1:8b` | QUASI    |   230 |       194 |    84%  |
| **`spacy:PERSON`**| **NAME** |   195 |         6 |   **3%**|

### What each source gets wrong

- **`spacy:ORG` (187, all false positives).** Fires on public institutions and
  non-entities that are not personal identifiers: "National Park Service",
  "Park Service", "the Brown Foundation", the typeface names "Fruitiger" and
  "NPS Rawlington", and even the document type "the Administrative History".
  Highest-volume, highest-certainty noise. **Top cut candidate.**
- **`llm:llama3.1:8b` QUASI (194 / 230).** The indirect detector flags generic
  narrative phrases and bare job titles: "art exhibits", "film screenings",
  "civil rights movement", "force of nature", "superintendent",
  "administrative officer". It *does* correctly catch spans that carry a real
  name ("LaTonya Miller", "Ernie Quintana, who … was the senior … Latino in the
  Park Service"). Signal exists but is buried in phrase-noise.
- **Location (`spacy:GPE`+`LOC`+`FAC`, ~107, ~99% FP under this rubric).** Every
  state, major city, region, and named national park: "Kansas", "Topeka",
  "New Mexico", "Yosemite Valley", "the Grand Canyon". Not identifying of a
  private individual on their own.
- **`spacy:DATE` (60 / 69).** Relative/generic time: "today", "those days",
  "five years", bare month names, decades ("'40s"). Correctly keeps specific
  calendar dates/years ("June 20, 2020", "July of 2004", "February 18, 2006").
- **`regex:ID` (2 / 2).** Fired on "1920s" (a decade) and "GS-15" (a pay grade),
  neither a personal ID.

### The one detector that works

- **`spacy:PERSON` / NAME (3% FP).** 195 shown, 189 kept, 6 dismissed. The six
  misses are non-person tokens tagged PERSON: "Victor" (spelling "V as in
  Victor"), "Joshua"/"Joshua Tree" (a park), "Fair" (a video title), and "Brown"
  twice (the court case, not a person). **This detector is production-quality on
  this transcript.** Under this rubric it is the only source that clears the gate.

### Interpretation

Under a de-identification policy that redacts **personal identifiers** (names,
specific dates, granular localities, IDs) and treats public institutions and
broad geography as non-PII, the gate fails almost entirely on **non-person entity
over-detection** — spaCy `ORG`/`FAC`/`LOC`/`GPE` and the LLM `QUASI` phrase
matcher. The `NAME` path is sound. The cut work is concentrated, not diffuse.

### Reviewer rubric (fixed, applied uniformly)

KEEP = genuine personal PII: a real person's name; a specific calendar date/year;
a granular locality tied to specific people; a personal ID.
DISMISS (false positive):
- ORG — all (public agencies/foundations/schools/fonts/document titles).
- ADDRESS — all (FAC fired on public park/facility names, no street addresses).
- LOCATION — broad well-known places (states, countries, major cities, named
  parks, regions); KEEP only a granular locality tied to a named community.
- DATE — relative/generic, bare months, decades; KEEP only specific dates/years.
- QUASI — generic phrases and bare job titles; KEEP only when the span carries a
  real person's name or a specific year.
- NAME — KEEP all real person names; DISMISS only non-person misfires.

### Caveats (do not skip)

1. **Not the external number.** An LLM (Claude) made these calls. The charter's
   credible gate result needs a **human labeler** (ideally two). This pass exists
   to shake out the instrument and prioritize the cut-list.
2. **Policy-sensitive.** The 69.6% is dominated by the choice to treat orgs and
   broad geography as non-PII. Under a "redact every entity" policy the FP rate
   would be far lower and would reduce to the QUASI phrase-noise plus the 6 NAME
   misfires. The gate verdict flips with the policy — which is precisely why an
   agreed, human-owned labeling policy must precede any product decision.
3. **One transcript.** `nps_vasquez` only. `nps_luff` (878), `nps_daniel`,
   `nps_hanna` pending.

### Next

- Corroborate F1 with independent judges (LLM council / multi-instance) and,
  above all, a human labeler — see the validation-method note being drafted.
- Do NOT cut anything yet: cuts happen in `deid-pipeline` under pre-registered
  measurement, after the policy and the external number are settled.

---

## F2 — F1 reproduces across an independent judge council (cloud vs local)

**Date:** 2026-07-15
**Question:** Is F1's ~70% FP an artifact of one judge (Claude, single pass), and
can a **local-only** council (the only kind the product could ship) match a
cloud council?
**Method:** stratified sample of **86** highlights from `nps_vasquez` (seed
`20260715`; per-type caps NAME/ORG/QUASI/LOCATION/DATE 15, ADDRESS 10, ID 2).
Seven judges apply the **identical fixed rubric**, blind to each other and to my
verdicts — fixing the rubric isolates *judge* disagreement from *policy*
disagreement. Judges write keep/dismiss per item; agreement scored after.
- **Cloud council:** 3 independent Claude instances (Opus, Sonnet, Haiku) via
  background agents. Sends the (public-domain) transcript to the cloud — a
  validation-only method, NOT product-valid.
- **Local council:** 3 on-machine Ollama models — `llama3.1:8b` (the detector's
  OWN model → self-consistency baseline, not independent), `qwen2.5:3b` and
  `mistral:7b` (independent families). Fully local; product-shippable method.

### Result: the finding holds, and local ≈ cloud at the council level

| judge | dismissal (FP) rate | agree w/ my dry-pass |
|-------|--------------------:|---------------------:|
| me (dry-pass)            | 79.1% | — |
| cloud Opus               | 80.2% | 99% |
| cloud Sonnet             | 79.1% | 98% |
| cloud Haiku              | 76.7% | 95% |
| local `llama3.1:8b`\*    | 77.9% | 97% |
| local `qwen2.5:3b`       | 91.9% | 87% |
| local `mistral:7b`       | 74.4% | 95% |

\* not independent — same model the pipeline uses to detect QUASI.

- **Cloud council majority FP = 79.1%. Local council majority FP = 79.1%** —
  identical. Cloud- and local-majority agree on **82 / 86** items (95%).
- **Inter-rater agreement (Fleiss' κ):** cloud **0.931** (near-perfect); local
  **0.590** (moderate) — dragged down entirely by `qwen2.5:3b`, which
  over-dismisses (91.9%, only 87% agreement). Drop the 3B model and the two
  capable local judges (`mistral:7b`, `llama3.1:8b`) sit at 95–97% agreement.
- **68 / 86 items (79%) unanimous across all seven judges.**

### The 4 cloud-vs-local majority disagreements (the genuine edge cases)

- `#229` DATE "2004 to 2009" — cloud KEEP (specific years) vs local DISMISS. Cloud right.
- `#565` NAME "Nicodemus" — cloud DISMISS (a place tagged PERSON) vs local KEEP. Cloud right.
- `#693` ID "GS-15" — cloud DISMISS (a pay grade, not a personal ID) vs local KEEP. Cloud right.
- `#84` LOCATION "Los Alamos" — cloud KEEP vs local DISMISS. Genuinely debatable (a town tied to the fire story).

On edge cases the cloud judges are the more accurate; the local council loses
resolution there but still reaches the same aggregate rate.

### What this does and does NOT establish

- **Does:** F1 is **not** an artifact of a single judge or one model family — four
  independent judges (two families) reproduce ~77–80% FP on the same sample. The
  gate-exceeded conclusion is robust *given the rubric*.
- **Does:** a **local-only council is viable** as the product's own reviewer aid —
  but only with capable ~7–8B models and majority voting; a 3B model is too weak
  to be a solo judge.
- **Does NOT:** replace a human labeler. Every judge here is an LLM applying *my*
  rubric, so this validates **reproducibility and inter-rater reliability**, not
  the **policy** itself (F1 caveat 2 stands) or ground truth. The credible
  external gate number still requires human labeling.

**Artifacts (persistent, gitignored):** `output/council/council_sample.json`
(seeded sample), `output/council/cloud_{opus,sonnet,haiku}.json`,
`output/council/local_{llama31_8b,qwen25_3b,mistral_7b}.json`,
`output/council/council_results.json`.
**Method (committed):** `scripts/council/add_local_judge.py` (add a local model,
e.g. `gemma2:9b`), `scripts/council/analyze.py` (auto-discovers all judges and
recomputes). See `HANDOFF.md` to continue.

---

## F3 — Safe Harbor local council: gate still fails, driven by ORG + QUASI (nps_vasquez sample)

**Date:** 2026-07-20
**Question:** Under the now-fixed **HIPAA Safe Harbor** policy
([`docs/REVIEW_RUBRIC.md`](docs/REVIEW_RUBRIC.md)), does a **local-only** LLM
council clear the 40% gate **with no human labeler**? (Deliberate design: diverse
local-LLM perspectives *instead of* human input — the whole point of the council.)
**Method:** the same seeded **86-item stratified sample** as F2 (for
comparability), re-judged under the Safe Harbor rubric
(`scripts/council/rubric_safe_harbor.txt`) by **4 local Ollama judges** —
`llama3.1:8b`, `mistral:7b`, `qwen2.5:3b`, and **`gemma2:9b` (new 4th judge,
former HANDOFF item #1)**. Fully local, **no cloud judge** (product-valid method;
ABSOLUTE RULE). Majority vote; Fleiss κ after.

### Result: local-majority dismissal (FP) = **72.1% — gate (40%) still EXCEEDED**

| judge                | dismissal (FP) rate |
|----------------------|--------------------:|
| `gemma2:9b` (new)    | 57.0% |
| `mistral:7b`         | 72.1% |
| `llama3.1:8b`\*      | 74.4% |
| `qwen2.5:3b`         | 83.7% |
| **local majority**   | **72.1%** |

\* the detector's own model (self-consistency baseline, not independent).

- **Fleiss κ (local) = 0.660** — substantial, **up from F2's 0.590**. `gemma2:9b`
  is a stronger, more discriminating judge (most lenient at 57%) and lifts
  agreement; it does not move the majority off the fail.
- **63 / 86 unanimous.**
- **vs F2** (same sample, personal-identifier-only rubric): **79.1% → 72.1%.** The
  ~7-point drop is the Safe Harbor **city/town KEEP flip**, as predicted — and it
  is nowhere near enough to approach the gate.

### Interpretation

The gate fails under Safe Harbor too, and the failure is **not policy-marginal**:
it is driven by **`spacy:ORG`** (orgs are not Safe Harbor identifiers under *any*
policy → ~100% FP) and **`llm` QUASI** phrase-noise. Those two sources are ~40% of
total detector load (corpus-load analysis below) and the bulk of dismissals; **no
labeling policy rescues them.** The remedy is the pre-specified cut-list in
`docs/REVIEW_RUBRIC.md`, executed in **`deid-pipeline` under pre-registered
measurement** — never a UI change.

### Caveats

1. **Stratified sample, not a document rate.** The 86-item sample has per-type
   caps (15 each NAME/ORG/QUASI/LOCATION/DATE, 10 ADDRESS, 2 ID), which
   **over-represents the noisy types** vs. a real document. On the natural corpus
   mix — where **NAME is 45% of load at ~3% FP** — the *document-level* FP rate is
   lower than 72%, but still far over 40% because ORG+QUASI alone are ~40% of
   load. The precise document-level Safe Harbor number needs a **full-corpus
   council** (all 726 highlights), which the local council now makes affordable —
   the recommended next run.
2. **Still LLM judges, not ground truth** (F2 caveat stands). This establishes a
   reproducible, product-valid council verdict under an agreed policy — not
   external truth.

### What this establishes

- **Does:** a local-only council (no human, no cloud) yields a **reproducible
  Safe Harbor gate verdict** (κ 0.660). The "diverse LLM perspectives instead of a
  human labeler" method works and ships within the ABSOLUTE RULE.
- **Does:** the gate-fail conclusion is **policy-robust** — it survives the shift
  from personal-identifier-only to Safe Harbor.
- **Does NOT:** give the document-level rate (stratified sample) — full-corpus
  council is next.

**Artifacts (persistent, gitignored):** `output/council_sh/council_sample.json`
(sample, `_my_verdict` stripped), `output/council_sh/local_{llama31_8b,mistral_7b,qwen25_3b,gemma2_9b}.json`,
`output/council_sh/council_results.json`, `output/council_sh/run.log`.

### Corpus-load analysis (2026-07-20, GPU-free, both cached transcripts)

Across `nps_vasquez` (726) + `nps_luff` (878) = 1,604 highlights, by source:
`spacy:PERSON`/NAME **45%**, `llm`/QUASI **24%**, `spacy:ORG` **16%**,
`spacy:DATE` 9%, `spacy:GPE` 8%, `spacy:FAC` 2%, `spacy:LOC` 1%, `regex:ID` 0%.
NAME is ~half the load and (F1) the clean part; the noise concentrates in
QUASI + ORG (40% of load). This is the cut-list picture at corpus scale.

---

## Cut decision — basis (2026-07-20)

Direction (2026-07-20): proceed with the ORG/QUASI/DATE cut on council evidence
alone. **What the cut rests on, stated plainly:**

- The cut is justified by a **local council majority applying `docs/REVIEW_RUBRIC.md`**
  (Safe Harbor). F3's council flags exactly these patterns; per direction the
  council is being **expanded from 4 to 10 local models** (F4, pending) to
  strengthen the basis before the cut is scored.
- **NO human has verified the council's verdicts.** Zero human KEEP/DISMISS labels
  exist for these spans.
- **The council's agreement with human judgment on this task is UNMEASURED.** The
  spot-check tool (`scripts/council/spot_check.py`) that would measure it was built
  but deliberately not run before the cut.
- This is **model evidence only.** It does **not** measure the charter DECISION GATE
  (instrumented human dismissal rate on a full real document), which remains
  UNMEASURED — see the Provenance section above, which this does not touch.

The cut is scored **exactly once** on a **sealed, pre-registered** sample
(`docs/CUT_PREREGISTRATION.md`: seed `20260721`, recall loss + precision gain,
accept iff recall loss ≤ 2%). The pattern change is implemented in **deid-pipeline**
as a new reviewed pin — never edited from this repo.
