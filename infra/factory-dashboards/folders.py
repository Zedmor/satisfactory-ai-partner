"""Group the stack's file-provisioned dashboards without moving their editable sources."""
import argparse
import base64
import fcntl
import json
import os
from urllib.parse import quote
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen


HERE = Path(__file__).resolve().parent
STACK = HERE.parents[1] / "references/satisfactory-monitoring"
ROOT = STACK / "grafana/dashboards"
CONFIG = ROOT.parent / "dashboards.yml"
VIEWS = ROOT / ".factory-folders"
PREFIX = "/etc/grafana/dashboards/.factory-folders/"
MARKER = "# Managed by infra/factory-dashboards/folders.py\n"
ORIGINAL = """apiVersion: 1

providers:
  - name: 'local'
    type: file
    allowUiUpdates: true
    options:
      path: /etc/grafana/dashboards
      foldersFromFilesStructure: true
"""

# The UID on each line belongs to the dashboard, independent of its filename.
GROUPS = {
    "sf-overview": ("Overview & alerts", ["partner-overview", "partner-chain", "partner-alerts"]),
    "sf-production": ("Production & planning", [
        "partner-sites", "partner-production", "pUvf_pt4k", "gTe4sot4z", "partner-batch", "blueprint-designer"]),
    "sf-planning": ("Planning", ["partner-expansion", "partner-expansion-project"]),
    "sf-power": ("Power & diagnostics", ["partner-power", "OFv4PopVz", "partner-machines", "ae2ra224hhjwgf"]),
    "sf-materials": ("Materials & storage", ["partner-hamburg", "partner-warehouses", "partner-materials", "partner-stock", "rMkN1op4z", "partner-locator"]),
    "sf-transport": ("Transport & logistics", ["partner-logistics", "5TN0r0p4k", "XteIs3cVk", "HsE6e0tVz"]),
    "sf-world": ("World & exploration", ["bealrl6frj6rke", "1USga2tVk"]),
}
DESTINATIONS = {uid: key for key, (_, uids) in GROUPS.items() for uid in uids}


def sources():
    found = {}
    for path in ROOT.rglob("*.json"):
        if any(part.startswith(".") for part in path.relative_to(ROOT).parts):
            continue
        uid = json.loads(path.read_text())["uid"]
        if not isinstance(uid, str) or not uid or uid in found:
            raise ValueError(f"Invalid or duplicate dashboard UID {uid!r} at {path}")
        found[uid] = path
    return found


def link_sources(found):
    # Link filenames, so the existing installers' atomic file replacements stay visible.
    directories = [VIEWS / key for key in (*GROUPS, "other")]
    desired = set()
    for uid, path in found.items():
        folder = VIEWS / DESTINATIONS.get(uid, "other")
        link = folder / (quote(uid, safe="") + ".json")
        desired.add(link)
        target = os.path.relpath(path, folder)
        if not link.is_symlink():
            link.symlink_to(target)
        elif link.resolve() != path:
            raise ValueError(f"Unexpected provisioning link {link}")
    # Reclassification or removal only retires our symlink; the canonical source stays with its installer.
    for folder in directories:
        for link in folder.glob("*.json"):
            if link.is_symlink() and link not in desired:
                link.unlink()


def api(path, method="GET", data=None):
    settings = dict(line.split("=", 1) for line in (STACK / ".env").read_text().splitlines() if "=" in line)
    auth = base64.b64encode(("admin:" + settings["GF_SECURITY_ADMIN_PASSWORD"]).encode()).decode()
    req = Request("http://localhost:3030/api/" + path, method=method,
                  headers={"Authorization": "Basic " + auth, "Content-Type": "application/json"},
                  data=json.dumps(data).encode() if data is not None else None)
    with urlopen(req, timeout=45) as response:
        return json.load(response)


def ensure_folder(uid, title, parent):
    try:
        folder = api("folders/" + uid)
    except HTTPError as error:
        if error.code != 404:
            raise
        folder = api("folders", "POST", {"uid": uid, "title": title, "parentUid": parent})
    if folder["title"] != title or (folder.get("parentUid") or "") != parent:
        raise ValueError(f"Folder {uid} has an unexpected name or parent")
    return folder


