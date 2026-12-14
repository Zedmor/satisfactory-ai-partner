local run=dofile("warehouse.lua")
local function yes()return true end
local function no()return false end
local empty={IsLocked=no,GetSizeLinear=function()return 0 end}
local function inv()return empty end
local machines={}
for _,k in ipairs({"Build_MinerMk2_C_2147099483","Build_WaterPump_C_2147091827","Build_OilPump_C_2147361227","Build_GeneratorFuel_C_2146747139","Build_OilRefinery_C_2147149150","Build_GeneratorFuel_C_2147149145"}) do
    machines[#machines+1]={name=k,current=1,pending=1,HasAuthority=yes,HasPower=yes,
      GetPotentialInventory=inv, GetPendingPotential=function(s)return s.pending end,
      GetCurrentPotential=function(s)return s.current end, GetCurrentMaxPotential=function()return 1 end,
      SetPendingPotential=function(s,n)s.pending=n end}
end
local u={id=function(s)return s.name end,actors=function()return machines end,
    pos=function(s)return s end,dist=function()return 0 end}
local p={op="south_utility",site="coal",session="test",commit=true,command="trim"}
local function call()return run({params=p},{pawn={GetInventory=inv},valid=yes},u)end
assert(call().requested==0.35)
assert(not pcall(call))
p.site="crude";assert(not pcall(call))
p.site="water";p.session="another";assert(not pcall(call))
p.session="test";machines[2].HasPower=no;assert(not pcall(call));machines[2].HasPower=yes
assert(call().requested==0.85)
machines[2].current=0.85
p.command="reset"
machines[3].pending=1.15;assert(not pcall(call))
machines[3].pending=1;assert(call().requested==1)
p.site="limestone";assert(not pcall(call))
p.site="g3";p.command="prime";assert(not pcall(call))
machines[5].pending=1.5;machines[5].current=1.5
p.command="trim";assert(not pcall(call))
p.command="prime";assert(call().requested==0.5)
assert(not pcall(call))
machines[4].current=0.5
p.command="rated";assert(call().requested==1)
p.site="g2";p.command="prime";assert(not pcall(call))
machines[4].current=1;assert(call().requested==0.5)
print("South utility scoped clocks and rollback guard passed")
for _,cfg in ipairs({{"east8","2147320506",0.62},{"west8","2147446764",0.28}})do
    local g=setmetatable({name="Build_GeneratorCoal_C_"..cfg[2],current=1,pending=1},{__index=machines[1]})
    table.insert(machines,g)
    p.site=cfg[1];p.command="prime";assert(not pcall(call))
    p.command="balance";assert(call().requested==cfg[3])
    assert(not pcall(call))
    g.current=g.pending
    p.command="fill";assert(call().requested==0.1)
    g.current=g.pending
    p.command="resume";assert(call().requested==cfg[3])
    g.current=g.pending
    p.command="restore";assert(call().requested==1)
end
