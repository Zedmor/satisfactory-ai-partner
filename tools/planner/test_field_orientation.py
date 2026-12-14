"""Compare the planned footprint with the viewer's drawing-to-world transform."""
import unittest
from base import orient_block


class OrientationTest(unittest.TestCase):
    def setUp(self):
        self.site = dict(x=844, y=-700, fixed=True)
        self.hall = dict(facility={}, meta=dict(facility=dict(origin={}, world={})),
                         building=dict(length=104,width=40))

    def test_corner_and_centre(self):
        for yaw, cos, sin in ((-90,0,-1),(90,0,1),(180,-1,0)):
            with self.subTest(yaw=yaw):
                self.setUp()
                orient_block(self.hall,self.site,yaw)
                meta=self.hall["meta"]["facility"]
                self.assertEqual(meta["world"]["yaw"],-yaw)
                a,b=meta["origin"]["worldX"],meta["origin"]["worldY"]
                points=[(a+i*cos+j*sin,b+i*sin-j*cos)for i in (0,104)for j in (0,40)]
                x,y=zip(*points)
                self.assertEqual((sum(x)/4,sum(y)/4),(844,-700))
                self.assertEqual(self.hall["facility"]["worldPad"],
                                 dict(x0=min(x),x1=max(x),y0=min(y),y1=max(y)))

    def test_reject_invalid_or_anchored(self):
        with self.assertRaises(RuntimeError):
            orient_block(self.hall,self.site,45)
        self.hall["meta"]["facility"]["origin"]["anchored"]=True
        with self.assertRaises(RuntimeError):
            orient_block(self.hall,self.site,-90)
