-- One bounded, world-relative foot movement. Inputs are issued on the game thread.
return function(req,ctx)
    local pawn,pc,world=ctx.pawn,ctx.pc,ctx.world
    local target,yaw=req.params.distance_cm,req.params.yaw
    local angle=math.rad(yaw)
    local dx,dy=math.cos(angle),math.sin(angle)
    local valid=ctx.valid
    local function same(a,b) return valid(a) and valid(b) and a:GetAddress()==b:GetAddress() end
    local function pos(actor)
        local v=actor:K2_GetActorLocation()
        return {x=v.X,y=v.Y,z=v.Z}
    end
    local start=pos(pawn)
    local movement=pawn.CharacterMovement
    local health=pawn:GetHealthComponent()
    assert(valid(health) and valid(movement),"Pioneer movement or health unavailable")
    local probe=dofile(ctx.root.."/Scripts/pilot_sensor.lua")(req,ctx,true)
    -- The capsule rests above the centre of a 1:1 ramp. A flat-floor test
    -- misses its tread. Only allow this on the surveyed HM-1 service stair.
    local function stair(here,d)
        if not req.params.route_mode or math.abs(dy)<.97 then return false end
        local x,y=here.x+dx*d,here.y+dy*d
        local deck
        if math.abs(x-76200)<=50 and y>=-94400 and y<=-88600 then
            deck=9696+math.min(5200,math.max(0,y+94000))
        elseif math.abs(x-77400)<=55 and y>=-88900 and y<=-82900 then
            deck=9416+math.min(5600,math.max(0,y+88700))
        else return false end
        local lift=deck-here.z
        if math.abs(lift)>86 or probe.probe(here,d,lift+45,0,false) then return false end
        for _,side in ipairs({-22,0,22}) do
            local found=false
            for _,dz in ipairs({0,14,-14,28,-28}) do
                if probe.probe(here,d,lift+dz,side,true) then found=true;break end
            end
            if not found then return false end
        end
        return true
    end
    local system=StaticFindObject("/Script/Engine.Default__KismetSystemLibrary")
    local pawnClass=StaticFindObject("/Script/Engine.Pawn")
    assert(valid(system) and valid(pawnClass),"Pawn overlap query unavailable")
    local types={}
    for i=0,31 do types[#types+1]=i end
    local initialHP=health:GetCurrentHealth()
    local receipt={start_cm=start,position_cm=start,displacement_cm=0,forward_cm=0,
        rise_cm=0,jumped=false,landed=false,health=initialHP,start_health=initialHP,
        on_floor=movement:IsMovingOnGround(),distance_cm=target}
    local previousHP=initialHP
    local lastProgress,lastAdvance=0,0
    local launchTime,launchZ,clearAt,landing
    local jumped,airborne,holdingJump=false,false,false
    local attackTypes={"FGCreatureActionMeleeAttack","FGCreatureActionCharge","FGCreatureActionLeapAttack",
                       "FGCreatureActionLeapGrabAttack","FGCreatureActionAmmoAttack","FGCreatureActionProjectileCharge"}
    local function checkCreature(here,r)
        -- Stop for an unknown or ambiguous encounter. A nearby pawn or a health
        -- loss alone never authorizes a swing.
        local nearby={}
        local hit=system:SphereOverlapActors(world,{X=here.x,Y=here.y,Z=here.z},350,types,pawnClass,{pawn},nearby)
        assert(type(hit)=="boolean" and hit==(#nearby>0),"Invalid nearby pawn query")
        if not hit then return end
        if req.params.route_mode then return "encounter_stop" end
        if #nearby~=1 then return "encounter_stop" end
        local other=nearby[1]:get()
        if not valid(other) or not same(other:GetWorld(),world) or not other:IsA("/Script/FactoryGame.FGCreature") then
            return "encounter_stop"
        end
        r.creature=other:GetFName():ToString()
        local controller=other:GetController()
        if not valid(controller) or not controller:IsA("/Script/FactoryGame.FGCreatureController")
            or not same(controller:GetCurrentTarget(),pawn)
            or not controller:CanBeHostileTowards(pawn) or controller:GetAggroForTarget(pawn)<=0 then return "encounter_stop" end
        local action=controller:GetCurrentAction()
        if not valid(action) or action:GetActionState()~=4 then return "encounter_stop" end -- RunningMainAction
        local attacking=false
        for _,name in ipairs(attackTypes) do
            if action:IsA("/Script/FactoryGame."..name) then attacking=true; break end
        end
        if not attacking then return "encounter_stop" end
        r.attacker=r.creature
        local hp=other:GetHealthComponent()
        local weapon=pawn:GetEquipmentInSlot(1) -- ES_ARMS
        if not valid(hp) or hp:IsDead() or not r.on_floor or r.health<=health:GetMaxHealth()*.3
            or pawn:IsBuildGunEquipped() or not valid(weapon) or not weapon:IsA("/Script/FactoryGame.FGEquipmentStunSpear")
            or not weapon:IsEquipped() or not same(weapon:GetInstigatorCharacter(),pawn)
            or not pc:LineOfSightTo(other,{X=0,Y=0,Z=0},false) then return "threat_stop" end
        local q=pos(other)
        local x,y,z=q.x-here.x,q.y-here.y,q.z-here.z
        if x*x+y*y+z*z>250^2 then return "threat_stop" end
        pc:SetControlRotation({Yaw=math.deg(math.atan(y,x)),Pitch=math.deg(math.atan(z,math.sqrt(x*x+y*y))),Roll=0})
        -- Normal equipped zapper/basher primary-press callback. The weapon owns
        -- animation, cooldown, hit detection and damage. End the step after one swing.
        weapon:Local_SwingWeapon()
        r.defense="equipped_melee_swing_requested"
        return "defended"
    end
    local function jumpPlan(here,remaining)
        if not pawn:CanJump() then return nil,"cannot_jump" end
        -- Limit this maneuver to one low solid obstruction, with a clear overhead
        -- corridor, a supported landing and a supported braking margin.
        local obstacle=false
        for d=0,math.floor(remaining/12)*12,12 do
            for _,z in ipairs({78,150,220}) do
                if probe.probe(here,d,z,0,false) then return nil,"high_obstacle_or_ceiling" end
            end
            local ok,reason=probe.footing(here,d,true)
            if not ok then
                if reason~="body" then return nil,"unsupported_gap" end
                obstacle=true
            elseif obstacle and probe.footing(here,d+12,true) and probe.footing(here,d+24,true) then
                return d
            end
        end
        return nil,"no_supported_landing"
    end
    local function release()
        if holdingJump and valid(pawn) then pawn:StopJumping(); holdingJump=false end
    end
    -- Only retreat over a short, level stride that started outside radiation.
    -- A stopped route must not resume on its own after a successful retreat.
    local initiallyClear=pawn:IsInRadioActiveZone()==false
    local rotation=pc:GetControlRotation()
    local retreat
    local epoch=ctx.status.sessionEpoch
    local function tick(elapsed,r)
        if ctx.status.sessionEpoch~=epoch or not same(ctx.helpers.GetWorld(),world)
            or not same(pc.Pawn,pawn) or not valid(health) or not valid(movement) then return "interrupted" end
        local here=pos(pawn)
        local x,y=here.x-start.x,here.y-start.y
        r.position_cm=here; r.forward_cm=dx*x+dy*y
        r.displacement_cm=math.sqrt(x*x+y*y)
        r.vertical_cm=here.z-start.z; r.lateral_cm=dx*y-dy*x
        r.on_floor=movement:IsMovingOnGround()
        local hp=health:GetCurrentHealth()
        r.health=hp
        if health:IsDead() or hp<=0 then return "dead" end
        if hp<previousHP then r.health_drop=previousHP-hp end
        previousHP=hp
        if elapsed>3.0 then return "timed_out" end
        if math.abs(r.lateral_cm)>45 or r.forward_cm < -20 or r.forward_cm>target+55 then return "path_changed" end
        local encounter=checkCreature(here,r)
        if encounter then return encounter end
        if r.health_drop then return "health_drop" end
        if r.on_floor and (retreat or pawn:IsInRadioActiveZone()) then
            local zone=pawn:IsInRadioActiveZone()
            local immunity=pawn:GetRadiationImmunity()
            if retreat or (zone and (immunity<=0 or pawn:GetRadiationIntensity()>immunity)) then
                r.in_radiation_zone=zone
                if not retreat then
                    r.exposure_cm=here
                    if jumped or not initiallyClear or r.forward_cm<1 then return "radiation_stop" end
                    retreat=elapsed
                end
                if not zone and (r.forward_cm<=12 or dx*(r.exposure_cm.x-here.x)+dy*(r.exposure_cm.y-here.y)>=55) then return "radiation_retreat" end
                local now=pc:GetControlRotation()
                if math.abs((rotation.Yaw-now.Yaw+180)%360-180)>6 or math.abs(rotation.Pitch-now.Pitch)>6 then
                    return "manual_input"
                end
                if elapsed-retreat>1.6 or r.forward_cm<2 or math.abs(r.vertical_cm)>8
                    or math.abs(r.lateral_cm)>16 then return "radiation_stop" end
                for _,d in ipairs({-12,-28,-50}) do
                    local ok,lift=probe.footing(here,d,true)
                    if not ok or math.abs(lift)>8 then return "radiation_stop" end
                end
                pawn:AddMovementInput({X=-dx,Y=-dy,Z=0},.45,false)
                return
            end
        end
        if jumped then
            r.rise_cm=math.max(r.rise_cm,here.z-launchZ)
            if not r.on_floor then airborne=true end
            if elapsed-launchTime>=.12 then release() end
            if not r.landed and (here.z<launchZ-probe.step or here.z>launchZ+220
                or not probe.footing(landing,0,true)) then return "path_changed" end
            if airborne and r.on_floor and not r.landed then
                r.landed=true
                if r.rise_cm<10 or r.forward_cm<clearAt-3 or not probe.footing(here,0,true) then return "blocked" end
            elseif not airborne and elapsed-launchTime>.28 then return "blocked" end
        elseif not r.on_floor then return "unexpected_fall" end
        if r.landed and not r.on_floor then return "unexpected_fall" end
        if r.forward_cm>=target-2 and r.on_floor and (not jumped or r.landed) then
            return (probe.footing(here,0,true) or stair(here,0)) and "completed" or "blocked"
        end
        if r.forward_cm>lastProgress+4 then lastProgress=r.forward_cm;lastAdvance=elapsed end
        if elapsed-lastAdvance>.85 and (not jumped or r.on_floor) then return "stalled" end
        local remaining=target-r.forward_cm
        if remaining<=0 then return end -- wait for actual ground contact
        if r.on_floor and (not jumped or r.landed) then
            for _,ahead in ipairs({12,24,36}) do
                local ok,reason,object=probe.footing(here,ahead,false)
                -- Capsule still overlaps the 20 cm lip while its centre is
                -- already above the lower deck. Check beneath and beyond it.
                if not ok and reason=="gap" and req.params.route_mode
                    and math.abs(here.x-76200)<105 and here.y>=-88700 and here.y<=-72600
                    and math.abs(here.z-14918)<4 and math.abs(dy)>.95 then
                    ok=probe.probe(here,ahead,-20,0,true) and not probe.probe(here,ahead,0,0,false)
                        and probe.footing(here,ahead+36,true)
                end
                if not ok and not stair(here,ahead) then
                    r.obstacle=object; r.collision=reason
                    if reason~="body" or jumped then return "blocked" end
                    local land,why=jumpPlan(here,remaining)
                    if not land then r.jump_rejected=why; return "blocked" end
                    jumped=true; holdingJump=true; launchTime=elapsed; launchZ=here.z
                    clearAt=r.forward_cm+land;r.jump_clear_at_cm=clearAt;r.jumped=true
                    landing={x=here.x+dx*land,y=here.y+dy*land,z=here.z}
                    pawn:Jump()
                    break
                end
            end
        end
        if jumped and not r.landed and probe.probe(here,math.min(remaining,12),0,0,false) then
            return -- rise clear before advancing; physics handles the capsule sweep
        end
        local thrust=req.params.route_mode and math.min(.75,math.max(.18,remaining/150)) or math.min(.8,math.max(.18,remaining/120))
        pawn:AddMovementInput({X=dx,Y=dy,Z=0},thrust,false)
    end
    return tick,release,receipt
end
