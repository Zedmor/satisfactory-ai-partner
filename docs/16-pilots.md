# 16 — Pilot runs of the planners

These are the runs so far that test the planners on real inputs, and what each one showed.

- **Inputs and study scripts** are in the repo: `tools/planner/requirements/` and `tools/planner/studies/`.
- **Outputs** go to `tools/planner/runs/`, which is gitignored and never committed. They hold blueprints and data from the
  game. Re-run the command to get them back.
- **Verification:** every result here is offline (gates G0–G4). Nothing is calibrated in the game yet (docs/07).

Set the game data path first: `GD=../../references/ficsit-foreman/packages/sf-game-data/data/stable/sf-game-data.json`.
Run everything from `tools/planner`.

## Summary

| Pilot | Input | What it tests | Result |
|---|---|---|---|
| HMF-2 agent loop | `requirements/hmf-2.json` | `ipp.mjs`: planner and reviewer agents, 3 rounds, one plant (2 HMF/min, Designer Mk3) | Best round 2: two identical 4-floor cells of 96×104 m, score 7.1/10, G1–G4 pass (G4 with calibration warnings) |
| Base-0 | `requirements/base-0.json` | Whole base at tier 3: no designer, so everything is built by hand | All gates pass; belts Mk1 and Mk2, each chosen by need; `check-links` ok (numbers below) |
| Base-1 | `requirements/base-1.json` | Whole base at tier 6 (2 HMF/min, 5 plants), Designer Mk2, blueprints, library, project plan | All gates pass; 105 tile placements from 67 distinct blueprints; belts Mk1 to Mk4 by need; `check-links` ok |
| Form factor | `studies/formfactor.sh` on base-1 | The same plants laid out with 1, 2 and 3 floors | Multi-floor saves land but costs more shell and lifts (below) |
| Few blueprints | `studies/compare.py` on base-1 before and after | The blueprint objective and the base-wide library | 71 to 68 distinct blueprints, +0.7 % raw-resource units |
| Cu-1 copper | `requirements/cu-1.json` | A tier 7 base around the south-east bauxite, copper ingots 120/min | All gates pass. It showed three gaps (below); gaps 2 and 3 are closed, gap 1 is open |
| Cu-1 on the save | `requirements/cu-1.json` with `--unlocks` (or `"unlocks": "save"` and `--save`) | The same base, planned only with what the save has bought | All gates pass; no Mk5 (not bought), PP-1 water header on a Mk1 pipe, no pump; `check-links` ok |
| Alu-1 aluminium | `requirements/alu-1.json` | Aluminium ingots 60/min at the bauxite | `solve.py` plans it (2 refineries, 2 silica constructors, 1 foundry, 37.5 MW, both by-product loops). With master plan v2 it passes G0 and the site plan: water 60 m³/min at the site (1 extractor at 50 %, assumed at the site). The plant is a process block (WP4): 96 × 40 m, 3 Mk2 tiles, 45.5 MW. With `--blueprints --drawings`, all gates pass, G3 and G4 included (WP5) |
| P1 materials | `studies/p1-materials.py` | Bill of materials, stock check and power of the P0 and P1 build list | Nothing short against the save. Numbers in [docs/15](15-build-list.md) |
| P1 aluminium works | `requirements/p1-alu.json` | Block 1 of the aluminium works on the save's unlocks, planned end to end | The solver plan is the docs/15 block (`check-p1 plan: ok`). The master plan passes G0 and the site plan (`check-p1 masterplan: ok`, below): no hub, grid power, two pinned outposts on Mk3 feeders, its own bauxite node, water at the site. The plant is a process block (WP4, below): 168 × 40 m, 5 Mk2 tiles (hand design 3), 138.3 MW, G1 and G2 pass (`check-p1 layout: ok`). With `--blueprints --drawings` (WP5, below), G3 and G4 also pass. The outputs are blueprints, drawings, a library of 6 blueprints for 7 placements, and a project plan of 3 stages at 155.7 MW (hand list 160). `check-p1` is ok in all five sections. docs/15 has the results and the differences from the hand list |
| Solver matrix | `studies/solver-matrix.py` | 16 plans at tier 9 with every MAM research: refinery, blender, packager, particle accelerator, converter and quantum encoder; by-products reused, docked and looped; fluid targets | 16/16 solve, pass G1 and leave no fluid over (below) |

