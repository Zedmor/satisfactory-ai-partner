-- This extension runs on the game thread and only acts on the local controller.
return function(req, ctx)
    local p, pawn, pc = req.params, ctx.pawn, ctx.pc
    local valid = ctx.valid
    assert(valid(pc) and valid(pawn) and valid(ctx.world), "Load a playable world")
    local gs = ctx.helpers.GetGameplayStatics()
    local session = gs:GetGameState(ctx.world):GetSessionName():ToString()
    assert(not p.expected_epoch or p.expected_epoch==ctx.status.sessionEpoch,"World changed during mission")
    local a = p.action
    local function id(obj) return obj:GetFName():ToString() end
    local function pos(obj)
        local v = obj:K2_GetActorLocation()
        return {x=v.X, y=v.Y, z=v.Z}
    end
    local function dist(b,c) return math.sqrt((b.x-c.x)^2+(b.y-c.y)^2+(b.z-c.z)^2) end
    local function num(v,lo,hi)
        assert(type(v)=="number" and v>=lo and v<=hi, "Input outside permitted range")
        return v
    end
    local foot = pawn:IsA("/Script/FactoryGame.FGCharacterPlayer")
    local wheel = pawn:IsA("/Script/FactoryGame.FGWheeledVehicle")
    -- These routes move stock between fixed factory inventories only. Vehicle
    -- possession never grants access to the Pioneer, build gun or backpack.
    local function occupiedVehicle()
        return wheel and pawn:HasAuthority() and pawn:HasActiveDriver() and
            valid(pc.Pawn) and pc.Pawn:GetAddress()==pawn:GetAddress()
    end
    local function vitals()
        if not foot then return nil end
        local h=pawn:GetHealthComponent()
        assert(valid(h),"Health unavailable")
        local hp=h:GetCurrentHealth()
        return {health=hp,dead=h:IsDead() or hp<=0,
            in_radiation_zone=pawn:IsInRadioActiveZone(),radiation=pawn:GetRadiationIntensity(),immunity=pawn:GetRadiationImmunity()}
    end
    -- Intensity can remain at its last nonzero value after leaving a zone.
    -- Only accept a small residual after two matching healthy samples 5s apart.
    local function exposureClear(life)
        local key = id(pawn)
        if life.in_radiation_zone~=false or life.health<100 or life.radiation>0.005 or life.radiation<=life.immunity then
            ctx.state.clearSample=nil
            return life.radiation<=life.immunity and (life.in_radiation_zone==false or life.immunity>0)
        end
        local t=gs:GetTimeSeconds(ctx.world)
        local prev=ctx.state.clearSample
        if not prev or prev.pawn~=key or prev.epoch~=ctx.status.sessionEpoch or prev.value~=life.radiation or t<prev.time then
            ctx.state.clearSample={pawn=key,epoch=ctx.status.sessionEpoch,time=t,value=life.radiation}
            return false
        end
        return t-prev.time>=5
    end
    local function status()
        local r = pc:GetControlRotation()
        local v = pawn:GetVelocity()
        local ladder=foot and pawn:GetCurrentLadderComponent()
        local life=vitals()
        local clear=life and exposureClear(life)
        return {vehicle_freight=occupiedVehicle(),radiation_clear=clear,session=session, epoch=ctx.status.sessionEpoch, pawn=id(pawn), position_cm=pos(pawn),
            in_radiation_zone=life and life.in_radiation_zone,health=life and life.health,dead=life and life.dead,radiation=life and life.radiation,immunity=life and life.immunity,
            mode=foot and "foot" or wheel and "wheeled_vehicle" or "other_pawn",
            ladder_heading=ladder and valid(ladder) and ladder:GetOwner():K2_GetActorRotation().Yaw or nil, on_ladder=ladder and valid(ladder) or false, heading=pawn:K2_GetActorRotation().Yaw, yaw=r.Yaw, pitch=r.Pitch, speed_cm_s=math.sqrt(v.X^2+v.Y^2+v.Z^2),
            paused=gs:IsGamePaused(ctx.world)}
    end
    if a=="status" then return status() end
    local function live(obj)
        return valid(obj) and valid(obj:GetWorld()) and obj:GetWorld():GetAddress()==ctx.world:GetAddress()
    end
    local function actors(class)
        local list={}
        for _,v in ipairs(FindAllOf(class) or {}) do
            if live(v) then list[#list+1]=v end
        end
        return list
    end
    local function vehicles() return actors("FGWheeledVehicle") end
    if a=="vehicles" then
        local list,here={},pos(pawn)
        for _,v in ipairs(vehicles()) do
            list[#list+1]={id=id(v), position_cm=pos(v), distance_cm=dist(here,pos(v)), occupied=v:HasActiveDriver()}
        end
        table.sort(list,function(x,y)return x.distance_cm<y.distance_cm end)
        while #list>32 do table.remove(list) end
        return {vehicles=list}
    end
    if a=="sense" then return dofile(ctx.root.."/Scripts/pilot_sensor.lua")(req,ctx) end
    local categories={storage="FGBuildableStorage",pickup="FGItemPickup",ladder="FGBuildableLadder",
        hub="FGBuildableHubTerminal",elevator="FGBuildableSpaceElevator",vehicle="FGWheeledVehicle"}
    local function normalize(s) return s:lower():gsub("[^%w]","") end
    local descriptor=StaticFindObject("/Script/FactoryGame.Default__FGItemDescriptor")
    local function matches(item,query)
        if not valid(item) then return false end
        return id(item)==query or normalize(descriptor:GetItemName(item):ToString())==normalize(query)
    end
    local function stock(v,kind,query)
        if kind=="pickup" then
            local st=v:GetPickupItems()
            if st.NumItems>0 and matches(st.Item.ItemClass,query) then return st.Item.ItemClass end
        elseif kind=="storage" then
            local inv=v:GetStorageInventory()
            if valid(inv) and not inv:IsLocked() then
                for i=0,inv:GetSizeLinear()-1 do
                    local item=inv:GetItemClassAtIndex(i)
                    if matches(item,query) then return item,i end
                end
            end
        end
    end
    if a=="find" then
        local class=assert(categories[p.kind],"Unknown target category")
        local here=pos(pawn)
        local list={}
        for _,v in ipairs(actors(class)) do
            local where=pos(v)
            local range=dist(here,where)
            if range<=num(p.radius_cm,1,10000000) and (not p.target or p.target=="" or id(v)==p.target)
                and (not p.item or p.item=="" or stock(v,p.kind,p.item))
                and (p.kind~="pickup" or not v:IsPickedUp()) then
                local target={id=id(v),kind=p.kind,position_cm=where,distance_cm=range}
                if p.kind=="pickup" then
                    local stack=v:GetPickupItems()
                    target.item=id(stack.Item.ItemClass)
                    target.item_name=descriptor:GetItemName(stack.Item.ItemClass):ToString()
                    target.amount=stack.NumItems
                end
                if p.kind=="ladder" then
                    target.heading=v:K2_GetActorRotation().Yaw
                    local box=v:GetComponentByClass(StaticFindObject("/Script/FactoryGame.FGLadderComponent"))
                    if valid(box) then
                        local center=box:K2_GetComponentLocation()
                        local half=box:GetScaledBoxExtent().Z
                        target.bottom_z=center.Z-half; target.top_z=center.Z+half
                        target.grab_cm={x=center.X,y=center.Y,z=center.Z-half+100}
                    end
                end
                list[#list+1]=target
            end
        end
        table.sort(list,function(b,c)return b.distance_cm<c.distance_cm end)
        while #list>32 do table.remove(list) end
        return {targets=list}
    end
    local function gun() assert(foot,"Pioneer must be on foot"); return pawn:GetBuildGun() end
    local function available(filter)
        local rows,ignored={},{}
        gun():GetAvailableRecipes(rows,ignored)
        local names,match={},nil
        for _,entry in ipairs(rows) do
            local obj=entry:get()
            local name=id(obj)
            if name==filter then
                assert(not match,"Ambiguous recipe ID")
                match=obj
            end
            if name:lower():find(filter:lower(),1,true) then names[#names+1]=name end
        end
        table.sort(names)
        return names,match
    end
    if a=="recipes" then
        local names=available(p.query or "")
        local count=#names
        while #names>64 do table.remove(names) end
        return {matches=count,recipes=names}
    end
    local function building()
        local state=gun():GetCurrentState()
        if not pawn:IsBuildGunEquipped() or not valid(state) or not state:IsA("/Script/FactoryGame.FGBuildGunStateBuild") then
            return {equipped=false}
        end
        local result={equipped=true,recipe=id(state.mActiveRecipe)}
        local h=state:GetHologram()
        if live(h) then
            result.position_cm=pos(h)
            result.can_construct=h:CanConstruct()
            result.build_class=id(h:GetBuildClass())
            if h:IsA("/Script/FactoryGame.FGLadderHologram") then result.ladder_step=h.mBuildStep end
            local reasons={}
            h:GetConstructDisqualifiers(reasons)
            result.disqualifiers={}
            for _,r in ipairs(reasons) do table.insert(result.disqualifiers,id(r:get())) end
        end
        return result,state
    end
    if a=="preview" then local result=building(); return result end
    local job=ctx.state.factoryControlJob
    if a=="receipt" then
        assert(job and p.sequence==job.sequence,"Unknown action receipt")
        return job
    end
    assert(type(p.session)=="string" and #p.session>0 and p.session==session,"Session mismatch")
    if a=="cancel_route" then
        assert(job and (job.action=="follow_route" or job.action=="n3_walk") and job.sequence==p.sequence, "No matching route")
        if job.state=="running" then job.cancel=true end
        return {state=job.cancel and "cancel_requested" or job.state}
    end
    assert(not gs:IsGamePaused(ctx.world),"Game is paused")
    assert(not job or job.state~="running","Action already running")
    assert(not ctx.state.pilotWalk or ctx.state.pilotWalk.state~="moving","Stride already running")
    -- Stop build requests on damage or unprotected exposure. Keep movement,
    -- camera restore and status available so the Pioneer can leave the area.
    if foot then
        local life=vitals()
        local build=a=="place" or a=="select" or a=="rotate" or
            (a=="warehouse" and (p.op=="stamp" or p.op=="wire" or p.op=="select" or
                p.op=="align" or p.op=="rework" or p.op=="join" or p.op=="field_stub"))
        local last=ctx.state.pilotHealth
        ctx.state.pilotHealth={pawn=id(pawn),hp=life.health,epoch=ctx.status.sessionEpoch}
        if life.dead then
            assert(a=="warehouse" and (p.op=="restore" or p.op=="displays" or p.op=="bag" or p.op=="chain"),
                "Pioneer down. Check status before continuing")
        end
        if build then
            assert(exposureClear(life),"Exposed to radiation. Leave the site before building")
            assert(not last or last.epoch~=ctx.status.sessionEpoch or last.pawn~=id(pawn) or life.health>=last.hp,
                "Pioneer lost health. Inspect before building")
        end
    end
    if a=="warehouse" then
        assert(p.expected_epoch==ctx.status.sessionEpoch, "Warehouse pilot needs a live session epoch")
        if not foot then
            local route=p.op=="w1_supply" or p.op=="magnet_supply" or p.op=="motor_share"
                or p.op=="e1_supply" or p.op=="e1_dispatch" or p.op=="engine_stage"
            local worker=p.op=="electronics" or p.op=="construction" or p.op=="collector"
                or p.op=="radio" or p.op=="displays"
            assert(session=="test" and occupiedVehicle() and p.joint==nil and
                (route or p.op=="profile" or p.op=="clearance" or (worker and (p.command=="status" or p.command=="upgrade"))),
                "Only fixed freight routes available in a vehicle")
        end
        local path=ctx.root.."/Scripts/pilot_warehouse.lua"
        local f=assert(io.open(path,"rb"))
        local src=f:read("*a");f:close()
        assert(not src:find("mLightweightClass".."AndIndices",1,true),"Unsafe proxy metadata access")
        assert(not src:find("RemoveIngredients".."AndAwardRewards",1,true),"Direct workshop completion disabled")
        local inspect=src:gsub("beltEnd:SetConnection%(inlet%)","",1)
        assert(not inspect:find(":%s*SetConnection%s*%(") and not inspect:find(":%s*ClearConnection%s*%("),
            "Use native tools for pipe connections")
        return assert(load(src,"@"..path,"t"))()(req,ctx,{id=id,pos=pos,dist=dist,actors=actors,live=live,num=num,vehicle=not foot})
    end
    if a=="deposit" then
        assert(foot and type(p.target)=="string" and p.target~="", "Exact storage target required on foot")
        assert(type(p.item)=="string" and p.item~="", "Exact item required")
        local bag=pawn:GetInventory()
        assert(valid(bag) and not bag:IsLocked(), "Backpack unavailable")
        local item,slot
        for i=0,bag:GetSizeLinear()-1 do
            local candidate=bag:GetItemClassAtIndex(i)
            if matches(candidate,p.item) then item,slot=candidate,i; break end
        end
        assert(item, "Requested item absent from backpack")
        for _,v in ipairs(actors(categories.storage)) do
            if id(v)==p.target then
                assert(dist(pos(v),pos(pawn))<=650, "Outside interaction range")
                local inv=v:GetStorageInventory()
                assert(valid(inv) and not inv:IsLocked(), "Storage unavailable")
                local before,stored=bag:GetNumItems(item),inv:GetNumItems(item)
                assert(before==p.expected_bag and stored==p.expected_stored, "Item counts changed")
                local dest
                for i=0,inv:GetSizeLinear()-1 do
                    if not valid(inv:GetItemClassAtIndex(i)) and inv:IsItemAllowed(item,i) then dest=i; break end
                end
                assert(dest, "A free storage slot is required")
                local result={target=id(v),item=id(item),before=before,stored_before=stored,
                    source_slot=slot,destination_slot=dest,bag_slots=bag:GetSizeLinear(),state="ready"}
                if p.commit~=true then return result end
                StaticFindObject("/Script/FactoryGame.Default__FGInventoryLibrary"):MoveInventoryItem(bag,slot,inv,dest)
                result.after=bag:GetNumItems(item)
                result.stored_after=inv:GetNumItems(item)
                result.moved=before-result.after
                assert(result.moved==result.stored_after-stored, "Unexpected inventory delta, inspect both inventories")
                result.state=result.moved>0 and "deposited" or "no_inventory_change"
                return result
            end
        end
        error("Storage disappeared")
    end
    if a=="take" then
        assert(foot and (p.kind=="storage" or p.kind=="pickup"),"Storage or loose pickup required on foot")
        for _,v in ipairs(actors(categories[p.kind])) do
            if id(v)==p.target then
                assert(dist(pos(v),pos(pawn))<=p.reach and p.reach<=650,"Outside interaction range")
                local item,slot=stock(v,p.kind,p.item)
                assert(item,"Requested item is no longer at source")
                local bag=pawn:GetInventory()
                local before=bag:GetNumItems(item)
                local source_id=id(v)
                local source_inventory,source_before
                if p.kind=="pickup" then pawn:Server_PickUpItem(v)
                else
                    local inv=v:GetStorageInventory()
                    assert(not bag:IsLocked() and not inv:IsLocked(),"Inventory locked")
                    source_inventory=inv
                    source_before=inv:GetNumItems(item)
                    local dest
                    for i=0,bag:GetSizeLinear()-1 do
                        if not valid(bag:GetItemClassAtIndex(i)) and bag:IsItemAllowed(item,i) then dest=i; break end
                    end
                    assert(dest,"A free bag slot is required for this stack")
                    StaticFindObject("/Script/FactoryGame.Default__FGInventoryLibrary"):MoveInventoryItem(inv,slot,bag,dest)
                end
                local after=bag:GetNumItems(item)
                local removed=source_inventory and source_before-source_inventory:GetNumItems(item) or nil
                local collected=after>before and (not removed or removed==after-before)
                return {state=collected and "collected" or "no_inventory_change",item=id(item),source_removed=removed,
                    source=source_id,before=before,after=after,added=after-before}
            end
        end
        error("Source disappeared")
    end
    if a=="walk" then
        p.epoch=ctx.status.sessionEpoch
        return dofile(ctx.root.."/Scripts/pilot_walk.lua")(req,ctx)
    end
    if a=="look" then
        pc:SetControlRotation({Yaw=num(p.yaw,-360,360),Pitch=num(p.pitch,-89,89),Roll=0})
        return status()
    end
    if a=="enter" then
        assert(foot,"Already in a vehicle")
        for _,v in ipairs(vehicles()) do
            if id(v)==p.vehicle then
                assert(dist(pos(v),pos(pawn))<=800,"Move within 8 m of the vehicle")
                assert(not v:HasActiveDriver() and v:CanDriverEnter(pawn),"Seat unavailable")
                assert(v:DriverEnter(pawn),"Entry rejected")
                assert(pc.Pawn:GetAddress()==v:GetAddress(),"Possession unconfirmed")
                return {mode="wheeled_vehicle",pawn=id(v)}
            end
        end
        error("Unknown wheeled vehicle")
    end
    if a=="exit" then
        assert(wheel,"Wheeled vehicle required")
        assert(status().speed_cm_s < 150,"Stop before exiting")
        assert(pawn:DriverLeave(false),"Exit rejected")
        assert(pc.Pawn:IsA("/Script/FactoryGame.FGCharacterPlayer"),"Exit unconfirmed")
        return {mode="foot",pawn=id(pc.Pawn)}
    end
    if a=="select" then
        local _,recipe=available(p.recipe)
        assert(recipe,"Choose an exact unlocked recipe from recipes")
        if building().recipe~=p.recipe then pawn:HotKeyRecipe(recipe) end
        return {requested=p.recipe}
    end
    if a=="close" then
        if pawn:IsBuildGunEquipped() then pawn:UnequipBuildGun() end
        return {equipped=pawn:IsBuildGunEquipped()}
    end
    if a=="rotate" then
        local before,state=building()
        assert(before.equipped,"Select a recipe first")
        state:Scroll(num(p.steps,-8,8))
        return {steps=p.steps}
    end
    local start=pos(pawn)
    local t=gs:GetRealTimeSeconds(ctx.world)
    local tick,release,initial
    if a=="follow_route" then
        assert(foot and ctx.status.mode=="RUNNING" and p.expected_epoch==ctx.status.sessionEpoch, "Active session required")
        assert(type(p.points)=="table" and #p.points>=1 and #p.points<=24,"Expected 1 to 24 waypoints")
        num(p.timeout_s,2,60)
        local length,prior=0,start
        for _,point in ipairs(p.points) do
            for _,key in ipairs({"x","y","z"}) do num(point[key],-1000000,1000000) end
            length=length+dist(prior,point);prior=point
        end
        assert(length<=12000,"Route exceeds 120 m")
        tick,release,initial=dofile(ctx.root.."/Scripts/pilot_route.lua")(req,ctx)
    elseif a=="n3_walk" then
        -- Only straight segments of the installed, enclosed service viaduct.
        -- Confirm support every frame. The old SW end rail is the sole jump.
        assert(foot and session=="test" and p.expected_epoch==ctx.status.sessionEpoch
            and ctx.status.mode=="RUNNING" and pawn:HasAuthority(),"Local Pioneer required")
        local legs={{"y",135600,62400,67200},{"x",67200,130800,135600},
                    {"y",130800,67200,88000},{"x",88000,95600,130800}}
        local path=assert(legs[p.leg],"Choose one surveyed straight")
        local axis,fixed,lo,hi=table.unpack(path)
        local side=axis=="x" and "y" or "x"
        local goal=num(p.goal,lo,hi)
        -- Closed after displacement at Y819. The wall stops a stride,
        -- but does not contain a strong external impulse.
        assert(p.leg~=3 or (start.y<=79000 and goal<=79000),"South shelf closed pending enclosure")
        local dir=goal>start[axis] and 1 or -1
        local rail=p.leg==1 and 62800 or nil
        local cross=rail and (goal-rail)*(start[axis]-rail)<0
        assert(start[axis]>=lo-90 and start[axis]<=hi+90 and math.abs(start[side]-fixed)<85
            and math.abs(start.z-14898)<8 and math.abs(goal-start[axis])<=11500
            and (not rail or math.abs(goal-rail)>=275) and (not cross or math.abs(start[axis]-rail)>180)
            and pawn.CharacterMovement:IsMovingOnGround() and not pawn:IsBuildGunEquipped(),"Check viaduct start")
        local life=vitals()
        assert(life.health==100 and exposureClear(life) and not life.in_radiation_zone,"Check exposure")
        local s=dofile(ctx.root.."/Scripts/pilot_sensor.lua")({params={yaw=0}},ctx,true)
        local function clear(u,v)
            local x,y=u,v
            if axis=="y" then x,y=v,u end
            if not s.overlap(x,y,14780,12,15) then return false end
            if rail and math.abs(u-rail)<85 then
                return cross and not s.overlap(x,y,15038,42,103)
            end
            return not s.overlap(x,y,14903,44,98)
        end
        if cross then
            for i=-225,255,20 do assert(clear(rail+i,start[side]),"Check end rail and landing") end
        end
        assert(clear(goal,fixed),"Check destination")
        local jumped,air,launched=false,false,0
        local initialRot=pc:GetControlRotation()
        local last,advanced=start[axis],0
        initial={peak=0,jumped=false}
        release=function()if jumped and live(pawn) then pawn:StopJumping() end end
        tick=function(elapsed,r)
            local q=pos(pawn)
            local hp=vitals()
            local ground=pawn.CharacterMovement:IsMovingOnGround()
            local rot=pc:GetControlRotation()
            local left=(goal-q[axis])*dir
            r.position_cm=q;r.health=hp.health;r.seconds=elapsed;r.zone=hp.in_radiation_zone
            r.peak=math.max(r.peak,q.z-start.z)
            if r.cancel then return "cancelled" end
            if hp.dead or hp.health<100 or hp.in_radiation_zone or not exposureClear(hp) then return "exposure_stop" end
            if elapsed>60 or math.abs(q[side]-fixed)>100 or q.z<14884 or q.z>15122 or left< -90
                or ctx.status.sessionEpoch~=p.expected_epoch or ctx.status.mode~="RUNNING"
                or math.abs((rot.Yaw-initialRot.Yaw+180)%360-180)>4 or math.abs(rot.Pitch-initialRot.Pitch)>4
                or pawn:IsBuildGunEquipped() then return "interrupted" end
            if (q[axis]-last)*dir>12 then last=q[axis];advanced=elapsed end
            if elapsed-advanced>2.4 then return "stalled" end
            if jumped and not ground then air=true end
            if not jumped and not ground then return "unexpected_fall" end
            if cross and not jumped and (rail-q[axis])*dir<167 then
                pawn:Jump(); jumped=true;launched=elapsed;r.jumped=true
            end
            if jumped and elapsed-launched>.12 then pawn:StopJumping() end
            if jumped and ground and elapsed-launched>.35 and (rail-q[axis])*dir>0 then return "check_jump" end
            if left<=6 then
                if not ground then return end
                if math.abs(q.z-14898)>6 or (cross and (not air or r.peak<115)) then return "check_landing" end
                return "completed"
            end
            for _,d in ipairs({40,95,150})do
                if not clear(q[axis]+dir*math.min(d,left),q[side]) then return "blocked" end
            end
            local steer=math.max(-.12,math.min(.12,(fixed-q[side])/150))
            pawn:AddMovementInput({X=axis=="x" and dir or steer,Y=axis=="y" and dir or steer,Z=0},
                math.min(.97,math.max(.19,left/185)),false)
        end
    elseif a=="east_egress" or a=="sw_egress" then
        -- Escape in either direction on P1's enclosed, level platform.
        -- World inputs only. Rails at X 1368 and 1376 m.
        assert(foot and session=="test" and p.expected_epoch==ctx.status.sessionEpoch
            and ctx.status.mode=="RUNNING" and pawn:HasAuthority(),"Local Pioneer required")
        local west=a=="sw_egress"
        local rail=west and 136800 or 137600
        local goal=num(p.goal,west and 135600 or 137200,west and 137200 or 146900)
        assert(start.x>=(west and 135500 or 137150) and start.x<=(west and 137250 or 147000) and math.abs(start.z-14898)<8
            and math.abs(start.y-59200)<55 and math.abs(goal-start.x)<2600
            and math.abs(goal-rail)>=190 and pawn.CharacterMovement:IsMovingOnGround(),"Keep to the P1 service walk")
        local dir=goal>start.x and 1 or -1
        local s=dofile(ctx.root.."/Scripts/pilot_sensor.lua")({params={yaw=dir>0 and 0 or 180}},ctx,true)
        local cross=(goal-rail)*(start.x-rail)<0
        local rotation=pc:GetControlRotation()
        local function clear(x,y)
            local floor=14800
            local function hit(z,r,h)
                return s.overlap(x,y,z,r,h)
            end
            if not hit(floor-20,10,15) then return false end
            if math.abs(x-rail)<75 then
                return cross and not hit(floor+238,42,103)
            end
            return not hit(floor+102,42,98)
        end
        for d=0,math.abs(goal-start.x),30 do assert(clear(start.x+d*dir,start.y),"Survey the deck again") end
        assert(clear(goal,start.y) and clear(goal+dir*45,start.y),"Check destination")
        local jumped,air,launched=false,false,nil
        local hp=vitals().health
        assert(hp>=60 and not pawn:IsBuildGunEquipped(),"Check Pioneer")
        initial={jumped=false,peak=0}
        release=function()if jumped and live(pawn) then pawn:StopJumping() end end
        tick=function(elapsed,r)
            local q=pos(pawn)
            local life=vitals()
            local delta=(goal-q.x)*dir
            local toRail=(rail-q.x)*dir
            local ground=pawn.CharacterMovement:IsMovingOnGround()
            local rot=pc:GetControlRotation()
            r.x=q.x;r.y=q.y;r.z=q.z;r.peak=math.max(r.peak,q.z-start.z)
            r.hp=life.health;r.zone=life.in_radiation_zone;r.level=life.radiation
            if life.dead or life.health<60 or hp-life.health>3 or (life.radiation>.008 and dir==(west and -1 or 1))
                or elapsed>7 or math.abs(q.y-59200)>60 or math.abs(q.y-start.y)>18
                or math.abs((rot.Yaw-rotation.Yaw+180)%360-180)>4 or math.abs(rot.Pitch-rotation.Pitch)>4
                or q.z<14884 or q.z>15110 or delta< -85 then return "interrupted" end
            if jumped and not ground then air=true end
            if not jumped and not ground then return "unexpected_fall" end
            if cross and not jumped and toRail<168 then
                pawn:Jump();jumped=true;r.jumped=true;launched=elapsed
            end
            if jumped and elapsed-launched>.12 then pawn:StopJumping() end
            if jumped and ground and elapsed-launched>.35 and toRail>0 then return "check_jump" end
            if delta<=5 then
                if not ground then return end
                if math.abs(q.z-14898)>6 or (cross and (not air or r.peak<115)) then return "check_landing" end
                return "completed"
            end
            if not clear(q.x+dir*42,q.y) then return "blocked" end
            pawn:AddMovementInput({X=dir,Y=0,Z=0},math.min(.98,math.max(.18,delta/170)),false)
        end
    elseif a=="travel_step" then
        assert(foot and ctx.status.mode=="RUNNING", "Running Pioneer required")
        num(p.yaw,-360,360)
        num(p.distance_cm,25,250)
        tick,release,initial=dofile(ctx.root.."/Scripts/pilot_travel.lua")(req,ctx)
    elseif a=="drive" then
        assert(wheel,"Wheeled vehicle required")
        local throttle=num(p.throttle,-1,1)
        assert(throttle==0 or pawn:HasFuel() or pawn.mNeedsFuelToDrive==false,"Vehicle needs fuel")
        local steering=num(p.steering,-1,1)
        local brake=num(p.brake,0,1)
        local duration=num(p.seconds,0.1,3)
        local m=pawn:GetVehicleMovementComponent()
        local goal=p.goal
        if goal then
            for _,k in ipairs({"x","y","z"}) do num(goal[k],-10000000,10000000) end
        end
        release=function()
            if live(m) then m:SetThrottleInput(0); m:SetSteeringInput(0); m:SetBrakeInput(0) end
        end
        tick=function(elapsed,r)
            r.displacement_cm=dist(start,pos(pawn))
            r.speed_cm_s=status().speed_cm_s
            r.heading=pawn:K2_GetActorRotation().Yaw
            if elapsed>=duration then return "completed" end
            if goal then
                local here=pos(pawn)
                local dx,dy=goal.x-here.x,goal.y-here.y
                r.remaining_cm=math.sqrt(dx*dx+dy*dy)
                if r.remaining_cm<320 and math.abs(here.z-goal.z)<350 then return "completed" end
                local angle=(math.deg(math.atan(dy,dx))-r.heading+180)%360-180
                steering=math.max(-1,math.min(1,angle/35))
            end
            m:SetThrottleInput(throttle); m:SetSteeringInput(steering); m:SetBrakeInput(brake)
        end
    elseif a=="climb" then
        assert(foot,"Pioneer must be on foot")
        local yaw=num(p.yaw,-360,360)
        local seconds=num(p.seconds,0.1,2)
        local limit=num(p.height_cm or 0,0,2000)
        local pitch=p.up and 65 or -65
        pc:SetControlRotation({Yaw=yaw,Pitch=pitch,Roll=0})
        local rad=math.rad(yaw)
        assert(valid(pawn:GetCurrentLadderComponent()) or p.up,"Attach before descending")
        tick=function(elapsed,r)
            local attached=valid(pawn:GetCurrentLadderComponent())
            r.attached=r.attached or attached
            r.height_cm=pos(pawn).z-start.z
            if elapsed>=seconds or (r.attached and not attached) or (limit>0 and (p.up and r.height_cm or -r.height_cm)>=limit) then
                return r.attached and (p.up and r.height_cm or -r.height_cm)>10 and "completed" or "no_climb"
            end
            if not attached and (dist(start,pos(pawn))>130 or not pawn.CharacterMovement:IsMovingOnGround()) then return "no_climb" end
            pawn:AddMovementInput({X=math.cos(rad)*0.5,Y=math.sin(rad)*0.5,Z=attached and (p.up and 0.85 or -0.85) or 0},1,false)
        end
    elseif a=="jump" then
        assert(foot and pawn:CanJump(),"Cannot jump here")
        release=function() if live(pawn) then pawn:StopJumping() end end
        pawn:Jump()
        tick=function(elapsed,r)
            r.rise_cm=math.max(r.rise_cm or 0,pos(pawn).z-start.z)
            if elapsed>=0.12 then release() end
            if elapsed>=0.45 then return r.rise_cm>2 and "completed" or "blocked" end
        end
    elseif a=="place" then
        local before,state=building()
        assert(before.recipe==p.recipe and before.can_construct,"Recipe or placement invalid")
        assert(dist(before.position_cm,{x=p.x,y=p.y,z=p.z})<=15,"Preview moved; inspect before placing")
        local function nearby()
            local ids={}
            for _,v in ipairs(actors(before.build_class)) do
                if dist(pos(v),before.position_cm)<=150 then ids[id(v)]=true end
            end
            return ids
        end
        local existing=nearby()
        state:PrimaryFire()
        state:PrimaryFireRelease()
        tick=function(elapsed,r)
            if elapsed<0.15 then return end
            for key in pairs(nearby()) do
                if not existing[key] then r.actor=key; r.position_cm=before.position_cm; return "built" end
            end
            if elapsed>=1.3 then
                local next_preview=building()
                if before.ladder_step~=nil and next_preview.ladder_step~=nil and next_preview.ladder_step~=before.ladder_step then
                    return "adjust_ladder_height"
                end
                return "no_new_actor"
            end
        end
    else error("Unknown control action") end
    local receipt=initial or {}
    receipt.state="running"; receipt.sequence=req.requestId; receipt.action=a
    ctx.state.factoryControlJob=receipt
    local handle
    handle=LoopInGameThreadAfterFrames(1,function()
        local ok,result=pcall(function()
            if not live(pawn) or not valid(pc) or not valid(pc.Pawn) or pc.Pawn:GetAddress()~=pawn:GetAddress()
                or gs:IsGamePaused(ctx.world) then return "interrupted" end
            return tick(gs:GetRealTimeSeconds(ctx.world)-t,receipt)
        end)
        if not ok or result then
            receipt.state=ok and result or "error"
            if not ok then receipt.error=tostring(result) end
            if release then
                local released,err=pcall(release)
                receipt.inputs_released=released
                if not released then receipt.error=tostring(err); receipt.state="error" end
            end
            CancelDelayedAction(handle)
        end
    end)
    return receipt
end
