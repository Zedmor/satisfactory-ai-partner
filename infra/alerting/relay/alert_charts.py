"""Plot the rule's observed signal around a Grafana webhook transition."""
from datetime import datetime
from http.client import HTTPConnection, HTTPException
import json
import math
from pathlib import Path
import runpy
import time
from urllib.parse import urlencode

from plot import render_chart


# In the relay image the provisioner definitions are beside this module.
_here = Path(__file__).resolve().parent
_rules_file = _here / "rules.py"
if not _rules_file.exists():
    _rules_file = _here.parent / "rules.py"
_RULES = {r["title"]: r for r in runpy.run_path(str(_rules_file))["rules"]("")}
_SOURCE = ("url", "session_name")
_SIGNALS = {
    "sf-telemetry-stale": ("Power sample age (s)", ("url",)),
    "sf-grid-reserve": ("Actual reserve (MW)", (*_SOURCE, "circuit_id")),
    "sf-fuse": ("Fuse state (1 = tripped)", (*_SOURCE, "circuit_id")),
    "sf-battery-low": ("Charge while discharging (%)", (*_SOURCE, "circuit_id")),
    "sf-derailment": ("Train state (1 = derailed)", (*_SOURCE, "name")),
    "sf-production-shortfall": ("Unmet demand (%) at a deficit of ≥1 unit/min", (*_SOURCE, "item_name")),
    "sf-peak-risk": ("Peak demand / capacity (%)", (*_SOURCE, "circuit_id")),
    "sf-stock-stale": ("Completed stock count age (s)", ()),
    "sf-stock-runway": ("Projected stock remaining (min)", ("session_name", "item_name")),
    "sf-notification-failures": ("Webhook failures in the previous 5 min", ()),
}
_LIMIT = 6
_STEP = 30
_WINDOW = 30 * 60
_BUDGET = 3.0
_MAX_BYTES = 256 * 1024


def _number(value):
    try:
        n = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return n if math.isfinite(n) else None


def _stamp(alert, key):
    value = alert.get(key)
    if isinstance(value, str):
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if dt.tzinfo and dt.year > 1970:
                return dt.timestamp()
        except (ValueError, OverflowError):
            pass
    return None


def _json(host, port, path, deadline, body=None):
    def remaining():
        seconds = deadline - time.monotonic()
        if seconds <= 0:
            raise TimeoutError
        return min(seconds, 1.5)

    conn = HTTPConnection(host, port, timeout=remaining())
    try:
        conn.connect()
        sock = conn.sock
        sock.settimeout(remaining())
        conn.request("GET" if body is None else "POST", path,
                     body=None if body is None else json.dumps(body),
                     headers={"Content-Type": "application/json"})
        sock.settimeout(remaining())
        raw = bytearray()
        with conn.getresponse() as response:
            if response.status != 200:
                raise ValueError("history query failed")
            while not response.isclosed() and len(raw) <= _MAX_BYTES:
                sock.settimeout(remaining())
                chunk = response.read1(32768)
                if not chunk:
                    break
                raw.extend(chunk)
        if len(raw) > _MAX_BYTES:
            raise ValueError("history response too large")
        return json.loads(raw)
    finally:
        conn.close()


def _prom_history(expr, scope, start, end, deadline):
    # Extend every metric selector, including both sides of binary operators.
    if scope:
        matchers = ",".join(k + "=" + json.dumps(v, ensure_ascii=False) for k, v in scope.items())
        expr = expr.replace("{", "{" + matchers + ",")
    # The alert uses a healthy default for an absent counter. In a graph show
    # the gap so an outage cannot look like observed successful delivery.
    expr = expr.removesuffix(" or vector(0)")
    params = urlencode(dict(query=expr, start=start, end=end, step=_STEP, timeout="1s", limit=2))
    data = _json("prometheus", 9090, "/api/v1/query_range?" + params, deadline)
    if data["status"] != "success" or data["data"]["resultType"] != "matrix":
        return {}
    rows = data["data"]["result"]
    if len(rows) != 1 or any(rows[0]["metric"].get(k) != v for k, v in scope.items()):
        return {}
    return {float(t): _number(v) for t, v in rows[0]["values"]}


def _sql_text(value):
    # A UTF-8 hex literal is invariant to PostgreSQL string-escape settings.
    return "convert_from(decode('" + value.encode().hex() + "', 'hex'), 'UTF8')"


