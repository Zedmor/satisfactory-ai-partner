# 18 — Logistics system: the hub module, rail, roads

The logistics system follows docs/13 principle 5 (rail is the backbone and comes first) and principle 3 (scale out
with identical blocks). This document sets the standard designs. The planner builds them (`masterplan.py`, `facility.py`),
and the viewer shows them. Numbers come from the game data (`buildings.json`) unless marked approximate.

## Why a module, and why several floors

- **One design, many places.** The same hub module stands at the central hub, at each district and at each
  construction site. Only the number of storage floors changes, and with it the assortment it carries. Few blueprints
  (principle 4); the module's rail, road and belt connections are the same everywhere.
- **The ground is hilly.** On the test save, no free plot near F1 is flat enough for a 400 m single-row warehouse.
  The only free, flat ground near TRS3 is a plateau of about 230 × 300 m. The
  site gate (`ground.py`) failed every plan with a long, flat footprint: buried up to 44 m at the hub and 76 m at P1. A
  module 160 m long with storage stacked in floors fits the plots that exist.
- **The game makes vertical logistics cheap.** Real multi-storey warehouses (Hong Kong, Singapore, Tokyo: 4–23 floors)
  need ramps or goods lifts, and lifts become bottlenecks. In the game, a conveyor lift carries a full belt through
  a floor hole at the cost of a few parts, so goods move up and down at belt speed. Vehicles stay at
  ground level, as in the "goods lift" type of multi-storey warehouse: trains and trucks dock at L0, and storage sits
  above them.

## The hub module HM-1

One design in four sizes. The building is 40 m wide (one Mk2 tile) and 12 m per level, the logistics floor height of
docs/17. A transfer floor L0 sits under one to three storage floors. Everything comes in on one intake and is sorted
into bays, and payloads leave on one line. `hub.py` lays it out from the items the hub trades.

| Size | Length | Storage floors | Bays | Use |
|---|---|---|---|---|
| S | 120 m (3 tiles) | 1 | 8 | small district depot |
| M | 160 m (4 tiles) | 1 | 12 | district depot: the items a district takes and makes |
| L | 160 m | 2 | 24 | the central hub (L1: 20 item bays, 3 spare, the overflow bay) |
| XL | 160 m | 3 | 36 | the central hub at tier 8–9 |

`"hubModule": {"standard": "HM-1", "size": "auto"}` in base.json takes the smallest size with one bay per item plus the
overflow bay. A bay holds one item in two Industrial Storage Containers (2 × 48 slots, for example 48,000 Concrete). A
module grows in place: remove the roof, add a storage floor, put the roof back. It keeps trading while it grows
(principle 11). A hub that needs more than 36 bays gets a second module, not a longer building. A construction yard
(YD-1) stays a station with mixed containers at its platforms. It is not a module.

### Plan (as built, north up)

```
 N  ═══════════════════ district road, 2 × 8 m ════════════════════════════     joins the service road at both ends
    → → → → → → → → → service road, one way west to east, 8 m → → → → → → →
           [TS-1 load] [TS-2 unload] [TS-3]  [TS-4]                              truck court; TS-3, TS-4 reserved
 ┌──┐┌─────────────────────────────────────────────────────────────────────┐
 │st││ L0 transfer floor; L1, L2 storage floors above; roof at 36 m          │    building 160 × 40 m
 │  ││ storage floor: 2 rows of 6 bays, sort lines along the long walls      │    stair tower outside the west wall
 └──┘└─────────────────────────────────────────────────────────────────────┘
    ▌[ST]═[FP-1 unload]═[FP-2 load]═[FP-3]═[FP-4]════ rear locomotive ═════ ←    siding (dead end west), spur from the east
 S                            rail apron (foundations)
```

The planner draws the module with the rail on its north side. Blueprints are built mirrored north–south (tile-bp), so on
the ground the rail is on the south side and the trucks on the north, as above. From south to north, the pad holds:

