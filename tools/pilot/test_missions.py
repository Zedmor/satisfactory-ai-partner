"""Regression tests for mission dispatch, destination selection and retry handling."""

import tempfile
import unittest
from unittest.mock import patch

from missions import Mission, execute_mission, parse_order
from pydantic import ValidationError


class MissionTests(unittest.TestCase):
    def test_order_selects_stock_and_preserves_item_name(self):
        order = parse_order("Travel to nearest storage and pick up Iron Plate.")
        self.assertEqual(order.destination.kind, "storage")
        self.assertEqual(order.pickup, "Iron Plate")

    def test_coordinates_and_invalid_destinations(self):
        self.assertEqual(parse_order("go to 10,-90,20").destination.y, -90)
        with self.assertRaises(ValueError):
            parse_order("travel to something undefined")
        with self.assertRaises(ValidationError):
            Mission(destination={"kind": "storage"}, max_steps=0)

    def test_retry_returns_receipt_without_repeating_transfer(self):
        mission = Mission(
            destination={"kind": "storage"}, mission_id="supply-run", pickup="Motor"
        )
        receipt = {"outcome": "completed", "effects": [{"added": 50}]}
        with (
            tempfile.TemporaryDirectory() as state,
            patch.dict("os.environ", XDG_STATE_HOME=state),
            patch("missions.run_mission", return_value=receipt) as run,
        ):
            self.assertEqual(
                execute_mission("test", mission), execute_mission("test", mission)
            )
            with self.assertRaises(ValueError):
                execute_mission("test", mission.model_copy(update={"pickup": "Wire"}))
            run.assert_called_once()

    def test_vehicle_route_accepts_exactly_one_route_source(self):
        base = {"destination": {"kind": "hub"}}
        point = {"x": 100, "y": 200, "z": 300}
        for source in ({"road": [point]}, {"terrain_to": point}):
            Mission(**base, vehicle_route={"vehicle_id": "tractor", **source})
        for source in ({}, {"road": [point], "terrain_to": point}):
            with self.assertRaises(ValidationError):
                Mission(**base, vehicle_route={"vehicle_id": "tractor", **source})

    def test_impossible_haul_discovered_before_player_approaches_tractor(self):
        from missions import vehicle_leg
        goal = {"x": 10000, "y": -30000, "z": 9300}
        mission = Mission(destination=goal, vehicle_route={"vehicle_id": "tractor", "terrain_to": goal})
        log = []
        with (patch("missions.status", return_value={"mode": "foot"}),
              patch("missions.resolve", return_value={"position_cm": goal}),
              patch("missions.terrain_points", side_effect=ValueError("no ground route")),
              patch("missions.travel") as travel, patch("missions.enter") as enter):
            self.assertEqual(vehicle_leg("test", mission.vehicle_route, mission, log), "route_blocked")
            travel.assert_not_called()
            enter.assert_not_called()
            self.assertEqual(log[-1]["detail"], "no ground route")

    def test_health_interrupt_ends_map_leg_without_retry(self):
        from missions import travel
        point = {"x": 3000, "y": 0, "z": 100}
        goal = {"kind": "point", "position_cm": point}
        pose = {"mode": "foot", "position_cm": {"x": 0, "y": 0, "z": 100}}
        mission = Mission(destination=point, terrain_navigation=True)
        with (patch("missions.status", return_value=pose),
              patch("missions.terrain_points", return_value=[point]),
              patch("missions.travel_step", return_value={"state": "health_loss"}) as step):
            self.assertEqual(travel("test", goal, 10, mission, []), "health_loss")
            step.assert_called_once_with("test", 0, 250)

    def test_exposure_blocks_route_and_legacy_approach(self):
        from missions import travel
        point = {"x": 2000, "y": 0, "z": 100}
        pose = {"mode": "foot", "in_radiation_zone": True, "radiation_clear": False}
        for terrain in (False, True):
            mission = Mission(destination=point, terrain_navigation=terrain)
            with patch("missions.status", return_value=pose):
                self.assertEqual(travel("test", {"position_cm": point}, 4, mission, []), "radiation_stop")

    def test_old_payload_keeps_its_receipt(self):
        import json
        import sqlite3
        from pathlib import Path

        mission = Mission(destination={"kind": "hub"}, mission_id="old")
        with (tempfile.TemporaryDirectory() as state,
              patch.dict("os.environ", XDG_STATE_HOME=state),
              patch("missions.run_mission", return_value={"outcome": "completed"}) as run):
            result = execute_mission("test", mission)
            with sqlite3.connect(Path(state) / "satisfactory-control/missions.sqlite") as db:
                previous = mission.model_dump(exclude={"terrain_navigation"})
                db.execute("UPDATE missions SET payload=?", (json.dumps(previous),))
            self.assertEqual(execute_mission("test", mission), result)
            run.assert_called_once()

    def test_interrupted_mission_is_not_reissued(self):
        mission = Mission(destination={"kind": "hub"}, mission_id="travel")
        with (
            tempfile.TemporaryDirectory() as state,
            patch.dict("os.environ", XDG_STATE_HOME=state),
            patch("missions.run_mission", side_effect=KeyboardInterrupt) as run,
        ):
            with self.assertRaises(KeyboardInterrupt):
                execute_mission("test", mission)
            self.assertEqual(
                execute_mission("test", mission)["outcome"], "pending_or_uncertain"
            )
            run.assert_called_once()


if __name__ == "__main__":
    unittest.main()