## Commands

```bash
node ipp.mjs --req requirements/hmf-2.json --gen claude --judge codex --rounds 3 --out runs/ipp-2
.venv/bin/python -I base.py $GD requirements/base-1.json runs/base-1 --blueprints --drawings --terrain ../viewer/runs/<save>
studies/formfactor.sh runs/base-1 runs/formfactor 6 mk2
node studies/ffmetrics.mjs runs/formfactor
node studies/fill.mjs ../viewer/runs/<save> runs/base-1 runs/formfactor
.venv/bin/python -I studies/compare.py ../viewer/runs/<save> runs/base-1-v1 runs/base-1
.venv/bin/python -I base.py $GD requirements/cu-1.json runs/cu-1 --blueprints
node save-info.mjs <file.sav> --unlocks runs/unlocks.json                           # the save's unlock basis (no file path in it)
.venv/bin/python -I base.py $GD requirements/cu-1.json runs/cu-1-save --blueprints --unlocks runs/unlocks.json
.venv/bin/python -I studies/check-links.py runs/cu-1-save                          # tiers by need and in the basis
.venv/bin/python -I base.py $GD requirements/alu-1.json runs/alu-1 --blueprints --drawings   # the plant is a process block (block.py)
.venv/bin/python -I base.py $GD requirements/p1-alu.json runs/p1-alu --save <file.sav> --viewer ../viewer/runs/<save> --skip-production
.venv/bin/python -I base.py $GD requirements/p1-alu.json runs/p1-alu --save <file.sav> --viewer ../viewer/runs/<save>   # with the process block
.venv/bin/python -I base.py $GD requirements/p1-alu.json runs/p1-alu --save <file.sav> --viewer ../viewer/runs/<save> --blueprints --drawings
.venv/bin/python -I studies/check-p1.py runs/p1-alu                                  # plan, master plan, layout, blueprints, project
node studies/bp-dump.mjs runs/p1-alu/production/F-P1/bp                              # class counts, recipes and clocks read back from the .sbp files
.venv/bin/python -I block.py $GD --plan plastic.json plastic/ --tier 9 --mam all     # a process block from any solver plan
.venv/bin/python -I studies/p1-materials.py $GD runs/save/<save>.md                 # save report from save-info.mjs --md
.venv/bin/python -I solve.py $GD "Alclad Aluminum Sheet" 30 p1.json --also "Aluminum Casing=60" --external "Copper Ingot" --unlocks runs/unlocks.json
.venv/bin/python -I verify.py --plan p1.json p1-g1.json                              # G1 only, on a solver plan
.venv/bin/python -I studies/check-p1.py --plan p1.json                               # the docs/15 numbers
.venv/bin/python -I studies/solver-matrix.py $GD <outdir>                            # 16 tier-9 plans over every machine
.venv/bin/python -I studies/plan-diff.py $GD runs/base-1/plans/F-HMF.json            # re-solve a plan with its own settings: 'same'?
```

## Form factor (base-1 plants, Designer Mk2)

