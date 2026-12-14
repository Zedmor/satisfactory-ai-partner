# Phase 5 engineering brief

**First move** — protect the remaining rocket and pasta lots. Stage 100 Fused Modular Frames, 250 Radio Control Units and 500 Cooling Systems for Matter Conversion in separately labelled stock. Audit R1, N2 and N3 outbound stores before moving anything. Release no reserved Phase 4 inventory. Record the launch and confirm the new targets in the game.

[Demand and capacity by item](capacity.csv) · [Research and construction lots](procurement.csv) · [Regional rail and warehouse criteria](../../23-regional-network.md) · [Phase 4 handover](../../phase-4-execution.md)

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
| 2,000 min with selected unlocks and equipment | 184 | 2,949 | 3,734 |

These are equivalent complete lines. Many machines are already in place. Subtract verified reuse once, then add unrelated loads, extraction, pumps, rail, support equipment and 20–30% reserve. Measure the low generation case and coincident peaks on each connected grid. Do not add the entire model to today's demand. A battery can carry a short peak. A sustained deficit needs generation. Provide separately switched feeders before enabling the additional accelerators.

## Work packages and acceptance tests

1. **Construction stock and transport.** Check the next two kits against free stock. HM-1 held 96 Wire against 928 in the candidate equipment bill. Inspect W1 output, route uncommitted overflow and verify 832 more arrivals before buying extra wire capacity. Retain the 500-unit operating target as well if existing users need it. One yard needs 400 Wire, 10 Motors, 30 Encased Industrial Beams, 100 Plastic, 150 Concrete and 80 each of Steel Pipe and Steel Beam. Budget two ends and reuse existing platforms where possible. Reserve 7,000 more Wire and 4,200 Steel Pipe for 1,400 SAM Fluctuators. These recipe inputs are already in the loaded rate model.
2. **Survey SAM and copper.** Require 90.1 SAM/min during provisioning. Prove a source at 120/min with room to double. Convert at source and return fluctuators or Reanimated SAM, with construction loads on the inbound train. Two constructors provide 60 Reanimated SAM/min at full clock. One 120/min feed only supports 30/min. At the modeled 0.7 fluctuators/min, leave 18.325 Reanimated SAM/min for other consumers. For copper reserve two separate 240/min mine feeds, 16 smelters and two powder constructors beside the existing 240/min smelting line. Confirm purity, belt limits, conflicts and available nodes before assigning a plot. Split 660 ingots/min across multiple belts. Prove 110 powder/min at the receiving docks. Preserve W1 and C5 for wires and sheets.
3. **P1 second line and quartz.** The delivery-only case needs 105.8 Aluminum Ingots/min. With the selected purchases it reaches 154.3 against 120 installed. Survey an adjacent repeatable 120/min module with independent water start, recycled water priority, 180 scrap/min and 120 ingots/min. Prove a second bauxite feed and dispatch path before stamping. Add casing capacity above 74.94/min. Allow 128.56/min external silica production plus the recycled alumina by-product. Target at least 28 Quartz Crystals/min and 1.54 Crystal Oscillators/min. Check P1 access and radiation before entering the district.
4. **Electronics and nitrogen.** Target 2.315 Radio Control Units/min against 2 installed. Restart and verify the supercomputer and connector feeds. Verify 4.812 Computers/min across competing orders. After the final Phase 4 cooling shipments, tune N2 from 0.15 toward 0.76 frames/min and hold at least 2.23 cooling/min. Verify 74.69 m³/min nitrogen and actual casing receipts before raising clocks. N3 returned to 3/min after the temporary 3.3/min shift. Stabilize C7 at 0.55 cubes/min and prove both accelerator inlets stay supplied.
5. **Tier 9 starter sequence.** Unlock Matter Conversion first. Produce fluctuators before buying the first converter. Run a dedicated diamond accelerator and make Time Crystals and Ficsite Trigons. Confirm the aluminum Ficsite recipe is available. Quantum Encoding takes 50 crystals, 100 trigons, 200 Turbo Motors and 400 Supercomputers. Commission the dark matter loop with an independent residue source for startup, reserve return capacity for encoder by-products and throttle fresh residue first. Spatial Energy Regulation needs 100 Superposition Oscillators, 250 Turbo Motors, 500 Radio Control Units and 1,000 SAM Fluctuators. Keep Mk.2 stamps until the optional Mk.3 unlock has its own budget.
6. **Final assembly.** Reserve a second pasta accelerator, two more for diamonds and dark matter crystals, four converters, three encoders, one sculptor blender and two manufacturers for cells and drives. Run both pasta lines near 55% if power and freight tests pass. Check at least three complete cycles and three loaded freight returns. Confirm both stock change and elevator acceptance before retiring any supply. Record a paid save and a separate launch receipt.

