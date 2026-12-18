#!/bin/sh
# Prompt ablation: rerun every roundtable with the no-disagree panelist prompt, RUNS times each.
#   RT_ENV=/path/to/.env sh experiments/run_ablation.sh OUT_DIR [RUNS=2]
OUT=$1; RUNS=${2:-2}
# one run of every table at a time (5 in parallel), so rate and credit limits are not hit
for r in $(seq 1 "$RUNS"); do
  for f in prompts/roundtables/*.toml; do
    id=$(basename "$f" .toml)
    d="$OUT/$id-r$r"; mkdir -p "$d"
    python3 marathi_roundtable/roundtable.py "$f" all --out "$d" --variant no-disagree > "$d/run.log" 2>&1 &
  done
  wait
done