| Plant | Floors | Size (m) | Footprint (m²) | Tiles | Couplings | Lift (m) | Max walk (m) | Shell items | Concrete |
|---|---|---|---|---|---|---|---|---|---|
| F-RIP | 1 | 120 × 112 × 16 | 13,440 | 20 | 28 | 283 | 162 | 3,188 | 2,879 |
| F-RIP | 2 | 120 × 64 × 28 | 7,680 | 21 | 26 | 313 | 125 | 3,431 | 3,028 |
| F-RIP | 3 | 112 × 64 × 40 | 7,168 | 28 | 24 | 337 | 125 | 4,522 | 3,993 |
| F-EIB | 1 | 104 × 72 × 16 | 7,488 | 14 | 18 | 177 | 113 | 2,010 | 1,811 |
| F-EIB | 2 | 80 × 64 × 28 | 5,120 | 15 | 15 | 163 | 92 | 2,501 | 2,208 |
| F-EIB | 3 | 120 × 40 × 44 | 4,800 | 16 | 13 | 223 | 100 | 3,679 | 3,144 |
| F-PIPE | 1 | 80 × 40 × 16 | 3,200 | 6 | 5 | 68 | 63 | 1,088 | 934 |
| F-PIPE | 2 | 64 × 32 × 24 | 2,048 | 9 | 5 | 68 | 41 | 1,318 | 1,150 |

What this shows:
- **A second floor:** it saves 30–43 % of the land and shortens walks, but costs 5–25 % more shell and concrete and adds
  tiles.
- **A third floor:** it saves little more land and costs much more shell.
- **F-HMF and F-MF stayed at one floor** in this run. The optimizer then pinned raw inputs to the ground floor; that pin is
  now opt-in (`--raw-at-grade`).
- **Ground fill:** fill under a slab is optional, because foundations float. On the approximate terrain it would cost
  300–3,900 Concrete per plant, less with more floors.
- **Conclusion:** one-floor halls aligned to the tiles until standard blocks exist; more floors only when the floors are
  repeated blocks (docs/13, principle 3).

## Few blueprints (base-1 before and after the blueprint objective)

| Run | Tiles | Distinct blueprints | Plant raw-resource units | Concrete |
|---|---|---|---|---|
| base-1-v1 (before) | 105 | 71 | 81,784 | 9,940 |
| base-1 (now) | 105 | 68 | 82,379 | 10,124 |

What this shows:
- **Why the gain is small:** machine tiles are almost all unique, so bespoke halls cut into tiles cannot share much.
  Standard blocks (P6, T4) are needed for a big reduction.
- **What does repeat:** roofs (B01 Roof 40 × 40 is placed 20 times), stair towers and outpost pads.

## Cu-1: three planner gaps found

1. **Greenfield only (open).** The planner does not read the save's buildings. Its coal outpost OP-06-Co (1,290,−242)
   sits on the normal coal node at 1,281,−248, which the save already mines. Tool project T1 (brownfield master plan)
   fixes this; until then, list used nodes in `excludeNodes`.
2. **Tier, not bought milestones (closed).** At tier 7 it planned Mk5 belts, but this save has not bought Logistics Mk.5.
   Now `save-info.mjs --unlocks` writes what the save has bought (schematics, MAM research, hard-drive alternates; no
   file path). With `"unlocks": "save"` in base.json and `--save`, or with `--unlocks <file>`, every stage plans from
   that basis: the solver, the master plan, the optimizer, the facilities, the gates and the project plan. On this save
   that means tier 7 with 52 schematics and 16 MAM research bought, belts up to Mk4, pipes and pumps Mk1, and miners
   up to Mk2. G0 and G2 now fail any belt, lift, pipe, pump or miner tier outside the basis.
3. **Belt tier by availability, not need (closed).** It planned 120 Copper Ore/min on a Mk5 belt at 15 % utilisation.
   Now every belt link, collector, pipe and miner uses the lowest unlocked tier that carries the flow × growth, capped at
   the top tier. Growth comes from base.json `"growth"` (a number, or per item with `"*"` as the default; default 2).
   Parallel top-tier belts appear only when the flow itself is above the top tier. Pumps are chosen by head above the
   extractor's 10 m. Miner clocks are extraction ÷ (miner rate × purity), and outpost power uses them. The master plan
   includes these choices in its cost and adds the climb |dz| to the belt lengths. Now 120 Copper Ore/min (240 with
   growth) rides one Mk3 belt.
   `studies/check-links.py <run>` checks all of this on a finished run, independently of the planners.

