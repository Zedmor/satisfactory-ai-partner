"""Seed the editable Phase 4 plan after infra/designer/expansion.sql has been applied."""
import csv
import json
import subprocess
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
PLAN = REPO / "docs/factory-plans/phase-4"
BOARD_JOB = "6f45b920-60ed-4c25-94d2-adec4a63eef0"
BRIEF = (
    "Hamburg factory, session test. The 8 Dec 2026 design starts with oil and circuit boards, "
    "with aluminum and quartz in parallel. Reserve existing output before ordering new machines. "
    "Budget 1,000 productive minutes after all four Elevator lines have feed and power. "
    "Construction, milestones and startup take additional time."
)
SECTIONS = {
    "output": (
        "Deliver 500 Assembly Director Systems at 0.5/min, 500 Magnetic Field Generators at 0.5/min, "
        "250 Thermal Propulsion Rockets at 0.25/min and 100 Nuclear Pasta at 0.1/min. "
        "Bank the first two parts while finishing rockets and pasta."
    ),
    "site": (
        "Stake dispatch at the Elevator (721, −902 m) and receiving towards Hamburg Hauptbahnhof "
        "(784, −932 m). Survey the unused normal oil node (526, −89), pure copper (−218, −1453), "
        "normal bauxite (26, 98), impure quartz (550, −1306) and nitrogen satellite (847, 992). "
        "Walk the grades, water intake and station approach before staking foundations."
    ),
    "inputs": (
        "Reserve per minute 505.31 iron ore, 461.53 copper ore, 227.90 coal, 121.50 limestone, "
        "68.40 caterium ore, 60.55 bauxite and 40.775 raw quartz. Pipe 313.91 m³/min crude to "
        "polymers and 52.5 m³/min nitrogen to cooling and fused frames. Reserve 120 copper ore/min "
        "and four smelters for powder. Check coal deliveries to generators before diverting supply."
    ),
    "machines": (
        "Reserving existing capacity requires 58 additional processing machines: 20 constructors, "
        "11 assemblers, 9 smelters, 8 refineries including residue treatment, 5 manufacturers, "
        "2 foundries, 2 blenders and 1 accelerator. A dedicated replacement totals 166. "
        "First add five plastic refineries, two board assemblers and one computer manufacturer. "
        "Feed the existing connector manufacturer. Ledger clocks apply to dedicated machines."
    ),
    "power": (
        "Allow 1.16 GW extra processing peak for the minimum build, including about 179 MW for pasta "
        "at 20% clock. Budget the 150 MW well pressurizer, extraction, pumps, rail and sinks separately. "
        "One independent 1 GW gross bank needs 2 fuel refineries, 4 generators, 120 m³/min crude "
        "and an outlet for 60 resin/min. Test one bank before repeating. Release loads on the same "
        "grid only with 15% reserve above planned peak and stable battery charge for 30 min."
    ),
    "water": (
        "Prime the aluminum loop. Feed alumina 90.825 m³/min, prioritize 30.275 returned by scrap "
        "and limit makeup to 60.55. Cooling needs another 8.75 for 69.30 m³/min fresh overall. "
        "Return 25.2292 silica/min to the foundries and make 50.4583 more. Fill and drain downstream "
        "storage once and verify scrap water clears and aluminum restarts."
    ),
    "logistics": (
        "Use two Mk.1 crude paths. Process 114.075 m³/min residue into 76.05 fuel with two refineries "
        "and reserve an outlet plus coke overflow. Make screws, wire and cable near consumers. "
        "Measure loaded freight round trips and buffer two trips per receiving lane. At eight minutes "
        "the board line needs 810 plastic per trip and about 1,620 at receiving."
    ),
    "materials": (
        "Construction bill for the 58 processing machines at standard build costs:\n"
        "520 Cable, 500 Quickwire, 250 Plastic, 240 Steel Pipe, 170 Motors, 160 Copper Sheets, "
        "128 Reinforced Iron Plates, 120 Modular Frames, 100 Aluminum Casings, 80 Encased Industrial Beams, "
        "72 Wire, 64 Rotors, 50 Cooling Systems, 45 Iron Rods, 40 Concrete, 25 Fused Modular Frames, "
        "20 Computers, 20 Heavy Modular Frames, 10 Turbo Motors and 10 Supercomputers.\n"
        "Order extraction, wells, generation and sinks separately. Survey foundations, belts, lifts, "
        "pipes, pumps, poles, rail and platforms before pricing routes. Reserve milestone payments "
        "in separate bins and replenish any parts borrowed from machine inputs."
    ),
    "blueprints": (
        "The Mk.2 circuit-board package passed G1–G4 offline. Two assemblers at 100% are sized "
        "for 15 boards/min on 60 plastic/min, 30 copper sheets/min and 30 MW. The process tile’s "
        "belt couplings share one edge on separate lanes and at different heights. Leave a "
        "foundation-wide service aisle. Verify fit, sign orientation, power and port connections "
        "in game, then test under load."
    ),
    "construction": (
        "Restore the existing board pair at (630, −681, 109) and (633, −672, 109) m. "
        "Deliver 60 plastic + 30 copper sheets/min and verify 15 boards/min for 30 minutes under load.\n"
        "1. Stake dispatch and research clock control. Measure grid headroom and commission any "
        "extra generation needed before starting major new construction.\n"
        "2. Feed both board pairs and extend copper. In parallel buy Bauxite Refinement and open quartz.\n"
        "3. Buy Control System Development for director systems and Nuclear Power for control rods "
        "and magnetic generators.\n"
        "4. Buy Advanced Aluminum Production for nitrogen, cooling and fused frames.\n"
        "5. Buy Leading-Edge Production for turbo motors and rockets, then Particle Enrichment "
        "for powder, cubes and pasta. Switch the accelerator on its own feed."
    ),
    "commissioning": (
        "At receiving verify 25.3 boards/min and 4.7 computers/min under load. Prove 60.55 aluminum "
        "ingots/min, 1.75 cooling systems/min, 0.35 fused frames/min and 0.70 radio control units/min. "
        "Switch one consumer at a time and measure 30 min before removing its old feed. Across counted "
        "buffers and Elevator deposits, verify 50 director systems, 50 magnetic generators, 25 rockets "
        "and 10 pasta in 100 productive minutes, allowing one recipe cycle at either edge."
    ),
}

