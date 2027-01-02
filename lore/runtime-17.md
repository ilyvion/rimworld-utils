## On 1.7, Unity, engine and core library types are in other assemblies
<!-- hint cs: "(mscorlib|UnityEngine[\w.]*|UnityPlayer)[",] -->
<!-- hint csproj: UnityEngine\.\w+Module|\bmscorlib\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** something that compares an assembly's name, or searches the loaded assemblies for it, stops working without an error, such as a filter that skips stack frames from Unity.

**Do:** use `typeof(Rect).Assembly` instead of a name where possible. Otherwise use the name for the version it runs on:

| Contents | 1.6 and earlier | 1.7 |
| --- | --- | --- |
| `UnityEngine` types (`Rect`, `GUI`, `Texture2D`, ...) | `UnityEngine.CoreModule` and the other `UnityEngine.*Module` assemblies | `UnityStubs` |
| Engine | Native code (`UnityPlayer`) | `Waylith` and other `Waylith*` assemblies |
| `System.Object`, `System.String`, ... | `mscorlib` | `System.Private.CoreLib` |
| Game code | `Assembly-CSharp` | `Assembly-CSharp` |

**Why:** RimWorld 1.7 runs on CoreCLR (.NET 10) and the Waylith engine; 1.6 and earlier run on Mono and Unity. Code that uses the types directly compiles unchanged. Loading by an old name still works on 1.7: the game's runtime redirects `UnityEngine*` and `Unity.*` to `UnityStubs`, for `Assembly.Load("UnityEngine.CoreModule")` and `Type.GetType("UnityEngine.Rect, UnityEngine.CoreModule")` too, but the assembly's `GetName().Name` is `UnityStubs`.

## On 1.7, `Assembly.GetTypes()` throws for invalid types that Mono loads
<!-- hint cs: \.GetTypes\(\) -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** `ReflectionTypeLoadException` from code that scans other mods' assemblies. If the game's own call fails, it logs `ReflectionTypeLoadException getting types in assembly X` with the loader exceptions, and uses no type of that assembly.

**Do:** catch `ReflectionTypeLoadException`, and use the entries of its `Types` that aren't null. In a test that counts the types of a broken assembly, expect a different number on 1.7.

**Why:** both throw for a type whose base class or interface is missing. CoreCLR also does for a type with a field, static or not, whose type is a missing struct, and Mono loads that one.

