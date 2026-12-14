local run=dofile("warehouse.lua")
local function yes()return true end
local function no()return false end
local function id(o)return o.name end
local pipe,wire="Desc_SteelPipe_C","Desc_SpaceElevatorPart_3_C"
local function bin(code,n)
 local item={name=code}
 return {item=item,GetSizeLinear=function()return 1 end,IsLocked=no,IsItemAllowed=yes,
  IsEmpty=function(s)return s.n==0 end,n=n,
  GetItemClassAtIndex=function(s)return s.n>0 and item or nil end,
  GetNumItems=function(s,t)assert(t.name==code);return s.n end,
  GetFullestStackIndex=function()return 0 end,mInventoryStacks={{NumItems=n}}}
end
local actors={}
local function machine(cls,suffix,a,b)
 local k='Build_'..cls..'_C'
 local o={name=k..'_'..suffix,HasPower=yes,GetCurrentRecipe=function()return {name='Recipe_SpaceElevatorPart_5_C'}end,
 GetInputInventory=function()return a end,GetOutputInventory=function()return b end,GetStorageInventory=function()return a end}
 actors[k]=actors[k] or {}
 table.insert(actors[k],o)
end
local p=bin(pipe,200)
local prev=bin(pipe,120)
local w=bin(wire,7)
local acu=bin(wire,2)
machine('ConstructorMk1',2147106556,bin('Desc_SteelIngot_C',100),p)
machine('AssemblerMk1',2147122833,prev)
machine('AssemblerMk1',2146108273,bin(pipe,0))
machine('StorageContainerMk2',2146108171,bin(pipe,0))
machine('StorageContainerMk2',2146108170,w)
machine('ManufacturerMk1',2147395437,acu)
local moves=0
function StaticFindObject()
 return {MoveInventoryItem=function(_,a,i,b,j)
  assert(i==0 and j==0);moves=moves+1
  b.n=b.n+a.n;a.n=0;return true
 end}
end
local function send(item,qty,n,original)
 return run({params={op='w1_supply',session='test',item=item,commit=qty~=nil,slot=0,before=n,expected=qty,original=original}},
 {pawn={HasAuthority=yes,GetInventory=no},valid=function(t)return t~=nil end},
 {actors=function(k)return actors[k]end,id=id,pos=no,dist=function()return 0 end})
end
prev.n=119
assert(send(pipe).wait and moves==0)
prev.n=120
assert(send(pipe).quantity==200)
assert(send(pipe,199,0).wait=="changed lot" and moves==0)
assert(send(pipe,200,0).moved==200 and p.n==0)
assert(send(pipe).wait)
acu.n=11
assert(send(wire).wait)
acu.n=2
assert(send(wire).quantity==7)
assert(send(wire,7,1).wait=="changed lot" and moves==1)
assert(send(wire,7,2).moved==7 and acu.n==9 and w.n==0 and moves==2)
-- A full output stack plus two items stranded in the manufacturer's inlet.
w.n=213;acu.n=2
w.mInventoryStacks={{NumItems=50},{NumItems=50},{NumItems=50},{NumItems=50},{NumItems=13},{NumItems=0}}
w.GetSizeLinear=function()return 6 end
w.CanSplitStackAtIdx=no
assert(send(wire).wait=="space")
w.CanSplitStackAtIdx=yes
function w:SplitStackAtIdx(i,k)
 assert(i==0 and k==2)
 self.mInventoryStacks[1].NumItems=50-k
 self.mInventoryStacks[6].NumItems=k
end
function StaticFindObject()
 return {MoveInventoryItem=function(_,a,i,b,j)
  assert(a==w and b==acu and i==0 and j==0)
  local s=a.mInventoryStacks[1];assert(s.NumItems==48)
  b.n=b.n+s.NumItems;a.n=a.n-s.NumItems;s.NumItems=0;moves=moves+1
  return true
 end}
end
local lot=send(wire)
assert(lot.quantity==48 and lot.original==50 and lot.available==213 and w.n==213)
assert(send(wire,48,2,49).wait=="changed lot" and w.mInventoryStacks[6].NumItems==0)
assert(send(wire,48,2,50).moved==48 and acu.n==50 and w.n==165 and moves==3)
assert(send(wire).wait=="lot")
print("W1 pipe reserve, empty bin, ACU input and stale requests passed")
