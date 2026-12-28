## On 1.7, Unity, engine and core library types are in other assemblies
<!-- hint cs: "(mscorlib|UnityEngine[\w.]*|UnityPlayer)[",] -->
<!-- hint csproj: UnityEngine\.\w+Module|\bmscorlib\b -->

**Symptom:** something that looks an assembly up by name, or compares its name, stops working without an error, such as a filter that skips stack frames from Unity.

**Do:** use `typeof(Rect).Assembly` instead of a name where possible. Otherwise use the name for the version it runs on:

| Contents | 1.6 and earlier | 1.7 |
| --- | --- | --- |
| `UnityEngine` types (`Rect`, `GUI`, `Texture2D`, ...) | `UnityEngine.CoreModule` and the other `UnityEngine.*Module` assemblies | `UnityStubs` |
| Engine | Native code (`UnityPlayer`) | `Waylith` and other `Waylith*` assemblies |
| `System.Object`, `System.String`, ... | `mscorlib` | `System.Private.CoreLib` |
| Game code | `Assembly-CSharp` | `Assembly-CSharp` |

**Why:** RimWorld 1.7 runs on CoreCLR (.NET 10) and the Waylith engine; 1.6 and earlier run on Mono and Unity. Code that uses the types directly compiles unchanged.

## On 1.7, `Assembly.GetTypes()` throws for invalid types that Mono loads
<!-- hint cs: \.GetTypes\(\) -->

**Symptom:** `ReflectionTypeLoadException` from code that scans other mods' assemblies. If the game's own call fails, it logs `ReflectionTypeLoadException getting types in assembly X` with the loader exceptions, and uses no type of that assembly.

**Do:** catch `ReflectionTypeLoadException`, and use the entries of its `Types` that aren't null. In a test that counts the types of a broken assembly, expect a different number on 1.7.

**Why:** CoreCLR rejects invalid types when `GetTypes()` is called, and Mono loads some of them.

## On 1.7, `string.GetHashCode()` is different each time the game starts
<!-- hint cs: \.GetHashCode\(\) -->

**Symptom:** a value that is stable while the game runs differs after a restart or on another machine.

**Do:** use `GenText.StableStringHash(text)`, which exists on every version, for a hash that is saved, seeds `Rand`, is compared with another player's in multiplayer, or is expected in a test. Hashes used only within one session, as in a `Dictionary` key, are fine.

**Why:** CoreCLR randomizes string hashes per process, and so every hash computed from one, such as `HashCode.Combine(name)`.

## On 1.7, two mods can't load different builds of a DLL with the same name
<!-- hint csproj: <PackageReference Include= -->

**Symptom:** only with another mod active, `Exception loading X.dll`, and the rest of the mod's DLLs aren't loaded:

```
FileLoadException: Could not load file or assembly 'Shared, Version=2.0.0.0, ...'. Assembly with same name is already loaded
```

**Do:** check which DLLs a new NuGet package adds to the mod's `Assemblies` folder. If another mod can ship the same library, depend on a mod that provides it, or give the DLL an assembly name of its own.

**Why:** the game loads each file in a mod's `Assemblies` folders with `Assembly.LoadFrom`. On .NET, that throws for a DLL whose assembly name is already loaded from a different build, whether its version is the same, lower or higher. The mod that loads second is the one that breaks. For a byte-for-byte copy, the one that is already loaded is used.

Tested on .NET 10 outside the game, with the game's loading code read in the decompiler.

## On 1.7, Harmony can't patch methods of an assembly made with `DefineDynamicAssembly`
<!-- hint cs: \bDefineDynamicAssembly\b -->

**Symptom:** a patch that works on 1.6, and on .NET 10 outside the game, fails in the game on 1.7:

```
NotSupportedException: The method's body cannot be replaced. Only IL methods defined in metadata can be, not runtime stubs.
```

**Do:** build the assembly with `PersistedAssemblyBuilder`, save it to a stream, load the bytes with `Assembly.Load`, and patch the methods of the loaded assembly.

**Why:** the game's runtime only replaces the bodies of methods defined in the metadata of a loaded assembly.

## Other 1.7 runtime differences are in the files for their area

**Do:** read the entry for the area:

- A patch that some callers ignore because they inlined the method: `harmony.md`, "Before 1.7, a patch has no effect on callers compiled before it was applied, if they inlined the method".
- `UnpatchAll`: `harmony.md`, "Before 1.7, `UnpatchAll(id)` also removes other Harmony ids' patches that use the same patch methods".
- A mod compiled against another version of a DLL: `harmony.md`, "Harmony version mismatch between your build and the runtime kills every def in the mod".
- Lambdas that use a missing type: `harmony.md`, "Before 1.7, one lambda that uses a missing type breaks the other lambdas of its class".
- Injected fields: `injected-fields.md`.
- Asset packs and asset bundles: `assets.md`.
