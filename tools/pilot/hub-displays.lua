-- One local worker per game process. No movement or inventory changes.
return function(helpers,scripts,json,workers,expectedVersion)
    local state={mode="waiting",ticks=0,writes=0,version=24}
    assert(not expectedVersion or state.version==expectedVersion,"Check display version before scheduling")
    local cursor=1
    local history,cableHistory={},nil
    local known,cache,clock=nil,{},nil
    local function valid(o) return o and o:IsValid() end
    local function id(o) return o:GetFName():ToString() end
    local function read(name)
        local f=io.open(scripts.."/"..name,"rb")
        if f then local raw=f:read(65536);f:close();return json.decode(raw) end
    end
    local colors={ok={.13,1,.55},low={1,.57,.10},empty={1,.12,.06},head={.20,.76,1},info={.65,.80,.99}}
    local function tick()
        local plan=read("hub-signs.json") or read("displays.json")
        if not plan or plan.session~="test" then return "disabled" end
        local w,gs,pc=helpers.GetWorld(),helpers.GetGameplayStatics(),helpers.GetPlayerController()
        if not valid(w) or not valid(gs) or not valid(pc) or gs:IsGamePaused(w) then return "waiting" end
        local pawn=valid(pc) and pc.Pawn
        if not valid(pawn) or not pawn:HasAuthority() then return "waiting" end
        if not pawn:IsA("/Script/FactoryGame.FGCharacterPlayer") and
            not (pawn:IsA("/Script/FactoryGame.FGWheeledVehicle") and pawn:HasActiveDriver()) then
            return "waiting"
        end
        local game=gs:GetGameState(w)
        if not valid(game) or not game:IsA("/Script/FactoryGame.FGGameState") or game:GetSessionName():ToString()~=plan.session then return "waiting" end
        local now=gs:GetTimeSeconds(w)
        if known~=w:GetAddress() or not clock or now<clock then known=w:GetAddress();cache={};history={};cableHistory=nil end
        clock=now
        if now<12 then return "loading" end
        local function each(class,fn)
            for _,v in ipairs(helpers.pilotActors and helpers.pilotActors(w,class) or FindAllOf(class) or {}) do
                if valid(v) and valid(v:GetWorld()) and v:GetWorld():GetAddress()==known then fn(v) end
            end
        end
        local function key(x,y,z)
            return math.floor(x+.5).."/"..math.floor(y+.5).."/"..math.floor(z+.5)
        end
        local function xyz(a)return key(a[1]*100,a[2]*100,a[3]*100) end
        local function locate(class)
            local map={}
            each(class,function(v)
                local q=v:K2_GetActorLocation()
                local k=key(q.X,q.Y,q.Z)
                if map[k]~=nil then map[k]=false else map[k]=v end
            end)
            return map
        end
        local bins,totals,items,rows,groups={},{},{},{},{}
        each("Build_StorageContainerMk2_C",function(v)bins[id(v)]=v end)
        local function count(inv,k)
            assert(valid(inv),"Waiting for inventory")
            local n=inv:GetSizeLinear()
            assert(n>=0 and n<=256)
            local found=nil
            for i=0,n-1 do
                local t=inv:GetItemClassAtIndex(i)
                if valid(t) then
                    local name=id(t)
                    if name~=k then return nil end
                    found=t
                end
            end
            return found and inv:GetNumItems(found) or 0
        end
        local function line(k,t,c) rows[k]={t,c} end
        local all,ready,sorted,active,atTarget=0,0,0,0,0
        local faults,empty,low={},{},nil
        for _,b in ipairs(plan.bays) do
            local g=b.key:sub(1,2)
            groups[g]=groups[g] or {total=0,ok=0,empty=0}
            local group=groups[g]
            local n,tag,status=0,"","info"
            if b.code then
                group.total=group.total+1
                active=active+1
                for _,bid in ipairs(b.bins) do
                    local qty=bins[bid] and count(bins[bid]:GetStorageInventory(),b.code)
                    if qty==nil then
                        faults[b.key]=bins[bid] and "MIXED" or "MISSING"
                        n=0
                        break
                    end
                    n=n+qty
                end
                totals[b.code]=n
                items[b.code]=b
                status=n>=b.target and "ok" or n>0 and "low" or "empty"
                if not faults[b.key] then
                    if status=="empty" then
                        empty[#empty+1]={key=b.key,item=b.short}
                    elseif status=="low" and (not low or n/b.target<low.fraction) then
                        low={key=b.key,item=b.short,fraction=n/b.target,need=b.target-n}
                    end
                end
                if status=="ok" then group.ok=group.ok+1;atTarget=atTarget+1 end
                if status=="empty" then group.empty=group.empty+1 else sorted=sorted+1 end
                tag=faults[b.key] or tostring(n)
            else
                tag=b.short=="COAL" and "RAIL" or b.short=="SPARE" and "FREE" or b.short=="OVERFLOW" and "CHECK" or "P1"
            end
            line(b.key,b.key.."   "..b.short.."   "..tag,status)
            line("top"..b.key,b.key.."   "..b.short,"head")
            local goal=b.target and not faults[b.key] and "/"..b.target or ""
            line("D"..b.key,b.key.."  "..b.short.."  "..tag..goal,status)
        end
        for k,g in pairs(groups)do
            line("D"..k.."00","L"..k:sub(1,1).."   /   "..(k:sub(2)=="A" and "A  WEST" or "B  EAST").."   "..g.ok.."/"..g.total.." MET","head")
        end
        -- Payment shortfalls are in sorted bins only. Keep stocked bay
        -- targets and spare-bay physical signs independent of these rows.
        state.orders={}
        for _,order in ipairs(plan.orders or {})do
            local face="D"..order.key
            if rows[face] and rows[face][1]:find("SPARE",1,true) then
                local gaps,bad={},nil
                for _,part in ipairs(order.requirements)do
                    local b=items[part.code]
                    if not b or faults[b.key] then bad=b and b.key or "BINS"
                    elseif totals[part.code]<part.qty then
                        gaps[#gaps+1]=b.key.." -"..(part.qty-totals[part.code])
                    end
                end
                local text=order.label.."  "
                if bad then text=text.."CHECK "..bad
                elseif #gaps==0 then text=text.."KIT IN BINS"
                elseif #gaps<=2 then text=text..table.concat(gaps,"  ")
                else text=text..gaps[1].."  +"..(#gaps-1).." MORE" end
                line(face,text,bad and "empty" or #gaps==0 and "ok" or "low")
                state.orders[order.label]=text
            end
        end
        local onFoot=pawn:IsA("/Script/FactoryGame.FGCharacterPlayer")
        local bag=onFoot and pawn:GetInventory()
        if onFoot and not valid(bag) then return "waiting" end
        local needs,picks={},{}
        local carried={}
        local size=onFoot and bag:GetSizeLinear() or 0
        assert(size<=256)
        for i=0,size-1 do
            local t=bag:GetItemClassAtIndex(i)
            if valid(t) and plan.bill[id(t)] then carried[id(t)]=bag:GetNumItems(t) end
        end
        for k,n in pairs(plan.bill) do
            local missing=n-(totals[k] or 0)-(carried[k] or 0)
            local b=items[k]
            all=all+1
            if missing>0 then
                needs[#needs+1]={qty=missing,name=b and b.short or "AI LIMITER",bay=b and b.key or "OTHER"}
            else ready=ready+1 end
            if b and n>(carried[k] or 0) then
                picks[#picks+1]={qty=n-(carried[k] or 0),name=b.short,bay=b.key}
            end
        end
        local function largest(a,b)return a.qty>b.qty or a.qty==b.qty and a.name<b.name end
        table.sort(needs,largest)
        table.sort(picks,largest)
        line("PA0","P1   /   ALUMINUM   "..ready.."/"..all,"head")
        line("PB0","HAMBURG    /    HM-1","head")
        -- This is the south block, not total grid capacity. Ignore the
        -- separate residual-fuel unit. Resolve by pad so rebuilds work.
        state.south=nil
        local function south()
            local units=locate("Build_GeneratorFuel_C")
            local report={running=0,off={},missing={},trimmed={}}
            for i,pt in ipairs({{592,-599,116},{612,-599,116},{614,-625,116}})do
                local g=units[xyz(pt)]
                local tag="G"..i
                if not g then
                    table.insert(report.missing,tag)
                elseif not g:IsProducing() then
                    table.insert(report.off,tag)
                else
                    report.running=report.running+1
                    local pct=math.floor(g:GetCurrentPotential()*100+.5)
                    if pct<100 then table.insert(report.trimmed,tag.." "..pct.."%") end
                end
            end
            local label,kind="RUN 3/3","head"
            if #report.missing>0 then label,kind="CHECK "..table.concat(report.missing," "),"empty"
            elseif #report.off>0 then label,kind="OFF "..table.concat(report.off," "),"empty"
            elseif #report.trimmed>0 then label,kind=report.trimmed[1],"low" end
            line("PB0","HM-1   /   SOUTH  "..label,kind)
            state.south=report
        end
        if not pcall(south) then line("PB0","HM-1   /   SOUTH  CHECK","low") end
        local kitStatus=#needs>0 and "BINS + PACK   /   SHORT" or #picks>0 and "KIT READY   /   PICK FROM" or "KIT IN BACKPACK"
        if not onFoot then kitStatus=#needs>0 and "BINS ONLY   /   SHORT" or "KIT IN BINS" end
        line("PA1",kitStatus,#needs>0 and "low" or "ok")
        local list=#needs>0 and needs or picks
        for i=1,5 do
            local v=list[i]
            if v then line("PA"..(i+1),v.bay.."  "..v.name..(#needs>0 and "  -" or "  ")..v.qty,#needs>0 and "low" or "info")
            else line("PA"..(i+1),"  -  ","info") end
        end
        if #list>5 then line("PA6","+"..(#list-4)..(#needs>0 and " MORE SHORTAGES" or " MORE TO PICK"),#needs>0 and "low" or "info") end
        -- Detect the P1 process hall by installed machine positions. A save
        -- from before installation gets the picking list again automatically.
        local machines,powered,running=0,0,0
        -- Report only materials that have actually reached a machine input.
        -- A full freight car or buffer does not prove the belts are connected.
        local feeds={Desc_OreBauxite_C="BX",Desc_Coal_C="COAL",Desc_RawQuartz_C="QZ",
                     Desc_CopperIngot_C="CU",Desc_Water_C="H2O"}
        local seenFeed,readable={},true
        -- Read each long chain once. Count items crossing the hall boundary
        -- at the BX and QZ mergers and the coal lift. A stopped chain can
        -- have stock. Missing or rebuilt chains must never show zero flow.
        local specs={
            {key="coalPerMin",goal=60,len=58874,last="Build_ConveyorLiftMk1_C_2147319990"},
            {key="quartzPerMin",goal=60,len=112985,last="Build_ConveyorBeltMk3_C_2147134091"},
            {key="bauxitePerMin",goal=120,len=36982,last="Build_ConveyorBeltMk3_C_2147230239"}
        }
        local function delivery(spec,factory)
            local k=spec.key
            local at,slots,chain=spec.at,spec.slots,spec.chain
            if not chain or slots<300 or at<0 or at>=slots then history[k]=nil;return end
            local series=history[k] or {}
            local prev=series[#series]
            if not prev or prev.chain~=chain or prev.slots~=slots or now-prev.t>45 or
                (factory and prev.factory and factory<prev.factory) then
                series={}
            elseif (at-prev.at)%slots>(now-prev.t)*spec.goal/60*1.15+3 then
                history[k]=nil;return
            end
            history[k]=series
            if not series[1] or now-series[#series].t>=4 then
                series[#series+1]={chain=chain,slots=slots,at=at,t=now,factory=factory}
            end
            while #series>2 and series[2].t<=now-60 do table.remove(series,1) end
            local first,last=series[1],series[#series]
            local elapsed=last.t-first.t
            if elapsed<30 then return end
            local moved=(last.at-first.at)%slots
            if moved>elapsed*spec.goal/60*1.15+3 then history[k]=nil;return end
            local sim=last.factory and first.factory and last.factory-first.factory
            local play=math.floor(60*moved/elapsed+.5)
            if sim and sim>=5 and sim<=elapsed*1.1 and moved<=sim*spec.goal/60*1.15+3 then
                return play,math.floor(60*moved/sim+.5),math.floor(100*sim/elapsed+.5)
            end
            return play
        end
        local function rates()
            each("FGConveyorChainActor",function(c)
                local length=c.mTotalLength
                for _,spec in ipairs(specs) do
                    if math.abs(length-spec.len)<10 then
                        local port=c.mConnection1
                        local owner=valid(port) and port:GetOwner()
                        if valid(owner) and id(owner)==spec.last then
                            spec.at,spec.slots,spec.chain=c.mLeadItemIndex,c.mNumItems,id(c)
                        end
                    end
                end
            end)
            local factory
            each("FGConveyorChainSubsystem",function(v)factory=v.mServerFactoryTickTime end)
            local w=state.works
            w.factoryTime=factory
            local rates,pace={},nil
            for _,spec in ipairs(specs)do
                local play,rate,speed=delivery(spec,factory)
                w[spec.key]=play
                rates[spec.key]=rate
                pace=pace or speed
                spec.reading={at=spec.at,slots=spec.slots,chain=spec.chain}
            end
            w.counters={coal=specs[1].reading,quartz=specs[2].reading,bauxite=specs[3].reading}
            if rates.bauxitePerMin and rates.quartzPerMin and rates.coalPerMin then
                w.factoryRates,w.pace=rates,pace
            end
        end
        local function scan(v)
            local inv=v:GetInputInventory()
            if not valid(inv) then return false end
            local n=inv:GetSizeLinear()
            if n<1 or n>16 then return false end
            for i=0,n-1 do
                local item=inv:GetItemClassAtIndex(i)
                if valid(item) then
                    local code=feeds[id(item)]
                    if code and inv:GetNumItems(item)>0 then seenFeed[code]=true end
                end
            end
            return true
        end
        local positions={
            Build_OilRefinery_C={{1261.5,536},{1275.5,536}},
            Build_ConstructorMk1_C={{1293,531},{1303,531},{1313,531},{1361,531}},
            Build_FoundryMk1_C={{1334,530.5},{1346,530.5}},
            Build_AssemblerMk1_C={{1376.25,533.5}}
        }
        for class,points in pairs(positions) do
            local group=locate(class)
            for _,point in ipairs(points) do
                local v=group[key(point[1]*100,point[2]*100,13200)]
                if v then
                    machines=machines+1
                    if v:HasPower() then powered=powered+1 end
                    if v:IsProducing() then running=running+1 end
                    local ok,read=pcall(scan,v)
                    if not ok or not read then readable=false end
                end
            end
        end
        state.works=nil
        if machines>0 then
            local service="CHECK"
            each("FGTrain",function(t)
                if t:GetTrainName():ToString()=="L2  /  Hamburg - Aluminum" then
                    service=t:GetSelfDrivingError()~=0 and "FAULT" or not t:IsSelfDrivingEnabled() and "PARKED" or t:IsDocked() and "DOCKED" or "AUTO"
                end
            end)
            state.works={installed=machines,powered=powered,running=running,train=service}
            ready,needs,picks=nil,{},{}
            line("PA0","P1  /  ALUMINUM   "..machines.."/9","head")
            if machines~=9 then
                line("PA1","MACHINES    "..machines.." / 9","empty")
            elseif not readable then
                line("PA1","CHECK   /   INPUTS","low")
            else
                local missing={}
                for _,code in ipairs({"BX","COAL","QZ","CU","H2O"}) do
                    if not seenFeed[code] then missing[#missing+1]=code end
                end
                state.works.missing=missing
                local names={BX="BAUXITE",COAL="COAL",CU="COPPER INGOT",H2O="WATER",QZ="RAW QUARTZ"}
                local need=#missing==1 and names[missing[1]] or table.concat(missing," ")
                line("PA1",#missing>0 and "OUT   "..need or "5 INPUTS PRESENT",#missing>0 and "low" or "ok")
            end
            if not pcall(rates) then history={} end
            local display=state.works.factoryRates or state.works
            local bx,co,qz=display.bauxitePerMin,display.coalPerMin,display.quartzPerMin
            line("PA2","POWERED  "..powered.."/9   RUN  "..running.."/9",powered==9 and "ok" or "low")
            local good=bx and bx>=114 and co and co>=57 and qz and qz>=57
            line("PA3","BX "..(bx or "-").."  COAL "..(co or "-").."  QZ "..(qz or "-").." /m",good and "ok" or "low")
            local pace=state.works.pace
            local status=(service=="FAULT" or service=="CHECK") and "empty" or pace and pace<90 and "low" or "info"
            line("PA4","L2 "..service..(pace and "   SIM "..pace.."%" or "   WORLD /m"),status)
            -- Count finished stock waiting at P1, including the mixed load
            -- platform. Never credit in-transit items to the Hamburg bays.
            local sheets,casings="Desc_AluminumPlate_C","Desc_AluminumCasing_C"
            local dock
            each("Build_TrainDockingStation_C",function(v)
                if id(v)=="Build_TrainDockingStation_C_2147179688" then dock=v end
            end)
            local ok,load=pcall(function()
                local inv=dock:GetInventory()
                assert(valid(inv))
                local n=inv:GetSizeLinear()
                assert(n>0 and n<=256)
                local cargo={[sheets]=0,[casings]=0}
                for i=0,n-1 do
                    local t=inv:GetItemClassAtIndex(i)
                    if valid(t) then
                        local k=id(t)
                        assert(cargo[k],"Unexpected P1 freight")
                        if cargo[k]==0 then cargo[k]=inv:GetNumItems(t) end
                    end
                end
                return cargo
            end)
            if ok then state.works.platform={sheets=load[sheets],casings=load[casings]} end
            local function dispatch(row,bin,key,name,item,bay)
                local v=bins["Build_StorageContainerMk2_C_"..bin]
                local read,n=pcall(function()return count(v:GetStorageInventory(),item)end)
                if not read or not n then
                    line(row,"P1  "..name.."   CHECK","low")
                    return
                end
                state.works[key]=n
                local waiting=n+(ok and load[item] or 0)
                local label=ok and "P1 " or "BIN "
                line(row,label..name.." "..waiting.."  >  "..bay,((dock and not ok) or (waiting>0 and service=="PARKED")) and "low" or "info")
            end
            dispatch("PA5","2147319594","sheets","SHEETS",sheets,"1A03")
            dispatch("PA6","2147319493","casings","CASINGS",casings,"1A01")
        else history={} end
        line("PB1","STOCKED    "..sorted.." / "..active,"info")
        line("PB2","A   WEST    /    B   EAST","info")
        line("PB3","01   SOUTH    >    06   NORTH","info")
        line("PB4","L1 NORTH  /  BENCH + SHOP","head")
        line("PB5","L2  PARTS   /   SOUTH STAIRS","head")
        line("PB6","AT TARGET    "..atTarget.." / "..active,atTarget==active and "ok" or "low")
        -- Aisle lamps give severity. The two summary rows identify the affected bins.
        state.refill={empty=empty,lowest=low}
        if #empty>0 then
            local row=empty[math.floor(now/30)%#empty+1]
            line("PB1",sorted.."/"..active.."   OUT  "..row.key.." "..row.item,"empty")
        end
        if low then
            line("PB6",atTarget.."/"..active.." MET  LOW "..low.key.." "..low.item,"low")
        end
        local first=next(faults)
        if first then line("PB6","CHECK  "..first.."  "..faults[first],"empty") end
        local signs=locate("Build_StandaloneWidgetSign_SmallVeryWide_C")
        local faces={}
        for _,v in ipairs(plan.faces) do faces[#faces+1]=v end
        state.radio=nil
        if bins.Build_StorageContainerMk2_C_2146645565 then
            local function radio()
                local m=locate("Build_ManufacturerMk1_C")
                local machines={locate("Build_ConstructorMk1_C")[xyz({698.5,-594.5,140})],
                    m[xyz({738,-589.5,140})],m[xyz({778,-589.5,140})]}
                local report={running=0,online=0,bins={},inputs={}}
                local function face(k,x,y,name,text,color)
                    local p={x,y,143}
                    if not signs[xyz(p)] then return end
                    faces[#faces+1]={key=k,p=p,yaw=y==-561 and 180 or 0,plant="R1"}
                    line(k,name.."  "..text,color)
                end
                local function input(machine,code)
                    local stock=machine:GetInputInventory()
                    assert(valid(stock) and stock:GetSizeLinear()<=8)
                    for i=0,stock:GetSizeLinear()-1 do
                        local t=stock:GetItemClassAtIndex(i)
                        if valid(t) and id(t)==code then return stock:GetNumItems(t) end
                    end
                    return 0
                end
                for i,v in ipairs({{695,"CRYSTALS"},{729.5,"OSCILLATOR"},{769.5,"RADIO"}})do
                    local machine=assert(machines[i])
                    local power=machine:HasPower()
                    local active=power and machine:IsProducing()
                    report.running=report.running+(active and 1 or 0)
                    report.online=report.online+(power and 1 or 0)
                    face("M10"..i,v[1],-600,v[2],active and "RUN" or power and "IDLE" or "OFF",
                        active and "ok" or power and "low" or "empty")
                end
                for i,s in ipairs({
                    {5682,793.5,"CASING","AluminumCasing",3},{5681,800.5,"CABLE","Cable",2},
                    {5568,811.5,"CPU","Computer",3},{5567,818.5,"QUARTZ","RawQuartz",1},
                    {5566,825.5,"RIP","IronPlateReinforced",2},{5565,834.5,"RCU","ModularFrameLightweight"}})do
                    local code="Desc_"..s[4].."_C"
                    local bin=bins["Build_StorageContainerMk2_C_214664"..s[1]]
                    local n=bin and count(bin:GetStorageInventory(),code)
                    local at=s[5] and input(machines[s[5]],code)
                    report.bins[s[3]]=n or -1
                    report.inputs[s[3]]=at
                    local text=n and (at and ("BIN "..n.."  IN "..at) or ("OUT "..n)) or "CHECK"
                    local tone=not n and "empty" or not at and "head" or n>0 and "ok" or at>0 and "low" or "empty"
                    face("ST10"..i,s[2],at and -607 or -561,s[3],text,tone)
                end
                if math.floor(now/10)%3==2 and report.online==3 and
                    report.bins.CPU==0 and report.inputs.CPU<2 and not machines[3]:IsProducing() then
                    line("PB3","R1  CPU LOW  >  ST-103","low")
                elseif math.floor(now/10)%3==1 then
                    local n=report.bins.RCU
                    line("PB3","R1   "..report.running.."/3 RUN   RCU "..(n>=0 and n or "CHECK"),report.online==3 and "head" or "empty")
                end
                state.radio=report
            end
            local ok,err=pcall(radio)
            if not ok then state.radio={fault=tostring(err)} end
        end
        state.electronics=nil
        if bins.Build_StorageContainerMk2_C_2146348319 then
            local phase=math.floor(now/10)%6
            local function electronics()
                local m=locate("Build_ManufacturerMk1_C")
                local r={online=0,running=0,bins={},inputs={},hungry={}}
                local items={{8389,753.5,"CABLE","Cable",8},{8388,760.5,"BOARDS","CircuitBoard",4},
                    {8320,771.5,"PLASTIC","Plastic",16},{8319,780.5,"CPU","Computer"}}
                for _,x in ipairs({707.5,738}) do
                    local unit=assert(m[xyz({x,-685.5,158})],"R2 manufacturer missing")
                    if unit:HasPower() then
                        r.online=r.online+1
                        if unit:IsProducing() then r.running=r.running+1 end
                    end
                    local inv=unit:GetInputInventory()
                    assert(valid(inv) and inv:GetSizeLinear()<=8)
                    local t={}
                    for i=0,inv:GetSizeLinear()-1 do
                        local v=inv:GetItemClassAtIndex(i)
                        if valid(v) then t[id(v)]=inv:GetNumItems(v) end
                    end
                    for _,s in ipairs(items) do
                        if s[5] then
                            local n=t["Desc_"..s[4].."_C"] or 0
                            r.inputs[s[3]]=(r.inputs[s[3]] or 0)+n
                            if n<s[5] then r.hungry[s[3]]=true end
                        end
                    end
                end
                local worker=workers and workers.electronics and workers.electronics("status")
                r.sent=worker and worker.totals and (worker.totals.Desc_Computer_C or 0)
                r.supply=worker and worker.status or "offline"
                local function face(k,x,y,t,c)
                    faces[#faces+1]={key=k,p={x,y,161},yaw=y==-665 and 180 or 0,plant="R2"}
                    line(k,t,c)
                end
                local need
                for i,s in ipairs(items) do
                    local bin=bins["Build_StorageContainerMk2_C_214634"..s[1]]
                    local n=bin and count(bin:GetStorageInventory(),"Desc_"..s[4].."_C")
                    local k=s[3]
                    r.bins[k]=n or -1
                    local at=r.inputs[k]
                    local msg=n and (at and " BIN "..n.." IN "..at or " OUT "..n.." > R1") or " CHECK"
                    local tone=not n and "empty" or not at and "head" or r.hungry[k] and "low" or "ok"
                    if not n then need="CHECK ST-10"..i
                    elseif r.hungry[k] and n==0 and not need then need=k.." LOW" end
                    if not at and n and r.sent and phase%2==1 then msg=" SENT "..r.sent.." > R1" end
                    face("ST-10"..i,s[2],at and -703 or -665,k..msg,tone)
                end
                if worker and worker.fault then need="CHECK SUPPLY" end
                local label=r.online<2 and "POWER "..r.online.."/2" or need or r.running.."/2 RUN"
                local tone=r.online<2 and "empty" or need and "low" or "ok"
                face("LINE",699,-696,"COMPUTER  "..label,tone)
                if phase==0 then line("PB3","R2  "..label.."  >  R1",tone)
                elseif phase==3 and math.floor(now/60)%2==0 then line("PB3","R2  VIA C2 WEST BRIDGE","info") end
                state.electronics=r
            end
            local ok,err=pcall(electronics)
            if not ok then
                state.electronics={fault=tostring(err)}
                if phase%3==0 then line("PB3","R2  CHECK LINE","empty") end
            end
        end
        -- Preserve PB1/PB6 for warehouse shortages and faults. PB2 alternates
        -- with orientation so the two output bays can be found from the lobby.
        state.construction=nil
        state.cableDeck=nil
        if bins.Build_StorageContainerMk2_C_2146501830 then
            local function construction()
                local cn=locate("Build_ConstructorMk1_C")
                local asm=locate("Build_AssemblerMk1_C")
                local report={running=0,online=0}
                local function sample(m)
                    assert(m,"C1 machine missing")
                    if m:HasPower() then
                        report.online=report.online+1
                        if m:IsProducing() then report.running=report.running+1 end
                    end
                end
                for _,y in ipairs({-658.5,-668.5,-678.5})do sample(cn[xyz({836,y,144})])end
                sample(asm[xyz({838.5,-694,144})])
                local function stock(suffix,code)
                    local b=assert(bins["Build_StorageContainerMk2_C_214650"..suffix])
                    return assert(count(b:GetStorageInventory(),"Desc_"..code.."_C"),"Mixed C1 inventory")
                end
                report.concrete=stock("1830","Cement")
                report.plates=stock("1829","IronPlateReinforced")
                report.limestone=stock("1865","Stone")
                report.screws=stock("1864","IronScrew")
                report.iron=stock("1866","IronPlate")
                local page=math.floor(now/20)%4
                if report.online<4 then
                    line("PB2","C1  POWER  "..report.online.."/4","empty")
                elseif page==1 then
                    line("PB2","C1  "..report.running.."/4 RUN  ROCK "..report.limestone,report.running==4 and "ok" or "low")
                elseif page==2 then
                    line("PB2","C1 CONC "..report.concrete.."  >  1A02","head")
                elseif page==3 then
                    line("PB2","C1 REINF "..report.plates.."  >  2A01","head")
                end
                state.construction=report
                if bins.Build_StorageContainerMk2_C_2146423506 then
                    local function upper()
                        local deck={online=0,running=0}
                        for _,y in ipairs({-658.5,-668.5,-678.5,-693,-705,-715})do
                            local v=assert(cn[xyz({841.5,y,160})],"C2 constructor missing")
                            if v:HasPower() then
                                deck.online=deck.online+1
                                if v:IsProducing() then deck.running=deck.running+1 end
                            end
                        end
                        local incoming=bins.Build_StorageContainerMk2_C_2146423506
                        local outgoing=assert(bins.Build_StorageContainerMk2_C_2146423505)
                        deck.ingots=assert(count(incoming:GetStorageInventory(),"Desc_CopperIngot_C"))
                        deck.cable=assert(count(outgoing:GetStorageInventory(),"Desc_Cable_C"))
                        state.cableDeck=deck
                        -- Add verified issues back to the output bin's net
                        -- change. Reject implausible steps and reset on reload.
                        local c=workers and workers.construction and workers.construction("status")
                        if c and c.totals and not c.fault then
                            deck.sent=c.totals.Desc_Cable_C or 0
                            local total=deck.sent+deck.cable
                            local samples=cableHistory or {}
                            local prev=samples[#samples]
                            if prev and (now-prev.t>30 or deck.sent<prev.sent or total<prev.total or
                                total-prev.total>now-prev.t+5) then samples={} end
                            cableHistory=samples
                            if #samples==0 or now-samples[#samples].t>=4 then
                                samples[#samples+1]={t=now,total=total,sent=deck.sent,
                                    factory=state.works and state.works.factoryTime}
                            end
                            while #samples>2 and samples[2].t<=now-60 do table.remove(samples,1) end
                            local a,b=samples[1],samples[#samples]
                            local dt=b.t-a.t
                            local made=b.total-a.total
                            if dt>=55 and made<=dt+5 then
                                deck.perMin=math.floor(60*made/dt+.5)
                                if a.factory and b.factory then
                                    local sim=b.factory-a.factory
                                    if sim>=5 and sim<=dt*1.1 and made<=sim+5 then
                                        deck.factoryRate=math.floor(60*made/sim+.5)
                                    end
                                end
                            end
                        else cableHistory=nil end
                        if report.online<4 or math.floor(now/10)%2==0 then return end
                        if deck.online<6 then
                            line("PB2","C2  POWER  "..deck.online.."/6","empty")
                        elseif page==0 then
                            line("PB2","C2  UPSTAIRS  /  C1 WEST","info")
                        elseif page==2 then
                            line("PB2","C2  "..deck.running.."/6 RUN   CU "..deck.ingots,deck.running==6 and "ok" or "low")
                        elseif page==3 and deck.perMin then
                            line("PB2","C2 "..deck.perMin.."/MIN  >  1B01",deck.perMin>=55 and "ok" or "low")
                        else
                            line("PB2","C2 CABLE "..deck.cable.."  >  1B01","head")
                        end
                    end
                    local ok,err=pcall(upper)
                    if not ok then
                        state.cableDeck={fault=tostring(err)}
                        if report.online==4 and math.floor(now/10)%2==1 then line("PB2","C2  /  CHECK LINE","empty") end
                    end
                end
            end
            local ok,err=pcall(construction)
            if not ok then
                state.construction={fault=tostring(err)}
                line("PB2","C1  /  CHECK LINE","empty")
            end
        end
        -- Use one of the two repeated radio pages. Keep R1 shortages and
        -- the R2 bridge directions on their original pages.
        state.wiring=nil
        if bins.Build_StorageContainerMk2_C_2146108170 then
            local function wiring()
                local m=locate("Build_AssemblerMk1_C")
                local r={running=0,online=0}
                for _,y in ipairs({90,102}) do
                    local machine=assert(m[xyz({1569.5,y,168})],"Missing wiring assembler")
                    if machine:HasPower() then
                        r.online=r.online+1
                        if machine:IsProducing() then r.running=r.running+1 end
                    end
                end
                local function dock(n,item)
                    local bin=assert(bins["Build_StorageContainerMk2_C_214610817"..n],"Missing W1 dock")
                    return assert(count(bin:GetStorageInventory(),"Desc_"..item.."_C"),"Mixed W1 stock")
                end
                r.ore=dock(2,"OreCopper")
                r.pipe=dock(1,"SteelPipe")
                r.out=dock(0,"SpaceElevatorPart_3")
                return r
            end
            local ok,r=pcall(wiring)
            state.wiring=ok and r or {fault=tostring(r)}
            if math.floor(now/10)%6==4 then
                if not ok then line("PB3","W1  CHECK DOCKS","empty")
                elseif r.online<2 then line("PB3","W1  POWER "..r.online.."/2","empty")
                else line("PB3","W1  "..r.running.."/2 RUN  OUT "..r.out,r.running>0 and "head" or "low") end
            end
        end
        -- Keep both floor directions visible together between E1 pages.
        -- Cycles only count ingredients at the assembler, excluding belt stock.
        state.elevator=nil
        if bins.Build_StorageContainerMk2_C_2146587386 then
            local function elevator()
                local assemblers=locate("Build_AssemblerMk1_C")
                local m=assert(assemblers[xyz({734,-689.5,140})])
                assert(id(m)=="Build_AssemblerMk1_C_2146587530")
                local acu,sc="Desc_SpaceElevatorPart_5_C","Desc_ComputerSuper_C"
                local input=m:GetInputInventory()
                assert(valid(input) and input:GetSizeLinear()==2)
                local amounts={[acu]=0,[sc]=0}
                for i=0,1 do
                    local t=input:GetItemClassAtIndex(i)
                    if valid(t) then
                        assert(amounts[id(t)]~=nil,"Check AS-103 recipe")
                        amounts[id(t)]=input:GetNumItems(t)
                    end
                end
                local function stock(n,code)
                    local v=assert(bins["Build_StorageContainerMk2_C_214658"..n])
                    return assert(count(v:GetStorageInventory(),code),"Mixed E1 stock")
                end
                local r={powered=m:HasPower(),running=m:IsProducing(),acu=amounts[acu],super=amounts[sc],
                    st102=stock("7528",acu),st104=stock("7388",sc),
                    st106=stock("7386","Desc_SpaceElevatorPart_7_C")}
                r.cycles=math.min(math.floor(r.acu/2),r.super)
                local page=math.floor(now/10)%3
                if page==1 or not r.powered then
                    local s=not r.powered and "OFF" or r.running and "RUN" or "IDLE"
                    line("PB4","E1  "..s.."  "..r.cycles.." CYCLES",
                        not r.powered and "empty" or (not r.running or r.cycles<5) and "low" or "ok")
                    line("PB5","ADS "..r.st106.."  >  NORTH 05",r.st106>0 and "head" or "info")
                elseif page==2 then
                    line("PB4","E1  102 ACU "..r.st102.."  IN "..r.acu,r.acu<2 and "empty" or "head")
                    line("PB5","E1  104 SC "..r.st104.."  IN "..r.super,r.super<1 and "empty" or "head")
                end
                if bins.Build_StorageContainerMk2_C_2146587385 then
                    local function fit()
                        local function inputs(x,suffix,one,two)
                            local v=assert(assemblers[xyz({x,-689.5,140})])
                            assert(id(v)=="Build_AssemblerMk1_C_214658"..suffix)
                            local inv=v:GetInputInventory()
                            assert(valid(inv) and inv:GetSizeLinear()==2)
                            local n={[one]=0,[two]=0}
                            for i=0,1 do
                                local t=inv:GetItemClassAtIndex(i)
                                if valid(t) then
                                    assert(n[id(t)],"Unexpected E1 input")
                                    n[id(t)]=inv:GetNumItems(t)
                                end
                            end
                            return v,n[one],n[two]
                        end
                        local stator,limiter="Desc_Stator_C","Desc_CircuitBoardHighSpeed_C"
                        local frame,rod="Desc_SpaceElevatorPart_2_C","Desc_ElectromagneticControlRod_C"
                        local a,st,ai=inputs(701.5,"7643",stator,limiter)
                        local b,vf,rods=inputs(717.5,"7642",frame,rod)
                        local mag={stator=st,limiter=ai,framework=vf,rods=rods,
                            st101=stock("7529",limiter),st103=stock("7527",stator),st105=stock("7387",frame),
                            st107=stock("7385","Desc_SpaceElevatorPart_6_C"),
                            rodCycles=math.min(math.floor(st/3),math.floor(ai/2)),
                            cycles=math.min(math.floor(vf/5),math.floor(rods/2))}
                        local function face(tag,x,y,msg,tone)
                            local key="E1"..tag
                            faces[#faces+1]={key=key,tag=tag,plant="E1",p={x,y,143},yaw=y==-665 and 180 or 0}
                            line(key,msg,tone)
                        end
                        local function machine(v,i,x,title,cycles)
                            local s=not v:HasPower() and "OFF" or v:IsProducing() and "RUN" or "IDLE"
                            face("AS-10"..i,x,-697.5,title.." "..s.."  "..cycles.." CYC",
                                s=="OFF" and "empty" or s=="RUN" and "ok" or "low")
                            return s
                        end
                        mag.as101=machine(a,1,697,"RODS",mag.rodCycles)
                        mag.as102=machine(b,2,713,"MAGNET",mag.cycles)
                        machine(m,3,729.5,"DIRECTOR",r.cycles)
                        for i,v in ipairs({{745.5,"LIMITER",mag.st101,ai,2},{752.5,"ACU",r.st102,r.acu,2},
                            {759.5,"STATOR",mag.st103,st,3},{771.5,"SUPER",r.st104,r.super,1},
                            {778.5,"FRAME",mag.st105,vf,5}})do
                            face("ST-10"..i,v[1],-703,v[2].." BIN "..v[3].." IN "..v[4],v[4]<v[5] and "low" or "ok")
                        end
                        face("ST-106",789.5,-665,"ADS "..r.st106.." > NORTH 05","head")
                        face("ST-107",796.5,-665,"MFG "..mag.st107.." > NORTH 05","head")
                        r.magnet=mag
                        if r.powered and math.floor(now/10)%6==4 then
                            line("PB4","RODS "..mag.as101.."  MFG "..mag.as102,
                                (mag.as101=="OFF" or mag.as102=="OFF") and "empty" or mag.as102=="RUN" and "ok" or "low")
                            line("PB5","MFG "..mag.st107.."  >  NORTH 05","head")
                        elseif r.powered and math.floor(now/10)%6==5 then
                            line("PB4","E1  STATOR "..st.."   AI "..ai,mag.rodCycles==0 and "low" or "info")
                            line("PB5","E1  FRAME "..vf.."  RODS "..rods,mag.cycles==0 and "low" or "info")
                        end
                    end
                    local ok,err=pcall(fit)
                    if not ok then
                        r.magnet={fault=tostring(err)}
                        if page==2 then line("PB5","E1 CHECK AS-101 / 102","empty") end
                    end
                end
                state.elevator=r
            end
            local ok,err=pcall(elevator)
            if not ok then
                state.elevator={fault=tostring(err)}
                line("PB4","E1  /  CHECK AS-103","empty")
            end
        end
        local poles=locate("Build_IndicatorPole_C")
        local seen,lit,changed=0,0,0
        -- Continue at the next face after the write budget. Rotating lobby
        -- pages must never starve the remote plant displays at the end.
        local firstFace=cursor
        for offset=0,#faces-1 do
            local index=(firstFace+offset-1)%#faces+1
            local s=faces[index]
            local v=signs[xyz(s.p)]
            if v and math.abs((v:K2_GetActorRotation().Yaw-s.yaw+180)%360-180)<1 then
                local r=assert(rows[s.key],s.key)
                local sig=id(v)..":"..r[1]..r[2]
                seen=seen+1
                if cache[s.key]~=sig and changed<24 then
                    local clip=v:CopySettings()
                    if valid(clip) then
                        local d=clip.mPrefabSignData
                        if #d.TextElementData==2 then
                            local c=colors[r[2]]
                            d.TextElementData:Add("Name",r[1])
                            d.TextElementData:Add("Label",(s.plant or "HM1").." "..(s.tag or s.key))
                            d.ForegroundColor.R=c[1];d.ForegroundColor.G=c[2];d.ForegroundColor.B=c[3]
                            d.BackgroundColor.R=.002;d.BackgroundColor.G=.006;d.BackgroundColor.B=.012
                            if r[2]=="head" then d.BackgroundColor.B=.072;d.BackgroundColor.G=.032 end
                            d.Emissive=1
                            if v:PasteSettings(clip,pc) then
                                cache[s.key]=sig;changed=changed+1
                                cursor=index%#faces+1
                            end
                        end
                    end
                end
            end
        end
        for _,s in ipairs(plan.lamps)do
            local v=poles[xyz(s.p)]
            if v then
                local g=groups[s.key]
                local status=g.empty>0 and "empty" or g.ok==g.total and "ok" or "low"
                local sig=id(v)..status
                if cache[s.key]~=sig then
                    local c=colors[status]
                    v:netFunc_setColor(c[1],c[2],c[3],3)
                    cache[s.key]=sig
                end
                lit=lit+1
            end
        end
        state.ticks=state.ticks+1
        state.writes=state.writes+changed
        state.signs=seen;state.lamps=lit;state.stocked=sorted;state.ready=ready;state.groups=groups
        state.short=needs;state.time=now;state.changed=changed
        state.picks=picks;state.atTarget=atTarget;state.binFaults=faults
        if first then return "inspect" end
        if seen~=#faces or lit~=#plan.lamps then return "partial" end
        for _,s in ipairs(faces) do
            local r=rows[s.key]
            if cache[s.key]~=id(signs[xyz(s.p)])..":"..r[1]..r[2] then return "updating" end
        end
        return "online"
    end
    local function update()
        if state.fault or state.stopped then return end
        local t=os.clock()
        local ok,result=pcall(tick)
        state.refresh_ms=(os.clock()-t)*1000
        if ok then state.mode=result else state.mode="fault";state.fault=tostring(result) end
    end
    LoopInGameThreadWithDelay(7500,update)
    return function(cmd)
        if cmd=="refresh" then update() end
        return state
    end
end
