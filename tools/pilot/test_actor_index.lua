local now,world,scans,events=10,12,0,0
local function entry(n,name)
    local v={IsValid=function(self)return not self.dead end,GetAddress=function()return n end}
    function v:GetFName() return {ToString=function()return name end}end
    function v:GetWorld()return entry(world)end
    function v:GetClass()return self.cls end
    return v
end
local a,b,cls=entry(5),entry(6),entry(7,"Bin")
a.cls=cls;b.cls=cls
local real={a,b}
function FindAllOf(k) scans=scans+1;return real end
local gs={GetTimeSeconds=function()return now end}
local bad=false
function gs:GetAllActorsOfClass(w,c,out)
    events=events+1
    for i,v in ipairs(real)do out[i]={get=function()return bad and a or v end}end
end
local query,s=dofile("actor_index.lua")({GetGameplayStatics=function()return gs end})
local function get()return query(entry(world),"Bin")end
assert(#get()==2 and scans==1 and s.matches==1)
real={b}
assert(#get()==1 and get()[1]==b and scans==1)
now=2
assert(#get()==1 and scans==2)
world=13
bad=true;real={a,b}
assert(get()[2]==b and s.misses==1)
bad=false
assert(get()[2]==b and scans==4 and s.hits==2)
cls.dead=true
assert(#get()==2 and scans==5)
print("actor index tests passed")
