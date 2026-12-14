"""Compact in-game Satisfactory actions shared by the project CLI and MCP server."""

import importlib.util
import json
import math
import os
import time
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from mcp.server.fastmcp import FastMCP

ROOT = Path(__file__).resolve().parents[2]
server = FastMCP("satisfactory-control")
commands = {}


def tool(fn):
    commands[fn.__name__] = fn
    server.tool()(fn)
    return fn


def bridge():
    default = ROOT.parent.parent / "satisfactory" / "tools"
    path = Path(os.getenv("SATISFACTORY_BRIDGE_TOOLS", default)) / "bridge_client.py"
    if not path.is_file():
        raise RuntimeError(
            "Set SATISFACTORY_BRIDGE_TOOLS to the SatisfactoryAgent tools directory"
        )
    spec = importlib.util.spec_from_file_location("factory_bridge", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.BridgeClient(
        os.getenv("SATISFACTORY_MAILBOX", module.DEFAULT_MAILBOX)
    )


client_scope = ContextVar("client_scope", default=None)
epoch_scope = ContextVar("epoch_scope", default=None)


@contextmanager
def connection():
    existing = client_scope.get()
    if existing is not None:
        yield existing
    else:
        with bridge() as client:
            yield client


def call(action, **params):
    if epoch_scope.get() is not None:
        params["expected_epoch"] = epoch_scope.get()
    with connection() as client:
        result = client.call("factoryControl", dict(action=action, **params))
        if result.get("state") not in ("moving", "running"):
            return result
        key = result["sequence"]
        deadline = time.monotonic() + 9
        while time.monotonic() < deadline:
            time.sleep(0.12)
            if action == "walk":
                result = client.call("pilotWalkStatus", {"sequence": key})
            else:
                result = client.call(
                    "factoryControl", {"action": "receipt", "sequence": key}
                )
            if result["state"] not in ("moving", "running"):
                return result
        raise TimeoutError(
            f"Outcome pending for {key}. Inspect the game before resubmitting."
        )


@tool
def status() -> dict[str, object]:
    """Read active session, possessed pawn, mode, pose, speed and ladder attachment."""
    return call("status")


@tool
def sense(yaw: float) -> dict[str, object]:
    """Sample seven walking lanes out to 3 m at a world yaw in degrees."""
    return call("sense", yaw=yaw)


@tool
def look(session: str, yaw: float, pitch: float = 0) -> dict[str, object]:
    """Aim in world degrees. Positive pitch looks up."""
    return call("look", session=session, yaw=yaw, pitch=pitch)


@tool
def walk(session: str, yaw: float, distance_cm: int = 130) -> dict[str, object]:
    """Walk a collision-checked 25–150 cm stride and measure displacement."""
    return call("walk", session=session, yaw=yaw, distance_cm=distance_cm)


@tool
def travel_step(session: str, yaw: float, distance_cm: int = 150) -> dict[str, object]:
    """Walk 25–250 cm on foot. Jump a surveyed low obstruction and verify landing."""
    return call("travel_step", session=session, yaw=yaw, distance_cm=distance_cm)


@tool
def follow_route(
    session: str, points_cm: str, timeout_s: int = 45, wait: bool = True
) -> dict[str, object]:
    """Walk one surveyed route locally. Supply JSON [[x,y,z],...] world cm, up to 120 m. Turn to stop."""
    pts = json.loads(points_cm)
    if not isinstance(pts, list) or not 1 <= len(pts) <= 24 or not 2 <= timeout_s <= 60:
        raise ValueError("Expected 1-24 points and a 2-60 second timeout")
    if any(
        not isinstance(pt, list)
        or len(pt) != 3
        or any(type(v) not in (float, int) or not -1e6 <= v <= 1e6 for v in pt)
        for pt in pts
    ):
        raise ValueError("Expected finite [x,y,z] in world cm")
    st = status()
    if (
        session != st["session"]
        or st["mode"] != "foot"
        or st["paused"]
        or st["on_ladder"]
        or st["speed_cm_s"] > 15
    ):
        raise ValueError("Start from rest on foot in the named running session")
    start = [st["position_cm"][k] for k in "xyz"]
    if sum(math.dist(a, b) for a, b in zip([start] + pts, pts)) > 12000:
        raise ValueError("Route exceeds 120 m")
    args = {
        "action": "follow_route",
        "session": session,
        "expected_epoch": st["epoch"],
        "timeout_s": timeout_s,
        "points": [dict(zip("xyz", pt)) for pt in pts],
    }
    with connection() as client:
        r = client.call("factoryControl", args)
    deadline = time.monotonic() + timeout_s + 3
    while wait and r.get("state") == "running" and time.monotonic() < deadline:
        time.sleep(0.65)
        try:
            r = route_status(r["sequence"])
        except FileExistsError:
            # A concurrent short status call owns the mailbox. Poll only the
            # original receipt on the next interval, never reissue movement.
            continue
    if wait:
        r["outcome"] = r["state"]
    return r


@tool
def route_status(sequence: str) -> dict[str, object]:
    """Read a route receipt by its sequence ID without keeping the game mailbox locked."""
    with connection() as client:
        return client.call(
            "factoryControl", {"action": "receipt", "sequence": sequence}
        )


@tool
def cancel_route(session: str, sequence: str) -> dict[str, object]:
    """Request a stop for this running route at the next frame."""
    return call("cancel_route", session=session, sequence=sequence)


@tool
def jump(session: str) -> dict[str, object]:
    """Jump once and measure the rise."""
    return call("jump", session=session)


@tool
def climb(
    session: str,
    yaw: float,
    seconds: float = 1.2,
    up: bool = True,
    height_cm: float = 0,
) -> dict[str, object]:
    """Face a nearby ladder, move to attach and climb. Check attachment and height."""
    return call(
        "climb", session=session, yaw=yaw, seconds=seconds, up=up, height_cm=height_cm
    )


@tool
def vehicles() -> dict[str, object]:
    """List loaded wheeled vehicles by distance with exact seat IDs."""
    return call("vehicles")


@tool
def enter(session: str, vehicle: str) -> dict[str, object]:
    """Enter a nearby unoccupied wheeled vehicle by exact ID."""
    return call("enter", session=session, vehicle=vehicle)


@tool
def drive(
    session: str,
    throttle: float,
    steering: float = 0,
    brake: float = 0,
    seconds: float = 1,
) -> dict[str, object]:
    """Apply throttle and steering (-1..1) and brake (0..1) for 0.1–3 s, then release."""
    return call(
        "drive",
        session=session,
        throttle=throttle,
        steering=steering,
        brake=brake,
        seconds=seconds,
    )


@tool
def exit_vehicle(session: str) -> dict[str, object]:
    """Exit the possessed wheeled vehicle when nearly stationary."""
    return call("exit", session=session)


@tool
def recipes(query: str = "") -> dict[str, object]:
    """Search unlocked build gun recipe IDs by substring."""
    return call("recipes", query=query)


@tool
def select_recipe(session: str, recipe: str) -> dict[str, object]:
    """Equip an unlocked recipe by exact ID."""
    return call("select", session=session, recipe=recipe)


@tool
def preview() -> dict[str, object]:
    """Inspect the build hologram, placement position, validity and disqualifiers."""
    return call("preview")


@tool
def rotate(session: str, steps: int) -> dict[str, object]:
    """Rotate the active build hologram by up to eight scroll steps."""
    return call("rotate", session=session, steps=steps)


@tool
def place(session: str, recipe: str, x: float, y: float, z: float) -> dict[str, object]:
    """Perform one build step at the observed hologram coordinates in cm. Check receipt."""
    return call("place", session=session, recipe=recipe, x=x, y=y, z=z)


@tool
def close_build_gun(session: str) -> dict[str, object]:
    """Put the build gun away."""
    return call("close", session=session)


@tool
def find_targets(
    kind: str, item: str = "", target: str = "", radius_cm: int = 1000000
) -> dict[str, object]:
    """Find loaded storage, pickup, hub, elevator, ladder or vehicle. Optional exact item display name or descriptor."""
    return call("find", kind=kind, item=item, target=target, radius_cm=radius_cm)


@tool
def take(session: str, kind: str, target: str, item: str) -> dict[str, object]:
    """Collect one loose pickup or move one storage stack into a free bag slot. Verify item count delta."""
    return call("take", session=session, kind=kind, target=target, item=item, reach=650)


@tool
def deposit(
    session: str,
    target: str,
    item: str,
    expected_bag: int,
    expected_stored: int,
    commit: bool = False,
) -> dict[str, object]:
    """Preview one backpack stack into a nearby storage slot. Set commit to move it with both current item totals checked."""
    return call(
        "deposit",
        session=session,
        target=target,
        item=item,
        expected_bag=expected_bag,
        expected_stored=expected_stored,
        commit=commit,
    )