## `HashCode.Combine` and value tuple hashes differ each time the game starts; `string.GetHashCode()` doesn't
<!-- hint cs: \.GetHashCode\(\)|\bHashCode\.Combine\( -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** a value that is stable while the game runs differs after a restart or on another machine.

**Do:** use `GenText.StableStringHash(text)`, which exists on every version, for a hash that is saved, seeds `Rand`, is compared with another player's in multiplayer, or is expected in a test. Combine hashes with `Gen.HashCombineInt`. Hashes used only within one session, as in a `Dictionary` key, are fine.

**Why:** `HashCode` has a random seed per process, on Mono and on .NET. String hashes depend on where the code runs:

| Hash | 1.6 | 1.7 | Standard .NET, as in CI's unit tests |
| --- | --- | --- | --- |
| `string.GetHashCode()` | Stable | Stable, with the same value as on 1.6 | Random per process |
| `StringComparer.OrdinalIgnoreCase.GetHashCode(text)` | Stable | Random per process | Random per process |

The game's runtime does this through `WaylithClr.MonoStringHashCode` in `RimWorld.runtimeconfig.json`.

## When two mods ship a DLL with the same assembly name, both use the one that loaded first
<!-- hint csproj: <PackageReference Include= -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** only with another mod active, a `MissingMethodException`, `TypeLoadException` or different behavior from a library that the mod ships. Nothing in the log says that its copy wasn't loaded.

**Do:** check which DLLs a new NuGet package adds to the mod's `Assemblies` folder. If another mod can ship the same library, depend on a mod that provides it, or give the DLL an assembly name of its own.

**Why:** the game loads each file in a mod's `Assemblies` folders with `Assembly.LoadFrom`. If an assembly with that name is already loaded, that returns it, whether the file's version is the same, lower or higher. A mod built against a higher version gets the loaded one too. On .NET outside the game, `LoadFrom` throws a `FileLoadException` for a different build instead; the runtime of 1.7 is set to behave like Mono (`WaylithClr.LaxAssemblyBinding`).

## On 1.7, Harmony can't patch methods of an assembly made with `DefineDynamicAssembly`
<!-- hint cs: \bDefineDynamicAssembly\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** a patch that works on 1.6, and on .NET 10 outside the game, fails in the game on 1.7:

```
NotSupportedException: The method's body cannot be replaced. Only IL methods defined in metadata can be, not runtime stubs.
```

**Do:** build the assembly with `PersistedAssemblyBuilder`, save it to a stream, load the bytes with `Assembly.Load`, and patch the methods of the loaded assembly.

**Why:** on 1.7, the Harmony mod applies patches by replacing method bodies through the runtime's `WaylithClr.MethodBodyUpdater`, which only accepts methods defined in the metadata of a loaded assembly. `PersistedAssemblyBuilder` needs .NET 9 or later, so keep `DefineDynamicAssembly` for 1.6 and earlier.

## On 1.7, `Application.quitting` doesn't come when the player closes the window: use `ShuttingDown`
<!-- hint cs,search: \bApplication\.(quitting|wantsToQuit)\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** on 1.7, what a mod saves or cleans up when the game closes is missing if the player closed the window, but not if they quit from the menu.

**Do:** with ilyvion's Laboratory 0.39.0 or later, use `GameLifecycle.Quitting` or override `IlyvionMod.OnQuitting`, which work on every version. Without it, listen to another event on 1.7:

```csharp
static void ListenForQuitting()
{
#if v1_7_OR_GREATER
    if (Waylith.UnityCompat.UnityRuntime.Current is not { } runtime)
    {
        Log.Error("[MyMod] Can't find out when the game closes: there is no UnityRuntime.");
        return;
    }
    runtime.App.ShuttingDown += OnQuitting;
#else
    Application.quitting += OnQuitting;
#endif
}

static void OnQuitting()
{
    try
    {
        // ...
    }
    catch (Exception e)
    {
        Log.Error($"[MyMod] Failed while the game was closing: {e}");
    }
}
```

`ShuttingDown` also comes after `Application.Quit`, so don't listen to both on 1.7. Catch exceptions in the handler: nothing logs one from `ShuttingDown`, and it keeps the handlers after it from running. One from a handler of `Application.quitting` keeps `Application.Quit` from closing the game on 1.7.

**Why:** on 1.7, only `Application.Quit` raises `Application.quitting` and asks `Application.wantsToQuit`. `Root.Shutdown` calls it when the player quits from the menu. Closing the window goes through `EngineApplication.OnPlatformExiting` in `Waylith.dll`, which only leads to `ShuttingDown`. On 1.6, Unity raises `Application.quitting` in both cases.

**Unverified:** what a handler of `Application.quitting` that throws does on 1.7 is from the code only. Throwing in one and quitting from the menu would settle it.

## On 1.7, a static `[FreePatch]` method runs before every mod's constructor, without the Prepatcher mod
<!-- hint cs,search: \bFreePatch(All)?(Attribute)?\b|\bModLoadingHooks\b -->
<!-- checked: 1.6, 1.7 -->

**Do:** use it only for code that has to run before other mods' constructors, or to rewrite a method before they run. Otherwise use the mod's own constructor, which already runs before the XML is loaded. The method has to:

- be static and not generic, in a static class of an assembly in a mod's `Assemblies` folder; it can be private
- take one `Mono.Cecil.ModuleDefinition`, from `0Harmony`, and return `void` or `bool`
- have the attribute `Prepatcher.FreePatch`, which gets the module of `Assembly-CSharp`, or `Prepatcher.FreePatchAll`, which is called once for that module and once for each mod assembly

It runs on the loading thread, not the main thread. At that time all mods' assemblies are loaded, but no Defs, languages or `UIRoot` exist.

It can change method bodies and add instance fields. If it adds a type or method, or changes attributes, a signature, a base type or interfaces, the game logs an error and skips all of its changes. Return `false` if it changed nothing, or the game logs that it 'changed nothing'.

**Why:** `LoadedModManager.LoadAllActiveMods` calls `ModLoadingHooks.RunAfterAssembliesLoaded` between `LoadModContent` and `CreateModClasses`. The game sets that hook to `PrepatcherCompat.ProcessModAssemblies` in `RimWorldWaylith.PrepatcherCompat.dll`, which ships with the game and has the attributes. `FreePatchRunner` finds the methods, and applies nothing if `0Harmony` isn't loaded. 1.6 has no such hook, so the same code needs the Prepatcher mod there.

**Unverified:** all of this is from the code only, and which references a mod project needs to compile such a method wasn't tried. Building a mod with one and starting the game would settle both.

## Other 1.7 runtime differences are in the files for their area
<!-- checked: 1.6, 1.7 -->

**Do:** read the entry for the area:

- A patch that some callers ignore because they inlined the method: `harmony.md`, "Before 1.7, a patch has no effect on callers compiled before it was applied, if they inlined the method".
- `UnpatchAll`: `harmony.md`, "Before 1.7, `UnpatchAll(id)` also removes other Harmony ids' patches that use the same patch methods".
- Patches on generic methods: `harmony.md`, "Before 1.7, don't patch a generic method or a method of a generic class if `T` is a reference type".
- Lambdas that use a missing type: `harmony.md`, "Before 1.7, one lambda that uses a missing type breaks the other lambdas of its class".
- A second camera, and `Graphics.DrawMesh` with a camera: `misc.md`, "To show the map through a second camera, widen `CurrentViewRect`, only while the map is drawn".
- Which window gets the keys: `ui.md`, "Before 1.7, set `focusWhenOpened = false` on a window that opens while the player types in another one".
- Small calls that are slow on Mono: `performance.md`, "Before 1.7, `GetType().Assembly` and returning structs over 16 bytes are slow in code that runs very often".
- Injected fields: `injected-fields.md`.
- Asset packs and asset bundles: `assets.md`.
