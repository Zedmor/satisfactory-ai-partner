-- Real quantities are conserved on an operator issue or a one-time C2 preload.
local run=dofile("warehouse.lua")
local item={name="Desc_CopperIngot_C"}
local function yes()return true end
local function no()return false end
local function inv(...)
    local x={mInventoryStacks={},IsLocked=no,IsItemAllowed=yes,CanSplitStackAtIdx=yes}
    for i,n in ipairs({...})do x.mInventoryStacks[i]={NumItems=n} end
    function x:GetSizeLinear()return #self.mInventoryStacks end
    function x:GetItemClassAtIndex(i)if self.mInventoryStacks[i+1].NumItems>0 then return item end end
    function x:GetNumItems(t)
        assert(t==item)
        local sum=0
        for _,s in ipairs(self.mInventoryStacks)do sum=sum+s.NumItems end
        return sum
    end
    function x:SplitStackAtIdx(i,n)
        local t=self.mInventoryStacks
        assert(t[3].NumItems==0)
        t[i+1].NumItems=t[i+1].NumItems-n;t[3].NumItems=n
    end
    return x
end
local src,dst,bag=inv(100,66,0),inv(14),inv(0)
local dock={name="Build_StorageContainerMk2_C_2146423506",GetStorageInventory=function()return src end}
local machine={name="Build_ConstructorMk1_C_2146423601",GetInputInventory=function()return dst end,HasPower=yes,HasAuthority=yes}
local ctx={pawn={GetInventory=function()return bag end},valid=function(v)return v~=nil end}
local util={actors=function()return {dock,machine}end,id=function(v)return v.name end,
    pos=function(v)return v end,dist=function()return 0 end,num=function(n,a,b)assert(n>=a and n<=b);return n end}
StaticFindObject=function()return {MoveInventoryItem=function(_,s,i,d,j)
    local from,to=s.mInventoryStacks[i+1],d.mInventoryStacks[j+1]
    assert(to.NumItems+from.NumItems<=100)
    to.NumItems=to.NumItems+from.NumItems;from.NumItems=0
    return true
end}end
local p={op="c2_prime",session="test",item=item.name}
local function go()return run({params=p},ctx,util)end
assert(go().wait)
src.mInventoryStacks[3].NumItems=96
assert(go().quantity==66)
p.commit=true;p.slot=1;p.quantity=65
assert(not pcall(go) and dst:GetNumItems(item)==14)
p.quantity=66
machine.HasPower=no;assert(not pcall(go));machine.HasPower=yes
local r=go()
assert(r.after==80 and r.left==196 and go().wait)
src=inv(100,80,0)
p={op="supply",session="test",kind="storage",item=item.name,lot=79,reserve=102,target=dock.name}
assert(not pcall(go))
p.reserve=101
local q=go()
assert(q.quantity==79 and q.original==100 and q.source==180)
p.expected_source=179;p.expected_dest=0;p.slot=q.slot;p.commit=true
assert(not pcall(go) and src.mInventoryStacks[1].NumItems==100)
p.expected_source=180
assert(go().moved==79 and src:GetNumItems(item)==101 and bag:GetNumItems(item)==79)
print("C2 reserve, stale lot, power and partial stock issue passed")
item.name="Desc_IronRod_C"
dock.name="Build_StorageContainerMk2_C_2147267299"
machine.name="Build_ConstructorMk1_C_2147112957"
machine.GetCurrentRecipe=function()return {name="Recipe_Screw_C"} end
machine.IsProductionPaused=no
p={op="c3_prime",session="test",item=item.name}
src,dst=inv(200,180,124),inv(31)
assert(go().wait)
src=inv(199,200,124)
assert(go().quantity==124)
p.commit=true;p.slot=2;p.quantity=124
StaticFindObject=function()return {MoveInventoryItem=function(_,s,i,d,j)
 local from,to=s.mInventoryStacks[i+1],d.mInventoryStacks[j+1]
 assert(to.NumItems+from.NumItems<=200)
 to.NumItems=to.NumItems+from.NumItems;from.NumItems=0
 return true
end}end
assert(go().after==155 and src:GetNumItems(item)==399 and go().wait)
print("C3 rod preload preserves warehouse stock")
