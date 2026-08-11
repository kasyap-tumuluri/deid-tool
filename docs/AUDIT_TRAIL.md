# IRB audit trail

An append-only, tamper-evident record of what the tool did to each transcript —
detection outcome, review verdicts (as counts), and redaction output — that an IRB
reviewer can trust has not been edited after the fact. It never stores transcript
text (ABSOLUTE RULE); it records *what happened*, not the content.

Lives at `output/audit_trail.jsonl` (gitignored, local-only). Module:
`instrument/audit.py`.

## Entry shape

One JSON object per line:

```json
{
  "seq": 0,
  "ts": "2026-08-04T21:27:04+00:00",
  "event": "review",
  "doc_id": "nps_vasquez-80d1954a",
  "text_sha256": "34a83da7…",
  "details": { "keeps": 189, "dismisses": 505, "gate_exceeded": true, "…": "…" },
  "prev": "0000…0000"
}
```

- `text_sha256` fingerprints the source transcript without storing it.
- `details` holds counts / hashes / paths only — **never span text**.
- `prev` is the SHA-256 of the previous entry's canonical JSON (`"0"*64` for the
  first entry), forming a hash chain.

## Events written today

- **`detect`** — after a live detection run (not on a cache hit): highlight count,
  timings, cache path.
- **`review`** — after a review (partial or complete): highlight/keep/dismiss
  counts, dismissal rate, gate result, and the report path.
- **`redact`** — after writing a de-identified transcript: kept-span count, output
  path, and the SHA-256 of the redacted file (so the artifact can be verified
  later).

Every event's `details` also carries **`pipeline_pin`** — the vendored
`vendor/pipeline` commit active when the event ran (`instrument/provenance.py`),
so each record names the detector version. It is `null` if the pin can't be read
(e.g. not a git checkout); reading it never fails the run.

## Tamper-evidence

Because each entry commits to the previous one's hash, **editing, reordering, or
deleting any line breaks the chain**. Verify it:

```python
from instrument.audit import verify_trail
ok, reason = verify_trail("output")   # (True, "") if intact
```

An empty or absent trail verifies as intact. The chain proves the log has not been
altered since each event was appended; it is not a signature (a party who can
rewrite the whole file could recompute every hash) — for that, copy the trail to
append-only or write-once storage.

**Tail caveat.** An entry is protected by its *successor* committing to its hash,
so the **last (or a lone) entry's content is not yet chain-protected** — editing it
is only detectable once another event is appended after it. Verification of the tip
requires an external anchor (the append-only storage above, or noting the head hash
elsewhere).

## CLI

```
python review.py verify [--output-dir DIR]
```

Prints the event count and whether the chain is intact; exits `1` (with
`CHAIN BROKEN — <reason>` on stderr) if any entry with a successor was edited,
reordered, or deleted.

## Boundaries

Local file I/O only — no detector, no network. The audit trail is a product record,
not a DECISION GATE measurement, so it is documented here rather than in
`findings/tool/FINDINGS.md`.

## A malformed line is a verdict, not a crash

The trail is append-only, so a line that is not valid JSON means the file was
edited or truncated after the fact. `verify_trail` therefore **reports** it —
`(False, "audit trail line N is not valid JSON …")` — and `review.py verify`
prints `CHAIN BROKEN` and exits 1, exactly as it does for a hash-chain break.

It never raises: detecting tampering is the command's whole job, and a traceback
would read to an IRB reviewer as "the tool is broken" rather than "the trail was
altered". `read_trail` itself still raises a clear `ValueError` naming the line,
for callers that want the hard failure.
