"""Once-only pre-registered scoring of the ORG/QUASI/DATE cut.

Runs the sealed 121-span sample (seed 20260721) against the ACTUAL re-pinned
pipeline (vendor/pipeline @ a491e45), per docs/CUT_PREREGISTRATION.md. The cut
logic is NOT re-implemented here: the direct set comes from the pin's own
``detect()`` and QUASI survival from the pin's own ``filter_quasi()``. This
script only diffs before/after highlight membership against the council labels
and computes the two registered metrics.

Reference standard: 10-model local-council MAJORITY verdict per span (model, not
human). Accept iff recall loss <= 2% AND precision gain positive & material.

Deterministic: ``detect()`` is spaCy temp-0; the llm/QUASI spans are the CACHED
ones the sample was drawn from (not re-run), so the frame is fixed. Run once.
"""
from __future__ import annotations

import glob
import json
import os
import sys
from collections import Counter, defaultdict

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)  # so pipeline_shim (repo root) and instrument.* import

import pipeline_shim as ps  # noqa: E402  (after sys.path bootstrap)
from instrument.detection import _DocSpan, merge_spans  # noqa: E402

COUNCIL = os.path.join(REPO, "output", "sealed_cut")
SAMPLE = os.path.join(COUNCIL, "council_sample.json")
TRANSCRIPTS = os.path.join(REPO, "data", "transcripts")
ACCEPT_RECALL_LOSS = 0.02  # pre-registered bound


def council_majority(ids: list[str]) -> dict[str, str]:
    """Per-span majority verdict over the 10 local judges (analyze.py definition)."""
    judges = {
        os.path.basename(p): {d["id"]: d["verdict"] for d in json.load(open(p))}
        for p in sorted(glob.glob(os.path.join(COUNCIL, "local_*.json")))
    }
    names = list(judges)
    out = {}
    for i in ids:
        counts = Counter(judges[n][i] for n in names if i in judges[n])
        out[i] = counts.most_common(1)[0][0] if counts else None
    return out


def transcript_text(doc: str) -> str:
    """Map a sample doc id (e.g. 'nps_luff-ae7a63b7') to its transcript text."""
    stem = doc.rsplit("-", 1)[0]  # strip the -<8hex> content digest
    with open(os.path.join(TRANSCRIPTS, f"{stem}.txt"), encoding="utf-8") as f:
        return f.read()


def cached_llm_spans(cache_path: str) -> list[_DocSpan]:
    """Reconstruct the llm-origin spans from a merged detections cache.

    A cached highlight is llm-origin if any of its sources starts with 'llm:'.
    Only llm QUASI exists in this pipeline; type is taken as QUASI when present.
    """
    cache = json.load(open(cache_path))
    spans = []
    for h in cache["highlights"]:
        llm_sources = [s for s in h["sources"] if s.startswith("llm:")]
        if not llm_sources:
            continue
        typ = "QUASI" if "QUASI" in h["types"] else h["types"][0]
        spans.append(_DocSpan(h["start"], h["end"], h["text"], typ, llm_sources[0]))
    return spans


def before_after_offsets(doc: str) -> tuple[set, set, dict]:
    """Return (before_offsets, after_offsets, diagnostics) for one document.

    before = the cached merged highlights (old pin, the frame the sample was drawn from).
    after  = merge( pin.detect(text)  +  pin.filter_quasi(cached_llm, new_direct) ).
    """
    text = transcript_text(doc)
    cache_path = os.path.join(REPO, "output", f"{doc}.detections.json")
    before = {(h["start"], h["end"]) for h in json.load(open(cache_path))["highlights"]}

    new_direct = list(ps.detect(text))  # pin's own detector: ORG gone, relative/bare-year DATE gone
    llm = cached_llm_spans(cache_path)
    kept_llm = list(ps.filter_quasi(llm, new_direct))  # pin's own QUASI keep-filter
    after_merged = merge_spans(new_direct + kept_llm)
    after = {(h.start, h.end) for h in after_merged}

    diag = {
        "new_direct": len(new_direct),
        "cached_llm": len(llm),
        "kept_llm": len(kept_llm),
        "non_quasi_llm": sum(1 for s in llm if s.type != "QUASI"),
    }
    return before, after, diag


