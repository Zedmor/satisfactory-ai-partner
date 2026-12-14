# 13 — Buildout principles

How we grow a base, for everyone who plans or builds here, human or agent. Every plan, tool change and in-game project
should follow these. If a plan breaks one, say which one and why. They follow how real industry plans plants, logistics
and storage, translated to the game.

## Structure

1. **Plants trade only through docks.** A plant (or block) takes its inputs at an input dock and delivers at an output dock,
   each with buffer storage. No belt runs from one plant's machines into another plant's machines. Every plant has a
   contract: items and rates per minute at named docks. Every output names its consumer before the plant is built:
   another plant, the hub, an unlock (with the quantity it takes) or the sink for the overflow. An output whose only
   consumer is a one-off unlock fills its dock and stops the plant, so it needs a later consumer or the sink. Real world:
   warehouses and buffer stock decouple plants, so one stop doesn't stall the chain; buyers sign for the output
   (offtake agreements) before the plant is financed, and they set its size.
2. **Buffers are sized in minutes.** 30–60 minutes of throughput at each dock (industrial storage, fluid buffers), more for
   items that arrive in batches by train or truck.
3. **Scale out, not up.** Capacity grows by adding identical blocks, not by enlarging or rewiring a plant. A block is sized
   to a standard flow (one belt of the current tier, or one freight wagon per train trip). Real world: "numbering up" in
   process plants, "copy exactly" in chip fabs.
4. **Few blueprints, each with its bill of materials.** Reuse designs across plants (blueprint library, `library.mjs`).
   Accept at most 8 % more materials to save blueprints, hand-made joins and ground area (the optimizer's rule). The
   unit of construction is "blueprint B07 × 4", and its materials are known before building.

## Logistics

5. **Rail is the backbone, and it comes first.** The line to a new site is built before the plant. First it brings the
   building materials to a yard at the site's station. Then it brings the plant's inputs and takes its output away, so
   trains run loaded both ways. Trains carry bulk between districts; belts only inside a district. Trucks do the last
   mile: from a truck depot at a trunk station to a site or outpost off the line, and for small flows. Drones only for
   small remote flows. Transport scales by adding trains, wagons and platforms, not by laying more long belts. Real world:
   a cement works gets its rail siding during the site works, so steel and equipment arrive by rail; later coal comes in
   and cement goes out on the same siding. Mines build the railway as part of the mine (Roy Hill: 344 km of rail and a
   port before the first ore). An on-site concrete plant is among the first things built on a large project.
   Logistics uses a few standard designs, the same everywhere:
   - **Hub module HM-1** (docs/18): a 120 × 40 m building on its own rail siding, with the trains and trucks at L0 and
     the storage floors above. Bays of one item (two containers), 12 per storage floor. The yard has L0 only; a
     district depot has one storage floor; the central hub has two. More items mean another floor or another module.
   - **Terminal (L0 of the module):** unload platforms, truck stations and collector belts feed one mixed inbound line;
     Smart Splitters sort it into the bays on the floors above, and the overflow rides back out, so a mixed car never blocks.
   - **Collector belt:** one mixed belt that picks up from a plant's output docks and runs into the module's belt dock,
     instead of one belt per item.
   - **Yard (HM-1/Y) at each site's station:** the module's L0, with unload platforms into four industrial containers
     each, mixed. The builder takes from any of them; storage floors can be added later.
   - **Trains:** one locomotive and up to 4 cars, the length of a module's platforms. More traffic means more trains,
     not longer ones; longer trains only for direct bulk lines.
   - **Truck depot:** the truck court of a module, with a one-way service road joining the district road at both ends;
     roads cross the rail only on bridges.
6. **Hub for many small flows, direct lines for a few big ones.** A central freight station and warehouse serves the many
   low-volume items; dedicated trains serve the few high-volume flows (ore to smelters, ingots to plate lines).
7. **Refine at the source, assemble at the centre.** Process next to the nodes when it cuts volume or needs local inputs
   (water, fluids, coal): ingots, concrete, plastic, aluminium. Assemble components and final parts near the hub.

## Land and utilities

8. **Zones and serviced plots.** A base has districts (resource towns, production district, power, logistics hub). Each
   district is a grid of standard plots (multiples of the 40 m Mk2 tile on the 8 m foundation grid) along a rail siding,
   with power and docks ready. Keep corridors (rail, power, pipes) and empty plots reserved for growth.
   The rail network is planned whole, with today's stations and the future ones; only the legs in use now are built, and
   the others stay reserved corridors. Every line is double track with block signals, and every station keeps room for
   4 platforms. Capacity grows in this order: more cars, more platforms, more trains on the same track. The plan
   reports trains per hour against capacity, and G0 asks for at least 2x room on the busiest segment.
9. **Utilities are infrastructure.** Power is planned ahead of demand with 20–30 % headroom and a backbone grid. Water is
   local to each site that needs it; no critical generator depends on a long shared pipe.

## Process

10. **Plan, build, measure, repeat.** Read the save, compare it with the plan (as-built, G5), plan the next stage. Every
    project has work packages, stages and materials per stage, checked against what is in storage (`project.mjs`).
11. **Brownfield: never stop production to rebuild.** Build the new beside the old, connect the old plants to the docks
    as suppliers, and retire them item by item when the new blocks cover the item. Dismantling refunds every material,
    so replacing costs time, not resources.
12. **Plans match the technology tier** (save tier, MAM research, alternates). Before tier 4 there is no Blueprint
    Designer: plans are built by hand.
13. **Verify before accepting.** Gates G0–G4 offline for every plan; a design that fails its blueprints (G4) is replaced
    by the next candidate. Nothing is calibrated in the game until the docs/07 experiments are done; say what is only
    verified offline.
14. **One source of truth.** `masterplan.json` for the base, `layout.json` for a site. Drawings, blueprints, the library
    and the 3D plans are generated from them; never hand-edit outputs.

## Game facts the plans rely on

- Foundations need no support. Filling the ground under a slab is optional (looks), so it is not in the materials.
- The terrain cannot be dug; resource nodes are fixed; the ground in our viewer is approximate.
- Fluids need head (pumps) to rise; keep fluid plants low and close to their source.
- Belt tiers cap a flow (Mk4 480/min, Mk5 780/min); a miner Mk2 on a pure node gives 240/min.
- Blueprints belong to one save session, the game reads them when a session loads, and a blueprint is capped by the
  designer cube (Mk1 32 m, Mk2 40 m, Mk3 48 m).

See [14](14-buildout-plan.md) for the current plan for the "test" session, built on these.
