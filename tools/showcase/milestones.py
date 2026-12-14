"""Public vocabulary only. No queue notes or strings taken from private captures."""

import json
import math

TARGETS = {
    "Nuclear Pasta": (1000, "pasta"),
    "Biochemical Sculptor": (1000, "sculptors"),
    "AI Expansion Server": (256, "servers"),
    "Ballistic Warp Drive": (200, "drives"),
}
RESEARCH = {
    "Schematic_9-1_C": ("Matter Conversion", "matter"),
    "Schematic_9-2_C": ("Quantum Encoding", "quantum"),
    "Schematic_9-3_C": ("FICSIT Blueprints Mk.3", "stock"),
    "Schematic_9-4_C": ("Spatial Energy Regulation", "spatial"),
    "Schematic_9-5_C": ("Peak Efficiency", "grid"),
}
MARKS = (1, 25, 50, 75, 100)  # 1 means the first item, not one percent.


def delivery_key(item, mark):
    suffix = "first" if mark == 1 else str(mark)
    return "phase5-" + item.lower().replace(" ", "-") + "-" + suffix


def research_key(name):
    return "phase5-unlock-" + name.lower().replace(" ", "-").replace(".", "")


def observe(orders, schematics):
    if len(orders) != 4 or {r["item"]: r["goal"] for r in orders} != {
        k: v[0] for k, v in TARGETS.items()
    }:
        return
    for row in orders:
        item, count, total = row["item"], row["delivered"], row["goal"]
        if (
            type(count) is not int
            or not 0 <= count <= total
            or row["remaining"] != total - count
        ):
            raise ValueError("Invalid Phase 5 order")
        for mark in MARKS:
            if count >= (1 if mark == 1 else total * mark // 100):
                yield delivery_key(item, mark)
    for record in schematics:
        if record.get("ID") in RESEARCH and record.get("Purchased") is True:
            yield research_key(RESEARCH[record["ID"]][0])


def entries(events):
    rows = []

    def add(key, job, title, text):
        at = events.get(key)
        if type(at) in (int, float) and math.isfinite(at) and at > 0:
            rows.append(
                {
                    "id": key,
                    "at": int(at),
                    "job": "p5-" + job,
                    "title": title,
                    "text": text,
                }
            )

    for item, (total, job) in TARGETS.items():
        for mark in MARKS:
            first = mark == 1
            title = (
                f"First Phase 5 delivery · {item}"
                if first
                else f"{item} · {mark}% delivered"
            )
            amount = 1 if first else total * mark // 100
            add(
                delivery_key(item, mark),
                job,
                title,
                f"The Space Elevator reached {amount:,} of {total:,} for this order."
                if not first
                else f"The first shipment has reached the Space Elevator. The Phase 5 order calls for {total:,} in total.",
            )
    for name, job in RESEARCH.values():
        add(
            research_key(name),
            job,
            "Tier 9 unlocked · " + name,
            "The HUB recorded the "
            + name
            + " milestone. Follow the related work order for commissioning and production checks.",
        )
    return sorted(rows, key=lambda r: r["at"], reverse=True)


def recorded(state):
    ledger = state / "pending/events.json"
    return entries(json.loads(ledger.read_bytes())) if ledger.exists() else []