- the rail apron, 20 m south of the siding;
- the siding, 20 m south of the building, with the train station at its west end. The buffer stop is at the west end,
  the platforms run east of the station, and the entry is at the east end. `hubModule.railEntry: "west"` turns this
  round: the station and buffer stop at the east end, the entry at the west. L1 does that, because its spur comes from
  J-T3 in the south-west and the plateau's east side falls away;
- at the siding's west end, the AWESOME Sink at the overflow's end (16 × 13 m), on a Power Switch;
- the building, 40 m deep;
- the truck court, 25 m;
- the service road, 8 m;
- the district road, 16 m.

The pad is about 184 × 130 m. The site gate checks the whole pad, not only the building.

**Blueprints.** The building is cut into Mk2 designer tiles, 40 × 40 m and one level high (5 × 5 × 4 foundations).
Size L has 4 tiles per level for L0, L1, L2 and the roof, plus a stair-tower tile per level. Every tile fits the
designer (offline check: 0 m overshoot), and identical tiles share a file: L has 14 files. The stair tiles are empty
until Modern Catwalks and Modern Railing are bought. The ASSEMBLED file holds the whole building in one blueprint
(168 × 40 × 40 m). That is larger than any designer, and placing it in the game is untested (docs/07).

### Section (looking east)

```
 z 36   ─────────────── roof ───────────────
 z 24   │ L2 storage: sort line · row A · aisle (payload line) · row B · sort line │
 z 12   │ L1 storage: the same                                                      │   belts at z 5 above each floor
 z 0    │ L0 transfer: intake line (z 5), payload line and dock lanes (z 8)          │   [truck stations] north
        [freight platforms] south, on the siding
```

### How goods move

- **Intake.** All of these feed the L0 intake line, a mixed belt at z 5:
  - the collector belts of nearby plants, at the west wall (up to 3);
  - the unload platforms, through the south wall;
  - the unload truck stations, through the north wall.

  The line runs west and rises at the west end to L1's sort line. Only the belts between the docks and the wall are
  built by hand; the rest is in the blueprints.
- **Sorting.** Each storage floor has a sort line. It runs along one long wall, across the east end and back along the
  other wall, past every container. On the line, a sorter (a Smart Splitter) sits at each container. Its side output
  takes the bay's item, and straight on is overflow.
  - The belts run at the containers' upper ports (z 5), so a floor needs no lifts.
  - What no bay takes rises at the west end to the next floor. On the top floor it passes the overflow bay (mixed),
    whose two sorters take anything (Any on the side, Overflow straight on). It then leaves through the rail-side wall
    and drops by a lift to the AWESOME Sink on the apron. The sink sits behind a Power Switch: open it and the overflow bay
    fills, and then the intake backs up to the plants' docks. With no sink in the basis (`hubModule.sink: false`), the
    line ends in the overflow bay.
  - The blueprint writes every sorter with no item. **Set each bay's item in the game**; the bay signs name it. Until
    a bay's item is set, everything goes on to the overflow bay.
- **Payloads.** A bay's two containers feed a merger and a gate onto the floor's payload line, which runs along the
  aisle.
  - Payload lines go down floor by floor through lifts at the ends to L0's payload line (z 8).
  - The L0 line runs east past the load docks. A router at each load dock but the last sends the payload into that
    dock's lane, and the last lane is the line's end.
  - Gates and routers are Smart Splitters, closed in the blueprint (every output None). Open them by hand (Any), or
    swap them for FicsIt-Networks Codeable Splitters in the same place (WCS-1).
- **Floor holes.** The lifts between floors pass through Conveyor Lift Floor Holes. These come from the AWESOME Shop
  (1 coupon) and are not on the save yet. L1 lists them in `plannedUnlocks`.
- **Cars are directional.** A platform either loads or unloads. A train of one locomotive and four cars has, for
  example, two cars that unload at the hub and two that load there. At the far station it is the other way round
  (`masterplan.py`, directional cars). Day one builds one platform per direction; FP-3 and FP-4 are reserved.
