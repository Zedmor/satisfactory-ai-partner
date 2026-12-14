# 12 — Base planning: power, central storage, transport, raw-material outposts

Status: v1 design and data contract (2026-12-08). This extends the industrial planning pipeline (docs/11) from one production plant to a whole base.

## 1. Levels

| Level | Question | Tool | Output |
|---|---|---|---|
| L0 master plan | Which nodes feed which site, where the hub and power plant sit, which transport mode each link uses, power balance | `masterplan.py` (HiGHS MILP) | `masterplan.json`, regional site plan (DXF) |
| L1 facilities | The layout of each site | `layout.py` (production), `facility.py` (power, storage, outpost, station) | one facility model per site (`layout.json` schema, extended below) |
| L2 tiles | Composite blueprints for each facility | `tile-bp.mjs` | `.sbp` per tile, plus a manifest that lists what must be built by hand |

Gates: **G0 master plan** (new) → G1–G5 per facility as before. G2 gains fluid, storage and station checks.

## 2. Site kinds

| Kind | What it is | Blueprintable |
|---|---|---|
| `production` | The existing plant pipeline (solver → layout → tiles) | yes |
| `power` | Generator hall: fuel header (belt or pipe), water header (pipe), power export | Coal generators are 36 m tall, so Mk2 or later. Water extractors are never blueprintable: place them by hand. |
| `storage` | Central station (hub): storage bays per item, inbound and outbound docks (belt, truck, train, drone) | Containers and truck stations from Mk1. Train stations and platforms from Mk2. |
| `outpost` | Raw-material site: miners on nodes, collector belts, power, outbound dock | Miners and extractors are never blueprintable. The collector, power and dock are. |
| `link` | Transport between sites: belt, pipe, train, truck or drone | Rails and belts across terrain are routed by hand. Stations are part of the end facilities. |

## 3. Facility model = `layout.json`, extended

Every facility uses the existing layout schema (`meta`, `building`, `site`, `floors[]` with `machines`, `nodes`, `belts`, `lifts`, `power`, `walls`, `slab`, …, `tiles`, `couplings`, `stats`, `issues`). New and changed fields:

```jsonc
"meta": { ..., "facility": { "kind": "power|storage|outpost|production", "id": "PP-1", "site": "PP-1",
                             "world": { "x": 1234.0, "y": -567.0, "z": 120.0, "yaw": 0 } } }   // metres; game world = cm / 100
"facility": {
  "ports": [ { "id": "P-IN-1", "dir": "in|out", "item": "Coal", "rate": 90, "mode": "belt|pipe|train|truck|drone|power",
               "x": 0, "y": 12, "z": 1, "link": "L-03" } ],         // where links attach (local metres)
  "power": { "producedMW": 600, "consumedMW": 82, "exportMW": 518 },
  "storage": [ { "tag": "ST-101", "item": "Iron Plate", "containers": 2, "slots": 96, "stack": 200,
                 "capacityItems": 19200, "inRate": 120, "outRate": 120, "bufferMin": 160 } ],
  "handPlaced": [ { "tag": "WX-101", "class": "Build_WaterPump_C", "reason": "extractors cannot be in blueprints" } ]
}
"floors[].machines[]": {                       // same fields as now (tag, class, machine, x, y, z, yaw, w, l, h, ...) plus:
  "role": "process|generator|storage|station|extractor|platform",
  "handPlaced": true,                          // optional: tile-bp skips it, cad draws it dashed with "PLACE BY HAND"
  "fuel": "Coal", "clock": 1.0,                // generators and extractors
  "node": "BP_ResourceNode_C_UAID_...",         // extractors on a world node
  "dock": { "mode": "train|truck|drone", "side": "N|S|E|W", "load": true } }   // stations
"floors[].pipes[]": { "id": "W-HDR-1", "kind": "header|lane-in|lane-out|riser|link|handoff", "fluid": "Water",
                      "rate": 270, "tier": "Mk1|Mk2", "points": [[x,y,z], ...],
                      "from": { "tag": "WX-101", "port": 0 } | { "pipe": "W-HDR-1", "at": [x,y,z] },
                      "to":   { "tag": "CG-101", "port": 0 } | { "pipe": "...", "at": [...] } }
"floors[].fluidNodes[]": { "kind": "junction|pump|valve|buffer", "x": 0, "y": 0, "z": 0, "yaw": 0, "tier": "Mk1",
                           "pipes": ["W-HDR-1", "W-L-101"] }
"floors[].rails[]": { "id": "R-1", "kind": "station|platform|approach", "points": [[x,y,z], ...] }
```

