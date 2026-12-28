## `CS1061` or `CS0246` for a vanilla type or extension method: add the `using` for its sub-namespace
<!-- checked: 1.6, 1.7 -->

**Symptom:** `CS1061: '<Type>' does not contain a definition for '<Member>' and no accessible extension method` (extension methods) or `CS0246: The type or namespace name '<Name>' could not be found` (types), for something that exists.

**Do:** add the `using`. The global usings (`RimWorld`, `Verse`, `UnityEngine`, `HarmonyLib`) don't include child namespaces:

| Symbol | Namespace | Elsewhere |
| --- | --- | --- |
| `Pawn.IsWorldPawn()` (from `WorldPawnsUtility`), `Find.WorldPawns`, `Caravan`, `Settlement`, `WorldObject`, `Tile` | `RimWorld.Planet` | |
| `QuestNode`, `QuestNode_*`, `QuestGen`, `Slate` | `RimWorld.QuestGen` | `QuestPart` and most `QuestPart_*` are in `RimWorld`; `QuestPart_AddShipJob*`, `QuestPart_SetupTransportShip` and some others aren't. |
| `JobDriver`, `Toil`, `ThinkNode`, `MentalState_*`, `Pawn_PathFollower`, `Toils_Goto`, `Toils_Haul`, `Toils_General` and others | `Verse.AI` | `JobDef` is in `Verse`. Many concrete classes are in `RimWorld`: `WorkGiver`, `WorkGiver_*`, `JobDriver_Ingest`, `ThinkNode_Conditional*`, `Toils_Bed`, `Toils_Construct`, `Toils_Ingest`, `Toils_Interpersonal`, `Toils_LayDown`, `Toils_Misc`, `Toils_Refuel` and `Toils_Tend`. |
| `SoundStarter` (the `PlayOneShot*` and `TrySpawnSustainer` extensions), `Sustainer`, `SoundInfo` | `Verse.Sound` | `SoundDef` is in `Verse`, `SoundDefOf` in `RimWorld`. |
| `SketchResolver` | `RimWorld.SketchGen` | `Sketch`, `SketchEntity` and `SketchResolverDef` are in `RimWorld`. |
| `SymbolResolver`, `BaseGenUtility` | `RimWorld.BaseGen` | |

For anything else, look the symbol up with the decompiler MCP (`search_types`, `search_symbols`) and read its namespace.

## Don't call Unity graphics APIs in `MapComponent.FinalizeInit`: it runs on a background thread
<!-- hint cs: :\s*MapComponent\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** on 1.6 and earlier, a native crash (`Got a UNKNOWN while executing native code`) while a new game or a save loads, with `Texture2D:Internal_CreateImpl` and, further up, `LongEventHandler:RunEventFromAnotherThread` in the stack trace. Nothing in the log mentions threads.

**Do:** set up only data in `FinalizeInit`. Create textures and materials, and call `Shader.Find` and `GameObject.AddComponent`, in `MapComponentUpdate()` or `MapComponentDraw()`, which run on the main thread:

```csharp
public override void FinalizeInit()
{
    field = new MyDataStructure();
}

public override void MapComponentUpdate()
{
    if (!graphicsInitialized)
    {
        graphicsInitialized = true;
        InitGraphics(); // Texture2D, Material, Shader.Find
    }
}
```

Or pass the graphics part to `LongEventHandler.ExecuteWhenFinished(InitGraphics)` in `FinalizeInit`, which runs it on the main thread once the loading is done.

**Why:** `Root_Play.Start` queues starting a new game and loading a save with `doAsynchronously: true`, so `Map.FinalizeInit()` runs inside `LongEventHandler.RunEventFromAnotherThread`.

**Unverified:** what these calls do on 1.7, which has no Unity player: a game with such a component would settle it. The game still logs an error when assets are loaded off the main thread, as in `ContentFinder<T>.Get`.

## Don't call Unity graphics APIs in a `Mod` constructor: it runs on a background thread
<!-- hint cs: \(ModContentPack \w+\)\s*:\s*base -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** on 1.6 and earlier, a native crash at startup, with `UnityEngine.ResourcesAPIInternal:FindShaderByName` or similar, below `LongEventHandler:RunEventFromAnotherThread → PlayDataLoader:DoPlayLoad → LoadedModManager:CreateModClasses → Mod.ctor`.

