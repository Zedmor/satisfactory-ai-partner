local callbacks,actors={},{}
local function yes()return true end
local function no()return false end
local world={IsValid=yes,GetAddress=function()return 1 end}
local game={IsValid=yes,IsA=yes,GetSessionName=function()return {ToString=function()return "test"end}end}
local gs={IsValid=yes,GetGameState=function()return game end,IsGamePaused=no,GetTimeSeconds=function()return 4 end}
local pawn={IsValid=yes,HasAuthority=yes,IsA=yes}
local helpers={GetWorld=function()return world end,GetGameplayStatics=function()return gs end,GetPlayerController=function()return {IsValid=yes,Pawn=pawn}end}
LoopInGameThreadWithDelay=function(ms,fn)assert(ms==15000)callbacks[#callbacks+1]=fn end
FindAllOf=function(c)return actors[c]end
local function named(n)
 return {IsValid=yes,GetFName=function()return {ToString=function()return n end}end}
end
local q=named("Desc_RawQuartz_C")
local function unit(cls,n,x,y,z,count,item)
 local name="Build_"..cls.."_C"
 local a=named(name.."_"..n)
 a.HasPower=yes;a.GetWorld=helpers.GetWorld
 a.K2_GetActorLocation=function()return {X=x,Y=y,Z=z}end
 local inv={n=count,IsValid=yes,IsLocked=no,IsItemAllowed=yes,GetSizeLinear=function()return 2 end,
 GetFullestStackIndex=function()return 0 end,GetNumItems=function(self)return self.n end,
 GetItemClassAtIndex=function(self,i)assert(i>=0 and i<2);if i==0 and self.n>0 then return item or q end end}
 a.GetStorageInventory=function()return inv end
 a.GetInputInventory=a.GetStorageInventory;a.GetOutputInventory=a.GetStorageInventory
 actors[name]=actors[name] or {};table.insert(actors[name],a)
 inv.mInventoryStacks={{NumItems=200},{NumItems=0}}
 return inv
end
unit("AssemblerMk1",2146501867,83850,-69400,14400,0)
local t=named("Desc_IronPlate_C")
local dest=unit("StorageContainerMk2",2146501866,83650,-70550,14400,60,t)
local mine=unit("StorageContainerMk2",2147267553,102300,-87750,14800,799,t)
local enabled=false
io.open=function()return {read=no,close=no}end
local bad=false
StaticFindObject=function()return {MoveInventoryItem=function(_,src,i,dst,j)
 assert(src==mine and dst==dest and i==0 and j==1)
 if not bad then dst.n=dst.n+200;src.n=src.n-200 end
 return true
end}end
local c5,coalDock,n3,deck,frames,framePlates,c3,n2,c4,beams,frameBeams
local poll=dofile("construction.lua")(helpers,".",{decode=function()return {session="test",enabled=enabled,hall="2146501968",c2=deck,frames=frames,framePlates=framePlates,c3=c3,n2=n2,c4=c4,beams=beams,frameBeams=frameBeams,n3=n3,c5=c5,westCoal=coalDock}end})
local function tick(status)
 callbacks[1]()
 local r=poll("status")
 assert(r.status==status,r.fault or r.status)
 return r
end
tick("disabled")
enabled=true;pawn.IsA=no;tick("waiting");pawn.IsA=yes
assert(tick("holding").checks.IronPlate1=="reserve")
mine.n=800
assert(poll("preview").status=="ready" and mine.n==800)
dest.n=111;assert(tick("holding").checks.IronPlate1=="stocked")
dest.n=75;mine.IsLocked=yes;assert(tick("holding").checks.IronPlate1=="unavailable");mine.IsLocked=no
mine.mInventoryStacks[1].NumItems=199;assert(tick("holding").checks.IronPlate1=="accumulating")
mine.mInventoryStacks[1].NumItems=200
assert(tick("sent").last.quantity==200 and mine.n==600 and dest.n==275)
local other=unit("StorageContainerMk2",2147267554,102300,-87150,14800,799,t)
dest.n=60
assert(tick("holding").checks.pairedPlate=="reserve")
other.n=800;other.IsLocked=yes
assert(tick("holding").checks.pairedPlate=="unavailable")
other.IsLocked=no
assert(poll("preview").proposal.from=="Build_StorageContainerMk2_C_2147267554" and other.n==800)
local prevFind=StaticFindObject
StaticFindObject=function()return {MoveInventoryItem=function(_,src,i,dst,j)
 assert(src==other and dst==dest and i==0 and j==1)
 dst.n=dst.n+200;src.n=src.n-200;return true
end}end
assert(tick("sent").last.quantity==200 and other.n==600 and mine.n==600 and dest.n==260)
StaticFindObject=prevFind
print("Paired Hamburg iron plate fallback, preview, lock and reserves passed")
local cu=named("Desc_CopperIngot_C")
local ore=named("Desc_OreCopper_C")
local sheet=named("Desc_CopperSheet_C")
local cable=named("Desc_Cable_C")
unit("ConstructorMk1",2146423544,84150,-71500,16000,0)
local receiving=unit("StorageContainerMk2",2146423506,84200,-73150,16000,0,cu)
local source=unit("SmelterMk1",2147296403,55681,-86715,11140,100,cu)
source.mInventoryStacks[1].NumItems=100
local oreInv=unit("Fake",1,0,0,0,89,ore)
actors.Build_SmelterMk1_C[1].GetInputInventory=function()return oreInv end
local check
for _,id in ipairs({2147273344,2147269396,2147266539})do
 local ii=unit("Fake",id,0,0,0,100,cu)
 check=unit("ConstructorMk1",id,0,0,0,200,sheet)
 actors.Build_ConstructorMk1_C[#actors.Build_ConstructorMk1_C].GetInputInventory=function()return ii end
end
local saved=StaticFindObject
tick("holding")
deck="2146423506"
assert(tick("holding").checks.CopperIngot2=="ore reserve")
oreInv.n=100;check.n=100
assert(tick("holding").checks.CopperIngot2=="sheets first")
check.n=200
assert(poll("preview").proposal.quantity==100 and source.n==100)
local function move(from,to)
 StaticFindObject=function()return {MoveInventoryItem=function(_,a,i,b,j)
  assert(a==from and b==to)
  b.n=b.n+a.n;a.n=0;a.mInventoryStacks[1].NumItems=0
  return true
 end}end
 tick("sent")
end
move(source,receiving);assert(receiving.n==100)
local goods=unit("StorageContainerMk2",2146423505,84200,-74050,16000,50,cable)
goods.mInventoryStacks[1].NumItems=50
local dock=unit("StorageContainerMk2",2147267654,102300,-79750,14800,800,cable)
local peer=unit("StorageContainerMk2",2147267655,102300,-79150,14800,600,cable)
assert(tick("holding").checks.Cable1=="stocked")
peer.n=450
move(goods,dock);assert(dock.n==850)
local cpu=unit("ManufacturerMk1",2147401892,67759,-90774,11141,6,cable)
local m=actors.Build_ManufacturerMk1_C[1]
m.GetCurrentRecipe=function()return named("Recipe_Computer_C")end
cpu.GetSizeLinear=function()return 3 end
cpu.GetItemClassAtIndex=function(_,i)if i==1 then return cable end end
peer.n=600
goods.n=490;goods.mInventoryStacks[1].NumItems=100
assert(tick("holding").checks.computerCable=="deck reserve")
goods.n=600;goods.mInventoryStacks[1].NumItems=200
assert(tick("holding").checks.computerCable=="accumulating")
goods.n=500;goods.mInventoryStacks[1].NumItems=100
cpu.n=36;assert(tick("holding").checks.computerCable=="stocked")
cpu.n=6;assert(poll("preview").proposal.before==6)
StaticFindObject=function()return {MoveInventoryItem=function(_,a,i,b,j)
 assert(a==goods and i==0 and b==cpu and j==1)
 b.n=b.n+100;a.n=a.n-100;return true
end}end
local after=tick("sent")
assert(after.computerCable==100 and cpu.n==106 and goods.n==400 and after.totals.Desc_Cable_C==150)
StaticFindObject=saved
local screws=named("Desc_IronScrew_C")
local depot=unit("StorageContainerMk2",2147267556,100100,-87150,14800,15479,screws)
depot.mInventoryStacks[1].NumItems=500
local asm=unit("AssemblerMk1",2146698462,70487,-85670,11140,9,screws)
local plateUnit=actors.Build_AssemblerMk1_C[2]
plateUnit.GetCurrentRecipe=function()return named("Recipe_IronPlateReinforced_C")end
plateUnit.IsProductionPaused=no
local plates=60
asm.GetItemClassAtIndex=function(_,i)if i==1 then return screws else return t end end
asm.GetNumItems=function(_,i)if i==screws then return asm.n end;return plates end
frames="2146698462"
assert(tick("holding").checks.frameScrews=="warehouse reserve")
depot.n=21000
plates=59;assert(tick("holding").checks.frameScrews=="wait for plates")
plates=60;asm.n=12;assert(tick("holding").checks.frameScrews=="stocked")
asm.n=9;depot.CanSplitStackAtIdx=yes
function depot:SplitStackAtIdx(i,n)
 assert(i==0 and n==480)
 self.mInventoryStacks[1].NumItems=20;self.mInventoryStacks[2].NumItems=480
 self.GetItemClassAtIndex=function()return screws end
end
assert(poll("preview").proposal.quantity==480 and depot.n==21000)
StaticFindObject=function()return {MoveInventoryItem=function(_,a,i,b,j)
 assert(a==depot and b==asm and i==1 and j==1)
 b.n=b.n+480;a.n=a.n-480;return true
end}end
assert(tick("sent").lastFrames.quantity==480 and depot.n==20520 and asm.n==489)
assert(tick("holding").checks.frameScrews=="stocked")
-- At full capacity, the second bay provides the split instead.
depot.n=24000;depot.mInventoryStacks={{NumItems=500},{NumItems=500}}
asm.n=9
assert(tick("holding").checks.frameScrews=="wait for slot")
local backup=unit("StorageContainerMk2",2147267555,100100,-87750,14800,500,screws)
backup.mInventoryStacks[1].NumItems=500
backup.CanSplitStackAtIdx=yes;backup.SplitStackAtIdx=depot.SplitStackAtIdx
StaticFindObject=function()return {MoveInventoryItem=function(_,a,i,b,j)
 assert(a==backup and b==asm and i==1 and j==1)
 b.n=b.n+480;a.n=a.n-480;return true
end}end
assert(tick("sent").lastFrames.quantity==480 and depot.n==24000 and backup.n==20 and asm.n==489)
local screwDock=unit("StorageContainerMk2",2146501864,83650,-71950,14400,28,screws)
StaticFindObject=function()return {MoveInventoryItem=function(_,a,i,b,j)
 assert(a==depot and b==screwDock and j==1)
 b.n=b.n+500;a.n=a.n-500;return true
end}end
assert(tick("sent").last.quantity==500 and depot.n==23500 and screwDock.n==528)
frames=nil
local rip=named("Desc_IronPlateReinforced_C")
local rod=named("Desc_IronRod_C")
local hm=unit("StorageContainerMk2",2147267460,100100,-79150,16000,209,rip)
local hm2=unit("StorageContainerMk2",2147267459,100100,-79750,16000,12,rip)
local c1=unit("StorageContainerMk2",2146501829,83650,-73850,14400,131,rip)
local work=unit("AssemblerMk1",2146833949,66183,-87044,11140,1,rip)
local fm=actors.Build_AssemblerMk1_C[3]
work.GetItemClassAtIndex=function(_,i)if i==0 then return rip else return rod end end
local rods=59
work.GetNumItems=function(_,it)if it==rip then return work.n end;return rods end
fm.IsProductionPaused=no;fm.GetCurrentRecipe=function()return named("Recipe_ModularFrame_C")end
c1.mInventoryStacks[1].NumItems=100
c1.CanSplitStackAtIdx=yes
function c1:SplitStackAtIdx(i,n)
 assert(i==0 and n==30)
 self.mInventoryStacks[1].NumItems=70;self.mInventoryStacks[2].NumItems=30
 self.GetItemClassAtIndex=function()return rip end
end
framePlates="2146929165"
assert(tick("holding").checks.framePlates=="holding")
rods=60
assert(poll("preview").proposal.quantity==30 and c1.n==131)
StaticFindObject=function()return {MoveInventoryItem=function(_,a,i,b,j)
 assert(a==c1 and b==work and i==1 and j==0)
 b.n=b.n+30;a.n=a.n-30;return true
end}end
assert(tick("sent").plateReceipts["2146833949"].quantity==30 and c1.n==101 and work.n==31)
assert(tick("holding").checks.framePlates=="plate reserve")
hm2.n=20
assert(tick("holding").checks.framePlates=="plate reserve")
hm2.n=21;hm.mInventoryStacks[1].NumItems=30;work.n=0
assert(poll("preview").proposal.from=="Build_StorageContainerMk2_C_2147267460")
framePlates=nil
local frame=named("Desc_ModularFrame_C")
local frameDock=unit("StorageContainerMk2",2147112479,131350,-850,18800,4,frame)
frameDock.mInventoryStacks[1].NumItems=4
local hmf=unit("ManufacturerMk1",2146929165,67150,-83863,11140,6,frame)
local plant=actors.Build_ManufacturerMk1_C[#actors.Build_ManufacturerMk1_C]
local pipe=named("Desc_SteelPipe_C")
local enc=named("Desc_SteelPlateReinforced_C")
local enough=false
plant.GetCurrentRecipe=function()return named("Recipe_ModularFrameHeavy_C")end
plant.IsProductionPaused=no
hmf.GetSizeLinear=function()return 4 end
hmf.GetItemClassAtIndex=function(_,s)return ({frame,pipe,enc,screws})[s+1]end
hmf.GetNumItems=function(_,t)if t==frame then return hmf.n end;if t==screws and not enough then return 119 end;return 200 end
assert(tick("holding").checks.c3==nil)
c3="2147112479"
assert(tick("holding").checks.c3=="other inputs")
enough=true
assert(poll("preview").proposal.quantity==4 and hmf.n==6)
StaticFindObject=function()return {MoveInventoryItem=function(_,a,i,b,j)
 assert(a==frameDock and b==hmf and i==0 and j==0)
 hmf.n=hmf.n+4;frameDock.n=0;return true
end}end
assert(tick("sent").c3Frames==4 and hmf.n==10)
assert(tick("holding").checks.c3=="stocked")
local destFrame=unit("StorageContainerMk2",2147267359,102300,-87150,16000,0,frame)
frameDock.n=50;frameDock.mInventoryStacks[1].NumItems=50
move(frameDock,destFrame)
assert(destFrame.n==50 and hmf.n==10 and poll("status").c3Storage.quantity==50)
local newPlate=unit("StorageContainerMk2",2147112478,130650,-850,18800,200,t)
move(newPlate,other)
assert(other.n==800)
other.n=600
c3=nil
local heavy=named("Desc_ModularFrameHeavy_C")
local casing=named("Desc_AluminumCasing_C")
local input=unit("Blender",2146934711,91250,96850,12000,21,heavy)
local blender=actors.Build_Blender_C[1]
blender.IsProductionPaused=no
blender.GetCurrentRecipe=function()return named("Recipe_FusedModularFrame_C") end
unit("StorageContainerMk2",2146934603,86750,97100,12000,0)
local staging=unit("StorageContainerMk2",2146934606,88850,97100,12000,0,heavy)
local supply=unit("StorageContainerMk2",2147267458,102300,-79150,16000,1699,casing)
local receivingN=unit("StorageContainerMk2",2146934710,89700,97100,12000,500,casing)
n2="2146934711"
assert(tick("holding").checks.n2=="reserve")
supply.n=1700
StaticFindObject=function()return {MoveInventoryItem=function(_,a,i,b,j)
 assert(a==supply and b==receivingN and i==0 and j==1)
 a.n=a.n-200;b.n=b.n+200;return true
end}end
assert(poll("preview").status=="ready" and supply.n==1700)
assert(tick("sent").n2Delivery.quantity==200 and supply.n==1500)
assert(tick("holding").checks.n2=="stocked")
local ctl=unit("ManufacturerMk1",2147395437,65801.64,-92662.65,11140.49,49,heavy)
local ac=actors.Build_ManufacturerMk1_C[#actors.Build_ManufacturerMk1_C]
ac.IsProductionPaused=no
ac.GetCurrentRecipe=function()return named("Recipe_SpaceElevatorPart_5_C")end
ctl.GetItemClassAtIndex=function(_,i)assert(i==2);return heavy end
ctl.mInventoryStacks[3]={NumItems=50}
staging.GetCanBeRearranged=yes; staging.CanSplitStackAtIdx=yes
staging.SplitStackAtIdx=function(_,i,n)assert(i==0 and n==10 and staging.n==50)end
input.n=12
assert(tick("holding").checks.n2=="stocked")
ctl.n=50
StaticFindObject=function()return {MoveInventoryItem=function(_,a,i,b,j)
 if a==ctl then assert(i==2 and b==staging and j==0);a.n=0;b.n=50
 else assert(a==staging and b==ctl and i==0 and j==2);a.n=10;b.n=40 end
 return true
end}end
assert(poll("preview").status=="ready" and ctl.n==50)
assert(tick("sent").n2Delivery.quantity==10 and ctl.n==40 and staging.n==10)
ctl.n=50;staging.n=0
assert(tick("holding").checks.n2=="stocked")
do
 local original=gs.GetTimeSeconds
 local finished=unit("StorageContainerMk2",91,0,0,0,20,named("Desc_SpaceElevatorPart_5_C"))
 ac.GetOutputInventory=function()return finished end
 local at=183
 gs.GetTimeSeconds=function()return at end
 local function source(n)ctl.n=n;ctl.mInventoryStacks[3].NumItems=n end
 source(45);input.n=6
 assert(tick("holding").checks.n2=="stocked") -- cooldown
 at=184
 input.n=7;assert(tick("holding").checks.n2=="stocked")
 input.n=6;source(44);assert(tick("holding").checks.n2=="stocked")
 source(45);finished.n=19;assert(tick("holding").checks.n2=="stocked")
 finished.n=20;finished.IsLocked=yes;assert(tick("holding").checks.n2=="stocked")
 finished.IsLocked=no
 source(49);ctl.mInventoryStacks[3].NumItems=48;assert(tick("holding").checks.n2=="stocked")
 for n=45,49 do
  source(n);staging.n=0
  local pre=poll("preview")
  assert(pre.status=="ready" and pre.proposal.quantity==n-40 and ctl.n==n)
  staging.SplitStackAtIdx=function(_,i,q)assert(i==0 and q==n-40 and staging.n==n)end
  StaticFindObject=function()return {MoveInventoryItem=function(_,a,i,b,j)
   if a==ctl then assert(i==2 and b==staging and j==0);a.n=0;b.n=n
   else assert(a==staging and b==ctl and i==0 and j==2);a.n=n-40;b.n=40 end
   return true
  end}end
  assert(tick("sent").n2Frames.quantity==n-40 and ctl.n==40 and staging.n==n-40)
  at=at+180
 end
 input.n=12;source(50);staging.n=0;gs.GetTimeSeconds=original
 print("N2 early lots preserve 40 with finished ACU stock, cooldown and slot checks")
end
local spareCase=unit("StorageContainerMk2",2147267656,100100,-79750,14800,1699,casing)
receivingN.n=399
assert(tick("holding").checks.n2=="reserve")
spareCase.n=1700
assert(poll("preview").status=="ready" and spareCase.n==1700)
StaticFindObject=function()return {MoveInventoryItem=function(_,a,i,b,j)
 assert(a==spareCase and b==receivingN and i==0 and j==1)
 a.n=a.n-200;b.n=b.n+200;return true
end}end
assert(tick("sent").n2Delivery.source==1700 and spareCase.n==1500 and supply.n==1500)
assert(tick("holding").checks.n2=="reserve")
n2=nil
print("N2 casing reserve, heavy frame reserve, cooldown and preview passed")
print("C3 delivery, input checks and frame and plate overflow passed")
print("Full bay fallback, C1 screw resupply and frame plate reserves passed")
do
local function recipeUnit(cls,n,x,y,z,count,it,rec)
 local inv=unit(cls,n,x,y,z,count,it)
 local list=actors["Build_"..cls.."_C"]
 local m=list[#list]
 m.IsProductionPaused=no
 m.GetCurrentRecipe=function()return named("Recipe_"..rec.."_C")end
 return m,inv
end
for i,n in ipairs({"2146579322","2146579321","2146579320"})do
 recipeUnit("ConstructorMk1",n,57650+i*1000,-111450,12800,0,nil,"SteelPipe")
end
local ingot=named("Desc_SteelIngot_C")
local iron,coal=named("Desc_OreIron_C"),named("Desc_Coal_C")
local feed=unit("StorageContainerMk2",2146579248,61950,-111400,12800,0,ingot)
local out=unit("StorageContainerMk2",2146579247,62850,-111400,12800,0,pipe)
local onboard=unit("StorageContainerMk2",2147267614,102300,-81950,14800,50,pipe)
local foundries={}
local raw=unit("Fake",111,0,0,0,0,iron)
raw.GetItemClassAtIndex=function(_,i)if i==0 then return iron else return coal end end
for i,n in ipairs({"2146732626","2146732099","2146731495","2146714385"})do
 local m,stack=recipeUnit("FoundryMk1",n,62777-i*1000,-100329,11796,100,ingot,"IngotSteel")
 stack.mInventoryStacks[1].NumItems=100
 m.GetInputInventory=function()return raw end
 foundries[i]=stack
end
c4="2146579248"
assert(tick("holding").checks.c4=="protect ore and coal")
local lastFoundry=actors["Build_FoundryMk1_C"][#actors["Build_FoundryMk1_C"]]
local rich=unit("Fake",112,0,0,0,100,iron)
rich.GetItemClassAtIndex=raw.GetItemClassAtIndex
lastFoundry.GetInputInventory=function()return rich end
assert(poll("preview").proposal.from=="Build_FoundryMk1_C_2146714385")
lastFoundry.GetInputInventory=function()return raw end
local backup,reserve=recipeUnit("FoundryMk1",2147110039,59853,-98104,10146,98,ingot,"IngotSteel")
backup.GetInputInventory=function()return rich end
reserve.mInventoryStacks[1].NumItems=98
local peer,buf=recipeUnit("ConstructorMk1",2147106556,58719,-98125,10143,94,ingot,"SteelPipe")
assert(tick("holding").checks.c4=="protect ore and coal")
buf.n=95
assert(poll("preview").proposal.from=="Build_FoundryMk1_C_2147110039" and feed.n==0)
rich.n=94
assert(tick("holding").checks.c4=="protect ore and coal")
rich.n=100
peer.IsProductionPaused=yes
assert(tick("holding").checks.c4=="protect ore and coal")
raw.n=100
foundries[2].n=0;foundries[3].n=0
assert(tick("holding").checks.c4=="protect original belts")
foundries[2].n=100
assert(poll("preview").proposal.quantity==100 and feed.n==0)
move(foundries[1],feed)
assert(poll("status").c4Intake.quantity==100 and feed.n==100)
out.n=40;out.mInventoryStacks[1].NumItems=40
local pipes=5
hmf.GetNumItems=function(_,t)assert(t==pipe);return pipes end
StaticFindObject=function()return {MoveInventoryItem=function(_,a,i,b,j)
 assert(a==out and b==hmf and i==0 and j==1)
 pipes=pipes+a.n;a.n=0;return true
end}end
assert(tick("sent").c4Delivery.quantity==40 and pipes==45)
out.n=200;out.mInventoryStacks[1].NumItems=200
move(out,onboard)
assert(onboard.n==250 and poll("status").c4Storage.quantity==200)
c4=nil
do
local stock=unit("StorageContainerMk2",2147267426,100100,-81350,16000,1049,enc)
local incoming=3
hmf.GetItemClassAtIndex=function(_,i)assert(i==2);return enc end
hmf.GetNumItems=function(_,t)assert(t==enc);return incoming end
stock.mInventoryStacks[1].NumItems=100
frameBeams="2147267426"
assert(tick("holding").checks.frameBeams=="warehouse reserve")
stock.n=1100
stock.CanSplitStackAtIdx=yes
stock.SplitStackAtIdx=function(self,i,n)
 assert(i==0 and n==50)
 self.mInventoryStacks[1].NumItems=50;self.mInventoryStacks[2].NumItems=50
end
assert(poll("preview").proposal.quantity==50 and stock.n==1100)
StaticFindObject=function()return {MoveInventoryItem=function(_,v,i,w,j)
 assert(v==stock and w==hmf and i==0 and j==2)
 stock.n=stock.n-50;incoming=incoming+50;return true
end}end
assert(tick("sent").frameBeamDelivery.quantity==50 and stock.n==1050 and incoming==53)
assert(tick("holding").checks.frameBeams=="stocked")
frameBeams=nil
print("HM-1 northern beam reserve, split, preview and dispatch passed")
end
print("C4 ore reserve, loaded belts, preview, heavy frames and overflow passed")
end
do
local cement,beam=named("Desc_Cement_C"),named("Desc_SteelPlate_C")
local src=unit("StorageContainerMk2",2146501830,83650,-73150,14400,1200,cement)
local hub=unit("StorageContainerMk2",2147267621,100100,-81350,14800,3000,cement)
local dst=unit("AssemblerMk1",2146249332,62577,-104029,11847,3)
local a=actors.Build_AssemblerMk1_C[#actors.Build_AssemblerMk1_C]
a.GetCurrentRecipe=function()return named("Recipe_EncasedIndustrialBeam_C")end
a.IsProductionPaused=no
dst.GetItemClassAtIndex=function(_,i)if i==1 then return cement end;return beam end
local stock=48
dst.GetNumItems=function(self,t)if t==beam then return stock end;assert(t==cement);return self.n end
beams="2146249332"
stock=47;assert(tick("holding").checks.beams=="wait for beams");stock=48
src.n=919;assert(tick("holding").checks.beams=="C1 reserve");src.n=1200
hub.n=2999;src.IsLocked=yes;assert(tick("holding").checks.beams=="warehouse reserve");hub.n=3000;src.IsLocked=no
src.mInventoryStacks[1].NumItems=500
src.CanSplitStackAtIdx=no
assert(tick("holding").checks.beams=="wait for slot")
src.CanSplitStackAtIdx=yes
assert(poll("preview").proposal.quantity==120 and src.n==1200)
src.mInventoryStacks[1].NumItems=200
assert(poll("preview").proposal.quantity==200 and src.n==1200 and dst.n==3)
StaticFindObject=function()return {MoveInventoryItem=function(_,v,i,w,j)
 assert(v==src and w==dst and i==0 and j==1)
 src.n=src.n-200;dst.n=dst.n+200;return true
end}end
assert(tick("sent").beamConcrete==200 and src.n==1000 and dst.n==203)
assert(tick("holding").checks.beams=="stocked")
beams=nil
print("C1 beam reserves and concrete delivery passed")
end
do
 n3="2145915192"
 assert(tick("holding").checks.n3=="check cooling line")
 local function machine(cls,key,x,y,recipe)
  unit(cls,key,x,y,13600,0)
  local rows=actors["Build_"..cls.."_C"]
  local actor=rows[#rows]
  actor.GetCurrentRecipe=function()return named(recipe)end
  actor.IsProductionPaused=no
  return actor
 end
 machine("Blender",2145915192,87800,88250,"Recipe_CoolingSystem_C")
 local asm=machine("AssemblerMk1",2145915289,84150,88200,"Recipe_HeatSink_C")
 local item=named("Desc_AluminumPlate_C")
 local src=unit("StorageContainerMk2",2147267619,100100,-83150,14800,4199,item)
 local dst=unit("StorageContainerMk2",2145915191,89350,88000,13600,0,item)
 assert(tick("holding").checks.N3AluminumPlate=="reserve")
 src.n=4200
 asm.IsProductionPaused=yes
 assert(tick("holding").checks.n3=="check cooling line")
 asm.IsProductionPaused=no
 assert(poll("preview").proposal.quantity==200 and src.n==4200)
 StaticFindObject=function()return {MoveInventoryItem=function(_,v,i,w,j)
  assert(v==src and w==dst and i==0 and j==0)
  src.n=src.n-200;dst.n=dst.n+200;return true
 end}end
 assert(tick("sent").n3Delivery.AluminumPlate.quantity==200 and dst.n==200)
 src.n=5000;dst.n=400
 assert(tick("holding").checks.N3AluminumPlate=="stocked")
 n3=nil
end
do
 c5="2147379979"
 local item=named("Desc_CopperSheet_C")
 local dst=unit("StorageContainerMk2",2147267493,102300,-89350,14800,2450,item)
 local src=unit("StorageContainerMk2",2147379979,151650,-8550,18800,99,item)
 src.mInventoryStacks[1].NumItems=99
 assert(tick("holding").checks.c5=="check C5")
 local u
 for _,pair in ipairs({{2147380307,139450},{2147380199,145450}}) do
  unit("ConstructorMk1",pair[1],pair[2],-8600,18800,0)
  u=actors.Build_ConstructorMk1_C[#actors.Build_ConstructorMk1_C]
  u.IsProductionPaused=no
  u.GetCurrentRecipe=function()return named("Recipe_CopperSheet_C")end
 end
 assert(tick("holding").checks.c5=="accumulating")
 src.n=100;src.mInventoryStacks[1].NumItems=100
 u.IsProductionPaused=yes
 assert(tick("holding").checks.c5=="check C5")
 u.IsProductionPaused=no
 assert(poll("preview").proposal.quantity==100 and src.n==100)
 StaticFindObject=function()return {MoveInventoryItem=function(_,v,i,w,j)
  assert(v==src and w==dst and i==0 and j==1)
  src.n=src.n-100;dst.n=dst.n+100;return true
 end}end
 assert(tick("sent").c5Sheets==100 and dst.n==2550 and src.n==0)
 src.n=100;dst.n=2700
 assert(tick("holding").checks.c5=="accumulating")
 dst.n=3401
 assert(tick("holding").checks.c5=="stocked")
 c5=nil
end
do
 local coal,water=named("Desc_Coal_C"),named("Desc_Water_C")
 local src=unit("TrainDockingStation",2146539189,79490,-90235,9336,2400,coal)
 local dock=actors.Build_TrainDockingStation_C[1]
 dock.GetInventory=dock.GetStorageInventory;dock.GetIsInLoadMode=no;dock.IsLoadUnloading=no
 src.GetSizeLinear=function()return 48 end
 for i=1,48 do src.mInventoryStacks[i]={NumItems=100} end
 src.GetItemClassAtIndex=function(self,i) if i*100<self.n then return coal end end
 local dst=unit("GeneratorCoal",2147386182,56452,-101077,10031,0,coal)
 local gen=actors.Build_GeneratorCoal_C[1]
 gen.GetFuelInventory=gen.GetStorageInventory;gen.IsProductionPaused=no
 dst.GetItemClassAtIndex=function(self,i)if i==1 then return water elseif self.n>0 then return coal end end
 dst.GetNumItems=function(self,c)return c==water and 50 or self.n end
 coalDock="2146539189"
 assert(tick("holding").checks.westCoal=="platform reserve")
 src.n=2500;dock.IsLoadUnloading=yes;assert(tick("holding").checks.westCoal=="platform busy")
 dock.IsLoadUnloading=no;gen.IsProductionPaused=yes;assert(tick("holding").checks.westCoal=="holding")
 gen.IsProductionPaused=no;dst.n=9;assert(tick("holding").checks.westCoal=="waiting for slot")
 dst.n=0
 assert(poll("preview").proposal.quantity==100 and src.n==2500)
 StaticFindObject=function()return {MoveInventoryItem=function(_,v,i,w,j)
  assert(v==src and w==dst and i==24 and j==0)
  src.n=src.n-100;dst.n=dst.n+100;return true
 end}end
 assert(tick("sent").totals.Desc_Coal_C==100 and src.n==2400 and dst.n==100)
 coalDock=nil
 print("Hamburg coal reserve, docking, slot and debit tests passed")
end
StaticFindObject=saved
mine.n=800;dest.n=2;bad=true
tick("stopped");bad=false;tick("stopped")
assert(mine.n==800 and dest.n==2)
print("C1 reserve, restock, preview, failure lockout passed")
