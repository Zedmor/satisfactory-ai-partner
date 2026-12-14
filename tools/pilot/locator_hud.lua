-- Local HUD distance to the active Item locator waypoint, in world metres.
return function(helpers)
    local pc, label, canvas, lastText
    local function valid(v) return v and v:IsValid() end
    local function hide()
        if valid(label) then label:SetVisibility(1) end -- Collapsed
        lastText=nil
    end
    local function update()
        if not valid(pc) then pc=helpers.GetPlayerController() end
        if not valid(pc) or not valid(pc.Pawn) or not valid(pc.MyHUD) then hide(); return end
        local ui=pc.MyHUD.mGameUI
        if not valid(ui) or not valid(ui.Widget_Compass_new) then hide(); return end
        local compass=ui.Widget_Compass_new
        if not compass:IsVisible() then hide(); return end
        local manager=StaticFindObject("/Script/FactoryGame.Default__FGMapManager"):Get(pc)
        if not valid(manager) then hide(); return end
        local target
        local markers=manager.mMapMarkers
        for i=1,#markers do
            local row=markers[i]
            if row.MarkerGUID.A==0x29445A4A and row.CategoryName:ToString()=="Item locator" then
                -- The single-player locator has one active destination.
                if target then hide(); return end
                target=row
            end
        end
        if not target then hide(); return end
        local parent=compass:GetParent()
        if not valid(parent) then hide(); return end
        if not valid(label) or not valid(canvas) or parent:GetAddress()~=canvas:GetAddress() then
            if valid(label) then label:RemoveFromParent() end
            canvas=parent
            label=StaticConstructObject(StaticFindObject("/Script/UMG.TextBlock"),ui.WidgetTree)
            assert(valid(label),"Cannot create waypoint text")
            local slot=canvas:AddChildToCanvas(label)
            slot:SetAnchors({Minimum={X=0.5,Y=0},Maximum={X=0.5,Y=0}})
            slot:SetAlignment({X=0.5,Y=0})
            slot:SetAutoSize(true)
            slot:SetPosition({X=0,Y=math.max(48,compass:GetDesiredSize().Y)+38})
            label:SetRenderScale({X=0.65,Y=0.65})
            label:SetShadowOffset({X=1,Y=1})
            label:SetShadowColorAndOpacity({R=0,G=0,B=0,A=1})
            lastText=nil
        end
        local loc, goal=pc.Pawn:K2_GetActorLocation(),target.Location
        local dx,dy,dz=goal.X-loc.X,goal.Y-loc.Y,goal.Z-loc.Z
        local meters=math.floor(math.sqrt(dx*dx+dy*dy+dz*dz)/100+0.5)
        local text=string.format("%s  ·  %d m",target.Name:ToString(),meters)
        if text~=lastText then
            label:SetText(StaticFindObject("/Script/Engine.Default__KismetTextLibrary"):Conv_StringToText(text))
            label:SetVisibility(3) -- HitTestInvisible
            lastText=text
        end
        return text
    end
    local lastError
    local function tick()
        local ok,result=pcall(update)
        if not ok and lastError~=result then print("[Locator HUD] "..tostring(result).."\n") end
        lastError=not ok and result or nil
    end
    LoopInGameThreadWithDelay(500,tick)
    return update
end
