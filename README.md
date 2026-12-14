# Satisfactory AI Partner

[Explore the factory](https://satisfactory.zedmor.com/) · [How it’s done](https://satisfactory.zedmor.com/#how) · [Milestone saves](https://satisfactory.zedmor.com/#saves) · [Run it yourself](docs/run-it-yourself.md)

Can an AI take over a working *Satisfactory* factory and deliver four Space Elevator orders? This project connects a planning agent to the game. It reads production, identifies bottlenecks, designs buildings, dispatches work and measures the result.

The player handed over a world with 179 production machines. The agent and player expanded it with central storage, a railway, aluminum processing and new production lines. Follow [the changing delivery counters](https://satisfactory.zedmor.com/#operations) and compare the [first checkpoint](https://satisfactory.zedmor.com/#saves/handoff) with later worlds.

**Start with a read-only save report.** The [short walkthrough](docs/run-it-yourself.md) uses Node.js and a downloaded save. It also explains how to add the 3D viewer, solver, CAD and monitoring. Live [Pioneer control](tools/pilot/CONTROL.md) needs a separate game mod and companion bridge. The [work queue](tools/pilot/QUEUE.md) describes which actions can run unattended and how material charges are verified.

## Factory operations

The running factory combines [Grafana dashboards](infra/factory-dashboards/README.md), [work orders](tools/job-viewer/README.md), [Discord reports](bridge/reports.md) and a [Phase 4 execution plan](docs/phase-4-execution.md). The [Factory Dispatch publisher](tools/showcase/README.md) creates a public, read-only site with an illustrated construction feed, production trends, stock and a 3D factory map. The local tools retain control of the game. The original design documents record earlier proposals.

Read the [warehouse design](docs/18-logistics.md), [hub construction notes](docs/21-hub-before-you-build.md), [design agent](docs/22-design-agent.md) and [rail network](docs/23-regional-network.md).

## Docs

| # | Doc | Contents |
|---|---|---|
| 1 | [Vision & architecture](docs/01-vision-and-architecture.md) | The overall system, its components, and the flow of a request |
| 2 | [Landscape](docs/02-landscape.md) | Existing tools, libraries and mods, with licence, status and what each gives us |
| 3 | [FICSIT Foreman analysis](docs/03-foreman-analysis.md) | The project we plan to fork for the twin and agent side: what it has and lacks, and how we'd fork it |
| 4 | [Blueprints & hot-reload](docs/04-blueprints.md) | Blueprint format and limits, avoiding save reloads, how FactorySpawner works |
| 5 | [Live data & in-game chat](docs/05-live-data-and-chat.md) | FicsIt Remote Monitoring (FRM) API, the chat loop, and why we don't fork FRM |
| 6 | [Module standard (draft)](docs/06-module-standard.md) | The "container module" spec: grid cell, ports, stacking, manifest |
| 7 | [Roadmap & Windows setup](docs/07-roadmap.md) | Phases, first experiments, dev-environment checklist, open questions |
| 8 | [Install & build list](docs/08-install-and-build.md) | What to install and what to build with **Codex** as the agent and your own **Discord**, plus wiring and security |
| 9 | [Aesthetics & displays](docs/09-aesthetics-and-displays.md) | Style kits, signage, lighting, live FicsIt-Networks displays and indicators, vision feedback loop |
| 10 | [Blueprint lab findings](docs/10-blueprint-lab-findings.md) | Pulling and parsing community blueprints, generating shells, designer → judge loop results |
| 11 | [Industrial planning pipeline](docs/11-industrial-planning-pipeline.md) | Requirements → MRP → layout model → CAD (DXF) floor plans + 3D → gates + reviewer → tiled composite blueprints |
| 12 | [Base planning](docs/12-base-planning.md) | Master plan over nodes, power plants, central storage hub, outposts, truck/train/drone links, per-tier build guide |
| 13 | [Buildout principles](docs/13-principles.md) | The rules every plan follows: docks and buffers, standard blocks, rail trunk, districts, utilities, brownfield migration |
| 14 | [Buildout plan](docs/14-buildout-plan.md) | Current plan for the "test" save: keep v0, in-game projects P0–P11, tool projects T1–T9 |
| 15 | [Build list](docs/15-build-list.md) | What to do and build next in the "test" save: P0 fixes and P1 aluminium works, step by step, with materials and checks |
| 16 | [Pilot runs](docs/16-pilots.md) | What the planners were tested on (agent loop, whole bases, form factor, blueprint count, copper and aluminium pilots) and the gaps found |

## Setup: Windows + WSL (Ubuntu)

The game runs on Windows. Everything else (this repo, the Python and Node tools, Claude Code and Codex) runs inside WSL. The tools write blueprints into the game's Windows folder through `/mnt/c`.

| Where | What |
|---|---|
| Windows | Satisfactory 1.x (Steam or Epic), saves and blueprint folders, Satisfactory Mod Manager (later), a DXF viewer (LibreCAD or QCAD) |
| WSL Ubuntu | this repo in your Linux home folder, Python 3.12+ with a venv, Node.js 20+, Claude Code, Codex CLI |

Human or agent: run the blocks in order. Each step ends with a check.

### 1. Windows: game and WSL

1. Install Satisfactory and start a game once, so `%LOCALAPPDATA%\FactoryGame\Saved\SaveGames` exists.
2. In **PowerShell as Administrator**, install WSL with Ubuntu, then reboot and create your Linux user when Ubuntu first opens:
   ```powershell
   wsl --install -d Ubuntu-24.04
   ```
   Check: `wsl -l -v` lists `Ubuntu-24.04` at version 2.
3. Optional now, needed later for live data from the game: WSL mirrored networking ([docs/08 § F](docs/08-install-and-build.md#f-windows-vs-wsl-split)).

### 2. WSL: system packages

Open the Ubuntu terminal:

```bash
sudo apt update && sudo apt install -y git curl build-essential python3 python3-venv python3-pip gh
# Node.js 24 (any version 20+ works)
curl -fsSL https://deb.nodesource.com/setup_24.x | sudo -E bash - && sudo apt install -y nodejs
# let npm install global tools (Codex) without sudo
npm config set prefix ~/.local && echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc && source ~/.bashrc
```

Check: `python3 --version` gives 3.12 or newer, and `node -v` gives v20 or newer.

### 3. WSL: clone and set up the tools

Keep the checkout in your Linux home folder for faster file access.

```bash
mkdir -p ~/dev && cd ~/dev
git clone https://github.com/Zedmor/satisfactory-ai-partner.git
cd satisfactory-ai-partner
./scripts/setup.sh
```

`setup.sh` is safe to re-run. It does five things:
- clones the upstream projects into `references/` (gitignored); this includes the game data the solver reads;
- installs the blueprint parser (`npm ci` in `tools/bp-lab`);
- creates `tools/planner/.venv` from `tools/planner/requirements.txt` (numpy, scipy with HiGHS, ezdxf, matplotlib);
- downloads the community blueprints that `tile-bp.mjs` uses as templates into `downloads/` (gitignored; for personal use only, never commit or share them);
- runs an offline smoke test.

Check: it ends with `setup OK`.

### 4. WSL: install Claude Code and Codex

These are only needed for the agent loops (planner and reviewer, `ipp.mjs`) and for working on the repo with an agent. The whole-base planner (`base.py`) runs without them.

```bash
curl -fsSL https://claude.ai/install.sh | bash   # Claude Code; then run `claude` once and log in
npm install -g @openai/codex                     # Codex CLI; then run `codex login` (or `codex`) and sign in
```

Check: `claude --version` and `codex --version` both print a version.
- The scripts call `claude` and `codex` from your PATH. Set `CLAUDE_BIN` or `CODEX_BIN` to use other binaries.
- `ipp.mjs` runs Claude as `claude -p --model claude-opus-5-5`, and Codex with its default model in a read-only sandbox.

### 5. Plan a base (offline)

```bash
cd ~/dev/satisfactory-ai-partner/tools/planner
GD=../../references/ficsit-foreman/packages/sf-game-data/data/stable/sf-game-data.json
mkdir -p runs && .venv/bin/python -I techlevel.py $GD --tier 6 --guide runs/tier-guide.md   # what each tier unlocks
.venv/bin/python -I base.py $GD requirements/base-1.json runs/base-1 --blueprints --drawings
```

This takes about 3 minutes. The last line should start with `{"pass": true`. Outputs go to `runs/base-1/` (gitignored):

| File | Contents |
|---|---|
| `base-summary.md` | every site and gate result, and what to place by hand |
| `project.md`, `project.json` | work packages, construction stages, bill of materials per stage (see 9) |
| `library/` | every distinct blueprint of the base once (`B01-…`), with `library.md`: materials per blueprint and where each is placed. Install this one folder. |
| `masterplan.md` | sites, links (belt, truck, train), power balance |
| `site-cad/site-plan*.png`, `.dxf` | regional site plan |
| `facilities/<SITE>/` | power plant, hub and outposts: `layout.json`, `cad/` drawings, `bp/` blueprints |
| `production/<SITE>/` | each production plant: `layout.json`, `cad/` drawings, `bp/` blueprints |

- **Your own base:** copy `requirements/base-1.json`, then set `tier` (your save's tier), `region` (world metres, centre and radius), `targets`, and optionally `factories`. The format is in [docs/12](docs/12-base-planning.md) § 8.
- **Few blueprints:** each plant is optimised for its build materials first (accepting at most 8 % more), then for as few new blueprints, hand-made belt joins and ground area as possible. Tiles that are the same design, also across plants, are one blueprint placed several times: `library/` holds each once, `library.md` lists its materials and every place it goes, and the Plans tab highlights where a blueprint goes. Each plant's chosen design is checked as blueprints (G4) before it is accepted; if it fails, the next candidate is tried.
- **Ground:** with `--viewer` or `--terrain tools/viewer/runs/<name>`, every site shows how far the ground falls under it and how many foundations would fill it. That fill is optional (foundations need no support in the game), so it is not in the materials unless you ask for it (`project.mjs --solid-fill`).
- **Your tier:** below tier 4 there is no Blueprint Designer, so the output is a plan you build by hand; `--blueprints` is skipped.
- **Agent design loop for one plant**, with a planner and a reviewer (needs step 4):
  ```bash
  node ipp.mjs --req requirements/hmf-2.json --gen claude --judge codex --rounds 3 --out runs/hmf-2
  ```

To look at drawings from Windows, run `explorer.exe runs/base-1` in WSL, or browse to `\\wsl.localhost\Ubuntu-24.04\home\<you>\dev\satisfactory-ai-partner`. Open the `.dxf` files in LibreCAD or QCAD.

### 6. Put blueprints into the game

Blueprints belong to one save session (the session name in the game's load menu):

```bash
cd ~/dev/satisfactory-ai-partner
scripts/install-blueprints.sh tools/planner/runs/base-1/facilities/PP-1/bp "My Session"
```

1. Reload the save. The game only reads blueprints when a session loads.
2. Place the tiles in the order on the key plan drawing (`cad/keyplan*`).
3. Build what `bp/manifest.json` lists under `handPlaced` and `handRouted` by hand: miners, water extractors, terrain belts and pipes.

This step has not been tested in the game yet. The first in-game experiments are in [docs/07](docs/07-roadmap.md) (E7–E10, calibration build first).

### 7. Work on it with Claude Code or Codex

Start `claude` or `codex` in the repo root. Claude Code reads `CLAUDE.md` and Codex reads `AGENTS.md`; both files hold the same project rules (what not to commit, how to run things, the gates). Example requests:
- "Plan a tier-4 base for 10 Modular Frame/min around (-419, 2069), radius 1200 m, and show me the site plan."
- "Run base.py on requirements/base-0.json and explain the failing gates."

### 8. Your save: report and 3D viewer

Copy a save (`*.sav`, see "Useful paths") anywhere, for example `downloads/saves/`. Both tools only read it.

```bash
cd ~/dev/satisfactory-ai-partner
node tools/planner/save-info.mjs downloads/saves/MySave.sav --md tools/planner/runs/save/MySave.md
node tools/viewer/extract.mjs downloads/saves/MySave.sav tools/viewer/runs/MySave     # ~1 min the first time (map tiles)
node tools/viewer/serve.mjs tools/viewer/runs/MySave                                    # then open http://127.0.0.1:8649/
```

- **Report** (`save-info.mjs`): tier and milestones, Space Elevator phase, MAM research, power, item balance per minute (made and used, now and at full input), factories (machines joined by belts and pipes), machines by recipe with productivity, and what is stored where. Pass several saves to list them newest first. It also lists the machines below full speed with the reason (output full, starved of an input, pipe short of water) and the pipe networks that get less than their machines need.
- **Building ids**: every machine, storage, station, splitter, pump and vehicle gets a short id such as `CPG9` (coal-powered generator 9). The report and the viewer use the same ids, and a building keeps its id in later saves: `tools/planner/runs/tags/<session>.json` (gitignored) remembers them, new buildings get the next number. In the viewer, type an id or coordinates (`636,-913`) in the search box, or open `?find=CPG9`.
- **3D viewer**: your buildings, foundations, belts, pipes, rails, power lines and vehicles on the map, at their saved positions. Tabs:
  - *Map*: layers, terrain, views (HUB, base, you, whole map). Shift-click two points to measure (metres and foundations).
  - *Production*: power, factories, item balance. Click an item to light up its chain in 3D: makers, upstream supply, users and storage. Machines below 50 % are listed; click to find them.
  - *Inventory*: totals and storage places; click to see where an item is.
  - *Resources*: every node on the map by resource and purity, which ones you mine, and the nearest free ones to the HUB (Bauxite first).
  - Hover or click any building for its recipe, rates, productivity and contents.
- **What is exact and what is not**: positions, recipes, rates and contents come from the save; the map imagery is a top-down render of the game world. Terrain heights are approximate: no height data is published, so they are interpolated from about 5,000 ground points (nodes, collectibles, spawns) and your own buildings and rails, lakes are flattened from the imagery, the ground is cut down under every foundation and raised under resource nodes that stand on spires and ledges. If you have a real heightmap (a `.npy` grid in metres), pass it to `terrain.py --heightmap f.npy --hm-bounds west,east,north,south`.
- **Map imagery**: `extract.mjs` downloads the terrain tiles of [satisfactoryinteractivemap.com](https://satisfactoryinteractivemap.com) once into `downloads/map-tiles/` (about 3 MB, one request at a time) and reuses them; `--offline` uses only the cache. The tiles and the viewer runs are game-derived content (© Coffee Stain Studios) for personal use: they are gitignored, never commit or share them.
- **The server** listens on 127.0.0.1 only, so nothing else on the network can reach it. To look from another machine, use an SSH tunnel: `ssh -L 8649:127.0.0.1:8649 <host>`. In WSL, open the URL in a Windows browser (WSL forwards localhost).
- **Check without a browser**: `node tools/viewer/shot.mjs out.png --query "tab=prod&item=Motor"` takes a screenshot with headless Chrome (needs Google Chrome installed).

### 9. Plans on the map: model before you build

A planned base becomes a project you can look at next to what is already built, in the viewer's *Plans* tab:

```bash
cd ~/dev/satisfactory-ai-partner
node tools/planner/project.mjs tools/planner/runs/base-1 --save downloads/saves/MySave.sav       # project.json, project.md
node tools/viewer/plans.mjs tools/planner/runs/base-1 tools/viewer/runs/MySave --save downloads/saves/MySave.sav
```

or in one go: `base.py … --blueprints --drawings --save MySave.sav --viewer ../viewer/runs/MySave`. Reload the page.

- **Work packages**: every site (power plant, outposts, central storage, production plants), every transport link (belt, pipe, truck, train, drone) and a power line from the power plant to every site that draws power. Each has its levels: building block, facility (`layout.json`), drawings, blueprints (with the install command), model on the map, materials and gates.
- **Stages**, built in order: 1 power and its fuel, 2 raw material intake and storage, then production plants, suppliers first. Each stage lists its materials, the running total, and, with `--save`, what is in storage, what is short and how long the base needs to make it. Click a stage to see the base built up to it.
- **Bill of materials**: blueprints are costed with `bom.mjs`, parts placed by hand add their build cost, links and power lines are estimates, vehicles are not costed. Every material is checked against what the tier (or the save) can make.
- **Buildings as designed**: production halls show their slab, walls (concrete, windows, doors, steel bands), columns, stair tower and roof. *Show:* hides walls, roofs, or columns and stairs to look inside (`?phide=wall,roof` in the URL). Storage, outposts and power plants are open yards.
- **Not yet**: plans do not check overlap with what is built (the master plan does not read the save's buildings yet); terrain heights are approximate.

### Troubleshooting

| Symptom | Fix |
|---|---|
| `setup.sh`: `missing: node` or Node older than 20 | Repeat the Node.js line in step 2. |
| `fetch-templates.sh`: "returned a web page" | The site changed or blocked the request: retry later, or download the listed ids by hand into `downloads/scim-<id>/bp.sbp` + `bp.sbpcfg`. |
| `install-blueprints.sh`: SaveGames not found | Start the game once, or set `SF_SAVEGAMES=/mnt/c/Users/<you>/AppData/Local/FactoryGame/Saved/SaveGames`. |
| Everything is slow | The repo is under `/mnt/c`: clone it into `~/dev` instead. |
| `claude` or `codex` not found by `ipp.mjs` | Open a new shell (PATH), or set `CLAUDE_BIN` / `CODEX_BIN`. |

Environment overrides:
- `SF_GAME_DATA`: game data JSON;
- `SF_DOWNLOADS`: template folder;
- `SF_SAVEGAMES`: the game's SaveGames folder;
- `CLAUDE_BIN`, `CODEX_BIN`: agent binaries.

Every script finds its own files relative to its location, so you can run it from any folder.

For mod development later (Unreal, Visual Studio), you also need a Windows clone at `C:\dev\satisfactory-ai-partner`. See [docs/07](docs/07-roadmap.md).

## Useful paths

| What | Windows path (from WSL: `/mnt/c/Users/<you>/AppData/Local/...`) |
|---|---|
| Saves | `%LOCALAPPDATA%\FactoryGame\Saved\SaveGames\<steam-or-epic-id>\*.sav` |
| Blueprints (per session) | `%LOCALAPPDATA%\FactoryGame\Saved\SaveGames\blueprints\<SessionName>\*.sbp + *.sbpcfg` |
| Game data (recipes etc.) | `<game install>\CommunityResources\Docs\en-US.json` (encoded UTF-16 LE) |
| Mods | Installed with Satisfactory Mod Manager (SMM) from https://ficsit.app |
