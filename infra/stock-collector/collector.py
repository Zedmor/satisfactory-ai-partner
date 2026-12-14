import http.client
import json
import os
import signal
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

sys.path.insert(0, str(Path(__file__).resolve().parent))
from functools import lru_cache

from construction_inventory import collect
from operations import observe
from supply_chain import summarize
from project_status import collect_status
from routing import audit

POLL_SECONDS = 30
MAX_RESPONSE = 16 * 1024 * 1024


def deadline(signum, frame):
    raise TimeoutError("FRM poll exceeded 20 seconds")


def fetch(path):
    connection = http.client.HTTPConnection(
        os.environ["FRM_HOST"], int(os.environ["FRM_PORT"]), timeout=5
    )
    try:
        connection.request("GET", path, headers={"Accept": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError(f"{path} returned HTTP {response.status}")
        body = response.read(MAX_RESPONSE + 1)
        if len(body) > MAX_RESPONSE:
            raise ValueError(f"{path} exceeded response size limit")
        if response.length not in (None, 0):
            raise ValueError(f"{path} ended before declared content length")
        return json.loads(body)
    finally:
        connection.close()


def label(record, field):
    value = record[field]
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"invalid {field}")
    return value


def pool(containers):
    if not isinstance(containers, list):
        raise ValueError("expected container array")
    totals = {}
    names = {}
    seen = set()
    for container in containers:
        identifier = label(container, "ID")
        if identifier in seen:
            raise ValueError("duplicate container ID")
        seen.add(identifier)
        inventory = container["Inventory"]
        if not isinstance(inventory, list):
            raise ValueError("expected Inventory array")
        if container.get("SlotsUsed", 0) > 0 and not inventory:
            raise ValueError("occupied container has empty Inventory")
        for item in inventory:
            item_class = label(item, "ClassName")
            item_name = label(item, "Name")
            amount = item["Amount"]
            if type(amount) is not int or amount < 0:
                raise ValueError("expected nonnegative integer Amount")
            if names.setdefault(item_class, item_name) != item_name:
                raise ValueError("conflicting names for one item class")
            totals[item_class] = totals.get(item_class, 0) + amount
    return [(key, names[key], value) for key, value in totals.items()]


def sample():
    signal.alarm(20)
    try:
        session = label(fetch("/getSessionInfo"), "SessionName")
        sampled_at = datetime.now(UTC)
        containers = fetch("/getStorageInv")
        items = pool(containers)
        if label(fetch("/getSessionInfo"), "SessionName") != session:
            raise ValueError("session changed during inventory read")
        return sampled_at, session, len(containers), items
    finally:
        signal.alarm(0)


def database():
    return psycopg.connect(connect_timeout=5, application_name="partner-stock-collector",
                           options="-c statement_timeout=10s -c lock_timeout=5s")


def persist(sampled_at, session, count, items):
    with database() as db, db.cursor() as cur:
        cur.execute("""
            INSERT INTO public.partner_stock_heartbeat
                (sampled_at, session_name, scope, container_count, item_count)
            VALUES (%s, %s, 'storage', %s, %s)
        """, (sampled_at, session, count, len(items)))
        cur.executemany("""
            INSERT INTO public.partner_stock_snapshot
                (sampled_at, session_name, item_class, item_name, quantity, scope)
            VALUES (%s, %s, %s, %s, %s, 'storage')
        """, ((sampled_at, session, *item) for item in items))
    print(f"{sampled_at.isoformat()} session={session!r} storage containers={count} items={len(items)}")


def construction_sample():
    signal.alarm(20)
    try:
        session = label(fetch("/getSessionInfo"), "SessionName")
        started = datetime.now(UTC)
        rows = collect(fetch)
        if label(fetch("/getSessionInfo"), "SessionName") != session:
            raise ValueError("session changed during construction stock read")
    finally:
        signal.alarm(0)
    with database() as db:
        db.execute("""
            INSERT INTO public.partner_construction_inventory AS s(session_name, sampled_at, inventories)
            VALUES (%s,%s,%s)
            ON CONFLICT (session_name) DO UPDATE SET
                sampled_at=excluded.sampled_at, inventories=excluded.inventories
            WHERE excluded.sampled_at > s.sampled_at
        """, (session, started, Jsonb(rows)))


def project_sample():
    signal.alarm(20)
    try:
        session = label(fetch("/getSessionInfo"), "SessionName")
        started = datetime.now(UTC)
        read = lru_cache(maxsize=12)(fetch)
        observations = collect_status(read, session)
        if label(fetch("/getSessionInfo"), "SessionName") != session:
            raise ValueError("session changed during project status read")
    finally:
        signal.alarm(0)
    with database() as db:
        db.execute("""
            INSERT INTO public.partner_project_status (session_name, sampled_at, observations)
            VALUES (%s,%s,%s)
        """, (session, started, Jsonb(observations)))

    # A new endpoint failing must not suppress P0 or research snapshots.
    if session == "test":
        signal.alarm(20)
        try:
            report = observe(read)
            try:
                report["chain"] = summarize(read)
            except Exception as exc:
                print(f"Supply chain skipped: {exc}")
            end = fetch("/getSessionInfo")
            if label(end, "SessionName") != session:
                raise ValueError("session changed during site read")
            report.update(playtime=end["TotalPlayDuration"], paused=end["IsPaused"])
        finally:
            signal.alarm(0)
        with database() as db:
            db.execute("""
                INSERT INTO public.partner_operations(session_name, sampled_at, report)
                VALUES (%s,%s,%s)
            """, (session, started, Jsonb(report)))

        # Reuse the same FRM responses. Isolate audit failures from the history.
        routes = audit(read, report)
        with database() as db:
            db.execute("""
                INSERT INTO public.partner_routing AS a(session_name, sampled_at, report)
                VALUES (%s,%s,%s) ON CONFLICT (session_name) DO UPDATE
                SET sampled_at=excluded.sampled_at, report=excluded.report
                WHERE excluded.sampled_at>a.sampled_at
            """, (session, started, Jsonb(routes)))


def expire_history():
    # Bound each delete to keep cleanup responsive after a long shutdown.
    tables = (("partner_operations", "sampled_at"), ("partner_stock_heartbeat", "sampled_at"), ("partner_factory_history", "time"),
              ("partner_entity_history", "sampled_at"), ("partner_construction_history", "sampled_at"),
              ("partner_alert_history", "sampled_at"), ("partner_project_status", "sampled_at"))
    with database() as db:
        for table, column in tables:
            cutoff = "timezone('UTC', now())" if column == "time" else "now()"
            db.execute(f"""
                DELETE FROM public.{table} WHERE ctid IN (
                    SELECT ctid FROM public.{table}
                    WHERE {column} < {cutoff} - interval '30 days'
                    ORDER BY {column} LIMIT 1000
                )
            """)


def main():
    signal.signal(signal.SIGALRM, deadline)
    while True:
        started = time.monotonic()
        try:
            persist(*sample())
        except Exception as exc:
            print(f"sample failed: {type(exc).__name__}: {exc}")
        try:
            construction_sample()
        except Exception as exc:
            print(f"construction inventory failed: {type(exc).__name__}: {exc}")
        try:
            project_sample()
        except Exception as exc:
            print(f"Project status sample failed: {exc}")
        try:
            expire_history()
        except psycopg.Error as exc:
            print(f"History cleanup failed: {exc}")
        time.sleep(max(1, POLL_SECONDS - (time.monotonic() - started)))


if __name__ == "__main__":
    main()
