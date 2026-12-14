# 21 — The hub: what to buy before you build it

This is the checklist for the central hub: the hub module HM-1, size L, on the plateau east of TRS3 (docs/15 step 1.2,
docs/18). It was checked against the "test" save of 2026-12-10 08:28 UTC. The save holds 46 FICSIT Coupons, which is
enough for everything below. docs/20 has the full list for every plan.

## Already unlocked: nothing to buy

- Train Station, Freight Platform, Truck Station, rail track.
- Industrial Storage Container, Smart Splitter (MAM Caterium), Conveyor Merger.
- AWESOME Sink (tier 2) and Power Switch (MAM): the overflow's end.
- Belts and lifts up to Mk4, FICSIT foundations and walls, power poles and lines.
- Ladders (AWESOME Shop, already bought).

## 1. Must buy: the hub cannot be built as planned without it

| Buy | Where | Cost | Why |
|---|---|---|---|
| **Conveyor Lift Floor Hole** | AWESOME Shop | 1 coupon | The intake, sort and payload lines rise and fall between floors through floor holes. Without it the floor blueprints are class-locked and the game does not place them. |

## 2. Needed for L1's rail, not for the building

| Buy | Where | Cost | Why |
|---|---|---|---|
| Railway Signalling | HUB milestone, tier 6 | 50 Computer, 400 Steel Pipe, 1,000 Copper Sheet | Block signals on L1's new double track and the entry signal at the hub's siding. One train (T-1) runs without signals, so the hub can open first; buy this before a second train runs. |

## 3. Strongly recommended: these make the hub workable

| Buy | Coupons | Without it |
|---|---|---|
| Label Sign Bundle | 2 | No bay signs. You set the item on 46 sorters by hand, and the signs say which item goes where. Without them, read each bay's item in the viewer (Plans tab, HUB) or on the drawings. **The signs need Quartz Crystal:** 4 each, so 96 for the 24 bay signs. Do the Quartz research and make the crystals first ("Quartz" below). |
| Modern Catwalks | 5 | No stair tower to the storage floors (9 flights): build ladders or stairs by hand. |
| Modern Railing | 1 | As above: the stair tower needs both. |
| Gates | 5 | The 3 doors (one per floor, onto the stair tower) stay open doorways. |

## 4. Optional: looks only

| Buy | Coupons | What changes on the hub |
|---|---|---|
| Concrete Wall Material | 3 | Concrete walls instead of FICSIT walls. With Windowed Walls and Gates, the windows and doors are concrete too. |
| Windowed Walls | 6 | The window bands, instead of solid panels. **They need Silica:** about 2 a panel, so about 206 for the 103 panels ("Quartz" below). |
| Steel Wall Material | 5 | Steel bands instead of the orange FICSIT 8x1. |
| Concrete Foundation Material | 3 | Concrete floors and roof. |
| Metal Pillar Set | 2 | 150 columns along the walls. The floors stand without them. |
| Structural Beam Pack | 4 | 117 facade frame beams. |
| Indoor Lighting | 3 | 24 ceiling lights. |

## Totals

| Group | Coupons |
|---|---|
| 1. Must | 1 |
| 1 + 3. Must and recommended | 14 |
| Everything (1, 3 and 4) | 40 of the 46 on hand |

Not needed for the hub now:

- **FicsIt-Networks:** later, to swap the closed gates and the router for Codeable Splitters (docs/18 WCS-1, docs/19).
  Until then, open them by hand.
- **Petroleum Power and Pipeline Engineering Mk.2:** P3 and P4 need them.
- **FICSIT Roofs:** the planner does not use roof pieces yet.

## Connections: what comes in and goes out

Checked on the L1 run of 2026-12-11. Belts and the truck road are routed on the save's approximate terrain (`route.py`).
"Straight" means the length is a straight-line estimate, not yet routed. As built, the rail side of the hub is south and
the truck side north; the road and the belt reach it from the west.

