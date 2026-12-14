-- Main menu and level transitions can both have a local controller.
local callbacks,mode,calls={},'menu',0
local function valid() return true end
local function noop() end
local world={IsValid=valid,GetAddress=function() return 22 end}
local pawn={IsValid=valid,HasAuthority=valid,IsA=function()return mode~='menu'end}
local game={IsValid=valid,IsA=function()return mode=='play'end,
 GetSessionName=function() calls=calls+1;return {ToString=function() return 'test'end}end}
local gs={IsValid=valid,GetGameState=function() return game end,IsGamePaused=function()return false end,GetTimeSeconds=function()return 1 end}
local helpers={GetWorld=function()return world end,GetGameplayStatics=function()return gs end,GetPlayerController=function()return {IsValid=valid,Pawn=pawn}end}
LoopInGameThreadWithDelay=function(ms,tick) callbacks[#callbacks+1]=tick end
FindAllOf=function()return {}end
local original=io.open
io.open=function()return {read=noop,close=noop}end
local poll=dofile -- use the real installed loop with fixture config
local status=poll("replenish.lua")(helpers,"unused",{decode=function()return {enabled=true,session="test",departure="Build_Storage_C_1",arrival="Build_Storage_C_2"}end})
for _,v in ipairs({'menu','loading','play','menu','play'})do
 mode=v
 local before=calls
 callbacks[1]()
 local r=status('status')
 assert(not r.fault,r.fault)
 assert(calls-before==(mode=='play' and 1 or 0))
 assert(r.status==(mode=='play' and 'dock missing' or 'waiting'))
end
local function name(k)return {IsValid=valid,GetFName=function()return {ToString=function()return k end}end}end
local function inv(list)
 return {IsValid=valid,IsLocked=function()return false end,GetSizeLinear=function()return #list end,
  GetItemClassAtIndex=function(_,i)return name("Desc_"..list[i+1][1].."_C")end,
  GetNumItems=function(_,t)
   for _,v in ipairs(list)do if "Desc_"..v[1].."_C"==t:GetFName():ToString()then return v[2] end end
  end}
end
local list={}
local function machine(cls,id,x,y,z,items)
 local m=name(cls.."_"..id)
 m.GetWorld=function()return world end
 m.K2_GetActorLocation=function()return {X=x,Y=y,Z=z}end
 m.GetInputInventory=function()return inv(items)end
 m.GetStorageInventory=m.GetInputInventory
 m.HasPower=valid;m.HasAuthority=valid;m.pending=1
 m.GetCurrentMaxPotential=function()return 1 end
 m.GetPendingPotential=function()return m.pending end
 m.SetPendingPotential=function(_,n)m.pending=n end
 list[cls]=list[cls]or {};table.insert(list[cls],m)
 return m
end
local circ={"CircuitBoard",3800}
local plastic={"Plastic",20}
local inlet={"Plastic",200}
local cb=machine("Build_AssemblerMk1_C","2147042443",62971,-68119,10889,{{"CopperSheet",200},inlet})
local second=machine("Build_AssemblerMk1_C","2147040993",63313,-67180,10889,{})
machine("Build_ManufacturerMk1_C","2147401892",67759,-90774,11141,{plastic,{"CircuitBoard",200}})
machine("Build_StorageContainerMk1_C","2146806084",60768,-66732,11218,{circ})
FindAllOf=function(cls)return list[cls]end
local cfg={session="test",enabled=true,assembler="2147042443",departure="Build_Storage_C_1",arrival="Build_Storage_C_2"}
local test=poll("replenish.lua")(helpers,"unused",{decode=function()return cfg end})
assert(test("preview").balance.target==0.1 and cb.pending==1)
local function step(n)
 callbacks[2]()
 local s=test("status")
 assert(not s.fault and not s.balance.fault and cb.pending==n)
end
step(0.1)
circ[2]=3500;step(0.1)
circ[2]=3400;step(1)
circ[2]=3600;step(1)
circ[2]=3800;step(0.1)
plastic[2]=170;step(1)
plastic[2]=100;step(1)
plastic[2]=20;step(0.1)
second.HasPower=function()return false end;step(1)
second.HasPower=valid;cb.pending=0.65;step(0.65)
cb.pending=1;plastic[2]=190;circ[2]=3200;inlet[2]=110
cfg.trim=true;cfg.dispatch="2146348319"
step(1)
local cls="Build_ManufacturerMk1_C"
local scPlastic={"Plastic",105}
machine(cls,"2147447445",44660,-85239,11489,{scPlastic})
machine(cls,"2146348456",70750,-68550,15800,{})
machine(cls,"2146348390",73800,-68550,15800,{})
machine(cls,"2146645683",77800,-58950,14000,{})
local radio={"ModularFrameLightweight",44}
machine("Build_StorageContainerMk2_C","2146645565",83450,-59400,14000,{radio})
machine("Build_StorageContainerMk2_C","2146348320",77150,-69000,15800,{})
step(0.1);circ[2]=2999;step(1)
radio[2]=84;circ[2]=2700;step(0.1);circ[2]=2699;step(1)
radio[2]=83;circ[2]=2999;step(1)
circ[2]=3200;step(0.1);inlet[2]=192;step(1)
inlet[2]=96;step(0.1);radio[2]=100;step(1)
radio[2]=44;step(0.1);cfg.trim=false;step(1)
do
 local k="Build_StorageContainerMk2_C"
 local function bay(n,x,y,z,total)
  local o=machine(k,n,x,y,z,{})
  local p=name("Desc_Plastic_C")
  local v={IsValid=valid,IsLocked=function()return false end,IsItemAllowed=valid,
   GetSizeLinear=function()return 48 end,GetFullestStackIndex=function()return 0 end,
   IsEmpty=function(self)return self.n==0 end,n=total,
   GetNumItems=function(self)return self.n end,mInventoryStacks={},
   GetItemClassAtIndex=function(self,i)if self.n>200*i then return p end end}
  for i=1,48 do v.mInventoryStacks[i]={NumItems=200} end
  o.GetStorageInventory=function()return v end
  o.K2_GetComponentsByClass=function()
   local function port(id)
    local c=name(id);c.IsConnected=valid
    return {get=function()return c end}
   end
   return {port("Output2"),port("Input1")}
  end
  return v
 end
 bay(1,74000,-94000,10200,0)
 bay(2,102400,-76000,13600,0)
 local east=bay(2146310950,171650,-83750,1800,8199)
 local west=bay(2147191911,53250,-20150,13600,8000)
 local left=bay(2147267424,0,0,0,9600)
 local right=bay(2147267423,0,0,0,0)
 cfg.departure=k.."_1";cfg.arrival=k.."_2";cfg.relief=true;cfg.surplus=true
 cfg.lines={{item="Desc_Plastic_C",stack=200,reserve=0,source="Build_OilRefinery_C_99",
   bins={k.."_2147267424",k.."_2147267423"}}}
 StaticFindObject=function()return {MoveInventoryItem=function(_,a,i,b,j)
  assert(i==0 and b==right and j==right.n/200)
  a.n=a.n-200;b.n=b.n+200;return true
 end}end
 local function check(status)
  callbacks[2]()
  local s=test("status")
  assert(not s.fault and not s.spillFault and s.spill==status,s.fault or s.spillFault or s.spill)
 end
 check("holding")
 east.n=8200;test("preview");assert(right.n==0)
 check("sent");assert(east.n==8000 and right.n==200 and left.n==9600)
 west.n=8200;check("sent");assert(west.n==8000 and right.n==400)
 east.n=8400;right.n=9600;check("holding");assert(east.n==8400)
 -- The physical path needs both central bins, a powered outlet,
 -- a free receiving slot and a cooldown between whole oil-field stacks.
 local receiver=bay(2147267246,102400,-76000,13600,0)
 cfg.arrival=k.."_2147267246"
 local function component(port)
  return {get=function()local c=name(port);c.IsConnected=valid;return c end}
 end
 local relief=machine("Build_ResourceSink_C",2146749158,104400,-78200,16400,{})
 relief.K2_GetComponentsByClass=function()return {component("Input0")} end
 local tail=machine("Build_ConveyorBeltMk4_C",2147267440,0,0,0,{})
 tail.K2_GetComponentsByClass=function()return {component("ConveyorAny1")} end
 StaticFindObject=function()return {MoveInventoryItem=function(_,a,i,b,j)
  assert(i==0 and a==east and b==receiver and j==0)
  a.n=a.n-200;b.n=b.n+200;return true
 end}end
 relief.HasPower=function()return false end;check("holding")
 relief.HasPower=valid
 receiver.n=21;check("holding");receiver.n=0
 right.IsLocked=valid;check("holding");right.IsLocked=function()return false end
 check("sent")
 local s=test("status")
 assert(s.lastOilSort.to==cfg.arrival and receiver.n==200 and east.n==8200)
 assert(s.oilPickups[k.."_2146310950"]==400 and s.oilPickups[k.."_2147191911"]==200)
 receiver.n=0
 gs.GetTimeSeconds=function()return 60 end;check("holding")
 gs.GetTimeSeconds=function()return 61 end;check("sent")
 assert(east.n==8000 and right.n==9600 and receiver.n==200)
 -- A small remainder does not lock out the next field. Keep both floors.
 east.n=8400;west.n=8200;receiver.n=2
 StaticFindObject=function()return {MoveInventoryItem=function(_,a,i,b,j)
  assert(i==0 and b==receiver and j==1)
  a.n=a.n-200;b.n=b.n+200;return true
 end}end
 gs.GetTimeSeconds=function()return 121 end;check("sent")
 assert(west.n==8000 and east.n==8400 and receiver.n==202)
 receiver.n=2;gs.GetTimeSeconds=function()return 181 end;check("sent")
 assert(west.n==8000 and east.n==8200 and receiver.n==202)
 print("Oil dock sorting, power, busy receiver, cooldown and receipts passed")
 print("East and west plastic reserves, overflow, second bay and full warehouse passed")
 local dock=bay(2147221397,74000,-94000,10200,0)
 cfg.departure=k.."_2147221397"
 local line=cfg.lines[1]
 line.target=200;line.source="Build_OilRefinery_C_2147436446"
 local producer=machine("Build_OilRefinery_C",2147436446,0,0,0,{})
 local out=bay(999,0,0,0,198)
 producer.IsA=function(_,c)return c=="/Script/FactoryGame.FGBuildableManufacturer" end
 producer.GetOutputInventory=function()return out end
 StaticFindObject=function()return {MoveInventoryItem=function(_,a,i,b,j)
  assert(a==out and b==dock and i==0 and j==0 and b.n==0)
  b.n=a.n;a.n=0;return true
 end}end
 local function sample(t)
  gs.GetTimeSeconds=function()return t end
  check("holding")
 end
 east.n=8000;receiver.n=0;plastic[2]=200;scPlastic[2]=200
 sample(200);sample(319);assert(dock.n==0)
 scPlastic[2]=199;sample(321);assert(dock.n==0)
 scPlastic[2]=200;relief.HasPower=function()return false end
 sample(331);assert(dock.n==0)
 relief.HasPower=valid;out.n=179;sample(341);assert(dock.n==0)
 out.n=198;sample(351);assert(dock.n==198 and out.n==0)
 assert(test("status").last.route=="central overflow")
 dock.n=0;out.n=198;sample(700);sample(950);assert(dock.n==0)
 print("Computer input reserves, outlet power, departure and shared cooldown passed")
end
io.open=original
print('Menu, loading, play and second session passed')
