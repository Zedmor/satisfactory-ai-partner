# 4. Blueprints & hot-reload

## Format and game behaviour

- A blueprint is two files: `.sbp` (the design) and `.sbpcfg` (name, description, icon, colour). Both live in `…/SaveGames/blueprints/<SessionName>/`, **per session**. They are not cloud-synced.
- `.sbp`: an uncompressed header (version, save version, build, dimensions, cost, recipe references), then a zlib-chunked body of object headers and property data. Save version 60 (1.2) uses the UE 5.4+ property tag format. Fade97's [BLUEPRINTS.md](https://github.com/Fade97/satisfactory-logistics-map/blob/main/docs/BLUEPRINTS.md) has the details.
- Blueprints **keep each machine's recipe and clock speed**.
- Designer volume: Mk1 4×4×4 foundations (32 m), Mk2 5×5×5 (40 m), Mk3 6×6×6 (48 m). **Generated blueprints are not limited by this.** FactorySpawner saves with placeholder dimensions of 1×1×1 and they still place. Oversized ones can't be opened in the Designer, though.
- The cost in the header is approximate when a file is written outside the game. Re-save the blueprint in the Designer so the game recalculates it.
- New files appear under the "Undefined" category.
- **Without a mod, the game reads the folder only when a session loads.** You'd have to reload the save.
- Dedicated server: blueprints live on the server, and the files must have the same owner as the rest of the server's files. Clients get them from the server.

## Hot-reload: no save reload

The game's own `AFGBlueprintSubsystem` (SML headers: `Source/FactoryGame/Public/FGBlueprintSubsystem.h`) has public methods that work while the game runs:

| Method | Use |
|---|---|
| `bool ReadBlueprintFromDisc(const FString& name)` | Load one blueprint file from the session folder |
| `void RefreshBlueprintsAndDescriptors()` (`UFUNCTION(BlueprintCallable)`) | "Enumerates all existing blueprints, and creates the necessary descriptors for each" |
| `void MarkRecordDataDirty()`, `void GenerateManifest()` | Persist category records, and update the manifest that multiplayer clients sync from |
| `FBlueprintHeader WriteBlueprintToArchive(record, origin, buildables, dims)` | **Have the game write a blueprint** from buildings that exist in the world |
| `UFGBlueprintDescriptor* GetBlueprintDescriptorByNameString(name)`, `DeleteBlueprintDescriptor(desc)` | Look up a blueprint, or replace one |
| `FString GetSessionBlueprintPath()` | The session's blueprint folder |

Two ways to use them:

1. **Write the file outside the game, then hot-load it.** This is FactoryArchiveLive (MIT, `mike623/factory-archive/mod/FactoryArchiveLive`). Every 2 s it lists the `.sbp` files in the session folder. A file is loaded once its size and timestamp are unchanged across two polls and its header parses. It then calls `ReadBlueprintFromDisc` → `RefreshBlueprintsAndDescriptors` → `MarkRecordDataDirty` → `GenerateManifest`, the same sequence SBS uses. Only the host or server needs it. Its README lists a few calls as "not verified yet".
2. **Have the game build the blueprint itself.** This is FactorySpawner, covered below. **It's the recommended route:** the game's own serialiser produces the file, so its layout and cost are correct.

## How FactorySpawner works (v2.3.0, about 1,350 lines of C++)

Source: https://github.com/uniqueSimon/FactorySpawner (MIT). It requires SML ^3.12 and game ≥ 491125.

1. **Chat command.** `AFactorySpawnerChat` (SML `AChatCommandInstance`) registers `/FactorySpawner`. `FFactoryCommandParser` splits text like `2 Smelter IngotIron, 3 Constructor IronPlate, beltTier 3` into `FFactoryCommandToken {Count, MachineType, Recipe?, ClockPercent?, BeltTier?}`, one per row.
2. **Lookups.** `UBuildableCache` loads building classes from hardcoded asset paths and matches recipes by class or display name. It picks the highest unlocked belt tier (Mk1–6) and pipe tier through `AFGRecipeManager::IsRecipeAvailable`.
3. **Layout table.** `MachineConfigList` holds each machine's measured footprint (metres) and the exact offsets of its belt and pipe ports. There are variants by how many solid and fluid ports a recipe uses; for example a Blender has six input variants. Each row places N identical machines side by side. A **splitter line** feeds the inputs on one side and a **merger line** collects the outputs on the other. Rows stack along Y.
4. **Spawning real buildings** near the world origin:
   - Machines use `SpawnActor`. The recipe and clock speed are set through `UFGManufacturerClipboardRCO::Server_PasteSettings`, the game's settings-paste call, or `SetRecipe`.
   - Belts use `UFGTestBlueprintFunctionLibrary::SpawnSplineBuildable` (a game test helper) plus `Respline`.
   - Lifts are used when the height difference is at least 4 m. The code sets their private `mTopTransform` by reflection, which could break when the game updates.
   - A power pole goes on every second machine, with wires between everything (`AFGBuildableWire::Connect`).
5. **Writing the blueprint.** It deletes the old "FactorySpawner" descriptor, calls `WriteBlueprintToArchive(record, Identity, buildables, FIntVector(1,1,1))`, then `RefreshBlueprintsAndDescriptors()`, and finally **destroys** the temporary buildings. The blueprint is ready to place at once, and you pay its normal cost.
6. **Companion web planner** that generates the command strings: https://uniquesimon.github.io/satisfactory-planner/

**Limits to fix in our fork:**
- Every run overwrites the single blueprint named "FactorySpawner".
- Dimensions are a 1×1×1 placeholder.
- It uses the first player controller, so it only works for the host.
- It doesn't check whether recipes are unlocked (a known issue).
- It doesn't handle byproducts.
- I saw no code linking one row's output line to the next row's inputs; this needs checking in the game.
- The input is a text command, where we want structured plans.

## Builder mod plan (our FactorySpawner fork)

1. Input: a **JSON plan**, following the [module spec](06-module-standard.md), received over a local HTTP endpoint or by watching a folder. Keep the chat command for people.
2. One blueprint per module, with a stable name and tag (e.g. `AIP-MOTOR-S-v1`), the real dimensions, and the manifest in the description.
3. Validation: recipes unlocked, port counts match the recipe, footprint fits the module's cells.
4. Layout: standard port positions, fixed power-link positions, floor and ceiling openings for stacking.
5. Reply through chat: `AFGChatManager::BroadcastChatMessage` (see `FactorySpawner.cpp::ChatLog`).
6. Fallback for files written outside the game: add a FactoryArchiveLive-style folder watcher.