## Tiers by need: re-baselined numbers (WP1, offline only)

| Run | Objective (raw units) | Raw-resource equivalent | Power demand / supply (MW) | Links | Belt tiers on the links | Miners |
|---|---|---|---|---|---|---|
| Base-0 before | 11,322 | 9,724 | 224 / 300 | 11 belt, 1 truck | 12 × Mk1 | 7 × Mk1 |
| Base-0 now | 17,970 | 22,136 | 264 / 375 | 12 belt, 2 truck | 7 × Mk1, 6 × Mk2 | 9 × Mk1 |
| Base-1 before | 29,442 | 31,798 | 821 / 975 | 12 belt, 3 truck | 16 × Mk1, 4 × Mk3 | 6 × Mk2 |
| Base-1 now | 51,229 | 58,896 | 865 / 1,050 | 11 belt, 4 truck | 7 × Mk1, 6 × Mk2, 2 × Mk3, 3 × Mk4 | 6 × Mk2 |
| Cu-1 before | 5,825 | 5,010 | 66 / 150 | 5 belt | 2 × Mk1, 3 × Mk5 | 2 × Mk2 |
| Cu-1 now | 8,018 | 6,882 | 93 / 150 | 5 belt, 1 truck | 3 × Mk1, 2 × Mk3 | 1 × Mk2, 2 × Mk1 |
| Cu-1 on the save | 7,966 | 6,882 | 93 / 150 | 5 belt, 1 truck | 3 × Mk1, 2 × Mk3 | 1 × Mk2, 2 × Mk1 |

The base-1 library is now 67 distinct blueprints for 105 placements (68 before). All gates pass on every run, and
`check-links` reports ok on every run.

What this shows:
- **Honest belt costs raise the bill.** Before, every link was costed at a fixed belt price, and the cheapest tier in raw
  units was picked. An Mk5 belt (Alclad) is cheaper in raw units than Mk2 (Reinforced Iron Plate) or Mk3 (Steel Beam).
  Now a link pays for the tier it needs. With growth 2, any flow above 30/min needs an Mk2 belt at least.
- **Growth is the main driver.** Base-0 with growth 1 costs 9,651 raw units (raw-resource equivalent 11,174), below the
  old 11,322. Set `"growth"` per item where a block will not be repeated.
- **Trucks win some long links.** In cu-1, Copper Ore now comes by truck from OP-04 (904 m) instead of a 385 m Mk3 belt
  from OP-08. The objective is 8,018 against 8,090 with belts only (0.9 %). The game data has no build cost for
  vehicles, so they cost 1 each; this near-tie needs a vehicle cost.
- **Base-1 without `--save`:** the project plan flags Silica and Quartz Crystal as not makeable at tier 6 without MAM
  research. They are in the blueprints' materials, as before this change. The run with `--save` checks them against
  the save instead.

## Recipe graph v2: refineries, fluids and by-products in the solver (WP2, offline only)

`solve.py` now plans with every production building the unlock basis allows (Smelter to Manufacturer, Refinery,
Packager, Blender, Particle Accelerator, Converter, Quantum Encoder) and every recipe in the basis, including recipes with
several products, liquids and gases. Every item balances exactly, and every by-product needs an outlet:
reused inside the plant (the solver picks the consumer), exported through the output dock, sunk (sinkable solids only) or
stored (radioactive waste). Defaults: solids to the dock, fluids reused, Uranium and Plutonium Waste stored. A default
outlet applies only to real by-products (and what is made only from them, such as Petroleum Coke from Heavy Oil
Residue), so the solver never mines and builds just to export. An infeasible plan names the left-over item:
`solve.py ... "Alumina Solution" 120 --byproducts "Silica=reuse"` says "Silica has no outlet: 50/min left over
(by-product of Alumina Solution) ... could consume it: Aluminum Ingot (Foundry)". The plan (schema 2) adds products and
by-products per step with their destinations, the sources of every input (by-products first), pipe tiers for fluids,
the delivered products, exports, external inputs and the net raw draw (with water, oil and gas extractor counts), and
average and peak power for variable-power machines ((min+max)/2 and max, × clock^1.321928). G1 checks all of it.

