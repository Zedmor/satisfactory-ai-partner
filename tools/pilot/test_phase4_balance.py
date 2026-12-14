import unittest
from unittest.mock import MagicMock, patch

import phase4_balance as p


class Balance(unittest.TestCase):
    def setUp(self):
        self.ledger = {"issued": {k: 0 for k in p.f.P4_LANES}}
        self.stock = {}
        for name, (_, src, dst, *_) in p.f.P4_LANES.items():
            self.stock[
                "Build_StorageContainerMk"
                + ("1" if name == "T2engine" else "2")
                + "_C_"
                + str(src)
            ] = []
            self.stock["Build_StorageContainerMk2_C_" + str(dst)] = []
        self.stock["Build_StorageContainerMk1_C_2147417352"] = [
            {"ClassName": "Desc_SpaceElevatorPart_4_C", "Amount": 575}
        ]

    def test_read_race_never_reissues_a_load(self):
        db = MagicMock()
        with (
            patch.object(p.sqlite3, "connect", return_value=db),
            patch.object(p.time, "sleep"),
            patch.object(p, "read_snapshot") as read,
        ):
            read.side_effect = [p.TransferInProgress(), "stable"]
            self.assertEqual(p.snapshot(), "stable")
            self.assertEqual(read.call_count, 2)
            db.close.assert_called_once()
            read.reset_mock()
            read.side_effect = p.TransferInProgress()
            with self.assertRaises(p.TransferInProgress):
                p.snapshot()
            self.assertEqual(read.call_count, 4)

    def test_shared_dock_counted_once(self):
        self.stock["Build_StorageContainerMk2_C_2145915062"] = [
            {"ClassName": "Desc_CoolingSystem_C", "Amount": 204}
        ]
        self.ledger["issued"].update(T1cool=200)
        lanes, materials = p.balances(self.ledger, self.stock)
        self.assertEqual(
            materials["CoolingSystem"],
            {"stock": 204, "reserve": 160, "ordered": 1170, "produce": 1126},
        )
        self.assertEqual(lanes["T1cool"]["state"], "eligible")
        self.assertEqual(lanes["T2cool"]["state"], "stock")
        self.ledger["issued"].update(T2cool=450)
        lanes, materials = p.balances(self.ledger, self.stock)
        self.assertNotIn("T2cool", lanes)
        self.assertEqual(materials["CoolingSystem"]["reserve"], 100)

    def test_partial_final_lot_and_held_stock(self):
        self.ledger["issued"]["T2engine"] = 550
        self.stock["Build_StorageContainerMk1_C_2147417352"][0]["Amount"] = 25
        self.stock["Build_StorageContainerMk2_C_2147123308"] = [
            {"ClassName": "Desc_SpaceElevatorPart_4_C", "Amount": 6}
        ]
        lanes, _ = p.balances(self.ledger, self.stock)
        self.assertEqual(lanes["T2engine"]["next"], 25)
        self.assertEqual(lanes["T2engine"]["state"], "buffered")

    def test_bad_transfer_or_missing_engines(self):
        self.ledger["pending"] = {"route": "C7frame"}
        with self.assertRaisesRegex(ValueError, "unfinished"):
            p.balances(self.ledger, self.stock)
        self.ledger["pending"] = None
        self.stock["Build_StorageContainerMk1_C_2147417352"].clear()
        with self.assertRaisesRegex(ValueError, "engines"):
            p.balances(self.ledger, self.stock)

    def test_two_rocket_recipe(self):
        machines = {}
        for site, (key, name, n) in p.SITES.items():
            amount = 2 if site == "T2" else 1
            items = [
                {
                    "ClassName": "Desc_" + lane[0] + "_C",
                    "Amount": (lane[3] + p.INITIAL[k]) * amount // n,
                }
                for k, lane in p.f.P4_LANES.items()
                if k.startswith(site)
            ]
            machines[key] = {
                "Recipe": name,
                "ingredients": items,
                "production": [{"Name": name, "Amount": amount}],
            }
        p.audit_recipes(machines)
        machines[p.SITES["T2"][0]]["production"][0]["Amount"] = 1
        with self.assertRaisesRegex(ValueError, "T2"):
            p.audit_recipes(machines)
