-- Guard finished batches and avoid post-destruction reads of recovered crates.
local command=dofile("warehouse.lua")
local function yes()return true end
local function no()return false end
local dead=false
local function inventory(name,n)
    local item={name=name}
    local function check() assert(not dead or name=="bag","Destroyed crate accessed") end
    return {n=n,GetSizeLinear=function() check();return 1 end,IsLocked=no,IsItemAllowed=yes,
        GetItemClassAtIndex=function(self)check();if self.n>0 then return item end end,
        GetNumItems=function(self)check();return self.n end}
end
local bag=inventory("bag",0)
local stock=inventory("Desc_Plastic_C",25)
local crate={name="leftover",GetInventory=function()return stock end,GetCrateType=function()return 0 end}
local output=inventory("Desc_ComputerSuper_C",50)
local input=inventory("Desc_Computer_C",50)
local machine={name="Build_ManufacturerMk1_C_2147447445",HasPower=yes,IsProducing=no,
    GetInputInventory=function()return input end,GetOutputInventory=function()return output end}
local context={pawn={GetInventory=function()return bag end},valid=function(x)return x~=nil end}
local distance=1
local util={id=function(v)return v.name end,actors=function()return {machine,crate} end,
    dist=function()return distance end,pos=function(v)return v end}
local p={op="supply",session="test",kind="idle_reserve",remote=true,target=machine.name,item="Desc_Computer_C"}
local function go()return command({params=p},context,util)end
assert(go().source==50)
for _,v in ipairs({output,input}) do
    v.n=49;assert(not pcall(go));v.n=50
end
machine.IsProducing=yes;assert(not pcall(go));machine.IsProducing=no
machine.HasPower=no;assert(not pcall(go));machine.HasPower=yes
p.item="Desc_Wire_C";assert(not pcall(go))
p.kind="salvage";p.target=crate.name;p.item="Desc_Plastic_C"
distance=18000;assert(not pcall(go));distance=20
crate.GetCrateType=function()return 2 end;assert(not pcall(go));crate.GetCrateType=function()return 0 end
local v=go()
p.expected_source=v.source;p.expected_dest=v.destination;p.slot=v.slot;p.commit=true
StaticFindObject=function()return {MoveInventoryItem=function(_,src,slot,dst)
    assert(src==stock and slot==0 and dst==bag)
    bag.n=src.n;dead=true;return true
end}end
assert(go().moved==25 and dead)
print("Operator issue, locked inputs and exhausted crate guards passed")