P1 on the save's unlocks (`--unlocks`), and the same with `--tier 7`:

| Step | Machines | Clock | By-product | MW |
|---|---|---|---|---|
| Alumina Solution (Refinery) | 1 | 100 % | Silica 50 → Aluminum Ingot | 30.0 |
| Aluminum Scrap (Refinery) | 1 | 50 % | Water 60 → Alumina Solution | 12.0 |
| Silica (Constructor) | 3 | 88.9 % | | 10.3 |
| Aluminum Ingot (Foundry) | 2 | 100 % | | 32.0 |
| Alclad Aluminum Sheet (Assembler) | 1 | 100 % | | 15.0 |
| Aluminum Casing (Constructor) | 1 | 100 % | | 4.0 |

Raw: Bauxite 120, Water 120 (180 used, 60 recycled), Raw Quartz 60, Coal 60; external Copper Ingot 10; delivered Alclad 30
and Casing 60; 103.3 MW. This is the docs/15 hand design.

Solver matrix (tier 9, all MAM research): Plastic 60 (4 machines, 111 MW, Petroleum Coke 90/min to the dock), Rubber 60,
Plastic 60 with all alternates, Battery 20 (7 machines, 129 MW: the prototype's 7 and 130), Fused Modular Frame 1.5
(59 machines, nitrogen 37.5), Nuclear Pasta 0.25 (444 MW, peak 644), Turbofuel 30, Rocket Fuel 20, Ionized Fuel 40,
Uranium Fuel Rod 0.2, Encased Uranium Cell 10 (3 machines; the blender takes its own 4 m³/min of acid back),
Superposition Oscillator 5 (2,676 MW, peak 4,530; the encoder's Dark Matter Residue 125 feeds the crystal accelerator),
Nitric Acid 30, Packaged Fuel 40, Diamonds 30, Time Crystal 6. All 16 pass G1 with no fluid left over.

What this shows:
- **Old plans do not move.** Every base-0, base-1 and cu-1 plan re-solves the same (`plan-diff`). The three runs
  rebuilt into `runs/<name>-check` have identical master plans, all gates pass, and `check-links` is ok. Base-1 still
  has 67 distinct blueprints for 105 placements. The re-baselined WP1 numbers above stand.
- **The Encased Uranium Cell trap** (infeasible in the readers' prototype unless an input was bought) comes from the
  one-recipe-per-item rule applied to every product: the cell recipe also makes Sulfuric Acid, so it excludes the acid
  refinery. Here the rule applies to main products only.
- **Ore transmutation is opt-in** (`--transmute`). At scarcity weights the solver would turn copper into bauxite and
  iron into sulfur in Converters (battery: 10 machines and 306 MW instead of 7 and 129). The master plan mines the
  region's nodes instead.
- **Halls stay solid.** `layout.py` and `optimize.py` refuse a plan with a fluid stream or a machine without hall port
  data ("needs the block route"), and `base.py` records it as a site error. `solve.py --hall` keeps the old solid scope:
  the stored `hmf-2-solver-all.json` re-solves the same with it; without it, oil alternates now enter that plan.
- The footprints of the Particle Accelerator, Converter and Quantum Encoder are wiki estimates (marked in plan.py).

## Master plan v2 (WP3, offline only)

The master plan now plans a single block at the save: no hub (`"hub": "none"`, topology `direct`), several delivered
products per plant with an overflow port, external inputs at an input dock, the plant's own nodes, pinned nodes, water
at the site, power from the existing grid, and the nodes the save already mines left out (docs/12 §4).

P1 (`runs/p1-alu`, `--save`, `--viewer`, `--skip-production`): G0 master plan and G0 site plan pass, both outposts pass G2,
`check-p1 masterplan: ok`, `check-links: ok`.

| Site / link | What the planner chose |
|---|---|
| F-P1 (1000, 490) | Alclad 30 and Casing 60 delivered at the output dock; overflow Aluminum Ingot; Copper Ingot 10/min at the input dock (stock 300 = 0.5 h); own node BP_ResourceNode633 (normal bauxite) with a Miner Mk2 at 100 %, 120/min, 82 m belt to the intake; water 120 m³/min from 1 extractor at (1061, 445, z 95), 90 m Mk1 main, 3 m rise, no pump; footprint estimated 88 × 48 m until the block is laid out |
| OP-03-Co | the pinned impure coal node (1511, 753): Miner Mk2 at 100 %, 60/min |
| OP-04-Ra | the pinned pure quartz node (1940, -55): Miner Mk2 at 25 %, 60/min (sized for 3 blocks: 180/min) |
| L-01, L-02 | coal 662 m and quartz 1,254 m, one Mk3 belt each (60 × growth 3 = 180) |
| PL-F-P1, PL-OP-03-Co, PL-OP-04-Ra | power lines from the line end at (1036, 518) to F-P1 (46 m), and along L-01 (661 m) and L-02 (1,249 m) |
| Power | 155.7 MW (machines 103.3, bauxite miner 15, water 20, coal miner 15, quartz miner 2.4); 1.15 × = 179.1 MW of the 300 MW spare (an input: G0 warns) |

- **Grid capacity is a hard gate.** With `spareMW` 100 the master plan is still made and G0 fails with "grid: demand
  155.7 MW x 1.15 = 179.1 MW is above the grid's spare capacity 100 MW".
- **docs/15 said about 160 MW.** The difference is the Miner Mk.2 at 15 MW (game data) and the extractor at 20 MW.
- **Old plans do not move.** base-0, base-1 and cu-1 rebuilt into `runs/<name>-check` with `--blueprints --drawings` have
  the same master plans (sites, links, power, materials and gates), all gates pass, `check-links` is ok; base-1 still has
  67 blueprints for 105 placements and cu-1 19 for 20.
- **Alu-1 passes G0** with water at the site (no `water.at`: the extractor is assumed at the site, with a warning).

## Process blocks (WP4, offline only)

Plans with fluids are laid out as open-air standard blocks (`block.py`, docs/11 section 2b). Nothing here is checked in
the game: the Refinery's height, the pipe positions and the Foundry ports are estimates.

| Run | Block | Checks |
|---|---|---|
| P1 (`runs/p1-alu`, `--save`, `--viewer`) | 168 × 40 m, 5 Mk2 tiles (hand design 3), 9 process machines in stream order from the intake end beside the bauxite node: alumina refinery, scrap refinery, 3 silica constructors, 2 foundries, casing constructor, Alclad assembler, input dock (Copper Ingot), output dock (Alclad, Casing, Aluminum Ingot overflow behind a Smart Splitter); miner and extractor placed by hand; 138.3 MW | G1, G2 facility pass; `check-p1 layout: ok` (recipes, recipe paths, the water loop with fresh water joining after the recycle, the silica loop with the by-product first, docks, power, tiles) |
| Alu-1 (`runs/alu-1`) | 96 × 40 m, 3 Mk2 tiles, 45.5 MW, the ingots dispatched to the hub (P-OUT on L-07) | all gates pass, `check-links` ok |
| Plastic 60/min, tier 9 (standalone) | 88 × 40 m, 2 Mk3 tiles: 3 plastic refineries (a 3 m aisle after the second, the crude oil header rising to 3.5 m over it), 1 petroleum coke refinery fed with the heavy oil residue, one crude oil intake pipe | G1, G2 facility pass; every machine reachable on foot (6 / 6) |
| Plastic 60/min with `--byproducts "Petroleum Coke=sink"` (standalone) | 96 × 40 m: the coke goes to an AWESOME Sink at the output dock (`facility.sinks`, no buffer) | G1, G2 pass; the coke line reaches the sink (cut off, G2 fails) |
| P1 with the water 38 m below the slab (`water.at` z 60, a copy) | 2 Pump Mk1 in series on the main's climb, 0.5 m and 18.4 m above the extractor connector (each within the head below it); hand-placed with a pole each; 146.3 MW | G0 (2 pumps in the master plan, its BOM and MW) and G2 pass; a pump moved above the head before it, removed, moved off its pipe or miscounted fails G2 |
| P1 with the water 18 m below (z 80, a copy) | 1 Pump Mk1 at the foot of the climb (0.4 m above the connector) | G0, G2 pass |

- Fuel, Turbofuel, Heavy Oil Residue, Rubber, Aluminum Ingot, Alumina Solution, Sulfuric Acid, Petroleum Coke and Fuel
  with Polymer Resin to the sink or to storage (tier 9), Plastic at tier 5 and Reinforced Iron Plate at tier 3
  (standalone) also pass G1 and G2, every machine reachable; plans with a Packager, Blender or the other WP6/WP7 machines
  stop with "no port data".
- **Walk test.** For blocks it is a hard G2 check, walked again in G2: packed refineries get a 3 m aisle after every
  second one and the ground headers rise over the aisles; with the rises flattened, Plastic 120 fails (4 refineries
  closed off).
- **Hand-routed runs** keep 1 m from the runs they do not join (a G2 warning). In P1 the water main's column now runs
  on the slab edge (x 168), 1.04 m from the bauxite handoff's lift (it was 0.28 m).
- **Dispatch.** Alu-1's output dock storage gives the 60/min it dispatches on L-07 (`io.out`, `outRate` 60, 80 min of
  buffer).
- **Several extractors** (Alumina Solution 240/min, 3 extractors): the short mains join the farthest one's trunk at
  hand-placed Cross junctions instead of lying on top of each other.
- **Old plans do not move.** base-0, base-1 and cu-1 rebuilt with `--blueprints --drawings` (base-1 also `--terrain`)
  pass with the same master plans, summaries and libraries (base-1 67 / 105, cu-1 19 / 20); `check-links` ok; the PP-1
  model is identical after moving its fluid code to `fluid.py`. F-PIPE's steel ingot recipe path is now the Smelter one
  (`recipe-paths.json`), not Foundry.
- Blocks have no blueprints yet (`tile-bp.mjs` has no Refinery template): WP5 adds them (below).

## Process block outputs (WP5, offline only)

These are the blueprints, drawings, library, project plan and Plans tab of the process blocks. Nothing here is checked in
the game. The Refinery template comes from community blueprints. Its height and the pipe connector heights are estimates.

| Run | Checks |
|---|---|
| P1 (`runs/p1-alu`, `--save`, `--viewer`, `--blueprints --drawings`) | `{"pass": true}`; F-P1 G1–G4, the outposts G2–G4, G0 and the site plan pass. `check-p1` ok in all five sections (below); `check-links` ok; library 6 / 7, `bomOk`; the Plans tab shows 3 stages, the tie-in, the intake markers and the power lines, with no errors (`shot.mjs`) |
| Alu-1 (`runs/alu-1`, `--blueprints --drawings`) | `{"pass": true}`; F-ALU G1–G4 pass; library 17 / 20, `bomOk`; `check-links` ok |

- **Blueprints (`tile-bp.mjs`, G4).**
  - Process machines carry their recipe and clock. Refineries are at 1.0 or 0.5, read back from the files by `bp-dump.mjs`.
  - A machine whose belt or pipe ports are not fed fails (`machine-belt-unfed`, `machine-pipe-unfed`). A port mismatch,
    a recipe path that differs from `recipe-paths.json` and a class locked in the unlock basis all fail too.
  - The buffer classes come from the unlocks, and so do the Mk5 and Mk6 belts and lifts (not tested: the save has
    neither).
  - Hand-routed couplings count as matched.
  - The tile height is the tallest machine (Refinery 31 m, so the block tiles are 32 m).
  - The summary lists the classes in each blueprint.
  - P1 has 20 couplings, all matched: 14 belt, 2 pipe and 4 power.
- **Drawings (`cad.py`, G3).**
  - Pipe ports are marked on the machines, and ports sit on the side nearest each connection.
  - Every drawing that has pipes or hand-placed items carries the pipe schedule, ports, hand-placed and hand-routed
    tables. Its extents include the hand-placed miner and extractor and their runs.
  - The tables list pipe and rail couplings.
  - The PFD:
    - is keyed by recipe;
    - shows the by-product streams B-SILICA and B-WATER;
    - draws the water recycle under the blocks and skips it when levelling;
    - gives fluids in m³/min with the pipe tier.
  - The site plan shows the grid tie-in and the power lines, and no hub.
  - The GA notes that the blueprint builds the block mirrored north to south.
  - `cad-summary.json` lists these as `features`.
- **Project plan (`project.mjs`).**
  - **Pricing:** a block site is priced from its blueprints. The hand-placed and hand-routed parts are priced with the
    bom.mjs rules: P1's bauxite handoff, the 66 m water main, 2 poles and 4 lines.
  - **Stages,** with grid power:
    1. the power line, the pad, the local intake and the first cells;
    2. the outposts and the feeders, with the power lines along them;
    3. the remaining cells and the docks, then the fill of the input container: 300 Copper Ingot, 52 from storage and
       248 from the smelter outputs.
  - **Stage power:** each stage's supply is the spare capacity at the tie-in (300 MW, an input). The save's installed and
    running power (2,200 and 1,622 MW) is context.
  - **Hand crafts:** items the base does not make become hand-craft tasks: Portable Miners at the Equipment Workshop,
    Quartz Crystal for the signs at the Craft Bench from Raw Quartz mined by hand.
  - **Stock check:** what is still short at the end is all in machine buffers: Concrete, Reinforced Iron Plate, Iron Rod,
    Cable, Modular Frame, Rotor.
- **Plans tab (`plans.mjs`, `web/plans.js`).**
  - Ports come from the facility.
  - The links end at the tie-in and the resource nodes, and the power lines are drawn.
  - Fluid buffers are drawn by class.
  - Markers show the grid tie-in, the water intake and the node.
  - There is a power card for grid supply, and the block's parts are shown on its package card.
- **`check-p1` sections:**
  - `blueprints`: no blocking tile-bp problem; the recipe paths and clocks read back from the files; no locked class;
  - `project`: 3 or more stages; the tie-in power line in S1; the outposts before the fill; the fill task; shortages
    only of items that sit in machine buffers; power within 10 % of 160 MW.
- **Old plans do not move.**
  - base-0, base-1 and cu-1 rebuilt with `--blueprints --drawings` pass.
  - Their base summaries are identical to the WP4 runs (base-1 library 67 / 105, cu-1 19 / 20).
  - `check-links` is ok on each.
  - Their project plans now add the hand-routed parts to the outposts and power plants: miner handoffs, water mains,
    poles and lines.

## Next pilots

- **A full Plans-tab review of P1**, then the mirror fix (the bauxite handoff, docs/15).
- **A brownfield run on the save** (T1): the next stage (P2, P5) planned around the existing buildings.
- **The calibration build in the game** (docs/07, experiment 7): the first in-game check of everything above.
