-- Exercise the actual dispatcher without touching the campaign.
local run=dofile("warehouse.lua")
local function yes()return true end
local function no()return false end
local source={HasPower=yes,IsProductionPaused=no,GetCurrentPotential=function()return 1 end,
    GetPendingPotential=function()return 1 end,GetCurrentRecipe=function()return {name="Recipe_PetroleumCoke_C"}end}
local lake={name="Build_WaterPump_C_2147051183"}
local refinery={name="Build_OilRefinery_C_2146941905"}
for _,v in ipairs({lake,refinery})do setmetatable(v,{__index=source})end
local m={HasAuthority=yes,IsProductionPaused=no,
    GetCurrentPotential=function(self)return self.clock end,GetPendingPotential=function(self)return self.pending end,
    SetPendingPotential=function(self,v)self.pending=v end}
local ctx={pawn={HasAuthority=yes,GetInventory=no},valid=yes}
local distance=0
local util={id=function(v)return v.name end,pos=no,dist=function()return distance end,
    actors=function(c)return assert(({Build_GeneratorCoal_C={m},Build_WaterPump_C={lake},Build_OilRefinery_C={refinery}})[c])end}
local p={session="test",op="generator_balance",spare=500,battery=100}
local function call()
    return run({params=p},ctx,util)
end
for key,s in pairs({cokeA={"2147180107",.8,14/15},cokeB={"2147448523",.8,14/15},
    cokeC={"2146889091",.4,7/15},cokeD={"2147401457",.4,7/15},lake={"2147268675",.45,2/3}})do
    m.name="Build_GeneratorCoal_C_"..s[1];m.clock=1;m.pending=1
    p.unit=key;p.target=m.name;p.commit=false
    assert(call().pending==1)
    p.mode="prime";p.confirm="generator-"..key.."-prime";p.commit=true
    for k,v in pairs({target="other",unit="other",mode="other",confirm="other",battery=98,spare=399,session="default"})do
        local old=p[k];p[k]=v;assert(not pcall(call)and m.pending==1);p[k]=old
    end
    distance=4;assert(not pcall(call));distance=0
    source.HasPower=no;assert(not pcall(call));source.HasPower=yes
    m.IsProductionPaused=yes;assert(not pcall(call));m.IsProductionPaused=no
    for _,step in ipairs({{"prime",s[2]},{"cancel",1},{"prime",s[2]},{"balance",s[3]},{"restore",1}})do
        p.mode=step[1];p.confirm="generator-"..key.."-"..step[1]
        assert(call().requested==step[2] and not pcall(call))
        m.clock=m.pending
    end
end
print("Five generators: quotes, exact transitions, rollback and invalid requests passed")
