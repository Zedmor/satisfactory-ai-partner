local yes=function()return true end
local no=function()return false end
local function named(n)
 return {IsValid=yes,GetFName=function()return {ToString=function()return n end}end}
end
local session="test"
local w={IsValid=yes,GetAddress=function()return 1 end}
local pc={IsValid=yes,Pawn={IsValid=yes,IsA=yes,HasAuthority=yes}}
local game={IsValid=yes,IsA=yes,GetSessionName=function()return {ToString=function()return session end}end}
local gs={IsValid=yes,GetGameState=function()return game end,IsGamePaused=no,GetTimeSeconds=function()return 80 end}
local actors={}
local h={GetWorld=function()return w end,GetGameplayStatics=function()return gs end,GetPlayerController=function()return pc end,
 pilotActors=function(_,k)return actors[k] or {} end}
local function station(cls,suffix,x,y,z,item,n)
 local k="Build_"..cls.."_C"
 local o=named(k.."_"..suffix)
 o.GetWorld=h.GetWorld;o.HasPower=yes;o.K2_GetActorLocation=function()return {X=x,Y=y,Z=z} end
 actors[k]=actors[k] or {};table.insert(actors[k],o)
 local v={mInventoryStacks={{NumItems=n or 0},{NumItems=0}},IsValid=yes,IsLocked=no,IsItemAllowed=yes,
  CanSplitStackAtIdx=yes,GetCanBeRearranged=yes,GetSizeLinear=function()return 2 end}
 local t=item and named("Desc_"..item.."_C")
 v.mInventoryStacks[1].t=t
 function v:GetItemClassAtIndex(i)local p=self.mInventoryStacks[i+1];if p.NumItems>0 then return p.t end end
 function v:GetNumItems(t)
  local sum=0
  for _,s in ipairs(self.mInventoryStacks)do if s.t==t then sum=sum+s.NumItems end end
  return sum
 end
 function v:SplitStackAtIdx(i,n)
  assert(i==0);local a,b=table.unpack(self.mInventoryStacks)
  a.NumItems=a.NumItems-n;b.NumItems=n;b.t=a.t
 end
 o.GetStorageInventory=function()return v end;o.GetInputInventory=o.GetStorageInventory
 return v
