# Planner studies

Scripts for the pilot runs and studies in [docs/16](../../../docs/16-pilots.md). They read planner outputs (gitignored `runs/`)
and print tables; none of them changes a plan.

| Script | What it does |
|---|---|
| `formfactor.sh <base-run> <out> [tier] [designer]` | Lays out every production plant of a base run with 1, 2 and 3 floors, then gates, blueprints and materials |
| `ffmetrics.mjs <out>` | Comparison table of the form-factor layouts (size, tiles, couplings, lifts, walks, shell, concrete) |
| `fill.mjs <viewer-run> <base-run> <out>` | Optional ground fill per plant and form factor on the viewer terrain (approximate) |
| `compare.py <viewer-run> <base-run>...` | Tiles, distinct blueprints, raw-resource units, concrete and fill per plant, for several base runs |
| `p1-materials.py <game-data> <save-report.md>` | Materials per stage, stock check and power of the P0/P1 build list (docs/15) |
| `check-links.py <base-run>` | Link, pipe and miner tiers by need and inside the run's unlock basis; no fluid on a belt or vehicle |
| `plan-diff.py <game-data> <plan.json>` | Re-solves a solver plan with its own settings and prints `same` or the differences |
| `solver-matrix.py <game-data> <out>` | 16 tier-9 solver plans over every production machine: exit 0, G1, no fluid left over, case checks |
| `check-p1.py --plan <plan.json>` | The P1 aluminium block (docs/15) as the solver plans it: steps, clocks, raw, by-product loops, power |
| `check-p1.py <base-run> [--require layout,blueprints,project]` | A base.py run of `p1-alu.json`, in five sections. **plan:** the solver plan. **masterplan:** no hub, docks, external copper, own bauxite node, water, pinned outposts, Mk3 feeders, grid power and lines. **layout:** the process block. **blueprints:** no blocking tile-bp problem, and the recipe paths, refinery clocks and classes read back from the files. **project:** the stages, the tie-in power line in S1, the Copper Ingot fill, the stock check and the power |
| `regress.sh [--save <file.sav>] [--only base-0,base-1,cu-1,p1-alu] [--evals N]` | Fast regression after a planner change: the four runs in parallel (about 1 minute), then gates, link tiers and the P1 checks, one line per run and `regress: PASS` or `FAIL`. The save is remembered in the output folder (gitignored) |
| `bp-dump.mjs <bp-dir or file.sbp> ...` | What written blueprints hold, read back from the files (parse only): class counts, and each machine's recipe path and clock |

Run Python with `.venv/bin/python -I`. The game data path comes from `SF_GAME_DATA`, or the default under `references/`.
