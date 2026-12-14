-- Fake inventory, signs and FIN pole. No native objects or game access.
local yes=function() return true end
local world={IsValid=yes,GetAddress=function()return 77 end}
local function named(name,x)
    return {IsValid=yes,GetWorld=function()return world end,
        GetFName=function()return {ToString=function()return name end}end,
        K2_GetActorLocation=function()return {X=x*100,Y=0,Z=0}end,
        K2_GetActorRotation=function()return {Yaw=0}end}
end
local function inv(n)
    return {n=n,t=named("cement"),IsValid=yes,GetSizeLinear=function()return 1 end,
        GetItemClassAtIndex=function(self,i)assert(i==0);if self.n>0 then return self.t end end,
        GetNumItems=function(self)return self.n end}
end
local stock,spare,pack=inv(90),inv(0),inv(5)
local a,b,pole=named("A"),named("B"),named("BEACON",0)
function a:GetStorageInventory() return stock end
function b:GetStorageInventory() return spare end
function pole:netFunc_setColor(r,g,b,i) self.color={r,g,b};assert(i==3) end
local cfg={session="test",bill={cement=100},lamps={{key="1A",p={0,0,0}}},faces={},
    bays={{key="1A02",short="CONCRETE",target=150,code="cement",bins={"A","B"}}}}
cfg.bays[2]={key="2B02",short="SPARE"}
local signs,data={},{}
for x,key in ipairs({"PA0","PA1","PA2","PA3","1A02","PB1","PB6","D1A02","D1A00","PA5","PA6","D2B02"})do
    local s=named("S"..x,x)
    function s:CopySettings()
        return {IsValid=yes,mPrefabSignData={TextElementData={0,0,Add=function(t,k,v)t[k]=v end},
            ForegroundColor={},BackgroundColor={}}}
    end
    function s:PasteSettings(clip) data[key]=clip.mPrefabSignData.TextElementData.Name;return true end
    signs[x]=s
    cfg.faces[x]={key=key,p={x,0,0},yaw=0}
end
local player={IsValid=yes,HasAuthority=yes,IsA=yes,GetInventory=function()return pack end}
local session="test"
local game={IsValid=yes,IsA=yes,GetSessionName=function()return {ToString=function()return session end}end}
local gs={IsValid=yes,GetGameState=function()return game end,IsGamePaused=function()return false end,GetTimeSeconds=function()return 100 end}
local helpers={GetWorld=function()return world end,GetGameplayStatics=function()return gs end,
    GetPlayerController=function()return {IsValid=yes,Pawn=player}end}
local bins={a,b}
FindAllOf=function(k)return ({Build_StorageContainerMk2_C=bins,Build_IndicatorPole_C={pole},Build_StandaloneWidgetSign_SmallVeryWide_C=signs})[k]end
LoopInGameThreadWithDelay=function(ms)assert(ms==7500)end
local create=dofile("hub-displays.lua")
local original=io.open
io.open=function()return {read=function()return "" end,close=function()end}end
local totals={}
local read=create(helpers,".",{decode=function()return cfg end},
    {construction=function()return {totals=totals}end})
