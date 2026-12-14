# FRM storage stock

Run `./infra/stock-collector/deploy.sh` from the repository root to install the schema and start or update the Compose sidecar. The script uses the monitoring project's `.env` for FRM_HOST and FRM_PORT, and reuses its running PostgreSQL service's existing credentials. The collector joins `satisfactory-monitoring_default` and restarts with `unless-stopped`. Inspect recent attempts with `docker logs --tail 10 satisfactory-partner-stock-collector-1`.

## Data contract

Every 30 seconds the collector reads `GET /getStorageInv`, bracketed by two `GET /getSessionInfo` calls. The session name must match across both reads. The timestamp is UTC wall time at the start of the inventory GET. Each poll has a 20-second HTTP deadline and a 16 MiB limit per response.

The live storage payload is an array of containers with unique IDs. Each container's Inventory array contains Name, ClassName and Amount. Amount is already the quantity in that container. Sum it across containers by ClassName. The storage scope includes personal storage boxes returned by FRM and excludes cloud inventory.

- `public.partner_stock_heartbeat(sampled_at, session_name, scope, container_count, item_count)` identifies one complete sample. The key is (session_name, scope, sampled_at). item_count counts distinct classes. A valid empty array or a set of empty containers publishes a heartbeat with item_count = 0.
- `public.partner_stock_snapshot(sampled_at, session_name, item_class, item_name, quantity, scope)` holds one row per observed class at that timestamp. scope is 'storage'. Read the heartbeat and its items in one SQL statement. Selecting each item's last known row can mix samples.
- Validation or read failures skip the poll. One PostgreSQL transaction publishes the heartbeat and all items together. The collector keeps 30 days of stock, FRM telemetry, construction inventory and Grafana alert samples across game sessions and service restarts. The partner_factory_history table also stores timestamped live FRM history as the upstream cache receives it. Installing history.sql imports the rows still available in that cache. Both tables use the existing PostgreSQL data volume.

## Read a single item's current quantity

This example always returns one row. The status distinguishes a missing or stale sample, a fresh empty scope, and an unreported item. Quantity stays NULL in those cases. Adjust the requested session and class for your query.

```sql
WITH requested(session_name, item_class) AS (VALUES ('test', 'Desc_CopperSheet_C')),
latest AS (
    SELECT h.*
    FROM public.partner_stock_heartbeat h
    JOIN requested r USING (session_name)
    WHERE h.scope = 'storage'
    ORDER BY h.sampled_at DESC
    LIMIT 1
)
SELECT h.sampled_at,
       CASE WHEN h.sampled_at IS NULL THEN 'missing'
            WHEN h.sampled_at < now() - interval '90 seconds' THEN 'stale'
            WHEN h.item_count = 0 THEN 'empty'
            WHEN s.item_class IS NULL THEN 'unreported'
            ELSE 'observed' END AS status,
       CASE WHEN h.sampled_at >= now() - interval '90 seconds'
            THEN s.quantity END AS quantity
FROM requested r
LEFT JOIN latest h USING (session_name)
LEFT JOIN public.partner_stock_snapshot s
  ON (s.session_name, s.scope, s.sampled_at, s.item_class)
   = (h.session_name, h.scope, h.sampled_at, r.item_class);
```

## Native Grafana alert instances

`deploy.sh` also starts the independent `grafana-alerts` service. Every 30 seconds it reads
`http://grafana:3000/api/prometheus/grafana/api/v1/rules?limit_alerts=10000` with the
monitoring stack's anonymous read access. It atomically replaces one PostgreSQL snapshot after
checking the group, rule and instance counts against Grafana's totals. A failed or truncated
read leaves the previous snapshot and timestamp in place. FRM availability does not affect polling.

- `public.partner_grafana_alert_heartbeat(sampled_at, rule_count, instance_count)` reports the latest successful read, including a complete empty result.
- `public.partner_grafana_alert_instances(sampled_at, rule_uid, rule_name, state, since, summary, labels)` has one row per returned instance, including normal states. `since` is Grafana's `activeAt` and `summary` is the instance annotation. An unavailable value is SQL NULL.
- Match the views on `sampled_at` in one query. A missing heartbeat or one older than 90 seconds means unknown. Only a fresh heartbeat with zero matching active instances supports an all-clear.
- Use `labels->>'service'` to select `satisfactory`. The material label is `item_name`, the grid label is `circuit_id`, and source labels are `session_name` and `url`. Some rules cover the entire service and omit both source labels. Preserve Grafana's state text for display, including reasons such as `Normal (NoData)`.

Expansion project BOMs use a separate complete inventory sample per save. The collector polls physical inventories, including crates, backpacks, the Dimensional Depot, machine buffers, freight and fuel compartments. Outdoor pickups appear in the location detail. The collector replaces the previous construction snapshot only after all sources succeed and the session is rechecked. Grafana leaves stock and shortage columns blank after three minutes without a fresh sample. The original storage history continues sampling independently.

## Hamburg operations

The sidecar publishes 30-second site reports for the test session in partner_operations. The current view ignores incomplete reports and samples older than 100 seconds. Reports expire after 30 days. The optional backfill_operations.py imports up to six hours of recorded quantities and rates before the first full report. Freight, generator and Space Elevator observations begin at commissioning. Missing or mixed bins have unknown usable quantities.

The latest partner_routing row combines live quantities and a dated physical survey. After a belt, splitter or pickup change, run `node tools/pilot/audit-routing.mjs "$SAVE" "$SCRIPTS/warehouse.json" > /tmp/routes.json` with a current autosave, the installed pilot Scripts directory and live FRM on port 8080. The tool compares every belt and lift endpoint with FRM and checks splitter rules. On success inspect the centralSinks and disposal fields, replace infra/stock-collector/routing.json with the result, then rebuild the collector. Update hamburg.json and the project actor lists when machines or bins are rebuilt. This deployment uses native actor IDs for the commissioned save.

The survey describes possible routes, including transfers from the three return docks. It cannot establish per-item Sink throughput. Outside stock includes production reserves and private storage. Check the operating floor and downstream consumers before moving a bin.
