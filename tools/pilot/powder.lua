-- W1 surplus -> Hamburg copper bay -> C6. One measured move per receipt.
return function(p,ctx,util,only)
    local valid,id=ctx.valid,util.id
    assert(p.session=="test" and ctx.pawn:HasAuthority(),"Check powder world")
    local function get(cls,key,x,y,z,recipe)
        local name="Build_"..cls.."_C"
        local v=only(name,name.."_"..key)
        assert(util.dist(util.pos(v),{x=x,y=y,z=z})<2 and v:HasAuthority(),"Check copper actor")
        if recipe then
            local r=v:GetCurrentRecipe()
            assert(valid(r) and id(r)==recipe and v:HasPower() and not v:IsProductionPaused(),"Check copper recipe")
        end
        return v
    end
    local function check(inv,code,size)
        assert(valid(inv) and not inv:IsLocked() and inv:GetSizeLinear()==size,"Check "..code.." inventory "..(valid(inv) and tostring(inv:GetSizeLinear()).." locked "..tostring(inv:IsLocked()) or "missing"))
        local t,free
        for i=0,size-1 do
            local kind=inv:GetItemClassAtIndex(i)
            if valid(kind) then
                assert(id(kind)==code,"Mixed copper stock")
                t=kind
            elseif not free then free=i end
        end
        return t and inv:GetNumItems(t) or 0,t,free
    end
    local code="Desc_CopperIngot_C"
    local c6=get("ConstructorMk1",2147230559,145100,5400,17600,"Recipe_CopperDust_C")
    local clock,pending=c6:GetCurrentPotential(),c6:GetPendingPotential()
    local input=c6:GetInputInventory()
    local r={clock=clock,pending=pending,active=c6:IsProducing(),inlet=check(input,code,1)}
    local function eq(a,b)return math.abs(a-b)<.0001 end
    if p.command=="restore" then
        if p.commit then
            assert(p.confirm=="C6-restore" and eq(pending,1) and (eq(clock,.8) or eq(clock,1)))
            c6:SetPendingPotential(.8)
            r.requested=c6:GetPendingPotential()
        end
        return r
    end
    local hub=get("StorageContainerMk2",2147267558,100100,-85350,14800)
    local bay=hub:GetStorageInventory()
    local stock,item,free=check(bay,code,48)
    r.stock=stock
    if p.command=="boost" then
        if p.commit then
            assert(p.confirm=="C6-boost" and eq(clock,.8) and eq(pending,.8)
                and stock>=282 and r.active and r.inlet>=30,"Check C6 copper staging")
            c6:SetPendingPotential(1)
            r.requested=c6:GetPendingPotential()
        end
        return r
    end
    local src,dst,slot,other,source,before,n,orig
    if p.command=="stage" then
        assert(eq(pending,.8) or eq(pending,1))
        if stock>=320 or not free then return {wait="buffered",stock=stock} end
        local ore=get("StorageContainerMk2",2146108172,157150,11350,16800)
        if check(ore:GetStorageInventory(),"Desc_OreCopper_C",48)<2400 then return {wait="ore"} end
        for _,wire in ipairs({{2146108656,-9350},{2146108654,-7350},{2146108471,-1900}}) do
            local m=get("ConstructorMk1",wire[1],157200,wire[2],16800,"Recipe_Wire_C")
            if check(m:GetOutputInventory(),"Desc_Wire_C",2)<400 then return {wait="wiring"} end
        end
        local available=0
        for _,s in ipairs({{2146108470,-800},{2146108469,0},{2146108468,800},{2146108369,2000}}) do
            local m=get("SmelterMk1",s[1],157250,s[2],16800,"Recipe_IngotCopper_C")
            local output=m:GetOutputInventory()
            local count,t=check(output,code,2)
            available=available+count
            if count==100 and not src and output.mInventoryStacks[1].NumItems==100 then src,item,r.from=output,t,id(m) end
        end
        if not src or available<250 then return {wait="smelters",available=available} end
        dst,slot,other,source,before,n,orig=bay,0,free,100,stock,100,100
        r.to=id(hub)
    else
        assert(p.command=="feed" and eq(clock,1) and eq(pending,1),"Check C6 clock")
        if stock<202 or not item or r.inlet>80 then return {wait="stock or headroom",stock=stock,inlet=r.inlet} end
        src,dst,slot,other,source,before=bay,input,bay:GetFullestStackIndex(),0,stock,r.inlet
        -- Consume a whole remainder before creating another split. A full
        -- bay can still dispatch a whole stack without using a spare slot.
        local cap=math.min(60,stock-182,94-before,util.num(p.limit,1,60))
        local best=0
        for i=0,47 do
            local qty=bay.mInventoryStacks[i+1].NumItems
            if qty>=10 and qty<=cap and qty>best then
                slot,best=i,qty
            end
        end
        if best==0 and not free then return {wait="no whole lot",stock=stock,inlet=r.inlet} end
        assert(slot>=0 and slot<48 and id(bay:GetItemClassAtIndex(slot))==code)
        orig=bay.mInventoryStacks[slot+1].NumItems
        local room=math.min(60,stock-182,orig,100-before,util.num(p.limit,1,60))
        -- The belt can deliver between preview and commit. Keep six spaces
        -- in the preview. Commit exactly that quote if it still fits.
        n=math.min(room,94-before)
        if p.commit then
            if not p.quantity or p.quantity>room or p.quantity<10 then return {wait="changed"} end
            n=p.quantity
        end
        if n<10 or (n<orig and (not free or not bay:CanSplitStackAtIdx(slot))) then return {wait="lot"} end
        r.from,r.to=id(hub),id(c6)
    end
    assert(dst:IsItemAllowed(item,other) and n==math.floor(n) and n>=10 and n<=orig and orig<=100)
    r.quantity,r.before,r.source,r.slot=n,before,source,slot
    if p.commit then
        assert(p.confirm=="C6-"..p.command)
        if p.from~=r.from or p.source~=source or p.slot~=slot or p.quantity~=n then return {wait="changed"} end
        if n<orig then
            src:SplitStackAtIdx(slot,orig-n)
            assert(src:GetNumItems(item)==source and src.mInventoryStacks[slot+1].NumItems==n,"Check split")
        end
        local lib=StaticFindObject("/Script/FactoryGame.Default__FGInventoryLibrary")
        assert(lib:MoveInventoryItem(src,slot,dst,other),"Copper move declined")
        r.moved,r.after=source-src:GetNumItems(item),dst:GetNumItems(item)
        assert(r.moved==n and r.after==before+n,"Reconcile copper move")
    end
    return r
end
