-- HM-1 mixed dock. Only an explicit local session file enables the transfer loop.
-- No model, network or disk writes in this control loop.
return function(helpers,scripts,json)
    local state={enabled=false,status="unconfigured",cursor=1,loads=0,version=18}
    local nextAt,knownWorld,fullSince,due=0,nil,{},{}
    local function valid(v) return v and v:IsValid() end
    local function id(v)return v:GetFName():ToString() end
    local function tick(commit)
        local f=io.open(scripts.."/warehouse.json","rb")
        if not f then return "unconfigured" end
        local raw=f:read(65536);f:close()
        local cfg=json.decode(raw)
        if not cfg.enabled and commit then return "disabled" end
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
        if cfg.session~="test" or game:GetSessionName():ToString()~=cfg.session then return "different world" end
        local now=gs:GetTimeSeconds(world)
        if knownWorld~=world:GetAddress() or (state.clock and now<state.clock) then
            due={};fullSince={};nextAt=0;knownWorld=world:GetAddress()
            if not state.clock or now<state.clock then state.lastOilSort=nil end
        end
        state.clock=now
        if state.resumeItem then
            due[state.resumeItem]=now+600
            state.resumeItem=nil
        end
        local lookup={}
        local function get(name)
            local cls=assert(name:match("^(Build_[%w_]+_C)_%d+$"))
            if not lookup[cls] then
                local list={}
                for _,v in ipairs(helpers.pilotActors and helpers.pilotActors(world,cls) or FindAllOf(cls) or {}) do
                    if valid(v) and valid(v:GetWorld()) and v:GetWorld():GetAddress()==knownWorld then list[id(v)]=v end
                end
                lookup[cls]=list
            end
            return lookup[cls][name]
        end
        local a,b=get(cfg.departure),get(cfg.arrival)
        local function near(v,x,y,z)
            if not v then return false end
            local at=v:K2_GetActorLocation()
            return math.abs(at.X-x)<2 and math.abs(at.Y-y)<2 and math.abs(at.Z-z)<2
        end
        -- Use the feeder bin as a buffer. The first splitter gives this
        -- assembler priority. Slowing it leaves more plastic for computers.
        local function boardBalance()
            local file=io.open(scripts.."/board-priority.json","rb")
            if not file then return end
            local raw=file:read(1024);file:close()
            local spec=json.decode(raw)
            if spec.session~="test" or spec.assembler~="2147042443" then return end
            local cb=get("Build_AssemblerMk1_C_2147042443")
            if not near(cb,62971,-68119,10889) then return {status="missing"} end
            local pending=cb:GetPendingPotential()
            local slow=math.abs(pending-0.1)<0.0001
            if not slow and pending~=1 then return {status="manual",pending=pending} end
            local buffer=get("Build_StorageContainerMk1_C_2146806084")
            local cpu=get("Build_ManufacturerMk1_C_2147401892")
            local other=get("Build_AssemblerMk1_C_2147040993")
            local function number(inv,name,strict)
                if not valid(inv) then return nil end
                local n=0
                for i=0,inv:GetSizeLinear()-1 do
                    local t=inv:GetItemClassAtIndex(i)
                    if valid(t) then
                        if id(t)==name then n=inv:GetNumItems(t)
                        elseif strict then return nil end
                    end
                end
                return n
            end
            local boards=near(buffer,60768,-66732,11218) and number(buffer:GetStorageInventory(),"Desc_CircuitBoard_C",true)
            local plastic=near(cpu,67759,-90774,11141) and number(cpu:GetInputInventory(),"Desc_Plastic_C")
            local loaded=plastic and number(cpu:GetInputInventory(),"Desc_CircuitBoard_C")
            local sheets=number(cb:GetInputInventory(),"Desc_CopperSheet_C")
            local inlet=number(cb:GetInputInventory(),"Desc_Plastic_C") or 0
            local function needsLot()
                if inlet>=192 or not boards or boards<2700 or not loaded or loaded<100 or
                    not plastic or plastic<120 then return false end
                local file=io.open(scripts.."/r2.json","rb")
                if not file then return false end
                local raw=file:read(1024);file:close()
                local ok,c=pcall(json.decode,raw)
                if not ok or type(c)~="table" or c.session~="test" or c.enabled~=true
                    or c.trim~=true or c.dispatch~="2146348319" then return false end
                local function powered(name,x,y,z)
                    local v=get("Build_ManufacturerMk1_C_"..name)
                    return near(v,x,y,z) and v:HasPower() and v
                end
                local sc=powered("2147447445",44660,-85239,11489)
                local out=get("Build_StorageContainerMk2_C_2146645565")
                local feed=get("Build_StorageContainerMk2_C_2146348320")
                if not near(out,83450,-59400,14000) then return false end
                local count=number(out:GetStorageInventory(),"Desc_ModularFrameLightweight_C",true)
                if not count or count>=100 or (count<84 and boards<3000) then return false end
                return sc and (number(sc:GetInputInventory(),"Desc_Plastic_C") or 0)>=105
                    and powered("2146348456",70750,-68550,15800) and powered("2146348390",73800,-68550,15800)
                    and powered("2146645683",77800,-58950,14000)
                    and near(feed,77150,-69000,15800) and number(feed:GetStorageInventory(),"Desc_Plastic_C",true)==0
            end
            local r2=needsLot() or false
            local target=1
            if spec.enabled==true and boards and plastic and loaded and loaded>=80 and
                near(other,63313,-67180,10889) and other:HasPower() and other:GetPendingPotential()==1 and
                cb:HasPower() and cpu:HasPower() and cb:GetCurrentMaxPotential()==1 and
                sheets and sheets>0 and
                inlet>=4 and (r2 or (slow and boards>3400 and plastic<170) or (boards>=3750 and plastic<60)) then
                target=0.1
            end
            local r={boards=boards,plastic=plastic,loaded=loaded,pending=pending,target=target,status="steady",r2=r2,inlet=inlet}
            if math.abs(target-pending)>0.0001 then
                r.status="proposed"
                if commit then
                    assert(cb:HasAuthority())
                    cb:SetPendingPotential(target)
                    r.pending=cb:GetPendingPotential()
                    assert(math.abs(r.pending-target)<0.0001,"Board clock declined")
                    r.status="changed"
                    state.lastBalance=r
                end
            end
            return r
        end
        local ok,result=pcall(boardBalance)
        if ok then state.balance=result else state.balance={fault=tostring(result)} end
        if not near(a,74000,-94000,10200) or not near(b,102400,-76000,13600) then return "dock missing" end
        local function linked(v,port,peer)
            if not v then return false end
            for _,e in ipairs(v:K2_GetComponentsByClass(StaticFindObject("/Script/FactoryGame.FGFactoryConnectionComponent")))do
                local c=e:get()
                if valid(c) and id(c)==port then
                    return c:IsConnected() and (not peer or id(c:GetConnection():GetOwner())==peer)
                end
            end
        end
        if not linked(a,"Output2") or not linked(b,"Input1") or not linked(b,"Output2") then return "line disconnected" end
        local dst=b:GetStorageInventory()
        local dock=a:GetStorageInventory()
        if not valid(dst) or not valid(dock) or dst:IsLocked() or dock:IsLocked() then return "busy" end
        local function load(inv)
            local free,count=nil,0
            for i=0,inv:GetSizeLinear()-1 do
                if valid(inv:GetItemClassAtIndex(i)) then count=count+1 elseif not free then free=i end
            end
            return count,free
        end
        -- Only the three former disposal belts. Never draw from their
        -- upstream consumers. HM-1 receives the original stack before sorting.
        if cfg.relief and commit and not state.returnFault then
            local function dispatch()
                local relief=get("Build_ResourceSink_C_2146749158")
                if not near(relief,104400,-78200,16400) or not relief:HasPower() or not linked(relief,"Input0")
                    or not linked(get("Build_ConveyorBeltMk4_C_2147267440"),"ConveyorAny1") then return "check central outlet" end
                local queued,free=load(dst)
                if not free or queued>=3 then return "receiving busy" end
                local points={
                    {"2146730507",58393.594,-66799.966,11280.677,"Build_ConveyorBeltMk4_C_2147353722"},
                    {"2146722842",57400,-59900,11600,"Build_ConveyorBeltMk1_C_2147149147"},
                    {"2146725583",54826.136,-80316.429,10116.013,"Build_ConveyorBeltMk3_C_2147148523"}
                }
                local stock=state.returnTotals or {}
                for j=0,2 do
                    local index=((state.nextReturn or 0)+j)%3+1
                    local row=points[index]
                    local box=get("Build_StorageContainerMk1_C_"..row[1])
                    if near(box,row[2],row[3],row[4]) and linked(box,"Input0",row[5]) and not linked(box,"Output1") then
                        local src=box:GetStorageInventory()
                        if valid(src) and not src:IsLocked() and not src:IsEmpty() then
                            local idx=src:GetFullestStackIndex()
                            assert(idx>=0 and idx<src:GetSizeLinear(),"Return stack unavailable")
                            local t=src:GetItemClassAtIndex(idx)
                            assert(valid(t),"Return item missing")
                            local key=id(t)
                            assert((index==1 and (key=="Desc_Plastic_C" or key=="Desc_Rubber_C"))
                                or (index~=1 and key=="Desc_PolymerResin_C"),"Unexpected return "..key)
                            assert(dst:IsItemAllowed(t,free),"Receiving blocked")
                            local from,to=src:GetNumItems(t),dst:GetNumItems(t)
                            local moved=StaticFindObject("/Script/FactoryGame.Default__FGInventoryLibrary"):MoveInventoryItem(src,idx,dst,free)
                            local delta=from-src:GetNumItems(t)
                            assert(moved and delta>0 and delta<=200 and delta==dst:GetNumItems(t)-to,"Return receipt uncertain")
                            stock[key]=(stock[key] or 0)+delta
                            state.returnTotals=stock
                            state.lastReturn={source=row[1],item=key,quantity=delta,at=now}
                            state.nextReturn=index%3
                            return "sent"
                        end
                    end
                end
                return "empty"
            end
            local ok,value=pcall(dispatch)
            if ok then state.returns=value else state.returnFault=tostring(value) end
        end
        -- One native stack per pass from an audited local buffer into its
        -- matching central pair. A floor is left for belts and project draws.
        -- If the first plastic bay fills, use the guarded receiver and let
        -- both physical sorters try storage before central overflow.
        if cfg.relief and cfg.surplus and commit and not state.spillFault then
            local function spill()
                local specs={
                    {"IronScrew",2146992736,7500,7556},{"IronScrew",2147170317,7500,7556},
                    {"Cable",2146423505,400,7655,2},{"Cement",2146501830,500,7621,2},
                    {"HighSpeedWire",2146365857,3000,7552},
                    {"CopperSheet",2147057848,1000,7493},{"CopperSheet",2143720648,1000,7493},
                    {"Motor",2146985271,150,7363},{"Motor",2146966135,150,7363},
                    {"SteelPlate",2147195874,1400,7495},{"SteelPlateReinforced",2147456999,700,7426},
                    {"SteelPipe",2144276355,1200,7615},{"IronPlate",2147387813,1600,7554},
                    {"Rubber",2147224626,1000,7617},
                    -- Retain 40 full stacks at each oil field for electronics.
                    -- Backed-up plastic also stops residue for fuel production.
                    {"Plastic",2146310950,8000,7424,2,{171650,-83750,1800}},
                    {"Plastic",2147191911,8000,7424,2,{53250,-20150,13600}}
                }
                local lines={}
                for _,l in ipairs(cfg.lines) do lines[l.item]=l end
                -- Give the other oil field first refusal after each shipment.
                -- A busy mixed dock can otherwise restart every scan at the
                -- same source even as the second plant loses residue for fuel.
                local swapped=state.lastOilSort and state.lastOilSort.source=="Build_StorageContainerMk2_C_2146310950"
                local oil1,oil2=#specs-1,#specs
                if swapped then specs[oil1],specs[oil2]=specs[oil2],specs[oil1] end
                local cursor=state.spillCursor or 0
                if cursor>=oil1 then cursor=oil1-1 end
                for j=0,#specs-1 do
                    local index=(cursor+j)%#specs+1
                    local s=specs[index]
                    local code="Desc_"..s[1].."_C"
                    local l=lines[code]
                    local src=get("Build_StorageContainerMk"..(s[5] or 1).."_C_"..s[2])
                    if s[6] and (not near(src,table.unpack(s[6])) or not l or l.stack~=200) then src=nil end
                    local inv=src and src:GetStorageInventory()
                    if l and valid(inv) and not inv:IsLocked() and not inv:IsEmpty() then
                        local best=inv:GetFullestStackIndex()
                        local t=best>=0 and best<inv:GetSizeLinear() and inv:GetItemClassAtIndex(best) or nil
                        local total=valid(t) and id(t)==code and inv:GetNumItems(t) or 0
                        local floor=math.max(s[3],l.reserve)
                        if total>=floor+l.stack then
                            assert(#inv.mInventoryStacks==inv:GetSizeLinear(),"Check surplus source")
                            local n=inv.mInventoryStacks[best+1].NumItems
                            if n==l.stack then
                                local function send(dest,free,key)
                                    local before=dest:GetNumItems(t)
                                    local ok=StaticFindObject("/Script/FactoryGame.Default__FGInventoryLibrary"):MoveInventoryItem(inv,best,dest,free)
                                    assert(ok and total-inv:GetNumItems(t)==n and dest:GetNumItems(t)-before==n,
                                        "Uncertain surplus receipt")
                                    state.spillTotals=state.spillTotals or {}
                                    state.spillTotals[code]=(state.spillTotals[code] or 0)+n
                                    state.lastSpill={source=id(src),item=code,quantity=n,at=now,to=key,remaining=total-n}
                                    if s[6] then
                                        state.oilPickups=state.oilPickups or {}
                                        state.oilPickups[id(src)]=(state.oilPickups[id(src)] or 0)+n
                                        if dest==dst then state.lastOilSort=state.lastSpill end
                                    end
                                    state.spillCursor=s[6] and 0 or index%#specs
                                    return "sent"
                                end
                                local firstPacked=false
                                for ix=1,2 do
                                    local key="Build_StorageContainerMk2_C_214726"..(s[4]+1-ix)
                                    assert(l.bins[ix]==key,"Check surplus assignment")
                                    local v=get(key)
                                    local dest=v and v:GetStorageInventory()
                                    if valid(dest) and not dest:IsLocked() then
                                        local free=nil
                                        for i=0,dest:GetSizeLinear()-1 do
                                            local other=dest:GetItemClassAtIndex(i)
                                            if valid(other) then assert(id(other)==code,"Mixed central bay")
                                            elseif not free then free=i end
                                        end
                                        if s[6] and ix==1 then
                                            firstPacked=not free and dest:GetSizeLinear()==48 and dest:GetNumItems(t)>9400
                                        elseif s[6] and firstPacked and dest:GetSizeLinear()==48
                                            and cfg.arrival=="Build_StorageContainerMk2_C_2147267246"
                                            and not state.returnFault and (state.returns=="sent" or state.returns=="empty")
                                            and (not state.lastOilSort or now-state.lastOilSort.at>=60) then
                                            -- Reserve space for existing returns. Never bypass
                                            -- the warehouse by transferring to the Sink.
                                            local queued,slot=load(dst)
                                            -- At most three queued stacks after admission.
                                            -- Allow a short residue of plastic from the
                                            -- operating belt when two slots are occupied.
                                            if queued<=2 and slot and dst:GetNumItems(t)<=20 and dst:IsItemAllowed(t,slot) then
                                                return send(dst,slot,cfg.arrival)
                                            end
                                        end
                                        if free and dest:IsItemAllowed(t,free) then return send(dest,free,key) end
                                    end
                                end
                            end
                        end
                    end
                end
                return "holding"
            end
            local ok,value=pcall(spill)
            if ok then state.spill=value else state.spillFault=tostring(value) end
        end
        if commit and now<nextAt then return "cooldown" end
        local queued,slot=load(dock)
        if queued>=2 or not slot or load(dst)>=2 then return "in transit" end
        -- Alternate sources share the same two bins, delivery cooldown and
        -- stock target. Each must independently demonstrate sustained surplus.
        local lines={}
        for _,l in ipairs(cfg.lines) do
            lines[#lines+1]=l
            for _,name in ipairs(l.alternates or {}) do
                assert((l.item=="Desc_Plastic_C" and name=="Build_OilRefinery_C_2147216287")
                    or (l.item=="Desc_IronPlateReinforced_C" and
                    (name=="Build_AssemblerMk1_C_2147406623" or name=="Build_AssemblerMk1_C_2146665913")),
                    "Unverified surplus source")
                local alt={}
                for k,v in pairs(l) do alt[k]=v end
                alt.source=name
                lines[#lines+1]=alt
            end
        end
        for i=1,#lines do
            local index=(state.cursor+i-2)%#lines+1
            local l=lines[index]
            local sample=l.item.."/"..l.source
            local src=get(l.source)
            local first,second=get(l.bins[1]),get(l.bins[2])
            if src and first and second and l.item~="Desc_Coal_C" and now>=(due[l.item] or 0) then
                local inv,output
                if src:IsA("/Script/FactoryGame.FGBuildableStorage") and src~=a and src~=b and l.reserve>0 then
                    inv=src:GetStorageInventory()
                elseif src:IsA("/Script/FactoryGame.FGBuildableTrainPlatformCargo") and l.item=="Desc_Cement_C"
                    and l.reserve>=2000 and not src:GetIsInLoadMode() and not src:IsLoadUnloading() then
                    inv=src:GetInventory()
                elseif src:IsA("/Script/FactoryGame.FGBuildableManufacturer") then
                    inv=src:GetOutputInventory();output=true
                end
                if valid(inv) and not inv:IsLocked() then
                    local item,idx
                    for j=inv:GetSizeLinear()-1,0,-1 do
                        local t=inv:GetItemClassAtIndex(j)
                        if valid(t) and id(t)==l.item then
                            item=t;idx=j
                            local best=inv:GetFullestStackIndex()
                            if best>=0 and valid(inv:GetItemClassAtIndex(best)) and id(inv:GetItemClassAtIndex(best))==l.item then idx=best end
                            break
                        end
                    end
                    local n=item and inv:GetNumItems(item) or 0
                    -- Wire is made in pairs. A blocked output with 499 can never
                    -- reach 500. Keep the native stack limit for the receipt,
                    -- and never relax the floors on storage or railway sources.
                    local tolerance=0
                    if output and l.reserve==0 then
                        if l.item=="Desc_Wire_C" and l.stack==500 then tolerance=1
                        elseif l.item=="Desc_IronRod_C" and l.stack==200 then tolerance=1 end
                    end
                    -- This refinery feeds two manufacturers and a smart overflow
                    -- outlet. Sample both input buffers read-only. Withdraw only
                    -- from the named refinery when both consumers are satisfied.
                    local plastic=l.item=="Desc_Plastic_C"
                    local enough=item and n>=l.stack+l.reserve-tolerance
                    local ready=true
                    -- E1 claims complete lots of 10+ at 17 or fewer in its inlet.
                    -- Its manufacturer almost never reaches a full stack of 50.
                    if l.item=="Desc_ComputerSuper_C" and (l.target==150 or l.target==50) then
                        local ads=get("Build_AssemblerMk1_C_2146587530")
                        local function recipe(m,expected)
                            local r=m:GetCurrentRecipe()
                            return valid(r) and id(r)==expected and m:HasPower() and not m:IsProductionPaused()
                        end
                        local ok=output and l.source=="Build_ManufacturerMk1_C_2147447445"
                            and l.stack==50 and l.reserve==0 and l.bins[1]=="Build_StorageContainerMk2_C_2147267420"
                            and l.bins[2]=="Build_StorageContainerMk2_C_2147267419"
                            and near(src,44660,-85239,11489) and near(ads,73400,-68950,14000)
                            and recipe(src,"Recipe_ComputerSuper_C") and recipe(ads,"Recipe_SpaceElevatorPart_7_C")
                        local input=ok and ads:GetInputInventory()
                        local reserve=-1
                        if valid(input) and not input:IsLocked() and input:GetSizeLinear()==2 then
                            local sc=input:GetItemClassAtIndex(1)
                            if not valid(sc) then reserve=0
                            elseif id(sc)==l.item then reserve=input:GetNumItems(sc) end
                        end
                        local stored=item and first:GetStorageInventory():GetNumItems(item)+second:GetStorageInventory():GetNumItems(item) or 0
                        -- At 12 or fewer E1 cycles, leave output for the next E1 shipment.
                        enough=ok and reserve>12 and (reserve>17 or stored<50) and n>=4 and n<=50
                        state.supercomputer={available=n,inlet=reserve,eligible=enough}
                    end
                    if plastic then
                        assert(output and (l.source=="Build_OilRefinery_C_2147436446" or
                            l.source=="Build_OilRefinery_C_2147216287") and
                            l.stack==200 and l.reserve==0 and l.target>=200 and l.target<=1200,
                            "Check computer supply before changing the plastic line")
                        local function available(name)
                            local user=get(name)
                            if not user or not item then return 0 end
                            local inputs=user:GetInputInventory()
                            return valid(inputs) and not inputs:IsLocked() and inputs:GetNumItems(item) or 0
                        end
                        -- A running computer consumes a batch between polls.
                        -- Allow one cycle to refill. Never send while refilling.
                        local aCount=available("Build_ManufacturerMk1_C_2147401892")
                        local bCount=available("Build_ManufacturerMk1_C_2147447445")
                        ready=aCount==200 and bCount==200
                        enough=n>=20 and aCount>=190 and bCount>=190 and (ready or fullSince[sample]~=nil)
                        state.plasticSources=state.plasticSources or {}
                        state.plasticSources[l.source]={available=n,eligible=ready and enough,
                            computer=aCount,supercomputer=bCount,seconds=math.floor(now-(fullSince[sample] or now))}
                    end
                    if not enough then fullSince[sample]=nil
                    elseif dock:IsItemAllowed(item,slot) then
                        local before=dock:GetNumItems(item)
                        local inBins=first:GetStorageInventory():GetNumItems(item)+second:GetStorageInventory():GetNumItems(item)
                        fullSince[sample]=fullSince[sample] or now
                        -- The two computer refineries also supply residual fuel.
                        -- Once both storage bays are packed, let one nearly full
                        -- output ride the original feeder through both sorters.
                        -- The normal 600 s item cooldown covers BOTH refineries.
                        local relief=plastic and cfg.relief and cfg.surplus and n>=180 and n<=200
                            and cfg.departure=="Build_StorageContainerMk2_C_2147221397"
                            and cfg.arrival=="Build_StorageContainerMk2_C_2147267246"
                            and l.bins[1]=="Build_StorageContainerMk2_C_2147267424"
                            and l.bins[2]=="Build_StorageContainerMk2_C_2147267423"
                            and first:GetStorageInventory():GetNumItems(item)>9400
                            and second:GetStorageInventory():GetNumItems(item)>9400
                            and not state.returnFault and not state.spillFault
                            and (state.returns=="empty" or state.returns=="sent")
                            and queued==0 and commit
                        if ready and before==0 and dst:GetNumItems(item)==0 and (inBins<l.target-tolerance or relief) and
                            (not output or now-fullSince[sample]>=120) then
                            local event={from=l.source,item=l.item,available=n,atWarehouse=inBins}
                            if relief then event.route="central overflow" end
                            state.proposal=event
                            if not commit then return "ready" end
                            StaticFindObject("/Script/FactoryGame.Default__FGInventoryLibrary"):MoveInventoryItem(inv,idx,dock,slot)
                            event.quantity=n-inv:GetNumItems(item)
                            assert(event.quantity>0 and event.quantity<=l.stack and event.quantity==dock:GetNumItems(item)-before,
                                "unexpected stock delta")
                            if l.item=='Desc_ComputerSuper_C' then state.scDelivery=event end
                            state.last=event;state.loads=state.loads+1;state.cursor=index%#lines+1
                            nextAt=now+30;due[l.item]=now+600
                            for _,line in ipairs(lines) do
                                if line.item==l.item then fullSince[line.item.."/"..line.source]=nil end
                            end
                            return "sent"
                        end
                    end
                end
            end
        end
        return "holding"
    end
    local function poll(commit)
        if state.fault or state.stopped then return state end
        local ok,value=pcall(tick,commit)
        if ok then state.status=value;state.enabled=value~="unconfigured" and value~="disabled"
        else state.status="stopped";state.fault=tostring(value);print("[HM-1] "..state.fault) end
        return state
    end
    LoopInGameThreadWithDelay(10000,function()poll(true) end)
    return function(op) if op=="preview" then return poll(false) elseif op=="start" then return poll(true) end;return state end
end
