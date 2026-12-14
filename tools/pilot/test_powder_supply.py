import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

import foreman as f
import powder_supply as s


class TestCopper(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = f.open_db(Path(tmp.name))
        self.addCleanup(self.db.close)
        self.job = {"cap": 200, "staged": 100, "fed": 30}
        self.q = {
            "from": s.HUB,
            "to": s.LINE,
            "quantity": 30,
            "before": 66,
            "source": 252,
            "slot": 2,
        }

    def stored(self):
        return json.loads(
            self.db.execute("select v from settings where key=?", (s.KEY,)).fetchone()[
                0
            ]
        )

    def test_confirmed(self):
        q = self.q
        call = Mock(side_effect=[q, dict(q, moved=30, after=96)])
        s.move(self.db, self.job, call, "feed", 200)
        self.assertEqual(self.stored()["fed"], 60)
        self.assertEqual(call.call_args.kwargs["confirm"], "C6-feed")

    def test_held(self):
        q = self.q
        for bad in (dict(q, quantity=36), dict(q, source=210), dict(q, to="other")):
            with self.assertRaises(ValueError):
                s.move(self.db, self.job, Mock(return_value=bad), "feed", 200)
        call = Mock()
        s.move(self.db, dict(self.job, staged=200), call, "stage", 200)
        s.move(self.db, dict(self.job, fed=100), call, "feed", 200)
        call.assert_not_called()

    def test_changed(self):
        call = Mock(side_effect=[self.q, {"wait": "changed"}])
        s.move(self.db, self.job, call, "feed", 200)
        self.assertEqual(self.stored()["fed"], 30)
        self.assertIsNone(self.stored()["pending"])

    def test_timeout(self):
        call = Mock(side_effect=[self.q, TimeoutError()])
        with self.assertRaises(TimeoutError):
            s.move(self.db, self.job, call, "feed", 200)
        self.assertTrue(self.stored()["pending"])
        with self.assertRaises(ValueError):
            s.move(self.db, self.stored(), call, "feed", 200)
        self.assertEqual(call.call_count, 2)


class PowderStudy(unittest.TestCase):
    def test_concurrent_reserve_and_campaign_margin(self):
        from powder_study import assess

        rows = []
        for i in range(161):
            rows.append(
                {
                    "play": i * 4,
                    "at": i * 4,
                    "c6": True,
                    "c7": 0.25,
                    "rate": 50,
                    "trip": False,
                    "discharge": 0,
                    "battery": 100,
                    "spare": 900,
                    "ore": 4500,
                    "t2": {"active": True},
                    "c8": {
                        "active": True,
                        "speed": 42,
                        "peak": 476,
                        "mw": 470 if i % 70 > 32 else 130,
                        "stock": {"Copper Powder": 400, "Pressure Conversion Cube": 10},
                    },
                    "fed": 3 * i,
                    "staged": 200 + 3 * i,
                    "bay": 382,
                    "powder": 1000 + i,
                }
            )
        result = assess(rows, 70, 650)
        self.assertEqual(result["resets"], 2)
        self.assertEqual(result["after"], 720)
        for key, value in (
            ("bay", 381),
            ("trip", True),
            ("spare", 300),
            ("discharge", 1),
            ("at", 111),
        ):
            old = rows[5][key]
            rows[5][key] = value
            with self.assertRaises(ValueError):
                assess(rows, 70, 650)
            rows[5][key] = old
        with self.assertRaises(ValueError):
            assess(rows, 100, 650)
        with self.assertRaises(ValueError):
            assess(rows, 70, 900)