| Link | What | From → to | Length | Route | Crossings | What to build |
|---|---|---|---|---|---|---|
| L-01 | the one belt in, 1 x Mk3 (44 % used): F1's 19 items (Computer included) and F1X's Concrete, 119/min | F1 → HUB west wall (940, -1016) | 253 m from the head, plus 1,311 m inside F1 | routed from F1's collector head at its north-east edge (740, -940); inside F1 a straight estimate past the docks | the save's belt at (754, -968) | one collector line past F1's 17 docks and F1X's output dock, a merger at each (see below); then the belt on poles, over or under the save's belt with lifts |
| L-03 | train in: Aluminum Casing, Alclad Sheet | Y-P1 → HUB, unloads at FP-1 | 2,308 m | over the trunk | — | train T-1 (2 cars), shared with L-04 |
| L-04 | train out: building materials, 14 items | HUB, loads at FP-2 → Y-P1 | 2,308 m | over the trunk | — | as L-03 |
| R-03 | rail spur, double track | junction J-T3 on the save's TRS3–TRS4 line → the **west** end of the hub's siding (924, -990) | 318 m | routed round the via point (795, -920): 9.4 % on average, 10 % at the steepest (the limit), tightest curve 19.8 m, up to 26 m above the ground (pillars for most of it) | none. It leaves J-T3 beside the save's line (9 m from it at the closest) and passes about 10 m east of TRS3's station | turnout at J-T3, 2 block signals, pillars |
| R-02, R-09, R-04, R-05, R-11 | the trunk to Y-P1 | J-T3 → TRS4 → Y-P1 | 683 m (the save's single track) + 1,306 m new double track | **straight** for the new segments | not checked | lay by hand; route them first (`rail.route: "all"`) |
| L-05 | truck out: building materials, 14 items | HUB, loads at TS-1 → Y-P3 (365, -265) | 1,432 m | routed west from the hub, north and west of F1, then south (`roads.gorgeCost` 3: round the gorge, not over it): grade up to 15 %, at most 20 m above the ground, 136 m of it more than 8 m up | the reserved corridor R-12 at (408, -1081), a future track: leave a road bridge's room. No belt, spur or save line | 180 foundations, one 8 m lane |
| PL-HUB | power: the docks, and the sink's 30 MW behind its switch | the grid tie-in (640, -850) → the hub's power port (930, -1020) | 421 m | straight | not checked | 5 poles and lines |

**The F1 collector line.** One belt runs through F1 past every dock and takes each dock's output on through a merger.
It then picks up F1X's Concrete and leaves at the head for the hub, so the hub has a single intake to look after. The
docks are the save's storage containers that hold each item. Where none exists yet (Plastic, Modular Frame, Reinforced Iron
Plate, Rotor, Iron Rod, Cable, Concrete, Computer), it is the P0 dock to place at the machines that make the item
(`studies/source-docks.mjs` lists them). In order along the line, with the load after each dock:

| # | Dock | Items | Load after (/min) |
|---|---|---|---|
| 1 | STO9 (598, -817) | Iron Plate, Wire | 5.6 |
| 2 | STO10 (630, -750) | Steel Beam | 15.3 |
| 3 | STO13 (628, -704) | Rubber | 18.6 |
| 4 | STO15 (631, -700) | Copper Sheet | 26.9 |
| 5 | REF7, REF8 (638, -694): place | Plastic | 28.9 |
| 6 | STO12 (693, -741) | Steel Pipe | 31.7 |
| 7 | ASM18 (722, -813): place | Rotor | 32.0 |
| 8 | ASM17 (735, -827): place | Reinforced Iron Plate | 34.2 |
| 9 | CON27/28/37/41/42/53 (682, -839): place | Iron Rod | 35.4 |
| 10 | ASM7, ASM10 (660, -875): place | Modular Frame | 35.8 |
| 11 | CON10/13/14/15 (603, -987): place | Cable | 38.0 |
| 12 | STO2 (544, -987) | Quickwire | 41.3 |
| 13 | CON1-CON4 (608, -1062): place | Concrete | 49.3 |
| 14 | F1X's output dock (696, -1004) | Concrete | 79.3 |
| 15 | STO3 (678, -944) | Encased Industrial Beam | 81.4 |
| 16 | MFR4 (678, -908): place | Computer | 82.4 |
| 17 | STO4 (694, -919) | Motor, Copper Ingot | 104.0 |
| 18 | IST2 (762, -906) | Coal | 119.0 |

