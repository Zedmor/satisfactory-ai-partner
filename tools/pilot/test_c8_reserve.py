import unittest

from c8_reserve import assess


class Reserve(unittest.TestCase):
    def setUp(self):
        self.rows = [
            {
                "at": t,
                "spare": 700 - (440 if t % 300 > 150 else 140),
                "trip": False,
                "discharge": 0,
                "battery": 100,
                "c8": {
                    "active": True,
                    "speed": 40,
                    "peak": 446,
                    "mw": 440 if t % 300 > 150 else 140,
                },
                "t2": {"active": True},
            }
            for t in range(0, 641, 4)
        ]
        self.params = {
            "now": 641,
            "remaining": 90,
            "powder": 1472,
            "rate": 40,
            "cubes": 3,
            "cube_rate": 0.25,
        }

    def check(self, **changes):
        return assess(self.rows, **(self.params | changes))

    def test_conservative_projection(self):
        result = self.check()
        self.assertEqual(result["resets"], 2)
        self.assertEqual(result["minimumProjected"], 220)
        self.assertEqual(result["after"], 400)

    def test_supply(self):
        for kw in [
            {"powder": 1471},
            {"rate": 39.49},
            {"cube_rate": 0.20},
            {"cubes": 2},
            {"remaining": 0},
        ]:
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                self.check(**kw)

    def test_outage(self):
        for kw in [
            {"trip": True},
            {"spare": 450},
            {"battery": 99},
            {"discharge": 1},
            {"t2": {"active": False}},
            {"c8": {"active": True, "speed": 42, "mw": 100, "peak": 446}},
        ]:
            old = self.rows[20]
            self.rows[20] = old | kw
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                self.check()
            self.rows[20] = old

    def test_observations(self):
        with self.assertRaises(ValueError):
            self.check(now=820)
        for r in self.rows[150:]:
            r["c8"]["mw"] = 440
        with self.assertRaisesRegex(ValueError, "transitions"):
            self.check()
        del self.rows[45:49]
        with self.assertRaisesRegex(ValueError, "gap"):
            self.check()
