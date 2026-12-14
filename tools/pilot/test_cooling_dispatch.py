import unittest

import foreman as f


class Dispatch(unittest.TestCase):
    def setUp(self):
        self.issued = {k: v[3] for k, v in f.P4_LANES.items()}
        self.issued.update(T1cool=520, T2cool=100)
        self.ledger = {"cursor": 0, "issued": self.issued}
        self.bins = {
            "Build_StorageContainerMk2_C_" + str(k): []
            for k in (2145915062, 2147442583, 2147123310)
        }
        self.n3 = {"Recipe": "Cooling System", "IsProducing": True, "ManuSpeed": 55}
        self.t1 = {"Recipe": "Turbo Motor", "ManuSpeed": 32, "InputInventory": []}
        self.t2 = {
            "Recipe": "Thermal Propulsion Rocket",
            "ManuSpeed": 60,
            "InputInventory": [],
        }
        self.units = {
            "Build_Blender_C_2145915192": self.n3,
            "Build_ManufacturerMk1_C_2147442669": self.t1,
            "Build_ManufacturerMk1_C_2147123396": self.t2,
        }

    def options(self, n):
        self.bins["Build_StorageContainerMk2_C_2145915062"] = [
            {"ClassName": "Desc_CoolingSystem_C", "Amount": n}
        ]
        return [
            (v["route"], v["quantity"])
            for v in f.lot_options(self.ledger, self.bins, self.units)
        ]

    def test_all_remaining_issues(self):
        for lane, qty, floor in [("T2cool", 50, 160)] + [
            ("T2cool", 30, 160),
            ("T1cool", 40, 100),
        ] * 10:
            for cursor in range(len(f.P4_LANES)):
                self.ledger["cursor"] = cursor
                self.assertEqual(self.options(floor + qty - 1), [])
                self.assertEqual(self.options(floor + qty), [(lane, qty)])
            self.issued[lane] += qty
        self.assertEqual(self.options(500), [])
        self.assertEqual(self.issued["T1cool"], 920)
        self.assertEqual(self.issued["T2cool"], 450)

    def test_full_rocket_dock_or_interrupted_cooling(self):
        self.issued["T2cool"] = 150
        self.bins["Build_StorageContainerMk2_C_2147123310"] = [
            {"ClassName": "Desc_CoolingSystem_C", "Amount": 5}
        ]
        self.assertEqual(self.options(160), [])
        self.assertEqual(self.options(190), [("T1cool", 40)])
        self.n3["IsProducing"] = False
        self.assertEqual(self.options(140), [("T1cool", 40)])

    def test_off_schedule_and_partial(self):
        self.issued["T2cool"] = 440
        self.assertEqual(f.lot_size("T2cool", self.ledger), 10)
        self.assertNotIn(("T2cool", 10), self.options(169))
        self.assertIn(("T2cool", 10), self.options(170))