# Design estimate and circuit 2 survey baseline. Supply choices are still open.
UTILITIES = {
    "process_mw": 1157,
    "existing_peak_mw": 1961,
    "existing_generation_mw": 1375,
    "reserve_pct": 15,
    "water_gross": 99.575,
    "water_return": 30.275,
}

COLUMNS = {
    "work_center": "Work center",
    "item": "Recipe or extraction",
    "unit": "Unit per minute",
    "rate": "Campaign rate",
    "equipment": "Equipment",
    "per_machine": "Per machine at 100%",
    "dedicated": "Dedicated machines at or below 100%",
    "clock_pct": "Clock % each if dedicated",
    "live_capacity": "Live capacity/min",
    "extra": "Minimum extra machines if live capacity reserved",
    "inputs": "Inputs/min at campaign rate",
    "coproducts": "Co-products/min",
}

# The ledger insert can see a project only if this invocation created it.
# Reinstalling therefore also preserves user-added or deliberately removed rows.
SEED_SQL = """
WITH new_project AS (
    INSERT INTO public.expansion_projects
        (id, title, session_name, status, brief, sections, job_ids, utilities)
    VALUES ('phase-4', 'Phase 4 build roadmap · Hamburg factory', 'test', 'Design',
            :'brief', :'sections'::jsonb, ARRAY[:'board_job'], :'utilities'::jsonb)
    ON CONFLICT (id) DO NOTHING
    RETURNING id
)
INSERT INTO public.expansion_capacity
    (project_id, work_center, item, unit, rate, equipment, per_machine, dedicated,
     clock_pct, live_capacity, extra, inputs, coproducts)
SELECT p.id, c.work_center, c.item, c.unit, c.rate, c.equipment, c.per_machine, c.dedicated,
       c.clock_pct, c.live_capacity, c.extra, c.inputs, c.coproducts
FROM new_project AS p
CROSS JOIN jsonb_populate_recordset(NULL::public.expansion_capacity, :'capacity'::jsonb) AS c;
"""


def seed(psql):
    with (PLAN / "capacity.csv").open(encoding="utf-8", newline="") as source:
        capacity = [{key: row[header] for key, header in COLUMNS.items()}
                    for row in csv.DictReader(source)]
    items = {row["item"] for row in capacity}
    if len(capacity) != 64 or len(items) != 64 or not all(items):
        raise ValueError("Phase 4 capacity.csv must contain 64 distinct, named items")

    subprocess.run(
        [*psql, "-X", "-v", "ON_ERROR_STOP=1", "-v", f"brief={BRIEF}",
         "-v", f"sections={json.dumps(SECTIONS)}", "-v", f"board_job={BOARD_JOB}",
         "-v", f"utilities={json.dumps(UTILITIES)}", "-v", f"capacity={json.dumps(capacity)}"],
        input=SEED_SQL, text=True, check=True, cwd=REPO / "references/satisfactory-monitoring",
    )

    # The field equipment is additional to the six current hall kits. The first
    # standalone sheet design remains accessible through the project history.
    with (PLAN.parent / "aluminum-works/procurement.csv").open(newline="") as source:
        field = {row["Item"]: int(row["Field equipment and fitting allowance"])
                 for row in csv.DictReader(source) if int(row["Field equipment and fitting allowance"]) > 0}
    subprocess.run(
        [*psql, "-X", "-v", "ON_ERROR_STOP=1", "-v", f"field={json.dumps(field)}"],
        input="""INSERT INTO public.expansion_construction_basis(project_id, reference_jobs, field_materials)
                 SELECT id,ARRAY['8f1b783e-3ba4-4620-a8b8-7521b6ce0c27'],:'field'::jsonb
                 FROM public.expansion_projects WHERE id='aluminum-works'
                 ON CONFLICT (project_id) DO NOTHING;""",
        text=True, check=True, cwd=REPO / "references/satisfactory-monitoring",
    )


if __name__ == "__main__":
    seed(["docker", "compose", "exec", "-T", "postgres", "psql", "-U", "postgres"])
