-- Native actions are mocked. Exercise the same session-side receipt checks as the live dispatcher.
local op=dofile("warehouse.lua")
local target="Build_ConveyorBeltMk1_C_2147263543"
local pc={GetAddress=function()return 12 end}
local ore={name="Desc_OreBauxite_C"}
local good={name="Desc_SteelPipe_C"}
local stock,free=2,true
local inv={
    GetSizeLinear=function()return 1 end, IsLocked=function()return false end,
    GetItemClassAtIndex=function()if not free then return good end end,
    GetNumItems=function(_,item)assert(item==ore);return stock end
}
local ctx={pc=pc,pawn={GetInventory=function()return inv end},state={}}
local util={id=function(t)return t.name end,live=function(o)return o~=nil end,
    actors=function(k)
        assert(k=="FGConveyorChainSubsystem")
        return {{mAllItemDescriptors={good,ore}}}
    end}
ctx.valid=util.live
local consumer={name="Build_AssemblerMk1_C_2147279593"}
local actuator={name=target}
local port={IsConnected=function()return true end,GetOwner=function()return actuator end,
    GetConnection=function()return {GetOwner=function()return consumer end} end}
local list={{Item={ItemClass=ore},Offset=1822,LocalOffset=1422},{Item={ItemClass=good},Offset=1702,LocalOffset=1302}}
local chain={mLeadItemIndex=0,mTailItemIndex=1,mNumItems=2,mTotalLength=1822,mConveyorChainItems=list,mConnection1=port}
actuator.mConveyorChainActor=chain
StaticFindObject=function(k)assert(k:find(target,1,true));return actuator end
local rco={GetOuter=function()return pc end}
function rco:Server_OnUse(b,pawn,offset,idx)
    assert(b==actuator and pawn==ctx.pawn and offset==1822 and idx==1)
    stock=stock+1
    chain.mLeadItemIndex=1
end
FindAllOf=function()return {rco} end
local p={op="chain",target=target,inspect=true,collectOre=true,batch=true,expected=2}
local function run()return op({params=p},ctx,util) end
assert(run().before==2 and stock==2)
p.commit=true
free=false
assert(not pcall(run))
free=true
p.expected=3
assert(not pcall(run))
p.expected=2
consumer.name="different"
assert(not pcall(run))
consumer.name="Build_AssemblerMk1_C_2147279593"
chain.mLeadItemIndex=2
assert(not pcall(run))
chain.mLeadItemIndex=0
assert(run().after==3 and stock==3)
assert(run().item==good.name and stock==3)
chain.mLeadItemIndex=-1
assert(run().item==nil and stock==3)
print("Native conveyor pickup bounds, identity, receipts and correct-material stop passed")
