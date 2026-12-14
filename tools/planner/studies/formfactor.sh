#!/usr/bin/env bash
# Form-factor study: each production plant of a base run laid out with 1, 2 and 3 floors (fixed), then layout -> gates ->
# blueprints -> materials, so one-floor and multi-floor halls can be compared (ffmetrics.mjs, fill.mjs).
# Usage: tools/planner/studies/formfactor.sh <base-run-dir> <out-dir> [tier] [designer]   e.g. runs/base-1 runs/formfactor 6 mk2
set -u
cd "$(dirname "$0")/.."                      # tools/planner
RUN=${1:?base run dir}; OUT=${2:?out dir}; TIER=${3:-6}; DES=${4:-mk2}
GD=${SF_GAME_DATA:-../../references/ficsit-foreman/packages/sf-game-data/data/stable/sf-game-data.json}
export SF_GAME_DATA=$GD
for plan in "$RUN"/plans/F-*.json; do s=$(basename "$plan" .json); for k in 1 2 3; do
  d=$OUT/$s-$k; mkdir -p "$d"
  .venv/bin/python -I optimize.py "$plan" "$d/cand.json" --tier "$TIER" --mam none --evals 1500 --top 1 --floors "$k-$k" --designer "$DES" > "$d/log.txt" 2>&1 || { echo "$s $k: optimize failed"; continue; }
  node -e "const c=JSON.parse(require('fs').readFileSync(process.argv[1],'utf8')); if(!c.candidates.length) process.exit(1); require('fs').writeFileSync(process.argv[2], JSON.stringify(c.candidates[0].spec))" "$d/cand.json" "$d/spec.json" || { echo "$s $k: no candidate"; continue; }
  .venv/bin/python -I layout.py "$plan" "$d/spec.json" "$d/layout.json" --designer "$DES" >> "$d/log.txt" 2>&1 || { echo "$s $k: layout failed"; continue; }
  .venv/bin/python -I verify.py "$plan" "$d/layout.json" "$d/gates.json" >> "$d/log.txt" 2>&1
  node tile-bp.mjs "$d/layout.json" "$d/bp" >> "$d/log.txt" 2>&1
  node bom.mjs "$GD" "$d/bp" --out "$d/bom.json" >> "$d/log.txt" 2>&1
  echo "$s $k: done"
done; done
