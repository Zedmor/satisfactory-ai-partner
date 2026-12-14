-- Agent-local adapter. Reacquire controller/world every call from the running
-- game instance. Retain numeric addresses only, never actors from a prior tick.
return function(h)
    local originalPC,originalWorld=h.GetPlayerController,h.GetWorld
    local pcId,worldId,enabled,checks,fallbacks=nil,nil,false,0,0
    local function resolve()
        local instance=h.GetGameInstance()
        if not (instance and instance:IsValid()) then return end
        local gs=h.GetGameplayStatics()
        local pc=gs:GetPlayerController(instance,0)
        if not (pc and pc:IsValid() and pc:IsLocalPlayerController()) then return end
        local w=pc:GetWorld()
        if not (w and w:IsValid()) then return end
        local current=gs:GetGameInstance(w)
        if not (current and current:IsValid() and current:GetAddress()==instance:GetAddress()) then return end
        return pc,w
    end
    local function validate(pc,w,expectedPC,expectedWorld)
        checks=checks+1
        return pc and w and expectedPC and expectedWorld and expectedPC:IsValid() and expectedWorld:IsValid()
            and pc:GetAddress()==expectedPC:GetAddress() and w:GetAddress()==expectedWorld:GetAddress()
    end
    local function lookup()
        local pc,w=resolve()
        if not pc then return end
        if pc:GetAddress()~=pcId or w:GetAddress()~=worldId then
            -- Original GetWorld dynamically calls h.GetPlayerController.
            -- Derive world from its controller here to avoid recursion.
            local fresh=originalPC()
            if not (fresh and fresh:IsValid() and validate(pc,w,fresh,fresh:GetWorld())) then return end
            pcId,worldId=pc:GetAddress(),w:GetAddress()
        end
        return pc,w
    end
    local function query(world)
        local ok,pc,w=pcall(lookup)
        if ok and pc then
            if world then return w end
            return pc
        end
        pcId,worldId=nil,nil
        fallbacks=fallbacks+1
        if world then return originalWorld() end
        return originalPC()
    end
    return function(command,expectedPC,expectedWorld)
        local elapsed
        if command=="restore" then
            h.GetPlayerController,h.GetWorld=originalPC,originalWorld
            pcId,worldId,enabled=nil,nil,false
        elseif command=="preview" or command=="enable" then
            local start=os.clock()
            local pc,w=resolve()
            elapsed=(os.clock()-start)*1000
            assert(validate(pc,w,expectedPC,expectedWorld),"Local world/controller identity mismatch")
            if command=="enable" then
                pcId,worldId,enabled=pc:GetAddress(),w:GetAddress(),true
                h.GetPlayerController=function() return query(false) end
                h.GetWorld=function() return query(true) end
            end
        else
            assert(command=="status","Unknown context command")
        end
        return {enabled=enabled,checks=checks,fallbacks=fallbacks,lookup_ms=elapsed}
    end
end
