"""Build the Phase 4 kit locally. Run with tools/planner/.venv/bin/python -I.

The default output is the fixed designer job. --output selects a new directory
for a comparison build. --register upserts the finished default job in Grafana's
database. The command never installs blueprints in a game directory.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

PROJECT = Path(__file__).resolve().parent
REPO = PROJECT.parents[2]
PLANNER = REPO / "tools/planner"
PYTHON = PLANNER / ".venv/bin/python"
GAME_DATA = REPO / "references/ficsit-foreman/packages/sf-game-data/data/stable/sf-game-data.json"
JOB_ID = "6f45b920-60ed-4c25-94d2-adec4a63eef0"
DESTINATION = PLANNER / "runs/designer" / JOB_ID
TITLE = "Phase 4 · Circuit Board pair · 15/min · Mk.2"


def save(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def run(*args):
    return subprocess.run(args, cwd=PLANNER, check=True, stdout=subprocess.PIPE,
                          text=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}).stdout


def build(root):
    project = root / "project"
    project.mkdir()
    for filename in ["README.md", "capacity.csv", "site-survey.png", "circuit-board-pair.json"]:
        shutil.copyfile(PROJECT / filename, project / filename)
    round_dir = root / "round-1"
    round_dir.mkdir()
    plan = round_dir / "plan.json"
    shutil.copyfile(project / "circuit-board-pair.json", plan)
    spec = round_dir / "spec.json"
    save(spec, {
        "name": "P4-BoardPair assembly hall", "project": "Phase 4 Circuit Boards", "rev": "A",
        "designer": "mk2", "archetype": "hall", "cells": 1, "moduleSize": 0,
        "rationale": "Both assemblers share the east process tile. West of the seam, the header "
                     "separates two incoming materials from board dispatch. All three external "
                     "belts use the drawing's south face on separate ports.",
        "coreBays": 2, "lengthBays": 9, "machineGapM": 2, "aisleM": 6,
        "floors": [{"name": "Board assembly", "steps": ["Circuit Board"]}],
    })
    layout = round_dir / "layout.json"
    cad = round_dir / "cad"
    tiles = round_dir / "blueprints"
    run(PYTHON, "-I", "layout.py", plan, spec, layout, "--designer", "mk2")
    run("node", "tile-bp.mjs", layout, tiles, "--no-assembled")
    run(PYTHON, "-I", "cad.py", layout, cad, "--date", "2026-12-08")
    manifest = load(tiles / "manifest.json")
    bp = load(tiles / "tile-bp-summary.json")
    drawing = load(cad / "cad-summary.json")
    # The tools record absolute working paths. Keep references valid after download.
    for path, data in [(tiles / "manifest.json", manifest), (tiles / "tile-bp-summary.json", bp),
                       (cad / "cad-summary.json", drawing)]:
        data["layout"] = "../layout.json"
        if "outDir" in data:
            data["outDir"] = "."
        save(path, data)
    gates = json.loads(run(PYTHON, "-I", "verify.py", plan, layout, cad / "gates.json",
                           "--cad", cad / "cad-summary.json", "--bp", tiles / "tile-bp-summary.json"))
    models = [t for t in manifest["tiles"] if t["elementCounts"].get("machines", 0)]
    if len(models) != 1 or models[0]["elementCounts"]["machines"] != 2:
        raise ValueError("Both assemblers must be present on the same process tile")
    process = models[0]
    if not all((cad / (stem + ext)).stat().st_size for stem in ["ga-L1", "keyplan", "model-3d", "pfd"]
               for ext in [".dxf", ".png"]):
        raise ValueError("Incomplete CAD or render set")
    tile_files = [tiles / t["files"]["sbp"] for t in manifest["tiles"]]
    if set(tile_files) != set(tiles.glob("*.sbp")):
        raise ValueError("Tile manifest and downloadable files disagree")
    for kind, files in [("construction-bom", tile_files), ("process-tile-bom", [tiles / process["files"]["sbp"]])]:
        run("node", "bom.mjs", os.environ.get("SF_GAME_DATA", GAME_DATA), *files,
            "--out", round_dir / (kind + ".json"), "--md", round_dir / (kind + ".md"))
        bom = load(round_dir / (kind + ".json"))
        if bom["machines"] != {"Assembler": 2} or bom["unpriced"]:
            raise ValueError("The parsed blueprint BOM contains missing or unexpected machines or unpriced classes")

    summary = [
        "# Phase 4 circuit-board pair", "",
        "Two standard Assemblers at 100% consume 30 Copper Sheets and 60 Plastic per minute. "
        "Together they produce 15 Circuit Boards/min and require 30 MW. The Phase 4 target of "
        "25.3/min includes the existing pair. Supply both pairs before allocating their output.", "",
        "## Place the process tile alone", "",
        f"Use {process['files']['sbp']} and its matching .sbpcfg. This {size(process['sizeM'])} m tile "
        "contains both preconfigured assemblers, their manifolds, lifts and a shared power pole. "
        "For an open-sided cell, feed the two inlet belts, extend the board outlet to receiving, and "
        "wire the pole to the factory grid. These connections are manual. See round-1/process-tile-bom.md.", "",
        "The coordinates below are metres from the process tile centre at slab top, before rotating "
        "the hologram. Drawing X increases east, drawing Y increases north; Unreal +Y points south "
        "on the game compass. Use port heights and stream labels to identify the correct belt.", "",
        "| Connection | Process tile port (X, Y, Z m) |", "|---|---|",
    ]
    for c in process["couplings"]:
        label = (c["item"] + (" input" if c["role"].startswith("in ") else " output")
                 if c["kind"] == "belt" else "Power pole " + c["to"])
        summary.append(f"| {label} | {', '.join(map(str, c['atTileM']))} |")
    summary += [
        "", "## Place the full hall", "",
        "Use one copy of each paired .sbp and .sbpcfg file. The 72 × 40 m hall has an exterior "
        "8 × 12 m west stair tower. The roof starts at +16 m. Leave the external grid and belt "
        "approaches clear. All tile origins below are placement centres in the same drawing frame.", "",
        "| Order | Tile | Size (m) | Placement centre (m) |", "|---:|---|---|---|",
    ]
    for t in manifest["tiles"]:
        summary.append(f"| {t['placeOrder']} | {t['id']} | {size(t['sizeM'])} | "
                       f"{', '.join(map(str, t['originBuildingM']))} |")
    summary += [
        "", "Across L1-A1 and L1-A2 join C-001 with a power cable between L1-H01 and L1-P02. "
        "Bridge the 2 m gaps with Mk.1 or faster belts. C-002 carries sheets east, C-003 plastic east, "
        "and C-004 boards west. The three outside handoffs share the south face of L1-A1 at +8 m. "
        "Measured from the hall's southwest corner, their X positions are 20.5 m for sheets, "
        "23.5 m for plastic and 17.5 m for board dispatch. Supply grid power to L1-PR.", "",
        "## Materials and acceptance", "",
        "round-1/construction-bom.json and .md price the actual six tile files, including the shell. "
        "The process-only BOM prices L1-A2 separately; that tile is already in the full kit. Object "
        "counts come from reparsing the blueprints. Materials for belts, lifts and cables are "
        "estimates. Bring extra for the three belt stitches, the inter-tile cable and all site hookups. "
        "Generated item-cost headers are empty. Re-save the tiles in a Mk.2 Designer for game costs.", "",
        f"The writer matched {bp['couplings']['matched']} of {bp['couplings']['total']} couplings. "
        "See round-1/cad/gates.json for individual checks and round-1/blueprints/tile-bp-summary.json "
        "for calibration details. Sign orientation needs inspection and the assembler recipe path "
        "is inferred. Check the recipe on both machines, input/output direction, snapping and power "
        "after placement. With a downstream sink, verify 15 boards/min after the manifolds fill. "
        "Game import, placement and sustained throughput are untested.", "",
        "The Phase 4 roadmap, site survey and capacity ledger are under project/. "
        "The drawings and renders are under round-1/cad/. The manifest lists each tile and its connections.", "",
        "Final gates: " + json.dumps(gates), "",
    ]
    (root / "summary.md").write_text("\n".join(summary), encoding="utf-8")
    passed = all(gates[name]["pass"] for name in ["G1 plan", "G2 layout", "G3 drawings", "G4 blueprint"])
    save(root / "job.json", {
        "id": JOB_ID, "source": "local", "title": TITLE, "status": "ready" if passed else "needs review",
        "detail": ("G1–G4 passed offline; check sign orientation and port fit in game." if passed else
                   "Inspect the failed verification gates before placement."),
    })
    print(json.dumps(gates))


def size(values):
    return " × ".join(f"{v:g}" for v in values)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DESTINATION)
    parser.add_argument("--register", action="store_true")
    args = parser.parse_args()
    dest = args.output.resolve()
    if args.register and dest != DESTINATION:
        parser.error("Registration reads the fixed UUID job directory")
    if dest.exists():
        parser.error("Output already exists. Use --output with a new directory for a comparison build.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".phase4-", dir=dest.parent) as tmp:
        staged = Path(tmp) / "kit"
        staged.mkdir()
        build(staged)
        staged.rename(dest)
    if args.register:
        code = """import { recordJob } from './bridge/design-db.mjs';
import { readFile } from 'node:fs/promises';
const job = JSON.parse(await readFile(process.argv[1], 'utf8'));
await recordJob({...job, detail: job.title + ' · ' + job.detail});"""
        subprocess.run(["node", "--input-type=module", "-e", code, dest / "job.json"], cwd=REPO, check=True)
    print(dest)


if __name__ == "__main__":
    main()
