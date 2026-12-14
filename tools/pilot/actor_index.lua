-- Game thread only. Use UE's per-world class index for repeat queries.
-- Cache class descriptors only. Do not retain actor arrays or RemoteUnrealParam.
return function(h)
    local known,clock,classes=nil,nil,{}
    local stats={matches=0,scans=0,hits=0,misses=0,slow={}}
    local function valid(v) return v and v:IsValid() end
    local function id(v) return v:GetFName():ToString() end
    local function live(v)
        if not valid(v) then return false end
        local w=v:GetWorld()
        return valid(w) and w:GetAddress()==known
    end
    local function query(gs,w,cls,name)
        assert(valid(cls) and id(cls)==name)
        local out,list={},{}
        gs:GetAllActorsOfClass(w,cls,out)
        assert(#out<=10000,"Unexpected actor count")
        for i=1,#out do
            local v=out[i]:get()
            if live(v) then
                assert(id(v:GetClass())==name or (name:match("^FG%w+$") and v:IsA("/Script/FactoryGame."..name)))
                list[#list+1]=v
            end
        end
        return list
    end
    local function compare(gs,w,baseline,name)
        local expected,n,cls={},0,nil
        for _,v in ipairs(baseline) do
            if live(v) then
                expected[v:GetAddress()]=true
                n=n+1
                if not cls and id(v:GetClass())==name then cls=v:GetClass() end
            end
        end
        if not cls and n>0 and name:match("^FG%w+$") then
            -- Chain lengths use derived replication classes. Check all identities
            -- against the original scan before accepting the base descriptor.
            cls=StaticFindObject("/Script/FactoryGame."..name)
        end
        if not cls then return end
        local indexed=query(gs,w,cls,name)
        if #indexed~=n then return end
        for _,v in ipairs(indexed) do
            if not expected[v:GetAddress()] then return end
            expected[v:GetAddress()]=nil
        end
        return cls
    end
    local function get(w,name)
        local gs=h.GetGameplayStatics()
        local now=gs:GetTimeSeconds(w)
        if known~=w:GetAddress() or not clock or now<clock then
            known=w:GetAddress()
            classes={}
        end
        clock=now
        local cls=classes[name]
        if cls then
            local ok,result=pcall(query,gs,w,cls,name)
            if ok then stats.hits=stats.hits+1;return result end
            classes[name]=nil
        end
        local baseline=FindAllOf(name) or {}
        stats.scans=stats.scans+1
        local ok,descriptor=pcall(compare,gs,w,baseline,name)
        if ok and descriptor then
            classes[name]=descriptor
            stats.matches=stats.matches+1
        else
            stats.slow[name]=(stats.slow[name] or 0)+1
            stats.misses=stats.misses+1
        end
        return baseline
    end
    return get,stats
end
