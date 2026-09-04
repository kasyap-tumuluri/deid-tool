"""Rank council spans by how split the judges were — the §4b triage use of a panel.

`handoffs/HANDOFF-2026-08-05-7-tui-verified-await-gate.md` §4b rejects a model panel
as a SUBSTITUTE for the human gate (correlated errors; a machine dismissal rate is a
different quantity), but explicitly endorses one legitimate use:

    "run it as *triage* — surface spans where models disagree, human hand-checks only
     those + a small random sample."

This script implements exactly that and nothing more. It reads the finished F6 council
verdicts and emits two lists:

  1. CONTESTED — spans ranked by judge disagreement (the council is least useful here,
     so a human anchor is worth the most per span).
  2. ANCHOR — a seeded random sample of UNANIMOUS spans. Without this, a human who only
     reviews contested spans measures nothing about the spans the council was confident
     on, which is where silent correlated error would hide.

It makes NO judgement of its own, cuts nothing, and hides nothing — it only orders what
the council already produced. It does not measure the charter DECISION GATE.

Usage:
  .venv/bin/python scripts/council/triage.py --council-dir output/council_full
  .venv/bin/python scripts/council/triage.py --council-dir output/council_full \
      --top 40 --anchor 30 --seed 20260904
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import random
from collections import Counter

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

# Fixed so a triage list is reproducible across runs; override with --seed.
DEFAULT_SEED = 20260904


def split_score(verdicts: list[str]) -> float:
    """Disagreement of one span's verdicts: 0.0 = unanimous, 0.5 = evenly split.

    min(keep, dismiss) / total. Deliberately symmetric — a 6-4 keep split and a 6-4
    dismiss split are equally uninformative, and the council majority is equally weak
    evidence in both directions.
    """
    if not verdicts:
        return 0.0
    keep = sum(v == "keep" for v in verdicts)
    return min(keep, len(verdicts) - keep) / len(verdicts)


def load_judges(council_dir: str) -> dict[str, dict[str, str]]:
    """Auto-discover local_*.json judges, mirroring analyze.py's discovery."""
    judges = {}
    for path in sorted(glob.glob(os.path.join(council_dir, "local_*.json"))):
        name = os.path.basename(path).replace(".json", "")
        judges[name] = {d["id"]: d["verdict"] for d in json.load(open(path))}
    return judges


def score_spans(items: list[dict], judges: dict[str, dict[str, str]]) -> list[dict]:
    """Attach per-span verdict counts and a split score. Pure; sorted most-split first."""
    scored = []
    for it in items:
        verdicts = [j[it["id"]] for j in judges.values() if it["id"] in j]
        keep = sum(v == "keep" for v in verdicts)
        scored.append({
            "id": it["id"],
            "text": it["text"],
            "type": it["types"][0] if it["types"] else None,
            "doc": it["doc"],
            "n_judges": len(verdicts),
            "keep": keep,
            "dismiss": len(verdicts) - keep,
            "split": round(split_score(verdicts), 4),
        })
    return sorted(scored, key=lambda s: (-s["split"], s["id"]))


def select_anchor(scored: list[dict], size: int, seed: int) -> list[dict]:
    """A seeded random sample of UNANIMOUS spans (split == 0).

    Sampled from the unanimous set on purpose: contested spans are already surfaced by
    the ranking, so the anchor's job is to test the council exactly where it is most
    confident — the only place a shared blind spot could hide undetected.
    """
    unanimous = [s for s in scored if s["split"] == 0.0]
    if not unanimous:
        return []
    return random.Random(seed).sample(unanimous, min(size, len(unanimous)))


def main() -> None:
    ap = argparse.ArgumentParser(description="Rank council spans by judge disagreement")
    ap.add_argument("--council-dir", default=os.path.join(REPO, "output", "council_full"))
    ap.add_argument("--top", type=int, default=40, help="contested spans to list")
    ap.add_argument("--anchor", type=int, default=30, help="unanimous spans to sample")
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = ap.parse_args()

    council = (args.council_dir if os.path.isabs(args.council_dir)
               else os.path.join(REPO, args.council_dir))
    items = json.load(open(os.path.join(council, "council_sample.json")))
    judges = load_judges(council)
    if not judges:
        raise SystemExit(f"no local_*.json judges found in {council}")

    scored = score_spans(items, judges)
    contested = [s for s in scored if s["split"] > 0.0]
    anchor = select_anchor(scored, args.anchor, args.seed)

    print("=" * 70)
    print(f"COUNCIL TRIAGE — {len(scored)} spans, {len(judges)} judges "
          f"(dir={os.path.relpath(council, REPO)})")
    print("=" * 70)

    print("\nDisagreement distribution (min(keep,dismiss) of judges):")
    for split, n in sorted(Counter(s["split"] for s in scored).items()):
        minority = round(split * len(judges))
        bar = "#" * min(50, round(n / max(1, len(scored)) * 200))
        print(f"  {minority}/{len(judges)} against  split={split:<6} {n:5} spans  {bar}")

    print(f"\nUnanimous {len(scored) - len(contested)}/{len(scored)} "
          f"({(len(scored)-len(contested))/len(scored):.0%})   "
          f"contested {len(contested)}/{len(scored)} "
          f"({len(contested)/len(scored):.0%})")

    print("\nContested spans by detector type:")
    for t, n in Counter(s["type"] for s in contested).most_common():
        print(f"  {str(t):10} {n:5}")

    print(f"\nTop {min(args.top, len(contested))} most-contested spans:")
    for s in contested[:args.top]:
        print(f"  {s['keep']:2}k/{s['dismiss']:2}d  {str(s['type']):9} "
              f"{s['text'][:52]!r}")

    out = {
        "council_dir": os.path.relpath(council, REPO),
        "n_spans": len(scored),
        "n_judges": len(judges),
        "judges": sorted(judges),
        "n_unanimous": len(scored) - len(contested),
        "n_contested": len(contested),
        "seed": args.seed,
        "contested": contested[:args.top],
        "anchor": anchor,
    }
    out_path = os.path.join(council, "triage.json")
    tmp = out_path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(out, f, indent=2)
    os.replace(tmp, out_path)

    print(f"\nHuman review shortlist: {min(args.top, len(contested))} contested "
          f"+ {len(anchor)} unanimous anchor = "
          f"{min(args.top, len(contested)) + len(anchor)} spans "
          f"({(min(args.top,len(contested))+len(anchor))/len(scored):.1%} of the corpus)")
    print(f"wrote {os.path.relpath(out_path, REPO)}")


if __name__ == "__main__":
    main()