- **Trucks need fuel.** For now, fuel each truck station's fuel input by hand from a container of coal or packaged fuel
  beside it. A fuel bay on the payload line comes later.

### Rail

- **Main line:** double track, one track per direction, block signals every 400 m (Railway Signalling, P0).
- **Siding:** each module has a dead-end siding with the station at its far end. It is long enough for the station,
  four platforms and a rear locomotive.
  - Trains are bi-directional (a locomotive at each end): they run in, dock and run out the way they came.
  - There is an entry signal at the turnout. No train stands on the main line.
  - A dead end needs one turnout and fits a hilltop pad; a through siding would need a second spur down the hill.
- **Trains:** one locomotive and up to 4 cars, the length of a module's platforms. Four cars carry 128 stacks a trip.
  More traffic means more trains on the same track (principle 8), not longer trains. Longer trains are only for direct
  bulk lines (principle 6), at stations built for them.
- **Grades:** the game builds rails up to about 20°. Trains slow on climbs, so keep freight grades at 10 % (6°) or
  less (`rail.maxGrade`). Use a second locomotive for four loaded cars on a long climb. Stations and turnouts are
  level.
- **Routing:** `route.py` finds the shortest buildable route across the save's terrain. The route may stand above the
  ground (foundations, pillars) but never below it. It stays within the grade, avoids the save's buildings, and crosses
  belts and rails on flyovers.
  - The master plan routes `rail.forcedLinks` with it when `--existing` is given. The routed length replaces the
    straight estimate.
  - The viewer draws the track bed and a pillar every 16 m where the track stands more than 1.5 m above the ground.
- **Reuse:** the save's existing lines are trunk segments as they are (`rail.existingLinks`, cost zero). They are
  TRS3–J-T3–TRS4, 861 m, single track, z 81–108, and TRS1–TRS2, 751 m. They are doubled later, beside the old track
  (principle 11).

### Roads and trucks

- Trucks do the last mile, to sites off the trunk and to small flows. They leave from the truck stations of the nearest
  module: there is no separate truck depot. Every module's truck court is a depot.
- Each module has a **one-way service road** along its truck court. It joins the **district road** (two lanes, 2 × 8 m
  foundations) at both ends, so trucks never turn round in front of the docks.
- Roads cross the rail only on bridges (vehicles and trains collide). The district road passes under or over the main
  line at the module's end.
- Truck routes are recorded once along the road. A road is a strip of foundations with ramps kept gentle; the
  terrain cannot be dug.
- **Roads are routed on the terrain** (`route.py`, as for the rail spurs). A road leaves the module at the district
  road's west end and heads west. It goes around the save's buildings and the plan's own sites, and stays within
  `roads.maxGrade` (15 %).
  - A gorge narrower than about 160 m costs extra (`roads.gorgeCost`), so the road goes round one when the way round is
    short and bridges it otherwise. Foundations need no support, so a high road is buildable.
  - Every rail, belt, pipe or hypertube the road crosses is listed with its place, and shown on the map as a red
    marker. A rail needs a road bridge over the track; a belt passes over the road on supports, at least 5 m clear.
  - The road is one 8 m lane of 1 m foundations (two lanes when several trucks share it), in the link's materials.
- **L1's truck road** (HUB → Y-P3) is 1.43 km. `roads.gorgeCost` 3 sends it round the gorge south of F1 instead of
  over it, and Y-P3 moved west to (365, −265). It now crosses only the reserved corridor R-12 (408, −1081), a future
  track, and stands at most 20 m above the ground. The first road was 1.06 km: it stood 45 m above the gorge and crossed
  L-01, the hub spur twice, the save's hypertube and two of its belts. The design agent found the new one (docs/22).
  | one of F1's belts | 661, −664 | the belt over the road |

  The two rail bridges are about 115 m apart. Any road from the hub to the south-west must cross the TRS2–TRS3–TRS4
  line once. The spur crossing could be saved by an exit at the east end, but that road would cross the spur's east
  approach instead.

### Power

