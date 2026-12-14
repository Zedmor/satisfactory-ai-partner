# Factory operations in Grafana

Open [Factory overview](http://localhost:3030/d/partner-overview). Use the **Factory dashboards** menu to follow a shortage into production, machine diagnostics, inventory, logistics or power. The **Batch requirements** dashboard uses a completed blueprint design as its bill of materials. Choose the design and order quantity at the top. All session-scoped dashboards use the game session `test` automatically, including links saved with another session.

[Central warehouse](http://localhost:3030/d/partner-hamburg/central-warehouse) tracks the 23 active HM-1 pick bays. Select a bay to view its history, or select a material for the locator. Hourly gains and draws sum observed inventory changes. Concurrent arrivals and withdrawals can cancel. Pickable counts exclude stock on belts, receiving and the 2B01 overflow pair.

[Warehouse network](http://localhost:3030/d/partner-warehouses/warehouse-network) compares stock inside and outside HM-1. Click a material to list producers, output buffers and possible routes to the central Sink. The route survey includes automated return hops and shows its own timestamp. Select Returns in the location menu to inspect shipping buffers. [Project performance](http://localhost:3030/d/partner-sites/project-performance) compares rates against design and shows the last hour of available samples. Select a site to inspect machines, missing inputs and project storage. The elevator counters measure accepted parts.

The [Item locator](http://localhost:3030/d/partner-locator/item-locator) places storage, freight platforms, truck stations, machine buffers and producers on the Satisfactory terrain map. Choose an item and a pioneer. Gold squares mark storage, blue circles mark producers and purple markers show machine buffers. The pink tip of the yellow triangle points in the direction the character faces. Select a building in **Location details** to draw its straight-line bearing. Distance uses the horizontal plane, and the table gives signed X, Y and elevation in metres. If the game disconnects, the cache can retain the last reported position.

Selecting a destination also sends a temporary world ping and a Foreman chat message with compass bearing, horizontal distance and elevation difference. Use **Repeat ping** to mark it again from your current position. The game shares pings and chat with other players. The [locator panel](locator-ping/README.md) calls the local navigation service on port 3032. Run `bridge/navigation-deploy.sh` from the repository root to start or repair it using the configured game credential in `bridge/.env.game`.

The overview polls a snapshot of Grafana-managed alarm instances. The **Affected** column identifies each item, circuit or train, and item links open the locator. The alert snapshot is collected independently of game telemetry by the same deployment as the stock collector.

Batch planning treats all monitored storage containers in the selected session as one stock pool. It deducts finished goods first and propagates only unmet demand through the recipe tree. A completed empty count represents zero stock. Missing or older-than-three-minute counts leave the calculation empty. The calculation excludes in-transit stock, reservations, machine buffers, scheduled receipts, travel time and work already in progress. Orders are independent scenarios. Viewing one does not consume or reserve inventory.

The live monitoring stack supplies rates and machine snapshots. The [stock collector](../stock-collector/README.md) adds timestamped container balances. The design bridge stores the selected round's production plan beside each finished job. To backfill older jobs after upgrading the bridge, restart the designer service when idle.

## Plan an expansion

Open **Planning → Expansion projects** in the left sidebar. Select a project or choose **New expansion project**. **Edit project** saves its stage, engineering notes, power and water budgets, capacity sheet, linked design jobs and commissioning checks. Put the current on-site action on the first line of the construction sequence. It appears in both the portfolio and the project plan. [Phase 4 project](http://localhost:3030/d/partner-expansion-project/expansion-project-plan?var-project=phase-4)

**Start project blueprint** opens the local designer with the selected project and Mk.2 preselected. Open a linked design to inspect its drawings, renders, specs, placement instructions and game files. The construction kit totals one set of each priced design and compares it with freshly sampled container stock. Budget repeated placements, external utility connections and transport routes in the construction plan. The kit estimate includes the optional hall when a full hall package is attached.

The grid budget compares dependable generation against baseline peak, new processing, auxiliary loads and the chosen reserve. The water budget subtracts usable return from gross demand, then compares fresh demand with reserved supply. Leave unmeasured inputs blank until the site survey supplies them. Stage is the project owner's assessment. Check each verification box after recording the relevant result.

## Install on this monitoring stack

1. From the repo root, run `infra/stock-collector/deploy.sh` once the monitoring stack points at live FRM.
2. Run `tools/planner/.venv/bin/python -IB infra/factory-dashboards/install.py`. It applies the SQL schema (including `infra/designer/expansion.sql`), runs `seed-expansions.py`, and provisions the dashboards and their folders. Fleet overview stays the organization home.
3. To verify component netting, run `docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U postgres < ../../infra/factory-dashboards/check-mrp.sql` from `references/satisfactory-monitoring`.

The installer pins server-scoped dashboards, including the bundled drilldowns, to the monitoring stack's `FRM_HOST` and `FRM_PORT`. Run it again after changing the game endpoint or updating the dashboards.

4. Run `python3 infra/factory-dashboards/sidebar/sidebar.py --install` after dashboard provisioning. This installs the local supply chain panel and updates the native sidebar with a Grafana-only restart.

## Plan across production lines

Open [Factory supply chain](http://localhost:3030/d/partner-chain/factory-supply-chain). Choose **Constraints** for current supply interruptions. **Map** groups production by stage. Select a stage, choose a line and use **Trace supply → consumers** to explore its recipe dependencies. The same snapshot is available from `scripts/factory-flow`, with `scripts/factory-flow R2` for the computer site and `scripts/factory-flow --json` for analysis.

The panel groups each extractor, machine and generator once by site and main output. Legacy covers assets outside the project registry. Each bar counts units. Percentages average the individual lines’ output-to-capacity ratios, excluding reserve burners and unconfigured units. A full output is distinct from input starvation. The 30-minute trend uses available unpaused observations, and the live report expires after 100 seconds. Secondary outputs appear on their source line. Consumers are potential recipe connections. Verify routing and receipts separately.

## Browse by task

Open **Dashboards → Factory operations**. Each subfolder includes both partner dashboards and the relevant dashboards supplied by the monitoring stack.

| Folder | Dashboards |
| --- | --- |
| [Overview & alerts](http://localhost:3030/dashboards/f/sf-overview/overview-and-alerts) | Fleet overview, Factory alerting |
| [Materials & storage](http://localhost:3030/dashboards/f/sf-materials/materials-and-storage) | Central warehouse, Warehouse network, Item locator, Material balance & shortages, Inventory & stock, Storage |
| [Planning](http://localhost:3030/dashboards/f/sf-planning/planning) | [Expansion portfolio](http://localhost:3030/d/partner-expansion), [Expansion project detail](http://localhost:3030/d/partner-expansion-project) |
| [Power & diagnostics](http://localhost:3030/dashboards/f/sf-power/power-and-diagnostics) | Power operations, Power, Spatial machine diagnostics, Efficiency |
| [Production & planning](http://localhost:3030/dashboards/f/sf-production/production-and-planning) | Project performance, Production planning, Factory Production, Global Production, Batch requirements, Blueprint Designer |
| [Transport & logistics](http://localhost:3030/dashboards/f/sf-transport/transport-and-logistics) | Logistics & resource flow, Trains, Vehicles, Drones |
| [World & exploration](http://localhost:3030/dashboards/f/sf-world/world-and-exploration) | Players, Drop Pods |

The organizer keeps the existing **Factory operations** folder UID used by Grafana alert rules. It creates seven child folders, with a file provider per child UID and a fallback provider for the parent. Providers poll every 15 seconds and permit UI edits. Their directories under `grafana/dashboards/.factory-folders/` contain relative symlinks to the original JSON files, so the supplied dashboards and each project installer retain their original source paths. Grafana's persistent database stores folder ancestry, dashboard history and permissions.

During the first migration the organizer compares the live dashboard definitions with their source files. If a UI edit has diverged from its source, reconcile those versions before running it again. The migration briefly releases the old provider with deletion disabled, then loads the grouped providers. Rerunning the organizer reloads and verifies the layout. New dashboards without a category appear directly in **Factory operations**. The installers run `folders.py --links-only` to register new files. An additional reader is hot-reloaded when a new category needs one. Run that command after copying a source by hand. To put a dashboard in a child folder, add its UID to `GROUPS` and rerun the organizer.

### Windows localhost access

The WSL system sockets in [loopback](loopback/) serve Grafana at `localhost:3030` and forward the monitoring bridge on port 18080 to the game's local FRM endpoint on port 8080. Both sockets start at WSL boot. Grafana's per-connection service resolves the current container address when accepting a connection. The templates assume Docker from Snap and the `satisfactory-monitoring_default` network. Set the Linux account and bridge address in the installed copies. Use the same bridge and port for `FRM_HOST` and `FRM_PORT` in the local monitoring environment.

To check the installed listeners, run `systemctl status satisfactory-grafana.socket satisfactory-frm.socket`. To restore them after reinstalling WSL, run the following from the repository root as a WSL administrator:

```sh
install -Dm755 infra/factory-dashboards/loopback/satisfactory-grafana-connect /usr/local/libexec/satisfactory-grafana-connect
install -m644 infra/factory-dashboards/loopback/*.socket infra/factory-dashboards/loopback/*.service /etc/systemd/system/
gateway=$(docker network inspect satisfactory-monitoring_default --format '{{(index .IPAM.Config 0).Gateway}}')
test -n "$gateway" && test -n "$SUDO_USER" || exit 1
sed -i "s/192[.]0[.]2[.]1/$gateway/" /etc/systemd/system/satisfactory-frm.socket
sed -i "s/^User=factory$/User=$SUDO_USER/" /etc/systemd/system/satisfactory-grafana@.service
systemctl daemon-reload
systemctl enable --now satisfactory-grafana.socket satisfactory-frm.socket
```
