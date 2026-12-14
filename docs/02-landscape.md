# 2. Landscape: existing tools, libraries and mods

Researched 2026-12-08. Stars and dates are a snapshot from GitHub and ficsit.app.

## Libraries and apps (outside the game)

| Project | Licence | Status | What it gives us |
|---|---|---|---|
| [`@etothepii/satisfactory-file-parser`](https://github.com/etothepii4/satisfactory-file-parser) (npm, TS) | MIT | 38★, pushed 2026-09 | **Reads and writes** `.sav`, `.sbp` and `.sbpcfg`. Supports U8 and 1.0–1.2. Does not migrate between versions. Unknown data is kept in `rawBytes`. Ficsit Networks data is only partly decoded. Foreman uses it. |
| [StuartMeeks/ficsit-foreman](https://github.com/StuartMeeks/ficsit-foreman) | Apache-2.0 | 268 commits, active daily | **The base for our fork.** MCP server with 36 tools (game data and save), save connection graph, flow solver, chat backend, work orders. See [03](03-foreman-analysis.md). |
| lukszi/SatisfactoryMCP (Python) | ? | **The original repo returns 404.** Mirror: [bsmr/lukszi---SatisfactoryMCP](https://github.com/bsmr/lukszi---SatisfactoryMCP) | 42 MCP tools, LP/MILP planner, local web map. Read-only. Lists blueprint generation as a non-goal. Useful reference for the planner. |
| [ftovaro/satisfactory-blueprints](https://github.com/ftovaro/satisfactory-blueprints) | MIT | 0★, early | CLI that **generates** `.sbp` files by cloning templates. Has `generate row` and `generate factory`, a 3D-grid router, and a `check` validator. Generated output still needs testing in the game. |
| [Fade97/satisfactory-logistics-map](https://github.com/Fade97/satisfactory-logistics-map) | MIT | 22★ | `sbp.py` reads and writes blueprints, with round-trip tests. Well-written [notes on the format](https://github.com/Fade97/satisfactory-logistics-map/blob/main/docs/BLUEPRINTS.md) (save version 60, chunk layout). Also a web map for dedicated servers. |
| [mike623/factory-archive](https://github.com/mike623/factory-archive) | MIT | active (2026-11) | Desktop blueprint manager for Windows and macOS (including CrossOver paths). Includes the **FactoryArchiveLive** hot-load mod (see below). |
| [btotharye/satisfactory-ai](https://github.com/btotharye/satisfactory-ai) | MIT | 1★ | Save analysis and Claude suggestions only. No blueprints. |
| Dedicated server HTTPS API | official | game feature | `POST https://<host>:7777/api/v1/` with a bearer token. Functions include `QueryServerState`, `EnumerateSessions`, `DownloadSaveGame` and `SaveGame`. Spec: https://satisfactory-oas.github.io/spec/ |
| Game data | ships with the game | — | `CommunityResources/Docs/en-US.json`, **UTF-16 LE with a BOM**. Has recipes (`FGRecipe`), items, buildings, extractors. Foreman bundles a merged dataset, so the game install isn't needed at runtime. |

## Mods (inside the game, built with SML)

| Mod | Licence | Status | What it gives us |
|---|---|---|---|
| [FicsIt Remote Monitoring (FRM)](https://ficsit.app/mod/FicsitRemoteMonitoring) ([src](https://github.com/porisius/FicsitRemoteMonitoring)) | **No licence file** (all rights reserved by default) | ficsit.app **v1.5.6, 2026-11-22**, 60k downloads, targets Windows, WindowsServer and LinuxServer | Live HTTP API on :8080. About 80 read endpoints, plus writes `sendChatMessage`, `createPing`, `setEnabled`, `setSwitches` and `setModSetting`. **Use as-is.** See [05](05-live-data-and-chat.md). |
| [FactorySpawner](https://ficsit.app/mod/FactorySpawner) ([src](https://github.com/uniqueSimon/FactorySpawner)) | MIT | ficsit.app **v2.3.0** (game 1.2, SML 3.12), 8.5k downloads | The chat command `/FactorySpawner 2 Smelter IngotIron, 3 Constructor IronPlate` makes a wired blueprint **instantly, with no reload**. **The base for our builder-mod fork.** See [04](04-blueprints.md). |
| FactoryArchiveLive ([src](https://github.com/mike623/factory-archive/tree/main/mod/FactoryArchiveLive)) | MIT | Not sure it's on ficsit.app | Checks the session blueprint folder every 2 s and hot-loads new `.sbp` files. Only the host or server needs it. |
| SBS ([src](https://github.com/Satisfactory-KMods/public-source/tree/main/SBS)) | NOASSERTION | — | In-game blueprint store and downloader. Uses the same hot-load calls. |
| [satisfactory-blueprint-cloud-sync](https://github.com/nielsvandermolen/satisfactory-blueprint-cloud-sync) | MIT | 1★ | Syncs the blueprint folder through Steam Cloud. Blueprints are **not** cloud-synced by default. |
| Ficsit Networks | — | — | Lua computers inside the game. Not needed for this project. |

## Takeaways

- Reading saves and planning production are **solved problems**. Reuse Foreman.
- Writing blueprint files outside the game works, but it's fragile: geometry, connections, approximate cost in the header. **Having the game write them** (the FactorySpawner approach) avoids those problems.
- Loading blueprints **without a reload** needs a small mod. Two working examples exist.
- FRM covers live data and chat, so we don't need our own telemetry mod.
