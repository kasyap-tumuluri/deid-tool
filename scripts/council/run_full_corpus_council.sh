#!/bin/bash
# Runs the 10-model Safe Harbor council (same models as F4) over the full-corpus
# sample (1604 items, output/council_full/council_sample.json), one model at a
# time (single local GPU, sequential — same discipline as F4's f4_run.log).
# deepseek-r1:8b is ordered LAST: it dominated F4's runtime (48 of 56 min for 86
# items), so the other nine land first and are already usable while it runs.
set -euo pipefail
cd "$(dirname "$0")/../.."
VENV=/Users/kasyaptumuluri/Desktop/Projects/deid/deid-tool/.venv
OUT=output/council_full
LOG=$OUT/run.log

MODELS=(gemma2:9b mistral:7b qwen2.5:3b llama3.1:8b gemma2:2b llama3.2:3b granite3.1-dense:8b qwen2.5:7b phi3 deepseek-r1:8b)

echo "=== full-corpus council run (re)started $(date -u +%FT%TZ) ===" | tee -a "$LOG"
for m in "${MODELS[@]}"; do
  # matches add_local_judge.py's own naming: strip ':' then '.' from the model name
  outfile="$OUT/local_$(echo "$m" | tr ':' '_' | tr -d '.').json"
  if [[ -f "$outfile" ]]; then
    echo "--- $m: skip, already judged ($outfile exists) ---" | tee -a "$LOG"
    continue
  fi
  echo "--- $m: $(date -u +%FT%TZ) ---" | tee -a "$LOG"
  "$VENV/bin/python" scripts/council/add_local_judge.py "$m" \
    --rubric-file scripts/council/rubric_safe_harbor.txt \
    --sample "$OUT/council_sample.json" \
    --out-dir "$OUT" 2>&1 | tee -a "$LOG"
done

echo "--- analyze: $(date -u +%FT%TZ) ---" | tee -a "$LOG"
"$VENV/bin/python" scripts/council/analyze.py --council-dir "$OUT" 2>&1 | tee -a "$LOG"
echo "=== full-corpus council run finished $(date -u +%FT%TZ) ===" | tee -a "$LOG"
