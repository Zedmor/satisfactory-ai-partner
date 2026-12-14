-- WCS-1 drive test (docs/19, test 5): files pass between the game and the planner through the drive's folder.
-- Untested in the game: check every call against the installed FicsIt-Networks version.
-- Build: the computer with a Drive Holder and a Drive. Run once: it prints the drive UUID and writes /wcs-out.txt.
-- Then, from outside the game, put a file wcs-in.txt in %LOCALAPPDATA%\FactoryGame\Saved\SaveGames\Computers\<UUID>\
-- and run again: it prints the file.

local fs = filesystem
if fs.initFileSystem("/dev") == false then computer.panic("cannot initialise /dev") end
local drives = fs.children("/dev")
for _, d in ipairs(drives) do print("device", d) end
local uuid
for _, d in ipairs(drives) do if d ~= "serial" and #d >= 16 then uuid = d end end
assert(uuid, "no drive: put a Drive in the Drive Holder")
fs.mount("/dev/" .. uuid, "/")
print("drive", uuid, "mounted at /")
for _, f in ipairs(fs.children("/")) do print("  /" .. f) end

local out = fs.open("/wcs-out.txt", "w")
out:write("written by the game at computer.millis() = " .. computer.millis() .. "\n")
out:close()
print("wrote /wcs-out.txt: look for it in the Computers\\" .. uuid .. " folder")

if fs.exists("/wcs-in.txt") then
  local f = fs.open("/wcs-in.txt", "r")
  local s = f:read(4096)
  f:close()
  print("read /wcs-in.txt:", s)
else
  print("no /wcs-in.txt yet")
end
