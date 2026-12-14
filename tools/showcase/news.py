"""RSS edition of the public build feed, derived only from the reviewed snapshot."""

import re
from email.utils import formatdate
from html import escape
from xml.etree import ElementTree as ET


def illustrate(story, panels, images, sites):
    """Resolve curated captions against the same reviewed media as the map."""
    for area, stem, caption in panels:
        bank = "oil" if area == "o2b" else area
        path = images.get(bank, {}).get(stem)
        if not path or area not in sites["labels"] or not caption.strip():
            raise ValueError("Check reviewed illustration " + stem)
        story.setdefault("panels", []).append(
            {"area": area, "src": path, "caption": caption}
        )


def articles(model):
    jobs = {j["id"]: j for j in model["jobs"]}
    reports = [r for r in model["reports"] if r["job"] in jobs]
    stories = [(r, jobs[r["job"]], "Discord") for r in reports]
    for j in jobs.values():
        if j["state"] == "done" and (
            j["id"].startswith("p5-")
            or not any(
                r["job"] == j["id"] and abs(r["at"] - j["at"]) < 3600 for r in reports
            )
        ):
            stories.append((j, j, "Completed"))
    stories.extend(
        (m, jobs[m["job"]], "Milestone") for m in model.get("milestones", [])
    )
    stories.extend((s, s, "Saves") for s in model.get("saves", []))
    return sorted(stories, key=lambda row: -row[0]["at"])


def rss(model, domain, *, identity=None):
    # Preserve original subscription identifiers across hostname changes.
    if identity is None:
        identity = domain
    if not re.fullmatch(r"d[a-z0-9]+\.cloudfront\.net|example\.org", identity):
        raise ValueError("Invalid feed identity")
    if len(domain) > 253 or not re.fullmatch(
        r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", domain
    ):
        raise ValueError("Invalid public feed origin")
    root = "https://" + domain + "/"
    doc = ET.Element("rss", version="2.0")
    channel = ET.SubElement(doc, "channel")
    ET.SubElement(
        channel, "title"
    ).text = "The AI Foreman · Satisfactory Factory Dispatch"
    ET.SubElement(channel, "link").text = root + "#news"
    ET.SubElement(
        channel, "description"
    ).text = "Illustrated construction updates and Foreman reports from our Satisfactory factory."
    ET.SubElement(channel, "language").text = "en"
    ET.SubElement(channel, "ttl").text = "5"
    ET.register_namespace("atom", "http://www.w3.org/2005/Atom")
    ET.SubElement(
        channel,
        "{http://www.w3.org/2005/Atom}link",
        href=root + "feed.xml",
        rel="self",
        type="application/rss+xml",
    )
    sites = model["sites"]
    plans = {p["name"]: p for p in model["plans"]}
    for story, job, source in articles(model):
        key, area = job["id"], job["area"]
        label = sites["labels"].get(area, "Factory operations")
        item = ET.SubElement(channel, "item")
        ET.SubElement(item, "title").text = story["title"]
        suffix = f"/{round(story['at'] * 1000)}" if source == "Discord" else ""
        if source == "Milestone":
            suffix = "/" + story["id"]
        ET.SubElement(item, "link").text = (
            root + ("#saves/" if source == "Saves" else "#queue/") + key + suffix
        )
        ET.SubElement(item, "guid", isPermaLink="false").text = (
            f"{identity}/Milestone/{story['id']}"
            if source == "Milestone"
            else f"{identity}/{source}/{key}/{story['at']}"
        )
        ET.SubElement(item, "pubDate").text = formatdate(story["at"], usegmt=True)
        ET.SubElement(item, "category").text = label
        ET.SubElement(item, "category").text = source
        body = f"<p><strong>{escape(label)}</strong> · {source}</p>"
        if source == "Saves":
            body += f'<p><a href="{root}#saves/{key}">Download this checkpoint and check required mods</a></p>'
        elif story.get("checkpoint"):
            body += f'<p><a href="{root}#saves/{story["checkpoint"]}">Open the saved world from this report</a></p>'
        panels = story.get("panels", [])
        if not panels and job.get("cover"):
            panels = [{"area": area, "caption": label, "src": job["cover"]}]
        for panel in panels:
            src = panel["src"]
            if not re.fullmatch(r"images/[0-9a-f]{24}\.webp", src):
                raise ValueError("Unexpected cover")
            title = escape(panel["caption"])
            body += f'<img src="{root}{src}" alt="{title}">'
            if story.get("panels"):
                body += f"<p>{title}</p>"
        body += "".join(
            f"<p>{escape(block)}</p>"
            for block in story.get("text", "").split("\n\n")
            if block
        )
        for location in dict.fromkeys([area, *(p["area"] for p in panels)]):
            plan = plans.get(sites["plans"].get(location, location))
            if location != area:
                ET.SubElement(item, "category").text = sites["labels"][location]
            name = escape(sites["labels"].get(location, label))
            if not plan:
                view = sites.get("views", {}).get(location or "factory")
                if view:
                    if not re.fullmatch(r"[a-z0-9]+", view):
                        raise ValueError("Unexpected viewer preset")
                    body += f'<p><a href="{root}map.html?view={view}">{name} in 3D</a> · Saved factory</p>'
                continue
            position = (
                "HM-1 ↔ P1"
                if location == "l2"
                else "Plan center · "
                + ", ".join(str(round(v)) for v in plan["center"])
                + " m"
            )
            body += f'<p><a href="{root}map.html?plan={escape(plan["name"])}">{name} in 3D</a> · {position}</p>'
        ET.SubElement(item, "description").text = body
    raw = ET.tostring(doc, encoding="utf-8", xml_declaration=True)
    ET.fromstring(raw)
    return raw


def attach_covers(jobs, images, sites):
    for j in jobs:
        area = j["area"]
        media = images.get(area, {})
        key = sites["jobs"].get(j["id"], sites["covers"].get(area))
        default = next(iter(media.values()), None)
        if not area:
            default = images.get("c8", {}).get("C8-curve")
        elif area == "l2" and not default:
            default = images.get("p1", {}).get("P1-freight")
        j["cover"] = media.get(key, default)
