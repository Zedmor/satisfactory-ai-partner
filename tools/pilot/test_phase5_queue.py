import tempfile
import unittest
from pathlib import Path

import foreman as f
import phase5_queue as campaign


class Staging(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = f.open_db(Path(folder.name))
        self.addCleanup(self.db.close)
        for key in ("p4-elevator", "p0-hazmat"):
            f.add(self.db, key, key, 5, "field", {"reason": "Awaiting evidence"})

    def test_preview_and_rollback(self):
        keys = campaign.stage(self.db)
        self.assertEqual(keys[-1], "p5-elevator")
        self.assertEqual(len(f.summary(self.db)), 2)
        f.add(
            self.db,
            "p5-servers",
            "Previous order",
            8,
            "field",
            {"reason": "Already exists"},
        )
        with self.assertRaisesRegex(ValueError, "Reconcile"):
            campaign.stage(self.db, True)
        self.assertEqual(len(f.summary(self.db)), 3)

    def test_gate_and_repeat(self):
        keys = campaign.stage(self.db, True)
        jobs = [j for j in f.board(self.db)["jobs"] if j["id"] in keys]
        self.assertEqual(len(jobs), len(campaign.WORK))
        self.assertTrue(
            all(j["note"].startswith("Needs ") and j["kind"] == "field" for j in jobs)
        )
        with self.assertRaisesRegex(ValueError, "Dependencies incomplete"):
            f.manage(
                self.db,
                "verify",
                ["p5-handover", "Cannot accept on the previous phase"],
            )
        f.manage(
            self.db, "verify", ["p4-elevator", "Test fixture only, launch was recorded"]
        )
        f.manage(self.db, "priority", ["p5-handover", "42"])
        self.assertEqual(campaign.stage(self.db, True), [])
        self.assertEqual(f.get(self.db, "p5-handover")["rank"], 42)
        ready = [
            j["id"]
            for j in f.board(self.db)["jobs"]
            if j["id"] in keys and not j["note"].startswith("Needs ")
        ]
        self.assertEqual(ready, ["p5-handover"])
