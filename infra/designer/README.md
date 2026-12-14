# Blueprint Designer dashboard

With the monitoring Compose stack running from `references/satisfactory-monitoring`, run `./infra/designer/install.sh` from the repository root. The installer creates the table and copies the dashboard into Grafana's existing dashboard provider directory. Re-run it after changing the dashboard or replacing the monitoring checkout. Grafana picks up the file automatically.

Open `/d/blueprint-designer/blueprint-designer` on the local Grafana instance. **Start design** opens the designer on port 3031. Each Design cell links to that job's output page. These localhost links assume the browser runs on the designer host.

The designer service can await `recordJob({id, source, status, detail})` from `bridge/design-db.mjs` on each state change. The job ID stays stable across updates and the original creation time is preserved. Both the installer and writer use the Postgres container's local psql connection.
