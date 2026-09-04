"""Draw the SEALED cut-scoring sample per docs/CUT_PREREGISTRATION.md.

Registered spec (fixed BEFORE the draw; deterministic by seed):
  - Seed:            20260721
  - Frame:           all cached highlights of nps_vasquez (726) + nps_luff (878)
  - Stratification:  by primary type (types[0]), ALL types, per-type cap 20
  - Record shape:    id, text, left_context, right_context, types, sources
                     (+ doc/start/end for recall-loss traceability during scoring)
  - Context window:  70 chars each side (matches the F2/F3 judging path)

Writes <out>/council_sample.json, judged later by add_local_judge.py --sample <out>/...
and folded by analyze.py --council-dir <out>. The sample is council-labeled ONCE
and is NOT inspected or tuned against before scoring (see the pre-registration).

This script prints ONLY per-type counts + integrity results — never span text —
so drawing the sample does not break its seal. Fully local; touches no detection
logic. Re-running with the same seed reproduces the identical draw.
"""
import argparse
import glob
import json
import os
import random

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SEED = 20260721
CAP = 20
WINDOW = 70  # chars each side; matches F2/F3 council_sample context length


def load_frame():
    """Combined, deterministically-ordered frame of highlights across both caches.

    Each frame row carries its doc_id and the source transcript, and is verified
    against the transcript so a mis-aligned offset aborts the draw rather than
    silently producing wrong context.
    """
    frame = []
    for cache in sorted(glob.glob(os.path.join(REPO, "output", "*.detections.json"))):
        det = json.load(open(cache))
        doc_id = det["doc_id"]
        # doc_id carries a content-hash suffix (e.g. "nps_luff-ae7a63b7"); the
        # transcript is stored under the base stem ("nps_luff.txt"). Try the full
        # id first, then the hash-stripped stem. The offset integrity check below
        # guarantees we mapped to the correct transcript.
        stem = doc_id.rsplit("-", 1)[0]
        tpath = next((p for p in (
            os.path.join(REPO, "data", "transcripts", f"{doc_id}.txt"),
            os.path.join(REPO, "data", "transcripts", f"{stem}.txt"),
        ) if os.path.exists(p)), None)
        if tpath is None:
            raise SystemExit(f"missing transcript for {doc_id} (tried {doc_id}.txt, {stem}.txt)")
        text = open(tpath, encoding="utf-8").read()
        for h in det["highlights"]:
            start, end = h["start"], h["end"]
            if text[start:end] != h["text"]:
                raise SystemExit(
                    f"offset drift in {doc_id} at {start}-{end}: "
                    f"cache/transcript span text disagree — aborting draw")
            frame.append({
                "doc": doc_id,
                "start": start,
                "end": end,
                "text": h["text"],
                "types": h["types"],
                "sources": h["sources"],
                "left_context": text[max(0, start - WINDOW):start],
                "right_context": text[end:end + WINDOW],
            })
    # Deterministic global order, independent of dict/file iteration order.
    frame.sort(key=lambda r: (r["doc"], r["start"], r["end"]))
    return frame


def draw(frame, seed, cap):
    """Stratified draw by primary type; one seeded RNG, strata in sorted order."""
    rng = random.Random(seed)
    strata = {}
    for row in frame:
        strata.setdefault(row["types"][0], []).append(row)
    sample = []
    for ptype in sorted(strata):
        rows = strata[ptype]  # already globally sorted; sub-order preserved
        chosen = rows if len(rows) <= cap else rng.sample(rows, cap)
        sample.extend(chosen)
    # Stable output order for reproducible ids.
    sample.sort(key=lambda r: (r["doc"], r["start"], r["end"]))
    return sample


def to_records(sample):
    records = []
    for r in sample:
        records.append({
            "id": f"{r['doc']}:{r['start']}-{r['end']}",
            "text": r["text"],
            "left_context": r["left_context"],
            "right_context": r["right_context"],
            "types": r["types"],
            "sources": r["sources"],
            "doc": r["doc"],
            "start": r["start"],
            "end": r["end"],
        })
    return records


def main():
    ap = argparse.ArgumentParser(description="Draw the sealed cut-scoring sample")
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--cap", type=int, default=CAP)
    ap.add_argument("--out", default=os.path.join(REPO, "output", "sealed_cut"))
    args = ap.parse_args()

    frame = load_frame()
    sample = draw(frame, args.seed, args.cap)
    records = to_records(sample)

    os.makedirs(args.out, exist_ok=True)
    path = os.path.join(args.out, "council_sample.json")
    if os.path.exists(path):
        raise SystemExit(f"{path} already exists — refusing to overwrite a sealed draw")
    with open(path, "w") as f:
        json.dump(records, f, indent=2)

    # Counts only — no span text — so this does not break the seal.
    from collections import Counter
    frame_by_type = Counter(r["types"][0] for r in frame)
    samp_by_type = Counter(r["types"][0] for r in records)
    print(f"seed={args.seed} cap={args.cap} window={WINDOW}")
    print(f"frame: {len(frame)} highlights across {len({r['doc'] for r in frame})} docs")
    print("per primary-type  (sampled / frame):")
    for t in sorted(frame_by_type):
        print(f"  {t:9} {samp_by_type.get(t,0):3d} / {frame_by_type[t]}")
    print(f"TOTAL sampled: {len(records)}")
    print(f"integrity: all {len(frame)} frame spans matched transcript text")
    print(f"wrote {os.path.relpath(path, REPO)}  (ids = doc:start-end)")


if __name__ == "__main__":
    main()
