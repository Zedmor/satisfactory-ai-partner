"""Install Grafana-native sidebar links derived from the live dashboard catalog."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.request import urlopen

import yaml

STACK = Path(__file__).resolve().parents[3] / "references/satisfactory-monitoring"
OUTPUT = STACK / "grafana/factory-sidebar"
FRAGMENT = OUTPUT / "compose.json"
OVERRIDE = STACK / "docker-compose.override.yml"
INI = STACK / "grafana/grafana.ini"
ALLOW = "GF_PLUGINS_ALLOW_LOADING_UNSIGNED_PLUGINS"
EXPANSION = ["partner-expansion", "partner-expansion-project"]
PREFIX = "satisfactory-nav"
BEGIN = "# BEGIN factory sidebar"
END = "# END factory sidebar"
MODULE = """define(["@grafana/data"], function (data) {
  return { plugin: new data.AppPlugin() };
});
"""
# Native tree nodes use the app logo as their folder icon.
ICON = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path
 fill="none" stroke="#91a2bc" stroke-width="2" stroke-linejoin="round"
 d="M3 5h6l2 3h10v11H3z"/></svg>
"""


def catalog(base):
    rows = []
    for page in range(1, 101):
        with urlopen(f"{base}/api/search?limit=1000&page={page}", timeout=10) as res:
            batch = json.load(res)
        rows.extend(batch)
        if len(batch) < 1000:
            break
    folders = {r["uid"]: r for r in rows if r["type"] == "dash-folder"}
    factory = next(r["uid"] for r in folders.values() if r["title"] == "Factory operations" and not r.get("folderUid"))
    groups = {}
    for folder in folders.values():
        parent = folder
        while parent and parent["uid"] != factory:
            parent = folders.get(parent.get("folderUid"))
        if not parent:
            continue
        boards = [r for r in rows if r["type"] == "dash-db" and r.get("folderUid") == folder["uid"]]
        if boards:
            groups[folder["uid"]] = (folder, sorted(boards, key=lambda b: (
                EXPANSION.index(b["uid"]) if b["uid"] in EXPANSION else len(EXPANSION), b["title"].casefold())))
    return groups


def plugin_id(uid):
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", uid):
        raise ValueError(f"Unexpected folder UID {uid}")
    return PREFIX + re.sub(r"[^a-z0-9]", "", uid.lower()) + "-app"


