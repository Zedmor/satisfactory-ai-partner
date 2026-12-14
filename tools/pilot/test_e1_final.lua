-- Offline fixture for the operator's one-shot transfer, including a failed split.
local run=dofile("warehouse.lua")
local function yes()return true end
local function no()return false end
local item={name="Desc_Computer_C"}
local function stock(n)
 local o={IsLocked=no,IsItemAllowed=yes,GetCanBeRearranged=yes,CanSplitStackAtIdx=yes,
    mInventoryStacks={{NumItems=n},{NumItems=0}}}
 function o:GetNumItems(t)assert(t==item);return self.mInventoryStacks[1].NumItems+self.mInventoryStacks[2].NumItems end
 function o:GetItemClassAtIndex(i)if self.mInventoryStacks[i+1].NumItems>0 then return item end end
 function o:IsEmpty()return self:GetNumItems(item)==0 end
 function o:GetSizeLinear()return 2 end
 function o:SplitStackAtIdx(i,n)
    assert(i==0);self.mInventoryStacks[1].NumItems=self.mInventoryStacks[1].NumItems-n
    self.mInventoryStacks[2].NumItems=n
 end
 return o
end
item.name="Desc_SpaceElevatorPart_5_C"
local all={}
local function actor(code,n)
 local inv=stock(n or 0)
 local a={name="Build_"..code,HasPower=yes,IsProducing=no,GetStorageInventory=function()return inv end,
    GetOutputInventory=function()return inv end,GetAddress=function(self)return self.name end}
 function inv:GetFullestStackIndex()return self:IsEmpty() and -1 or 0 end
 table.insert(all,a)
 return a,inv
end
local producer,src=actor("ManufacturerMk1_C_2147395437",7)
local upstream,dst=actor("StorageContainerMk2_C_2146587528")
local machine=actor("AssemblerMk1_C_2146587530")
local input=stock(1)
machine.GetInputInventory=function()return input end
local finished=actor("StorageContainerMk2_C_2146587386")
local buffer=actor("StorageContainerMk1_C_2146461260")
local elevator=actor("SpaceElevator_C_2147315430")
local function chain(kind,a,b,from,to,length,outlet,inlet)
 local first=actor(kind..a)
 local last=actor(kind..b)
 local function port(belt,owner,s)
    local other={name=s,GetOwner=function()return owner end}
    return {GetOwner=function()return belt end,GetConnection=function()return other end,IsConnected=yes}
 end
 local route={mTotalLength=length,mConnection0=port(first,from,outlet),mConnection1=port(last,to,inlet),
              GetAddress=function()return a end,mLeadItemIndex=-1,mTailItemIndex=-1}
 first.mConveyorChainActor=route;last.mConveyorChainActor=route
 return route
end
local feed=chain("ConveyorLiftMk1_C_","2146587524","2146587523",upstream,machine,10403.33,"Output1","Input0")
local convey=chain("ConveyorLiftMk1_C_","2146587521","2146587382",machine,finished,0,"Output0","Input0")
local ship=chain("ConveyorBeltMk1_C_","2146461258","2146461256",buffer,elevator,0,"Output1","Input5")
local function valid(v)return v~=nil end
local util={actors=function()return all end,dist=function()return 0 end,pos=function(v)return v end,id=function(v)return v.name end,live=valid,num=function(n,lo,hi)assert(n>=lo and n<=hi);return n end}
local ctx={valid=valid,pawn={GetInventory=no}}
StaticFindObject=function()return {MoveInventoryItem=function(_,s,i,d,j)
 assert(d.mInventoryStacks[j+1].NumItems==0)
 d.mInventoryStacks[j+1].NumItems=s.mInventoryStacks[i+1].NumItems
 s.mInventoryStacks[i+1].NumItems=0
 return true
end}end
local p={op="e1_supply",session="test",item=item.name,finish=2,request=3,active=false,held=1}
local function call()return run({params=p},ctx,util)end
for _,route in ipairs({feed,convey,ship}) do
 route.mLeadItemIndex=0
 assert(call().wait=="in transit")
 route.mLeadItemIndex=-1
end
local result=call()
assert(result.quantity==3 and src:GetNumItems(item)==7 and dst:IsEmpty())
-- A running assembler still holds the current pair of controls.
machine.IsProducing=yes
input.mInventoryStacks[1].NumItems=2
p.held=2;p.active=true;p.request=2
assert(call().quantity==2)
p.active=false
assert(call().wait=="changed")
machine.IsProducing=no
input.mInventoryStacks[1].NumItems=1
p.held=1;p.request=3
p.commit=true;p.expected=6;p.inputs=1
assert(call().wait=="changed")
p.expected=7
dst.CanSplitStackAtIdx=no
assert(not pcall(call) and src:GetNumItems(item)==7 and dst:IsEmpty())
dst.CanSplitStackAtIdx=yes
assert(call().moved==3 and src:GetNumItems(item)==4 and dst:GetNumItems(item)==3)
assert(call().wait=="bin loaded")
print("E1 freight, three belt holds, stale quote, split failure and exact final release passed")
