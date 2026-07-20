"""Judge the persisted council sample with one local Ollama model.

Usage:
  .venv/bin/python scripts/council/add_local_judge.py gemma2:9b
  .venv/bin/python scripts/council/add_local_judge.py gemma2:9b \
      --rubric-file scripts/council/rubric_safe_harbor.txt \
      --out-dir output/council_sh

Reads  <sample>              (default output/council/council_sample.json)
Writes <out-dir>/local_<model>.json    ([{id, verdict}])

Fully local (127.0.0.1 Ollama) — honors the absolute rule. With no --rubric-file
it uses the original personal-identifier-only rubric (the F2 method, byte
identical); --rubric-file swaps in another FIXED rubric (e.g. HIPAA Safe Harbor)
so the same tested judging path yields a comparable council under a different
policy, and --out-dir keeps those verdicts in a separate namespace. Re-run
analyze.py (pointed at the same --out-dir) afterward to fold the judge in.
"""
import argparse
import json
import os
import re
import sys
import urllib.request

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
COUNCIL = os.path.join(REPO, "output", "council")
OLLAMA = "http://127.0.0.1:11434/api/generate"

# The original F2 rubric (personal-identifier-only). Kept inline so the default
# invocation reproduces F2 exactly; --rubric-file overrides it with another policy.
DEFAULT_RUBRIC = """You are one independent judge for a de-identification tool. Classify ONE flagged text span as KEEP or DISMISS under this FIXED rubric (do not invent your own policy).

KEEP = genuine PERSONAL identifier: a real person's name; a specific calendar date or year (e.g. "June 20, 2020", "1977"); a granular locality tied to specific people (a specific small county/town/neighborhood); a personal ID number.
DISMISS (false positive):
- ORG type: ALWAYS dismiss (public agencies, foundations, schools, company/font names, document titles are not personal identifiers).
- ADDRESS type: dismiss public park/facility names (not a private street address).
- LOCATION type: dismiss broad places (states, countries, major cities, named national parks, regions). KEEP only a granular locality tied to a named community.
- DATE type: dismiss relative/generic time ("today", "those days", "five years", bare months, decades). KEEP only specific calendar dates/years.
- QUASI type: dismiss generic phrases and bare job titles. KEEP only when the span itself contains a real person's name or a specific year.
- NAME type: KEEP all real person names. DISMISS only misfires where a non-person was tagged (e.g. "Victor" in "V as in Victor", a park name, a video title, "Brown" = the court case).

Answer with EXACTLY ONE WORD: KEEP or DISMISS."""


def ask(model, item, rubric):
    span = item["text"]
    prompt = (f"{rubric}\n\nFlagged span: \"{span}\"\n"
              f"Detector type(s): {', '.join(item['types'])}\n"
              f"Context: ...{item['left_context']}[[{span}]]{item['right_context']}...\n\n"
              f"Your one-word verdict (KEEP or DISMISS):")
    body = json.dumps({"model": model, "prompt": prompt, "stream": False,
                       "options": {"temperature": 0}}).encode()
    req = urllib.request.Request(OLLAMA, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        out = json.load(resp)["response"]
    m = re.search(r"\b(keep|dismiss)\b", out, re.IGNORECASE)
    return m.group(1).lower() if m else "unparsed"


def main():
    ap = argparse.ArgumentParser(description="Judge the council sample with one local model")
    ap.add_argument("model", help="ollama model, e.g. gemma2:9b")
    ap.add_argument("--rubric-file", help="path to a fixed rubric prompt; default = F2 rubric")
    ap.add_argument("--out-dir", default=COUNCIL, help="where to write local_<model>.json")
    ap.add_argument("--sample", default=os.path.join(COUNCIL, "council_sample.json"))
    args = ap.parse_args()

    rubric = open(args.rubric_file, encoding="utf-8").read() if args.rubric_file else DEFAULT_RUBRIC
    os.makedirs(args.out_dir, exist_ok=True)

    items = json.load(open(args.sample))
    blind = [{k: v for k, v in it.items() if k != "_my_verdict"} for it in items]
    results, keep, dismiss, bad = [], 0, 0, 0
    for it in blind:
        try:
            v = ask(args.model, it, rubric)
        except Exception as e:  # noqa: BLE001
            v = "unparsed"
            print(f"  id={it['id']} error: {e}", file=sys.stderr)
        if v == "unparsed":
            bad += 1
            v = "keep"  # conservative default for a de-id tool
        keep += v == "keep"
        dismiss += v == "dismiss"
        results.append({"id": it["id"], "verdict": v})

    path = os.path.join(args.out_dir, f"local_{args.model.replace(':', '_').replace('.', '')}.json")
    with open(path, "w") as f:
        json.dump(results, f, indent=2)
    print(f"{args.model}: keep {keep}, dismiss {dismiss}, unparsed->keep {bad}, "
          f"total {len(results)} -> {os.path.relpath(path, REPO)}")
    print(f"now re-run: .venv/bin/python scripts/council/analyze.py --council-dir {os.path.relpath(args.out_dir, REPO)}")


if __name__ == "__main__":
    main()