At the loaded design point, the solver routes heavy oil residue into 319.89 coke/min. Existing fuel and generation take priority. Reconcile actual oil routes and assign remaining coke to power or Hamburg overflow before ordering refinery capacity. Likewise distinguish local water supply from the total in the table. The modeled 167.92 m³/min is net fresh water after recycling.

## Field survey shortlist

The running game reported 608 resource records at 20:10 Pacific. Coordinates below are world metres. An unoccupied node still needs a walkover, elevation check, radiation survey and a protected route. Keep the Pioneer out of the P1 hazard zone until protected.

| Survey | X, Y, Z | Decision |
|---|---|---|
| SAM, pure | 1629, 654, 98 | First survey. About 418 m horizontally from the P1 reference point. A Mk.2 miner at half speed can supply 120/min, with room to double. |
| SAM, impure | 1191, 713, 187 | Closer at 187 m. Only 60/min at standard Mk.2 clock. Keep as a backup. |
| Bauxite 634, pure | 1169, 515, 174 | Unoccupied, 63 m from the P1 reference in plan. Keep 633 in production. Check the height change, lifts, water and safe access first. |
| Copper 179, pure | 2255, 558, −13 | Unoccupied, 905 m in plan from C8. Survey a branch via the SAM district. Smelt and make powder here to move 40 powder/min instead of 240 ore/min. |
| Copper 515, pure | 1499, 47, 155 | In service with a Mk.1. Upgrade to Mk.2 only after buffering C5 and confirming its 120/min priority feed. |
| Copper 513 and 514, pure | 1526, 52, 152 and 1577, 149, 154 | Both Mk.2. Keep W1 and C6 in service. Confirm 90/min free at 513 after W1 commitments and the same at upgraded 515. |
| Raw Quartz, pure | 1940, −55, 103 | Already mined at Mk.2. Test downstream crystal and silica throughput before opening a second source. |

The proposed powder split is 40/min from 514, 30/min from the dedicated 90 + 90 ore branches and 40/min from 179. Stop the temporary W1 ingot supplement only after the new supply has proven itself. The two new miner purchases cover 179 and the 515 upgrade. Of the 16 extra smelters, use eight at 179 and six locally, with two positions spare. If 513 or 515 cannot support the priority split, resize the branch before releasing the design. Do not count any general copper surplus twice.

## What the schedules include

The December 13, 2026 planning snapshot uses the 19:43 Pacific Tier 8 save and the 19:52 supply and warehouse readings. The local recipe catalog is build 495413. The save is build 523335. Confirm the Tier 9 costs, unlocked recipes and rates in game before issuing construction drawings. The planner assumes unrestricted raw supply for sizing. The four material balances passed G1. Site clearance, service routes, geometry, blueprint gates and live acceptance remain open.

The capacity table compares gross primary production by item across all districts with modeled primary output. A missing producer counts as zero. The minimum gap assumes all installed production could be reassigned. By-products and existing customers need a separate routing check. The 30-minute mean shows recent activity. A stopped line may have full output storage. The machine counts and peak columns describe the 2,000-minute delivery case. All three delivery scenarios exclude equipment. The fourth run includes procurement spread over 2,000 minutes, with no credit for stock. Stage the actual kits before those machines start.

The procurement schedule includes the three required unlocks, one SAM starter, a powder extension, the final assembly equipment and two rail yards with two dry platforms and four industrial buffers each. The six Portable Miners are separate workshop stock. The schedule excludes optional research, trains, track, signalling, full warehouse shells, P1 duplication, utilities, foundations, logistics and architecture pending survey and CAD takeoff. Other recorded stock is a lead for collection. Check commitments, Pioneer inventory, train holds and machine outputs before issuing any transfers.

## Refresh the forecast

Use a fresh private save for `save-info.mjs --unlocks` and store the result as `unlocks.json` in a private run directory. Capture `scripts/factory-flow --json` as `flow.json` and the showcase warehouse reader as `stock.json`. From the repository root run the following with the planner and showcase dependencies installed.

```sh
d=tools/planner/runs/phase5
scripts/factory-flow --json > "$d/flow.json"
(cd tools/showcase && "$HOME/.local/state/factory-showcase/venv/bin/python" -B -c 'import json,snapshot; print(json.dumps(snapshot.warehouse()))') > "$d/stock.json"
tools/planner/.venv/bin/python -B tools/pilot/phase5_readiness.py "$d"
```

Review the four gate reports, actual by-product destinations, rates and construction scope before replacing the public schedules. Keep all source snapshots private.
