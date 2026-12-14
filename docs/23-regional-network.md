# 23 — L2: the regional network

L2 is the plan for the whole region's rail, a project of its own beside L1 (docs/14). It answers three questions at a
high level: where the districts and their hubs go, how the rail joins them, and how the signals work on single and
double track so that the network can grow without being rebuilt. It does not design hubs or stations:

- **A hub is a box**: a reserved plot with a rail side. What stands in it (HM-1 today, or what follows it) is chosen when
  its region is built.
- **A district's station is a box too**: a dead-end siding with a station, its freight platforms and the district's docks.
- Only the central hub is designed, in L1 (HM-1 L, with the second module's plot reserved).

Everything here is approximate: interpolated terrain, routes on 24 m cells, signals counted by rule. Use it to reserve
corridors and plots, and to decide what to build next. Do not lay track from it.

## How it is made

`tools/planner/studies/region-plan.py` reads the resource nodes, the save's terrain and water, and L1's master plan. Its
knobs are in `requirements/l2-region.json`. From `tools/planner`:

```
.venv/bin/python -I studies/region-plan.py $GD ../viewer/runs/<name> requirements/l2-region.json runs/l2 --viewer ../viewer/runs/<name>
```

It writes `runs/l2/region-plan.json`, `region-plan.md` (every table below, in full) and `region-map.png` (the map), in
about 10 s.

With `--viewer`, L2 also goes into the viewer's Plans tab as plan `l2`:
- the boxes appear as slabs, and every line in its track colour (double, single, reserved);
- the signals appear as posts, and the flyover plots as outlines;
- the stages are those of `l2-region.json` (`stages`). Click a stage to see the network built up to it.

### Viewing L1 and L2 together

Point both planners at the same viewer run with `--viewer`. Generate L1 first, since L2 reads its trunk.
The [save viewer](http://localhost:8649/) starts in performance mode. It uses smaller terrain textures when available, skips hidden terrain tiles, and stops drawing when the camera settles. Under **Map → Terrain**, enable shadows individually or choose [full detail](http://localhost:8649/?quality=full) to reload with original textures and hardware antialiasing. The mode link keeps the current URL parameters.

After replacing terrain imagery, run `node tools/viewer/compact-textures.mjs tools/viewer/runs/test` from the repository root to rebuild the optional 2048 px cache with FFmpeg. Ordinary autosaves reuse it. The server falls back to the originals if the cache is missing or older than the source.

With the local viewer running, open [L1 storage](http://localhost:8649/?plan=l1&ppkg=HUB) or
[L2 regional rail](http://localhost:8649/?plan=l2). Click a plan title to switch plans and its checkbox to hide or show it.

Each planner keeps the model in its own run at `viewer/<name>/plan.json`. The viewer index points to relative
symlinks in `plans/`. The CAD directories and regional map also use relative links to the originals.
Keep the planner runs in place. Rerun with `--viewer` to update geometry, then refresh the page.
When the terrain changes, the generated routes and station locations can differ from the example below.
Through track is scheduled for the first district that needs it, even if an intermediate siding comes later.

### Local warehouse and aluminum survey

The local [Plans tab](http://localhost:8649/?tab=plans) uses the test save. Open
[block 1](http://localhost:8649/?plan=p1&ppkg=F-P1) or
[blocks 2 and 3](http://localhost:8649/?plan=p4&ppkg=F-P4) for the source-side aluminum works.
The [Hamburg study](http://localhost:8649/?plan=hamburg&ppkg=LINE-A) is an alternative with its own power island.
Keep its procurement separate. Its model links to the issued GLB, and its drawings and kits are served on port 3033.

Run these commands from the repository root to regenerate the surveyed variants. Set `SAVE` to the save used to
extract the viewer world, `GD` to the stable game data JSON, and `SURVEY` to the Hamburg survey directory.
The viewer run needs a heightmap and the matching world.

```sh
python_bin=tools/planner/.venv/bin/python
viewer=tools/viewer/runs/test
runs=tools/planner/runs
"$python_bin" -I tools/planner/studies/test-save-sites.py
for plan in l1 p1 p4
do
    "$python_bin" -I tools/planner/base.py "$GD" "$runs/field-inputs/$plan.json" "$runs/$plan" \
        --save "$SAVE" --viewer "$viewer" --blueprints --drawings || exit 1
done
"$python_bin" -I tools/planner/studies/region-plan.py "$GD" "$viewer" "$runs/field-inputs/l2.json" "$runs/l2" --viewer "$viewer"
"$python_bin" -I tools/planner/studies/hamburg-plan.py "$SURVEY" "$runs/hamburg" "$viewer"
```

The warehouse floor is at (1012, −848, 136) m. Reserve the eastern terrace for a second siding.
Check the turnout at J-LAKE, the two-track curve clearance, pier heights and utility crossings in game.
The five new L1 track centerlines clear the sampled terrain. The viewer flags regional links with missing
alignments, terrain conflicts, excessive grades or tight curves. A connected stage can still need field work.

P1 takes 120 bauxite/min from the existing buffer. Confirm that flow, the water intakes and the grid before
placing the works. P4 assumes Pipeline Engineering Mk.2. The projects share the grid, so their power budgets
must be checked together. Each project's spare capacity is a planning assumption.

### Planning method

It has no gates: each piece gets its own base.json and gates when it is planned in detail. It works in five steps:

1. **Districts.** The resource nodes within 2.3 km of (800, −300) are grouped so that no group is wider than 700 m
   (complete linkage). Each node is weighted: impure 1, normal 2, pure 4.
   - A group of weight 12 or more is a district; so is any group with an L1 station or yard.
   - Lighter groups are outposts, served by truck.
   - A district's role comes from its resources. Rare ones weigh more: uranium, bauxite, sulfur, then SAM, oil, quartz
     and caterium.
2. **Regions.** The districts are grouped into 6 regions (Ward). The region nearest the central hub is the centre, and
   L1's hub serves it. Each other region gets a hub box at its main district, on L1's station there if it has one.
3. **Boxes on the ground.** `find-site.py` places every box on flat, dry, free ground near where it should be:
   - a hub box is 240 × 160 m, a station box 160 × 60 m;
   - flat means at most 24 m of ground range under the box;
   - the plot must be off the sea, the save's buildings and the resource nodes.
4. **The network.**
   - L1's links are kept as planned.
   - Each hub box joins the trunk, then each station box joins the network. Each joins where its link costs least,
     plus 0.4–0.5 × the way from there back to the central hub. This is a Prim–Dijkstra tree: short ways to the
     hub, not just the cheapest track.
   - A link's cost is its length, plus the climb past 6 % (made dear) and any water to bridge.
   - Up to 4 more links are reserved as a **second way round**: those that most shorten the way through the tree.
   - Every new link is routed on the terrain at 8 % (10 % where it must be).
5. **Track and signals.**
   - New trunk lines are double track.
   - Branches are single track, built on a formation for two. A branch is double when three doors lie beyond it or
     its trains pass half its single-track capacity.
   - Signals, capacities and the hub's sidings follow the standard below.

## Regions and their hubs

| Region | Hub box | Floor (approx.) | Districts (door) | Power on site |
|---|---|---|---|---|
| R0 Centre | **HUB (L1)**, plateau (1020, −1030) | 138 | D02 iron (HUB), D03 coal and steel + iron (ST-D03), D11 oil + iron (ST-D11), D15 copper (ST-D15), D24 concrete + SAM (ST-D24), D25 caterium + sulfur (HUB) | coal, fuel, 6 geysers |
| R1 South | **HUB-R1** (675, 1078) | 108, ground range 9 m | D01 nitrogen (HUB-R1), D05 nitrogen (ST-D05), D16 iron (ST-D16), D20 aluminium + SAM (ST-D20), D23 aluminium: P1 and P4 (ST-D23) | coal, nuclear |
| R2 West | **HUB-R2** (10, −988), beside TRS1 | 119, range 11 m | D04 iron + copper (HUB-R2), D08 and D13 coal and steel, D18 concrete + quartz, D22 oil | coal, fuel, 3 geysers |
| R3 South-west | **HUB-R3** (−452, 1432) | 89, range 20 m | D09 coal and steel + SAM (HUB-R3), D10 oil, D12 oil + bauxite: P3 (ST-D12), D19 quartz | coal, fuel |
| R4 South-east | **HUB-R4** (1889, −272), at S-SI5 | 118, range 35 m: a stepped pad | D06 quartz + caterium (HUB-R4), D07 aluminium, D17 iron | 3 geysers |
| R5 East | **HUB-R5** (2766, −1072) | 57, range 11 m | D14 iron (HUB-R5), D21 iron + caterium | none: power by line |

- **The P-projects map onto it:**
  - P5's east town is D03 and D15, on L1's stations S-CN5 and S-CU5. Its quartz is D06, at HUB-R4.
  - P1 and P4 are D23, at Y-P1 and S-P4.
  - P3's oil is D12.
  - P9's nitrogen is D01, at HUB-R1.
- **Water** is local to every district (principle 9): 20 districts have open water within 500 m; the other 5 have water
  wells within 900 m.
- **12 outposts** are too small for a station: an aluminium group at (−621, 285), copper at (64, 1550), and so on. Each is
  served by truck from the nearest station box, 300 m to 1 km away (`region-plan.md` lists them).

## The network

The trunk (double track; the hub boxes on it):

```
  HUB-R2 ═ TRS1 ═ TRS2 ═ TRS3 ─ J-T3 ═ HUB (L1)
                   ║             │  the save's single track: doubled first
                   ║            TRS4 ═ S-QW5 ═ S-CN5 ═ S-FE5 ═ S-CU5 ═ S-SI5 ═ HUB-R4 ═ HUB-R5
  (West)           ║                     ║               ║       ║             (South-east) (East)
                ST-D12                   ║             Y-P1    ST-D17
            (branch, P3)                 ║               ║     (branch)
                                      HUB-R3          HUB-R1
                                   (South-west)       (South)
```

The branches to the station boxes (single track unless marked):

| Where | Branches | Reserved second way round |
|---|---|---|
| Centre | S-CN5 – ST-D03 – ST-D15 (P5 east town); TRS2 – ST-D18 – ST-D11; TRS3 – ST-D22 | ST-D11 ┄ ST-D24 |
| South | Y-P1 – ST-D23 (P1, P4); HUB-R1 – ST-D16; HUB-R1 – ST-D05 | ST-D05 ┄ ST-D07 |
| West | TRS1 – ST-D13 – ST-D08 | — |
| South-west | TRS2 ═ ST-D12 (P3, double) – ST-D10; ST-D12 – ST-D19 | HUB-R3 ┄ ST-D19 |
| South-east | HUB-R4 – ST-D24; S-CU5 ═ ST-D17 (double) – ST-D07 – ST-D20 | HUB-R5 ┄ ST-D17 |
| East | HUB-R5 – ST-D21 | — |

A branch passes a station box on its way to the next one; each box's siding leaves the branch at a turnout.

| Lines | Count | Length | Track |
|---|---|---|---|
| L1's trunk (planned) | 12 | 4.8 km | double, apart from the save's single track TRS3–J-T3–TRS4 (0.9 km) |
| New trunk to the hub boxes | 5 | 4.8 km | double |
| Branches to the station boxes | 18 | 16.7 km | 16 single, 2 double (TRS2–ST-D12 and S-CU5–ST-D17, each with three doors beyond) |
| Reserved second ways round | 4 | 4.4 km | corridors only |

New track to build at full extent: about 30 km, counting both tracks of every double line. Routed at 8–10 %, with some of
the length (about 9 km) more than 8 m above the ground, on pillars. Bridges over water total about 330 m. One branch,
TRS3–ST-D22 (1.5 km), routes with a steep stretch (24 %) and needs a better line before it is built. The longest new
trunk line is S-QW5–HUB-R3, at 2.4 km.

Busy points:
- **Y-P1** has 4 arms and **TRS2** has 4. Split each into two three-arm junctions, about 400 m apart, when they are
  built: a junction should have three arms.
- **The save's TRS3–J-T3–TRS4 single track** (R-01, R-02) carries 16 trains an hour each way at full build. That is half
  its single-track capacity (31), so it is doubled first, beside the old track, before the second regional hub opens.
- **The central hub's siding** takes one train at a time, about 15 trains an hour. At full build, 5 regional milk runs and
  the centre's stations make 28. The second module's siding (HM-1 #2, reserved in L1) is needed by the third regional
  hub. Until then, one milk-run train can call at two regional hubs.

## The signalling standard

Railway Signalling (HUB, tier 6) must be bought first (docs/21). The game has two signals:
- A **block signal** lets a train into the block ahead (the track up to the next signal) when no train is in it.
- A **path signal** lets a train in only when its whole path through the block is free. A train held at a path signal
  never stands inside a junction or a single-track section.

Four rules hold everywhere:

1. **Signals are one-way.** A track with signals facing one way only is one-way. On two-way track, signals stand in
   pairs: one on each side, at the same point, facing opposite ways.
2. **Path signals in front of junctions and single sections; block signals after them.** Every track entering a
   junction, a crossover or a single-track section gets a path signal. Every track leaving gets a block signal at least
   one train (160 m) past the last switch, so a train held there leaves the junction clear.
3. **Blocks longer than the longest train.** The longest train is 160 m: 2 locomotives and 6 cars, the bulk trains. The
   milk run is a locomotive at each end and 4 cars. Plain-line blocks are 400 m, at least 2.5 trains.
4. **Stations are off the line.** Every box has a dead-end siding. No train stands on a main line to load (docs/18).

### Double track: one way per track

```
  ══►══ B ════════►════════ B ════════►════════ B ══►══   track 1: trains keep right
  ══◄══ B ════════◄════════ B ════════◄════════ B ══◄══   track 2
         └──────── 400 m ────────┘
```

- A block signal every 400 m on each track faces the way that track runs: about 110 trains an hour each way in theory.
  Plan for half.
- At full build the busiest double track (R-03, into the central hub) carries 20 trains an hour each way.
- Keep right everywhere, so that every junction is built the same way.

### A junction on double track

```
                       branch
                       ║   ║
                       B   P              P: path signal on each track entering the junction
                       ║   ║              B: block signal on each track leaving it, 160 m past the last switch
  ══►══ P ═════════════╬═══╬═════════ B ══►══   main, track 1
  ══◄══ B ═════════════╬═══╬═════════ P ══◄══   main, track 2
                    (switches and crossings)
```

- Three arms of double track take 6 signals: 3 path and 3 block.
- Junctions are flat to start with. Where three double lines meet (S-QW5, S-FE5, S-CU5, Y-P1, TRS2), keep 250 × 150 m
  free beside the junction for a flyover. Build it when more than about 30 trains an hour cross there.

### A box's siding

```
  ══►══ P ══════╗═════════════ B ══►══    main, track 1
  ══◄══ B ══════╬═╗══════════════ P ══◄══    main, track 2 (a crossover to reach the siding)
                ║ ║
              (P↑ B↓)    the siding's pair: path out (wait for a clear way onto the main), block in
                ║
     ▌[station]═[platform]═[platform]═[room for 2 more]     dead end
```

- About 3 path and 3 block signals.
- Trains are bi-directional, with a locomotive at each end. They run in, dock and run out the way they came.

### Single track, two-way, with passing loops

```
          single section 1 (one train at a time)                  single section 2
  A ═P►══════════════════════════════════╗═══ B►══════ P► ═══╗════════════════════════════════ ◄P═ B
     ◄B                                  ╚═══ ◄P ═════ ◄B ═══╝                                  B►
                                         passing loop, ≥ 300 m: one way per track
```

- **Section ends.** Each end of a single section has a path signal facing into it, paired with a block signal facing
  out. A train enters only when it can reach the far end, so no two trains meet head-on and none deadlock.
- **In the loop.** Each track is one-way, keeping right. A train enters past a block signal, which frees the section
  behind it once the whole train is in the loop. It waits at the path signal until the next section is free.
- **Spacing.** A loop at most every 1.8 km, and longer than the longest train plus the switches (300 m).
- **Signals.** 2 path and 2 block per loop, plus 1 of each at each end of the line.
- **Capacity.** A section of length s takes 2 × (s / 25 m/s + 30 s) for one train each way. A 1.5 km branch takes about
  20 trains an hour each way; a door needs 2.
- **Today.** No single-track branch in L2 is longer than 1.8 km (the longest is 1.5 km), so none has a loop yet. Loops
  come with longer branches or more traffic: add one in the middle first, then double the line.

### From single to double, without stopping

Every single line is built so that it can be doubled where it stands:

1. **The formation.** A corridor 24 m wide: two tracks 8 m apart (a foundation each), with poles and signals outside.
   The second track's side is kept free, and so are the loops' switch areas.
2. **The trigger.** Double a line when its trains pass 60 % of its single-track capacity, a third door lies beyond it, or
   a second region does. `region-plan.md` gives each line's threshold.
3. **One section at a time.** Lay the second track beside the first between two loops, with block signals facing the
   one way it will run. The old track keeps running both ways until the section is done (principle 11).
4. **Switch the section over.** On the old track, take down the signals facing the other way, then add block signals
   every 400 m facing its one way. The loop's switches become crossovers; keep one every 2 km or so, to work round a
   broken-down train. Path signals stay only in front of crossovers and junctions.
5. **Then the next section.** The line never closes.

The save's TRS3–TRS4 track is doubled the same way.

### Power on the rails

Rails carry power. Every station connected to the grid joins the whole rail network into it, and every region with it.

- Feed the rails from at least two points.
- Put a Power Switch on each region's feed, so that one region can be cut off.
- Electric locomotives draw 25–110 MW each. A full build has about 25 trains: one milk run per regional hub, about one
  train per station box. Count about 1.5 GW in the power plan (principle 9) and measure it (docs/07).

## Order of building

L2 is built a piece at a time, each piece ahead of the plant it serves (principle 5). The order follows the P-projects:

1. **L1:** the core trunk, the central hub and the signalling.
2. **R4 South-east** (P5 east town and quartz):
   - ST-D03 and ST-D15 off L1's S-CN5 and S-CU5;
   - HUB-R4 at S-SI5, on a stepped pad.
   - Double TRS3–TRS4 here.
3. **R1 South** (P1, P4, P9): ST-D23 at Y-P1, then the trunk to HUB-R1 (0.7 km) and the nitrogen stations.
4. **P3:** the branch TRS2–ST-D12 (double, 1.9 km).
5. **R2 West:** HUB-R2 beside TRS1, and its coal and copper.
6. **R3 South-west and R5 East:** the long trunk lines (2.4 km and 1.3 km), once their resources are needed.
7. **The second ways round:** each reserved corridor is built when a line it bypasses passes 60 %, or when a single
   point of failure starts to hurt.

Before each piece:
- make a base.json for it (its stations, docks and links);
- route it on the terrain (`rail.route: "all"`);
- check its box with `find-site.py` at the real size of what goes in it.

## Deciding when to build another line or warehouse

Use the [Phase 5 planning schedule](factory-plans/phase-5/README.md) and refresh the supply-chain
report before reserving a plot. The following thresholds are design choices for the current campaign.

1. Measure three loaded round trips, including platform stops and queues. Divide accepted units by elapsed
   minutes at the receiver. Use the slowest observed cycle for sizing. A service carrying 1,200 parts in
   ten minutes supports 120/min before allowances. Schedule at most 96/min on that service until retested.
2. If demand exceeds 80% of reliable service, check the feeders, platform belt pauses and unloading space.
   Add matching wagons and platforms first when loading space is the limit. Add trains only when signalling
   and junction occupancy allow. Build a passing section, second track or direct branch if conflicts still
   consume the spare time. Protect through trains from queues at terminals.
3. Give each new district a receiving yard before its plant. Reserve room for four platforms, two tracks
   and a second bank of buffers. Separate loading and unloading. Verify a return cargo and avoid mixing
   dissimilar bulk items in one wagon. Check the route against the latest save and walk the approaches.
4. Add a satellite warehouse when a remote build would need repeated personal trips, a missed train would
   empty a critical buffer, or HM-1 cannot stage the next two work packages together. Size it for those kits
   plus 30–60 minutes of local draw. Record assigned bays, replenishment targets and receipts in the WCS.
   Send usable surplus back to Hamburg. Only final overflow goes to the central Sink.
5. Accept the change only with verified loading and unloading, stable receiving stock under demand, and no
   regression on the previous service. Record surveyed track length, utility and signal costs separately.

## What is approximate

- **The terrain** is interpolated, and the routes are on 24 m cells. Lengths are ±20 %. Box floors and ground ranges are
  estimates: walk each plot before you build.
- **Districts** are grouped by distance only, and their roles come from node counts. A role is a starting point, not a
  production plan (that is base.py's job).
- **Train counts are assumptions:** a milk run every 15 min per regional hub, a train every 30 min per station.
- **Signals are counted by rule, not placed.** In all: about 230 block and 174 path signals, including about 75 at the
  stations and about 60 at the junctions.
- **L1's links** beyond J-T3 are still straight estimates (docs/21).
- Nothing is checked in the game.
