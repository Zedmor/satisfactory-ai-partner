import unittest
from research_receipt import verify


class ResearchReceiptTests(unittest.TestCase):
    def setUp(self):
        self.tech = dict(ID="L",Name="Logistics",Purchased=True,
                         Cost=[dict(ClassName="beam",TotalCost=400)],
                         Recipes=[dict(ID="belt",Name="Belt"),dict(ID="lift",Name="Lift")])
        self.recipes = {"belt", "lift"}
        self.rows = [dict(time=n,active="L",docked=True,left={"beam":left},
                          bag={"beam":left+15,"other":10})
                     for n,left in enumerate((400,300,0))]
        self.rows.append(dict(time=3,active=None,docked=False))

    def test_payment(self):
        self.assertEqual(verify(self.rows,self.tech,self.recipes)["debits"], {"beam":400})

    def test_all_recipes_must_unlock(self):
        with self.assertRaises(ValueError):
            verify(self.rows,self.tech,{"belt"})

    def test_unrelated_or_wrong_debit(self):
        for key in ("beam","other"):
            self.setUp()
            self.rows[1]["bag"][key]-=1
            with self.assertRaises(ValueError):
                verify(self.rows,self.tech,self.recipes)

    def test_dispatch_required(self):
        with self.assertRaises(ValueError):
            verify(self.rows[:-1],self.tech,self.recipes)

    def test_other_milestone_not_a_receipt(self):
        with self.assertRaisesRegex(ValueError, "No terminal readings"):
            verify(self.rows,dict(self.tech, ID="Schematic_8-1_C"),self.recipes)
