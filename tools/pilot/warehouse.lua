-- Local single-player pilot. Commands run once, on the game thread, after the epoch/session guards.
return function(req,ctx,util)
    local p,pawn,valid=req.params,ctx.pawn,ctx.valid
    local id,pos,dist,actors,live,num=util.id,util.pos,util.dist,util.actors,util.live,util.num
    local op=p.op
    local function joinConveyor(beltEnd,inlet)
        local class="/Script/FactoryGame.FGFactoryConnectionComponent"
        assert(beltEnd:IsA(class) and inlet:IsA(class),"Only conveyor ports")
        beltEnd:SetConnection(inlet)
    end
    if op=="actor_index" then
        if p.command=="enable" then
            if not ctx.helpers.pilotActors then
                ctx.helpers.pilotActors,ctx.helpers.pilotStats=dofile(ctx.root.."/Scripts/pilot_actor_index.lua")(ctx.helpers)
            end
        elseif p.command=="restore" then ctx.helpers.pilotActors=nil
        elseif p.command=="test" then
            local a=os.clock()
            local first=ctx.helpers.pilotActors(ctx.world,"Build_StorageContainerMk2_C")
            local b=os.clock()
            local second=ctx.helpers.pilotActors(ctx.world,"Build_StorageContainerMk2_C")
            return {n=#first,second=#second,initial_ms=(b-a)*1000,indexed_ms=(os.clock()-b)*1000,stats=ctx.helpers.pilotStats}
        else assert(p.command=="status") end
        return {enabled=ctx.helpers.pilotActors~=nil,stats=ctx.helpers.pilotStats}
    end
    if op=="fast_context" then
        if not ctx.state.fastContext then
            ctx.state.fastContext=dofile(ctx.root.."/Scripts/pilot_fast_context.lua")(ctx.helpers)
        end
        local result=ctx.state.fastContext(p.command,ctx.pc,ctx.world)
        if p.command=="restore" then ctx.state.fastContext=nil end
        return result
    end
    if op=="timings" then
        -- Sample the two lookups used in idle snapshots. Do not keep
        -- references across callbacks or change game state.
        local a=os.clock()
        local pc=ctx.helpers.GetPlayerController()
        local b=os.clock()
        local world=ctx.helpers.GetWorld()
        local c=os.clock()
        assert(valid(pc) and pc:GetAddress()==ctx.pc:GetAddress() and
            valid(world) and world:GetAddress()==ctx.world:GetAddress(),"World changed")
        local gs=ctx.helpers.GetGameplayStatics()
        local delta=gs:GetWorldDeltaSeconds(ctx.world)
        return {player_ms=(b-a)*1000,world_ms=(c-b)*1000,game_step_ms=delta*1000}
    end
    if op=="restore" then
        if ctx.state.photoStop then ctx.state.photoStop() end
        return {restored=ctx.pc:GetViewTarget():GetAddress()==pawn:GetAddress()}
    end
    if op=="film_quality" then
        assert(p.session=="test" and not ctx.state.photoStop,"Finish the shot first")
        local lib=ctx.helpers.GetKismetSystemLibrary()
        local groups={"sg.AntiAliasingQuality","sg.PostProcessQuality","sg.TextureQuality",
            "sg.ShadowQuality","sg.EffectsQuality","sg.ViewDistanceQuality","sg.FoliageQuality"}
        local key=groups[p.group]
        if key then
            assert(p.quality==0 or p.quality==1 or p.quality==2)
            lib:ExecuteConsoleCommand(ctx.world,key.." "..tostring(p.quality),ctx.pc)
        end
        local result={}
        for _,k in ipairs(groups) do result[k]=lib:GetConsoleVariableIntValue(k) end
        return result
    end
    if op=="photo" or op=="view" or op=="film" then
        local pc=ctx.pc
        local previous=pc:GetViewTarget()
        assert(valid(previous) and previous:GetAddress()==pawn:GetAddress(),"Player camera busy")
        local where={X=num(p.x,-300000,400000),Y=num(p.y,-300000,400000),Z=num(p.z,-40000,180000)}
        local angle={Roll=0,Pitch=num(p.pitch,-88,88),Yaw=num(p.yaw,-360,360)}
        local ui,visibility,duration,delta
        if op=="film" then
            assert(valid(pc.MyHUD) and valid(pc.MyHUD.mGameUI),"No game overlay")
            ui=pc.MyHUD.mGameUI
            visibility=ui:GetVisibility()
            duration=num(p.seconds,2,18)
            delta={X=num(p.dx,-18000,18000),Y=num(p.dy,-18000,18000),Z=num(p.dz,-10000,10000),
                Yaw=num(p.pan,-100,100),Pitch=num(p.tilt,-80,80)}
            -- A distant viewpoint can stream out the terrain under the player.
            -- Only accept local linear camera paths, including their far ends.
            local origin=pos(pawn)
            local function nearby(t)
                return dist(origin,{x=where.X+t*delta.X,y=where.Y+t*delta.Y,z=where.Z+t*delta.Z})<=48000
            end
            assert(nearby(0) and nearby(1),"Keep film camera near the Pioneer")
            assert(math.abs(angle.Pitch+delta.Pitch)<89)
        end
        local c=ctx.world:SpawnActor(StaticFindObject("/Script/Engine.CameraActor"),where,angle)
        assert(live(c),"Photo camera unavailable")
        c:K2_SetActorRotation(angle,false)
        local started=ctx.helpers.GetGameplayStatics():GetRealTimeSeconds(ctx.world)
        local finish,finishHandle
        local timeout=op=="view" and 24 or 6
        if duration then timeout=duration+2.5 end
        finish=function()
            ctx.state.photoStop=nil
            if valid(ui) then ui:SetVisibility(visibility) end
            if valid(c) then
                if valid(pc) and valid(previous) and valid(pc:GetViewTarget()) and pc:GetViewTarget():GetAddress()==c:GetAddress() then
                    pc:SetViewTargetWithBlend(previous,0,0,0,false)
                end
                c:K2_DestroyActor()
            end
            CancelDelayedAction(finishHandle)
        end
        local captured=false
        finishHandle=LoopInGameThreadAfterFrames(1,function()
            if not valid(ctx.world) or not valid(pc) or not valid(c) or not valid(previous) then return finish() end
            local elapsed=ctx.helpers.GetGameplayStatics():GetRealTimeSeconds(ctx.world)-started
            if elapsed>timeout then return finish() end
            if duration then
                if not valid(pc:GetViewTarget()) or pc:GetViewTarget():GetAddress()~=c:GetAddress() then return finish() end
                if math.abs(pawn:GetVelocity().Z)>300 then return finish() end
                local f=math.min(1,math.max(0,(elapsed-1.5)/duration))
                local ok=pcall(function()
                    c:K2_SetActorLocationAndRotation({X=where.X+delta.X*f,Y=where.Y+delta.Y*f,Z=where.Z+delta.Z*f},
                        {Pitch=angle.Pitch+delta.Pitch*f,Yaw=angle.Yaw+delta.Yaw*f,Roll=0},false,{},false)
                end)
                if not ok then return finish() end
            end
            if op=="photo" and not captured and elapsed>3 and valid(pc:GetViewTarget()) and pc:GetViewTarget():GetAddress()==c:GetAddress() then
                captured=true
                ctx.helpers.GetKismetSystemLibrary():ExecuteConsoleCommand(ctx.world,"Shot",pc)
            end
        end)
        pc:SetViewTargetWithBlend(c,0,0,0,false)
        ctx.state.photoStop=finish
        if duration then ui:SetVisibility(1) end
        local r=c:K2_GetActorRotation()
        return {camera=id(c),pitch=r.Pitch,yaw=r.Yaw,roll=r.Roll,loc=pos(c)}
    end
    if op=="electronics" then
        if ctx.state.electronics and p.command=="upgrade" then
            local old=ctx.state.electronics("status")
            if old.version==1 or old.version==2 or old.version==3 or old.version==4 or old.version==5 or old.version==6 or old.version==7 or old.version==8 or old.version==9 or old.version==10 or old.version==11 or old.version==12 or old.version==13 or old.version==14 or old.version==15 or old.version==16 then
                assert(not old.fault and ((util.vehicle and old.status=="waiting") or old.status=="holding" or old.status=="radio batch ready" or old.status=="waiting for O2" or old.status=="computer buffer ready" or old.status=="protect boards" or old.status=="sent"),"Wait for idle R2 worker")
                local new=dofile(ctx.root.."/Scripts/pilot_electronics.lua")(ctx.helpers,ctx.root.."/Scripts",ctx.json)
                local state=new("status")
                assert(state.version==17,"Check R2 installation")
                state.loads,state.totals,state.last,state.dispatch=old.loads,old.totals,old.last,old.dispatch
                state.finishLots=old.finishLots or 0
                state.acuReceipt,state.scReceipt=old.acuReceipt,old.scReceipt
                state.boardPlastic,state.boardReceipt=old.boardPlastic,old.boardReceipt
                state.r3Sheet,state.r3Boards,state.r3Plastic,state.r3Returns=old.r3Sheet,old.r3Boards,old.r3Plastic,old.r3Returns
                state.eastSent=old.eastSent
                state.sheetTotal,state.sheetReturns=old.sheetTotal,old.sheetReturns
                state.radioAt,state.radioSpare=old.radioAt,old.radioSpare
                old.fault="Retired by R2 v17"
                ctx.state.electronics=new
            end
        end
        if not ctx.state.electronics and p.command=="preview" then
            ctx.state.electronics=dofile(ctx.root.."/Scripts/pilot_electronics.lua")(ctx.helpers,ctx.root.."/Scripts",ctx.json)
        end
        return ctx.state.electronics and ctx.state.electronics(p.command) or {status="unconfigured"}
    end
    if op=="construction" then
        if ctx.state.construction and p.command=="upgrade" then
            local old=ctx.state.construction("status")
            if old.version==1 or old.version==2 or old.version==3 or old.version==4 or old.version==5 or old.version==6 or old.version==7 or old.version==8 or old.version==9 or old.version==10 or old.version==11 or old.version==12 or old.version==13 or old.version==14 or old.version==15 or old.version==16 or old.version==17 or old.version==18 or old.version==19 or old.version==20 or old.version==21 then
                assert(not old.coalFault and not old.fault and not old.frameFault and not old.plateFault and not old.c3Fault and not old.n2Fault and not old.c4Fault and not old.beamFault and not old.frameBeamFault and ((util.vehicle and old.status=="waiting") or old.status=="holding" or old.status=="sent"),"Check C1 worker")
                local new=dofile(ctx.root.."/Scripts/pilot_construction.lua")(ctx.helpers,ctx.root.."/Scripts",ctx.json)
                local state=new("status")
                assert(state.version==22,"Check construction installation")
                state.loads,state.totals,state.last,state.lastDeck=old.loads,old.totals,old.last,old.lastDeck
                state.computerCable,state.lastComputer=old.computerCable,old.lastComputer
                state.lastFrames=old.lastFrames
                state.plateReceipts=old.plateReceipts
                state.c3Delivery,state.c3Frames,state.c3Storage=old.c3Delivery,old.c3Frames,old.c3Storage
                state.n2Delivery,state.n2Time=old.n2Delivery,old.n2Time
                state.c4Intake,state.c4Delivery=old.c4Intake,old.c4Delivery
                state.c4Storage,state.c4Index=old.c4Storage,old.c4Index
                state.beamConcrete,state.beamDelivery=old.beamConcrete,old.beamDelivery
                state.frameBeamDelivery=old.frameBeamDelivery
                state.n3Delivery,state.n3Fault=old.n3Delivery,old.n3Fault
                state.coalReceipts=old.coalReceipts
                old.fault="Retired by construction v22"
                ctx.state.construction=new
            end
        end
        if not ctx.state.construction and p.command=="preview" then
            ctx.state.construction=dofile(ctx.root.."/Scripts/pilot_construction.lua")(ctx.helpers,ctx.root.."/Scripts",ctx.json)
        end
        return ctx.state.construction and ctx.state.construction(p.command) or {status="unconfigured"}
    end
    if op=="radio" then
        if ctx.state.radio and p.command=="upgrade" then
            local old=ctx.state.radio("status")
            if old.version==1 or old.version==2 or old.version==3 or old.version==4 or old.version==5 then
                assert(not old.fault and ((util.vehicle and old.status=="waiting") or old.status=="holding" or old.status=="sent" or old.status=="batch ready"),"Wait for healthy R1 worker")
                local new=dofile(ctx.root.."/Scripts/pilot_radio.lua")(ctx.helpers,ctx.root.."/Scripts",ctx.json)
                local state=new("status")
                assert(state.version==6,"Check R1 installation")
                state.loads,state.totals,state.last,state.lastDeck=old.loads,old.totals,old.last,old.lastDeck
                old.fault="Retired by R1 v6"
                ctx.state.radio=new
            end
        end
        if not ctx.state.radio and p.command=="preview" then
            ctx.state.radio=dofile(ctx.root.."/Scripts/pilot_radio.lua")(ctx.helpers,ctx.root.."/Scripts",ctx.json)
        end
        return ctx.state.radio and ctx.state.radio(p.command) or {status="unconfigured"}
    end
    if op=="collector" then
        if p.command=="upgrade" and ctx.state.supply then
            local old=ctx.state.supply("status")
            if (old.version or 1)<18 then
                assert(old.enabled and not old.fault and not old.returnFault and not old.spillFault and ((util.vehicle and old.status=="waiting") or old.status=="holding" or old.status=="in transit"),"Collector must be idle")
                local new=dofile(ctx.root.."/Scripts/pilot_supply.lua")(ctx.helpers,ctx.root.."/Scripts",ctx.json)
                local nextState=new("status")
                assert(nextState.version==18,"Unexpected collector")
                nextState.clock,nextState.lastOilSort=old.clock,old.lastOilSort
                nextState.oilPickups=old.oilPickups
                nextState.resumeItem=old.last and old.last.item
                nextState.spillTotals,nextState.lastSpill=old.spillTotals,old.lastSpill
                nextState.spillCursor,nextState.nextReturn=old.spillCursor,old.nextReturn
                nextState.returnTotals=old.returnTotals
                nextState.lastReturn=old.lastReturn
                nextState.loads=old.loads
                nextState.last=old.last
                nextState.scDelivery=old.scDelivery
                nextState.cursor=old.cursor
                -- Previous versions check this latch before any reads or writes.
                old.fault="Replaced by collector v18"
                ctx.state.supply=new
            end
        end
        if p.command=="recover_menu" and ctx.state.supply then
            local prior=ctx.state.supply("status")
            assert(prior.status=="stopped" and prior.loads==0 and not prior.enabled and
                tostring(prior.fault):find("GetSessionName",1,true),"Only a stopped menu initialization can be replaced")
            -- The old fault-latched callback cannot run another transfer.
            ctx.state.supply=nil
        end
        if not ctx.state.supply then
            ctx.state.supply=dofile(ctx.root.."/Scripts/pilot_supply.lua")(ctx.helpers,ctx.root.."/Scripts",ctx.json)
        end
        return ctx.state.supply(p.command)
    end
    local function only(class,target)
        local result
        for _,v in ipairs(actors(class)) do
            if not target or id(v)==target then
                assert(not result,"Multiple matches for "..class)
                result=v
            end
        end
        return assert(result,"No live match for "..class)
    end
    local bag
    if not util.vehicle then bag=pawn:GetInventory() end
    if op=="elevator_screen" then
        assert((p.command=="status" or p.command=="open" or p.command=="close") and not p.commit and p.session=="test" and
            pawn:HasAuthority() and not util.vehicle,"Local elevator HUD only")
        local tower=only("Build_SpaceElevator_C")
        local manager=only("FGGamePhaseManager")
        local widget=tower:GetInteractWidgetClass()
        assert(valid(widget) and id(tower)=="Build_SpaceElevator_C_2147315430","Check elevator")
        local result={tower=id(tower),widget=id(widget),state=tower:GetSpaceElevatorState(),
            current=id(manager:GetCurrentGamePhase()),target=id(manager:GetTargetGamePhase()),
            ready=tower:IsReadyToUpgrade(),paid={},controls={},events={}}
        for _,slot in ipairs(manager.mTargetGamePhasePaidOffCosts) do
            local row=slot
            local item=id(row.ItemClass)
            assert(not result.paid[item] and row.Amount>=0,"Invalid paid ledger")
            result.paid[item]=row.Amount
        end
        -- The game owns the lever, payment and phase transition. Bind only its stock UI.
        local hud=ctx.pc.MyHUD
        assert(id(widget)=="BPW_SpaceElevator_C" and valid(hud) and valid(hud.mGameUI),"Check elevator HUD")
        local active
        for _,el in ipairs(hud.mGameUI:GetInteractWidgetStack()) do
            local w=el:get()
            if valid(w) and w:IsVisible() then
                assert(not active and w:GetClass():GetAddress()==widget:GetAddress()
                    and valid(w.mInteractObject) and w.mInteractObject:GetAddress()==tower:GetAddress()
                    and w:GetOwningPlayer():GetAddress()==ctx.pc:GetAddress(),"Other interaction open")
                active=w
                result.instance=id(w)
                local slider=w.mLeverSlider
                if p.command=="status" and valid(slider) then
                    result.lever={enabled=slider:GetIsEnabled(),visible=slider:IsVisible(),
                        ready=w.mIsReadyForNexrState,locked=w.mIsLeverLocked,value=slider:GetValue(),
                        position=w.mLeverPosition,lerp=w.mIsleverLerping}
                    local panel=w.BPW_ProjectAssemblyLaunch
                    if valid(panel) then result.lever.assembly=panel:IsVisible() end
                end
            end
        end
        result.open=active~=nil
        if p.command~="status" then
            assert(p.tower==result.tower and not ctx.state.photoStop
                and ctx.pc:GetViewTarget():GetAddress()==pawn:GetAddress() and not pawn:IsBuildGunEquipped(),"Check camera")
            if p.command=="open" then
                assert(not active and not hud.mGameUI:HasActiveInteractWidget(),"Close existing UI first")
                assert(result.current=="GP_Project_Assembly_Phase_3" and result.target=="GP_Project_Assembly_Phase_4"
                    and result.ready and (result.state==0 or result.state==1),"Phase 4 not ready")
                local count=0
                for _ in pairs(result.paid) do count=count+1 end
                assert(count==4 and result.paid.Desc_SpaceElevatorPart_7_C==500
                    and result.paid.Desc_SpaceElevatorPart_6_C==500 and result.paid.Desc_SpaceElevatorPart_8_C==250
                    and result.paid.Desc_SpaceElevatorPart_9_C==100,"Check paid ledger")
                hud:OpenInteractUI(widget,tower)
            else
                assert(active and result.instance==p.instance,"Elevator window changed")
                hud:CloseInteractUIIfOpen()
            end
            result.dispatched=true
        end
        widget:ForEachProperty(function(prop)
            table.insert(result.controls,id(prop))
        end)
        widget:ForEachFunction(function(fn)
            table.insert(result.events,id(fn))
        end)
        return result
    end
    if op=="hub_screen" then
        -- Always bind to the terminal belonging to the current world's HUB.
        -- Only the stock HUD controls opening and closing. No payment here.
        assert(p.session=="test" and pawn:HasAuthority() and not util.vehicle)
        local hub=only("FGBuildableTradingPost")
        local t=hub.mHubTerminal
        assert(live(t) and only("Build_HubTerminal_C"):GetAddress()==t:GetAddress(),"Check HUB terminal")
        local widget=t:GetInteractWidgetClass()
        assert(valid(widget) and id(widget)=="BPW_Hub_C","Unknown HUB UI")
        local hud=ctx.pc.MyHUD
        assert(valid(hud) and valid(hud.mGameUI),"Game HUD unavailable")
        local function active()
            local found
            for _,v in ipairs(hud.mGameUI:GetInteractWidgetStack()) do
                local w=v:get()
                if valid(w) and w:IsVisible() then
                    assert(not found and w:GetClass():GetAddress()==widget:GetAddress()
                        and valid(w.mInteractObject) and w.mInteractObject:GetAddress()==t:GetAddress()
                        and w:GetOwningPlayer():GetAddress()==ctx.pc:GetAddress(),"Other interaction open")
                    found=w
                end
            end
            return found
        end
        local w=active()
        local r={hub=id(hub),terminal=id(t),where=pos(t),widget=id(widget),open=w~=nil}
        if p.command=="particle" then
            assert(w and id(w)==p.instance and p.terminal==id(t) and p.hub==id(hub) and
                not ctx.state.photoStop and ctx.pc:GetViewTarget():GetAddress()==pawn:GetAddress(),"HUB changed")
            local function enabled(o)return valid(o) and o:IsVisible() and o:GetIsEnabled()end
            local tech="Schematic_8-5_C"
            local sm=only("FGSchematicManager")
            local function code(v)return valid(v) and id(v) or "" end
            r.instance=id(w)
            r.tier=w.mCurrentlySelectedTier
            r.selecting=w.mMilestoneSelectionTabActive
            r.selected=code(w.mSelectedSchematic)
            r.active=code(sm:GetActiveSchematic())
            assert(r.active=="" or r.active==tech,"Keep other milestone")
            if r.selecting then
                local button,row
                for _,el in ipairs(w.mTierList:GetAllChildren()) do
                    local o=el:get()
                    if enabled(o) and id(o:GetClass())=="BPW_Hub_TierButton_C" and o.mTier==8 and enabled(o.mButton) then
                        assert(not button);button=o
                    end
                end
                r.available={}
                for _,el in ipairs(w.mSchematicList:GetAllChildren()) do
                    local o=el:get()
                    if enabled(o) and id(o:GetClass())=="BPW_Hub_SchematicButton_C" and enabled(o.mButton) then
                        local k=code(o.mSchematic)
                        r.available[#r.available+1]=k
                        if k==tech then assert(not row);row=o end
                    end
                end
                if p.step=="tier" then
                    assert(button and r.tier~=8)
                    button:BndEvt__BPW_Hub_TierButton_mButton_K2Node_ComponentBoundEvent_0_OnButtonClickedEvent__DelegateSignature()
                elseif p.step=="select" then
                    assert(row and r.tier==8 and r.selected~=tech)
                    row:BndEvt__BPW_Hub_SchematicButton_mButton_K2Node_ComponentBoundEvent_0_OnButtonClickedEvent__DelegateSignature()
                elseif p.step=="activate" then
                    local b=w.BPW_Hub_SelectMilestoneButton
                    assert(row and r.tier==8 and r.selected==tech and r.active=="" and enabled(b) and b.mIsDisabled==false)
                    w["Handle Activate Milestone"](w)
                else assert(p.step=="read") end
            else
                local active=sm:GetActiveSchematic()
                assert(r.active==tech and code(w.mActiveSchematic)==tech and sm:IsShipAtTradingPost() and not sm:IsSchematicPurchased(active,ctx.pc),"Check HUB milestone")
                local panel=w.BPW_Hub_LaunchPanel
                assert(enabled(panel) and enabled(panel.mPayOffGrid),"Check payment grid")
                local required={Desc_CoolingSystem_C=200,Desc_ModularFrameFused_C=100,Desc_MotorLightweight_C=50,Desc_HighSpeedWire_C=2500}
                local function remaining()
                    local left={}
                    for _,el in ipairs(sm:GetRemainingCostFor(active)) do
                        local v=type(el.get)=='function' and el:get() or el
                        local key=code(v.ItemClass)
                        assert(required[key] and not left[key] and v.Amount>=0 and v.Amount<=required[key])
                        left[key]=v.Amount
                    end
                    return left
                end
                r.left=remaining()
                local seen={}
                for _,el in ipairs(panel.mPayOffGrid.mPayOffSlots) do
                    local slot=type(el.get)=='function' and el:get() or el
                    local key=code(slot.mItemAmount.ItemClass)
                    assert(enabled(slot) and code(slot.mSchematic)==tech and required[key] and not seen[key]
                        and slot.mItemAmount.Amount==required[key] and slot.mCurrentPaidOff+r.left[key]==required[key],"Check HUB grid balance")
                    seen[key]=true
                end
                for k in pairs(required) do assert(seen[k],"Check payment bindings") end
                if p.step=="launch" then
                    for _,n in pairs(r.left) do assert(n==0) end
                    assert(p.commit==true and sm:IsSchematicPaidOff(active),"Payment incomplete")
                    local gate={}
                    panel:IsLaunchingPossible(gate)
                    local platform=panel.Widget_TradingPost_LanuchButtonPlatform
                    local b=panel.mLaunchShipButton
                    assert(gate.isLaunchable and enabled(platform) and platform.IsTutorialPhase==false
                        and platform.IsButtonVisible and code(platform.mActiveSchematic)==tech
                        and enabled(b) and enabled(b.mButton) and b.IsClicked==false and b:GetLaunchButtonEnabled(),"Check launch button")
                    w["Handle Launch Pressed"](w)
                    r.dispatched=true
                elseif p.step=="pay" or p.step=="preview" then
                    assert(required[p.item] and r.left[p.item]>0 and not bag:IsLocked(),"Choose an unpaid item")
                    local view=dofile(ctx.root.."/Scripts/hub_inventory.lua")(ctx,hud.mGameUI,w,bag)
                    local source,descriptor
                    for _,slot in ipairs(view.slots) do
                        if enabled(slot) and valid(slot.mCachedInventoryComponent) and slot.mCachedInventoryComponent:GetAddress()==bag:GetAddress()
                          and code(slot.mItemClass)==p.item and slot.mIsCostSlot==false and slot.mIsLocked==false
                          and slot.mSlotIdx>=0 and slot.mSlotIdx<bag:GetSizeLinear() and slot.mNumItems>0
                          and (not source or slot.mNumItems>source.mNumItems) then source=slot end
                    end
                    assert(source,"HUB source stack unavailable")
                    r.slot=source.mSlotIdx
                    descriptor=bag:GetItemClassAtIndex(r.slot)
                    assert(code(descriptor)==p.item and bag.mInventoryStacks[r.slot+1].NumItems==source.mNumItems,"Stack changed")
                    r.before=bag:GetNumItems(descriptor)
                    r.quantity=math.min(source.mNumItems,r.left[p.item])
                    if p.step=="pay" then
                        assert(p.commit==true and p.slot==r.slot and p.before==r.before and p.quantity==r.quantity
                           and p.left==r.left[p.item] and r.before>=p.left,"Check payment preview")
                        local out={}
                        w:DropInventorySlotStack(source,out)
                        r.dispatched=true
                        r.moved=out.WasStackMoved
                    end
                else assert(p.step=="read") end
            end
            return r
        end
        if p.command=="open" or p.command=="close" then
            assert(p.terminal==id(t) and p.hub==id(hub) and not ctx.state.photoStop and
                ctx.pc:GetViewTarget():GetAddress()==pawn:GetAddress() and not pawn:IsBuildGunEquipped(),"Check camera")
            if p.command=="open" then
                assert(not w and not hud.mGameUI:HasActiveInteractWidget(),"Close existing interaction first")
                hud:OpenInteractUI(widget,t)
            else
                assert(w and id(w)==p.instance,"HUB instance changed")
                hud:CloseInteractUIIfOpen()
            end
            r.dispatched=true
        else
            assert(p.command=="status")
            if w then r.instance=id(w) end
        end
        return r
    end

    if p.joint=="hm-return" then
        assert(p.session=="test" and pawn:HasAuthority(),"Only test HM-1")
        local spec=assert(({
          ["2147167183"]={"Build_ConveyorBeltMk3_C_2147148523",55212.506,-80419.956,10216.013},
          ["2146823145"]={"Build_ConveyorBeltMk4_C_2147353722",58787.517,-66869.426,11380.677},
          ["2147149149"]={"Build_ConveyorBeltMk1_C_2147149147",57400,-60300,11700}
        })[p.old],"Unknown feeder")
        local function port(v,k)
            for _,e in ipairs(v:K2_GetComponentsByClass(StaticFindObject("/Script/FactoryGame.FGFactoryConnectionComponent"))) do
                local c=e:get()
                if valid(c) and id(c)==k then return c end
            end
            error("Unknown port")
        end
        local function linked(a,b)
            return a:IsConnected() and b:IsConnected() and a:GetConnection():GetAddress()==b:GetAddress() and b:GetConnection():GetAddress()==a:GetAddress()
        end
        local central=only("Build_ResourceSink_C","Build_ResourceSink_C_2146749158")
        local bus=only("Build_ConveyorAttachmentMerger_C","Build_ConveyorAttachmentMerger_C_2146749156")
        local tail=only("Build_ConveyorBeltMk4_C","Build_ConveyorBeltMk4_C_2147267440")
        local stub=only("Build_ConveyorBeltMk4_C","Build_ConveyorBeltMk4_C_2146749155")
        assert(central:HasPower() and linked(port(central,"Input0"),port(stub,"ConveyorAny1")) and
            linked(port(stub,"ConveyorAny0"),port(bus,"Output1")) and
            linked(port(bus,"Input1"),port(tail,"ConveyorAny1")),"Check central discharge")
        local b=port(only(spec[1]:match("^(Build_[%w_]+_C)_%d+$"),spec[1]),"ConveyorAny1")
        local point=b:K2_GetComponentLocation()
        local function gap(v)
            return math.sqrt((v.X-spec[2])^2+(v.Y-spec[3])^2+(v.Z-spec[4])^2)
        end
        assert(gap(point)<1 and b:GetDirection()==1,"Changed belt end")
        if op=="join" then
            local box=only("Build_StorageContainerMk1_C",assert(p.target))
            local c=port(box,"Input0")
            local q=c:K2_GetComponentLocation()
            local diff=(c:K2_GetComponentRotation().Yaw-b:K2_GetComponentRotation().Yaw)%360
            assert(gap(q)<1 and math.abs(diff-180)<0.1 and c:GetDirection()==0 and
                not b:IsConnected() and not c:IsConnected() and not port(box,"Output1"):IsConnected() and
                box:GetStorageInventory():IsEmpty(),"Changed handoff")
            if p.commit then
                joinConveyor(b,c)
                assert(linked(b,c),"Inspect field connection")
            end
            return {gap=gap(q),belt=spec[1],connected=linked(b,c)}
        end
        assert(op=="rework","Only inspect this disposal branch for return service")
        local sink
        if p.replace=="2146734876" then
            assert(p.old=="2146823145" and not b:IsConnected())
            sink=only("Build_StorageContainerMk1_C","Build_StorageContainerMk1_C_2146734876")
            local c=port(sink,"Output1")
            assert(sink:GetStorageInventory():IsEmpty() and not c:IsConnected() and not port(sink,"Input0"):IsConnected()
                and gap(c:K2_GetComponentLocation())<1,"Check reversed trial")
        else
            sink=only("Build_ResourceSink_C","Build_ResourceSink_C_"..p.old)
            local c=port(sink,"Input0")
            assert(gap(c:K2_GetComponentLocation())<1 and linked(b,c),"Old Sink not on this branch")
        end
        local gun=pawn:GetBuildGun()
        local state=gun:GetCurrentState()
        if not pawn:IsBuildGunEquipped() or not valid(state) or not state:IsA("/Script/FactoryGame.FGBuildGunStateDismantle") then
            if p.arm and not p.commit then
                if not pawn:IsBuildGunEquipped() then pawn:HotKeyBlueprint("HUB-Feed-01") end
                gun:GotoDismantleState()
            end
            return {ready=false,belt=spec[1]}
        end
        assert(state:IsCurrentBuildGunMode(state.mDefaultDismantleMode) and not state:IsMultiDismantleActive()
            and state:GetNumPendingDismantleActors(false)==0,"Require single dismantle mode")
        local free=0
        for i=0,bag:GetSizeLinear()-1 do if not valid(bag:GetItemClassAtIndex(i)) then free=free+1 end end
        assert(free>=8 and not bag:IsLocked(),"Need refund space")
        if p.commit then
            assert(not p.arm and p.belt==spec[1] and ctx.state.reliefSent~=(p.replace or p.old),"Check branch and receipt")
            ctx.state.reliefSent=p.replace or p.old
            state:Server_DismantleActors({sink},{})
        end
        return {ready=true,belt=spec[1],dispatched=p.commit}
    end
    if op=="powder_share" then return dofile(ctx.root.."/Scripts/pilot_powder.lua")(p,ctx,util,only) end
    if op=="c8_fit" then
        local m=only("Build_HadronCollider_C","Build_HadronCollider_C_2146913520")
        assert(p.session=="test" and p.target==id(m) and m:HasAuthority() and m:HasPower()
            and dist(pos(m),{x=141600,y=14800,z=17600})<1,"Check C8 machine")
        local candidates,target={}
        m:GetAvailableRecipes(candidates)
        for _,ref in ipairs(candidates) do
            local r=ref:get()
            if valid(r) and id(r)=="Recipe_SpaceElevatorPart_9_C" then assert(not target);target=r end
        end
        assert(target and only("FGRecipeManager"):IsRecipeAvailable(target),"Nuclear Pasta unavailable")
        local current=m:GetCurrentRecipe()
        assert(not valid(current) or current:GetAddress()==target:GetAddress(),"Protect C8 recipe")
        local row={actor=id(m),pending=m:GetPendingPotential(),clock=m:GetCurrentPotential(),
            recipe=id(target),selected=valid(current),active=m:IsProducing()}
        if p.commit==true then
            if p.command=="supplement" or p.command=="baseline" then
                local up=p.command=="supplement"
                local prior=up and .42 or .50
                assert(p.confirm=="C8-"..p.command and row.selected and math.abs(row.pending-prior)<.0001
                    and (math.abs(row.clock-prior)<.0001 or not up and math.abs(row.clock-.42)<.0001),
                    "Check accelerator request")
                if up then
                    local c6=only("Build_ConstructorMk1_C","Build_ConstructorMk1_C_2147230559")
                    assert(row.active and not m:IsProductionPaused() and p.study=="loaded-W1"
                        and num(p.spare,150,5000)>=150 and num(p.after,400,50000)>=400
                        and c6:HasAuthority() and c6:HasPower() and c6:IsProducing()
                        and c6:GetCurrentPotential()==1 and c6:GetPendingPotential()==1
                        and id(c6:GetCurrentRecipe())=="Recipe_CopperDust_C","Check W1 copper and C6 production")
                end
                m:SetPendingPotential(up and .50 or .40)
                row.requested=m:GetPendingPotential()
                return row
            end
            if p.command=="campaign" or p.command=="restore40" then
                -- Change only the upcoming cycle. Permit cancelling a pending
                -- increase even before the current 40 percent cycle finishes.
                local up=p.command=="campaign"
                local previous=up and .40 or .42
                assert(p.confirm=="C8-"..p.command and row.selected
                    and math.abs(row.pending-previous)<.0001
                    and (math.abs(row.clock-previous)<.0001 or (not up and math.abs(row.clock-.40)<.0001)),
                    "Check C8 clock and pending request")
                if up then
                    assert(row.active and not m:IsProductionPaused() and p.study=="two-cycles"
                        and num(p.spare,120,5000)>=120 and num(p.after,400,50000)>=400,
                        "Check concurrent reserve and powder")
                end
                m:SetPendingPotential(up and .42 or .40)
                row.requested=m:GetPendingPotential()
                return row
            end
            if p.command=="match" or p.command=="reduce" then
                local match=p.command=="match"
                local prev,nextClock=match and .30 or .40,match and .40 or .30
                assert(row.selected and not m:IsProductionPaused() and math.abs(row.clock-prev)<.0001
                    and math.abs(row.pending-prev)<.0001,"Wait for C8 cycle")
                assert(p.confirm=="C8-"..p.command and (not match or row.active),"Check C8 trial")
                m:SetPendingPotential(nextClock)
                row.requested=m:GetPendingPotential()
                return row
            end
            assert(p.command=="pilot" and not row.active and not row.selected and row.pending==1,"Initial commissioning only")
            for _,v in ipairs({m:GetInputInventory(),m:GetOutputInventory()}) do
                assert(valid(v) and not v:IsLocked() and v:GetSizeLinear()<=8 and v:IsEmpty(),"Empty C8 first")
            end
            m:SetRecipe(target)
            assert(valid(m:GetCurrentRecipe()) and m:GetCurrentRecipe():GetAddress()==target:GetAddress())
            m:SetPendingPotential(0.30)
            row.requested=m:GetPendingPotential()
        end
        return row
    end
    if op=="e1_fit" or op=="phase4_fit" then
        assert(p.session=="test" and pawn:HasAuthority(),"Check Phase 4 world")
        local spec={
            {"Build_AssemblerMk1_C_2146587643",70150,"Recipe_ElectromagneticControlRod_C",0.125,-68950,14000},
            {"Build_AssemblerMk1_C_2146587642",71750,"Recipe_SpaceElevatorPart_6_C",0.5,-68950,14000},
        }
        if op=="phase4_fit" then
            local selected=assert(({
                T2={"Build_ManufacturerMk1_C_2147123396",70950,"Recipe_SpaceElevatorPart_8_C",0.6,74650,16000},
                C6={"Build_ConstructorMk1_C_2147230559",145100,"Recipe_CopperDust_C",0.8,5400,17600}
            })[p.site],"Check production site")
            assert(p.target==selected[1] and p.recipe==selected[3],"Confirm exact machine and recipe")
            spec={selected}
        end
        local manager=only("FGRecipeManager")
        local out={machines={}}
        local changes={}
        for i,s in ipairs(spec) do
            local m=only(s[1]:match("^(Build_[%w_]+_C)_%d+$"),s[1])
            assert(dist(pos(m),{x=s[2],y=s[5],z=s[6]})<2 and m:HasAuthority() and m:HasPower(),"Check Phase 4 site")
            local candidates={}
            m:GetAvailableRecipes(candidates)
            local target
            for _,ref in ipairs(candidates) do
                local r=ref:get()
                if valid(r) and id(r)==s[3] then assert(not target);target=r end
            end
            assert(target and manager:IsRecipeAvailable(target),"Recipe unavailable at this machine")
            local current=m:GetCurrentRecipe()
            assert(not valid(current) or current:GetAddress()==target:GetAddress(),"Protect live recipe")
            local pending=m:GetPendingPotential()
            assert(math.abs(pending-s[4])<0.0001,"Check Phase 4 clock")
            local row={actor=id(m),pending=pending,target=id(target),selected=valid(current)}
            out.machines[i]=row
            if not row.selected then
                assert(not m:IsProducing(),"Protect production")
                for _,v in ipairs({m:GetInputInventory(),m:GetOutputInventory()}) do
                    assert(valid(v) and not v:IsLocked() and v:GetSizeLinear()<=8,"Check Phase 4 inventory")
                    for j=0,v:GetSizeLinear()-1 do
                        local t=v:GetItemClassAtIndex(j)
                        assert(not valid(t) or v:GetNumItems(t)==0,"Empty Phase 4 machine first")
                    end
                end
                changes[#changes+1]={unit=m,recipe=target,row=row}
            end
        end
        if p.commit==true then
            assert(p.command=="fit" and #changes>0,"Check fitting request")
            for _,v in ipairs(changes) do
                v.unit:SetRecipe(v.recipe)
                local r=v.unit:GetCurrentRecipe()
                assert(valid(r) and r:GetAddress()==v.recipe:GetAddress(),"Check Phase 4 fitting")
                v.row.selected=true
            end
        end
        return out
    end
    if op=="range" then
        local groups={}
        for _,o in ipairs(actors("FGBuildablePipeline")) do
            local i=math.floor(dist(pos(o),pos(pawn))/2000)
            local k=tostring(i*20)
            local v=groups[k] or {live=0,total=0}
            v.total=v.total+1
            if o:GetIsSignificant() then v.live=v.live+1 end
            groups[k]=v
        end
        return groups
    end
    -- Sample geometry while parked without using the vehicle as a character.
    -- Require exactly one local Pioneer in the cab. Only the overlap function
    -- is exposed and the seat stays possessed throughout the read.
    local function surveySensor()
        local sensor=dofile(ctx.root.."/Scripts/pilot_sensor.lua")
        local request={params={yaw=0}}
        if not util.vehicle then return sensor(request,ctx,true) end
        local vel=pawn:GetVelocity()
        assert(vel.X^2+vel.Y^2+vel.Z^2<4,"Park before surveying")
        local rider
        for _,v in ipairs(actors("FGCharacterPlayer")) do
            if dist(pos(v),pos(pawn))<500 then
                assert(not rider,"Multiple riders nearby")
                rider=v
            end
        end
        assert(rider and rider:HasAuthority() and rider:IsA("/Script/FactoryGame.FGCharacterPlayer"),"No local rider")
        return sensor(request,ctx,true,rider)
    end
    if op=="profile" then
        -- Bracket the highest ground contact. Unknown or occluded points stay
        -- unresolved. This never assumes a water plane can support a pier.
        local s=surveySensor()
        assert(type(p.points)=="table" and #p.points<=10)
        local top=num(p.top,200,70000)
        local bottom=num(p.bottom,top-11900,top-120)
        local rows={}
        for _,v in ipairs(p.points) do
            local x,y=num(v.x,-400000,500000),num(v.y,-400000,500000)
            -- Remote survey data is only used with positive ground hits.
            -- A missing collision result never establishes a bearing.
            -- N1 is beyond the HUB survey area. Require a positive landscape
            -- contact at each station even if a map sample exists.
            local n1=p.remoteSurvey=="N1" and p.session=="test" and
                x>=81000 and x<=140000 and y>=50000 and y<=110000
            local c4=p.remoteSurvey=="C4" and p.session=="test" and
                x>=57000 and x<=64800 and y>=-113200 and y<=-107000
            local eastOil=p.remoteSurvey=="O2B" and p.session=="test" and
                ((x>=155000 and x<=184000 and y>=-110000 and y<=-73000) or
                (x>=105000 and x<=155000 and y>=-100000 and y<=-80000))
            local northTube=p.remoteSurvey=="N3Transit" and p.session=="test" and
                x>=54000 and x<=100000 and y>=-90000 and y<=94000
            local copper=p.remoteSurvey=="C5" and p.session=="test" and
                x>=135000 and x<=165000 and y>=-14000 and y<=17500
            local limit=(n1 or c4 or eastOil or northTube or copper) and 220000 or p.remoteSurvey and 100000 or 60000
            assert(dist(pos(pawn),{x=x,y=y,z=top})<limit,"Survey from site")
            local function hits(z)
                return s.overlap(x,y,(z+top)/2,15,(top-z)/2)
            end
            local lo,hi=bottom,top-40
            local any=hits(lo)
            local capped=hits(hi)
            local row={resolved=any and not capped}
            if row.resolved then
                for _=1,12 do
                    local mid=(lo+hi)/2
                    if hits(mid) then lo=mid else hi=mid end
                end
                local hit,kind=hits(lo)
                row.z=lo
                row.kind=kind
                row.resolved=hit and (kind=="LandscapeStreamingProxy" or kind=="FGCliffActor" or kind=="Landscape")
            end
            rows[#rows+1]=row
        end
        return {columns=rows}
    end
    if op=="clearance" then
        -- World-space vertical capsules. No collision data is not proof of
        -- clearance outside the game's streaming radius. Include control points.
        local s=surveySensor()
        local rows={}
        assert(type(p.points)=="table" and #p.points<=48,"Expected at most 48 columns")
        local r=num(p.radius,5,350)
        local h=num(p.halfHeight,r,6000)
        for _,v in ipairs(p.points) do
            assert(dist(pos(pawn),v)<220000)
            local hit,kind,actor=s.overlap(v.x,v.y,v.z,r,h)
            rows[#rows+1]={hit=hit,kind=kind,actor=actor}
        end
        return {columns=rows}
    end
    if op=="footprint" then
        local s=dofile(ctx.root.."/Scripts/pilot_sensor.lua")({params={yaw=0}},ctx,true)
        local results={}
        assert(type(p.points)=="table" and #p.points<=80)
        for _,v in ipairs(p.points) do
            assert(dist(pos(pawn),v)<230000)
            local ok,lift=s.footing(v,0,true)
            local r={safe=ok,adjust=lift}
            if p.profile then
                r.support=s.probe(v,0,0,0,true)
                r.blocked=s.probe(v,0,0,0,false)
            end
            results[#results+1]=r
        end
        return {checks=results}
    end
    if op=="production" then
        local rows={}
        only("FGRecipeManager"):GetAllAvailableRecipes(rows)
        local names={}
        for _,v in ipairs(rows)do
            local r=v:get()
            if valid(r) and id(r):find(p.query,1,true) then names[id(r)]=r:GetFullName() end
        end
        return names
    end
    if op=="shuttle" then
        local t=only("FGTrain",p.train)
        local graph,other
        for _,s in ipairs(actors("FGTrainStationIdentifier")) do
            local v=s:GetStation()
            if valid(v) and id(v)=="Build_TrainStation_C_2147179698" then graph=s:GetTrackGraphID() end
            if valid(v) and id(v)=="Build_TrainStation_C_2147179690" then other=s:GetTrackGraphID() end
        end
        assert(graph and graph>=0 and graph==other and graph==t:GetTrackGraphID(),"Not on L2")
        assert(t:GetFirstVehicle():GetAddress()~=t:GetLastVehicle():GetAddress() and
            id(t:GetFirstVehicle())==p.first and id(t:GetLastVehicle())==p.last,"Consist changed")
        assert(not t:IsPlayerDriven() and not t:IsDerailed() and not t:HasPendingCollision(),"Train unavailable")
        local stops={}
        if t:HasTimeTable() then
            local tab=t:GetTimeTable()
            assert(valid(tab) and tab:GetNumStops()<=2,"Unexpected route")
            for i=0,tab:GetNumStops()-1 do
                assert(tab:IsValidStop(i),"Invalid stop")
                local entry=tab:GetStop(i)
                stops[i+1]=id(entry.Station:GetStation())
            end
        end
        if p.commit then
            if p.command=="label" then
                assert(not t:IsSelfDrivingEnabled() and t:GetTrainName():ToString()=="Train","Only name a new train")
                t:SetTrainName(FText("L2  /  Hamburg - Aluminum"))
            elseif p.command=="start" or p.command=="park" then
                assert(stops[1]=="Build_TrainStation_C_2147179698" and stops[2]=="Build_TrainStation_C_2147179690","Wrong timetable")
                assert(t:IsSelfDrivingEnabled()==(p.command=="park"),"Check current drive mode")
                t:SetSelfDrivingEnabled(p.command=="start")
            else error("Unknown shuttle action") end
        end
        return {name=t:GetTrainName():ToString(),auto=t:IsSelfDrivingEnabled(),stops=stops,error=t:GetSelfDrivingError()}
    end
    if op=="rail" then
        local data={stations={},trains={}}
        for _,station in ipairs(actors("FGTrainStationIdentifier")) do
            local owner=station:GetStation()
            if valid(owner) then
                local label=id(owner)
                if p.label and label==p.target then
                    local names={Build_TrainStation_C_2147179698="HM-1 Freight",Build_TrainStation_C_2147179690="P1 Aluminum Works"}
                    assert(names[label] and names[label]==p.label and p.commit==true,"Unexpected station")
                    station:SetStationName(FText(p.label))
                end
                data.stations[label]={graph=station:GetTrackGraphID(),name=station:GetStationName():ToString()}
            end
        end
        for _,train in ipairs(actors("FGTrain")) do
            local first,last=train:GetFirstVehicle(),train:GetLastVehicle()
            data.trains[id(train)]={graph=train:GetTrackGraphID(),auto=train:IsSelfDrivingEnabled(),schedule=train:HasTimeTable(),
                name=train:GetTrainName():ToString(),error=train:GetSelfDrivingError(),docked=train:IsDocked(),
                first=valid(first) and id(first),last=valid(last) and id(last)}
        end
        return data
    end
    if op=="inspect_landing" or op=="oil_bypass" or op=="g4_isolate" then
        local g=pawn:GetBuildGun()
        local state=g:GetCurrentState()
        if not pawn:IsBuildGunEquipped() or not valid(state) or not state:IsA("/Script/FactoryGame.FGBuildGunStateDismantle") then
            if p.arm then
                if not pawn:IsBuildGunEquipped() then pawn:HotKeyBlueprint("HUB-Feed-01") end
                g:GotoDismantleState()
            end
            return {ready=false}
        end
        local v=state:GetSelectedActor()
        local info={ready=true,multi=state:IsMultiDismantleActive(),pending=state:GetNumPendingDismantleActors(false)}
        info.single=valid(state.mDefaultDismantleMode) and state:IsCurrentBuildGunMode(state.mDefaultDismantleMode)
        if valid(v) then
            info.actor=id(v);info.class=id(v:GetClass());info.location=pos(v);info.yaw=v:K2_GetActorRotation().Yaw
        end
        if op=="g4_isolate" then
            -- Only the temporary B1 charging lead. Keep both networks apart.
            assert(p.session=="test" and pawn:HasAuthority() and not p.arm)
            assert(info.single and not info.multi and info.pending==0 and info.class=="Build_PowerLine_C")
            assert(p.actor==info.actor and info.actor=="Build_PowerLine_C_2146561337","Check selected cable")
            assert(dist(info.location,{x=53200,y=-16821.48,z=14750})<1 and math.abs(info.yaw)<.02)
            assert(not bag:IsLocked() and not valid(bag:GetItemClassAtIndex(bag:GetSizeLinear()-1)))
            if p.commit==true then
                assert(not ctx.state.g4Released and p.confirm=="B1-isolate" and
                    not only("Build_OilPump_C","Build_OilPump_C_2147372114"):HasPower())
                ctx.state.g4Released=true
                state:Server_DismantleActors({v},{})
                info.dispatched=true
            end
            return info
        end
        if op=="oil_bypass" then
            -- The original span crossed the body of the node 458 extractor.
            -- Require the controller to have selected this single wire and
            -- both paid legs still present at their recorded ends and yaws.
            assert(p.session=="test" and pawn:HasAuthority() and not p.arm)
            assert(info.single and not info.multi and info.pending==0 and info.class=="Build_PowerLine_C")
            assert(info.actor=="Build_PowerLine_C_2147030303" and info.actor==p.actor,"Wrong cable")
            local function span(n,x,y,z,yaw)
                local edge=only("Build_PowerLine_C","Build_PowerLine_C_"..n)
                assert(dist(pos(edge),{x=x,y=y,z=z})<1 and math.abs(edge:K2_GetActorRotation().Yaw-yaw)<0.02,
                    "Oil field span changed")
                return edge
            end
            local original=span("2147030303",50859.65,-5820.37,14077.83,-41.8354)
            span("2147457586",47699.97,-6700.45,13879.96,99.4623)
            span("2147455480",50859.65,-5820.37,14077.83,-149.0362)
            assert(not bag:IsLocked() and not valid(bag:GetItemClassAtIndex(bag:GetSizeLinear()-1)),"Backpack busy")
            if p.commit==true then
                assert(p.bypass=="2147457586/2147455480" and not ctx.state.oilBypassSent)
                ctx.state.oilBypassSent=true
                state:Server_DismantleActors({original},{})
                info.dispatched=true
            end
            return info
        end
        if p.commit then
            assert(info.single and not info.multi and info.pending==0 and p.actor==info.actor,"Select one landing")
            local q={x=math.floor(info.location.x+.5),y=math.floor(info.location.y+.5),z=math.floor(info.location.z+.5)}
            local exit=p.exit==true and info.class=="Build_Railing_01_C" and q.x==100400 and q.y==-76600 and q.z==13600
            local trim=p.trim==true and info.class=="Build_PillarBase_C" and (q.x==100800 or q.x==100000) and q.y==-76800
                and (q.z==13600 or q.z==14800 or q.z==16000) and math.abs(info.yaw+90)<.05
            if not exit and not trim then
                assert(info.class=="Build_CatwalkT_C","Not a landing")
                local tier=(q.z-13600)/400
                assert(tier>=0 and tier<=9 and tier==math.floor(tier) and (q.y==-76200 or q.y==-76600),"Outside tower")
                local west=tier%2==0
                assert(q.x==(west and 100200 or 101000) and math.abs(info.yaw-(west and 90 or -90))<.05,"Not an original landing")
            end
            assert(dist(q,p)<1,"Selection moved")
            local here=pos(pawn)
            assert(pawn.CharacterMovement:IsMovingOnGround() and (exit or (trim and here.z<q.z-200)
                or math.abs(here.x-q.x)>280 or math.abs(here.y-q.y)>280)
                and dist(here,q)<750,"Use adjacent secure footing")
            assert(not bag:IsLocked(),"Backpack busy")
            state:PrimaryFire()
            local when=ctx.helpers.GetGameplayStatics():GetRealTimeSeconds(ctx.world)
            local handle
            handle=LoopInGameThreadAfterFrames(1,function()
                if not valid(state) then CancelDelayedAction(handle);return end
                local selected=state:GetSelectedActor()
                if not valid(selected) or id(selected)~=info.actor or ctx.helpers.GetGameplayStatics():GetRealTimeSeconds(ctx.world)-when>1.0 then
                    state:PrimaryFireRelease()
                    CancelDelayedAction(handle)
                end
            end)
        end
        return info
    end
    -- A reciprocal link is insufficient to register both pipe integrants.
    -- Keep the 12 Dec repair disabled even when a stale job is replayed.
    if op=="field_stub" or op=="o2_joint" or op=="o2_spool" then
        error("Disabled after pipe network save failure. Use native pipeline construction only.")
    end
    if op=="pipes" then
        local q=only(assert(p.target:match("^(Build_[%w_]+_C)_%d+$")),p.target)
        local data,visits={},{}
        local function trace(v,depth)
            if visits[id(v)] or depth<0 then return end
            visits[id(v)]=true
            local row={name=id(v),loc=pos(v),ports={}}
            if v:IsA("/Script/FactoryGame.FGBuildablePipeBase") then row.significant=v:GetIsSignificant();row.collision=v:GetActorEnableCollision() end
            if p.inspect and depth==0 and p.depth==0 then
                row.shapes={}
                for _,e in ipairs(v:K2_GetComponentsByClass(StaticFindObject("/Script/Engine.PrimitiveComponent")))do
                    local c=e:get()
                    if valid(c) and #row.shapes<32 then
                        row.shapes[#row.shapes+1]={key=id(c),kind=id(c:GetClass()),
                            query=c:K2_IsQueryCollisionEnabled(),channel=c:GetCollisionObjectType(),
                            pawn=c:GetCollisionResponseToChannel(pawn.CapsuleComponent:GetCollisionObjectType())}
                    end
                end
                if v:IsA("/Script/FactoryGame.FGBuildablePipeBase") and valid(v.mCollisionComponent) then
                    row.collisionName=id(v.mCollisionComponent)
                end
            end
            data[#data+1]=row
            for _,e in ipairs(v:K2_GetComponentsByClass(StaticFindObject("/Script/FactoryGame.FGPipeConnectionComponentBase")))do
                local c=e:get()
                local a=c:K2_GetComponentLocation()
                local b=c:GetConnection()
                local peer=valid(b) and b:GetOwner()
                row.ports[id(c)]={net=c.mPipeNetworkID,fluid=valid(c.mFluidDescriptor) and id(c.mFluidDescriptor) or nil,x=a.X,y=a.Y,z=a.Z,yaw=c:K2_GetComponentRotation().Yaw,pitch=c:K2_GetComponentRotation().Pitch,linked=c:IsConnected(),peer=valid(peer) and id(peer) or nil}
                if p.inspect and p.depth==0 then row.ports[id(c)].snapDisabled=c.mDisallowSnappingTo end
                if valid(peer) and #data<80 and (depth<p.depth and id(v):match("^Build_Pipe") or depth==p.depth and p.port==id(c)) then trace(peer,depth-1) end
            end
        end
        num(p.depth,0,32)
        trace(q,p.depth)
        return {rows=data}
    end
    if op=="electric" then
        local v=only(assert(p.target:match("^(Build_[%w_]+_C)_%d+$")),p.target)
        local parts={}
        for _,e in ipairs(v:K2_GetComponentsByClass(StaticFindObject("/Script/FactoryGame.FGPowerConnectionComponent")))do
            local c=e:get()
            local a=c:K2_GetComponentLocation()
            parts[id(c)]={x=a.X,y=a.Y,z=a.Z,free=c:GetNumFreeConnections(),links=c:GetNumConnections(),hidden=c:GetNumHiddenConnections()}
        end
        return parts
    end
    if op=="platform" then
        local v=only("FGBuildableTrainPlatformCargo",p.target)
        assert(p.target=="Build_TrainDockingStation_C_2147179693" or p.target=="Build_TrainDockingStation_C_2147179685","Expected L2 receiving platform")
        if p.commit then
            assert(not v:IsLoadUnloading() and v:GetInventory():IsEmpty(),"Platform busy")
            v:SetIsInLoadMode(false)
        end
        return {loading=v:GetIsInLoadMode()}
    end
    local function inventory(inv)
        assert(valid(inv),"No inventory")
        local sz=inv:GetSizeLinear()
        local totals,free={},0
        for i=0,sz-1 do
            local t=inv:GetItemClassAtIndex(i)
            if valid(t) then
                local name=id(t)
                if not totals[name] then totals[name]=inv:GetNumItems(t) end
            else free=free+1 end
        end
        return {items=totals,free=free,slots=sz,locked=inv:IsLocked()}
    end
    if op=="bag" then return inventory(bag) end
    if op=="consolidate" then
        -- Only unconfigured construction materials. Never sort equipment or move
        -- across inventories. Use the game's ordinary drag onto an existing stack.
        local cap=({Desc_Cement_C=500,Desc_IronPlateReinforced_C=100})[p.item]
        assert(cap and p.session=="test" and pawn:HasAuthority(),"Expected a Hamburg building stack")
        local before=inventory(bag)
        assert(not before.locked and bag:GetCanBeRearranged(),"Busy bag")
        local slots,partial=bag.mInventoryStacks,{}
        assert(#slots==before.slots)
        for i=0,before.slots-1 do
            local t=bag:GetItemClassAtIndex(i)
            if valid(t) and id(t)==p.item and bag:IsItemAllowed(t,i) then
                local n=slots[i+1].NumItems
                assert(n>0 and n<=cap)
                if n<cap then partial[#partial+1]={idx=i,n=n} end
            end
        end
        table.sort(partial,function(a,b)return a.n<b.n or (a.n==b.n and a.idx<b.idx)end)
        local a,b=partial[1],partial[2]
        if not b or a.n+b.n>cap then return {done=true,free=before.free} end
        for _,v in ipairs(partial)do if a.idx~=v.idx and a.n+v.n<=cap then b=v end end
        local result={src=a.idx,dst=b.idx,quantity=a.n,prior=b.n,free=before.free}
        if p.commit then
            assert(a.idx==p.src and b.idx==p.dst and a.n==p.quantity and b.n==p.prior,"Recheck partial stacks")
            local ok=StaticFindObject("/Script/FactoryGame.Default__FGInventoryLibrary"):MoveInventoryItem(bag,a.idx,bag,b.idx)
            local after=inventory(bag)
            assert(ok and after.free==before.free+1 and before.items[p.item]==after.items[p.item]
                and not valid(bag:GetItemClassAtIndex(a.idx)) and bag.mInventoryStacks[b.idx+1].NumItems==a.n+b.n,
                "Inspect the stack before continuing")
            result.free=after.free
        end
        return result
    end
    if op=="g4_shard" then
        -- Move an existing shard, only at normal speed on both machines.
        assert(p.session=="test" and pawn:HasAuthority())
        local function unit(cls,n,x,y,z)
            local m=only(cls,cls.."_"..n)
            assert(m:HasAuthority() and dist(pos(m),{x=x,y=y,z=z})<3 and not m:IsProductionPaused(),"Verify G4 pair")
            local inv=m:GetPotentialInventory()
            assert(valid(inv) and not inv:IsLocked() and inv:GetSizeLinear()==3,"Check shard inventory")
            return m,inv
        end
        local mine,a=unit("Build_MinerMk2_C","2146683513",67878,-95777,9496)
        local gen,b=unit("Build_GeneratorFuel_C","2146591345",51739.81,-17300,13600)
        local src,dst=a,b
        if p.command=="return" then src,dst=b,a else assert(p.command=="lend" or p.command=="normal") end
        local t=src:GetItemClassAtIndex(0)
        local r={mine=mine:GetCurrentPotential(),pending=mine:GetPendingPotential(),gen=gen:GetCurrentPotential(),
            target=gen:GetPendingPotential(),source=valid(t) and id(t) or "",empty=dst:IsEmpty()}
        if p.commit then
            assert(p.confirm=="G4-"..p.command and mine:HasPower() and gen:IsProducing(),"Check operating pair")
            assert(r.source=="Desc_CrystalShard_C" and src:GetNumItems(t)==1 and not valid(src:GetItemClassAtIndex(1))
                and not valid(src:GetItemClassAtIndex(2)) and r.empty and dst:IsItemAllowed(t,0),"Check shard slots")
            assert(r.gen==1 and r.target==1,"G4 must be at base speed")
            if p.command=="normal" then
                assert(r.mine==1.5 and r.pending==1.5,"Check limestone clock")
                mine:SetPendingPotential(1)
                r.requested=mine:GetPendingPotential()
                assert(r.requested==1)
            else
                assert(r.mine==1 and r.pending==1,"Wait for limestone cycle")
                local ok=StaticFindObject("/Script/FactoryGame.Default__FGInventoryLibrary"):MoveInventoryItem(src,0,dst,0)
                assert(ok and src:IsEmpty() and dst:GetNumItems(t)==1,"Check shard move")
                r.moved=1
            end
        end
        return r
    end
    if op=="g4_stage" then
        -- Fixed startup profiles. Only these five refineries, pump and generator.
        -- Pending potential changes take effect on a production cycle.
        assert(p.session=="test" and pawn:HasAuthority())
        local profiles={prime={.5,.5,1/3,.5},fill={.75,.5,1/3,.5},soak={1,.5,1/3,.5},balance={.75,.75,.5,.5},run={.75,.75,.5,1},
            headroom={1,.75,.5,1},accumulate={1,1,2/3,1},full={1,1,2/3,4/3},
            reduce={1,1,2/3,1},base={.75,.75,.5,1}}
        local preset=profiles[p.profile]
        local previous=profiles[({fill="prime",soak="fill",balance="soak",run="balance",
            headroom="run",accumulate="headroom",full="accumulate",reduce="full",base="reduce"})[p.profile]]
        local rows,units={},{}
        local function stage(cls,suffix,x,y,z,recipe,k)
            local m=only(cls,cls.."_"..suffix)
            assert(m:HasAuthority() and dist(pos(m),{x=x,y=y,z=z})<2,"Check unit position")
            if recipe then assert(id(m:GetCurrentRecipe())==recipe,"Recipe changed") end
            local pending=m:GetPendingPotential()
            local r={name=id(m),powered=m:HasPower(),paused=m:IsProductionPaused(),current=m:GetCurrentPotential(),
                pending=pending,requested=preset and preset[k]}
            if p.commit then
                assert(preset and not r.paused and math.abs(p.before[suffix]-pending)<.0001,"Recheck G4 profile")
                if p.profile=="headroom" or p.profile=="accumulate" or p.profile=="full" then
                    assert(math.abs(r.current-pending)<.0001,"Wait for previous production cycle")
                    if k==4 then assert(m:GetCurrentMaxPotential()>=1.5 and m:IsProducing(),"Install G4 shard first") end
                end
                assert(r.requested>=m:GetCurrentMinPotential() and r.requested<=m:GetCurrentMaxPotential())
                if p.profile=="prime" then
                    assert(not r.powered and math.abs(pending-({.25,1,.6667,1})[k])<.0001,"Expected offline design clocks")
                else
                    -- Generators are producers, so HasPower only applies to consumers.
                    assert(previous and math.abs(pending-previous[k])<.0001,"Check G4 stage order")
                    if k==4 then
                        assert(r.requested==pending or m:IsProducing(),"G4 must be generating before ramp")
                    else
                        assert(r.powered,"Check O2 supply")
                    end
                end
            end
            rows[#rows+1],units[#units+1]=r,m
        end
        stage("Build_OilPump_C","2147372114",49403.65,-4743.89,13191.5,nil,1)
        for _,v in ipairs({{"2147191968",-28450},{"2147191967",-27150},{"2147191943",-25000},{"2147191942",-23700}})do
            stage("Build_OilRefinery_C",v[1],52800,v[2],13600,"Recipe_Plastic_C",2)
        end
        stage("Build_OilRefinery_C","2147191941",52800,-22300,13600,"Recipe_ResidualFuel_C",3)
        stage("Build_GeneratorFuel_C","2146591345",51739.81,-17300,13600,nil,4)
        if p.commit then
            assert(p.confirm=="B1-"..p.profile)
            for i,m in ipairs(units)do
                if math.abs(rows[i].pending-rows[i].requested)>.0001 then m:SetPendingPotential(rows[i].requested) end
                rows[i].after=m:GetPendingPotential()
                assert(math.abs(rows[i].after-rows[i].requested)<.0001,"Check pending clock")
            end
        end
        return {units=rows}
    end
    if op=="o2_clock" then
        local m=only("Build_OilPump_C","Build_OilPump_C_2147372114")
        assert(p.session=="test" and m:HasAuthority() and dist(pos(m),{x=49403.65,y=-4743.89,z=13191.5})<2,"O2 intake moved")
        local r={pending=m:GetPendingPotential(),current=m:GetCurrentPotential(),powered=m:HasPower()}
        if p.commit then
            assert(p.confirm=="O2-prime" and not r.powered and r.pending==1 and r.current==1,"O2 isolated commissioning only")
            m:SetPendingPotential(0.25)
            r.requested=m:GetPendingPotential()
        end
        return r
    end
    if op=="magnet_supply" then
        -- Stator surplus at the motor line, plus two finished-goods stacks.
        -- The dock, lifts, inlet and material are fixed for each route.
        local specs={
            Desc_Stator_C={7122116,61677,-102929,10996,"Recipe_Motor_C",7527,75950,7525,7640,7643,"Input0",6},
            Desc_SpaceElevatorPart_2_C={6263553,65064,-75450,10356,"Recipe_SpaceElevatorPart_2_C",7387,77850,7384,7637,7642,"Input0",15},
            Desc_CircuitBoardHighSpeed_C={7227265,50160,-86439,11489,"Recipe_AILimiter_C",7529,74550,7526,7641,7643,"Input1",12}
        }
        local s=assert(specs[p.item],"Unknown generator inlet")
        assert(p.session=="test" and pawn:HasAuthority())
        local stator=p.item=="Desc_Stator_C"
        local function get(kind,suffix)
            local k="Build_"..kind.."_C"
            return only(k,k.."_214658"..suffix)
        end
        local src=only("Build_AssemblerMk1_C","Build_AssemblerMk1_C_214"..s[1])
        local dest=get("StorageContainerMk2",s[6])
        local m=get("AssemblerMk1",s[10])
        assert(src:HasPower() and m:HasPower() and id(src:GetCurrentRecipe())==s[5]
            and id(m:GetCurrentRecipe())==(s[10]==7643 and "Recipe_ElectromagneticControlRod_C" or "Recipe_SpaceElevatorPart_6_C")
            and dist(pos(src),{x=s[2],y=s[3],z=s[4]})<2 and dist(pos(dest),{x=s[7],y=-69150,z=14000})<1
            and dist(pos(m),{x=s[10]==7643 and 70150 or 71750,y=-68950,z=14000})<1,"Check generator route")
        local chain=get("ConveyorLiftMk1",s[8]).mConveyorChainActor
        local tail=get("ConveyorLiftMk1",s[9]).mConveyorChainActor
        assert(live(chain) and live(tail) and chain:GetAddress()==tail:GetAddress(),"Generator belt changed")
        for _,v in ipairs({{chain.mConnection0,dest,"Output1"},{chain.mConnection1,m,s[11]}}) do
            local c=v[1]
            assert(valid(c) and c:IsConnected() and id(c:GetConnection())==v[3] and
                c:GetConnection():GetOwner():GetAddress()==v[2]:GetAddress(),"Generator connection changed")
        end
        if chain.mLeadItemIndex>=0 or chain.mTailItemIndex>=0 then return {wait="in transit"} end
        local a=stator and src:GetInputInventory() or src:GetOutputInventory()
        local b,d=dest:GetStorageInventory(),m:GetInputInventory()
        assert(valid(a) and valid(b) and valid(d) and not a:IsLocked() and not b:IsLocked()
            and a:GetSizeLinear()<=4 and b:GetSizeLinear()>=2,"Generator inventory changed")
        if not b:IsEmpty() then return {wait="loaded"} end
        local slot,t
        for i=0,a:GetSizeLinear()-1 do
            local item=a:GetItemClassAtIndex(i)
            if valid(item) and id(item)==p.item then slot=i;t=item end
        end
        if not t then return {wait="empty"} end
        local n,before=a:GetNumItems(t),d:GetNumItems(t)
        if before>s[12] then return {wait="stocked"} end
        local qty=stator and math.min(12,math.floor((n-4)/3)*3) or (s[6]==7387 and 50 or 100)
        if p.statorCap~=nil then
            local cap=p.statorCap
            assert(stator and (cap==3 or cap==6 or cap==9 or cap==12),"Check final stator batch")
            qty=math.min(qty,cap)
        end
        if qty<3 or (not stator and n~=qty) then return {wait="reserve"} end
        assert(n<=100 and #a.mInventoryStacks==a:GetSizeLinear() and a.mInventoryStacks[slot+1].NumItems==n
            and b:IsItemAllowed(t,0) and (not stator or (a:IsItemAllowed(t,slot) and b:IsItemAllowed(t,1)
            and b:GetCanBeRearranged())),"Generator stack changed")
        local r={source=id(src),destination=id(dest),item=p.item,available=n,quantity=qty,before=before,slot=slot}
        if p.commit then
            if n~=p.expected or p.slot~=slot or qty~=p.quantity or before~=p.before then return {wait="changed"} end
            local lib=StaticFindObject("/Script/FactoryGame.Default__FGInventoryLibrary")
            assert(lib:MoveInventoryItem(a,slot,b,0),"Generator dispatch declined")
            if stator then
                local ok=pcall(function()
                    assert(b:GetNumItems(t)==n and a:GetNumItems(t)==0 and b:CanSplitStackAtIdx(0))
                    b:SplitStackAtIdx(0,qty)
                end)
                assert(lib:MoveInventoryItem(b,0,a,slot),"Inspect motor reserve")
                assert(ok,"Stator split declined")
            end
            r.moved=b:GetNumItems(t)
            assert(r.moved==qty and a:GetNumItems(t)==n-qty,"Review generator receipt")
        end
        return r
    end
    if op=="generator_balance" then
        -- The 120/min coke refinery supplies six burners. Two full upstream
        -- burners use 50. The second splitter divides 70 in thirds. One
        -- branch divides again. The separate lake pump serves three units.
        local spec=assert(({
            cokeA={"2147180107",59577,-77655,10355,0.8,14/15},
            cokeB={"2147448523",55526,-76201,10600,0.8,14/15},
            cokeC={"2146889091",62459,-78850,9451,0.4,7/15},
            cokeD={"2147401457",61291,-78272,9586,0.4,7/15},
            lake={"2147268675",63571,-91347,9733,0.45,2/3},
        })[p.unit],"Unknown generator")
        local key="Build_GeneratorCoal_C_"..spec[1]
        local m=only("Build_GeneratorCoal_C",key)
        assert(p.session=="test" and pawn:HasAuthority() and m:HasAuthority() and
            dist(pos(m),{x=spec[2],y=spec[3],z=spec[4]})<2,"Check generator site")
        local r={actor=key,clock=m:GetCurrentPotential(),pending=m:GetPendingPotential()}
        if p.commit==true then
            local mode=assert(({
                prime={1,spec[5]},balance={spec[5],spec[6]},
                restore={spec[6],1},cancel={spec[5],1}
            })[p.mode],"Unknown generator transition")
            assert(p.target==key and p.confirm=="generator-"..p.unit.."-"..p.mode
                and not m:IsProductionPaused() and math.abs(r.pending-mode[1])<0.0001
                and math.abs(r.clock-mode[1])<0.0001,"Check generator state")
            if p.mode=="prime" or p.mode=="balance" then
                local lake=p.unit=="lake"
                local source=lake and only("Build_WaterPump_C","Build_WaterPump_C_2147051183")
                    or only("Build_OilRefinery_C","Build_OilRefinery_C_2146941905")
                assert(p.spare>=400 and p.battery>=99 and source:HasPower()
                    and not source:IsProductionPaused() and source:GetCurrentPotential()==1
                    and source:GetPendingPotential()==1 and
                    (lake or id(source:GetCurrentRecipe())=="Recipe_PetroleumCoke_C"),
                    "Check generator supply")
            end
            m:SetPendingPotential(mode[2])
            r.requested=m:GetPendingPotential()
            assert(math.abs(r.requested-mode[2])<0.0001,"Generator clock rejected")
        end
        return r
    end
    if op=="nitrogen_shift" then
        local s=assert(({
            frames={"2146934711",91250,96850,12000,"Recipe_FusedModularFrame_C",.6667,.10},
            cooling={"2145915192",87800,88250,13600,"Recipe_CoolingSystem_C",.50,.55}
        })[p.unit],"Unknown shift")
        local key="Build_Blender_C_"..s[1]
        local m=only("Build_Blender_C",key)
        assert(p.session=="test" and pawn:HasAuthority() and m:HasAuthority() and
            dist(pos(m),{x=s[2],y=s[3],z=s[4]})<2 and id(m:GetCurrentRecipe())==s[5],"Check shift blender")
        local r={actor=key,clock=m:GetCurrentPotential(),pending=m:GetPendingPotential()}
        if p.commit==true then
            local a,b=s[6],s[7]
            if p.mode=="normal" then a,b=b,a end
            local tier9=p.mode=="matter" or p.mode=="restore10"
            if tier9 then
                assert(p.unit=="frames","Only N2 changes for Matter Conversion")
                local phase=only("FGGamePhaseManager")
                assert(id(phase:GetCurrentGamePhase())=="GP_Project_Assembly_Phase_4"
                    and id(phase:GetTargetGamePhase())=="GP_Project_Assembly_Phase_5","Check launch")
                a,b=.10,.52
                if p.mode=="restore10" then
                    assert(math.abs(r.clock-b)<.0001 or math.abs(r.clock-a)<.0001,"Check N2 clock")
                    a,b=b,a
                else
                    assert(m:IsProducing() and math.abs(r.clock-a)<.0001,"Check N2 production")
                end
            end
            assert((tier9 or p.mode=="shift" or p.mode=="normal") and p.confirm=="N-"..p.unit.."-"..p.mode
                and r.actor==p.target and m:HasPower() and not m:IsProductionPaused()
                and (p.mode=="restore10" or math.abs(r.clock-a)<.0001)
                and math.abs(r.pending-a)<.0001 and m:GetCurrentMaxPotential()>=b,
                "Recheck nitrogen shift")
            m:SetPendingPotential(b)
            r.requested=m:GetPendingPotential()
            assert(math.abs(r.requested-b)<.0001,"Blender rate rejected")
        end
        return r
    end
    if op=="n3_rate" then
        assert(p.session=="test" and pawn:HasAuthority(),"Check N3 session")
        local s=assert(({
            sinks={"Build_AssemblerMk1_C","2145915289",84150,88200,"Recipe_HeatSink_C",.64,.768,.80},
            cooling={"Build_Blender_C","2145915192",87800,88250,"Recipe_CoolingSystem_C",.4,.48,.50}
        })[p.unit],"Check N3 unit")
        local m=only(s[1],s[1].."_"..s[2])
        assert(dist(pos(m),{x=s[3],y=s[4],z=13600})<2 and m:HasPower() and not m:IsProductionPaused()
            and id(m:GetCurrentRecipe())==s[5],"Check N3 equipment")
        local r={actor=id(m),clock=m:GetCurrentPotential(),pending=m:GetPendingPotential()}
        if p.commit==true then
            local a,b=s[6],s[7]
            if p.mode=="balance" or p.mode=="unbalance" then
                assert(p.confirm=="N3-"..p.unit.."-"..p.mode and m:HasAuthority(),"Check N3 rate request")
                a,b=s[7],s[8]
                if p.mode=="unbalance" then a,b=b,a end
            else
                assert(p.mode=="raise" or p.mode=="restore")
                if p.mode=="restore" then a,b=b,a end
            end
            assert(math.abs(r.clock-a)<.0001 and math.abs(r.pending-a)<.0001 and m:GetCurrentMaxPotential()>=b,
                "Verify current N3 rate")
            m:SetPendingPotential(b)
            r.requested=m:GetPendingPotential()
            assert(math.abs(r.requested-b)<.0001,"N3 setting rejected")
        end
        return r
    end
    if op=="n3_water_clock" then
        local m=only("Build_FrackingSmasher_C","Build_FrackingSmasher_C_2146006832")
        assert(p.session=="test" and m:HasAuthority() and dist(pos(m),{x=99210,y=83713,z=10389})<2,"Water core moved")
        local r={pending=m:GetPendingPotential(),current=m:GetCurrentPotential(),powered=m:HasPower()}
        if p.commit then
            assert(p.confirm=="N3-quarter" and not r.powered and r.pending==1 and r.current==1,
                "N3 unpowered commissioning only")
            m:SetPendingPotential(0.25)
            r.requested=m:GetPendingPotential()
            assert(math.abs(r.requested-0.25)<0.001,"Check water pressure setting")
        end
        return r
    end
    if op=="n1_clock" then
        local m=only("Build_FrackingSmasher_C","Build_FrackingSmasher_C_2147347129")
        assert(p.session=="test" and m:HasAuthority() and dist(pos(m),{x=84979,y=104525,z=10326})<2,"N1 core moved")
        local r={pending=m:GetPendingPotential(),current=m:GetCurrentPotential(),powered=m:HasPower()}
        if p.commit then
            local nextClock
            if p.confirm=="N1-half" then
                assert(not r.powered and r.pending==1,"N1 isolated commissioning only")
                nextClock=0.5
            else
                -- A single bounded, reversible trim for the two live outlets.
                local up=p.confirm=="N1-two-lines"
                assert(up or p.confirm=="N1-return-half","Unknown pressure setting")
                local before=up and 0.5 or 0.625
                assert(r.powered and r.pending==before and r.current==before,"Check N1 before changing supply")
                nextClock=up and 0.625 or 0.5
            end
            m:SetPendingPotential(nextClock)
            r.requested=m:GetPendingPotential()
            assert(r.requested==nextClock,"N1 setting rejected")
        end
        return r
    end
    if op=="limestone" or op=="south_utility" then
        local sites={
            limestone={"Build_MinerMk2_C","2146683513",67878,-95777,9496,1.5},
            coal={"Build_MinerMk2_C","2147099483",33025,69,23176,0.35},
            water={"Build_WaterPump_C","2147091827",15427,4066,23348,0.85},
            crude={"Build_OilPump_C","2147361227",49639,656,13150,1.15},
            fuel={"Build_OilRefinery_C","2147149150",57600,-62400,11600,1.5},
            east8={"Build_GeneratorCoal_C","2147320506",60632,-92144,9965,0.62},
            west8={"Build_GeneratorCoal_C","2147446764",47249,-104416,10727,0.28},
            g2={"Build_GeneratorFuel_C","2147149145",61200,-59900,11600,0.5},
            g3={"Build_GeneratorFuel_C","2146747139",61400,-62500,11600,0.5}
        }
        local function machine(s)
            local m=only(s[1],s[1].."_"..s[2])
            assert(dist(pos(m),{x=s[3],y=s[4],z=s[5]})<3 and m:HasAuthority(),"Verify utility")
            return m
        end
        assert(op=="limestone" or (p.session=="test" and p.site~="limestone"),"Wrong site")
        local s=assert(sites[op=="limestone" and "limestone" or p.site],"Unknown utility")
        local m=machine(s)
        local inv=m:GetPotentialInventory()
        assert(valid(inv) and not inv:IsLocked() and not bag:IsLocked(),"Busy inventory")
        local r={shards=inventory(inv),pending=m:GetPendingPotential(),max=m:GetCurrentMaxPotential(),current=m:GetCurrentPotential()}
        if p.commit then
            local k="Desc_CrystalShard_C"
            if s[1]=="Build_GeneratorCoal_C" then
                -- End units on different water networks. Do not reduce the
                -- other consumers, including the generator on circuit 3.
                local transition=({balance={1,s[6]},restore={s[6],1},fill={s[6],0.1},resume={0.1,s[6]}})[p.command]
                assert(transition,"Invalid water balancing request")
                local expected=transition[1]
                assert(math.abs(r.current-expected)<0.001 and math.abs(r.pending-expected)<0.001,"Clock changed")
                m:SetPendingPotential(transition[2])
                r.requested=m:GetPendingPotential()
            elseif s[1]=="Build_GeneratorFuel_C" then
                -- Prime one branch at a time, with the other units at rated clock.
                local prime=p.command=="prime"
                assert(prime or p.command=="rated","Invalid generator request")
                local expected=prime and 1 or s[6]
                assert(math.abs(r.current-expected)<0.001 and math.abs(r.pending-expected)<0.001,"Clock changed")
                if prime then
                    local fuel=machine(sites.fuel)
                    assert(fuel:HasPower() and fuel:GetCurrentPotential()==1.5 and fuel:GetPendingPotential()==1.5,"Check fuel")
                    local other=machine(p.site=="g3" and sites.g2 or sites.g3)
                    assert(other:GetPendingPotential()==1 and other:GetCurrentPotential()==1,"Finish priming the other branch")
                end
                m:SetPendingPotential(prime and s[6] or 1)
                r.requested=m:GetPendingPotential()
            elseif p.command=="trim" or p.command=="reset" then
                assert(s[6]<1 and m:HasPower(),"Only isolated auxiliaries")
                local reset=p.command=="reset"
                if reset then
                    local pump=machine(sites.crude)
                    assert(pump:GetCurrentPotential()<=1 and pump:GetPendingPotential()<=1,"Restore crude first")
                end
                local expected=reset and s[6] or 1
                assert(math.abs(r.pending-expected)<0.001 and math.abs(r.current-expected)<0.001,"Clock changed")
                m:SetPendingPotential(reset and 1 or s[6])
                r.requested=m:GetPendingPotential()
            elseif p.command=="insert" then
                assert(s[6]>1,"Do not insert in auxiliaries")
                assert(r.max==1 and r.pending==1 and inv:IsEmpty() and inventory(bag).items[k]==1,"Check shard count")
                for i=0,bag:GetSizeLinear()-1 do
                    local t=bag:GetItemClassAtIndex(i)
                    if valid(t) and id(t)==k then
                        assert(inv:IsItemAllowed(t,0),"Power shard unavailable")
                        StaticFindObject("/Script/FactoryGame.Default__FGInventoryLibrary"):MoveInventoryItem(bag,i,inv,0)
                        assert(inv:GetNumItems(t)==1 and bag:GetNumItems(t)==0,"Verify shard move")
                        r.inserted=true
                        break
                    end
                end
            elseif p.command=="raise" then
                assert(s[6]>1 and r.max>=1.5 and r.pending==1 and r.shards.items[k]==1,"Verify overclock")
                if op=="south_utility" then
                    for _,key in ipairs(p.site=="crude" and {"coal","water"} or {"crude"}) do
                        local other=machine(sites[key])
                        assert(other:HasPower() and math.abs(other:GetCurrentPotential()-sites[key][6])<0.001
                            and math.abs(other:GetPendingPotential()-sites[key][6])<0.001,"Check utility supply")
                    end
                end
                m:SetPendingPotential(s[6])
                r.requested=m:GetPendingPotential()
            elseif p.command=="normal" then
                assert(op=="south_utility" and s[6]>1 and math.abs(r.pending-s[6])<0.001,"Clock changed")
                m:SetPendingPotential(1)
                r.requested=m:GetPendingPotential()
            else
                error("Unknown utility command")
            end
        end
        return r
    end
    if op=="fin" then
        local overclock=p.tech=="Research_PowerSlugs_2_C"
        local geo=p.tech=="Research_Caterium_7_2_C"
        local protection=p.tech=="Research_Mycelia_2_C" or p.tech=="Research_Mycelia_2_1_C" or
            p.tech=="Research_Mycelia_GasMask_C"
        if protection then assert(p.session=="test","Check protection research world") end
        local network=not (overclock or geo or protection)
        if geo then assert(p.session=="test","Verify G5 research world") end
        local rm,sm=only("FGResearchManager"),only("FGSchematicManager")
        local trees,options,done={},{},{}
        rm:GetAllResearchTrees(trees)
        sm:GetAllSchematics(options)
        rm:GetAllCompletedResearch(done)
        local r={trees={},available={},complete={}}
        local tree,tech
        for _,v in ipairs(trees) do
            local t=v:get()
            if valid(t) then
                local name=id(t)
                r.trees[#r.trees+1]=name
                if (overclock and name=="BPD_ResearchTree_PowerSlugs_C") or
                    (geo and name=="BPD_ResearchTree_Caterium_C") or
                    (protection and name=="BPD_ResearchTree_Mycelia_C") or
                    (network and t:GetFullName():find("/FicsItNetworks/")) then tree=t;r.network=name end
            end
        end
        for _,v in ipairs(done) do
            local t=v:get()
            if valid(t) then r.complete[id(t)]=true end
        end
        for _,v in ipairs(options) do
            local t=v:get()
            if valid(t) and (((overclock or geo or protection) and id(t)==p.tech) or
                (network and id(t):find("^Research_Network_") and t:GetFullName():find("/FicsItNetworks/"))) then
                local k=id(t)
                if rm:CanResearchBeInitiated(t) then r.available[k]=rm:CanAffordResearch(bag,t) end
                if k==p.tech then tech=t end
            end
        end
        if p.tech then
            assert(tree and tech,"Missing MAM tree or schematic")
            r.purchased=sm:IsSchematicPurchased(tech,ctx.pc)
            if p.commit then
                assert(not r.purchased and pawn:HasAuthority(),"Research unavailable")
                r.before=inventory(bag)
                if p.command=="start" then
                    assert(r.available[p.tech] and not r.complete[p.tech] and not rm:IsAnyResearchBeingConducted(),"Needs unlock, time or stock")
                    rm:InitiateResearch(ctx.pc,tech,tree)
                elseif p.command=="claim" then
                    assert(r.complete[p.tech],"Research unfinished")
                    rm:ClaimResearchResults(ctx.pc,tech)
                end
                r.after=inventory(bag)
            end
        end
        return r
    end
    if op=="displays" then
        if p.command=="upgrade" and ctx.state.hubDisplays then
            local old=ctx.state.hubDisplays("status")
            if (old.version or 1)<24 then
                local create=dofile(ctx.root.."/Scripts/pilot_displays.lua")
                local vehicleFault=old.version==23 and old.mode=="fault" and old.ticks==0
                    and tostring(old.fault):find("pilot_displays.lua:151:",1,true)
                    and tostring(old.fault):find("GetInventory",1,true)
                assert(type(create)=="function" and (vehicleFault or (not old.fault and
                    (old.mode=="online" or old.mode=="updating" or (util.vehicle and old.mode=="waiting")))),
                    "Display worker unavailable")
                local replacement=create(ctx.helpers,ctx.root.."/Scripts",ctx.json,ctx.state,24)
                local candidate=replacement("status")
                if candidate.version~=24 then
                    candidate.stopped=true
                    error("Install display worker before upgrading")
                end
                old.stopped=true
                ctx.state.hubDisplays=replacement
            end
        end
        if not ctx.state.hubDisplays then
            ctx.state.hubDisplays=dofile(ctx.root.."/Scripts/pilot_displays.lua")(ctx.helpers,ctx.root.."/Scripts",ctx.json,ctx.state)
        end
        return ctx.state.hubDisplays(p.command)
    end
    if op=="shop" then
        local shop=only("FGBuildableResourceSinkShop")
        local sys=only("FGResourceSinkSubsystem")
        local r={id=id(shop),position=pos(shop),stock=inventory(shop:GetShopInventory()),coupons=bag:GetNumItems(sys:GetCouponClass()),products={}}
        local options={}
        local classes={}
        only("FGSchematicManager"):GetAllSchematics(options)
        for _,v in ipairs(options) do
            local t=v:get()
            if valid(t) then
                local name=id(t)
                if name=="ResourceSink_Silica_C" or name=="ResourceSink_QuartzCrystal_C" then
                    classes[name]=t
                    r.products[name]=t:GetFullName()
                end
            end
        end
        if p.sku then
            local product=assert(classes[p.sku],"Not a construction product")
            local cart={product}
            r.cost=sys:GetCostOfSchematics(cart)
            r.fits=shop:CanInventoryFitPlannedPurchase(cart)
            r.affordable=sys:CanAffordResourceSinkSchematics(bag,cart)
            if p.commit==true then
                local wanted=p.sku=="ResourceSink_Silica_C" and 1 or 2
                assert(p.expected_coupons==r.coupons and r.cost==wanted and r.fits and r.affordable,"Shop conditions changed")
                r.purchased=shop:PurchaseResourceSinkSchematics(bag,cart)
                r.remaining=bag:GetNumItems(sys:GetCouponClass())
                r.after=inventory(shop:GetShopInventory())
            end
        end
        return r
    end
    if op=="bay_flow" then
        -- Read only. Each pair of bins shares a closed dispatch splitter.
        -- In-flight stacks are never credited to the picking list.
        local spec=assert(({
            ["2B03"]={"Desc_ModularFrameHeavy_C",7422,7406,7405,7370,7373,7372},
            ["2B02"]={"Desc_ComputerSuper_C",7420,7402,7401,7364,7367,7366}
        })[p.bay],"Unknown dispatch bay")
        assert(p.session=="test","Only HM-1")
        local r={item=spec[1],bins=0,belts=0,merger=0,splitter=0}
        local function get(cls,n)
            return only(cls,cls.."_214726"..tostring(n))
        end
        local function count(inv)
            assert(valid(inv) and not inv:IsLocked(),"Check inventory")
            local found
            for i=0,inv:GetSizeLinear()-1 do
                local t=inv:GetItemClassAtIndex(i)
                if valid(t) then
                    assert(id(t)==r.item,"Unexpected stock")
                    found=t
                end
            end
            return found and inv:GetNumItems(found) or 0
        end
        for i=0,1 do
            r.bins=r.bins+count(get("Build_StorageContainerMk2_C",spec[2]-i):GetStorageInventory())
        end
        r.merger=count(get("Build_ConveyorAttachmentMerger_C",spec[3]).mBufferInventory)
        local stop=get("Build_ConveyorAttachmentSplitterSmart_C",spec[4])
        assert(#stop.mSortRules==3)
        for _,v in ipairs(stop.mSortRules) do assert(id(v.ItemClass)=="Desc_None_C","Outbound enabled") end
        r.splitter=count(stop.mBufferInventory)
        for j=5,7 do
            local b=get("Build_ConveyorBeltMk4_C",spec[j])
            local chain=b.mConveyorChainActor
            assert(live(chain) and chain.mConnection0:GetOwner():GetAddress()==b:GetAddress() and
                chain.mConnection1:GetOwner():GetAddress()==b:GetAddress(),"Dispatch belt changed")
            local list=chain.mConveyorChainItems
            local start,tail=chain.mLeadItemIndex,chain.mTailItemIndex
            assert(#list==chain.mNumItems and #list<=32 and start<#list and tail<#list)
            if start>=0 then
                assert(tail>=0)
                for k=0,(tail-start)%#list do
                    local ref=list[(start+k)%#list+1].Item.ItemClass
                    assert(valid(ref) and id(ref)==r.item,"Check dispatch belt contents")
                    r.belts=r.belts+1
                end
            end
        end
        r.outbound=r.merger+r.splitter+r.belts
        -- Mixed feeds can hold the tail of a load between belt sections.
        r.inlets={}
        r.sorting=0
        for _,g in ipairs(actors("Build_ConveyorAttachmentSplitterSmart_C")) do
            if id(g):match("_214726%d+$") and id(g)~=id(stop) then
                local inv=g.mBufferInventory
                if valid(inv) and not inv:IsLocked() then
                    for i=0,inv:GetSizeLinear()-1 do
                        local t=inv:GetItemClassAtIndex(i)
                        if valid(t) and id(t)==r.item then
                            local n=inv:GetNumItems(t)
                            r.inlets[id(g)]=n
                            r.sorting=r.sorting+n
                            break
                        end
                    end
                end
            end
        end
        r.accounted=r.outbound+r.bins+r.sorting
        return r
    end
    if op=="sort_screws" then
        assert(p.session=="test" and pawn:HasAuthority(),"Only HM-1")
        local row=assert(({
            ["7544"]={"7556","7513",-87150},
            ["7543"]={"7555","7512",-87750}
        })[p.gate],"Unknown screw bin")
        local v=only("Build_ConveyorAttachmentSplitterSmart_C","Build_ConveyorAttachmentSplitterSmart_C_214726"..p.gate)
        local box=only("Build_StorageContainerMk2_C","Build_StorageContainerMk2_C_214726"..row[1])
        local belt=only("Build_ConveyorBeltMk4_C","Build_ConveyorBeltMk4_C_214726"..row[2])
        local src=only("Build_StorageContainerMk1_C","Build_StorageContainerMk1_C_2146992736")
        local item=src:GetStorageInventory():GetItemClassAtIndex(0)
        assert(valid(item) and id(item)=="Desc_IronScrew_C","Check source material")
        local function peer(a,key)
            for _,e in ipairs(a:K2_GetComponentsByClass(StaticFindObject("/Script/FactoryGame.FGFactoryConnectionComponent"))) do
                local c=e:get()
                if valid(c) and id(c)==key then return c:IsConnected() and id(c:GetConnection():GetOwner()) end
            end
            error("Missing port")
        end
        assert(dist(pos(v),{x=99450,y=row[3],z=15300})<2 and dist(pos(box),{x=100100,y=row[3],z=14800})<2,"Wrong bay")
        assert(peer(v,"Output2")==id(belt) and peer(box,"Input1")==id(belt) and peer(v,"Output1")
          and peer(v,"Input1") and not peer(v,"Output3"),"Check branch")
        local function rules()
            local res={}
            assert(v:GetNumSortRules()==3 and #v.mSortRules==3)
            for i,rule in ipairs(v.mSortRules) do
                local k=id(rule.ItemClass)
                assert(rule.OutputIndex==i-1 and ((i==1 and k=="Desc_Overflow_C") or
                    (i>1 and (k=="Desc_Coal_C" or k==id(item)))),"Changed inlet")
                res[i]=k
            end
            return res
        end
        local result=rules()
        if p.commit and result[2]~=id(item) then
            assert(p.belt==id(belt) and box:GetStorageInventory():IsEmpty(),"Confirm empty screw bin")
            for i=1,2 do v:SetSortRuleAt(i,{ItemClass=item,OutputIndex=i}) end
            result=rules()
            assert(result[2]==id(item) and result[3]==id(item),"Verify 1A05")
        end
        return {rules=result,belt=id(belt),bin=id(box)}
    end
    if op=="sort_tier8" then
        assert(p.session=="test","Only HM-1")
        local spec=assert(({
            ["2147267408"]={-83150,"2147267422","2146929165","Desc_ModularFrameHeavy_C"},
            ["2147267407"]={-83750,"2147267421","2146929165","Desc_ModularFrameHeavy_C"},
            ["2147267404"]={-81350,"2147267420","2147447445","Desc_ComputerSuper_C"},
            ["2147267403"]={-81950,"2147267419","2147447445","Desc_ComputerSuper_C"}
        })[p.gate],"Unknown HM-1 inlet")
        local v=only("FGBuildableSplitterSmart","Build_ConveyorAttachmentSplitterSmart_C_"..p.gate)
        local bin=only("FGBuildableStorage","Build_StorageContainerMk2_C_"..spec[2])
        local src=only("FGBuildableManufacturer","Build_ManufacturerMk1_C_"..spec[3])
        local item=src:GetOutputInventory():GetItemClassAtIndex(0)
        assert(valid(item) and id(item)==spec[4],"Need verified product")
        local r={location=pos(v),bin=pos(bin),target=spec[4],rules={}}
        local function port(actor,name)
            for _,ref in ipairs(actor:K2_GetComponentsByClass(StaticFindObject("/Script/FactoryGame.FGFactoryConnectionComponent"))) do
                local c=ref:get()
                if valid(c) and id(c)==name then return c end
            end
            error("Missing HM-1 port")
        end
        assert(dist(pos(v),{x=102950,y=spec[1],z=16500})<2 and
            dist(pos(bin),{x=102300,y=spec[1],z=16000})<2,"Check survey")
        local a,b=port(v,"Output2"),port(bin,"Input1")
        assert(a:IsConnected() and b:IsConnected() and port(v,"Output1"):IsConnected() and
            port(v,"Input1"):IsConnected() and not port(v,"Output3"):IsConnected(),"Check connections")
        local belt=a:GetConnection():GetOwner()
        assert(live(belt) and id(belt:GetClass())=="Build_ConveyorBeltMk4_C" and
            b:GetConnection():GetOwner():GetAddress()==belt:GetAddress() and
            port(belt,"ConveyorAny0"):GetConnection():GetAddress()==a:GetAddress() and
            port(belt,"ConveyorAny1"):GetConnection():GetAddress()==b:GetAddress(),"Trace bay belt")
        r.belt=id(belt)
        local function verify()
            assert(v:GetNumSortRules()==3 and #v.mSortRules==3,"Check splitter")
            r.rules={}
            for i,rule in ipairs(v.mSortRules) do
                assert(rule.OutputIndex==i-1,"Inlet output order")
                local name=id(rule.ItemClass)
                assert(name==(i==1 and "Desc_Overflow_C" or "Desc_None_C") or
                    (i==2 and name==spec[4]),"Inlet already assigned")
                r.rules[i]=name
            end
        end
        verify()
        if p.commit==true and r.rules[2]~=spec[4] then
            assert(p.item==spec[4] and p.belt==r.belt and bin:GetStorageInventory():IsEmpty(),
                "Confirm the empty bay and product")
            -- Native right outlet only. The unconnected left remains closed.
            v:SetSortRuleAt(1,{ItemClass=item,OutputIndex=1})
            verify()
            assert(r.rules[2]==spec[4],"Read back right outlet before use")
            r.changed=true
        end
        return r
    end
    if op=="supply" then
        -- Transfer a real stack with the game's inventory library. An idle
        -- input release is a separate operator action, never a collector rule.
        local v,inv
        assert(type(p.target)=="string" and #p.target>0 and type(p.item)=="string","Exact source and descriptor required")
        if p.kind=="dispatch" then
            assert(p.store==true and (p.target=="Build_TrainDockingStation_C_2147179696" or
                p.target=="Build_TrainDockingStation_C_2147179688"),"Only L2 outbound transfers")
            v=only("FGBuildableTrainPlatformCargo",p.target)
            assert(v:GetIsInLoadMode() and not v:IsLoadUnloading(),"Dispatch platform unavailable")
            inv=v:GetInventory()
            -- The P1 startup manifest allows three 100-ingot stacks from HM-1.
            -- Every following stack must match the exact stock already checked.
            if p.batch=="p1-copper" then
                assert(p.target=="Build_TrainDockingStation_C_2147179696" and p.item=="Desc_CopperIngot_C","Wrong copper manifest")
                for i=0,inv:GetSizeLinear()-1 do
                    local t=inv:GetItemClassAtIndex(i)
                    assert(not valid(t) or id(t)==p.item,"Mixed dispatch stock")
                end
            else
                assert(inv:IsEmpty(),"Inspect outgoing cargo before issuing another shipment")
            end
        elseif p.kind=="storage" then
            v=only("FGBuildableStorage",p.target); inv=v:GetStorageInventory()
        elseif p.kind=="salvage" then
            assert(p.store~=true and p.session=="test" and p.item=="Desc_Plastic_C","Only plastic recovery")
            v=only("FGCrate",p.target)
            local code=v:GetCrateType()
            assert(code==0 or code==1,"Keep death crates intact")
            inv=v:GetInventory()
            assert(valid(inv) and inv:GetSizeLinear()==1 and dist(pos(v),pos(pawn))<18000,
                "Only nearby one-slot leftovers")
        elseif p.kind=="idle_reserve" then
            assert(p.store~=true and p.remote==true and p.session=="test","Operator issue only")
            local cases={
                Build_AssemblerMk1_C_2146943915={"Desc_SpaceElevatorPart_1_C",50,{Desc_IronPlateReinforced_C=100}},
                Build_AssemblerMk1_C_2147405535={"Desc_SpaceElevatorPart_1_C",50,{Desc_IronPlateReinforced_C=100}},
                Build_ConstructorMk1_C_2147089115={"Desc_FluidCanister_C",99,{Desc_Plastic_C=200}},
                Build_ManufacturerMk1_C_2147395437={"Desc_SpaceElevatorPart_5_C",50,{Desc_Computer_C=50}},
                Build_ManufacturerMk1_C_2147447445={"Desc_ComputerSuper_C",50,{Desc_Plastic_C=200,Desc_Computer_C=50}}
            }
            local spec=assert(cases[p.target],"Unsurveyed machine")
            local amount=assert(spec[3][p.item],"Not a surveyed reserve")
            v=only("FGBuildableManufacturer",p.target)
            assert(v:HasPower() and not v:IsProducing(),"Machine is offline or running")
            local function full(stock,code,expected)
                assert(valid(stock) and not stock:IsLocked(),"Inventory unavailable")
                for j=0,stock:GetSizeLinear()-1 do
                    local t=stock:GetItemClassAtIndex(j)
                    if valid(t) and id(t)==code then return stock:GetNumItems(t)==expected end
                end
                return false
            end
            inv=v:GetInputInventory()
            if p.project=="Schematic_7-5_C" and p.target=="Build_ManufacturerMk1_C_2147447445"
                and p.item=="Desc_Plastic_C" then
                local computer=only("FGBuildableManufacturer","Build_ManufacturerMk1_C_2147401892")
                local t=inv:GetItemClassAtIndex(3)
                assert(valid(t) and id(t)==p.item and computer:HasPower()
                    and computer:GetInputInventory():GetNumItems(t)>=180,"Protect the computer feed")
                amount=inv:GetNumItems(t)
                assert(amount>=100 and amount<=200,"Wait for at least half a stack")
            end
            assert(full(v:GetOutputInventory(),spec[1],spec[2]) and full(inv,p.item,amount),
                "Need the full finished batch and verified input reserve")
        elseif p.kind=="quartz_surplus" then
            assert(p.session=="test" and p.target=="Build_MinerMk2_C_2147143546"
                and p.remote==true and not p.store and p.item=="Desc_RawQuartz_C","Only the L-02 mine")
            v=only("Build_MinerMk2_C",p.target)
            assert(dist(pos(v),{x=193979.57,y=-5467.69,z=10292.07})<3 and v:HasPower(),"Check L-02 mine")
            inv=v:GetOutputInventory()
            local quartz=inv:GetItemClassAtIndex(0)
            assert(valid(quartz) and id(quartz)==p.item and inv:GetNumItems(quartz)>=95,"Wait for mine refill")
            local n=0
            for _,suffix in ipairs({"884","883","882"}) do
                local machine=only("Build_ConstructorMk1_C","Build_ConstructorMk1_C_2147319"..suffix)
                local inputs=machine:GetInputInventory()
                assert(valid(inputs) and machine:HasPower() and not inputs:IsLocked(),"Check silica plant")
                n=n+inputs:GetNumItems(quartz)
            end
            assert(n>=90,"Allow silica to recover")
        elseif p.kind=="output" then
            v=only("FGBuildableManufacturer",p.target); inv=v:GetOutputInventory()
        elseif p.kind=="platform" then
            v=only("FGBuildableTrainPlatformCargo",p.target)
            assert(not v:GetIsInLoadMode() and not v:IsLoadUnloading(),"Platform busy or loading")
            inv=v:GetInventory()
        elseif p.kind=="shop" then
            v=only("FGBuildableResourceSinkShop",p.target); inv=v:GetShopInventory()
        else error("Unsupported stock source") end
        assert(valid(bag) and valid(inv) and not bag:IsLocked() and not inv:IsLocked(),"Busy inventory")
        local here=dist(pos(v),pos(pawn))
        assert(here<=650 or (p.remote==true and here<=220000),"Enable remote logistics for distant stock")
        assert(not p.store or p.kind=="storage" or p.kind=="dispatch","Deposits only to storage or L2 dispatch")
        local src,dst=inv,bag
        if p.store then src,dst=bag,inv end
        local item,slot,dest
        for i=0,src:GetSizeLinear()-1 do
            local t=src:GetItemClassAtIndex(i)
            if valid(t) and id(t)==p.item and (not p.slot or i==p.slot) then item,slot=t,i;break end
        end
        assert(item,"No matching source stack")
        for i=0,dst:GetSizeLinear()-1 do
            if not valid(dst:GetItemClassAtIndex(i)) and dst:IsItemAllowed(item,i) then dest=i; break end
        end
        assert(dest,"No free destination slot")
        local r={source=src:GetNumItems(item),destination=dst:GetNumItems(item),item=p.item,target=id(v),distance=here,slot=slot,dest=dest}
        if p.lot~=nil then
            assert(p.kind=="storage" and p.store~=true and p.session=="test" and not p.inspectStacks,"Stock issue only")
            local limit=num(p.lot,1,500)
            local qty=src.mInventoryStacks[slot+1].NumItems
            assert(limit%1==0 and limit<=qty and r.source-limit>=num(p.reserve,0,50000),"Check issue and reserve")
            if limit<qty then
                assert(src:CanSplitStackAtIdx(slot),"Check free storage slot")
            end
            r.quantity=limit
            r.original=qty
        end
        if p.kind=="storage" and not p.store and p.inspectStacks==true then
            assert(not p.commit,"Use a separate transfer request")
            local slots=src.mInventoryStacks
            assert(#slots==src:GetSizeLinear() and #slots<=128,"Check storage dimensions")
            r.stacks={}
            for i=0,#slots-1 do
                local t=src:GetItemClassAtIndex(i)
                if valid(t) and id(t)==p.item then
                    r.stacks[#r.stacks+1]={slot=i,count=slots[i+1].NumItems}
                end
            end
        end
        if p.kind=="dispatch" then
            local stacks=src.mInventoryStacks
            assert(#stacks==src:GetSizeLinear() and slot>=0 and slot<#stacks,"Cargo size changed")
            r.quantity=stacks[slot+1].NumItems
            assert(r.quantity>0 and (not p.commit or p.quantity==r.quantity),"Confirm the exact dispatch quantity")
            if p.batch=="p1-copper" then
                assert(r.quantity==100 and r.destination%100==0 and r.destination<=200,"Check P1 shipment size")
            end
        end
        if p.kind=="platform" and p.target=="Build_TrainDockingStation_C_2147106022" and p.item=="Desc_Cement_C" then
            -- A partial stack can be issued while four full stacks stay at Hamburg.
            -- Native array is one-based in Lua. Never probe beyond the current size.
            local stacks=src.mInventoryStacks
            assert(#stacks==src:GetSizeLinear() and slot>=0 and slot<#stacks,"Platform size changed")
            r.quantity=stacks[slot+1].NumItems
            assert(r.quantity>=1 and r.quantity<=500,"Unexpected concrete stack")
            r.reserve=2000
            assert(r.source-r.quantity>=r.reserve,"Keep the Hamburg concrete reserve")
        end
        if p.commit==true then
            local flowing=p.receiving and p.store and p.target==p.receiving and p.kind=="storage" and
                dist(pos(v),{x=102400,y=-76000,z=13600})<1 and r.destination<=p.expected_dest
            assert(p.expected_source==r.source and (p.expected_dest==r.destination or flowing) and p.slot==slot,"Stock changed")
            if p.lot~=nil and r.quantity<r.original then
                src:SplitStackAtIdx(slot,r.original-r.quantity)
                assert(src:GetNumItems(item)==r.source and src.mInventoryStacks[slot+1].NumItems==r.quantity and
                    id(src:GetItemClassAtIndex(slot))==p.item,"Inspect storage split")
            end
            local success=StaticFindObject("/Script/FactoryGame.Default__FGInventoryLibrary"):MoveInventoryItem(src,slot,dst,dest)
            if p.kind=="salvage" then
                -- The last withdrawal destroys the crate. Never touch its
                -- native actor or inventory after the call, even for logging.
                r.moved=dst:GetNumItems(item)-r.destination
                assert(success and r.moved==r.source and r.moved>0,"Check backpack before retrying")
                return r
            end
            r.moved=src:GetNumItems(item)-r.source
            assert(r.moved<0 and dst:GetNumItems(item)-r.destination==-r.moved
                and (not r.quantity or r.moved==-r.quantity),"Transfer uncertain. Inspect before retrying")
            r.moved=-r.moved
        end
        return r
    end
    if op=="refresh" then
        only("FGBlueprintSubsystem"):RefreshBlueprintsAndDescriptors()
        return {requested=true}
    end
    if op=="rework" then
        -- Only the pilot's own logistics network may be returned for rework.
        local proxy=only("FGBlueprintProxy",p.target)
        local label=proxy:GetBlueprintName():ToString()
        assert(label=="HUB-Sort" and dist(pos(proxy),{x=101200,y=-84400,z=13600})<1,"Not the initial HM-1 sort line")
        local counts={}
        local members=proxy:GetBuildables()
        local n=0
        for _,e in ipairs(members) do
            local v=e:get()
            if live(v) then
                local cls=id(v:GetClass())
                counts[cls]=(counts[cls] or 0)+1
                n=n+1
            end
        end
        local gun=pawn:GetBuildGun()
        local state=gun:GetCurrentState()
        local mode=valid(state) and state:IsA("/Script/FactoryGame.FGBuildGunStateDismantle")
        local r={name=label,total=n,counts=counts,free=inventory(bag).free,ready=mode}
        if p.arm then
            if not pawn:IsBuildGunEquipped() then pawn:HotKeyBlueprint("HUB-Feed-01") end
            gun:GotoDismantleState()
        end
        if p.commit==true then
            assert(not p.arm and mode and pawn:IsBuildGunEquipped() and r.free>=28 and n==426,"Rework conditions changed")
            assert(counts.Build_ConveyorAttachmentMerger_C==37 and counts.Build_ConveyorAttachmentSplitterSmart_C==73
                and counts.Build_ConveyorBeltMk1_C==48 and counts.Build_ConveyorBeltMk4_C==207
                and counts.Build_ConveyorLiftMk4_C==8 and counts.Build_FoundationPassthrough_Lift_C==4
                and counts.Build_StorageContainerMk2_C==49,"Network changed")
            state:Server_DismantleActors({proxy},{})
            r.dispatched=true
        end
        return r
    end
    if op=="buffers" then
        local rows={}
        for _,v in ipairs(actors("FGBuildableConveyorAttachment")) do
            local loc=pos(v)
            if loc.x>99000 and loc.x<103500 and loc.y>-94000 and loc.y< -75000 then
                local inv=v.mBufferInventory
                if valid(inv) and not inv:IsEmpty() then
                    rows[#rows+1]={name=id(v),xyz=loc,items=inventory(inv).items}
                end
            end
        end
        return {rows=rows}
    end
    if op=="r2_issue" or op=="r3_issue" or op=="n2_issue" or op=="n1_issue" or op=="n3_issue" or op=="t1_issue" or op=="t2_issue" or op=="c5_issue" or op=="c6_issue" or op=="c7_issue" or op=="o2_issue" or op=="g5_issue" then
        -- Commissioning lots. Only the surveyed reserve above each floor.
        local sources={
            frame={"Build_AssemblerMk1_C_2146263553",65064,-75450,10356,"Desc_ModularFrame_C",30,20,"Desc_SpaceElevatorPart_2_C",50},
            quartz={"Build_ManufacturerMk1_C_2146645765",73800,-58950,14000,"Desc_QuartzCrystal_C",12,100},
            canister={"Build_ConstructorMk1_C_2147089115",55826,-77301,10472,"Desc_Plastic_C",80,38,"Desc_FluidCanister_C",99},
        }
        local s
        if op=="c7_issue" then
            assert(p.site=="crystal" and p.kit=="HUB-P1-C7-Cubes-R3","Check C7 kit")
            s=sources.quartz
            s[6],s[7]=16,175
        elseif op=="t2_issue" then
            assert(p.kit=="HUB-P1-T2-Rockets-R4","Check T2 kit")
            if p.site=="crystal" then
                s=sources.quartz
                s[6],s[7]=24,165
            else
                assert(p.site=="wire","Check T2 source")
                s={"Build_ConstructorMk1_C_2146108368",157200,3100,16800,"Desc_Wire_C",134,350}
            end
        elseif op=="c6_issue" then
            assert(p.kit=="HUB-P1-C6-Startup","Check C6 kit")
            if p.site=="crystal" then
                s=sources.quartz
                s[6],s[7]=16,180
            else
                assert(p.site=="wire","Check C6 source")
                s={"Build_ConstructorMk1_C_2146108368",157200,3100,16800,"Desc_Wire_C",146,330}
            end
        elseif op=="c5_issue" then
            assert(p.kit=="HUB-P1-C5-Works","Check C5 kit")
            if p.site=="crystal" then
                s=sources.quartz
                s[6],s[7],s[8],s[9]=16,150,"Desc_CrystalOscillator_C",100
            else
                assert(p.site=="wire","Check C5 source")
                s={"Build_ConstructorMk1_C_2146108368",157200,3100,16800,"Desc_Wire_C",178,300}
            end
        elseif op=="t1_issue" then
            assert(p.site=="crystal" and p.kit=="HUB-P1-T1-Motors","Check T1 kit")
            s=sources.quartz
            s[6],s[7],s[8],s[9]=24,150,"Desc_CrystalOscillator_C",100
        elseif op=="r3_issue" then
            assert(p.site=="crystal" and p.kit=="HUB-P1-R3-Works","Check R3 kit")
            s=sources.quartz
            s[6],s[7]=16,150
        elseif op=="g5_issue" then
            -- Commissioning at three pure geysers. Draw a bounded lot from a
            -- verified inlet, including the original machine's running reserve.
            assert((p.kit=="G5" or p.kit=="G6") and p.session=="test")
            if p.kit=="G6" then
                assert(p.site=="wire1" or p.site=="wire2" or p.site=="hsc","Check east basin lot")
            end
            local lots={
                hsc={"Build_ManufacturerMk1_C_2147447445",44659.7,-85239.1,11488.6,"Desc_HighSpeedConnector_C",50,48},
                hsc3={"Build_ManufacturerMk1_C_2147447445",44659.7,-85239.1,11488.6,"Desc_HighSpeedConnector_C",25,32},
                frame1=sources.frame,
                frame2={"Build_AssemblerMk1_C_2147406810",64095.7,-74984.6,10398.7,"Desc_ModularFrame_C",25,25,"Desc_SpaceElevatorPart_2_C",50},
                wire1={"Build_ConstructorMk1_C_2146108368",157200,3100,16800,"Desc_Wire_C",250,230},
                wire2={"Build_ConstructorMk1_C_2146108367",157200,4100,16800,"Desc_Wire_C",250,230},
                wire3={"Build_ConstructorMk1_C_2146108366",157200,5100,16800,"Desc_Wire_C",250,230},
                trunk={"Build_ConstructorMk1_C_2146108274",157200,6100,16800,"Desc_Wire_C",100,380}
            }
            s=assert(lots[p.site],"Unknown G5 lot")
            if p.site=="frame1" then s[6],s[7]=25,25 end
        elseif op=="o2_issue" then
            -- Line A. Never draw frames while the framework assembler is
            -- working, nor more wire than the next oil hall kit requires.
            if p.site=="frame" then
                s=sources.frame
                if p.kit=="G4-storage" then
                    s[6],s[7]=10,40
                else
                    s[6],s[7]=25,25
                end
            elseif p.site=="wire" then
                s={"Build_ConstructorMk1_C_2146108366",157200,5100,16800,"Desc_Wire_C",10,490}
            else error("Unknown O2 issue") end
        elseif op=="n2_issue" then
            assert(p.kit=="HUB-P1-N2-Works" or (p.kit=="HUB-P1-N2-Header" and p.site=="frame"),"Check N2 buyer")
            if p.site=="fusion" then
                s={"Build_ManufacturerMk1_C_2147395437",65801.64,-92662.65,11140.49,"Desc_ModularFrameHeavy_C",10,40}
            elseif p.site=="frame" then
                s={"Build_AssemblerMk1_C_2147406810",64095.72,-74984.55,10398.68,"Desc_ModularFrame_C",10,40}
            elseif p.site=="crystal" then
                s=sources.quartz
                s[6],s[7]=16,150
            else error("Unknown N2 issue") end
        elseif op=="n3_issue" then
            assert(p.core=="BP_FrackingCore13","Check N3 core")
            if p.site=="pressurizer" then
                -- The final two units come from the warehouse. Keep 17 ACU cycles.
                s={"Build_ManufacturerMk1_C_2147395437",65801.64,-92662.65,11140.49,"Desc_ModularFrameHeavy_C",23,17}
            elseif p.site=="hall" and p.kit=="HUB-P1-N3-Works" then
                if p.item=="Desc_QuartzCrystal_C" then
                    s=sources.quartz
                    s[6],s[7]=32,144
                else
                    s={"Build_ManufacturerMk1_C_2147395437",65801.64,-92662.65,11140.49,"Desc_ModularFrameHeavy_C",10,17}
                end
            else error("Unknown N3 issue") end
        elseif op=="n1_issue" then
            assert(p.core=="BP_FrackingCore6")
            if p.site=="pressurizer" then
                s={"Build_ManufacturerMk1_C_2147395437",65801.64,-92662.65,11140.49,"Desc_ModularFrameHeavy_C",25,25}
            elseif p.site=="feeder" then
                -- Allow one 20-wire tower lot from a full W1 cable inlet.
                s={"Build_ConstructorMk1_C_2146108366",157200,5100,16800,"Desc_Wire_C",20,478}
            else error("Unknown well issue") end
        else
            s=assert(sources[p.site],"Unknown R2 source")
        end
        assert(p.session=="test" and p.item==s[5])
        local v=only(s[1]:match("^(Build_[%w_]+_C)_%d+$"),s[1])
        assert(dist(pos(v),{x=s[2],y=s[3],z=s[4]})<2 and v:HasPower() and v:HasAuthority())
        local src=v:GetInputInventory()
        local function amount(inv,key)
            assert(valid(inv) and not inv:IsLocked())
            for i=0,inv:GetSizeLinear()-1 do
                local t=inv:GetItemClassAtIndex(i)
                if valid(t) and id(t)==key then return inv:GetNumItems(t),t,i end
            end
            return 0
        end
        if s[8] then assert(not v:IsProducing() and amount(v:GetOutputInventory(),s[8])==s[9],"Output must be full") end
        local n,t,j=amount(src,p.item)
        local qty=s[6]
        assert(n>=qty+s[7] and src.mInventoryStacks[j+1].NumItems==n and src:IsItemAllowed(t,j),"Protect the existing production reserve")
        assert(valid(bag) and not bag:IsLocked() and bag:GetCanBeRearranged())
        local before=bag:GetNumItems(t)
        if op=="o2_issue" then
            if p.kit=="G4-storage" then assert(p.site=="frame" and before==0,"Check G4 reserve") end
            assert(before+qty<=(p.site=="frame" and 25 or 12),"Check O2 process kit")
        end
        if op=="g5_issue" then
            local recipe=v:GetCurrentRecipe()
            local req=({Desc_Wire_C="Recipe_Cable_C",Desc_HighSpeedConnector_C="Recipe_ComputerSuper_C",
                Desc_ModularFrame_C="Recipe_SpaceElevatorPart_2_C"})[p.item]
            assert(valid(recipe) and id(recipe)==req,"Check G5 source recipe")
            assert(before+qty<=({Desc_Wire_C=850,Desc_HighSpeedConnector_C=50,Desc_ModularFrame_C=75})[p.item],
                "Check current G5 kit")
        end
        if op=="r3_issue" then
            local recipe=v:GetCurrentRecipe()
            assert(before==0 and valid(recipe) and id(recipe)=="Recipe_CrystalOscillator_C","Check R3 crystal issue")
        end
        if op=="n2_issue" then
            assert(before==(p.site=="crystal" and 4 or 0),"Check N2 backpack")
            local recipe=v:GetCurrentRecipe()
            local wanted=({fusion="Recipe_SpaceElevatorPart_5_C",frame="Recipe_SpaceElevatorPart_2_C",crystal="Recipe_CrystalOscillator_C"})[p.site]
            assert(valid(recipe) and id(recipe)==wanted,"Check N2 source recipe")
        end
        if op=="c6_issue" or op=="t2_issue" or op=="c7_issue" then
            local crystal=p.site=="crystal"
            local output=amount(v:GetOutputInventory(),crystal and "Desc_CrystalOscillator_C" or "Desc_Cable_C")
            assert(output>=(crystal and 90 or 170),"Protect crystal and cable supply")
        end
        if op=="c5_issue" or op=="c6_issue" or op=="t2_issue" then
            local recipe=v:GetCurrentRecipe()
            local wanted=p.site=="crystal" and "Recipe_CrystalOscillator_C" or "Recipe_Cable_C"
            assert(before==0 and valid(recipe) and id(recipe)==wanted and not v:IsProductionPaused(),"Check C5 recipe")
        end
        if op=="n3_issue" or op=="t1_issue" or op=="c7_issue" then
            local recipe=v:GetCurrentRecipe()
            local wanted=p.item=="Desc_QuartzCrystal_C" and "Recipe_CrystalOscillator_C" or "Recipe_SpaceElevatorPart_5_C"
            assert(before==0 and valid(recipe) and id(recipe)==wanted
                and not v:IsProductionPaused(),"Check works lot and source recipe")
        end
        if op=="n1_issue" then
            assert(before==0 or (p.site=="feeder" and before<100),"Check current well kit")
        end
        local a,b
        for i=0,bag:GetSizeLinear()-1 do
            if not valid(bag:GetItemClassAtIndex(i)) and bag:IsItemAllowed(t,i) then
                if a then b=i;break else a=i end
            end
        end
        assert(b,"Need two free slots")
        local r={source=n,before=before,item=p.item,from=s[1],quantity=qty,slot=j}
        if p.commit then
            assert(p.expected==n and p.before==before and p.slot==j,"Stock changed")
            local lib=StaticFindObject("/Script/FactoryGame.Default__FGInventoryLibrary")
            assert(lib:MoveInventoryItem(src,j,bag,a),"Issue declined")
            local ok=pcall(function()
                assert(src:GetNumItems(t)==0 and bag:GetNumItems(t)==before+n and bag:CanSplitStackAtIdx(a))
                bag:SplitStackAtIdx(a,qty)
            end)
            assert(lib:MoveInventoryItem(bag,a,src,j),"Check return to machine")
            r.left=src:GetNumItems(t);r.moved=bag:GetNumItems(t)-before
            assert(ok and r.left==n-qty and r.moved==qty,"Reconcile issued lot")
        end
        return r
    end
    if op=="c2_prime" or op=="c3_prime" then
        -- One-shot preload of a measured manifold branch. Only a whole
        -- stack fitting the inlet and preserving the source reserve.
        local v,m,capacity,reserve
        if op=="c3_prime" then
            assert(p.session=="test" and p.item=="Desc_IronRod_C")
            v=only("Build_StorageContainerMk2_C","Build_StorageContainerMk2_C_2147267299")
            m=only("Build_ConstructorMk1_C","Build_ConstructorMk1_C_2147112957")
            local recipe=m:GetCurrentRecipe()
            assert(dist(pos(v),{x=100100,y=-89350,z=16000})<2 and
                dist(pos(m),{x=151550,y=-800,z=18800})<2 and valid(recipe)
                and id(recipe)=="Recipe_Screw_C" and not m:IsProductionPaused())
            capacity,reserve=200,390
        else
            assert(p.session=="test" and p.item=="Desc_CopperIngot_C")
            v=only("Build_StorageContainerMk2_C","Build_StorageContainerMk2_C_2146423506")
            m=only("Build_ConstructorMk1_C","Build_ConstructorMk1_C_2146423601")
            assert(dist(pos(v),{x=84200,y=-73150,z=16000})<2 and
                dist(pos(m),{x=84150,y=-66850,z=16000})<2)
            capacity,reserve=100,120
        end
        assert(m:HasPower() and m:HasAuthority())
        local src,dst=v:GetStorageInventory(),m:GetInputInventory()
        assert(valid(src) and valid(dst) and not src:IsLocked() and not dst:IsLocked())
        local item=dst:GetItemClassAtIndex(0)
        assert(valid(item) and id(item)==p.item and dst:IsItemAllowed(item,0) and dst:GetSizeLinear()==1)
        local source,before=src:GetNumItems(item),dst:GetNumItems(item)
        local n,slot=0,nil
        local stacks=src.mInventoryStacks
        assert(#stacks==src:GetSizeLinear())
        for i=0,#stacks-1 do
            local t=src:GetItemClassAtIndex(i)
            if valid(t) then
                assert(id(t)==p.item)
                local q=stacks[i+1].NumItems
                if q>n and q+before<=capacity and source-q>=reserve then slot,n=i,q end
            end
        end
        if not slot or n<10 then return {wait=true,source=source,before=before} end
        local r={from=id(v),to=id(m),item=p.item,slot=slot,quantity=n,source=source,before=before}
        if p.commit==true then
            assert(slot==p.slot and n==p.quantity,"Preload source changed")
            local lib=StaticFindObject("/Script/FactoryGame.Default__FGInventoryLibrary")
            assert(lib:MoveInventoryItem(src,slot,dst,0),"Primer declined")
            r.after=dst:GetNumItems(item)
            r.left=src:GetNumItems(item)
            assert(r.after==before+n and r.left==source-n,"Reconcile manifold preload")
        end
        return r
    end
    if op=="motor_share" then
        local m=only("Build_AssemblerMk1_C","Build_AssemblerMk1_C_2147122116")
        assert(p.session=="test" and m:HasAuthority() and m:HasPower() and
            dist(pos(m),{x=61677,y=-102929,z=10996})<2 and id(m:GetCurrentRecipe())=="Recipe_Motor_C","Check motor assembly")
        local r={pending=m:GetPendingPotential(),current=m:GetCurrentPotential()}
        if p.commit then
            local share=p.command=="share"
            assert(share or p.command=="restore")
            local expected=share and 1 or 0.1
            assert(math.abs(r.pending-expected)<0.001 and math.abs(r.current-expected)<0.001,"Motor clock changed")
            if share then
                local bay=only("Build_StorageContainerMk2_C","Build_StorageContainerMk2_C_2147267363")
                local stock=bay:GetStorageInventory()
                local idx=stock:GetFullestStackIndex();assert(idx>=0 and idx<stock:GetSizeLinear())
                local t=stock:GetItemClassAtIndex(idx)
                assert(valid(t) and id(t)=="Desc_Motor_C" and stock:GetNumItems(t)>=700,"Protect motor reserve")
            end
            m:SetPendingPotential(share and 0.1 or 1)
            r.requested=m:GetPendingPotential()
        end
        return r
    end
    if op=="r1_cpu_lot" then
        -- Single operator lot. Split in the empty receiver and return the
        -- reserve to the original slot in this same game-thread callback.
        assert(p.session=="test" and p.item=="Desc_Computer_C" and (p.quantity==11 or p.quantity==13 or p.quantity==10),"Check R1 issue")
        local producer=only("Build_ManufacturerMk1_C","Build_ManufacturerMk1_C_2147395437")
        local plant=only("Build_ManufacturerMk1_C","Build_ManufacturerMk1_C_2146645683")
        local dock=only("Build_StorageContainerMk2_C","Build_StorageContainerMk2_C_2146645568")
        assert(dist(pos(producer),{x=65802,y=-92663,z=11140})<2 and
            dist(pos(plant),{x=77800,y=-58950,z=14000})<1 and
            dist(pos(dock),{x=81150,y=-59400,z=14000})<1,"Check R1 route")
        assert(producer:HasPower() and plant:HasPower() and producer:HasAuthority(),"Check R1 plants")
        local src,dst,use=producer:GetInputInventory(),dock:GetStorageInventory(),plant:GetInputInventory()
        assert(valid(src) and valid(dst) and valid(use) and not src:IsLocked() and not dst:IsLocked() and
            dst:IsEmpty() and dst:GetSizeLinear()>=2 and dst:GetCanBeRearranged(),"R1 receiver occupied")
        local item,slot
        for i=0,src:GetSizeLinear()-1 do
            local t=src:GetItemClassAtIndex(i)
            if valid(t) and id(t)==p.item then item=t;slot=i end
        end
        assert(item and src:IsItemAllowed(item,slot) and dst:IsItemAllowed(item,0) and dst:IsItemAllowed(item,1),"Check computer slots")
        local amount=p.quantity
        local n=src:GetNumItems(item)
        assert(n>=16+amount and n<=50 and src.mInventoryStacks[slot+1].NumItems==n,"Leave sixteen computers at ACU")
        if amount==10 then
            local stock=only("Build_StorageContainerMk2_C","Build_StorageContainerMk2_C_2146645565"):GetStorageInventory()
            local idx=stock:GetFullestStackIndex();assert(idx>=0 and idx<stock:GetSizeLinear())
            local output=stock:GetItemClassAtIndex(idx)
            assert(valid(output) and id(output)=="Desc_ModularFrameLightweight_C" and stock:GetNumItems(output)==90
                and use:GetNumItems(item)==0 and n>=40 and not plant:IsProducing(),"Verify final ten R1 units")
        else assert(use:GetNumItems(item)==1,"Check remaining computer at R1") end
        local lib=StaticFindObject("/Script/FactoryGame.Default__FGInventoryLibrary")
        local r={source=n,to=id(dock),from=id(producer),slot=slot,quantity=amount,reserve=n-amount}
        if p.commit==true then
            assert(n==p.expected and p.slot==slot,"Issue changed")
            assert(lib:MoveInventoryItem(src,slot,dst,0),"Source issue declined")
            local split=false
            local ok=pcall(function()
                assert(dst:GetNumItems(item)==n and src:GetNumItems(item)==0 and dst:CanSplitStackAtIdx(0))
                dst:SplitStackAtIdx(0,amount)
                split=dst.mInventoryStacks[1].NumItems==n-amount and dst.mInventoryStacks[2].NumItems==amount
            end)
            assert(lib:MoveInventoryItem(dst,0,src,slot),"Review R1 return")
            r.moved=dst:GetNumItems(item)
            r.after=src:GetNumItems(item)
            assert(ok and split and r.moved==amount and r.after==r.reserve,"Reconcile R1 issue")
        end
        return r
    end
    if op=="engine_stage" then
        -- Take full output lots from the two old Phase 3 lines. Their common
        -- merger still ends at Input6. Do not change that belt or any socket.
        local sides={
            ["2147209004"]={72083,-96762,9402,"2147435209"},
            ["2147451398"]={69169,-99376,9395,"2147436874"}
        }
        local pt=assert(sides[p.side],"Check engine line")
        local src=only("Build_ManufacturerMk1_C","Build_ManufacturerMk1_C_"..p.side)
        local dst=only("Build_StorageContainerMk1_C","Build_StorageContainerMk1_C_2147417352")
        assert(p.session=="test" and src:HasAuthority() and dst:HasAuthority()
            and dist(pos(src),{x=pt[1],y=pt[2],z=pt[3]})<2
            and dist(pos(dst),{x=64981,y=-66218,z=12340})<2,"Check engine stores")
        local recipe=src:GetCurrentRecipe()
        assert(src:HasPower() and not src:IsProductionPaused() and valid(recipe)
            and id(recipe)=="Recipe_SpaceElevatorPart_4_C","Check engine recipe")
        local function port(o,name)
            for _,e in ipairs(o:K2_GetComponentsByClass(StaticFindObject("/Script/FactoryGame.FGFactoryConnectionComponent")))do
                local c=e:get()
                if valid(c) and id(c)==name then return c end
            end
            error("Check engine socket")
        end
        local out=port(src,"Output0")
        assert(out:IsConnected() and id(out:GetConnection():GetOwner())=="Build_ConveyorBeltMk1_C_"..pt[4]
            and not port(dst,"Input0"):IsConnected() and not port(dst,"Output1"):IsConnected(),"Engine route changed")
        local a,b=src:GetOutputInventory(),dst:GetStorageInventory()
        assert(valid(a) and valid(b) and not a:IsLocked() and not b:IsLocked()
            and a:GetSizeLinear()==2 and not valid(a:GetItemClassAtIndex(1)) and b:GetSizeLinear()==24,"Engine inventory unavailable")
        local code="Desc_SpaceElevatorPart_4_C"
        local item=a:GetItemClassAtIndex(0)
        local slot,stored=nil,0
        for i=0,23 do
            local other=b:GetItemClassAtIndex(i)
            if valid(other) then
                assert(id(other)==code,"Engine staging mixed")
                stored=b:GetNumItems(other)
            elseif not slot then slot=i end
        end
        local n=0
        if valid(item) then
            assert(id(item)==code,"Wrong product")
            n=a:GetNumItems(item)
        end
        local r={source=id(src),destination=id(dst),item=code,before=stored,slot=slot,quantity=n,
            current=src:GetCurrentPotential(),pending=src:GetPendingPotential()}
        if not p.commit then return r end
        assert(p.before==stored and p.expected==n and p.slot==slot and slot and stored+n<=625
            and (n==50 or (n==25 and stored==600)) and b:IsItemAllowed(item,slot),"Engine lot changed")
        if p.command=="half" then
            assert(r.pending==1 and r.current==1 and n==50 and stored<=50,"Initial engine setting only")
            src:SetPendingPotential(.5)
            r.requested=src:GetPendingPotential()
            assert(r.requested==.5,"Clock rejected")
        else
            assert(p.command=="stage" and r.pending==.5 and (r.current==.5 or
                (stored<=50 and r.current==1)),"Check engine clock")
            local lib=StaticFindObject("/Script/FactoryGame.Default__FGInventoryLibrary")
            assert(lib:MoveInventoryItem(a,0,b,slot),"Engine dispatch declined")
            r.moved=b:GetNumItems(item)-stored
            assert(r.moved==n and a:GetNumItems(item)==0,"Reconcile engine cargo")
        end
        return r
    end
    if op=="w1_supply" then
        local pipe="Desc_SteelPipe_C"
        local wiring="Desc_SpaceElevatorPart_3_C"
        assert(p.session=="test" and (p.item==pipe or p.item==wiring) and pawn:HasAuthority())
        local function get(name,x,y,z)
            local obj=only(assert(name:match("^(Build_[%w_]+_C)_%d+$")),name)
            assert(dist(pos(obj),{x=x,y=y,z=z})<2,"W1 position changed")
            return obj
        end
        local function mat(inv,code)
            assert(valid(inv) and not inv:IsLocked(),"Check W1 inventory")
            for k=0,inv:GetSizeLinear()-1 do
                local t=inv:GetItemClassAtIndex(k)
                if valid(t) and id(t)==code then return inv:GetNumItems(t),t end
            end
            return 0
        end
        local feed=p.item==pipe
        local a,b,src,dst,cap
        if feed then
            a=get("Build_ConstructorMk1_C_2147106556",58719,-98125,10143)
            b=get("Build_StorageContainerMk2_C_2146108171",157150,12050,16800)
            local original=get("Build_AssemblerMk1_C_2147122833",58677,-99329,10996)
            local current=get("Build_AssemblerMk1_C_2146108273",156950,7400,16800)
            assert(original:HasPower() and current:HasPower() and a:HasPower(),"Check W1 pipe feeders")
            if mat(original:GetInputInventory(),pipe)<120 or mat(a:GetInputInventory(),"Desc_SteelIngot_C")<50
                or mat(current:GetInputInventory(),pipe)>140 then return {wait="pipe reserve"} end
            src,dst,cap=a:GetOutputInventory(),b:GetStorageInventory(),200
            if not dst:IsEmpty() then return {wait="ST-102 loaded"} end
        else
            a=get("Build_StorageContainerMk2_C_2146108170",157150,12950,16800)
            b=get("Build_ManufacturerMk1_C_2147395437",65802,-92663,11140)
            local recipe=b:GetCurrentRecipe()
            assert(b:HasPower() and valid(recipe) and id(recipe)=="Recipe_SpaceElevatorPart_5_C","Check control unit line")
            src,dst,cap=a:GetStorageInventory(),b:GetInputInventory(),50
        end
        local n,t=mat(src,p.item)
        local before=mat(dst,p.item)
        if n<(feed and 196 or 1) or not feed and (before>=10 or n+before<5) then return {wait="lot"} end
        local slot=src:GetFullestStackIndex()
        assert(slot>=0 and slot<src:GetSizeLinear() and id(src:GetItemClassAtIndex(slot))==p.item,"Check W1 stock")
        local original=src.mInventoryStacks[slot+1].NumItems
        assert(original>0 and original<=cap and original<=n,"Check W1 stack")
        local count=original
        if not feed then
            -- Keep the excess at ST-103. A residual 1..4 at the manufacturer
            -- cannot be consumed and a full stack would never fit there.
            count=math.min(original,cap-before)
            if count<original and not src:CanSplitStackAtIdx(slot) then return {wait="space"} end
        end
        if count+before>cap then return {wait="space"} end
        assert(count>0 and dst:IsItemAllowed(t,0),"Check W1 destination")
        local other=dst:GetItemClassAtIndex(0)
        assert(not valid(other) or id(other)==p.item,"W1 ingredient order changed")
        local r={source=id(a),destination=id(b),item=p.item,before=before,available=n,quantity=count,slot=slot,original=original}
        if p.commit then
            if p.expected~=count or p.before~=before or p.slot~=slot or
                (original~=count and p.original~=original) then
                return {wait="changed lot"}
            end
            if original>count then
                src:SplitStackAtIdx(slot,original-count)
                assert(src:GetNumItems(t)==n and src.mInventoryStacks[slot+1].NumItems==count
                    and id(src:GetItemClassAtIndex(slot))==p.item,"Check W1 remainder")
            end
            local ok=StaticFindObject("/Script/FactoryGame.Default__FGInventoryLibrary"):MoveInventoryItem(src,slot,dst,0)
            r.moved=n-src:GetNumItems(t)
            assert(ok and r.moved==count and dst:GetNumItems(t)==before+count,"Inspect W1 receipt")
        end
        return r
    end
    if op=="e1_supply" then
        -- Never withdraw from the HUB. The source is a single finished stack.
        local acu=p.item=="Desc_SpaceElevatorPart_5_C"
        assert(p.session=="test" and (acu or p.item=="Desc_ComputerSuper_C"),"Check E1 ingredient")
        local code=p.item
        local function get(cls,n)
            return only(cls,cls.."_"..n)
        end
        local ctor="Build_ManufacturerMk1_C"
        local bin="Build_StorageContainerMk2_C"
        local m=get("Build_AssemblerMk1_C","2146587530")
        assert(m:HasPower() and dist(pos(m),{x=73400,y=-68950,z=14000})<1,"Check AS-103")
        local src=get(ctor,acu and "2147395437" or "2147447445")
        local dest=get(bin,acu and "2146587528" or "2146587388")
        local expected=acu and {x=65801.64,y=-92662.65,z=11140.49} or {x=44659.7,y=-85239.15,z=11488.61}
        assert(dist(pos(src),expected)<1 and dist(pos(dest),{x=acu and 75250 or 77150,y=-69150,z=14000})<1,
            "Recheck E1 coordinates")
        local lift="Build_ConveyorLiftMk1_C"
        local first=get(lift,acu and "2146587524" or "2146587383")
        local last=get(lift,acu and "2146587523" or "2146587522")
        local chain=first.mConveyorChainActor
        assert(live(chain) and live(last.mConveyorChainActor) and
            chain:GetAddress()==last.mConveyorChainActor:GetAddress() and
            math.abs(chain.mTotalLength-(acu and 10403.33 or 12710.58))<1,"Check E1 belt")
        for i,s in ipairs({{chain.mConnection0,dest,"Output1"},{chain.mConnection1,m,acu and "Input0" or "Input1"}}) do
            local c=s[1]
            assert(valid(c) and c:IsConnected() and id(c:GetConnection())==s[3] and
                c:GetConnection():GetOwner():GetAddress()==s[2]:GetAddress(),"E1 route disconnected")
        end
        if chain.mLeadItemIndex>=0 or chain.mTailItemIndex>=0 then return {wait="in transit"} end
        local a,b,d=src:GetOutputInventory(),dest:GetStorageInventory(),m:GetInputInventory()
        assert(valid(a) and valid(b) and valid(d) and not a:IsLocked() and not b:IsLocked(),"E1 stock locked")
        if not b:IsEmpty() then return {wait="bin loaded"} end
        local slot=a:GetFullestStackIndex()
        if slot<0 then return {wait="empty"} end
        assert(slot<a:GetSizeLinear(),"Invalid source slot")
        local t=a:GetItemClassAtIndex(slot)
        local stacks=a.mInventoryStacks
        assert(valid(t) and id(t)==code and #stacks==a:GetSizeLinear() and b:IsItemAllowed(t,0),"Check E1 source")
        local n=a:GetNumItems(t)
        assert(n==stacks[slot+1].NumItems and n>=1 and n<=50,"Check E1 batch")
        local inputs=d:GetNumItems(t)
        -- Near the order limit inspect the entire outgoing path. A finished
        -- assembly in a lift, at ST-106, or at Input5 is not yet credited.
        local terminal=p.finish~=nil
        local amount=n
        if terminal or p.probe then
            local function clearPath(cls1,k1,cls2,k2,expectedSrc,port1,expectedDst,port2)
                local l=get(cls1,k1)
                local r=get(cls2,k2)
                local c=l.mConveyorChainActor
                assert(live(c) and live(r.mConveyorChainActor) and c:GetAddress()==r.mConveyorChainActor:GetAddress()
                    and c.mConnection0:GetOwner():GetAddress()==l:GetAddress()
                    and c.mConnection1:GetOwner():GetAddress()==r:GetAddress(),"Check final ADS path")
                for _,v in ipairs({{c.mConnection0,expectedSrc,port1},{c.mConnection1,expectedDst,port2}})do
                    local s=v[1]:GetConnection()
                    assert(valid(s) and id(s)==v[3] and s:GetOwner():GetAddress()==v[2]:GetAddress(),"Check ADS socket")
                end
                return c.mLeadItemIndex<0 and c.mTailItemIndex<0
            end
            local outbound=get(bin,"2146587386")
            local dock=get("Build_StorageContainerMk1_C","2146461260")
            local elevator=get("Build_SpaceElevator_C","2147315430")
            local belt="Build_ConveyorBeltMk1_C"
            local free=clearPath(lift,"2146587521",lift,"2146587382",m,"Output0",outbound,"Input0")
            local clear=clearPath(belt,"2146461258",belt,"2146461256",dock,"Output1",elevator,"Input5")
            local empty=m:GetOutputInventory():IsEmpty() and outbound:GetStorageInventory():IsEmpty() and dock:GetStorageInventory():IsEmpty()
            if p.probe then
                assert(not p.commit)
                return {free=free,clear=clear,empty=empty,source=n,inputs=inputs,active=m:IsProducing(),
                    returnable=a:IsItemAllowed(t,slot),rearrange=b:GetCanBeRearranged()}
            end
            if not (free and clear and empty) then return {wait="in transit"} end
            if p.active~=m:IsProducing() or p.held~=inputs then return {wait="changed"} end
            local remaining=num(p.finish,1,30)
            assert(remaining%1==0,"Check outstanding ADS")
            -- AS-103 consumes at completion. The active set is still held.
            amount=remaining*(acu and 2 or 1)-inputs
            if amount<1 or amount>n or amount~=p.request then return {wait="changed"} end
            if amount<n then
                assert(a:IsItemAllowed(t,slot) and b:GetCanBeRearranged() and b:GetSizeLinear()>=2 and
                    b:IsItemAllowed(t,1),"Check E1 split and return")
            end
        end
        -- With five or fewer ADS cycles left, send a smaller finished ACU lot.
        local minimum=acu and inputs>10 and 20 or 10
        if inputs>(acu and 34 or 17) or (not terminal and n<minimum) then return {wait="batch"} end
        if not acu then
            local stock=0
            for _,n in ipairs({"2147267420","2147267419"})do
                stock=stock+get(bin,n):GetStorageInventory():GetNumItems(t)
            end
            -- Feed the working line at 24 minutes left, even during post-milestone replenishment.
            if inputs>12 and stock<50 then return {wait="reserve"} end
        end
        local receipt={quantity=amount,available=n,item=code,source=id(src),destination=id(dest),inputs=inputs}
        if p.commit==true then
            if p.expected~=n or (p.inputs~=nil and p.inputs~=inputs) then
                return {wait="changed",moved=0}
            end
            local lib=StaticFindObject("/Script/FactoryGame.Default__FGInventoryLibrary")
            assert(lib:MoveInventoryItem(a,slot,b,0),"E1 source issue declined")
            if amount<n then
                -- Split in the empty dock and return the remainder to the
                -- source within one game-thread callback, before belts tick.
                local split=pcall(function()
                    assert(b:GetNumItems(t)==n and a:GetNumItems(t)==0 and b:CanSplitStackAtIdx(0))
                    b:SplitStackAtIdx(0,amount)
                    assert(b.mInventoryStacks[1].NumItems==n-amount and b.mInventoryStacks[2].NumItems==amount)
                end)
                assert(lib:MoveInventoryItem(b,0,a,slot),"Review E1 return")
                assert(split,"Check E1 split")
            end
            receipt.moved=n-a:GetNumItems(t)
            assert(receipt.moved==amount and b:GetNumItems(t)==amount,"Review E1 stock receipt")
        end
        return receipt
    end
    if op=="phase4_lot" then
        -- One real stack or partial stack into a dedicated input bin. All positions
        -- and lift endpoints are from the installed T1, T2 and C7 assemblies.
        local routes={
            T1cool={"CoolingSystem","2145915062","2147442583","2147442578",73150,80800,100,100},
            T1motor={"Motor","2147267363","2147442582","2147442577",73850,80800,700,50},
            T1radio={"ModularFrameLightweight","2146645565","2147442581","2147442576",74550,80800,30,50},
            T1rubber={"Rubber","2147267616","2147442580","2147442575",75250,80800,800,200},
            T2cool={"CoolingSystem","2145915062","2147123310","2147123305",73150,74200,160,100},
            T2frame={"ModularFrameFused","2146934603","2147123309","2147123304",73850,74200,75,50},
            T2engine={"SpaceElevatorPart_4","2147417352","2147123308","2147123303",74550,74200,0,50},
            T2turbo={"MotorLightweight","2147442579","2147123307","2147123302",75250,74200,0,50},
            C7frame={"ModularFrameFused","2146934603","2146979626","2146979624",141300,9250,50,50},
            C7radio={"ModularFrameLightweight","2146645565","2146979625","2146979622",142000,9250,50,50}
        }
        local spec=assert(routes[p.route],"Unknown material lane")
        local item="Desc_"..spec[1].."_C"
        assert(p.session=="test" and pawn:HasAuthority() and p.item==item,"Check Phase 4 issue")
        local function bin(t,suffix)
            local cls="Build_StorageContainerMk"..t.."_C"
            local box=only(cls,cls.."_"..suffix)
            local inv=box:GetStorageInventory()
            assert(valid(inv) and not inv:IsLocked() and inv:GetSizeLinear()==24*t,"Check storage")
            return box,inv
        end
        local src,a=bin(p.route=="T2engine" and 1 or 2,spec[2])
        local dst,b=bin(2,spec[3])
        assert(id(src)==p.source and id(dst)==p.target and
            dist(pos(dst),{x=spec[5],y=spec[6],z=spec[6]==9250 and 17600 or 16000})<1,"Check bin identities")
        local linked=false
        for _,e in ipairs(dst:K2_GetComponentsByClass(StaticFindObject("/Script/FactoryGame.FGFactoryConnectionComponent"))) do
            local c=e:get()
            if valid(c) and c:IsConnected() then
                assert(id(c)=="Output1" and id(c:GetConnection():GetOwner())=="Build_ConveyorLiftMk1_C_"..spec[4],"Check dock lift")
                linked=true
            end
        end
        assert(linked,"Check dock outlet")
        local slot=a:GetFullestStackIndex()
        if slot<0 then return {wait=true} end
        local t=a:GetItemClassAtIndex(slot)
        assert(valid(t) and id(t)==item and slot<a:GetSizeLinear(),"Check material")
        local dest
        for j=0,b:GetSizeLinear()-1 do
            local k=b:GetItemClassAtIndex(j)
            if valid(k) then assert(id(k)==item,"Mixed intake")
            elseif not dest and b:IsItemAllowed(t,j) then dest=j end
        end
        local qty=num(p.quantity,1,spec[8])
        local x,y,stack=a:GetNumItems(t),b:GetNumItems(t),a.mInventoryStacks[slot+1].NumItems
        assert(qty%1==0 and dest and y+qty<=2*spec[8],"Check input buffer")
        if x-qty<spec[7] or stack<qty or (stack>qty and not a:CanSplitStackAtIdx(slot)) then return {wait=true} end
        local result={slot=slot,source=x,buffer=y,quantity=qty}
        if p.commit==true then
            if p.slot~=slot or p.expected~=x or y>p.buffer then return {wait=true} end
            if stack>qty then
                a:SplitStackAtIdx(slot,stack-qty)
                assert(a:GetNumItems(t)==x and a.mInventoryStacks[slot+1].NumItems==qty
                    and id(a:GetItemClassAtIndex(slot))==item,"Inspect split")
            end
            local ok=StaticFindObject("/Script/FactoryGame.Default__FGInventoryLibrary"):MoveInventoryItem(a,slot,b,dest)
            assert(ok and a:GetNumItems(t)==x-qty and b:GetNumItems(t)==y+qty,"Inspect shipment")
            result.moved=qty
        end
        return result
    end
    if op=="e1_dispatch" then
        -- Only one finished stack goes to the empty Input5 conveyor buffer.
        -- The elevator counts items itself. Never write phase or delivery state.
        local spec=assert(({
            Desc_SpaceElevatorPart_6_C={"2146587385",79650,-69150,14000,500},
            Desc_SpaceElevatorPart_7_C={"2146587386",78950,-69150,14000,500},
            Desc_SpaceElevatorPart_8_C={"2147123306",76150,74200,16000,250},
            Desc_SpaceElevatorPart_9_C={"2146892724",143000,16800,17600,100},
        })[p.item],"Phase 4 products only")
        assert(p.session=="test" and pawn:HasAuthority(),"Check freight world")
        local count=num(p.quantity,1,50)
        assert(count%1==0 and num(p.remaining,count,spec[5])>=count,"Check Phase 4 balance")
        local source=only("Build_StorageContainerMk2_C","Build_StorageContainerMk2_C_"..spec[1])
        local dock=only("Build_StorageContainerMk1_C","Build_StorageContainerMk1_C_2146461260")
        local elevator=only("Build_SpaceElevator_C","Build_SpaceElevator_C_2147315430")
        local first=only("Build_ConveyorBeltMk1_C","Build_ConveyorBeltMk1_C_2146461258")
        local last=only("Build_ConveyorBeltMk1_C","Build_ConveyorBeltMk1_C_2146461256")
        assert(dist(pos(source),{x=spec[2],y=spec[3],z=spec[4]})<1 and
            dist(pos(dock),{x=70657.576,y=-93400,z=10400})<1,"Check cargo terminals")
        local function port(v,k)
            for _,entry in ipairs(v:K2_GetComponentsByClass(StaticFindObject("/Script/FactoryGame.FGFactoryConnectionComponent")))do
                local c=entry:get()
                if valid(c) and id(c)==k then return c end
            end
            error("Dock socket missing")
        end
        local chain=first.mConveyorChainActor
        local from,to=port(dock,"Output1"),port(elevator,"Input5")
        assert(live(chain) and math.abs(chain.mTotalLength-1669.54)<1 and
            chain.mLeadItemIndex<0 and chain.mTailItemIndex<0 and
            from:IsConnected() and to:IsConnected() and
            from:GetConnection():GetAddress()==chain.mConnection0:GetAddress() and
            to:GetConnection():GetAddress()==chain.mConnection1:GetAddress() and
            id(to:GetConnection():GetOwner())==id(last) and
            not port(dock,"Input0"):IsConnected(),"Check north conveyor")
        local a,b=source:GetStorageInventory(),dock:GetStorageInventory()
        assert(valid(a) and valid(b) and not a:IsLocked() and not b:IsLocked() and b:IsEmpty(),"Dock busy")
        local index=a:GetFullestStackIndex()
        assert(index>=0 and index<a:GetSizeLinear(),"Check E1 dispatch")
        local product=a:GetItemClassAtIndex(index)
        local stacks=a.mInventoryStacks
        assert(valid(product) and id(product)==p.item and #stacks==a:GetSizeLinear() and
            b:IsItemAllowed(product,0),"E1 cargo changed")
        local before=a:GetNumItems(product)
        -- A new item can enter ST-106/107 after the quote. Explicit zero
        -- movement is only returned before calling the inventory library.
        if stacks[index+1].NumItems~=count or (p.commit==true and before~=p.expected) then
            return {wait="changed",moved=0}
        end
        local receipt={source=before,quantity=count,slot=index}
        if p.commit==true then
            assert(before==p.expected,"E1 inventory changed")
            local ok=StaticFindObject("/Script/FactoryGame.Default__FGInventoryLibrary"):MoveInventoryItem(a,index,b,0)
            receipt.moved=before-a:GetNumItems(product)
            assert(ok and receipt.moved==count and b:GetNumItems(product)==count,"Review E1 cargo")
        end
        return receipt
    end
    if op=="join" then
        local function socket(v,port)
            for _,e in ipairs(v:K2_GetComponentsByClass(StaticFindObject("/Script/FactoryGame.FGFactoryConnectionComponent"))) do
                local c=e:get()
                if valid(c) and id(c)==port then
                    local loc=c:K2_GetComponentLocation()
                    return c,{x=loc.X,y=loc.Y,z=loc.Z},c:K2_GetComponentRotation().Yaw
                end
            end
            error("Unknown port")
        end
        -- Already placed, paid pieces only. Close machine-to-belt sockets
        -- at a surveyed joint. Never splice two running conveyor chains.
        local output,input,send,receive,stake
        if p.joint=="hm-relief" then
            assert(p.session=="test","Only HM-1")
            output=only("Build_ConveyorBeltMk4_C","Build_ConveyorBeltMk4_C_2147267440")
            input=only("Build_ConveyorAttachmentMerger_C","Build_ConveyorAttachmentMerger_C_2146749156")
            local sink=only("Build_ResourceSink_C","Build_ResourceSink_C_2146749158")
            local stub=only("Build_ConveyorBeltMk4_C","Build_ConveyorBeltMk4_C_2146749155")
            local function linked(a,k,b)
                local c=socket(a,k)
                return c:IsConnected() and c:GetConnection():GetOwner():GetAddress()==b:GetAddress()
            end
            assert(linked(output,"ConveyorAny0",only("Build_ConveyorAttachmentSplitterSmart_C","Build_ConveyorAttachmentSplitterSmart_C_2147267451")),"Check HM-1 overflow")
            assert(linked(input,"Output1",stub) and linked(sink,"Input0",stub) and sink:HasPower(),"Check central Sink")
            send,receive,stake="ConveyorAny1","Input1",{x=103150,y=-78200,z=16500}
        elseif p.joint=="c8-dispatch" or p.joint=="c8-cubes" or p.joint=="c8-powder" or
                p.joint=="c8-cubes-start" or p.joint=="c8-powder-start" then
            local m=only("Build_HadronCollider_C","Build_HadronCollider_C_2146913520")
            assert(p.session=="test" and m:HasAuthority() and m:HasPower() and not m:IsProducing()
                and id(m:GetCurrentRecipe())=="Recipe_SpaceElevatorPart_9_C"
                and math.abs(m:GetPendingPotential()-.30)<.0001,"Check C8 startup")
            local function belt(n)return only("Build_ConveyorBeltMk1_C","Build_ConveyorBeltMk1_C_"..n) end
            local function box(n)return only("Build_StorageContainerMk2_C","Build_StorageContainerMk2_C_"..n) end
            local function linked(a,k,b)
                local c=socket(a,k)
                return c:IsConnected() and c:GetConnection():GetOwner():GetAddress()==b:GetAddress()
            end
            local dispatch=belt("2146892723")
            local product=box("2146892724")
            assert(linked(dispatch,"ConveyorAny1",product) and product:GetStorageInventory():IsEmpty(),"Check C8 output")
            local first,last,length=dispatch,dispatch,490
            if p.joint=="c8-dispatch" then
                output,input,send,receive,stake=m,dispatch,"Output0","ConveyorAny0",{x=143000,y=15910,z=17700}
            else
                assert(linked(m,"Output0",dispatch),"Connect dispatch first")
                local powder=p.joint:find("powder",1,true)
                local spec=powder and {"2146890239","2146890237",11528.41,"2147230557","Desc_CopperDust_C",
                    "Input0",143200,147050,5850} or {"2146890236","2146890236",4106.70,"2146979558",
                    "Desc_PressureConversionCube_C","Input1",142800,143150,9650}
                first,last,length=belt(spec[1]),belt(spec[2]),spec[3]
                if p.joint:find("start",1,true) then
                    assert(linked(last,"ConveyorAny1",m),"Connect accelerator inlet first")
                    local src=box(spec[4])
                    local inv=src:GetStorageInventory()
                    local cls
                    for i=0,inv:GetSizeLinear()-1 do
                        local item=inv:GetItemClassAtIndex(i)
                        if valid(item) then assert(id(item)==spec[5],"Mixed C8 source");cls=item end
                    end
                    assert(valid(cls) and inv:GetNumItems(cls)>=(powder and 1200 or 1),"Check startup batch")
                    assert(p.release==spec[5],"Confirm source material")
                    output,input,send,receive,stake=src,first,"Output1","ConveyorAny0",{x=spec[8],y=spec[9],z=17700}
                else
                    output,input,send,receive,stake=last,m,"ConveyorAny1",spec[6],{x=spec[7],y=13700,z=17700}
                end
            end
            local chain=first.mConveyorChainActor
            assert(live(chain) and math.abs(chain.mTotalLength-length)<1
                and chain.mConnection0:GetAddress()==socket(first,"ConveyorAny0"):GetAddress()
                and chain.mConnection1:GetAddress()==socket(last,"ConveyorAny1"):GetAddress()
                and chain.mLeadItemIndex<0 and chain.mTailItemIndex<0,"Check empty C8 conveyor")
        elseif p.joint=="c6-load" or p.joint=="c6-source" then
            local mine=only("Build_MinerMk2_C","Build_MinerMk2_C_2147257462")
            local dock=only("Build_StorageContainerMk2_C","Build_StorageContainerMk2_C_2147230558")
            local first=only("Build_ConveyorBeltMk3_C","Build_ConveyorBeltMk3_C_2147205790")
            local last=only("Build_ConveyorBeltMk3_C","Build_ConveyorBeltMk3_C_2147205780")
            local chain=first.mConveyorChainActor
            assert(p.session=="test" and live(chain) and math.abs(chain.mTotalLength-25632.13)<1
                and chain.mConnection0:GetAddress()==socket(first,"ConveyorAny0"):GetAddress()
                and chain.mConnection1:GetAddress()==socket(last,"ConveyorAny1"):GetAddress()
                and chain.mLeadItemIndex<0 and chain.mTailItemIndex<0,"Check empty C6 conveyor")
            local outlet=socket(dock,"Output1")
            assert(dock:GetStorageInventory():IsEmpty() and outlet:IsConnected()
                and id(outlet:GetConnection():GetOwner())=="Build_ConveyorLiftMk3_C_2147230555","Check C6 dock")
            if p.joint=="c6-load" then
                output,input,send,receive,stake=last,dock,"ConveyorAny1","Input0",{x=146150,y=5050,z=17700}
            else
                local inlet=socket(dock,"Input0")
                assert(inlet:IsConnected() and inlet:GetConnection():GetAddress()==chain.mConnection1:GetAddress(),"Connect dock first")
                local ore=mine:GetOutputInventory():GetItemClassAtIndex(0)
                assert(mine:HasPower() and valid(ore) and id(ore)=="Desc_OreCopper_C","Verify copper ore first")
                output,input,send,receive,stake=mine,first,"Output0","ConveyorAny0",{x=156937.734375,y=14877.821289,z=15487.7798}
            end
        elseif p.joint=="c5-load" or p.joint=="c5-source" then
            local mine=only("Build_MinerMk1_C","Build_MinerMk1_C_2147407095")
            local dock=only("Build_StorageContainerMk2_C","Build_StorageContainerMk2_C_2147379980")
            local first=only("Build_ConveyorBeltMk3_C","Build_ConveyorBeltMk3_C_2147359984")
            local last=only("Build_ConveyorBeltMk3_C","Build_ConveyorBeltMk3_C_2147359977")
            local chain=first.mConveyorChainActor
            assert(p.session=="test" and live(chain) and math.abs(chain.mTotalLength-20153.53)<1
                and chain.mConnection0:GetAddress()==socket(first,"ConveyorAny0"):GetAddress()
                and chain.mConnection1:GetAddress()==socket(last,"ConveyorAny1"):GetAddress()
                and chain.mLeadItemIndex<0 and chain.mTailItemIndex<0,"Check empty C5 conveyor")
            local outlet=socket(dock,"Output1")
            assert(dock:GetStorageInventory():IsEmpty() and outlet:IsConnected()
                and id(outlet:GetConnection():GetOwner())=="Build_ConveyorLiftMk3_C_2147379978","Check C5 dock")
            if p.joint=="c5-load" then
                output,input,send,receive,stake=last,dock,"ConveyorAny1","Input0",{x=150750,y=-8950,z=18900}
            else
                local inlet=socket(dock,"Input0")
                assert(inlet:IsConnected() and inlet:GetConnection():GetAddress()==chain.mConnection1:GetAddress(),"Connect dock first")
                local ore=mine:GetOutputInventory():GetItemClassAtIndex(0)
                assert(mine:HasPower() and valid(ore) and id(ore)=="Desc_OreCopper_C","Verify copper ore first")
                output,input,send,receive,stake=mine,first,"Output0","ConveyorAny0",{x=149936.703,y=3886.471,z=15610.439}
            end
        elseif p.joint=="c3-load" or p.joint=="c3-source" then
            local mine=only("Build_MinerMk1_C","Build_MinerMk1_C_2147142345")
            local dock=only("Build_StorageContainerMk2_C","Build_StorageContainerMk2_C_2147112480")
            local first=only("Build_ConveyorBeltMk3_C","Build_ConveyorBeltMk3_C_2147056509")
            local last=only("Build_ConveyorBeltMk3_C","Build_ConveyorBeltMk3_C_2147056507")
            local chain=first.mConveyorChainActor
            assert(p.session=="test" and live(chain) and math.abs(chain.mTotalLength-7993.81)<1
                and chain.mConnection0:GetAddress()==socket(first,"ConveyorAny0"):GetAddress()
                and chain.mConnection1:GetAddress()==socket(last,"ConveyorAny1"):GetAddress()
                and chain.mLeadItemIndex<0 and chain.mTailItemIndex<0,"Check empty C3 conveyor")
            local outlet=socket(dock,"Output1")
            assert(dock:GetStorageInventory():IsEmpty() and outlet:IsConnected()
                and id(outlet:GetConnection():GetOwner())=="Build_ConveyorLiftMk4_C_2147112475","Check C3 dock")
            if p.joint=="c3-load" then
                output,input,send,receive,stake=last,dock,"ConveyorAny1","Input0",{x=132250,y=-450,z=18900}
            else
                local inlet=socket(dock,"Input0")
                assert(inlet:IsConnected() and inlet:GetConnection():GetAddress()==chain.mConnection1:GetAddress(),"Connect dock first")
                local ore=mine:GetOutputInventory():GetItemClassAtIndex(0)
                assert(mine:HasPower() and valid(ore) and id(ore)=="Desc_OreIron_C","Verify iron ore first")
                output,input,send,receive,stake=mine,first,"Output0","ConveyorAny0",{x=128572.929,y=995.297,z=15705.254}
            end
        elseif p.joint=="w1-load" or p.joint=="w1-source" then
            local mine=only("Build_MinerMk2_C","Build_MinerMk2_C_2146166277")
            local dock=only("Build_StorageContainerMk2_C","Build_StorageContainerMk2_C_2146108172")
            local first=only("Build_ConveyorBeltMk3_C","Build_ConveyorBeltMk3_C_2146084695")
            local last=only("Build_ConveyorBeltMk3_C","Build_ConveyorBeltMk3_C_2146084689")
            local chain=first.mConveyorChainActor
            assert(p.session=="test" and live(chain) and math.abs(chain.mTotalLength-17610.54)<1
                and chain.mConnection0:GetAddress()==socket(first,"ConveyorAny0"):GetAddress()
                and chain.mConnection1:GetAddress()==socket(last,"ConveyorAny1"):GetAddress()
                and chain.mLeadItemIndex<0 and chain.mTailItemIndex<0,"Check empty W1 conveyor")
            local outlet=socket(dock,"Output1")
            local ore=mine:GetOutputInventory():GetItemClassAtIndex(0)
            assert(mine:HasPower() and valid(ore) and id(ore)=="Desc_OreCopper_C" and dock:GetStorageInventory():IsEmpty()
                and outlet:IsConnected() and id(outlet:GetConnection():GetOwner())=="Build_ConveyorLiftMk4_C_2146108168",
                "Check W1 mine and ST-101")
            if p.joint=="w1-load" then
                output,input,send,receive,stake=last,dock,"ConveyorAny1","Input0",{x=157550,y=11350,z=16900}
            else
                local inlet=socket(dock,"Input0")
                assert(inlet:IsConnected() and inlet:GetConnection():GetAddress()==chain.mConnection1:GetAddress(),"Connect ST-101 first")
                output,input,send,receive,stake=mine,first,"Output0","ConveyorAny0",{x=151848.422,y=5227.091,z=15268.271}
            end
        elseif p.joint=="cu-load" or p.joint=="cu-source" then
            local dock=only("Build_TrainDockingStation_C","Build_TrainDockingStation_C_2147179696")
            local split=only("Build_ConveyorAttachmentSplitter_C","Build_ConveyorAttachmentSplitter_C_2146800535")
            local a=only("Build_ConveyorBeltMk1_C","Build_ConveyorBeltMk1_C_2147074008")
            local z=only("Build_ConveyorBeltMk1_C","Build_ConveyorBeltMk1_C_2147073906")
            local chain=a.mConveyorChainActor
            assert(live(chain) and math.abs(chain.mTotalLength-60184.34)<1 and
               chain.mConnection0:GetAddress()==socket(a,"ConveyorAny0"):GetAddress() and
               chain.mConnection1:GetAddress()==socket(z,"ConveyorAny1"):GetAddress(),"Copper conveyor changed")
            assert(dock:GetIsInLoadMode() and not dock:IsLoadUnloading() and dock:GetInventory():IsEmpty(),"Wait for loading bay")
            for port,belt in pairs({Input1="2146797679",Output1="2146799030",Output3="2146799682"}) do
                local c=socket(split,port)
                assert(c:IsConnected() and id(c:GetConnection():GetOwner())=="Build_ConveyorBeltMk1_C_"..belt,"Copper distribution changed")
            end
            if p.joint=="cu-load" then
                output,input,send,receive,stake=z,dock,"ConveyorAny1","Input1",{x=103600,y=-83500,z=15100}
            else
                local endPort=socket(dock,"Input1")
                assert(endPort:IsConnected() and endPort:GetConnection():GetAddress()==chain.mConnection1:GetAddress(),"Check Hamburg loading joint")
                output,input,send,receive,stake=split,a,"Output2","ConveyorAny0",{x=59777.414,y=-96029.148,z=11095.806}
            end
        elseif p.joint=="p1-load" or p.joint=="p1-sheet" or p.joint=="p1-casing" or
           p.joint=="p1-unload" or p.joint=="p1-copper" then
            local function conveyor(first,last,length)
                local function belt(tag)return only("Build_ConveyorBeltMk4_C","Build_ConveyorBeltMk4_C_"..tag) end
                local a,z=belt(first),belt(last)
                local chain=a.mConveyorChainActor
                assert(live(chain) and math.abs(chain.mTotalLength-length)<1,"P1 freight length changed")
                assert(chain.mConnection0:GetAddress()==socket(a,"ConveyorAny0"):GetAddress()
                    and chain.mConnection1:GetAddress()==socket(z,"ConveyorAny1"):GetAddress(),"Wrong P1 freight chain")
                return a,z
            end
            local function storage(tag,item)
                local v=only("Build_StorageContainerMk2_C","Build_StorageContainerMk2_C_"..tag)
                local inv=v:GetStorageInventory()
                assert(valid(inv) and inv:GetSizeLinear()==48 and not inv:IsLocked(),"P1 buffer unavailable")
                for i=0,47 do
                    local t=inv:GetItemClassAtIndex(i)
                    assert(not valid(t) or id(t)==item,"Mixed P1 stock")
                end
                return v
            end
            local unloading=p.joint=="p1-unload" or p.joint=="p1-copper"
            local dock=only("Build_TrainDockingStation_C","Build_TrainDockingStation_C_21471796"..(unloading and "85" or "88"))
            assert(dock:GetIsInLoadMode()~=unloading and not dock:IsLoadUnloading() and dock:GetInventory():IsEmpty(),"Check P1 platform")
            if unloading then
                local a,z=conveyor("2147084171","2147084165",23773.41)
                local box=storage("2147319595","Desc_CopperIngot_C")
                if p.joint=="p1-copper" then
                    output,input,send,receive,stake=z,box,"ConveyorAny1","Input0",{x=138775,y=52750,z=13300}
                else
                    local endPort=socket(box,"Input0")
                    assert(endPort:IsConnected() and endPort:GetConnection():GetAddress()==socket(z,"ConveyorAny1"):GetAddress(),"Check copper destination")
                    output,input,send,receive,stake=dock,a,"Output1","ConveyorAny0",{x=127700,y=56800,z=18820}
                end
            else
                local a,z=conveyor("2147088149","2147088144",16109.20)
                local m=only("Build_ConveyorAttachmentMerger_C","Build_ConveyorAttachmentMerger_C_2147088152")
                local s=conveyor("2147088151","2147088151",2350)
                local c=conveyor("2147088150","2147088150",3539.20)
                for port,belt in pairs({Input1=c,Input2=s,Output1=a}) do
                    local joint=socket(m,port)
                    assert(joint:IsConnected() and joint:GetConnection():GetOwner():GetAddress()==belt:GetAddress(),"Check product merger")
                end
                if p.joint=="p1-load" then
                    output,input,send,receive,stake=z,dock,"ConveyorAny1","Input1",{x=129900,y=56800,z=18820}
                else
                    local loading=socket(dock,"Input1")
                    assert(loading:IsConnected() and loading:GetConnection():GetAddress()==socket(z,"ConveyorAny1"):GetAddress(),"Connect loading platform first")
                    if p.joint=="p1-sheet" then
                        output,input,stake=storage("2147319594","Desc_AluminumPlate_C"),s,{x=139875,y=53550,z=13300}
                    else
                        output,input,stake=storage("2147319493","Desc_AluminumCasing_C"),c,{x=141150,y=53550,z=13300}
                    end
                    send,receive="Output1","ConveyorAny0"
                end
            end
        elseif p.joint=="hm-receipt" or p.joint=="hm-return" then
            local dock=only("Build_TrainDockingStation_C","Build_TrainDockingStation_C_2147179693")
            local bin=only("Build_StorageContainerMk2_C","Build_StorageContainerMk2_C_2147267246")
            local a=only("Build_ConveyorBeltMk4_C","Build_ConveyorBeltMk4_C_2147092898")
            local z=only("Build_ConveyorBeltMk4_C","Build_ConveyorBeltMk4_C_2147092895")
            local chain=a.mConveyorChainActor
            assert(live(chain) and math.abs(chain.mTotalLength-10528.4)<1,"HM-1 receipt length")
            assert(chain.mConnection0:GetAddress()==socket(a,"ConveyorAny0"):GetAddress()
               and chain.mConnection1:GetAddress()==socket(z,"ConveyorAny1"):GetAddress(),"Wrong receipt chain")
            assert(not dock:GetIsInLoadMode() and not dock:IsLoadUnloading() and dock:GetInventory():IsEmpty(),"Clear test freight first")
            assert(socket(bin,"Input1"):IsConnected() and socket(bin,"Output2"):IsConnected(),"Check F1 feed and sorter")
            if p.joint=="hm-receipt" then
                output,input,send,receive,stake=z,bin,"ConveyorAny1","Input0",{x=102400,y=-75600,z=13700}
            else
                local receiving=socket(bin,"Input0")
                assert(receiving:IsConnected() and receiving:GetConnection():GetAddress()==chain.mConnection1:GetAddress(),"Connect sorter first")
                output,input,send,receive,stake=dock,a,"Output1","ConveyorAny0",{x=103600,y=-81300,z=15100}
            end
        elseif p.joint=="coal-trunk" or p.joint=="coal-source" then
            local m=only("Build_ConveyorAttachmentMerger_C","Build_ConveyorAttachmentMerger_C_2147183443")
            local trunk=only("Build_ConveyorBeltMk3_C","Build_ConveyorBeltMk3_C_2147206240")
            local stub=only("Build_ConveyorBeltMk3_C","Build_ConveyorBeltMk3_C_2147183444")
            local chain=trunk.mConveyorChainActor
            assert(live(chain) and math.abs(chain.mTotalLength-58874)<10,"Check L-01 chain")
            assert(valid(chain.mConnection0) and id(chain.mConnection0:GetOwner())==id(trunk),"Check L-01 start")
            assert(valid(chain.mConnection1) and id(chain.mConnection1:GetOwner())=="Build_ConveyorLiftMk1_C_2147319990","Check L-01 end")
            local c=socket(m,"Input1")
            assert(c:IsConnected() and c:GetConnection():GetAddress()==socket(stub,"ConveyorAny1"):GetAddress(),"Check coal inlet")
            if p.joint=="coal-trunk" then
                output,input,send,stake=m,trunk,"Output1",{x=152500,y=74600,z=9933}
            else
                local d=socket(m,"Output1")
                assert(d:IsConnected() and d:GetConnection():GetAddress()==chain.mConnection0:GetAddress(),"Connect L-01 first")
                output=only("Build_MinerMk2_C","Build_MinerMk2_C_2147215988")
                input,send,stake=stub,"Output0",{x=151931.29,y=75310.91,z=9933}
            end
            receive="ConveyorAny0"
        elseif p.joint=="e1-north" then
            assert(p.session=="test","E1 world required")
            local dock=only("Build_StorageContainerMk1_C","Build_StorageContainerMk1_C_2146461260")
            local top=only("Build_ConveyorBeltMk1_C","Build_ConveyorBeltMk1_C_2146461258")
            output=only("Build_ConveyorBeltMk1_C","Build_ConveyorBeltMk1_C_2146461256")
            input=only("Build_SpaceElevator_C","Build_SpaceElevator_C_2147315430")
            local chain=top.mConveyorChainActor
            assert(live(chain) and math.abs(chain.mTotalLength-1669.54)<1 and
                chain.mLeadItemIndex<0 and chain.mTailItemIndex<0 and dock:GetStorageInventory():IsEmpty(),
                "Check north dock before connecting")
            assert(chain.mConnection0:GetAddress()==socket(top,"ConveyorAny0"):GetAddress() and
                chain.mConnection1:GetAddress()==socket(output,"ConveyorAny1"):GetAddress() and
                socket(dock,"Output1"):GetConnection():GetAddress()==chain.mConnection0:GetAddress(),
                "Check elevator delivery path")
            for port,peer in pairs({Input4="Build_ConveyorLiftMk1_C_2147192959",Input6="Build_ConveyorBeltMk1_C_2147192434"}) do
                local c=socket(input,port)
                assert(c:IsConnected() and id(c:GetConnection():GetOwner())==peer,"Legacy elevator line changed")
            end
            send,receive,stake="ConveyorAny1","Input5",{x=70653.946,y=-92252.233,z=9578.262}
        elseif p.joint=="c1-hall" or p.joint=="c1-source" then
            assert(p.session=="test","C1 world required")
            local first=only("Build_ConveyorBeltMk3_C","Build_ConveyorBeltMk3_C_2146494934")
            local last=only("Build_ConveyorBeltMk3_C","Build_ConveyorBeltMk3_C_2146494931")
            local bin=only("Build_StorageContainerMk2_C","Build_StorageContainerMk2_C_2146501865")
            local mine=only("Build_MinerMk2_C","Build_MinerMk2_C_2146529526")
            local chain=first.mConveyorChainActor
            assert(live(chain) and math.abs(chain.mTotalLength-9482.95)<1 and
                chain.mConnection0:GetAddress()==socket(first,"ConveyorAny0"):GetAddress() and
                chain.mConnection1:GetAddress()==socket(last,"ConveyorAny1"):GetAddress(),"Check C1 conveyor")
            local discharge=socket(bin,"Output1")
            assert(discharge:IsConnected() and id(discharge:GetConnection():GetOwner())=="Build_ConveyorLiftMk2_C_2146501863","C1 distribution changed")
            assert(bin:GetStorageInventory():IsEmpty() and not socket(mine,"Output0"):IsConnected(),"C1 receiving bay in use")
            if p.joint=="c1-hall" then
                output,input,send,receive,stake=last,bin,"ConveyorAny1","Input0",{x=83250,y=-71250,z=14500}
            else
                local inlet=socket(bin,"Input0")
                assert(inlet:IsConnected() and inlet:GetConnection():GetAddress()==chain.mConnection1:GetAddress(),"Connect C1 bin first")
                output,input,send,receive,stake=mine,first,"Output0","ConveyorAny0",{x=79670.5,y=-75052.078,z=12323.554}
            end
        elseif p.joint=="quartz-hall" or p.joint=="quartz-source" then
            local receiver=only("Build_ConveyorAttachmentMerger_C","Build_ConveyorAttachmentMerger_C_2147134090")
            local hall=only("Build_ConveyorBeltMk1_C","Build_ConveyorBeltMk1_C_2147319985")
            local trunk=only("Build_ConveyorBeltMk3_C","Build_ConveyorBeltMk3_C_2147134115")
            local chain=trunk.mConveyorChainActor
            assert(live(chain) and math.abs(chain.mTotalLength-112985)<10,"Check L-02 chain")
            assert(valid(chain.mConnection0) and id(chain.mConnection0:GetOwner())==id(trunk),"Check L-02 start")
            local c=socket(receiver,"Input1")
            assert(c:IsConnected() and valid(chain.mConnection1) and c:GetConnection():GetAddress()==chain.mConnection1:GetAddress(),"Check L-02 receiver")
            if p.joint=="quartz-hall" then
                output,input,stake=receiver,hall,{x=124850,y=51800,z=14000}
                send="Output1"
            else
                local discharge=socket(receiver,"Output1")
                local inlet=socket(hall,"ConveyorAny0")
                assert(discharge:IsConnected() and inlet:IsConnected() and discharge:GetConnection():GetAddress()==inlet:GetAddress(),"Connect hall first")
                output=only("Build_MinerMk2_C","Build_MinerMk2_C_2147143546")
                input,stake=trunk,{x=193979.57,y=-4667.69,z=10392.073}
                send="Output0"
            end
            receive="ConveyorAny0"
        elseif p.joint=="bx-hall" or p.joint=="bx-source" then
            local receiver=only("Build_ConveyorAttachmentMerger_C","Build_ConveyorAttachmentMerger_C_2147230238")
            local hall=only("Build_ConveyorBeltMk2_C","Build_ConveyorBeltMk2_C_2147319987")
            local trunk=only("Build_ConveyorBeltMk3_C","Build_ConveyorBeltMk3_C_2147230251")
            local chain=trunk.mConveyorChainActor
            assert(live(chain) and math.abs(chain.mTotalLength-36982)<10,"Check L-03 chain")
            assert(valid(chain.mConnection0) and id(chain.mConnection0:GetOwner())==id(trunk),"Check L-03 start")
            local c=socket(receiver,"Input1")
            assert(c:IsConnected() and valid(chain.mConnection1) and c:GetConnection():GetAddress()==chain.mConnection1:GetAddress(),"Check L-03 receiver")
            if p.joint=="bx-hall" then
                output,input,stake=receiver,hall,{x=124850,y=52200,z=13700}
            else
                local discharge=socket(receiver,"Output1")
                local inlet=socket(hall,"ConveyorAny0")
                assert(discharge:IsConnected() and inlet:IsConnected() and discharge:GetConnection():GetAddress()==inlet:GetAddress(),"Connect hall first")
                output=only("Build_StorageContainerMk1_C","Build_StorageContainerMk1_C_2146664937")
                input,stake=trunk,{x=99690.708,y=50109.740,z=11591.138}
                local inv=output:GetStorageInventory()
                assert(valid(inv) and not inv:IsLocked() and inv:GetSizeLinear()==24,"Check BX buffer")
                for i=0,23 do
                    local item=inv:GetItemClassAtIndex(i)
                    assert(not valid(item) or id(item)=="Desc_OreBauxite_C","Mixed BX buffer")
                end
            end
            send,receive="Output1","ConveyorAny0"
        else
            assert(p.joint==nil and p.belt and p.storage,"Unknown joint")
            output=only("Build_ConveyorBeltMk3_C",p.belt)
            input=only("Build_StorageContainerMk2_C",p.storage)
            send,receive,stake="ConveyorAny1","Input1",{x=102400,y=-75600,z=14100}
        end
        local b,from,r1=socket(output,send)
        local s,to,r2=socket(input,receive)
        assert(dist(from,to)<1 and dist(to,stake)<1 and math.abs((r1-r2)%360-180)<0.1,"Unmatched inlet")
        assert(not b:IsConnected() and not s:IsConnected() and not valid(b:GetConnection()) and not valid(s:GetConnection()),"Occupied port")
        assert(b:GetDirection()==1 and s:GetDirection()==0,"Wrong flow")
        local r={from=from,to=to,gap_cm=dist(from,to)}
        if p.commit==true then
            joinConveyor(b,s)
            r.connected=b:IsConnected() and s:IsConnected() and b:GetConnection():GetAddress()==s:GetAddress() and s:GetConnection():GetAddress()==b:GetAddress()
        end
        return r
    end
    if op=="chain" then
        local class=assert(p.target:match("^(Build_ConveyorBeltMk[1-6]_C)_%d+$"),"Belt required")
        -- Resolve the precise persistent actor on each use. Never retain a
        -- UObject across frames or inspect thousands of unrelated belts.
        local b=StaticFindObject("/Game/FactoryGame/Map/GameLevel01/Persistent_Level.Persistent_Level:PersistentLevel."..p.target)
        if not live(b) or id(b)~=p.target then b=only(class,p.target) end
        local chain=b.mConveyorChainActor
        if not live(chain) then return {belt=p.target} end
        if p.inspect then
            local list=chain.mConveyorChainItems
            local at=chain.mLeadItemIndex
            local out={name=id(chain),slots=#list,lead=at,tail=chain.mTailItemIndex}
            if at>=0 then
                assert(at<#list and #list==chain.mNumItems)
                local first=list[at+1]
                local item=first.Item.ItemClass
                out.item=id(item)
                out.offset=first.Offset
                out.localOffset=first.LocalOffset
                out.last=id(chain.mConnection1:GetOwner())
                local descriptors=only("FGConveyorChainSubsystem").mAllItemDescriptors
                local idx=ctx.state.recoveryIndex
                if idx and idx>=0 and idx<#descriptors and valid(descriptors[idx+1]) and id(descriptors[idx+1])==out.item then
                    out.idx=idx
                elseif not (p.collectOre or p.collectGift) or out.item=="Desc_Gift_C" or out.item=="Desc_OreBauxite_C" then
                    for i,ref in ipairs(descriptors) do
                        if valid(ref) and id(ref)==out.item then out.idx=i-1;break end
                    end
                    ctx.state.recoveryIndex=out.idx
                end
                local ore=p.collectOre and out.item=="Desc_OreBauxite_C"
                local gift=p.collectGift and out.item=="Desc_Gift_C"
                if ore or gift then
                    local permitted=gift and {
                        Build_ConveyorBeltMk3_C_2147031147="Build_AssemblerMk1_C_2147042443",
                        Build_ConveyorBeltMk3_C_2147029961="Build_AssemblerMk1_C_2147040993",
                        Build_ConveyorBeltMk3_C_2147349512="Build_ConveyorAttachmentSplitter_C_2147349515",
                        Build_ConveyorBeltMk3_C_2147349510="Build_ConveyorAttachmentSplitter_C_2147033399"
                    } or {
                        Build_ConveyorBeltMk1_C_2146977033="Build_ConveyorAttachmentSplitter_C_2146977036",
                        Build_ConveyorBeltMk3_C_2147267302="Build_ConveyorAttachmentSplitter_C_2147267305",
                        Build_ConveyorBeltMk1_C_2146962520="Build_AssemblerMk1_C_2147122833",
                        Build_ConveyorBeltMk1_C_2147263543="Build_AssemblerMk1_C_2147279593"
                    }
                    local port=chain.mConnection1
                    assert(out.last==p.target and permitted[p.target] and port:IsConnected())
                    assert(id(port:GetConnection():GetOwner())==permitted[p.target],"Recovery route changed")
                    if out.offset<chain.mTotalLength-600 then out.moving=true;return out end
                    assert(out.idx and out.idx>=0 and out.idx<65535 and out.localOffset>0,"Check outlet")
                    assert(valid(bag) and not bag:IsLocked() and bag:GetSizeLinear()<=256)
                    local free=false
                    for j=0,bag:GetSizeLinear()-1 do
                        if not valid(bag:GetItemClassAtIndex(j)) then free=true;break end
                    end
                    out.before=bag:GetNumItems(item)
                    assert(free and out.before==p.expected and out.before<220,"Check recovery inventory")
                    local remote
                    for _,v in ipairs(FindAllOf("FGConveyorRemoteCallObject") or {}) do
                        if valid(v) and valid(v:GetOuter()) and v:GetOuter():GetAddress()==ctx.pc:GetAddress() then
                            assert(not remote);remote=v
                        end
                    end
                    assert(remote,"No local belt use interface")
                    if p.commit==true then
                        out.after=out.before
                        for n=1,(p.batch==true and 5 or 1) do
                            local front=chain.mLeadItemIndex
                            if front<0 or out.after>=220 then break end
                            assert(front<#list and #list==out.slots)
                            local entry=list[front+1]
                            if entry.Offset<chain.mTotalLength-600 or entry.LocalOffset<=0 or
                                not valid(entry.Item.ItemClass) or id(entry.Item.ItemClass)~=out.item then break end
                            -- The game uses distance from the start of the whole chain.
                            remote:Server_OnUse(b,pawn,entry.Offset,out.idx)
                            local now=bag:GetNumItems(item)
                            assert(now==out.after+1,"Pause and recheck backpack after belt use")
                            out.after=now
                            if chain.mLeadItemIndex==front then break end
                        end
                    end
                end
            end
            return out
        end
        return {name=id(chain),count=chain.mNumItems,length=chain.mTotalLength,lead=chain.mLeadItemIndex,tail=chain.mTailItemIndex,
            first=valid(chain.mConnection0) and chain.mConnection0:GetFullName() or nil,
            last=valid(chain.mConnection1) and chain.mConnection1:GetFullName() or nil}
    end
    if op=="sockets" then
        assert(p.target:match("^Build_[%w_]+_C_%d+$"))
        local v=only(p.target:match("^(Build_[%w_]+_C)_%d+$"),p.target)
        local list={}
        local cs=v:K2_GetComponentsByClass(StaticFindObject("/Script/FactoryGame.FGFactoryConnectionComponent"))
        for _,e in ipairs(cs) do
            local c=e:get()
            if valid(c) then
                local t,r,peer=c:K2_GetComponentLocation(),c:K2_GetComponentRotation(),c:GetConnection()
                list[id(c)]={x=t.X,y=t.Y,z=t.Z,yaw=r.Yaw,direction=c:GetDirection(),connected=c:IsConnected(),
                    peer=valid(peer) and id(peer:GetOwner()) or nil,clearance=c:GetConnectorClearance()}
            end
        end
        return list
    end
    if op=="survey" then
        local q={x=num(p.x,-400000,500000),y=num(p.y,-400000,500000),z=num(p.z,-50000,200000)}
        assert(type(p.class)=="string" and (p.class:match("^Build_[%w_]+_C$") or p.class=="FGBlueprintProxy"),"Expected buildable")
        local rows={}
        for _,v in ipairs(actors(p.class)) do
            local xyz=pos(v)
            if dist(q,xyz)<=num(p.radius,1,100000) then
                rows[#rows+1]={name=id(v),xyz=xyz,yaw=v:K2_GetActorRotation().Yaw}
            end
        end
        return {rows=rows}
    end
    if op=="select" then
        assert(type(p.name)=="string" and p.name:match("^HUB%-[%w%-]+$"),"Warehouse stamp name required")
        local d=only("FGBlueprintSubsystem"):GetBlueprintDescriptorByNameString(p.name)
        assert(valid(d),"Unknown warehouse stamp")
        pawn:HotKeyBlueprint(p.name)
        return {requested=p.name}
    end
    if op=="holo" or op=="align" or op=="stamp" or op=="wire" then
        local gun=pawn:GetBuildGun()
        local result={equipped=pawn:IsBuildGunEquipped(),position=pos(pawn),ground=pawn.CharacterMovement:IsMovingOnGround()}
        local state=gun:GetCurrentState()
        if not valid(state) or not state:IsA("/Script/FactoryGame.FGBuildGunStateBuild") then return result end
        local h=state:GetHologram()
        if not live(h) then return result end
        result.type=id(h)
        if op=="holo" and p.pipePreview then
            result.pipePorts={}
            if h:IsA("/Script/FactoryGame.FGPipeAttachmentHologram") then
                result.attachPhase=h.mBuildStep
                result.rotatesOnPipe=h.mHasPipeRotationBuildStep
                if valid(h.mSnappedPipe) then result.pipeName=id(h.mSnappedPipe) end
            end
            for _,e in ipairs(h:K2_GetComponentsByClass(StaticFindObject("/Script/FactoryGame.FGPipeConnectionComponentBase")))do
                local c=e:get()
                if valid(c) then
                    local loc=c:K2_GetComponentLocation()
                    result.pipePorts[id(c)]={x=loc.X,y=loc.Y,z=loc.Z,yaw=c:K2_GetComponentRotation().Yaw}
                end
            end
        end
        if h:IsA("/Script/FactoryGame.FGSplineHologram") then
            result.phase=h.mBuildStep
            local spline=h.mSplineComponent
            if valid(spline) then
                local n=spline:GetNumberOfSplinePoints()
                result.points=n
                if n>=2 then
                    local first=spline:GetLocationAtSplinePoint(0,1)
                    local last=spline:GetLocationAtSplinePoint(n-1,1)
                    result.first={x=first.X,y=first.Y,z=first.Z}
                    result.last={x=last.X,y=last.Y,z=last.Z}
                    if op=="holo" and p.pipePreview and p.pipeTrace then
                        -- Sample the actual proposed curve before accepting a
                        -- pipe that passes close to a floor or an existing line.
                        local length=spline:GetSplineLength()
                        result.length=length
                        result.trace={}
                        local steps=math.max(1,math.min(120,math.ceil(length/50)))
                        for j=0,steps do
                            local point=spline:GetLocationAtDistanceAlongSpline(j*length/steps,1)
                            result.trace[j+1]={x=point.X,y=point.Y,z=point.Z}
                        end
                    end
                end
            end
        elseif h:IsA("/Script/FactoryGame.FGBlueprintHologram") then
            result.name=h.mBlueprintDescName:ToString()
            local accessPreview=p.access and (result.name=="HUB-Propulsion-Dock" or result.name=="HUB-Propulsion-Link")
            if p.bounds or (op=="stamp" and (result.name=="HUB-P1-SW-Walk" or result.name=="HUB-P1-East-Walk" or result.name=="HUB-O2B-Process" or result.name=="HUB-P1-C3-Ore" or result.name=="HUB-P1-R3-Works" or result.name=="HUB-P1-C4-Works" or result.name=="HUB-P1-N2-Works" or result.name=="HUB-P1-N2-Stack2")) then
                local bounds={}
                h.mBuildableToNewRoot:ForEach(function(key,ref)
                    local actor,root=key:get(),ref:get()
                    if valid(actor) and valid(root) then
                        local cls=id(actor:GetClass())
                        local xyz=root:K2_GetComponentLocation()
                        local list=bounds[cls] or {x1=1e8,y1=1e8,z1=1e8,x2=-1e8,y2=-1e8,z2=-1e8,n=0}
                        if p.panels and result.name:match("^HUB%-P4%-%w+%-Windows$") then
                            assert(cls=="Build_Wall_Concrete_8x4_Window_01_C" and list.n<64,"Unexpected glazing payload")
                            result.panels=result.panels or {}
                            table.insert(result.panels,{xyz.X,xyz.Y,xyz.Z})
                        end
                        if accessPreview then
                            result.access=result.access or {}
                            assert(#result.access<128 and cls:match("^Build_[%w_]+_C$"),"Review deck payload")
                            table.insert(result.access,{kind=cls,p={xyz.X,xyz.Y,xyz.Z}})
                        end
                        if p.stair and result.name=="HUB-N3-East-Stair" then
                            result.stair=result.stair or {}
                            assert(#result.stair<32 and (cls=="Build_Beam_C" or cls:match("^Build_Catwalk%w+_C$")),
                                "Unexpected access stair payload")
                            table.insert(result.stair,{kind=cls,p={xyz.X,xyz.Y,xyz.Z}})
                        end
                        list.n=list.n+1
                        list.x1=math.min(list.x1,xyz.X);list.x2=math.max(list.x2,xyz.X)
                        list.y1=math.min(list.y1,xyz.Y);list.y2=math.max(list.y2,xyz.Y)
                        list.z1=math.min(list.z1,xyz.Z);list.z2=math.max(list.z2,xyz.Z)
                        bounds[cls]=list
                    end
                end)
                result.bounds=bounds
            end
            if valid(h.mBlueprintDescriptor) then
                result.unlocked=h.mBlueprintDescriptor:GetRecipeRequirementsAreMet()
                if accessPreview or (p.stair and result.name=="HUB-N3-East-Stair") then
                    local cost={}
                    h.mBlueprintDescriptor:GetBlueprintCost(cost)
                    result.cost={}
                    for _,v in ipairs(cost) do
                        local t=v:get()
                        assert(valid(t.ItemClass) and t.Amount>0)
                        result.cost[id(t.ItemClass)]=t.Amount
                    end
                end
            end
        elseif h:IsA("/Script/FactoryGame.FGWireHologram") then
            local snap=h.mActiveSnapConnection
            if valid(snap) and valid(snap:GetOwner()) then
                result.snap=id(snap:GetOwner())
                result.free=snap:GetNumFreeConnections()
            end
            result.phase=h.mCurrentConnection
        end
        if op=="align" or op=="stamp" then
            assert(result.name==p.name and result.type==p.actor and p.name:match("^HUB%-[%w%-]+$"), "Different hologram")
            if op=="align" then
                if p.scroll then
                    state:Scroll(num(p.scroll,-18,18))
                elseif p.lock~=nil then
                    h:LockHologramPosition(p.lock==true)
                else
                    assert(h:IsHologramLocked(),"Lock the preview first")
                    local remote=p.name:match("^HUB%-L2%-") or p.name:match("^HUB%-P1%-")
                    local limit=remote and 220000 or 50000
                    local delta={X=num(p.dx,-limit,limit),Y=num(p.dy,-limit,limit),Z=num(p.dz,-12000,12000)}
                    h:SetNudgeOffset(delta)
                end
            end
        end
        result.locked=h:IsHologramLocked()
        result.can_lock=h:CanLockHologram()
        result.loc=pos(h)
        result.yaw=h:K2_GetActorRotation().Yaw
        local offset=h:GetNudgeOffset()
        local origin=h:GetHologramLockLocation()
        result.offset={x=offset.X,y=offset.Y,z=offset.Z}
        result.anchor={x=origin.X,y=origin.Y,z=origin.Z}
        result.step=h:GetRotationStep()
        result.ok=h:CanConstruct()
        local reasons={}
        h:GetConstructDisqualifiers(reasons)
        result.reasons={}
        for _,r in ipairs(reasons) do table.insert(result.reasons,id(r:get())) end
        if op=="wire" then
            assert(result.phase==p.phase and p.actor==result.type and result.ok,"Wire preview changed")
            local function owner(name)
                return only(assert(name:match("^(Build_[%w_]+_C)_%d+$")),name)
            end
            local v=owner(p.target)
            local connector
            for _,entry in ipairs(v:K2_GetComponentsByClass(StaticFindObject("/Script/FactoryGame.FGPowerConnectionComponent")))do
                local c=entry:get()
                if valid(c) and c:GetNumFreeConnections()>0 and (not p.port or id(c)==p.port) then
                    assert(not connector,"Specify power port")
                    connector=c
                end
            end
            assert(valid(connector) and connector:GetNumFreeConnections()>0,"Occupied pole")
            local top=connector:K2_GetComponentLocation()
            local point={x=top.X,y=top.Y,z=top.Z}
            result.end_position=point
            if p.commit==true then
                assert(dist(point,result.loc)<3 and (p.phase==0 or p.phase==1),"Line is not snapped to the requested pole")
                if p.phase==1 then
                    assert(ctx.state.whWireSource==p.source and p.source~=p.target,"Wire source changed")
                    local limit=9600
                    if p.span=="G6" then
                        -- Surveyed cliff crossing. Only the two upper terminals
                        -- qualify, including the 106 m change in elevation.
                        local a=ctx.state.whWirePoint
                        assert(p.session=="test" and a and p.source:match("^Build_PowerTower_C_%d+$")
                            and p.target:match("^Build_PowerTower_C_%d+$")
                            and id(connector)=="PowerTowerConnection" and ctx.state.whWirePort==id(connector)
                            and dist(a,{x=182414,y=26000,z=11706})<60
                            and dist(point,{x=198400,y=33600,z=1119})<60,
                            "Check upper terminals at G6")
                        limit=20700
                    elseif p.span=="N1" or p.span=="G5" or p.span=="O2B" then
                        -- Only the upper connectors of adjacent surveyed towers.
                        -- The live hologram must also accept the span.
                        local towerIds={["2147309452"]=1,["2147313867"]=2,["2147315747"]=3,["2147317751"]=4,["2147322593"]=5}
                        if p.span=="O2B" then
                            towerIds={["2146145785"]=1,["2146143870"]=2,["2146142541"]=3,
                                ["2146140913"]=4,["2146139375"]=5}
                        elseif p.span=="G5" then
                            towerIds={["2147322593"]=0,["2146732652"]=1,["2146734179"]=2,
                                ["2146735657"]=3,["2146737203"]=4,["2146738797"]=5}
                        end
                        local u=towerIds[p.source:match("^Build_PowerTower_C_(%d+)$")]
                        local v=towerIds[p.target:match("^Build_PowerTower_C_(%d+)$")]
                        assert(p.session=="test" and u and v and math.abs(u-v)==1 and
                            id(connector)=="PowerTowerConnection" and ctx.state.whWirePort==id(connector),
                            "Check surveyed tower span")
                        limit=22500
                    end
                    assert(ctx.state.whWirePoint and dist(ctx.state.whWirePoint,point)<limit,"Span too long")
                    assert(live(owner(p.source)),"Wire source missing")
                end
                state:PrimaryFire()
                state:PrimaryFireRelease()
                ctx.state.whWireSource=p.phase==0 and p.target or nil
                ctx.state.whWirePoint=p.phase==0 and point or nil
                ctx.state.whWirePort=p.phase==0 and id(connector) or nil
                result.dispatched=true
            end
        end
        if op=="stamp" then
            assert(result.locked and result.ok and result.unlocked and p.commit==true,"Placement blocked")
            assert(dist(result.loc,p)<1 and math.abs((result.yaw-p.yaw+180)%360-180)<0.01,"Stamp moved")
            assert(p.name~="HUB-P1-C3-Feed","Retired feed. Existing structure retained.")
            if p.name=="HUB-P1-East-Walk" then
                assert(p.session=="test" and math.abs(result.yaw)<.01,"Check east walkway heading")
                local function match(k,n,x1,x2,y1,y2,z1,z2)
                    local b=result.bounds["Build_"..k.."_C"]
                    assert(b and b.n==n and math.abs(b.x1-x1)<.5 and math.abs(b.x2-x2)<.5
                        and math.abs(b.y1-y1)<.5 and math.abs(b.y2-y2)<.5
                        and math.abs(b.z1-z1)<.5 and math.abs(b.z2-z2)<.5,"East walkway survey "..k)
                end
                match("Foundation_Concrete_8x1",12,138000,146800,59000,59000,14750,14750)
                match("Railing_01",50,137800,147200,58600,59400,14800,14800)
                match("Beam",85,137600,146800,58600,59200,10400,14665)
                match("PillarBase",10,140800,146800,58800,59200,10200,12900)
            end
            if p.name=="HUB-P1-SW-Walk" then
                assert(p.session=="test" and math.abs(result.yaw)<.01,"Check southwest walkway heading")
                local function match(k,n,x1,x2,y1,y2,z1,z2)
                    local b=result.bounds["Build_"..k.."_C"]
                    assert(b and b.n==n and math.abs(b.x1-x1)<.5 and math.abs(b.x2-x2)<.5
                        and math.abs(b.y1-y1)<.5 and math.abs(b.y2-y2)<.5
                        and math.abs(b.z1-z1)<.5 and math.abs(b.z2-z2)<.5,"Southwest walkway survey "..k)
                end
                match("Foundation_Concrete_8x1",6,135600,136400,59200,62400,14750,14750)
                match("Railing_01",26,135200,136600,58800,62800,14800,14800)
                match("Beam",40,135200,136400,58800,62400,10600,14665)
                match("PillarBase",6,135400,135800,59200,62400,10400,12200)
            end
            if p.name=="HUB-O2B-Process" then
                assert(p.session=="test" and math.abs(result.yaw-90)<.01,"O2B rotation")
                local function survey(k,n,x1,x2,y1,y2)
                    local b=result.bounds["Build_"..k.."_C"]
                    assert(b and b.n==n and math.abs(b.x1-x1)<.5 and math.abs(b.x2-x2)<.5 and
                        math.abs(b.y1-y1)<.5 and math.abs(b.y2-y2)<.5 and
                        math.abs(b.z1-1800)<.5 and math.abs(b.z2-1800)<.5,"O2B survey "..k)
                end
                survey("OilRefinery",5,171200,171200,-92050,-85900)
                survey("GeneratorFuel",2,170139.81,170139.81,-83100,-80900)
                survey("StorageContainerMk2",1,171650,171650,-83750,-83750)
                survey("PipeStorageTank",5,172000,172000,-84800,-80900)
                survey("PowerPoleMk1",6,168900,169000,-93050,-80900)
            end
            if p.name=="HUB-P1-C3-Ore" then
                -- Compare the actual hologram roots against both boundary
                -- conditions. The proxy alone can conceal a 1 m translation.
                local belts=result.bounds.Build_ConveyorBeltMk3_C
                local lift=result.bounds.Build_ConveyorLiftMk3_C
                local function close(a,b)return math.abs(a-b)<.5 end
                assert(belts.n==2 and lift.n==1 and close(belts.x1,128572.93) and close(belts.x2,128672.93)
                    and close(belts.y2,995.297) and close(belts.y1,300) and close(belts.z1,15705.254)
                    and close(belts.z2,18900) and close(lift.x1,128672.93) and close(lift.y1,300)
                    and close(lift.z1,15875.254) and math.abs(result.yaw)<.01,"Verify C3 conveyor roots")
            end
            if p.name=="HUB-P1-N2-Stack2" then
                local t=result.bounds.Build_PipeStorageTank_C
                local b=result.bounds.Build_PillarBase_C
                local function near(a,v)return math.abs(a-v)<0.5 end
                assert(p.session=="test" and near(result.yaw,0) and t.n==2 and b.n==4
                    and near(t.x1,87700) and near(t.x2,87700) and near(t.y1,98900) and near(t.y2,98900)
                    and near(t.z1,10300) and near(t.z2,12000) and near(b.y1,98775) and near(b.y2,99200),
                    "Check nitrogen buffer stack")
            end
            if p.name=="HUB-P1-C4-Works" or p.name=="HUB-P1-R3-Works" then
                assert(p.session=="test" and math.abs(result.yaw)<.01,"Check factory yaw")
                local function match(kind,n,x1,x2,y1,y2,z1,z2)
                    local b=result.bounds["Build_"..kind.."_C"]
                    assert(b and b.n==n and math.abs(b.x1-x1)<.5 and math.abs(b.x2-x2)<.5 and
                        math.abs(b.y1-y1)<.5 and math.abs(b.y2-y2)<.5 and
                        math.abs(b.z1-z1)<.5 and math.abs(b.z2-z2)<.5,"Check C4 "..kind)
                end
                if p.name=="HUB-P1-R3-Works" then
                    match("AssemblerMk1",3,72550,75800,-68950,-68950,17600,17600)
                    match("StorageContainerMk2",3,76950,78550,-69150,-69150,17600,17600)
                    match("CatwalkRamp",9,79800,80200,-69600,-68000,15800,17400)
                    match("Foundation_Concrete_8x1",81,68400,78800,-70000,-67600,15750,18750)
                    match("PowerPoleMk1",5,68200,75800,-67700,-67300,15800,17600)
                    match("Wall_Concrete_Gate_8x4",1,79200,79200,-70000,-70000,17600,17600)
                else
                    match("ConstructorMk1",3,58650,60650,-111450,-111450,12800,12800)
                    match("PillarBase",10,58000,63600,-111800,-110600,10700,11900)
                    match("PowerPoleMk1",3,57750,60650,-110100,-110100,12800,12800)
                    match("StorageContainerMk2",2,61950,62850,-111400,-111400,12800,12800)
                end
            end
            if p.name=="HUB-P1-N2-Works" then
                -- The pivot is offset from the deck centre. Validate the actual
                -- well approach and steel bearing locations before payment.
                assert(p.session=="test" and math.abs(math.abs(result.yaw)-180)<.01,"Check N2 yaw")
                local function checkRoot(cls,n,x1,x2,y1,y2,z1,z2)
                    local b=result.bounds["Build_"..cls.."_C"]
                    assert(b and b.n==n and math.abs(b.x1-x1)<.5 and math.abs(b.x2-x2)<.5 and
                        math.abs(b.y1-y1)<.5 and math.abs(b.y2-y2)<.5 and
                        math.abs(b.z1-z1)<.5 and math.abs(b.z2-z2)<.5,"Check N2 "..cls)
                end
                checkRoot("Blender",1,91250,91250,96850,96850,12000,12000)
                checkRoot("PipeStorageTank",2,87600,88200,97450,97450,12000,12000)
                checkRoot("Pipeline",7,87600,92350,95810,97650,12175,12175)
                checkRoot("PillarBase",10,86400,92800,94800,98000,9500,10200)
                checkRoot("PowerPoleMk1",3,86300,93050,94500,94500,12000,12000)
            end
            assert(ctx.state.lastStamp~=p.actor,"Already dispatched")
            local cost={}
            h.mBlueprintDescriptor:GetBlueprintCost(cost)
            assert(#cost>0,"Missing native construction cost")
            local charged={}
            for _,entry in ipairs(cost) do
                local t=entry:get()
                local item=t.ItemClass
                assert(valid(item) and t.Amount>0 and t.Amount==p.cost[id(item)],"Native cost changed")
                assert(bag:GetNumItems(item)>=t.Amount,"Material missing")
                charged[id(item)]=t.Amount
            end
            for k,v in pairs(p.cost) do assert(charged[k]==v,"Incomplete cost data") end
            ctx.state.lastStamp=p.actor
            result.before=inventory(bag)
            state:PrimaryFire()
            state:PrimaryFireRelease()
            result.dispatched=true
        end
        return result
    end
    error("Unknown warehouse operation")
end