end
local function manufacturer(...)return station("ManufacturerMk1",...)end
local function bin(...)return station("StorageContainerMk2",...)end
manufacturer(2146348456,70750,-68550,15800)
manufacturer(2146348390,73800,-68550,15800)
local radioInput=manufacturer(2146645683,77800,-58950,14000)
local radio=bin(2146645565,83450,-59400,14000,"ModularFrameLightweight",44)
local output=bin(2146348319,78050,-69000,15800,"Computer",2)
local r1=bin(2146645568,81150,-59400,14000)
local stock=station("StorageContainerMk1",2146806084,60768,-66732,11218,"CircuitBoard",3300)
local old=manufacturer(2147401892,67759,-90774,11141,"CircuitBoard",200)
old.mInventoryStacks[2]={t=named("Desc_Plastic_C"),NumItems=200}
bin(2146348388,76050,-69000,15800)
bin(2147267655,102300,-79150,14800,"Cable",500)
local cab=bin(2147267654,102300,-79750,14800,"Cable",425)
bin(2146348389,75350,-69000,15800)
local sc=manufacturer(2147447445,44660,-85239,11489,"Plastic",104)
local feed=station("AssemblerMk1",2147042443,62971,-68119,10889,"Plastic",200)
local intake=bin(2146348320,77150,-69000,15800)
local boardFeed,r3,east
local radioBatch,sheetFloor
local enabled,polymer,supercomputer,acu=false,nil,nil,nil
io.open=function()return {read=no,close=no}end
local tick
LoopInGameThreadWithDelay=function(ms,f)assert(ms==15000);tick=f end
StaticFindObject=function()return {MoveInventoryItem=function(_,src,i,dst,j)
 local a,b=src.mInventoryStacks[i+1],dst.mInventoryStacks[j+1]
 assert(b.NumItems==0 or b.t==a.t);b.NumItems=b.NumItems+a.NumItems;b.t=a.t;a.NumItems=0;return true
end}end
local returns
local worker=dofile("electronics.lua")(h,".",{decode=function()return {session="test",dispatch="2146348319",enabled=enabled,trim=true,polymer=polymer,supercomputer=supercomputer,acu=acu,boardFeed=boardFeed,r3=r3,east=east,sheets=returns,radioBatch=radioBatch,sheetFloor=sheetFloor}end})
local r=worker("preview")
assert(r.status=="ready" and r.loads==0,r.fault or r.status)
tick();assert(r.status=="disabled")
enabled=true;session="another";tick();assert(r.status=="waiting")
session="test";tick();assert(r1.mInventoryStacks[1].NumItems==2 and r.loads==1)
tick();assert(r.status=="holding" and r.checks.plastic=="protect electronics" and r.loads==1)
sc.mInventoryStacks[1].NumItems=180
tick();assert(r.status=="sent" and r.totals.Desc_Plastic_C==96 and feed.mInventoryStacks[1].NumItems==104 and intake.mInventoryStacks[2].NumItems==96,r.fault or r.status)
intake.mInventoryStacks[2].NumItems=0;feed.mInventoryStacks[1].NumItems=200
stock.mInventoryStacks[1].NumItems=2999
tick();assert(r.status=="holding" and r.loads==2)
stock.mInventoryStacks[1].NumItems=3000
tick();assert(r.status=="sent" and r.loads==3 and r.totals.Desc_Plastic_C==192)
radio.mInventoryStacks[1].NumItems=84
stock.mInventoryStacks[1].NumItems=2699
intake.mInventoryStacks[2].NumItems=0;feed.mInventoryStacks[1].NumItems=192
tick();assert(r.status=="holding" and r.loads==3)
stock.mInventoryStacks[1].NumItems=2700
assert(worker("preview").status=="ready" and r.finishLots==0)
for i=1,3 do
 intake.mInventoryStacks[2].NumItems=0;feed.mInventoryStacks[1].NumItems=192
 tick();assert(r.status=="sent" and r.finishLots==i and feed.mInventoryStacks[1].NumItems==112)
end
intake.mInventoryStacks[2].NumItems=0;feed.mInventoryStacks[1].NumItems=200
tick();assert(r.status=="holding" and r.finishLots==3 and r.totals.Desc_Plastic_C==432)
radio.mInventoryStacks[1].NumItems=100
tick();assert(r.status=="radio batch ready")
assert(cab.mInventoryStacks[1].NumItems==425)
print("R2 feed, split return, protected stock and R1 stop passed")
polymer="other";tick();assert(r.status=="unconfigured")
polymer="2147191911"
tick();assert(r.status=="check docks")
local plant=bin(2147191911,53250,-20150,13600,"Plastic",31)
tick();assert(r.status=="waiting for O2")
plant.mInventoryStacks[1].NumItems=64
stock.mInventoryStacks[1].NumItems=1799
tick();assert(r.status=="protect boards")
stock.mInventoryStacks[1].NumItems=2000
for _,v in ipairs(actors.Build_ManufacturerMk1_C)do
 v.GetCurrentRecipe=function()return named("Recipe_Computer_C")end
 v.IsProductionPaused=no
