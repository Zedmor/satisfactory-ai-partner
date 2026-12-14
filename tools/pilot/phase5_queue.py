"""Stage Phase 5 field work against the verified elevator handover. No game writes."""

import argparse
import fcntl
import json
from contextlib import closing

import foreman as f

# Each order requires its own evidence. A field job cannot deploy equipment.
WORK = [
    (
        "handover",
        "Tier 9 · Confirm unlocks and reserve the first research lot",
        "Check the four live targets and available recipes. Separate 100 Fused Modular Frames, 250 Radio Control Units and 500 Cooling Systems. Verify final Phase 4 freight has cleared.",
        ["p4-elevator"],
    ),
    (
        "matter",
        "HUB · Matter Conversion",
        "Pay the reserved lot through the HUB and confirm Matter Conversion, SAM processing, diamonds, converters and the available Ficsite recipes in a new save.",
        ["p5-handover"],
    ),
    (
        "stock",
        "Hamburg · Refill construction bays for two work packages",
        "Compare uncommitted HM-1 stock with the next two CAD bills. Verify wire arrivals, portable miners, station kits and assigned outbound bays. Reserve supplies for fluctuators separately.",
        ["p5-handover"],
    ),
    (
        "grid",
        "Power · Qualify sustained supply for Tier 9",
        "Reconcile reused loads, generator fuel and minimum supply. Add firm generation ahead of demand. Require 20% spare against the next coincident peak. Verify C8 isolation and battery scope.",
        ["p5-handover"],
    ),
    (
        "rail",
        "L2 · Survey eastern freight and district storage",
        "Survey SAM, copper and P1 approaches. Compare actual delivery capacity with planned draw. Build required railway, platforms and regional storage before plants. Confirm dock receipts on three test runs.",
        ["p5-stock"],
    ),
    (
        "sam",
        "SAM · Reanimation and fluctuator production",
        "Survey the surface node at 1191, 713, 187 m for a Mk.3 miner. Check safe access. Prove 120 SAM/min available and material delivery for 1,400 fluctuators including converter construction.",
        ["p5-matter", "p5-rail", "p5-grid"],
    ),
    (
        "aluminum",
        "P1 · Expand aluminum and silica supply",
        "Survey node 634 under protection. Stage a second line with water recycling. Prove the actual demand for ingots, casings and silica against the latest forecast and downstream receipts.",
        ["p5-rail", "p5-grid", "p0-hazmat"],
    ),
    (
        "components",
        "Electronics and nitrogen · Scale controls, frames and cooling",
        "Measure crystal, board, computer and casing deliveries. Prove 2.324 radio units, 0.772 fused frames and 2.248 cooling systems per minute or reconcile revised rates and stock.",
        ["p5-grid", "p5-stock"],
    ),
    (
        "copper",
        "C6–C8 · Expand powder, cubes and accelerator capacity",
        "Upgrade 514 and 515 to Mk.3 with priority for C5. Preserve W1. Commission 110 powder and 0.55 cubes per minute. Check both accelerator branches over three complete cycles with no battery drift.",
        ["p5-rail", "p5-components"],
    ),
    (
        "crystals",
        "Conversion · Diamonds, Time Crystals and Ficsite",
        "Verify available Ficsite recipe and matching metal deliveries. Commission the conversion block. Reserve 50 Time Crystals and 100 Ficsite Trigons for research before assigning the rest.",
        ["p5-sam"],
    ),
    (
        "quantum",
        "HUB · Quantum Encoding and residue loop",
        "Add 200 Turbo Motors and 400 Supercomputers to the crystal and trigon lot. Confirm unlock, encoder output and return flow without a blocked residue pipe.",
        ["p5-crystals", "p5-components"],
    ),
    (
        "spatial",
        "HUB · Spatial Energy Regulation",
        "Pay 100 Superposition Oscillators, 250 Turbo Motors, 500 Radio Control Units and 1,000 SAM Fluctuators. Verify cell and drive recipes in the saved world.",
        ["p5-quantum"],
    ),
    (
        "pasta",
        "Space Elevator · 1,000 Nuclear Pasta",
        "Route 100 additional pasta to the cell line before final submission. Confirm 1,000 credited on the Phase 5 ledger.",
        ["p5-copper"],
    ),
    (
        "sculptors",
        "Space Elevator · 1,000 Biochemical Sculptors",
        "Deliver 250 new director systems to the sculptor line. Confirm water and trigon receipts and 1,000 credited on the elevator.",
        ["p5-crystals", "p5-aluminum"],
    ),
    (
        "servers",
        "Space Elevator · 256 AI Expansion Servers",
        "Supply 256 new field generators and the quantum inputs. Confirm 256 servers credited on the elevator.",
        ["p5-quantum"],
    ),
    (
        "drives",
        "Space Elevator · 200 Ballistic Warp Drives",
        "Use 200 new rockets, 1,000 cells and the quantum parts. Confirm 200 drives credited on the elevator.",
        ["p5-spatial", "p5-copper"],
    ),
    (
        "elevator",
        "Phase 5 · Launch and verify completion",
        "Preserve the fully paid save before launch. Check the game result and verify a second save after launch. Publish the reviewed milestone evidence.",
        ["p5-pasta", "p5-sculptors", "p5-servers", "p5-drives"],
    ),
]


def stage(db, commit=False):
    db.execute("begin immediate")
    created = []
    try:
        for rank, (suffix, title, reason, deps) in enumerate(WORK, 101):
            key = "p5-" + suffix
            row = f.get(db, key)
            if row:
                f.need(
                    row["kind"] == "field"
                    and row["title"] == title
                    and json.loads(row["params"]).get("reason") == reason
                    and json.loads(row["requires"]) == deps
                    and row["state"] != "cancelled",
                    "Reconcile changed order " + key,
                )
                continue
            f.manage(db, "add", [key, title, rank, "field", reason, *deps])
            created.append(key)
        if commit:
            db.commit()
        else:
            db.rollback()
    except Exception:
        db.rollback()
        raise
    return created


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit", action="store_true")
    args = parser.parse_args()
    with open(f.HOME / "queue.lock", "a") as lock, closing(f.open_db(f.HOME)) as db:
        fcntl.flock(lock, fcntl.LOCK_EX)
        print("Staged" if args.commit else "Preview", stage(db, args.commit))