def generate(groups, dest):
    if not groups:
        raise ValueError("No factory dashboards found")
    dest.mkdir(parents=True, exist_ok=True)
    settings = {}
    for uid, (folder, boards) in sorted(groups.items(), key=lambda group: group[1][0]["title"].casefold()):
        pid = plugin_id(uid)
        if pid in settings:
            raise ValueError(f"Two folder UIDs map to {pid}")
        settings[pid] = -3950 if uid == "sf-planning" else -3650 + len(settings)
        links = []
        for row in [folder, *boards]:
            if not row["url"].startswith(("/dashboards/f/" if row is folder else "/d/") + row["uid"] + "/"):
                raise ValueError(f"Unexpected Grafana URL for {row['uid']}")
            links.append(dict(type="page", role="Viewer", name=row["title"], path=row["url"],
                              addToNav=True, defaultNav=row is folder))
        info = dict(description="Direct links to factory dashboards.", author={"name": "Satisfactory AI Partner"},
                    logos={"small": "folder.svg", "large": "folder.svg"}, version="1.0.0", updated="2026-12-08")
        meta = dict(type="app", id=pid, name=folder["title"], autoEnabled=True, info=info,
                    dependencies={"grafanaDependency": ">=13.0.0", "plugins": []}, includes=links)
        plugin = dest / pid
        plugin.mkdir(exist_ok=True)
        (plugin / "plugin.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
        (plugin / "module.js").write_text(MODULE)
        (plugin / "folder.svg").write_text(ICON)
    return settings


def nav_block(settings):
    return "\n".join([BEGIN, *(f"{pid} = root {weight}" for pid, weight in settings.items()), END])


def update_ini(original, block):
    cleaned = re.sub(r"(?ms)^" + BEGIN + r"\n.*?^" + END + r"\n", "", original)
    header = "[navigation.app_sections]"
    if header not in cleaned.splitlines():
        return cleaned.rstrip() + "\n\n" + header + "\n" + block + "\n"
    return cleaned.replace(header + "\n", header + "\n" + block + "\n", 1)


def compose(*args):
    return subprocess.check_output(["docker", "compose", *args], cwd=STACK, text=True)


def effective():
    return json.loads(compose("config", "--format", "json"))["services"]["grafana"]


def child(mapping, key):
    return next((v for k, v in mapping.value if k.value == key), None)


def install(settings):
    original = OVERRIDE.read_text()
    grafana = child(child(yaml.compose(original), "services"), "grafana")
    inherited = child(grafana, "extends")
    service, file = child(inherited, "service"), child(inherited, "file")
    relative = os.path.relpath(FRAGMENT, STACK)
    if file.value == relative and service.value == "factory-sidebar":
        base = json.loads(FRAGMENT.read_text())["services"]["factory-sidebar"]["extends"]
        updated = original
    else:
        base = {"file": os.path.relpath(STACK / file.value, OUTPUT), "service": service.value}
        updated = original
        for node, value in sorted([(file, relative), (service, "factory-sidebar")],
                                  key=lambda pair: pair[0].start_mark.index, reverse=True):
            updated = updated[:node.start_mark.index] + value + updated[node.end_mark.index:]
    before = effective()
    previous = before["environment"].get(ALLOW, "").split(",")
    allowed = [p for p in previous if p and not p.startswith(PREFIX)] + list(settings)
    panel = "satisfactory-supplychain-panel"
    if panel not in allowed:
        allowed.append(panel)
    app = {"extends": base, "environment": {ALLOW: ",".join(allowed)}, "volumes": [
        f"./{pid}:/var/lib/grafana/plugins/{pid}:ro" for pid in settings]}
    source = Path(__file__).resolve().parent.parent / "supply-chain"
    if not (source / "module.js").is_file():
        raise FileNotFoundError(source)
    app["volumes"].append(f'{os.path.relpath(source, OUTPUT)}:/var/lib/grafana/plugins/{panel}:ro')
    previous_fragment = FRAGMENT.read_bytes() if FRAGMENT.exists() else None
    try:
        FRAGMENT.write_text(json.dumps({"services": {"factory-sidebar": app}}, indent=2) + "\n")
        OVERRIDE.write_text(updated)
        after = effective()
        expected = {str(OUTPUT / pid) for pid in settings}
        mounted = {v.get("source") for v in after["volumes"] if v.get("read_only") and
                   v["target"] == "/var/lib/grafana/plugins/" + Path(v.get("source", "")).name}
        if not expected.issubset(mounted) or after["environment"][ALLOW] != ",".join(allowed):
            raise ValueError("Sidebar mounts or plugin allowlist did not resolve")
        if not any(v.get("source") == str(source) and v["target"] == "/var/lib/grafana/plugins/" + panel
                   and v.get("read_only") for v in after["volumes"]):
            raise ValueError("Supply chain panel mount missing")
        def unrelated(service):
            copy = dict(service)
            copy["environment"] = {k: v for k, v in service["environment"].items() if k != ALLOW}
            copy["volumes"] = sorted((v for v in service["volumes"] if not v["target"].startswith(
                "/var/lib/grafana/plugins/" + PREFIX) and v["target"] != "/var/lib/grafana/plugins/" + panel), key=lambda v: v["target"])
            return copy
        if unrelated(before) != unrelated(after):
            raise ValueError("The Compose change would affect other Grafana settings")
    except Exception:
        OVERRIDE.write_text(original)
        if previous_fragment is not None:
            FRAGMENT.write_bytes(previous_fragment)
        else:
            FRAGMENT.unlink(missing_ok=True)
        raise
    INI.write_text(update_ini(INI.read_text(), nav_block(settings)))
    subprocess.run(["docker", "compose", "up", "-d", "--no-deps", "--pull", "never", "--force-recreate", "grafana"],
                   cwd=STACK, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--stage", type=Path, help="Generate plugins and standalone navigation INI for an isolated check")
    mode.add_argument("--install", action="store_true", help="Install and recreate just the Grafana service")
    parser.add_argument("--url", default="http://localhost:3030")
    args = parser.parse_args()
    groups = catalog(args.url.rstrip("/"))
    if args.install:
        planning = {r["uid"] for r in groups.get("sf-planning", ({}, []))[1]}
        if not set(EXPANSION).issubset(planning):
            parser.error("Waiting for both expansion dashboards in the live Planning folder (sf-planning)")
    settings = generate(groups, args.stage or OUTPUT)
    if args.stage:
        (args.stage / "navigation.ini").write_text("[navigation.app_sections]\n" + nav_block(settings) + "\n")
    else:
        install(settings)
    print(f"{len(settings)} native sidebar sections, {sum(len(boards) for _, boards in groups.values())} dashboard links")
