local bounded=dofile("bounded.lua")
local reads=0
for _,count in ipairs({0,1,3}) do
    local seq=setmetatable({},{
        __len=function()return count end,
        __index=function(_,i)assert(i<=count,"read outside allocation");reads=reads+1;return i end
    })
    for i,v in bounded(seq) do assert(i==v) end
end
assert(reads==4)
local n=2
local live=setmetatable({},{__len=function()return n end,__index=function(t,i)return i end})
assert(not pcall(function()for _ in bounded(live) do n=1 end end))
assert(not pcall(function()bounded(setmetatable({},{__len=function()return 536870913 end}))end))
print("Bounded iteration passed for empty, single, multiple, changing and oversized arrays")
