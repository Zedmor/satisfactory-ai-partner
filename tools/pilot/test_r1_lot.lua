-- Offline fixture for the operator's one-shot transfer, including a failed split.
local run=dofile("warehouse.lua")
local function yes()return true end
local function no()return false end
local item={name="Desc_Computer_C"}
local function stock(n)
 local o={IsLocked=no,IsItemAllowed=yes,GetCanBeRearranged=yes,CanSplitStackAtIdx=yes,
    mInventoryStacks={{NumItems=n},{NumItems=0}}}
 function o:GetNumItems(t)assert(t==item);return self.mInventoryStacks[1].NumItems+self.mInventoryStacks[2].NumItems end
 function o:GetItemClassAtIndex(i)if self.mInventoryStacks[i+1].NumItems>0 then return item end end
 function o:IsEmpty()return self:GetNumItems(item)==0 end
 function o:GetSizeLinear()return 2 end
 function o:SplitStackAtIdx(i,n)
    assert(i==0);self.mInventoryStacks[1].NumItems=self.mInventoryStacks[1].NumItems-n
    self.mInventoryStacks[2].NumItems=n
 end
 return o
end
local src,dst,use=stock(26),stock(0),stock(1)
local function actor(n,inv)
 return {name=n,GetStorageInventory=function()return inv end,GetInputInventory=function()return inv end,
    HasPower=yes,HasAuthority=yes}
end
local actors={actor("Build_ManufacturerMk1_C_2147395437",src),actor("Build_ManufacturerMk1_C_2146645683",use),
 actor("Build_StorageContainerMk2_C_2146645568",dst)}
local util={actors=function()return actors end,dist=function()return 0 end,pos=function(v)return v end,id=function(v)return v.name end}
local ctx={valid=function(v)return v~=nil end,pawn={GetInventory=no}}
local p={op="r1_cpu_lot",session="test",item=item.name,quantity=11}
local function call()return run({params=p},ctx,util)end
StaticFindObject=function()return {MoveInventoryItem=function(_,s,i,d,j)
 assert(d.mInventoryStacks[j+1].NumItems==0)
 d.mInventoryStacks[j+1].NumItems=s.mInventoryStacks[i+1].NumItems
 s.mInventoryStacks[i+1].NumItems=0
 return true
end}end
assert(not pcall(call))
src.mInventoryStacks[1].NumItems=28
local pre=call()
assert(pre.reserve==17 and dst:IsEmpty())
p.commit=true;p.slot=pre.slot;p.expected=29
assert(not pcall(call) and dst:IsEmpty())
p.expected=28
dst.CanSplitStackAtIdx=no
assert(not pcall(call) and dst:IsEmpty() and src:GetNumItems(item)==28)
dst.CanSplitStackAtIdx=yes
local receipt=call()
assert(receipt.moved==11 and receipt.after==17 and dst:GetNumItems(item)==11)
assert(not pcall(call))
print("R1 issue reserve, stale preview, declined split and return verified")


-- Same native split operation on the N1 kit, but no ACU stock below 25.
item.name="Desc_ModularFrameHeavy_C"
ctx.pawn.GetInventory=function()return dst end
p={op="n1_issue",session="test",item=item.name,site="pressurizer",core="BP_FrackingCore6"}
dst=stock(0)
src.mInventoryStacks[1].NumItems=49
assert(not pcall(call))
src.mInventoryStacks[1].NumItems=50
local n1=call()
assert(n1.quantity==25 and n1.before==0 and n1.source==50)
p.commit=true;p.slot=n1.slot;p.before=0;p.expected=49
assert(not pcall(call))
p.expected=50
dst.CanSplitStackAtIdx=no
assert(not pcall(call) and dst:IsEmpty() and src:GetNumItems(item)==50)
dst.CanSplitStackAtIdx=yes
assert(call().moved==25 and src:GetNumItems(item)==25 and dst:GetNumItems(item)==25)
assert(not pcall(call))
print("N1 kit, reserve, stale and failed split verified")

item.name="Desc_Wire_C"
src,dst=stock(499),stock(0)
actors={actor("Build_ConstructorMk1_C_2146108366",src)}
p={op="o2_issue",session="test",site="wire",item=item.name}
assert(not pcall(call))
src.mInventoryStacks[1].NumItems=500
local oil=call()
p.commit=true;p.slot=oil.slot;p.before=0;p.expected=500
assert(call().moved==10 and src:GetNumItems(item)==490 and dst:GetNumItems(item)==10)
src.mInventoryStacks[1].NumItems=500
assert(not pcall(call))
print("O2 kit and machine reserve verified")