local r=read("refresh")
assert(r.mode=="online",r.fault)
assert(r.short[1].qty==5 and data.PA2:find("%-5") and r.atTarget==0)
assert(read("refresh").changed==0)
local originalPlayer=player
player={IsValid=yes,HasAuthority=yes,HasActiveDriver=yes,IsA=function(_,cls)return cls=="/Script/FactoryGame.FGWheeledVehicle" end}
assert(read("refresh").short[1].qty==10 and data.PA1=="BINS ONLY   /   SHORT")
player=originalPlayer
assert(read("refresh").short[1].qty==5)
assert(data.PB6=="0/1 MET  LOW 1A02 CONCRETE" and r.refill.lowest.need==60)
stock.n=0
read("refresh")
assert(data.PB1=="0/1   OUT  1A02 CONCRETE" and not r.refill.lowest)
stock.n=90
read("refresh")
assert(not data.PB1:find("OUT") and #r.refill.empty==0)
cfg.orders={{label="CTRL",key="2B02",requirements={{code="cement",qty=100}}}}
read("refresh")
assert(data.D2B02=="CTRL  1A02 -10")
stock.n=150
read("refresh")
assert(data.D2B02=="CTRL  KIT IN BINS")
assert(r.atTarget==1 and r.ready==1 and data.PA2:find("95") and pole.color[2]==1)
pack.n=100
read("refresh")
assert(data.PA1=="KIT IN BACKPACK")
local lookup=FindAllOf
local gen={}
for i,p in ipairs({{592,-599},{612,-599},{614,-625},{588,-692}})do
    local unit=named("G"..i)
    function unit:K2_GetActorLocation()return {X=p[1]*100,Y=p[2]*100,Z=11600}end
    function unit:IsProducing()return self.run end
    function unit:GetCurrentPotential()return self.pct end
    unit.run=i<4;unit.pct=1;gen[i]=unit
end
FindAllOf=function(k)if k=="Build_GeneratorFuel_C" then return gen end return lookup(k) end
assert(read("refresh").south.running==3)
gen[2].pct=0.5
assert(read("refresh").south.trimmed[1]=="G2 50%")
gen[2].run=false
assert(read("refresh").south.off[1]=="G2")
table.remove(gen,1)
assert(read("refresh").south.missing[1]=="G1")
local works=named("P1",1261.5)
function works:K2_GetActorLocation()return {X=126150,Y=53600,Z=13200}end
function works:HasPower()return true end
function works:IsProducing()return false end
FindAllOf=function(k)if k=="Build_OilRefinery_C" then return {works} end return lookup(k) end
read("refresh")
assert(r.works.installed==1 and r.works.powered==1 and r.works.running==0)
assert(#r.short==0 and #r.picks==0 and data.PA2:find("POWERED"))
local rows={}
local function machines(class,y,xs)
    rows[class]={}
    for i,x in ipairs(xs) do
        local m=named(class..i,x)
        function m:K2_GetActorLocation()return {X=x*100,Y=y*100,Z=13200}end
        m.HasPower=works.HasPower
        m.IsProducing=works.IsProducing
        m.feed=inv(0)
        function m:GetInputInventory()return self.feed end
        rows[class][i]=m
    end
end
machines("Build_OilRefinery_C",536,{1261.5,1275.5})
machines("Build_ConstructorMk1_C",531,{1293,1303,1313,1361})
machines("Build_FoundryMk1_C",530.5,{1334,1346})
machines("Build_AssemblerMk1_C",533.5,{1376.25})
FindAllOf=function(k)return rows[k] or lookup(k)end
local function feed(m,item)
    m.feed.n=1
    m.feed.t=named("Desc_"..item.."_C")
end
feed(rows.Build_OilRefinery_C[1],"Water")
feed(rows.Build_AssemblerMk1_C[1],"CopperIngot")
read("refresh")
assert(data.PA1=="OUT   BX COAL QZ" and #r.works.missing==3)
feed(rows.Build_OilRefinery_C[2],"Coal")
feed(rows.Build_ConstructorMk1_C[1],"RawQuartz")
feed(rows.Build_ConstructorMk1_C[2],"OreBauxite")
read("refresh")
assert(data.PA1=="5 INPUTS PRESENT")
local chain=named("Chain",0)
chain.mTotalLength=58874
chain.mConnection1=named("Port",0)
function chain.mConnection1:GetOwner()return named("Build_ConveyorLiftMk1_C_2147319990",0)end
chain.mNumItems=531
local function fakeBelt(length,slots,suffix)
    local c=named("Belt"..suffix,0)
    c.mTotalLength,c.mNumItems=length,slots
    c.mConnection1=named("Outlet",0)
    function c.mConnection1:GetOwner()return named("Build_ConveyorBeltMk3_C_"..suffix,0) end
    return c
end
local qz=fakeBelt(112985,992,"2147134091")
local bx=fakeBelt(36982,335,"2147230239")
rows.FGConveyorChainActor={chain,qz,bx}
local function sample(t,k)
    gs.GetTimeSeconds=function()return t end
    chain.mLeadItemIndex=k
    bx.mLeadItemIndex=(318+(t-101)*2)%335
    qz.mLeadItemIndex=(984+t-101)%992
    read("refresh")
    return r.works.coalPerMin
end
rows.Build_ConstructorMk1_C[1].feed.n=0
assert(not sample(101,520) and data.PA1=="OUT   RAW QUARTZ")
assert(not sample(116,527))
assert(sample(131,4)==30)
assert(data.PA3=="BX 120  COAL 30  QZ 60 /m")
assert(r.works.bauxitePerMin==120 and r.works.quartzPerMin==60)
local subsystem=named("FactoryClock",0)
rows.FGConveyorChainSubsystem={subsystem}
subsystem.mServerFactoryTickTime=500
sample(251,200)
subsystem.mServerFactoryTickTime=515
chain.mLeadItemIndex=215
bx.mLeadItemIndex=(bx.mLeadItemIndex+30)%335
qz.mLeadItemIndex=(qz.mLeadItemIndex+15)%992
gs.GetTimeSeconds=function()return 281 end
read("refresh")
assert(r.works.pace==50 and r.works.factoryRates.coalPerMin==60 and r.works.coalPerMin==30)
assert(data.PA3=="BX 120  COAL 60  QZ 60 /m")
subsystem.mServerFactoryTickTime=515
sample(341,220)
assert(not r.works.pace)
rows.FGConveyorChainSubsystem=nil
sample(101,520)
sample(116,527)
assert(sample(131,4)==30)
qz.mTotalLength=0
assert(r.works.sheets==nil and not r.works.casings)
local crate=named("Build_StorageContainerMk2_C_2147319594",0)
local sheets=inv(29)
sheets.t=named("Desc_AluminumPlate_C")
function crate:GetStorageInventory()return sheets end
bins[3]=crate
read("refresh")
assert(r.works.sheets==29 and r.stocked==1)
assert(data.PA5=="BIN SHEETS 29  >  1A03")
local dock=named("Build_TrainDockingStation_C_2147179688",0)
local cargo=inv(17)
local casing=named("Desc_AluminumCasing_C")
function cargo:GetSizeLinear()return 3 end
function cargo:GetItemClassAtIndex(i)return i==1 and casing or sheets.t end
function cargo:GetNumItems(t)return t==casing and 6 or 17 end
function dock:GetInventory()return cargo end
rows.Build_TrainDockingStation_C={dock}
read("refresh")
assert(r.works.platform.sheets==17 and r.works.platform.casings==6)
assert(data.PA5=="P1 SHEETS 46  >  1A03" and r.stocked==1)
casing=named("unexpected")
read("refresh")
assert(not r.works.platform and data.PA5=="BIN SHEETS 29  >  1A03")
rows.Build_TrainDockingStation_C=nil
sheets.t=named("Desc_AluminumCasing_C")
read("refresh")
assert(r.works.sheets==nil)
bins[3]=nil
assert(sample(132,4)==30)
assert(data.PA3=="BX 120  COAL 30  QZ - /m")
assert(not sample(201,90))
assert(not r.works.bauxitePerMin)
assert(not sample(101,80))
assert(sample(131,110)==60)
assert(not sample(161,90))
assert(not sample(171,-1))
rows.FGConveyorChainActor=nil
rows.Build_OilRefinery_C[1].feed=nil
read("refresh")
assert(data.PA1=="CHECK   /   INPUTS" and r.works.missing==nil)
FindAllOf=lookup
read("refresh")
assert(not r.works and data.PA1=="KIT IN BACKPACK")
local extra=named("PB2",13)
extra.CopySettings=signs[1].CopySettings
function extra:PasteSettings(clip) data.PB2=clip.mPrefabSignData.TextElementData.Name;return true end
signs[13]=extra;cfg.faces[13]={key="PB2",p={13,0,0},yaw=0}
local function c1machine(x,y)
 local v=named("C1")
 function v:K2_GetActorLocation()return {X=x,Y=y,Z=14400}end
 v.HasPower=yes;v.IsProducing=yes
 return v
end
local cn={c1machine(83600,-65850),c1machine(83600,-66850),c1machine(83600,-67850)}
local asm=c1machine(83850,-69400)
FindAllOf=function(k)return ({Build_ConstructorMk1_C=cn,Build_AssemblerMk1_C={asm}})[k] or lookup(k) end
for _,n in ipairs({"1830","1829","1865","1866","1864"})do
 local b=named("Build_StorageContainerMk2_C_214650"..n)
 b.GetStorageInventory=function()return inv(0)end
 bins[#bins+1]=b
end
local function page(t,expected)
 gs.GetTimeSeconds=function()return t end
 read("refresh")
 read("refresh")
 assert(data.PB2==expected,tostring(data.PB2).." "..tostring(r.fault))
end
page(100,"C1  4/4 RUN  ROCK 0")
page(120,"C1 CONC 0  >  1A02")
page(140,"C1 REINF 0  >  2A01")
for _,y in ipairs({-65850,-66850,-67850,-69300,-70500,-71500})do
 local v=c1machine(84150,y)
 v.K2_GetActorLocation=function()return {X=84150,Y=y,Z=16000}end
 cn[#cn+1]=v
end
for _,n in ipairs({"3506","3505"})do
 local b=named("Build_StorageContainerMk2_C_214642"..n)
 b.GetStorageInventory=function()return inv(0)end
 bins[#bins+1]=b
end
page(170,"C2  UPSTAIRS  /  C1 WEST")
page(190,"C2 CABLE 0  >  1B01")
local counted=inv(20)
counted.t=named("Desc_Cable_C")
bins[#bins].GetStorageInventory=function()return counted end
page(210,"C2  6/6 RUN   CU 0")
totals.Desc_Cable_C=40
counted.n=0
page(230,"C2 40/MIN  >  1B01")
totals.Desc_Cable_C=0
page(231,"C2 CABLE 0  >  1B01")
cn[#cn].HasPower=function()return false end
page(230,"C2  POWER  5/6")
table.remove(bins)
page(250,"C2  /  CHECK LINE")
table.remove(bins)
asm.HasPower=function()return false end
page(160,"C1  POWER  3/4")
table.remove(bins)
page(180,"C1  /  CHECK LINE")
while #bins>2 do table.remove(bins)end
for i,key in ipairs({"PB4","PB5","PB3"}) do
 local x=13+i
 local s=named(key,x)
 s.CopySettings=signs[1].CopySettings
 function s:PasteSettings(clip) data[key]=clip.mPrefabSignData.TextElementData.Name;return true end
 signs[x]=s;cfg.faces[x]={key=key,p={x,0,0},yaw=0}
end
local e=named("Build_AssemblerMk1_C_2146587530")
function e:K2_GetActorLocation()return {X=73400,Y=-68950,Z=14000}end
local acu,sc=named("Desc_SpaceElevatorPart_5_C"),named("Desc_ComputerSuper_C")
local input={IsValid=yes,GetSizeLinear=function()return 2 end,
 GetItemClassAtIndex=function(_,i)return i==0 and sc or acu end,
 GetNumItems=function(_,t)return t==sc and 17 or 31 end}
function e:GetInputInventory()return input end
e.HasPower=yes;e.IsProducing=yes
FindAllOf=function(k)if k=="Build_AssemblerMk1_C" then return {e} end return lookup(k)end
for _,n in ipairs({"7386","7528","7388"})do
 local v=named("Build_StorageContainerMk2_C_214658"..n)
 v.GetStorageInventory=function()return inv(0)end
 bins[#bins+1]=v
end
local function lobby(t)
 gs.GetTimeSeconds=function()return t end
 read("refresh");read("refresh")
end
lobby(190)
assert(r.elevator.cycles==15 and data.PB4=="E1  RUN  15 CYCLES" and data.PB5:find("NORTH 05"))
lobby(200)
assert(data.PB4:find("102 ACU 0  IN 31") and data.PB5:find("104 SC 0  IN 17"))
lobby(210)
assert(data.PB4:find("NORTH") and data.PB5:find("SOUTH"))
do
 local function line(id,x,codes)
    local v=named("Build_AssemblerMk1_C_214658"..id)
    function v:K2_GetActorLocation()return {X=x,Y=-68950,Z=14000}end
    function v:GetInputInventory()
        return {IsValid=yes,GetSizeLinear=function()return 2 end,
         GetItemClassAtIndex=function(_,i)return named("Desc_"..codes[i+1].."_C")end,
         GetNumItems=function()return 20 end}
    end
    v.HasPower=yes;v.IsProducing=yes
    return v
 end
 local rods=line("7643",70150,{"Stator","CircuitBoardHighSpeed"})
 local magnet=line("7642",71750,{"SpaceElevatorPart_2","ElectromagneticControlRod"})
 local prev=FindAllOf
 FindAllOf=function(k)if k=="Build_AssemblerMk1_C" then return {e,rods,magnet} end return prev(k)end
 for _,n in ipairs({"7529","7527","7387","7385"})do
    local v=named("Build_StorageContainerMk2_C_214658"..n)
    v.GetStorageInventory=function()return inv(0)end
    bins[#bins+1]=v
 end
 lobby(220)
 assert(r.elevator.magnet.cycles==4 and r.elevator.magnet.rodCycles==6 and data.PB5:find("MFG 0"))
 lobby(230);assert(data.PB4:find("STATOR 20") and data.PB5:find("RODS 20"))
 magnet.HasPower=function()return false end
 lobby(220);assert(data.PB4:find("MFG OFF"))
 for _=1,4 do table.remove(bins)end
 FindAllOf=prev
end
e.HasPower=function()return false end
lobby(240)
assert(data.PB4:find("OFF"))
table.remove(bins)
lobby(250)
assert(r.elevator.fault and data.PB4:find("CHECK"))
while #bins>2 do table.remove(bins)end
local machines={}
local qty=8
for i,x in ipairs({70750,73800})do
    local v=named("R2"..i)
    function v:K2_GetActorLocation()return {X=x,Y=-68550,Z=15800}end
    v.HasPower=yes;v.IsProducing=yes
    function v:GetInputInventory()
        return {IsValid=yes,GetSizeLinear=function()return 3 end,
          GetItemClassAtIndex=function(_,i)return named("Desc_"..({"Cable","CircuitBoard","Plastic"})[i+1].."_C")end,
          GetNumItems=function(_,t)return t:GetFName():ToString()=="Desc_Plastic_C" and qty or 100 end}
    end
    machines[i]=v
end
for _,n in ipairs({8389,8388,8320,8319})do
    local v=named("Build_StorageContainerMk2_C_214634"..n)
    v.GetStorageInventory=function()return inv(0)end
    bins[#bins+1]=v
end
FindAllOf=function(k)if k=="Build_ManufacturerMk1_C" then return machines end return lookup(k)end
lobby(300)
assert(r.electronics.inputs.PLASTIC==16 and data.PB3:find("PLASTIC LOW"))
qty=16;lobby(300);assert(data.PB3:find("2/2 RUN"))
machines[1].HasPower=function()return false end
lobby(300);assert(data.PB3:find("POWER 1/2"))
lobby(270);assert(data.PB3:find("WEST BRIDGE"))
machines[2]=nil;lobby(300);assert(r.electronics.fault and data.PB3:find("CHECK"))
do
    local ws={}
    for i,y in ipairs({90,102})do
        local v=named("W1"..i)
        function v:K2_GetActorLocation()return {X=156950,Y=y*100,Z=16800}end
        v.HasPower=yes;v.IsProducing=yes
        ws[i]=v
    end
    for i,item in ipairs({"SpaceElevatorPart_3","SteelPipe","OreCopper"})do
        local v=named("Build_StorageContainerMk2_C_214610817"..(i-1))
        v.bin=inv(i*4);v.bin.t=named("Desc_"..item.."_C")
        function v:GetStorageInventory()return self.bin end
        bins[#bins+1]=v
    end
    FindAllOf=function(k)if k=="Build_AssemblerMk1_C" then return ws end return lookup(k)end
    lobby(340);assert(r.wiring.ore==12 and r.wiring.pipe==8 and data.PB3=="W1  2/2 RUN  OUT 4")
    ws[1].HasPower=function()return false end
    lobby(340);assert(data.PB3:find("POWER 1/2"))
    bins[#bins].bin.t=named("wrong")
    lobby(340);assert(r.wiring.fault and data.PB3:find("CHECK DOCKS"))
end
while #bins>2 do table.remove(bins)end
FindAllOf=lookup
spare.n=1;spare.t=named("other")
read("refresh")
assert(r.mode=="inspect" and data.PB6:find("MIXED") and pole.color[1]==1)
assert(data.D2B02=="CTRL  CHECK 1A02")
cfg.bays[2].short="OVERFLOW"
read("refresh")
assert(data.D2B02:find("OVERFLOW"))
bins[2]=nil
read("refresh")
assert(r.mode=="inspect" and data["1A02"]:find("MISSING"))
session="other"
assert(read("refresh").mode=="waiting")
io.open=original
print("HM-1 signs, inventory and lamps passed")
