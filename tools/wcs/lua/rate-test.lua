-- WCS-1 rate test (docs/19, test 3): how many items per second the controller moves through Codeable Splitters.
-- Untested in the game: check every call against the installed FicsIt-Networks version.
-- Build: as gate-test.lua, once per gate (1 gate first, then 12). Every Codeable Splitter on the network is a gate;
-- each needs a full container behind it and room after its middle output (a sink or an empty container).
-- Expect: items/s per gate and in total. Note them in docs/19 (results).

local T = 60           -- seconds
local OUT = 1          -- middle output

local gates = component.proxy(component.findComponent(classes.CodeableSplitter))
assert(#gates > 0, "no Codeable Splitter on the network")
for _, g in ipairs(gates) do event.listen(g) end
print("gates", #gates)

local n, t0 = {}, computer.millis()
local t_end = t0 + T * 1000
while computer.millis() < t_end do
  local moved = false
  for i, g in ipairs(gates) do
    if g:transferItem(OUT) then n[i] = (n[i] or 0) + 1; moved = true end
  end
  if not moved then event.pull(0.05) end
  while event.pull(0) do end      -- drop queued signals; this test counts transfers only
end
local s, total = (computer.millis() - t0) / 1000, 0
for i = 1, #gates do
  total = total + (n[i] or 0)
  print(string.format("gate %d: %d items, %.1f/s", i, n[i] or 0, (n[i] or 0) / s))
end
print(string.format("total %d items in %.0f s: %.1f items/s (%.0f/min)", total, s, total / s, total / s * 60))
