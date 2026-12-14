-- Exercise the real HUD dispatcher without a running world.
local run=dofile("warehouse.lua")
local function yes() return true end
local function no() return false end
local function obj(name,n)
    return {name=name,GetAddress=function() return n end}
end
local pawn=obj("pawn",1)
pawn.GetInventory=no
pawn.HasAuthority=yes
pawn.IsBuildGunEquipped=no
local pc=obj("pc",2)
pc.GetViewTarget=function() return pawn end
local widget=obj("BPW_SpaceElevator_C",3)
widget.ForEachProperty=no
widget.ForEachFunction=no
local tower=obj("Build_SpaceElevator_C_2147315430",4)
tower.GetInteractWidgetClass=function() return widget end
tower.GetSpaceElevatorState=function() return 0 end
tower.IsReadyToUpgrade=yes
local ledger={}
for _,n in ipairs({500,500,250,100}) do
    ledger[#ledger+1]={ItemClass=obj("Desc_SpaceElevatorPart_"..(#ledger+6).."_C"),Amount=n}
end
local manager={mTargetGamePhasePaidOffCosts=ledger,
    GetCurrentGamePhase=function()return obj("GP_Project_Assembly_Phase_3")end,
    GetTargetGamePhase=function()return obj("GP_Project_Assembly_Phase_4")end}
local stack={}
local hud={mGameUI={GetInteractWidgetStack=function()return stack end,
                    HasActiveInteractWidget=function()return #stack>0 end}}
local calls=0
function hud:OpenInteractUI(class,t)
    calls=calls+1
    assert(class==widget and t==tower)
    local w=obj("open-screen",5)
    w.IsVisible=yes
    w.mInteractObject=t
    w.GetClass=function()return class end
    w.GetOwningPlayer=function()return pc end
    stack[1]={get=function()return w end}
end
function hud:CloseInteractUIIfOpen()
    calls=calls+1
    stack={}
end
pc.MyHUD=hud
local ctx={pc=pc,pawn=pawn,state={},valid=function(o)return o~=nil end}
local util={id=function(o)return o.name end,actors=function(c)
    return {assert(({Build_SpaceElevator_C=tower,FGGamePhaseManager=manager})[c])}
end}
local function call(command,instance)
    return run({params={op="elevator_screen",session="test",command=command,
        tower=tower.name,instance=instance}},ctx,util)
end
assert(not call("status").open)
assert(not pcall(call,"launch"))
for _,slot in ipairs(ledger) do
    slot.Amount=slot.Amount-1
    assert(not pcall(call,"open"))
    slot.Amount=slot.Amount+1
end
tower.IsReadyToUpgrade=no
assert(not pcall(call,"open"))
tower.IsReadyToUpgrade=yes
ctx.state.photoStop=yes
assert(not pcall(call,"open"))
ctx.state.photoStop=nil
assert(calls==0)
assert(call("open").dispatched and call("status").open)
assert(not pcall(call,"open"))
assert(not pcall(call,"close","different"))
assert(calls==1)
assert(call("close","open-screen").dispatched)
assert(calls==2 and not call("status").open)
tower.GetSpaceElevatorState=function() return 1 end
assert(call("open").dispatched and call("status").state==1)
assert(call("close","open-screen").dispatched)
tower.GetSpaceElevatorState=function() return 2 end
assert(not pcall(call,"open") and calls==4)
print("Elevator HUD tests passed")
