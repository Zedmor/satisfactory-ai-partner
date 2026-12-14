-- Exercise the real poll, waiting interval and stack delta, with no game calls.
local function check(name,size,count,stock,expect,consumers,target,alt,dip)
    local now=1
    local yes=function()return true end
    local no=function()return false end
    local function named(label)
        return {IsValid=yes,GetFName=function()return {ToString=function()return label end}end}
    end
    local world={IsValid=yes,GetAddress=function()return 1 end}
    local t=named(name)
    local function inv(n)
        return {qty=n,IsValid=yes,IsLocked=no,GetSizeLinear=function()return 1 end,
        GetNumItems=function(self)return self.qty end,GetFullestStackIndex=function()return 0 end,
        GetItemClassAtIndex=function(self,i)assert(i==0);if self.qty>0 then return t end end,IsItemAllowed=yes}
    end
    local function entity(i,x,y,z,n)
        local a=named("Build_Test_C_"..i)
        a.GetWorld=function()return world end
        a.IsA=function(_,k)return k:find("Manufacturer")~=nil end
        a.K2_GetActorLocation=function()return {X=x,Y=y,Z=z}end
        a.inventory=inv(n)
        a.GetStorageInventory=function()return a.inventory end
        a.GetOutputInventory=a.GetStorageInventory
        a.K2_GetComponentsByClass=function()
            local parts={}
            for _,port in ipairs({"Input1","Output2"}) do
                local c=named(port);c.IsConnected=yes
                parts[#parts+1]={get=function()return c end}
            end
            return parts
        end
        return a
    end
    local rows={entity(1,74000,-94000,10200,0),entity(2,102400,-76000,13600,0),
        entity(3,0,0,0,count),entity(4,0,0,0,stock),entity(5,0,0,0,0)}
    FindAllOf=function()return rows end
    StaticFindObject=function()return {MoveInventoryItem=function(_,src,idx,dst,slot)
        assert(idx==0 and slot==0 and dst.qty==0)
        dst.qty=src.qty;src.qty=0
    end}end
    local player={IsValid=yes,IsA=yes,HasAuthority=yes}
    local game={IsValid=yes,IsA=yes,GetSessionName=function()return {ToString=function()return "test" end}end}
    local gs={IsValid=yes,GetGameState=function()return game end,IsGamePaused=no,GetTimeSeconds=function()return now end}
    local helpers={GetWorld=function()return world end,GetGameplayStatics=function()return gs end,
        GetPlayerController=function()return {IsValid=yes,Pawn=player}end}
    local cfg={enabled=true,session="test",departure="Build_Test_C_1",arrival="Build_Test_C_2",
        lines={{item=name,stack=size,target=target or size,reserve=0,source="Build_Test_C_3",bins={"Build_Test_C_4","Build_Test_C_5"}}}}
    if name=="Desc_ComputerSuper_C" then
        local src="Build_ManufacturerMk1_C_2147447445"
        local bins={"Build_StorageContainerMk2_C_2147267420","Build_StorageContainerMk2_C_2147267419"}
        cfg.lines[1].source=src;cfg.lines[1].bins=bins
        rows[3]=entity(3,44660,-85239,11489,count)
        rows[3].GetFName=named(src).GetFName
        rows[3].HasPower=yes;rows[3].IsProductionPaused=no
        rows[3].GetCurrentRecipe=function()return named("Recipe_ComputerSuper_C")end
        for j=1,2 do rows[3+j].GetFName=named(bins[j]).GetFName end
        local asm=entity(6,73400,-68950,14000,0)
        asm.GetFName=named("Build_AssemblerMk1_C_2146587530").GetFName
        asm.HasPower=yes;asm.IsProductionPaused=no
        asm.GetCurrentRecipe=function()return named("Recipe_SpaceElevatorPart_7_C")end
        asm.GetInputInventory=function()
            local i=inv(consumers[1])
            i.GetSizeLinear=function()return 2 end
            i.GetItemClassAtIndex=function(_,idx)assert(idx==1);if i.qty>0 then return t end end
            return i
        end
        rows[6]=asm
    elseif consumers then
        local source="Build_OilRefinery_C_2147436446"
        cfg.lines[1].source=source
        rows[3].GetFName=named(source).GetFName
        for idx,label in ipairs({"Build_ManufacturerMk1_C_2147401892","Build_ManufacturerMk1_C_2147447445"}) do
            local consumer=named(label)
            consumer.GetWorld=function()return world end
            consumer.GetInputInventory=function()return inv(consumers[idx])end
            rows[#rows+1]=consumer
        end
    end
    if alt then
        local label=consumers and "Build_OilRefinery_C_2147216287" or "Build_AssemblerMk1_C_2147406623"
        cfg.lines[1].alternates={label}
        local other=entity(6,0,0,0,alt)
        other.GetFName=named(label).GetFName
        rows[#rows+1]=other
    end
    local worker=dofile("replenish.lua")
    local original=io.open
    io.open=function()return {read=function()return "" end,close=function()end}end
    local run
    LoopInGameThreadWithDelay=function(_,fn)run=fn end
    local status=worker(helpers,".",{decode=function()return cfg end})
    run()
    if dip then consumers[1]=dip;now=60;run() end
    now=120;run()
    assert(rows[1].inventory.qty==0)
    if dip then
        now=121;run()
        assert(rows[1].inventory.qty==0)
        consumers[1]=200
    end
    now=122;run()
    local s=status("status")
    assert(not s.fault,s.fault)
    assert(rows[1].inventory.qty==expect and s.loads==(expect==0 and 0 or 1))
    if alt and expect>0 then
        assert(s.last.from==cfg.lines[1].alternates[1])
        rows[1].inventory.qty=0
        rows[3].inventory.qty=size
        now=122;run();now=253;run()
        assert(s.loads==1 and not s.fault)
    end
    io.open=original
end
check("Desc_Wire_C",500,499,0,499)
check("Desc_Wire_C",500,498,0,0)
check("Desc_Wire_C",500,500,499,0)
check("Desc_IronRod_C",200,199,0,199)
check("Desc_IronPlate_C",200,199,0,0)
check("Desc_Plastic_C",200,22,178,22,{200,200})
check("Desc_Plastic_C",200,19,178,0,{200,200})
check("Desc_Plastic_C",200,200,178,0,{199,200})
check("Desc_Plastic_C",200,200,178,0,{200,199})
check("Desc_Plastic_C",200,22,200,0,{200,200})
check("Desc_Plastic_C",200,200,800,0,{200,199},1200)
check("Desc_Plastic_C",200,196,800,196,{200,200},1200)
check("Desc_Plastic_C",200,196,1200,0,{200,200},1200)
check("Desc_Plastic_C",200,0,424,124,{200,200},1200,124)
check("Desc_Plastic_C",200,0,424,0,{199,200},1200,124)
check("Desc_Plastic_C",200,0,424,124,{200,200},1200,124,192)
check("Desc_Plastic_C",200,0,424,0,{200,200},1200,124,189)
check("Desc_IronPlateReinforced_C",100,24,343,100,nil,800,100)
check("Desc_IronPlateReinforced_C",100,24,343,0,nil,800,99)
print("Supply batch limits passed")


check("Desc_ComputerSuper_C",50,4,54,4,{18},150)
check("Desc_ComputerSuper_C",50,12,54,0,{17},150)
check("Desc_ComputerSuper_C",50,3,54,0,{29},150)
check("Desc_ComputerSuper_C",50,11,0,0,{0},150)
check("Desc_ComputerSuper_C",50,11,0,0,{12},50)
check("Desc_ComputerSuper_C",50,11,0,11,{13},50)
check("Desc_ComputerSuper_C",50,11,0,11,{13},150)
check("Desc_ComputerSuper_C",50,6,150,0,{20},150)
check("Desc_ComputerSuper_C",50,6,54,0,{20},150,nil,17)
print("Supercomputer dispatch, E1 reserve, timer and target passed")
