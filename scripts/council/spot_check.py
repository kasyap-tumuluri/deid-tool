"""Human spot-check of the local council on the cut-candidate patterns.

Draws the ORG / QUASI / DATE spans from the Safe Harbor sample and presents them
one at a time for a HUMAN KEEP/DISMISS against docs/REVIEW_RUBRIC.md, with the
council's verdict HIDDEN. At the end it reports the human's agreement with the
council majority — overall and PER PATTERN — the number that says whether the
council is a usable proxy for the pattern-cut decision.

This does NOT measure the charter gate (an instrumented human dismissal rate over
a full real document). It measures human-vs-council agreement on the specific spans
a cut would remove. See FINDINGS.md "Provenance": a validated proxy justifies a
pattern cut; it does not measure the gate.

Usage:
  .venv/bin/python scripts/council/spot_check.py
  .venv/bin/python scripts/council/spot_check.py --types ORG,QUASI,DATE --seed 20260720
Writes output/council_sh/human_spotcheck-<UTC>.json  (gitignored)
"""
import argparse
import glob
import json
import os
from collections import Counter
from datetime import datetime, timezone

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
COUNCIL_SH = os.path.join(REPO, "output", "council_sh")

# Condensed Safe Harbor reminder per type (full policy: docs/REVIEW_RUBRIC.md).
RUBRIC = {
    "ORG": "Organizations are NOT Safe Harbor identifiers -> DISMISS "
           "(public agencies, foundations, schools, company/font names, document titles).",
    "QUASI": "A quasi-identifier phrase is NOT a Safe Harbor category -> DISMISS, "
             "UNLESS the span itself contains a real name / a sub-state place / a specific date / an ID.",
    "DATE": "KEEP a specific date more precise than a year (month+day or full date). "
            "DISMISS a bare year alone, or relative/generic time (today, those days, decades, bare months).",
    "NAME": "KEEP any real person's name. DISMISS only non-person misfires (a place, a court case, a title).",
    "LOCATION": "KEEP a city/town/county/ZIP (sub-state). DISMISS a state, region, country, or named park.",
    "ADDRESS": "KEEP an actual street address. DISMISS a public facility/park/building name.",
    "ID": "KEEP a real personal ID (SSN, record/account number). DISMISS a shape-collision (pay grade, decade).",
}


def council_majority():
    """Per-id majority verdict of the local judges (the council). HIDDEN from review."""
    per_id = {}
    for path in sorted(glob.glob(os.path.join(COUNCIL_SH, "local_*.json"))):
        for d in json.load(open(path)):
            per_id.setdefault(d["id"], []).append(d["verdict"])
    return {i: Counter(v).most_common(1)[0][0] for i, v in per_id.items()}


def draw(types, seed):
    items = json.load(open(os.path.join(COUNCIL_SH, "council_sample.json")))
    picked = [it for it in items if it["types"][0] in types]
    # Deterministic shuffle so type strata are interleaved, not blocked.
    picked.sort(key=lambda it: (hash((seed, it["id"])) & 0xFFFFFFFF))
    return picked


def prompt_verdict(it, n, total):
    t = it["types"][0]
    ctx = f"...{it['left_context']}[[ {it['text']} ]]{it['right_context']}..."
    print("\n" + "=" * 70)
    print(f"[{n}/{total}]  type: {' / '.join(it['types'])}   source: {', '.join(it['sources'])}")
    print("-" * 70)
    print(ctx)
    print("-" * 70)
    print(f"rubric ({t}): {RUBRIC.get(t, 'see docs/REVIEW_RUBRIC.md')}")
    while True:
        ans = input("  [k]eep  [d]ismiss  [u]ndo  [q]uit-and-score: ").strip().lower()
        if ans in ("k", "d", "u", "q"):
            return ans
        print("  (enter k, d, u, or q)")


def report(decisions, council):
    print("\n" + "#" * 70)
    print(f"SPOT-CHECK RESULT — {len(decisions)} spans reviewed by a HUMAN")
    print("#" * 70)
    by_type = {}
    conf = Counter()
    disagreements = []
    for d in decisions:
        c = council[d["id"]]
        agree = d["human"] == c
        by_type.setdefault(d["type"], []).append(agree)
        conf[(d["human"], c)] += 1
        if not agree:
            disagreements.append((d["id"], d["type"], d["span"], d["human"], c))

    overall = sum(d["human"] == council[d["id"]] for d in decisions) / len(decisions)
    print(f"\nOVERALL human-vs-council agreement: {overall:.1%}  ({len(decisions)} spans)")
    print("\nPer pattern (this is what the per-pattern cut decision rests on):")
    for t, flags in sorted(by_type.items()):
        print(f"  {t:9} {sum(flags)}/{len(flags)}  = {sum(flags)/len(flags):.0%} agreement")
    print("\nConfusion (human, council):")
    for (h, c), n in sorted(conf.items()):
        tag = "  <- disagree" if h != c else ""
        print(f"  human={h:8} council={c:8} : {n}{tag}")
    if disagreements:
        print(f"\nDisagreements ({len(disagreements)}) — human verdict vs council:")
        for i, t, span, h, c in disagreements:
            print(f"  #{i} {t:9} human={h:8} council={c:8}  {span!r}")
    return overall, {t: round(sum(f) / len(f), 4) for t, f in by_type.items()}


def main():
    ap = argparse.ArgumentParser(description="Human spot-check vs the local council")
    ap.add_argument("--types", default="ORG,QUASI,DATE", help="comma-separated cut-candidate types")
    ap.add_argument("--seed", type=int, default=20260720)
    args = ap.parse_args()
    types = set(t.strip() for t in args.types.split(","))

    council = council_majority()  # loaded up front but NEVER shown during review
    spans = draw(types, args.seed)
    if not spans:
        raise SystemExit(f"no spans of types {sorted(types)} in the sample")

    print(f"Spot-check: {len(spans)} spans across {sorted(types)}. "
          "Apply docs/REVIEW_RUBRIC.md. The council's verdict is hidden until you finish.")
    decisions = []
    i = 0
    while i < len(spans):
        it = spans[i]
        ans = prompt_verdict(it, i + 1, len(spans))
        if ans == "q":
            break
        if ans == "u":
            if decisions:
                decisions.pop()
                i -= 1
            continue
        decisions.append({"id": it["id"], "type": it["types"][0],
                          "span": it["text"], "human": "keep" if ans == "k" else "dismiss"})
        i += 1

    if not decisions:
        raise SystemExit("no verdicts recorded — nothing to score")

    overall, per_type = report(decisions, council)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = os.path.join(COUNCIL_SH, f"human_spotcheck-{stamp}.json")
    json.dump({
        "reviewed_at": datetime.now(timezone.utc).isoformat(),
        "n": len(decisions), "types": sorted(types), "seed": args.seed,
        "agreement_overall": round(overall, 4), "agreement_per_type": per_type,
        "decisions": [{**d, "council": council[d["id"]]} for d in decisions],
    }, open(out, "w"), indent=2)
    print(f"\nsaved -> {os.path.relpath(out, REPO)}")
    print("NOTE: this is a cut-proxy validation, NOT the charter gate "
          "(human dismissal rate on a full document). See FINDINGS.md Provenance.")


if __name__ == "__main__":
    main()
