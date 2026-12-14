import http.client
import json
import signal
import time
from datetime import datetime, timezone

import psycopg
from psycopg.types.json import Jsonb


RULES_PATH = "/api/prometheus/grafana/api/v1/rules?limit_alerts=10000"
MAX_RESPONSE = 16 * 1024 * 1024
POLL_SECONDS = 30


def timeout(signum, frame):
    raise TimeoutError("Grafana rules request exceeded 20 seconds")


def fetch():
    connection = http.client.HTTPConnection("grafana", 3000, timeout=5)
    signal.alarm(20)
    try:
        connection.request("GET", RULES_PATH, headers={"Accept": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError(f"Grafana rules returned HTTP {response.status}")
        body = response.read(MAX_RESPONSE + 1)
        if len(body) > MAX_RESPONSE or response.length not in (None, 0):
            raise ValueError("oversized or incomplete Grafana rules response")
        return json.loads(body)
    finally:
        signal.alarm(0)
        connection.close()


def total(record):
    counts = record["totals"]
    if not isinstance(counts, dict) or any(type(n) is not int or n < 0 for n in counts.values()):
        raise ValueError("invalid native state totals")
    return sum(counts.values())


def required_text(record, key):
    value = record[key]
    if not isinstance(value, str) or not value:
        raise ValueError(f"missing native {key}")
    return value


def flatten(payload):
    if payload["status"] != "success" or payload.get("warnings"):
        raise ValueError("unsuccessful or partial Grafana rules result")
    data = payload["data"]
    if not isinstance(data["groups"], list):
        raise ValueError("missing native rule groups")
    rule_uids = set()
    instances = []
    for group in data["groups"]:
        rules = group["rules"]
        if not isinstance(rules, list) or len(rules) != total(group):
            raise ValueError("incomplete native rule group")
        for rule in rules:
            uid = required_text(rule, "uid")
            name = required_text(rule, "name")
            if uid in rule_uids:
                raise ValueError(f"duplicate native rule {uid}")
            rule_uids.add(uid)
            if rule["type"] == "recording":
                continue
            alerts = rule.get("alerts", [])
            if not isinstance(alerts, list) or len(alerts) != total(rule):
                raise ValueError(f"incomplete native instances for {uid}")
            if not alerts and rule["state"] not in ("inactive", "normal"):
                raise ValueError(f"{uid} has state {rule['state']} without instances")
            for alert in alerts:
                labels = alert["labels"]
                if not isinstance(labels, dict) or not all(isinstance(v, str) for v in labels.values()):
                    raise ValueError(f"invalid instance labels for {uid}")
                since = alert.get("activeAt")
                if since is not None and datetime.fromisoformat(since).tzinfo is None:
                    raise ValueError(f"missing timezone on activeAt for {uid}")
                instances.append({
                    "rule_uid": uid,
                    "rule_name": name,
                    "state": required_text(alert, "state"),
                    "since": since,
                    "summary": alert.get("annotations", {}).get("summary"),
                    "labels": labels,
                })
    if len(rule_uids) != total(data):
        raise ValueError("incomplete native rule list")
    return len(rule_uids), instances


def poll():
    sampled_at = datetime.now(timezone.utc)
    rule_count, instances = flatten(fetch())
    with psycopg.connect(connect_timeout=5, application_name="partner-grafana-alerts",
                         options="-c statement_timeout=10s -c lock_timeout=5s") as db:
        db.execute("""
            INSERT INTO public.partner_grafana_alert_snapshot AS s (sampled_at, rule_count, instances)
            VALUES (%s, %s, %s)
            ON CONFLICT (singleton) DO UPDATE
            SET sampled_at = excluded.sampled_at, rule_count = excluded.rule_count, instances = excluded.instances
            WHERE s.sampled_at < excluded.sampled_at
        """, (sampled_at, rule_count, Jsonb(instances)))
    print(f"{sampled_at.isoformat()} rules={rule_count} instances={len(instances)}")


if __name__ == "__main__":
    signal.signal(signal.SIGALRM, timeout)
    while True:
        started = time.monotonic()
        try:
            poll()
        except Exception as exc:
            print(f"Grafana poll failed: {type(exc).__name__}: {exc}")
        time.sleep(max(1, POLL_SECONDS - (time.monotonic() - started)))
