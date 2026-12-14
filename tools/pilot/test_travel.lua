-- Run from tools/pilot with Lua 5.4. Drives the real dispatcher and geometry
-- routines against a deterministic floor, obstacle, pawn and controller.
local function run(options)
    local opt=options or {}
    local x,y,z,t,launch=0,0,100,0,nil
    local moves,jumps,releases,swings=0,0,0,0
    local callback,paused
    local function object(class)
        local obj={}
        function obj:IsA(name) return name==class end
        function obj:GetAddress() return tostring(self) end
        function obj:GetFName() return {ToString=function() return class end} end
        function obj:GetClass() return self end
        return obj
    end
    local function ref(value) return {get=function() return value end} end
    local world=object("World")
    local system=object("Kismet")
    local pawn=object("/Script/FactoryGame.FGCharacterPlayer")
    local movement,capsule,health={MaxStepHeight=40},{},{}
    local pc={Pawn=pawn}
    local floor=object("Solid")
    function floor:K2_IsQueryCollisionEnabled() return true end
    function floor:GetCollisionResponseToChannel() return 2 end
    function floor:GetCollisionObjectType() return 0 end
    function floor:GetOwner() return self end
    function pawn:GetWorld() return world end
    function pawn:K2_GetActorLocation() return {X=x,Y=y,Z=z} end
    function capsule:K2_GetComponentLocation() return pawn:K2_GetActorLocation() end
    function capsule:GetScaledCapsuleHalfHeight() return 100 end
    function capsule:GetScaledCapsuleRadius() return 30 end
    function capsule:GetCollisionObjectType() return 1 end
    function capsule:GetCollisionResponseToChannel() return 2 end
    function movement:IsMovingOnGround() return z==100 end
    function health:GetCurrentHealth() return opt.damage and t>=.20 and 85 or opt.hp or 100 end
    function health:GetMaxHealth() return 100 end
    function health:IsDead() return false end
    pawn.CharacterMovement,pawn.CapsuleComponent=movement,capsule
    function pawn:GetHealthComponent() return health end
    function pawn:IsInRadioActiveZone() return opt.zone~=nil and x>=opt.zone end
    function pawn:GetRadiationIntensity() return opt.zone and .01 or 0 end
    function pawn:GetRadiationImmunity() return opt.immunity or 0 end
    function pawn:CanJump() return true end
    function pawn:Jump() jumps=jumps+1;launch=t end
    function pawn:StopJumping() releases=releases+1 end
    function pawn:AddMovementInput(dir,scale,force)
        assert(scale>0 and scale<=.8 and force==false)
        moves=moves+1
        if not opt.stuck then x=x+dir.X*6;y=y+dir.Y*6 end
    end
    function system:CapsuleOverlapComponentsWithOrientation(_,v,r,h,_,_,_,_,out)
        local hasFloor=not (opt.gap and v.X>=34 or opt.lostLanding and launch and v.X>=95)
        local hit=hasFloor and v.Z-h<0 or opt.height and v.X+r>55 and v.X-r<72 and v.Z-h<opt.height
        if hit then out[1]=ref(floor) end
        return not not hit
    end
    local creature=object("/Script/FactoryGame.FGCreature")
    local ai=object("/Script/FactoryGame.FGCreatureController")
    local attack=object(opt.idle and "Idle" or "/Script/FactoryGame.FGCreatureActionMeleeAttack")
    local weapon=object(opt.wrongWeapon and "Scanner" or "/Script/FactoryGame.FGEquipmentStunSpear")
    function system:SphereOverlapActors(_,_,_,_,_,_,out)
        if opt.encounter then out[1]=ref(creature) end
        if opt.crowd then out[2]=ref(creature) end
        return #out>0
    end
    function creature:GetWorld() return world end
    function creature:GetController() return ai end
    function creature:GetHealthComponent() return health end
    function creature:K2_GetActorLocation() return {X=opt.range or 140,Y=0,Z=100} end
    function ai:GetCurrentTarget() return opt.other and creature or pawn end
    function ai:CanBeHostileTowards(target) return target==pawn and not opt.neutral end
    function ai:GetAggroForTarget(target) return target==pawn and 1 or 0 end
    function ai:GetCurrentAction() return attack end
    function attack:GetActionState() return opt.pending and 2 or 4 end
    function pawn:GetEquipmentInSlot(slot) assert(slot==1); return weapon end
    function pawn:IsBuildGunEquipped() return false end
    function weapon:IsEquipped() return true end
    function weapon:GetInstigatorCharacter() return pawn end
    function weapon:Local_SwingWeapon() swings=swings+1 end
    function pc:LineOfSightTo(target) return target==creature and not opt.hidden end
    function pc:SetControlRotation(rotation) assert(rotation.Yaw==0) end
    function pc:GetControlRotation() return {Yaw=opt.manual and t>.12 and 30 or 0,Pitch=0} end
    local gs={}
    function gs:GetGameState() return {GetSessionName=function() return {ToString=function() return "fixture" end} end} end
    function gs:GetRealTimeSeconds() return t end
    function gs:IsGamePaused() return paused end
    local ctx={root="fixture",pawn=pawn,pc=pc,world=world,state={},valid=function(v)return v~=nil end,
        status={sessionEpoch="epoch",mode="RUNNING"},
        helpers={GetWorld=function()return world end,GetGameplayStatics=function()return gs end}}
    local env=setmetatable({}, {__index=_G})
    function env.StaticFindObject(path) return path:find("KismetSystemLibrary") and system or object(path) end
    function env.dofile(path)
        local file=assert(path:match("^fixture/Scripts/pilot_(%w+)%.lua$"))
        return assert(loadfile(file..".lua","t",env))()
    end
    function env.LoopInGameThreadAfterFrames(_,fn) callback=fn; return 42 end
    function env.CancelDelayedAction(handle) assert(handle==42); callback=nil end
    local control=assert(loadfile("control.lua","t",env))()
    local req={requestId="test",params={action="travel_step",session="fixture",yaw=opt.yaw or 0,distance_cm=opt.distance or 144}}
    if opt.route then
        req.params={action="follow_route",session="fixture",expected_epoch="epoch",points=opt.route,timeout_s=20}
    end
    local r=control(req,ctx)
    for frame=1,560 do
        if not callback then break end
        t=frame*.04
        if opt.pause and frame==3 then paused=true end
        if opt.cancel and frame==4 then control({params={action="cancel_route",session="fixture",sequence="test"}},ctx) end
        if launch and not opt.noLift then
            local phase=math.min(1,(t-launch)/.88)
            z=100+320*phase*(1-phase)
            if opt.earlyLanding and t-launch>.28 then z=100 end
        end
        callback()
    end
    assert(not callback,"step did not terminate")
    assert(control({params={action="receipt",sequence="test"}},ctx)==r)
    return r,moves,jumps,releases,swings
