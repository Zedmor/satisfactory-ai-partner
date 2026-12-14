local run=dofile("warehouse.lua")
local units={}
local function yes()return true end
local function unit(cls,n,x,y,z,pending,rec)
 local o={x=x,y=y,z=z,id="Build_"..cls.."_C_"..n,HasAuthority=yes,
   GetCurrentRecipe=function()return {id=rec}end, pending=pending,powered=false,
   GetPendingPotential=function(m)return m.pending end,GetCurrentPotential=function()return 1 end,
   IsProductionPaused=function(m)return m.paused or false end,HasPower=function(m)return m.powered end,
   GetCurrentMinPotential=function()return .01 end,GetCurrentMaxPotential=function()return 1 end,
   SetPendingPotential=function(m,t)m.pending=t end}
 units[#units+1]=o
end
unit("OilPump",2147372114,49403.65,-4743.89,13191.5,.25)
for _,v in ipairs({{1968,-28450},{1967,-27150},{1943,-25000},{1942,-23700}})do
 unit("OilRefinery",2147190000+v[1],52800,v[2],13600,1,"Recipe_Plastic_C")
end
unit("OilRefinery",2147191941,52800,-22300,13600,.6667,"Recipe_ResidualFuel_C")
unit("GeneratorFuel",2146591345,51739.81,-17300,13600,1)
local ctx={valid=yes,pawn={HasAuthority=yes,GetInventory=yes}}
local u={id=function(o)return o.id end,actors=function()return units end,pos=function(o)return o end,
 dist=function(a,b)return math.sqrt((a.x-b.x)^2+(a.y-b.y)^2+(a.z-b.z)^2)end}
local function submit(profile,force)
 local p={op="g4_stage",profile=profile,session="test",before={},confirm="B1-"..profile}
 local function call()return run({params=p},ctx,u)end
 for _,r in ipairs(call().units)do p.before[r.name:match("(%d+)$")]=r.pending end
 if force then p.before["2146591345"]=0 end
 p.commit=true
 return call()
end
assert(not pcall(submit,"prime",true) and units[1].pending==.25)
units[7].paused=true
assert(not pcall(submit,"prime") and units[1].pending==.25)
units[7].paused=false
assert(submit("prime").units[7].after==.5)
assert(not pcall(submit,"run"))
assert(not pcall(submit,"fill"))
for i=1,6 do units[i].powered=true end
assert(not pcall(submit,"run"))
assert(submit("fill").units[1].after==.75 and units[2].pending==.5)
assert(not pcall(submit,"balance"))
assert(submit("soak").units[1].after==1 and units[7].pending==.5)
assert(submit("balance").units[6].after==.5 and units[7].pending==.5)
units[7].IsProducing=function()return false end
assert(not pcall(submit,"run") and units[7].pending==.5)
units[7].IsProducing=yes
assert(submit("run").units[2].after==.75 and units[7].pending==1)
print("G4 prime, paused generator, stale snapshot and steady profile passed")
for _,m in ipairs(units)do m.GetCurrentPotential=m.GetPendingPotential end
assert(not pcall(submit,"headroom") and units[1].pending==.75)
units[7].GetCurrentMaxPotential=function()return 1.5 end
assert(submit("headroom").units[1].after==1 and units[2].pending==.75)
assert(not pcall(submit,"full"))
assert(submit("accumulate").units[6].after==2/3 and units[7].pending==1)
assert(submit("full").units[7].after==4/3)
assert(submit("reduce").units[7].after==1)
assert(submit("base").units[1].after==.75)
print("G4 full speed and rollback sequence passed")
local shard={id="Desc_CrystalShard_C"}
local function inv(t)
 return {t=t,IsLocked=function()return false end,GetSizeLinear=function()return 3 end,
 GetItemClassAtIndex=function(self,i)if i==0 then return self.t end end,
 GetNumItems=function(self,t)return self.t==t and 1 or 0 end,
 IsItemAllowed=yes,IsEmpty=function(self)return self.t==nil end}
end
unit("MinerMk2",2146683513,67878,-95777,9496,1.5)
local mine=units[8]
mine.powered=true;mine.GetCurrentPotential=mine.GetPendingPotential
local a,b=inv(shard),inv(nil)
mine.GetPotentialInventory=function()return a end
units[7].GetPotentialInventory=function()return b end
ctx.valid=function(v)return v~=nil end
StaticFindObject=function()return {MoveInventoryItem=function(_,from,i,to,j)
 assert(i==0 and j==0 and from.t and not to.t)
 to.t,from.t=from.t,nil;return true
end}end
local function move(cmd)
 return run({params={op="g4_shard",command=cmd,confirm="G4-"..cmd,commit=true,session="test"}},ctx,u)
end
assert(not pcall(move,"lend") and a.t==shard)
assert(move("normal").requested==1 and a.t==shard)
assert(move("lend").moved==1 and b.t==shard and not a.t)
assert(not pcall(move,"lend"))
units[7].pending=4/3;assert(not pcall(move,"return") and b.t==shard)
units[7].pending=1;assert(move("return").moved==1 and a.t==shard and not b.t)
print("G4 shard move and reversal verified")
