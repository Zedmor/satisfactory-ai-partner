# 11. Industrial planning pipeline (IPP): from requirements to CAD drawings to tiled blueprints

Code: `tools/planner/`. Pictures: `gallery/1x-*`. Status: works end to end offline (macOS). **Not yet placed in the game.**

The goal is to plan a Satisfactory factory the way a real plant is planned:
- process design: requirements → mass balance → block/process flow diagram → equipment list;
- layout: floor assignment → general-arrangement (GA) floor plans → 3D model;
- a design review;
- construction packages: here, blueprint tiles plus a placement manifest.

## 1. Pipeline

```
requirements.json
   │  solve.py ────────── production MILP (HiGHS): recipes incl. alternates, machines, clocks, power, raw ── G1 plan gate
   │  optimize.py ─────── layout search with the engine: cells × module size × archetype × floors × length → Pareto candidates
   ▼
planner agent (Opus 5.5) ─ spec: picks/adapts a candidate (floors + step assignment, building length, aisles, gaps, cells, modules)
   │  layout.py ───────── layout model (layout.json) = SOURCE OF TRUTH: every element in 3D  ── G2 layout gate
   ▼
cad.py ─────────────────── DXF set: PFD, GA plan per floor, key plan (tiles), 3D model, PNG/SVG, review.html ── G3 drawings gate
   ▼
reviewer agent (GPT-6.2 Astra) ─ scores + issues + changes in spec terms ──┐
   ▲                                                                        │
   └──────────────── next round: planner revises the spec ◀────────────────┘
   ▼ (best passing round)
tile-bp.mjs ────────────── one .sbp per tile (fits the Blueprint Designer) + manifest + an assembled whole-building .sbp ── G4 blueprint gate
   ▼
in game: calib.py build first → place tiles in order → stitch couplings → save → asbuilt.mjs (ports measured, model diff) ── G5 as-built gate
```

**Model-first, drawings-generated.** The DXFs are views of the model, not the source. The model keeps what a drawing loses: heights, connections, recipes, clocks, port mapping. Both the drawings and the blueprints are generated from it, so they can't disagree. Professional plant-design tools work the same way (AutoCAD Plant 3D, AVEVA E3D, SmartPlant): a model database, with orthographic drawings and isometrics extracted from it. If you edit a DXF by hand in LibreCAD (e.g. move machine blocks), the positions of `M-EQPM` block inserts can be read back as model overrides. That's planned, not built.

**Verification at every step.** Code checks are the hard gates. The LLM reviewer judges what code can't: layout quality, flow logic, clarity.

| Gate | Checks (hard unless noted) |
|---|---|
| G1 plan | mass balance (production = consumption ±0.5 %); clocks ≤ 100 %; machine counts; raw demand |
| G2 layout | every step on exactly one floor; **no backflow**; belt and lift tiers ≥ stream rate; Mk5/6 templates (soft); **3D collision test** of machines, lifts, risers, splitters, mergers, belts and poles; **walk test**; headroom ≥ 2.5 m; floor heights in whole 4 m stair flights; **every tile fits the designer cube**; row bands inside tiles; **one-way buses** (every splitter has a source upstream, every merger a destination downstream); **pole limits** (Mk1 ≤ 4 connections); **every machine powered** from L1 through the floor-to-floor links; header pitch ≥ 3 m; power matches the plan; coupling count (info) |
| G3 drawings | ezdxf audit clean; files written |
| G4 blueprint | write and re-parse; class counts = model; positions inside the tile cube; every connection resolves both ways; recipe references; unique names; **no blocking build problem** (dangling or unfed belts, unmatched couplings, poles over the limit, floors without power, missing splitters); every coupling matched; calibration items (soft) |
| G5 as-built | every model machine found in the save; position error ≤ 0.5 m; ≥ 95 % of ports connected; port offsets measured (calibration) |

The collision test was checked by injecting faults (overlapping machines, a pole inside a machine, a foreign belt over a lane): it caught all three.