Belts keep their meaning. A belt or pipe whose `kind` is `handoff` ends at a facility port: the link continues it outside the facility.

Coordinates: local metres, x east, y north, z up, origin at the slab's south-west corner. Every model carries `meta.facility.origin = {worldX, worldY}`, the world position of that corner, so `local x = world x − worldX` and `local y = worldY − world y`. For power, storage and production sites the master-plan site point is the slab **centre**. Outposts are placed by their nodes instead (`facility.origin`). The game map's world Y runs south, so `masterplan.json` stores world metres as the game does and the regional drawing flips Y so north is up.

### Buildings table (`tools/planner/buildings.json`)

One shared table of footprints and ports for every building the facilities use, so layout, CAD and blueprints agree. Entry:

```jsonc
"Build_GeneratorCoal_C": { "name": "Coal-Powered Generator", "w": 10, "l": 26, "h": 36,
   "belt": { "in": [[x, y, z]], "out": [] }, "pipe": { "in": [[x, y, z]], "out": [] },  // local to the building centre, yaw 0
   "designer": { "min": "Mk2", "never": false }, "source": "wiki dims; ports estimated", "calibrated": false }
```

`calibrated: false` entries must raise a G4 calibration warning until checked in a community blueprint or in the game.

## 4. `masterplan.json`

```jsonc
{ "meta": { "name": "Base-1", "tier": 6, "solver": {...} },
  "sites": [ { "id": "HUB", "kind": "storage", "x": .., "y": .., "z": .., "items": { "Iron Plate": { "in": 120, "out": 120 } } },
             { "id": "OP-Fe1", "kind": "outpost", "x": .., "y": .., "z": .., "nodes": [ { "id": "...", "item": "Iron Ore",
               "purity": "pure", "miner": "Mk2", "clock": 1.0, "rate": 240, "x": .., "y": .., "z": .. } ], "item": "Iron Ore", "rate": 240 },
             { "id": "PP-1", "kind": "power", "generator": "Build_GeneratorCoal_C", "count": 8, "fuel": "Coal",
               "producedMW": 600, "water": { "extractors": 3, "site": [x, y, z] } },
             { "id": "F-HMF", "kind": "production", "item": "Heavy Modular Frame", "rate": 2, "inputs": {...}, "outputs": {...}, "powerMW": .. } ],
  "links": [ { "id": "L-01", "from": "OP-Fe1", "to": "HUB", "mode": "belt|pipe|train|truck|drone",
               "items": [ { "item": "Iron Ore", "rate": 240 } ], "lengthM": 820, "units": 1, "tier": "Mk3",
               "capacity": 270, "utilisation": 0.89, "trip": { "roundTripMin": .., "cars": .., "vehicles": .. },
               "powerMW": .., "bom": { "Steel Beam": 410 } } ],
  "power": { "demandMW": { "F-HMF": 437, "OP-Fe1": 30 }, "totalDemandMW": .., "supplyMW": .., "marginPct": .. },
  "bom": { "bySite": {...}, "byLink": {...}, "total": {...}, "rawEquivalent": .. },
  "gates": { "G0 master plan": { "pass": true, "failed": [] } }, "issues": [] }
```

### Master plan v2 (single-plant projects at the save; all optional)

A plan without a hub, with several products per plant, inputs from outside the plan, the plant's own nodes, water at the
site and power from the existing grid (P1, `requirements/p1-alu.json`) adds these fields:

