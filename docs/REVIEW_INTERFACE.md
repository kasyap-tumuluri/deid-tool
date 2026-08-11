# Review interface (the curses TUI)

The keyboard-driven screen a reviewer uses to walk every detected highlight and
record KEEP / DISMISS. It is a **measurement instrument**, not a polished UI:
the layout helpers are pure and unit-tested; the curses layer only paints them
and times each verdict with a monotonic clock (render → keypress).

Module: `instrument/tui.py`. Entry point: `run_review(transcript, run, state=None)
-> (state, aborted)`, imported lazily from `review.py` (curses needs a real
terminal). Applies the policy in [REVIEW_RUBRIC.md](REVIEW_RUBRIC.md).

## Screen layout

```
 doc_id | highlight 213/694 | kept 74 dismissed 138          ← header (bold)
 [########----------------] 31% | ~4m10s left                ← progress + pace (dim)
 NAME / LOCATION via spacy:PERSON, llm:llama3.1:8b           ← type / source (dim)

 …300 chars of context, with the candidate span reverse-video/bold…

 [k] keep   [d] dismiss   [u] undo   [q] quit (save partial) ← footer (bold)
```

The candidate span is shown in context (`CONTEXT_CHARS = 300` each side),
wrapped to the terminal width; offsets are preserved exactly so the marked
segment covers precisely `[start, end)` even across a line wrap.

## Keys

| key | action |
|-----|--------|
| `k` | KEEP — a real identifier under the rubric |
| `d` | DISMISS — not an identifier (a false positive by the detector) |
| `u` | undo the previous verdict |
| `q` | quit early; partial decisions are saved and reported as partial |

## Progress & pace (long-transcript handling)

A 694-highlight transcript reviewed with only a fraction counter is
disorienting. The dim status row adds:

- a fixed-width **progress bar** and **percent complete** (`progress_bar`), and
- **projected time remaining** (`eta_seconds` × `format_duration`), computed
  from the **median** seconds-per-decision so far. Median, not mean, so one
  long pause — thinking, or stepping away — doesn't distort the estimate;
  zero-second samples are excluded. The estimate is omitted until at least one
  timed decision exists.

These three helpers are pure and tested in `tests/test_tui.py`.

## Deliberate non-goal: no live gate verdict

The status row shows progress and pace **only** — never the running dismissal
rate or the 40% DECISION-GATE verdict. Surfacing "you are OVER the gate"
mid-review would let the reviewer steer their KEEP/DISMISS calls toward the
threshold, corrupting the very measurement the gate exists to take. The charter
says *instrument* dismissal rate (record it — done in `metrics.py` and the audit
trail), not *display* it to the reviewer while they decide. The gate result is
computed and reported only **after** the review, in the report and on stdout.

## Boundaries

No detector, no network, no file writes from the TUI itself — it returns a
`ReviewState`; `review.py` builds the report and audit event. Consistent with
the ABSOLUTE RULE, nothing here sends transcript text anywhere.