end
actors.Build_ManufacturerMk1_C[1].IsProductionPaused=yes
tick();assert(r.status=="check R2 recipes")
actors.Build_ManufacturerMk1_C[1].IsProductionPaused=no
assert(worker("preview").status=="ready" and plant:GetItemClassAtIndex(0))
tick();assert(r.status=="sent" and plant.mInventoryStacks[1].NumItems==0 and r.last.quantity==64,r.fault or r.status)
assert(r.last.from=="Build_StorageContainerMk2_C_2147191911" and r.last.to=="Build_StorageContainerMk2_C_2146348320")
assert(feed.mInventoryStacks[1].NumItems==200)
output.mInventoryStacks[1].NumItems=50
tick();assert(r.status=="computer buffer ready")
print("O2 handoff, R2 recipe, protected reserves and buffer limit passed")
supercomputer="wrong";tick();assert(r.status=="unconfigured")
supercomputer="2147447445";tick();assert(r.status=="check supercomputer")
local m=actors.Build_ManufacturerMk1_C[5]
m.GetCurrentRecipe=function()return named("Recipe_ComputerSuper_C")end
sc.GetSizeLinear=function()return 4 end
sc.mInventoryStacks={{NumItems=0},{NumItems=2,t=named("Desc_CircuitBoardHighSpeed_C")},{NumItems=3,t=named("Desc_HighSpeedConnector_C")},{NumItems=27,t=named("Desc_Plastic_C")}}
tick();assert(output.mInventoryStacks[1].NumItems==50)
sc.mInventoryStacks[4].NumItems=28
m.IsProductionPaused=yes;tick();assert(r.status=="check supercomputer")
m.IsProductionPaused=no
sc.mInventoryStacks[1]={t=output.mInventoryStacks[1].t,NumItems=1}
tick();assert(output.mInventoryStacks[1].NumItems==50 and r.status=="computer buffer ready")
sc.mInventoryStacks[1].NumItems=0
output.mInventoryStacks[1].NumItems=3
tick();assert(sc.mInventoryStacks[1].NumItems==0)
output.mInventoryStacks[1].NumItems=4
assert(worker("preview").status=="ready" and sc.mInventoryStacks[1].NumItems==0)
tick();assert(sc.mInventoryStacks[1].NumItems==4 and r.last.quantity==4 and r.last.to=="Build_ManufacturerMk1_C_2147447445",r.fault or r.status)
assert(output.mInventoryStacks[1].NumItems==0 and radio.mInventoryStacks[1].NumItems==100)
print("R2 supercomputer transfer, small lots, capacity and recipe guards passed")
output.mInventoryStacks[1].NumItems=0
plant.mInventoryStacks[1].NumItems=33
intake.mInventoryStacks[1].NumItems=0;intake.mInventoryStacks[2].NumItems=0
stock.mInventoryStacks[1].NumItems=1798
tick();assert(r.status=="protect boards")
local inlet=actors.Build_ManufacturerMk1_C[1]:GetInputInventory()
inlet.mInventoryStacks[1]={NumItems=4,t=named("Desc_CircuitBoard_C")}
tick();assert(r.last.item=="Desc_Plastic_C" and r.last.quantity==33 and stock.mInventoryStacks[1].NumItems==1798,r.fault or r.status)
print("R2 finishes stocked cycles below the board floor without another board draw")
local control=manufacturer(2147395437,65802,-92663,11140)
local maker=actors.Build_ManufacturerMk1_C[6]
local lot=output.mInventoryStacks[1]
control.GetSizeLinear=function()return 4 end
control.mInventoryStacks={{NumItems=5,t=named("Desc_SpaceElevatorPart_3_C")},{NumItems=5,t=named("Desc_CircuitBoard_C")},
 {NumItems=1,t=named("Desc_ModularFrameHeavy_C")},{NumItems=1,t=lot.t}}
