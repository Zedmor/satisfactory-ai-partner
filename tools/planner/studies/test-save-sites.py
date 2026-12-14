"""Regenerate the test-save site variants without changing the reference projects.

Run from any directory with the planner Python. The output folder contains only
requirements. Run base.py for p1, p4 and l1 before region-plan.py for l2.
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
T = ROOT / "runs" / "field-inputs"


def q(s):
    return json.loads((ROOT / "requirements" / (s + ".json")).read_text())


def dump(p, data):
    p.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")


def logistics():
    l = q("l1-logistics")
    l["hub"] = [1012, -848, 136]
    l["hubModule"].update(
        yaw=90,
        railEntry="east",
        expansionOffsetM=[32, 0],
        expansionFloorM=146,
        note="Rail on east side. Reserve the second terrace across the service strip at Z146.",
    )
    l["rail"]["forcedLinks"][0].update(
        via=[[808, -980]], note="North approach along the ridge, ascending from the existing TRS3 junction."
    )
    l["rail"].update(minRadiusM=48, maxGrade=0.098, route="all")
    l["yards"][0].update(
        at=[1300, 584, 116], note="P1 construction yard opposite the smelter and dock. Reserve rail access east to P4."
    )
    l["name"] = "L1 · Central warehouse HM-1 and freight corridor"
    l["note"] = (
        "Tier 7. Build the first dock on the western terrace. Keep the eastern terrace clear for a second siding."
    )
    l["sources"][0]["collectorAt"][2] = 103
    # The unused pure node overlaps the modular-engine manufacturer's belt.
    # Route the collector to the storage outlet south of the normal node instead.
    concrete = next(source for source in l["sources"] if source["id"] == "F1X")
    concrete.update(
        at=[797, -714, 122],
        plan="F1X concrete · normal limestone node BP_ResourceNode439_1",
        note=(
            "Industrial storage at the south edge of an 8 × 5 foundation pad centered at (797, -727, 122). "
            "Hologram-check the normal node at (797, -759, 120). A Mk.2 miner feeds three constructors for "
            "40/min initially. For 80/min use two shards, 200% miner clock, a Mk.3 feed and six constructors. "
            "Allow 62 MW on the factory grid separately from the L1 warehouse."
        ),
    )
    l["plannedUnlocks"] = []
    rail = l["rail"]
    stations = {
        "S-CN5": [1180, 42.78, 164],
        "S-QW5": [1175, -98, 155],
        "S-FE5": [1310, 79.8, 170],
        "S-CU5": [1510, 80, 200],
        "S-SI5": [1901, -140, 142],
        "S-P4": [1484, 608, 116],
    }
    for s in rail["stations"]:
        if s["id"] in stations:
            s["at"] = stations[s["id"]]
    # Split the existing TRS3–TRS4 track at a saved rail sample, clear of the platform.
    junction = [1201.6, -435.6, 82.2]
    rail["stations"].append(
        {
            "id": "J-LAKE",
            "at": junction,
            "existing": True,
            "junction": True,
            "note": "Survey turnout before TRS4. Verify train path and signals.",
        }
    )
    old = next(e for e in rail["existingLinks"] if e["to"] == "TRS4")
    rail["existingLinks"].append(
        {
            **old,
            "from": "J-LAKE",
            "lengthM": 163,
            "points": [junction, [1262, -403, 82], [1292, -384, 82], [1316, -361, 82], old["points"][-1]],
        }
    )
    old.update(to="J-LAKE", lengthM=old["lengthM"] - 163, points=old["points"][:-1] + [junction])
    for u, v, bends in [
        (
            "J-LAKE",
            "S-QW5",
            [
                [1249.6, -409.6],
                [1246, -355],
                [1147, -355],
                [1153, -287],
                [1405, -288],
                [1400, -210],
                [1250, -209],
                [1250, -98],
            ],
        ),
        ("S-QW5", "S-CN5", [[1100, -98], [1100, 20]]),
        ("S-CN5", "S-FE5", []),
        (
            "S-FE5",
            "Y-P1",
            [[1395, 104], [1395, 270], [1170, 282], [1170, 365], [1246, 365], [1246, 475], [1235, 510], [1235, 584]],
        ),
    ]:
        rail["forcedLinks"].append(
            {
                "from": u,
                "to": v,
                "alignment": bends,
                "radiusM": 43,
                "note": "Survey alignment. Verify turnout, track spacing, supports and crossings in game.",
            }
        )
    dump(T / "l1.json", l)


def works():
    for id in ("p1", "p4"):
        b = q(id + "-alu")
        f = b["factories"][0]
        f.pop("localNodes")
        if id == "p1":
            b["outpostFloors"] = {
                "BP_ResourceNode573_UAID_40B076DF2F797DE001_1807610722": 104,
                "BP_ResourceNode474_UAID_40B076DF2F798DDF01_1645035472": 120,
            }
            f["at"] = [1340, 536, 124]
            f["water"]["at"] = [1340, 456, 92]
            b["sources"] = [
                {
                    "id": "BX",
                    "at": [998, 505, 117],
                    "items": {"Bauxite": 120},
                    "note": "Existing Mk.2 miner 633 via the saved storage buffer. Prove full 120/min at the outlet before commissioning.",
                }
            ]
            b["excludeNodes"] += ["BP_ResourceNode633", "BP_ResourceNode635", "BP_ResourceNode636"]
        else:
            b["outpostFloors"] = {"BP_ResourceNode603": 252, "BP_ResourceNode634": 177}
            f["at"] = [1592, 552, 122]
            f["water"] = {"source": "extractor", "at": [1552, 620, 92], "confirmed": False}
            f["nodes"] = {"Bauxite": ["BP_ResourceNode634"], "Coal": ["BP_ResourceNode603"]}
            b["region"]["center"] = [1310, 510]
            b["notes"][-1] = (
                "Raise ore from the miner to its dock, then descend to the works. Field-check the supports and water depth."
            )
        dump(T / (id + ".json"), b)


def region():
    r = q("l2-region")
    next(s for s in r["stages"] if s["id"] == "S2")["stations"] = ["S-P4"]
    r["reserveSitesFrom"] = ["runs/" + s + "/siteplan.json" for s in ("l1", "p1", "p4")]
    r["keepOut"] = [[1324, 1356, 440, 472], [1536, 1568, 582, 636], [1444, 1524, 596, 620]]
    r["stages"][0]["why"] = (
        "Use the existing TRS3–TRS4 line. Survey a turnout at J-LAKE for the P5 and Y-P1 trunk and another at J-T3 for the warehouse."
    )
    dump(T / "l2.json", r)


if __name__ == "__main__":
    T.mkdir(parents=True, exist_ok=True)
    logistics()
    works()
    region()
