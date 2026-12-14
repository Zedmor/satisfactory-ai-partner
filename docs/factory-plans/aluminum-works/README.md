# Dordrecht aluminum works

## Issue 02 · freight and map release

Line A has a fixed stamped layout and a proposed supply plan. The copper smelter stays in the Mk.2 stamp. A proven ingot delivery bypasses it at the sheet assembler. Field belts, vehicle stations and architectural finishes are separate site work.

| Material | First field test | Acceptance | Surveyed fallback |
| --- | --- | --- | --- |
| Bauxite | Drive BX to GATE and back. The unloading apron still needs a footprint outside the service street. Provide fuel and a receiving buffer. | Three automated round trips averaging at least 120/min with docking included. Target a 10-minute cycle for Line A. | B1 belt from the eastern node. Walk B-CLIFF before placing lifts. |
| Coal | Take consumer-priority overflow from the Hamburg coal chain near F22. | Deliver 1,800 extra in 30 min with existing consumers served and no net drawdown of upstream stock, over at least one replenishment cycle. | Compare C-S with the longer B2 route. |
| Raw quartz | Stake the approach from Q-N, the northern impure node. | 60/min at the shed. Allow a second northern feed at Q-B for Line B. | B3 from the eastern normal node. |
| Copper | Trace CU to the local smelters. Route ingots directly to sheet assembly. | Deliver 300 extra ingots in 30 min with normal consumers served and no upstream stock drawdown. | B4 ore into the built-in copper smelter. |

The protected baseline includes one 168 × 56 m shed at (696, −624, 140), the reserved repeat at (696, −712, 140), and one shared power island at (704, −272, 148). Four baseline mine allowances are retained until freight trials settle the purchased quantities. Allow for vehicle fuel and truck-station power separately. Retest the reserve after choosing a route. The architectural study shows field finishes beyond the stamps. The two glazed roof strips require replacing panels after stamp placement.

