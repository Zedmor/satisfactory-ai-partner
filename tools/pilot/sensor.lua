-- Loaded on the game thread by the installed SatisfactoryAgent mailbox.
return function(request, ctx, travel, rider)
    local p = request.params or {}
    local player=rider or ctx.pawn
    assert(ctx.valid(player) and player:IsA("/Script/FactoryGame.FGCharacterPlayer"), "Pioneer unavailable")
    assert(ctx.valid(ctx.pc) and ctx.pc.Pawn:GetAddress() == ctx.pawn:GetAddress(), "Pioneer changed")
    local capsule = player.CapsuleComponent
    local movement = player.CharacterMovement
    local position = capsule:K2_GetComponentLocation()
    local radius = capsule:GetScaledCapsuleRadius()
    local halfHeight = capsule:GetScaledCapsuleHalfHeight()
    local step = movement.MaxStepHeight
    assert(radius > 0 and halfHeight >= radius and step > 0, "Invalid movement geometry")
    local yaw = p.yaw
    assert(type(yaw) == "number" and math.abs(yaw) <= 360, "Expected Unreal yaw in degrees")
    local system = StaticFindObject("/Script/Engine.Default__KismetSystemLibrary")
    local types = {}
    for i = 0, 31 do types[#types+1] = i end
    local pawnChannel = capsule:GetCollisionObjectType()
    local function blocking(x, y, z, r, h, wanted)
        local hits = {}
        local hit = system:CapsuleOverlapComponentsWithOrientation(ctx.world, {X=x,Y=y,Z=z}, r, h,
            {Pitch=0,Yaw=0,Roll=0}, types, nil, {ctx.pawn}, hits)
        assert(type(hit) == "boolean" and hit == (#hits > 0), "Invalid overlap result")
        for _, entry in ipairs(hits) do
            local component = entry:get()
            assert(ctx.valid(component), "Collision component unavailable")
            if component:K2_IsQueryCollisionEnabled() and component:GetCollisionResponseToChannel(pawnChannel) == 2
                and capsule:GetCollisionResponseToChannel(component:GetCollisionObjectType()) == 2 then
                local owner = component:GetOwner()
                local id = owner:GetFName():ToString()
                if not wanted or wanted == id then
                    return true, owner:GetClass():GetFName():ToString(), id
                end
            end
        end
        return false
    end
    if rider then return {overlap=blocking} end
    -- Reuse the exact same collision channel filtering for frame-by-frame travel.
    if travel then
        local a = math.rad(yaw)
        local dx,dy=math.cos(a),math.sin(a)
        local function probe(here, ahead, lift, side, support)
            local x=here.x+dx*ahead-dy*side
            local y=here.y+dy*ahead+dx*side
            if support then
                local h=math.min(step/2,12)
                return blocking(x,y,here.z+lift-halfHeight-h+5,math.min(radius*.38,h),h)
            end
            return blocking(x,y,here.z+lift+3,radius,halfHeight)
        end
        local function footing(here,d,landing)
            -- The repeated capsule test checks headroom at the chosen floor level.
            local wall,name=probe(here,d,0,0,false)
            for _,lift in ipairs({0,8,-8,16,-16,24,-24}) do
                if math.abs(lift)<=step and (lift==0 and not wall or lift~=0 and not probe(here,d,lift,0,false))
                    and probe(here,d,lift,0,true)
                    and (not landing or (probe(here,d,lift,radius*.5,true) and probe(here,d,lift,-radius*.5,true))) then
                    return true,lift
                end
            end
            return false,wall and "body" or "gap",name
        end
        return {probe=probe,footing=footing,radius=radius,step=step,overlap=blocking}
    end
    if p.column then
        local c = p.column
        assert(type(c.lower)=="string" and type(c.upper)=="string" and c.lower~=c.upper, "Expected two belt IDs")
        assert(type(c.z1)=="number" and type(c.z2)=="number" and c.z2-c.z1>=2*halfHeight and c.z2-c.z1<=800,
            "Invalid stacking interval")
        local result = {}
        for _,z in ipairs({c.z1, (c.z1+c.z2)/2, c.z2}) do
            assert((c.x-position.X)^2+(c.y-position.Y)^2+(z-position.Z)^2 <= 20000^2, "Column outside pilot survey radius")
            local lower=blocking(c.x,c.y,z,radius,halfHeight,c.lower)
            local upper=blocking(c.x,c.y,z,radius,halfHeight,c.upper)
            local occupied,object=blocking(c.x,c.y,z,radius,halfHeight)
            table.insert(result,{z=z,lower=lower,upper=upper,occupied=occupied,object=object})
        end
        return {column=result,radius_cm=radius,half_height_cm=halfHeight}
    end
    local result = {epoch=ctx.status.sessionEpoch, x=position.X, y=position.Y, z=position.Z,
        radius_cm=radius, half_height_cm=halfHeight, step_cm=step, on_floor=movement:IsMovingOnGround(), lanes={}}
    for _, angle in ipairs({0, -30, 30, -60, 60, -90, 90}) do
        local a = math.rad(yaw + angle)
        local lane = {angle=angle, distance_cm=0, stop="limit"}
        local centerZ = position.Z
        local footH = math.min(step/2,12)
        -- Follow gradual changes in floor height. Always test the full body again
        -- at the new elevation, so lifting the sole cannot hide a low ceiling.
        local lifts = {0, 8, -8, 16, -16, 24, -24}
        for d=25, 300, 25 do
            local x, y = position.X + math.cos(a)*d, position.Y + math.sin(a)*d
            local nextZ, reason, name, actorID
            for _, lift in ipairs(lifts) do
                if math.abs(lift) <= step then
                    local z = centerZ + lift
                    local body, obstacle, actor = blocking(x, y, z+3, radius, halfHeight)
                    if not body then
                        local foot = z-halfHeight
                        if blocking(x, y, foot-footH+5, math.min(radius*0.38,footH), footH) then
                            nextZ=z; break
                        end
                    end
                    if lift == 0 then
                        reason = body and "body" or "gap"
                        name, actorID = obstacle, actor
                    end
                end
            end
            if not nextZ then
                lane.stop=reason; lane.obstacle=name; lane.actor=actorID; break
            end
            centerZ=nextZ
            lane.distance_cm=d
        end
        table.insert(result.lanes,lane)
    end
    return result
end
