---
name: add-multiplayer-support
disable-model-invocation: true
description: "Make a RimWorld mod compatible with the RimWorld Multiplayer mod (rwmt.Multiplayer): audit what the mod mutates and from where, add the Multiplayer API package, register [SyncMethod]/[SyncWorker]s, route UI actions (gizmos, float menus, windows, ITabs, settings) through synced commands, fix non-deterministic simulation code, and gate what can't be synced. Use when asked to add multiplayer support/compatibility (full or partial) to a mod, make a mod 'MP compatible', or fix multiplayer desyncs in a mod."
---

# Adding Multiplayer support to a mod

Ask the user (AskUserQuestion) whenever something is unclear; don't guess. Do not commit unless told to.

**Reference implementations** (read for shape, don't copy wholesale):

- `../Third-Party/rw.eprime/` (not the user's code): `WorkRoles`, `QualityJobs`, `Implanner`, `Readouts`. Each has `src/<Mod>/MultiplayerSupport.cs` (registration and `[SyncWorker]`s) and a static commands class (`RoleCommands.cs`, `Commands.cs`, `PlannerCommands.cs`, `ReadoutCommands.cs`) holding every `[SyncMethod]`. `rw.eprime/AGENTS.md` "Multiplayer determinism" is a good rule set; `WorkRoles/src/WorkRoles/ColonyScope.cs` has the `RealPlayerFaction` pattern.
- Adaptive Storage (workshop `3033901359`, ships `Source/`): `ModCompatibility/Multiplayer.cs`, `GodModeGizmos.cs` (`[SyncMethod(debugOnly = true)]`).

**Ground truth** for anything below: decompile the Multiplayer mod (workshop `2606448745`, `<version>/Assemblies/0MultiplayerAPI.dll` for the API, `<version>/AssembliesCustom/Multiplayer.dll` for the implementation) with the decompiler MCP. Useful `Multiplayer.dll` types: `Multiplayer.Client.SyncDictRimWorld` (every RimWorld type it can serialize), `SyncDelegates.Init` / `SyncMethods` / `SyncFields` (exactly which vanilla UI is synced), `MultiplayerStatic.DoPatches` (designator and `Rand` patches), `SyncMethod.DoSync`. API docs: <https://hackmd.io/@rimworldmultiplayer/dev-mapi> (tutorial), <https://hackmd.io/@rimworldmultiplayer/dev-detailed> (reference). The docs' `SyncWorker` examples have compile errors; trust the decompiled API.

## How Multiplayer works

Use this model when deciding what needs to change:

- **Lockstep simulation.** Every client runs the full simulation and must reach identical state from identical inputs. Nothing is replicated by sending state; only *commands* travel.
- **Commands** are calls to registered sync methods, sync fields and designators. A sync call made from the interface (`MP.InInterface`) is serialized, sent to the server, and executed on **every** client, including the issuer, at the same tick. On the issuer the original call returns immediately **without running** the method (`SyncMethod.DoSync` returns true and the call is skipped). Its effect shows up a frame or more later.
- **Sync calls made from non-interface code run directly**: ticks, or code already inside an executing command. There is no network round-trip. Calling a `[SyncMethod]` from deterministic tick code is therefore safe.
- **Desync detection** compares `Rand` state and other checksums between clients. Any divergence is a desync. Typical causes: a mutation done only locally, a `Rand` call made during a tick or command on only some clients, or a decision based on local state.
- **Joining clients load the host's save.** Any simulation-relevant state that isn't saved through `ExposeData` exists only on clients that were already running. Static fields, lazily built caches and history-derived values are the usual cases.
- **Mod settings are not synced.** The host can enable "Sync configs", which copies the host's mod config files to joiners when they connect. Changes made during the session are never synced.
- `MP.enabled` means the Multiplayer mod is loaded. `MP.IsInMultiplayer` means a session is running. Single-player with the Multiplayer mod loaded is `enabled && !IsInMultiplayer`, and sync calls then run directly.

## 0. Scope with the user

Ask which of these they want. "Partial" is legitimate and often the right first step.

- **Full support:** every player-facing feature works in multiplayer.
- **Partial / "doesn't desync":** core features are synced. Features that are hard to sync are disabled while `MP.IsInMultiplayer`, with a tooltip saying why.
- Also ask which RimWorld versions it must work on. Multiplayer itself supports only the versions in its `About.xml` `<supportedVersions>` (check `2606448745/About/About.xml`). On versions it doesn't support, the integration must still build and stay inert.

## 1. Audit the mod

Produce a written list, kept in the conversation and not in a file, of every place the mod **changes game state** and where that change is triggered from. Classify each entry:

- **(a) Simulation:** ticks (`Tick*`, `CompTick*`, `MapComponentTick`, `GameComponentTick`, `WorldComponentTick`), job drivers and givers, Harmony patches on simulation methods, incident and storyteller code, `SpawnSetup`, `PostMake`, `ExposeData`. This code runs on every client. It must be **deterministic** (step 5).
- **(b) Interface-originated:** anything a player click, key, drag or text field triggers. It must go through a sync command (step 4). Search with:

  ```bash
  rg -n --type cs -e 'Command_Action|Command_Toggle|Command_Target|Command\b|toggleAction|action\s*=|defaultAction|FloatMenuOption\(|GetFloatMenuOptions|Widgets\.(Button|Checkbox|Slider|HorizontalSlider|TextField|IntEntry|IntRange|FloatRange|Dropdown)|Listing_Standard|DoWindowContents|FillTab|GetGizmos|CompGetGizmosExtra|GetWornGizmos|ProcessInput|Designator|KeyBindingDef|DoSettingsWindowContents|Dialog_|Find\.WindowStack\.Add|Event\.current|ITab' Source/
  ```

- **(c) Local presentation only:** view modes, sort orders, expanded/collapsed state, scroll positions, caches feeding only rendering. These must stay out of synced state and must never feed (a) or (b).

For every (b) entry note what it mutates and which objects identify the target (Thing, Pawn, Map, comp, def, bill, zone...).

Also list the **non-determinism hazards** (step 5) by searching:

```bash
rg -n --type cs -e 'Rand\.|UnityEngine\.Random|new System\.Random|new Random\(|DateTime|Stopwatch|Time\.(time|realtime|frameCount|unscaled)|RealTime\.|GetHashCode|Find\.(CurrentMap|Selector|CameraDriver|WindowStack|UIRoot|MainTabsRoot)|Faction\.OfPlayer|Prefs\.|LoadedModManager\.GetMod|\.Settings\b|Task\.|Thread|Parallel\.|static .*(List|Dictionary|HashSet|Cache)' Source/
```

Show the user the classified list before changing code if it's large or if any feature looks unsyncable.

## 2. Project setup

Add the API package to **the main mod project** (and to any project that uses MP types):

```xml
<ItemGroup>
    <!-- Multiplayer API; 0MultiplayerAPI.dll ships in Assemblies. NU1701: the package is net472 (1.7 builds net10.0). -->
    <PackageReference Include="RimWorld.MultiplayerAPI" Version="0.6.0" NoWarn="NU1701" />
    <!-- The API package depends on Krafs.Rimworld.Ref >= 1.6.4518; keep each version's own Ref package. -->
    <PackageReference Update="Krafs.Rimworld.Ref" NoWarn="NU1605" />
</ItemGroup>
```

Tested with the shared `Common.props` on 1.4, 1.5, 1.6 and 1.7. Without the two `NoWarn`s, 1.7 warns NU1701, and 1.5 and older fail with NU1605 (a package downgrade). The `Update` item leaves each version's `Krafs.Rimworld.Ref` where `Common.props` puts it. `0MultiplayerAPI.dll` lands in `<version>/Assemblies` for every version. Check that `.vscode/build_config.sh` and the release workflow ship everything in `Assemblies` (they normally do).

Rules:

- **Ship `0MultiplayerAPI.dll` with the mod.**
  - Without the Multiplayer mod, the API's `MP` static constructor installs a dummy implementation and `MP.enabled` is false, so all MP calls are inert.
  - The `0` prefix makes it load before the mod's own assembly.
  - Many mods ship a copy. The first one loaded wins, so code must not call API members newer than what other mods might ship (see `RealPlayerFaction` in step 4).
- **Never ILRepack or merge `0MultiplayerAPI.dll`** into another assembly. The merged copy's `IAPI` type wouldn't match the bridge in `Multiplayer.dll`, and the API would log "Multiplayer mod detected but it has no MPAPI Bridge" and stay disabled. If the mod ILRepacks (e.g. DebugAssistance's `ILRepack.targets`), exclude it.
- No `About.xml` dependency or `loadAfter` on `rwmt.Multiplayer` is needed.

## 3. Registration

One class per assembly that has sync members:

```csharp
using Multiplayer.API;

namespace MyMod;

[StaticConstructorOnStartup]
internal static class MultiplayerSupport
{
    static MultiplayerSupport()
    {
        if (!MP.enabled)
        {
            return;
        }
        MP.RegisterAll(typeof(MultiplayerSupport).Assembly);
        // Manual MP.RegisterSyncMethod / RegisterSyncWorker / RegisterSyncField calls go here.
    }
}
```

- `[StaticConstructorOnStartup]` runs after every mod's assemblies and the Multiplayer mod's custom assemblies have loaded. Don't touch `MP` from a `Mod` constructor or a static field initializer that runs earlier: `MP`'s static constructor decides `MP.enabled` once, by looking for the loaded `Multiplayer` assembly.
- Always pass the assembly explicitly. The parameterless `MP.RegisterAll()` finds the caller's assembly from the stack, which is wrong when the caller has been Harmony-patched. LoadingProgress's startup-impact tracking hit exactly this, and registration silently registered nothing.
- `RegisterAll(assembly)` picks up `[SyncMethod]`, `[SyncField]` and `[SyncWorker]` members on any type in that assembly, including private ones.

## 4. Syncing interface actions

### Structure

Route every (b) mutation through a synced entry point. Recommended shape (rw.eprime):

- One `internal static class <Mod>Commands` holds all `[SyncMethod]`s. Each takes the target objects and new values as parameters and performs the mutation.
- UI code (gizmo `action`, button handler, float-menu option, window) only calls a command. It never mutates directly.
- Tick code may call the same commands; they run directly there.

Instance `[SyncMethod]`s also work when the instance type is serializable (see below). A method on a `ThingComp`, `MapComponent` or `GameComponent` is fine as a sync target.

### `[SyncMethod]` rules

- **Parameters and target must be serializable by Multiplayer.** Supported out of the box (from `SyncDictRimWorld`, `ImplSerialization`, `CompSerialization`):
  - primitives, `string`, arrays and `List<T>` of supported types, `IntVec3`, `Rot4`;
  - `Def` (any def type), `Thing` (spawned, or held in a container reachable from a map, thing, comp or world object), `ThingComp`, `HediffComp`, `Hediff`, `Map`;
  - `MapComponent`, `GameComponent`, `WorldComponent`, `World`, `WorldObject`, `WorldObjectComp`, `Faction`;
  - `Bill`, `BillStack`, `Zone`, `Area`, `Room`, `Lord`, `Quest`, `Letter`;
  - `LocalTargetInfo`, `TargetInfo`, `GlobalTargetInfo`, `PlanetTile`;
  - Pawn trackers (`Pawn_WorkSettings`, `Pawn_DraftController`, ...), policies (`ApparelPolicy`, `DrugPolicy`, `FoodPolicy`, `ReadingPolicy`), `StorageSettings`;
  - implementations of `IStoreSettingsParent`, `IThingHolder`, `ISelectable`, `IVerbOwner`, `IPlantToGrowSettable`, `ISlotGroupParent`.

  Anything else throws `SerializationException: No writer for type ...` at call time.
- **Enums:** pass as `int` and cast inside. rw.eprime does this because `SyncWorker.Bind` only guarantees primitives.
- **At most six parameters.** More can overflow Mono's `ILGenerator` buffer in Multiplayer's generated invoker and crash registration with `ILGenerator.make_room`. Put larger argument sets in one payload class with a `[SyncWorker(shouldConstruct = true)]` that binds field by field (`QualityJobs/src/QualityJobs/SeedValues.cs` and `MultiplayerSupport.cs`).
- **All Map-bound arguments must be on the same map.** Otherwise `DoSync` throws "map mismatch".
- **Return `void`.** The issuer's call returns before the method runs, so a return value or any state read right after the call is stale. UI that needs to react must re-read state on later frames. Caches must invalidate on the actual mutation inside the command, not on the click.
- **Re-validate inside the method.** The command runs a tick or more later, possibly after another player's command. The target may be destroyed, despawned or already changed, and two players may click at once. Check preconditions and no-op if they fail. Compare before writing so repeated commands are harmless.
- **No local state inside the method.** It runs on every client. `Find.Selector`, `Find.CurrentMap`, the camera, open windows, `Prefs`, mod settings and the local player's identity all differ per client. Pass what the issuer saw as parameters. Alternatively, use `SyncContext` (`[SyncMethod(SyncContext.MapSelected)]`, `CurrentMap`, `MapMouseCell`, `WorldSelected`, `QueueOrder_Down`): Multiplayer sends the issuer's selection, map or mouse cell, sets it while the method runs, and restores it afterwards.
- **Useful attribute flags:**
  - `cancelIfAnyArgNull`;
  - `cancelIfNoSelectedMapObjects` (with `MapSelected`);
  - `debugOnly` (dev-mode gizmos: only syncs when the host allows dev mode);
  - `exposeParameters = new[] { i }` (serializes parameter `i` through its `IExposable.ExposeData`).

  Fluent equivalents via `MP.RegisterSyncMethod(...)`: `.SetHostOnly()`, `.SetPreInvoke`, `.SetPostInvoke`, `.TransformArgument`, `.TransformTarget`.

### Custom argument types

Options, in order of preference:

1. **Pass identifiers instead.** Use thing IDs, def names, store keys, `loadID`s, and resolve them inside the command (rw.eprime passes `string billId`, `int thingId`).
2. **`ISyncSimple`.** A class implementing `Multiplayer.API.ISyncSimple` whose declared fields are all serializable is synced field by field automatically. It's constructed without its constructor, so field initializers don't run.
3. **`[SyncWorker]`** — a `static void Name(SyncWorker sync, ref T value)` method:
   - It branches on `sync.isWriting` and uses `sync.Write(x)` / `sync.Read<T>()`, or `sync.Bind(ref field)` for both directions.
   - Use `shouldConstruct = true` so Multiplayer constructs the object (parameterless constructor) before reading.
   - Use `isImplicit = true` to also cover subclasses.
   - Keep the write and read order identical. A comment on the payload class pointing at its worker prevents drift.
4. `ISynchronizable` (`void Sync(SyncWorker)` plus a parameterless constructor), bound with `sync.Bind(ref ISynchronizable)`.
5. `exposeParameters` for an existing `IExposable`.

### Common interface surfaces

- **Gizmos (`Command_Action`, `Command_Toggle`, ...).** Multiplayer syncs only specific vanilla gizmo lambdas (the list is in `SyncDelegates.Init`). **A mod's gizmos are never synced automatically.**
  - Make `action` / `toggleAction` call a `[SyncMethod]`, e.g. `action = () => MyCommands.SetMode(parent, (int)Mode.X)`.
  - For `Command_Toggle`, `isActive` is read-only UI and stays local.
  - Never put logic in the lambda itself. Lambdas can be synced with `MP.RegisterSyncMethodLambda` / `RegisterSyncDelegateLambda`, but those use fragile compiler-generated ordinals; use them only for code you can't change (another mod's).
- **Float menu options.** Same as gizmos: the option's action calls a command. Pass `SyncContext.MapMouseCell` or the target explicitly.
- **Designators.** Multiplayer patches `DesignateSingleCell`, `DesignateMultiCell` and `DesignateThing` on **every** `Designator` subclass, mods' included, so the designation itself is synced.
  - The designator object is reconstructed on each client with its parameterless constructor and no other state.
  - A modded designator with state that matters during `Designate*` (constructor arguments, a selected def or mode) needs a `[SyncWorker(shouldConstruct = true)]` for its type that binds that state. See the `Designator_Place` and `Designator_Build` workers in `SyncDictRimWorld`.
  - `ProcessInput` / `CanDesignate*` stay local.
- **Windows, dialogs and ITabs.**
  - Opening a window is local.
  - Every mutating button, checkbox, slider or text commit inside it calls a command.
  - For sliders and text fields, sync on commit or on change. Don't sync every frame of a drag: compare to the stored value and only issue the command when it differs, or use `[SyncField]` with the Watch pattern (below).
  - A dialog that should appear after a synced action must open only for the issuer. Check `MP.IsExecutingSyncCommandIssuedBySelf` inside the command, or open the dialog locally first and sync only its confirmation.
  - Choice dialogs that change state (confirm, cancel, choose) must sync the choice.
- **Watch pattern** for code that edits fields directly (e.g. a `Widgets.HorizontalSlider` bound to a field):

  ```csharp
  [SyncField] private float weight; // or MP.RegisterSyncField(typeof(T), nameof(weight)).SetBufferChanges()

  if (MP.IsInMultiplayer) { MP.WatchBegin(); MP.Watch(this, nameof(weight)); }
  weight = Widgets.HorizontalSlider(rect, weight, 0f, 1f);
  if (MP.IsInMultiplayer) { MP.WatchEnd(); }
  ```

  `WatchEnd` detects the change, reverts it locally and sends it as a command. The owning object must be a serializable target. A plain command call is usually clearer; use Watch when retrofitting widget code that writes fields in many places.
- **Mod settings that affect simulation.** Options, best first:
  - move the value into saved per-game state (a `GameComponent` field changed through a command);
  - keep it in settings but disable editing while `MP.IsInMultiplayer`, relying on "Sync configs" at join;
  - document that all players must match.

  Purely visual settings need nothing.
- **Keybindings and hotkeys** that mutate: same as buttons.
- **Messages, letters and sounds** triggered inside a command run on every client. Messages and sounds that only the acting player should see: gate them with `MP.IsExecutingSyncCommandIssuedBySelf`, or emit them in UI code before the call. Letters (`Find.LetterStack`) are game state and must be created on every client, so don't gate them.
- **Host-only interface** (e.g. a migration prompt that changes the save): show it only when `!MP.IsInMultiplayer || MP.IsHosting`, and still apply its result through a command (`QualityJobs/src/QualityJobs/UI/Dialog_ExistingBillMigration.cs`).

### Player identity

- `MP.RealPlayerFaction` is the local player's faction (relevant with Multiplayer's multi-faction mode). Use it **only for presentation** ("which colony am I viewing"). Never let it decide a synced mutation; inside commands and ticks use `Faction.OfPlayer`, which Multiplayer sets to the acting faction.
- `RealPlayerFaction` is new in API 0.5. Other mods may ship an older `0MultiplayerAPI.dll` that wins the load, and a direct call would then throw `MissingMethodException`. Bind it via reflection once (`WorkRoles/src/WorkRoles/ColonyScope.cs`, `ResolveRealPlayerFactionGetter`).
- `MP.PlayerName` is per-client. Using it inside a command makes clients diverge unless the issuer passes it as a parameter.

## 5. Determinism in simulation code

Everything in category (a) must produce identical results on every client. Fix each hazard from the audit:

- **Randomness:**
  - Use `Verse.Rand` only. Multiplayer seeds it identically on every client for ticks and commands.
  - `UnityEngine.Random`, `System.Random` or `Guid` in simulation code desyncs.
  - For a reproducible local sequence, use `Rand.PushState(seed)` / `Rand.PopState()` with a seed derived from synced state (thing ID, tick).
- **`Rand` in interface code** (gizmo creation, tooltips, `DoWindowContents`, drawing) needs no wrapping when it runs outside ticks and commands. Each tick and command loads its own saved random state first and restores the previous one afterwards (`PreContext` / `PostContext` in `AsyncTimeComp` and `AsyncWorldTimeComp`), so such calls don't reach the simulation. The random result itself is still local and must not feed simulation state, except as a command's argument.
- **`Rand` in presentation code that runs inside a tick or command** on only some clients (e.g. an effect shown only on `Find.CurrentMap`, or behind a visual setting) does advance the simulation's random state. Wrap it in `Rand.PushState()` / `Rand.PopState()`. Multiplayer already wraps vanilla motes, flecks, effecters and sounds (`MultiplayerStatic.DoPatches`, "Non-deterministic patches").
- **Time:**
  - No wall-clock in decisions: `DateTime`, `Stopwatch`, `Time.realtimeSinceStartup`, `RealTime`, frame counts, framerate-based throttles.
  - Throttle simulation work by game ticks (`Find.TickManager.TicksGame`, `IsHashIntervalTick`).
  - Multiplayer gives each map its own clock and sets the map's time while that map ticks, so read time inside tick code, not cached from the UI.
- **Hash codes:** never derive decisions or ordering from `GetHashCode()`. Object hashes are per-process, and on 1.7 (CoreCLR) string hashes are randomized per process. Enumeration order of `Dictionary`/`HashSet` is deterministic only when every client performed the same inserts and removals in the same order.
- **Local state in simulation:** `Find.CurrentMap`, `Find.Selector`, the camera, open windows, `Prefs`, translated strings (`Translate()`, `LabelCap` differ by language), screen size, `MP.RealPlayerFaction`, `MP.PlayerName` and mod settings that can differ must not influence simulation results.
- **Static and lazy state:**
  - A cache may only *derive* from synced state, and must give the same answer whenever it's consulted.
  - State that simulation depends on must be saved in `ExposeData` (a `GameComponent`, `WorldComponent`, `MapComponent` or comp), because joiners start from the host's save.
  - Reset process-static caches on game load. The host's statics survive from before hosting; a joiner's do not.
- **Threads:** no simulation reads or writes from background threads or `Task`s, and no results from them applied at non-deterministic times.
- **Interface-driven simulation:** code that runs from `OnGUI`, `Update` or `WindowUpdate` and changes game state must move into ticks or commands.

## 6. Partial support and gating

For features not being synced in this pass:

- Disable the control while `MP.IsInMultiplayer` (`Command.Disable("<Mod>.NotInMultiplayer".Translate())`, or a greyed button with a tooltip). In a project with `<UseLanguageData>true</UseLanguageData>`, the argument is `LanguageData.NotInMultiplayer` (the key without its stripped prefix; `LanguageDataGenerator/GUIDE.md` in `rimworld-utils`). Add the key to every language.
- Never leave an unsynced mutation reachable in multiplayer. Disabling is better than desyncing.
- Dev-mode tools: `[SyncMethod(debugOnly = true)]`, or hide them while `MP.IsInMultiplayer`.

## 7. Tests, build, docs

- **Unit tests.**
  - DevTools tests run single-player, where sync calls run directly, so existing tests keep covering behavior.
  - Add tests for anything moved into commands: command semantics, no-op on unchanged values, re-validation when the target is gone, payload `SyncWorker` round-trips if they're testable without Multiplayer.
  - Follow `docs/tests.md`.
- **Format and build** every supported version: `OBJ_DIR=obj/agent scripts/build_all.sh --format` (0 warnings, 0 errors).
- **Startup check** (agent-runnable):
  - Launch a Multiplayer-supported version with the Multiplayer mod active (the `run` skill).
  - Confirm `Player.log` has no `Multiplayer ::` errors, `SerializationException`, `ILGenerator`, or "Error registering" lines mentioning the mod.
  - Registration problems surface here, at startup.
- **Session test.** This needs the user, since it requires hosting. Ask them to:
  1. Host a game with dev mode on, with **"Arbiter"** enabled in the host window. The Arbiter is a headless second instance on the same machine (`-batchmode -nographics -arbiter -connect=127.0.0.1:<port>`) that simulates along and detects desyncs, so no second player is needed.
  2. Optionally enable "Log desync traces" (host / server settings) for stack traces of the first divergent `Rand` call.
  3. Exercise every synced feature, including clicking things while paused, at high speed, and on a second map.
  4. On a desync, share `MpDesyncs/Desync-*.zip` from the RimWorld save data folder. It contains the readable desync info and the traces.

  A second real client can also join locally: another RimWorld instance with a different `-savedatafolder=` connecting to `127.0.0.1`.
- **CHANGELOG.md:** `scripts/changelog_add.sh Added 'Multiplayer compatibility.'`, then `scripts/steam_changelog_check.sh`. For partial support, the entry also lists what is disabled in multiplayer.
- **Workshop description / About.xml description:** state the level of support. Multiplayer shows a compatibility rating per mod from its own community database (fetched from `bot.rimworldmultiplayer.com`), which the mod author doesn't control. Tell the user they can submit the mod there once it's tested.

## Checklist before reporting done

- Every (b) entry from the audit goes through a command, a sync field, a designator, or is disabled in multiplayer.
- Every (a) hazard is fixed or confirmed harmless, with the reason given.
- No `[SyncMethod]` has more than six parameters. Every custom argument type has a worker or `ISyncSimple`.
- `0MultiplayerAPI.dll` is in every version's build output and isn't merged.
- All supported versions build clean, tests pass, and the startup check passes (or the user was told why it couldn't run).
- The user has the session test steps.
