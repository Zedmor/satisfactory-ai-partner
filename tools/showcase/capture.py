"""Archive one local post-event save before rotation. Never upload from this directory."""

import fcntl
import json
import os
import re
import time
from pathlib import Path

from milestones import TARGETS, observe
from snapshot import STATE, approved_reports, digest, local


def choose(events, candidates, now):
    # Keep event times across downtime. Do not mislabel a much later world.
    for event, at in events.items():
        matches = [s for s in candidates if at <= s[0] <= min(now - 8, at + 900)]
        if matches:
            yield event, min(matches)


def write(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


def order_marks(orders, baseline):
    # First deliveries and quarters restart with each new order set.
    if {r["item"] for r in orders} == set(TARGETS):
        yield from observe(orders, [])
        return
    for i, order in enumerate(orders):
        item, goal = order["item"], order["goal"]
        if (
            item not in baseline
            or goal <= 0
            or (item == "Nuclear Pasta" and goal != 100)
        ):
            continue
        for mark in (25, 50, 75, 100):
            if 100 * order["delivered"] >= mark * goal and baseline[item] < mark:
                yield f"order-{i}-{mark}"


def capture_progress(status, cfg, now, events):
    if (
        status["paused"]
        or abs(status["at"] - now) >= 180
        or status["at"] < cfg["since"]
    ):
        return
    orders = status["elevator"]
    for key in order_marks(orders, cfg["baseline"]):
        events.setdefault(key, status["at"])
    if {r["item"] for r in orders} != set(TARGETS):
        return
    try:
        session = json.loads(local("8080/getSessionInfo"))
        if session["SessionName"] == cfg["session"] and not session["IsPaused"]:
            for key in observe(orders, json.loads(local("8080/getSchematics"))):
                events.setdefault(key, now)
    except (OSError, ValueError, KeyError):
        print("Research endpoint unavailable. Retrying next capture.")


def run():
    cfg = json.loads((STATE / "capture.json").read_bytes())
    out = STATE / "pending"
    out.mkdir(mode=0o700, exist_ok=True)
    now = time.time()
    ledger = out / "events.json"
    events = json.loads(ledger.read_bytes()) if ledger.exists() else {}
    board = json.loads(local("8652/api/board"))
    if abs(board["time"] - now) > 180:
        raise ValueError("Stale queue")
    for row in board["jobs"]:
        if (
            row["state"] == "done"
            and row.get("completed")
            and re.fullmatch("[a-z0-9-]{1,64}", row["id"])
        ):
            at = row["completed"]
            if at >= cfg["since"]:
                events.setdefault(f"job-{row['id']}-{int(at)}", at)
    for key in approved_reports():
        receipt = (
            Path(__file__).resolve().parents[2]
            / "bridge/.report-state"
            / (key + ".json")
        )
        if receipt.is_file() and receipt.stat().st_mtime >= cfg["since"]:
            events.setdefault("report-" + key, receipt.stat().st_mtime)
    # Capture the first save after each verified quarter of each remaining order.
    if board["jobs"]:
        import subprocess

        root = Path(__file__).resolve().parents[2]
        status = json.loads(
            subprocess.check_output(
                [root / "scripts/factory-flow", "--json"], timeout=15
            )
        )
        capture_progress(status, cfg, now, events)
    write(ledger, json.dumps(events).encode())
    times = []
    for path in Path(cfg["folder"]).iterdir():
        if (
            path.is_file()
            and not path.is_symlink()
            and re.fullmatch(
                re.escape(cfg["session"]) + r"_autosave_\d+\.sav", path.name
            )
        ):
            times.append((path.stat().st_mtime, path))
    for event, (stamp, src) in choose(events, times, now):
        ref = out / (event + ".json")
        if ref.exists():
            continue
        data = src.read_bytes()
        if not 500_000 < len(data) < 64_000_000 or src.stat().st_mtime != stamp:
            continue
        sha = digest(data)
        if not (out / (sha + ".sav")).exists():
            write(out / (sha + ".sav"), data)
        write(
            ref, json.dumps({"at": events[event], "saved": stamp, "sha": sha}).encode()
        )
        print("Private checkpoint awaiting review", event)


if __name__ == "__main__":
    os.umask(0o077)
    with (STATE / "capture.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run()
