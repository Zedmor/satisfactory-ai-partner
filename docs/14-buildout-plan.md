# 14 — Buildout plan for the "test" session (aaaa.sav, tier 7)

The concrete projects that take this save from today's base to Space Elevator phase 4, following the
[principles](13-principles.md). Figures come from `save-info.mjs` on aaaa.sav and the game data. Re-read the save before
each stage; this plan is a snapshot.

## Decision: keep v0, build the new base beside it

We neither rebuild from scratch nor refactor F1 in place.

- **v0 stays and keeps producing.** F1 (164 machines next to the HUB) still makes circuit boards, motors, beams, plates,
  frames, concrete, stators, pipes and screws. Tearing it down stops the only source of those parts while we need them
  to pay for the tier 7–8 unlocks.
- **Refactoring in place is the worst option.** The machines are tangled at 42 % average speed; changing them while they
  run breaks the parts that still work, and the result is still a one-off.
- **New capacity is built as standard blocks on new plots, along a rail trunk that is built first** (principles 3, 5, 8).
  The trunk is the backbone: it brings the building materials to each site's yard, then the plant's inputs, and takes the
  output away. Trucks do the last mile off the line. F1 becomes one more
  supplier: we put an output dock on it and later retire it item by item (principle 11). Dismantling refunds every
  material, so replacing F1 at the end costs time only.
- **v0 gets quick fixes only (P0):** things that waste what is already built.

## Where we are (from the save)

| | Now | Notes |
|---|---|---|
| Tier | 7, Blueprint Designer Mk2 (40 m) | Only Bauxite Refinement bought in tier 7; nothing in tier 8 |
| Missing earlier unlocks | Railway Signalling (T6), Pipeline Mk.2 (T6), Fluid Packaging (T5), Petroleum Power (T5) | Signalling is needed for more than one train per track |
| Alternates | none | 16 MAM researches, 0 alternate recipes |
| Power | 1,622 MW generated of 2,200 MW installed | 26 coal generators, 1 fuel generator (no fuel). CPG2, CPG8, CPG9 short of water (CPG9 has none); 4 coke generators starved. The machines would draw about 1,900 MW if all ran |
| Iron Ore | 223/min mined (720 possible) | 12 free nodes within 1.5 km, 4 of them pure |
| Copper Ore | 71.5/min (240 possible) | 8 free nodes within 1.5 km, 5 of them pure: 3 east at 1,499,47, 1,527,52, 1,577,149 and 2 west at −218,−1,453, −269,−1,455 |
| Coal | −20/min net | 1 free node within 1.5 km |
| Crude Oil | 88 m³/min (240 possible) | 21 free nodes; nearest 0.8 km at 526,−89 |
| Machines | 179, 137 below full speed | 92 of 129 production machines are "output full": phase 3 is delivered and nothing draws their products. The parts the next projects need sit in their buffers |
| Transport | 4 train stations, 3 truck stations, 1 truck | TRS1 −116,−1138; TRS2 543,−1056; TRS3 784,−932; TRS4 1,330,−345 |

## What phase 4 needs

500 Assembly Director System, 500 Magnetic Field Generator, 250 Thermal Propulsion Rocket, 100 Nuclear Pasta.
With standard recipes, that is about:

| Raw | Total | Per minute to finish in 20 h of running | Today |
|---|---|---|---|
| Iron Ore | 505k | 420 | 223 |
| Copper Ore | 462k | 385 | 72 |
| Crude Oil | 314k m³ | 260 | 88 |
| Coal | 228k | 190 | net −20 |
| Limestone | 122k | 100 | — |
| Caterium Ore | 68k | 57 | — |
| Bauxite | 61k | 51 | 0 |
| Raw Quartz | 56k | 47 | — |
| Nitrogen Gas | 52.5k m³ | 44 | 0 (no wells yet) |

Copper is the biggest gap (5x today). Alternate recipes (hard drives) cut it a lot; the solver takes them with
`--alternates`.

The products need tier 8. Every tier 7 and tier 8 unlock costs Alclad Aluminum Sheet or Aluminum Casing, so
**aluminium is the critical path**:

| Order | Unlock | Costs | Gives (for phase 4) |
|---|---|---|---|
| 1 | T7 Control System Development | 200 Alclad, 400 Casing, 200 Computer, 1,000 Plastic | Blender, Sulfuric Acid, Battery, Radio Control Unit, Supercomputer, Assembly Director System |
| 2 | T7 Logistics Mk.5 | 200 Alclad, 400 Beam, 600 Reinforced Plate | Belt Mk5 (780/min) |
| 3 | T8 Advanced Aluminum Production | 50 Radio Control Unit, 200 Casing, 400 Alclad, 3,000 Wire | Nitrogen wells, Cooling System, Fused Modular Frame |
| 4 | T8 Nuclear Power | 50 Supercomputer, 200 HMF, 1,000 Cable, 2,000 Concrete | Electromagnetic Control Rod, Magnetic Field Generator |
| 5 | T8 Leading-Edge Production | 50 Fused Frame, 100 Supercomputer, 1,000 Steel Pipe | Turbo Motor, Thermal Propulsion Rocket, Miner Mk.3 |
| 6 | T8 Particle Enrichment | 50 Turbo Motor, 100 Fused Frame, 200 Cooling System, 2,500 Quickwire | Particle Accelerator, Nuclear Pasta |

