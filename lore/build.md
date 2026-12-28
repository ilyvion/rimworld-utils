## `CS1061` or `CS0246` for a vanilla type or extension method: add the `using` for its sub-namespace

**Symptom:** `CS1061: '<Type>' does not contain a definition for '<Member>' and no accessible extension method` (extension methods) or `CS0246: The type or namespace name '<Name>' could not be found` (types), for something that exists.

**Do:** add the `using`. The global usings (`RimWorld`, `Verse`, `UnityEngine`, `HarmonyLib`) don't include child namespaces:

| Symbol | Namespace | Elsewhere |
| --- | --- | --- |
| `Pawn.IsWorldPawn()` (from `WorldPawnsUtility`), `Find.WorldPawns`, `Caravan`, `Settlement`, `WorldObject`, `Tile` | `RimWorld.Planet` | |
| `QuestNode`, `QuestNode_*`, `QuestGen`, `Slate` | `RimWorld.QuestGen` | `QuestPart` and `QuestPart_*` are in `RimWorld`. |
| `JobDriver`, `Toil`, `Toils_*`, `ThinkNode`, `MentalState_*`, `Pawn_PathFollower` | `Verse.AI` | `JobDef` is in `Verse`. Many concrete classes (`JobDriver_Ingest`, `WorkGiver`, `WorkGiver_*`) are in `RimWorld`. |
| `SoundStarter` (the `PlayOneShot*` and `TrySpawnSustainer` extensions), `Sustainer`, `SoundInfo` | `Verse.Sound` | `SoundDef` is in `Verse`, `SoundDefOf` in `RimWorld`. |
| `SketchResolver` | `RimWorld.SketchGen` | `Sketch`, `SketchEntity` and `SketchResolverDef` are in `RimWorld`. |
| `SymbolResolver`, `BaseGenUtility` | `RimWorld.BaseGen` | |

For anything else, look the symbol up with the decompiler MCP (`search_types`, `search_symbols`) and read its namespace.

## Don't call Unity graphics APIs in `MapComponent.FinalizeInit`: it runs on a background thread
<!-- hint cs: :\s*MapComponent\b -->

**Symptom:** on 1.6 and earlier, a native crash (`Got a UNKNOWN while executing native code`) during map generation, with `Texture2D:Internal_CreateImpl` and, further up, `LongEventHandler:RunEventFromAnotherThread` in the stack trace. Nothing in the log mentions threads.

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

**Why:** during map generation, `Map.FinalizeInit()` runs inside `LongEventHandler.RunEventFromAnotherThread`.

**Unverified:** what these calls do on 1.7, which has no Unity player. The game still loads assets only on the main thread.

## Don't call Unity graphics APIs in a `Mod` constructor: it runs on a background thread
<!-- hint cs: \(ModContentPack \w+\)\s*:\s*base -->

**Symptom:** on 1.6 and earlier, a native crash at startup, with `UnityEngine.ResourcesAPIInternal:FindShaderByName` or similar, below `LongEventHandler:RunEventFromAnotherThread → PlayDataLoader:DoPlayLoad → LoadedModManager:CreateModClasses → Mod.ctor`.

**Do:** call `Shader.Find`, `new Material`, `new Texture2D` and `GameObject.AddComponent` later, once, on the main thread: in the first rendered frame (`Camera.onPostRender`), `MapComponentUpdate()` or `MapComponentDraw()`.

**Why:** `LoadedModManager.CreateModClasses()` runs inside `LongEventHandler.RunEventFromAnotherThread`.

**Unverified:** what these calls do on 1.7.

## Look up the names of RimWorld types instead of guessing them

**Do:** search with the decompiler MCP (`search_types`). Names and namespaces are often not what you would expect: `WeatherOverlay_Rain` is in `RimWorld`, not `Verse`.

## From 1.6, `GainComfortFromCellIfPossible`, `JoyTickCheckEnd` and other tick helpers take a `delta`
<!-- hint cs,search: \b(GainComfortFromCellIfPossible|JoyTickCheckEnd)\b -->

**Symptom:** CS7036 about a missing `delta`, or CS1503 (`cannot convert from JoyTickFullJoyAction to int`), since the second argument of `JoyTickCheckEnd` is now the third.

**Do:** pass the number of ticks that the call covers: 1 in `Toil.AddPreTickAction`, which runs every tick, and the interval in `tickIntervalAction` or batching of your own.

- `PawnUtility.GainComfortFromCellIfPossible(this Pawn p, int delta, bool chairsOnly = false)`
- `JoyUtility.JoyTickCheckEnd(Pawn pawn, int delta, JoyTickFullJoyAction = EndJob, float = 1f, Building = null)`

**Why:** 1.6 handles several ticks of a job at once. Most `*Tick*` helpers changed in the same way.

## Escape `&` as `&amp;` in `About.xml`, or the whole mod doesn't load
<!-- hint about: &(?!\w+;|#) -->

**Symptom:** none of the mod's defs or assemblies load. The only clues are `System.Xml.XmlException: An error occurred while parsing EntityName` and `Exception loading file at ...\About\About.xml. Loading defaults instead.`

**Do:** in `<description>` and the other fields, write `&amp;`, `&lt;` and `&gt;`, or wrap the text in CDATA.

## Reach non-public members of a referenced assembly with `Publicize`, not reflection
<!-- hint cs: \bAccessTools\.(Field|Method|Property\w*|FieldRefAccess(<[^(\n]*>)?)\(\s*typeof\(|\bTraverse\.Create|\.Get(Field|Method|Property)\([^;]*BindingFlags\.NonPublic -->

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

**Symptom:** on .NET, using another assembly's `internal` members through `InternalsVisibleTo` throws `ArgumentException: Undefined resource string ID:0x80070057`. Seen in unit tests that run outside the game.

**Do:** add `<PackageReference Remove="Krafs.Publicizer" />` to the project.

**Why:** without `Publicize` items, the package still generates `[assembly: IgnoresAccessChecksTo("")]`, and .NET rejects the empty name.