From the game data: train station 50 MW, freight platform 50 MW, truck station 20 MW; containers draw nothing.

| Fit-out | MW |
|---|---|
| Day one: station, 2 platforms, 2 truck stations | 190 |
| Full: station, 4 platforms, 4 truck stations | 330 |

The module takes power from the grid at the west wall. The rail is powered through the station. Lights and the WCS
computer are wired by hand.

## Picking and dispatch: the smart warehouse

A building kit is small when counted in stacks. P1's kit is 25 stacks and P3's is 28, so either fits in one freight
car (32 slots) or one truck (48 slots). One vehicle carries a whole kit, mixed. The work is filling it with the right
stacks and taking them out at the far end.

What the game has (1.2 game data; "save" = unlocked on the test save):

| Part | What it does | Unlock | Save |
|---|---|---|---|
| Smart Splitter | one filter per output: an item, Any, Any Undefined, Overflow or None | MAM Caterium | yes |
| Programmable Splitter | several items per output | MAM Caterium (100 AI Limiter, 50 Computer, 50 Heavy Modular Frame) | no |
| Priority Merger | takes one input first (the overflow return before new goods) | MAM Material Resonance Screening | no |
| Conveyor Throughput Monitor | shows a belt's rate; no control | AWESOME Shop | — |
| Timetable docking rules | per stop: load only / unload only these items; leave when fully loaded or unloaded, or after a time | trains | yes |
| Freight platform | 48-slot buffer; loads or unloads the car beside it; Empty Platform as a spacer | tier 6 | yes |
| Truck station | 48-slot buffer; loads or unloads everything, no item filters | tier 3 | yes |
| Drone port | small mixed loads by air | tier 8 | no |
| Dimensional Depot | uploaders put items in a shared store and the build gun builds from it anywhere: 15 to 240/min per uploader, 1 to 5 stacks per item with upgrades | MAM Alien Technology (1 Mercer Sphere, 11 SAM Fluctuators) | no |
| AWESOME Sink | takes overflow for coupons | tier 2 | yes |

The game has no item counters and no logic: nothing dispatches an exact quantity by itself. Quantity comes from capacity
(slots and containers), from the player, or from a mod.

Four ways to run it, from now to later:

1. **Pull, for plant flows (now).** A destination keeps bays sized to its need (30–60 minutes). The mixed train brings
   every item it serves. At the destination the stop's "unload only" lists that site's items, and Smart Splitters sort
   them into its bays. When a bay is full it backs up, its item stays in the car and rides back. The bay sizes are the
   order (kanban, real world: min/max stock). It is coarse, a container at a time: right for plant inputs, too coarse for kits.
2. **Pick list, for building kits (now).** The planner prints each kit in stacks per bay (`project.mjs`). The player
   picks the stacks into the module's kit box: a freight platform kept for kits, or the dispatch truck station. That
   takes a few minutes for 25 stacks. The next train or truck takes the whole kit, and the yard unloads it into its
   containers. It is exact to the stack.
3. **Dimensional Depot, so kits don't travel (next research).** The hub module gets one uploader per building material on
   its dispatch line, and the builder builds from the depot anywhere. At full upgrades it holds 5 stacks per item: P1's
   whole kit except 134 Steel Beam, and P3's whole kit. It refills at up to 240/min per uploader while you build. Yards
   then carry only plant inputs and outputs.
4. **Programmed, "BOM in, kit out" (mod).** FicsIt-Networks 1.3.0 supports game 1.2 (released 6 Dec 2026). A Lua
   computer at the hub holds the order queue (a BOM and a destination), reads the bays, opens Codeable Splitters until
   the exact counts have passed, then sends the train. The planner would write the order from the project BOM. It is a
   mod, so every player needs it, and its train-control calls must be checked for the installed version. The save
   already runs mods; Ficsit Remote Monitoring among them can read live stock, trains and power for the stock check.
   Its web server runs on the game PC, so keep it reachable from that machine only.

