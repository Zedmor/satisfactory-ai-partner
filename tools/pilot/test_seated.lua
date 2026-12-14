-- Load the real dispatcher and warehouse code. The vehicle has no inventory API.
local authority,driver,pause=true,true,false
local pawn={IsA=function(_,s)return s=="/Script/FactoryGame.FGWheeledVehicle" end,
    HasActiveDriver=function()return driver end,HasAuthority=function()return authority end,
    GetAddress=function()return 900 end}
local gs={IsGamePaused=function()return pause end,
    GetGameState=function()return {GetSessionName=function()return {ToString=function()return "test" end} end}end}
local ctx={root=".",valid=function(o)return o~=nil end,pawn=pawn,world={},pc={Pawn=pawn},
  helpers={GetGameplayStatics=function()return gs end},status={sessionEpoch="seat"},
  state={construction=function(cmd)assert(cmd=="status");return {loads=17}end}}
StaticFindObject=function()return {}end
FindAllOf=function()return {}end
local open=io.open
io.open=function(path,...)
    assert(path=="./Scripts/pilot_warehouse.lua")
    return open("warehouse.lua",...)
end
local control=dofile("control.lua")
local function run(op,opts)
    local p=opts or {}
    p.session="test";p.expected_epoch=p.expected_epoch or "seat";p.action="warehouse";p.op=op
    return control({params=p},ctx)
end
local function status()return run("construction",{command="status"}).loads end
assert(status()==17)
for _,op in ipairs({"supply","stamp","wire","bag","view","shop","align","rework","join","select","actor_index"})do
    local ok,err=pcall(run,op)
    assert(not ok and err:find("Only fixed freight",1,true),err)
end
assert(not pcall(run,"collector",{command="start"}))
assert(not pcall(run,"construction",{command="status",expected_epoch="old"}))
assert(not pcall(run,"w1_supply",{joint="hm-return"}))
for _,op in ipairs({"w1_supply","motor_share","e1_dispatch","e1_supply","magnet_supply"}) do
    local ok,err=pcall(run,op,{item="INVALID"})
    assert(not ok and err:find("pilot_warehouse.lua",1,true) and not err:find("GetInventory",1,true),err)
end
authority=false;assert(not pcall(status));authority=true
driver=false;assert(not pcall(status));driver=true
pause=true;assert(not pcall(status));pause=false
ctx.pc.Pawn=nil;assert(not pcall(status))
print("Occupied vehicle, route boundaries, authority, epoch and pause guards passed")
