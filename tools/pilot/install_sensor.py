"""Install the local geometry sensor and bounded movement methods in SatisfactoryAgent."""
import argparse
import os
import re
import tempfile
from pathlib import Path


def replace(path, contents):
    if path.name.startswith("pilot_") or path.name == "factory_control.lua":
        guard = Path(__file__).with_name("bounded.lua").read_bytes()
        contents = b"local ipairs=(function()\n" + guard + b"\nend)()\n" + contents
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        out.write(contents)
    try:
        os.replace(out.name, path)
    finally:
        Path(out.name).unlink(missing_ok=True)


def validate_extension(source):
    # One type-checked conveyor helper is retained. Pipe connections must go
    # through the build gun so the game owns fluid network registration.
    conveyor = b'beltEnd:SetConnection(inlet)'
    if conveyor in source and b'assert(beltEnd:IsA(class) and inlet:IsA(class)' in source:
        source = source.replace(conveyor, b"", 1)
    if re.search(rb":\s*(Set|Clear)Connection\s*\(", source):
        raise ValueError("Use native tools for pipe connections.")
    if b"RemoveIngredientsAndAwardRewards" in source:
        raise ValueError("Unsafe direct workshop completion. Use the workshop UI.")
    # Nested indices are read from a saved game, never through UE4SS reflection.
    if b"mLightweightClassAndIndices" in source:
        raise ValueError("Unsafe nested proxy array. Use the offline save reader.")