def main() -> None:
    items = json.load(open(SAMPLE))
    ids = [it["id"] for it in items]
    verdict = council_majority(ids)

    # Build per-doc before/after offset sets once.
    docs = sorted({it["doc"] for it in items})
    before_by_doc, after_by_doc, diags = {}, {}, {}
    for doc in docs:
        b, a, d = before_after_offsets(doc)
        before_by_doc[doc], after_by_doc[doc], diags[doc] = b, a, d

    # Classify each sealed span: survives the cut iff its exact offset remains in 'after'.
    keep_total = keep_removed = 0
    shown_before = len(items)
    keep_before = sum(1 for it in items if verdict[it["id"]] == "keep")
    surviving = []
    removed_by_pattern: dict[str, int] = defaultdict(int)
    removed_keep_cases = []
    integrity_fail = []

    for it in items:
        key = (it["start"], it["end"])
        v = verdict[it["id"]]
        if key not in before_by_doc[it["doc"]]:
            integrity_fail.append(it["id"])  # should never happen: sample drawn from cache
        survives = key in after_by_doc[it["doc"]]
        if v == "keep":
            keep_total += 1
        if survives:
            surviving.append(it)
        else:  # removed by the cut
            src = it["sources"][0] if it["sources"] else "?"
            removed_by_pattern[f"{it['types'][0]} / {src}"] += 1
            if v == "keep":
                keep_removed += 1
                removed_keep_cases.append(it)

    keep_after = sum(1 for it in surviving if verdict[it["id"]] == "keep")
    shown_after = len(surviving)

    recall_loss = keep_removed / keep_total if keep_total else 0.0
    prec_before = keep_before / shown_before if shown_before else 0.0
    prec_after = keep_after / shown_after if shown_after else 0.0
    prec_gain = prec_after - prec_before

    # ---- report ----
    line = "=" * 70
    print(line)
    print("ORG/QUASI/DATE CUT — SEALED ONCE-ONLY SCORE (pin a491e45)")
    print(line)
    print(f"sample: {shown_before} spans   docs: {', '.join(docs)}")
    for doc in docs:
        d = diags[doc]
        print(f"  {doc}: direct(new)={d['new_direct']}  cached_llm={d['cached_llm']} "
              f"(non-QUASI {d['non_quasi_llm']})  kept_llm={d['kept_llm']}")
    if integrity_fail:
        print(f"!! INTEGRITY: {len(integrity_fail)} sealed spans not found in 'before': {integrity_fail}")
    print()
    print(f"council labels (local majority):  KEEP {keep_before}   DISMISS {shown_before - keep_before}")
    print(f"cut removed:                       {shown_before - shown_after} of {shown_before} spans")
    print()
    print("RECALL LOSS (KEEP spans the cut removed):")
    print(f"  {keep_removed} / {keep_total} = {recall_loss:.2%}   (bound <= {ACCEPT_RECALL_LOSS:.0%})")
    print()
    print("PRECISION (KEEP / shown, over the sealed sample):")
    print(f"  before: {keep_before}/{shown_before} = {prec_before:.2%}")
    print(f"  after:  {keep_after}/{shown_after} = {prec_after:.2%}")
    print(f"  gain:   {prec_gain:+.2%}")
    print()
    print("removed, by pattern:")
    for pat, n in sorted(removed_by_pattern.items(), key=lambda kv: -kv[1]):
        print(f"  {n:3}  {pat}")
    print()
    print(f"recall-loss cases (council-KEEP spans removed): {len(removed_keep_cases)}")
    for it in removed_keep_cases:
        print(f"  - {it['id']}  [{','.join(it['types'])} / {','.join(it['sources'])}]  {it['text']!r}")
    print()
    accept = recall_loss <= ACCEPT_RECALL_LOSS and prec_gain > 0
    print(line)
    print(f"DECISION: {'ACCEPT' if accept else 'REJECT'}  "
          f"(recall_loss {recall_loss:.2%} <= {ACCEPT_RECALL_LOSS:.0%}: {recall_loss <= ACCEPT_RECALL_LOSS}; "
          f"precision_gain {prec_gain:+.2%} > 0: {prec_gain > 0})")
    print(line)


if __name__ == "__main__":
    main()
