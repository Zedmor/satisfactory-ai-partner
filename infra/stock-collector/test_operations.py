import unittest

import operations as op
import routing


class OperationsTests(unittest.TestCase):
    def test_variable_geothermal_power(self):
        r = dict(RegulatedDemandProd=0, ProductionCapacity=385, GeoMaxPower=600)
        self.assertEqual(op.measures("G5", r), ("Power", 385, 600, False))
        r["GeoMaxPower"] = 0
        self.assertEqual(op.measures("G4", r), ("Power", 0, 385, False))

    def test_mixed_east_plant(self):
        specs = [r for r in op.REGISTRY["machines"] if r["site"] == "O2B"]
        self.assertEqual(len(specs), 8)
        self.assertEqual(sum(r["item"] == "Plastic" for r in specs), 4)
        self.assertEqual(op.SITES["Build_StorageContainerMk2_C_2146310950"][0], "O2B")
        self.assertEqual(op.SITES["Build_StorageContainerMk1_C_2147417352"][0], "Propulsion")
        g = dict(RegulatedDemandProd=120, ProductionCapacity=166.67)
        self.assertEqual(op.measures("O2B", g), ("Power", 120, 166.67, False))
        r = dict(production=[dict(Name="Plastic", CurrentProd=15, MaxProd=20, Amount=1, MaxAmount=200)])
        self.assertEqual(op.measures("O2B", r), ("Plastic", 15, 20, False))

    def test_accelerator_and_dispatch(self):
        self.assertEqual([r["actor"] for r in op.REGISTRY["machines"] if r["site"]=="C8"],
                         ["Build_HadronCollider_C_2146913520"])
        self.assertEqual(op.SITES["Build_StorageContainerMk2_C_2146892724"],("C8","ST-101"))
        self.assertEqual(op.TARGETS["N3"]["Heat Sink"],2*op.TARGETS["N3"]["Cooling System"])

    def test_copper_sheet_line(self):
        rows = [m["item"] for m in op.REGISTRY["machines"] if m["site"] == "C5"]
        self.assertCountEqual(rows, ["Copper Ore"] + ["Copper Ingot"] * 4 + ["Copper Sheet"] * 6)
        self.assertEqual(op.SITES["Build_StorageContainerMk2_C_2147379979"], ("C5", "ST-102"))

    def test_turbo_motor_bay(self):
        t1 = [m for m in op.REGISTRY["machines"] if m["site"] == "T1"]
        self.assertEqual([m["item"] for m in t1], list(op.TARGETS["T1"]))
        self.assertEqual(op.SITES["Build_StorageContainerMk2_C_2147442579"], ("T1", "ST-105"))
        self.assertEqual(len(op.DOCKS["T1"]), 5)

    def test_north_cooling(self):
        lines = [m["item"] for m in op.REGISTRY["machines"] if m["site"] == "N3"]
        self.assertCountEqual(lines, op.TARGETS["N3"])
        self.assertEqual(sorted(tag for site, tag in op.SITES.values() if site == "N3"),
                         ["ST-101", "ST-102", "ST-104", "ST-106"])

    def test_survey(self):
        self.assertEqual(len(op.BAYS), 23)
        self.assertEqual(len({n for b in op.BAYS for n in b["bins"]}), 46)
        self.assertEqual(
            len({r["actor"] for r in op.REGISTRY["machines"]}),
            len(op.REGISTRY["machines"]),
        )
        self.assertEqual(routing.BAY["Desc_IronScrew_C"]["key"], "1A05")
        self.assertEqual(len(routing.SURVEY["centralSinks"]), 1)
        self.assertEqual(
            {r["sink"] for r in routing.SURVEY["disposal"]},
            set(routing.SURVEY["centralSinks"]),
        )

    def test_screw_pair(self):
        b = routing.BAY["Desc_IronScrew_C"]
        bins = {
            k: {
                "Slots": 48,
                "SlotsUsed": 1,
                "Inventory": [{"ClassName": b["code"], "Amount": 500}],
            }
            for k in b["bins"]
        }

        def result():
            row = next(t for t in op.bay_levels(bins) if t["bay"] == "1A05")
            return row["state"], row["qty"]

        self.assertEqual(result(), ("Low", 1000))
        bins[b["bins"][0]]["Inventory"][0]["ClassName"] = "Desc_Coal_C"
        self.assertEqual(result(), ("Mixed", None))
        bins.pop(b["bins"][0])
        self.assertEqual(result(), ("Missing", None))

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            op.by_id([{"ID": "a"}, {"ID": "a"}])

    def test_absent_equipment(self):
        results = list(op.products(list(op.machines({}))))
        self.assertTrue(results)
        for r in results:
            self.assertIsNone(r["actual"])
            self.assertEqual(r["state"], "Missing")

    def test_nitrogen(self):
        n = next(m for m in op.REGISTRY["machines"] if m["site"] == "N1")
        item = {
            "Name": n["item"],
            "Amount": 50,
            "MaxAmount": 50,
            "CurrentProd": 0,
            "MaxProd": 60,
        }
        row = {
            "IsPaused": False,
            "IsProducing": False,
            "production": [item],
            "PowerInfo": {"PowerConsumed": 0, "CircuitID": -1, "FuseTriggered": False},
            "location": dict.fromkeys("xyz", 0),
        }
        result = next(
            r for r in op.machines({n["actor"]: row}) if r["actor"] == n["actor"]
        )
        self.assertEqual(result["state"], "Output full")
