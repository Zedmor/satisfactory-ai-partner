# Phase 5 engineering brief

**Phase 5 is active.** The December 13 launch and all four orders below were confirmed in game. The [launch record](../../phase-4-execution.md) links both saves.

**First move** — reserve 100 Fused Modular Frames at N2, 250 Radio Control Units at R1 and 500 Cooling Systems at N3 for Matter Conversion. Keep each in its dedicated outbound store until payment. Run `scripts/factory-runway` to check the current order and unpaid costs. Read the Tier 9 payment grid before spending the lot.

At 21:09 Pacific on December 13 the docks held 153 frames, 262 radio units and 290 cooling systems. N3 needed 210 more, about 70 productive minutes at 3/min. Both nitrogen blenders ran together after increasing N2 from 10% to 52%. The 21:04 save confirms separate feeds. Outlet 40 serves N2 at 19.5 m³/min and outlet 42 serves N3 at its full 75 m³/min. The [process drawing](http://localhost:8650/field/matter/Tier9-nitrogen.png) and [DXF](http://localhost:8650/field/matter/Tier9-nitrogen.dxf) show actual receipts alongside recipe demand.

To repeat the check from `tools/pilot`, use a new trace path and an unmodified save captured in the last five minutes. Collect with the pilot environment and render with the planner environment.

```sh
.venv/bin/python phase5_nitrogen.py "$SAVE" "$WORK/nitrogen.jsonl" --collect 53
../planner/.venv/bin/python phase5_nitrogen.py "$WORK/nitrogen.handover.json" "$WORK/nitrogen.jsonl"
```

[Demand and capacity by item](capacity.csv) · [Research and construction lots](procurement.csv) · [Regional rail and warehouse criteria](../../23-regional-network.md) · [Phase 4 handover](../../phase-4-execution.md)

The [Tier 9 queue entry](http://localhost:8650/#queue/p5-handover) compares stock in the three dedicated dispatch bins with the remaining cost from the live schematic. Stock on belts, inside machines or in the Pioneer’s inventory is excluded. This is a read-only check. The operator still verifies the freight and releases the lot. Two lots of 200 Aluminum Casings reached R1 and the first two new Radio Control Units reached dispatch by 20:55 Pacific.

The live build lists the iron recipe for Ficsite Ingots under Matter Conversion. Its background schematic lists the aluminum and caterium routes. Verify that the individual recipes unlock after payment. At 4.04 ingots/min the aluminum option consumes 8.08 Reanimated SAM and 16.16 Aluminum Ingots per minute. Switching to iron takes 16.16 Reanimated SAM and 96.96 Iron Ingots per minute. That adds 32.32 raw SAM/min to the 90.1 provisioned rate, exceeding the proposed single 120/min intake. Recheck extraction before accepting an iron fallback.

## Work back from launch

The proposed design point is **2,000 productive minutes** (33 h 20 min). Survey, construction, unlock lead time and outages extend elapsed time. Use the 1,000-minute case for expansion space. All values below use standard recipes.

| Delivery | Phase 5 order | Deliver/min | Reserve for downstream production |
|---|---:|---:|---|
| Nuclear Pasta | 1,000 | 0.500 | Another 100 pasta for 1,000 Singularity Cells |
| Biochemical Sculptor | 1,000 | 0.500 | 250 new Assembly Director Systems |
| AI Expansion Server | 256 | 0.128 | 256 new Magnetic Field Generators |
| Ballistic Warp Drive | 200 | 0.100 | 200 new Thermal Propulsion Rockets |

Keep E1 and T2 available. Phase 4 submissions are spent. Split pasta between a 100-unit cell reserve and the elevator. At 0.25/min C8 alone needs 4,400 productive minutes for 1,100 pasta. The powder bill is 220,000 units from 1,320,000 copper ingots.

| Model | Machines from scratch | Process MW, average | Process MW, coincident peak |
|---|---:|---:|---:|
| 4,000 min | 102 | 1,118 | 1,472 |
| 2,000 min | 151 | 2,413 | 3,182 |
| 1,000 min | 251 | 5,381 | 7,167 |
| 2,000 min with selected unlocks and equipment | 186 | 2,954 | 3,739 |

These are equivalent complete lines. Many machines are already in place. Subtract verified reuse once, then add unrelated loads, extraction, pumps, rail, support equipment and 20–30% reserve. Measure the low generation case and coincident peaks on each connected grid. Do not add the entire model to today's demand. A battery can carry a short peak. A sustained deficit needs generation. Provide separately switched feeders before enabling the additional accelerators.

## Work packages and acceptance tests

1. **Construction stock and transport.** Check the next two kits against free stock. HM-1 held 96 Wire against 928 in the candidate equipment bill. Inspect W1 output, route uncommitted overflow and verify 832 more arrivals before buying extra wire capacity. Retain the 500-unit operating target as well if existing users need it. One yard needs 400 Wire, 10 Motors, 30 Encased Industrial Beams, 100 Plastic, 150 Concrete and 80 each of Steel Pipe and Steel Beam. Budget two ends and reuse existing platforms where possible. Reserve 7,000 more Wire and 4,200 Steel Pipe for 1,400 SAM Fluctuators. These recipe inputs are already in the loaded rate model.
2. **Survey SAM and copper.** Require 90.1 SAM/min during provisioning. Prove 120/min and reserve an additional intake for the faster scenario. Convert at source and return fluctuators or Reanimated SAM, with construction loads on the inbound train. Two constructors provide 60 Reanimated SAM/min at full clock. One 120/min feed only supports 30/min. At the modeled 0.7 fluctuators/min, leave 18.325 Reanimated SAM/min for other consumers. For copper reserve upgrades at both existing copper mines, 16 smelters and two powder constructors beside the existing 240/min smelting line. Confirm purity, belt limits, conflicts and available nodes before assigning a plot. Split 660 ingots/min across multiple belts. Prove 110 powder/min at the receiving docks. Preserve W1 and C5 for wires and sheets.
3. **P1 second line and quartz.** The delivery-only case needs 105.8 Aluminum Ingots/min. With the selected purchases it reaches 155.8 against 120 installed. Survey an adjacent repeatable 120/min module with independent water start, recycled water priority, 180 scrap/min and 120 ingots/min. Prove a second bauxite feed and dispatch path before stamping. Add casing capacity above 75.84/min. Allow 129.83/min external silica production plus the recycled alumina by-product. Target at least 28 Quartz Crystals/min and 1.54 Crystal Oscillators/min. Check P1 access and radiation before entering the district.
4. **Electronics and nitrogen.** Target 2.324 Radio Control Units/min against 2 installed. Restart and verify the supercomputer and connector feeds. Verify 4.851 Computers/min across competing orders. N2 at 0.78 frames/min and N3 at 3 cooling systems/min use 94.5 m³/min of nitrogen across two feeds. Over 321 game seconds the dispatch bins gained four frames and 16 cooling systems. Check sustained casing and heavy frame supply with competing lines active before counting this capacity for the full campaign. Stabilize C7 at 0.55 cubes/min and prove both accelerator inlets stay supplied.
5. **Tier 9 starter sequence.** Unlock Matter Conversion first. Produce fluctuators before buying the first converter. Run a dedicated diamond accelerator and make Time Crystals and Ficsite Trigons. Confirm the aluminum Ficsite recipe is available. Quantum Encoding takes 50 crystals, 100 trigons, 200 Turbo Motors and 400 Supercomputers. Commission the dark matter loop with an independent residue source for startup, reserve return capacity for encoder by-products and throttle fresh residue first. Spatial Energy Regulation needs 100 Superposition Oscillators, 250 Turbo Motors, 500 Radio Control Units and 1,000 SAM Fluctuators. Keep Mk.2 stamps until the optional Mk.3 unlock has its own budget.
6. **Final assembly.** Reserve a second pasta accelerator, two more for diamonds and dark matter crystals, four converters, three encoders, one sculptor blender and two manufacturers for cells and drives. Run both pasta lines near 55% if power and freight tests pass. Check at least three complete cycles and three loaded freight returns. Confirm both stock change and elevator acceptance before retiring any supply. Record a paid save and a separate launch receipt.

At the loaded design point, the solver routes heavy oil residue into 322.64 coke/min. Existing fuel and generation take priority. Reconcile actual oil routes and assign remaining coke to power or Hamburg overflow before ordering refinery capacity. Likewise distinguish local water supply from the total in the table. The modeled 169.53 m³/min is net fresh water after recycling.

## Field survey shortlist

[Terrain and mine survey](http://localhost:8650/field/phase5/Eastern-survey.png) · [Layered DXF](http://localhost:8650/field/phase5/Eastern-survey.dxf)

Generate the sheet from the viewer's private `world.json` using `tools/planner/.venv/bin/python tools/pilot/phase5_survey.py PATH_TO_WORLD_JSON`. Use the local terrain cache from the pilot. The drawing checks saved node purity, occupation and estimated surface levels. It shows the existing railway and plant positions. The second panel identifies the three mine sites for field checks.

The running game reported 608 resource records at 20:10 Pacific. Coordinates below are world metres. An unoccupied node still needs a walkover, elevation check, radiation survey and a protected route. Keep the Pioneer out of the P1 hazard zone until protected.

| Survey | X, Y, Z | Decision |
|---|---|---|
| SAM, pure | 1629, 654, 98 | Hold for underground reconnaissance. The terrain raster reads +202 m, about 104 m above the node. A surface approach is unproven. |
| SAM, impure | 1191, 713, 187 | First survey. About 187 m from P1 in plan. Terrain +186.5 m agrees with the node. A Mk.3 at 100% supplies 120/min with no shards. |
| Bauxite 634, pure | 1169, 515, 174 | Unoccupied, 63 m from the P1 reference in plan. Keep 633 in production. Check the height change, lifts, water and safe access first. |
| Copper 179, pure | 2255, 558, −13 | Unoccupied, 905 m in plan from C8. Reserve for the 1,000-minute case. Process at source to avoid shipping ore. |
| Copper 515, pure | 1499, 47, 155 | In service with a Mk.1. Upgrade to Mk.3 after buffering C5. Protect the 120/min sheet line. |
| Copper 513 and 514, pure | 1526, 52, 152 and 1577, 149, 154 | Keep 513 dedicated to W1. Buffer C6 before upgrading 514 from Mk.2 to Mk.3. |
| Raw Quartz, pure | 1940, −55, 103 | Already mined at Mk.2. Test downstream crystal and silica throughput before opening a second source. |

The Tier 8 save includes Leading-Edge Production and Logistics Mk.5. At 514, replace the first ore belt with Mk.5 and split 480/min into two 240/min smelting banks. At 515, start at 62.5% for 300/min, using a Mk.5 stub and prioritizing 120/min into the existing C5 trunk. Confirm the splitter actually limits diversion under full load. Route 180/min to a new six-smelter bank. The 40 + 40 + 30 powder split uses eight existing smelters, 14 new ones, two reserved positions and three constructors. Split the ingots before the constructors. Keep W1 intact and retain its temporary supplement until the new line proves itself.

Reserve three Mk.3 miners at gross cost before any dismantling credits. Allow 135 MW nameplate outside the process model, then deduct replaced loads in the field check. The three machines require nine Portable Miners, 150 Steel Pipe, 15 Supercomputers, 30 Fused Modular Frames and nine Turbo Motors. Keep the remote copper branch and two-yard kit as contingent capacity. Measure L2 before releasing track or platforms.

## Queue handover

[Start at the handover job](http://localhost:8650/#queue/p5-handover). The 17 field orders require the Phase 4 launch receipt. Preview with `tools/pilot/.venv/bin/python -B tools/pilot/phase5_queue.py` and use `--commit` to stage missing entries. The transaction preserves previous priorities and receipts. Each job needs its own acceptance evidence.

## What the schedules include

The December 13, 2026 planning snapshot uses the 19:43 Pacific Tier 8 save and the 19:52 supply and warehouse readings. The local recipe catalog is build 495413. The save is build 523335. Confirm the Tier 9 costs, unlocked recipes and rates in game before issuing construction drawings. The planner assumes unrestricted raw supply for sizing. The four material balances passed G1. Site clearance, service routes, geometry, blueprint gates and live acceptance remain open.

The capacity table compares gross primary production by item across all districts with modeled primary output. A missing producer counts as zero. The minimum gap assumes all installed production could be reassigned. By-products and existing customers need a separate routing check. The 30-minute mean shows recent activity. A stopped line may have full output storage. The machine counts and peak columns describe the 2,000-minute delivery case. All three delivery scenarios exclude equipment. The fourth run includes procurement spread over 2,000 minutes, with no credit for stock. Stage the actual kits before those machines start.

The procurement schedule includes the three required unlocks, one SAM starter, a powder extension, the final assembly equipment and two rail yards with two dry platforms and four industrial buffers each. The nine Portable Miners are separate workshop stock. The schedule excludes optional research, trains, track, signalling, full warehouse shells, P1 duplication, utilities, foundations, logistics and architecture pending survey and CAD takeoff. Other recorded stock is a lead for collection. Check commitments, Pioneer inventory, train holds and machine outputs before issuing any transfers.

## Refresh the forecast

Use a fresh private save for `save-info.mjs --unlocks` and store the result as `unlocks.json` in a private run directory. Capture `scripts/factory-flow --json` as `flow.json` and the showcase warehouse reader as `stock.json`. From the repository root run the following with the planner and showcase dependencies installed.

```sh
d=tools/planner/runs/phase5
scripts/factory-flow --json > "$d/flow.json"
(cd tools/showcase && "$HOME/.local/state/factory-showcase/venv/bin/python" -B -c 'import json,snapshot; print(json.dumps(snapshot.warehouse()))') > "$d/stock.json"
tools/planner/.venv/bin/python -B tools/pilot/phase5_readiness.py "$d"
```

Review the four gate reports, actual by-product destinations, rates and construction scope before replacing the public schedules. Keep all source snapshots private.
