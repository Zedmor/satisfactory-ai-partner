local callbacks,actors={},{}
local function yes()return true end
local function no()return false end
local world={IsValid=yes,GetAddress=function()return 1 end}
local game={IsValid=yes,IsA=yes,GetSessionName=function()return {ToString=function()return "test"end}end}
local gs={IsValid=yes,GetGameState=function()return game end,IsGamePaused=no,GetTimeSeconds=function()return 4 end}
local pawn={IsValid=yes,HasAuthority=yes,IsA=yes}
local helpers={GetWorld=function()return world end,GetGameplayStatics=function()return gs end,GetPlayerController=function()return {IsValid=yes,Pawn=pawn}end}
LoopInGameThreadWithDelay=function(ms,fn)assert(ms==15000)callbacks[#callbacks+1]=fn end
FindAllOf=function(c)return actors[c]end
local function named(n)
 return {IsValid=yes,GetFName=function()return {ToString=function()return n end}end}
end
local q=named("Desc_RawQuartz_C")
local function unit(cls,n,x,y,z,count,item)
 local name="Build_"..cls.."_C"
 local a=named(name.."_"..n)
 a.HasPower=yes;a.GetWorld=helpers.GetWorld
 a.K2_GetActorLocation=function()return {X=x,Y=y,Z=z}end
 local inv={n=count,IsValid=yes,IsLocked=no,IsItemAllowed=yes,GetSizeLinear=function()return 2 end,
 GetFullestStackIndex=function()return 0 end,GetNumItems=function(self)return self.n end,
 GetItemClassAtIndex=function(self,i)assert(i>=0 and i<2);if i==0 and self.n>0 then return item or q end end}
 a.GetStorageInventory=function()return inv end
 a.GetInputInventory=a.GetStorageInventory;a.GetOutputInventory=a.GetStorageInventory
 actors[name]=actors[name] or {};table.insert(actors[name],a)
 return inv
end
unit("ManufacturerMk1",2146645683,77800,-58950,14000,0)
local out=unit("StorageContainerMk2",2146645565,83450,-59400,14000,0,named("Desc_ModularFrameLightweight_C"))
local dest=unit("StorageContainerMk2",2146645567,81850,-59400,14000,60)
local mine=unit("MinerMk2",2147143546,193980,-5468,10292,100)
local silica
for i=882,884 do silica=unit("ConstructorMk1","2147319"..i,0,0,0,29) end
local batch,enabled=nil,false
io.open=function()return {read=no,close=no}end
local bad=false
StaticFindObject=function()return {MoveInventoryItem=function(_,src,i,dst,j)
 assert(src==mine and dst==dest and i==0 and j==1)
 if not bad then dst.n=dst.n+src.n;src.n=0 end
 return true
end}end
local poll=dofile("radio.lua")(helpers,".",{decode=function()return {session="test",batch=batch,enabled=enabled,hall="2146645933"}end})
local function tick(status)
 callbacks[1]()
 local r=poll("status")
 assert(r.status==status,r.fault or r.status)
 return r
end
tick("disabled")
enabled=true;pawn.IsA=no;tick("waiting");pawn.IsA=yes
pawn.IsA=function(_,class)return class=="/Script/FactoryGame.FGWheeledVehicle" end
pawn.HasActiveDriver=no;tick("waiting")
pawn.HasActiveDriver=yes;pawn.HasAuthority=no;tick("waiting")
pawn.HasAuthority=yes
assert(tick("holding").checks.RawQuartz=="silica first")
silica.n=32
assert(poll("preview").status=="ready" and mine.n==100)
out.n=100;tick("batch ready")
batch=201;tick("batch ready")
batch=200;assert(poll("preview").status=="ready")
out.n=200;tick("batch ready")
batch=250;out.n=234;assert(poll("preview").status=="ready")
out.n=250;tick("batch ready")
batch=251;out.n=100;tick("batch ready")
batch=200;out.n=0
mine.n=94;assert(tick("holding").checks.RawQuartz=="reserve")
mine.n=95;assert(tick("sent").last.quantity==95)
assert(dest.n==155 and mine.n==0)
local cable=named("Desc_Cable_C")
local target=unit("StorageContainerMk2",2146645681,80050,-59400,14000,0,cable)
local source=unit("StorageContainerMk2",2147267654,102300,-79750,14800,200,cable)
local paired=unit("StorageContainerMk2",2147267655,102300,-79150,14800,399,cable)
local move=StaticFindObject
assert(tick("holding").checks.Cable=="reserve")
paired.n=400
StaticFindObject=function()return {MoveInventoryItem=function(_,src,i,dst,j)
 assert(src==source and dst==target and i==0 and j==0)
 dst.n=src.n;src.n=0
 return true
end}end
assert(poll("preview").proposal.paired==400 and source.n==200)
assert(tick("sent").last.quantity==200 and paired.n==400 and source.n==0)
StaticFindObject=move
mine.n=99;tick("holding")
dest.n=2;bad=true;tick("stopped");bad=false;tick("stopped");assert(mine.n==99)
print("R1 offline stock and fault checks passed")
