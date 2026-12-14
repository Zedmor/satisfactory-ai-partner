-- Test the real command dispatcher, including a pending request cancellation.
local run=dofile("warehouse.lua")
local function yes()return true end
local function no()return false end
local recipe={name="Recipe_SpaceElevatorPart_9_C",GetAddress=function()return 1 end}
local function current()return recipe end
local machine={name="Build_HadronCollider_C_2146913520",HasAuthority=yes,HasPower=yes,
    IsProducing=yes,IsProductionPaused=no,clock=.40,pending=.40,
    GetAvailableRecipes=function(_,t)t[1]={get=current} end,GetCurrentRecipe=current,
    GetPendingPotential=function(self)return self.pending end,
    GetCurrentPotential=function(self)return self.clock end,
    SetPendingPotential=function(self,clock)self.pending=clock end}
local copper={name="Build_ConstructorMk1_C_2147230559",HasAuthority=yes,HasPower=yes,
  IsProducing=yes,GetCurrentRecipe=function()return {name="Recipe_CopperDust_C"}end,
  GetCurrentPotential=function()return 1 end,GetPendingPotential=function()return 1 end}
local function actors(c)
 if c=="Build_ConstructorMk1_C" then return {copper} end
 if c=="FGRecipeManager" then return {{IsRecipeAvailable=yes}} end
 assert(c=="Build_HadronCollider_C")
 return {machine}
end
local ctx={valid=function(v)return v~=nil end,pawn={GetInventory=no}}
local util={actors=actors,id=function(v)return v.name end,pos=no,dist=function()return 0 end,
    num=function(v,a,b)assert(v>=a and v<=b);return v end}
local p={session="test",op="c8_fit",target=machine.name,command="campaign",confirm="C8-campaign",
         study="two-cycles",spare=120.1,after=400}
local function call()return run({params=p},ctx,util)end
assert(call().pending==.40 and machine.pending==.40)
p.commit=true
for k,v in pairs({target="other",study="early",spare=119,after=399,confirm="wrong"}) do
 local old=p[k];p[k]=v
 assert(not pcall(call) and machine.pending==.40);p[k]=old
end
machine.IsProducing=no
assert(not pcall(call))
machine.IsProducing=yes
assert(call().requested==.42 and not pcall(call))
p.command="restore40";p.confirm="C8-restore40"
assert(call().requested==.40)
machine.clock=.42;machine.pending=.42
assert(call().requested==.40 and not pcall(call))
print("C8 study thresholds, active state, duplicate request and cancellation passed")

machine.clock=.42;machine.pending=.42
p.command="supplement";p.confirm="C8-supplement";p.study="loaded-W1";p.spare=150
copper.IsProducing=no
assert(not pcall(call))
copper.IsProducing=yes
for k,v in pairs({study="early",spare=149,after=399,confirm="wrong"}) do
 local old=p[k];p[k]=v
 assert(not pcall(call) and machine.pending==.42);p[k]=old
end
assert(call().requested==.50 and not pcall(call))
p.command="baseline";p.confirm="C8-baseline"
assert(call().requested==.40)
machine.clock=.50;machine.pending=.50
assert(call().requested==.40 and not pcall(call))
print("C8 supplied setting and safe fallback passed")
