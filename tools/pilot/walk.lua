-- Finite world-relative locomotion using the normal movement component.
return function(request, ctx)
    local p, state = request.params or {}, ctx.state
    if request.method == "pilotWalkStatus" then
        assert(state.pilotWalk and p.sequence == state.pilotWalk.sequence, "Unknown walk")
        return state.pilotWalk
    end
    assert(not state.pilotWalk or state.pilotWalk.state ~= "moving", "Previous stride in progress")
    assert(ctx.status.sessionEpoch == p.epoch and ctx.status.mode == "RUNNING", "Expected running world")
    assert(ctx.valid(ctx.pawn) and ctx.pawn:IsA("/Script/FactoryGame.FGCharacterPlayer"), "Pioneer unavailable")
    local gs = ctx.helpers.GetGameplayStatics()
    local name = gs:GetGameState(ctx.world):GetSessionName():ToString()
    assert(type(p.session)=="string" and name==p.session, "Expected named game session")
    assert(type(p.distance_cm)=="number" and p.distance_cm>=25 and p.distance_cm<=150, "Invalid stride length")
    local sense = dofile(ctx.root.."/Scripts/pilot_sensor.lua")(request,ctx)
    assert(sense.on_floor and sense.lanes[1].distance_cm >= p.distance_cm+25, "Path sample changed")
    local a = math.rad(p.yaw)
    local direction = {X=math.cos(a), Y=math.sin(a), Z=0}
    local start = ctx.pawn:K2_GetActorLocation()
    local sx, sy, sz = start.X, start.Y, start.Z
    local startTime = gs:GetRealTimeSeconds(ctx.world)
    local startingHP = ctx.pawn:GetHealthComponent():GetCurrentHealth()
    local sequence = request.requestId
    local receipt = {sequence=sequence, state="moving", displacement_cm=0}
    state.pilotWalk=receipt
    local handle
    handle=LoopInGameThreadAfterFrames(1,function()
        local ok, result=pcall(function()
            if not ctx.valid(ctx.world) or not ctx.valid(ctx.pc) or not ctx.valid(ctx.pawn)
                or ctx.helpers.GetWorld():GetAddress() ~= ctx.world:GetAddress()
                or ctx.pc.Pawn:GetAddress() ~= ctx.pawn:GetAddress() then return "world_changed" end
            local here=ctx.pawn:K2_GetActorLocation()
            local dx,dy=here.X-sx,here.Y-sy
            receipt.displacement_cm=math.floor(math.sqrt(dx*dx+dy*dy)+0.5)
            if gs:IsGamePaused(ctx.world) or not ctx.pawn.CharacterMovement:IsMovingOnGround()
                or ctx.pawn:GetHealthComponent():GetCurrentHealth()<startingHP or math.abs(here.Z-sz)>sense.step_cm then
                return "interrupted"
            end
            if dx*direction.X+dy*direction.Y >= p.distance_cm then return "completed" end
            if gs:GetRealTimeSeconds(ctx.world)-startTime>1.5 then return "stalled" end
            local remaining = p.distance_cm - dx*direction.X - dy*direction.Y
            ctx.pawn:AddMovementInput(direction, math.min(0.60, math.max(0.18, remaining/170)), false)
        end)
        if not ok or result then
            receipt.state=ok and result or "error"
            if not ok then receipt.error=tostring(result) end
            CancelDelayedAction(handle)
        end
    end)
    return receipt
end
