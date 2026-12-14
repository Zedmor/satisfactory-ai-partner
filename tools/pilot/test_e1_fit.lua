local run=dofile("warehouse.lua")
local function yes()return true end
local function no()return false end
local function get(s)return s end
local function recipe(name)
 return {name=name,get=get,GetAddress=function()return name end}
end
local a,b=recipe("Recipe_ElectromagneticControlRod_C"),recipe("Recipe_SpaceElevatorPart_6_C")
local units={}
local function unit(code,clock,recipe)
 local inv={IsLocked=no,GetSizeLinear=function()return 1 end,GetItemClassAtIndex=function(s)return s.item end,GetNumItems=function()return 1 end}
 local u={name="Build_AssemblerMk1_C_214658"..code,HasPower=yes,HasAuthority=yes,IsProducing=no,clock=clock,
  GetAvailableRecipes=function(_,r)r[1]=recipe end,
  GetCurrentRecipe=function(s)return s.recipe end,GetPendingPotential=function(s)return s.clock end,
  GetInputInventory=function()return inv end,GetOutputInventory=function()return inv end,
  SetRecipe=function(s,r)s.recipe=r end}
 table.insert(units,u)
 return u,inv
end
local first=unit(7643,.125,a)
local second,stock=unit(7642,.5,b)
local manager={IsRecipeAvailable=yes}
local p={op="e1_fit",session="test",command="fit"}
local function call()
 return run({params=p},{pawn={GetInventory=no,HasAuthority=yes},valid=function(t)return t~=nil end},
   {actors=function(k)return k=="FGRecipeManager" and {manager} or units end,id=function(t)return t.name end,
    pos=get,dist=function()return 0 end})
end
assert(not call().machines[2].selected and not first.recipe)
p.commit=true
stock.item={};assert(not pcall(call) and not first.recipe);stock.item=nil
second.clock=1;assert(not pcall(call) and not first.recipe);second.clock=.5
manager.IsRecipeAvailable=no;assert(not pcall(call));manager.IsRecipeAvailable=yes
first.recipe=b;assert(not pcall(call));first.recipe=nil
assert(call().machines[1].selected and first.recipe==a and second.recipe==b)
assert(not pcall(call))
p.commit=false;stock.item={};assert(call().machines[2].selected)
print("E1 fit preview, population, protection and two-machine preflight passed")

for _,s in ipairs({
 {"T2","Build_ManufacturerMk1_C_2147123396","Recipe_SpaceElevatorPart_8_C",.6},
 {"C6","Build_ConstructorMk1_C_2147230559","Recipe_CopperDust_C",.8}
}) do
 local target=recipe(s[3])
 local m,inv=unit(0,s[4],target)
 m.name=s[2]
 p={session="test",op="phase4_fit",site=s[1],target=m.name,recipe=s[3],command="fit",commit=true}
 manager.IsRecipeAvailable=no;assert(not pcall(call) and not m.recipe)
 manager.IsRecipeAvailable=yes
 inv.item={};assert(not pcall(call) and not m.recipe);inv.item=nil
 p.target="other";assert(not pcall(call));p.target=m.name
 p.recipe="other";assert(not pcall(call));p.recipe=s[3]
 p.commit=false;assert(not call().machines[1].selected and not m.recipe)
 p.commit=true;assert(call().machines[1].selected and m.recipe==target)
 assert(not pcall(call))
end
print("T2 and C6 fit reject locked recipes, wrong targets, occupied bins and repeated commits")
