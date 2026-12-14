-- Replay both branches of the HM-1 receiver with fake native inventories.
local function yes()return true end
local function no()return false end
local function actor(name)
    return {IsValid=yes,GetFName=function()return {ToString=function()return name end}end}
end
local function run(opts)
    local world={IsValid=yes,GetAddress=function()return 1 end}
    local gs={IsValid=yes,IsGamePaused=no,GetTimeSeconds=function()return 999 end,
        GetGameState=function()return {IsValid=yes,IsA=yes,GetSessionName=function()return {ToString=function()return "test" end}end}end}
    local helpers={GetWorld=function()return world end,GetGameplayStatics=function()return gs end,
        GetPlayerController=function()return {IsValid=yes,Pawn={IsValid=yes,IsA=yes,HasAuthority=yes}} end}
    local all={}
    local screw=actor("Desc_IronScrew_C")
    local resin=actor(opts.wrong and "Desc_Coal_C" or "Desc_PolymerResin_C")
    local function make(name,x,y,z,t,n)
        local a=actor(name)
        local inv={qty=n,IsValid=yes,IsLocked=no,GetSizeLinear=function()return 1 end,
            IsItemAllowed=yes,GetFullestStackIndex=function()return 0 end,
            GetNumItems=function(self)return self.qty end,IsEmpty=function(self)return self.qty==0 end,
            mInventoryStacks={{NumItems=500}},GetItemClassAtIndex=function(self,i)assert(i==0);if self.qty>0 then return t end end}
        a.GetWorld=function()return world end
        a.K2_GetActorLocation=function()return {X=x,Y=y,Z=z}end
        a.GetStorageInventory=function()return inv end
        a.HasPower=yes
        a.K2_GetComponentsByClass=function()
            local out={}
            for _,key in ipairs({"Output2","Input0","Input1","ConveyorAny1"}) do
                local c=actor(key)
                c.IsConnected=yes
                c.GetConnection=function()return {GetOwner=function()return actor("Build_ConveyorBeltMk1_C_2147149147") end} end
                out[#out+1]={get=function()return c end}
            end
            return out
        end
        all[#all+1]=a
        return inv
    end
    local pre="Build_StorageContainerMk2_C_214726"
    make("Build_Dock_C_1",74000,-94000,10200,nil,0)
    local receiving=make("Build_Dock_C_2",102400,-76000,13600,resin,0)
    make("Build_ResourceSink_C_2146749158",104400,-78200,16400,nil,0)
    make("Build_ConveyorBeltMk4_C_2147267440",0,0,0,nil,0)
    local buffer=make("Build_StorageContainerMk1_C_2146722842",57400,-59900,11600,resin,19)
    local src=make("Build_StorageContainerMk1_C_2146992736",0,0,0,screw,opts.stock)
    local dest=make(pre.."7556",0,0,0,screw,0)
    make(pre.."7555",0,0,0,screw,0)
    local cfg={session="test",enabled=true,relief=true,surplus=true,departure="Build_Dock_C_1",arrival="Build_Dock_C_2",
        lines={{item="Desc_IronScrew_C",stack=500,reserve=7500,bins={pre.."7556",pre.."7555"},source="Build_None_C_0"}}}
    local init=dofile('replenish.lua')
    FindAllOf=function()return all end
    LoopInGameThreadWithDelay=function()end
    StaticFindObject=function()return {MoveInventoryItem=function(_,from,_,to)
        local n=math.min(from.qty,500)
        from.qty=from.qty-n
        if not opts.failed then to.qty=to.qty+n end
        return true
    end}end
    local original=io.open
    io.open=function(_,_)return {read=function()return "" end,close=no} end
    local poll=init(helpers,".",{decode=function()return cfg end})
    local s=poll("start")
    assert(not s.fault,s.fault)
    assert(src.qty>=7500)
    if opts.failed then
        assert(s.returnFault and s.spillFault)
        poll("start")
        assert(src.qty==opts.stock-500)
    else
        if opts.wrong then assert(s.returnFault and buffer.qty==19)
        else assert(buffer.qty==0 and receiving.qty==19 and not s.returnFault) end
        assert(not s.spillFault and dest.qty==(opts.stock>=8000 and 500 or 0))
    end
    io.open=original
end
run({stock=7999})
run({stock=8000})
run({stock=9500,wrong=true})
run({stock=9500,failed=true})
print("Relief routes, reserve floors, mixed cargo and receipt latches passed")