maker.GetCurrentRecipe=function()return named("Recipe_Computer_C")end
maker.IsProductionPaused=no
acu="unknown";lot.NumItems=2;tick();assert(r.status=="unconfigured")
acu="2147395437";tick();assert(r.checks.acu=="offline or wrong recipe" and lot.NumItems==2)
maker.GetCurrentRecipe=function()return named("Recipe_SpaceElevatorPart_5_C")end
control.mInventoryStacks[1].NumItems=4
tick();assert(r.checks.acu=="other inputs" and lot.NumItems==2)
control.mInventoryStacks[1].NumItems=5
control.IsLocked=yes;tick();assert(lot.NumItems==2)
control.IsLocked=no
assert(worker("preview").status=="ready" and not r.acuReceipt and lot.NumItems==2)
tick();assert(r.acuReceipt.before==1 and r.acuReceipt.quantity==2 and control.mInventoryStacks[4].NumItems==3,r.fault)
assert(lot.NumItems==0 and r.acuReceipt.to=="Build_ManufacturerMk1_C_2147395437")
sc.mInventoryStacks[1].NumItems=0; lot.NumItems=2
tick();assert(r.checks.acu=="supercomputer turn" and lot.NumItems==2)
lot.NumItems=4;tick();assert(r.scReceipt.quantity==4 and lot.NumItems==0)
lot.NumItems=3;tick();assert(r.acuReceipt.quantity==3 and control.mInventoryStacks[4].NumItems==6)
lot.NumItems=2;tick();assert(lot.NumItems==2 and r.checks.acu=="stocked")
local readyACU=bin(101,0,0,0,"SpaceElevatorPart_5",0)
local readySC=bin(102,0,0,0,"ComputerSuper",0)
maker.GetOutputInventory=function()return readyACU end
m.GetOutputInventory=function()return readySC end
radioBatch=200
assert(worker("preview").checks.radio=="ready")
do
 local n=#actors.Build_AssemblerMk1_C+1
 local buffer=station("AssemblerMk1",2146587530,73400,-68950,14000,"SpaceElevatorPart_5",8)
 buffer.mInventoryStacks[2]={t=named("Desc_ComputerSuper_C"),NumItems=7}
 local ads=actors.Build_AssemblerMk1_C[n]
 ads.GetCurrentRecipe=function()return named("Recipe_SpaceElevatorPart_7_C")end
 ads.IsProductionPaused=no
 local previous=sc.mInventoryStacks[1].NumItems
 sc.mInventoryStacks[1].NumItems=3
 for _,s in ipairs(r1.mInventoryStacks)do s.NumItems=0 end
 assert(not worker("preview").checks.radioSpare)
 buffer.mInventoryStacks[2].NumItems=8
 assert(worker("preview").checks.radioSpare=="ready" and lot.NumItems==2)
 tick();assert(r.radioSpare.quantity==2 and lot.NumItems==0)
 lot.NumItems=2
 for _,s in ipairs(r1.mInventoryStacks)do s.NumItems=0 end
 assert(not worker("preview").checks.radioSpare)
 -- Both reserved consumers keep the output dock below 100 during Phase 4.
 radio.mInventoryStacks[1].NumItems=38
 radioInput.mInventoryStacks[1]={t=lot.t,NumItems=15}
 control.mInventoryStacks[4].NumItems=0
 sc.mInventoryStacks[1].NumItems=1
 lot.NumItems=34
 assert(not worker("preview").checks.acu)
 radioInput.mInventoryStacks[1].NumItems=16
 ads.IsProductionPaused=yes
 assert(not worker("preview").checks.acu)
 ads.IsProductionPaused=no
 assert(worker("preview").checks.acu=="ready" and lot.NumItems==34)
 tick();assert(r.acuReceipt.quantity==34 and lot.NumItems==0)
 lot.NumItems=4
 buffer.mInventoryStacks[1].NumItems=12
 assert(not worker("preview").checks.supercomputer)
 buffer.mInventoryStacks[2].NumItems=5
 assert(worker("preview").checks.supercomputer=="ready")
 tick();assert(r.scReceipt.quantity==4 and lot.NumItems==0)
 lot.NumItems=2
 radioInput.mInventoryStacks[1].NumItems=0
 -- Empty assembler after order close. A full dispatch lot on either
 -- side should never hold up the other, or the second batch of radios.
 radioInput.mInventoryStacks[1].NumItems=16
 buffer.mInventoryStacks[1].NumItems=0
 buffer.mInventoryStacks[2].NumItems=0
 control.mInventoryStacks[4].NumItems=0
 sc.mInventoryStacks[1].NumItems=0
 readyACU.mInventoryStacks[1].NumItems=20
 readySC.mInventoryStacks[1].NumItems=10
 lot.NumItems=4
 local checks=worker("preview").checks
 assert(checks.acu=="stocked" and checks.supercomputer=="stocked")
 readyACU.mInventoryStacks[1].NumItems=19
 assert(worker("preview").checks.acu=="ready")
 readyACU.IsLocked=yes
 assert(worker("preview").checks.acu=="check output")
 readyACU.IsLocked=no
 readyACU.mInventoryStacks[1].NumItems=20
 readySC.mInventoryStacks[1].NumItems=9
 assert(worker("preview").checks.supercomputer=="ready")
 readySC.mInventoryStacks[2]={NumItems=1,t=lot.t}
 assert(worker("preview").checks.supercomputer=="check output")
 readySC.mInventoryStacks[2].NumItems=0
 readySC.mInventoryStacks[1].NumItems=10
 radio.mInventoryStacks[1].NumItems=112
 radioInput.mInventoryStacks[1].NumItems=0
 assert(worker("preview").checks.radio=="ready" and lot.NumItems==4)
 print("E1 finished lots, independent reorders, output guards and R1 priority passed")
 actors.Build_AssemblerMk1_C[n]=nil
 sc.mInventoryStacks[1].NumItems=previous
