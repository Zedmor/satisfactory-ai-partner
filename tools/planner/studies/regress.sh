#!/usr/bin/env bash
# Fast regression check of the planner: base-0, base-1, cu-1, P1 (p1-alu), P2 (rail trunk), P3 (oil power) and L1 (logistics backbone) run
# in parallel, then one line per run (gates, link tiers, P1 checks, time) and a final PASS or FAIL. Use it after every planner change, instead of re-running
# the runs one by one.
# Usage: tools/planner/studies/regress.sh [--save <file.sav> | --unlocks <unlocks.json>] [--out runs/regress] [--evals N]
#                                          [--only base-0,base-1,cu-1,p1-alu,p2-rail,p3-power,l1-logistics]
# P1 plans at the save's unlocks: pass --save once; later runs reuse <out>/unlocks.json. It uses base.py's fast default
# effort; --evals overrides it. The gates, not the best layout, are what this checks.
set -u
CALLER=$PWD
abspath() { case "$1" in /*) echo "$1" ;; *) echo "$CALLER/$1" ;; esac; }
cd "$(dirname "$0")/.."                      # tools/planner
GD=${SF_GAME_DATA:-../../references/ficsit-foreman/packages/sf-game-data/data/stable/sf-game-data.json}
OUT=runs/regress; EVALS=""; ONLY="base-0,base-1,cu-1,p1-alu,p2-rail,p3-power,l1-logistics"; UNL=()
while [ $# -gt 0 ]; do
  case "$1" in
    --save|--unlocks) UNL=("$1" "$(abspath "$2")"); shift 2 ;;
    --out) OUT=$2; shift 2 ;;
    --evals) EVALS=$2; shift 2 ;;
    --only) ONLY=$2; shift 2 ;;
    *) echo "unknown option: $1"; exit 2 ;;
  esac
done
mkdir -p "$OUT"
# remember the save inside the (gitignored) output folder, so later runs keep the stock check against it
if [ ${#UNL[@]} -gt 0 ] && [ "${UNL[0]}" = --save ]; then echo "${UNL[1]}" > "$OUT/save.txt"; fi
if [ ${#UNL[@]} -eq 0 ] && [ -f "$OUT/save.txt" ] && [ -f "$(cat "$OUT/save.txt")" ]; then UNL=(--save "$(cat "$OUT/save.txt")"); fi
if [ ${#UNL[@]} -eq 0 ] && [ -f "$OUT/unlocks.json" ]; then UNL=(--unlocks "$OUT/unlocks.json"); fi

args_of() {
  case "$1" in
    base-0) echo "${EVALS:+--evals $EVALS}" ;;
    base-1) echo "--blueprints${EVALS:+ --evals $EVALS}" ;;
    cu-1) echo "--blueprints${EVALS:+ --evals $EVALS}" ;;
    p1-alu) echo "--blueprints --drawings${EVALS:+ --evals $EVALS}" ;;
    p2-rail|p3-power|l1-logistics) echo "--blueprints${EVALS:+ --evals $EVALS}" ;;
    *) echo "" ;;
  esac
}

RUNS=$(echo "$ONLY" | tr ',' ' ')
for r in $RUNS; do
  case "$r" in base-0|base-1|cu-1|p1-alu|p2-rail|p3-power|l1-logistics) ;; *) echo "unknown run: $r"; exit 2 ;; esac
  a=$(args_of "$r")
  extra=()
  if [ "$r" = p1-alu ] || [ "$r" = p2-rail ] || [ "$r" = p3-power ] || [ "$r" = l1-logistics ]; then   # plans at the save's unlocks
    [ ${#UNL[@]} -eq 0 ] && { echo "$r needs --save <file.sav> or --unlocks <unlocks.json> (once)"; exit 2; }
    extra=("${UNL[@]}")
  fi
  rm -rf "${OUT:?}/$r"
  ( s=$(date +%s); .venv/bin/python -I base.py "$GD" "requirements/$r.json" "$OUT/$r" $a ${extra[@]+"${extra[@]}"} > "$OUT/$r.log" 2>&1; echo "$? $(( $(date +%s) - s ))" > "$OUT/$r.status" ) &
done
wait

fail=0
for r in $RUNS; do
  read -r code secs < "$OUT/$r.status"
  sum="$OUT/$r/base-summary.md"
  if [ "$code" = 0 ] && grep -q 'All gates: \*\*PASS\*\*' "$sum" 2>/dev/null; then g="gates PASS"; else g="gates FAIL (exit $code, see $OUT/$r.log)"; fail=1; fi
  l=$(.venv/bin/python -I studies/check-links.py "$OUT/$r" 2>&1 | tail -1)
  case "$l" in *FAIL*|*ailure*|*Traceback*|*rror*) fail=1 ;; esac
  extra=""
  if [ "$r" = p1-alu ] && [ -d "$OUT/$r" ]; then
    extra=$(.venv/bin/python -I studies/check-p1.py "$OUT/$r" 2>&1 | tail -1)
    case "$extra" in *FAIL*|*ailure*|*Traceback*|*rror*) fail=1 ;; esac
    [ -f "$OUT/$r/unlocks.json" ] && cp "$OUT/$r/unlocks.json" "$OUT/unlocks.json"
  fi
  echo "$r: $g | links: $l${extra:+ | p1: $extra} | ${secs}s"
done
[ $fail = 0 ] && echo "regress: PASS" || echo "regress: FAIL"
exit $fail
