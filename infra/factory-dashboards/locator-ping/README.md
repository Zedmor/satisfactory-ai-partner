# Pioneer locator ping

The Item locator uses a local Grafana panel to send a destination to the selected pioneer. On panel 2, set `type` to `satisfactory-locatorping-panel` and `options` to `{}`. Keep the PostgreSQL target that returns `Facing` and `X, Y, Z (m)`. The panel reads the locator's existing session, pioneer, item and site variables. Building links should include `var-site` with the building ID.

Selecting a concrete destination sends one JSON POST to `http://localhost:3032/ping`. The browser supplies the Grafana Origin. The ping service owns FRM credentials and validates the selection. A tab remembers its last attempt across refreshes and reloads. Repeat ping sends another request for the current destination, including after a failed or unconfirmed delivery.

## Provision the plugin

In `references/satisfactory-monitoring/docker-compose.override.yml`, extend the existing Grafana service with the following block.

```yaml
services:
  grafana:
    extends:
      file: ../../infra/factory-dashboards/locator-ping/compose.yaml
      service: locator-panel
```

From the monitoring stack directory, run:

```sh
docker compose config -q
docker compose up -d --no-deps --pull never grafana
```

This mounts the plugin read-only alongside the existing plugins and permits its specific unsigned ID. Grafana uses its existing data volume. The plugin is ready when `/api/plugins/satisfactory-locatorping-panel/settings` returns its metadata. Refresh the browser after installing it.

**Place marker** creates or moves the selected pioneer's cyan Item locator marker at the live building coordinates. The game saves the marker and displays it at every compass distance. **Remove marker** clears that pioneer's locator marker even after the destination filter changes. Selecting a building places the marker and sends the existing transient ping. Refreshing the same selection reads its live marker status. After removal, the marker stays cleared on refresh.

The marker routes use the SatisfactoryAgent game-thread bridge. Install its marker handler with `python3 tools/pilot/install_sensor.py "<SatisfactoryAgent Scripts directory>"` and run `bridge/navigation-deploy.sh`. For a nonstandard Steam installation, set `SATISFACTORY_AGENT_MAILBOX` to its mailbox directory before deployment.