end

local count=0
local function check(state,opt,jumps,swings)
    local r,m,j,release,s=run(opt)
    assert(r.state==state,("wanted %s, got %s (%s)"):format(state,r.state,r.error or r.jump_rejected or ""))
    assert(j==jumps and s==swings and release==j)
    count=count+1
    return r,m
end
local walk=check("completed",{yaw=90},0,0)
local route={{x=550,y=0,z=100},{x=550,y=480,z=100},{x=0,y=0,z=100}}
local exposed,moves=check("radiation_stop",{zone=0},0,0)
assert(moves==0 and exposed.in_radiation_zone)
check("completed",{zone=0,immunity=.02},0,0)
check("radiation_stop",{zone=0,immunity=.004},0,0)
local escape=check("radiation_retreat",{zone=90},0,0)
assert(escape.exposure_cm.x>=90 and escape.position_cm.x<90 and not escape.in_radiation_zone and escape.health==100)
local abort=check("radiation_retreat",{zone=90,route=route},0,0)
assert(abort.reached==0 and abort.exposure_cm.x>=90 and abort.position_cm.x<90 and not abort.in_radiation_zone)
check("manual_input",{zone=90,manual=true},0,0)
local trip=check("completed",{route=route},0,0)
assert(trip.reached==3 and trip.strides>=7 and trip.inputs_released)
check("manual_input",{route=route,manual=true},0,0)
check("cancelled",{route=route,cancel=true},0,0)
check("wrong_floor",{route={{x=5,y=0,z=400}}},0,0)
check("health_drop",{route=route,damage=true},0,0)
check("encounter_stop",{route=route,encounter=true},0,0)
check("blocked",{route=route,gap=true},0,0)
check("interrupted",{route=route,pause=true},0,0)
assert(walk.forward_cm>=142 and math.abs(walk.position_cm.x)<.01 and walk.on_floor)
local jumped=check("completed",{height=54},1,0)
assert(jumped.jumped and jumped.landed and jumped.rise_cm>=54 and jumped.forward_cm>=jumped.jump_clear_at_cm)
check("blocked",{height=180},0,0)
check("blocked",{gap=true},0,0)
check("blocked",{height=54,distance=65},0,0)
check("blocked",{height=54,noLift=true},1,0)
check("blocked",{height=54,earlyLanding=true},1,0)
check("path_changed",{height=54,lostLanding=true},1,0)
check("stalled",{stuck=true},0,0)
check("interrupted",{pause=true},0,0)
local hurt=check("health_drop",{damage=true},0,0)
assert(hurt.health_drop==15 and hurt.health==85 and hurt.displacement_cm>0)
for _,flag in ipairs({"other","neutral","idle","pending","crowd"}) do
    local _,m=check("encounter_stop",{encounter=true,[flag]=true},0,0)
    assert(m==0)
end
for _,opt in ipairs({{wrongWeapon=true},{range=300},{hidden=true},{hp=25}}) do
    opt.encounter=true
    check("threat_stop",opt,0,0)
end
local defense,m=check("defended",{encounter=true},0,1)
assert(m==0 and defense.attacker and defense.defense=="equipped_melee_swing_requested")
for _,opt in ipairs({{distance=24},{distance=251},{yaw=361}}) do
    local ok,err=pcall(run,opt)
    assert(not ok and err:match("Input outside permitted range"))
    count=count+1
end
print(count.." offline travel cases passed")
