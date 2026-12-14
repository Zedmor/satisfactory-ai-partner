"""Grafana alert-rule provisioning payloads for the Factory operations dashboards."""


_LIVE = '{url!="",url!~"(?i).*fakeserver.*",session_name!=""}'
_PROMETHEUS = "PBFA97CFB590B2093"
_POSTGRES = "GhzMNppVk"

# The single stock collector records the session but has no URL column. Use the
# same unambiguous live-session mapping as the stock dashboard. Monitor its last
# completed poll across sessions so switching saves does not strand an alert.
_STOCK_AGE = """
SELECT extract(epoch FROM now() - max(sampled_at))::double precision AS age_seconds
FROM public.partner_stock_heartbeat
WHERE scope = 'storage'
  AND session_name IN (
      SELECT session_name FROM public.cache
      WHERE session_name <> '' AND url <> '' AND url NOT ILIKE '%fakeserver%'
      GROUP BY session_name HAVING count(DISTINCT url) = 1
  )
HAVING max(sampled_at) IS NOT NULL
""".strip()


# Compare two complete pooled counts, spanning at least eight minutes and
# with at least 16 successful polls in the window. The projection assumes
# observed net withdrawals continue; moving items also counts as withdrawal.
_RUNWAY = """
WITH sample_window AS (
  SELECT session_name, min(sampled_at) AS first_at, max(sampled_at) AS last_at
  FROM partner_stock_heartbeat WHERE scope='storage' AND sampled_at > now()-interval '10 minutes'
  GROUP BY session_name HAVING count(*) >= 16
    AND max(sampled_at) > now()-interval '90 seconds'
    AND max(sampled_at)-min(sampled_at) >= interval '8 minutes'
)
SELECT w.session_name, a.item_name,
  (b.quantity * extract(epoch FROM w.last_at-w.first_at)/60 /
   nullif(a.quantity-b.quantity,0))::double precision AS minutes_left
FROM sample_window w
JOIN partner_stock_snapshot a ON a.session_name=w.session_name AND a.sampled_at=w.first_at AND a.scope='storage'
JOIN partner_stock_snapshot b ON b.session_name=w.session_name AND b.sampled_at=w.last_at AND b.scope=a.scope AND b.item_class=a.item_class
WHERE a.quantity>b.quantity AND b.quantity>0
""".strip()


def _query(ref, kind, uid, lookback, **model):
    return {
        "refId": ref,
        "queryType": "",
        "datasourceUid": uid,
        "relativeTimeRange": {"from": lookback, "to": 0},
        "model": {
            "refId": ref,
            "datasource": {"type": kind, "uid": uid},
            "intervalMs": 1000,
            "maxDataPoints": 1,
            **model,
        },
    }


def _prom(expr):
    return _query("A", "prometheus", _PROMETHEUS, 300, expr=expr, instant=True, range=False)


def rules(folder_uid):
    """Return independent HTTP provisioning payloads for the given Grafana folder."""
    def rule(uid, title, category, severity, query, operator, limit, pending,
             dashboard, panel, summary, no_data="OK"):
        threshold = _query(
            "B", "__expr__", "__expr__", 0, type="threshold", expression="A",
            conditions=[{
                "type": "query",
                "evaluator": {"type": operator, "params": [limit]},
                "operator": {"type": "and"},
                "query": {"params": ["B"]},
                "reducer": {"type": "last", "params": []},
            }],
        )
        return {
            "uid": "sf-" + uid,
            "title": title,
            "orgID": 1,
            "folderUID": folder_uid,
            "ruleGroup": "factory-watch",
            "condition": "B",
            "data": [query, threshold],
            "for": pending,
            "noDataState": no_data,
            "execErrState": "Error",
            "labels": {"service": "satisfactory", "severity": severity, "category": category},
            "annotations": {
                "__dashboardUid__": "partner-" + dashboard,
                "__panelId__": str(panel),
                "summary": summary,
            },
        }

    capacity = f"power_capacity{_LIVE}"
    consumed = f"items_consumed_per_min{_LIVE}"
    produced = f"items_produced_per_min{_LIVE}"
    deficit = f"({consumed} - {produced})"
    return [
        rule(
            "telemetry-stale", "Live factory telemetry is stale", "telemetry", "critical",
            _prom(f"time() - max by (url) (timestamp({capacity}))"), "gt", 120, "1m",
            "overview", 2, "Live power samples are missing or older than two minutes.",
            no_data="Alerting",
        ),
        rule(
            "grid-reserve", "Grid draw exceeds capacity", "power", "warning",
            _prom(f"{capacity} - power_consumed{_LIVE}"), "lt", 0, "5m",
            "power", 9, "Circuit {{ $labels.circuit_id }} has drawn more than capacity for five minutes.",
        ),
        rule(
            "fuse", "Grid fuse tripped", "power", "critical",
            _prom(f"fuse_triggered{_LIVE}"), "gt", 0, "0s",
            "power", 8, "The fuse on circuit {{ $labels.circuit_id }} has tripped.",
        ),
        rule(
            "battery-low", "Discharging battery near empty", "power", "critical",
            _prom(f"battery_percent{_LIVE} and (battery_capacity{_LIVE} > 0) "
                  f"and (battery_differential{_LIVE} < 0)"), "lt", 10, "1m",
            "power", 12, "Circuit {{ $labels.circuit_id }} is discharging with less than 10% charge.",
        ),
        rule(
            "derailment", "Train derailed", "logistics", "critical",
            _prom(f"train_derailed{_LIVE}"), "gt", 0, "0s",
            "overview", 12, "Train {{ $labels.name }} has derailed.",
        ),
        rule(
            "production-shortfall", "Sustained material shortfall", "production", "warning",
            _prom(f"(100 * {deficit} / ({consumed} > 0)) and ({deficit} >= 1)"),
            "gt", 10, "10m", "materials", 4,
            "{{ $labels.item_name }} production has missed demand by more than 10% "
            "and at least one unit/min for ten minutes.",
        ),
        rule(
            "stock-stale", "Stock collector is stale", "stock", "warning",
            _query("A", "grafana-postgresql-datasource", _POSTGRES, 300,
                   format="table", rawQuery=True, rawSql=_STOCK_AGE),
            "gt", 180, "0s", "stock", 12,
            "The last complete live storage count is missing or older than three minutes.",
            no_data="Alerting",
        ),
        rule(
            "peak-risk", "Peak grid demand exceeds capacity", "power", "warning",
            _prom(f"(100 * power_max_consumed{_LIVE} / ({capacity} > 0))"),
            "gt", 110, "10m", "power", 10,
            "Circuit {{ $labels.circuit_id }} has exceeded its capacity by over 10% at projected full load for ten minutes.",
        ),
        rule(
            "stock-runway", "Stored material running low", "stock", "warning",
            _query("A", "grafana-postgresql-datasource", _POSTGRES, 300,
                   format="table", rawQuery=True, rawSql=_RUNWAY),
            "lt", 30, "3m", "stock", 8,
            "{{ $labels.item_name }} has less than 30 minutes left at its recent pooled storage drawdown.",
        ),
        rule(
            "notification-failures", "Grafana notification delivery failed", "monitoring", "critical",
            _prom('sum(increase(grafana_alerting_notifications_failed_total{job="grafana-alerting",integration="webhook"}[5m])) or vector(0)'),
            "gt", 0, "0s", "alerts", 4,
            "Grafana recorded a failed webhook notification. Check the Discord relay and contact point.",
        ),
    ]
