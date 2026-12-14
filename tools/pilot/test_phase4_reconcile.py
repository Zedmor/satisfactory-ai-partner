import unittest

import cooling_schedule
import phase4_reconcile as r


class Freight(unittest.TestCase):
    def test_handover_keeps_feedstock_but_detects_any_remaining_cargo(self):
        for lane in self.save["lanes"].values():
            lane.update(bin=0, belt=0, inlet=0)
        outputs = self.save["outputs"]
        for site in ("T1", "T2", "C7", "C8"):
            for k in outputs[site]:
                outputs[site][k] = 0
        outputs["C6"]["inlet"] = 500
        outputs["N3"]["bin"] = 250
        r.check_clear(self.save)
        for row, k in (
            (outputs["C7"], "feed"),
            (outputs["C8"], "north"),
            (outputs["T2"], "belt"),
            (self.save["lanes"]["T1cool"], "inlet"),
        ):
            row[k] = 1
            with self.assertRaises(ValueError):
                r.check_clear(self.save)
            row[k] = 0
        del self.save["lanes"]["T1cool"]
        with self.assertRaisesRegex(ValueError, "Missing freight"):
            r.check_clear(self.save)

    def test_schedule_from_verified_stock(self):
        checkpoint = {
            "play": 435039,
            "made": {"rockets": 174, "motors": 244},
            "lanes": {
                "T1cool": {"due": 240, "held": 24},
                "T2cool": {"due": 180, "held": 48},
                "T2turbo": {"held": 8},
            },
            "stock": {"T1": 2, "N3": 161},
        }
        base, _ = cooling_schedule.run(checkpoint=checkpoint)
        shifted, manifest = cooling_schedule.run(
            checkpoint=checkpoint, shift_end=441701
        )
        self.assertLess(shifted, base)
        for lane, floor in (("T1cool", 100), ("T2cool", 160)):
            lots = [(n, reserve) for _, k, n, reserve in manifest if k == lane]
            self.assertEqual(sum(n for n, _ in lots), checkpoint["lanes"][lane]["due"])
            self.assertGreaterEqual(min(v for _, v in lots), floor)
        checkpoint["lanes"]["T2cool"]["held"] += 1
        with self.assertRaises(ValueError):
            cooling_schedule.run(checkpoint=checkpoint)

    def setUp(self):
        dock = {"output": 0, "belt": 0, "bin": 0}
        self.save = {
            "hash": "sample",
            "play": 1,
            "segments": 112,
            "gas": [],
            "at": 1000,
            "paid": {
                f"Desc_SpaceElevatorPart_{i}_C": 500 if i < 8 else 0 for i in r.TARGET
            },
            "outputs": {
                site: dock.copy() for site in ("C6", "C7", "C8", "T1", "T2", "N2", "N3")
            },
            "lanes": {
                k: {"bin": v, "belt": 0, "inlet": 0} for k, v in r.INITIAL.items()
            },
        }
        out = self.save["outputs"]
        for k in ("C6", "C7"):
            out[k].update(feed=0, inlet=0)
        out["C7"]["inlet"] = 2
        out["C8"]["north"] = 1
        out["T2"].update(belt=1, north=1)
        for k, n in {
            "T1motor": 264,
            "T1radio": 132,
            "T1rubber": 1584,
            "T1cool": 264,
            "T2engine": 5,
            "T2cool": 6,
            "T2frame": 2,
            "T2turbo": 2,
            "C7radio": 6,
            "C7frame": 3,
        }.items():
            self.save["lanes"][k]["bin"] -= n
        self.event = (1000, "p4-cubes", "Released 20 to C7radio · lot total 20/160")

    def test_output_and_payment_are_separate(self):
        summary = r.reconcile(self.save, [(1001, *self.event[1:])])
        self.assertEqual(summary["paid"][8], 0)
        self.assertEqual(summary["paid"][9], 0)
        self.assertEqual(
            summary["made"], {"motors": 66, "rockets": 2, "pasta": 1, "cubes": 3}
        )

    def test_saved_shipment_is_counted_once(self):
        self.save["lanes"]["C7radio"]["belt"] = 20
        self.assertEqual(
            r.reconcile(self.save, [self.event])["lanes"]["C7radio"]["due"], 140
        )
        for rows in [
            [],
            [self.event, self.event],
            [(1000, "p4-rockets", self.event[2])],
        ]:
            with self.assertRaises(ValueError):
                r.reconcile(self.save, rows)

    def test_bad_measurement_does_not_pass(self):
        for n in [1, -1, 0.5]:
            self.save["lanes"]["T1motor"]["inlet"] = n
            with self.assertRaises(ValueError):
                r.reconcile(self.save, [])

    def test_duplicate_payment_and_missing_lane(self):
        key = "Desc_SpaceElevatorPart_9_C"
        self.save["paid"][key] = 1
        with self.assertRaises(ValueError):
            r.reconcile(self.save, [])
        self.save["paid"][key] = 0
        del self.save["lanes"]["T2turbo"]
        with self.assertRaises(ValueError):
            r.reconcile(self.save, [])