The line inside F1 is a straight estimate between the docks (x 1.15). Route it by hand, on poles above the floors, and keep
it to one side of the walkways. It is long (1.3 km) because F1's docks are spread over 400 x 400 m.

Computer is new on the line. F1's MFR4 makes 2.5/min, and the plan asks the hub for 1/min (a stock `target` in
`l1-logistics.json`). The hub builds Freight Platforms, Truck Stations and Designers from it.

Not linked yet: no truck comes **in**, so TS-2 is reserved, not built. Two platforms of four are built, one truck station of
four. The rest are kept as room on the siding and the truck court.

Adopted on 2026-12-11: the design agent's road (docs/22, v12). It no longer crosses L-01 or the spur, so it needs no
road bridges; the old road had 7 crossings and 2 bridges, and stood 42 m above a gorge.

Fixed on 2026-12-11: the spur used to reach the siding's east end by running across the hub's own rail apron, through
the station and the platforms. The planner now keeps a spur off the pad and the reserved plot. It enters the siding at
its west end (`hubModule.railEntry: "west"`), which faces J-T3. An east entry would loop round the reserved plot and
climb the eastern cliff: 448 m, with a hairpin at the turnout.

What is not well organized yet:

- The spur climbs 30 m from J-T3 at the 10 % limit, on pillars most of the way, and its tightest curve (19.8 m) is just at
  what trains need. A turnout further towards TRS4 would give it more length and an easier climb.
- The truck road is 1.4 km: long for a last mile (docs/13). It goes round F1 so that it crosses nothing. The yard Y-P3
  moved west to (365, -265) for it, clear of the save's hypertube, pipeline and belt, and now stands about 315 m from P3's
  refinery (it was 140 m). A rail yard for P3 is worth comparing when P3 is planned in detail.
- The trunk beyond J-T3 and the power line are straight estimates. Route them before you build them.

## Overflow: the sink

The hub has one intake, so nothing may stop it. Here is what happens to an item no bay can take:

1. A bay that is full passes its item on along the sort line.
2. The overflow bay (ST-2B01, the last bay on the top floor) takes anything. Its two sorters are set to Any on the side
   and Overflow straight on.
3. When the overflow bay is full too, the top floor's sort line carries on west past it. It leaves through the rail-side
   wall at x 14 (drawn) and drops by a lift to an **AWESOME Sink** (SINK-1) on the rail apron, west of the siding. The
   sink is 5.5 m clear of the track.

The sink sits behind a **Power Switch** (PSW-SINK; MAM Power Switch is researched).
- **Switch closed:** the overflow is sunk for coupons, and the intake never stops.
- **Switch open:** the overflow bay fills, and then the intake backs up to the plants' docks, which buffer it. Nothing
  breaks. Use this when you would rather keep everything, or when the grid runs short.

Today three bays only fill: nothing at the hub draws from them yet.

| Bay | Item | In (/min) | Full after | Then |
|---|---|---|---|---|
| ST-1A01 | Aluminum Casing | 60 | 5.3 h | the overflow bay, then the sink |
| ST-1A03 | Alclad Aluminum Sheet | 30 | 10.7 h | as above |
| ST-1A05 | Coal | 15 | 10.7 h | as above (the truck stations are fuelled by hand for now) |

Sinking aluminium is a waste. Before those bays fill, give them a consumer (the P4 or P5 plants), or turn P1's dock down.

**Power.** The sink draws 30 MW. With it the L1 demand is 290 MW of the grid's 300 MW spare, which is less than the
15 % margin, so the planner counts it as a switched load. The hard check stays on: the 260 MW without the sink, plus the
margin, is 299 MW, and that fits. Keep the switch open until P3 adds generation, or close it only while the grid has
room. The 300 MW spare is an input (`power.spareMW`): check it in the game.

