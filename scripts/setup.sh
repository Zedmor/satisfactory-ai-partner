#!/usr/bin/env bash
# One-shot setup of the tools inside WSL (Ubuntu) or Linux/macOS. Safe to re-run. Needs git, curl, python3 (+venv), node >= 20.
#   ./scripts/setup.sh            # references, Node deps, Python venv, blueprint templates, then a smoke test
set -euo pipefail
cd "$(dirname "$0")/.."
need() { command -v "$1" >/dev/null || { echo "missing: $1 ($2)" >&2; exit 1; }; }
need git "sudo apt install git"; need curl "sudo apt install curl"; need python3 "sudo apt install python3 python3-venv"
need node "install Node.js 20+ (see README)"; need npm "comes with Node.js"
node -e 'process.exit(+process.versions.node.split(".")[0] >= 20 ? 0 : 1)' || { echo "Node.js 20+ needed, have $(node -v)" >&2; exit 1; }

echo "== upstream references (references/, gitignored)"; ./scripts/clone-references.sh
echo "== Node packages (tools/bp-lab: blueprint and save parser)"; (cd tools/bp-lab && npm ci --no-audit --no-fund)
echo "== Node packages (tools/viewer: three.js, headless screenshots)"; (cd tools/viewer && npm ci --no-audit --no-fund)
echo "== Python venv (tools/planner/.venv)"
[ -x tools/planner/.venv/bin/python ] || python3 -m venv tools/planner/.venv
tools/planner/.venv/bin/pip install -q --upgrade pip
tools/planner/.venv/bin/pip install -q -r tools/planner/requirements.txt
echo "== blueprint templates (downloads/, gitignored)"; ./scripts/fetch-templates.sh

GD=references/ficsit-foreman/packages/sf-game-data/data/stable/sf-game-data.json
[ -f "$GD" ] || { echo "game data not found at $GD" >&2; exit 1; }
echo "== smoke test: solver, layout, verify, blueprints (offline, ~10 s)"
P=tools/planner; T=$(mktemp -d)
$P/.venv/bin/python -I $P/solve.py "$GD" "Reinforced Iron Plate" 5 "$T/plan.json" --tier 3 > /dev/null
SF_GAME_DATA="$GD" $P/.venv/bin/python -I $P/optimize.py "$T/plan.json" "$T/cand.json" --tier 4 --evals 200 --top 1 --floors 1-2 > /dev/null
$P/.venv/bin/python -I -c "import json,sys; json.dump(json.load(open(sys.argv[1]))['candidates'][0]['spec'], open(sys.argv[2],'w'))" "$T/cand.json" "$T/spec.json"
$P/.venv/bin/python -I $P/layout.py "$T/plan.json" "$T/spec.json" "$T/layout.json" --designer mk1 > /dev/null
$P/.venv/bin/python -I $P/verify.py "$T/plan.json" "$T/layout.json" "$T/gates.json"
node $P/tile-bp.mjs "$T/layout.json" "$T/bp" > "$T/bp.log" 2>&1 && echo "tile-bp: $(ls "$T/bp" | grep -c '\.sbp$') blueprints written" || { tail -5 "$T/bp.log"; exit 1; }
rm -rf "$T"
echo "== setup OK. Next: README 'Run it' (base.py), and install Claude Code / Codex if you want the agent loops."
