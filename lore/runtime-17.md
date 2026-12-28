## On 1.7, Unity, engine and core library types are in other assemblies
<!-- hint cs: "(mscorlib|UnityEngine[\w.]*|UnityPlayer)[",] -->
<!-- hint csproj: UnityEngine\.\w+Module|\bmscorlib\b -->

RimWorld 1.7 runs on CoreCLR (.NET 10) and the Waylith engine; 1.6 and earlier run on Mono and Unity. Code that uses types directly compiles unchanged, but code that looks an assembly up by name, or compares its name, needs the name for the version it runs on:

| Contents | 1.6 and earlier | 1.7 |
| --- | --- | --- |
| `UnityEngine` types (`Rect`, `GUI`, `Texture2D`, ...) | `UnityEngine.CoreModule` and the other `UnityEngine.*Module` assemblies | `UnityStubs` |
| Engine | Native code (`UnityPlayer`) | `Waylith` and other `Waylith*` assemblies |
| `System.Object`, `System.String`, ... | `mscorlib` | `System.Private.CoreLib` |
| Game code | `Assembly-CSharp` | `Assembly-CSharp` |

Use `typeof(Rect).Assembly` instead of a name where possible.

*Why it's tricky:* a lookup by the old name finds nothing, so a filter such as 'skip stack frames from Unity' stops working without an error.

## On 1.7, `Assembly.GetTypes()` throws for invalid types that Mono loads
<!-- hint cs: \.GetTypes\(\) -->

CoreCLR rejects invalid types when `GetTypes()` is called, and Mono loads some of them. Code that scans other mods' assemblies has to catch `ReflectionTypeLoadException` and use the entries of its `Types` that aren't null. A test that counts the types of a broken assembly has a different expectation on 1.7.

The game makes the same call on each of a mod's assemblies. If it throws, the game logs `ReflectionTypeLoadException getting types in assembly X` with the loader exceptions, and doesn't use any type of that assembly.

## On 1.7, `string.GetHashCode()` is different each time the game starts
<!-- hint cs: \.GetHashCode\(\) -->

CoreCLR randomizes string hashes per process, and so every hash computed from one, such as `HashCode.Combine(name)`. Don't save a string's hash, seed `Rand` with it, compare it with another player's in multiplayer, or expect a fixed value in a test. Use `GenText.StableStringHash(text)`, which exists on every version. Hashes used only within one session, as in a `Dictionary` key, are fine.

*Why it's tricky:* the value is stable for as long as the game runs, so the difference only shows after a restart or on another machine.

## On 1.7, two mods can't load different builds of a DLL with the same name
<!-- hint csproj: <PackageReference Include= -->

The game loads each file in a mod's `Assemblies` folders with `Assembly.LoadFrom`. On .NET, that throws for a DLL whose assembly name is already loaded from a different build, whether its version is the same, lower or higher:

```
FileLoadException: Could not load file or assembly 'Shared, Version=2.0.0.0, ...'. Assembly with same name is already loaded
```

The game logs it as `Exception loading X.dll` and skips the rest of that mod's DLLs, in the order in which it loads them. A byte-for-byte copy is fine: the copy that is already loaded is used.

Check which DLLs a new NuGet package adds to the mod's `Assemblies` folder. If another mod can ship the same library, depend on a mod that provides it, or give the DLL an assembly name of its own.

*Why it's tricky:* it only fails with the other mod active, and the mod that loads second is the one that breaks.

Tested on .NET 10 outside the game, with the game's loading code read in the decompiler.

## On 1.7, Harmony can't patch methods of an assembly made with `DefineDynamicAssembly`
<!-- hint cs: \bDefineDynamicAssembly\b -->

The game's runtime only replaces the bodies of methods defined in the metadata of a loaded assembly. Patching any other fails with:

```
NotSupportedException: The method's body cannot be replaced. Only IL methods defined in metadata can be, not runtime stubs.
```

Build the assembly with `PersistedAssemblyBuilder`, save it to a stream, load the bytes with `Assembly.Load`, and patch the methods of the loaded assembly.

*Why it's tricky:* the same patch works on 1.6, and on .NET 10 outside the game.

## Other 1.7 runtime differences are in the files for their area

- A patch that some callers ignore because they inlined the method: `harmony.md`, "Before 1.7, a patch has no effect on callers compiled before it was applied, if they inlined the method".
- `UnpatchAll`: `harmony.md`, "Before 1.7, `UnpatchAll(id)` also removes other Harmony ids' patches that use the same patch methods".
- A mod compiled against another version of a DLL: `harmony.md`, "Harmony version mismatch between your build and the runtime kills every def in the mod".
- Lambdas that use a missing type: `harmony.md`, "One lambda that uses a missing type breaks the other lambdas of its class on Mono".
- Injected fields: `injected-fields.md`.
- Asset packs and asset bundles: `assets.md`.
