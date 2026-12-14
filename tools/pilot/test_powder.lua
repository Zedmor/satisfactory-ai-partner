local dispatch=dofile("powder.lua")
local function yes()return true end
local function no()return false end
local function name(t)return t.id end
local ingot="Desc_CopperIngot_C"
local function stock(size,code,n)
    local inv={IsLocked=no,IsItemAllowed=yes,GetSizeLinear=function()return size end,mInventoryStacks={},CanSplitStackAtIdx=yes}
    for i=1,size do inv.mInventoryStacks[i]={NumItems=0} end
    local function put(i,count)
        inv.mInventoryStacks[i]={item={id=code},NumItems=count}
    end
    put(1,n)
    function inv:GetItemClassAtIndex(k)
        local s=self.mInventoryStacks[k+1]
        if s.NumItems>0 then return s.item end
    end
    function inv:GetNumItems(t)
        local total=0
        for _,s in ipairs(self.mInventoryStacks) do if s.item and s.item.id==t.id then total=total+s.NumItems end end
        return total
    end
    function inv:GetFullestStackIndex() return 0 end
    function inv:SplitStackAtIdx(i,qty)
        self.mInventoryStacks[i+1].NumItems=self.mInventoryStacks[i+1].NumItems-qty
        put(15,qty)
    end
    return inv
end
local bay=stock(48,ingot,100)
bay.mInventoryStacks[2]={NumItems=82,item={id=ingot}}
local wire,ore=stock(2,"Desc_Wire_C",499),stock(48,"Desc_OreCopper_C",4800)
local inlet,source=stock(1,ingot,60),stock(2,ingot,100)
local clock,pending=.8,.8
local function only(cls,key)
    local recipe=cls=="Build_SmelterMk1_C" and "Recipe_IngotCopper_C" or key:match("0559$") and "Recipe_CopperDust_C" or "Recipe_Wire_C"
    return {id=key,HasAuthority=yes,HasPower=yes,IsProductionPaused=no,IsProducing=yes,
        GetStorageInventory=function()return key:match("7558$") and bay or ore end,
        GetCurrentRecipe=function()return {id=recipe} end,
        GetInputInventory=function()return inlet end,
        GetOutputInventory=function()return cls=="Build_SmelterMk1_C" and source or wire end,
        GetCurrentPotential=function()return clock end,
        GetPendingPotential=function()return pending end,
        SetPendingPotential=function(_,c)pending=c end}
end
StaticFindObject=function()return {MoveInventoryItem=function(_,a,i,b,j)
    local src,dst=a.mInventoryStacks[i+1],b.mInventoryStacks[j+1]
    dst.item=src.item;dst.NumItems=dst.NumItems+src.NumItems
    src.NumItems=0
    return true
end}end
local p={session="test",command="stage"}
local function run()
 return dispatch(p,{valid=function(v)return v~=nil end,pawn={HasAuthority=yes}},
    {id=name,pos=no,dist=function()return 0 end,num=function(n,lo,hi)assert(n>=lo and n<=hi);return n end},only)
end
local function quote(cmd)
 p={session="test",command=cmd,limit=60}
 local r=run()
 for _,k in ipairs({"from","quantity","slot","source"})do p[k]=r[k]end
 p.commit,p.confirm=true,"C6-"..cmd
 return r
end
wire.mInventoryStacks[1].NumItems=100
assert(run().wait=="wiring")
wire.mInventoryStacks[1].NumItems=500
assert(quote("stage").before==182)
assert(run().after==282)
assert(quote("boost").clock==.8)
assert(run().requested==1 and not pcall(run))
clock=1
assert(quote("feed").quantity==34)
inlet.mInventoryStacks[1].NumItems=70
assert(run().wait=="changed")
inlet.mInventoryStacks[1].NumItems=62
assert(run().after==96 and bay:GetNumItems({id=ingot})==248)
assert(quote("feed").wait=="stock or headroom")
-- Reproduce the occupied copper bay. Free a slot even with no space to split.
bay=stock(48,ingot,100)
for i=2,48 do bay.mInventoryStacks[i]={item={id=ingot},NumItems=5} end
inlet.mInventoryStacks[1].NumItems=40
assert(quote("feed").wait=="no whole lot")
bay.mInventoryStacks[12].NumItems=12
bay.mInventoryStacks[22].NumItems=11
local first=quote("feed")
assert(first.quantity==12 and first.slot==11)
assert(run().after==52 and bay.mInventoryStacks[12].NumItems==0)
assert(run().wait=="changed")
assert(quote("feed").quantity==11 and run().after==63)
assert(bay.mInventoryStacks[1].NumItems==100)
quote("restore");assert(run().requested==.8)
print("W1 reserves, native split, belt race, receipt and reversal passed")
