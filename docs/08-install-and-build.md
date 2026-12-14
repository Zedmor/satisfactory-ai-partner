# 8. What to install and what to build (Codex + your own Discord)

Assumptions: everything runs on **one Windows PC with WSL 2**. The game and mods run on Windows; the apps (Codex, Foreman, the bridge, Docker) run in WSL. Codex is the agent and you have your own Discord server. See [F. Windows vs WSL split](#f-windows-vs-wsl-split).

## A. Install (off the shelf, no code)

| # | What | Why | Notes |
|---|---|---|---|
| 1 | **Satisfactory Mod Manager (SMM)**: https://smm.ficsit.app/ | Installs SML and mods | |
| 2 | **FicsIt Remote Monitoring** (through SMM) | Live data, in-game chat, map pings | In the single-player/host FRM settings, enable **Autostart Web Server** on port 8080. Use the API Authentication Token from those settings for writes. To start the current session, enter `/frm http start` in game chat. |
| 3 | **FactorySpawner** (through SMM) | Phase-0 test of making blueprints in the game with no reload. Later replaced by our fork. | Try `/FactorySpawner 2 Smelter IngotIron, 3 Constructor IronPlate` |
| 4 | **Git**, **Node.js 22 LTS** (npm 10+) | Foreman, the bridge | |
| 5 | **Docker Desktop** (WSL 2) | satisfactory-monitoring (Grafana, Prometheus, Postgres) | Needs about 2 GB of RAM. Change Grafana's default `admin/admin` login. |
| 6 | **Codex CLI**: `npm i -g @openai/codex`, then `codex login` | The agent | Sign in with ChatGPT or use an API key. Check how Codex's sandbox works on Windows; WSL is the fallback. |
| 7 | **Discord bot** (Developer Portal → New Application → Bot) | Two-way chat away from the game | Enable the **Message Content intent**. Invite it with the `bot` and `applications.commands` scopes, plus the *Send Messages*, *Read Message History* and *Embed Links* permissions. Create the channels `#foreman` (chat) and `#factory-alerts`. |
| 8 | **Discord webhook** on `#factory-alerts` | Alerts from the monitoring bundle (fuse trips, low battery) | Put it in satisfactory-monitoring's `.env` as `DISCORD_WEBHOOK` |
| 9 | *(optional)* **Tailscale** | Grafana and Discord from anywhere without opening ports | |
| 10 | *(Phase 4)* **Modding toolchain**: Unreal Engine **CSS** build (needs Epic ↔ GitHub account linking), **Visual Studio 2022** with the C++ workloads, **Wwise**, the **SML starter project**, **Alpakit** | Building our builder mod | https://docs.ficsit.app/satisfactory-modding/latest/Development/BeginnersGuide/dependencies.html. The download is tens of GB. Match the game version (1.2 / UE 5.6 / SML 3.12 at the time of writing). |

## B. Build (our code)

| # | Component | Tech | What it does | Phase |
|---|---|---|---|---|
| 1 | **Foreman fork** (`sf-mcp` plus new packages) | TypeScript | MCP server Codex uses for the twin. New packages: `sf-frm` (live overlay plus history), `sf-planner` (LP/MILP "MRP run"), `sf-modules` (standard, library, layout), `sf-blueprint` (inspect). New tools such as `plan_goal`, `free_nodes_near`, `list_modules`, `layout_modules`, `request_blueprint`. | 2–5 |
| 2 | **partner-bridge** | TypeScript (Node), `@openai/codex-sdk`, `discord.js` | Polls FRM `getChatMessages` for `@foreman` messages and listens on Discord `#foreman`. Runs a Codex thread per conversation and posts replies with FRM `sendChatMessage`, `createPing` and Discord. | 1 |
| 3 | **Builder mod** (FactorySpawner fork) | C++ / UE / SML | JSON plan in, named blueprint out with no reload. Validates recipes and ports. Reports back in the game chat. Listens on localhost only, with a token, or watches a folder for plan files. | 4 |
| 4 | **Module library** | JSON plus `.sbp` | Manifests and tested blueprints following [the module standard](06-module-standard.md) | 5 |
| 5 | **Agent instructions** (`AGENTS.md`) | Markdown | Codex's persona and rules: always use the tools, never invent rates, keep chat replies short, return structured output | 1 |

### How Codex is wired in

`~/.codex/config.toml` (or a project-level config the bridge points at):

```toml
sandbox_mode = "read-only"
approval_policy = "never"          # the bridge runs unattended

[mcp_servers.foreman]
command = "node"
args = ["/home/<you>/dev/ficsit-foreman/packages/sf-mcp/dist/index.js"]   # WSL path

[mcp_servers.foreman.env]
SAVE_FILE_PATH = "/mnt/c/Users/<you>/AppData/Local/FactoryGame/Saved/SaveGames/<id>/<save>.sav"
FRM_URL = "http://127.0.0.1:8080"   # works from WSL with mirrored networking (see F)
```

How the bridge calls Codex (sketch):

```ts
import { Codex } from "@openai/codex-sdk";
const codex = new Codex();
const thread = threads.get(convId)
  ?? codex.startThread({ workingDirectory: "/home/<you>/dev/satisfactory-ai-partner/agent",
                         sandboxMode: "read-only", approvalPolicy: "never" });
const turn = await thread.run(`[from ${who} via ${surface}] ${text}`);
// The final answer follows a schema: { chat: string[], pings: {x,y,z}[], blueprintRequests?: Plan[] }
```

Use `codex exec --json --output-schema reply.schema.json` (or the SDK's equivalent) so the bridge gets **structured replies**: chat lines, map pings, and blueprint requests.

## C. Security basics (the bridge acts on messages from chat)

- **Allowlist** who can command the agent: your Discord user ID and your in-game player name. Anyone else in the game or on the server is ignored. Chat text is untrusted input, and could try to steer the agent (prompt injection).
- Run Codex with a **read-only sandbox** and **no approvals**. Every action goes through our MCP tools, never through shell commands.
- Keep FRM, `sf-mcp` and the builder mod on **localhost** (or the LAN), with tokens. Never port-forward them. FRM reads and `sf-mcp` have no authentication.
- Keep secrets in `.env` (gitignored): `DISCORD_BOT_TOKEN`, `FRM_TOKEN`, `BUILDER_TOKEN`, and `OPENAI_API_KEY` if you don't use `codex login`.

## D. Suggested repo layout (as code arrives)

```
satisfactory-ai-partner/
  docs/                      # this research
  agent/AGENTS.md            # Codex persona + rules; working dir for Codex threads
  agent/reply.schema.json    # structured reply schema
  bridge/                    # partner-bridge (Node/TS)
  mod/AIPartnerBuilder/      # SML plugin (FactorySpawner fork)
  modules/                   # module library: manifests + tested .sbp
  infra/monitoring/          # notes / .env.example for satisfactory-monitoring
  config/codex.config.toml.example
```

**The Foreman fork lives in its own repo.** A GitHub fork of a public repo is always public. If you want it private, create a new private repo, push a copy of Foreman into it, and add the original as an `upstream` remote so you can still merge updates.

## E. Order of work

1. **One evening:** install A1–A8. Check that Grafana shows your factory, that FactorySpawner makes a blueprint with no reload, and that `codex` answers questions about your save through Foreman's MCP server.
2. **A weekend:** build the partner-bridge (B2 and B5), so you can chat with the agent in the game and on Discord.
3. **One to three weeks:** Foreman fork, then `sf-frm` and `sf-planner`, so you can ask "plan 10 motors/min" and get a real plan.
4. **Several weeks, including toolchain setup:** the builder mod (A10 and B3). Plans become blueprints in the game.
5. **Ongoing:** the module standard and library (B4), based on the in-game experiments in [07](07-roadmap.md).

## F. Windows vs WSL split

| Runs on **Windows** (has to) | Runs in **WSL 2** (Ubuntu) |
|---|---|
| Satisfactory, SMM, and all mods (FRM, FactorySpawner, our builder mod) | Codex CLI (Linux has the most mature Codex sandbox) |
| Modding toolchain: UE CSS, Visual Studio 2022, Wwise, Alpakit. All Windows-only. | Node 22 and the Foreman fork (`sf-mcp`) |
| *(optional)* Tailscale | partner-bridge (Discord bot plus FRM chat) |
| | Docker: Docker Desktop with WSL integration, **or** Docker Engine inside WSL. Runs satisfactory-monitoring. |

### 1. Networking: turn on mirrored mode

Without it, `localhost` in WSL doesn't reach Windows services such as FRM on :8080. Put this in `%UserProfile%\.wslconfig` (needs Windows 11 22H2 or later), then run `wsl --shutdown`:

```ini
[wsl2]
networkingMode=mirrored
```

- With mirrored mode, WSL reaches FRM at `http://127.0.0.1:8080`, and the builder mod's localhost endpoint the same way. Check with `curl http://127.0.0.1:8080/getSessionInfo` from WSL.
- **Docker containers** (satisfactory-monitoring) have their own `localhost`. Set `FRM_HOST` to the Windows PC's LAN IP (from `ipconfig`), as that project's README suggests. With Docker Desktop, `host.docker.internal` may also work. Allow port 8080 through Windows Firewall **only from your local subnet**, because FRM's reads have no authentication.
- If mirrored mode isn't available (NAT mode), use the Windows host IP from `ip route show default | awk '{print $3}'` and add a firewall rule for it.

### 2. Files: read saves through `/mnt/c`

- Saves: `/mnt/c/Users/<you>/AppData/Local/FactoryGame/Saved/SaveGames/<id>/`
- Blueprints: `/mnt/c/Users/<you>/AppData/Local/FactoryGame/Saved/SaveGames/blueprints/<Session>/`
- Foreman re-parses the save when its **mtime** changes. That works over `/mnt/c`, whereas inotify file-watching doesn't. Reading a large save over `/mnt/c` is slower than a local copy but fine.
- A builder-mod **folder drop** (plan JSON written into a Windows folder from WSL) works whatever the networking mode.

### 3. Where to clone

- **In WSL** (`~/dev`, not `/mnt/c`, because `node_modules` is very slow on `/mnt/c`): this repo, the Foreman fork, the bridge.
- **On Windows** (`C:\dev`): a second clone of this repo for `mod/`. Copy or symlink `mod/AIPartnerBuilder` into the SML starter project's `Mods\` folder. Unreal and Visual Studio over `\\wsl$` is slow and unreliable.

### 4. Keep WSL running while you play

The bridge and Docker live in WSL, so the distro must stay up. Enable systemd (`/etc/wsl.conf` → `[boot] systemd=true`), run the bridge as a systemd service, and start WSL at logon. Either add a Windows Task Scheduler task that runs `wsl -d Ubuntu --exec /bin/true`, or keep a terminal open. Check how idle shutdown behaves on your setup (the `vmIdleTimeout` option in `.wslconfig`).

### 5. Codex in WSL

`npm i -g @openai/codex` and `codex login` inside WSL. Config goes in `~/.codex/config.toml` (WSL home), with Linux paths for MCP servers and `/mnt/c/...` paths for the save.