```jsonc
{ "meta": { ..., "topology": "direct", "hub": "none", "power": { "source": "grid" },
            "existing": { "usedNodes": "exclude", "read": true, "usedInSave": 12 }, "localNodes": 1, "pinnedNodes": 2 },
  "targets": [ { "item": "Aluminum Casing", "rate": 60, "deliveredAt": ["F-P1"], "dock": "output", "delivered": 60 } ],
  "sites": [ { "id": "F-P1", "kind": "production", "fixed": true, "scale": 1.0,
               "outputs": { "Alclad Aluminum Sheet": 30, "Aluminum Casing": 60 },          every product of the block
               "delivers": { "Alclad Aluminum Sheet": 30, "Aluminum Casing": 60 },         at its output dock (no hub)
               "overflow": ["Aluminum Ingot"],
               "external": { "Copper Ingot": { "supply": "external", "rate": 10, "declared": 10, "stock": 300, "stockHours": 0.5,
                                               "dock": "input", "note": "..." } },
               "nodes": [ { "id": "BP_ResourceNode633", "local": true, "miner": "Mk2", "clock": 1.0, "rate": 120, "handoffM": 82, ... } ],
               "water": { "source": "extractor", "extractors": 1, "clock": 1.0, "perMin": 120, "at": [1061, 445, 95], "mainM": 90,
                          "riseM": 3, "pipe": "Mk1", "pipes": 1, "pump": null, "powerMW": 20, "confirmed": false },
               "outlets": [ { "item": "Polymer Resin", "perMin": 30, "to": "sink" } ],     by-products leaving the plant (example)
               "powerParts": { "machines": 103.3, "localMiners": 15, "water": 20 }, "powerMW": 138.3,
               "footprint": { "lengthM": 88, "widthM": 48, "estimated": true } } ],      until the plant is laid out
  "links": [ { "id": "PL-F-P1", "from": "GRID", "to": "F-P1", "mode": "power", "items": [], "fromAt": [1036, 518, 98],
               "points": [[1036, 518, 98], [1000, 490, 98]], "lengthM": 46, "spans": 1, "carriesMW": 155.7, "bom": {...} },
             { "id": "PL-OP-03-Co", "from": "F-P1", "to": "OP-03-Co", "mode": "power", "along": "L-01", ... } ],
  "power": { "source": "grid", "tieIn": [1036, 518, 98], "spareMW": 300, "requiredMW": 179.1, "overloadMW": 0,
             "demandMW": {...}, "totalDemandMW": 155.7, "supplyMW": 300, "note": "an input, not read from the save" } }
```

- **No hub** (`"hub": "none"` or `"topology": "direct"`): outposts feed the plants, a plant that buys an item takes it from
  the plant that makes it, and each target is met at the output dock of the plant that makes it (`delivers`).
- **Several products**: every product (main item, `outputs`, by-products sent to the dock) has its own balance row and its
  own arcs or dock delivery. The factory rate `rho` is the main product's rate; `scale` = `rho` / nominal rate.
- **External inputs** (`inputs` with `"supply": "external"`) are free sources at the input dock, bounded by their declared
  rate; they never get an arc.
- **Own nodes** (`localNodes`): no outpost and no link; the miner (tier and clock by need), the belt from the node to the
  plant and a pole are costed, and the miner's power counts at the plant. **Pins** (`nodes {item: [id]}`) restrict the
  candidates for that item; a pinned node is its own outpost (never merged with nodes within 150 m).
- **Water at the site** (`water`): water never travels between sites. ceil(net / 120) extractors at clock net / (n × 120),
  20 MW × clock^1.32 each; a main from `water.at` (the cheapest unlocked pipe that carries it) and one pump by head when the
  rise is over the 10 m source head. Without `at` the water is assumed at the site (warning); `confirmed: false` warns too.
- **Grid power** (`power.source: "grid"`): no power plant and no generator coal. (1 + margin) × demand ≤ `spareMW` is a
  hard row (an overload variable priced at 10⁶ per MW keeps the plan solvable, and G0 fails on any overload). Power lines
  run from the tie-in to every non-outpost site and along each outpost's feeder (one Power Pole Mk.1 and line per 90 m).
  `spareMW` is an input, not read from the save: G0 warns.
- **Nodes the save mines** (`existing: {usedNodes: "exclude"}`): `base.py` passes the `--viewer` (or `--terrain`) run, whose
  `world.json` marks used nodes; they are not candidates. Without a viewer run G0 warns.

## 5. Transport models (v1)

