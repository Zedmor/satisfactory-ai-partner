-- Called on the game thread by the localhost Item locator service.
return function(request, context)
    local p = request.params
    local game = context.helpers.GetGameplayStatics()
    assert(context.valid(context.world) and context.valid(context.pc), "Load the game first")
    assert(game:GetGameState(context.world):GetSessionName():ToString() == p.session, "Game session changed")
    assert(not game:IsGamePaused(context.world), "Resume the game first")
    assert(os.time() <= p.expires, "Marker request expired")
    assert(p.action == "place" or p.action == "remove", "Invalid marker action")
    -- Reserve the prefix for this integration. The suffix identifies a pioneer.
    assert(type(p.id) == "string" and #p.id == 32 and p.id:match("^29445A4A%x+$"), "Invalid locator ID")
    local guid = {}
    for i, key in ipairs({"A", "B", "C", "D"}) do
        guid[key] = tonumber(p.id:sub(i * 8 - 7, i * 8), 16)
    end
    local manager = StaticFindObject("/Script/FactoryGame.Default__FGMapManager"):Get(context.world)
    assert(context.valid(manager) and manager:HasAuthority(), "Map authority unavailable")
    local markers = manager.mMapMarkers
    local exists = false
    for i = 1, #markers do
        local id = markers[i].MarkerGUID
        if id.A == guid.A and id.B == guid.B and id.C == guid.C and id.D == guid.D then
            exists = true
            break
        end
    end
    if p.action == "remove" then
        if exists then manager:Authority_RemoveMapMarkerByID(guid) end
    else
        assert(exists or manager:CanAddNewMapMarker(), "Map marker limit reached")
        local pos = p.location
        for _, k in ipairs({"x","y","z"}) do
            assert(type(pos[k]) == "number" and math.abs(pos[k]) < 10000000, "Invalid destination")
        end
        assert(type(p.label) == "string" and #p.label > 0 and #p.label <= 256, "Invalid marker name")
        manager:Authority_UpdateMapMarker({
            markerGuid=guid, Name=p.label, CategoryName="Item locator", Location={X=pos.x,Y=pos.y,Z=pos.z},
            MapMarkerType=16, IconID=350, Color={R=0.04,G=0.85,B=1,A=1}, Scale=1, CompassViewDistance=4
        })
    end
    return {id=p.id}
end