def provider(name, directory, folder=None, title=None):
    result = {"name": name, "type": "file", "allowUiUpdates": True, "disableDeletion": True,
              "updateIntervalSeconds": 15, "options": {"path": PREFIX + directory}}
    if folder:
        result.update(folder=title or GROUPS[folder][0], folderUid=folder)
    return result


def configuration(providers):
    # JSON is valid YAML. Use the stable folder UID rather than resolving a title at root.
    return MARKER + json.dumps({"apiVersion": 1, "providers": providers}, indent=2) + "\n"


def activate(config):
    # dashboards.yml is a single-file bind mount. Keep its inode so a hot reload sees the write.
    with CONFIG.open("r+") as out:
        out.write(config)
        out.truncate()
        out.flush()
        os.fsync(out.fileno())
    api("admin/provisioning/dashboards/reload", "POST")


def organize(links_only):
    previous = CONFIG.read_text()
    if links_only and not previous.startswith(MARKER):
        return
    grouped = [provider("local" if key == "sf-overview" else key, key, key) for key in GROUPS]
    holding = configuration([provider("local", "holding")])
    legacy = previous.strip() == ORIGINAL.strip() or previous == holding
    if not legacy and not previous.startswith(MARKER):
        raise ValueError("Unrecognized dashboard providers. Review dashboards.yml before migration.")
    found = sources()
    parents = [f for f in api("folders?limit=1000") if f["title"] == "Factory operations"]
    root = parents[0]["uid"] if parents else ensure_folder("sf-factory", "Factory operations", "")["uid"]
    fallback = provider("sf-other", "other", root, "Factory operations")
    providers = [*grouped, fallback]
    existing = [] if legacy else json.loads(previous[len(MARKER):])["providers"]
    # A managed subset can be upgraded by adding readers. Changing or removing a reader
    # needs a separate migration because Grafana cleans up objects owned by missing readers.
    if any(reader not in providers for reader in existing):
        raise ValueError("Unexpected managed provider settings. Review dashboards.yml before migration.")
    for key in (*GROUPS, "other"):
        (VIEWS / key).mkdir(parents=True, exist_ok=True)
    link_sources(found)
    needed = {DESTINATIONS[uid] for uid in found if uid in DESTINATIONS}
    required_readers = [fallback, *(reader for reader in grouped if reader["folderUid"] in needed)]
    if links_only and all(reader in existing for reader in required_readers):
        return
    for key, (title, _) in GROUPS.items():
        ensure_folder(key, title, root)
    final = configuration(providers)
    if legacy:
        # Compare the source with the live document before transferring ownership to the new readers.
        # A manual edit or a pending installer write needs reconciliation before it can be reprovisioned.
        live = {d["uid"] for d in api("search?type=dash-db&limit=5000")}
        for uid in live:
            board = api("dashboards/uid/" + quote(uid, safe=""))
            if uid not in found:
                if board["meta"].get("provisionedExternalId"):
                    raise ValueError(f"Unmapped provisioned dashboard {uid}")
                continue
            disk = json.loads(found[uid].read_text())
            current = board["dashboard"]
            if any(disk.get(k) != current.get(k) for k in (disk.keys() | current.keys()) - {"id", "version"}):
                raise ValueError(f"Live and file definitions differ for {uid}; reconcile them before migration")
        # Release the old manager without deleting its dashboard objects, history or permissions.
        (VIEWS / "holding").mkdir(exist_ok=True)
        activate(holding)
    activate(final)
    for uid in found:
        board = api("dashboards/uid/" + quote(uid, safe=""))
        if board["meta"]["folderUid"] != DESTINATIONS.get(uid, root):
            raise RuntimeError(f"Unexpected folder for {uid}")
        print(board["meta"]["folderTitle"], "—", board["dashboard"]["title"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--links-only", action="store_true", help="register new files on an already organized stack")
    args = parser.parse_args()
    fd = os.open(ROOT, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        organize(args.links_only)
    finally:
        os.close(fd)