## Growing the hub

**More items, more plants: one intake.** The intake and both sort lines are built **Mk4** (480/min, `hubModule.intakeTier:
"top"`). Today they carry 209/min (44 %): L-01's 119 and the train's 90. F1 can add items and rate, and L-01 can be
upgraded from Mk3 to Mk4 in place, without touching the module. At 80 % (about 380/min) the planner opens a second
intake on the next floor's sort line (docs/18).

**More bays.** Today 21 items use 21 of the 24 bays. 2 are spare and 1 is the overflow bay. In order:

1. **L to XL in place:** take the roof off, add a third storage floor (12 more bays, 36 in all), and put the roof back.
   The hub keeps trading while it grows (principle 11).
2. **A second module, HM-1 #2, beside the first:** the same design, configured for other items (for example the tier 8–9
   parts: Silica, Quartz Crystal, Crystal Oscillator, High-Speed Connector, Heavy Modular Frame, Stator, Computer
   volume). Its plot is reserved now (`hubModule.expansion: "rail"`), on the rail side, south of the apron: world x 924
   to 1108, y -970 to -841.
   - It is module 1 mirrored about the apron's outer edge. Its siding runs 40 m south of the first, entered from the west
     like it, through a second turnout on R-03 near (818, -950). Its own truck court and road are on its south side.
   - **Chained overflow:** once #2 stands, module 1's overflow line goes to #2's intake instead of the sink, and #2's
     overflow goes to a sink. Items module 1 has no bay for are then stored, not sunk.
   - The ground is lower there: about 10 m of fill on average and up to 23 m (approximate terrain), against a floor at
     138 m. That means foundations or a stepped pad.
   - The planner keeps every planned route off the plot (R-03 now goes round it). It warns if a link crosses it.

The other sides of the plateau don't work: the east falls away about 80 m, the west has 57 of the save's buildings, and
the north is about 50 m lower.

## Quartz: research and production

The hub needs quartz only for its signs and windows: 96 Quartz Crystal for the 24 bay signs (4 each) and about 206
Silica for the 103 window panels (about 2 each). The save has no Quartz research and no quartz production.

1. **MAM research (Quartz tree):** Quartz (10 Raw Quartz), then Quartz Crystals (20) and Silica (20).
2. **For the hub alone, mine it once:** about 350 Raw Quartz covers the research (50), the crystals (160 raw: 5 raw make
   3 crystals) and the Silica (125 raw: 3 raw make 5 Silica). Two impure nodes lie about 450 m north of F1, unused:
   (550, -1306) and (623, -1374). A Portable Miner or a few minutes of a Mk2 miner there is enough. Craft the crystals and
   Silica in a constructor or at the workbench, then buy the Label Sign Bundle and Windowed Walls.
3. **Later, for tier 8 (P7 onwards), a quartz outpost:** one Mk2 miner on the impure node (550, -1306) makes 60 Raw
   Quartz/min. That feeds one constructor of Quartz Crystal (37.5 raw to 22.5/min) and one of Silica (22.5 raw to
   37.5/min), with an output dock (principle 2). It ships to the hub by truck (about 540 m), or by a belt that joins the
   F1 collector line.
   - For the tier 8–9 volumes (Crystal Oscillators, Silica for the alumina line), the normal and pure nodes at (1901,
     -173), (1967, -139) and (1940, -55) are better. They are about 1.3 km away: an outpost on the trunk (principle 6).
     P1 already plans a Mk2 miner on the pure node (1940, -55) at 25 % clock for its own Raw Quartz (docs/15). That node
     has room for a crystal and Silica line.
   - Plan either as a base.json outpost before you build it.

## Materials (not upgrades)

The HUB package holds:

- the blueprints;
- the 4 stations and platforms placed by hand (TRS-HM, FP-1, FP-2, TS-1);
- the site works: 232 foundations under the aprons, truck court and roads; 164 m of siding track; 25 m of belt and 3 lifts
  at the docks and down to the sink; the AWESOME Sink and its Power Switch.

