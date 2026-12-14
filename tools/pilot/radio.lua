-- R1 stock calls. Existing single-player logistics only. Move at most
-- one whole stack per poll, from a fixed source to its own input bin.
return function(helpers,scripts,json)
    local state={version=6,status="waiting",loads=0,totals={}}
    local prefix="Build_StorageContainerMk2_C_"
    local sources={
      -- descriptor, R1 bin suffix, X, reorder at, stack, reserve, HM-1 suffix
      {"RawQuartz",5567,81850,60,100,0},
      {"AluminumCasing",5682,79350,90,200,1000,7657},
      {"Cable",5681,80050,48,200,400,7654},
      {"IronPlateReinforced",5566,82550,8,100,50,7460},
      {"Computer",5568,81150,5,50,0,7296}
    }
    local function valid(v)return v and v:IsValid()end
    local function id(v)return v:GetFName():ToString()end
    local function near(v,x,y,z)
        local p=v:K2_GetActorLocation()
        return math.abs(p.X-x)<3 and math.abs(p.Y-y)<3 and math.abs(p.Z-z)<3
    end
    local function inventory(v)return valid(v) and not v:IsLocked()end
    local function check(commit)
        local f=io.open(scripts.."/r1.json","rb")
        if not f then return "unconfigured" end
        local data=f:read(1024);f:close()
        local cfg=json.decode(data)
        if cfg.session~="test" or cfg.hall~="2146645933" then return "unconfigured" end
        if commit and cfg.enabled~=true then return "disabled" end
        local world=helpers.GetWorld()
        local gs=helpers.GetGameplayStatics()
        if not valid(world) or not valid(gs) or gs:IsGamePaused(world) then return "waiting" end
        local pc=helpers.GetPlayerController()
        local pawn=valid(pc) and pc.Pawn
        if not valid(pawn) or not pawn:HasAuthority() then return "waiting" end
        if not pawn:IsA("/Script/FactoryGame.FGCharacterPlayer") and
            not (pawn:IsA("/Script/FactoryGame.FGWheeledVehicle") and pawn:HasActiveDriver()) then
            return "waiting"
        end
        local game=gs:GetGameState(world)
        if not valid(game) or not game:IsA("/Script/FactoryGame.FGGameState") then return "waiting" end
        if game:GetSessionName():ToString()~=cfg.session then return "different world" end
        local cache={}
        local function get(name)
            local cls=assert(name:match("^(Build_[%w_]+_C)_%d+$"))
            if not cache[cls] then
                local map={}
                for _,v in ipairs(helpers.pilotActors and helpers.pilotActors(world,cls) or FindAllOf(cls) or {})do
                    if valid(v) and valid(v:GetWorld()) and v:GetWorld():GetAddress()==world:GetAddress() then map[id(v)]=v end
                end
                cache[cls]=map
            end
            return cache[cls][name]
        end
        local final=get("Build_ManufacturerMk1_C_2146645683")
        if not final or not near(final,77800,-58950,14000) or not final:HasPower() then return "hall offline" end
        local product=get(prefix.."2146645565")
        if not product or not near(product,83450,-59400,14000) then return "dispatch missing" end
        local output=product:GetStorageInventory()
        if not inventory(output) then return "dispatch busy" end
        local target=cfg.batch==250 and 250 or cfg.batch==200 and 200 or 100
        for i=0,output:GetSizeLinear()-1 do
            local t=output:GetItemClassAtIndex(i)
            if valid(t) then
                if id(t)~="Desc_ModularFrameLightweight_C" then return "check dispatch" end
                if output:GetNumItems(t)>=target then return "batch ready" end
                break
            end
        end
        local function surplus(item)
            local total=0
            for _,n in ipairs({"882","883","884"}) do
                local m=get("Build_ConstructorMk1_C_2147319"..n)
                if not m or not m:HasPower() then return false end
                local stock=m:GetInputInventory()
                if not inventory(stock) then return false end
                total=total+stock:GetNumItems(item)
            end
            return total>=90
        end
        state.checks={}
        state.proposal=nil
        local function line(s)
            local code="Desc_"..s[1].."_C"
            local bin=get(prefix.."214664"..s[2])
            if not bin or not near(bin,s[3],-59400,14000) then return "check bin" end
            local dst=bin:GetStorageInventory()
            if not inventory(dst) then return "busy" end
            local slot
            for i=0,dst:GetSizeLinear()-1 do
                local t=dst:GetItemClassAtIndex(i)
                if valid(t) then
                    if id(t)~=code then return "mixed stock" end
                    if dst:GetNumItems(t)>s[4] then return "stocked" end
                elseif not slot then slot=i end
            end
            if not slot then return "full" end
            local src,companion
            if s[7] then
                local v=get(prefix.."214726"..s[7])
                if not v then return "warehouse missing" end
                src=v:GetStorageInventory()
                if s[1]=="Cable" then
                    local other=get(prefix.."2147267655")
                    if not near(v,102300,-79750,14800) or not other or not near(other,102300,-79150,14800) then
                        return "check cable bay"
                    end
                    companion=other:GetStorageInventory()
                    if not inventory(companion) then return "busy" end
                    for i=0,companion:GetSizeLinear()-1 do
                        local t=companion:GetItemClassAtIndex(i)
                        if valid(t) and id(t)~=code then return "mixed cable bay" end
                    end
                end
            else
                local miner=get("Build_MinerMk2_C_2147143546")
                if not miner or not near(miner,193979.57,-5467.69,10292.07) or not miner:HasPower() then return "mine offline" end
                src=miner:GetOutputInventory()
            end
            if not inventory(src) then return "busy" end
            local index=src:GetFullestStackIndex()
            if index<0 or index>=src:GetSizeLinear() then return "empty" end
            local item=src:GetItemClassAtIndex(index)
            if not valid(item) or id(item)~=code then return "empty" end
            local total,before=src:GetNumItems(item),dst:GetNumItems(item)
            local extra=companion and companion:GetNumItems(item) or 0
            if total+extra<s[6]+s[5]-(s[7] and 0 or 5) or (companion and total<s[5]) then return "reserve" end
            if not s[7] and not surplus(item) then return "silica first" end
            if before>s[4] or not dst:IsItemAllowed(item,slot) then return "hold" end
            local event={item=code,from=s[7] and prefix.."214726"..s[7] or "Build_MinerMk2_C_2147143546",
                         to=id(bin),before=before,source=total,paired=extra,time=gs:GetTimeSeconds(world)}
            state.proposal=event
            if not commit then return "ready" end
            local moved=StaticFindObject("/Script/FactoryGame.Default__FGInventoryLibrary"):MoveInventoryItem(src,index,dst,slot)
            local n=total-src:GetNumItems(item)
            assert(moved and n>0 and n<=s[5] and dst:GetNumItems(item)==before+n and total+extra-n>=s[6],"Check transfer")
            event.quantity=n
            state.totals[code]=(state.totals[code] or 0)+n
            state.loads=state.loads+1;state.last=event
            return "sent"
        end
        for _,s in ipairs(sources)do
            local result=line(s)
            state.checks[s[1]]=result
            if result=="sent" then return result end
        end
        return state.proposal and "ready" or "holding"
    end
    local function poll(commit)
        if state.fault then return state end
        local ok,res=pcall(check,commit)
        if ok then state.status=res else state.status="stopped";state.fault=tostring(res) end
        return state
    end
    LoopInGameThreadWithDelay(15000,function()poll(true)end)
    return function(op)if op=="preview" then return poll(false)end;return state end
end