**Do:** call `Shader.Find`, `new Material`, `new Texture2D` and `GameObject.AddComponent` on the main thread: in the static constructor of a class with `[StaticConstructorOnStartup]`, or in an action that the `Mod` constructor passes to `LongEventHandler.ExecuteWhenFinished`.

**Why:** `Root.Start` queues loading the mods with `doAsynchronously: true`, so `LoadedModManager.CreateModClasses()` runs inside `LongEventHandler.RunEventFromAnotherThread`.

**Unverified:** what these calls do on 1.7: a game with such a mod would settle it.

## Look up the names of RimWorld types instead of guessing them
<!-- checked: 1.6, 1.7 -->

**Do:** search with the decompiler MCP (`search_types`). Names and namespaces are often not what you would expect: `WeatherOverlay_Rain` is in `RimWorld`, not `Verse`.

## From 1.6, `GainComfortFromCellIfPossible`, `JoyTickCheckEnd` and other tick helpers take a `delta`
<!-- hint cs,search: \b(GainComfortFromCellIfPossible|JoyTickCheckEnd)\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** CS7036 about a missing `delta`, or CS1503 (`cannot convert from JoyTickFullJoyAction to int`), since the second argument of `JoyTickCheckEnd` is now the third.

**Do:** pass the number of ticks that the call covers: 1 in `Toil.AddPreTickAction`, which runs every tick, and the interval in `tickIntervalAction` or batching of your own.

- `PawnUtility.GainComfortFromCellIfPossible(this Pawn p, int delta, bool chairsOnly = false)`
- `JoyUtility.JoyTickCheckEnd(Pawn pawn, int delta, JoyTickFullJoyAction = EndJob, float = 1f, Building = null)`

**Why:** 1.6 handles several ticks of a job at once. Some other helpers were also renamed: `GasUtility.PawnGasEffectsTick(pawn)` is `PawnGasEffectsTickInterval(pawn, delta)`, and `PollutionUtility.PawnPollutionTick(pawn)` is `PawnPollutionTickInterval(pawn, delta)`.

## Escape `&` as `&amp;` in `About.xml`, or the whole mod doesn't load
<!-- hint about: &(?!\w+;|#) -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** none of the mod's defs or assemblies load. The only clues are `System.Xml.XmlException: An error occurred while parsing EntityName` and `Exception loading file at ...\About\About.xml. Loading defaults instead.`

**Do:** in `<description>` and the other fields, write `&amp;`, `&lt;` and `&gt;`, or wrap the text in CDATA.

**Why:** the mod gets default metadata, with a package ID made up from its folder's name. The ID in the list of active mods then matches no installed mod, and the game deactivates it.

## Reach non-public members of a referenced assembly with `Publicize`, not reflection
<!-- hint cs: \bAccessTools\.(Field|Method|Property\w*|FieldRefAccess(<[^(\n]*>)?)\(\s*typeof\(|\bTraverse\.Create|\.Get(Field|Method|Property)\([^;]*BindingFlags\.NonPublic -->
<!-- checked: 1.6, 1.7 -->

**Do:** add an item to the project's `.csproj` for each private or internal member of RimWorld or another referenced mod:

```xml
<ItemGroup>
    <Publicize Include="AssemblyName:Namespace.Type.Member" />
    <!-- nested types use +: Namespace.Outer+Inner -->
    <Publicize Include="AssemblyName:Namespace.Outer+Inner.Field" />
</ItemGroup>
```

The member is then public at compile time, with full static typing, `typeof` and `nameof`. Examples: `../RealisticOrbitalTrade/Source/RealisticOrbitalTrade/RealisticOrbitalTrade.csproj` and `../RealisticOrbitalTrade/Source/RealisticOrbitalTrade.DynamicTradeInterface/RealisticOrbitalTrade.DynamicTradeInterface.csproj`.

Use reflection only for members that don't exist at compile time.

**Why:** `Common.props` references `Krafs.Publicizer` in every project, which also turns off the runtime's access check for these members.

## Remove `Krafs.Publicizer` from a unit test project that has no `Publicize` items
<!-- checked: 1.6, 1.7 -->

**Symptom:** on .NET, using another assembly's `internal` members through `InternalsVisibleTo` throws `ArgumentException: Undefined resource string ID:0x80070057`. Seen in unit tests that run outside the game.

**Do:** add `<PackageReference Remove="Krafs.Publicizer" />` to the project.

**Why:** without `Publicize` items, the package still generates `[assembly: IgnoresAccessChecksTo("")]`, and .NET rejects the empty name.
