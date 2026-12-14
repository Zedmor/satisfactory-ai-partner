import contextlib
import io
import json
from pathlib import Path
import runpy
import tempfile
import unittest

here = Path(__file__).resolve().parent
radio_bill = runpy.run_path(str(here / "phase4-queue.py"))["radio_bill"]
verify = runpy.run_path(str(here / "south-test.py"))["verify"]


class FieldTests(unittest.TestCase):
    def test_hall_counts_all_repeated_tiles_and_frames(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertIsNone(radio_bill(root))
            for path, key, n in [("survey/stamps.json", "schedule", 16),
                                 ("production/F-R1/frame.json", "tiles", 8)]:
                dest = root / path
                dest.parent.mkdir(parents=True)
                plan = {key: [{"cost": {"beam": 2}} for _ in range(n)], "cost": {"beam": 2*n}}
                dest.write_text(json.dumps(plan))
            self.assertEqual(radio_bill(root), {"beam": 48})
            plan["cost"]["beam"] += 1
            dest.write_text(json.dumps(plan))
            with self.assertRaises(ValueError):
                radio_bill(root)

    def test_full_load_and_grid_interlocks(self):
        rows = [dict(at=i*5,clock=i,mw=[250]*3,stock=[5]*3,spare=130,battery=100,
                     auxMargin=13,trip=False,fuel=60,resin=45,demand=270,
                     crudeCapacity=276,crudeReported=262,crudeMin=40) for i in range(31)]
        with contextlib.redirect_stdout(io.StringIO()):
            verify(rows)
        for key, bad in (("mw",[250,0,250]), ("stock",[40,2,0]), ("spare",100),
                         ("fuel",55), ("trip", True), ("at",200), ("crudeMin",0)):
            with self.subTest(key=key), self.assertRaises(AssertionError):
                verify(rows[:15]+[{**rows[15],key:bad}]+rows[16:])
