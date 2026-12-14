# Hamburg HM-1

Start at the south stairs. The [bay directory](http://localhost:8649/data/HM1.svg) and [CAD drawing](http://localhost:8649/data/HM1.dxf) use the saved game positions. The [3D viewer](http://localhost:8649/?view=warehouse) reads the operator service’s latest validated snapshot.

## Central overflow

The east service deck holds SNK4 at (1044, −782, 164). Enter from the south end of the main roof and take the east stairs. The final Mk.4 tail runs from the two 2B01 overflow bins through the field merger into SNK4. Items are stored first. Only items that cannot enter the bins continue to the Sink.

STO21 and STO23 take polymer resin from the fuel refineries. STO22 takes the former mixed rubber and plastic overflow. All three use the installed collector to move original stacks to the receiving dock. Belts perform sorting. These buffers protect production during brief interruptions. Inspect the collector fields returnFault, returnTotals, spillFault and spillTotals and the actual bins before restarting a failed transfer. Never replay a transfer with an uncertain receipt. Warehouse transfers continue during a construction pause.

Collector v12 moves one eligible full stack per pass directly into the assigned HM-1 pair in addition to the normal dock orders. Leave 7,500 screws at each C1 source, 400 cable at C2 and 500 concrete at C1. Keep consumer buffers and the guarded plastic pickups intact. The warehouse configuration controls these paths with relief and surplus. Inspect the paid placement records under tools/planner/runs/hm1-live/overflow. Use the A revision for each of the three shipping buffers. The central structure and these three buffers are already built.

Collector v14 accepts partial Supercomputer stacks of 4–50 after two minutes of eligibility, with a ten-minute cooldown. HM-1 targets 150 before Leading-Edge Production and 50 afterwards. When E1 has 13–17 units in its inlet, HM-1 gets first call until its stock recovers to 50. At 12 or fewer (24 minutes of production), leave new output for the next E1 lot of at least ten. This protects the elevator line while stocks recover after a milestone. E1 draws only from manufacturer output. Inspect `collector.supercomputer`, `collector.scDelivery` and both destination bins. A dispatch does not establish arrival.

## Reading the boards

The fourth row of the south lobby’s right board shows W1 for ten seconds each minute. RUN counts the two Automated Wiring assemblers producing now. OUT counts wiring waiting in ST-103. The [W1 field drawing](http://localhost:8649/data/plans/w1/files/site-cad/W1.png) shows the west aisle and the rock in the northeast corner. The stairs and glazing are outstanding.

Node 513 feeds ST-101 by conveyor. ST-102 takes surplus steel pipe. The pilot transfers ST-103 output to the original Adaptive Control Unit manufacturer. A changed inventory before the native move triggers a new quote. An uncertain receipt holds dispatch until a physical stock review. Never replay an uncertain movement.

Reconcile W1 with `node tools/pilot/c2-asbuilt.mjs "$SAVE" --w1`, regenerate the field sheet with `tools/planner/.venv/bin/python -I tools/pilot/w1-sheet.py`, then run `python3 tools/pilot/w1-release.py` and `node tools/viewer/plans.mjs tools/planner/runs/w1 tools/viewer/runs/test --name w1`.

The display worker checks 114 signs and four FicsIt-Networks lamps every 7.5 seconds. It writes up to 24 changed signs per pass, resuming after the last write. A full sign refresh takes at least five passes. An amber lamp means some material is below target. Check the aisle directory before assuming a transfer failed.

For the [live dashboard location](http://localhost:8649/data/HM1-works.png), stand on L1 at X 1020, Y −781, floor +148 m and face south. The top right reports the three generators on the [south utility deck](http://localhost:8649/data/plans/r1/files/site-cad/G3.png). RUN 3/3 means all three were producing on the last read. A percentage identifies a reduced clock. OFF names a stopped unit. CHECK indicates a missing unit or unavailable reading. The separate residual fuel unit is outside this group. Verify grid reserve in Grafana before adding load.

### R2 computer production

At the south stairs, read the fourth row of the [right board](http://localhost:8649/data/plans/r2/files/commission/r2-lobby.png). It rotates between the aisle guide, R1 status and R2 status or directions. R2 PLASTIC LOW means at least one machine has less than one recipe cycle in its input and ST-103 is empty. Check belts and lifts before issuing another lot. The five R2 signs cover the line and all four bins. BIN measures the bin and IN totals both machine inputs. OUT counts computers awaiting pickup. SENT counts computer transfers since the worker started. See the electronics receipt for the destination.

The [R2 hall](http://localhost:8649/?plan=r2&ppkg=F-R2&phide=roof) occupies the +158 m roof of E1. From the C1 west door at (824, −660, 144), climb to C2, head north to (832, −700, 160), then west over the truss to the east gate at (792, −700, 158). This is a surveyed route pending a physical walk. Keep off the open edges on C2. A tree penetrates the R2 roof. The [field sheet](http://localhost:8649/data/plans/r2/files/site-cad/R2.png) and [DXF](http://localhost:8649/data/plans/r2/files/site-cad/R2.dxf) cover the hall, terrace and bridge. The two installed stamps reuse 65 E1 roof panels. The west power connection is separate.

Two 70% manufacturers give 3.5 computers per factory minute at full feed. ST-101 needs 28 cable, ST-102 needs 14 boards and ST-103 needs 56 plastic per factory minute. ST-104 ships pairs or larger lots to R1 ST-103. Internal conveyors are physical. The pilot moves inventory between sites. The local Scripts/r2.json must specify the test session, dispatch "2146348319" and enabled true. Cable draws leave at least 900 in HM-1.

The O2 configuration uses `"polymer": "2147191911"`, `"trim": false`, `"supercomputer": "2147447445"` and `"acu": "2147395437"`. Oil plant ST-102 supplies plastic lots of 32 to 200 to R2 ST-103. Board transfers leave at least 1,800 in the old store. The original computer line must have at least 100 boards in its inlet.

Electronics v11 protects the first 100 radio control units. After that batch, it tops up the legacy Adaptive Control Unit manufacturer when it has fewer than four computers and enough other inputs for a cycle. Its ordinary splitter averages just 1.25 computers/min against demand of two. If both lines are short and ready, the next lot after an ACU delivery goes to the Supercomputer manufacturer. Check `inlets`, `acuReceipt` and `scReceipt` in the electronics status. These legacy machines have no receiving docks. The pilot transfers real stock directly to the validated recipe slots. The original belts remain in service.

With the second radio order active (`"radioBatch": 200`), electronics v17 also reads both finished output slots before supplementing the original belts. It holds computer deliveries to a line with at least 20 Adaptive Control Units or 10 Supercomputers ready for dispatch, one normal E1 lot each. A locked or mixed output blocks the corresponding top-up. The two lines can reorder independently. The original splitter still supplies both machines. Foreman holds W1 freight when the elevator confirms all 500 directors and at least 20 finished control units are available. The electronics job then shows total factory output against the remaining R1 order demand.

Construction v22 keeps 40 Heavy Modular Frames at the control-unit manufacturer. If N2 has at most 12 frames, a full source stack of 50 can still send ten. If N2 has six or fewer and the source already has 20 finished control units, a stack of 45–49 can send the five to nine frames above reserve. Both routes require an empty receiving dock and three game minutes since the previous load. Check `n2Frames` for the last frame receipt. The separate `n2Delivery` field can also show casing deliveries.

With `"boardFeed": "2147040993"` in r2.json, the first 100 radio control units must be ready and R2 must be blocked by the 1,800-board reserve before the second legacy board assembler can draw plastic. It needs at least 40 copper sheets and at most 32 plastic. The worker sends a fitting whole stack of 32–200 plastic from O2, retaining 600 at the oil plant. Check `boardReceipt` and `boardPlastic`. O2 output totals include both routes. This recovers unused board capacity while R3 awaits supplies.

The [O2 commissioning sheet](http://localhost:8649/data/plans/o2/files/site-cad/O2-G4.png) records surveyed results. B1 starts the isolated pump and process. The temporary C1 charge cable has been removed. Do not tie the circuits together. The startup sequence uses prime, fill, soak, balance and run. Soak fills the far manifold at 120 m³/min, then balance restores the 90 m³/min design input. Keep G4 at 50% until its local fuel inventory can cover the change. Check generation, storage and the original crude joint by flow. See [the incident report](INCIDENT-2026-12-12.md) before any new pipe work.

### O2 full production and shared concrete supply

The [full production test](http://localhost:8650/field/oil/O2-ramp.png) follows the initial B1 start. One existing Power Shard moved from the limestone miner to G4, with both at normal clock before the transfer. Headroom runs extraction at 120 m³/min. Accumulate runs four plastic refineries at 100%, the residual fuel refinery at 66.67% and G4 at 100% to build a fuel buffer. Full raises G4 to 133.33% for 333.3 MW isolated generation using 26.67 m³/min. Check the live fuel inlet, battery output and save proof. For a return to startup rates use reduce, then base. Only return the shard after G4 has settled at 100%. Keep the original pipe and its network intact. Run `node tools/pilot/o2-g4-accept.mjs SAVE --ramp` against a later save to check clocks, both shard inventories, the 16-actor grid, nine crude joints and both fuel joints.

Line A supplies 80 plastic/min. R2 and R3 need 56 and 80 respectively. Additional deliveries to the older board assembler increase the shortage. Node 459 still needs a Hypertube diversion or a different supply route.

Construction v16 uses `"beams": "2146249332"` and `"frameBeams": "2147267426"` in c1.json. It sends fitting stacks of at least 120 concrete to the north assembler with 48 or more steel beams and 72 or fewer concrete. A large stack can be split to 120 to avoid waiting for a full slot. The worker leaves 800 concrete for C1 and requires at least 3,000 in the primary warehouse bin. The original 700-beam pickup reserve remains. When the heavy-frame inlet has 20 beams or fewer, the worker sends surplus from HM-1, retaining 1,000 encased beams there. It splits a stack to 50 if necessary. Check `beamDelivery`, `frameBeamDelivery` and both fault fields. All these transfers use inventory operations. Original belts remain connected.

For a read-only operating check, run `tools/pilot/.venv/bin/python tools/pilot/o2-duty.py --samples 20` from the repository root. Review the ten-second readings and freight counter deltas in `tools/planner/runs/o2/commission/design/duty-*.json`. A single good reading gives zero verified seconds. A session change, measurement gap over 25 seconds, low inlet fuel, overload or below-target rate breaks the test window. The [startup plot](http://localhost:8650/field/oil/O2-startup.png) records commissioning history. The [job card](http://localhost:8650/#queue/o2-g4) carries live data while open. Check a later save before accepting the job.

Without O2, R2 pauses automatic transfers at 100 stored R1 units. Board draws leave 3,200 in the legacy buffer. With trim enabled, R2 can take 96 plastic when the first board assembler holds at least 192, the old computer and supercomputer lines have 120 and 105 plastic respectively, and at least 3,000 boards remain. At 84–99 stored radio control units, the board threshold for allocating plastic drops to 2,700. This permits up to three 80-plastic lots per worker session. The 3,200 reserve for withdrawing boards stays unchanged. The collector can slow the first assembler to 10% to fill a lot while the second stays at 100%. The request clears when inlet reaches 192, reserves drop, a required line loses power or R1 reaches its target. The original computer priority rule still applies. Set trim false and leave the collector running until the new clock is confirmed before disabling the collector. Review the collector balance and electronics receipts after a restart.

### R3 circuit boards above R2

Start planning from the [supply chain](http://localhost:3030/d/partner-chain/factory-supply-chain) and compare the current and 30-minute rates with `scripts/factory-flow "Circuit Board"`. Recheck stored reserves and active recipes. The 30.5 boards/min forecast includes R1 running. With R1 idle the demand is lower.

The [R3 cutaway](http://localhost:8649/?plan=r3&ppkg=F-R3&isolate=1&phide=roof&caz=-34&cel=.84&cd=.97) and [field drawings](http://localhost:8650/#queue/r3-boards) show the installed hall. One combined project placement at (742, −688, 157), yaw 0°, includes the bearing frames, walls, louver bars, stair and west power shelf. The native kit exceeds a single vanilla Mk.2 designer. The floor is at +176 m. Enter via the +158 m east terrace. Four other openings were closed. The stair still needs a walk test. Vegetation passes through the existing block and the new roof.

Circuit 3 supplies the hall through the R2 west pole. Allow 50.65 MW including 25% margin. Check live spare generation before adding loads. Geothermal output fluctuates. Peak factory demand can exceed generation.

The three assemblers use 80 plastic and 40 copper sheets per minute to make 20 boards. This is a buffered run until O2 and copper capacity expand. Electronics v9 requires `"r3": "2146484015"` in the deployed r2.json. ST-101 gets sheets from HM-1, leaving 3,000. ST-102 receives plastic from O2, leaving 1,400. R2 and the original board assembler retain lower cutoffs of 900 and 600 respectively. These transfers use inventory operations. The belts inside the hall run in the game.

ST-103 dispatches lots of 20 or more boards to R2 while R2 has room. Once the two R2 inlets have at least 60 between them, surplus lots of 40 or more may replenish the old board store if below 1,800. The old store remains protected against automatic R2 withdrawals below that level. The output buffer limits further raw material loading. Do not treat the commissioning rate as a permanent supply guarantee.

Use the later of the placement and feeder receipts to select the verification save. The original design estimate stays in commission/estimate.json. Rebuild the publication from the installed kit with these commands.

```sh
node tools/pilot/r3-verify.mjs "$SAVE" &&
tools/planner/.venv/bin/python tools/pilot/r3-sheet.py &&
python3 tools/pilot/r3-release.py &&
node tools/viewer/plans.mjs tools/planner/runs/r3 tools/viewer/runs/test --name r3
```

To remeasure production, run `tools/pilot/.venv/bin/python tools/pilot/r3-duty.py --samples 36` followed by `tools/planner/.venv/bin/python tools/pilot/r3-results.py`. Check worker receipts and inventory changes across the two docks.

### C1 and legacy frames

Construction v9 uses both HM-1 iron plate bins. It takes a full stack of 200 when C1 has at most 110, preserving 600 in each Hamburg source and 1,600 at the original store. The paired bin is a fallback. Check `pairedPlate` in the construction status.

The optional `"frames": "2146698462"` route supplies screws to the spare reinforced plate assembler, preserving 15,000 at HM-1. A full bay may need an outgoing stack before a smaller lot can be split. With `"framePlates": "2146929165"` the worker can supply 30 reinforced plates at a time directly to the three legacy frame assemblers feeding heavy frames. It protects 100 at C1 when drawing there and 200 across the HM-1 pair. Review `lastFrames`, `plateReceipts` and any faults before changing this policy. These deliveries are inventory transfers. Follow the physical belts from the frame assemblers to check downstream demand.

### C3 eastern iron works

Use the [supply chain](http://localhost:3030/d/partner-chain/factory-supply-chain) or `scripts/factory-flow C3` to check iron and frames together. The [installed cutaway](http://localhost:8649/?plan=c3&ppkg=F-C3&isolate=1&phide=roof&caz=-48&cel=0.93&cd=0.90) and [field sheet](http://localhost:8650/field/c3/C3.png) show the hall at +188 m west of W1. Permanent access, guards and 91 windows are outstanding. Avoid the open edges.

Miner 518 supplies ST-101 by belt and lift, with 120 ore/min available against 114 required. The first branches of both manifolds fill before the far machines. Design output is 4 frames/min and 12 surplus iron plates/min. Check input stock before changing clocks. The W1 feeder supplies circuit 3 power to the hall and miner. Check actual reserve before expanding.

With `"c3": "2147112479"`, Foreman moves 4–40 frames at a time from ST-102 straight to the original heavy frame manufacturer when it has fewer than ten frames and the other three inputs are ready. This is an inventory transfer. There is no rail unload dock at that machine. The worker checks both counts after each move. Full surplus stacks of 50 frames go to HM-1 bay 2B05. ST-103 sends stacks of 200 plates to the HM-1 pair serving C1. Check `c3Delivery`, `c3Frames`, `c3Storage` and `c3Fault`. Counters restart with the worker.

Run `tools/pilot/.venv/bin/python tools/pilot/c3-duty.py --samples 19` to compare deliveries, dock changes and heavy frame production over three minutes. The [first test](http://localhost:8650/field/c3/c3-results.png) measured eight frames received during 183 game seconds. Render an accepted sample with `tools/planner/.venv/bin/python tools/pilot/c3-results.py PATH_TO_SAMPLE_JSON`. The [job card](http://localhost:8650/#queue/c3-frames) keeps live rates separate from receipts. Check the downstream supply before promising heavy frames for fusion.

The retired HUB-P1-C3-Feed stamp is unsuitable for reuse. Its proxy still owns 17 supports in the save. The paid replacement HUB-P1-C3-Ore contains only the three conveyor pieces on those supports. Its placement pivot is (1304, 3, 152). Verify all child positions and both terminal sockets against the world before joining any new placement.

For a new field publication run these commands in order from the repository root with the selected save path in `SAVE`.

```sh
node tools/pilot/c3-verify.mjs "$SAVE" &&
python3 tools/pilot/c3-release.py &&
tools/planner/.venv/bin/python tools/pilot/c3-sheet.py &&
python3 tools/pilot/c3-release.py &&
node tools/viewer/plans.mjs tools/planner/runs/c3 tools/viewer/runs/test --name c3
```

### C2 cable production

The [C2 production deck](http://localhost:8649/?plan=c2&ppkg=F-C2&phide=roof) sits directly above C1. From the C1 west opening at (824, −660, 144), climb four flights north to the landing at (832, −676, 160). The stairs have geometric checks and a field photo. A Pioneer traversal is pending. Stay clear of the open edges. The [field sheet](http://localhost:8649/data/plans/c2/files/site-cad/C2.png) and [DXF](http://localhost:8649/data/plans/c2/files/site-cad/C2.dxf) show the built release. The original architectural sheets include future walls and roof. Keep both C1 and C2 enclosure stamps out of use until the new access, power and trees have been checked.

At HM-1 the right board alternates C1 and C2. CU counts copper ingots at C2 ST-101, (842, −731.5, 160). Four wire constructors supply two cable constructors. CABLE counts the completed stock waiting at C2 ST-102, (842, −740.5, 160), for bay 1B01. Design load is 24 MW from circuit 3 with 30 MW allowed. The power span runs from the C1 south pole to the free socket on the east edge of C2.

The C2 /MIN page shows average cable arriving at ST-102 per minute of play over about a minute. It adds verified transfers to HM-1 and the legacy computer line back to the change in ST-102 stock. SENT includes both destinations. Manual changes in this bin can skew the reading. A counter reset, impossible reading or long gap starts a fresh sample. The worker also records cableDeck.factoryRate using the factory clock when available. Check both before changing clocks. An individual constructor may be between cycles during a RUN reading.

The first two copper branches fill before the far end can sustain its rated output. For commissioning, the guarded c2_prime action can move one fitting stack from ST-101 into the second wire input, keeping at least 120 in ST-101. Preview first, and commit with the returned slot and quantity. Reconcile both inventories before any new issue.

The pilot mod uses measured stack transfers between sites. C2 shares the construction worker. To enable the upper floor in the surveyed test save, the deployed Scripts/c1.json must also contain `"c2":"2146423506"`. Clear that key to stop C2 transfers separately. It takes 98–100 ingots from a surveyed smelter with at least 90 ore only while all three adjacent sheet constructors are powered and each holds at least 80 ingots and 150 sheets. It reorders at 210 ingots and dispatches cable in batches of at least 50 while combined bay stock is below 1,400. See the worker's totals, lastDeck and checks and the p4-c2 queue entry. Measure ST-102 and HM-1 receipts before counting production for the milestone.

After warehouse dispatch, C2 can also top up the legacy computer manufacturer at (677.6, −907.7, 111.4). When its cable input falls to 35 or less, the worker moves one whole stack of at least 50 that fits the input. It requires at least 900 Cable in HM-1 and leaves at least 400 in ST-102. The computerCable counter records these deliveries separately.

Run `node tools/pilot/c2-asbuilt.mjs "$SAVE"`, then `tools/planner/.venv/bin/python -I tools/pilot/c2-release.py` and `tools/planner/.venv/bin/python -I tools/pilot/c2-sheet.py`. Publish from the same save with `node tools/viewer/plans.mjs tools/planner/runs/c2 tools/viewer/runs/test --name c2 --save "$SAVE"`. Keep the original three installed stamps for comparison. The access stamp's anchor is 2 m south of its geometric origin.

### C1 construction materials

On level 1 stand at X 1020, Y −781, floor +148 m and face south. On the right board the third row alternates between aisle directions, running machines, concrete waiting for bay **1A02** and reinforced plates waiting for **2A01**. ROCK counts limestone in the receiving bin. A power loss or missing bin overrides this rotation. The directory on the opposite face shows the stock already at Hamburg. Allow for items on belts and batches waiting for dispatch.

* [Open floor in the viewer](http://localhost:8649/?plan=c1&ppkg=F-C1) · [Field plan](http://localhost:8649/data/plans/c1/files/site-cad/C1.png) · [CAD](http://localhost:8649/data/plans/c1/files/site-cad/C1.dxf)
* From E1’s east gate at (808, −700, 140), follow the catwalk south, up the stairs, then east to (824, −676, 144). On the +144 m deck follow the west receiving aisle north. ST-101 takes iron plates, ST-102 takes limestone from miner 439_1 and ST-103 takes screws. ST-104 dispatches concrete, ST-105 reinforced plates. Design rates are 40 and 3 per factory minute. Circuit 3 feeds the mine directly and the east service bay via four masts.
* Pilot logistics moves at most one whole stack per poll. Plates come from the HM-1 east bay above a 600 reserve or the local factory buffer above 1,600. The two screw bins each keep 7,500. Finished batches leave at 50 concrete or 5 reinforced plates when their picking bin has room and is below its target. The mine uses a physical conveyor. The other transfers use native inventory moves. Set `enabled` to false in the agent's `Scripts/c1.json` to pause those transfers.
* The installed floor is open. Check the tree at the receiving side before erecting the deferred shell and connecting lights. Only the shell is outstanding from the original building. Placing the combined blueprint would duplicate production.
* Run `node tools/pilot/c1-asbuilt.mjs "$SAVE"` to check the installation. Then run `python3 tools/pilot/c1-release.py` and `tools/planner/.venv/bin/python tools/pilot/c1-sheet.py` to issue the paid material list and field drawing. The installed library links to the four source stamps. `tools/pilot/.venv/bin/python tools/pilot/c1-test.py` records production, bin counts and spare power.

### Power checks

* Use `node tools/pilot/south-verify.mjs "$SAVE"` to verify native costs, placements, cable paths and the fuel supply in a saved world. Run `tools/pilot/.venv/bin/python tools/pilot/south-test.py --test` for a fresh 31-sample operating test. It records both the extractor rating and the measured production trend. Compare the crude tank level across saves before expanding demand.
* Circuit 8 has its own [water balance test](http://localhost:8649/data/HM1-grid8.png). The east coal generator at 606, −921 runs at 62%. Its line also serves two full-speed units, including one on circuit 3. Together they need 117.9 of 120 m³/min. The west generator at 472, −1044 runs at 28%. Its line serves five other units and needs 237.6 of 240 m³/min. These are separate networks. To return to full speed, provide at least another 15 and 30 m³/min respectively, verify delivery to the end units, then recheck power under load.

### Warehouse and freight

* A is west, B is east. Numbers increase from 01 at the south end to 06 at the north end. Each bay contains two industrial storage containers. The first digit of the address is the level.
* L1 has the building materials, the crafting bench at X 1005 and the equipment workshop at X 1019. Both workstations are at Y -912. L2 has components and supplies.
* Upper signs give addresses. Lower signs give combined quantities for the two bins. The aisle directory gives quantity and refill target. MET counts the bays at their refill target. Reserved bays do not affect the score.
* On the summary board, OUT gives the address and name of an empty bay. Multiple empty bays rotate every 30 world seconds. LOW names the stocked bay with the smallest fraction of its target. CHECK takes priority when a bin is missing or mixed. These are local picking quantities and exclude the backpack and freight.
* Walk up the south stairs to +160 m and face north at X 1014, Y -771. The east directory shows supercomputers at **2B02** and heavy modular frames at **2B03**. Ordinary modular frames are at 2B05 and computers at 2B06. Quantities on signs are available in the two bins. Items in the feed, splitter buffers and closed dispatch lines are excluded.
* The four FicsIt-Networks indicator poles show the worst active bay in the aisle. Green means all at target, amber means low and red means empty, mixed or missing. The script sets the color directly. The text is on native signs. Both use the local UE4SS game-thread worker. No external inference or in-game computer is required.
* The reverse of the L1 directory shows the P1 hall at elevation 132 m, machines present, powered and producing, and L2 shuttle status. P1 counts the dispatch bins plus the loading platform. BIN means the platform could not be counted. Belts and wagons are excluded. Check 1A01 for received aluminum casings and 1A03 for alclad sheets.
* The OUT line lists inputs absent from all nine machine inventories. BX means bauxite, COAL is coal, QZ is raw quartz, CU is copper ingots and H2O is water. CHECK INPUTS means at least one inventory could not be read. Material in a bin, on a belt or in freight does not count until it reaches a machine. A positive quantity proves arrival only. Check the running count and measured rates for continuous supply.
* The flow row counts bauxite and raw quartz at the hall mergers and coal at the refinery lift. Targets in display order are BX 120, COAL 60 and QZ 60 per factory minute. SIM shows how many factory seconds elapse per 100 world seconds during the measurement. At SIM 50%, divide factory rates by two for actual throughput per world minute. WORLD /m means a factory time reading was unavailable and the row uses world seconds directly. A dash means no valid sample. Zero means nothing passed during a valid sample, including when the receiver is full.
* On a save from before the hall installation the board shows the picking list. It counts backpack and sorted stock, excludes platform reserves, transit and utility materials, and does not reserve stock.
* Allow about 40 seconds for a full initial refresh after the world finishes loading. If the worker stops or the session changes, the previous text can remain on signs. Check the live receipt before issuing materials.

## Walking to freight

Use the south tower for the first floor at +148 m, second floor at +160 m and roof at +172 m. From the bottom landing at +136 m take the stairs south, turn left and cross above F1. Turn north along the west side of the tracks and take the short steps from +146 m to the +147 m platform. The steps are on the last turn towards the station. The Pioneer crossed the platform threshold in both directions without jumping.

The field retrofit used 26 catwalk sections, ten supports and seven step members. The game charged 42 steel beams, 52 rods and 26 plates. Twelve landing tiles were dismantled and reused at new orientations. Four interfering pillar bases and one misplaced rail were removed. Eight new side guards cost 16 rods. HUB-TowerGuards is specific to the original tower. The corrected HUB-Decks and HUB-Envelope are for future builds. Do not place any of them on this installation again. Original pairs are in `backup/stairs-v1`.

The viewer draws schematic treads, beams, railings and signs. Hover over a sign for the text at save time. The site photos in the Map tab are commissioning records. Read the in-game boards for current quantities.

## Transport

The [L2 freight plan](http://localhost:8649/?plan=p1&ppkg=P1-L2&phide=roof) and [field drawing](http://localhost:8649/data/plans/p1/files/site-cad/P1-freight.png) show the 1.59 km shuttle and both terminals. At Hamburg, the first car loads copper ingots from a dedicated belt off the copper splitter. At Works it unloads to the sheet line. The second car returns both products through the Hamburg sorter. The second track is reserved. Leave the four platform directions and the two-stop timetable in place.

The four conveyor stamps add 209 components, bringing the P1 verification count to 2,200. Use a post-installation save with `p1-asbuilt.mjs` before regenerating `p1-grid.py` and `l2-freight-sheet.py`. The drawing uses the saved alignments. Printed rates are design targets.

Use `python3 tools/pilot/freight_receipt.py` to replay the current uninterrupted observation window. The check excludes the first load from the rate and requires two more discharges plus a rise at the sheet assembler. The initial four returns are archived in `initial-returns.json`. Machine productivity and actual shipment rates use different clocks.

## South utilities and electronics

* [G3 field drawing](http://localhost:8649/data/plans/r1/files/site-cad/G3.png) and [G3 DXF](http://localhost:8649/data/plans/r1/files/site-cad/G3.dxf) show the planned third fuel unit at X 614, Y −625 on the existing +116 deck. The blueprint origin is X 608, Y −624. Install the straight 7 m fuel joint and grid cable separately. The power allowance on the viewer is a design input. Check actual reserve on circuit 3.
* Circuit 1 powers the crude extractor. Its dedicated coal miner at 35% supplies up to 42/min for two units consuming 30. The water extractor at 85% supplies up to 102 m³/min against 90. The native pending clock applies on the next production cycle. Check both buffers, capacity and maximum load before overclocking crude. Restore crude before resetting these two auxiliaries.
* Run `node tools/pilot/south-g3.mjs` with the utility survey, then use the planner Python environment to run `tools/pilot/south-sheet.py`. The G3 takeoff is separate from R1. Confirm the original south manifold remains free before building. The jetpack packager shares the crude network. After expansion its average allowance drops to 6 m³/min during continuous production. Check the buffer during refills.
* [R1 electronics](http://localhost:8649/?plan=r1&ppkg=F-R1&phide=roof) uses circuit 3 from G3. Allow 151 MW including lighting and margin. A steady two computers per factory minute are required for sustained operation. Run `node tools/pilot/r1-verify.mjs --negative-tests` to test the machine connections.
* [N1 well survey](http://localhost:8649/data/plans/r1/files/site-cad/N1.png) uses the live resource outlet list, the terrain cache and standard recipes. The pressurizer is about 655 m from P1 in plan view. The pipeline has yet to be surveyed. Run `node tools/pilot/r1-demand.mjs` with Phase 4 loaded to recompute gross requirements for the rocket and pasta branches. Its output includes the outstanding advanced milestones, two extraction ports, one pressurizer and one accelerator. Supporting structures and transport need a separate takeoff.

## Phase 4 staging

Logistics Mk.5 and Control System Development are complete. Their temporary targets were released. Run `python3 tools/pilot/research_receipt.py` to check the HUB payment ledger and unlocked recipes against live telemetry. The receipts and screenshots are in `tools/planner/runs/e1/commission`.

[Leading-Edge Production](http://localhost:8650/#queue/p4-leading) used 50 Fused Modular Frames from N2, 1,000 Steel Pipes and 94 Supercomputers from HM-1 plus six from the manufacturer. The native HUB now grants Turbo Motor, Miner Mk.3 and Thermal Propulsion Rocket. Reconcile the stack ledger with `tools/pilot/research_receipt.py`, then draw payments with `tools/pilot/leading-sheet.py` in the planner environment. HM-1 now targets 800 Steel Pipes and 50 Supercomputers. The steel supplier retains its 1,200 reserve.

The completed Tier 8 Nuclear Power purchase used 50 supercomputers, 200 heavy modular frames, 1,000 cable and 2,000 concrete. After payment, the normal targets returned to 400 cable and 50 heavy modular frames. The 2,000 concrete floor on the rail platform is separate. Run `python3 tools/pilot/phase4-queue.py` to register the jobs once. The live queue checks stock in Hamburg and the Pioneer inventory. Check that the Pioneer has only project materials before issuing. A staged kit does not trigger a purchase.

The original sorter blueprint has 42 assigned inlet filters. The field update in issued/screw-inlets.json changes both 1A05 inlets to Screws. Coal stays on the rail supply. Four field settings in `issued/tier8-inlets.json` bring the installation to 46. Keep the center path on Overflow, the right path on the indicated product and the left path on None at those four splitters. Verify the stored rules, signs and both ends of the Mk.4 branches using the post-change save. Leave the closed outbound splitters in place. A newly filled bay holds part of its first shipment in the outbound buffer. The read-only pilot operation `bay_flow` for 2B02 or 2B03 reports that quantity. Its accounted total excludes the long feed belts.

Regenerate a proposed collector configuration with `node tools/pilot/warehouse-policy.mjs tools/planner/runs/hm1-live/issued /tmp/hm1-orders.json --phase4` after each unlock. Purchased milestones drop out. Review the changes against the working configuration and preserve its enabled flag. Use collector v11 with display worker v21 for surplus sources, bay shortages, E1 logistics and south power. Update the signs with `node tools/pilot/hub-panels.mjs --config-only` after applying the policy. Both JSON files must match their deployed copies.

The [E1 assembly hall](http://localhost:8649/?plan=e1&ppkg=F-E1&isolate=1&phide=roof) now makes control rods and magnetic field generators. Control System Development is complete. The installed release uses four placements covering the frame, production hall, stair and north receiver. The [field sheet](http://localhost:8649/data/plans/e1/files/production/F-E1/cad/E1-survey.png) shows the game orientation and measured terrain. Keep the six-placement design study separate from the installed release. The reserve strip to the south is conceptual.

Run `node tools/pilot/conveyor-audit.mjs "$SAVE"` with the matching live world to find cargo no connected machine can accept. It skips ambiguous routes, including smart routing and storage. Compare with live inventories before acting. The audit itself never moves items.

Use `node tools/pilot/hub-buffers.mjs "$BEFORE" "$AFTER"` to compare saved HM-1 bay, conveyor and junction quantities. Each chain is assigned to its final belt. The check covers the two picking levels. It excludes the lower dock and any chain ending outside the picking levels. In the reinforced plate trial, the bins gained 98, merger and splitter contents rose by two and the belts held steady at eight.

The viewer’s Map tab has [the Works board](http://localhost:8649/data/HM1-works.png) and [the research directory](http://localhost:8649/data/HM1-research.png). These are commissioning photos. Use the live signs for current needs.

The local collector moves real inventory stacks to the F1 departure dock. The Mk.3 conveyor, receiving dock, splitters and bins handle transport from there. A manual transfer to the receiving dock bypasses that trunk. Neither type of transfer requires walking the Pioneer. Coal is excluded.

The Hamburg platform keeps 2,000 concrete. A manual partial stack withdrawal checks the actual slot quantity. The collector waits for a full spare stack. Machine outputs normally need a sustained full stack. Wire and iron rods allow a one-item batch gap. The three reinforced plate assemblers each have a separate two-minute check. The collector shares one ten-minute cooldown per material across all sources. A dispatched stack can still be on the belt while the destination reads low.

The collector checks two plastic refineries feeding the same branch. A plastic shipment requires at least 20 in the refinery output for 120 world seconds. Both computer manufacturers need 200 plastic each at the start and again at dispatch. While observing, a production cycle can temporarily draw down either buffer to 190. A lower reading resets the check. The collector reads those inputs and takes only the refinery output. Recheck the routing and consumer IDs if changing the belts.

The optional board priority trial uses `Scripts/board-priority.json`. With 3,750 or more circuit boards at (608, −667, 112) and fewer than 60 plastic in the computer plant, the first assembler at (630, −681, 109) runs at 10%. This lets more plastic pass the existing splitter. The other assembler retains its full setting. The first returns to 100% at 3,400 boards or 170 plastic, or if the computer plant falls below 80 boards. Check collector.balance and lastBalance for the actual decision. To end the trial, set enabled to false in board-priority.json while the collector is running and verify pending returns to 1 before removing the file. If the worker is offline, restore the first assembler manually. The controller preserves manual settings other than the trial's two clock values.

## Verification

Replay the first Tier 8 shipments with `node tools/pilot/hub-receipt.mjs "$ARCHIVE"`, using `HM1-tier8-first-deliveries-1797079241.sav` from SaveGames_backup. The receipt pins the archive hash and lists each stock location. Of each 50 delivered, 28 were pickable, 14 were on the closed dispatch branch and eight were still sorting. Later arrivals will change the split. Do not include buffers in the cost of a kit.

From the repository root, choose the matching test autosave and set SAVE to its path.

```sh
run=tools/planner/runs/hm1-live
node tools/pilot/warehouse-check.mjs "$run/warehouse.json" "$run/issued" "$run/tests.jsonl"
node tools/pilot/hub-asbuilt.mjs "$SAVE" --accept
tools/planner/.venv/bin/python tools/pilot/hub-cad.py
node tools/pilot/works-readiness.mjs "$SAVE"
scripts/factory-jobs board
```

The files in `$run/displays` are the source for the directory, CAD and panel installation. The viewer uses relative symlinks. The game uses a deployed copy of displays.json named hub-signs.json and a copy of warehouse.json in the SatisfactoryAgent Scripts directory. The checked-in installer updates the worker scripts and startup hooks. Run `node tools/pilot/hub-panels.mjs` only to reissue the two display blueprints and panel configuration from the local inputs. Both stamps are already installed in this world. A reissue does not require a second placement.

The trial data is in `tools/planner/runs/l2-live`. Use `python3 tools/pilot/freight.py --verify tools/planner/runs/l2-live/{roundtrip,return,approach}.jsonl` in Bash or Zsh to check the initial loaded round trip.

## P1 commissioning

The installed build includes all four freight kits. The earlier construction notes below document intermediate stages. The final acceptance is 2,200 stamped components and nine recipes. Replay `python3 tools/pilot/p1-commission.py --verify` for the sustained plant balance, `python3 tools/pilot/p1-rates.py` for measured bulk receipts on both clocks and `python3 tools/pilot/freight_receipt.py` for the train. The recorded run used 180 m³/min of water including 60 returned by the scrap refinery, and produced 30 sheets and 60 casings per factory minute. During the separate belt test the factory clock advanced 98.61 seconds over 261.87 world seconds. Use current SIM before estimating delivery times.

Use `node tools/pilot/p1-asbuilt.mjs "$SAVE"` with a post-connection save to verify the six installed stamps, all five feeder spans, the station paths, both pumps and the path from the lake to the alumina refinery. There are 1,346 stamped objects plus a separate extractor, five external wires and two external pipes. Do not repeat these stamps. The feeder anchor differs from its origin by one metre on each horizontal axis. The main anchor is two metres east of its origin.

The [water drawing](http://localhost:8649/data/plans/p1/files/site-cad/P1-water.png) supersedes the external water layout on the original hall sheets. Use the north gate at X 1308. Go east to the lake stairs or west to the inspection stairs at X 1300. **Radiation was observed along the high west walk.** The two pumps at X 1334, Y 462 raise water to the +133.75 m main. The live receipt in `tools/planner/runs/l2-live/p1-water-receipt.json` records the connection and initial fill. Test the 120 m³/min fresh intake with the recycle line active before accepting production. Regenerate the field schedule with `tools/pilot/p1-grid.py` and the sheet with `tools/pilot/p1-water-sheet.py` using the planner virtual environment.

The queue separates water priming, three bulk feeds and automated freight. Use `scripts/factory-jobs progress JOB "field evidence and remaining work"` to record a partial check without releasing production.

The post-L-03 verifier also requires HUB-P1-BX, bringing the total to 1,458 stamped objects. It checks all 13 new belt splines and the path from the miner through the storage buffer and west merger to the refinery. The [L-03 drawing](http://localhost:8649/data/plans/p1/files/site-cad/P1-bauxite.png) uses the saved route. The trunk is Mk.3 and the receiving belt is Mk.2. Do not place the stamp again. Both field connections are closed.

Run `python3 tools/pilot/bx-flow.py --verify` to replay the initial delivery check. The first 124 world seconds of the conveyor sample showed 124 ore passing the discharge. The scrap refinery filled with 50 m³ of solution while waiting for coal. Retest sustained delivery after coal, silica production and the return water loop are operating. Use a fresh sample window and check both conveyor indices for wraps before calculating flow.

Use `python3 tools/pilot/p1-feeder.py tools/planner/runs/l2-live/p1-copper.jsonl` to replay the startup shipment and power check. The observed margin applies to freight with the hall idle. Repeat the grid check under production load. The first 300 copper ingots travelled by train. The platform handoffs used inventory transfers. The hall's own lifts and conveyors delivered copper from the buffer at X 1387.75 to the sheet assembler. See `p1-copper-receipt.json` for the first receipts. Continuous replenishment is still required.

From P1 station walk east along Y 580.5 to X 1326, north to Y 560, then west along the deck to the stairs. **Radiation was observed at the lower landing and west end of the hall.** Check the HUD before descending. A moving Nuclear Hog was recorded below the plant. The [feeder drawing](http://localhost:8649/data/plans/p1/files/site-cad/P1-feeder.png) marks the observation point. Regenerate the drawing and DXF with `tools/planner/.venv/bin/python tools/pilot/p1-feeder-sheet.py`.

From HM-1’s walkway approach the station steps along Y −804.6 m before turning north at X 1045.6 m. The centreline at Y −806 runs into the side of the steps.

## P1 quartz and service deck

The [quartz field drawing](http://localhost:8649/data/plans/p1/files/site-cad/P1-quartz.png) follows L-02 from the pure node in Titan Forest to the west inlet. The Mk.2 miner runs at full clock. The 25 Mk.3 sections lead to a Mk.1 hall inlet shared by three silica constructors. Its limit is 60 raw quartz/min. Keep the 15 power spans on circuit 3 clear.

Run `node tools/pilot/p1-asbuilt.mjs <save>` before regenerating `p1-grid.py` and `p1-quartz-sheet.py` with the planner environment. This revision checks 1,991 stamped components including the T landing and 16 × 16 m service deck. It also traces the four silica sources to both foundries. Throughput needs a separate live check.

**Avoid idling near the workshop at X 1307, Y 495, elevation 148 m.** The Pioneer lost health while stationary there. The exact cause was not logged. Check health and exposure in `scripts/factory-control status` before working on site. The builder rejects new construction during unprotected exposure and on a detected health drop. That check alone cannot protect a stationary player.


## R1 operating sequence

The p4-electronics queue job reads the active recipes for a combined target of 0.5 Assembly Director System and 2 Radio Control Units per factory minute. With the standard recipes this takes 6 computers, 30.5 circuit boards and 232 plastic per minute. These totals include the boards used for high-speed connectors. They exclude other consumers and any additional milestone stock. At the E1 target alone, demand is 4 computers, 22.5 boards and 168 plastic per minute. Add plastic and board capacity before relying on another computer line. Short-term production can draw down buffers.

Enter the [radio control hall](http://localhost:8649/?plan=r1&ppkg=F-R1&phide=roof) at (688, −604, 140) from the G3 east deck. Six flights cross the ravine. Vegetation extends into the west aisle. The [field drawing](http://localhost:8649/data/plans/r1/files/production/F-R1/cad/R1-field.png) uses the actual floor coordinates. The hall build anchor sits one metre south of the geometric origin. Ten placements are already installed. The issued frame at S3 uses the inland bearings.

The HM-1 right board alternates its aisle guide with running machines and the RCU count at ST-106. The nine signs at R1 show machine states, five inbound bins and the finished stock. BIN counts the storage container. IN counts the corresponding machine input. The figures exclude belts and lifts. RUN reports activity at the last refresh. Foreman's `p4-radio` entry checks ST-106 and each recipe before displaying the current limiting ingredient. Commissioning also requires sustained supply and protected P1 throughput.

The SatisfactoryAgent worker reads `Scripts/r1.json` every 15 seconds. In the test save, it moves real stacks through the native inventory library. There is no physical freight connection between HM-1 and R1. Set enabled to false to stop further dispatches independently of the job queue. A full batch at ST-106 (100 or more) holds new shipments. Each source has a minimum quantity before dispatch.

| Receiver | Supply | Reorder at or below | Condition |
| --- | --- | ---: | --- |
| ST-101 | Aluminum casings | 90 | Leave 1,000 in the HM-1 source |
| ST-102 | Cable | 48 | Leave 400 across both 1B01 bins. The withdrawal bin must contain at least 200. |
| ST-103 | Computers | 5 | Wait for 50 in the HM-1 source |
| ST-104 | Raw quartz | 60 | Wait for 95 at the L-02 mine and 90 across three powered silica inputs |
| ST-105 | Reinforced plates | 8 | Leave 50 in the HM-1 source |

For as-built verification run `node tools/pilot/r1-asbuilt.mjs "$SAVE"`, then `python3 tools/pilot/r1-issue.py` and `tools/planner/.venv/bin/python tools/pilot/r1-sheet.py`. Export with `node tools/viewer/plans.mjs tools/planner/runs/r1 tools/viewer/runs/test --name r1`. The installed files are linked from `runs/r1/installed`. The original 24-tile estimate remains in `commission/estimate.json`.

## E1 elevator assembly hall

From the G3 deck take the northern stair east from (624, −616, 116), turn north at (658, −616, 140), then east to (688, −700, 140). The southern stair at −604 serves R1. See [the approach drawing](http://localhost:8649/data/plans/e1/files/production/F-E1/cad/E1-access.png). The field clearance record contains 298 collision checks from the deck to the final landing. It excludes travel through the door. Inspect trees in the E1 aisle.

The [E1 cutaway](http://localhost:8649/?plan=e1&ppkg=F-E1&isolate=1&phide=roof&caz=0.02&cel=1.07&cd=1.04) hides the saved R2 floor above E1. Clear **Isolate plans** to see the surrounding factory. The three installed assemblers have these assignments.

| Machine | Inbound | Output per factory minute |
| --- | --- | --- |
| AS-101 · 12.5% | AI Limiters from ST-101 and Stators from ST-103 | 0.5 Electromagnetic Control Rods to AS-102 |
| AS-102 · 50% | Rods and Versatile Framework from ST-105 | 0.5 Magnetic Field Generators to ST-107 |
| AS-103 | Adaptive Control Units from ST-102 and Supercomputers from ST-104 | 0.5 Assembly Director Systems to ST-106 |

The first generator lot used 60 Stators and 100 Versatile Framework. Of the 100 AI Limiters loaded, 40 are required for that lot. Plan for 40 generators in 80 factory minutes plus startup and transit. For each additional 40, provide 60 Stators, 100 Versatile Framework and 40 AI Limiters less stock already available. The rod line can work ahead. Count the rods on belts and in AS-102 before reordering.

For the last 24 generators the worker counts unaccepted deliveries, finished stock in AS-102 and ST-107, rods in AS-102 and rods at the AS-101 outlet. It reserves a rod pair while either assembler runs and rechecks at idle. Stator transfers stay in multiples of three and leave at least four for the Motor line. Stock left from full Framework and AI Limiter batches stays on the line. Check the output belt and ledger at closeout, especially if only one unit is owed. The recipe makes pairs.

At the HM-1 south lobby, face south from (1020, −781, 150). The right board rotates through directions, production and inputs. RODS and MFG show AS-101 and AS-102 states. MFG > NORTH 05 counts ST-107 stock awaiting dispatch. CYCLES counts complete sets in AS-103. Each input row shows the bin count followed by IN and the amount inside the assembler. ACU means Adaptive Control Unit and SC means Supercomputer. ADS shows finished systems waiting in **E1 ST-106**. R1 has a separate ST-106 for Radio Control Units. CPU LOW points to R1 ST-103.

The p4-ads and p4-mfg jobs share a single manifest. With `north`, Foreman moves one finished stack to the [north receiver](http://localhost:8649/data/plans/e1/files/production/F-E1/cad/E1-north.png) at (706.58, −934, 104). Two belts and a lift feed elevator input 5. Inputs 4 and 6 retain their existing connections. The next shipment waits for the corresponding product count on the elevator ledger. If the ledger stalls, inspect the belt and the last north_freight manifest before retrying. Recovering an earlier save requires reconciliation.

With `refill` also enabled for p4-ads, Foreman takes whole finished stacks from the two source manufacturers to ST-102 and ST-104. It checks the input belts are empty and connected, the bins are empty and the batch meets the dispatch threshold. With 13–17 Supercomputers in AS-103 it also requires 50 at HM-1. At 12 or fewer in AS-103, the next whole lot of ten or more from the manufacturer goes to E1 even if the warehouse is still recovering. It holds on a missing receipt. Inspect e1_inbound and the actual inventories before releasing a hold. The order balance limits each lot. Subtract finished units in ST-106 and AS-103, reserve a cycle for the output belt and count the active assembler cycle. Deduct ingredients already in AS-103 at two Adaptive Control Units and one Supercomputer per outstanding system. Review the last partial lots manually. A confirmed stock change before a move allows a fresh quote. An uncertain result still requires reconciliation. All long transfers use the pilot mod. Belts handle the local runs. Pausing the queue suspends new transfers.

Foreman normally waits for 20 finished Adaptive Control Units. When AS-103 holds ten or fewer, a lot of at least ten may leave early. The empty belt, bin and receipt checks still apply.

At the original HUB, approach the research terminal from (629, −857). Head north to (628, −863), skirt the north side to (637.7, −866), then step southeast onto the grated deck at (641, −862, 96.63). Face the terminal at (640.79, −856.14, 96.63), yaw 122°, pitch −4°. The Nuclear Power unlock receipt and photographs are in e1/commission.

Use HUB-E1-Assembly for future sites. Hamburg’s existing startup hall was fitted in place. Keep the original files for the installation ledger. Do not place a duplicate hall.

To reconcile the fitted hall, run `node tools/pilot/r1-asbuilt.mjs "$SAVE" --e1 --fitted` before `python3 tools/pilot/e1-issue.py`. Rebuild the surveyed drawings with `tools/planner/.venv/bin/python tools/pilot/e1-survey.py` and `tools/planner/.venv/bin/python tools/pilot/e1-north-sheet.py`. Publish with `node tools/viewer/plans.mjs tools/planner/runs/e1 tools/viewer/runs/test --name e1 --save "$SAVE"`. The four blueprint links and the drawings use the original project files.

### P1 radiation protection

[Field note and sightline](http://localhost:8650/#queue/p0-hazmat) · [kit sheet](http://localhost:8650/field/hazmat/P1-protection.png)

Exposure returned on the southern roof at (1376.6, 554.7, 149). The same roof at (1386.5, 554.2, 149) caused damage. Do not assume a whole roof or the ground below it is clear. Two temporary concrete tiles project from Y 556 to 572 at X 1368–1376, with ten modern railings. Crouch under the beam at Y 560. Exposure recurred at (1372, 567, 149). The new braced 8 × 24 m deck continues to Y 596. A rail crosses at Y 572. At (1372.06, 590.32, 148.98) the stationary Pioneer dropped to 94 HP after previously testing clear. Exposure returned at Y 594.56 after a full recovery and persisted toward the east rail. Neither the roof nor the deck is a reliable refuge. The emergency tractor BP_Tractor_C_2146250842 is parked at (1372, 589, 148) within the railings and has no driving route. The Pioneer has since left the vehicle via the southwest walk. The vehicle stopped health loss at about 75 HP. Check getPlayer.PlayerHP during occupancy. The pilot status changes epoch and reports the vehicle instead of character vitals. Construction and the pilot's on-foot inventory actions are unavailable while seated. The structure offers distance only. For the issued HUB-P1-South-Deck the native reference is (1372, 578, 119) at yaw 0° because the gun recenters the geometry by six metres south. The saved 44 elements match the design. Avoid the original west landing. The new SW walk has a different approach. Use live health, zone and immunity before each visit. The unchanging intensity after leaving the zone is a residual reading. Verify the zone is clear and wait for health to recover. A nearby Nuclear Hog was observed, but its position alone does not identify every radiation source.

Two [new walks](http://localhost:8650/field/hazmat/P1-walks.dxf) were paid for with 170 Concrete, 152 Iron Rods and 506 Steel Beams. Use `node tools/pilot/p1-walk-check.mjs "$SAVE"` to reconcile 235 parts in a later save. On the east walk exposure increased out to X 1452.86. Do not send the Pioneer there without protection. The initial SW exit crossed the old west rail at Y 592, then turned south on X 1356. First clear reading at Y 601.84, full recovery at Y 625. The endpoint is on an elevated deck. It has no confirmed descent. The colour dots in the field card record samples, never a permanent safe boundary.

The P0 kit uses research from the MAM Mycelia tree. Check live purchase status before committing materials. The three supported research IDs for the warehouse fin operation in the test session are Research_Mycelia_2_C, Research_Mycelia_GasMask_C and Research_Mycelia_2_1_C. Research initiation requires the ingredients in the backpack. Claim separately after the MAM reports completion. The Hazmat Suit milestone is a separate HUB unlock. Buy shop supplies only after checking availability. The [Fabric offer](https://satisfactory.wiki.gg/wiki/Fabric) gives 100 for three coupons. The [Radiation Filters offer](https://satisfactory.wiki.gg/wiki/Hazmat_Suit) gives ten for one. For P1, budget five packs for a stack of 50 Iodine-Infused Filters. At [maximum intensity](https://satisfactory.wiki.gg/wiki/Hazmat_Suit) a fresh stack lasts ten minutes. Verify the suit and immunity before entry. Plan an exit before the last 20 full filters, sooner for a longer return route. Those 20 allow four minutes at peak exposure. The first kit budget is 11 coupons including 200 Fabric, subject to checking the shop after research. Polyester research needs another 25 Fabric.

For resupply, keep 100 resin and 25 Fabric for the polyester research. A refinery running the alternate recipe at 100% takes 30 resin/min and 30 m³/min water for 30 Fabric/min. Cap its output and preserve existing resin demand. Regenerate the inspection sheet with the planner environment and tools/pilot/p1-protection.py.

### C4 north steel pipe hall

[Job and field drawings](http://localhost:8650/#queue/c4-steel-pipe) · [Installed 3D model](http://localhost:8649/?plan=c4&ppkg=F-C4&isolate=1&phide=roof)

The installed HUB-P1-C4-Works combines four Mk.2 design tiles into one oversized builder placement at (608, −1112, 106), yaw 0°. Floor elevation is 128 m. The ten bases and eighteen louver bars are part of the kit. Circuit 8 connects from pole 2146222190 to pole 2146579298. The original proposed span crossed a wall. Allow 14 MW for the hall with lighting. Check the circuit separately from G5.

The three constructors convert 90 steel ingots/min to 60 pipes/min. ST-101 receives ingots, ST-102 dispatches pipes. Interbuilding moves use the local construction worker and require an active session. Disabling that worker stops these transfers. Preserve the original four foundries' belt supply. The selected donor needs at least 65 ore and coal each, with at least 145 ingots across the other three foundries. When ST-101 falls below 90, two backup foundries can supply 95–100 ingots each if their own ore, coal, output and original pipe constructor inlet all hold at least 95 each. Each backup feeds a 30 ingot/min line at 45/min foundry capacity.

The heavy frame manufacturer receives available stacks of at least 24 that fit when the inlet is down to 60. Full 200 stacks go to HM-1 when no priority transfer is possible. Monitor the actual inlet as well as the rolling FRM rate. The job chart adds observed withdrawals to the change in ST-102 inventory during an uninterrupted sample window. A short batch window can report above the sustained design rate.

From the repo root, verify a later autosave with `node tools/pilot/c4-verify.mjs "$SAVE"`. Collect live samples with `tools/pilot/.venv/bin/python tools/pilot/c4-duty.py --samples 24`. Render the field drawing and chart with `tools/planner/.venv/bin/python tools/pilot/c4-sheet.py`, then run `python3 tools/pilot/c4-release.py` and `node tools/viewer/plans.mjs tools/planner/runs/c4 tools/viewer/runs/test --name c4`. The original estimate remains in commission/estimate.json. Do not place a second kit.

### O2B east oil works at node 444

[Job](http://localhost:8650/#queue/p4-oil) · [Installation drawing](http://localhost:8650/field/oil/O2B.png) · [DXF](http://localhost:8650/field/oil/O2B.dxf)

**December 13 acceptance.** With both Hamburg bays holding 9,600 plastic each, the east dock received 983 plastic in 740 game seconds and the collector moved 1,200 to Hamburg. Both generators delivered 166.67 MW each and the fuel refinery reported 26.67 m³/min in all 66 readings. The only Sink drew 30 MW on circuit 3. This check covers east production with full storage. Circuit 12 and the Tier 9 peak load still need their own tests.

For a new full-storage check run `tools/pilot/.venv/bin/python tools/pilot/o2b-duty.py 67` and then `tools/planner/.venv/bin/python tools/pilot/o2b-results.py --qualify`. The [operating chart](http://localhost:8650/field/oil/O2B-operating.png) uses the latest continuous interval. The check requires at least 600 game seconds and a measured pickup.

The eastern normal node leaves the Hypertube at 459 intact. Three paid blueprints are already installed. Keep the process design origin (1708, −864, 18) distinct from its gun anchor (1708, −865, 18) at 90°. The hologram shifts 1 m south. Verify in a later save with `node tools/pilot/o2b-accept.mjs "$SAVE"`. The initial installation check covers the 173 frame elements, 103 process elements, three buffer elements, field oil run and both power leads. The post-start verifier also requires all five towers and six spans, the correct terminal types, an uninterrupted connection to the main grid and electrical separation from G4.

The 65.57 m direct pipe exceeded the gun limit. Two native snapped pipes via buffer B connect the extractor to the process. The extractor cable passes around the refinery through pole 2146261338 to 2146310987. The [686.8 m feeder](http://localhost:8650/field/oil/O2B-feeder.png) runs from 2147159302 via five towers on circuit 3. Line A remains on circuit 12. Field inventory charges for this feeder were 100 Wire, 100 Steel Beams, 50 Concrete and 27 Cable. Site drawings use measured tower terminal positions. The cable profile shows chords. Load collision at each rock shelf before using survey samples. The bare terrain raster can miss the rock completely.

The [installed plan](http://localhost:8649/?plan=o2b&ppkg=F-O2B&isolate=1) uses the three delivered blueprints. Do not restamp. Regenerate the drawings with the planner Python and `tools/pilot/o2b-sheet.py` and `tools/pilot/o2b-feeder.py`, then run `node tools/pilot/o2b-plan.mjs`. Capture rates with the pilot Python and `tools/pilot/o2b-duty.py 22`. The 80 plastic/min, 26.67 fuel/min and 333 MW gross are targets. The last two refineries receive crude through a raised crossing. During cold start, verify the buffer level and downstream rates before diagnosing interrupted flow. Read pump, refinery and generator telemetry together. A single full-power reading does not prove sustained operation.

Electronics v13 reads `"east": "2146310950"` from r2.json. The R3 dock takes 100–200 plastic per transfer, preferring east dispatch. West may supplement above a 1,400-unit floor. The original floors for other users still apply. A missing east bin leaves the west-only route active. Inspect `eastSent`, `eastPlastic`, `r3Boards` and downstream computer receipts. These dock transfers require the local worker. This is an interim logistics arrangement pending the rail connection and a 30–60 minute operating buffer. The first east shipment was 113 plastic. Do not assume a continuous physical route.

### Vehicle operation and engine staging

The pilot keeps fixed freight active in a locally controlled wheeled vehicle. HM-1, C1, R1, R2 and the north dispatch workers require session test and local authority. The signs use bin totals while seated. Backpack and construction operations require the Pioneer on foot. The status field vehicle_freight records the game-side check. A change of possession invalidates previous commands.

For the Phase 4 rocket order, both Modular Engine outputs merge at 2147435212 and still reach Space Elevator Input6. The elevator no longer accepts loose engines. The first two paid-for output stacks were transferred to the empty unbelted container 2147417352 at (649.81, −662.18, 123.40). Each manufacturer at 50% uses 22 MW. The baseline for job p4-engines is 100 engines. The engine_stage ledger admits one full output at a time if circuit 8 has at least 120 MW spare, the battery has at least 95% charge and the warehouse reserves hold. A changed bin, an uncertain move or a changed rocket order stops further dispatch. Reconcile the final 25 engines before feeding a rocket manufacturer. Do not count staged engines as delivered rockets.

### N3 cooling and water works

[Water job](http://localhost:8650/#queue/n3-water) · [Hall design](http://localhost:8650/#queue/n3-cooling) · [3D plan](http://localhost:8649/?plan=n3&ppkg=F-N3&isolate=1) · [Flow drawing](http://localhost:8650/field/n3/N3-flow.png)

[Current Phase 4 plan](../../docs/phase-4-execution.md). Core 13 and water outlet 81 run at 25% on circuit 3. Two powered Mk.1 pumps at +112.53 m and +128.54 m lift the water to the +137.75 m tank socket. Water reached the blender. N1 outlet 42 feeds N3 via three elevated buffers. Outlet 40 still serves N2. The pressurizer runs at 62.5% for up to 75 m³/min per outlet. The Blender has delivered Cooling Systems. Measure sustained delivery under load. The pressure setting can return to 50% with the guarded N1-return-half command.

The 120 × 40 m hall occupies X828–948 Y864–904 at +136 m. Keep the hazardous crossing closed. Permanent freight, stairs and glazing remain open.

First line design uses a Blender at 40% and a Heat Sink Assembler at 64%. Confirm 60 m³/min nitrogen, 12 m³/min water, 24 Alclad Aluminum Sheets, 14.4 Copper Sheets and 4.8 Rubber per minute. The industrial buffer holds 40 minutes of nitrogen. Stage one hour of solid inputs at the docks. The first fill used 150 Alclad Sheets, 200 Copper Sheets and 100 Rubber. Check the receiving bins and machine inputs before reissuing. Reserve capacity to expand.

The first 400 systems include 200 to make 50 Turbo Motors for Particle Enrichment. The accelerator costs another 50 directly and 40 in ten Turbo Motors. Allocate 1,750 to rockets including 250 Turbo Motors. Gross demand is 2,240 with 250 rockets and 100 pasta outstanding. `r1-demand.mjs` includes the original N1 and one accelerator. The second well is accounted for separately in the N3 water receipt.

After any rebuild, recheck the save with `node tools/pilot/n3-water-check.mjs "$SAVE"`. Run base.py on studies/n3.json using a save with Petroleum Power, --drawings and --blueprints. Before publishing, run n3-duty-sheet.py, n3-survey.py and n3-water-sheet.py in the planner environment. Use tools/viewer/plans.mjs with the n3 run and the test viewer. The three custom sheets assume the recorded commissioning window, gross demand and footprint. Review evidence before changing them.

#### Installed N3 hall

[Field photo](http://localhost:8650/field/n3/N3-hall.png) · [Installed frame and utility routes](http://localhost:8650/field/n3/N3-survey.png) · [Live chain](http://localhost:3030/d/partner-chain)

The oversized builder stamp HUB-P1-N3-Works combines the six Mk.2 design tiles, the frame on 16 footings, lighting and both risers. Do not stamp the tiles on top. The placement anchor is (888, 881, 92) at yaw 0°. The model origin is one metre north of the game anchor. The floor is at +136 m. The issued pair lives under production/F-N3/issue in the N3 run. Window glazing and external stairs are outstanding.

Run `node tools/pilot/c2-asbuilt.mjs "$SAVE" --n3` against the installation save before cutting any pipes for pumps. The first check passed at 06:59 UTC on December 13. It matched all 577 elements, 124 ports, 5 conveyor routes, 8 internal wires and the 64.16 m feeder on tower 4. The feeder used 3 Cable beyond the blueprint bill. The release generator is tools/pilot/n3-issue.mjs. Its surveyed inputs are in commission. The 3D design depicts the base hall. Use the site survey DXF for supports, risers and proposed external lines.

The riser ends are connected. The autosave check in n3-utilities-check.mjs verifies 50 header entities, 34 reciprocal fluid joints and three additional power spans. Run it before regenerating the survey drawing.


#### Access and recovery

[Access drawing](http://localhost:8650/field/n3/N3-access.png) · [Access DXF](http://localhost:8650/field/n3/N3-access.dxf)

The crossing remains closed. The Pioneer lost 20 HP near (1308, 819) with no radiation reading, left the deck and died. The initiating cause is unknown. All seven stacks were recovered from the recorded crate after respawn at the HUB. The new 184 m gallery adds 46 solid walls and 23 roof slabs over the bend. Its short ends are open. The enclosure has passed a parts check only. Keep the automatic crossing disabled until the approach and landing are inspected. Provide a protected descent at (956, 880, 148) across the remaining 4 m gap to the +136 m floor. Avoid the P1 roof without a working suit and spare filters.

The issue order was `n3-access.mjs`, `p1-walk-check.mjs "$SAVE" --n3`, then `n3-gallery.mjs`. Do not place these again. Verify the installed spans and gallery from the repository root with `node tools/pilot/p1-walk-check.mjs "$SAVE" --n3 --gallery`. The first result matched all 810 pieces, including the 69 gallery pieces. Regenerate the drawing with `tools/planner/.venv/bin/python tools/pilot/n3-access-sheet.py`.

#### Material dispatch

C1 v20 uses `"n3":"2145915192"` in c1.json to enable low-priority N3 deliveries. Each transfer moves 200 items. The trigger levels and minimum HM-1 reserves are 400 and 4,000 for Alclad Sheets at ST-101, 200 and 2,000 for Copper Sheets at ST-102, and 100 and 1,800 for Rubber at ST-104. All three receipts are in commission/hall-delivery.json. Removing the n3 key disables this route. The local worker is required.

R3 and N3 compete for Copper Sheets. R3 needs 40/min at design rate and N3 originally needed 14.4/min and now consumes 18/min at 3 Cooling Systems/min. Electronics v15 counts sheets in all three R3 assemblers as well as the dock when deciding whether to send plastic. The R3 floor is 2,400 with "sheetFloor" set to 2400 in r2.json. The default is 3,000. Setting `"sheets":"2147267493"` in r2.json also permits the worker to return full 200-sheet output stacks from the three surveyed idle constructors when HM-1 has fewer than 3,400 sheets. The first three returns put 600 sheets back in HM-1. See commission/electronics-feed.json. Check sustained supply before accepting the line.

#### Second R1 lot and warehouse relief

Use batch 200 in r1.json and radioBatch 200 in r2.json. Both default to the first 100. Keep the Grafana stock threshold in sync. R2 can give R1 a small computer lot every two factory minutes while E1 has at least eight of both downstream inputs and both manufacturers still hold at least two computers. Full inlets can also release surplus. C1 v20 falls back to the casing bins ending 7656 and 7457, preserving 1,500 in each. Bin 7657 remains with R1. The optional westCoal route from platform 2146539189 keeps at least 2,400 coal, requires an idle unloading dock and preserves generator water slots. Monitor the six receipts and circuit 8 battery.

### Oil field plastic overflow

Collector v16 includes both surveyed oil docks. With relief and surplus enabled the collector transfers one full 200-unit plastic stack at a time above a local 8,000 reserve per site. Regular electronics deliveries can draw below this floor. Existing belts stay connected. When bay 7424 has no free slot and holds over 9,400, a validated return path permits one stack per 120 game seconds through receiver 7246. It must hold at most one queued stack and no plastic. The physical sorters fill storage before central overflow. When that path is busy, direct storage in 7423 remains available. When neither path can take a stack, pickups wait upstream. Check `oilPickups`, `lastOilSort`, `lastSpill`, `spillTotals` and the two bays. Track R3 withdrawals separately.

## W1 copper order for Nuclear Pasta

The 50/min powder setting draws up to 60 ingots/min through two measured inventory transfers. The local belt continues supplying 240/min. Four surveyed W1 smelters can each release a full 100 stack to Hamburg 7558. The group must have at least 250 in finished stock, 2,400 ore at the W1 receiving dock and 400 wire at each of three monitored outputs. The worker keeps 182 ingots at Hamburg. Only credited W1 quantities can be issued to the single CN-101 input. Each issue is at most 60 and reserves space in the preview for belt arrivals. Partial issues split the existing stack in the warehouse. A change that invalidates the quote leaves it in place.

The Foreman setting `powder_order` is an explicit finite order in the private queue database. It is bound to a live session epoch. Fields include the authorised cap, amounts staged and fed, latest two receipts and a pending operation. Every move has a durable pending record before dispatch. An uncertain debit or credit stops the lane. Compare the receipt, W1 output, HM-1 inventory and C6 inlet before clearing it. A timeout alone does not show which side received the stack. Check the save and the freight ledger after reload before authorizing further movements.

The order uses the existing paused flag and holds on a tripped or low grid, a different save, changed machine settings, completed pasta demand or enough material already at dispatch. An inactive worker does not reset machine clocks. For sustained local-only supply request `baseline` on C8 from 50% or `restore40` from 42%, then `restore` on C6. Verify pending and actual clocks across a cycle boundary. See [Phase 4 execution](../../docs/phase-4-execution.md) for the measurements.
