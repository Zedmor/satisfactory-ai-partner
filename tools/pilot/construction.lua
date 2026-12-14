-- C1 materials and optional C2 utility deck. Whole measured stacks only.
return function(helpers,scripts,json)
    local state={version=22,status="waiting",loads=0,totals={}}
    local function bin(n,x,y,z,tier)
        return {"Build_StorageContainerMk"..(tier or 2).."_C_"..n,x,y,z}
    end
    local plate=bin("2146501866",83650,-70550,14400)
    local screw=bin("2146501864",83650,-71950,14400)
    local copper=bin("2146423506",84200,-73150,16000)
    local cable=bin("2146423505",84200,-74050,16000)
    local paired=bin("2147267655",102300,-79150,14800)
    local deck={
        {"Cable",cable,bin("2147267654",102300,-79750,14800),0,1399,50,200},
        {"CopperIngot",{"Build_SmelterMk1_C_2147296403",55681,-86715,11140},copper,0,210,98,100},
        {"CopperIngot",{"Build_SmelterMk1_C_2147295800",55577,-87306,11140},copper,0,210,98,100},
        {"CopperIngot",{"Build_SmelterMk1_C_2147295250",55374,-87879,11140},copper,0,210,98,100},
    }
    local screwBay=bin("2147267556",100100,-87150,14800)
    local spareBay=bin("2147267555",100100,-87750,14800)
    -- The other half of the HM-1 pair fills first. Keep 600 on each side.
    local alternatePlate={"IronPlate",bin("2147267554",102300,-87150,14800),plate,600,110,200,200}
    local lines={
        -- item, pickup, destination, reserve, reorder threshold, minimum batch, max stack
        {"IronPlate",bin("2147267553",102300,-87750,14800),plate,600,110,200,200},
        {"IronPlate",bin("2147387813",59833,-81675,9311,1),plate,1600,110,200,200},
        {"IronScrew",bin("2146992736",65337,-86082,11140,1),screw,7500,300,500,500},
        {"IronScrew",bin("2147170317",81285,-84752,10026,1),screw,7500,300,500,500},
        {"IronScrew",screwBay,screw,15000,300,500,500},
        {"IronPlateReinforced",bin("2146501829",83650,-73850,14400),bin("2147267460",100100,-79150,16000),0,199,5,100},
        {"Cement",bin("2146501830",83650,-73150,14400),bin("2147267621",100100,-81350,14800),0,2999,50,500},
    }
    local function valid(v)return v and v:IsValid()end
    local function id(v)return v:GetFName():ToString()end
    local function near(v,x,y,z)
        local p=v:K2_GetActorLocation()
        return math.abs(p.X-x)<3 and math.abs(p.Y-y)<3 and math.abs(p.Z-z)<3
    end
    local function inventory(v)return valid(v) and not v:IsLocked()end
    local function check(commit)
        local f=io.open(scripts.."/c1.json","rb")
        if not f then return "unconfigured" end
        local data=f:read(1024);f:close()
        local cfg=json.decode(data)
        if cfg.session~="test" or cfg.hall~="2146501968" then return "unconfigured" end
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
        local machine=get("Build_AssemblerMk1_C_2146501867")
        if not machine or not near(machine,83850,-69400,14400) or not machine:HasPower() then return "C1 offline" end
        state.checks={}
        state.proposal=nil
        local function inventoryAt(row)
            local v=get(row[1])
            if not v or not near(v,row[2],row[3],row[4]) then return end
            local inv=v:GetStorageInventory()
            if inventory(inv) and inv:GetSizeLinear()>0 and inv:GetSizeLinear()<=96 then return inv end
        end
        local function count(inv,code)
            if not inventory(inv) then return -1 end
            for i=0,inv:GetSizeLinear()-1 do
                local t=inv:GetItemClassAtIndex(i)
                if valid(t) then
                    if id(t)~=code then return -1 end
                    return inv:GetNumItems(t)
                end
            end
            return 0
        end
        local function line(r)
            local src,dst
            if r[1]=="SteelIngot" then
                -- northSteel checked the recipe, other outputs and ore on this game tick.
                src=get(r[2][1]):GetOutputInventory()
                if not inventory(src) then return "foundry busy" end
            elseif r[1]=="CopperIngot" then
                local spec=r[2]
                local m=get(spec[1])
                if not m or not near(m,spec[2],spec[3],spec[4]) or not m:HasPower() then return "smelter offline" end
                if count(m:GetInputInventory(),"Desc_OreCopper_C")<90 then return "ore reserve" end
                for _,id in ipairs({"2147273344","2147269396","2147266539"}) do
                    local sheet=get("Build_ConstructorMk1_C_"..id)
                    if not sheet or not sheet:HasPower() or count(sheet:GetInputInventory(),"Desc_CopperIngot_C")<80
                        or count(sheet:GetOutputInventory(),"Desc_CopperSheet_C")<150 then return "sheets first" end
                end
                src=m:GetOutputInventory()
                if not inventory(src) then return "busy" end
            else src=inventoryAt(r[2]) end
            dst=inventoryAt(r[3])
            if not src or not dst then return "unavailable" end
            local code="Desc_"..r[1].."_C"
            local slot
            for i=0,dst:GetSizeLinear()-1 do
                local t=dst:GetItemClassAtIndex(i)
                if valid(t) then
                    if id(t)~=code then return "mixed destination" end
                    if dst:GetNumItems(t)>r[5] then return "stocked" end
                elseif not slot then slot=i end
            end
            if not slot then return "full" end
            local stacks=src.mInventoryStacks
            if #stacks~=src:GetSizeLinear() then return "check source" end
            local best,item,n=nil,nil,0
            for i=0,src:GetSizeLinear()-1 do
                local t=src:GetItemClassAtIndex(i)
                if valid(t) and id(t)==code then
                    local qty=stacks[i+1].NumItems
                    if qty>n then best,item,n=i,t,qty end
                end
            end
            if not best or n<r[6] or n>r[7] then return "accumulating" end
            local total,before=src:GetNumItems(item),dst:GetNumItems(item)
            if r[1]=="Cable" then
                local peer=inventoryAt(paired)
                local available=peer and count(peer,code) or -1
                if available<0 then return "check paired cable" end
                if before+available>r[5] then return "stocked" end
            end
            if total-n<r[4] then return "reserve" end
            if before>r[5] or not dst:IsItemAllowed(item,slot) then return "hold" end
            local event={item=code,from=r[2][1],to=r[3][1],before=before,source=total,quantity=n,time=gs:GetTimeSeconds(world)}
            state.proposal=event
            if not commit then return "ready" end
            local ok=StaticFindObject("/Script/FactoryGame.Default__FGInventoryLibrary"):MoveInventoryItem(src,best,dst,slot)
            assert(ok and total-src:GetNumItems(item)==n and dst:GetNumItems(item)==before+n,"Check C1 transfer")
            state.totals[code]=(state.totals[code] or 0)+n
            state.loads=state.loads+1;state.last=event
            if r[1]=="CopperIngot" or r[1]=="Cable" then state.lastDeck=event end
            return "sent"
        end
        -- Emergency freight for the west generators. The platform also feeds
        -- production by belt. Preserve half its capacity and all water slots.
        if cfg.westCoal=="2146539189" and not state.coalFault then
            local function deliverCoal()
                local dock=get("Build_TrainDockingStation_C_2146539189")
                if not dock or not near(dock,79490,-90235,9336) or dock:GetIsInLoadMode()
                    or dock:IsLoadUnloading() then return "platform busy" end
                local src=dock:GetInventory()
                if not inventory(src) or src:GetSizeLinear()~=48 or #src.mInventoryStacks~=48 then return "platform locked" end
                local item
                for i=0,47 do
                    local c=src:GetItemClassAtIndex(i)
                    if valid(c) then
                        if id(c)~="Desc_Coal_C" then return "mixed platform" end
                        item=c
                    end
                end
                if not item or src:GetNumItems(item)<2500 then return "platform reserve" end
                local total=src:GetNumItems(item)
                local best
                for _,v in ipairs({
                    {"2147386182",56452,-101077,10031},{"2147363323",55654,-102688,10014},
                    {"2146784353",58806,-104626,9917},{"2147229164",50151,-104184,10381},
                    {"2147211539",50014,-105134,10434},{"2147446764",47249,-104416,10727}
                }) do
                    local g=get("Build_GeneratorCoal_C_"..v[1])
                    if g and near(g,v[2],v[3],v[4]) and not g:IsProductionPaused() then
                        local dst=g:GetFuelInventory()
                        if inventory(dst) and dst:GetSizeLinear()==2 then
                            local fuel,water=dst:GetItemClassAtIndex(0),dst:GetItemClassAtIndex(1)
                            local held=dst:GetNumItems(item)
                            if (not valid(fuel) or id(fuel)=="Desc_Coal_C") and valid(water) and id(water)=="Desc_Water_C"
                                and dst:GetNumItems(water)>0 and held<=25 and dst:IsItemAllowed(item,0)
                                and (not best or held<best.before) then
                                best={target=id(g),dst=dst,before=held}
                            end
                        end
                    end
                end
                if not best then return "holding" end
                local slot,n=nil,0
                for i=47,0,-1 do
                    local c=src:GetItemClassAtIndex(i)
                    if valid(c) then
                        local qty=src.mInventoryStacks[i+1].NumItems
                        if qty>=30 and qty<=100-best.before and qty>n then slot,n=i,qty end
                    end
                end
                if not slot then return "waiting for slot" end
                local event={item="Desc_Coal_C",from=id(dock),to=best.target,before=best.before,source=total,quantity=n,time=gs:GetTimeSeconds(world)}
                state.proposal=event
                if not commit then return "ready" end
                local ok=StaticFindObject("/Script/FactoryGame.Default__FGInventoryLibrary"):MoveInventoryItem(src,slot,best.dst,0)
                assert(ok and total-src:GetNumItems(item)==n and best.dst:GetNumItems(item)==best.before+n,"Check coal freight")
                state.totals.Desc_Coal_C=(state.totals.Desc_Coal_C or 0)+n
                state.loads=state.loads+1
                state.last=event
                state.coalReceipts=state.coalReceipts or {}
                state.coalReceipts[event.to]=event
                return "sent"
            end
            local ok,result=pcall(deliverCoal)
            if not ok then state.coalFault=tostring(result);return "inspect fuel transfer" end
            state.checks.westCoal=result
            if result=="sent" or result=="ready" then return result end
        end

        -- The legacy computer line has a 15/min cable belt but needs 20/min.
        -- Take a whole stack from the C2 output after the warehouse dispatch.
        local function supplement()
            local code="Desc_Cable_C"
            local src=inventoryAt(cable)
            local m=get("Build_ManufacturerMk1_C_2147401892")
            if not src or not m or not near(m,67759,-90774,11141) or not m:HasPower() then return "offline" end
            local recipe=m:GetCurrentRecipe()
            if not valid(recipe) or id(recipe)~="Recipe_Computer_C" then return "recipe" end
            local dst=m:GetInputInventory()
            if not inventory(dst) then return "busy" end
            local size=dst:GetSizeLinear()
            if size~=3 and size~=4 then return "check inputs "..size end
            local inSlot=dst:GetItemClassAtIndex(1)
            if valid(inSlot) and id(inSlot)~=code then return "check cable slot" end
            local before=valid(inSlot) and dst:GetNumItems(inSlot) or 0
            if before>35 then return "stocked" end
            local main,peer=count(inventoryAt(deck[1][3]),code),count(inventoryAt(paired),code)
            if main<0 or peer<0 or main+peer<900 then return "warehouse reserve" end
            local stacks=src.mInventoryStacks
            if #stacks~=src:GetSizeLinear() then return "check source" end
            local slot,item,n=nil,nil,0
            for i=0,src:GetSizeLinear()-1 do
                local t=src:GetItemClassAtIndex(i)
                if valid(t) then
                    if id(t)~=code then return "mixed source" end
                    local qty=stacks[i+1].NumItems
                    if qty>n and qty+before<=200 then slot,item,n=i,t,qty end
                end
            end
            if n<50 then return "accumulating" end
            local total=src:GetNumItems(item)
            if total-n<400 then return "deck reserve" end
            if not dst:IsItemAllowed(item,1) then return "check recipe filter" end
            local event={item=code,from=cable[1],to=id(m),before=before,source=total,quantity=n,time=gs:GetTimeSeconds(world)}
            state.proposal=event
            if not commit then return "ready" end
            local ok=StaticFindObject("/Script/FactoryGame.Default__FGInventoryLibrary"):MoveInventoryItem(src,slot,dst,1)
            assert(ok and total-src:GetNumItems(item)==n and dst:GetNumItems(item)==before+n,"Check computer cable receipt")
            state.totals[code]=(state.totals[code] or 0)+n
            state.computerCable=(state.computerCable or 0)+n
            state.loads=state.loads+1
            state.last,state.lastDeck,state.lastComputer=event,event,event
            return "sent"
        end
        -- The spare plate assembler feeds both frame assemblers through their
        -- existing merger. Only replenish its empty screw input from HM-1.
        local function frames()
            local code="Desc_IronScrew_C"
            local idm="Build_AssemblerMk1_C_2146698462"
            local m=get(idm)
            if not m or not near(m,70487,-85670,11140) or not m:HasPower() or m:IsProductionPaused() then return "offline" end
            local recipe=m:GetCurrentRecipe()
            if not valid(recipe) or id(recipe)~="Recipe_IronPlateReinforced_C" then return "recipe" end
            local dst=m:GetInputInventory()
            if not inventory(dst) or dst:GetSizeLinear()~=2 then return "check inlet" end
            local screw,plate=dst:GetItemClassAtIndex(1),dst:GetItemClassAtIndex(0)
            if valid(screw) and id(screw)~=code then return "check screws" end
            local before=valid(screw) and dst:GetNumItems(screw) or 0
            if before>=12 then return "stocked" end
            if not valid(plate) or id(plate)~="Desc_IronPlate_C" or dst:GetNumItems(plate)<60 then return "wait for plates" end
            local main=inventoryAt(screwBay)
            local available=count(main,code)
            if available<15480 then return "warehouse reserve" end
            -- A full bay cannot split its 500 stack. Use its partner if the
            -- primary alone already covers the protected 15,000 screws.
            local function issue(spec,floor)
                local src=inventoryAt(spec)
                local n=count(src,code)
                if n<480 then return "warehouse reserve" end
                local size=src:GetSizeLinear()
                local stacks=src.mInventoryStacks
                if #stacks~=size then return "check stacks" end
                local slot,item,qty,free
                for i=0,size-1 do
                    local t=src:GetItemClassAtIndex(i)
                    if valid(t) then
                        if id(t)~=code then return "mixed source" end
                        local amount=stacks[i+1].NumItems
                        if amount>=120 and (not qty or amount<qty) then slot,item,qty=i,t,amount end
                    elseif not free then free=i end
                end
                if not slot or not dst:IsItemAllowed(item,1) then return "check stock" end
                local split=qty+before>500
                if split and (not free or not src:CanSplitStackAtIdx(slot)) then return "wait for slot" end
                local amount=split and 480 or qty
                if n-amount<floor then return "warehouse reserve" end
                local event={item=code,from=spec[1],to=idm,before=before,source=n,quantity=amount,time=gs:GetTimeSeconds(world)}
                state.proposal=event
                if not commit then return "ready" end
                if split then
                    src:SplitStackAtIdx(slot,amount)
                    -- Inspect the actual split. Never assume an empty slot was used.
                    local found
                    for i=0,size-1 do
                        if stacks[i+1].NumItems==amount and valid(src:GetItemClassAtIndex(i)) then found=i;break end
                    end
                    assert(found and src:GetNumItems(item)==n,"Check screw split")
                    slot=found
                end
                local ok=StaticFindObject("/Script/FactoryGame.Default__FGInventoryLibrary"):MoveInventoryItem(src,slot,dst,1)
                assert(ok and src:GetNumItems(item)==n-amount and dst:GetNumItems(item)==before+amount,"Check frame delivery")
                state.last,state.lastFrames=event,event
                state.totals[code]=(state.totals[code] or 0)+amount
                state.loads=state.loads+1
                return "sent"
            end
            local result=issue(screwBay,15000)
            if result=="wait for slot" and available>=15000 and inventoryAt(spareBay) then
                return issue(spareBay,0)
            end
            return result
        end
        -- The upper two assemblers feed the HMF merger directly. The lower
        -- one's output also serves two Versatile Framework machines.
        local function framePlates()
            local code="Desc_IronPlateReinforced_C"
            local hm=bin("2147267460",100100,-79150,16000)
            local c1=bin("2146501829",83650,-73850,14400)
            local paired=bin("2147267459",100100,-79750,16000)
            local first=count(inventoryAt(hm),code)
            local second=count(inventoryAt(paired),code)
            if first<0 or second<0 or first+second<200 then return "warehouse reserve" end
            local spec,floor=c1,100
            if count(inventoryAt(c1),code)<130 then
                spec,floor=hm,math.max(0,200-second)
            end
            local src=inventoryAt(spec)
            local n=count(src,code)
            if n<floor+30 then return "plate reserve" end
            local stacks=src.mInventoryStacks
            local size=src:GetSizeLinear()
            if #stacks~=size then return "check source" end
            local index,qty,item,free
            for i=0,size-1 do
                local t=src:GetItemClassAtIndex(i)
                if valid(t) then
                    if id(t)~=code then return "mixed source" end
                    local amount=stacks[i+1].NumItems
                    if amount>=30 and (not qty or amount<qty) then index,qty,item=i,amount,t end
                elseif not free then free=i end
            end
            if not index or (qty>30 and (not free or not src:CanSplitStackAtIdx(index))) then return "wait for slot" end
            for _,v in ipairs({{"2146833949",66183,-87044,11140},{"2146741671",65911,-88011,11140},{"2147424491",72794,-84198,9508}}) do
                local name="Build_AssemblerMk1_C_"..v[1]
                local m=get(name)
                if m and near(m,v[2],v[3],v[4]) and m:HasPower() and not m:IsProductionPaused() then
                    local recipe=m:GetCurrentRecipe()
                    local dst=m:GetInputInventory()
                    if valid(recipe) and id(recipe)=="Recipe_ModularFrame_C" and inventory(dst)
                        and dst:GetSizeLinear()==2 and dst:IsItemAllowed(item,0) then
                        local rods=dst:GetItemClassAtIndex(1)
                        local material=dst:GetItemClassAtIndex(0)
                        local before=dst:GetNumItems(item)
                        if (not valid(material) or id(material)==code) and before<3 and valid(rods)
                            and id(rods)=="Desc_IronRod_C" and dst:GetNumItems(rods)>=60 then
                            local event={item=code,from=spec[1],to=name,before=before,source=n,quantity=30,time=gs:GetTimeSeconds(world)}
                            state.proposal=event
                            if not commit then return "ready" end
                            if qty>30 then
                                src:SplitStackAtIdx(index,30)
                                local found
                                for i=0,size-1 do
                                    if stacks[i+1].NumItems==30 and valid(src:GetItemClassAtIndex(i)) then found=i;break end
                                end
                                assert(found and src:GetNumItems(item)==n,"Check plate split")
                                index=found
                            end
                            local ok=StaticFindObject("/Script/FactoryGame.Default__FGInventoryLibrary"):MoveInventoryItem(src,index,dst,0)
                            assert(ok and src:GetNumItems(item)==n-30 and dst:GetNumItems(item)==before+30,"Check plate delivery")
                            state.plateReceipts=state.plateReceipts or {}
                            state.plateReceipts[v[1]]=event
                            state.last=event
                            state.totals[code]=(state.totals[code] or 0)+30
                            state.loads=state.loads+1
                            return "sent"
                        end
                    end
                end
            end
            return "holding"
        end
        -- C3 outputs. The legacy heavy frame manufacturer has no input dock.
        -- Top up its first slot only when the other three ingredients are present.
        -- Whole surplus stacks go to the two HM-1 bays instead.
        local function eastern()
            local framesOut=bin("2147112479",131350,-850,18800)
            local platesOut=bin("2147112478",130650,-850,18800)
            local code="Desc_ModularFrame_C"
            local name="Build_ManufacturerMk1_C_2146929165"
            local m=get(name)
            if not m or not near(m,67150,-83863,11140) then return "check manufacturer" end
            local recipe=m:GetCurrentRecipe()
            if not valid(recipe) or id(recipe)~="Recipe_ModularFrameHeavy_C" then return "recipe" end
            local src,dst=inventoryAt(framesOut),m:GetInputInventory()
            local total=count(src,code)
            if total<0 or not inventory(dst) or dst:GetSizeLinear()~=4 then return "check inventory" end
            local ready=m:HasPower() and not m:IsProductionPaused()
            local t=dst:GetItemClassAtIndex(0)
            if valid(t) and id(t)~=code then return "check frame slot" end
            local before=valid(t) and dst:GetNumItems(t) or 0
            for slot,part in ipairs({{"Desc_SteelPipe_C",20},{"Desc_SteelPlateReinforced_C",5},{"Desc_IronScrew_C",120}})do
                local item=dst:GetItemClassAtIndex(slot)
                if not valid(item) or id(item)~=part[1] or dst:GetNumItems(item)<part[2] then ready=false end
            end
            local stacks=src.mInventoryStacks
            if #stacks~=src:GetSizeLinear() then return "check stacks" end
            local index,item,amount
            for i=0,#stacks-1 do
                local v=src:GetItemClassAtIndex(i)
                if valid(v) then
                    if id(v)~=code then return "mixed frame dock" end
                    local n=stacks[i+1].NumItems
                    if not index and n>=4 and n<=40 then index,item,amount=i,v,n end
                end
            end
            if ready and before<10 and index and dst:IsItemAllowed(item,0) then
                local event={item=code,from=framesOut[1],to=name,source=total,before=before,quantity=amount,time=gs:GetTimeSeconds(world)}
                state.proposal=event
                if not commit then return "ready" end
                local ok=StaticFindObject("/Script/FactoryGame.Default__FGInventoryLibrary"):MoveInventoryItem(src,index,dst,0)
                assert(ok and src:GetNumItems(item)==total-amount and dst:GetNumItems(item)==before+amount,"Reconcile C3 frames")
                state.last=event
                state.c3Delivery=event
                state.c3Frames=(state.c3Frames or 0)+amount
                state.totals[code]=(state.totals[code] or 0)+amount
                state.loads=state.loads+1
                return "sent"
            end
            for _,r in ipairs({
                {"ModularFrame",framesOut,bin("2147267359",102300,-87150,16000),0,2350,50,50},
                {"ModularFrame",framesOut,bin("2147267358",102300,-87750,16000),0,2350,50,50},
                {"IronPlate",platesOut,bin("2147267554",102300,-87150,14800),0,9400,200,200},
                {"IronPlate",platesOut,bin("2147267553",102300,-87750,14800),0,9400,200,200}
            }) do
                local result=line(r)
                if result=="sent" or result=="ready" then
                    if result=="sent" then state.c3Storage=state.last end
                    return result
                end
            end
            return not ready and "other inputs" or before>=10 and "stocked" or "accumulating"
        end
        for i,r in ipairs(lines) do
            local result=line(r)
            state.checks[r[1]..i]=result
            if result=="sent" or result=="ready" then return result end
        end
        if not state.proposal then
            local res=line(alternatePlate)
            state.checks.pairedPlate=res
            if res=="sent" or res=="ready" then return res end
        end
        if cfg.c2=="2146423506" and not state.proposal then
            local last=get("Build_ConstructorMk1_C_2146423544")
            if not last or not near(last,84150,-71500,16000) or not last:HasPower() then return "C2 offline" end
            for i,r in ipairs(deck)do
                local res=line(r)
                state.checks[r[1]..i]=res
                if res=="sent" or res=="ready" then return res end
            end
            local res=supplement()
            state.checks.computerCable=res
            if res=="sent" or res=="ready" then return res end
        end
        if cfg.frames=="2146698462" and not state.proposal and not state.frameFault then
            local ok,result=pcall(frames)
            if not ok then state.frameFault=tostring(result)
            else
                state.checks.frameScrews=result
                if result=="sent" or result=="ready" then return result end
            end
        end
        if cfg.framePlates=="2146929165" and not state.proposal and not state.plateFault then
            local ok,result=pcall(framePlates)
            if not ok then state.plateFault=tostring(result)
            else
                state.checks.framePlates=result
                if result=="sent" or result=="ready" then return result end
            end
        end
        if cfg.c3=="2147112479" and not state.proposal and not state.c3Fault then
            local ok,result=pcall(eastern)
            if not ok then state.c3Fault=tostring(result)
            else
                state.checks.c3=result
                if result=="sent" or result=="ready" then return result end
            end
        end
        -- N2. Reorder to a small working inventory, including belt travel time.
        -- Never compete for scarce heavy frames with Adaptive Control Units.
        local function fusion()
            local blender=get("Build_Blender_C_2146934711")
            if not blender or not near(blender,91250,96850,12000) or not blender:HasPower()
                or blender:IsProductionPaused() then return "offline" end
            local recipe=blender:GetCurrentRecipe()
            if not valid(recipe) or id(recipe)~="Recipe_FusedModularFrame_C" then return "recipe" end
            local out=count(inventoryAt(bin("2146934603",86750,97100,12000)),"Desc_ModularFrameFused_C")
            if out<0 or out>=500 then return "check dispatch" end
            local code="Desc_ModularFrameHeavy_C"
            local feed=blender:GetInputInventory()
            if not inventory(feed) then return "wait for blender" end
            local have=0
            for i=0,feed:GetSizeLinear()-1 do
                local t=feed:GetItemClassAtIndex(i)
                if valid(t) and id(t)==code then have=feed:GetNumItems(t) end
            end
            local now=gs:GetTimeSeconds(world)
            local dock=bin("2146934606",88850,97100,12000)
            local dst=inventoryAt(dock)
            if have<=12 and count(dst,code)==0 and (not state.n2Time or now-state.n2Time>=180) then
                -- The trip from dock to blender can exceed one cycle.
                -- Release a smaller batch only with an entire finished
                -- ACU lot on hand. Always return 40 before belts can run.
                local key="Build_ManufacturerMk1_C_2147395437"
                local acu=get(key)
                if not acu or not near(acu,65801.64,-92662.65,11140.49) then return "check ACU" end
                local r=acu:GetCurrentRecipe()
                local src=acu:GetInputInventory()
                if not valid(r) or id(r)~="Recipe_SpaceElevatorPart_5_C" or not inventory(src)
                    or not acu:HasPower() or acu:IsProductionPaused() then return "check ACU" end
                local item=src:GetItemClassAtIndex(2)
                local held=valid(item) and id(item)==code and src:GetNumItems(item) or 0
                local quantity=held-40
                local released=held==50
                if have<=6 and held>=45 and held<50 then
                    released=count(acu:GetOutputInventory(),"Desc_SpaceElevatorPart_5_C")>=20
                end
                if released and src.mInventoryStacks[3].NumItems==held and src:IsItemAllowed(item,2)
                    and dst:GetSizeLinear()>=2 and dst:GetCanBeRearranged() and dst:IsItemAllowed(item,0) then
                    local event={item=code,from=key,to=dock[1],source=held,before=0,quantity=quantity,time=now}
                    state.proposal=event
                    if not commit then return "ready" end
                    local lib=StaticFindObject("/Script/FactoryGame.Default__FGInventoryLibrary")
                    assert(lib:MoveInventoryItem(src,2,dst,0),"N2 issue declined")
                    local ok=pcall(function()
                        assert(src:GetNumItems(item)==0 and dst:GetNumItems(item)==held and dst:CanSplitStackAtIdx(0))
                        dst:SplitStackAtIdx(0,quantity)
                    end)
                    assert(lib:MoveInventoryItem(dst,0,src,2),"Check ACU reserve")
                    assert(ok and src:GetNumItems(item)==40 and dst:GetNumItems(item)==quantity,"Reconcile N2 lot")
                    state.last,state.n2Time,state.n2Frames=event,now,event
                    state.loads=state.loads+1
                    state.totals[code]=(state.totals[code] or 0)+quantity
                    return "sent"
                end
            end
            -- HM-1 upper shared bins can fill with resin. Leave the R1 casing bay alone.
            local receiving=bin("2146934710",89700,97100,12000)
            local result=line({"AluminumCasing",bin("2147267458",102300,-79150,16000),receiving,1500,599,200,200})
            for _,bay in ipairs({bin("2147267656",100100,-79750,14800),bin("2147267457",102300,-79750,16000)}) do
                if result~="reserve" and result~="accumulating" then break end
                if inventoryAt(bay) then result=line({"AluminumCasing",bay,receiving,1500,599,200,200}) end
            end
            return result
        end
        if cfg.n2=="2146934711" and not state.proposal and not state.n2Fault then
            local ok,result=pcall(fusion)
            if not ok then state.n2Fault=tostring(result)
            else
                state.checks.n2=result
                if result=="sent" then state.n2Delivery=state.last end
                if result=="sent" or result=="ready" then return result end
            end
        end
        -- C4. Dispatch directly to the legacy pipe slot first. The stock
        -- available for the Tier 8 milestone is the surplus delivered to HM-1.
        local function northSteel()
            for j,n in ipairs({"2146579322","2146579321","2146579320"}) do
                local m=get("Build_ConstructorMk1_C_"..n)
                if not m or not near(m,57650+j*1000,-111450,12800) or
                    not m:HasPower() or m:IsProductionPaused() then return "offline" end
                local r=m:GetCurrentRecipe()
                if not valid(r) or id(r)~="Recipe_SteelPipe_C" then return "constructor recipe" end
            end
            local pipe="Desc_SteelPipe_C"
            local out=bin("2146579247",62850,-111400,12800)
            local dock=bin("2146579248",61950,-111400,12800)
            local src,receive=inventoryAt(out),inventoryAt(dock)
            local total,have=count(src,pipe),count(receive,"Desc_SteelIngot_C")
            if have<0 or total<0 then return "check docks" end
            local name="Build_ManufacturerMk1_C_2146929165"
            local heavy=get(name)
            if not heavy or not near(heavy,67150,-83863,11140) then return "check manufacturer" end
            local recipe=heavy:GetCurrentRecipe()
            if not valid(recipe) or id(recipe)~="Recipe_ModularFrameHeavy_C" then return "check heavy frames" end
            local input=heavy:GetInputInventory()
            if not inventory(input) or input:GetSizeLinear()~=4 then return "check slots" end
            local t=input:GetItemClassAtIndex(1)
            if valid(t) and id(t)~=pipe then return "check pipe slot" end
            local before=valid(t) and input:GetNumItems(t) or 0
            if before<=60 and total>=24 and heavy:HasPower() and not heavy:IsProductionPaused() then
                local stacks=src.mInventoryStacks
                if #stacks~=src:GetSizeLinear() then return "check stacks" end
                for i=0,src:GetSizeLinear()-1 do
                    local part=src:GetItemClassAtIndex(i)
                    local n=stacks[i+1].NumItems
                    if valid(part) and id(part)==pipe and n>=24 and n+before<=200 and input:IsItemAllowed(part,1) then
                        local event={item=pipe,from=out[1],to=name,source=total,before=before,quantity=n,time=gs:GetTimeSeconds(world)}
                        state.proposal=event
                        if not commit then return "ready" end
                        local ok=StaticFindObject("/Script/FactoryGame.Default__FGInventoryLibrary"):MoveInventoryItem(src,i,input,1)
                        assert(ok and src:GetNumItems(part)==total-n and input:GetNumItems(part)==before+n,"Reconcile C4 pipe")
                        state.c4Delivery=event
                        state.last=event
                        state.loads=state.loads+1
                        state.totals[pipe]=(state.totals[pipe] or 0)+n
                        return "sent"
                    end
                end
            end
            local limited=false
            if have<=215 and total<400 then
                -- These four foundries also serve original belts. Require both
                -- raw feeds at the donating foundry and leave at least 145 ingots in the other outputs.
                local rows,sum={},0
                for i,k in ipairs({"2146732626","2146732099","2146731495","2146714385"}) do
                    local key="Build_FoundryMk1_C_"..k
                    local foundry=get(key)
                    if not foundry or not near(foundry,62777-i*1000,-100329,11796)
                        or not foundry:HasPower() or foundry:IsProductionPaused() then return "foundry offline" end
                    local r=foundry:GetCurrentRecipe()
                    if not valid(r) or id(r)~="Recipe_IngotSteel_C" then return "steel recipe" end
                    local inv=foundry:GetInputInventory()
                    if not inventory(inv) or inv:GetSizeLinear()~=2 then return "check feed" end
                    local fed=true
                    for j,code in ipairs({"Desc_OreIron_C","Desc_Coal_C"}) do
                        local part=inv:GetItemClassAtIndex(j-1)
                        if valid(part) and id(part)~=code then return "check feed" end
                        if not valid(part) or inv:GetNumItems(part)<65 then fed=false;limited=true end
                    end
                    local n=count(foundry:GetOutputInventory(),"Desc_SteelIngot_C")
                    if n<0 or n>100 then return "check ingots" end
                    sum=sum+n
                    rows[i]={key,n,fed}
                end
                for j=1,4 do
                    local i=((state.c4Index or 0)+j-1)%4+1
                    local key,n=rows[i][1],rows[i][2]
                    if rows[i][3] and n>=90 and sum-n>=145 then
                        local result=line({"SteelIngot",{key},dock,0,215,90,100})
                        if result=="sent" then state.c4Index=i;state.c4Intake=state.last end
                        if result=="sent" or result=="ready" then return result end
                    end
                end
                -- These two 45/min foundries each feed a 30/min pipe line.
                -- Borrow only after their original downstream inputs have filled.
                if have<90 and sum>=145 then
                    for _,pair in ipairs({
                        {"2147110039",59853,-98104,10146,"2147106556",58719,-98125,10143},
                        {"2146780977",69077,-77140,10496,"2147247020",68977,-76040,10496},
                    }) do
                        local key="Build_FoundryMk1_C_"..pair[1]
                        local donor=get(key)
                        local target=get("Build_ConstructorMk1_C_"..pair[5])
                        if donor and target and near(donor,pair[2],pair[3],pair[4])
                            and near(target,pair[6],pair[7],pair[8])
                            and donor:HasPower() and not donor:IsProductionPaused()
                            and target:HasPower() and not target:IsProductionPaused() then
                            local a,b=donor:GetCurrentRecipe(),target:GetCurrentRecipe()
                            local ore=donor:GetInputInventory()
                            local function stocked(i,code)
                                if not inventory(ore) or ore:GetSizeLinear()~=2 then return false end
                                local item=ore:GetItemClassAtIndex(i)
                                return valid(item) and id(item)==code and ore:GetNumItems(item)>=95
                            end
                            if valid(a) and id(a)=="Recipe_IngotSteel_C"
                                and valid(b) and id(b)=="Recipe_SteelPipe_C"
                                and count(target:GetInputInventory(),"Desc_SteelIngot_C")>=95
                                and stocked(0,"Desc_OreIron_C") and stocked(1,"Desc_Coal_C")
                                and count(donor:GetOutputInventory(),"Desc_SteelIngot_C")>=95 then
                                local result=line({"SteelIngot",{key},dock,0,89,95,100})
                                if result=="sent" then state.c4Intake=state.last end
                                if result=="sent" or result=="ready" then return result end
                            end
                        end
                    end
                end
            end
            if total>=200 then
                for _,dest in ipairs({bin("2147267614",102300,-81950,14800),bin("2147267615",102300,-81350,14800)}) do
                    local result=line({"SteelPipe",out,dest,0,9200,200,200})
                    if result=="sent" then state.c4Storage=state.last end
                    if result=="sent" or result=="ready" then return result end
                end
            end
            return have>215 and "stocked" or limited and "protect ore and coal" or "protect original belts"
        end
        if cfg.c4=="2146579248" and not state.proposal and not state.c4Fault then
            local ok,result=pcall(northSteel)
            if not ok then state.c4Fault=tostring(result)
            else
                state.checks.c4=result
                if result=="sent" or result=="ready" then return result end
            end
        end
        local function beamLot(src,total,depot,code,dst,name,before,index,minimum,limit,floor,lot)
            local stacks=src.mInventoryStacks
            if #stacks~=src:GetSizeLinear() then return "check stacks" end
            local slot,item,qty,free
            for i=0,#stacks-1 do
                local part=src:GetItemClassAtIndex(i)
                if valid(part) then
                    if id(part)~=code then return "mixed source" end
                    local n=stacks[i+1].NumItems
                    if n>=minimum and n<=limit and (not qty or n<qty) then item,slot,qty=part,i,n end
                else free=true end
            end
            if not slot or not dst:IsItemAllowed(item,index) then return "check stock" end
            local split=qty+before>limit or total-qty<floor
            if split then
                if not free or not src:CanSplitStackAtIdx(slot) then return "wait for slot" end
                qty=lot
            end
            local event={item=code,from=depot[1],to=name,source=total,before=before,quantity=qty,time=gs:GetTimeSeconds(world)}
            state.proposal=event
            if not commit then return "ready" end
            if split then
                src:SplitStackAtIdx(slot,qty)
                slot=nil
                for j=0,#stacks-1 do
                    local v=src:GetItemClassAtIndex(j)
                    if valid(v) and id(v)==code and stacks[j+1].NumItems==qty then slot=j;break end
                end
                assert(slot and src:GetNumItems(item)==total,"Check beam split")
            end
            local ok=StaticFindObject("/Script/FactoryGame.Default__FGInventoryLibrary"):MoveInventoryItem(src,slot,dst,index)
            assert(ok and src:GetNumItems(item)==total-qty and dst:GetNumItems(item)==before+qty,"Reconcile beam dispatch")
            state.last=event
            if code=="Desc_Cement_C" then
                state.beamConcrete=(state.beamConcrete or 0)+qty
                state.beamDelivery=event
            else state.frameBeamDelivery=event end
            state.totals[code]=(state.totals[code] or 0)+qty
            state.loads=state.loads+1
            return "sent"
        end
        -- Top up the last northern beam assembler from the C1 dispatch bin.
        -- Keep the original belt connected and give the warehouse first call.
        local function beamConcrete()
            local name="Build_AssemblerMk1_C_2146249332"
            local m=get(name)
            if not m or not near(m,62577,-104029,11847) or not m:HasPower() or m:IsProductionPaused() then return "offline" end
            local r=m:GetCurrentRecipe()
            if not valid(r) or id(r)~="Recipe_EncasedIndustrialBeam_C" then return "recipe" end
            local dst=m:GetInputInventory()
            if not inventory(dst) or dst:GetSizeLinear()~=2 then return "inlet" end
            local beam,part=dst:GetItemClassAtIndex(0),dst:GetItemClassAtIndex(1)
            if not valid(beam) or id(beam)~="Desc_SteelPlate_C" or dst:GetNumItems(beam)<48 then return "wait for beams" end
            local code="Desc_Cement_C"
            if valid(part) and id(part)~=code then return "concrete slot" end
            local before=valid(part) and dst:GetNumItems(part) or 0
            if before>72 then return "stocked" end
            local route=lines[7]
            if count(inventoryAt(route[3]),code)<3000 then return "warehouse reserve" end
            local src=inventoryAt(route[2])
            local n=count(src,code)
            if n<920 then return "C1 reserve" end
            return beamLot(src,n,route[2],code,dst,name,before,1,120,500,800,120)
        end
        if cfg.beams=="2146249332" and not state.proposal and not state.beamFault then
            local ok,result=pcall(beamConcrete)
            if not ok then state.beamFault=tostring(result)
            else
                state.checks.beams=result
                if result=="sent" or result=="ready" then return result end
            end
        end
        -- The northern beam output is picked up by HM-1. Return only surplus
        -- to the heavy-frame line, leaving its southern belt in service.
        local function frameBeams()
            local code="Desc_SteelPlateReinforced_C"
            local depot=bin("2147267426",100100,-81350,16000)
            local src=inventoryAt(depot)
            local total=count(src,code)
            if total<1050 then return "warehouse reserve" end
            local name="Build_ManufacturerMk1_C_2146929165"
            local m=get(name)
            if not m or not near(m,67150,-83863,11140) or not m:HasPower() or m:IsProductionPaused() then return "offline" end
            local recipe=m:GetCurrentRecipe()
            if not valid(recipe) or id(recipe)~="Recipe_ModularFrameHeavy_C" then return "check heavy frames" end
            local dst=m:GetInputInventory()
            if not inventory(dst) or dst:GetSizeLinear()~=4 then return "check inlet" end
            local t=dst:GetItemClassAtIndex(2)
            if valid(t) and id(t)~=code then return "beam slot" end
            local before=valid(t) and dst:GetNumItems(t) or 0
            if before>20 then return "stocked" end
            return beamLot(src,total,depot,code,dst,name,before,2,30,100,1000,50)
        end
        if cfg.frameBeams=="2147267426" and not state.proposal and not state.frameBeamFault then
            local ok,result=pcall(frameBeams)
            if not ok then state.frameBeamFault=tostring(result)
            else
                state.checks.frameBeams=result
                if result=="sent" or result=="ready" then return result end
            end
        end
        -- N3 is last in line behind established Phase 4 deliveries. Stage
        -- finished stacks only, with a separate reserve at each source.
        if cfg.n3=="2145915192" and not state.proposal and not state.n3Fault then
            local function cooling()
                local function ready(name,x,y,recipe)
                    local m=get(name)
                    if not m or not near(m,x,y,13600) or not m:HasPower() or m:IsProductionPaused() then return false end
                    local r=m:GetCurrentRecipe()
                    return valid(r) and id(r)==recipe
                end
                if not ready("Build_Blender_C_2145915192",87800,88250,"Recipe_CoolingSystem_C") or
                    not ready("Build_AssemblerMk1_C_2145915289",84150,88200,"Recipe_HeatSink_C") then
                    return "check cooling line"
                end
                for _,r in ipairs({
                    {"AluminumPlate",bin("2147267619",100100,-83150,14800),bin("2145915191",89350,88000,13600),4000,399,200,200},
                    {"CopperSheet",bin("2147267493",102300,-89350,14800),bin("2145915190",90050,88000,13600),2000,199,200,200},
                    {"Rubber",bin("2147267616",102300,-83750,14800),bin("2145915064",92150,88000,13600),1800,99,200,200}
                }) do
                    local result=line(r)
                    state.checks["N3"..r[1]]=result
                    if result=="sent" then
                        state.n3Delivery=state.n3Delivery or {}
                        state.n3Delivery[r[1]]=state.last
                    end
                    if result=="sent" or result=="ready" then return result end
                end
                return "holding"
            end
            local ok,result=pcall(cooling)
            if not ok then state.n3Fault=tostring(result)
            else
                state.checks.n3=result
                if result=="sent" or result=="ready" then return result end
            end
        end
        -- C5 dispatch. The first loads relieve R3 and cooling demand.
        -- Stop at one hour of production in HM-1. Leave the rest at C5.
        if cfg.c5=="2147379979" and not state.proposal and not state.c5Fault then
            local function sheets()
                local src=bin(cfg.c5,151650,-8550,18800)
                local dst=bin("2147267493",102300,-89350,14800)
                local stock=inventoryAt(dst)
                if not stock then return "warehouse unavailable" end
                local held=count(stock,"Desc_CopperSheet_C")
                if held<0 then return "mixed destination" end
                for _,row in ipairs({{"2147380307",139450},{"2147380199",145450}}) do
                    local m=get("Build_ConstructorMk1_C_"..row[1])
                    if not m or not near(m,row[2],-8600,18800) or not m:HasPower() or m:IsProductionPaused() then
                        return "check C5"
                    end
                    local recipe=m:GetCurrentRecipe()
                    if not valid(recipe) or id(recipe)~="Recipe_CopperSheet_C" then return "check sheet recipe" end
                end
                local result=line({"CopperSheet",src,dst,0,3400,held<2600 and 100 or 200,200})
                if result=="sent" then
                    state.c5Delivery=state.last
                    state.c5Sheets=(state.c5Sheets or 0)+state.last.quantity
                end
                return result
            end
            local ok,result=pcall(sheets)
            if not ok then state.c5Fault=tostring(result)
            else
                state.checks.c5=result
                if result=="sent" or result=="ready" then return result end
            end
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