-- A battery lot is smaller than the original refinery construction lot.
item.name="Desc_ModularFrame_C"
src,dst=stock(49),stock(0)
local frames=actor("Build_AssemblerMk1_C_2146263553",src)
frames.IsProducing=no
local output=stock(50)
local product={name="Desc_SpaceElevatorPart_2_C"}
output.GetItemClassAtIndex=function()return product end
output.GetNumItems=function(_,t)assert(t==product);return 50 end
frames.GetOutputInventory=function()return output end
actors={frames}
p={op="o2_issue",session="test",site="frame",kit="G4-storage",item=item.name}
assert(not pcall(call))
src.mInventoryStacks[1].NumItems=50
frames.IsProducing=yes
assert(not pcall(call))
frames.IsProducing=no
assert(call().quantity==10)
p.commit=true;p.slot=0;p.before=0;p.expected=50
assert(call().moved==10 and src:GetNumItems(item)==40 and dst:GetNumItems(item)==10)
assert(not pcall(call))
print("G4 storage lot, idle check and 40-frame reserve verified")

-- W1/E1 stator route uses the same native inventory split and return.
item.name="Desc_Stator_C"
src,dst,use=stock(6),stock(0),stock(0)
local motor=actor("Build_AssemblerMk1_C_2147122116",src)
local hall=actor("Build_AssemblerMk1_C_2146587643",use)
local dock=actor("Build_StorageContainerMk2_C_2146587527",dst)
motor.GetCurrentRecipe=function()return {name="Recipe_Motor_C"}end
hall.GetCurrentRecipe=function()return {name="Recipe_ElectromagneticControlRod_C"}end
local function endport(owner,name)
 owner.GetAddress=function(o)return o.name end
 local link={name=name,GetOwner=function()return owner end}
 return {IsConnected=yes,GetConnection=function()return link end}
end
local chain={mConnection0=endport(dock,"Output1"),mConnection1=endport(hall,"Input0"),
 mLeadItemIndex=-1,mTailItemIndex=-1,GetAddress=function()return 17 end}
actors={motor,hall,dock,{name="Build_ConveyorLiftMk1_C_2146587525",mConveyorChainActor=chain},
 {name="Build_ConveyorLiftMk1_C_2146587640",mConveyorChainActor=chain}}
util.live=yes
ctx.pawn.HasAuthority=yes
p={op="magnet_supply",session="test",item=item.name}
assert(call().wait=="reserve")
src.mInventoryStacks[1].NumItems=20
p.statorCap=6
assert(call().quantity==6 and src:GetNumItems(item)==20 and dst:IsEmpty())
p.statorCap=5
assert(not pcall(call))
p.statorCap=nil
src.mInventoryStacks[1].NumItems=7
chain.mTailItemIndex=0
assert(call().wait=="in transit")
chain.mTailItemIndex=-1
assert(call().quantity==3)
p.commit=true;p.slot=0;p.expected=8;p.before=0;p.quantity=3
assert(call().wait=="changed" and dst:IsEmpty())
p.expected=7
dst.CanSplitStackAtIdx=no
assert(not pcall(call) and src:GetNumItems(item)==7 and dst:IsEmpty())
dst.CanSplitStackAtIdx=yes
assert(call().moved==3 and src:GetNumItems(item)==4 and dst:GetNumItems(item)==3)
assert(call().wait=="loaded")
dst.mInventoryStacks[2].NumItems=0
src.mInventoryStacks[1].NumItems=20
p.expected=20;p.statorCap=6;p.quantity=6
assert(call().moved==6 and src:GetNumItems(item)==14 and dst:GetNumItems(item)==6)
print("Generator delivery, final lot, motor reserve, occupied belt, race and failed split passed")
item.name="Desc_ModularFrameHeavy_C"
src,dst=stock(49),stock(0)
local acu=actor("Build_ManufacturerMk1_C_2147395437",src)
actors={acu}
acu.GetCurrentRecipe=function()return {name="Recipe_SpaceElevatorPart_5_C"} end
p={op="n2_issue",session="test",site="fusion",kit="HUB-P1-N2-Works",item=item.name}
assert(not pcall(call))
src.mInventoryStacks[1].NumItems=50
assert(call().quantity==10)
p.commit=true;p.slot=0;p.before=0;p.expected=50
assert(call().moved==10 and src:GetNumItems(item)==40 and not pcall(call))
print("N2 Blender lot and 40 heavy frame reserve verified")

item.name="Desc_HighSpeedConnector_C"
src,dst=stock(97),stock(0)
actors={actor("Build_ManufacturerMk1_C_2147447445",src)}
actors[1].GetCurrentRecipe=function()return {name="Recipe_ComputerSuper_C"} end
p={op="g5_issue",kit="G5",session="test",site="hsc",item=item.name}
assert(not pcall(call))
src.mInventoryStacks[1].NumItems=100
assert(call().quantity==50)
p.commit=true;p.slot=0;p.before=0;p.expected=100
assert(call().moved==50 and src:GetNumItems(item)==50)
p.site="hsc3"
assert(not pcall(call))
dst=stock(0);src.mInventoryStacks[1].NumItems=60;p.expected=60
assert(call().moved==25 and src:GetNumItems(item)==35)
print("G5 connector staging and reserve checks passed")

