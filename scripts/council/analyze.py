"""Compare all council judges on the persisted sample and write results.

Auto-discovers <council-dir>/cloud_*.json and local_*.json, so a judge added
later (e.g. gemma2:9b via add_local_judge.py) is folded in on re-run. Reports
per-judge false-positive (dismissal) rate, council-majority rates, Fleiss'
kappa, and cloud-vs-local divergence by type. Writes council_results.json.

Usage:
  .venv/bin/python scripts/council/analyze.py
  .venv/bin/python scripts/council/analyze.py --council-dir output/council_sh

The sample's `_my_verdict` (a single-judge dry-pass baseline) is optional: the
original F2 council carries it; a fresh council under another policy need not.
"""
import argparse
import glob
import json
import os
from collections import Counter, defaultdict

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

ap = argparse.ArgumentParser()
ap.add_argument("--council-dir", default=os.path.join(REPO, "output", "council"))
args = ap.parse_args()
COUNCIL = args.council_dir if os.path.isabs(args.council_dir) else os.path.join(REPO, args.council_dir)


def load(path):
    return {d["id"]: d["verdict"] for d in json.load(open(path))}


items = json.load(open(os.path.join(COUNCIL, "council_sample.json")))
ids = [it["id"] for it in items]
types = {it["id"]: it["types"][0] for it in items}
mine = {it["id"]: it["_my_verdict"] for it in items} if "_my_verdict" in items[0] else None

judges = {"me(dry-pass)": mine} if mine else {}
for path in sorted(glob.glob(os.path.join(COUNCIL, "cloud_*.json")) +
                   glob.glob(os.path.join(COUNCIL, "local_*.json"))):
    judges[os.path.basename(path).replace(".json", "")] = load(path)

cloud = [j for j in judges if j.startswith("cloud_")]
local = [j for j in judges if j.startswith("local_")]


def dismiss_rate(v):
    return sum(x == "dismiss" for x in v.values()) / len(v)


def majority(names, i):
    c = Counter(judges[n][i] for n in names if i in judges[n])
    return c.most_common(1)[0][0] if c else None


def fleiss_kappa(names):
    common = [i for i in ids if all(i in judges[n] for n in names)]
    k = len(names)
    if k < 2 or not common:
        return None
    P_bar, p_cat = 0.0, {"keep": 0, "dismiss": 0}
    for i in common:
        n_keep = sum(judges[n][i] == "keep" for n in names)
        n_dis = k - n_keep
        p_cat["keep"] += n_keep
        p_cat["dismiss"] += n_dis
        P_bar += (n_keep * (n_keep - 1) + n_dis * (n_dis - 1)) / (k * (k - 1))
    P_bar /= len(common)
    total = k * len(common)
    Pe = sum((c / total) ** 2 for c in p_cat.values())
    return (P_bar - Pe) / (1 - Pe) if (1 - Pe) else 1.0


def agree_with_me(name):
    return sum(judges[name][i] == mine[i] for i in ids if i in judges[name]) / len(ids)


print("=" * 66)
print(f"COUNCIL COMPARISON — {len(ids)} items  ({len(judges)} judges)  dir={os.path.relpath(COUNCIL, REPO)}")
print("=" * 66)
print("\nPer-judge dismissal (false-positive) rate" + ("  + agreement with dry-pass:" if mine else ":"))
for n, v in judges.items():
    extra = f"   agree {agree_with_me(n):.0%}" if (mine and n != "me(dry-pass)") else ""
    print(f"  {n:22} dismiss {dismiss_rate(v):.1%}  (keep {sum(x=='keep' for x in v.values())}/{len(v)}){extra}")

print("\nCouncil majority dismissal rate:")
for label, names in [("cloud", cloud), ("local", local)]:
    if names:
        print(f"  {label:8} {dismiss_rate({i: majority(names, i) for i in ids}):.1%}  ({', '.join(names)})")

print("\nFleiss' kappa (1.0=perfect, >0.6 substantial):")
for label, names in [("cloud", cloud), ("local", local), ("all", list(judges))]:
    kap = fleiss_kappa(names)
    print(f"  {label:8} k={kap:.3f}" if kap is not None else f"  {label:8} n/a")

if cloud and local:
    print("\nCloud-majority vs local-majority divergence, by type:")
    diverge = defaultdict(list)
    for i in ids:
        cm, lm = majority(cloud, i), majority(local, i)
        if cm != lm:
            diverge[types[i]].append((i, cm, lm))
    if not diverge:
        print("  (none)")
    for t, rows in sorted(diverge.items(), key=lambda kv: -len(kv[1])):
        print(f"  {t:9} {len(rows)}: " + ", ".join(f"#{i}(cloud={cm},local={lm})" for i, cm, lm in rows[:8]))

alln = list(judges)
unanimous = sum(len({judges[n][i] for n in alln if i in judges[n]}) == 1 for i in ids)
print(f"\nUnanimous across all judges: {unanimous}/{len(ids)} ({unanimous/len(ids):.0%})")

results = {
    "council_dir": os.path.relpath(COUNCIL, REPO),
    "n": len(ids),
    "per_judge_dismiss_rate": {n: round(dismiss_rate(v), 4) for n, v in judges.items()},
    "cloud_majority_dismiss": round(dismiss_rate({i: majority(cloud, i) for i in ids}), 4) if cloud else None,
    "local_majority_dismiss": round(dismiss_rate({i: majority(local, i) for i in ids}), 4) if local else None,
    "fleiss_cloud": fleiss_kappa(cloud), "fleiss_local": fleiss_kappa(local),
    "fleiss_all": fleiss_kappa(list(judges)), "unanimous": unanimous,
}
json.dump(results, open(os.path.join(COUNCIL, "council_results.json"), "w"), indent=2)
print(f"\nwrote {os.path.relpath(os.path.join(COUNCIL, 'council_results.json'), REPO)}")
