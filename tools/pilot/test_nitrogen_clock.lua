local run=dofile("warehouse.lua")
local function yes()return true end
local function no()return false end
local phase={GetCurrentGamePhase=function()return "GP_Project_Assembly_Phase_4" end,
    GetTargetGamePhase=function()return "GP_Project_Assembly_Phase_5" end}
local n2={name="Build_Blender_C_2146934711",HasAuthority=yes,HasPower=yes,IsProductionPaused=no,
    IsProducing=yes,clock=.1,pending=.1,GetCurrentRecipe=function()return "Recipe_FusedModularFrame_C" end,
    GetCurrentPotential=function(m)return m.clock end,GetPendingPotential=function(m)return m.pending end,
    GetCurrentMaxPotential=function()return 1 end,SetPendingPotential=function(m,r)m.pending=r end}
local ctx={valid=yes,pawn={GetInventory=no,HasAuthority=yes}}
local util={actors=function(c)if c=="FGGamePhaseManager" then return {phase} end
    assert(c=="Build_Blender_C");return {n2} end,
    id=function(v)return type(v)=="table" and v.name or v end,pos=no,dist=function()return 0 end}
local p={session="test",op="nitrogen_shift",mode="matter",unit="frames",
    confirm="N-frames-matter",target=n2.name}
local function call()return run({params=p},ctx,util)end
assert(call().clock==.10 and n2.pending==.10)
p.commit=true
for key,value in pairs({target="new",confirm="bad",unit="cooling",session="different",mode="other"}) do
    local prev=p[key];p[key]=value
    assert(not pcall(call) and n2.pending==.1);p[key]=prev
end
local prior=phase.GetTargetGamePhase
phase.GetTargetGamePhase=function()return "GP_Project_Assembly_Phase_4" end
assert(not pcall(call));phase.GetTargetGamePhase=prior
n2.IsProducing=no;assert(not pcall(call));n2.IsProducing=yes
assert(call().requested==.52 and not pcall(call))
p.mode="restore10";p.confirm="N-frames-restore10"
assert(call().requested==.1 and not pcall(call))
n2.pending=.52;n2.clock=.52
assert(call().requested==.1 and not pcall(call))
print("N2 Tier 9 phase gate, pending cancellation and rollback passed")
