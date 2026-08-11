#!/bin/bash
# Auto-restart supervisor for run_full_corpus_council.sh.
#
# add_local_judge.py now checkpoints every verdict as it's judged, so a mid-run
# death loses at most one in-flight item instead of a whole model's progress
# (see git log on add_local_judge.py). That made recovery cheap, but recovery
# still required a human/agent to notice the process was gone and relaunch it
# by hand — this loop is that missing piece. It re-runs
# run_full_corpus_council.sh until it exits 0 (all 10 models judged + the
# trailing analyze.py step finished), retrying any non-zero exit with a short
# backoff, capped at MAX_RETRIES so a genuinely broken environment (e.g. the
# Ollama daemon down for good) fails loudly instead of looping forever.
set -uo pipefail
cd "$(dirname "$0")/../.."
OUT=output/council_full
LOG=$OUT/supervisor.log
MAX_RETRIES=${MAX_RETRIES:-30}
BACKOFF_SECONDS=${BACKOFF_SECONDS:-15}
RUNNER=${RUNNER:-scripts/council/run_full_corpus_council.sh}

mkdir -p "$OUT"
attempt=0
while true; do
  attempt=$((attempt + 1))
  echo "=== supervisor: attempt $attempt/$MAX_RETRIES, $(date -u +%FT%TZ) ===" | tee -a "$LOG"
  bash "$RUNNER"
  code=$?
  if [[ $code -eq 0 ]]; then
    echo "=== supervisor: $RUNNER exited 0 (complete) — stopping, $(date -u +%FT%TZ) ===" | tee -a "$LOG"
    exit 0
  fi
  echo "--- supervisor: $RUNNER exited $code on attempt $attempt, $(date -u +%FT%TZ) ---" | tee -a "$LOG"
  if [[ $attempt -ge $MAX_RETRIES ]]; then
    echo "=== supervisor: hit MAX_RETRIES=$MAX_RETRIES, giving up, $(date -u +%FT%TZ) ===" | tee -a "$LOG"
    exit 1
  fi
  sleep "$BACKOFF_SECONDS"
done
