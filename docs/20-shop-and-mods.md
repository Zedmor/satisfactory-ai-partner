# 20 — What to buy and install: AWESOME Shop, milestones, mods

Everything the plans need beyond what the "test" save already has (checked against the save of 2026-12-10 08:28 UTC). The
coupon costs come from the game data. From the shop, the save owns only Ladders. It holds 46 FICSIT Coupons (40 in the HUB
storage, 6 in STO4), which is enough for the whole list below.

## AWESOME Shop

Buy in this order. Only the first one is required. The others are optional: without them, the blueprints still build
and leave out or replace the part. The blueprint summary (`tile-bp-summary.json`, warnings) lists what each plant leaves
out. The hub numbers below are from the L1 run.

| # | Buy | Coupons | Needed by | Without it |
|---|---|---|---|---|
| 1 | **Conveyor Lift Floor Hole** | 1 | **required for L1:** the hub module's lifts between floors; any plant with several floors | the hub's blueprints are class-locked and do not place |
| 2 | Label Sign Bundle | 2 | the bay signs that name each bay's item (set the sorters from them); plant title and port signs. **Each sign costs 4 Quartz Crystal** (and 4 Iron Plate): MAM Quartz research and some Raw Quartz first (below) | no signs: read the bays' items in the viewer or on the drawings |
| 3 | Modern Catwalks | 5 | stair towers and landings | the stair tower is left out (hub: 9 flights); build access by hand |
| 4 | Modern Railing | 1 | stair railings | as above: the stair tower needs both |
| 5 | Concrete Wall Material | 3 | concrete walls; with Windowed Walls and Gates, concrete window walls and doors | FICSIT walls (Base Building) |
| 6 | Windowed Walls | 6 | window walls. **Each window panel costs Silica** (about 2): MAM Quartz research first (below) | solid wall panels |
| 7 | Gates | 5 | doors (gate walls) | open doorways (hub: 3) |
| 8 | Steel Wall Material | 5 | the steel bands on the facade | the orange FICSIT 8x1 band |
| 9 | Concrete Foundation Material | 3 | concrete floors and roofs | FICSIT foundations |
| 10 | Metal Pillar Set | 2 | hall columns | columns left out (hub: 150); the foundations need no support |
| 11 | Structural Beam Pack | 4 | the facade frame and the racks | left out (hub: 117 beams) |
| 12 | Indoor Lighting | 3 | ceiling lights | left out (hub: 24 lights); light the halls by hand |
| 13 | FICSIT Roofs (later) | 6 | real roof pieces | the planner does not use them yet: roofs are foundations |

Total: 40 coupons for items 1–12 and 46 with the roofs. Items 5–7 combine: owning a material and a shape set unlocks that
shape in that material (docs/17).

After buying, nothing in the plans changes until you rerun them. A run reads the save's unlocks, so take a new save
first. `plannedUnlocks` in a base.json plans with an unlock before it is bought (L1 lists the floor hole there).

## HUB milestones and MAM research (not the shop)

These are bought at the HUB, not in the shop. They are listed here because the plans need them too.

| Unlock | Kind | Cost | Needed by |
|---|---|---|---|
| Railway Signalling | milestone, tier 6 | 50 Computer, 400 Steel Pipe, 1,000 Copper Sheet | P2, L1: block signals on the double track |
| Petroleum Power | milestone, tier 5 | 100 Motor, 100 Encased Industrial Beam, 200 Rubber, 200 Plastic | P3: fuel generators |
| Pipeline Engineering Mk.2 | milestone, tier 6 | 50 Heavy Modular Frame, 1,000 Plastic, 1,000 Rubber | P3, P4: Mk2 pipes and pumps |

| Quartz, Quartz Crystals, Silica | MAM research (Quartz tree) | 10 + 20 + 20 Raw Quartz | the Label Sign Bundle (Quartz Crystal) and Windowed Walls (Silica) above; tier 8 parts later (Crystal Oscillator) |

The Smart Splitter (MAM, Caterium) is already researched; the hub's sorters, gates and routers need it. The save has no
Quartz research and no quartz production yet. For the hub alone, about 350 Raw Quartz (research included) mined by hand or with a Portable
Miner is enough (docs/21, "Quartz").

## Mods

Install with the Satisfactory Mod Manager (https://smm.ficsit.app/), which also installs SML. Back up the save folder
first. Every player in the session needs the same mods.

| Mod | Version | Status | Needed for |
|---|---|---|---|
| Ficsit Remote Monitoring (FRM) | 1.5.6 | installed | live data: stock, trains, power (docs/05). Set `Web_Autostart` in `WebServer.cfg`, and keep its web server reachable from the game PC only |
| FactorySpawner | 2.3.0 | installed | blueprints written by the game (docs/04); the base of the planned builder mod |
| Structural Solutions | 1.1.47 | installed | mod parts for the shells, once they are brought in as kits (docs/17, `mod-parts.mjs`) |
| Factory Props | 2.8.3 | installed | as above |
| **FicsIt-Networks (FIN)** | **1.3.0** (game 1.2) | **to install** | warehouse control WCS-1: Codeable Splitters as gates and routers, the controller, the board (docs/18). Run the docs/19 tests on a scratch save first |
| FactoryArchiveLive | — | optional, maybe not on ficsit.app | loads blueprints written outside the game without a reload (docs/04). Without it, reload the save after `install-blueprints.sh` |

A blueprint that holds mod parts only loads where that mod is installed. The planner writes no mod parts yet, so today's
blueprints load in an unmodded game too, apart from the class locks above.
