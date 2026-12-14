# 6. Module standard ("container modules"): DRAFT v0

Goal: factories built from **standard, stackable, connectable blocks** with known inputs and outputs, like Factorio "city blocks". The planner chooses how many of which module, the layout step places them on a grid, and the builder mod generates any that are missing. Every number below is a **starting point that has to be tested in the game**.

## Why

- **Planning gets simpler.** A module has fixed rates, so planning becomes "how many Motor cells", not individual machines and belts.
- **Layout gets simpler.** Ports sit in fixed positions, so modules connect by being adjacent or stacked, with no custom routing.
- **Reuse.** A module is generated, tested in the game once, then reused. Upgrading means swapping in its higher-tier version.
- **Safety.** The AI picks and places known-good blocks and never writes geometry.

## Grid and cells

| Item | v0 proposal | Notes |
|---|---|---|
| Base grid | 8 m foundation grid | Blueprints snap to foundations when placed |
| Cell footprint | 4×4 foundations = **32×32 m** | Big machines take several cells (1×2, 2×2…). Generated blueprints aren't limited by the Designer's size. |
| Storey height classes | **S**: smelters, constructors · **M**: assemblers, foundries, manufacturers · **L**: refineries, blenders, particle accelerators, quantum encoders (multi-cell) | Measure machine heights in the game. FactorySpawner's `MachineConfigList` has measured footprints. |
| Floor | Each module includes its floor (foundations), so the next module stacks on its roof | Use one fixed foundation thickness everywhere |
| Orientation | Inputs on the **back** face, outputs on the **front**. The sides carry power and bus pass-through. | Matches FactorySpawner's row layout (splitters on one side, mergers on the other) |

## Ports

- **Slots:** each face has a fixed number of port slots at fixed offsets and heights, e.g. 4 slots at 4, 12, 20 and 28 m along the face, at belt height.
- **Port record:** `{face, slot, kind: belt|pipe, dir: in|out, item, ratePerMin, tier}`.
- **Belt limits:** a Mk6 belt carries 1,200/min. Higher rates need several ports, or several modules side by side.
- **Pipes:** Mk2 pipes carry 600 m³/min. Watch the head-lift limits when stacking.
- **Vertical ports:** fixed floor and ceiling openings for conveyor lifts and pipes, for stacking.
- **Power:** a pole or wall outlet at a fixed corner, so neighbouring modules link with one wire.
- **Open question (first experiment):** how two modules' belts join at a shared face.
  - (a) Belts end exactly at the boundary and auto-connect when the blueprint is placed (test this).
  - (b) One module owns a connector at the boundary and the neighbour's belt snaps onto it.
  - (c) A tiny adapter blueprint, or one manual belt segment, joins them.

## Module kinds

| Kind | Examples |
|---|---|
| Production | `PROD-<recipe>-<size>`: one recipe; N machines, clock speed, input splitter line, output merger line |
| Logistics | Bus segment, balancer (splitters and mergers), buffer storage, corner, riser (lifts) |
| Gateway | Train-station, drone-port and truck-stop adapters that connect distant clusters |
| Power | Generator blocks with their fuel inputs |
| Edge | Miners and extractors at a specific node. They can't follow the standard, since node positions are fixed. They run from the node to a belt to a gateway or bus. |
| Shell (variant) | The same module with walls and a roof (your style), or bare early in the game |

## Manifest (stored in our library; the blueprint name or description carries the tag)

```json
{
  "id": "AIP-PROD-MOTOR-M-v1",
  "standard": "v0",
  "cells": [[0,0]], "storey": "M",
  "recipe": "Recipe_Motor_C", "machines": {"Build_AssemblerMk1_C": 4}, "clock": 1.0,
  "ports": [
    {"face": "back",  "slot": 1, "kind": "belt", "dir": "in",  "item": "Desc_Rotor_C",  "ratePerMin": 8,  "tier": 2},
    {"face": "back",  "slot": 2, "kind": "belt", "dir": "in",  "item": "Desc_Stator_C", "ratePerMin": 8,  "tier": 2},
    {"face": "front", "slot": 1, "kind": "belt", "dir": "out", "item": "Desc_Motor_C",  "ratePerMin": 4,  "tier": 1}
  ],
  "powerMW": 60,
  "buildCost": [{"item": "Desc_IronPlateReinforced_C", "amount": 32}],
  "validatedInGame": false
}
```

(The numbers are illustrative. The real ones come from game data and the generator.)

## How the agent composes a factory

1. **MRP run:** demand (goal rate), minus current surplus, gives net demand. An LP over modules (integer counts), constrained by unlocked recipes, free nodes, spare power and your rules, produces a list of modules.
2. **Layout:** place the modules on the grid so each output port faces a matching input port. Minimise the distance to the source nodes and gateways, and avoid existing buildings (positions come from the save).
3. **Build list:** a placement plan like "A at cell (0,0) facing north, B stacked on A…", map pings through FRM `createPing`, and a check of build cost against your stock.
4. **Missing modules** go to the builder mod, then get tested in the game, then join the library.

## Trade-offs

- Less space-efficient than bespoke builds, and fixed port counts leave some belt capacity unused.
- Recipes with 4 inputs, or with lots of byproducts (refinery chains), need special multi-cell modules.
- Terrain isn't modelled, so it works best on flat foundation platforms. The player chooses the exact spot.
