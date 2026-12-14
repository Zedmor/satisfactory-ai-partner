local run=dofile("warehouse.lua")
local function yes()return true end
local function no()return false end
local function valid(t)return not not t end
local function id(t)return t.name end
local origin={name="Desc_SpaceElevatorPart_4_C"}
local function inventory(size,n)
    return {n=n,IsLocked=no,IsItemAllowed=yes,GetSizeLinear=function()return size end,
        GetItemClassAtIndex=function(s,i)assert(i>=0 and i<size);return i==0 and s.n>0 and origin or nil end,
        GetNumItems=function(s,item)assert(item==origin);return s.n end}
end
local a,b=inventory(2,50),inventory(24,0)
local peer={name="Build_ConveyorBeltMk1_C_2147435209"}
local function port(name,linked)
    local o={name=name,linked=linked,GetOwner=function()return peer end}
    function o:get()return self end
    function o:GetConnection()return self end
    function o:IsConnected()return self.linked end
    return o
end
local side="2147209004"
local input=port("Input0",false)
local src={name="Build_ManufacturerMk1_C_"..side,HasAuthority=yes,HasPower=yes,IsProductionPaused=no,
    GetOutputInventory=function()return a end,GetCurrentRecipe=function()return {name="Recipe_SpaceElevatorPart_4_C"}end,
    K2_GetComponentsByClass=function()return {port("Output0",true)}end,
    GetCurrentPotential=function()return 1 end,pending=1,
    SetPendingPotential=function(t,v)t.pending=v end,GetPendingPotential=function(t)return t.pending end}
local dst={name="Build_StorageContainerMk1_C_2147417352",HasAuthority=yes,
    GetStorageInventory=function()return b end,K2_GetComponentsByClass=function()return {input,port("Output1",false)}end}
local util={id=id,vehicle=true,dist=function()return 0 end,pos=no,actors=function()return {src,dst}end}
StaticFindObject=function()return {MoveInventoryItem=function(_,x,i,y,j)
    assert(x==a and y==b and i==0 and j==0);b.n=a.n;a.n=0;return true
end}end
local function send(command,n)
    return run({params={session="test",op="engine_stage",side=side,commit=command~=nil,
        command=command,before=0,expected=n,slot=0}},{valid=valid,pawn={}},util)
end
assert(send().quantity==50 and not pcall(send,"stage",50))
assert(send("half",50).requested==.5 and b.n==0)
input.linked=true;assert(not pcall(send,"stage",50));input.linked=false
assert(not pcall(send,"stage",49) and a.n==50)
b.n=50;assert(not pcall(send,"stage",50));b.n=0
assert(send("stage",50).moved==50 and a.n==0 and b.n==50)
assert(not pcall(send,"stage",50))
print("Engine dock, output, clock, duplicate and connection guards passed")
