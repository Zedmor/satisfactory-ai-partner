import runpy
import unittest
from pathlib import Path

report = runpy.run_path(Path(__file__).with_name("o2b-results.py"))
window, arrivals = report["window"], report["arrivals"]


class DutyWindowTest(unittest.TestCase):
    def setUp(self):
        self.rows = [
            {"play": i * 10, "at": 1000 + i * 10, "computers": 2, "shipped": 110}
            for i in range(8)
        ]

    def test_minute(self):
        self.assertEqual(window(self.rows[:7]), self.rows[:7])
        with self.assertRaises(ValueError):
            window(self.rows[:6])

    def test_duty_requires_full_bays_generation_and_a_pickup(self):
        rows = [
            {
                "play": i * 10,
                "at": i * 10,
                "epoch": "a",
                "computers": 2,
                "shipped": 110,
                "east": 8800,
                "eastPickup": 200,
                "central": [9600, 9600],
                "generated": [166.67] * 2,
                "running": [True] * 5,
                "plastic": 80,
                "fuel": 26.67,
                "battery": 100,
                "reserve": 500,
            }
            for i in range(61)
        ]
        rows[0]["eastPickup"] = 0
        report["qualify"](rows)
        for change in (
            {"central": [8000, 9600]},
            {"generated": [166.67, 0]},
            {"fuel": 20},
            {"eastPickup": 200},
            {"epoch": "b"},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                report["qualify"]([{**rows[0], **change}, *rows[1:]])

    def test_no_join_across_reload_or_gap(self):
        for changes in ({"play": 0}, {"at": 1100}, {"computers": 0}, {"shipped": 0}):
            with self.subTest(changes=changes):
                rows = self.rows.copy()
                rows[4] = {**rows[4], **changes}
                with self.assertRaises(ValueError):
                    window(rows)

    def test_old_readings_are_excluded(self):
        self.assertEqual(window([{"play": 0}] + self.rows), self.rows)

    def test_both_east_routes_but_never_west_or_sorter_twice(self):
        before = {"east": 8200, "shipped": 400, "eastPickup": 0, "westPickup": 0}
        after = {
            "east": 7880,
            "shipped": 600,
            "eastPickup": 200,
            "westPickup": 200,
            "sorter": {"quantity": 200},
        }
        self.assertEqual(arrivals(before, after), (200, 200, 80))
        with self.assertRaises(ValueError):
            arrivals(after, before)

    def test_collector_reset_and_upgrade_break_the_window(self):
        for changes in ({"epoch": "new"}, {"eastPickup": 1}, {"westPickup": 1}):
            rows = [dict(r, epoch="old", eastPickup=2, westPickup=2) for r in self.rows]
            rows[4].update(changes)
            with self.assertRaises(ValueError):
                window(rows)
        rows = self.rows.copy()
        rows[4] = dict(rows[4], eastPickup=0)
        with self.assertRaises(ValueError):
            window(rows)
