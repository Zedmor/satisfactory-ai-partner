# 17 Architecture: how the planner's buildings look

Every plant the planner makes is a building: walls, windows, doors and a roof around the machines, walkable inside,
and good to look at from outside. This page lists the rules the planner follows, where they come from, and which
in-game unlocks they need.

## Sources (2026-12-11)
These are community guides. We read the two Pioneer Almanac pages directly; the others are known only from search summaries.
- Pioneer Almanac, "Factories that look good" and "Factory layout principles" (pioneeralmanac.com/building/).
- Kinstruction (YouTube): city-block grids; floors three walls (12 m) high; logistics floors never lower than three walls;
  facades of repeated wall modules with columns, beams and recesses; one dominant colour.
- Reddit r/SatisfactoryGame threads on factory exteriors and refinery buildings. They agree on:
  - a closed shell outside with an open interior;
  - short refinery rows with a pipe rack along one side;
  - packagers at the block's edge;
  - glass as an accent, not everywhere.

## Rules the planner follows
| Rule | Where |
|---|---|
| One 8 m grid; walls are 8 m panels on the slab edge, in 4 m rows from the floor and 1 m bands under the roof | `layout.wall_tiers` |
| Facade: solid 4 m plinth; solid corner bays; a solid pier on every designer tile joint, so every tile has the same facade | `layout.facade_kind` |
| Low walls (one or two rows above the plinth) get a window ribbon between the piers. Tall walls get vertical window strips in every other bay, under a solid header row. | `layout.facade_kind` |
| Halls: walls on all four sides, a door at the stair tower, a roof slab, a stair tower | `layout.build` |
| Process blocks: the same facade on all four edges, plus a foundation roof | `block.py` |
| Process-block doors: at both ends of the travel line and at every aisle on the long sides | `block.py` |
| Process blocks leave a panel open wherever a belt, pipe, lift, machine, pole or port meets the wall. `"shell": false` keeps an open pad. | `layout.shell_walls` |
| Stepped roofline: each tile column's roof follows the tallest thing under it, in whole 4 m rows and never under 12 m. A step wall closes each change in height. Docks and small machines sit low; refineries sit tall. | `layout.roof_steps` |
| One material family per shell: concrete when unlocked, else the FICSIT walls of Base Building | `tile-bp.mjs wallClass` |
| A window without window walls is built as a solid panel; a door without a gate wall is left as an open doorway | `tile-bp.mjs wallClass` |
| Facade frame: structural beams on the wall plane, so their pivots stay on the slab edge like the walls. Pilasters at the corners and tile joints (blocks only; halls have their own columns), a plinth beam at +4 m, and a cornice at the wall top along each run of bays with no opening. | `layout.frame_beams` |
| Racks under the overhead tracks of a process block: a portal every 16 m (two posts, a beam under the lowest run, one over the highest) wherever belts or pipes run along the block above 3 m. A portal is left out where a post would cut something. | `layout.rack_beams` |
| Ceiling lights: 2 per tile, hung from the roof (halls: under every floor's ceiling), left out where something is in the way. Not wired in the blueprint: connect each tile's lights by hand. Each draws 2 MW. `"lights": false` turns them off. | `layout.light_grid` |
| Colour plan: walls #B4B9BE, plinth #6E7479, bands and window frames #3A3F44, frame beams #2B2F33; doors and racks get the one accent, #E8A317. Machines and pipes keep their functional colours. `"palette"` in the layout meta overrides a role. | `tile-bp.mjs PALETTE` |
| Signs at every belt and pipe port, inside the wall facing in ("IN BAUXITE", rate), when the Label Sign Bundle is unlocked | `block.py` |
| Parts the save has not unlocked are left out of the blueprints with a warning, never written in | `tile-bp.mjs dropLockedOptional` |

## Not done yet
- A roof overhang. Foundations come only in whole 8 m, so an overhang means a ring of foundations outside the walls, and the
  tiles would grow past the designer size. It needs a sidewalk ring in the site plan first.
- Glass bays to show the machines, and a pipe rack for ground pipes. In blocks the pipes run in ground bands, and the racks
  stand only under the overhead tracks.
- Wiring the lights in the blueprint: the poles' 4 connections are all used.
- Mod parts in the blueprints: see "Mod parts" below.

## Mod parts (Structural Solutions, Factory Props)
The planner can only write a part it has a template for, with a known size and pivot. Steps:
1. In the game, in a Blueprint Designer, build 2–3 of each mod part you like in a row, stacked for walls. Save that blueprint as a kit.
2. Copy its `.sbp` and `.sbpcfg` to `downloads/scim-<kit>/bp.sbp` and `bp.sbpcfg` (gitignored, personal use).
3. `node tools/planner/studies/mod-parts.mjs downloads/scim-<kit>/bp.sbp --mods-only` lists each part's class, recipe and grid
   (its size). The tool also reads a save: `--mods-only` lists only mod parts.
4. Then each part becomes a planner role: a wall family (solid, window, door), a band or a beam. The kit becomes its template
   (tile-bp `SRC`). Blueprints with mod parts only load where the mod is installed.

## AWESOME Shop unlocks for the full shell
Shapes and materials combine: owning a shape set and a material unlocks that shape in that material
(for example, Concrete Wall Material + Windowed Walls = "Windows Concrete Walls").

| Buy | Coupons | Gives the planner |
|---|---|---|
| Concrete Wall Material | 3 | concrete walls |
| Windowed Walls | 6 | window walls |
| Gates | 5 | gate walls: real doors |
| Steel Wall Material | 5 | steel bands (else the orange FICSIT 8x1) |
| Concrete Foundation Material | 3 | concrete floors and roofs |
| Modern Catwalks | 5 | stair towers, landings |
| Modern Railing | 1 | stair railings |
| Metal Pillar Set | 2 | hall columns |
| Conveyor Lift Floor Hole | 1 | multi-floor halls |
| Label Sign Bundle | 2 | signs |
| Structural Beam Pack | 4 | the facade frame and the racks |
| Indoor Lighting | 3 | ceiling lights |
| (later) FICSIT Roofs | 6 | real roof pieces |

Without them the blueprints still build. Walls are FICSIT 8x4 panels with orange 8x1 bands, doors are open doorways, and
halls have no columns or stair tower, and there are no frame beams, racks, lights or signs. The blueprint summary warns about
each. With all of these unlocked, P1 passes every gate, G4 included (offline; tested with plannedUnlocks).

## Materials
Each wall panel or band costs 2 Concrete, a window wall 2 Silica, a roof foundation 5 Concrete. A process block's shell
adds about 900–2,000 Concrete: F-P1 about 1,170, F-P3 about 930, F-P4 about 2,050. The project plan includes it.

Nothing here is calibrated in the game. The FICSIT walls are placed like the concrete walls (same base class, estimated).
