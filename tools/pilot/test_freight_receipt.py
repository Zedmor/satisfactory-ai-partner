import unittest
from freight_receipt import AL, CU, STOPS, TRAIN, verify, windows


def sample(units=38, refill=True):
    rows = []
    products = {k: 20 for k in AL.values()}
    hm, p1, mid = [1052, -848], [1312, 584], [1150, 100]
    def observe(pos, cargo=None, docks=None, speed=0, received=False):
        t=20*len(rows)
        rows.append(dict(game=t, time=t, train=TRAIN, derailed=False, fuse=False,
                         drive="SDLE_NoError", path="PDE_NoError", schedule=STOPS,
                         status="Self-Driving", docking="TDS_Docked" if pos!=mid else "None",
                         cars=cargo or [{},{}], docks=docks or [{},{},{},{}],
                         pos=pos, speed=speed, reserve=175,
                         hm={k:20 if received else 0 for k in AL},
                         machines={"sheet":{"in":{CU:30 if received and refill else 10}}}))
    copper={CU:units}
    for i in range(3):
        observe(hm, docks=[copper,{},{},{}], received=i>0)
        observe(hm, [copper,{}])
        observe(mid, [copper,{}], speed=-10)
        observe(p1, [copper,{}])
        observe(p1, docks=[{},{},products,copper])
        observe(p1, [{},products])
        observe(mid, [{},products], speed=10)
        observe(hm, [{},products])
        observe(hm, docks=[{},products,{},{}])
        observe(hm, received=True)
    return rows


class TestFreightReceipt(unittest.TestCase):
    def test_integrated(self):
        r=verify(sample())
        self.assertTrue(r["copperVerified"])
        self.assertEqual(r["copperUnits"],76)
        self.assertEqual(r["copperSeconds"],400)
        self.assertEqual(r["copperPerPlayMinute"],11.4)

    def test_do_not_count_initial_fill(self):
        self.assertFalse(verify(sample()[:20])["copperVerified"])
        self.assertFalse(verify(sample(30))["copperVerified"])
        self.assertFalse(verify(sample(refill=False))["copperVerified"])

    def test_no_false_receipt(self):
        for patch in ({"time":10000},{"train":"other"},{"speed":0},{"derailed":True},
                      {"cars":[{}, {CU:38}]},{"docks":[{"Coal":30},{},{},{}]}):
            rows=sample()
            rows[2].update(patch)
            with self.assertRaises(ValueError):
                verify(rows)
        rows=sample()
        rows[8]["docks"][1]={}
        with self.assertRaisesRegex(ValueError,"platform"):
            verify(rows)

    def test_do_not_join_across_gap(self):
        rows=sample()
        for r in rows[12:]:
            r["time"]+=60
        with self.assertRaisesRegex(ValueError,"Unobserved"):
            verify(rows)
        first, second=windows(rows)
        self.assertEqual(len(first),12)
        self.assertEqual(second[0],rows[14])
        self.assertFalse(verify(second)["copperVerified"])

    def test_drained_platform_requires_receiver_evidence(self):
        rows=sample()
        rows[4]["docks"][3]={}
        point=dict(time=90, chain="FGConveyorChainActor_2147082905", count=213, lead=0, tail=37)
        self.assertTrue(verify(rows,[point])["copperVerified"])
        for bad in ({"time":111},{"chain":"other"},{"tail":35},{"lead":-1}):
            with self.assertRaisesRegex(ValueError,"platform"):
                verify(rows,[{**point,**bad}])
