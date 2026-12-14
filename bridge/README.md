# Factory monitoring in Discord

For operator snapshots and six-hour posts in #satisfactory, see [Factory reports](reports.md).

The guild command `/factory-status` reads power consumption from the local Prometheus service at 127.0.0.1:19090. It replies privately in the configured factory channel to the application owner or configured Discord user. The sample FRM server supplies readings until the monitoring stack switches to the game.

Create an application with a bot in the Discord Developer Portal. Install it in your server with the bot and applications.commands scopes and access to the selected channel. The slash command uses the Guilds intent. Copy your user ID from Discord with Developer Mode enabled.

From this directory, run `install -m 600 .env.example .env` on first setup. Edit .env locally to set the bot token, DISCORD_GUILD_ID and DISCORD_CHANNEL_ID. Set DISCORD_USER_ID to override the default application owner or select an operator for a team-owned app. Run `npm ci` and `npm start`. Leave the process running while using Discord.

Power alerts use a separate incoming webhook. Create a webhook in the factory channel and run `python3 scripts/connect-discord-alerts.py` from the repository root. When the fake server is selected, alerts reflect sample data. The script checks the webhook's server and channel, then applies the monitoring configuration.

## Blueprint design

Open [Blueprint Designer in Grafana](http://localhost:3030/d/blueprint-designer/blueprint-designer) and select **Start design**. Choose the production item and rate. A single Codex design and review round produces a Mk.3 layout, drawings and tile files. Each job page lists its verification outcome and artifacts. Status and job IDs are shared across Grafana, Discord and game chat. Localhost links open on the PC running the designer.

In the configured Discord channel, use `/blueprint-design target:Rotor rate:4`, then `/blueprint-status id:<job-id>`. In-game chat uses `@foreman design Rotor at 4/min` and `@foreman status <job-id>`. Requests without arguments use 2 Heavy Modular Frames/min. Designs are offline Mk.3 proposals. Placement requires a suitable save, its blueprint folder and an in-game placement check.

With the monitoring stack running, provision the Grafana dashboard using `./infra/designer/install.sh` from the repository root. Start `node bridge/designer-server.mjs` there and `npm start` in the bridge directory. The designer accepts one job at a time. Run the designer under the WSL account with the signed-in Codex CLI. Job files are under `tools/planner/runs/designer/<job-id>/`. See [game chat setup](game.md) to connect FRM.

## Foreman operations

Use `/jobs` in the factory channel for construction progress, warehouse counts and design links. The configured operator can use `/ask` privately or mention the bot for a public reply. Exact commands use the [local queue](../tools/pilot/QUEUE.md). Free-form questions use an isolated Codex request without shell access. It can draft a schedule for the operator to review. Terminal conversations and Discord chat have separate histories and share the live queue.

The Discord service calls the local construction worker every 30 seconds. The worker checks the loaded session before work and uses a single-writer lock. An explicit build preview lets the operator approve an installed blueprint and its cost in Discord. Placement also works from the [local pilot](../tools/pilot/CONTROL.md). Keep the queue database with the local game account across service upgrades.

New completed or failed design jobs get a Discord image card with available drawings. A failed design without drawings gets a status card. Image rendering uses the viewer's Playwright dependency and a locally installed browser. Set CHROME_BIN when its location is nonstandard. Preview field reports with `node bridge/site-report.mjs preview report.json` using two existing game or viewer PNG files. After reviewing the generated image, an authorized operator can use `node --env-file=bridge/.env bridge/site-report.mjs publish report.json`. Each report ID has a local Discord delivery receipt. The sender verifies the application, server, channel and embedded image.
