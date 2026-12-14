"""Construction substitutions must respect the available tech and flow."""
import unittest

from facility import Ctx


class BeltUpgradeTest(unittest.TestCase):
    def setUp(self):
        self.ctx = Ctx({}, {"belts": [
            {"tier": f"Mk{i}", "rate": r, "class": f"Belt{i}"}
            for i, r in enumerate([60, 120, 270, 480], 1)
        ]})

    def test_optional_upgrade(self):
        self.assertEqual(self.ctx.tier(120), "Mk2")
        self.ctx.upgrade_belts({"Mk2": "Mk4"})
        self.assertEqual([self.ctx.tier(r) for r in [60, 61, 120, 121, 480]],
                         ["Mk1", "Mk4", "Mk4", "Mk3", "Mk4"])
        self.ctx.upgrade_belts({})
        self.assertEqual(self.ctx.tier(61), "Mk2")

    def test_locked_and_slower_belts_rejected(self):
        for rule in [{"Mk2": "Mk5"}, {"Mk5": "Mk4"}, {"Mk2": "Mk1"},
                     {"Mk2": "Mk2"}, {"Mk2": []}, []]:
            with self.subTest(rule=rule), self.assertRaises(ValueError):
                self.ctx.upgrade_belts(rule)
        self.assertEqual(self.ctx.tier(120), "Mk2")
