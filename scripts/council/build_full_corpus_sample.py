"""Build the FULL-CORPUS council frame — every cached highlight, unstratified.

F4 (docs/../findings/tool/FINDINGS.md) scored the 10-model Safe Harbor council on
the 86-item *stratified* sample (per-type cap 20), which over-represents noisy
types relative to their share of the real corpus. This script instead writes
EVERY cached highlight of nps_vasquez (726) + nps_luff (878) = 1604 as the council
sample, so the resulting majority dismissal rate is the actual document-level
Safe Harbor rate (F4's caveat #1, unresolved until now).

Reuses build_sealed_sample.load_frame() verbatim (same integrity checks: each
span's cached text is verified against the live transcript before it is trusted)
so this frame is identical in construction to the sealed sample's frame, just
not stratified or capped.

Writes <out>/council_sample.json, judged by add_local_judge.py --sample <out>/...
--out-dir <out>, folded by analyze.py --council-dir <out>. This is a fresh,
unsealed round (not the pre-registered cut-scoring sample) — it exists to
measure the corpus-wide rate, not to re-score the cut.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from build_sealed_sample import load_frame  # noqa: E402

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
WINDOW = 70  # matches build_sealed_sample.py / the F2-F4 judging path


def to_records(frame):
    records = []
    for r in frame:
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
    ap = argparse.ArgumentParser(description="Build the full-corpus (unstratified) council sample")
    ap.add_argument("--out", default=os.path.join(REPO, "output", "council_full"))
    args = ap.parse_args()

    frame = load_frame()
    records = to_records(frame)

    os.makedirs(args.out, exist_ok=True)
    path = os.path.join(args.out, "council_sample.json")
    if os.path.exists(path):
        raise SystemExit(f"{path} already exists — refusing to overwrite an existing frame")
    with open(path, "w") as f:
        json.dump(records, f, indent=2)

    from collections import Counter
    by_type = Counter(r["types"][0] for r in frame)
    by_doc = Counter(r["doc"] for r in frame)
    print(f"window={WINDOW}")
    print(f"frame: {len(frame)} highlights across {len(by_doc)} docs")
    for d, n in sorted(by_doc.items()):
        print(f"  {d}: {n}")
    print("per primary-type:")
    for t in sorted(by_type):
        print(f"  {t:9} {by_type[t]}")
    print(f"integrity: all {len(frame)} frame spans matched transcript text")
    print(f"wrote {os.path.relpath(path, REPO)}  (ids = doc:start-end)")


if __name__ == "__main__":
    main()
