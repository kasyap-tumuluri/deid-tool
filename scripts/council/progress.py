"""Read-only status check for a council run — no side effects.

Reports, per model in the fixed roster: done (with keep/dismiss split), in
progress (checkpoint line count / total, %), or not started. Existing status
required grepping run.log or manually `wc -l`-ing a checkpoint file; this
gives the whole roster at a glance.

Usage:
  .venv/bin/python scripts/council/progress.py
  .venv/bin/python scripts/council/progress.py --out-dir output/council_full
"""
import argparse
import json
import os

MODELS = ["gemma2:9b", "mistral:7b", "qwen2.5:3b", "llama3.1:8b", "gemma2:2b",
          "llama3.2:3b", "granite3.1-dense:8b", "qwen2.5:7b", "phi3", "deepseek-r1:8b"]


def tag(model):
    return model.replace(":", "_").replace(".", "")


def main():
    ap = argparse.ArgumentParser(description="Status of a council run (which models are done/in-progress/not-started)")
    ap.add_argument("--out-dir", default="output/council_full")
    ap.add_argument("--sample", default=None, help="defaults to <out-dir>/council_sample.json")
    args = ap.parse_args()

    sample_path = args.sample or os.path.join(args.out_dir, "council_sample.json")
    total = len(json.load(open(sample_path))) if os.path.exists(sample_path) else None

    done = 0
    print(f"{'model':22} status")
    print("-" * 60)
    for m in MODELS:
        t = tag(m)
        out_path = os.path.join(args.out_dir, f"local_{t}.json")
        ckpt_path = os.path.join(args.out_dir, f".ckpt_local_{t}.jsonl")
        if os.path.exists(out_path):
            results = json.load(open(out_path))
            keep = sum(r["verdict"] == "keep" for r in results)
            dismiss = sum(r["verdict"] == "dismiss" for r in results)
            print(f"{m:22} done — keep {keep}, dismiss {dismiss} ({len(results)} total)")
            done += 1
        elif os.path.exists(ckpt_path):
            n = sum(1 for _ in open(ckpt_path))
            frac = f"{n}/{total} ({100 * n / total:.0f}%)" if total else str(n)
            print(f"{m:22} in progress — {frac}")
        else:
            print(f"{m:22} not started")
    print("-" * 60)
    print(f"{done}/{len(MODELS)} models done")


if __name__ == "__main__":
    main()
