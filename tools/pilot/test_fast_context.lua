local function obj(n)
    return {IsValid=function(self) return not self.dead end,GetAddress=function() return n end,
      IsLocalPlayerController=function(self) return not self.remote end,GetWorld=function(self) return self.world end}
end
local gi,pc,world=obj(1),obj(2),obj(3)
pc.world=world
local current,instance,scans=pc,gi,0
local gs={GetPlayerController=function(_,context,index)
    assert(index==0 and context==gi)
    if current=="error" then error("map load") end
    return current
end,GetGameInstance=function() return instance end}
local h={GetGameInstance=function() return gi end,GetGameplayStatics=function() return gs end}
h.GetPlayerController=function() scans=scans+1 return pc end
h.GetWorld=function()
    local c=h.GetPlayerController()
    if c and c:IsValid() then return c:GetWorld() end
    return world
end
local original=h.GetPlayerController
local run=dofile("fast_context.lua")(h)
assert(not run("preview",pc,world).enabled)
assert(not pcall(run,"enable",pc,obj(4)))
assert(h.GetPlayerController==original)
assert(run("enable",pc,world).enabled)
for i=1,30 do assert(h.GetPlayerController()==pc and h.GetWorld()==world) end
assert(scans==0)
-- Possession on a new map revalidates, then leaves scans off the tick path.
pc,world=obj(5),obj(6)
pc.world=world
current=pc
assert(h.GetWorld()==world and h.GetPlayerController()==pc and scans==1)
current=obj(9)
current.world=obj(10)
assert(h.GetPlayerController()==pc and h.GetWorld()==world)
current=pc
pc.remote=true
assert(h.GetWorld()==world)
pc.remote=nil
instance=obj(8)
assert(h.GetWorld()==world)
instance=gi
gi.dead=true
assert(h.GetPlayerController()==pc)
gi.dead=nil
current="error"
assert(h.GetWorld()==world)
pc=nil current=nil
assert(h.GetPlayerController()==nil and h.GetWorld()==world)
assert(run("status").fallbacks>=8)
assert(not run("restore").enabled and h.GetPlayerController==original)
print("context lookup tests passed")
