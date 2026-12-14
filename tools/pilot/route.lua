-- Follow a short, surveyed path in one receipt. Individual strides still check live collision.
return function(req,ctx)
    local p,pc,pawn=req.params,ctx.pc,ctx.pawn
    local travel=dofile(ctx.root.."/Scripts/pilot_travel.lua")
    local health=pawn:GetHealthComponent()
    local start=health:GetCurrentHealth()
    local initial=pc:GetControlRotation()
    local lastHP=start
    local step,release,child,since
    local travelled=0
    local descent
    local function finish()
        if release then release();release=nil end
        step=nil
    end
    local function tick(elapsed,r)
        r.seconds=math.floor(elapsed*100+.5)/100
        if r.cancel then return "cancelled" end
        if elapsed>p.timeout_s then return "timed_out" end
        if ctx.status.sessionEpoch~=p.expected_epoch or ctx.status.mode~="RUNNING" or
            ctx.helpers.GetWorld():GetAddress()~=ctx.world:GetAddress() or not ctx.valid(health) then return "interrupted" end
        local now=pc:GetControlRotation()
        if math.abs((now.Yaw-initial.Yaw+180)%360-180)>6 or math.abs(now.Pitch-initial.Pitch)>6 then return "manual_input" end
        r.health=health:GetCurrentHealth()
        if r.health<lastHP or r.health<=0 then return "health_drop" end
        lastHP=r.health
        local at=pawn:K2_GetActorLocation()
        r.position_cm={x=math.floor(at.X+.5),y=math.floor(at.Y+.5),z=math.floor(at.Z+.5)}
        -- One surveyed step down from the station landing onto the service
        -- bridge. Confirm the live landing surface before leaving the slab.
        local nextPoint=p.points[r.reached+1]
        if not step and not descent and nextPoint and nextPoint.x==76200 and nextPoint.y==-82000
            and nextPoint.z==14898 and at.Y>=-82470 and at.Y< -82300
            and math.abs(at.X-76200)<105 and math.abs(at.Z-15018)<8 then
            local probe=dofile(ctx.root.."/Scripts/pilot_sensor.lua")({params={yaw=90}},ctx,true)
            for y=-82250,-82000,25 do
                if not probe.footing({x=at.X,y=y,z=14898},0,true) then return "blocked" end
            end
            descent={start=elapsed,y=at.Y}
        end
        if descent then
            if elapsed-descent.start>3 or math.abs(at.X-76200)>120 or at.Y> -81950 or at.Z<14865 then return "path_changed" end
            if pawn.CharacterMovement:IsMovingOnGround() and math.abs(at.Z-14898)<8 then
                travelled=travelled+at.Y-descent.y
                descent=nil
            else
                if at.Y< -82100 then pawn:AddMovementInput({X=0,Y=1,Z=0},.55,false) end
                return
            end
        end
        if not step then
            if not pawn.CharacterMovement:IsMovingOnGround() then return "unexpected_fall" end
            while true do
                local goal=p.points[r.reached+1]
                if not goal then return "completed" end
                local x,y=goal.x-at.X,goal.y-at.Y
                local d=math.sqrt(x*x+y*y)
                r.remaining_cm=math.floor(d+.5)
                if d>45 then
                    if r.strides>=64 then return "stride_limit" end
                    step,release,child=travel({params={yaw=math.deg(math.atan(y,x)),distance_cm=math.min(240,d),route_mode=true}},ctx)
                    since=elapsed;r.strides=r.strides+1
                    break
                end
                if math.abs(goal.z-at.Z)>135 then return "wrong_floor" end
                r.reached=r.reached+1
            end
        end
        local result=step(elapsed-since,child)
        r.distance_cm=math.floor(travelled+child.displacement_cm+.5)
        if result then
            finish()
            if result~="completed" then
                r.exposure_cm=child.exposure_cm
                r.in_radiation_zone=child.in_radiation_zone
                r.obstacle=child.obstacle;r.reason=child.jump_rejected or child.collision
                return result
            end
            if child.landed then r.jumps=r.jumps+1 end
            travelled=travelled+child.displacement_cm
        end
    end
    return tick,finish,{health=start,waypoints=#p.points,reached=0,strides=0,jumps=0,distance_cm=0}
end
