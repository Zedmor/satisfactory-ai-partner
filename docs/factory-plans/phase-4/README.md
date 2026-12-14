# Phase 4 build roadmap · Hamburg factory

**Build the oil and circuit-board supply first. Open aluminum and quartz in parallel.** The live factory had two board assemblers making **5.65 of 15 boards/min**. Both held 200 copper sheets, with just one and three plastic in their respective input buffers. The high-speed connector manufacturer had **100 finished connectors waiting** and another 100 were already at its consumer. Keep that manufacturer. Put the next electronics capacity where it feeds boards and computers.

This is a build plan for the live session `test`, sampled December 8, 2026 at about 22:26 Pacific. Mk.2 blueprints and Mk.4 belts are unlocked. All four final recipes still need milestones. The [capacity ledger](capacity.csv) covers every standard recipe and source from the ground to the Elevator. The [first designer project](circuit-board-pair.json) sizes a repeatable two-assembler cell.

## First action on site

Trace the plastic feed to the two existing board assemblers at **(630, −681, 109)** and **(633, −672, 109)** metres on circuit 2. Supply the pair with **60 plastic/min and 30 copper sheets/min**. With the output belt draining, measure **15 boards/min for 30 minutes**. Both assemblers already exist and have copper sheets. Before placing the second pair, reserve its own feeds and 30 MW on the receiving circuit.

