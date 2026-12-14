-- WCS-1 HTTP test (docs/19, test 6): the game reaches a server on the same PC through the Internet Card.
-- Untested in the game: check every call against the installed FicsIt-Networks version.
-- Build: the computer with an Internet Card. On the game PC, run the viewer server (it binds 127.0.0.1 only):
--   node tools/viewer/serve.mjs tools/viewer/runs/<name>
-- Expect: status 200 and the start of the viewer page.

local URL = "http://127.0.0.1:8649/"
local card = computer.getPCIDevices(classes.FINInternetCard)[1]
assert(card, "no Internet Card in the computer")
local req = card:request(URL, "GET", "")
local code, body = req:await()
print("status", code)
print(string.sub(tostring(body), 1, 200))
