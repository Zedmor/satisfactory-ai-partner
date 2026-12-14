-- WCS-1 train test (docs/19, test 4): the controller rewrites a train's stops and item filters, then sends it.
-- Untested in the game: check every call against the installed FicsIt-Networks version.
-- Build: two stations named "WCS HUB" and "WCS SITE", each with one freight platform (hub: load, site: unload), a
-- train named "WCS T1" (1 locomotive, 1 freight car) with a timetable WCS HUB -> WCS SITE set by hand. A container
-- "ST-101 A" holding the test item at the hub. Network: a cable to the station "WCS HUB" and to the container's adapter.
-- Expect: the printed stops, then the train loads only the test item at the hub and unloads it at the site.

local function find(nick)
  local ids = component.findComponent(nick)
  assert(ids and ids[1], "no network component named " .. nick)
  return component.proxy(ids[1])
end

local hub = find("WCS HUB")
local bay = find("ST-101 A")
local stack = bay:getInventories()[1]:getStack(0)
assert(stack and stack.count > 0, "ST-101 A: put the test item in its first slot")
local item = stack.item.type
print("test item", item.name)

local ok, graph = pcall(function() return hub:getTrackGraph() end)
assert(ok and graph, "station has no getTrackGraph() in this FIN version: note it in docs/19")
local train
for _, t in ipairs(graph:getTrains()) do if t:getName() == "WCS T1" then train = t end end
assert(train, "no train named WCS T1 on this track")

local tt = train:getTimeTable()
assert(tt and tt.numStops >= 2, "give WCS T1 a timetable WCS HUB -> WCS SITE by hand first")
for i = 0, tt.numStops - 1 do
  local st = tt:getStop(i)
  local rs = st:getRuleSet()
  print(i, st.station.name, "definition", rs.definition, "duration", rs.duration)
end

-- stop 0 (hub): load only the test item, fully; stop 1 (site): unload only the test item, fully
local s0, s1 = tt:getStop(0), tt:getStop(1)
local r0, r1 = s0:getRuleSet(), s1:getRuleSet()
r0:setLoadFilters({ item }); r0.definition = 1
r1:setUnloadFilters({ item }); r1.definition = 1
s0:setRuleSet(r0); s1:setRuleSet(r1)
print("set stop 0", tt:setStop(0, s0), "stop 1", tt:setStop(1, s1))
tt:setCurrentStop(0)
train:setSelfDriving(true)
print("WCS T1 sent: watch it load only " .. item.name .. " at WCS HUB and unload it at WCS SITE")