For the module this means three things. L0 has a load platform and a load truck station on the payload line, with a
router at each lane. The top floor keeps room for depot uploaders. The routers become Programmable or Codeable Splitters
once those are available.

## Warehouse control with FicsIt-Networks (WCS-1)

This section covers the warehouse as a program: one mixed belt in, sorted storage, and a BOM payload out to the site that
asked for it. It uses the FicsIt-Networks mod (FIN 1.3.0, released 6 Dec 2026 for game 1.2), which adds Lua computers,
code-driven splitters and mergers, screens, control panels and an HTTP card. The API names here come from the FIN docs.
They are the development docs, so check every one against the installed version.

```
mixed inbound belt ─▶ sort line: a Smart Splitter per container ─▶ bays (two containers each)
                        └─ overflow ─▶ overflow bay ─▶ back onto the sort line
bay ─▶ gate: a Codeable Splitter per bay, releases exactly N ─▶ payload line (mixed)
payload line ─▶ router: Codeable Splitters ─▶ lane: truck station for site A | site B | kit platform (train)
controller (Computer Case, Lua): orders ─▶ gates ─▶ router ─▶ vehicle; the board shows queue, picks, stock, vehicles
```

**What FIN gives us**

| Part | Use here |
|---|---|
| Codeable Splitter | 1 input, 3 outputs; `transferItem(output)` moves one item, and nothing passes without code. So it works as a gate that counts. Signals `ItemRequest`, `ItemOutputted`. |
| Codeable Merger | 3 inputs, 1 output; `transferItem(input)`: picks which bay feeds the payload line |
| Inventory | `itemCount`, `getStack`, `size`: reads a bay's stock. FIN warns not to open a container's UI while code reads it. |
| Train, TimeTable | `newTimeTable`, `addStop(index, station, ruleSet)`, `setStops`, `setCurrentStop`, `setSelfDriving`: sends a train anywhere |
| TrainDockingRuleSet | `setLoadFilters`, `setUnloadFilters`, `definition` (0 load once, 1 fully), `duration`: the item filters of each stop |
| Freight platform (TrainPlatformCargo) | `isInLoadMode`, `fullLoad`, `fullUnload`, flows |
| Truck (WheeledVehicle) | fuel and storage inventories. FIN 1.3.0 removed the truck target-list system for game 1.2, so code cannot reroute a truck. |
| Network Card, Network Router | messages between computers (7 plain values per message) |
| Wireless Access Point | messages between sites over Radar Towers (MAM Radar Technology; not on the save) |
| Internet Card | `request(url, method, body, "Content-Type", ...)` returns a Future: HTTP from the game |
| Large Screen, GPU T1, Screen Driver | the board's display |
| Large Control Panel and modules | Button, Lever, Potentiometer, Display, Text Display; Indicator Pole; Speakers; Vehicle Scanner |

**Dispatch**

- **Trucks:** one recorded route per destination (hub → site → hub), running in a loop. The controller dispatches by
  filling that destination's truck station, and the truck takes the whole payload on its next call. A payload of more
  than 48 stacks goes in several trips; the controller stages the next part once the station is empty.
- **Trains:** the controller writes the timetable: the hub's kit platform with load filters for the kit items, then the
  site's yard with unload filters for the same items, then back to the hub. Then it starts the train. A train is the
  only vehicle FIN can send anywhere, so sites on the trunk get trains on demand. Sites off the trunk get a truck loop
  from the nearest module.

**Orders: programming the warehouse**

- An order is `{id, to, lane, items: {item: count}, priority}`. It comes from the planner (`project.mjs`: the kit of each
  stage) or from the board.
