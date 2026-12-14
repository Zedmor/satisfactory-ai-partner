# 22 — The design agent: an agent with tools chooses, the planner builds and checks

The planner is deterministic. Given a base.json, it solves, lays out, routes and checks every plant and link exactly, and
the gates are what make a plan buildable. Some of its inputs, though, are choices someone made by hand: where the hub stands,
which way it faces, where a plant's belt leaves it, how a yard is served. The routes show when a choice is poor. In L1, for
example, the truck road crossed both inbound belts and the hub's own spur.

The design agent makes those choices. It is a Claude agent with one set of tools, the planner's. It tries a variant, reads
the gates and the routes, looks at the site map, and tries again. A second agent (Codex, or Claude) reviews its choice. The
agents never write geometry and never change the repo. Each one picks knobs, and the planner does the rest.

## The pieces (tools/planner)

- `design.mjs` holds a session (`runs/design/<session>/`): the starting base.json and one directory per variant.
  - `try` runs base.py on a variant and writes `report.json`: the gates; the hub pad and its ground (fill); every
    connection with its length, grade, height above the ground, curves and crossings; the warnings; a rough cost. It also
    writes `site-map.png`.
  - `sites` finds flat, free plots for the turned pad.
  - `shot` takes a 3D view in the viewer.
  - `list` and `show` read the variants back.
  - `apply` and `archive` are for a person, not the agent. `apply` writes a variant's knobs into a base.json; `archive`
    keeps one variant and moves the others, and their viewer plans, aside.
- `design-mcp.mjs` is an MCP server. It exposes `knobs`, `try_variant`, `find_sites`, `view_3d`, `list_variants` and
  `show_variant` for one session, and returns the site map and 3D view as images.
- `designloop.mjs` runs the rounds:
  1. The designer (Claude Opus, with only the MCP tools: no shell, no file tools) explores and picks a variant.
  2. The reviewer scores it against docs/13 from the reports and the maps.
  3. The designer revises.

  It writes `summary.md`: every variant, the choice, the trade-offs, what is still wrong, the knobs it missed, and the
  command to adopt the choice.
- `studies/site-map.py` draws the map the agents look at: terrain, the save's buildings, the module as built (with its
  yaw), its site works, the routes, the collector lines and their docks, and the crossings.

## Knobs (what a variant may set)

| Knob | What |
|---|---|
| `hub` | the hub's site point [x, y, z]; z is the floor (from `find_sites`) |
| `yaw` | the module turned 0, 90, 180 or 270 degrees, counter-clockwise on the map. 0: intake and road exit west, rail south, trucks north. In the game, turn the blueprints by 360 − yaw |
| `size` | auto, S, M, L or XL |
| `collectorAt` | where a source's collector line leaves the plant (its head) |
| `yards` | a yard's plot and how it is served (train or truck) |
| `railEntry` | which end of the siding the spur enters, east or west (the station stands at the other, dead end) |
| `roads` | the truck road's `maxGrade` and `gorgeCost` |

Every value is checked (type, range, ids that exist) before the planner runs. Anything else is refused. When the agent
wants a change no knob allows, it says so in `missingKnobs`. That becomes a planner change, made and reviewed the normal
way.

## Run

From `tools/planner`, with the viewer server running for `view_3d`:

```
node designloop.mjs --base requirements/l1-logistics.json --save <file.sav> --viewer ../viewer/runs/<name> --session hub-a [--rounds 2] [--judge codex|claude] [--budget 4]
```

`--budget` caps each designer round in US dollars. A round is about 12 tries, each about 10 s of planner time. Then read
`runs/design/<session>/summary.md`. To adopt the choice:
`node design.mjs apply <session> <vid> --to requirements/l1-logistics.json`, then rerun base.py and `regress.sh`.

By hand, without agents: `node design.mjs init <s> --base ... --viewer ...`, then `node design.mjs try <s> '{"yaw": 180}'`.

## Safety

- The designer's only tools are the MCP server's. It has no Bash and no file writes, and other MCP servers are off
  (`--strict-mcp-config`, `--permission-mode dontAsk`).
- The MCP server runs only `design.mjs` for its own session, and only returns images from inside that session.
- The reviewer reads only the session's files: Codex runs read-only, Claude has only Read.
- Variants are inputs, never code. The gates decide whether a variant passes, whatever the agents say.

## Results

Session hub-a (L1, 2 rounds, about 25 variants, reviewer Codex). Its summary is `runs/design/hub-a/summary.md`.

| Round | Choice | What changed | Review |
|---|---|---|---|
| 1 | v08 | `roads.gorgeCost` 3, `maxGrade` 0.2: the road runs 1,556 m round F1 instead of over the gorge. No rail bridges, 5 crossings (from 6), 132 m more than 8 m above the ground (from 284), but grades up to 20 % | 7.5 / 10 |
| 2 | v12 | `gorgeCost` 3 and the yard Y-P3 moved to (365, -265, 131): 2 crossings, 15 %, road 1,432 m | 7.1 (growth 6: no room for a second module) |

Both rounds ran on the plan before the spur fix. Session hub-b re-ran the candidates on the fixed plan:

| Variant | Knobs | Road | Crossings (all L1 links) | Road over rail | > 8 m above ground | Rough cost |
|---|---|---|---|---|---|---|
| v01 | the plan as it was | 1,050 m, 42 m above a gorge | 7 | 2 | 559 m | 5,133 |
| v02 | hub-a v08: `gorgeCost` 3, `maxGrade` 0.2 | 1,556 m | 5 | 1 (reserved) | 404 m | 5,182 |
| **v03** | **hub-a v12: `gorgeCost` 3, Y-P3 at (365, -265, 131)** | **1,432 m, at most 20 m up** | **2** | **1 (reserved)** | **431 m** | **4,750** |
| v04 | `gorgeCost` 3 only | 1,556 m | 5 | 1 (reserved) | 505 m | 5,384 |

**Adopted: v03 (hub-a v12)**, with `node design.mjs apply hub-b v03 --to requirements/l1-logistics.json`. Of the four, it
has the fewest crossings and the lowest rough cost, and its road needs no bridge over a built track. The price is a
longer road and a yard about 315 m from P3's refinery, against 140 m. The other variants are archived
(`node design.mjs archive <session> --keep vNN`): they move to `runs/design/<session>/archive`, and their viewer plans
to the viewer run's `plans-archive`. Nothing is deleted.

What the session showed:

- **The knobs it missed,** now planner work: a rail crossing cost for roads, road waypoints, spur waypoints (`via`, now
  done), a growth reserve (now `hubModule.expansion`), the spare power, and pad options.
- **What neither agent saw:** the spur R-03 reached the siding's east end by running across the hub's own rail apron.
  The router did not block a hub's own pad for its spur, and the site map draws the spur over the apron, where it is easy
  to miss. Fixed in the planner: spurs keep off the pad and the reserved plot. L1 now enters the siding from the west
  (`railEntry`, a knob too). A gate catches what agents miss. Here it was a planner bug, and only a person reading the
  route found it.
- **A viewer bug:** `view_3d` registers every variant in the viewer (`d-<session>-vNN`), and the earlier ones stay
  visible under the next. `archive` takes them out of the Plans tab.

Everything is checked offline only, on the approximate terrain. Nothing is calibrated in the game.