**Lesson from the first blueprint run.** The first G4 only checked the files: round trip, counts, references. It passed a design with an unconnected screw belt, a Mk1 pole with 5 connections, and floors 2–4 unpowered. The blueprint writer reported all of these, but nothing failed on them. The fixes:
- Both gates now check flow and power on the model itself (G2) and on the built files (G4). The old layout fails both; the fixed layouts pass.
- Engine fixes in `layout.py`:
  - one-way buses: the engine chooses the row order per floor;
  - a branch splitter and an offset riser where a floor uses a stream and passes it up;
  - one continuous lift on pass-through floors;
  - header distribution poles, and floor-to-floor power couplings;
  - a 3 m header pitch;
  - the foundry output port moved to (−2, 5).
- The optimizer has a sixth objective, empty tiles. The planner's first spec left 9 of 27 floor tiles empty; the top candidates now leave 0–4.

## 2. Design basis (summary; full text in `tools/planner/design-basis.md`)

- **Bottom-up flow.** Raw intake and hot works at grade. Every intermediate moves up. The product drops to L1 for dispatch.
- **Clear-span hall** on an 8 m grid with the same footprint on every floor. From west to east: entrance/control core → **distribution header** (one north–south column per stream, risers in a rack along the south wall) → machine rows → east walkway.
- **Rows** of machines with inputs facing south. **Manifolds are overhead.** Input lanes are stepped (+4/+6/+8/+10 m, each 2 m further out), so connectors drop to the ports over the lower lanes. Output lanes run north at +4 m and above.
- **Floor height** = max(machine + 3 m, bus + 3 m), rounded up to 4 m. **Exterior stair tower** of 4 m catwalk-stair flights and landings, with a door into every floor and roof access.

### Walkable in the game
Only machines, the drop and rise lifts at the ports, risers, poles and walls stand on the floor. All belts, splitters and mergers are overhead with at least 3 m headroom. The walk test is a 0.5 m grid with a 0.4 m player radius, starting from the stair door. A machine counts as reachable if a walkable cell lies within 2.5 m of it. The baseline HMF plant scores 60/60 machines reachable and about 98 % of the free floor connected. Stairs are catwalk flights (4 m rise per 4 m) with landings and railings. Every floor-to-floor height is a whole number of flights, so every floor gets a landing and a door.

## 2b. Process blocks: plants with fluids (`block.py`)

Halls (`layout.py`, `optimize.py`) take solid, one-product steps between machines with measured ports. A plan with a
fluid stream, a multi-product step or a machine outside `layout.PORTS` (Refinery) goes to the block route instead: an
open-air, one-floor standard block (principle 3: blocks are copied, not enlarged). base.py picks it when the factory's
`"layout"` is `"block"`, or `"auto"` with such a plan (`layout.block_route_reason`).

- **Machines.** One cell per plan step, its machines in a row at the measured pitch (Refinery 10 m, from
  `buildings.json`; hall machines from `layout.PORTS` with 2 m between them). Machines packed with no aisle at their
  pitch (refineries) get a 3 m aisle after every second one, so every machine has an aisle or the cell's end beside it.
  Every machine is turned so its inputs face south and its outputs north (Refinery yaw 180). No machine straddles a
  designer tile cut.
