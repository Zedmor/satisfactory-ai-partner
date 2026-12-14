"""Build a closed, static publication from approved factory data. No direct directory uploads."""

import concurrent.futures
import hashlib
import io
import json
import math
import re
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image

from cloud import STATE
from milestones import TARGETS, recorded
from news import attach_covers, illustrate, rss
from scene import scene

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BANNED = re.compile(
    r"(?:https?://|localhost|[a-z]:[\\/]|/home/|/mnt/|/Users/|\.sav\b|@|(?:\d{1,3}\.){3}\d{1,3}\b|(?<![\d.])\d{17,20}\b|discord\.gg|AKIA[A-Z0-9]{16}|-----BEGIN )",
    re.IGNORECASE,
)


def read(name):
    return json.loads((HERE / name).read_text())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(obj):
    text = json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    if BANNED.search(text):
        raise ValueError("Private data pattern detected, publication stopped")
    return text.replace("<", r"\u003c").encode()


def local(url):
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args):
            raise ValueError("Local inputs cannot redirect")

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect)
    with opener.open("http://127.0.0.1:" + url, timeout=15) as response:
        return response.read(32 * 1024 * 1024)


def warehouse():
    """Read the same two tables as Grafana, discarding labels and hidden fields."""
    panels = json.loads(
        (ROOT / "infra/factory-dashboards/partner-warehouses.json").read_text()
    )["panels"]
    tables = {}
    for name, title, columns in [
        ("stores", "All storage", "Location Bins Empty Full Used Missing"),
        ("bays", "Central stock", "Material Bay State Target Overflow Outside Blocked"),
    ]:
        query = next(p for p in panels if p["title"].startswith(title))["targets"][0]
        query["rawSql"] = (
            query["rawSql"]
            .replace("${session:sqlstring}", "'test'")
            .replace("${product:sqlstring}", "''")
        )
        payload = json.dumps(
            {"queries": [query], "from": "now-30m", "to": "now"}
        ).encode()
        request = urllib.request.Request(
            "http://127.0.0.1:3030/api/ds/query",
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            frame = json.load(response)["results"]["A"]["frames"][0]
        names = [f["name"] for f in frame["schema"]["fields"]]
        keep = columns.split() + (["In bay"] if name == "bays" else [])
        tables[name] = [
            {k: row[names.index(k)] for k in keep}
            for row in zip(*frame["data"]["values"], strict=True)
        ]
    return tables


ORDERS = (
    "Assembly Director System",
    "Magnetic Field Generator",
    "Thermal Propulsion Rocket",
    "Nuclear Pasta",
)


def delivery_points(at, orders, rows):
    """Keep only comparable readings, newest campaign segment, oldest first."""
    goals = {r["item"]: r["goal"] for r in orders}
    names = tuple(TARGETS) if set(goals) == set(TARGETS) else ORDERS
    if set(goals) != set(names) or len(orders) != len(names):
        return []
    points = []
    for t, records in [(at, orders), *rows]:
        if not at - 21690 <= t <= at or (points and t >= points[-1][0]):
            continue
        if not isinstance(records, list) or len(records) != len(names):
            break
        if any(not isinstance(r, dict) for r in records):
            break
        if {r.get("item"): r.get("goal") for r in records} != goals:
            break
        totals = {r["item"]: r.get("delivered") for r in records}
        paid = [totals[k] for k in names]
        if any(
            type(v) is not int or not 0 <= v <= goals[k]
            for k, v in zip(names, paid, strict=True)
        ):
            break
        # A drop in any counter indicates a load or reset. Never span that boundary.
        if points and any(v > n for v, n in zip(paid, points[-1][1], strict=True)):
            break
        points.append([t, paid])
    return points[::-1]


def delivery_history(at, orders):
    """One indexed lookup per five-minute mark relative to the current reading."""
    query = read("../../infra/factory-dashboards/partner-chain.json")["panels"][0][
        "targets"
    ][0]
    query["rawSql"] = f"""
        SELECT extract(epoch FROM sampled_at)::float8 AS stamp,
               (report->'elevator')::text AS ledger
        FROM generate_series(1,72) n
        CROSS JOIN LATERAL (
            SELECT sampled_at, report FROM public.partner_operations
            WHERE session_name='test'
              AND sampled_at <= to_timestamp({float(at)} - 300*n)
              AND sampled_at > to_timestamp({float(at)} - 300*n - 90)
              AND report ? 'elevator'
            ORDER BY sampled_at DESC LIMIT 1
        ) reading
        ORDER BY n
    """
    req = urllib.request.Request(
        "http://127.0.0.1:3030/api/ds/query",
        data=json.dumps({"queries": [query], "from": "now-6h", "to": "now"}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=10) as response:
        frames = json.load(response)["results"]["A"]["frames"]
    times, ledgers = frames[0]["data"]["values"] if frames else ([], [])
    rows = [(t, json.loads(r)) for t, r in zip(times, ledgers, strict=True) if r]
    return delivery_points(at, orders, rows)


def campaign(at, orders, saves):
    """Only a reviewed pair can replace the Phase 4 counters after launch."""
    targets = [500, 500, 250, 100]
    launches = [s for s in saves if "phase4PaidAt" in s]
    if launches:
        if len(launches) != 1:
            raise ValueError("Ambiguous Phase 4 evidence")
        after = launches[0]
        before = [s for s in saves if s["at"] == after["phase4PaidAt"]]
        if (
            len(before) != 1
            or before[0]["at"] >= after["at"]
            or before[0]["play"] >= after["play"]
            or before[0]["sha"] == after["sha"]
            or any(s["paid"] != targets for s in [before[0], after])
        ):
            raise ValueError("Check both reviewed Phase 4 saves")
        paid = before[0]
        if (
            at < after["at"]
            or len(orders) != 4
            or {r.get("item"): r.get("goal") for r in orders}
            != {k: v[0] for k, v in TARGETS.items()}
            or not delivery_points(at, orders, [])
            or any(r["remaining"] != r["goal"] - r["delivered"] for r in orders)
        ):
            raise ValueError("Check the Phase 5 ledger")
        # Keep the old paid vector exclusively on the two Phase 4 checkpoints.
        # Nuclear Pasta changes both position and target after launch.
        by_item = {r["item"]: r for r in orders}
        current = [
            {k: by_item[name][k] for k in ("item", "delivered", "goal", "remaining")}
            for name in TARGETS
        ]
        readings = delivery_history(at, current)
        return {
            "phase": 5,
            "elevator": current,
            "deliveries": [r for r in readings if r[0] >= after["at"]],
            "launch": {
                "before": paid["id"],
                "after": after["id"],
                "at": after["at"],
                "paidAt": paid["at"],
            },
        }
    if (
        len(orders) != len(ORDERS)
        or {r["item"]: r["goal"] for r in orders}
        != dict(zip(ORDERS, targets, strict=True))
        or not delivery_points(at, orders, [])
        or any(r["remaining"] != r["goal"] - r["delivered"] for r in orders)
    ):
        raise ValueError("Check the Phase 4 ledger or review the launch saves")
    return {"elevator": orders, "deliveries": delivery_history(at, orders)}


def active_campaign(raw, saves, jobs):
    # After the final launch the live order may disappear. Only a verified
    # closeout and a reviewed fully paid Phase 5 save can stand in for it.
    if not raw.get("elevator") and any(
        j["id"] == "p5-elevator" and j["state"] == "done" for j in jobs
    ):
        goals = [v[0] for v in TARGETS.values()]
        paid = max(
            (s for s in saves if s.get("phase") == 5 and s["paid"] == goals),
            key=lambda s: s["at"],
            default=None,
        )
        if not paid:
            raise ValueError("Review the fully paid Phase 5 save")
        final = [
            {"item": item, "delivered": total, "goal": total, "remaining": 0}
            for item, (total, _) in TARGETS.items()
        ]
        return campaign(paid["at"], final, saves)
    return campaign(raw["at"], raw["elevator"], saves)


def telemetry(saves, jobs):
    raw = json.loads(
        subprocess.check_output([ROOT / "scripts/factory-flow", "--json"], timeout=20)
    )
    fields = [
        "site",
        "item",
        "stage",
        "unit",
        "units",
        "active",
        "actual",
        "mean",
        "capacity",
        "storage",
        "inputs",
        "blocked",
        "trend",
    ]
    lines = [{k: l[k] for k in fields} for l in raw["lines"]]
    power = {}
    for metric in ("power_capacity", "power_consumed"):
        params = {
            "query": "sum(" + metric + '{session_name="test"})',
            "start": int(raw["at"]) - 3600,
            "end": int(raw["at"]),
            "step": 60,
        }
        rows = json.loads(
            local("19090/api/v1/query_range?" + urllib.parse.urlencode(params))
        )["data"]["result"]
        points = [
            (int(t), round(float(n), 1))
            for t, n in rows[0]["values"]
            if math.isfinite(float(n))
        ]
        if raw["at"] - points[-1][0] > 100:
            raise ValueError("No current power reading")
        power[metric] = points
    return {
        "at": raw["at"],
        "paused": raw["paused"],
        "lines": lines,
        "power": power,
        **active_campaign(raw, saves, jobs),
    }


def queue(board, catalog):
    jobs = []
    for entry in board["jobs"]:
        key = entry["id"]
        if key not in catalog:
            # User-defined job titles, notes and IDs need separate review.
            continue
        title, area = catalog[key]
        if entry["state"] not in (
            "waiting",
            "running",
            "done",
            "failed",
            "cancelled",
            "blocked",
            "ready",
            "paused",
            "queued",
            "review",
            "active",
            "pending",
        ):
            raise ValueError("Unknown work order state")
        jobs.append(
            {
                "id": key,
                "title": title,
                "area": area,
                "at": int(entry.get("completed") or entry["changed"]),
                "rank": int(entry["rank"]),
                "state": entry["state"],
                "deps": [v for v in entry["deps"] if v in catalog],
            }
        )
    if not jobs:
        raise ValueError("No recognized work orders")
    return jobs


def approved_reports():
    catalog = read("reports.json")
    jobs = read("jobs.json")
    for receipt in (ROOT / "bridge/.report-state").glob("*.json"):
        if not re.fullmatch("[a-z0-9-]{3,54}", receipt.stem):
            continue
        try:
            opt = json.loads(receipt.read_text()).get("showcase")
        except (AttributeError, ValueError, OSError):
            continue
        if (
            isinstance(opt, list)
            and len(opt) == 2
            and opt[0] in jobs
            and re.fullmatch("[a-f0-9]{64}", str(opt[1]))
        ):
            catalog[receipt.stem] = opt
    return catalog


def reports(catalog):
    cache = STATE / "reports.json"
    cards = json.loads(cache.read_text()) if cache.exists() else {}
    # Fetch only site-report messages with an explicit local receipt. No channel history read.
    pending = [
        k for k, (_, sha) in catalog.items() if cards.get(k, {}).get("digest") != sha
    ]
    if pending:
        result = subprocess.check_output(
            ["node", "--env-file=bridge/.env", HERE / "reports.mjs", *pending],
            cwd=ROOT,
            timeout=120,
        )
        for card in map(json.loads, result.splitlines()):
            if card["digest"] != catalog[card["key"]][1]:
                raise ValueError("Discord post changed since review")
            cards[card["key"]] = card
        cache.write_bytes(encode(cards))
    rows = []
    for key, (job, expected) in catalog.items():
        card = cards[key]
        pair = [card["title"], card["text"]]
        if digest(encode(pair)) != expected:
            raise ValueError("Unapproved Discord report")
        rows.append(
            {
                "job": job,
                "at": card["at"],
                "title": pair[0],
                "text": pair[1].split("\n\nDiscord control")[0],
            }
        )
    return rows


def photo(pair):
    uri, sha = pair
    if not re.fullmatch("[a-f0-9]{64}", sha) or not re.fullmatch(
        "/(?:field|archive)/[a-z0-9-]+/[A-Za-z0-9._-]+\\.png", uri
    ):
        raise ValueError("Unexpected image path")
    folder = STATE / "images"
    folder.mkdir(exist_ok=True)
    output = folder / (sha + ".webp")
    if not output.exists():
        raw = (
            (STATE / "reviewed" / (sha + ".png")).read_bytes()
            if uri.startswith("/archive/")
            else local("8652" + uri)
        )
        if digest(raw) != sha:
            raise ValueError(f"Review updated image before approval {uri}")
        with Image.open(io.BytesIO(raw), formats=["PNG"]) as img:
            img.thumbnail((2560, 1440))
            clean = img.convert("RGB")
            clean.info.clear()
            encoded = io.BytesIO()
            clean.save(encoded, format="WEBP", quality=93, method=4)
            cache = encoded.getvalue()
            output.write_bytes(cache)
            output.with_suffix(".sha256").write_text(digest(cache))
    blob = output.read_bytes()
    if output.with_suffix(".sha256").read_text() != digest(blob):
        raise ValueError("Corrupt image cache")
    return uri, "images/" + digest(blob)[:24] + ".webp", blob


def preview(pair):
    """Keep large originals for the lightbox and cache a small, content-keyed card."""
    path, blob = pair
    cache = STATE / "images" / ("card-v1-" + digest(blob) + ".webp")
    if not cache.exists():
        with Image.open(io.BytesIO(blob), formats=["WEBP"]) as img:
            img.thumbnail((800, 500))
            img.save(cache, format="WEBP", quality=82, method=4)
            cache.with_suffix(".sha256").write_text(digest(cache.read_bytes()))
    small = cache.read_bytes()
    if cache.with_suffix(".sha256").read_text() != digest(small):
        raise ValueError("Corrupt preview")
    return path, "images/" + digest(small)[:24] + ".webp", small


def releases(files, catalog, images, folder):
    """Only exact reviewed artifacts may leave the machine. Paths come from IDs."""
    seen = set()
    items = []
    for entry in catalog:
        key, sha = entry["id"], entry["sha"]
        if (
            not re.fullmatch("[a-z][a-z0-9-]{1,42}", key)
            or key in seen
            or not re.fullmatch("[a-f0-9]{64}", sha)
        ):
            raise ValueError("Invalid save catalog")
        output = entry.get("output")
        if (
            not isinstance(output, list)
            or len(output) != 4
            or not all(
                isinstance(pair, list)
                and len(pair) == 2
                and isinstance(pair[0], str)
                and pair[0].strip()
                and type(pair[1]) is int
                and pair[1] > 0
                for pair in output
            )
            or len({pair[0] for pair in output}) != 4
            or not isinstance(entry.get("photo"), str)
            or not entry["photo"].strip()
        ):
            raise ValueError("Check hourly output and photo caption for " + key)
        seen.add(key)
        src = folder / (key + ".sav")
        if src.is_symlink() or not 500_000 < src.stat().st_size < 64_000_000:
            raise ValueError("Invalid checkpoint")
        data = src.read_bytes()
        if digest(data) != sha:
            raise ValueError("Unreviewed checkpoint")
        files[f"saves/{key}-{sha[:12]}.sav"] = data
        items.append(dict(entry, size=len(data), cover=images["history"][key]))
    return sorted(items, key=lambda s: -s["at"])


def page_assets(files):
    """Give each browser dependency a stable URL for the exact reviewed bytes."""
    html = (HERE / "web/index.html").read_bytes()
    for name in (
        "app.js",
        "style.css",
        "feature.js",
        "feature.css",
        "operations.js",
        "operations.css",
        "timeline.js",
        "timeline.css",
    ):
        body = (HERE / "web" / name).read_bytes()
        key = "ui-" + digest(body)[:24] + "-" + name
        token = f'"{name}"'.encode()
        if html.count(token) != 1:
            raise ValueError("Missing or duplicate asset reference " + name)
        files[key] = body
        html = html.replace(token, f'"{key}"'.encode())
    return html


def build(domain="example.org", *, feed_identity=None):
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    board = json.loads(local("8652/api/board"))
    jobs = queue(board, read("jobs.json"))
    catalog = approved_reports()
    stories = reports(catalog)
    files = {}
    images = {}
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for uri, path, data in pool.map(
            photo,
            ((uri, approval["sha256"]) for uri, approval in read("media.json").items()),
        ):
            files[path] = data
            images.setdefault(uri.split("/")[2], {})[Path(uri).stem] = path
        cards = {}
        large = [(path, blob) for path, blob in files.items() if len(blob) > 85000]
        for path, card, blob in pool.map(preview, large):
            if len(blob) < len(files[path]):
                files[card] = blob
                cards[path] = card
    plans, saved = scene(files, images, read("plans.json"), encode)
    saves = releases(files, read("saves.json"), images, STATE / "checkpoints")
    report = telemetry(saves, jobs)
    if abs(board["time"] - time.time()) > 180:
        raise ValueError("Stale job board")
    sites = read("sites.json")
    for area in sites["labels"]:
        bank, name = sites["cad"][area].split("/")
        if name not in images[bank]:
            raise ValueError("Missing project drawing for " + area)
    attach_covers(jobs, images, sites)
    panels = read("illustrations.json")
    for key, story in zip(catalog, stories, strict=True):
        illustrate(story, panels.get(key, []), images, sites)
    by_report = dict(zip(catalog, stories, strict=True))
    for save in saves:
        gallery = save.pop("gallery", None)
        if gallery:
            story = by_report.get(gallery)
            if story and story["job"] == save["job"]:
                story["checkpoint"] = save["id"]
            illustrate(save, panels[gallery], images, sites)
        # A plan extracted from this exact save follows the in-game photo.
        drawing = images["cad"][save["id"]]
        save["panels"] = [
            {"area": save["area"], "src": save["cover"], "caption": save["photo"]},
            {
                "area": save["area"],
                "src": drawing,
                "cad": True,
                "caption": "CAD · Plan and elevation from this save",
            },
            *(
                p
                for p in save.get("panels", [])
                if p["src"] not in (save["cover"], drawing)
            ),
        ]
    model = dict(
        sites=sites,
        saves=saves,
        **report,
        **warehouse(),
        jobs=jobs,
        reports=stories,
        media=images,
        cards=cards,
        plans=plans,
        saved=saved,
    )
    milestones = recorded(STATE) if report.get("phase") == 5 else []
    by_id = {j["id"]: j for j in jobs}
    for entry in milestones:
        if not report["launch"]["at"] <= entry["at"] <= time.time() + 30:
            raise ValueError("Check milestone time")
        job = by_id[entry["job"]]
        area = job["area"]
        bank, key = sites["cad"][area].split("/")
        entry["panels"] = [
            {"src": job["cover"], "caption": sites["labels"][area], "area": area},
            {
                "src": images[bank][key],
                "caption": "CAD · Reference layout",
                "area": area,
            },
        ]
    model["milestones"] = milestones
    html = page_assets(files)
    if html.count(b"__FACTORY__") != 1:
        raise ValueError("Missing snapshot")
    files["feed.xml"] = rss(model, domain, identity=feed_identity)
    if domain != "example.org":
        url = f"https://{domain}/"
        tags = (
            f'<link rel="canonical" href="{url}">\n'
            f'<meta property="og:url" content="{url}">\n'
            '<meta property="og:title" content="The AI Foreman · Satisfactory Factory Dispatch">\n'
            '<meta property="og:description" content="How an AI took over a Satisfactory factory. Follow the build from the first save to the Space Elevator, inspect the evidence and run the tools.">\n'
        )
        hero = images["history"]["after"]
        if hero:
            tags += f'<meta property="og:image" content="{url}{hero}">\n'
        html = html.replace(b"</head>", tags.encode() + b"</head>")
    files["index.html"] = html.replace(b"__FACTORY__", encode(model))
    if (
        len(files) > 700
        or sum(len(v) for k, v in files.items() if not k.startswith("saves/"))
        > 100 * 1024**2
        or sum(map(len, files.values())) > 400 * 1024**2
    ):
        raise ValueError("Unexpected site size")
    return files


if __name__ == "__main__":
    files = build()
    for key, data in files.items():
        path = STATE / "preview" / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    print(len(files), "objects", sum(map(len, files.values())) // 1024, "KiB")
