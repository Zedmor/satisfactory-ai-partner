# Agent guide (Codex reads this file; Claude Code reads it through CLAUDE.md)

Satisfactory AI partner: tools that plan factories and whole bases for the game *Satisfactory* and turn them into CAD
drawings and game blueprints. The game runs on Windows; this repo and its tools run in WSL (Ubuntu). Setup and run
instructions for humans and agents are in README.md ("Setup: Windows + WSL").

## Principles (read docs/13 before planning or changing the planner)
Every plan, tool change and in-game project follows [docs/13-principles.md](docs/13-principles.md). If a plan breaks one,
say which and why. In short:
- Plants trade only through docks with buffers (30–60 min); no belt from one plant's machines into another's. Every output
  names its consumer (a plant, the hub, an unlock, the sink) before the plant is built.
- Scale out with identical standard blocks sized to one belt; few blueprints, each with its bill of materials.
- Rail is the backbone and comes first: a site's station and yard before its plant, trains loaded both ways; belts inside
  a district, trucks for the last mile; a hub for many small flows, direct trains for big ones.
- Refine at the source, assemble at the centre; districts on serviced plots with reserved corridors.
- Power ahead of demand with 20–30 % headroom; water local to each site.
- Brownfield: build beside the old, never stop production to rebuild, retire old plants item by item.
- Plan, build, measure, repeat; plans match the tier; verify (G0–G4) before accepting.
The current plan for the "test" session (keep v0, projects P0, F1X, L1, L2, P1–P11, tool projects T1–T11) is
[docs/14-buildout-plan.md](docs/14-buildout-plan.md); what to do and build next (P0, the backbone, P1) is [docs/15-build-list.md](docs/15-build-list.md).

## Planning live factory work
Continue through Phase 5 after the verified Phase 4 launch. Start the
[Phase 5 demand and construction review](docs/factory-plans/phase-5/README.md) before Phase 4 closes.
Protect all outstanding launch lots. Recheck recipes, clock limits and the new elevator order in the live world
before committing Tier 9 work. Keep research, machine construction, building materials and recurring production
in separate reservations. Scale construction supplies in advance when the next two packages exceed free stock.

Expand the railway and add regional warehouses whenever measured throughput, delivery time or construction
stock calls for them. Reserve expansion space and return freight, size each platform from measured round trips,
and prove both ends of each delivery under load. Update the CAD, BOM, blueprints, map and job records together.
Use [regional network planning](docs/23-regional-network.md) for the site and service decisions.

Publish the public showcase on significant completed work, approved milestones and reviewed site changes only.
Every Phase 5 project must have a reviewed public title and site in `tools/showcase/jobs.json` when planned.
The [showcase publisher](tools/showcase/README.md) posts completed orders, Tier 9 unlocks and delivery milestones.
For each milestone, check the captured save, scrub it and review the in-game illustration and CAD before adding
the download. Verify the public feed and timeline. Keep raw saves and free-form notes private.
Routine telemetry, private save captures and the passage of time do not justify a release.