Track revisions, designs and acceptance checks in the [live expansion project](http://localhost:3030/d/partner-expansion-project/expansion-project-plan?var-project=phase-4). The [Mk.2 circuit-board job](http://localhost:3031/jobs/6f45b920-60ed-4c25-94d2-adec4a63eef0/) includes the process tile, optional hall, CAD, placement coordinates and the estimated construction kit.

## Order and design rate

Keep the existing planning horizon of **1,000 productive minutes** after all four lines are supplied. Construction, research, commissioning, milestone stock and outages extend elapsed time. Machines can start banking the first two parts while the rocket and accelerator lines are under construction.

| Elevator dispatch | Still owed | Target/min | Final workstation | Reserved inputs per minute |
|---|---:|---:|---|---|
| Assembly Director System | 500 | 0.50 | 1 assembler at 66⅔% | 1 Adaptive Control Unit + 0.5 Supercomputer |
| Magnetic Field Generator | 500 | 0.50 | 1 assembler at 50% | 1.25 Versatile Framework + 0.5 Electromagnetic Control Rod |
| Thermal Propulsion Rocket | 250 | 0.25 | 1 manufacturer at 25% | 0.625 Modular Engine + 0.25 Turbo Motor + 0.75 Cooling System + 0.25 Fused Modular Frame |
| Nuclear Pasta | 100 | 0.10 | 1 particle accelerator at 20% | 20 Copper Powder + 0.10 Pressure Conversion Cube |

The ledger shows total simultaneous demand, individual machine rates, whole machines, clocks, live configured capacity, minimum additions, input streams and coproducts. Its “minimum extra” column assumes the listed capacity can be reserved. If another factory needs that supply, add its measured use to the campaign requirement before ordering machines. The “dedicated machines” column sizes an independent replacement for the entire recipe. These are two build scenarios. Select one allocation per recipe. Clock percentages refer to the dedicated scenario. Production readings capture a moment in time and can drop to zero when an output fills.

## Build sequence and handoffs

| Build order | Work to release | Completion check |
|---|---|---|
| **1 · Stake the site and stabilize power** | Use the Elevator at **(721, −902)** as dispatch. Stake an approach from the existing Hamburg Hauptbahnhof station at **(784, −932)** before placing any machines. Give power, materials receiving, and finished parts their own space. Research clock control. Commission independent generation in banks as loads grow. | Record 30 min of grid draw, available generation and battery trend. Release new loads against the power budget below. |
| **2 · Oil and circuit boards** | Extend the polymer field by the existing oil extractor at **(496, 7)**. An unused normal node at **(526, −89)** adds 120 m³/min. Add five plastic refineries to the current five. Restore a guaranteed **60 plastic + 30 copper sheets/min** to the two existing board assemblers. Build the new Mk.2 board cell alongside receiving. Add one computer manufacturer. | With both board pairs available, demonstrate **25.3 boards/min** under downstream load. Reserve 18.8 for computers, 5 for Adaptive Control Units and 1.5 for connectors. Deliver 4.7 computers/min total. |
| **3 · Metals and copper** | Reserve **461.53 copper ingots/min**. One extra pure node with a Mk.2 miner at **(−218, −1453)** complements the current 240 ore/min. Add seven smelters to nine for 480/min. Dedicate four of the 16 smelters and their 120 ore/min to the future powder line. Use the other twelve for wire, sheets and aluminum. Extend iron, frames and steel using the ledger. | Prove deliveries to the actual receiving belts. Wire needs 397/min, cable 157.5, screws 464, and steel pipe 57.75. Make wire, cable and screws in their consuming district. Keep steel and iron feeds to each district identifiable. |
| **4 · Aluminum and quartz, alongside steps 2–3** | Fund Bauxite Refinement. Survey normal bauxite **(26, 98)**, impure quartz **(550, −1306)** and a water intake with a practical route to coal. Build the recycling loop described below. Make casing, alclad sheets and crystal oscillators. Reserve milestone output in labeled bins. | Produce **60.55 aluminum ingots/min**, divided into **28.7 casings + 17.5 alclad sheets/min**, and **0.35 crystal oscillators/min**. Verify that scrap water keeps flowing when downstream storage briefly fills and restarts. |
| **5 · Open the two early Elevator lines** | Buy Control System Development and Nuclear Power. Reuse existing ACU, supercomputer and framework lines after proving spare output. Add an automated wiring assembler, a control rod assembler and the two final assemblers. | Sustain **1 ACU**, **0.5 supercomputer**, **1.25 versatile frameworks** and **0.5 rods/min** at dispatch. Route each final item to its own counted buffer. |
| **6 · Nitrogen and advanced components** | Buy Advanced Aluminum Production. Survey the nitrogen well near **(847, 992)**. Place one pressurizer on its core and an extractor on a pure satellite. Pipe gas to the aluminum district. Site a heat-sink assembler, one cooling blender and one fused-frame blender there. Build one radio control unit manufacturer in electronics. | Deliver **52.5 m³ nitrogen/min**. Produce **3.5 heat sinks**, **1.75 cooling systems**, **0.35 fused frames** and **0.7 radio control units/min**. Keep the milestone bins separate so they can fill before the final branches take their share. |
| **7 · Rockets and pasta** | Buy Leading-Edge Production. Commission the turbo motor manufacturer, then the rocket manufacturer. Bank components for Particle Enrichment. Commission the powder constructor where the four reserved smelters are, a pressure cube assembler, and finally the accelerator on a separately switched feed. | Split cooling **1.0 to turbo motors / 0.75 to rockets**. Split fused frames **0.25 to rockets / 0.10 to cubes** and radio control units **0.50 to turbo motors / 0.20 to cubes**. Prove all four final rates together. |

![Phase 4 site survey with candidate intakes and existing factories](site-survey.png)

## What to build and what to reuse

| Processing equipment | Minimum new with existing lines reserved | Dedicated build from empty foundations |
|---|---:|---:|
| Constructors | 20 | 71 |
| Assemblers | 11 | 30 |
| Smelters | 9 | 29 |
| Refineries, including residue treatment | 8 | 15 |
| Manufacturers | 5 | 11 |
| Foundries | 2 | 7 |
| Blenders | 2 | 2 |
| Particle accelerator | 1 | 1 |
| **Total processing machines** | **58** | **166** |

Start by reserving finished output from the existing ACU, supercomputer, heavy-frame, framework, modular-engine and connector lines. Give each export one labeled pickup point at the edge of the old factory. Build aluminum, cooling, and final assembly on fresh foundations. For the middle of the chain, duplicate a recipe locally if sharing it would require an extra cross-factory return belt. The ledger gives the exact machine count for each choice. Miners, well equipment, generators, sinks and freight infrastructure are separate from these processing totals.

## Resource contracts

Rates are aggregate campaign supplies. Existing extraction is the installed maximum across the save. Power plants, personal stock and other consumers can already have claims on it.

| Source | Campaign/min | Installed/min | How to supply it |
|---|---:|---:|---|
| Iron ore | 505.31 | 720 | Reserve 307.69 for iron and 197.63 for steel on separate branches. |
| Copper ore | 461.53 | 240 | Add one pure Mk.2 extraction line, 240/min. Split into independent 120 powder and 341.53 general copper feeds. |
| Coal | 227.90 | 960 | Steel takes 197.63 and scrap takes 30.28. Verify coal generation remains supplied before diverting any miner. |
| Limestone | 121.50 | 120 | Open a second line. A nearby unused pure node is at (696, −1004). Alternatively raise existing extraction after clock research and belt verification. |
| Caterium ore | 68.40 | 120 | Reserve 22.8 ingots and 114 quickwire/min. If non-project consumers exhaust the reserve, the unused normal node (1038, −949) supports another 120 ore/min. |
| Crude oil | 313.91 m³ | 240 m³ | Add one normal extractor. Allocate 285.60 to plastic and 28.31 to rubber. Use two independent Mk.1 pipe paths. Independent power-station crude is additional. |
| Bauxite | 60.55 | 0 | A normal Mk.2 miner supports 120/min and later expansion. |
| Raw quartz | 40.775 | 0 | An impure Mk.2 miner supports 60/min. Allocate 30.275 to silica and 10.5 to quartz crystals. |
| Nitrogen | 52.50 m³ | 0 | One pure satellite supports 120 m³/min. Feed cooling 43.75 and fused frames 8.75. |
| Fresh water | 69.30 m³ | 1,200 m³ | Place local water extraction. Aluminum needs 60.55 net and cooling needs 8.75. Existing water can be committed to generation. |

**Aluminum loop.** At campaign rate, the alumina refinery takes 90.825 m³ water/min, the scrap refinery returns 30.275, and the foundries consume 75.6875 silica/min. Feed all 25.2292 silica/min from alumina back to the foundry line and manufacture the remaining 50.4583. Limit makeup water after priming and prioritize the return. For faster milestone stock, the same two refineries and two foundries support 120 ingots/min at clocks of 100%, 50%, and 100% on each foundry. At that rate provide 120 bauxite, 60 coal, 120 fresh water and **100 additional silica/min**. That silica alone needs 60 raw quartz/min and three silica constructors. Add quartz capacity before also drawing for oscillators at this setting.

**Oil outlet.** At campaign rates, plastic and rubber make 114.075 m³ heavy oil residue/min together. Two residual-fuel refineries can turn this into 76.05 m³ fuel/min. Four fuel generators offer an 80 m³/min outlet at full clocks. Reserve or add those consumers and track the fuel level. Keep the existing petroleum-coke outlet and a sink available for surplus or generator downtime. Verify any current coke/fuel commitments before reallocating residue. Electricity recovered from this variable stream is extra to the independent generation plan.

## Power release

Circuit 2 showed **1,022 MW draw, 1,375 MW generation and 1,961 MW connected maximum**. Circuit 0 showed 225 MW draw and 901 MW maximum on 450 MW generation. They are separate grids. Put new loads and their generation on the same grid and meter each bank.

The minimum-addition case contains **58 new processing machines** including residue treatment. At full clock on the 57 conventional machines and the planned 20% accelerator clock, allow about **1.16 GW** of extra processing peak. This envelope covers a peak of about **179 MW for pasta at 20%**. A 100% pasta recipe can peak at **1,500 MW**. Before clock control is available, keep the accelerator off. Separately budget extraction, the **150 MW** well pressurizer, rail, pumps and sinks. A dedicated replacement of all campaign production is a larger power case. [Particle Accelerator power](https://satisfactory.wiki.gg/wiki/Particle_Accelerator)

A repeatable independent **1 GW bank** uses two standard fuel refineries, four 250 MW fuel generators and 120 m³/min of dedicated crude. Sink or consume 60 polymer resin/min per bank. Gross capacity excludes the bank’s own pumps, refineries and sink. Reserve space for three banks plus a fourth expansion bay. The two unused pure oil nodes near **(−370, −78)** and **(−390, −104)** together supply 480 m³/min at base clock. Use separate pipes for each 120 m³/min bank. Build and load-test one before repeating. Add banks until dependable generation on the receiving grid exceeds the simultaneous planned peak, including utility loads, by **15%**. Recheck under load for 30 minutes with stable battery charge.

## Mk.2 layout and migration

- **Standardize the interfaces first.** A Mk.2 design occupies up to 40 × 40 × 40 m, or five by five foundations. Align stamps to one world-grid orientation. Put inputs on the receiving face, outputs on the opposite face, and one visible power connection at the service aisle. Leave a foundation-wide aisle between rows and reserve the next parallel row for expansion. Use a separate accessible belt floor for crossings. [Blueprint Designer dimensions](https://satisfactory.wiki.gg/wiki/Blueprint_Designer)
- **Make the first stamp the board pair.** Two standard assemblers at 100% take 60 plastic and 30 sheets for 15 boards/min and 30 MW. Use separate labeled incoming belts and a single board output. Keep an empty approach to the power connector and both manifolds. Place one new pair, then feed or rehouse the two existing assemblers. Four assemblers give 30/min installed. Settle at 25.3/min once buffers fill. The [designer calculation](circuit-board-pair.json) verifies the process sizing. In-game placement and port fit are commissioning steps.
- **Move compact intermediate products between districts.** Ship plastic, rubber, frames, controls and cooling systems on labeled routes. Make powder beside its copper supply so that only 20 powder/min travels to dispatch. Bring nitrogen by dedicated pipe. Keep the aluminum water loop within one district. Use current Mk.4 belts where a local merged stream exceeds 270/min. Split the 464 screws/min by consuming line to leave space on each belt.
- **Size freight by the trip.** Reserve a separate platform or lane for each bulk export, measure a loaded round trip, and stage at least two trips of stock at the receiver. For an eight-minute circuit, 101.2 plastic/min for boards alone needs 810 delivered each trip and about 1,620 at receiving. Put item, destination and promised rate on both ends. Check the unloading belt during the docking cycle.
- **Cut over one consumer at a time.** Run a new branch into a labeled receiving bin, fill it, switch one consumer and measure 30 min of normal draw. Keep the old belt reachable until the new supply holds and the old factory’s stock trend is stable. At final acceptance measure 100 productive minutes across all four buffers plus Elevator deposits. Expect approximately **50 director systems, 50 generators, 25 rockets and 10 pasta**, allowing one recipe cycle at either edge.

## Unlock bins

Fund these separately from the 1,000-minute production order. The live sample had 772 motors and 4,800 rubber in storage. It showed 100 computers and 50 heavy frames in machine inputs, 30 more heavy frames on the player, and zero heavy frames in surveyed storage and machine outputs. Reserve another **20 heavy frames** for Bauxite Refinement if drawing those buffers. Using machine inputs also creates a replenishment job. Recheck inventories at pickup.

| Unlock | One-time delivery |
|---|---|
| MAM Overclock Production | 1 Power Shard, 50 Iron Plates, 50 Wire. Blue Power Slugs research is already purchased. |
| MAM Quartz branch | Quartz 10 raw quartz, Quartz Crystals 20 raw quartz, Silica 20 raw quartz if needed. Crystal Oscillator requires 100 Quartz Crystals and 50 Reinforced Iron Plates. |
| Bauxite Refinement | 100 Computers, 100 Heavy Modular Frames, 250 Motors, 500 Rubber |
| Control System Development | 200 Alclad Aluminum Sheets, 400 Aluminum Casings, 200 Computers, 1,000 Plastic |
| Nuclear Power | 50 Supercomputers, 200 Heavy Modular Frames, 1,000 Cable, 2,000 Concrete. This unlock supplies the magnetic generator and control rod recipes. |
| Advanced Aluminum Production | 50 Radio Control Units, 200 Aluminum Casings, 400 Alclad Aluminum Sheets, 3,000 Wire |
| Leading-Edge Production | 50 Fused Modular Frames, 100 Supercomputers, 1,000 Steel Pipe |
| Particle Enrichment | 50 Turbo Motors, 100 Fused Modular Frames, 200 Cooling Systems, 2,500 Quickwire |

Use the live locator to survey coordinates in metres. Node availability was reported by telemetry. Terrain, route clearances, platform utilization and water intake locations need an in-game survey. The plan uses standard recipes and omits stock deductions, Somersloops and alternate recipes. Freight, building materials and milestone deliveries are additional. [Item locator](http://localhost:3030/d/partner-locator/item-locator) · [Production planning](http://localhost:3030/d/partner-production) · [Power operations](http://localhost:3030/d/partner-power) · [Live Elevator](http://localhost:8080/getSpaceElevator)
