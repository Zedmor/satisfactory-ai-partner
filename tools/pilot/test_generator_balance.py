import unittest
from unittest.mock import patch

import generator_balance as b


class Balance(unittest.TestCase):
    def setUp(self):
        self.rows = {
            k: [100 * clock, 45 * clock, 10, 4, True, 0.5]
            for k, clock in b.TARGETS.items()
        }

    def result(self, gap=1):
        return b.summarize([(123, self.rows), (123 + gap, self.rows)], b.TARGETS)

    def test_supply_and_active_water(self):
        self.assertEqual(self.result()["mw"], [560, 560])
        self.assertAlmostEqual(sum(b.TARGETS[k] * 25 for k in b.COKE), 120)
        self.assertAlmostEqual(
            sum(v[1] for k, v in self.rows.items() if k not in b.COKE), 120
        )
        # CanStart can stay true while the unit has run out of water.
        self.rows[b.COKE[0]][1] = 0
        self.assertEqual(self.result()["mw"], [485, 485])
        self.assertEqual(self.result()["active"][b.COKE[0]], 0)

    def test_invalid_samples(self):
        for gap in (0, -1, 6):
            with self.assertRaises(ValueError):
                self.result(gap)
        row = self.rows[b.COKE[0]]
        for i, bad in ((0, 42), (1, 13), (1, -1), (2, -1), (3, -1), (5, 2)):
            old, row[i] = row[i], bad
            with self.assertRaises(ValueError):
                self.result()
            row[i] = old
        self.rows.pop(b.COKE[0])
        with self.assertRaises(ValueError):
            self.result()

    def test_wrong_unit_or_fuel(self):
        unit = {
            "ID": "Build_GeneratorCoal_C_" + b.COKE[0],
            "PowerInfo": {"CircuitID": 3, "FuseTriggered": False},
            "IsPaused": False,
            "DefaultProductionCapacity": 75,
            "Supplement": {"Name": "Water"},
            "FuelInventory": [{"Name": "Coal"}],
        }
        with patch.object(b, "fetch", return_value=[unit]):
            with self.assertRaisesRegex(ValueError, "fuel"):
                b.sample()
            unit["PowerInfo"]["CircuitID"] = 8
            with self.assertRaisesRegex(ValueError, "HUB"):
                b.sample()
        with (
            patch.object(b, "fetch", return_value=[]),
            self.assertRaisesRegex(ValueError, "Missing"),
        ):
            b.sample()
