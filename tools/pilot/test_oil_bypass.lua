local run=dofile("warehouse.lua")
local function yes() return true end
local function no() return false end
local function wire(key,x,y,z,yaw)
    return {id="Build_PowerLine_C_"..key,x=x,y=y,z=z,GetClass=function()return {id="Build_PowerLine_C"}end,
        K2_GetActorRotation=function()return {Yaw=yaw}end}
end
local lines={wire("2147030303",50859.65,-5820.37,14077.83,-41.8354),
 wire("2147457586",47699.97,-6700.45,13879.96,99.4623),
 wire("2147455480",50859.65,-5820.37,14077.83,-149.0362)}
local selected,n,multi=1,0,false
local active={IsA=yes,GetSelectedActor=function()return lines[selected]end,
 IsMultiDismantleActive=function()return multi end,GetNumPendingDismantleActors=function()return 0 end,
 mDefaultDismantleMode={},IsCurrentBuildGunMode=yes,Server_DismantleActors=function(_,objs)
 assert(#objs==1 and objs[1]==lines[1]);n=n+1 end}
local bag={IsLocked=no,GetSizeLinear=function()return 10 end,GetItemClassAtIndex=no}
local ctx={state={},valid=function(v)return not not v end,pawn={GetInventory=function()return bag end,
 HasAuthority=yes,IsBuildGunEquipped=yes,GetBuildGun=function()return {GetCurrentState=function()return active end}end}}
local u={id=function(o)return o.id end,actors=function()return lines end,pos=function(o)return o end,
 dist=function(a,b)return math.sqrt((a.x-b.x)^2+(a.y-b.y)^2+(a.z-b.z)^2)end}
local p={op="oil_bypass",session="test",actor=lines[1].id,bypass="2147457586/2147455480"}
local function call()return run({params=p},ctx,u)end
assert(not call().dispatched and n==0)
p.commit=true;multi=true;assert(not pcall(call));multi=false
selected=3;assert(not pcall(call));selected=1
local leg=table.remove(lines);assert(not pcall(call));table.insert(lines,leg)
leg.x=leg.x+5;assert(not pcall(call));leg.x=leg.x-5
assert(n==0 and call().dispatched and n==1 and not pcall(call))
print('Oil bypass requires the selected old span and matching replacements')

-- The starter can shed only its selected temporary lead, once.
lines[1]=wire("2146561337",53199.965,-16821.482,14749.998,0)
local pump={id="Build_OilPump_C_2147372114",HasPower=yes}
lines[#lines+1]=pump
p={op="g4_isolate",session="test",actor=lines[1].id,confirm="B1-isolate"}
assert(not call().dispatched and n==1)
p.commit=true
assert(not pcall(call))
pump.HasPower=no
selected=2;assert(not pcall(call));selected=1
multi=true;assert(not pcall(call));multi=false
assert(n==1 and call().dispatched and n==2 and not pcall(call))
for _,op in ipairs({"field_stub","o2_spool","o2_joint"})do
 p={op=op,session="test",commit=true}
 local ok,message=pcall(call)
 assert(not ok and message:find("pipe network save failure"))
end
print("B1 charging lead and pipe operation lockout passed")
