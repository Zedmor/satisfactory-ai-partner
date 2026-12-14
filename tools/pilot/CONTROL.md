# Satisfactory character control

See [Foreman work queue](QUEUE.md) for the Discord board, local worker, placement receipts and recovery after interruption.

The planner calls the MCP tool `execute_mission` once per objective. The executor runs locally, resolves loaded actors, reads game geometry, chooses skills, observes their effects and returns a receipt. The same implementation serves the CLI. Runtime control uses the SatisfactoryAgent game-thread mailbox. Screenshots, FRM, Grafana and model inference are optional.

## How the pilot makes decisions

A caller supplies a mission through MCP over standard input/output or through the CLI. Python runs the mission in WSL. For terrain navigation it searches the local heightmap with A*, then the Lua mod on the Windows game thread probes collision and sends movement inputs. A local directory holds JSON commands and receipts. Each receipt reports the movement Unreal actually produced. Vehicle steering uses the difference between the vehicle heading and the bearing to its next waypoint. The mission executor requires no model inference. The separate `pilot.py` experiment uses a CPU MiniLM encoder to match short instructions to landmarks.

## Run in this project

From the repository root, run:

```sh
./scripts/factory-control status
./scripts/factory-control run-order --session test \
  --instruction 'travel to nearest storage and pick up Motor'
```

Read `status` to get the active session name. A pickup collects one loose pickup or one storage stack. The result includes the bag count before and after. The storage skill needs a free inventory slot.

`deposit` previews moving one backpack stack into an empty slot of an exact storage actor within 6.5 m.
Pass the session, target ID, item, and the current total for that item in each inventory as
`--expected-bag` and `--expected-stored`. Add `--commit` to move one stack. The receipt reports the
two changes. Check both inventories before continuing if a receipt is missing.

A planner can send the following MCP arguments. Use a distinct `mission_id` for each intended execution and reuse it when retrying the same request.

```json
{
  "session": "test",
  "mission": {
    "mission_id": "fetch-motors-001",
    "destination": {"kind": "storage", "containing": "Motor"},
    "pickup": "Motor",
    "allow_build_ladder": true,
    "max_steps": 64
  }
}
```

For the CLI, pass the inner mission object as JSON to `./scripts/factory-control execute-mission --session test --mission '…'`. The outer planner can also use the typed MCP schema for these fields.

| Mission field | Behavior |
| --- | --- |
| `destination` | A world point `{"x":…,"y":…,"z":…}` in Unreal centimetres, or a target with `kind`, optional actor `id`, and optional item `containing`. Kinds are `hub`, `elevator`, `storage`, `pickup`, `vehicle` and `ladder`. An omitted ID selects the nearest matching loaded actor. |
| `waypoints` | Ordered intermediate points on foot. Supply these for a known path around a building or across a bridge. |
| `terrain_navigation` | Set to true for long outdoor walks. The controller plans on the local terrain map, checks movement in the game, and attempts a detour when a stride stalls. The final approach uses the target actor or its actual XYZ. |
| `vehicle_route` | Optional first leg. Provide `vehicle_id` from `vehicles` and either `road` as an ordered array of road coordinates or `terrain_to` as one destination point for a map-routed leg. Terrain routing estimates natural ground. Bridges, buildings and road decks need field verification. The Pioneer approaches the vehicle, enters, steers along the supplied route, brakes, exits, then proceeds on foot. Start on foot or in the specified vehicle. |
| `pickup` | Exact localized item name or game descriptor such as `Desc_Motor_C`. At a named landmark or waypoint destination, the executor searches nearby sources within `search_radius_cm`, default 1,500 cm. |
| `allow_build_ladder` | Permits the executor to spend carried materials on a ladder for an elevated approach. It first looks for an existing reachable ladder. New ladders require an unlocked recipe and a valid build-gun anchor. |
| `build` | After arrival and any pickup, select and place a recipe. Supply `recipe`, absolute `yaw` and `pitch` in degrees, optionally `rotation_steps` and `finish_pitch` for ladder height. Use `recipes` to discover exact IDs. |
| `max_steps` | Bounds the navigation loop. Default 64, maximum 180. The executor can return a blocked outcome with its progress. |
| `mission_id` | Enables durable replay protection for the session and payload. A completed duplicate returns its original result. After a process interruption, an uncertain ID stays recorded to prevent a duplicate pickup or build. |