- There are two ways in. **Files:** the planner writes `orders.json` into the controller drive's folder
  (`%LOCALAPPDATA%\FactoryGame\Saved\SaveGames\Computers\<drive UUID>\`), with no network at all. **HTTP:** the Internet
  Card polls a local order server for orders and posts status (stock, picks, vehicles), and the viewer shows it.
  That server is not built yet. When it is, it binds 127.0.0.1 on the game PC, like the viewer; from another machine,
  use an SSH tunnel.
- The controller runs each order in steps:
  1. Check stock (sum `itemCount` over the bay's containers) and reserve it.
  2. Open the gates in parallel and count each `transferItem`.
  3. Stage the payload in the lane, dispatch it and log it.
  4. If stock is short, send what there is, keep the rest as a backorder, and show it red on the board.
- **Site controllers (later):** a yard's computer reads its containers and asks for the kit minus what it has. That
  is pull with exact numbers. Sites talk by Network Card over cable, by Wireless Access Points, or through the order server.

**The board** (control room on L0 of each module)

- A Large Screen with an order queue, pick progress per item (needed and sent), bay stock against its min and max, and
  the vehicles.
- A Large Control Panel with one Button ("release") and one Text Display per lane, a Lever to pause dispatch, and a
  Potentiometer to scroll orders.
- An Indicator Pole over each bay, showing its stock state and "picking".

**Design rules**

- Smart Splitters do the bulk inbound sorting: no code, full belt speed. Code runs only where counts matter, at the
  gates and the router. A Lua handler per item at belt speed is the limit to test.
- Gates fail closed: if the computer stops, nothing leaves, and inbound sorting goes on.
- Every FIN component takes the bay's sign name (`ST-101 GATE`, `ST-101 A`), so the program finds it by nickname. The
  planner writes the name map.

**Tests first, in a scratch save** (as docs/07: nothing is calibrated until it is tested in the game; the plan and its
results table are in [docs/19](19-wcs-tests.md))

1. FIN 1.3.0 loads with the save's mods (Factory Props, FactorySpawner, Ficsit Remote Monitoring, Structural Solutions).
2. Gate: container → Codeable Splitter → truck station. Release exactly 200 items and check the count. With the
   computer off, nothing passes (`tools/wcs/lua/gate-test.lua`).
3. Rate: items per second through one gate, and through 12 gates at once.
4. Train: write a timetable with load and unload filters, dispatch it, and check that the filters apply.
5. Drive folder: a file written from outside the game is readable in the game.
6. Internet Card: a GET to a local URL from the game.

## The network on the map

The whole region's network (regions, hub boxes, branches and the signalling standard for single and double track) is
planned in L2, docs/23. This section is the idea behind it.

The best design for this map is **hub and spoke on one rail trunk**. A real-world distribution network has one national
distribution centre, regional depots, and direct lanes for full loads; this is the same thing.

- **One central hub** beside F1 and the future production district (P7): a full module, the only place where the base's
  many small flows meet.
- **One module per district** that trades by rail. It is the only door of its district: every plant's output docks feed
  its single intake, and everything the district takes arrives there.
- **The trunk:** a double-track line from district to district, with each module on its own siding. The existing
  TRS3–TRS4 line is its first segment.
- **Milk-run trains** (1 locomotive and 4 cars) between the hub and each module. The controller sends them, carrying
  kits, inputs and returns.
- **Direct trains for the few big flows**, at their own platforms (principle 6). Ore and ingots that are big enough go
  plant to plant and skip the hub.
- **Trucks only off the trunk:** a loop from the nearest module's truck court to a site that has no station.
- **The Dimensional Depot, once researched,** carries the building materials to every construction site, so yards
  shrink to plant inputs and outputs.

```
 y −1100   TRS1 ════ TRS2 ═ (link, 270 m) ═ TRS3 · F1 ─ CENTRAL HUB (plateau 1020, −1030)       [P7 district beside it]
                                              ║
 y −350                                       ╚═══ TRS4 (1330, −345)
                                                      ║
 y −100..85     P3 power (526, −89) ┄┄ truck ┄┄    EAST TOWN (P5: 1201..1249, −70..85) ══ S-CU5 (1499, 80) ══ S-SI5 (1901, −140)
                                                      ║
 y 500                                             ALUMINIUM DISTRICT (P1 1061, 505 · P4 1169, 515)
                                                      ║
 y 1000                                            NITROGEN / ACCELERATORS (P9, about 850, 1000)
```

### How many modules

| Place | Module | Built in |
|---|---|---|
| Central hub, plateau east of TRS3 | L (24 bays), grows to XL (36) | L1 |
| Central hub, second module beside the first | L or XL, when the base trades more than 36 items (tier 8–9 parts); its plot is reserved south of the first module's rail apron | P7–P10 |
| Aluminium district (P1, P4) | yard for P1's build, then an M module (12 bays) | P1 → P4 |
| East town (P5) | yard, then S or M | P5 |
| Nitrogen and accelerators (P9) | yard, then S or M | P9 |
| Power station 2 (P3) | yard only, reached by truck; it trades nothing once built (oil comes by pipe) | P3 |

So **five modules stand by phase 4**: two large ones at the centre and three small or medium ones in the districts. Yards come and
go with construction. A district gets its own module only when it trades by rail. A site with a single big flow gets a
direct station instead.

### The single intake

Every plant, whatever it makes, delivers on one mixed belt into its module's intake, and the module sorts and stores
everything. Plants can then be built, changed and retired without touching the warehouse (principle 11). The rules:

- **A plant's output docks merge onto its collector belt** (one belt per plant or per row of plants), and collector
  belts merge into the module's intake line at its belt dock. Each plant keeps its own output buffer (principle 2), so a
  hub stop does not stop the plant at once.
- **An intake is one belt.** The intake and sort lines are built at the best belt the save has (`hubModule.intakeTier:
  "top"`, the default), so plants and items join without a rebuild. The planner sums the flows on it and opens a second
  intake (on the next floor's sort line) when the sum passes 80 % of that belt.
- **The intake never jams.** An item whose bay is full goes on to the overflow bay. When the overflow bay is full too,
  the line runs on to an AWESOME Sink, so one full bay never stops every plant behind it. The board counts what is sunk
  and shows it red.
- **A second module chains on.** `hubModule.expansion: "rail"` (the default) reserves the plot of a second module: the
  same module mirrored about the rail apron's outer edge, with its siding 40 m from the first and one throat for both.
  Every planned route keeps off it, and G0 warns if a link crosses it. When the second module is built, the first
  module's overflow line goes to its intake instead of the sink, and the second module's overflow goes to the sink.
- **A new item gets a bay before its plant starts:** the plant's output names its consumer (principle 1), and here that
  means a free bay in the module. The board shows free bays.

## Siting (test save)

`studies/find-site.py` lists free plots near a point. A free plot has none of the save's buildings, belts, pipes, rails
or hypertubes under it, no resource node within 10 m and no lake within 60 m. The tool ranks plots by the ground's spread
under them, and sets the floor at the ground's 95th percentile, so the floor stands above the ground and is never
buried. The terrain is approximate, so check a plot in the game before building on it.

| Plot | Pad (m) | Floor z | Ground | Note |
|---|---|---|---|---|
| Plateau east of TRS3, the hub module at 1020, −1030 | 184 × 130 (the whole pad) | 138 | 125–138 | Best near F1. The spur leaves the TRS3–TRS4 line at J-T3 (892, −791, rail z 108) and climbs 30 m. Routed (route.py): 317 m at 9.5 %, tightest curve about 20 m, at most 7 m above the ground, no crossings. |
| 808, −652 (north–south) | 112 × 176 | 130 | 113–132 | 40 m above the line at 971, −649 |
| Along the line itself (TRS3–TRS4) | — | — | hilly, 80–160 | no free pad of 200 × 120 m within 450 m |

The F1 collector belt to the plateau module is about 480 m long and climbs about 43 m, through lifts at the west wall.

The construction yards (YD-1) for P1 and P3 need the same pads, at their sites (moved with find-site: Y-P1 to 942, 432 and
Y-P3 to 534, −188, then to 365, −265 for the truck road). Every plant does too: the site gate
failed P1's block, which is buried up to 76 m. The layout optimizer can already stack production floors
(`layout.py` floors, stair tower, lift floor holes). On hilly ground it should prefer more floors and a smaller
footprint.

## What the planner does

Done:

1. `hubModule` in base.json: `{"standard": "HM-1", "size": "auto" | "S" | "M" | "L" | "XL"}` puts the module at the HUB
   site. `hub.py` lays it out (called by `facility.py`):
   - L0 with the intake and payload lines;
   - the storage floors with their sort lines, sorters, gates and the overflow bay;
   - the stair tower, the shell, the roof and the tiles;
   - the site works (siding, station, platforms, truck stations, roads), built by hand.

   It warns when the Smart Splitter, the Industrial Storage Container or the Conveyor Lift Floor Hole is missing.
2. tile-bp writes the Smart Splitters with their sort rules (overflow, any, none). The item and index paths are
   estimated, so check one sorter in the game before relying on them.
3. Siting: the G0 site gate checks the module's whole pad (`facility.worldPad`) against the terrain and the save's
   buildings, and `find-site.py` finds plots.
4. Rail: the trunk is a spanning tree.
   - It starts from the save's lines (`rail.existingLinks`, cost zero) and then the forced spurs (`rail.forcedLinks`, with
     a direction at each end).
   - With `--existing`, `route.py` routes the spurs across the terrain. Set `rail.route: "all"` to route every new segment.
   - G0 warns at grades over `rail.maxGrade`, curves under `rail.minRadiusM` and routes that cut into the ground.
   - A spur to a hub module ends at its siding's open end (`"toAt": "module"`). It keeps off the module's pad and the
     reserved plot. `via` waypoints (`[[x, y], ...]`) pin a sweep that the search alone would not find: L1's R-03 goes round
     (795, -920) so it can climb 30 m at 10 % into the siding's west end.
5. Viewer: the Plans tab shows the module's floors, shell and roof. It also shows the site works (aprons, court, roads,
   the siding with its platforms and the reserved docks in outline) and the routed spur on its track bed and pillars.
   `shot.mjs` takes `caz`, `cel` and `cd` (camera azimuth, elevation and distance) to frame a site.

6. Roads: truck links are routed on the terrain from the module's road exit, with their crossings (see Roads and
   trucks). Options: `roads.maxGrade` (0.15), `roads.minRadiusM` (12), `roads.gorgeCost` (1.0) and `roads.route`
   (false keeps the straight estimate).
7. Belts into a hub module are routed on the terrain too, to the west wall, with their crossings. `beltRoutes.route: "all"`
   routes every belt link. A source's `collectorAt` (base.json `sources`) is where its collector belt starts: the edge of
   the plant where its docks' belts merge. From F1's middle no route gets out past its buildings.
   A source's `collector` makes it one belt (the collector line): `docks` (where each item waits: the save's container,
   else the machines that make it; `studies/source-docks.mjs <save> <base.json> --source F1 --write` fills them in) and
   `joins` (other sources whose belt to the hub merges onto it at their output dock instead). The line starts at the far
   dock, passes every dock (a merger at each; the order is the shortest path to the head) and goes on to the hub. The
   link carries the sum of the items, its tier is sized for it, and the line's belt, poles and mergers are in its
   materials. Inside the plant the line is a straight estimate: lay it by hand.
8. Only linked docks are built: a truck station loads or unloads for a truck link, the others are reserved. The HUB
   package costs the site works (foundations, siding track, belts and lifts at the docks) and the hand-placed docks; the
   link packages no longer count the hub's end of a link a second time.

9. Overflow and growth: the overflow bay's sorters (Any, Overflow) and the line on to an AWESOME Sink on a Power
   Switch. G0 counts the sink as a switched load: the plan must fit the supply with the sink on, and keep its margin with
   it off, with a warning when the sink eats into the margin. The plot of a second module is reserved. The intake is
   sized for the best belt.

To do: a fuel bay for the truck stations; the second intake when one belt is not enough; the second module itself
(its own item list, the overflow chained to its intake); and the WCS controller, after the docs/19 tests.