Nuclear power plants are not needed for phase 4; the Nuclear Power unlock is needed for the control rods.

## In-game projects

Each project becomes a base.py / project.mjs run with its own stages, materials and stock check, shown in the viewer's Plans
tab before building, once the planner covers it (P1 needs T5 first; until then it has a hand-made build list). Locations are world metres (x, y) as in the viewer.

| # | Project | Where | Delivers | Needs first |
|---|---|---|---|---|
| P0 | **Fix v0** | existing base | Output docks (storage) on the F1 lines the next projects need (plastic, frames, computers, plates, rotors, cable, concrete), so they run again; water for CPG2, CPG8, CPG9; plastic flowing again restores heavy oil and coke for the coke generators; Railway Signalling bought | — |
| F1X | **F1 extension: building materials** | the free nodes beside F1: limestone pure 696,−1004 and normal 606,−779, 797,−758; iron pure 591,−715, 646,−714, 842,−864 | Standard blocks that make building materials next to the hub, each delivering into the hub warehouse by belt. First a concrete block on the pure limestone node (80/min, about 680 Concrete to build, by hand). Later: concrete on the two normal nodes, and an iron block (plates, rods, reinforced plates) on the three pure iron nodes | P0 |
| L1 | **Logistics backbone** (planner: `l1-logistics.json`) | the hub module HM-1 (size L) on the plateau east of TRS3 (1020,−1030, docs/18) with its 317 m spur from the TRS3–TRS4 line; leg 1 from TRS4 past the P5 sites to the yard at P1; a truck route to P3 | The hub module: 160 × 40 m, L0 and two storage floors, 24 bays (20 items) sorted from one intake, walls and roof, a dead-end siding with the station and 2 platforms, a truck court with 2 truck stations, the service and district roads. One collector belt from F1's output docks and a belt from F1X into the west wall. 1.6 km of new double track with 12 block signals; the save's TRS3–TRS4 single track is reused. Yard YD-1 at P1; train T-1 carries P1's building materials and copper out and its aluminium back. A truck takes P3's materials to its yard (last mile). The whole network is planned: the corridors to TRS1, TRS2, P4 and the P5 sites are reserved, not built. 260 MW. Materials: 3,975 Concrete, 2,048 Steel Beam, 1,437 Steel Pipe, 1,215 Wire, 442 Encased Beam, 435 Iron Plate, 300 Plastic, 222 Rotor, 207 Cable, 71 AI Limiter, plus the vehicles | P0 (signalling, docks), F1X, the Conveyor Lift Floor Hole (AWESOME Shop) |
| L2 | **Regional network** (planner: `l2-region.json`, `studies/region-plan.py`; docs/23) | the region within 2.3 km of (800,−300): 25 resource districts in 6 regions | The plan of the whole region's rail, built a piece at a time ahead of each plant: a **hub box** per region (a reserved 240 × 160 m plot with a rail side; what stands in it is chosen when the region is built), a station box per district (its door), 4.8 km of new double-track trunk to the hub boxes, 16.7 km of branches (single track on a formation for two, double where busy), 4 reserved second ways round, flyover plots at the busy junctions. The signalling standard for single and double track and the way from one to the other: docs/23. Approximate: nothing is placed or built from it directly | L1; each piece gets its own base.json first |
| P1 | **Aluminium works, block 1** | normal bauxite node 1,061,505 (your power line already ends there) | One standard block: 120 bauxite/min to 120 aluminium ingots/min, finished to 30 Alclad and 60 Casing/min; coal and quartz feeders; input and output docks. Built from its yard; copper ingots come in by train and the aluminium goes to the hub on the same train. Output consumers: the unlocks (800 Alclad, 600 Casing), then P7; until P7 the overflow goes to an AWESOME Sink. Then buy Control System Development and Logistics Mk.5. Build list: [15](15-build-list.md) | L1, P3 |
| P2 | **Rail backbone, the rest** (after L1) | trunk linking TRS1–TRS4 and the new towns; hub station near the HUB, next to F1 | The legs L1 reserved, each built ahead of its site: double track with block signals. Each site gets its station first, with a construction yard (containers for the site's building materials, later its docks). The hub station loads F1's output docks (P0) and has input and output docks (industrial storage, fluid buffers). Truck depots at trunk stations for the last mile. Power along the trunk | L1, P3 (power) |
| P3 | **Power station 2** | oil field at 526,−89 / 494,−47 | Petroleum Power and Pipeline Mk.2 unlocks; fuel generators on oil at the source, sized for phase 4 with 25 % headroom; local water | P0 |
| P4 | **Aluminium works, blocks 2–3** | pure bauxite node 1,169,515 (240/min) next to block 1 | Two more copies of the block 1 design. The feeder belts (Mk3) already carry their coal and quartz; coal needs the second impure node at 1,539,842, then Miner Mk3 (tier 8) or coal by train. A station on the trunk ships ingots and sheets | P1, P2 (siding), P3 (power) |
| P5 | **Resource towns** | east town first: copper pure 1,499,47, 1,527,52, 1,577,149; iron pure 1,249,52, 1,286,18; limestone pure 1,201,−100; caterium 1,142,−170; quartz 1,901,−173 to 1,967,−139. Then iron pure 646,−714, 591,−715, 842,−864; limestone 606,−779, 696,−1004; copper pure −218,−1453, −269,−1455; sulfur 921,32 | Ingots, concrete, quickwire, silica at the node, each with a station and output dock. | P2 |
| P6 | **Block library v1** | test plot next to the hub | Standard blocks in the designer, each sized to one Mk4 belt: smelter, plate, wire/cable, screw, assembler, manufacturer, refinery, blender, dock, station; built once and measured | docs/07 E7–E10 |
| P7 | **Production district** | serviced plots along the trunk near the hub | Tier 7–8 lines as blocks: computers, supercomputers, radio control units, batteries, heat sinks, cooling systems, fused frames, turbo motors | P4, P5, P6 |
| P8 | **Tier 8 unlocks** | HUB | In the order of the table above | P4, P7 |
| P9 | **Nitrogen and particle accelerators** | nitrogen wells around 850,1000 (4 pure); accelerators near power station 2 | Nitrogen by train; copper powder, pressure cubes, nuclear pasta | P8 (Advanced Aluminum, Particle Enrichment) |
| P10 | **Phase 4 lines** | production district | ADS, MFG, TPR, pasta to the hub station, then to the Space Elevator | P8, P9 |
| P11 | **Retire F1** | existing base | Move each F1 item to a block, then dismantle its machines (all materials refunded) | P7 covers the items |

Order of play, rail first (principle 5):
1. **P0**: F1's output docks. They feed the collector belt to the hub.
2. **F1X concrete block**, by hand, about 50 m from the hub warehouse. L1 and the yard fills need about 4,800 Concrete,
   and today only 25.6/min is spare.
3. **L1, the logistics backbone.** About 210 MW, which fits the about 300 MW left after P0 (the machines draw about
   1,900 MW of 2,200 MW installed).
4. **P3**, built from its yard: a truck brings its materials. Its 2,000 MW is needed before P1: L1 and P1 (156 MW)
   together don't fit the grid.
5. **P1**, built from its yard: the train brings its materials and copper, and takes its aluminium to the hub for the
   unlocks.
6. **P4, P5 and P6.** Each site's leg (P2) and station come first, in its reserved corridor. More F1X blocks as the
   building needs grow.

Hard drives from crash sites, collected along the way, give the alternates that shrink P5.

## Tool projects

What the planner needs so it can plan the projects above instead of a greenfield base.

| # | Tool | What it adds | For |
|---|---|---|---|
| T1 | **Brownfield master plan** | `masterplan.py` reads the save's buildings (`existing`, now a placeholder): used nodes, occupied land, existing stations; existing plants are suppliers at their measured rates | P0, P2, P11 |
| T2 | **Rail network model** | Shared track with signals, many trains per line, hub and direct routes, station throughput; today's model is one train per route | P2 |
| T3 | **Docks and contracts** | Every site gets input and output docks with buffers sized in minutes (principle 2); G2 checks them | P2, P7 |
| T4 | **Standard block library** | docs/06 module standard made real: blocks sized to a belt, fixed ports, one blueprint each; the optimizer places blocks on plots instead of cutting halls into tiles | P6, P7 |
| T5 | **Fluids and refineries in layout** | Refineries, blenders, pipes and pumps in `layout.py` (the aluminium chain is fluid-heavy) | P3, P4, P9 |
| T6 | **Tile-cut layout bug** | Belts ending within 1 m of a tile cut (docs/12); fix in the router, then drop the G4 fallback | all plants |
| T7 | **In-game calibration** | docs/07 experiments 7–10 (calibration build, couplings, oversized blueprints, stacking) | P6 before anything big |
| T8 | **Alternates in base plans** | The save's alternates and hard-drive choices in `base.py` (`solve.py --alternates` already exists) | P5, P7 |
| T9 | **Unlocks from the save** | Plans follow the milestones bought in the save, not only the tier number (the Cu-1 pilot planned Mk5 belts that this save cannot build), and pick the cheapest belt that carries the flow; see docs/16 | all |
| T10 | **Rail first: yards, return loads, last mile** | Done for L1 (masterplan `yards`, `via`, `truckMaxM`, future stations, the hub terminal, collector belts, rail capacity in G0). Still to do: yard layouts and blueprints (YD-1, T-1 are standard but not laid out), and the yard fill as freight in the stock check | P1–P5 |
| T11 | **Output consumers** | Every output names its consumer (a plant, the hub, an unlock with its quantity, the sink); G0 fails an output with none and warns when only a one-off unlock takes it | all |

## Gates

Each in-game project passes G0–G4 offline before building and G5 (as-built, from the next save) after. Until T7 is done
the blueprints are only verified offline.
