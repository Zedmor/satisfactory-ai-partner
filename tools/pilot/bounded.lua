-- UE4SS 527a483b grows a property TArray on access past Num(), even on
-- reads. Never ask it for the sentinel element Lua ipairs normally uses.
local plain=ipairs
return function(seq)
    if type(seq)=="table" and getmetatable(seq)==nil then return plain(seq) end
    local length=#seq
    assert(length>=0 and length<=100000,"Invalid native collection size")
    return function(t,i)
        i=i+1
        if i>length then return end
        assert(#t==length,"Native collection changed while reading")
        local v=t[i]
        if v~=nil then return i,v end
    end, seq, 0
end
