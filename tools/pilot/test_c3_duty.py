import runpy
import unittest
from pathlib import Path

assess = runpy.run_path(Path(__file__).with_name("c3-duty.py"))["assess"]


class EasternDutyTest(unittest.TestCase):
    def setUp(self):
        self.rows = [
            dict(at=10*i, play=9*i, epoch="a", sent=4+4*(i//6), held=2-i//6,
                 heavyRate=1+i/10, reserveMW=100-i) for i in range(7)
        ]

    def test_only_new_deliveries_count(self):
        self.assertEqual(assess(self.rows), dict(playSeconds=54, delivered=4,
                         deltaStock=-1, minReserveMW=94, heavyRateLast=1.6))
        self.assertEqual(assess(self.rows[:1])['delivered'], 0)

    def test_gaps_and_resets_invalidate_results(self):
        for patch in (dict(epoch='b'), dict(sent=2), dict(play=9), dict(at=69)):
            with self.subTest(change=patch), self.assertRaises(ValueError):
                assess(self.rows[:3]+[{**self.rows[3], **patch}])
