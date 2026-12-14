-- WCS-1 gate test (docs/18, test 2): release exactly N items from a bay through a Codeable Splitter.
-- Untested in the game: check every call against the installed FicsIt-Networks version (1.3.0 for game 1.2).
--
-- Build in a scratch save:
--   Industrial Storage Container (nickname "ST-101 A", on the network through an Adapter)
--   -> belt -> Codeable Splitter (nickname "ST-101 GATE") -> middle output -> belt -> Truck Station
--   Computer Case with Processor Lua, RAM and EEPROM; a network cable to the splitter and the adapter.
-- Expect: "released N, confirmed N" and the bay stock down by N. Stop the computer and check that nothing passes.

local N = 200          -- items to release
local OUT = 1          -- splitter output: 0 left, 1 middle, 2 right

local function find(nick, required)
  local ids = component.findComponent(nick)
  if not (ids and ids[1]) then
    if required then error("no network component named " .. nick) end
    return nil
  end
  return component.proxy(ids[1])
end

local gate = find("ST-101 GATE", true)
local bay = find("ST-101 A", false)
event.listen(gate)

local function stock()
  if not bay then return -1 end
  local n = 0
  for _, inv in ipairs(bay:getInventories()) do n = n + inv.itemCount end
  return n
end

print("bay stock before", stock())
local sent, confirmed, t0 = 0, 0, computer.millis()
while sent < N do
  if gate:transferItem(OUT) then
    sent = sent + 1
  else
    local e = event.pull(1.0)          -- wait for the next item (ItemRequest) or a confirmation
    if e == "ItemOutputted" then confirmed = confirmed + 1 end
  end
end
local deadline = computer.millis() + 5000
while confirmed < sent and computer.millis() < deadline do
  if event.pull(0.5) == "ItemOutputted" then confirmed = confirmed + 1 end
end
local s = (computer.millis() - t0) / 1000
print(string.format("released %d, confirmed %d in %.1f s (%.1f items/s); bay stock after %d",
                    sent, confirmed, s, sent / math.max(s, 0.001), stock()))
