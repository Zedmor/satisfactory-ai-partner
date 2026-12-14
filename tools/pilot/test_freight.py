"""Replay the recorded L2 trial when installed, reject partial or unrelated evidence."""
import json
import unittest
from freight import ROOT, verify


class FreightTrial(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        files = [ROOT / f"{name}.jsonl" for name in ("roundtrip", "return", "approach")]
        if not all(p.exists() for p in files):
            raise unittest.SkipTest("Local L2 trial receipts unavailable")
        cls.rows = [json.loads(s) for p in files for s in p.read_text().splitlines()]

    def test_hamburg(self):
        proof = verify(self.rows)
        self.assertEqual(proof["dock_to_dock_game_s"], 208)
        self.assertEqual(proof["min_spare_MW"], 422.1)

    def test_missing_unload(self):
        with self.assertRaises(ValueError):
            verify(self.rows[:-1])

    def test_second_shipment_wrong_wagon(self):
        with self.assertRaises(ValueError):
            verify([dict(row, cars=row["cars"][::-1]) if row["speed"]>5 else row for row in self.rows])

    def test_wrong_train_or_power_trip(self):
        for fault in (dict(fuse=True), dict(train="other"), dict(derailed=True)):
            with self.assertRaises(ValueError):
                verify([dict(self.rows[0], **fault), *self.rows[1:]])
