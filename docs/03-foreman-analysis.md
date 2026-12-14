# 3. FICSIT Foreman analysis (the fork candidate)

Repo: https://github.com/StuartMeeks/ficsit-foreman (Apache-2.0). Studied at commit `chore(deps): bump … (#347)` on 2026-12-08. Run `scripts/clone-references` to get a local copy in `references/ficsit-foreman`.

## What it is

An "AI foreman" companion: a chat persona that issues structured **work orders** grounded in real game data and your save. It's a TypeScript monorepo (npm workspaces, Node 22+, about 20k lines in `src/`), and it runs in Docker Compose or straight from source. It has no native dependencies in the `sf-*` packages. The backend uses SQLite through Prisma.

| Package | Role |
|---|---|
| `sf-core`, `sf-present` | Class-name helpers and unit formatting |
| `sf-game-data` | Types plus the bundled merged `sf-game-data.json` (stable and experimental channels). A C# extractor (Windows only, CUE4Parse) builds it from `en-US.json` and cooked assets. |
| `sf-game-data-graph` | In-memory production graph: recipe trees, alternate recipes, costs |
| `sf-save-data` | Turns a `.sav` (via `@etothepii/satisfactory-file-parser`) into a normalised `SaveState`: player, storage, recipes, milestones, collectibles, production. Locations are kept; rotation is only in the raw transform. |
| `sf-save-data-graph` | Rebuilds conveyor, pipe and power connectivity from the save |
| `sf-flow` | Steady-state flow solver (belt caps, splitters, fluid head lift) |
| `sf-mcp` | One MCP server (stdio or HTTP `:8723/mcp`, **no auth**) |
| `ff-server` | Express backend: LLM proxy (Anthropic or OpenAI-compatible), persona, work orders, save uploads |
| `ff-client` | React web UI (in progress) |

**How it gets data:** it does **not** connect to the running game. It re-parses the `.sav` whenever the file's mtime changes (`sf-mcp/src/store/saveStore.ts`), so data is as fresh as the last autosave.

## MCP tools (36)

- **Game data:** `get_item`, `get_recipe`, `get_building`, `get_schematic`, `list_items`, `list_recipes`, `list_buildings`, `list_schematics`, `list_power_generators`, `recipes_for`, `what_consumes`, `ingredient_tree`, `total_raw_inputs`, `full_production_line` (exact machine and miner counts, using the recipe choices you pass in), `compare_alternates`, `buildable_with`, `nearest_resource_nodes`, `describe_location`, `list_collectibles`, `list_parts`, `nearest_collectibles`, `nearest_parts`, `resolve_collectibles`
- **Save:** `describe_save`, `get_player_state`, `get_unlocked_recipes`, `get_milestones`, `get_storage` (containers and Dimensional Depot), `get_power`, `get_production`, `find_bottlenecks` (flow reconciliation explaining *why* a machine is starved), `check_material_coverage`, `get_nearby`, `get_nearby_parts`, `get_collectibles`, `get_collected_identities`

## Gaps for our goal

| Gap | Fix in the fork |
|---|---|
| No blueprint support (zero references in the code) | New `sf-blueprint` package: list, inspect and BOM via the same parser. Writing goes through the builder mod. |
| No optimiser. Planning expands a recipe tree, and the model has to choose the recipes. | New `sf-planner`: LP/MILP over unlocked recipes, free node capacity, spare power, existing surplus and byproducts. Later it plans over **modules**. |
| No live data | New `sf-frm`: FRM client, live overlay on `SaveState`, time series (SQLite). |
| No module concept or layout | New `sf-modules`: the [standard](06-module-standard.md), a library and a grid layout. |
| No terrain or free-space awareness | Use building positions from the save to avoid collisions, and let the player choose the exact spot. Upstream issue #246 (base-map renderer) may help later. |
| Built counts are reconciled by hand (a deliberate non-goal) | Module placement could be detected later. |

## Fork strategy

- Fork on GitHub and keep all new work in **new `sf-*` packages** plus new tool files in `sf-mcp`. That keeps conflicts with a fast-moving upstream small. Merge upstream regularly.
- Follow upstream's conventions (`CONTRIBUTING.md`: Conventional Commits with a body, British English, `feature/` branches) so the reusable parts can go back upstream as PRs.
- `ff-server` and `ff-client` are optional for us. Claude Code or Codex can use `sf-mcp` directly. Keep `ff-server` if we want the persona, work orders and the web UI as a second screen.

## First checks on Windows

```powershell
cd references/ficsit-foreman
npm install; npm run build; npm test
$env:SAVE_FILE_PATH="$env:LOCALAPPDATA\FactoryGame\Saved\SaveGames\<id>\<save>.sav"
npm run inspect:save -w @foreman/sf-mcp
npm run inspect:save -w @foreman/sf-mcp -- get_player_state $env:SAVE_FILE_PATH
claude mcp add foreman -- node <abs>/packages/sf-mcp/dist/index.js   # set SAVE_FILE_PATH in its env
```
