-- Fake player and controller. Never submits a placement to the game.
local hp,dead,radiation=93,false,0
local zone,clock=false,0
local health={GetCurrentHealth=function()return hp end,IsDead=function()return dead end}
local pawn={
    IsA=function(_,class)return class=="/Script/FactoryGame.FGCharacterPlayer" end,
    GetHealthComponent=function()return health end,
    IsInRadioActiveZone=function()return zone end,
    GetRadiationIntensity=function()return radiation end,
    GetRadiationImmunity=function()return 0 end,
    GetFName=function()return {ToString=function()return "Pioneer" end} end,
    K2_GetActorLocation=function()return {X=1,Y=2,Z=3} end,
    K2_GetActorRotation=function()return {Yaw=5} end,
    GetVelocity=function()return {X=0,Y=0,Z=0} end,
    GetCurrentLadderComponent=function()return nil end
}
local gs={GetTimeSeconds=function()return clock end,
    GetGameState=function()return {GetSessionName=function()return {ToString=function()return "test" end} end} end,
    IsGamePaused=function()return false end
}
local ctx={
    helpers={GetGameplayStatics=function()return gs end},
    valid=function(o)return o~=nil end,world={},status={sessionEpoch="a"},pawn=pawn,
    pc={GetControlRotation=function()return {Yaw=0,Pitch=0}end},state={}
}
StaticFindObject=function(name)
    assert(name=="/Script/FactoryGame.Default__FGItemDescriptor")
    return {}
end
local control=dofile("control.lua")
local function run(a)
    return control({params={action=a,session="test"}},ctx)
end
local function refused(why)
    local ok,msg=pcall(run,"place")
    assert(not ok and msg:find(why,1,true),msg)
end
local s=run("status")
assert(s.health==hp and s.dead==false and s.radiation==0)
hp,radiation=100,.004
assert(not run("status").radiation_clear)
clock=4
refused("Exposed to radiation")
clock=6
assert(run("status").radiation_clear)
zone=true
refused("Exposed to radiation")
zone=false
refused("Exposed to radiation")
clock=15
assert(run("status").radiation_clear)
hp=99
refused("Exposed to radiation")
hp=100
radiation=.1
refused("Exposed to radiation")
radiation=0
hp=85
refused("Pioneer lost health")
hp=0
assert(run("status").dead)
refused("Pioneer down")
hp=10
dead=true
refused("Pioneer down")
print("Pioneer exposure, health drop and respawn guards passed")