end
radioBatch=nil
radio.mInventoryStacks[1].NumItems=90
control.mInventoryStacks[4].NumItems=0
tick();assert(r.checks.radio=="sent" and control.mInventoryStacks[4].NumItems==0)
print("ACU top-up, split feed balance and radio priority passed")
radio.mInventoryStacks[1].NumItems=100
inlet.mInventoryStacks[1].NumItems=1
lot.NumItems=0
local second=station("AssemblerMk1",2147040993,63313,-67179,10889,"CopperSheet",200)
local boardActor=actors.Build_AssemblerMk1_C[2]
boardActor.IsProductionPaused=no
boardActor.GetCurrentRecipe=function()return named("Recipe_CircuitBoard_C")end
local resin=plant.mInventoryStacks[1].t
plant.GetSizeLinear=function()return 4 end
plant.mInventoryStacks={{t=resin,NumItems=200},{t=resin,NumItems=200},{t=resin,NumItems=200},{t=resin,NumItems=96}}
second.mInventoryStacks[2]={t=resin,NumItems=4}
tick();assert(r.status=="protect boards" and not r.boardReceipt)
boardFeed="2147040993"
plant.mInventoryStacks[4].NumItems=31
tick();assert(not r.boardReceipt)
plant.mInventoryStacks[4].NumItems=96
second.mInventoryStacks[1].NumItems=39
tick();assert(not r.boardReceipt)
second.mInventoryStacks[1].NumItems=200
boardActor.IsProductionPaused=yes;tick();assert(not r.boardReceipt)
boardActor.IsProductionPaused=no
second.mInventoryStacks[2].NumItems=40;tick();assert(not r.boardReceipt)
second.mInventoryStacks[2].NumItems=4
assert(worker("preview").status=="ready" and not r.boardReceipt,r.fault or r.status)
tick();assert(r.boardPlastic==96 and r.boardReceipt.before==4 and r.boardReceipt.source==696,r.fault or r.status)
assert(second.mInventoryStacks[2].NumItems==100 and plant:GetNumItems(resin)==600)
assert(stock.mInventoryStacks[1].NumItems==1798)
print("O2 surplus to board assembler preserves 600, respects sheet and pause checks")
r3="other";tick();assert(r.status=="unconfigured")
r3="2146484015"
for _,pos in ipairs({{2146484143,72550},{2146484142,73750},{2146484018,75800}}) do
 station("AssemblerMk1",pos[1],pos[2],-68950,17600)
 local t=actors.Build_AssemblerMk1_C[#actors.Build_AssemblerMk1_C]
 t.IsProductionPaused=no;t.GetCurrentRecipe=boardActor.GetCurrentRecipe
end
local sheets=bin(2147267493,102300,-89350,14800,"CopperSheet",200)
local reserve=sheets.mInventoryStacks[1].t
for j=2,16 do sheets.mInventoryStacks[j]={t=reserve,NumItems=200} end
sheets.GetSizeLinear=function()return 16 end
local material=bin(2146484017,76950,-69150,17600)
local polymerDock=bin(2146484016,77650,-69150,17600,"Plastic",90)
polymerDock.mInventoryStacks[1].t=resin
local roof=bin(2146484015,78550,-69150,17600,"CircuitBoard",24)
roof.mInventoryStacks[1].t=stock.mInventoryStacks[1].t
local first=actors.Build_AssemblerMk1_C[3]
first.IsProductionPaused=yes
tick();assert(not r.r3Boards and r.checks.r3)
first.IsProductionPaused=no
assert(worker("preview").proposal.quantity==24 and not r.r3Boards)
tick();assert(r.r3Boards.quantity==24 and r.r3Boards.to=="Build_StorageContainerMk2_C_2146348388",r.fault)
for i=14,16 do sheets.mInventoryStacks[i].NumItems=0 end
assert(worker("preview").checks.r3Sheet=="reserve")
sheetFloor=2400
assert(worker("preview").checks.r3Sheet=="ready")
sheets.mInventoryStacks[13].NumItems=99
assert(worker("preview").checks.r3Sheet=="reserve")
for i=13,16 do sheets.mInventoryStacks[i].NumItems=200 end
sheetFloor=nil
tick();assert(r.r3Sheet.quantity==200 and sheets:GetNumItems(reserve)==3000)
tick();assert(not r.r3Plastic)
for j=4,8 do plant.mInventoryStacks[j]={t=resin,NumItems=200} end
plant.GetSizeLinear=function()return 8 end
tick();assert(r.r3Plastic.quantity==200 and plant:GetNumItems(resin)==1400,r.fault)
roof.mInventoryStacks[1].NumItems=50
inlet.mInventoryStacks[1].NumItems=120
tick();assert(r.r3Returns.quantity==50 and r.r3Returns.to=="Build_StorageContainerMk1_C_2146806084",r.fault or r.status)
print("R3 recipe, preview, R2 delivery, board recovery, warehouse and plastic floors passed")
east="wrong";tick();assert(r.status=="unconfigured")
east="2146310950"
local dock=bin(2146310950,171650,-83750,1800,"Plastic",99)
dock.mInventoryStacks[1].t=resin
for _,v in ipairs(polymerDock.mInventoryStacks) do v.NumItems=0 end
tick();assert(not r.eastSent and plant:GetNumItems(resin)==1400,r.fault)
dock.mInventoryStacks[1].NumItems=125
dock.mInventoryStacks[2]={t=named("Desc_Cable_C"),NumItems=1}
tick();assert(not r.eastSent)
dock.mInventoryStacks[2].NumItems=0
first.IsProductionPaused=yes;tick();assert(not r.eastSent)
first.IsProductionPaused=no
assert(worker("preview").proposal.quantity==125 and not r.eastSent)
tick();assert(r.eastSent==125 and r.r3Plastic.from=="Build_StorageContainerMk2_C_2146310950",r.fault)
assert(dock:GetNumItems(resin)==0 and polymerDock:GetNumItems(resin)==125 and plant:GetNumItems(resin)==1400)
tick();assert(r.eastSent==125)
print("O2B opt-in, minimum lot, mixed bin, pause, preview, rollback to O2A reserve and measured dispatch passed")

-- The receiving bin can empty while several cycles remain in the assemblers.
for _,v in ipairs(material.mInventoryStacks)do v.NumItems=0 end
for _,v in ipairs(polymerDock.mInventoryStacks)do v.NumItems=0 end
dock.mInventoryStacks[1]={t=resin,NumItems=150}
local liveInput=first:GetInputInventory()
liveInput.mInventoryStacks[1]={t=reserve,NumItems=19}
tick();assert(r.roof.onLine==19 and r.eastSent==125)
liveInput.mInventoryStacks[1].NumItems=20
tick();assert(r.roof.onLine==20 and r.eastSent==275)
local source=station("ConstructorMk1",2147273344,54679,-86640,11140,"CopperIngot",79)
local maker=actors.Build_ConstructorMk1_C[#actors.Build_ConstructorMk1_C]
maker.IsProducing=no;maker.IsProductionPaused=no
maker.GetCurrentRecipe=function()return named("Recipe_CopperSheet_C")end
local outputStock=bin(125,0,0,0)
outputStock.mInventoryStacks={{t=reserve,NumItems=200},{NumItems=0}}
maker.GetOutputInventory=function()return outputStock end
returns="2147267493"
tick();assert(not r.sheetReturns)
source.mInventoryStacks[1].NumItems=80
outputStock.mInventoryStacks[1].NumItems=199
tick();assert(not r.sheetReturns)
outputStock.mInventoryStacks[1].NumItems=200
outputStock.mInventoryStacks[2]={t=resin,NumItems=1}
tick();assert(not r.sheetReturns)
outputStock.mInventoryStacks[2].NumItems=0
assert(worker("preview").proposal.quantity==200 and not r.sheetReturns)
tick();assert(r.sheetReturns.quantity==200 and r.sheetTotal==200 and sheets:GetNumItems(reserve)==3200)
print("R3 in-process sheets, minimum stock, return eligibility and dock receipts passed")