| Mode | Capacity per unit | Fixed cost | Variable cost | Unlock |
|---|---|---|---|---|
| Belt | Mk1–Mk6: 60/120/270/480/780/1200 per min, one item per belt | none | buildCost per 2 m + a conveyor pole every 24 m | T0, T2, T4, T5, T7, T9 |
| Pipe | Mk1 300, Mk2 600 m³/min; pump every 20 m (Mk1) or 50 m (Mk2) of rise | none | buildCost per 2 m + pumps | T3, T6 |
| Truck | 48 slots per trip; round trip = 2 × road length / 12.5 m/s + 2 × 8 s docking | truck station at each end | trucks; road length × 1.3 detour | T3 |
| Train | 32 slots per freight car (2,400 m³ fluid); round trip = 2 × rail length / 25 m/s (90 km/h average) + 2 × 27.08 s + 60 s acceleration | station and one freight platform per car at each end | rail: 1 Steel Pipe + 1 Steel Beam per 12 m (double track if more than 1 train) | T6 |
| Drone | 9 slots per trip; round trip = 2 × distance / 70 m/s + 2 × 20 s | drone port at each end | drones; batteries | T8 |

Capacity for slot-based modes: Σ rate_i / stack_i ≤ units × slots / roundTrip. Station throughput limits (belt tier at the dock) apply too. Vehicle build costs are not in the game data, so v1 leaves them out of the BOM and says so.

## 6. Gates added