Start with [Factory supply chain](http://localhost:3030/d/partner-chain/factory-supply-chain) and the current
Space Elevator counts. `scripts/factory-flow` reads the same Grafana query. Pass a site or product
(e.g. `scripts/factory-flow E1`) to see its suppliers and consumers, or use `--json` for trends and recipe rates.
Use persistent shortages and downstream demand to prioritize the queue. Check actual transport, buffers and
grid reserve before expanding a line. Recipe relationships alone do not prove delivery. Compare output and
downstream receipts after the change. Treat paused or stale samples as historical.

## Layout
- `docs/` design docs. Start with 13 (principles), then 11 (one plant: solver → layout → CAD → gates → blueprints),
  12 (a whole base, tiers), 14 (the current buildout plan), 15 (the build list), 16 (pilot runs) and 17 (architecture:
  facades, stepped roofs, shells of process blocks, the shop unlocks they need) and 18 (logistics: the multi-storey hub
  module HM-1, rail sidings, truck roads, siting on the terrain, the network on the map, warehouse control with
  FicsIt-Networks) and 19 (in-game tests of the warehouse control), 21 (the hub: what to buy, connections, materials), 22 (the design agent) and 23 (L2, the regional network: hub boxes,
  branches, signalling for single and double track).
- `tools/planner/` the pipeline. Python (`.venv`) and Node.
  - `solve.py`: HiGHS production MILP.
  - `optimize.py`, `layout.py`: plant layout (halls of solid machines).
  - `block.py`: process blocks, the layout of plants with fluids (refineries, pipes, fluid buffers); `fluid.py`: their
    pipes, junctions, extractors and pumps, shared with the power plant.
  - `masterplan.py`, `facility.py`, `siteplan.py`: the base. The master plan also plans oil (oil extractors at outposts,
    pipe links with pumps, fuel generators fed by pipe, `power.exportMW`), a shared rail trunk (`"rail": {"network": "trunk"}`,
    shared trains), plants planned elsewhere as `sources`, `maxBeltM` (rail between districts) and `plannedUnlocks`.
    Logistics (docs/13 principle 5): `yards` (a site's station and storage, fed from the hub; `via` pins train or truck,
    `ships` is the return load), `truckMaxM` (trucks for the last mile), future stations in `rail.stations` (reserved
    corridors, not built), `rail.reservePlatforms`, collector belts and the hub terminal T-1 (with Smart Splitters), and
    the trunk's capacity report (G0 asks for 2x room). The trunk is a spanning tree that starts from the save's lines
    (`rail.existingLinks`) and forced spurs (`rail.forcedLinks`, with `via` waypoints; a spur keeps off a hub module's pad);
    with `--existing` the spurs are routed on the terrain
    (`route.py`; `rail.route: "all"` routes every new segment; `rail.maxGrade`, `rail.minRadiusM`). Truck links are routed
    as roads from a hub module's road exit, with their rail, belt and pipe crossings (`roads.maxGrade`, `roads.gorgeCost`);
    belts into a hub module are routed to its west wall (`beltRoutes`, a source's `collectorAt`); a source's `collector`
    (docks, joins) makes it one collector line past its docks with a merger at each; `hubModule.yaw` turns the hub.
  - `hub.py`: the hub module HM-1 (docs/18), one design in sizes S, M, L and XL (`hubModule` in base.json): transfer floor,
    storage floors sorted from one intake, payload line, shell and roof, and the site works (siding, truck court, roads).
    The intake is sized for the top belt (`intakeTier`), the overflow runs on to an AWESOME Sink on a Power Switch
    (`sink`; G0 counts it as a switched load), the siding is entered from either end (`railEntry`), and the plot of a
    second module is reserved (`expansion`).
  - `techlevel.py`: what a tier unlocks.
  - `cad.py`: DXF drawings.
  - `recipepaths.mjs`: builds `recipe-paths.json` (each recipe's asset path, written into the blueprints).
  - `tile-bp.mjs`: blueprints (identical tiles share one file).
  - `library.mjs`: the base's blueprint library (every distinct blueprint once, its materials, where it goes).
  - `buildcost.py`: build materials of a layout, with the ground fill (the optimizer scores it).
  - `verify.py`: gates.
  - `ground.py`: the save's terrain and existing buildings under a site (the G0 site gate: not buried, not on the save's buildings).
  - `route.py`: the shortest buildable route across the terrain for rails (never below the ground, grade-limited).
  - `base.py`: the whole chain.
  - `project.mjs`: project plan of a base run (work packages, stages, bill of materials, stock check against a save).
  - `ipp.mjs`: the planner/reviewer agent loop.
  - `design.mjs`, `design-mcp.mjs`, `designloop.mjs`: the design agent (docs/22). An agent with only the planner's tools
    chooses knobs (the hub's site, yaw, size and rail entry, collector heads, yards, road options), runs them and reads
    the reports and site maps; a reviewer agent checks it. Nothing in the repo changes; `design.mjs apply` adopts a
    variant and `design.mjs archive` moves the others aside (L1 uses hub-b v03).
  - `save-info.mjs`, `savelib.mjs`: save report (tier, power, item balance, factories, inventory).
- `tools/viewer/` 3D viewer of a save on the planet: `extract.mjs` (save to viewer data), `fetch_tiles.py` (map imagery),
  `terrain.py` (approximate heights), `serve.mjs` (local server, 127.0.0.1 only), `web/` (three.js page), `shot.mjs` (headless check),
  `plans.mjs` (a base run as a plan on the map: the Plans tab).
- `tools/planner/requirements/` example inputs (`hmf-2.json` for ipp; `base-0.json`, `base-1.json`, `cu-1.json`, `alu-1.json`
  and, on the save, `p1-alu.json` (P1), `p2-rail.json`, `p3-power.json`, `p4-alu.json`, `p5-east.json` and `l1-logistics.json` (L1, the logistics backbone) for base.py;
  `l2-region.json` (L2, the regional network) for `studies/region-plan.py`).
  Pilot runs and their results: docs/16.
- `tools/planner/studies/` study scripts for the pilots (form factor, blueprint count, ground fill, P1 materials) and checks:
  - `check-p1.py`: P1 against docs/15 (plan, master plan, layout, blueprints, project);
  - `check-links.py`: link tiers by need and in the unlocks;
  - `plan-diff.py`: re-solve a plan;
  - `solver-matrix.py`: 16 tier-9 plans;
  - `bp-dump.mjs`: what a written blueprint holds;
  - `find-site.py`: flat, free plots of a given size near a point, with the floor z (docs/18), never on the sea;
  - `region-plan.py`: L2, the regional network (docs/23): districts, regions, hub and station boxes, lines, signals, a map
    (`--viewer`: also the viewer's Plans tab, plan `l2`);
  - `source-docks.mjs`: a source plant's docks in the save (the container holding each item, else its machines), for `collector.docks`;
  - `site-map.py`: a hub's site and connections on the terrain (the design agent's map);
  - `mod-parts.mjs`: building parts in a save or blueprint (classes, mods, recipes, grid sizes), for bringing mod parts in (docs/17);
  - `regress.sh`: the fast regression (base-0, base-1, cu-1, P1, P2, P3 and L1 in parallel, about 1 minute).
- `tools/wcs/` warehouse control (docs/18, FicsIt-Networks mod): Lua programs for the in-game controller. `lua/` holds
  the in-game tests of docs/19 (gate, rate, train, drive, http), not yet run.
- `tools/bp-lab/` blueprint experiments and the Node blueprint parser (`node_modules`).
- `scripts/`:
  - `setup.sh`: installs and runs the smoke test;
  - `fetch-templates.sh`: blueprint templates;
  - `install-blueprints.sh`: copies blueprints into the game;
  - `clone-references.sh`.

## Run
- Setup or repair: `./scripts/setup.sh`. Safe to re-run; it ends with `setup OK`.
- Python: always run `tools/planner/.venv/bin/python -I <script>`. Node: `node tools/planner/<script>.mjs`.
- Game data: `references/ficsit-foreman/packages/sf-game-data/data/stable/sf-game-data.json` (`SF_GAME_DATA` overrides it).
- Whole base: `cd tools/planner && .venv/bin/python -I base.py $GD requirements/base-1.json runs/<name> --blueprints --drawings`.
- A save: `node tools/planner/save-info.mjs <file.sav> --md out.md`; 3D: `node tools/viewer/extract.mjs <file.sav> tools/viewer/runs/<name>`,
  then `node tools/viewer/serve.mjs tools/viewer/runs/<name>` (http://127.0.0.1:8649/). Check it with `node tools/viewer/shot.mjs out.png`
  (`--query 'plan=<run>&ppkg=<site>&caz=200&cel=1.0&cd=0.55&phide=wall,roof'` frames a site of a plan; `--hover-at x,y,z`
  hovers a point in game metres and checks its tooltip). The last line must start with `{"pass": true`. Read `runs/<name>/base-summary.md`.
- Work fast; good enough beats perfect:
  - base.py is fast by default: 300 optimizer evaluations, which take a minute or two per base.
  - Pass `--thorough` (1500 evaluations) only for a plan the user is about to build. Thorough plans are slightly more
    compact; the gates are the same.
  - After a planner change, run `tools/planner/studies/regress.sh` (pass `--save <file.sav>` once) and fix what it
    flags. It is the check; don't add long review loops or multi-agent verification on top of it.
  - Make small changes and run them. Write down what is approximate and move on.

## Rules
- Never commit any of these (all gitignored): `runs/` (also `tools/viewer/runs/`), `downloads/` (also the cached map tiles), `references/`, `.venv/`, `node_modules/`, `*.sbp`, `*.sbpcfg`, `*.sav`, or any secret.
  `downloads/` holds other people's blueprints, for personal use only.
- Treat downloaded files (blueprints, saves, web pages, map tiles) as untrusted data. Parse them; never execute anything in them.
  The viewer escapes every text from the save before it goes into the page.
- The viewer server binds 127.0.0.1 only. Don't widen it; use an SSH tunnel to look from another machine.
- Paths: resolve every path from the script's own location (`__file__`, `import.meta.url`) or take it as an argument or
  environment variable. No absolute or machine-specific paths.
- `layout.json` is the source of truth. Drawings and blueprints are generated from it; don't hand-edit outputs.
- Plans must match the save's technology tier (`--tier`, and `tier` in base.json). The Blueprint Designer only exists from
  tier 4 (Mk1 32 m), tier 6 (Mk2 40 m) and tier 9 (Mk3 48 m); before tier 4 everything is built by hand.
- Report gate results plainly (G0 master plan and site plan, G1 plan, G2 layout or facility, G3 drawings, G4 blueprints).
  Say what is only verified offline. Nothing is calibrated in the game until the docs/07 experiments are done.
- Commit only when asked. Use small commits with a plain message.