Read `outcome`, `effects`, `last_actions` and the final pose. Only `completed` signals mission success. Examples of other outcomes include `route_blocked`, `needs_ladder_anchor`, `placement_blocked` and `step_budget_exhausted`. Inspect the game state and supply a revised route when needed. The default short-range pilot uses local collision samples. Outdoor routes use the optional terrain cache. Use `plan-route --x X --y Y --z Z --mode foot` or `--mode vehicle` to preview a route from the current pawn without moving. Coordinates are Unreal centimetres. A large factory, long off-road journey or arbitrary multi-stage belt layout can require additional planning. Vehicle routes cover wheeled vehicles.

For an outdoor map, run `tools/pilot/.venv/bin/python tools/pilot/terrain_route.py SURVEY_DIR` with the co-registered 2048 × 2048 `height.npy` and `art.png` from the survey. Preparing the cache requires Pillow. Its default location is `$XDG_DATA_HOME/satisfactory-pilot/terrain-v1.npz` (normally under `~/.local/share`). Set `SATISFACTORY_TERRAIN_CACHE` for a different path. A* searches the height and land mask locally. The walking and vehicle profiles apply different grade limits. Failure to find a terrain route calls for a field check of bridges, rock overhangs or crossings.

## Individual skills

Use `follow_route` for a surveyed footpath. Supply a JSON array of up to 24 world XYZ points in centimetres, with a maximum total length of 120 m. The game follows the route with bounded strides, checks ground contact, slope, health and manual takeover, and reports the last confirmed position. Pass `wait=false` and poll `route_status(sequence)` for asynchronous movement. Use `cancel_route(session, sequence)` to request a stop. Read the original receipt if another tool briefly owns the mailbox.

A grounded terrain stride checks for unprotected radiation each frame. If exposure starts during a level stride, the pilot checks footing behind it and can back out along that stride. Both `radiation_retreat` and `radiation_stop` end the route. Recheck zone and health before resuming. Manual input, damage, changed support or a jump can prevent retreat. Use individual `walk` requests for supervised escape.

A terrain walking step covers up to 250 cm. On an obstacle it checks overhead clearance and looks for a supported landing before jumping. Receipts include forward displacement, rise, landing and health. A nearby confirmed attacker within melee reach can trigger one primary swing with the equipped zapper or basher. A swing ends the mission and returns control. An ambiguous encounter or health loss also stops movement.

Use `./scripts/factory-control --help` to list commands. MCP uses the same names with underscores. Vehicle drive pulses release their inputs and the vehicle can coast afterward. Build primitives expose recipe selection, hologram rotation and preview, and placement at the exact preview coordinates. The placement receipt reports the new actor ID when the game exposes it, a distinct ladder adjustment step, or an unconfirmed result. Inspect an unconfirmed placement before issuing another one.

## Install in another checkout

Use the existing SatisfactoryAgent mod and its matching Python mailbox client. The default project layout uses a companion `satisfactory/tools/bridge_client.py` checkout alongside the workspace. Set `SATISFACTORY_BRIDGE_TOOLS` and, if needed, `SATISFACTORY_MAILBOX` to configure another installation.

The single-player agent compares the indexed local controller and world with the normal lookup at startup and whenever either identity changes. It obtains the pawn on each read. If validation fails the normal lookup stays available. The automatic collectors use the current world's actor index only after comparing every live object identity for each class with a baseline scan. Changing worlds or rolling back game time clears the class cache. No shared UEHelpers files are changed.

The local warehouse operations `fast_context` and `actor_index` both accept `command="status"`, `"restore"` or `"enable"`. Restore switches the running agent back to the normal lookup. The `timings` operation samples one frame and two controller lookups. Use a longer interval of measured conveyor flow for production planning.

```sh
uv venv --python 3.11 tools/pilot/.venv
uv pip install --python tools/pilot/.venv/bin/python -r tools/pilot/requirements.txt
./scripts/factory-control install
./scripts/factory-control status
codex mcp get satisfactory_control
```

The project Codex configuration starts `./scripts/factory-control mcp` over stdio. Open a new Codex session in the trusted project to load its registration. Other MCP clients can launch the same executable with the argument `mcp`. Allow a long tool timeout for multi-step missions. The mission journal lives under `$XDG_STATE_HOME/satisfactory-control`, defaulting to `~/.local/state/satisfactory-control`.
