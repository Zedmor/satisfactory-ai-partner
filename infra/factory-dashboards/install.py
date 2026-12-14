"""Provision the factory dashboards and select the overview as the organization home."""
import base64
import json
from pathlib import Path
from shutil import copyfile
import subprocess
import sys
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here))
from session import pin_session

repo = here.parents[1]
stack = repo / "references/satisfactory-monitoring"
settings = dict(line.split("=",1) for line in (stack / ".env").read_text().splitlines() if "=" in line)
host = settings.get("FRM_HOST") or "host.docker.internal"
if "fakeserver" in host.lower():
    raise ValueError("Set FRM_HOST to the live game before provisioning factory dashboards")
live_url = f"http://{host}:{int(settings.get('FRM_PORT') or 8080)}"
destination = stack / "grafana/dashboards/Factory operations"
dashboards = [json.loads(f.read_text()) for f in sorted(here.glob("*.json"))]
expected = {"partner-" + slug for slug in (
    "overview", "chain", "power", "materials", "production", "stock", "logistics", "batch",
    "machines", "locator", "expansion", "expansion-project", "hamburg", "warehouses", "sites",
)}
installed = {d["uid"] for d in dashboards}
if expected - installed:
    raise ValueError(f"Missing dashboard UIDs: {sorted(expected - installed)}")
schemas = [repo / "infra/designer/schema.sql", here / "mrp.sql", here / "item-locations.sql",
           here / "item-navigation.sql", repo / "infra/designer/expansion.sql",
           repo / "infra/stock-collector/schema.sql", here / "construction.sql",
           repo / "infra/stock-collector/history.sql"]
seed = here / "seed-expansions.py"
for required in [*schemas, seed]:
    if not required.is_file():
        raise FileNotFoundError(required)

for schema in schemas:
    with schema.open() as source:
        subprocess.run(["docker", "compose", "exec", "-T", "postgres", "psql", "-X",
                        "-v", "ON_ERROR_STOP=1", "-U", "postgres"], stdin=source, cwd=stack, check=True)
subprocess.run([sys.executable, "-IB", seed], cwd=repo, check=True)

# Set up the folder readers before updating their source files, including on a fresh stack.
subprocess.run([sys.executable, "-IB", here / "folders.py"], cwd=repo, check=True)
destination.mkdir(exist_ok=True)
copyfile(here / "pioneer-heading.svg", stack / "grafana/icons/pioneer-heading.svg")


def provision(dashboard, target, bundled=False):
    pin_session(dashboard)
    variables = dashboard.get("templating", {}).get("list", [])
    source = next((v for v in variables if v["name"] in ("server", "source")), None)
    if source:
        # A saved demo link must not override the configured FRM endpoint.
        source_name = source["name"]
        source.clear()
        source.update(name=source_name, type="constant", label="Live server", hide=2,
                      query=live_url, current={"text": live_url, "value": live_url},
                      options=[{"text": live_url, "value": live_url, "selected": True}], skipUrlSync=True)
    if source and bundled:
        for var in variables:
            if var["name"] in ("train", "vehicle", "drone"):
                var["current"] = {}
    if dashboard["uid"] == "gTe4sot4z":
        # Four of the bundled Global Production series and its item picker use unscoped selectors.
        for panel in dashboard["panels"]:
            for series in panel.get("targets", []):
                if "expr" in series:
                    series["expr"] = series["expr"].replace('{item_name="$item"}',
                        '{item_name="$item", url="$server", session_name="$session"}')
        item = next(v for v in variables if v["name"] == "item")
        query = 'label_values(item_production_capacity_per_min{url="$server",session_name="$session"},item_name)'
        item["definition"] = item["query"]["query"] = query
    if bundled:
        for panel in dashboard["panels"]:
            for series in panel.get("targets", []):
                sql = series.get("rawSql", "")
                if "$__timeFilter" in sql and "cache_with_history" in sql:
                    series["rawSql"] = sql.replace("cache_with_history", "partner_factory_history")
    rendered = json.dumps(dashboard, indent=2, ensure_ascii=False) + "\n"
    if target.exists() and target.read_text() == rendered:
        return
    stage = target.with_suffix(".tmp")
    stage.write_text(rendered)
    stage.chmod(0o644)
    stage.replace(target)

for dashboard in dashboards:
    provision(dashboard, destination / (dashboard["uid"] + ".json"))
for target in destination.parent.glob("*.json"):
    dashboard = json.loads(target.read_text())
    if any(v["name"] == "server" for v in dashboard.get("templating", {}).get("list", [])):
        provision(dashboard, target, bundled=True)

credential = base64.b64encode(("admin:" + settings["GF_SECURITY_ADMIN_PASSWORD"]).encode()).decode()
def api(path, data=None):
    request = Request("http://localhost:3030/api/"+path,
                      headers={"Authorization":"Basic "+credential,"Content-Type":"application/json"},
                      method="GET" if data is None else "PATCH",
                      data=None if data is None else json.dumps(data).encode())
    with urlopen(request, timeout=10) as response:
        return json.load(response)

subprocess.run([sys.executable, "-IB", here / "folders.py", "--links-only"], check=True)

for uid in sorted(installed):
    for attempt in range(25):
        try:
            board = api("dashboards/uid/"+uid)["dashboard"]
            break
        except HTTPError as error:
            if error.code != 404 or attempt == 24:
                raise
            time.sleep(1)
    print(board["title"], len(board["panels"]), "panels")
api("org/preferences", {"homeDashboardUID": "partner-overview"})
if api("org/preferences").get("homeDashboardUID") != "partner-overview":
    raise RuntimeError("Grafana organization homepage was not applied")
