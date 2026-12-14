# Factory alarms

[Factory alerting](http://localhost:3030/d/partner-alerts) lists native Grafana alert instances and monitors the scheduler and outbound delivery failures. The factory overview shows firing and pending instances from the same rules. The factory-watch evaluation group runs once a minute. Alert instances carry `service=satisfactory`. The notification policy groups instances by rule, waits 10 seconds on a new group, batches changes for a minute, and repeats ongoing incidents every six hours.

| Alarm | Trigger |
|---|---|
| Live factory telemetry is stale | Live power samples older than two minutes for one minute, or missing telemetry |
| Stock collector is stale | Latest completed pooled storage snapshot older than three minutes, or missing |
| Grid fuse tripped / Train derailed | FRM reports the condition on evaluation |
| Discharging battery near empty | Below 10% for one minute while draining |
| Grid draw exceeds capacity | Negative actual reserve for five minutes |
| Peak grid demand exceeds capacity | Maximum configured demand above 110% of capacity for ten minutes |
| Sustained material shortfall | Demand exceeds current production by more than 10% and at least one unit/min for ten minutes |
| Stored material running low | Latest pooled inventory and net withdrawals imply less than 30 minutes remaining for three minutes, measured from at least eight minutes of valid snapshots |
| Grafana notification delivery failed | Webhook failure counter increased over five minutes |

Firing and resolved groups go through the internal Discord relay into **#satisfactory**. Each state card includes a PNG of the affected instances and the rule threshold over the 30 minutes around the transition. Stock alarms use PostgreSQL history. When history is unavailable or a rule is unfamiliar, the chart uses the reported incident timestamps. The bot needs Attach Files and Embed Links for inline charts. Dashboard links open on the factory PC. A stopped game can legitimately trigger telemetry and stock alarms. Silence those rules in Grafana for planned downtime. When Discord is unavailable, use the local Factory alerting dashboard to inspect incidents and failed deliveries.

## Deploy or repair

From the repository root with the monitoring stack online, run:

```sh
infra/alerting/relay/deploy.sh
python3 infra/alerting/install-monitor.py
python3 infra/alerting/install.py
```

The installer preserves unrelated contact points and routes. After rotating the relay bearer token, recreate the relay and run the installer with `--refresh-relay-secret`. Grafana persists rule and contact configuration in its existing volume.
