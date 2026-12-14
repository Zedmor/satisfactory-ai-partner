import contextlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import foreman as f
import nitrogen_shift as n


class Shift(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = f.open_db(Path(tmp.name))
        self.addCleanup(self.db.close)
        self.row = {
            "play": 100,
            "frames": 10,
            "cooling": 55,
            "gas": 2400,
            "sinks": 100,
            "trip": False,
            "battery": 100,
            "discharge": 0,
            "spare": 800,
        }
        self.issued = {"T1cool": 520, "T2cool": 100}
        f.setting(self.db, n.KEY, json.dumps({"epoch": "abc", "start": 1}))
        f.setting(
            self.db, "phase4_lots", json.dumps({"epoch": "abc", "issued": self.issued})
        )

    def test_bounds(self):
        self.assertFalse(n.reason(1, self.row, self.issued))
        for change in [
            {"play": n.MINUTES * 60 + 1},
            {"frames": 67},
            {"gas": 899},
            {"sinks": 35},
            {"trip": True},
            {"spare": 149},
            {"battery": 98},
            {"discharge": 1},
        ]:
            self.assertTrue(n.reason(1, {**self.row, **change}, self.issued))
        self.assertEqual(
            n.reason(1, self.row, {"T1cool": 920, "T2cool": 450}), "order issued"
        )
        with self.assertRaises(ValueError):
            n.reason(101, self.row, self.issued)

    def exercise(self, receipt, epoch="abc"):
        self.row["gas"] = 800
        api = lambda name: {"IsPaused": False}
        st = {
            "session": f.SESSION,
            "paused": False,
            "epoch": epoch,
            "mode": "foot",
            "dead": False,
        }
        with (
            patch.object(n, "observe", return_value=self.row),
            patch("actions.bridge", return_value=contextlib.nullcontext()),
            patch("actions.status", return_value=st),
            patch(
                "actions.call",
                side_effect=[{"actor": n.N3, "clock": 0.55, "pending": 0.55}, receipt],
            ) as send,
        ):
            if epoch != "abc":
                self.assertIn("reload", n.service(self.db, api))
                send.assert_not_called()
                return
            if isinstance(receipt, Exception):
                with self.assertRaises(TimeoutError):
                    n.service(self.db, api)
                self.assertIn("receipt", n.service(self.db, api))
            else:
                n.service(self.db, api)
                n.service(self.db, api)
            self.assertEqual(send.call_count, 2)
            self.assertEqual(send.call_args.kwargs["mode"], "normal")

    def test_return_once(self):
        self.exercise({"actor": n.N3, "requested": 0.5})

    def test_uncertain(self):
        self.exercise(TimeoutError())

    def test_reload(self):
        self.exercise(None, "new")
