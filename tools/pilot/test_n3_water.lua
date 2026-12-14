local run=dofile("warehouse.lua")
local q,powered=1,true
local m={name="Build_FrackingSmasher_C_2146006832",HasAuthority=function()return true end,
 GetPendingPotential=function()return q end,GetCurrentPotential=function()return 1 end,
 HasPower=function()return powered end,SetPendingPotential=function(_,v)q=v end}
local util={id=function(t)return t.name end,pos=function(o)return o end,dist=function()return 0 end,
 actors=function()return {m} end}
local ctx={pawn={GetInventory=function()end},valid=function(t)return t~=nil end}
local p={op="n3_water_clock",session="test"}
local function go()return run({params=p},ctx,util)end
assert(go().pending==1)
p.commit=true;p.confirm="N3-quarter"
assert(not pcall(go))
powered=false;p.session="other";assert(not pcall(go))
p.session="test";p.confirm="N1-half";assert(not pcall(go))
p.confirm="N3-quarter"
assert(go().requested==0.25 and not pcall(go))
assert(q==.25)
print("N3 isolated water core quarter setting verified")
m.name="Build_FrackingSmasher_C_2147347129"
local current=1
m.GetCurrentPotential=function()return current end
p.op="n1_clock";q=1;p.confirm="N1-half"
assert(go().requested==.5)
p.confirm="N1-two-lines";assert(not pcall(go))
powered=true;assert(not pcall(go))
current=.5;p.session="other";assert(not pcall(go))
p.session="test";assert(go().requested==.625 and not pcall(go))
p.confirm="N1-return-half";assert(not pcall(go))
current=.625;p.confirm="wrong";assert(not pcall(go))
p.confirm="N1-return-half";assert(go().requested==.5 and not pcall(go))
print("N1 two-outlet setting, stale state refusal and return passed")
ctx.pawn.HasAuthority=m.HasAuthority
m.GetCurrentMaxPotential=function()return 1 end
m.IsProductionPaused=function()return false end
p.op="n3_rate";p.mode="balance"
for _,row in ipairs({
 {"sinks","Build_AssemblerMk1_C_2145915289","Recipe_HeatSink_C",.768,.80},
 {"cooling","Build_Blender_C_2145915192","Recipe_CoolingSystem_C",.48,.50}
})do
 p.unit=row[1]; m.name=row[2]
 current=row[4];q=current;p.mode="balance"
 m.GetCurrentRecipe=function()return {name=row[3]}end
 p.confirm="wrong";assert(not pcall(go))
 p.confirm="N3-"..p.unit.."-balance"
 powered=false;assert(not pcall(go));powered=true
 assert(go().requested==row[5] and not pcall(go))
 current=q
 p.mode="unbalance";assert(not pcall(go))
 p.confirm="N3-"..p.unit.."-unbalance"
 assert(go().requested==row[4] and not pcall(go))
end
print("N3 sheet-limited operation, stale requests and reversal passed")
p.op="nitrogen_shift"
for _,row in ipairs({
 {"frames","2146934711","Recipe_FusedModularFrame_C",.6667,.1},
 {"cooling","2145915192","Recipe_CoolingSystem_C",.5,.55}
})do
 p.unit=row[1]; m.name="Build_Blender_C_"..row[2];p.target=m.name
 current=row[4];q=current;p.mode="shift"
 m.GetCurrentRecipe=function()return {name=row[3]}end
 p.confirm="wrong";assert(not pcall(go))
 p.confirm="N-"..p.unit.."-shift"
 powered=false;assert(not pcall(go));powered=true
 p.session="other";assert(not pcall(go));p.session="test"
 assert(go().requested==row[5] and not pcall(go))
 current=q;p.mode="normal";assert(not pcall(go))
 p.confirm="N-"..p.unit.."-normal"
 assert(go().requested==row[4] and not pcall(go))
end
print("N2 and N3 bounded shift and return passed")