- **G0 master plan**:
  - every site balances (in + made = out + used);
  - targets are met, each at a dock (the hub's, or the output dock of the plant that makes it);
  - no node is over its miner rate;
  - power supply is at least demand × (1 + margin); with grid power, (1 + margin) × demand is within the grid's spare
    capacity (a hard check; the spare capacity is an input, so G0 also warns);
  - a power supply is planned at all (a power plant or a grid tie-in);
  - every link is at or below 90% of its capacity;
  - every mode and tier (belts, miners, the water pipes and pumps) is in the unlock basis;
  - every external input a plan draws is declared at its input dock, within the declared rate;
  - no fluid rides a belt, truck, drone or freight wagon.
- **G0 site plan** (`siteplan.py`, after the facilities and plants are laid out):
  - no two slabs overlap;
  - slabs keep a 16 m road between them (warning);
  - no slab covers a resource node it does not mine (outposts only get a warning).
  - `base.py` fixes failures itself. It moves the hub-ring sites to the nearest free spot on a spiral, writes `base-resolved.json` with those positions fixed, and re-plans. base-1 and base-0 each converge in 2 passes.
- **G2 for facilities**:
  - pipes are at or below tier capacity, and a pump sits within every 20 m (Mk1) or 50 m (Mk2) of rise;
  - every generator is fed fuel and water;
  - every storage bay holds at least the minimum buffer, and container ports stay under belt capacity;
  - station docks face their rails or roads;
  - hand-placed items are not in any tile;
  - designer limits hold: generators need Mk2+, train stations and platforms need Mk2+, nuclear needs Mk3.

## 7. Technology level: every plan matches what the save has unlocked

`techlevel.py` turns a tier (plus named MAM research and alternates) into the set of recipes, buildings, belt / pipe / miner tiers, the designer size and the transport modes. Every tool reads it:

| Tool | What `--tier` changes |
|---|---|
| `solve.py` | only unlocked recipes and machines; a clear error when the target is locked (`Heavy Modular Frame: not unlocked at tier 5 (first available at tier 6)`); `--buy A,B` treats parts as delivered from the hub |
| `optimize.py`, `capacity.py` | designer tile size and highest belt tier; candidates with locked belts fail |
| `layout.py` | `spec.maxBelt`: a belt, lift or riser above it is a `tier:` issue (a G2 failure) |
| `masterplan.py` | modes (truck T3, train T6, drone T8), belt tiers priced per tier, miner tier, generators; mixed loads only with the Smart Splitter (MAM) |
| `facility.py` | container Mk1/Mk2, pipe Mk1/Mk2, designer limits (generators Mk2+, train stations Mk2+) |

Unlock rules: tutorial (HUB upgrades) always; milestones at or below the tier; MAM research only when named (`--mam all` or a list); alternates only when named (from hard drives); AWESOME shop items assumed bought.

### Per-tier guide (generated: `techlevel.py <gd> --guide tier-guide.md`)

| Tier | Blueprints | Belt | Pipe | Miner | Power | Transport | Storage | New products (standard recipes) |
|---|---|---|---|---|---|---|---|---|
| 0 | none: hand-build from the DXF plans | Mk1 (60/min) | - | Mk1 | Biomass Burner | belt | Storage Container | Biomass, Cable, Concrete, Copper Ingot, Iron Ingot, Iron Plate, Iron Rod, Screws, Wire |
| 1 | none | Mk1 (60/min) | - | Mk1 | Biomass Burner | belt | Storage Container | |
| 2 | none | Mk2 (120/min) | - | Mk1 | Biomass Burner | belt | Storage Container | Copper Sheet, Modular Frame, Reinforced Iron Plate, Rotor, Smart Plating, Solid Biofuel |
| 3 | none | Mk2 (120/min) | Mk1 | Mk1 | + Coal-Powered Generator | belt, pipe, truck | + Fluid Buffer | Steel Beam, Steel Ingot, Steel Pipe, Versatile Framework |
| 4 | Mk1 32 m tiles | Mk3 (270/min) | Mk1 | Mk2 | Biomass, Coal | belt, pipe, truck | + Industrial Storage Container | Automated Wiring, Encased Industrial Beam, Motor, Stator |
| 5 | Mk1 32 m tiles | Mk4 (480/min) | Mk1 | Mk2 | + Fuel-Powered Generator | belt, pipe, truck | + Industrial Fluid Buffer | Caterium Ingot, Circuit Board, Fuel, Plastic, Rubber, oil products |
| 6 | Mk2 40 m tiles | Mk4 (480/min) | Mk2 | Mk2 | Biomass, Coal, Fuel | belt, pipe, truck, train | as T5 | Adaptive Control Unit, Computer, Heavy Modular Frame, Modular Engine, Turbofuel |
| 7 | Mk2 40 m tiles | Mk5 (780/min) | Mk2 | Mk2 | as T6 | as T6 | as T5 | Aluminium chain, Battery, Crystal Oscillator, High-Speed Connector, AI Limiter, Assembly Director System |
| 8 | Mk2 40 m tiles | Mk5 (780/min) | Mk2 | Mk3 | + Nuclear Power Plant | + drone | as T5 | Cooling System, Fused Modular Frame, Heat Sink, Magnetic Field Generator, nuclear fuel chain |
| 9 | Mk3 48 m tiles | Mk6 (1200/min) | Mk2 | Mk3 | as T8 | as T8 | as T5 | Ballistic Warp Drive, Biochemical Sculptor, Ficsite Trigon, Singularity Cell |

What this means in play:

- **Tiers 0–3 (no designer).** The pipeline still solves, lays out and draws the base, but the output is the DXF and 3D plan to build by hand; tile-bp is skipped. Keep plants small (Mk1/Mk2 belts cap a lane at 60/120 per minute), feed them by belt, and move coal by truck from T3.
- **Tiers 4–5 (Mk1, 32 m).** First blueprints. Tiles are small, so plants get more couplings; storage hubs and outposts tile well. Coal generators (36 m tall) do not fit a 32 m cube: power plants are hand-built from the plan until Mk2.
- **Tiers 6–8 (Mk2, 40 m).** Generators and train stations fit. Trains open long iron and coal links; HMF and computers unlock.
- **Tier 9 (Mk3, 48 m).** Largest tiles and Mk6 belts: fewer couplings and fewer lanes.
- **Scaling out.** Re-run the master plan at the new tier with the existing sites fixed (`factories[].at`); new modes and belt tiers enter the optimisation automatically, and earlier facilities keep their footprint so they can be upgraded in place (belt tier swaps) or duplicated.

## 8. Running it

```sh
GD=references/ficsit-foreman/packages/sf-game-data/data/stable/sf-game-data.json
python3 -I tools/planner/base.py $GD base.json runs/base-1 --blueprints --drawings   # everything below, plus tile-bp (G4) and cad.py (G3) per site and the site plan
# or step by step:
python3 -I tools/planner/masterplan.py $GD base.json runs/base-1      # G0, masterplan.json/.md, plans/<F>.json
python3 -I tools/planner/facility.py $GD runs/base-1/masterplan.json runs/base-1/facilities
python3 -I tools/planner/verify.py --masterplan runs/base-1/masterplan.json gates-G0.json
python3 -I tools/planner/verify.py --facility $GD runs/base-1/facilities/PP-1/layout.json gates.json
python3 -I tools/planner/techlevel.py $GD --tier 6 --guide tier-guide.md
python3 -I tools/planner/cad.py --masterplan runs/base-1/masterplan.json runs/base-1/site-cad   # regional site plan (north up)
```

`base.json`: `name`, `tier`, `mam`, `alternates`, `unlocks` (`"tier"` or `"save"`), `hub` (`[x, y, z]`, `"auto"` or `"none"`), `region {center, radiusM}`, `targets [{item, rate | "max"}]`, `factories [{id, item, buy, at, outputs, overflow, inputs, byproducts, layout, blocks, localNodes, nodes, water}]`, `power {source: plant|grid, generator, site, marginPct, waterConfirmed, tieIn, spareMW, note}`, `topology hub|mixed|direct`, `modes`, `growth`, `minerClock`, `rateStep`, `excludeNodes`, `existing {usedNodes: "exclude"}`. Every key past the v1 set is optional; the full description is in the `masterplan.py` docstring. `base.py` options: `--save <file.sav>` (the unlock basis and the stock check; no output holds its path), `--unlocks <file>`, `--viewer` / `--terrain <viewer-run>` (also the nodes the save mines), `--skip-production` (master plan, facilities, site plan and project only).

## 9. First results (Grass Fields, offline)

| Run | Tier | Targets | Result |
|---|---|---|---|
| base-0 | 3 | RIP 5, MF 2, Concrete 30, Steel Beam 15 per min | 3 outposts, 4 coal generators (300 MW for 224 MW demand), 1 truck link (coal, 1.1 km), the rest Mk1/Mk2 belts. No designer: hand-build plan. |
| base-1 | 6 | HMF 2/min | 5 production sites (HMF, MF, RIP, steel pipe, EIB), 4 outposts, 13 coal generators (975 MW for 821 MW demand), 3 truck links (iron 1.4 km, coal 1.2 and 1.4 km), belts elsewhere, mixing Mk1 and Mk3 belts where that is cheaper. |
| base-1max | 6 | HMF "max" in the region | 8.25 HMF/min, about 2.5 GW of coal power; coal is the binding resource, so the plan avoids trucks and trains (both cost coal or power) and belts everything. |

G0 passes on all three. `base.py --blueprints --drawings` runs the whole chain in about 3 minutes, and every base-1 site passes G1–G4 offline:

| base-1 site | Kind | Size (m) | Mk2 tiles | Machines |
|---|---|---|---|---|
| HUB | storage, 8 bays, 4 truck stations | 264 x 112 x 14 | 21 | 26 |
| PP-1 | 13 coal generators, 975 MW | 264 x 40 x 38 | 7 | 18 (+5 water extractors by hand) |
| OP-01-Ir, OP-10-Li, OP-11-Co, OP-27-Co | outposts (dock pads) | 48–104 x 72–184 | 1–2 each | miners by hand |
| F-HMF, F-MF, F-RIP, F-PIPE, F-EIB | production, 1 floor each | 80–120 x 40–152 x 16 | 6–20 | 4–36 |

Warnings are uncalibrated footprints (truck station, coal generator, miner) and one hand-routed crossing on an outpost. At tier 4–5 (Mk1 designer) generators are marked hand-placed on a blueprinted slab, since a 36 m generator does not fit a 32 m cube.

## 10. Known limits (v1)

- Tile cuts: facility.py keeps buildings, lane ends and station lift points 1–1.5 m clear of every tile edge. Hand-routed runs (terrain collectors and water mains) and hand-placed items (extractors, miners and their poles) are kept out of the tiles, so the blueprint ends in open belt or pipe ends at the slab or pad edge. That costs some space: base-1 PP-1 grows from 200 to 264 m and the hub from 240 × 80 to 264 × 112 m.
- Footprints and ports for the truck station, coal generator and miners are estimated until checked in a community blueprint or in the game (G4 calibration warnings).
- Truck-station fuel input is not fed in the layout; truck fuel is budgeted in the master plan (15 coal/min per truck, drawn at the hub).
- Train and drone docks are drawn with a truck-station footprint as a placeholder; real platform geometry comes next.
- Water is assumed available at the power plant site unless `power.waterConfirmed` is set (warning). Production sites
  take their water at `water.at` (or, without it, at the site, with a warning); the position is not checked against the
  map's water.
- Vehicle build costs are not in the game data and are left out of the BOM. Without them a truck route looks cheaper than a 300 m belt, so vehicle modes have a minimum link length (`minLinkM`, default truck 600 m, train 600 m, drone 300 m).
- The layout engine gives every process step its own row, so small plants with many one-machine steps waste depth (base-0 F-MF: 8 machines in 56 x 184 m, 7 % used). Row sharing is the next layout change.
- Terrain runs (outpost collectors, links between sites) are routed by hand; the model gives the path and length, not the terrain-following geometry.
- Plans know which nodes the save already mines (`existing: {usedNodes: "exclude"}` with a viewer run), but not the save's
  buildings: a plan can still overlap them. The viewer shows both, so check by eye.
- A production site without a layout (`--skip-production`, or a plant waiting for the block route, WP4) is placed in the site
  plan with an estimated footprint (its machines with aisles, × 1.6).

## 11. Project plan and the map

`project.mjs <run> [--save f.sav]` turns a base run into a project, the way a real build is planned:

- **Work packages**: one per site, one per link, one power line (power plant to each site that draws power; one Power Pole Mk.1 and line per 90 m, estimate). Each package carries its building block (what it does, rates), facility (`layout.json`), drawings (`cad/`), blueprints (`bp/`), materials and gates.
- **Materials**: blueprints costed with `bom.mjs` plus hand-placed parts; links from the master plan estimate; sites without blueprints (tier < 4) from the master plan's machine estimate.
- **Stages**: 1 power and its fuel (power plants and the sites that feed them fuel), 2 raw material intake and storage, then production plants by depth (suppliers first). A link is built with the later of its ends. Each stage has its materials, the running total and the power balance after it.
- **Checks**: every material must be makeable at the tier (with `--save`: with what the save has unlocked); with `--save`, each stage's running total against storage, with the time to make what is short at today's net production.

`tools/viewer/plans.mjs <run> <viewer-run>` exports the plan's geometry (machines, slabs, walls, windows, doors, columns, stairs, roofs, belts, pipes, rails, links, power lines) into the viewer's *Plans* tab, where stages can be built up on the map and the shell hidden to look inside.

### Few blueprints (blueprint library)

- Every tile gets a design key in `layout.py` (its content relative to the tile, without names). Tiles with the same key are one blueprint: `tile-bp.mjs` writes it once per site (after checking the generated objects match), and `library.mjs` collects the whole base into `library/` (`B01-Roof-40x40`, …) with the materials of each blueprint (`bom.mjs`) and every placement.
- The optimizer (`optimize.py`) scores materials (`buildcost.py`, raw-resource units), new blueprints (designs not already in the base: facilities first, then plants in order), hand joins, machines, footprint, floor balance and empty tiles. Rule: the cheapest design and any within 8 % of it are acceptable; among those, the fewest new blueprints, then joins and space, win.
- `base.py` checks each plant's chosen design as blueprints (G4) and falls back to the next candidate if it fails.
- base-1 (2026-12-10): 105 tile placements from 68 distinct blueprints (71 before this change), the same materials (+0.7 %), every gate passing offline. The roof tile 40 × 40 is one blueprint placed 20 times. Tiles with machines are still all different: the next step is standard blocks (docs/06), which repeat.
- Known layout bug: when a hall's length is a multiple of the tile size, a bus belt can start inside the 1 m joint gap at a tile cut, or a splitter can sit there, and the joint cannot be built. G4 catches it and `base.py` moves on to the next candidate, but the layout should keep bus ends and splitters 2 m clear of every cut.
- Ground fill: foundations need no support in the game, so filling the ground under a slab is for looks only. `project.mjs --terrain` reports it per site (ground range, foundations) and only adds it to the materials with `--solid-fill`.