do
 item.name="Desc_ModularFrameHeavy_C"
 src,dst=stock(39),stock(0)
 local producer=actor("Build_ManufacturerMk1_C_2147395437",src)
 local recipe={name="Recipe_SpaceElevatorPart_5_C"}
 producer.GetCurrentRecipe=function()return recipe end
 producer.IsProductionPaused=no
 actors={producer}
 p={op="n3_issue",session="test",site="pressurizer",core="BP_FrackingCore13",item=item.name}
 assert(not pcall(call))
 src.mInventoryStacks[1].NumItems=40
 recipe.name="Recipe_Other_C";assert(not pcall(call))
 recipe.name="Recipe_SpaceElevatorPart_5_C"
 p.core="BP_FrackingCore6";assert(not pcall(call))
 p.core="BP_FrackingCore13"
 local t=call();assert(t.quantity==23)
 p.slot=t.slot;p.before=0;p.commit=true;p.expected=41
 assert(not pcall(call) and dst:IsEmpty())
 p.expected=40
 assert(call().moved==23 and src:GetNumItems(item)==17 and dst:GetNumItems(item)==23)
 assert(not pcall(call))
 print("N3 material issue, stock floor, site, recipe and duplicate guards passed")
end

for _,case in ipairs({
 {"Desc_ModularFrameHeavy_C","2147395437","Recipe_SpaceElevatorPart_5_C",10,17},
 {"Desc_QuartzCrystal_C","2146645765","Recipe_CrystalOscillator_C",32,144}
}) do
 local key,serial,recipe,qty,floor=table.unpack(case)
 item.name=key
 src,dst=stock(qty+floor-1),stock(0)
 local machine=actor("Build_ManufacturerMk1_C_"..serial,src)
 machine.IsProductionPaused=no
 machine.GetCurrentRecipe=function()return {name=recipe}end
 actors={machine}
 p={op="n3_issue",site="hall",session="test",core="BP_FrackingCore13",item=key,kit="HUB-P1-N3-Works"}
 assert(not pcall(call))
 src.mInventoryStacks[1].NumItems=qty+floor
 p.kit="other";assert(not pcall(call));p.kit="HUB-P1-N3-Works"
 local t=call();assert(t.quantity==qty)
 p.slot=t.slot;p.before=0;p.commit=true;p.expected=t.source
 assert(call().moved==qty and src:GetNumItems(item)==floor and dst:GetNumItems(item)==qty)
 assert(not pcall(call))
end

for _,case in ipairs({
 {"Desc_QuartzCrystal_C","Build_ManufacturerMk1_C_2146645765","Recipe_CrystalOscillator_C",24,165,"crystal","Desc_CrystalOscillator_C",90},
 {"Desc_Wire_C","Build_ConstructorMk1_C_2146108368","Recipe_Cable_C",134,350,"wire","Desc_Cable_C",170}
}) do
 local code,id,recipe,n,floor,site,product,threshold=table.unpack(case)
 item.name=code
 src,dst=stock(n+floor-1),stock(0)
 local machine=actor(id,src)
 machine.IsProductionPaused=no
 machine.GetCurrentRecipe=function()return {name=recipe}end
 local out=stock(threshold-1)
 out.GetItemClassAtIndex=function(_,i)if i==0 then return {name=product}end end
 out.GetNumItems=function(v)return v.mInventoryStacks[1].NumItems end
 machine.GetOutputInventory=function()return out end
 actors={machine}
 p={op="t2_issue",site=site,session="test",item=code,kit="HUB-P1-T2-Rockets-R4"}
 assert(not pcall(call))
 src.mInventoryStacks[1].NumItems=n+floor
 assert(not pcall(call))
 out.mInventoryStacks[1].NumItems=threshold
 local t=call()
 assert(t.quantity==n)
 p.slot=t.slot;p.before=0;p.commit=true;p.expected=t.source
 assert(call().moved==n and src:GetNumItems(item)==floor and dst:GetNumItems(item)==n)
 assert(not pcall(call))
end
print("T2 crystal and wire reserves and issue sizes passed")

do
 item.name="Desc_QuartzCrystal_C"
 src,dst=stock(191),stock(0)
 local machine=actor("Build_ManufacturerMk1_C_2146645765",src)
 machine.IsProductionPaused=no
 machine.IsProducing=no
 machine.GetCurrentRecipe=function()return {name="Recipe_CrystalOscillator_C"}end
 local out=stock(89)
 out.GetItemClassAtIndex=function(_,i)if i==0 then return {name="Desc_CrystalOscillator_C"}end end
 out.GetNumItems=function(v)return v.mInventoryStacks[1].NumItems end
 machine.GetOutputInventory=function()return out end
 actors={machine}
 p={op="c7_issue",site="crystal",session="test",item=item.name,kit="HUB-P1-C7-Cubes-R3"}
 assert(not pcall(call))
 out.mInventoryStacks[1].NumItems=90
 local t=call()
 assert(t.quantity==16)
 p.slot=t.slot;p.before=0;p.commit=true;p.expected=t.source
 assert(call().moved==16 and src:GetNumItems(item)==175 and dst:GetNumItems(item)==16)
 assert(not pcall(call))
end
print("C7 quartz protects 90 oscillators and retains 175 crystals")
