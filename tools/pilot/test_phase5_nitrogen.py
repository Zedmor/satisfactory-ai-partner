import unittest

from phase5_nitrogen import check, n


class NitrogenTest(unittest.TestCase):
    def setUp(self):
        self.save = {
            "play": 900,
            "at": 900,
            "gas": [
                {"node": 40, "site": "N2", "net": 15, "connected": 17, "clock": 0.52},
                {"node": 42, "site": "N3", "net": 48, "connected": 19, "clock": 0.5},
            ],
        }
        self.rows = [
            {
                "play": t + 1000,
                "at": t + 1000,
                "epoch": "one",
                "n2clock": {"actor": n.N2, "clock": 0.52, "pending": 0.52},
                "frames": 52,
                "cooling": 50,
                "n2active": True,
                "n3active": True,
                "trip": False,
                "discharge": 0,
                "battery": 100,
                "spare": 1500,
                "gas": 1200,
                "inlet": 45,
                "inputs": {"Nitrogen Gas": 44, "Heavy Modular Frame": 5},
                "feed": 500,
                "N2": 100 + t // 77,
                "N3": 200 + t // 20,
            }
            for t in range(0, 241, 10)
        ]

    def test_proof(self):
        result = check(self.rows, self.save)
        self.assertEqual((result["N2"], result["N3"]), (3, 12))

    def test_save(self):
        for field, value in [
            ("net", 48),
            ("node", 42),
            ("clock", 0.1),
            ("connected", 0),
        ]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                gas = [{**self.save["gas"][0], field: value}, self.save["gas"][1]]
                check(self.rows, {**self.save, "gas": gas})

    def test_continuity(self):
        for change in (
            {"frames": 10},
            {"epoch": "next"},
            {"discharge": 1},
            {"n3active": False},
            {"at": 1450},
            {"N3": 208},
            {"feed": 0},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                check([*self.rows[:-1], {**self.rows[-1], **change}], self.save)
        with self.assertRaises(ValueError):
            check(self.rows[:-1], self.save)
        with self.assertRaises(ValueError):
            check(self.rows, {**self.save, "play": 1100})
