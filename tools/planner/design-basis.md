# Design basis: multi-floor Satisfactory plants (IPP)

The rules the planner agent and the reviewer both work to. The layout engine (`layout.py`) enforces the geometry. The gates (`verify.py`) check the hard rules.

## Process
- Standard recipes only. Machine counts and clock speeds come from the MRP plan (`plan.py`), with clocks of 100 % or below (no power shards).
- **Bottom-up flow**: raw intake and hot works (smelting, foundry) at grade (L1). Each later process level goes on the same or a higher floor. An intermediate never travels down (backflow is a hard fail). The finished product drops to L1 for dispatch.
- One item per belt (no mixed belts). Belt and lift tiers are sized from the stream rate. Mk1–Mk4 have templates; Mk5–Mk6 need in-game substitution.

## Building
- **Clear-span hall** on an 8 m grid with the same footprint on every floor. From west to east: entrance and control core → **distribution header** (one N–S column per material stream, risers in a rack along the south wall) → machine rows → 6 m east walkway. The perimeter walkway is 4 m.
- **Rows**: machines side by side along X, inputs facing south. Manifolds are **overhead**. Input lanes are stepped (+4, +6, +8, +10 m; each further lane is 2 m further out), so the connectors drop to the ports over the lower lanes. Output lanes sit north at +4 m and above. Up to 4 input lanes and 3 output lanes per row; one product per row segment, and small steps may share a row.
- **One-way header buses (hard)**: on every floor, each stream's bus must flow one way: all its sources (joins, the riser or intake at the rack) on one side of all its destinations (taps, the riser up, dispatch). The engine picks the row order on each floor (your order, consumers first, or producers first) that satisfies this, then the shallowest floor. Consequences: an intermediate made on a floor *and* sent up must have its local consumers south of it. A long consumer chain on one floor can need an extra tile row; moving a step to another floor can avoid that.
- **Header columns** are 3 m apart (lane lifts stand 1 m east of their bus). A floor that uses a stream *and* passes it further up gets a **branch**: a splitter on its bus feeds the riser above, which stands 2 m east of the column (that column gets a 4 m pitch). Floors that only pass a stream through get one continuous lift.
- **Power**: the riser pole in the header links floor to floor. A chain of header poles in the core feeds one row each, and row poles serve two machines each, so every Mk1 pole stays within 4 connections.
- **Floor height** = max(tallest machine + 3 m, bus level + 3 m), rounded up to 4 m so the stairs land exactly (catwalk stairs rise 4 m per 4 m).
- **Exterior stair tower** on the west wall (8 × 12 m switchback, 4 m landings), with a door into every floor and roof access.
- Walls in 8 m panels: concrete base, glazed middle tiers, 1 m steel bands under each slab, belt openings in the south wall for intake and dispatch.

## Walkability (hard)
- Only machines, drop and rise lifts at the ports, risers, power poles and walls stand on the floor. Everything else is overhead with **≥ 3 m headroom**.
- Every machine must be reachable on foot from the stair door, within 2.5 m reach (grid walk test, 0.4 m player radius).

## Composite blueprints
- Each floor is cut into tiles on the Blueprint Designer grid (Mk1 32 m, Mk2 40 m, Mk3 48 m cubes; floors ≤ 16 m fit vertically).
- No machine, lift or row band straddles a cut. Belts crossing a cut are split with a 2 m gap (a coupling the player or the builder mod stitches). Risers split at the slab and continue through a lift floor hole.
- Placement goes floor by floor, then row A→B, then column 1→n; each tile carries its offset from the building origin.
- Fewer couplings is better: shorter rows, rows that end before a cut, and fewer streams per floor all help.
- Fewer **empty tiles** is better: all floors share the deepest floor's footprint, so a shallow floor leaves whole tiles empty. Balance floor depths (rows per floor).

## Review criteria (0–10 each)
flow · capacity · space · access (walkability, maintenance, egress) · buildability (tiles, couplings, in-game constructability) · documentation (drawing clarity)

## Modules, cells and archetypes
- **Row modules**: with `moduleSize` n, each step is built from whole n-machine rows, underclocked to match. Identical rows are one module type: calibrate it once and reuse it. Fewer distinct modules is better.
- **Cells**: `cells` = k identical sub-factories (each makes rate/k), placed side by side along X with a 16 m road between them. Design and calibrate one, place k.
- **Archetype**: `hall` (one west header, full-length rows; usually the fewest couplings) or `modular` (a local header per tile column with standard trunk slots; lanes never cross tiles, but trunk lines cross every cut).
- Production plans come from the HiGHS MILP (`solve.py`). Layout candidates come from the optimizer (`optimize.py`). The planner picks the trade-off.
