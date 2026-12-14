# 7. Roadmap, experiments & Windows setup

## Phases

| Phase | Deliverable | Needs | Done when |
|---|---|---|---|
| **0. Try what exists (no code)** | Install FRM, satisfactory-monitoring and FactorySpawner. Run Foreman against a real save from Claude Code. | Windows game PC, Docker | Grafana shows live production. `/FactorySpawner 2 Smelter IngotIron, 3 Constructor IronPlate` produces a usable blueprint with no reload. Claude answers "what's my iron surplus?" from the save. |
| **1. Chat bridge** | A small service: polls FRM chat, sends `@foreman` messages to the agent (MCP: Foreman), replies with `sendChatMessage` and `createPing`. Optional Discord bot using the same agent. | Node or Python | You can ask questions in the game chat and on Discord and get correct answers |
| **2. Live twin** | Fork Foreman and add `sf-frm`: a live overlay on the save state and an FRM-ID ↔ save join, with history from the monitoring Postgres or our own store | Foreman fork | The agent answers with live rates, free nodes (`Exploited`), stock and power headroom |
| **3. MRP planner** | `sf-planner`: LP/MILP over unlocked recipes, free nodes, power and surplus, including byproducts. MCP tool `plan_goal`. | `highs-js` or `javascript-lp-solver` | "10 motors/min" gives a correct recipe mix, node picks, power and build cost |
| **4. Builder mod** | FactorySpawner fork: JSON plan in, named blueprint out (no reload), validation, chat replies | **Windows modding setup** | The agent's plan becomes a placeable blueprint within seconds |
| **5. Module standard and library** | `sf-modules`: spec v1 from the experiments, library, manifest, grid layout tool | Phases 3 and 4 | "Build me X" gives a set of modules plus a placement plan plus pings |
| **6. Polish** | Shells, upgrades (swap a module for its higher tier), work-order tracking, ideas from the module-placement experiments | — | — |

## First in-game experiments (they decide the module spec)

1. **Joining belts at a boundary.** Make two blueprints whose belts end at the same point on a shared face. Place them next to each other. Do the belts connect automatically? Try the same with a conveyor wall hole or a splitter at the boundary.
2. **Snapping and stacking.** Can a blueprint be placed on top of another blueprint's roof foundations and snap to the grid? Can it be rotated in 90° steps?
3. **FactorySpawner limits.** Does an oversized generated blueprint (bigger than Mk3) place correctly? Are rows connected to each other? How does its 1×1×1 placeholder size behave?
4. **Matching FRM to the save.** Do FRM `ID`s match the save's object instance names?
5. **Hot-reload check.** Does writing `.sbp` files outside the game and then calling `ReadBlueprintFromDisc` and `Refresh…` (the FactoryArchiveLive approach) work on game 1.2?
6. **Looks in generated blueprints.** Do paint, materials and sign text survive in blueprints our mod generates? Do FicsIt-Networks screens, panels and indicator poles survive, and can a minimal Lua loader fetch its code over the internet card?
7. **Calibration build (first).** Place the tiles from `tools/planner/calib.py` (2 floors, one machine of each type), connect them, save, and run `asbuilt.mjs` on the save. This measures port offsets, belt splines, wall and catwalk pivots. It also tests whether a **riser lift auto-connects through a lift floor hole** across two tile blueprints.
8. **Coupling behaviour.** Do aligned belt ends of two adjacent tile blueprints auto-connect on placement? If yes, set the coupling gap to 0 m and couplings cost nothing. If not, keep the 2 m gap and stitch by hand or with the builder mod.
9. **Oversized blueprints.** Does the assembled whole-building `.sbp` (beyond the designer size) load and place?
10. **Stacking floors.** Place an upper-floor tile at its height (hologram nudge, or snap to the walls below), keeping the 8 m grid aligned.

## Windows dev setup checklist

- [ ] Satisfactory (Steam or Epic) and Satisfactory Mod Manager: https://smm.ficsit.app/
- [ ] Mods: FicsIt Remote Monitoring (enable Autostart Web Server in the host settings and configure the port and API token), FactorySpawner
- [ ] Docker Desktop (WSL 2), for satisfactory-monitoring
- [ ] Node.js 22+ and npm 10+, for Foreman
- [ ] Claude Code and/or Codex CLI. Register Foreman's `sf-mcp` as an MCP server.
- [ ] For mod development, follow https://docs.ficsit.app/satisfactory-modding/latest/Development/BeginnersGuide/dependencies.html : the Unreal Engine **CSS** build (needs Epic and GitHub account linking), Visual Studio 2022 with the C++ workloads, Wwise, the SML starter project (game 1.2 / UE 5.6 / SML 3.12 at the time of writing), and Alpakit for packaging.
- [ ] `./scripts/clone-references.ps1`, to get local copies of the upstream projects

## Open questions

- Single-player or dedicated server? The builder mod and hot-reload only need to run on the host or server. Clients receive blueprints automatically.
- Should we keep Foreman's `ff-server` and web UI, or use only Claude Code or Codex through MCP?
- Should the chat bridge poll, or use FRM's WebSocket support?
- Discord: alerts only (the monitoring bundle), or a two-way bot as well?
- Upstreaming: offer the `sf-frm`, `sf-planner` and `sf-blueprint` packages back to Foreman?
