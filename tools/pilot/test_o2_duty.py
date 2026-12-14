import runpy
import unittest
from pathlib import Path

assess = runpy.run_path(Path(__file__).with_name("o2-duty.py"))["assess"]


class DutyTest(unittest.TestCase):
    def setUp(self):
        self.rows = [
            dict(at=10*i, epoch="a", mw=250, demand=121, energy=12+i/4,
                 plastic=60, fuel=20, fuelInlet=5, shipped=80+10*i, computers=4+i)
            for i in range(7)
        ]

    def test_contiguous_output_and_receipts(self):
        self.assertEqual(assess(self.rows), dict(secondsAtTarget=60, batteryGain=1.5,
                                                 plasticSent=60, computersDispatched=6))

    def test_single_reading_never_proves_sustained_duty(self):
        self.assertEqual(assess(self.rows[-1:])["secondsAtTarget"],0)
        self.assertEqual(assess(self.rows[:1]+self.rows[4:])["secondsAtTarget"],20)

    def test_failure_resets_window(self):
        for changes in [dict(epoch="b"),dict(mw=125),dict(fuel=19),dict(fuelInlet=0),
                        dict(plastic=58),dict(demand=205)]:
            with self.subTest(changes=changes):
                rows=self.rows.copy()
                rows[3]={**rows[3],**changes}
                self.assertEqual(assess(rows)["secondsAtTarget"],20)

    def test_only_full_duty_counts_after_shard(self):
        rows=[{**r,"mw":333.33,"full":True,"plastic":80,"fuel":26.66} for r in self.rows]
        self.assertEqual(assess(rows)["secondsAtTarget"],60)
        for change in ({"mw":250},{"fuel":26.1},{"full":False},{"plastic":60}):
            trial=rows.copy()
            trial[3]={**trial[3],**change}
            self.assertEqual(assess(trial)["secondsAtTarget"],20)