[Interactive survey map](http://localhost:3033/project-map.html) · [Regional CAD](http://localhost:3033/project-routes.dxf) · [Field atlas](http://localhost:3033/survey-atlas.pdf)

The [release manifest](http://localhost:3033/release-manifest.json) covers the drawings, map, plan, kit ZIPs and both 3D studies. Run `check-survey-release.py SURVEY_DIR --installed SESSION_BLUEPRINT_DIR` to compare a local issue with the installed game files.

## Earlier survey issue · Hamburg terrace

Fit one 168 × 56 m process shed on the south terrace and reserve the north row for a second line. Stake the campus from (696, −712) to (872, −560) and test Z 140 m. Survey the shared power island from (704, −272) at Z 148 m. Procurement counts one process shed and one power island. [Interactive model](http://localhost:3033/aluminum-model.html) · [Survey atlas](http://localhost:3033/survey-atlas.pdf) · [Current kit, costs and drawings](http://localhost:3031/jobs/4f4ecf2f-ff54-5de1-8e1d-fdeae27ea660/)

## Earlier six-hall study

The following sections document the original district layout and the process basis for the new shed. Use the current survey issue for placements, construction costs and utility alignments.


Build a dedicated 1 GW oil-fired power island and five aluminum buildings. All ore, water, coal, copper and fuel come from independent sources. Deliver 60 casings and 30 sheets/min. Survey both sites and cold-start power before enabling the works.

## Construction

Survey the proposed power house near the normal oil node (494, −47, 132 m) and test the new shore intake near (1257, −320, 80 m). Stake the service street and utility corridors.
1. Check fuel generator and architectural build menus; fund Bauxite Refinement, MAM Silica and clock control. 2. Install the power house, its resin sink, buffer and starter. Prove 1 GW isolated. 3. Place Receiving, Wet, Dry, Finishing and Dispatch kits from placement.csv. 4. Install dedicated extractors, complete tile seams and connect ports from connections.csv. 5. Start fresh alumina and scrap with empty product bins. 6. Prove steady output, blocked-output restart and outbound handover.

## Site

Proposed 176 × 152 m plot west of Dordrecht Centraal. The two existing water extractors at (1248, −297, 80) and (1257, −320, 80) establish a water source nearby. The 00:35 Pacific telemetry snapshot contains 129 factory machines, 667 belts and 107 lifts across the save. No configured aluminum chain appeared. No monitored machine, extractor, generator, belt, lift, storage or station bounds intersect the candidate rectangle. Terrain, rails, foundations, pipelines and intake depth still require a site walk. All coordinates use game X/Y/Z in metres.
The eastern normal bauxite site gives a dedicated route to the Dordrecht district, away from the main Hamburg factory. Keep the western bauxite option from the Phase 4 roadmap in reserve. The separate power house has a proposed 120 × 80 m pad from (530, −24) to (650, 56) beside the normal oil node. Confirm terrain, elevation and line clearance for both sites. Use each kit’s placement.csv with local Y south in the game.

## Output

Two segregated products for the Phase 4 plan: 60 casings/min and 30 Alclad Aluminum Sheets/min. The campaign consumes 28.7 and 17.5 respectively. Label and reserve those deliveries first. The rest, 31.3 casings and 12.5 sheets/min, can fill milestone and construction stock. This design consumes all 120 ingots/min at full output.

## Machines

Receiving house 40 × 56 m: four single-item bins and one copper smelter. Wet hall 64 × 56 m: two Alumina Solution refineries at 66⅔% and 33⅓%, one Aluminum Scrap refinery at 50%. Leave refinery stacks clear of the roof. Dry hall 56 × 56 m: three silica constructors at 100/100/66⅔% and two full-clock foundries. Finishing 80 × 56 m: one full-clock casing constructor and one full-clock sheet assembler. Dispatch 40 × 56 m: two product bins and outbound belt docks. Keep the 40 × 56 m adjacent plot clear for expansion. Power house: two full-clock fuel refineries and four full-clock 250 MW generators. Field utility equipment: four biomass starters, one oil extractor, one basic fuel buffer, one dedicated resin sink and three switches.

## Inputs

Budget four dedicated Mk.2 miners. Credit existing coal or copper only after automated deliveries pass the tests in the [warehouse supply plan](warehouse-supply.md). Normal bauxite (1060, 505, 98) at 100% supplies 120/min. Impure coal (1511, 753, 97) at 100% supplies 60/min; the existing local coal miners serve other loads. Normal raw quartz (1901, −173, 95) at 50% supplies 60/min. Pure copper (1499, 47, 155) at 4.17% supplies about 10/min. One smelter at 33⅓% makes 10 ingots/min. All four nodes were unexploited in the survey. Keep future oscillator quartz on a separate allocation. Gross water 180 m³/min, recovered 60 and fresh intake 120. New utility intake: 120 m³/min crude on the unexploited normal node (494, −47, 132). Keep the existing plastic extractor and coal generators on their existing supply.

## Water

Install one dedicated 120 m³/min extractor. Run one Mk.1 fresh pipe only to the 80-bauxite/min alumina refinery, and return all 60 m³/min from scrap only to the 40-bauxite/min refinery. Split bauxite three ways, merge two branches to the fresh refinery (80/min) and send one branch to reclaim (40/min). Both discharge solution into the common 120 m³/min scrap feed. Keep the return pipe short and level; do not cross-connect the two water pipes. Keep pump service space where the intake rises to the wet floor. Confirm head lift once the floor elevation is staked. Fresh-water capacity becomes reserved after an intake placement test.

## Power

New isolated works circuit; existing grid contribution 0 MW. The normal oil node (494, −47, 132 m) supplies 120 m³/min crude to two standard fuel refineries. Four generators consume 80 m³/min fuel and produce 1,000 MW. Run 60 resin/min to a dedicated powered sink. Budget 157 MW production machines + 60 MW fuel refineries + 166 MW auxiliaries = 383 MW. The 166 includes four miners (60), water extractor (20), oil extractor (40), resin sink (30), and up to four Mk.1 pumps (16). At 15% reserve require 440.45 MW; margin above that reserve 559.55 MW. Exclude the standby biomass burners from dependable capacity. Main-grid tie normally open; grid 2 measured 1,150 MW capacity, 1,005.3 MW drawn and 1,991 MW configured maximum at 00:44 Pacific.

## Logistics

Four labeled single-item belts enter receiving. Carry bauxite and coal to wet, quartz to dry and copper ingots to finishing. Use Mk.3 belts or better on the 180 scrap and 150 silica trunks. Send 50 refinery silica plus 100 manufactured silica to casting. Route all 50 byproduct silica plus the 25 from the underclocked constructor to foundry A. The other two constructors send all 75 to foundry B. Each foundry takes 90 scrap and 75 silica; merge 120 ingots into the finishing feed. Branch 90 to casings and 30 to sheets by machine consumption. Route belt crossings on a common rack above the 16 m service street; keep all process fluids in the wet block. Provide separate bins and separate outbound belts for sheets and casings. Prove spare freight capacity or use two dedicated belts to the consumer. At 10 minutes between pickups the minimum payload is 600 casings and 300 sheets. Place any optional sink after labeled storage/consumer branches with smart splitter Overflow only. Resin has a dedicated sink belt. Fuel stays at the oil field; carry electric power to the campus. The full 40-row interconnection schedule identifies machine tags, rates and tiers.

## Materials

Whole-project procurement.csv adds the six kit bills to field-equipment.csv without double-counting. Field equipment includes four mines, one water and one oil extractor, starter, three switches, buffer, resin sink, external fittings and up to four pumps. Budget 44 street foundations, route-dependent external belts, pipes, poles, lifts, cables and outbound transport separately. Bring 200 Solid Biofuel. The full kit includes 332 Silica in its shells. Bauxite Refinement costs 100 Computers, 100 Heavy Modular Frames, 250 Motors, 500 Rubber. Check Petroleum Power if the build gun lacks the generator (100 Motors, 100 Encased Industrial Beams, 200 Rubber, 200 Plastic).

## Blueprints

Use the six DW Mk.2 kits: Power, Receiving, Wet, Dry, Finishing and Dispatch. Each has CAD, rendered views, measured tile centres, a port schedule, blueprint files, bill of materials and offline checks. Finishing replaces the earlier standalone sheet module; the earlier module needs manual selection of the Alclad recipe. Place the full finishing hall once. Wet and Power contain their internal process pipes or manifold. Connect numbered tile couplings and field distribution using the manifests. The combined download is in the Power job: http://localhost:3031/jobs/e4596c9e-f7b5-5187-a9fc-2e92134a7a4f/dordrecht-works.zip

## Commissioning

Open WORKS and GRID TIE. Cold-start on four standalone biomass burners. Run the oil pump, one refinery, resin sink and required lift pumps; prefill the fuel buffer to 200 m³. Start one 250 MW generator, disconnect biomass, start the second refinery and bring the remaining generators online. Under aluminum load confirm stable buffer, resin clearance, 1,000 MW available and no biomass consumption for 30 min. Verify 1,800 casings and 900 sheets over 30 minutes after filling manifolds, confirm 60 m³/min return water, and test blocked dispatch and restart. Deliver both products to the consuming district. Record results before marking complete.

[Field guide](commissioning.md) · [Connection schedule](connections.csv) · [Procurement](procurement.csv) · [Capacity](capacity.csv)

## Automated warehouse supply

Start with Hamburg dispatch and Dordrecht receiving on the existing rail corridor. Survey the north terrace as an optional bulk feeder. The [warehouse network plan](warehouse-supply.md) covers station expansion, tractor feeders and the concrete pilot. The [terrain comparison](hamburg-warehouse-site.png) shows the candidate bulk sites.

## Architectural study of Line A

[Street elevation](http://localhost:3033/architecture-elevation.png) · [Orbit the model](http://localhost:3033/architecture-study.html)

The north elevation faces the shared service street. Numbered signs identify receiving, dry process and refining from the road. The receiving canopy spans four ore intakes. Two glazed, north-facing raised roof strips admit daylight above the enclosed bays. The wet bay has an open roof around its three stacks. A ladder at the east end serves the short gallery outside dry processing.

Trial one 8 m facade bay on the north side of dry processing, from world X 768 to 776 at Y −624, slab Z 140 m. Fit columns, an upper beam, a window and one section of gallery. Walk the service strip, check the wall opening and test a blueprint snap to the next bay. Extend the treatment in 8 m increments after the trial. Use Structural Solutions I-beams for visible frames and utility supports. Apply Factory Props at receiving to identify material staging.

The presentation model includes field finishes beyond the issued Mk.2 stamps. For the daylight strips, replace the corresponding 8 m roof panels after placement, at local X 8–96 m and Y 8–16 or 32–40 m from the shed's northwest corner. Keep the roof opening, glazing and slope together as one repeatable module. Architectural quantities remain outside the current procurement release until the trial confirms piece selection.
