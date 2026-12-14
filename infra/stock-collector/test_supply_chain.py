import unittest

from supply_chain import summarize


class FlowTests(unittest.TestCase):
    def setUp(self):
        self.data = {
            "/getFactory": [],
            "/getExtractor": [],
            "/getGenerators": [],
            "/getStorageInv": [],
            "/getPower": [
                {"AssociatedCircuits": [3], "PowerCapacity": 600},
                {"AssociatedCircuits": [12], "PowerCapacity": 0},
            ],
        }

    def machine(self, name, running, circuit=3):
        m = {
            "ID": name,
            "PowerInfo": {"CircuitID": circuit, "FuseTriggered": False},
            "IsPaused": False,
            "IsProducing": running,
            "InputInventory": [],
            "OutputInventory": [],
            "ingredients": [
                {
                    "Name": "Crude Oil",
                    "ClassName": "oil",
                    "Amount": 3,
                    "CurrentConsumed": 30 if running else 0,
                    "MaxConsumed": 30,
                }
            ],
            "production": [
                {
                    "Name": "Plastic",
                    "ClassName": "plastic",
                    "CurrentProd": 20 if running else 0,
                    "MaxProd": 20,
                },
                {"Name": "Heavy Oil Residue", "CurrentProd": 10 if running else 0},
            ],
        }
        self.data["/getFactory"].append(m)
        return m

    def test_powder_waits_for_unlock_then_uses_live_rate(self):
        m = self.machine("Build_ConstructorMk1_C_2147230559", False)
        m["ingredients"] = []
        m["production"] = [dict(Name="Unassigned", ClassName="Unassigned", CurrentProd=0, MaxProd=0)]
        line, = summarize(self.data.__getitem__)
        self.assertEqual((line["site"], line["item"], line["capacity"]), ("C6", "Copper Powder", 0))
        self.assertEqual(line["blocked"], {"Particle Enrichment": 1})
        m["IsProducing"] = True
        m["production"] = [dict(Name="Copper Powder",ClassName="Desc_CopperDust_C",CurrentProd=39,MaxProd=40)]
        line, = summarize(self.data.__getitem__)
        self.assertEqual((line["actual"], line["capacity"], line["active"]), (39, 40, 1))
        self.assertFalse(line["blocked"])

    def test_n3_satellite_uses_core_power(self):
        satellite = self.machine("Build_FrackingExtractor_C_2145993236", False, -1)
        satellite["ingredients"] = []
        satellite["production"] = [dict(Name="Water", ClassName="Desc_Water_C", Amount=50,
                                        MaxAmount=50, CurrentProd=0, MaxProd=30)]
        del satellite["OutputInventory"]
        self.data["/getExtractor"].append(self.data["/getFactory"].pop())
        self.machine("Build_Blender_C_2145915192", False, -1)
        lines = {r["item"]: r for r in summarize(self.data.__getitem__)}
        self.assertEqual(lines["Water"]["blocked"], {"Full": 1})
        self.assertEqual(lines["Plastic"]["blocked"], {"No power": 1})

    def test_g4_and_starter_power(self):
        self.data["/getGenerators"] = [{
            "ID": "Build_GeneratorFuel_C_2146591345",
            "Name": "Fuel-Powered Generator",
            "PowerInfo": {"CircuitID": 12, "FuseTriggered": False},
            "RegulatedDemandProd": 0, "ProductionCapacity": 250, "IsPaused": False,
        }]
        self.machine("Build_OilRefinery_C_2147191968", True, 12)
        self.data["/getPower"][1]["BatteryOutput"] = 12
        by_site = {r["site"]: r for r in summarize(self.data.__getitem__)}
        self.assertEqual(by_site["G4"]["inputs"], {"Fuel": [None, None]})
        self.assertEqual(by_site["G4"]["active"], 0)
        self.assertEqual(by_site["O2"]["active"], 1)
        self.data["/getPower"][1]["BatteryOutput"] = 0
        by_site = {r["site"]: r for r in summarize(self.data.__getitem__)}
        self.assertEqual(by_site["O2"]["blocked"], {"No power": 1})

    def test_coproduct_and_site_separation(self):
        self.machine("a", True)
        self.machine("b", False)
        self.machine("Build_OilRefinery_C_2147191968", False, 12)
        self.data["/getStorageInv"] = [
            {"Inventory": [{"Name": "Plastic", "Amount": 84}]}
        ]
        lines = {x["site"]: x for x in summarize(self.data.__getitem__)}
        self.assertEqual(set(lines), {"Legacy", "O2"})
        x = lines["Legacy"]
        self.assertEqual(
            (x["units"], x["active"], x["actual"], x["capacity"], x["storage"]),
            (2, 1, 20, 40, 84),
        )
        self.assertEqual(x["secondary"], {"Heavy Oil Residue": 10})
        self.assertEqual(x["inputs"], {"Crude Oil": [30, 60]})
        self.assertEqual(x["missing"], {"Crude Oil": 1})
        self.assertEqual(lines["O2"]["blocked"], {"No power": 1})
        self.assertFalse(lines["O2"]["missing"])

    def test_full_overrides_starvation_and_unconfigured_counts(self):
        self.machine("a", False)["OutputInventory"] = [
            {"Amount": 200, "MaxAmount": 200}
        ]
        self.machine("b", False).update(Name="Miner", production=[], ingredients=[])
        rows = summarize(self.data.__getitem__)
        self.assertEqual(
            {next(iter(x["blocked"])) for x in rows}, {"Full", "No recipe"}
        )
        self.assertEqual(sum(x["units"] for x in rows), 2)
        self.assertFalse(any(x["missing"] for x in rows))

    def test_completed_radio_batch_is_not_a_shortage(self):
        radio = self.machine("Build_ManufacturerMk1_C_2146645683", False)
        radio["production"][0]["Name"] = "Radio Control Unit"
        storage = {
            "ID": "Build_StorageContainerMk2_C_2146645565",
            "Inventory": [
                {
                    "ClassName": "Desc_ModularFrameLightweight_C",
                    "Name": "Radio Control Unit",
                    "Amount": 200,
                }
            ],
        }
        self.data["/getStorageInv"] = [storage]
        self.assertEqual(
            summarize(self.data.__getitem__)[0]["blocked"], {"Batch ready": 1}
        )
        storage["Inventory"][0]["Amount"] = 199
        self.assertEqual(summarize(self.data.__getitem__)[0]["blocked"], {"Input": 1})

    def test_duplicate_actor_is_rejected(self):
        self.machine("a", False)
        self.machine("a", True)
        with self.assertRaises(ValueError):
            summarize(self.data.__getitem__)