def install(scripts):
    for src in Path(__file__).parent.glob("*.lua"):
        if not src.name.startswith("test_"):
            validate_extension(src.read_bytes())
    dispatcher = scripts / "commissioning.lua"
    original = dispatcher.read_bytes()
    newline = b"\r\n" if b"\r\n" in original else b"\n"
    anchor = b"return function(request, context)" + newline
    branch = b'    if request.method=="pilotSense" then return dofile(context.root.."/Scripts/pilot_sensor.lua")(request,context) end' + newline
    if original.count(anchor) != 1 or (b'pilotSense' in original and branch not in original):
        raise ValueError("Unrecognized commissioning dispatcher")
    replace(scripts / "pilot_sensor.lua", Path(__file__).with_name("sensor.lua").read_bytes())
    walk = b'    if request.method=="pilotWalk" or request.method=="pilotWalkStatus" then return dofile(context.root.."/Scripts/pilot_walk.lua")(request,context) end' + newline
    if b'pilotWalk' in original and walk not in original:
        raise ValueError("Unrecognized pilot walk dispatcher")
    replace(scripts / "pilot_walk.lua", Path(__file__).with_name("walk.lua").read_bytes())
    configured = original if branch in original else original.replace(anchor, anchor + branch)
    if walk not in configured:
        configured = configured.replace(branch, branch + walk)
    control = b'    if request.method=="factoryControl" then return dofile(context.root.."/Scripts/factory_control.lua")(request,context) end' + newline
    if b'factoryControl' in original and control not in original:
        raise ValueError("Unrecognized factory control dispatcher")
    replace(scripts / "pilot_travel.lua", Path(__file__).with_name("travel.lua").read_bytes())
    replace(scripts / "pilot_route.lua", Path(__file__).with_name("route.lua").read_bytes())
    replace(scripts / "pilot_powder.lua", Path(__file__).with_name("powder.lua").read_bytes())
    replace(scripts / "pilot_warehouse.lua", Path(__file__).with_name("warehouse.lua").read_bytes())
    replace(scripts / "pilot_fast_context.lua", Path(__file__).with_name("fast_context.lua").read_bytes())
    replace(scripts / "pilot_actor_index.lua", Path(__file__).with_name("actor_index.lua").read_bytes())
    replace(scripts / "pilot_supply.lua", Path(__file__).with_name("replenish.lua").read_bytes())
    replace(scripts / "pilot_radio.lua", Path(__file__).with_name("radio.lua").read_bytes())
    replace(scripts / "pilot_construction.lua", Path(__file__).with_name("construction.lua").read_bytes())
    replace(scripts / "pilot_electronics.lua", Path(__file__).with_name("electronics.lua").read_bytes())
    replace(scripts / "factory_control.lua", Path(__file__).with_name("control.lua").read_bytes())
    if control not in configured:
        configured = configured.replace(anchor, anchor + control)
    marker = b'    if request.method=="locatorMarker" then return dofile(context.root.."/Scripts/locator_marker.lua")(request,context) end' + newline
    if b'locatorMarker' in original and marker not in original:
        raise ValueError("Unrecognized marker dispatcher")
    replace(scripts / "locator_marker.lua", Path(__file__).with_name("locator_marker.lua").read_bytes())
    if marker not in configured:
        configured = configured.replace(anchor, anchor + marker)
    startup = scripts / "main.lua"
    main = startup.read_bytes()
    eol = b"\r\n" if b"\r\n" in main else b"\n"
    after = b'local extensionState={uiRecoverySupported=true}' + eol
    init = b'extensionState.locatorDistance=dofile(root.."/Scripts/locator_hud.lua")(helpers)' + eol
    if init not in main and main.count(after) != 1:
        raise ValueError("Unrecognized game agent startup for locator HUD")
    replace(scripts / "locator_hud.lua", Path(__file__).with_name("locator_hud.lua").read_bytes())
    updated = main if init in main else main.replace(after, after + init)
    index = b'helpers.pilotActors,helpers.pilotStats=dofile(root.."/Scripts/pilot_actor_index.lua")(helpers)' + eol
    if index not in updated:
        updated = updated.replace(init, init + index)
    # Scope helper overrides to this agent. Wait for a matching local
    # controller and world before enabling the indexed lookup.
    hook = b'    local world=helpers.GetWorld()' + eol + b'    return pc,world,valid(pc) and pc.Pawn or nil'
    if b'pilot_fast_context.lua' not in updated and updated.count(hook) == 1:
        setup = eol.join([
            b'    local world=helpers.GetWorld()',
            b'    if not extensionState.contextTried and valid(pc) and valid(world) then',
            b'        extensionState.contextTried=true',
            b'        local ok,err=pcall(function()',
            b'            extensionState.fastContext=dofile(root.."/Scripts/pilot_fast_context.lua")(helpers)',
            b'            extensionState.fastContext("enable",pc,world)',
            b'        end)',
            b'        if not ok then print("[SatisfactoryAgent] standard controller lookup "..tostring(err)) end',
            b'    end',
            b'    return pc,world,valid(pc) and pc.Pawn or nil',
        ])
        updated = updated.replace(hook, setup)
    supply = b'extensionState.supply=dofile(root.."/Scripts/pilot_supply.lua")(helpers,root.."/Scripts",json)' + eol
    if supply not in updated:
        updated = updated.replace(init, init + supply)
    radio = b'extensionState.radio=dofile(root.."/Scripts/pilot_radio.lua")(helpers,root.."/Scripts",json)' + eol
    if radio not in updated:
        updated = updated.replace(supply, supply + radio)
    construction = b'extensionState.construction=dofile(root.."/Scripts/pilot_construction.lua")(helpers,root.."/Scripts",json)' + eol
    if construction not in updated:
        updated = updated.replace(radio, radio + construction)
    electronics = b'extensionState.electronics=dofile(root.."/Scripts/pilot_electronics.lua")(helpers,root.."/Scripts",json)' + eol
    if electronics not in updated:
        updated = updated.replace(construction, construction + electronics)
    legacy = b'extensionState.hubDisplays=dofile(root.."/Scripts/pilot_displays.lua")(helpers,root.."/Scripts",json)' + eol
    displays = legacy.replace(b'json)', b'json,extensionState)')
    updated = updated.replace(legacy, displays)
    replace(scripts / "pilot_displays.lua", Path(__file__).with_name("hub-displays.lua").read_bytes())
    if displays not in updated:
        updated = updated.replace(supply, supply + displays)
    if updated != main:
        replace(startup, updated)
    if configured != original:
        replace(dispatcher, configured)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scripts", type=Path)
    install(parser.parse_args().scripts)