def _stock_history(rule, scope, start, end, deadline):
    query = rule["data"][0]
    sql = query["model"]["rawSql"].replace("now()", "tick")
    if rule["uid"] == "sf-stock-stale":
        sql = sql.replace("WHERE scope =", "WHERE sampled_at <= tick AND scope =", 1)
    else:
        session = _sql_text(scope["session_name"])
        item = _sql_text(scope["item_name"])
        # Scope the rule's ten-minute sample window to each historical tick.
        # Both pooled counts and the completeness checks come from the rule.
        sql = f"""
            WITH partner_stock_heartbeat AS (
                SELECT * FROM public.partner_stock_heartbeat
                WHERE sampled_at <= tick AND session_name = {session}
                  AND (SELECT count(DISTINCT url) = 1 FROM public.cache WHERE session_name = {session}
                       AND url <> '' AND url NOT ILIKE '%fakeserver%')
            )
            SELECT minutes_left FROM ({sql}) AS runway WHERE item_name = {item}
        """
    sql = f"""
        SELECT extract(epoch FROM tick)::double precision AS epoch,
               ( {sql} ) AS value
        FROM generate_series(to_timestamp({start}), to_timestamp({end}),
                             interval '{_STEP} seconds') AS ticks(tick)
        ORDER BY tick
    """
    model = dict(query["model"], rawSql=sql)
    body = {"from": str(start * 1000), "to": str(end * 1000), "queries": [model]}
    result = _json("grafana", 3000, "/api/ds/query", deadline, body)["results"]["A"]
    if result.get("error") or len(result["frames"]) != 1:
        return {}
    epochs, values = result["frames"][0]["data"]["values"]
    return {float(t): _number(v) for t, v in zip(epochs, values, strict=True)}


def _subject(labels):
    parts = []
    if labels.get("session_name"):
        parts.append(labels["session_name"])
    if labels.get("circuit_id"):
        parts.append("Grid " + labels["circuit_id"])
    for key in ("item_name", "name"):
        if labels.get(key):
            parts.append(labels[key])
    return " · ".join(p[:64] for p in parts)


def _events(state, alerts, omitted):
    series = []
    for alert in alerts:
        labels = alert.get("labels", {})
        label = labels.get("alertname", "Factory alert")[:80]
        subject = _subject(labels)
        if subject:
            label = subject + " · " + label
        # Grafana values describe the notification evaluation, which can be
        # later than startsAt. Keep them in the legend, off the time axis.
        values = alert.get("values")
        if isinstance(values, dict):
            measurements = []
            for ref, raw in values.items():
                value = _number(raw)
                if value is not None:
                    measurements.append(f"{str(ref)[:12]}={value:g}")
                if len(measurements) == 2:
                    break
            if measurements:
                label = ", ".join(measurements) + " · " + label
        points = []
        onset = _stamp(alert, "startsAt")
        if onset is not None:
            points.append((onset, 1))
        recovery = _stamp(alert, "endsAt") if state == "resolved" else None
        if recovery is not None and (onset is None or recovery >= onset):
            if onset is not None and recovery > onset:
                points.append((recovery, 1))
            points.append((recovery, 0))
        series.append((label, points))
    note = "Transitions from the webhook"
    if omitted:
        note += f" · {omitted} more instances"
    return render_chart(state.capitalize() + " · Alert events", "1 = firing   0 = resolved",
                        series, note=note)


def chart_for_alerts(state, alerts):
    """Return a PNG for one firing or resolved section of a webhook."""
    members = alerts[:_LIMIT]
    omitted = len(alerts) - len(members)
    names = {a.get("labels", {}).get("alertname") for a in members}
    rule = _RULES.get(next(iter(names))) if len(names) == 1 else None
    if not rule or rule["uid"] not in _SIGNALS:
        return _events(state, members, omitted)
    unit, keys = _SIGNALS[rule["uid"]]
    event_key = "endsAt" if state == "resolved" else "startsAt"
    stamps = [_stamp(a, event_key) for a in members]
    if None in stamps or max(stamps) - min(stamps) >= _WINDOW:
        return _events(state, members, omitted)
    end = min(int(time.time()), math.ceil(max(stamps)) + _STEP)
    start = end - _WINDOW
    if min(stamps) < start or max(stamps) > end:
        return _events(state, members, omitted)
    series = []
    deadline = time.monotonic() + _BUDGET
    for alert in members:
        labels = alert.get("labels", {})
        scope = {k: labels.get(k) for k in keys}
        if any(not v or len(v) > 512 for v in scope.values()):
            continue
        model = rule["data"][0]["model"]
        try:
            if "expr" in model:
                observed = _prom_history(model["expr"], scope, start, end, deadline)
            else:
                observed = _stock_history(rule, scope, start, end, deadline)
            points = [(t, observed.get(t)) for t in range(start, end + 1, _STEP)]
            if not any(v is not None for _, v in points):
                continue
        except TimeoutError:
            break
        except (HTTPException, OSError, KeyError, TypeError, ValueError, OverflowError):
            continue
        label = _subject(labels) or unit.split(" (")[0]
        series.append((label, points))
    if not series:
        return _events(state, members, omitted)
    evaluator = rule["data"][1]["model"]["conditions"][0]["evaluator"]
    limit, = evaluator["params"]
    comparison = ">" if evaluator["type"] == "gt" else "<"
    note = "Window ends near the webhook transition"
    if len(series) < len(members):
        note += f" · {len(members) - len(series)} missing histories"
    if omitted:
        note += f" · {omitted} more instances"
    return render_chart(state.capitalize() + " · " + rule["title"], unit, series,
                        start=start, end=end, threshold=(limit, f"Alert {comparison} {limit:g}"), note=note)
