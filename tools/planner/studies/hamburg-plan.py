"""Publish the issued Hamburg alternative by reference, without restaging the release."""

import csv
import json
import subprocess
import sys
from pathlib import Path


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as src:
        return list(csv.DictReader(src))


def main():
    if len(sys.argv) != 4:
        raise SystemExit("usage: hamburg-plan.py <survey> <run> <viewer-run>")
    survey, run, viewer = map(Path, sys.argv[1:])
    model = survey / "aluminum-model.glb"
    run.mkdir(parents=True, exist_ok=True)
    line = rows(survey / "tile-stakes.csv")
    power = rows(survey / "power-tile-stakes.csv")
    bill = rows(survey / "stage-procurement.csv")
    packages, outlines, labels = [], [], []

    def zone(code, title, stamps, reserved=False):
        def bounds(axis, span):
            values = [(float(r[f"World {axis} m"]), float(r.get(span, 40))) for r in stamps]
            return min(c - w / 2 for c, w in values), max(c + w / 2 for c, w in values)

        x0, x1 = bounds("X", "Tile east m")
        y0, y1 = bounds("Y", "Tile south m")
        z = min(float(r["World Z m"]) for r in stamps)
        center = [(x0 + x1) / 2, (y0 + y1) / 2, z]
        i = len(packages)
        packages.append(
            {
                "id": code,
                "kind": "site",
                "type": "study",
                "what": title,
                "at": center,
                "size": [x1 - x0, y1 - y0],
                "tiles": len(stamps),
                "future": reserved,
            }
        )
        outlines.append(
            {
                "pkg": i,
                "label": title,
                "reserved": reserved,
                "pts": [[x, y, z + 0.3] for x, y in [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]],
            }
        )
        labels.append({"pkg": i, "at": [*center[:2], z + 40], "text": title})

    zone("LINE-A", "Line A · process shed", [r for r in line if r["Line"] == "A"])
    zone("POWER", "Fuel power island", power)
    zone("LINE-B", "Line B · optional expansion", [r for r in line if r["Line"] == "B"], True)
    pts = [p for o in outlines for p in o["pts"]]
    box = [fn(p[k] for p in pts) for fn in (min, max) for k in (0, 1)]
    plan = {
        "name": "hamburg",
        "meta": {"name": "Hamburg aluminum works · alternative", "tier": 7},
        "study": {
            "bill": [
                [
                    r["Item"],
                    int(r["First-release total before routes"]),
                    int(r["Optional B increment before routes and external fittings"]),
                ]
                for r in bill
            ]
        },
        "packages": packages,
        "stages": [],
        "summary": {"gatesPass": None},
        "siteDrawings": [],
        "extent": box,
        "center": [(box[0] + box[2]) / 2, (box[1] + box[3]) / 2, packages[0]["at"][2]],
        "geometry": {"groups": [], "lines": {}, "links": [], "outlines": outlines, "labels": labels},
    }
    publisher = Path(__file__).resolve().parents[2] / "viewer/publish-plan.mjs"
    subprocess.run(["node", publisher, run, viewer, model], input=json.dumps(plan), text=True, check=True)


if __name__ == "__main__":
    main()