- **Order.** Cells run from the intake end (beside the block's own nodes, else west) to the docks. For up to 8 steps the
  order with the shortest streams wins (the x-span of every item line; pipes count 1.5 x); ties go to the plan level.
- **Lines.** One line per item. Its sources join in the gap just upstream of its first consumer: a by-product first (it
  starts the line), then the make-up from producers, then the intake, then external inputs. One overhead lane (belts,
  z 5 + 1.5 t) or one ground header (pipes, z 1.75, Cross junctions 3 m out of the ports) then runs past every consumer.
  Collectors on the north side bring outputs to a channel in the gap. Tracks are packed by interval; a run that crosses
  a lower track passes over it (belts) or rises 1.75 m (pipes, still within the 10 m source head). A ground header that
  spans an aisle rises to 3.5 m over it (risers in front of the machines, 1.1 m from every port), so the aisle opens to
  the floor south of the bands (`facility.block.aisles`, `gates`). A line that feeds
  machines and a dock has a Smart Splitter (overflow) ahead of its manifold, so the machines are fed first. A valve
  limits a water make-up that could give more than the net need.
- **Docks.** Input dock: a storage container per solid external input (with its fill note), a Fluid Buffer per fluid
  one. Output dock: storage per delivered or exported item (at least 60 min), the overflow storage, an AWESOME Sink for
  `sink` by-products (an outlet in `facility.sinks`, not storage: no buffer), storage for `store`. Intake ports for
  every master-plan link, dispatch ports for links out; a dock storage that feeds a dispatch gives that rate through its
  output (`io.out`, `outRate`) and its buffer counts the larger of in and out.
- **Hand-placed.** Miners on the block's own nodes (turned toward the slab, with a hand-routed handoff to the intake
  port) and water extractors at `factory.water.at` (fluid.py: a hand-routed main whose column beside the slab keeps 1 m
  from the handoffs; several extractors stand in a row and their short mains join the farthest one's, the trunk, at
  hand-placed Cross junctions). A block with own nodes is anchored by them: the intake end sits beside the node and the
  block extends toward the site point (`meta.facility.origin.anchored`, kept by siteplan.py).
