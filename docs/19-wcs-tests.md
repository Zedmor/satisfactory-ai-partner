# 19 — Warehouse control: tests in the game

These tests check the warehouse control design (docs/18, WCS-1) with the FicsIt-Networks mod (FIN) before anything is
built on it. Nothing in docs/18 that depends on FIN is calibrated until these pass. The scripts in `tools/wcs/lua/` were
written from FIN's development docs. They have not been run, and there was no Lua interpreter to check their syntax, so
expect to fix names. Record every fix and every result in the table at the end; that is what the controller is built on.

## Setup

1. **Back up the save folder**, then install **FicsIt-Networks 1.3.0** (for game 1.2) with the Satisfactory Mod Manager,
   alongside the save's mods: Factory Props, FactorySpawner, Ficsit Remote Monitoring, Structural Solutions.
2. **Use a scratch save**, never the test save. Either start a new game, or load a copy of the test save under a new
   session name. Advanced Game Settings (no build cost, everything unlocked) make building quick, but they mark the save
   for good, so use them only on the scratch save.
3. **Build a test computer:** a Computer Case with a Processor Lua, RAM and an EEPROM. Add a Drive Holder with a Drive for
   test 5, and an Internet Card for test 6. Connect it with Network Cable to every part a test names.
   - Buildings without their own network connector join the network through an **Adapter**.
   - Set nicknames with the **Network Manager**; the scripts find parts by nickname.
4. **To run a script,** open the computer, paste the script into the EEPROM editor and start it. Its prints appear in the
   computer's console.
5. **Never open a container's window while a script reads it** (FIN warns that inventory calls misbehave then).

## Tests

| # | What it shows | Build | Script | Pass |
|---|---|---|---|---|
| 1 | FIN runs with the save's mods | the computer, nothing else | none: the game loads, and a one-line `print("ok")` runs | loads, no errors; the other mods still work |
| 2 | A gate releases an exact count, and fails closed | container "ST-101 A" (on the network through an Adapter) → belt → Codeable Splitter "ST-101 GATE" → middle output → belt → Truck Station | `gate-test.lua` (N = 200) | "released 200, confirmed 200"; the truck station holds exactly 200; with the computer off, nothing passes the splitter |
| 3 | How fast gates run | test 2's gate, then 12 gates, each with a full container behind it and room after it | `rate-test.lua` (60 s) | items/s per gate and in total. Target: at least 4/s per gate, so a 25-stack kit leaves in a few minutes |
| 4 | Code sends a train, with item filters | stations "WCS HUB" (freight platform: load) and "WCS SITE" (platform: unload); train "WCS T1" (1 locomotive, 1 car) with a timetable HUB → SITE set by hand; container "ST-101 A" at the hub holding two kinds of item, the test item in its first slot; cable to "WCS HUB" and the container | `train-test.lua` | the train loads only the test item at the hub, unloads it at the site, and the stops print with their rules |
| 5 | Files pass between the planner and the game | the computer with a Drive | `drive-test.lua`, run twice | after the first run, `wcs-out.txt` is in `%LOCALAPPDATA%\FactoryGame\Saved\SaveGames\Computers\<drive UUID>\`. Put a `wcs-in.txt` there, and the second run prints it |
| 6 | The game reaches a server on the same PC | the computer with an Internet Card; on the game PC the viewer server running (`node tools/viewer/serve.mjs tools/viewer/runs/<name>`, binds 127.0.0.1 only) | `http-test.lua` | status 200 and the start of the viewer page |

Also try these while the tests are built:

- **Test 2, two items:** load the container with two items. The gate releases whatever comes first, so a bay must hold
  one item.
- **Test 4, editing a stop's rules:** if editing fails, note how far the script got (each step prints). The fallback is
  timetables set by hand, with the controller choosing only which train goes.
- **Trucks:** does a truck docking at the station take the whole payload in one call? FIN 1.3.0 removed truck route
  control, so note whether `WheeledVehicle:setCurrentTarget` still exists.
- **Power:** what the computer, the splitters and the panel draw.

## Results

Fill in the result of each test, the name fixes in the scripts, and notes such as rates and failures. Commit the table with
the fixed scripts.

| # | Result | Fixes to the script | Notes |
|---|---|---|---|
| 1 | | | |
| 2 | | | |
| 3 | | | |
| 4 | | | |
| 5 | | | |
| 6 | | | |

After the tests, docs/18 gets the measured rates and any changed API names, and the hub controller is written in
`tools/wcs/` on what passed.
