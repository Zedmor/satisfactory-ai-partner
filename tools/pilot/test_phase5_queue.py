import tempfile
import unittest
from pathlib import Path

import foreman as f
import phase4_balance as runway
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

    def test_matter_docks_are_advisory_and_deduct_prior_payments(self):
        data = {
            "getSpaceElevator": [
                {
                    "ID": "Build_SpaceElevator_C_2147315430",
                    "CurrentPhase": [
                        {"ClassName": f"Desc_SpaceElevatorPart_{i}_C", "TotalCost": n}
                        for i, n in enumerate([1000, 1000, 200, 256], 9)
                    ],
                }
            ],
            "getSchematics": [
                {
                    "ID": "Schematic_9-1_C",
                    "Purchased": False,
                    "Cost": [
                        {"ClassName": k, "TotalCost": n, "RemainingCost": n}
                        for k, (_, _, n) in f.MATTER_STOCK.items()
                    ],
                }
            ],
            "getStorageInv": [
                {
                    "ID": "Build_StorageContainerMk2_C_" + dock,
                    "Inventory": [{"ClassName": k, "Amount": n}],
                }
                for k, (_, dock, n) in f.MATTER_STOCK.items()
            ],
            "getSessionInfo": {"SessionName": f.SESSION, "IsPaused": False},
        }
        item = data["getStorageInv"][2]["Inventory"][0]
        item["Amount"] = 240
        for row in data["getSpaceElevator"][0]["CurrentPhase"]:
            row.update(Name=row["ClassName"], RemainingCost=row["TotalCost"])
        report = {"lines": [{"site": "N3", "item": "Cooling System", "mean": 3.0}]}
        progress, lanes, stock, _ = runway.tier9_snapshot(data.__getitem__, report, {})
        self.assertEqual(progress["Desc_SpaceElevatorPart_9_C"], "0/1000")
        self.assertFalse(lanes)
        self.assertEqual(stock["Desc_CoolingSystem_C"]["produce"], 260)
        self.assertEqual(stock["Desc_CoolingSystem_C"]["rate"], 3.0)
        self.assertEqual(stock["Desc_ModularFrameFused_C"]["source"], "N2")
        data["getSchematics"][0]["Purchased"] = True
        self.assertFalse(runway.tier9_snapshot(data.__getitem__, report, {})[2])
        data["getSchematics"][0]["Purchased"] = False
        self.assertIn("Short 260 N3 coolers", f.matter_observation(data.__getitem__))
        data["getSchematics"][0]["Cost"][2]["RemainingCost"] = 200
        f.add(self.db, "p5-handover", "Tier 9", 1, "field", {"reason": "Inspect docks"})
        f.tick(self.db, data.__getitem__)
        row = f.get(self.db, "p5-handover")
        self.assertEqual(row["state"], "waiting")
        self.assertIn("240/200", row["note"])
        item["ClassName"] = "Wrong"
        with self.assertRaisesRegex(ValueError, "Inspect N3"):
            f.matter_observation(data.__getitem__)
        data["getSpaceElevator"][0]["CurrentPhase"].pop()
        with self.assertRaisesRegex(ValueError, "Phase 5"):
            f.matter_observation(data.__getitem__)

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
