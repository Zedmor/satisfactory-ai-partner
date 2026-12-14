# 5. Live data, in-game chat, monitoring & remote access

## FicsIt Remote Monitoring (FRM): use as-is, don't fork

**Decision: install FRM from ficsit.app and only call its HTTP API.**
- Everything we need already exists: live reads, chat send and receive, map pings.
- Its repo (`porisius/FicsitRemoteMonitoring`) has **no licence file**, which means all rights are reserved by default. We shouldn't modify and redistribute it.
- It's well maintained: v1.5.6 on 2026-11-22, 60k downloads, builds for Windows, WindowsServer and LinuxServer.
- Anything FRM lacks, such as building things, belongs in **our own** builder mod, not in a fork of FRM.

Setup: install with Satisfactory Mod Manager. In the single-player/host FRM settings, enable **Autostart Web Server** and select a port (default 8080), or run `/frm http start` in chat. Write endpoints need an access token sent as the `X-FRM-Authorization` header (see the FRM docs' Authentication page). Docs: https://docs.ficsit.app/ficsitremotemonitoring/latest/

For an active Windows host, open **Esc → Options → Ficsit Remote Monitoring → Web/WebSockets → Autostart**. Check the box, click **Apply**, then **Confirm**. The game writes `("FicsitRemoteMonitoring.uWS.Autostart", 1)` to `mIntValues` in `%LOCALAPPDATA%\FactoryGame\Saved\Config\Windows\GameUserSettings.ini`. FRM 1.5.6 reads this setting when a world loads. To start the current listener immediately, use `/frm http start` in game chat. Check `getSessionInfo` and a new collector timestamp after loading.

### Read endpoints (selection)

- **Production:** `getFactory`, `getProdStats`, `getExtractor`, and one endpoint per machine type (`getAssembler` and so on)
- **Power:** `getPower`, `getPowerUsage`, `getGenerators`
- **Logistics:** `getBelts`, `getPipes`, `getSplitterMerger`, `getTrains`, `getTrainStation`, `getDrone`, `getDroneStation`, `getTruckStation`, `getVehicles`
- **Stock:** `getStorageInv`, `getCloudInv` (Dimensional Depot), `getWorldInv`, `getCrateInv`
- **World:** `getResourceNode`, `getResourceWell`, `getResourceGeyser`, `getResourceDeposit`. Each returns purity, coordinates and an **`Exploited`** flag, so we can tell which nodes are free.
- **Progress and session:** `getPlayer`, `getSessionInfo`, `getRecipes`, `getSchematics`, `getSpaceElevator`, `getResearchTrees`
- **Chat:** `getChatMessages` returns `[{TimeStamp, ServerTimeStamp, Sender, Type: Player|System|Ada, Message, Color}]`

### Write endpoints

| Endpoint | Body |
|---|---|
| `POST /sendChatMessage` | `{message, sender? (≤32 chars, e.g. "Foreman"), color? {r,g,b,a}}`. All players see it. |
| `POST /createPing` | `{x, y, z}`. Creates a world ping, attributed to the first player. |
| `POST /setEnabled` | `{ID, status}` for a supported building (constructors, assemblers, generators…) |
| `POST /setSwitches` | Priority power switch `{ID, name?, priority?, status?}` |
| `POST /setModSetting` | Changes an FRM mod setting |

FRM also has WebSocket support (`uWebSockets` settings). Check whether it can push data, so the chat bridge doesn't need to poll.

## The in-game chat loop (no custom mod needed)

```
loop every ~2 s:
  msgs = GET /getChatMessages ; new = msgs since last ServerTimeStamp
  for m in new where m.Type == "Player" and m.Message startswith "@foreman":
      POST /sendChatMessage {sender:"Foreman", message:"on it…"}
      reply = agent.run(m.Message, context = twin)          # Claude Code / Codex / ff-server, using MCP tools
      for line in chunk(reply, ~200 chars): POST /sendChatMessage {sender:"Foreman", message:line}
      for site in reply.pings: POST /createPing site
```

- Agent answers take 10–60 s, so acknowledge first. Keep chat replies short and put detail on a second screen (Grafana, or the Foreman web UI).
- Later, the builder mod can listen to chat directly through the `AFGChatManager::OnChatMessageAdded` delegate and post with `BroadcastChatMessage`.

## Monitoring dashboard: featheredtoast/satisfactory-monitoring

https://github.com/featheredtoast/satisfactory-monitoring (129★, no licence, last commit 2026-04-05). **Use as-is** with Docker Compose. It reads FRM and needs no changes to FRM.

| Service | Role |
|---|---|
| `frmcompanion` (Go) | Converts FRM JSON into Prometheus metrics at `:9000/metrics` |
| `prometheus` and `alertmanager` | Metrics, plus alerts for over-consumption, under-production and power problems |
| `frmcache` (Go) and `postgres` | Stores FRM JSON snapshots in `cache_with_history(metric, frm_data jsonb, time)`. Covers `getFactory`, `getExtractor`, `getStorageInv`, `getCloudInv`, `getWorldInv`, `getTrains`, `getDrone`, `getPlayer` and more. |
| `grafana` (`:3000`) | Dashboards: production over time, power and batteries, trains, drones and trucks, machine-efficiency heatmap, factory grid sections, storage search, drop-pod map |
| `fakeserver` (`:8082`, `--profile debug`) | **Canned FRM responses.** Lets us develop the twin and the chat bridge **without the game running**, even on macOS. |

How it helps us:
- **Our twin can read its Postgres history** instead of building its own time series. That gives us trends and "what changed since yesterday" for free.
- The fake server gives us test data for `sf-frm`.

Caveats:
- It needs about 2 GB of RAM.
- Grafana's default login is `admin/admin`. Change it.
- It's had some compatibility breakages over time: Grafana and Postgres issues, plus an open issue about map positions. Check it against FRM 1.5.6.

### Discord

- The bundle's Discord support is **one-way alerts** (`DISCORD_WEBHOOK`): fuse trips and low batteries.
- **Two-way remote chat with the partner** would be a small Discord bot (e.g. discord.js) that forwards messages to the same agent as the in-game chat bridge. You could plan from your phone and then build in the game. The bot can also post a "blueprint ready" note when the builder mod finishes.

## Remote access (monitoring and planning while away)

- **Don't port-forward** FRM (reads need no authentication), Grafana, or `sf-mcp` (no authentication) to the internet.
- Use a private overlay network such as Tailscale or WireGuard to reach Grafana and the agent from anywhere, or rely on Discord as the remote interface, since it only makes outbound connections.
- Keep the FRM write token secret, in a `.env` file that is never committed.

## Joining live data to the save (to verify)

FRM IDs look like `Build_ConstructorMk1_C_2147423102`. Save object instance names look like `Persistent_Level:PersistentLevel.Build_ConstructorMk1_C_2147423102`. That suggests a direct join between live data and the save's structure. Confirm it on a real save.

## Data freshness summary

| Source | Freshness | Gives |
|---|---|---|
| `.sav` (Foreman re-parses when the mtime changes) | Last autosave (5 min by default; adjustable in game options) | Full structure: every building, position, connection, unlock |
| FRM live | Seconds | Rates, efficiency, stock, power, vehicles, chat, free nodes |
| satisfactory-monitoring Postgres and Prometheus | History | Trends and alerts |
