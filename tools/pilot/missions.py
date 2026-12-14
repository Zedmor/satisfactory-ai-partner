"""Planner mission contracts, local navigation skills, and durable execution receipts."""

import itertools
import json
import math
import os
import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from typing import Literal

from actions import (
    bridge,
    call,
    client_scope,
    climb,
    close_build_gun,
    drive,
    enter,
    epoch_scope,
    exit_vehicle,
    find_targets,
    look,
    place,
    preview,
    rotate,
    select_recipe,
    sense,
    status,
    take,
    tool,
    travel_step,
    walk,
)
from pydantic import BaseModel, ConfigDict, Field, model_validator


class Target(BaseModel):
    """Nearest matching loaded actor, or a stable actor ID from find_targets."""

    model_config = ConfigDict(extra="forbid")
    kind: Literal["storage", "pickup", "hub", "elevator", "ladder", "vehicle"]
    id: str = ""
    containing: str = ""


class Point(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    x: float
    y: float
    z: float


class Construction(BaseModel):
    """Place an unlocked recipe using the build gun from the arrival pose."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    recipe: str
    yaw: float = Field(ge=-360, le=360)
    pitch: float = Field(ge=-89, le=89)
    rotation_steps: int = Field(default=0, ge=-8, le=8)
    finish_pitch: float | None = Field(default=None, ge=-89, le=89)


class VehicleRoute(BaseModel):
    """Drive a specific wheeled vehicle along ordered road coordinates, then park and exit."""

    model_config = ConfigDict(extra="forbid")
    vehicle_id: str = Field(min_length=1)
    road: list[Point] = Field(default_factory=list, max_length=64)
    terrain_to: Point | None = None

    @model_validator(mode="after")
    def route_source(self):
        if bool(self.road) == bool(self.terrain_to):
            raise ValueError("Specify either road waypoints or one terrain_to destination")
        return self


class Mission(BaseModel):
    """Visit waypoints in order, then the destination. Optionally collect one available stack nearby."""

    model_config = ConfigDict(extra="forbid")
    destination: Target | Point
    pickup: str = Field(default="", max_length=128)
    waypoints: list[Point] = Field(default_factory=list, max_length=32)
    allow_build_ladder: bool = False
    terrain_navigation: bool = False
    max_steps: int = Field(default=64, ge=1, le=180)
    vehicle_route: VehicleRoute | None = None
    build: Construction | None = None
    mission_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,100}$")
    search_radius_cm: int = Field(default=1500, ge=100, le=10000)


def resolve(target, item=""):
    if isinstance(target, Point):
        return {"kind": "point", "position_cm": target.model_dump()}
    query = target.containing or (item if target.kind in ("storage", "pickup") else "")
    rows = find_targets(target.kind, item=query, target=target.id)["targets"]
    if not rows:
        raise ValueError(f"No loaded {target.kind} matches {target.id or query!r}")
    return rows[0]


def xyz(obj):
    return tuple(obj[key] for key in ("x", "y", "z"))


def nearby_source(goal, item, radius):
    if goal["kind"] in ("storage", "pickup"):
        return goal
    sources = []
    for kind in ("pickup", "storage"):
        for row in find_targets(kind, item=item, radius_cm=radius + 2000)["targets"]:
            distance = math.dist(xyz(row["position_cm"]), xyz(goal["position_cm"]))
            if distance <= radius:
                sources.append((distance, row["id"], row))
    if not sources:
        raise ValueError(f"No source of {item!r} within {radius} cm of destination")
    return min(sources)[2]


def ladder_step(session, yaw, allow_build, built, remaining_height):
    pose = status()
    if pose["on_ladder"]:
        return climb(
            session,
            (pose["ladder_heading"] % 360) - 180,
            up=remaining_height > 0,
            height_cm=abs(remaining_height),
        )
    here = pose["position_cm"]
    ladders = find_targets("ladder", radius_cm=1000)["targets"]
    for row in ladders:
        if (
            row.get("top_z", 0) < here["z"]
            or row.get("bottom_z", math.inf) > here["z"] + 100
        ):
            continue
        facing = math.radians(row["heading"])
        anchor = row["position_cm"]
        approach = (
            anchor["x"] + 95 * math.cos(facing),
            anchor["y"] + 95 * math.sin(facing),
        )
        dx, dy = approach[0] - here["x"], approach[1] - here["y"]
        if math.hypot(dx, dy) > 70:
            approach_yaw = math.degrees(math.atan2(dy, dx))
            lanes = sense(approach_yaw)["lanes"]
            options = [lane for lane in lanes if lane["distance_cm"] >= 65]
            if not options:
                return {"state": "ladder_approach_blocked"}
            lane = min(options, key=lambda v: abs(v["angle"]))
            distance = int(
                max(25, min(130, math.hypot(dx, dy), lane["distance_cm"] - 25))
            )
            return walk(
                session, (approach_yaw + lane["angle"] + 180) % 360 - 180, distance
            )
        return climb(
            session, (row["heading"] % 360) - 180, height_cm=abs(remaining_height)
        )
    if not allow_build or built:
        return {
            "state": "needs_ladder",
            "reason": "No reachable ladder at this approach",
        }
    recipe = "Recipe_Ladder_C"
    look(session, yaw, -12)
    select_recipe(session, recipe)
    try:
        for _ in range(2):
            time.sleep(0.4)
            h = preview()
            if not h.get("can_construct") or h.get("recipe") != recipe:
                return {"state": "needs_ladder_anchor", "preview": h}
            if math.dist(xyz(h["position_cm"]), xyz(here)) > 900:
                return {"state": "needs_closer_ladder_anchor"}
            r = place(session, recipe, **h["position_cm"])
            if r["state"] != "adjust_ladder_height":
                return r
            look(
                session, yaw, math.degrees(math.atan2(min(remaining_height, 800), 500))
            )
        return {"state": "unconfirmed_ladder"}
    finally:
        close_build_gun(session)


def terrain_points(start, goal, mode, avoid=()):
    from terrain_route import plan

    return plan(start, goal, mode=mode, avoid=avoid)


@tool
def plan_route(x: float, y: float, z: float, mode: str = "foot") -> dict[str, object]:
    """Preview a terrain route from the current pawn to x/y/z in world centimetres."""
    if mode not in {"foot", "vehicle"}:
        raise ValueError("Choose foot or vehicle")
    start = status()["position_cm"]
    points = terrain_points(start, {"x": x, "y": y, "z": z}, mode)
    coords = [xyz(p) for p in [start, *points]]
    return {"start_cm": start, "points_cm": points, "mode": mode,
            "length_m": round(sum(math.dist(a, b) for a, b in itertools.pairwise(coords)) / 100, 1)}


def travel(session, goal, budget, mission, log):
    if not mission.terrain_navigation:
        return approach(session, goal, budget, mission, log)
    target = goal["position_cm"]
    end = len(log) + budget
    avoid = []
    points = []
    while len(log) < end:
        pawn = status()
        if pawn["mode"] != "foot":
            return "on_foot_required"
        if pawn.get("in_radiation_zone") and not pawn.get("radiation_clear"):
            return "radiation_stop"
        here = pawn["position_cm"]
        if math.dist(xyz(here)[:2], xyz(target)[:2]) <= 600:
            return approach(session, goal, end - len(log), mission, log)
        if not points:
            try:
                points = list(terrain_points(here, target, "foot", avoid))
            except ValueError as exc:
                log.append({"skill": "terrain_route", "state": "blocked", "detail": str(exc)})
                return "route_blocked"
        while points and math.dist(xyz(here)[:2], xyz(points[0])[:2]) <= 175:
            points.pop(0)
        if not points:
            return "route_blocked"
        dx, dy = points[0]["x"] - here["x"], points[0]["y"] - here["y"]
        distance = math.hypot(dx, dy)
        yaw = math.degrees(math.atan2(dy, dx))
        receipt = travel_step(session, yaw, min(250, round(distance)))
        log.append(receipt)
        if receipt["state"] == "completed" and receipt.get("displacement_cm", 0) >= 25:
            continue
        if receipt["state"] == "path_changed" and receipt.get("forward_cm", 0) >= 75:
            # A slope can deflect a productive stride. Replan from the measured pose.
            points.clear()
            continue
        if receipt["state"] not in {"completed", "blocked", "route_blocked", "no_supported_stride", "stalled", "path_changed"}:
            return receipt["state"]
        if len(avoid) >= 4:
            return "route_blocked"
        pose = status()["position_cm"]
        # Record the obstruction ahead, keeping the occupied starting cell available.
        avoid.append({"x": pose["x"] + 950 * dx / distance, "y": pose["y"] + 950 * dy / distance, "z": pose["z"]})
        points.clear()
    return "step_budget_exhausted"


def approach(session, goal, budget, mission, log):
    target = xyz(goal["position_cm"])
    stop_at = len(log) + budget
    trail = []
    built = False
    while len(log) < stop_at:
        pawn = status()
        if pawn["mode"] != "foot":
            return "on_foot_required"
        if pawn.get("in_radiation_zone") and not pawn.get("radiation_clear"):
            return "radiation_stop"
        x, y, z = xyz(pawn["position_cm"])
        dx, dy, dz = target[0] - x, target[1] - y, target[2] - z
        horizontal = math.hypot(dx, dy)
        radius = {
            "point": 125,
            "storage": 595,
            "pickup": 220,
            "ladder": 180,
            "vehicle": 650,
        }.get(goal["kind"], 320)
        if math.hypot(horizontal, dz) <= radius:
            return "arrived"
        yaw = math.degrees(math.atan2(dy, dx))
        if (
            dz > 140
            and horizontal < (700 if mission.allow_build_ladder or built else 290)
        ) or pawn["on_ladder"]:
            r = ladder_step(session, yaw, mission.allow_build_ladder, built, dz)
            log.append(r)
            built |= r["state"] == "built"
            if r["state"] not in ("built", "completed"):
                return r["state"]
            continue
        sample = sense(yaw)
        for lane in sample["lanes"]:
            if (
                goal.get("id")
                and lane.get("actor") == goal["id"]
                and lane["distance_cm"] <= 75
                and goal["kind"] not in ("storage", "pickup")
            ):
                return "arrived"
        if mission.terrain_navigation and sample["on_floor"] and horizontal >= 25:
            r = travel_step(session, yaw, min(250, round(horizontal)))
            log.append(r)
            if r["state"] == "completed" and r.get("displacement_cm", 0) >= 20:
                continue
            if r["state"] == "path_changed" and r.get("forward_cm", 0) >= 75:
                continue
            if r["state"] not in {"blocked", "stalled", "path_changed"}:
                return r["state"] if r["state"] != "completed" else "route_blocked"
            if len(log) >= stop_at:
                return "step_budget_exhausted"
            sample = sense(yaw)
        lanes = [lane for lane in sample["lanes"] if lane["distance_cm"] >= 65]
        if not sample["on_floor"]:
            time.sleep(0.25)
            sample = sense(yaw)
            if not sample["on_floor"]:
                return "not_on_floor"
            lanes = [lane for lane in sample["lanes"] if lane["distance_cm"] >= 65]
        if not lanes:
            rear = sense((yaw + 360) % 360 - 180)
            for lane in rear["lanes"]:
                if lane["distance_cm"] >= 65:
                    lanes.append(lane | {"angle": (lane["angle"] % 360) - 180})
            if not lanes:
                return "no_supported_stride"

        def score(lane, yaw=yaw, x=x, y=y):
            ang = math.radians(yaw + lane["angle"])
            end = (x + 130 * math.cos(ang), y + 130 * math.sin(ang))
            return (
                min(200, lane["distance_cm"])
                - 0.55 * abs(lane["angle"])
                - 100 * sum(math.dist(end, v) < 115 for v in trail[-20:])
            )

        best = max(lanes, key=score)
        trail.append((x, y))
        if len(trail) > 8 and all(math.dist((x, y), v) < 320 for v in trail[-8:]):
            if dz > 140:
                r = ladder_step(session, yaw, mission.allow_build_ladder, built, dz)
                log.append(r)
                if r["state"] in ("built", "completed"):
                    built |= r["state"] == "built"
                    trail.clear()
                    continue
                return r["state"]
            return "route_blocked"
        # The stride validates the same lane again on the game thread. Re-sense
        # only an explicit pre-dispatch rejection, never an uncertain movement.
        try:
            stride = travel_step if mission.terrain_navigation else walk
            r = stride(
                session,
                (yaw + best["angle"] + 180) % 360 - 180,
                int(max(25, min(150, best["distance_cm"] - 25, horizontal))),
            )
        except RuntimeError as exc:
            if "Path sample changed" not in str(exc):
                raise
            log.append({"skill": "walk", "state": "path_changed"})
            continue
        log.append(
            {
                "skill": "walk",
                "state": r["state"],
                "displacement_cm": r["displacement_cm"],
            }
        )
        if r["state"] != "completed":
            return r["state"]
    return "step_budget_exhausted"


def construct(session, plan):
    look(session, plan.yaw, plan.pitch)
    select_recipe(session, plan.recipe)
    try:
        time.sleep(0.35)
        if plan.rotation_steps:
            rotate(session, plan.rotation_steps)
            time.sleep(0.25)
        for _ in range(2):
            h = preview()
            if h.get("recipe") != plan.recipe or not h.get("can_construct"):
                return {"state": "placement_blocked", "preview": h}
            result = place(session, plan.recipe, **h["position_cm"])
            if result["state"] != "adjust_ladder_height" or plan.finish_pitch is None:
                return result
            look(session, plan.yaw, plan.finish_pitch)
            time.sleep(0.3)
        return {"state": "placement_unconfirmed"}
    finally:
        close_build_gun(session)


def refresh_possession(session, mode, expected_id=None):
    epoch_scope.set(None)
    current = status()
    if (
        current["session"] != session
        or current["mode"] != mode
        or (expected_id and current["pawn"] != expected_id)
    ):
        raise RuntimeError("Possession changed unexpectedly")
    epoch_scope.set(current["epoch"])


def vehicle_leg(session, route, mission, log):
    pawn = status()
    on_foot = pawn["mode"] == "foot"
    vehicle = resolve(Target(kind="vehicle", id=route.vehicle_id)) if on_foot else pawn
    road = route.road
    outcome = "arrived"
    if route.terrain_to:
        try:
            points = terrain_points(vehicle["position_cm"], route.terrain_to.model_dump(), "vehicle")
            road = [Point.model_validate(p) for p in points]
        except ValueError as exc:
            log.append({"skill": "terrain_route", "state": "blocked", "detail": str(exc)})
            if on_foot:
                return "route_blocked"
            outcome = "route_blocked"
    if on_foot:
        result = travel(session, vehicle, mission.max_steps - len(log), mission, log)
        if result != "arrived":
            return result
        log.append(enter(session, route.vehicle_id))
        refresh_possession(session, "wheeled_vehicle", route.vehicle_id)
    try:
        for index, point in enumerate(road):
            stalled = 0
            while len(log) < mission.max_steps:
                pose = status()
                if pose["pawn"] != route.vehicle_id:
                    return "vehicle_changed"
                here = pose["position_cm"]
                dx, dy = point.x - here["x"], point.y - here["y"]
                distance = math.hypot(dx, dy)
                intermediate = route.terrain_to is not None and index < len(road) - 1
                if distance <= 360 and (intermediate or abs(point.z - here["z"]) < 350):
                    break
                pulse = call(
                    "drive",
                    session=session,
                    throttle=1,
                    steering=0,
                    brake=0,
                    seconds=3,
                    goal=point.model_dump(),
                )
                log.append(pulse)
                if pulse["state"] != "completed":
                    outcome = pulse["state"]
                    break
                stalled = stalled + 1 if pulse["displacement_cm"] < 20 else 0
                if stalled >= 4:
                    outcome = "vehicle_stalled"
                    break
            else:
                outcome = "step_budget_exhausted"
            if outcome != "arrived":
                break
    finally:
        # A normal coast after releasing throttle can continue past a waypoint.
        # Brake before handing control back, including a stalled/failed route.
        for _ in range(3):
            braking = drive(session, 0, brake=1, seconds=0.8)
            if braking["state"] != "completed":
                raise RuntimeError(f"Could not verify brake pulse: {braking}")
            if status()["speed_cm_s"] < 85:
                break
    if status()["speed_cm_s"] >= 150:
        return "still_braking"
    log.append(exit_vehicle(session))
    refresh_possession(session, "foot")
    return outcome


def progress(log):
    return {
        "steps": len(log),
        "last_actions": log[-4:],
        "effects": [
            r
            for r in log
            if r.get("state") in ("built", "collected") or r.get("attached")
        ],
    }


def run_mission(session, mission):
    log, completed = [], []
    with bridge() as client:
        token = client_scope.set(client)
        epoch_token = None
        try:
            world = status()
            in_route_vehicle = (
                mission.vehicle_route is not None
                and world["mode"] == "wheeled_vehicle"
                and world["pawn"] == mission.vehicle_route.vehicle_id
            )
            if (
                world["session"] != session
                or world["paused"]
                or (world["mode"] != "foot" and not in_route_vehicle)
            ):
                raise ValueError(
                    "Mission needs the named, running session on foot or in its specified wheeled vehicle"
                )
            epoch_token = epoch_scope.set(world["epoch"])
            if mission.vehicle_route:
                outcome = vehicle_leg(session, mission.vehicle_route, mission, log)
                if outcome != "arrived":
                    return {
                        "outcome": outcome,
                        **progress(log),
                        "pose": status(),
                    }
            goal = resolve(mission.destination, mission.pickup)
            targets = [resolve(w) for w in mission.waypoints] + [goal]
            source = None
            for index, target in enumerate(targets):
                outcome = travel(
                    session, target, mission.max_steps - len(log), mission, log
                )
                if outcome != "arrived":
                    break
                completed.append(target)
                if mission.pickup and index == len(mission.waypoints):
                    source = nearby_source(
                        goal, mission.pickup, mission.search_radius_cm
                    )
                    if source.get("id") != target.get("id"):
                        targets.append(source)
            else:
                if source:
                    receipt = take(
                        session, source["kind"], source["id"], mission.pickup
                    )
                    log.append(receipt)
                    outcome = (
                        "completed"
                        if receipt["state"] == "collected"
                        else receipt["state"]
                    )
                else:
                    outcome = "completed"
                if outcome == "completed" and mission.build:
                    receipt = construct(session, mission.build)
                    log.append(receipt)
                    outcome = (
                        "completed" if receipt["state"] == "built" else receipt["state"]
                    )
            return {
                "outcome": outcome,
                "destination": goal,
                "visited": completed,
                **progress(log),
                "pose": status(),
            }
        except (ValueError, RuntimeError, OSError) as exc:
            return {
                "outcome": "interrupted",
                "error": str(exc),
                "visited": completed,
                **progress(log),
            }
        finally:
            if epoch_token is not None:
                epoch_scope.reset(epoch_token)
            client_scope.reset(token)


@tool
def execute_mission(session: str, mission: Mission) -> dict[str, object]:
    """Execute a planner payload. Optionally drive a road route, visit waypoints, navigate/climb/build a ladder, collect a stack, then build. Supply a stable mission_id for retry-safe execution."""
    if not isinstance(mission, Mission):
        mission = Mission.model_validate(mission)
    if mission.mission_id is None:
        return run_mission(session, mission)
    location = (
        Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state"))
        / "satisfactory-control"
    )
    location.mkdir(parents=True, exist_ok=True)
    payload = mission.model_dump_json()

    with closing(sqlite3.connect(location / "missions.sqlite")) as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS missions (session TEXT, id TEXT, payload TEXT, result TEXT, PRIMARY KEY(session,id))"
        )
        with db:
            inserted = db.execute(
                "INSERT OR IGNORE INTO missions VALUES (?,?,?,NULL)",
                (session, mission.mission_id, payload),
            ).rowcount
        if not inserted:
            previous, result = db.execute(
                "SELECT payload,result FROM missions WHERE session=? AND id=?",
                (session, mission.mission_id),
            ).fetchone()
            if Mission.model_validate_json(previous) != mission:
                raise ValueError("mission_id was already used for a different payload")
            return (
                json.loads(result)
                if result
                else {
                    "outcome": "pending_or_uncertain",
                    "mission_id": mission.mission_id,
                }
            )
        try:
            result = run_mission(session, mission)
        except FileExistsError as exc:
            # Failed to enter the exclusive mailbox. No game request was published.
            if exc.filename and Path(exc.filename).name == ".controller.lock":
                with db:
                    db.execute(
                        "DELETE FROM missions WHERE session=? AND id=? AND result IS NULL",
                        (session, mission.mission_id),
                    )
            raise
        result["mission_id"] = mission.mission_id
        with db:
            db.execute(
                "UPDATE missions SET result=? WHERE session=? AND id=?",
                (json.dumps(result), session, mission.mission_id),
            )
        return result


def parse_order(text):
    match = re.fullmatch(
        r"(?:travel|go|walk) to (.+?)(?: and (?:pick up|collect|fetch) (.+))?[.!]?",
        text.strip().rstrip(".!"),
        re.IGNORECASE,
    )
    if not match:
        raise ValueError(
            "Use 'travel to <destination> and pick up <item>' or submit a mission payload"
        )
    dest, item = match.groups()
    dest = re.sub(r"^the ", "", dest, flags=re.IGNORECASE).strip()
    kinds = {
        "hub": "hub",
        "hub terminal": "hub",
        "space elevator": "elevator",
        "nearest storage": "storage",
        "nearest pickup": "pickup",
        "nearest ladder": "ladder",
        "nearest vehicle": "vehicle",
    }
    if dest.lower() in kinds:
        target = {"kind": kinds[dest.lower()]}
    elif dest.startswith("Build_Storage"):
        target = {"kind": "storage", "id": dest}
    else:
        coords = dest.split(",")
        if len(coords) != 3:
            raise ValueError(
                "Use the HUB, Space Elevator, nearest storage/pickup/ladder/vehicle, storage ID or x,y,z in cm"
            )
        target = dict(zip("xyz", map(float, coords)))
    return Mission(destination=target, pickup=item or "")


@tool
def run_order(
    session: str,
    instruction: str,
    allow_build_ladder: bool = False,
    max_steps: int = 64,
) -> dict[str, object]:
    """Translate 'travel to nearest storage and pick up Motor' to a mission and execute it."""
    mission = parse_order(instruction).model_dump()
    return execute_mission(
        session,
        Mission(
            **(
                mission
                | {"allow_build_ladder": allow_build_ladder, "max_steps": max_steps}
            )
        ),
    )