- **Pumps.** When the rise from the extractor connector to the water network's top is over the 10 m source head,
  `fluid.pump_chain` plans pumps in series on the main's climb: the fewest of one tier (the cheaper on a tie), each
  within the head below it with 1 m to spare (the source's 10 m, then the previous pump's 20 m Mk1 or 50 m Mk2), the
  last reaching the top with 1 m to spare, each as low as that allows (one pump stands at the foot of the climb when it
  carries the rest from there). They are hand-placed on the main (their height above the extractor and world z in the
  note), with a hand-placed pole each, and count in power. The master plan plans the same chain (`water.pumps`,
  `pumpsAtM`, the BOM and the site's MW); power plants put theirs on the shared feed's climb (the mains then merge at the
  foot). Head lifts are estimates (docs/12 section 5).
- **Power.** A head pole for the grid tie-in at the end nearer it (`P-IN-POWER`), Mk1 poles on the north strip (two
  machines each), an auxiliary pole for the lines strung on to the outposts and the hand-placed poles.
- **Gates.** G1 plan, and G2 facility = facility.check plus the block checks: every recipe port connected; pipe tiers in
  the basis and within capacity; the head check (`fluid.head_check`: every pump on its pipe and within the head below
  it, every network's top within the last head; the water record's pump count equals the pumps on the mains); Cross
  junctions at most 4 pipes; every pipe network balances (sources = consumers); every by-product loop closed and every
  output (delivered, docked, stored or sunk) reaches its unit at the output dock (an AWESOME Sink for `sink`); machine
  counts, recipes and clocks equal the plan; power = plan + miners + extractors + pumps within 5 %; no pipe crossing and
  1 m clearance between pipes and other runs; hand-routed runs 1 m from every run they do not join (a warning: the player
  routes around); the 3D collision test with pipes and junctions (a drop into its own machine's connector is exempt:
  refinery connectors sit 1 m inside the box); the walk test (a hard check for blocks) counts ground belts, pipes and
  junctions below 2.5 m.
- **Recipe paths.** `recipepaths.mjs` writes `recipe-paths.json` (recipe class → asset path) from the save, the
  downloaded templates and the references table (parsed only; every value must match the asset-path pattern). Layouts
  look recipes up there; an unknown recipe falls back to the machine's folder with a warning.

P1 (`requirements/p1-alu.json`, docs/15 block 1): 168 × 40 m, 5 Mk2 tiles (the hand design: 3), 9 process machines,
138.3 MW, G1 and G2 pass offline (`studies/check-p1.py <run>`, section layout). Not checked in the game; the Refinery's
height and every pipe position are estimates (`buildings.json` calibrated flags), and blueprints of blocks need a
Refinery template (WP5).

## 3. Composite blueprints (Blueprint Designer limits)

The designer caps a blueprint at Mk1 32 m, Mk2 40 m or Mk3 48 m. A plant is therefore a **composite** of tile blueprints:
- Each floor is cut on the designer grid (`--designer mk1|mk2|mk3`); floors of 16 m or less fit vertically. The layout is **tile-aware**:
  - no machine, lift, riser column, pole or row band straddles a cut (the engine shifts them);
  - belts that cross a cut are split with a 2 m gap, recorded as a **coupling** (C-nnn, drawn on the GA plans);
  - risers split at the slab: the upper part starts at a lift floor hole.
- Plus stair-tower tiles (8 × 12 m per floor) and roof tiles.
- `manifest.json` gives the placement order (floor → row A..→ column 1..), each tile's offset from the building origin, and its couplings. The key-plan drawing shows the same.
- Cost of tiling (HMF-2 baseline): Mk3 gives 50 tiles and 92 belt couplings; Mk1 gives 85 tiles and 126 belt couplings. Stitching by hand is tedious, so the **builder mod** (FactorySpawner fork, see [04](04-blueprints-and-hot-reload.md)) should auto-stitch couplings from the manifest. It can already spawn belts between connectors.
- An assembled whole-building `.sbp` is also written, to test whether the game accepts oversized generated blueprints (community blueprints declare bigger sizes, but that's unverified).

## 4. CAD toolchain (open source)

| Use | Tool | Licence |
|---|---|---|
| Write DXF (2D plans, 3D meshes), audit, render to SVG/PNG/PDF | **ezdxf** (Python) | MIT |
| View and edit DXF on Windows, macOS and Linux | **LibreCAD**, **QCAD Community** | GPL |
| 2D + 3D, IFC/BIM (future) | **FreeCAD** (BIM workbench), IfcOpenShell | LGPL |
| Browser viewer (pan, zoom, layers) | `dxf-viewer` (three.js) | MIT |
| 3D model (`model.obj`) | Blender, any OBJ viewer | GPL |

Layers follow AIA/NCS naming (S-GRID, A-WALL, A-GLAZ, A-DOOR, A-COLS, A-FLOR-STRS, A-AREA-ZONE, A-WALK, M-EQPM, M-CONV-OVHD, M-CONV-NODE, M-CONV-LIFT, M-CONV-RISR, E-POWR, A-ANNO-*, X-TILE, X-CPLG). Machines are blocks with attributes (TAG, ITEM, RECIPE, CLOCK, POWER). Overhead belts are dashed, following the drafting convention. Each round writes a static `review.html` (no server) to review the design as it evolves.

## 5. Solvers, modules and the game loop

### Solvers (open source)
- **Production: `solve.py`**, a mixed-integer program solved with **HiGHS** (MIT, through `scipy.optimize.milp`).
  - Variables: machines per recipe (continuous and integer), recipe-used binaries, raw draws.
  - Constraints: item balance, and one recipe per item (as players build). Raw draws are capped by `--limits` (from the save's nodes later).
  - Stage 1 minimises scarcity-weighted raw (by world extraction maxima) plus small power and machine terms. Stage 2 holds that within 1 % and minimises the built machines.
  - Alternates: `none`, `all`, or a list of unlocked recipes (from the save).
  - Cross-check: with standard recipes it reproduces the old MRP planner exactly (60 machines, 437.4 MW).
  - **With all alternates, HMF 2/min needs 23 machines and 214 MW** (iron ore 480 → 61/min; weighted raw cost −64 %).
- **Layout: `optimize.py`** uses the layout engine (5 ms per spec) as the evaluator, with random restarts plus hill-climbing and a Pareto archive.
  - Objectives (since 2026-12-10): build materials in raw-resource units (`buildcost.py`: shell, machines, belts, lifts and the ground fill under the slab on the site's slope), new blueprints (distinct tile designs not already planned in the base), hand-made belt joins, machines, footprint, floor imbalance, empty tiles. Each is ranked relative to the best candidate: 10 % more materials weighs the same as 10 % more new blueprints. Before that the first objective was building volume, which made every plant one floor by default. The finalists also get the walk test.
  - Raw and bought inputs may go to any floor (risers lift them); `--raw-at-grade` pins those steps to L1, as before.
  - It searches cells × module size × archetype × floor assignment (no backflow) × length × aisle × gap. About 5,000 specs take about 35 s.
  - The best plain 3-floor spec needs 64–84 couplings, where the hand spec needed 92.
  - The planner agent receives the candidates and chooses or adapts one. Its role becomes intent and trade-offs, not search.

### Module-first: what works and what doesn't
- **Standard row modules** (`--module-size n`, spec `moduleSize`): steps are rounded up to whole n-machine modules (underclocked to match), one module per row. Identical modules are calibrated once in the game and reused. HMF 2/min with 4-machine modules uses **5 distinct modules for 20 rows** (12 distinct of 16 without), at 77 machines instead of 60 and 408 MW instead of 437 (lower clocks use less power).
- **Cells** (spec `cells` = k): k identical sub-factories, each making rate/k. You design, calibrate and stitch one cell, then place it k times. It costs volume and some rounding.
- **Modular archetype** (a local header per tile column, standard trunk slots per tile row, rows confined to tiles): it achieves its goal of **0 lane couplings**, but its trunk lines cross every cut. On HMF it needs **122–159 couplings against 64–92 for the hall**, plus more volume. The honest conclusion: with one material source (the riser rack), module-first only reduces couplings when modules are placed next to their suppliers (a facility-layout/QAP problem, the next solver step). It stays an option, and the optimizer chooses on the metrics. With the stricter gates, the hand-made modular HMF spec now **fails G2**:
- bands plus the 25 m trunk strip are deeper than a 48 m tile;
- the screws bus is interleaved;
- local buses cross on L4.

The optimizer only proposes specs that pass. The modular archetype needs rework (a shallower trunk strip, and its own one-way row order) before it's competitive.
- Couplings may cost nothing at all if aligned belt ends auto-connect when a blueprint is placed (E7), or with the builder mod.

### Closing the loop in the game (G5)
- `calib.py` writes a **calibration build** first. It's 2 floors and 15 Mk2 tiles: smelter → constructor (internal stream), foundry (2 inputs), assembler (plates rise through a floor hole), manufacturer (4 inputs), product drops, intake, stairs, wall kinds.
- `asbuilt.mjs <save.sav|x.sbp> report.json [--layout layout.json --tile id]`:
  - **measures** where lifts attach to every machine port, in the machine frame. The medians are the PORTS table. On community blueprints it reproduces today's table exactly.
  - **diffs** the model against the as-built: alignment over 4 yaws × translation, missing machines, position error, recipe check, port connection rate.
  - Feeds gate G5 (`verify.py --asbuilt`).
- Reading `.sav` uses the parser's save API but hasn't been tested on a real save. The `.sbp` path is tested.

## 6. Results

**HMF 2/min, standard recipes, Mk3 designer (`runs/ipp-2`, planner Opus, reviewer Astra, 3 rounds):**

| Round | Design | Cell size (m) | Tiles per cell | Couplings per cell | Gates | Reviewer overall |
|---|---|---|---|---|---|---|
| 1 | 2 cells, 4-floor hall | 96 × 96 × 56 | 25 | 47 | G1–G4 pass | 6.9 |
| 2 | rev B | 96 × 104 × 60 | 35 | 49 | pass | 7.1 |
| 3 | rev C | 96 × 96 × 60 | 25 | 50 | pass | 7.1 |

- Each cell has 33 machines and makes 1 HMF/min, for a total of 414.8 MW of process power.
- The reviewer's main penalty is space: each cell has to be stitched across 25 tiles.
- Its remaining drawing fixes are a stream-tier label on the PFD and a two-cell site plan.
- G4 passes, with calibration warnings only.

**Construction cost (`bom.mjs`, one round-3 cell):**
- Process: 1,752 Iron Plate, 594 Cable, 467 Reinforced Iron Plate, 211 Steel Beam, 157 Iron Rod, 142 Wire, 50 Plastic, 44 Rotor, 40 Modular Frame, 10 Motor.
- Shell: 6,124 Concrete, 672 Silica.
- Checked against the game's own cost for a community blueprint: Iron Plate comes out 11 % low, and every other item matches exactly. Pipe costs are not calibrated yet.

**Capacity mode (`capacity.py`: the most product from given nodes within a tile budget):**
- At tier 6, with iron 480, coal 240 and limestone 480 per minute and 40 Mk2 tiles, the answer is 1.75 HMF/min.
- That plant has 2 floors and measures 120 × 160 × 32 m.

**Technology level and whole bases:** `--tier`, `--mam` and `--buy` restrict the solver, optimizer and layout to what the save has unlocked. Power plants, the central storage hub, outposts and transport are in [12](12-base-planning.md), which also has the per-tier build guide.

## 7. Limitations and next experiments

- **Not tested in the game.** The footprints come from wiki values. Port drop positions were measured from community blueprints, but the foundry output and manufacturer Input1/3 are estimated. Belt spline tangents, wall pivots and catwalk pivots need in-game calibration. The tile-bp summary carries the calibration checklist.
- Experiments to add to [07](07-roadmap.md):
  - E7: do aligned belt ends auto-connect when a tile blueprint is placed next to another? (decides the coupling gap: 0 m vs 2 m)
  - E8: calibrate ports and splines by placing one generated row tile and correcting the offsets;
  - E9: does an oversized generated blueprint place?
  - E10: placing floor tiles at height (nudge or snap onto the walls below).
- Alternates are supported by the solver (`--alternates`); pipes, trucks and trains are in the base planner ([12](12-base-planning.md)). Fluids inside production plants go to process blocks (section 2b, `block.py`); Blender, Packager, Particle Accelerator, Converter and Quantum Encoder have no port data yet, and the block route has no blueprints yet (no Refinery template). Packed machines get aisles and ground pipes rise over them, so every machine of a block is reachable on foot (a hard G2 check).

## 8. Run it

```bash
cd tools/planner
python3 -m venv --system-site-packages .venv && .venv/bin/pip install ezdxf scipy highspy
node ipp.mjs --req requirements/hmf-2.json --gen claude --judge codex --rounds 3 --designer mk3
# or step by step:
.venv/bin/python -I solve.py <sf-game-data.json> "Heavy Modular Frame" 2 plan.json --alternates all
.venv/bin/python -I optimize.py --solve <sf-game-data.json> "Heavy Modular Frame" 2 candidates.json --cells 1,2 --modules 0,4
.venv/bin/python -I calib.py <sf-game-data.json> runs/calib --designer mk2      # build this in the game first
node asbuilt.mjs <your.sav> asbuilt.json --layout runs/calib/calib-layout.json
.venv/bin/python -I layout.py plan.json spec.json layout.json --designer mk3
.venv/bin/python -I cad.py layout.json cad/
.venv/bin/python -I verify.py plan.json layout.json cad/gates.json --cad cad/cad-summary.json
node tile-bp.mjs layout.json blueprints/
# a plan with fluids (a process block), standalone:
.venv/bin/python -I block.py <sf-game-data.json> --plan plan.json block/ --tier 9 --mam all
.venv/bin/python -I verify.py --facility <sf-game-data.json> block/layout.json block/gates.json --plan plan.json
node recipepaths.mjs --save <your.sav>      # refresh recipe-paths.json from the save
```
