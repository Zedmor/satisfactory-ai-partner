"""Run using the planner venv, for Matplotlib."""

import runpy
import unittest
from pathlib import Path

duty = runpy.run_path(str(Path(__file__).with_name("phase4-duty.py")))


class Reserve(unittest.TestCase):
    def setUp(self):
        self.rows = []
        for i in range(181):
            gens = {
                "Build_GeneratorGeoThermal_C_" + k: {"mw": v, "ready": True}
                for k, v in duty["GEO"].items()
            }
            gens.update(
                {
                    "Build_GeneratorCoal_C_" + str(j): {
                        "mw": 75,
                        "ready": True,
                        "input": {"Coal": 3, "Water": 10},
                    }
                    for j in range(22)
                }
            )
            self.rows.append(
                {
                    "play": 10 * i,
                    "at": 10 * i,
                    "grid": {
                        "AssociatedCircuits": [3],
                        "FuseTriggered": False,
                        "BatteryOutput": 0,
                        "BatteryPercent": 100,
                        "PowerConsumed": 2300,
                        "PowerCapacity": 2550,
                    },
                    "accelerator_limit": 600,
                    "c8": {"prod": True, "mw": 600},
                    "t2": {"prod": True},
                    "generators": gens,
                }
            )

    def test_operating_margin_does_not_prove_expansion(self):
        self.assertEqual(duty["qualify"](self.rows)["additionalFor20PercentMW"], 210)
        with self.assertRaises(ValueError):
            duty["qualify"](self.rows[:-1])

    def test_reject_discontinuity_or_discharge(self):
        bad = self.rows.pop(2)
        self.rows.pop(2)
        with self.assertRaises(ValueError):
            duty["qualify"](self.rows)
        self.rows[2:2] = [bad, bad | {"play": 30, "at": 30}]
        bad["grid"]["BatteryOutput"] = 1
        with self.assertRaisesRegex(ValueError, "Battery"):
            duty["qualify"](self.rows)

    def test_reject_empty_water(self):
        self.rows[15]["generators"]["Build_GeneratorCoal_C_2"]["input"]["Water"] = 0
        with self.assertRaisesRegex(ValueError, "Empty"):
            duty["qualify"](self.rows)
