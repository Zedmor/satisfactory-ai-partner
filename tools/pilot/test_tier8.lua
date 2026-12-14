-- Exercise HM-1 inlet commissioning with the real game-thread command and fake connectors.
local run=dofile("warehouse.lua")
local yes=function() return true end
local function obj(name)
    local o={name=name}
    function o:GetAddress() return self.name end
    function o:K2_GetComponentsByClass() return self.ports end
    o.ports={}
    return o
end
local function port(actor,name)
    local p=obj(name)
    p.GetOwner=function() return actor end
    p.GetConnection=function() return p.peer end
    p.IsConnected=function() return p.peer~=nil end
    table.insert(actor.ports,{get=function() return p end})
    return p
end
local function join(a,b)a.peer=b;b.peer=a end
StaticFindObject=function() return {} end
local gate=obj("Build_ConveyorAttachmentSplitterSmart_C_2147267408")
local bin=obj("Build_StorageContainerMk2_C_2147267422")
local source=obj("Build_ManufacturerMk1_C_2146929165")
local belt=obj("belt")
belt.GetClass=function() return obj("Build_ConveyorBeltMk4_C") end
local output=port(gate,"Output2")
join(output,port(belt,"ConveyorAny0"))
join(port(bin,"Input1"),port(belt,"ConveyorAny1"))
join(port(gate,"Output1"),obj("through"))
join(port(gate,"Input1"),obj("feed"))
port(gate,"Output3")
local full=false
bin.GetStorageInventory=function() return {IsEmpty=function() return not full end} end
local item=obj("Desc_ModularFrameHeavy_C")
source.GetOutputInventory=function() return {GetItemClassAtIndex=function(_,i) assert(i==0);return item end} end
gate.mSortRules={}
for i,s in ipairs({"Overflow","None","None"}) do gate.mSortRules[i]={OutputIndex=i-1,ItemClass=obj("Desc_"..s.."_C")} end
gate.GetNumSortRules=function() return 3 end
local writes=0
function gate:SetSortRuleAt(n,rule)assert(n==1 and rule.OutputIndex==1);writes=writes+1;self.mSortRules[n+1]=rule end
local ctx={pawn={GetInventory=function() return {} end},valid=yes}
local util={id=function(o)return o.name end,live=yes,pos=function(o)return o end,dist=function()return 0 end,
    actors=function()return {gate,bin,source} end}
local p={session="test",op="sort_tier8",gate="2147267408",item=item.name,belt="belt"}
local function check()return run({params=p},ctx,util) end
assert(check().rules[2]=="Desc_None_C" and writes==0)
p.commit=true
local c=output.peer;output.peer=nil;assert(not pcall(check));output.peer=c
p.belt="changed";assert(not pcall(check));p.belt="belt"
full=true;assert(not pcall(check));full=false
gate.mSortRules[1].ItemClass.name="Desc_Any_C";assert(not pcall(check));gate.mSortRules[1].ItemClass.name="Desc_Overflow_C"
assert(writes==0)
assert(check().changed and not check().changed and writes==1)
local r=check()
assert(r.rules[1]=="Desc_Overflow_C" and r.rules[2]==item.name and r.rules[3]=="Desc_None_C")
print("Tier 8 inlet preflight, interlocks and repeat check passed")