| Material | HUB | Its connections (L-01 with the collector line, L-03 to L-05, R-03, PL-HUB) | Whole L1 stage S1 | In the save | Short for S1 |
|---|---|---|---|---|---|
| Concrete | 4,882 | 1,071 | 6,003 | 24 | **5,979** |
| Steel Beam | 984 | 858 | 2,222 | 4,800 | 0 |
| Steel Pipe | 974 | 78 | 1,452 | 2,505 | 0 |
| Encased Industrial Beam | 823 | 20 | 853 | 2,623 | 0 |
| Wire | 400 | 215 | 815 | 130 | **685** |
| Iron Plate | 106 | 102 | 248 | 4,272 | 0 |
| Plastic | 100 | 50 | 200 | 0 | **200** |
| Iron Rod | 82 | 107 | 189 | 4 | **185** |
| Rotor | 166 | 20 | 186 | 0 | **186** |
| Reinforced Iron Plate | 176 | 0 | 176 | 0 | **176** |
| Cable | 110 | 55 | 165 | 0 | **165** |
| AI Limiter | 74 | 0 | 74 | 2,400 | 0 |
| Modular Frame | 15 | 25 | 40 | 0 | **40** |
| Quickwire | 20 | 0 | 20 | 12,500 | 0 |
| Motor | 10 | 10 | 20 | 1,057 | 0 |
| Computer | 0 | 2 | 12 | 0 | **12** |

S1 also holds the yards Y-P1 and Y-P3 and the rest of the trunk. Vehicles (T-1, the truck) are not costed. The Railway
Signalling milestone (section 2) comes on top. Concrete is the big shortfall: about 3.9 hours at today's spare 25.6/min.
The collector line adds about 780 Steel Beam (the save has 4,800). The Mk4 intake and sort lines cost about 440 more
Encased Industrial Beam and 360 less Steel Beam than Mk3 would. The sink and its switch add the Reinforced Iron Plate,
Cable, Quickwire and AI Limiter on top. Signs and window panels are not in the table: they wait for the Quartz research.
Build F1X first (docs/15 step 1.1). The numbers are bills of materials from the plan, estimated to about ±25 %.

## What to do, in order

1. **Research quartz** (MAM: Quartz, Quartz Crystals, Silica: 50 Raw Quartz). Mine about 350 Raw Quartz by hand or with
   a Portable Miner, and craft 96 Quartz Crystal and about 206 Silica.
2. **Buy** the floor hole (must), then the recommended and optional items above. The signs and window walls are buildable
   now that quartz is done.
3. **At F1 (P0):** place the docks the collector line needs, Computer at MFR4 included; build F1X; make the Concrete
   (5,979 short).
4. **Build the hub** from the blueprints, then the site works by hand:
   - the siding, entered from the west, with TRS-HM at its east end and FP-1, FP-2;
   - TS-1, the truck court and the roads;
   - the sink, its lift, belt and Power Switch (open until P3);
   - the dock belts.
5. **Set the sorters' items** from the bay signs. Leave the overflow bay's two sorters as written (Any, Overflow).
6. **Lay R-03** from the J-T3 turnout round (795, -920) into the siding's west end, and L-01 from F1's collector head.
   Then the truck road L-05.
7. **Keep the plot south of the apron clear** for HM-1 #2.

## After buying

1. Save the game.
2. Rerun L1 on the new save. From `tools/planner`:
   `.venv/bin/python -I base.py $GD requirements/l1-logistics.json runs/l1 --save <the new save> --viewer ../viewer/runs/<name> --blueprints`
3. Read `runs/l1/base-summary.md`. The gates must pass, and the HUB's warnings for what you bought must be gone:
   frame beams, ceiling lights, doors, FICSIT walls, columns and the stair tower. Once the floor hole is bought,
   `plannedUnlocks` in `l1-logistics.json` no longer needs it.
4. Install the blueprints:
   `scripts/install-blueprints.sh tools/planner/runs/l1/facilities/HUB/bp "<SessionName>"`. Then reload the save.

All of this is checked offline only. Nothing has been built or calibrated in the game yet.
