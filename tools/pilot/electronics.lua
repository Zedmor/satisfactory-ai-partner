-- R2 startup supply: one measured issue per tick. Independent of the builder.
return function(h,scripts,json)
    local state={version=17,totals={},loads=0,status="waiting",finishLots=0}
    local function valid(v)return v and v:IsValid()end
    local function id(v)return v:GetFName():ToString()end
    local function poll(commit)
        local f=io.open(scripts.."/r2.json","rb")
        if not f then return "unconfigured" end
        local raw=f:read(1024);f:close()
        local cfg=json.decode(raw)
        if cfg.session~="test" or cfg.dispatch~="2146348319" then return "unconfigured" end
        if commit and cfg.enabled~=true then return "disabled" end
        local w,pc,gs=h.GetWorld(),h.GetPlayerController(),h.GetGameplayStatics()
        if not valid(w) or not valid(pc) or not valid(gs) or gs:IsGamePaused(w) then return "waiting" end
        local pawn=valid(pc) and pc.Pawn
        if not valid(pawn) or not pawn:HasAuthority() then return "waiting" end
        if not pawn:IsA("/Script/FactoryGame.FGCharacterPlayer") and
            not (pawn:IsA("/Script/FactoryGame.FGWheeledVehicle") and pawn:HasActiveDriver()) then
            return "waiting"
        end
        local game=gs:GetGameState(w)
        if not valid(game) or not game:IsA("/Script/FactoryGame.FGGameState")
            or game:GetSessionName():ToString()~=cfg.session or gs:GetTimeSeconds(w)<15 then return "waiting" end
        local map={}
        local function get(cls,suffix,x,y,z)
            local k="Build_"..cls.."_C"
            if not map[k] then
                local t={}
                for _,v in ipairs(h.pilotActors(w,k)) do
                    if valid(v) and valid(v:GetWorld()) and v:GetWorld():GetAddress()==w:GetAddress() then t[id(v)]=v end
                end
                map[k]=t
            end
            local o=map[k][k.."_"..suffix]
            if o then
                local p=o:K2_GetActorLocation()
                if math.abs(p.X-x)<3 and math.abs(p.Y-y)<3 and math.abs(p.Z-z)<3 then return o end
            end
        end
        local function bin(suffix,x,y,z,tier)
            return get("StorageContainerMk"..(tier or 2),suffix,x,y,z)
        end
        local function inv(o,source)
            if not o then return end
            local v
            if source then
                if o:HasPower() then v=o:GetInputInventory() end
            else v=o:GetStorageInventory() end
            if valid(v) and not v:IsLocked() then return v end
        end
        local function stock(v,code,mixed)
            if not v then return end
            local n=v:GetSizeLinear()
            if n<1 or n>128 then return end
            local item,slot,free,other
            for i=0,n-1 do
                local t=v:GetItemClassAtIndex(i)
                if valid(t) then
                    if id(t)==code then item=t;slot=i
                    elseif not mixed then return end
                elseif free==nil then free=i elseif other==nil then other=i end
            end
            return item and v:GetNumItems(item) or 0,item,slot,free,other
        end
        local a=get("ManufacturerMk1",2146348456,70750,-68550,15800)
        local b=get("ManufacturerMk1",2146348390,73800,-68550,15800)
        local radio=get("ManufacturerMk1",2146645683,77800,-58950,14000)
        local count=stock(inv(bin(2146645565,83450,-59400,14000)),"Desc_ModularFrameLightweight_C")
        state.proposal=nil
        if not a or not b or not radio or not a:HasPower() or not b:HasPower() or not radio:HasPower() or not count then return "check halls" end
        local polymer=cfg.polymer=="2147191911"
        if cfg.acu~=nil and (cfg.acu~="2147395437" or cfg.supercomputer~="2147447445") then return "unconfigured" end
        if cfg.supercomputer~=nil and (not polymer or cfg.supercomputer~="2147447445") then return "unconfigured" end
        if cfg.r3~=nil and (not polymer or cfg.r3~="2146484015") then return "unconfigured" end
        if cfg.east~=nil and (not cfg.r3 or cfg.east~="2146310950") then return "unconfigured" end
        if cfg.polymer~=nil and not polymer then return "unconfigured" end
        if count>=100 and not polymer then return "radio batch ready" end
        local function move(code,src,dst,min,max,reserve,trigger,split,inputSlot,output)
            local s,d
            if output then
                assert(code=="Desc_CopperSheet_C" and not split and not inputSlot and min==200 and max==200)
                s=src:GetOutputInventory()
                if not valid(s) or s:IsLocked() then return "busy output" end
                -- Constructors may expose unused slots. stock() rejects a
                -- mixed output, and the selected slot must hold a full stack.
                state.outputSlots=s:GetSizeLinear()
                if state.outputSlots<1 or state.outputSlots>8 then return "check output slots" end
            else s=inv(src,split) end
            d=inv(dst,inputSlot~=nil)
            local total,item,i=stock(s,code,split)
            local before,_,_,j,k=stock(d,code,inputSlot~=nil)
            if inputSlot~=nil then
                -- The board assembler takes plastic in slot 1. The two
                -- manufacturers each have a different computer slot.
                local board=code=="Desc_Plastic_C"
                if not before or d:GetSizeLinear()~=(board and 2 or 4) then return "check inlet" end
                local t=d:GetItemClassAtIndex(inputSlot)
                if valid(t) and id(t)~=code then return "check inlet" end
                j=inputSlot
                max=math.min(max,(board and 200 or 50)-before)
            end
            if not total or not before or not j then return "check inventory" end
            if before>trigger then return "stocked" end
            if not item or total<min+reserve then return "reserve" end
            local stacks=s.mInventoryStacks
            assert(#stacks==s:GetSizeLinear())
            if not split then
                local best=0
                for u=1,#stacks do
                    local qty=stacks[u].NumItems
                    if qty>best and qty<=max and total-qty>=reserve then best=qty;i=u-1 end
                end
                if best<min then return "accumulating" end
            end
            local n=stacks[i+1].NumItems
            if split and (n~=total or n<192 or before~=0 or not k or not s:IsItemAllowed(item,i)
                or not d:GetCanBeRearranged() or not d:IsItemAllowed(item,k)) then return "accumulating" end
            local qty=split and max or n
            if qty<min or qty>max or total-qty<reserve or not d:IsItemAllowed(item,j) then return "hold" end
            local receipt={from=id(src),to=id(dst),item=code,source=total,before=before,quantity=qty,time=gs:GetTimeSeconds(w)}
            state.proposal=receipt
            if not commit then return "ready" end
            local lib=StaticFindObject("/Script/FactoryGame.Default__FGInventoryLibrary")
            assert(lib:MoveInventoryItem(s,i,d,j),"R2 issue declined")
            if split then
                local ok=pcall(function()
                    assert(d:GetNumItems(item)==n and s:GetNumItems(item)==0 and d:CanSplitStackAtIdx(j))
                    d:SplitStackAtIdx(j,qty)
                end)
                assert(lib:MoveInventoryItem(d,j,s,i),"Check R2 split return")
                assert(ok,"Check R2 split")
            end
            assert(s:GetNumItems(item)==total-qty and d:GetNumItems(item)==before+qty,"Reconcile R2 receipt")
            state.loads=state.loads+1;state.last=receipt
            state.totals[code]=(state.totals[code] or 0)+qty
            if code=="Desc_Computer_C" then state.dispatch=receipt end
            return "sent"
        end
        local checks={}
        state.checks=checks
        state.finished=nil
        local function done(k,result)
            checks[k]=result
            return result=="sent" or result=="ready"
        end
        local cpu="Desc_Computer_C"
        local r1=bin(2146645568,81150,-59400,14000)
        local inUse=stock(inv(radio,true),cpu,true)
        if count<100 and inUse and inUse<8 and done("radio",move(cpu,bin(2146348319,78050,-69000,15800),r1,2,50,0,2)) then return checks.radio end
        -- During the second campaign C7 and T1 continuously draw down the
        -- R1 dispatch bin. Its level can stay below the first campaign's
        -- 100-unit threshold for hours. Only share with E1 when R1 holds
        -- eight minutes of computers and AS-103 is short of an ingredient.
        -- Below eight computers the refill above still takes precedence.
        local shareACU,shareSC=false,false
        if count<100 and polymer and cfg.acu and cfg.radioBatch==200 and inUse and inUse>=16 then
            local ads=get("AssemblerMk1",2146587530,73400,-68950,14000)
            local recipe=ads and ads:GetCurrentRecipe()
            if valid(recipe) and id(recipe)=="Recipe_SpaceElevatorPart_7_C" and not ads:IsProductionPaused() then
                local inputs=inv(ads,true)
                local controls=stock(inputs,"Desc_SpaceElevatorPart_5_C",true)
                local supers=stock(inputs,"Desc_ComputerSuper_C",true)
                if controls and supers then
                    shareACU,shareSC=controls<12,supers<6
                end
            end
        end
        if polymer and (count>=100 or shareACU or shareSC) and cfg.supercomputer=="2147447445" then
            local sc=get("ManufacturerMk1",2147447445,44660,-85239,11489)
            local recipe=sc and sc:GetCurrentRecipe()
            if not valid(recipe) or id(recipe)~="Recipe_ComputerSuper_C" or sc:IsProductionPaused()
                or not sc:HasPower() then return "check supercomputer" end
            local cpuIn=inv(sc,true)
            local scReady=(count>=100 or shareSC) and (stock(cpuIn,"Desc_CircuitBoardHighSpeed_C",true) or 0)>=2 and
                (stock(cpuIn,"Desc_HighSpeedConnector_C",true) or 0)>=3 and
                (stock(cpuIn,"Desc_Plastic_C",true) or 0)>=28
            local dock=bin(2146348319,78050,-69000,15800)
            if cfg.acu then
                local acu=get("ManufacturerMk1",2147395437,65802,-92663,11140)
                local rec=acu and acu:GetCurrentRecipe()
                local input=inv(acu,true)
                local ac=stock(input,cpu,true)
                local scCount=stock(cpuIn,cpu,true)
                state.inlets={acu=ac,supercomputer=scCount}
                -- An empty AS-103 inlet can also mean the director order is
                -- over. Keep one normal Foreman lot in each output, then
                -- release computers for R1. Check both sides independently.
                local acuFull,scFull=false,false
                if cfg.radioBatch==200 then
                    local function finished(machine,code)
                        local out=machine and machine:GetOutputInventory()
                        if valid(out) and not out:IsLocked() then return stock(out,code) end
                    end
                    local controls=finished(acu,"Desc_SpaceElevatorPart_5_C")
                    local supers=finished(sc,"Desc_ComputerSuper_C")
                    state.finished={acu=controls,supercomputer=supers}
                    acuFull=controls and controls>=20
                    scFull=supers and supers>=10
                    if not supers or scFull then
                        scReady=false
                        checks.supercomputer=scFull and "stocked" or "check output"
                    end
                end
                -- The two fast consumers rarely both hold four computers.
                -- Release small lots against proven downstream runway at AS-103.
                if cfg.radioBatch==200 and count<200 and inUse and inUse<4 and ac and ac>=2
                    and scCount and scCount>=2 and scReady and valid(rec)
                    and id(rec)=="Recipe_SpaceElevatorPart_5_C" and not acu:IsProductionPaused()
                    and (not state.radioAt or gs:GetTimeSeconds(w)-state.radioAt>=120) then
                    local ads=get("AssemblerMk1",2146587530,73400,-68950,14000)
                    local buf=inv(ads,true)
                    local recipe=ads and ads:GetCurrentRecipe()
                    if valid(recipe) and id(recipe)=="Recipe_SpaceElevatorPart_7_C" and not ads:IsProductionPaused()
                        and (stock(buf,"Desc_SpaceElevatorPart_5_C",true) or 0)>=8
                        and (stock(buf,"Desc_ComputerSuper_C",true) or 0)>=8
                        and done("radioSpare",move(cpu,dock,r1,2,4,0,0)) then
                        if commit then state.radioAt=state.dispatch.time;state.radioSpare=state.dispatch end
                        return checks.radioSpare
                    end
                end
                -- Top up the split belt at less than two ACU cycles. If both
                -- are low, give SC the next lot after an ACU delivery.
                if not valid(rec) or id(rec)~="Recipe_SpaceElevatorPart_5_C" or not ac
                    or acu:IsProductionPaused() then checks.acu="offline or wrong recipe"
                elseif state.finished and not state.finished.acu then checks.acu="check output"
                elseif acuFull then checks.acu="stocked"
                elseif count<100 and not shareACU then checks.acu="E1 stocked"
                elseif scReady and scCount and scCount<4 and state.dispatch and state.dispatch.to==id(acu) then
                    checks.acu="supercomputer turn"
                elseif (stock(input,"Desc_SpaceElevatorPart_3_C",true) or 0)<5 or
                    (stock(input,"Desc_CircuitBoard_C",true) or 0)<5 or
                    (stock(input,"Desc_ModularFrameHeavy_C",true) or 0)<1 then checks.acu="other inputs"
                elseif done("acu",move(cpu,dock,acu,2,50,0,3,false,3)) then
                    if commit then state.acuReceipt=state.dispatch end
                    return checks.acu
                end
            end
            if scReady then
                if done("supercomputer",move(cpu,dock,sc,4,50,0,3,false,0)) then
                    if commit then state.scReceipt=state.dispatch end
                    return checks.supercomputer
                end
            end
            -- Spare R2 lots may go to the second R1 batch only after both
            -- E1 consumers have computers or a finished dispatch lot.
            if cfg.radioBatch==200 and cfg.acu and count<200 and inUse and inUse<8 and
                checks.acu=="stocked" and checks.supercomputer=="stocked" and
                done("radio",move(cpu,dock,r1,2,50,0,2)) then return checks.radio end
        end
        local stockroom=bin(2146806084,60768,-66732,11218,1)
        local boards="Desc_CircuitBoard_C"
        local available=stock(inv(stockroom),boards)
        local old=get("ManufacturerMk1",2147401892,67759,-90774,11141)
        local active=inv(old,true)
        if not available or not active or (stock(active,boards,true) or 0)<100 then return "protect computers" end
        -- O2A supplies computers. O2B supplies the R3 rooftop first. Keep one R2 dispatch
        -- buffer for supercomputers even after the first radio batch closes.
        local plastic="Desc_Plastic_C"
        local feed=bin(2146348320,77150,-69000,15800)
        local source=polymer and bin(2147191911,53250,-20150,13600)
        if polymer then
            local dispatch=stock(inv(bin(2146348319,78050,-69000,15800)),cpu)
            local made=stock(inv(source),plastic)
            local held=stock(inv(feed),plastic)
            local east=cfg.east and bin(2146310950,171650,-83750,1800)
            local eastQty=east and stock(inv(east),plastic)
            state.buffers={boards=available,polymer=made,intake=held,computers=dispatch,east=eastQty}
            -- The east bin is dedicated to R3. A missing, locked or mixed
            -- bin leaves the previous west-only policy in force.
            local eastReady=eastQty and eastQty>=100
            if not made or not dispatch or not held then return "check docks" end
            if dispatch>=50 then return "computer buffer ready" end
            if made<32 and held==0 and not eastReady then return "waiting for O2" end
            -- The rooftop is a buffered production run. Do not borrow the
            -- legacy board floor. Release excess to that store once R2 is fed.
            if cfg.r3 then
                local sheet="Desc_CopperSheet_C"
                local copper=bin(2146484017,76950,-69150,17600)
                local resin=bin(2146484016,77650,-69150,17600)
                local out=bin(2146484015,78550,-69150,17600)
                local dest=bin(2146348388,76050,-69000,15800)
                local qty=stock(inv(out),boards)
                local stored=stock(inv(dest),boards)
                local sheets=stock(inv(copper),sheet)
                local fill=stock(inv(resin),plastic)
                state.roof={output=qty,r2=stored,copper=sheets,plastic=fill}
                local ok=qty and stored and sheets and fill
                local onLine=0
                for _,pos in ipairs({{2146484143,72550},{2146484142,73750},{2146484018,75800}}) do
                    local unit=get("AssemblerMk1",pos[1],pos[2],-68950,17600)
                    local rec=unit and unit:GetCurrentRecipe()
                    if not valid(rec) or id(rec)~="Recipe_CircuitBoard_C"
                       or not unit:HasPower() or unit:IsProductionPaused() then ok=false
                    else
                        local held=stock(inv(unit,true),sheet,true)
                        if held then onLine=onLine+held else ok=false end
                    end
                end
                state.roof.onLine=onLine
                for _,unit in ipairs({a,b}) do
                    local rec=unit:GetCurrentRecipe()
                    if not valid(rec) or id(rec)~="Recipe_Computer_C" or unit:IsProductionPaused() then ok=false end
                end
                local function ship(k,code,src,dst,min,reserve,trigger)
                    if not done(k,move(code,src,dst,min,200,reserve,trigger)) then return false end
                    if commit then state[k]=state.last end
                    return true
                end
                if not ok then checks.r3="check R3 machines or docks"
                else
                    local running=(stock(inv(a,true),boards,true) or 0)+(stock(inv(b,true),boards,true) or 0)
                    if qty>=20 and stored<=24 and running<120 and
                        ship("r3Boards",boards,out,dest,20,0,24) then return checks.r3Boards end
                    if running>=60 and qty>=40 and available<1800 and
                        ship("r3Returns",boards,out,stockroom,40,0,1799) then return checks.r3Returns end
                    if qty<200 then
                        local warehouse=bin(2147267493,102300,-89350,14800)
                        -- Recover finished stacks when sheets are backed up. Never
                        -- touch constructor inputs or the warehouse delivery floor.
                        if cfg.sheets=="2147267493" and (stock(inv(warehouse),sheet) or 9999)<3400 then
                            for _,pos in ipairs({{2147273344,54679,-86640,11140},
                                {2147269396,53016,-86854,11151},{2147266539,53450,-86118,11140}}) do
                                local unit=get("ConstructorMk1",table.unpack(pos))
                                local recipe=unit and unit:GetCurrentRecipe()
                                if valid(recipe) and id(recipe)=="Recipe_CopperSheet_C" and unit:HasPower()
                                    and not unit:IsProductionPaused() and not unit:IsProducing()
                                    and (stock(inv(unit,true),"Desc_CopperIngot_C") or 0)>=80
                                    and done("sheetReturns",move(sheet,unit,warehouse,200,200,0,3399,false,nil,true)) then
                                    if commit then
                                        state.sheetReturns=state.last
                                        state.sheetTotal=(state.sheetTotal or 0)+state.last.quantity
                                    end
                                    return checks.sheetReturns
                                end
                            end
                        end
                        local floor=cfg.sheetFloor==2400 and 2400 or 3000
                        if sheets<=90 and (fill>40 or made>=1600 or eastReady) and
                            ship("r3Sheet",sheet,warehouse,copper,100,floor,90) then return checks.r3Sheet end
                        if fill<=160 and (sheets+onLine>=20 or (stock(inv(warehouse),sheet) or 0)>=floor+200) then
                            if eastReady and ship("eastPlastic",plastic,east,resin,100,0,160) then
                                if commit then
                                    state.eastSent=(state.eastSent or 0)+state.last.quantity
                                    state.r3Plastic=state.last
                                end
                                return checks.eastPlastic
                            end
                            if ship("r3Plastic",plastic,source,resin,100,1400,160) then return checks.r3Plastic end
                        end
                    end
                end
            end
            -- The reserve protects board withdrawals. Finish work already
            -- supplied to R2 without touching a further board in the store.
            if available<1800 then
                -- While R2 cannot withdraw boards, help the second legacy
                -- assembler recover. Keep ten minutes of O2 production in reserve.
                if cfg.boardFeed=="2147040993" and count>=100 and made>=632 then
                    local m=get("AssemblerMk1",2147040993,63313,-67179,10889)
                    local recipe=m and m:GetCurrentRecipe()
                    local input=inv(m,true)
                    if not valid(recipe) or id(recipe)~="Recipe_CircuitBoard_C" or m:IsProductionPaused()
                        or (stock(input,"Desc_CopperSheet_C",true) or 0)<40 then
                        checks.boardFeed="check recipe, power and sheets"
                    elseif done("boardFeed",move(plastic,source,m,32,200,600,32,false,1)) then
                        if checks.boardFeed=="sent" then
                            state.boardReceipt=state.last
                            state.boardPlastic=(state.boardPlastic or 0)+state.last.quantity
                        end
                        return checks.boardFeed
                    end
                end
                if (stock(inv(a,true),boards,true) or 0)<4 and (stock(inv(b,true),boards,true) or 0)<4 then
                    return "protect boards"
                end
            end
            for _,m in ipairs({a,b}) do
                local recipe=m:GetCurrentRecipe()
                if not valid(recipe) or id(recipe)~="Recipe_Computer_C" or m:IsProductionPaused() then return "check R2 recipes" end
            end
        end
        if done("board",move(boards,stockroom,bin(2146348388,76050,-69000,15800),40,200,polymer and 1800 or 3200,10)) then return checks.board end
        local cable="Desc_Cable_C"
        local other=stock(inv(bin(2147267655,102300,-79150,14800)),cable)
        if other and done("cable",move(cable,bin(2147267654,102300,-79750,14800),
            bin(2146348389,75350,-69000,15800),50,200,math.max(0,900-other),20)) then return checks.cable end
        if polymer then
            if done("polymer",move(plastic,source,feed,32,200,cfg.r3 and 900 or 0,32)) then return checks.polymer end
            return "holding"
        end
        local sc=inv(get("ManufacturerMk1",2147447445,44660,-85239,11489),true)
        state.buffers={boards=available,computer=stock(active,plastic,true),supercomputer=stock(sc,plastic,true)}
        -- Last 16 radios need 16 computers. With 8 plastic at each inlet,
        -- three lots of 80 cover the remaining 240 without taking any boards.
        local finish=count>=84
        local lot=finish and 80 or 96
        if finish and state.finishLots>=3 then
            checks.plastic="finish lots sent"
        elseif cfg.trim==true and available>=(finish and 2700 or 3000) and (state.buffers.computer or 0)>=120 and (state.buffers.supercomputer or 0)>=105 then
            if done("plastic",move(plastic,get("AssemblerMk1",2147042443,62971,-68119,10889),
                bin(2146348320,77150,-69000,15800),lot,lot,96,0,true)) then
                if finish and checks.plastic=="sent" then state.finishLots=state.finishLots+1 end
                return checks.plastic
            end
        else checks.plastic="protect electronics" end
        return "holding"
    end
    local function tick(commit)
        if state.fault then return state end
        local ok,result=pcall(poll,commit)
        if ok then state.status=result else state.status="stopped";state.fault=tostring(result) end
        return state
    end
    LoopInGameThreadWithDelay(15000,function() tick(true) end)
    return function(command)
        if command=="preview" then return tick(false) end
        return state
    end
end
