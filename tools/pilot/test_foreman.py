import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import foreman as f


class QueueTests(unittest.TestCase):
    @staticmethod
    def tier9():
        return [
            {"ClassName": f"Desc_SpaceElevatorPart_{i}_C", "TotalCost": cost, "RemainingCost": cost}
            for i, cost in ((12, 256), (9, 1000), (11, 200), (10, 1000))
        ]

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = f.open_db(Path(tmp.name))
        self.addCleanup(self.db.close)
        self.db.execute("insert into settings values('paused','0')")
        self.data = {
            "getSessionInfo": {"SessionName": "test", "IsPaused": False},
            "getProdStats": [{"Name": "Concrete", "CurrentProd": 65}],
        }

    def tick(self):
        return f.tick(self.db, self.data.__getitem__)

    def test_powder_campaign_counts_only_the_designated_dock_and_inlet(self):
        stock = dict(ClassName="Desc_CopperDust_C", Amount=1100)
        self.data["getStorageInv"] = [
            dict(ID="Build_StorageContainerMk2_C_2147230557",Inventory=[stock]),
            dict(ID="other",Inventory=[dict(stock, Amount=10000)])]
        self.data["getSpaceElevator"] = [dict(CurrentPhase=[
            dict(ClassName=f.NORTH["p4-pasta"][0], RemainingCost=87, TotalCost=100)])]
        ok = f.powder_reserve(self.data.__getitem__, 373)
        self.assertIn("balance 437", ok)
        self.assertNotIn("fallback", ok)
        self.assertIn("40% fallback", f.powder_reserve(self.data.__getitem__, 335))

    def test_c8_does_not_bank_future_freight_before_first_draw(self):
        self.data["getStorageInv"] = [dict(ID="Build_StorageContainerMk2_C_2147230557", Inventory=[])]
        part = dict(ClassName=f.NORTH["p4-pasta"][0], RemainingCost=4, TotalCost=100)
        self.data["getSpaceElevator"] = [dict(CurrentPhase=[part])]
        case = f.powder_reserve(self.data.__getitem__, 700, supplied=True)
        self.assertIn("C6 alone 380", case)
        self.assertIn("47/min 464", case)
        self.assertIn("fallback", case)
        part["RemainingCost"] = 1
        case = f.powder_reserve(self.data.__getitem__, 600, supplied=True)
        self.assertIn("C6 alone 400", case)
        self.assertIn("47/min 400", case)
        self.assertNotIn("fallback", case)
        part["RemainingCost"] = 0
        self.assertIn("C6 alone 600", f.powder_reserve(self.data.__getitem__, 600, supplied=True))

    def test_polymer_start_is_observed_and_never_auto_accepted(self):
        grid = dict(AssociatedCircuits=[12], BatteryCapacity=100, BatteryPercent=12.4,
                    PowerConsumed=120, PowerProduction=250, FuseTriggered=False)
        self.data["getFactory"] = [
            dict(ID=f"Build_OilRefinery_C_{n}", Recipe="Plastic",
                 production=[dict(Name="Plastic",CurrentProd=15)])
            for n in (2147191968,2147191967,2147191943,2147191942)]
        self.data["getFactory"].append(dict(ID="Build_OilRefinery_C_2147191941", Recipe="Residual Fuel",
                                             production=[dict(Name="Fuel",CurrentProd=20)]))
        self.data["getGenerators"] = [dict(ID="Build_GeneratorFuel_C_2146591345",PowerInfo={"CircuitID":12})]
        self.data["getPower"] = [grid]
        complete, status = f.check("field", {"observe":"polymer","reason":"Audit"}, self.data.__getitem__)
        self.assertFalse(complete)
        self.assertIn("60.0/60",status)
        self.assertIn("20.00/20",status)
        self.data["getGenerators"][0]["PowerShards"] = 1
        ramp = f.polymer_observation(self.data.__getitem__)
        self.assertIn("60.0/80",ramp)
        self.assertIn("20.00/26.67",ramp)
        self.assertIn("12.4/100 MWh",status)
        grid["FuseTriggered"]=True
        self.assertIn("TRIPPED", f.polymer_observation(self.data.__getitem__))
        grid["AssociatedCircuits"].append(1)
        with self.assertRaisesRegex(ValueError,"isolation"):
            f.polymer_observation(self.data.__getitem__)

    def test_stability_distinguishes_peak_and_current_and_allows_other_work(self):
        f.stability_watch(self.db)
        f.stability_watch(self.db)
        self.data["getPower"]=[dict(CircuitGroupID=2,PowerCapacity=500,PowerConsumed=405,
                                    PowerMaxConsumed=720,FuseTriggered=False)]
        self.data["getProdStats"]=[dict(Name="Water",CurrentProd=110,CurrentConsumed=130)]
        f.add(self.db,"later","Check water",20,"rate",{"Water":100})
        self.tick()
        jobs=f.board(self.db)["jobs"]
        self.assertIn("C2 +95/-220",jobs[0]["note"])
        self.assertIn("Water -20.0",jobs[0]["note"])
        self.assertIn("110/100",jobs[1]["note"])

    def test_remote_stamps_fail_closed_and_use_local_price(self):
        req=dict(id="gate",name="HUB-Gate",pose=[12,24,40,90])
        params=dict(name="HUB-Gate",cost={"Cable":2},pose=req["pose"])
        with patch.object(f,"stamp_quote",return_value=(params,dict(fingerprint="test"))):
            self.assertEqual(f.remote_stamp(self.db,req)["fingerprint"],"test")
            self.assertFalse(f.get(self.db,"gate"))
            with self.assertRaises(ValueError):
                f.remote_stamp(self.db,dict(req,confirm="stale"))
            f.setting(self.db,"paused",1)
            with self.assertRaises(ValueError):
                f.remote_stamp(self.db,dict(req,confirm="test"))
            f.setting(self.db,"paused",0)
            f.remote_stamp(self.db,dict(req,confirm="test",cost={}))
            self.assertIn('"Cable": 2',f.get(self.db,"gate")["params"])
            with self.assertRaises(ValueError):
                f.remote_stamp(self.db,dict(req,id="another",confirm="test"))

    def test_fixed_freight_requires_authorized_active_session(self):
        st = dict(session="test", paused=False, mode="wheeled_vehicle",
                  vehicle_freight=True, epoch="test")
        self.assertTrue(f.freight_ready(st))
        for changes in (dict(session="other"), dict(paused=True), dict(epoch=""),
                        dict(vehicle_freight=False), dict(mode="other_pawn"),
                        dict(mode="foot", dead=True)):
            self.assertFalse(f.freight_ready(dict(st, **changes)))
        self.assertFalse(f.freight_ready(dict(mode="wheeled_vehicle", session="test",
                                             paused=False, epoch="old")))
        self.assertTrue(f.freight_ready(dict(st, mode="foot", dead=False)))

    def test_final_generators_use_existing_rods_and_in_flight_receipts(self):
        rod = "Desc_ElectromagneticControlRod_C"
        stator = "Desc_Stator_C"
        product = f.NORTH["p4-mfg"][0]
        control = dict(Recipe="Electromagnetic Control Rod", OutputInventory=[], IsProducing=False)
        generator = dict(Recipe="Magnetic Field Generator", OutputInventory=[], IsProducing=True,
                         InputInventory=[dict(ClassName=rod, Amount=4)])
        machines = {"Build_AssemblerMk1_C_2146587642":generator,"Build_AssemblerMk1_C_2146587643":control}
        bins = {"Build_StorageContainerMk2_C_2146587385":[dict(ClassName=product,Amount=2)]}
        f.setting(self.db, "north_freight", '{"job":"p4-mfg","target":490}')
        # 12 owed, 2 dispatched and 2 stored. Four pairs left, two pairs of rods on hand.
        budget = f.magnet_budget(self.db, 12, machines, bins)
        self.assertEqual(budget["Desc_SpaceElevatorPart_2_C"],20)
        self.assertEqual(budget[stator],3)
        generator["IsProducing"] = False
        self.assertEqual(f.magnet_budget(self.db,12,machines,bins)[stator],6)
        control["OutputInventory"] = [dict(ClassName=rod,Amount=4)]
        self.assertEqual(f.magnet_budget(self.db,12,machines,bins)[stator],0)
        self.assertEqual(sum(f.magnet_budget(self.db,0,machines,bins).values()),0)

    def test_generator_reserve_and_uncertain_input_receipt(self):
        import contextlib
        part = dict(ClassName=f.NORTH["p4-mfg"][0], TotalCost=500, RemainingCost=420)
        self.data["getSpaceElevator"] = [dict(CurrentPhase=[part])]
        a, b = "Build_AssemblerMk1_C_214", "Build_StorageContainerMk2_C_214"
        self.data["getFactory"] = [dict(ID=a+"7122116",InputInventory=[dict(ClassName="Desc_Stator_C",Amount=7)]),
                                   dict(ID=a+"6587643",InputInventory=[])]
        self.data["getStorageInv"] = [dict(ID=b+"7267363",Inventory=[dict(ClassName="Desc_Motor_C",Amount=800)]),
                                      dict(ID=b+"6587527",Inventory=[])]
        status=dict(session="test",paused=False,mode="foot",dead=False,epoch="test")
        speed=dict(pending=.1,current=.1)
        pre=dict(source=a+"7122116", destination=b+"6587527", quantity=3,available=7, before=0,slot=1,item="Desc_Stator_C")
        def run():
            return f.service_magnets(self.db,self.data.__getitem__)
        with patch("actions.bridge",return_value=contextlib.nullcontext()), patch("actions.status",return_value=status), \
             patch("actions.call",side_effect=[speed,dict(pre,available=6),speed,pre,TimeoutError()]) as call:
            f.setting(self.db,"paused",1)
            self.assertFalse(run())
            call.assert_not_called()
            f.setting(self.db,"paused",0)
            with self.assertRaises(ValueError):
                run()
            with self.assertRaises(TimeoutError):
                run()
            self.assertIn("Review",run())
            self.assertEqual(call.call_count,5)

    def test_engine_stock_power_hold_and_receipt(self):
        import contextlib
        import json
        f.setting(self.db,"engine_stage",json.dumps({"stored":100}))
        phase = dict(ClassName="Desc_SpaceElevatorPart_8_C",TotalCost=250,RemainingCost=250)
        self.data["getSpaceElevator"]=[dict(CurrentPhase=[phase])]
        def cargo(n):
            return [dict(ClassName=f.ENGINE_ITEM,Amount=n)]
        grid=dict(AssociatedCircuits=[8],FuseTriggered=False,BatteryPercent=100,
                  BatteryOutput=0,PowerCapacity=517.5,PowerConsumed=400)
        self.data["getPower"]=[grid]
        stock=dict(ID=f.ENGINE_DOCK,Inventory=cargo(100))
        self.data["getStorageInv"]=[stock,dict(ID="Build_StorageContainerMk2_C_2147267363",
            Inventory=[dict(ClassName="Desc_Motor_C",Amount=700)]),
            dict(ID="Build_StorageContainerMk2_C_2147267616",Inventory=[dict(ClassName="Desc_Rubber_C",Amount=800)])]
        self.data["getFactory"]=[dict(ID="Build_ManufacturerMk1_C_"+side,Recipe="Modular Engine",
            PowerInfo=dict(CircuitID=8),OutputInventory=cargo(50),production=[dict(CurrentProd=.5)])
            for side in f.ENGINE_LINES]
        status=dict(session="test",paused=False,mode="wheeled_vehicle",vehicle_freight=True,epoch="live")
        pre=dict(source=self.data["getFactory"][0]["ID"],destination=f.ENGINE_DOCK,item=f.ENGINE_ITEM,
                 slot=2,quantity=50,current=.5,pending=.5,before=100)
        def run():
            return f.stage_engines(self.db,self.data.__getitem__)
        with patch("actions.bridge",return_value=contextlib.nullcontext()),patch("actions.status",return_value=status), \
                patch("actions.call",side_effect=[pre,dict(pre,moved=50),dict(pre,before=150),TimeoutError()]) as call:
            self.assertIn("reserve",run())
            grid["PowerConsumed"]=340
            stock["Inventory"]=cargo(50)
            self.assertIn("receipt",run())
            call.assert_not_called()
            stock["Inventory"]=cargo(100)
            self.assertIn("150/625",run())
            self.assertIn("receipt",run())
            stock["Inventory"]=cargo(150)
            with self.assertRaises(TimeoutError):
                run()
            self.assertIn("Inspect",run())
            self.assertEqual(call.call_count,4)

    def test_elevator_ledger_holds_retry_after_lost_receipt(self):
        import contextlib
        code="Desc_SpaceElevatorPart_7_C"
        balance=dict(ClassName=code,TotalCost=500,RemainingCost=495)
        self.data["getSpaceElevator"]=[dict(ID="Build_SpaceElevator_C_2147315430",CurrentPhase=[balance])]
        self.data["getStorageInv"]=[
            dict(ID="Build_StorageContainerMk2_C_2146587386",Inventory=[dict(ClassName=code,Amount=2)]),
            dict(ID="Build_StorageContainerMk1_C_2146461260",Inventory=[])]
        def run():
            return f.dispatch_north(self.db,self.data.__getitem__)
        status=dict(session="test",paused=False,mode="foot",dead=False,epoch="test")
        changed = dict(wait="changed", moved=0)
        with patch("actions.bridge",return_value=contextlib.nullcontext()), patch("actions.status",return_value=status), \
             patch("actions.call",side_effect=[changed, dict(source=2,quantity=2), changed]):
            self.assertEqual(run(), "Recheck north stock")
            self.assertEqual(run(), "Recheck north stock")
            self.assertIsNone(self.db.execute("select v from settings where key='north_freight'").fetchone())
        with patch("actions.bridge",return_value=contextlib.nullcontext()), patch("actions.status",return_value=status), \
             patch("actions.call",side_effect=[dict(source=2,quantity=2),TimeoutError()]) as call:
            with self.assertRaises(TimeoutError):
                run()
            self.assertIn("awaiting elevator",run())
            balance["RemainingCost"]=494
            self.assertIn("awaiting elevator",run())
            balance["RemainingCost"]=493
            self.assertIn("accepted",run())
            balance["RemainingCost"]=496
            with self.assertRaisesRegex(ValueError,"Earlier save"):
                run()
            balance["RemainingCost"]=1
            with self.assertRaisesRegex(ValueError,"Split final"):
                run()
            self.assertEqual(call.call_count,2)

    def test_lot_reserves_and_balance(self):
        ledger=dict(cursor=0,issued={key:spec[3] for key,spec in f.P4_LANES.items()})
        ledger['issued']['T1cool']=900
        src='Build_StorageContainerMk2_C_2145915062'
        dst='Build_StorageContainerMk2_C_2147442583'
        bins={src:[dict(ClassName="Desc_CoolingSystem_C",Amount=119)],dst:[]}
        self.assertFalse(list(f.lot_options(ledger,bins)))
        bins[src][0]["Amount"]=120
        route,=f.lot_options(ledger,bins)
        self.assertEqual(route['quantity'],20)
        bins[dst]=[dict(ClassName="Desc_CoolingSystem_C",Amount=1)]
        self.assertFalse(list(f.lot_options(ledger,bins)))
        bins[dst]=[dict(ClassName="Desc_Cement_C",Amount=1)]
        with self.assertRaisesRegex(ValueError,"Mixed dock"):
            list(f.lot_options(ledger,bins))

    def test_cooling_wait_releases_t2_without_spending_reserves(self):
        ledger=dict(cursor=0,issued={k:v[3] for k,v in f.P4_LANES.items()})
        ledger["issued"].update(T1cool=440,T2cool=0)
        def qty(n):
            return dict(ClassName="Desc_CoolingSystem_C",Amount=n)
        dock=qty(140)
        t1,t2=qty(100),qty(84)
        bins={"Build_StorageContainerMk2_C_2145915062":[dock],
              "Build_StorageContainerMk2_C_2147442583":[],"Build_StorageContainerMk2_C_2147123310":[]}
        n3=dict(Recipe="Cooling System",IsProducing=True,ManuSpeed=50)
        machines={"Build_Blender_C_2145915192":n3,
                  "Build_ManufacturerMk1_C_2147442669":dict(Recipe="Turbo Motor",ManuSpeed=60,InputInventory=[t1]),
                  "Build_ManufacturerMk1_C_2147123396":dict(Recipe="Thermal Propulsion Rocket",InputInventory=[t2])}
        def routes():
            return [(v["route"],v["quantity"]) for v in f.lot_options(ledger,bins,machines)]
        self.assertEqual(routes(),[])
        n3["IsProducing"]=False
        self.assertEqual(routes(),[("T1cool",40)])
        n3["IsProducing"]=True
        t1["Amount"]=80
        self.assertEqual(routes(),[("T1cool",40)])
        t1["Amount"]=44
        dock["Amount"]=209
        self.assertEqual(routes(),[])
        dock["Amount"]=210
        self.assertEqual(routes(),[("T2cool",50)])
        dock["Amount"]=160
        bins["Build_StorageContainerMk2_C_2147123310"]=[qty(50)]
        self.assertEqual(routes(),[("T1cool",40)])
        bins["Build_StorageContainerMk2_C_2147123310"]=[]
        t1["Amount"]=100
        ledger["issued"]["T2cool"]=450
        self.assertEqual(routes(),[("T1cool",40)])

    def test_cube_radio_priority_and_release(self):
        ledger=dict(cursor=0,issued={k:v[3] for k,v in f.P4_LANES.items()})
        ledger["issued"].update(T1radio=280,C7radio=40)
        def qty(n):
            return dict(ClassName="Desc_ModularFrameLightweight_C",Amount=n)
        dock,t1,c7=qty(50),qty(30),qty(6)
        bins={"Build_StorageContainerMk2_C_2146645565":[dock],
              "Build_StorageContainerMk2_C_2147442581":[],"Build_StorageContainerMk2_C_2146979625":[]}
        r1=dict(Recipe="Radio Control Unit",IsProducing=True,production=[dict(CurrentProd=2)])
        machines={"Build_ManufacturerMk1_C_2146645683":r1,
                  "Build_ManufacturerMk1_C_2147442669":dict(Recipe="Turbo Motor",ManuSpeed=32,InputInventory=[t1]),
                  "Build_AssemblerMk1_C_2146979627":dict(Recipe="Pressure Conversion Cube",InputInventory=[c7])}
        def routes():
            return [v["route"] for v in f.lot_options(ledger,bins,machines)]
        self.assertEqual(routes(),[])
        r1["IsProducing"]=False
        self.assertEqual(routes(),["T1radio"])
        r1["IsProducing"]=True
        t1["Amount"]=28
        self.assertEqual(routes(),["T1radio"])
        t1["Amount"]=50
        c7["Amount"]=18
        self.assertEqual(routes(),["T1radio"])
        c7["Amount"]=16
        dock["Amount"]=70
        self.assertEqual(routes(),["C7radio"])
        dock["Amount"]=50
        bins["Build_StorageContainerMk2_C_2146979625"]=[qty(20)]
        self.assertEqual(routes(),["T1radio"])
        bins["Build_StorageContainerMk2_C_2146979625"]=[]
        ledger["issued"]["C7radio"]=160
        self.assertEqual(routes(),["T1radio"])

    def test_lot_timeout_blocks_automatic_retry(self):
        import json, contextlib
        st=dict(session="test",paused=False,mode="foot",dead=False,epoch="test")
        data=self.data
        data["getSessionInfo"]["TotalPlayDuration"]=723
        data["getSpaceElevator"]=[dict(ID="Build_SpaceElevator_C_2147315430", CurrentPhase=[
            dict(ClassName=f.NORTH["p4-rockets"][0],TotalCost=250,RemainingCost=248)])]
        data["getPower"]=[dict(AssociatedCircuits=[3], FuseTriggered=False,BatteryPercent=100,
                               PowerCapacity=3500,PowerConsumed=2500)]
        data["getFactory"]=[]
        data["getStorageInv"]=[
            dict(ID="Build_StorageContainerMk2_C_2147442579", Inventory=[dict(ClassName="Desc_MotorLightweight_C",Amount=4)]),
            dict(ID="Build_StorageContainerMk2_C_2147123307", Inventory=[])]
        ledger=dict(cursor=0,play=700,issued=dict.fromkeys(f.P4_LANES,0),epoch="test")
        f.setting(self.db,"phase4_lots",json.dumps(ledger))
        quote=dict(slot=0,quantity=2,buffer=0,source=4)
        with patch("actions.bridge",return_value=contextlib.nullcontext()), patch("actions.status",return_value=st), \
             patch.object(f,"get",return_value=dict(state="waiting")), \
             patch("actions.call",side_effect=[quote,TimeoutError()]) as send:
            with self.assertRaises(TimeoutError):
                f.service_lots(self.db,data.__getitem__)
            self.assertIn("outstanding",f.service_lots(self.db,data.__getitem__))
            self.assertEqual(send.call_count,2)

    def test_rocket_and_pasta_follow_different_totals_on_one_dock(self):
        import contextlib
        a, b = "p4-rockets", "p4-pasta"
        targets = [dict(ClassName=f.NORTH[key][0], TotalCost=limit, RemainingCost=2)
                   for key,limit in [(a,250),(b,100)]]
        self.data["getSpaceElevator"] = [dict(ID="Build_SpaceElevator_C_2147315430", CurrentPhase=targets)]
        self.data["getStorageInv"] = [
            dict(ID="Build_StorageContainerMk2_C_"+f.NORTH[key][1],
                 Inventory=[dict(ClassName=f.NORTH[key][0], Amount=2)]) for key in [a,b]]
        self.data["getStorageInv"].append(dict(ID="Build_StorageContainerMk1_C_2146461260", Inventory=[]))
        def run(job):
            return f.dispatch_north(self.db,self.data.__getitem__,job)
        status=dict(session="test",paused=False,mode="foot",dead=False,epoch="test")
        with patch("actions.bridge",return_value=contextlib.nullcontext()), patch("actions.status",return_value=status), \
             patch("actions.call",side_effect=[dict(source=2,quantity=2),dict(moved=2)]*2) as send:
            self.assertIn("loaded 2 rockets",run(a))
            self.assertIn("awaiting rockets",run(b))
            targets[0]["RemainingCost"]=0
            self.assertIn("250/250",run(a))
            self.assertIn("loaded 2 pasta",run(b))
            self.assertIn("awaiting pasta",run(a))
            targets[1]["RemainingCost"]=0
            self.assertIn("100/100",run(b))
            targets[1]["RemainingCost"]=1
            with self.assertRaisesRegex(ValueError,"Earlier save"):
                run(a)
            self.assertEqual(send.call_count,4)

    def test_north_shared_dock_waits_for_correct_ledger(self):
        import contextlib
        import json
        ads, magnet = (f.NORTH[k][0] for k in ("p4-ads", "p4-mfg"))
        a = dict(ClassName=ads,TotalCost=500,RemainingCost=455)
        b = dict(ClassName=magnet,TotalCost=500,RemainingCost=500)
        self.data["getSpaceElevator"] = [dict(ID="Build_SpaceElevator_C_2147315430", CurrentPhase=[a,b])]
        self.data["getStorageInv"] = [
            dict(ID="Build_StorageContainerMk2_C_2146587385",Inventory=[dict(ClassName=magnet,Amount=2)]),
            dict(ID="Build_StorageContainerMk1_C_2146461260",Inventory=[])]
        f.setting(self.db, "north_freight",json.dumps(dict(before=45,target=46)))
        def run(job):
            return f.dispatch_north(self.db,self.data.__getitem__,job)
        self.assertEqual(run("p4-mfg"),"North awaiting ADS")
        a["RemainingCost"]=454
        self.assertIn("accepted",run("p4-ads"))
        status=dict(session="test",paused=False,mode="foot",dead=False,epoch="test")
        with patch("actions.bridge",return_value=contextlib.nullcontext()), patch("actions.status",return_value=status), \
             patch("actions.call",side_effect=[dict(source=2,quantity=2),dict(moved=2)]) as call:
            self.assertEqual(run("p4-mfg"),"North loaded 2 MFG")
            self.assertEqual(call.call_args.kwargs["item"],magnet)
            a["RemainingCost"]=451
            self.assertEqual(run("p4-ads"),"North awaiting MFG")
            self.assertIn("awaiting elevator",run("p4-mfg"))
            b["RemainingCost"]=498
            self.assertIn("accepted 2/500",run("p4-mfg"))
            b["RemainingCost"]=500
            with self.assertRaisesRegex(ValueError,"Earlier save"):
                run("p4-ads")
            self.assertEqual(call.call_count,2)

    def test_e1_refill_reserve_busy_route_and_uncertain_receipt(self):
        import contextlib
        product = "Desc_SpaceElevatorPart_7_C"
        sc = "Desc_ComputerSuper_C"
        acu = "Desc_SpaceElevatorPart_5_C"
        prefix = "Build_StorageContainerMk2_C_"
        source = "Build_ManufacturerMk1_C_2147447445"
        bins = {key: [] for key in ["2146587386","2146587528","2146587388","2147267420","2147267419"]}
        reserve = dict(ClassName=sc, Amount=49)
        bins["2147267419"].append(reserve)
        self.data["getStorageInv"] = [dict(ID=prefix+k, Inventory=v) for k,v in bins.items()]
        self.data["getSpaceElevator"] = [dict(CurrentPhase=[dict(ClassName=product, TotalCost=500, RemainingCost=490)])]
        self.data["getFactory"] = [
            dict(ID="Build_AssemblerMk1_C_2146587530", Recipe="Assembly Director System",
                 PowerInfo=dict(CircuitID=3,FuseTriggered=False), production=[dict(CurrentProd=.5)],
                 InputInventory=[dict(ClassName=acu,Amount=44),dict(ClassName=sc,Amount=13)], IsProducing=True),
            dict(ID=source, OutputInventory=[dict(ClassName=sc,Amount=24)])]
        def run():
            return f.supply_e1(self.db,self.data.__getitem__)
        state = dict(session="test",paused=False,mode="foot",dead=False,epoch="test")
        pre = dict(item=sc, quantity=24, source=source, destination=prefix+"2146587388")
        with patch("actions.bridge",return_value=contextlib.nullcontext()), patch("actions.status",return_value=state), \
             patch("actions.call",side_effect=[dict(wait="in transit"),pre,dict(moved=24),pre,TimeoutError()]) as call:
            self.assertEqual(run(),"HM-1 reserve")
            self.data["getFactory"][0]["InputInventory"][1]["Amount"]=12
            self.assertEqual(run(),"")
            self.assertEqual(run(),"E1 received 24 SC")
            reserve["Amount"]=50
            self.data["getFactory"][0]["InputInventory"][1]["Amount"]=17
            bins["2146587388"].append(dict(ClassName=sc,Amount=24))
            self.assertEqual(run(),"")
            bins["2146587388"].clear()
            with self.assertRaises(TimeoutError):
                run()
            self.assertIn("manifest",run())
            self.assertEqual(call.call_count,5)

    def test_terminal_control_unit_quantity_and_pending_north_receipt(self):
        import contextlib
        product,acu="Desc_SpaceElevatorPart_7_C","Desc_SpaceElevatorPart_5_C"
        source="Build_ManufacturerMk1_C_2147395437"
        prefix="Build_StorageContainerMk2_C_"
        self.data["getSpaceElevator"]=[dict(ID="Build_SpaceElevator_C_2147315430",
            CurrentPhase=[dict(ClassName=product,TotalCost=500,RemainingCost=2)])]
        self.data["getStorageInv"]=[dict(ID=prefix+k,Inventory=[]) for k in ("2146587386","2146587528","2146587388")]
        self.data["getFactory"]=[
            dict(ID="Build_AssemblerMk1_C_2146587530",Recipe="Assembly Director System",
                 PowerInfo=dict(CircuitID=3,FuseTriggered=False),production=[dict(CurrentProd=.5)],
                 InputInventory=[dict(ClassName=acu,Amount=1),dict(ClassName="Desc_ComputerSuper_C",Amount=18)],
                 IsProducing=False),
            dict(ID=source, OutputInventory=[dict(ClassName=acu,Amount=7)])]
        state=dict(session="test",paused=False,mode="foot",dead=False,epoch="live")
        pre=dict(item=acu,inputs=1,quantity=3,available=7,source=source,destination=prefix+"2146587528")
        def run():
            return f.supply_e1(self.db,self.data.__getitem__)
        with patch("actions.bridge",return_value=contextlib.nullcontext()), patch("actions.status",return_value=state), \
             patch("actions.call",side_effect=[dict(wait="in transit"),pre,dict(moved=3)]) as send:
            f.setting(self.db,"north_freight",'{"target":498}')
            self.assertIn("Wait for north",run())
            send.assert_not_called()
            f.setting(self.db,"north_freight",'{"target":498,"accepted":1}')
            run()
            self.assertEqual(send.call_count,1)
            self.assertEqual(run(),"E1 received 3 ACU")
            self.assertEqual(send.call_args.kwargs["request"],3)
            self.assertEqual(send.call_args.kwargs["expected"],7)
            self.assertEqual(send.call_args.kwargs["finish"],2)
        # Two outstanding deliveries, one active cycle. The two controls
        # for the active cycle are still in AS-103 until its output appears.
        machine=self.data["getFactory"][0]
        machine.update(IsProducing=True)
        machine["InputInventory"][0]["Amount"]=2
        with patch("actions.bridge",return_value=contextlib.nullcontext()), patch("actions.status",return_value=state), \
             patch("actions.call",side_effect=[dict(pre,inputs=2,quantity=2),dict(moved=2)]) as send:
            self.assertEqual(run(),"E1 received 2 ACU")
            self.assertEqual(send.call_args.kwargs["request"],2)
            self.assertTrue(send.call_args.kwargs["active"])

        machine["InputInventory"][0]["Amount"]=4
        machine["InputInventory"][1]["Amount"]=2
        with patch("actions.call") as send:
            self.assertIn("2 sets in AS-103",run())
            machine["InputInventory"][0]["Amount"]=2
            machine["InputInventory"][1]["Amount"]=1
            self.data["getStorageInv"][0]["Inventory"]=[dict(ClassName=product,Amount=1)]
            self.assertIn("1 awaiting freight",run())
            send.assert_not_called()

    def test_small_control_unit_lot_only_at_five_cycles_or_less(self):
        import contextlib
        product, acu = "Desc_SpaceElevatorPart_7_C", "Desc_SpaceElevatorPart_5_C"
        source = "Build_ManufacturerMk1_C_2147395437"
        prefix = "Build_StorageContainerMk2_C_"
        live = dict(ClassName=acu, Amount=11)
        ready = dict(ClassName=acu, Amount=16)
        self.data["getSpaceElevator"] = [dict(CurrentPhase=[dict(ClassName=product, TotalCost=500, RemainingCost=450)])]
        self.data["getStorageInv"] = [dict(ID=prefix+k,Inventory=[]) for k in ("2146587386","2146587528","2146587388")]
        self.data["getFactory"] = [
            dict(ID="Build_AssemblerMk1_C_2146587530", Recipe="Assembly Director System",
                 PowerInfo=dict(CircuitID=3,FuseTriggered=False), production=[dict(CurrentProd=.5)],
                 InputInventory=[live,dict(ClassName="Desc_ComputerSuper_C",Amount=18)],IsProducing=True),
            dict(ID=source,OutputInventory=[ready])]
        state = dict(session="test",paused=False,mode="foot",dead=False,epoch="test")
        pre = dict(item=acu, quantity=16, source=source, destination=prefix+"2146587528")
        def run():
            return f.supply_e1(self.db,self.data.__getitem__)
        with patch("actions.bridge",return_value=contextlib.nullcontext()), patch("actions.status",return_value=state), \
             patch("actions.call",side_effect=[pre,dict(wait="changed",moved=0),pre,dict(moved=16)]) as call:
            self.assertEqual(run(),"")
            live["Amount"]=10
            ready["Amount"]=9
            self.assertEqual(run(),"")
            ready["Amount"]=16
            # A nearly complete elevator must never draw an oversized
            # stack. Account for stored and in-progress production too.
            phase = self.data["getSpaceElevator"][0]["CurrentPhase"][0]
            phase["RemainingCost"] = 15
            self.data["getStorageInv"][0]["Inventory"] = [dict(ClassName=product, Amount=1)]
            self.assertEqual(run(), "E1 final batches need review")
            call.assert_not_called()
            phase["RemainingCost"] = 69
            self.assertEqual(run(),"Recheck E1 stock")
            self.assertEqual(run(),"E1 received 16 ACU")
            self.assertEqual(call.call_count,4)
            self.assertEqual(call.call_args.kwargs["expected"],16)

    def test_wiring_lot_and_unknown_receipt_block_duplicate(self):
        import contextlib
        w="Desc_SpaceElevatorPart_3_C"
        dock="Build_StorageContainerMk2_C_214610817"
        acu="Build_ManufacturerMk1_C_2147395437"
        pipe="Build_ConstructorMk1_C_2147106556"
        def m(key,name):
            return dict(ID=key,Recipe=name,InputInventory=[],OutputInventory=[],
                        PowerInfo=dict(FuseTriggered=False),production=[dict(CurrentProd=1)])
        machine=m(acu,"Adaptive Control Unit")
        machine["InputInventory"]=[dict(ClassName=w,Amount=1)]
        self.data["getFactory"]=[machine,m(pipe,"Steel Pipe"),m("Build_AssemblerMk1_C_2146108273","Stator"),
            *[m("Build_AssemblerMk1_C_214610"+key,"Automated Wiring")for key in ("8272","8173")]]
        stock=dict(ClassName=w,Amount=3)
        self.data["getStorageInv"]=[dict(ID=dock+"0",Inventory=[stock]),dict(ID=dock+"1",Inventory=[])]
        state=dict(session='test',paused=False,dead=False,mode="foot",epoch="a")
        lot=dict(source=dock+"0",destination=acu,item=w,before=1,quantity=4,slot=0)
        def run():
            return f.service_wiring(self.db,self.data.__getitem__)
        backlog=dict(lot,quantity=49,original=50,available=213)
        with patch("actions.bridge",return_value=contextlib.nullcontext()), patch("actions.status",return_value=state), \
             patch("actions.call",side_effect=[lot,dict(lot,moved=4),backlog,dict(backlog,moved=49),lot,dict(wait="changed lot"),lot,TimeoutError()]) as call:
            part = dict(ClassName=f.NORTH["p4-ads"][0], TotalCost=500, RemainingCost=0)
            self.data["getSpaceElevator"]=[dict(ID="Build_SpaceElevator_C_2147315430",CurrentPhase=[part])]
            self.assertIn("ST-103 3",run())
            stock["Amount"]=4
            tower = self.data["getSpaceElevator"][0]
            tower["CurrentPhase"] = self.tier9()
            self.assertIn("Phase 4 closed", run())
            tower["CurrentPhase"].pop()
            with self.assertRaisesRegex(ValueError, "Check Phase 4"):
                run()
            call.assert_not_called()
            tower["CurrentPhase"] = [part]
            machine["OutputInventory"]=[dict(ClassName="Desc_SpaceElevatorPart_5_C", Amount=20)]
            self.assertIn("W1 freight held",run())
            call.assert_not_called()
            part["RemainingCost"]=1
            self.assertIn("delivered 4 wiring",run())
            stock["Amount"]=213
            self.assertIn("delivered 49 wiring",run())
            self.assertEqual(call.call_args.kwargs["original"],50)
            self.assertEqual(call.call_args.kwargs["expected"],49)
            self.assertIn("stock changed before dispatch",run())
            with self.assertRaises(TimeoutError):
                run()
            self.assertIn("Review W1",run())
            self.assertEqual(call.call_count,8)

    def test_electronics_includes_shared_demand_and_batch_sizes(self):
        def machine(name, batch, rate, terms):
            return dict(Recipe=name, production=[dict(Name=name, Amount=batch, CurrentProd=rate)],
                        ingredients=[dict(Name=k, Amount=v) for k,v in terms.items()])
        rows = [
            machine("Assembly Director System",1,0.5,{"Supercomputer":1,"Adaptive Control Unit":2}),
            machine("Adaptive Control Unit",1,1,{"Circuit Board":5,"Computer":2}),
            machine("Radio Control Unit",2,0,{"Computer":2}),
            machine("Supercomputer",1,0.5,{"Plastic":28,"Computer":4,"High-Speed Connector":3}),
            machine("High-Speed Connector",1,1.5,{"Circuit Board":1}),
            machine("Computer",1,2.5,{"Plastic":16,"Circuit Board":4}),
            machine("Circuit Board",1,7.5,{"Plastic":4}),
            machine("Circuit Board",1,6,{"Plastic":4}),
            machine("Plastic",2,100,{"Crude Oil":3}),
        ]
        part = dict(ClassName=f.NORTH["p4-ads"][0], TotalCost=500, RemainingCost=1)
        self.data["getSpaceElevator"]=[dict(ID="Build_SpaceElevator_C_2147315430",CurrentPhase=[part])]
        self.data["getFactory"]=rows
        ok, status = f.check("field",dict(observe="electronics",reason="Check"),self.data.__getitem__)
        self.assertFalse(ok)
        for part in ("Computer 2.50/6","Circuit Board 13.50/30.5","Plastic 100.00/232"):
            self.assertIn(part,status)
        self.data["getSpaceElevator"][0]["CurrentPhase"][0]["RemainingCost"]=0
        status = f.electronics_observation(self.data.__getitem__)
        for demand in ("E1 paid","Computer 2.50/2","Circuit Board 13.50/8","Plastic 100.00/64"):
            self.assertIn(demand, status)
        self.data["getSpaceElevator"][0]["CurrentPhase"] = self.tier9()
        status = f.electronics_observation(self.data.__getitem__)
        for demand in ("Tier 9 research", "Computer 2.50/2", "Plastic 100.00/64"):
            self.assertIn(demand, status)
        rows[6]["ingredients"][0]["Amount"]=2
        with self.assertRaisesRegex(ValueError,"mixed"):
            f.electronics_observation(self.data.__getitem__)

    def test_c2_output_and_hub_are_separate_from_production(self):
        self.data["getFactory"] = [
            dict(ID=f"Build_ConstructorMk1_C_214642{i}", Recipe="Wire" if i>3545 else "Cable",
                 PowerInfo=dict(CircuitID=3,FuseTriggered=False), production=[dict(CurrentProd=30)])
            for i in (3602,3601,3600,3546,3545,3544)]
        self.data["getStorageInv"] = [
            dict(ID=f"Build_StorageContainerMk2_C_{i}",Inventory=[dict(Name=item,Amount=n)])
            for i,item,n in [(2146423506,"Copper Ingot",100),(2146423505,"Cable",12),
                             (2147267654,"Cable",200),(2147267655,"Cable",393)]]
        ok,status=f.check("field",dict(observe="c2",reason="Check delivery"),self.data.__getitem__)
        self.assertFalse(ok)
        for part in ("120.0/120","60.0/60","ST-102 12 cable","1B01 593"):
            self.assertIn(part,status)
        self.data["getFactory"][1]["PowerInfo"]["CircuitID"]=21
        with self.assertRaisesRegex(ValueError,"feeder"):
            f.cable_observation(self.data.__getitem__)

    def test_c3_tracks_consumer_and_stock_without_implying_delivery(self):
        def machine(actor, item, rate):
            return dict(ID="Build_"+actor, Recipe=item, production=[dict(CurrentProd=rate)],
                        PowerInfo=dict(CircuitID=3, FuseTriggered=False))
        ms = [machine(f"AssemblerMk1_C_214711{i}", "Modular Frame", 2) for i in (2871,2771)]
        ms += [machine(f"AssemblerMk1_C_214711{i}", "Reinforced Iron Plate", 3) for i in (2872,2873)]
        ms.append(machine("ManufacturerMk1_C_2146929165", "Heavy Modular Frame", 1.5))
        self.data["getFactory"] = ms
        dock = dict(ID="Build_StorageContainerMk2_C_2147112479", Inventory=[])
        self.data["getStorageInv"] = [dock]
        ok,status = f.check("field",dict(observe="c3",reason="Commission"),self.data.__getitem__)
        self.assertFalse(ok)
        for label in ("6.00/6", "4.00/4", "ST-102 holds 0", "1.50/2"):
            self.assertIn(label,status)
        dock["Inventory"] = [dict(Name="Iron Plate",Amount=2)]
        with self.assertRaisesRegex(ValueError,"dispatch stock"):
            f.eastern_observation(self.data.__getitem__)
        ms[-1]["PowerInfo"]["FuseTriggered"] = True
        with self.assertRaisesRegex(ValueError,"power"):
            f.eastern_observation(self.data.__getitem__)

    def test_c1_output_stock_is_independent_of_rates(self):
        def machine(actor, item, rate):
            return dict(ID="Build_"+actor, Recipe=item, production=[dict(CurrentProd=rate)],
                        PowerInfo=dict(CircuitID=3, FuseTriggered=False))
        ms = [machine(f"ConstructorMk1_C_214650193{i}", "Concrete", 13.333) for i in (2,3,4)]
        ms.append(machine("AssemblerMk1_C_2146501867","Reinforced Iron Plate",3))
        self.data["getFactory"] = ms
        bins = [dict(ID="Build_StorageContainerMk2_C_214650"+n,Inventory=[]) for n in ("1830","1829")]
        self.data["getStorageInv"] = bins
        ok,status = f.check("field",dict(observe="c1",reason="verify dispatch"),self.data.__getitem__)
        self.assertFalse(ok)
        self.assertIn("40.0/40",status)
        self.assertIn("ST-104 0",status)
        bins[1]["Inventory"]=[dict(Name="Concrete",Amount=2)]
        with self.assertRaisesRegex(ValueError,"dispatch stock"):
            f.construction_observation(self.data.__getitem__)

    def test_milestone_needs_purchase_and_all_live_recipes(self):
        params = dict(id="7-2", recipes=["belt", "lift"])
        f.add(self.db, "belts", "Logistics", 1, "milestone", params)
        row = {"ID": "7-2", "Name": "Logistics", "Purchased": False, "Cost": [],
               "Recipes": [{"ID":"belt"}, {"ID":"lift"}]}
        self.data["getSchematics"] = [row]
        self.data["getRecipes"] = [{"ID":"belt","Unlocked":True}]
        self.assertEqual(self.tick(), "waiting")
        row["Purchased"] = True
        self.assertEqual(self.tick(), "waiting")
        self.data["getRecipes"].append({"ID":"lift","Unlocked":True})
        self.assertEqual(self.tick(), "belts done")

    def test_sheets_require_separate_delivery_receipt(self):
        def unit(kind, n, item, rate):
            return dict(ID=f"Build_{kind}_C_{n}", Recipe=item,
                        PowerInfo=dict(CircuitID=3, FuseTriggered=False),
                        production=[dict(Name=item,CurrentProd=rate)])
        self.data["getFactory"] = [
            unit("ConstructorMk1", n, "Copper Sheet", 10)
            for n in [2147380307,2147380306,2147380305,2147380201,2147380200,2147380199]
        ] + [unit("SmelterMk1", n, "Copper Ingot", 30) for n in range(2147380080,2147380084)]
        self.data["getExtractor"] = [unit("MinerMk1",2147407095,"Copper Ore",120)]
        self.data["getStorageInv"] = [
            dict(ID=f"Build_StorageContainerMk2_C_{n}", Inventory=[dict(Name="Copper Sheet",Amount=amount)])
            for n,amount in [(2147379979,120),(2147267493,2300)]]
        ok, note = f.check("field",dict(observe="c5",reason="Audit"),self.data.__getitem__)
        self.assertFalse(ok)
        self.assertIn("sheets 60.0/60",note)
        self.assertIn("dispatch 120",note)
        self.data["getExtractor"][0]["PowerInfo"]["CircuitID"]=8
        with self.assertRaisesRegex(ValueError,"feeder"):
            f.sheet_observation(self.data.__getitem__)

    def test_north_rates_and_dispatch_do_not_auto_accept(self):
        for key,(actor,dock,name,rate,lot) in f.NORTH_LINES.items():
            self.data["getFactory"] = [dict(ID=("Build_ManufacturerMk1_C_" if key=="turbo" else "Build_Blender_C_")+actor,Recipe=name,
                PowerInfo=dict(CircuitID=3,FuseTriggered=False), IsProducing=False,
                InputInventory=[], ingredients=[dict(Name="Nitrogen Gas",Amount=25)],
                production=[dict(Name=name,CurrentProd=rate)])]
            inv = [dict(Name=name,Amount=lot)]
            self.data["getStorageInv"] = [dict(ID="Build_StorageContainerMk2_C_"+dock, Inventory=inv)]
            ok, note=f.check("field",dict(observe=key,reason="check site"),self.data.__getitem__)
            self.assertFalse(ok)
            self.assertIn("low Nitrogen Gas",note)
            self.assertIn(f"dock {lot}",note)
            inv.append(dict(Name="Coal",Amount=1))
            with self.assertRaises(ValueError):
                f.north_line(self.data.__getitem__,key)

    def test_radio_observation_is_not_an_acceptance(self):
        f.add(self.db, "r1", "Hall", 1, "field", {"reason": "Prove supply", "observe":"r1"})
        self.data["getStorageInv"] = [{"ID":"Build_StorageContainerMk2_C_2146645565","Inventory":[]}]
        self.data["getFactory"] = [
            dict(ID="Build_"+key, Recipe=recipe, PowerInfo=dict(CircuitID=3,FuseTriggered=False),
                 IsProducing=True, production=[{"CurrentProd":2}])
            for key,recipe in [("ConstructorMk1_C_2146645853","Quartz Crystal"),
                               ("ManufacturerMk1_C_2146645765","Crystal Oscillator"),
                               ("ManufacturerMk1_C_2146645683","Radio Control Unit")]]
        self.assertEqual(self.tick(), "waiting")
        self.assertIn("ST-106 0 RCU", f.get(self.db,"r1")["note"])
        self.data["getFactory"][1].update(IsProducing=False,
            ingredients=[dict(Name="Quartz Crystal",Amount=36)],InputInventory=[dict(Name="Quartz Crystal",Amount=33)])
        self.assertEqual(self.tick(), "waiting")
        self.assertIn("Quartz Crystal 33/36", f.get(self.db,"r1")["note"])
        self.assertIn("Quartz Crystal 33/36", f.board(self.db)["jobs"][0]["note"])
        f.add(self.db, "first", "First delivery", 2, "radio-receipt", {})
        inv=self.data["getStorageInv"][0]
        inv["Inventory"]=[dict(Name="Radio Control Unit",Amount=1)]
        self.assertEqual(self.tick(), "waiting")
        inv["Inventory"][0]["Amount"]=2
        self.data["getFactory"][2]["production"][0]["CurrentProd"]=0
        self.assertEqual(self.tick(), "waiting")
        self.data["getFactory"][2]["production"][0]["CurrentProd"]=1.99
        self.assertEqual(self.tick(), "first done")
        self.assertEqual(f.get(self.db,"r1")["state"], "waiting")
        self.data["getStorageInv"][0]["Inventory"]=[dict(Name="Cable",Amount=5)]
        self.assertEqual(self.tick(), "waiting")
        self.assertIn("Check ST-106",f.get(self.db,"r1")["note"])

    def test_ads_first_receipt_is_independent_of_launch(self):
        code = "Desc_SpaceElevatorPart_7_C"
        self.data["getFactory"] = [dict(ID="Build_AssemblerMk1_C_2146587530",
            Recipe="Assembly Director System", PowerInfo=dict(CircuitID=3,FuseTriggered=False),
            IsProducing=True, production=[dict(CurrentProd=0.5)])]
        dest = dict(ID="Build_StorageContainerMk2_C_2146587386",Inventory=[])
        self.data["getStorageInv"] = [dest]
        part = dict(ClassName=code, TotalCost=500, RemainingCost=500)
        self.data["getSpaceElevator"] = [dict(CurrentPhase=[part])]
        f.add(self.db,"first","E1 receipt",1,"ads-receipt",{})
        f.add(self.db,"ads","Elevator",2,"field",{"reason":"Verify delivery","observe":"e1"})
        self.assertEqual(self.tick(),"waiting")
        dest["Inventory"] = [dict(ClassName="Desc_Cable_C",Amount=3)]
        self.assertEqual(self.tick(),"waiting")
        self.assertIn("Check E1 ST-106", f.get(self.db,"first")["note"])
        dest["Inventory"] = [dict(ClassName=code,Amount=1)]
        self.assertEqual(self.tick(),"first done")
        self.assertIn("elevator 0/500", f.get(self.db,"first")["note"])
        part["RemainingCost"] = 499
        dest["Inventory"] = []
        self.assertEqual(self.tick(),"waiting")
        self.assertIn("elevator 1/500", f.get(self.db,"ads")["note"])

    def test_partial_field_receipt_keeps_acceptance_open(self):
        f.add(self.db, "ore", "Feed", 1, "field", {"reason": "Check rate"})
        f.add(self.db, "run", "Run", 2, "field", {"reason": "Check products"}, ["ore"])
        f.manage(self.db, "progress", ["ore", "First delivery received"])
        self.assertEqual(self.tick(), "waiting")
        self.assertEqual(f.get(self.db, "run")["note"], "Needs ore")
        self.assertEqual(f.board(self.db)["jobs"][0]["note"], "First delivery received · Check rate")

    def test_multiple_samples_and_dependency(self):
        f.add(self.db, "rate", "Production", 2, "rate", {"Concrete": 55})
        f.add(
            self.db,
            "stock",
            "Freight trial",
            1,
            "field",
            {"reason": "Verify cargo"},
            ["rate"],
        )
        for t in [100, 140, 200, 350, 395, 440, 485]:
            with patch("foreman.time.time", return_value=t):
                self.assertEqual(self.tick(), "waiting")
                self.assertEqual(f.get(self.db, "stock")["note"], "Needs rate")
        with patch("foreman.time.time", return_value=530):
            self.assertEqual(self.tick(), "rate done")
        self.tick()
        self.assertEqual(f.get(self.db, "stock")["note"], "Verify cargo")

    def test_restart_does_not_replay_dispatch(self):
        f.add(self.db, "first", "Line", 1, "stamp", {})
        f.add(self.db, "second", "Deck", 2, "stamp", {})
        f.set_state(self.db, "first", "running", "sent")
        with patch("foreman.deploy") as build:
            self.assertEqual(self.tick(), "review")
            self.assertEqual(self.tick(), "waiting")
            build.assert_not_called()
        self.assertEqual(f.get(self.db, "first")["state"], "review")

    def test_one_at_a_time(self):
        for i in ("one", "two"):
            f.add(self.db, i, "thing", 1, "stamp", {})
        with patch(
            "foreman.deploy", return_value=(True, "native inventory verified")
        ) as build:
            self.assertEqual(self.tick(), "one done")
            self.assertEqual(self.tick(), "two done")
            self.assertEqual(self.tick(), "waiting")
            self.assertEqual(build.call_count, 2)

    def test_fail_closed(self):
        f.add(self.db, "one", "thing", 1, "stamp", {})
        with patch("foreman.deploy", side_effect=ValueError("stale epoch")) as build:
            self.data["getSessionInfo"]["IsPaused"] = True
            self.assertEqual(self.tick(), "waiting for game")
            self.data["getSessionInfo"]["IsPaused"] = False
            self.assertEqual(self.tick(), "one review")
            self.assertEqual(self.tick(), "waiting")
            build.assert_called_once()

    def test_restart_samples_after_pause_or_disconnect(self):
        f.add(self.db, "rate", "Check concrete rate", 12, "rate", {"Concrete": 55})
        with patch("foreman.time.time", return_value=1020):
            self.tick()
            f.manage(self.db, "pause", [])
            self.assertEqual(f.worker(self.db, self.data.__getitem__), "paused")
            self.assertTrue(f.board(self.db)["paused"])
            f.manage(self.db, "resume", [])
            self.assertNotIn("_since", f.get(self.db, "rate")["params"])
            self.tick()
            self.assertEqual(
                f.worker(self.db, lambda _: (_ for _ in ()).throw(TimeoutError())),
                "telemetry offline",
            )
            self.assertNotIn("_since", f.get(self.db, "rate")["params"])
            self.assertEqual(f.board(self.db)["worker"], "telemetry offline")

    def test_commands_are_typed_and_require_evidence(self):
        for kind, value in [
            ("stamp", "{}"),
            ("rate", '{"Copper":-2}'),
            ("stock", '{"x":NaN}'),
        ]:
            with self.assertRaises(ValueError):
                f.manage(self.db, "add", ["bad", "invalid", "10", kind, value])
        f.manage(
            self.db, "add", ["idle", "Check mill", "90", "field", "Verify base clock"]
        )
        f.manage(self.db, "priority", ["idle", "11"])
        self.assertEqual(f.get(self.db, "idle")["rank"], 11)
        f.manage(
            self.db,
            "add",
            ["freight", "Load steel", "22", "stock", '{"Steel Pipe":120}', "idle"],
        )
        self.tick()
        with self.assertRaises(ValueError):
            f.manage(self.db, "cancel", ["idle", "Dependencies block cancellation"])
        with self.assertRaises(ValueError):
            f.manage(self.db, "verify", ["idle", "ok"])
        f.manage(
            self.db, "verify", ["idle", "Mill running at 100 percent for ten minutes"]
        )
        self.assertEqual(f.get(self.db, "idle")["state"], "done")

    def test_resolution_never_requeues_a_stamp(self):
        f.add(self.db, "build", "Place approved deck", 3, "stamp", {})
        f.set_state(self.db, "build", "review", "Connection lost")
        with self.assertRaises(ValueError):
            f.manage(self.db, "resolve", ["build", "Probably completed some time ago"])
        f.manage(
            self.db,
            "resolve",
            ["build", "absent no blueprint at stake and inventory unchanged"],
        )
        self.assertEqual(f.get(self.db, "build")["state"], "cancelled")
        with patch("foreman.deploy") as dispatch:
            self.tick()
            dispatch.assert_not_called()

    def test_generation_gate_requires_both_machines_and_spare_capacity(self):
        g = {
            "AssociatedCircuits": [3],
            "PowerConsumed": 1000,
            "PowerCapacity": 1200,
            "FuseTriggered": False,
        }
        a = {"ID": "a", "DynamicProdCapacity": 250}
        b = {"ID": "b", "DynamicProdCapacity": 0}
        self.data.update(getGenerators=[a, b], getPower=[g])
        f.add(
            self.db,
            "power",
            "Check spare grid capacity",
            1,
            "generation",
            {"ids": ["a", "b"], "circuit": 3, "mw": 500, "spare": 300},
        )
        self.assertEqual(self.tick(), "waiting")
        b["DynamicProdCapacity"] = 250
        self.assertEqual(self.tick(), "waiting")
        self.assertNotIn("_since", f.get(self.db, "power")["params"])
        g["PowerCapacity"] = 1450
        for t in [900, 960, 1020, 1080]:
            with patch("foreman.time.time", return_value=t):
                self.assertEqual(self.tick(), "waiting" if t < 1080 else "power done")
        self.assertIn("500/500", f.get(self.db, "power")["note"])

    def test_site_graph_reentrant(self):
        f.bind(self.db)
        for i in ["p1-generation", "service-walk", "l2-south", "l2-piers"]:
            f.add(self.db, i, i, 1, "stamp", {})
            f.set_state(self.db, i, "done", "inspected")
        for _ in range(2):
            f.bind(self.db)
            self.assertEqual(
                len(f.summary(self.db)),
                23 + int((f.RUN.parent / "l2-live" / "issued.json").exists()),
            )
            self.assertEqual(f.get(self.db, "p1-live")["requires"].count("p1-feeder"), 1)
            for feed in ("water", "bauxite", "coal", "quartz", "freight"):
                key = "p1-" + feed
                self.assertEqual(f.get(self.db, "p1-inputs")["requires"].count(key), 1)
                self.assertIn("p1-feeder", f.get(self.db,key)["requires"])
            self.assertEqual(
                f.get(self.db, "p1-live")["requires"].count("p1-inputs"), 1
            )

    def test_kit_does_not_use_station_reserve_or_in_transit_stock(self):
        import json

        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(f, "RUN", Path(folder)),
        ):
            (f.RUN / "warehouse.json").write_text(
                json.dumps({"lines": [{"item": "Desc_Cement_C", "bins": ["delivery"]}]})
            )

            def item(n):
                return {"Name": "Concrete", "ClassName": "Desc_Cement_C", "Amount": n}

            self.data["getStorageInv"] = [
                {"ID": "delivery", "Inventory": [item(500)]},
                {"ID": "reserve", "Inventory": [item(3000)]},
            ]
            player = {"Dead": False, "Online": True, "Inventory": [item(351)]}
            self.data["getPlayer"] = [player]
            bill = {"Desc_Cement_C": 1973}
            ok, note = f.check("kit", bill, self.data.__getitem__)
            self.assertFalse(ok)
            self.assertIn("1122", note)
            player["Inventory"] = [item(1473)]
            self.assertTrue(f.check("kit", bill, self.data.__getitem__)[0])
            player["Dead"] = True
            self.assertFalse(f.check("kit", bill, self.data.__getitem__)[0])

    def test_freight_stock_only_counts_matching_sorted_bins(self):
        import json
        with tempfile.TemporaryDirectory() as folder, patch.object(f, "RUN", Path(folder)):
            (f.RUN / "warehouse.json").write_text('{"lines":[]}')
            (f.RUN / "displays").mkdir()
            bay = {"code":"Desc_AluminumCasing_C","bins":["a","b"],"source":"L2"}
            (f.RUN / "displays/displays.json").write_text(json.dumps({"session":f.SESSION,"bays":[bay]}))
            def received():
                return f.check("stock", {"Aluminum Casing":600}, self.data.__getitem__)[0]
            rows = self.data["getStorageInv"] = [
                {"ID":k, "Inventory":[{"Name":"Aluminum Casing","ClassName":bay["code"],"Amount":n}]}
                for k,n in [("a",300),("b",299),("platform",900)]
            ]
            self.assertFalse(received())
            rows[1]["Inventory"][0]["Amount"]=300
            self.assertTrue(received())
            rows[1]["Inventory"][0]["ClassName"]="Desc_AluminumPlate_C"
            with self.assertRaisesRegex(ValueError,"Mis-sorted"):
                received()

    def test_empty_queue_never_probes_the_game(self):
        self.db.execute("delete from settings")
        self.assertEqual(
            f.worker(self.db, lambda _: self.fail("No API calls")), "no jobs"
        )
