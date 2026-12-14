"""Install the alerting dashboard and hot-reload its scrape into the running stack."""
import fcntl
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import time

import yaml

HERE = Path(__file__).resolve().parent
STACK = HERE.parents[1] / "references/satisfactory-monitoring"
CONFIG = STACK / "prometheus/prometheus.yml"
JOB = "grafana-alerting"
TARGET = "http://grafana:3000/metrics"


def compose(*args):
    return subprocess.run(["docker", "compose", *args], cwd=STACK, check=True,
                          text=True, stdout=subprocess.PIPE).stdout


def prometheus(path):
    result = compose("exec", "-T", "prometheus", "wget", "-qO-",
                     "http://localhost:9090/api/v1/" + path)
    return json.loads(result)["data"]


def targets():
    return [t for t in prometheus("targets?state=active")["activeTargets"]
            if t["scrapePool"] == JOB]


def configure_scrape():
    original = CONFIG.read_bytes()
    # Insert one list item using the existing indentation. Preserve comments,
    # ordering, and all other jobs byte for byte.
    match = re.search(rb"^scrape_configs:[ \t]*(?:#[^\n]*)?\n(?:[ \t]*(?:#[^\n]*)?\n)*( *)-",
                      original, re.MULTILINE)
    if not match:
        raise ValueError("Expected a block list under scrape_configs")
    indent = match[1]
    job = b"".join(indent + line + b"\n" for line in [
        f"- job_name: {JOB}".encode(),
        b"  metrics_path: /metrics",
        b"  static_configs:",
        b"    - targets: ['grafana:3000']",
    ])
    start = match.start(1)
    updated = original if job in original[start:] else original[:start] + job + original[start:]
    # Keep the scrape jobs and rules intact while setting the on-disk history window.
    storage = re.search(rb"^storage:[^\n]*(?:\n(?:[ \t]+[^\n]*|(?=\n)))*", updated, re.MULTILINE)
    if storage:
        section = yaml.safe_load(storage[0])
        policy = section["storage"].setdefault("tsdb", {}).setdefault("retention", {})
        if policy.get("time") != "30d":
            policy["time"] = "30d"
            block = yaml.safe_dump(section, sort_keys=False).rstrip().encode()
            updated = updated[:storage.start()] + block + updated[storage.end():]
    else:
        updated += b"\nstorage:\n  tsdb:\n    retention:\n      time: 30d\n"
    changed = updated != original
    with tempfile.NamedTemporaryFile(dir=CONFIG.parent, delete=False) as file:
        stage = Path(file.name)
    try:
        if changed:
            stage.write_bytes(updated)
            stage.chmod(stat.S_IMODE(CONFIG.stat().st_mode))
        candidate = stage if changed else CONFIG
        print(compose("exec", "-T", "prometheus", "promtool", "check", "config",
                      "/etc/prometheus/" + candidate.name).strip(), flush=True)
        if changed:
            if CONFIG.read_bytes() != original:
                raise RuntimeError("Prometheus configuration changed during validation")
            stage.replace(CONFIG)
        active = targets()
        if changed or [t["scrapeUrl"] for t in active] != [TARGET]:
            compose("kill", "-s", "SIGHUP", "prometheus")
        for _ in range(60):
            active = targets()
            if (len(active) == 1 and active[0]["scrapeUrl"] == TARGET
                    and active[0]["health"] == "up"):
                print(f"{JOB}: {TARGET} up")
                return
            time.sleep(1)
        raise RuntimeError(f"Expected one healthy {JOB} target: {active}")
    finally:
        stage.unlink(missing_ok=True)


def main():
    dashboard = (HERE / "monitor.json").read_bytes()
    uid = json.loads(dashboard)["uid"]
    folder = STACK / "grafana/dashboards/Factory operations"
    destination = folder / (uid + ".json")
    directory = os.open(CONFIG.parent, os.O_RDONLY)
    try:
        fcntl.flock(directory, fcntl.LOCK_EX)
        configure_scrape()
        folder.mkdir(exist_ok=True)
        if not destination.exists() or destination.read_bytes() != dashboard:
            with tempfile.NamedTemporaryFile(dir=folder, delete=False) as file:
                stage = Path(file.name)
            try:
                stage.write_bytes(dashboard)
                stage.chmod(0o644)
                stage.replace(destination)
            finally:
                stage.unlink(missing_ok=True)
        subprocess.run([sys.executable, "-IB", HERE.parent / "factory-dashboards/folders.py",
                        "--links-only"], check=True)
        print(destination)
    finally:
        os.close(directory)


if __name__ == "__main__":
    main()
