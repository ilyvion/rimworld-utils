# DevTools (SmashPhil): overview and discovery

<!-- devtools checked: e14d316aae1294a73a5d6d6d0cde68309b0f06c9 -->

**DevTools** (https://github.com/ilyvion/SmashPhil-DevTools, a fork of SmashPhil/DevTools, branch `develop`, C# namespace `DevTools`/`DevTools.Testing`) runs RimWorld mod unit tests in-game; it replaces **RimTest Redux** (`../RimTest`, `[TestSuite]`/`[Test]`, fluent `Assert.That(..)`). `devtools/` describes DevTools as its source has it; what is marked _(unverified in a live run)_ was only read there, not tried. `scripts/check_devtools_docs.py` lists what has changed in DevTools since the two were last compared, and the names in code here that don't exist. Paths in parentheses are relative to the DevTools repo root; the library lives in `DevTools/`.

## Overview

DevTools is an SDK, not a standalone mod: the repo has no `About.xml`. Its `DevTools.dll` (`AssemblyName` `DevTools`) is dropped into a host mod's `Assemblies` folder and initialises itself from a `[StaticConstructorOnStartup]` class (`DevTools/DevHarmony.cs`). `DevTools.csproj` builds for the `RimWorldVersion` property (default `1.7`, set in the repo's `Directory.Build.props`):
- `1.6`: net48 against `Krafs.Rimworld.Ref 1.6.*` and `Lib.Harmony.Ref`, defining `v1_6`. The test manifest (`DataWriter.cs`, `IJsonSerializable.cs`, needs `System.Text.Json`), the TCP result stream (`Testing/Test/TcpBridge.cs`, `Testing/TestMessage.cs`, needs `System.Text.Json` and `init` accessors) and `ScopedRollback<T>` (needs ref fields) are left out; `SaveMetaData` is a no-op, `AddTcpConnection` doesn't exist, and `--port`/`--session` only log a warning. The child-process path comes from `Process.GetCurrentProcess().MainModule.FileName` instead of `Environment.ProcessPath`.
- `1.7`: net10.0 against `Krafs.Rimworld.Ref 1.7.*` and the exact `Lib.Harmony` version that `Common.props` in `rimworld-utils` uses, defining `v1_7`. `Krafs.Rimworld.Ref.Local` makes Debug builds use the installed game's assemblies instead if they are the same build.

The Krafs reference lives in `Directory.Build.props`, applies unless a project sets `UseRimWorldRefs` to `false`, and is replaced by the game's own assemblies under `RefDir` when `UseKrafsPackageRef` is `false`. Harmony is referenced with `PrivateAssets="all"`, so it doesn't flow into projects referencing DevTools. Each version restores into its own `obj\<version>\` and builds into `..\..\<version>\Assemblies\`.

Subsystems (each is an `IDevTool` registered per running mod, and only if that mod's assemblies contain a matching type):

| Subsystem | Marker | Purpose |
|---|---|---|
| Unit tests (`TestFixtureManager`) | `[TestFixture(TestType)]` classes with `[Test]` methods | In-game unit tests with scene management (main menu / generated world+map / post-game main menu), setup/teardown, parameterised tests, coroutine tests, retries, filters, log-failure detection, Test Explorer UI |
| Smoke tests (`SmokeTestManager`) | internal `[SmokeTest]` | Built-in startup-log check; `--smoke-test` |
| Test plans (`TestPlanManager`) | `<mod>/TestPlans/*.xml` | Spawn child game processes with specific mod lists and CLI args; parent waits for exit code |
| Benchmarks (`BenchmarkManager`) | `[BenchmarkClass]`, `[Benchmark]`, `[OneTimePrepare]`, `[OneTimeOnFinish]`, `[Prepare]`, `[OnFinish]`, `[Context]`, `[Measurement]`, `[Table]`, `[Graph]` | Micro-benchmark harness on static methods, results in a table dialog or `Log.Message`. `[OneTimePrepare]`/`[OneTimeOnFinish]` methods run once before/after all benchmarks of the class, `[Prepare]`/`[OnFinish]` methods before/after each `[Benchmark]` method (not each iteration). `[OneTimeOnFinish]` and `[OnFinish]` methods also run when an earlier step throws |
| UI | `Dialog_TestExplorer`, `Dialog_TestSuspension`, `DataTable`, `BarChart`/`Graph` | Test Explorer window (tree, status icons, duration, error message, summary panel, "Open Log") |
| Dev-mode entry | Harmony postfix on `DebugWindowsOpener.DrawButtons` | Adds a "DevTools" icon button to the dev-mode debug-windows row |

`DevTools.TestAdapter/` is a separate net10.0 project: a VSTest adapter for `dotnet test` and IDE test explorers _(unverified in a live run)_. Discovery reads the JSON manifest that the game writes. When there is none, or its game version or mod list differs from `ModsConfig.xml`, it first launches the game with `--test-discovery=<packageId> -QuitAfterBoot -Headless`; a rebuilt test assembly alone doesn't cause that, so new tests stay missing until the manifest is deleted. Without a manifest, it reads the test assembly itself, which finds no tests with `[ParametersSource]` or `[DefsSource]` and names tests without their class, so running a selection of them matches nothing. Execution launches the game with `--pid <id> --test --port <port> --session <id> --exit`, the flags for the window mode (`-NoWindow --no-audio` for `NoWindow`, `-Headless` for `Headless`, none for the others), and either `--test-file <file>` for selected tests or `--where` with the assembly's module and the `dotnet test --filter` expression, and receives results over TCP. From the `TestRunParameters` in the run settings it reads `DevTools.PackageId` and `DevTools.RimWorldExePath`, which are required, `DevTools.AutoRecacheOnBuild` (default `true`; `false` never launches the game for discovery) and `DevTools.WindowMode` (`Windowed`, `Minimized`, `NoWindow`, the default, or `Headless`); `Directory.Build.props` points `RunSettingsFilePath` at `.runsettings` in the folder above the repo.

`Test_DevTools/` holds DevTools' own in-game tests, built for 1.7 into `..\1.7\Assemblies\` with the same `Lib.Harmony` version as DevTools. To run them, compile them into a mod's test project whose assembly is named `Test_DevTools` (they use DevTools' internals) and that defines `UNITY_ASSERTIONS` (without it, the `Assert` calls are compiled out and every test passes).

The `feature/quickactions` (startup actions), `multiple-pids` (`;`-separated `--pid`, work in progress) and `microbenchmarks` / `parametric-tests` branches are unmerged; `develop` is the default branch and the only one described here.

## Referencing and discovery

- **No mod dependency / packageId** is needed for tests themselves: DevTools scans every running mod (`LoadedModManager.RunningModsListForReading`), and for each `mod.assemblies.loadedAssemblies` calls `GetTypes()` looking for `[TestFixture]` (`DevHarmony.LoadTypes`). The test assembly must therefore be an assembly loaded by a mod content pack (i.e. sit in a folder listed in `LoadFolders.xml` / the mod's `Assemblies`). DevTools registers the tool for a mod only if it found at least one fixture in that mod's assemblies.
- **DevTools.dll must itself be loaded** by some active mod: RimWorld loads it as a plain assembly from a mod's `Assemblies` folder. `DevTools.csproj` sets `OutDir` to `..\..\<version>\Assemblies\` (two directories above the csproj directory), i.e. it is meant to be cloned as a directory at the mod root (`<Mod>/DevTools/DevTools/DevTools.csproj`, output `<Mod>/<version>/Assemblies/DevTools.dll`). When consuming it as a `ProjectReference` from another repo, override `OutDir`/`OutputPath` (global property) or copy the built DLL to where the game loads it.
- Test project references: `DevTools` (project or DLL, `Private=false` unless it is the copy that ships to the game). Test code needs `using DevTools.Testing;` (and `using DevTools;` for `MapUtils`, `RandBlockPersistent`, `StackTraceCacheDisabler`). Verse/RimWorld/UnityEngine come from `rimworld-utils/globalusings.cs`.
- **Build requirements**: `DevTools.csproj` uses `LangVersion=preview`, `TreatWarningsAsErrors=true`, and C# 14 features (`field` keyword, `extension(...)` blocks in `DevUtils.cs` and `Testing/Ext_TestManagers.cs`), so it needs the .NET 10 SDK, which `global.json` in `rimworld-utils` selects. Configurations: `Debug` and `Release`, both defining `UNITY_ASSERTIONS`. Restore uses NuGet (`Krafs.Rimworld.Ref`, `Lib.Harmony.Ref`, `Lib.Harmony`); `packages.config` is legacy.
- **Fetching (CI/local)**: DevTools is used from a clone of its source, `/home/alex/Documents/Projects/RimWorld/Third-Party/DevTools`; it has no NuGet package or release. Its remote `origin` is `ilyvion/SmashPhil-DevTools`, default branch `develop`. A mod's CI needs no DevTools: `build_mod.yml` doesn't check it out, test projects aren't built in Release, and a Release restore of the `.sln` works without it. A workflow that does need it, such as `.github/workflows/check_testkit.yml`, checks out `ilyvion/SmashPhil-DevTools` to `Third-Party/DevTools` next to the other repositories, and sets up the SDK from `global.json`.
- **LoadFolders / About.xml**: no `IfModActive` gate is possible because DevTools has no packageId. Put `DevTools.dll` and the test assembly in the mod's always-loaded `<version>/Assemblies` (gitignored) and keep them out of releases by leaving the test project out of the Release build (see `project-setup.md`).
- **Discovery timing**: at startup from `[StaticConstructorOnStartup]` (defs are loaded). `TestFixtureManager.Init` sorts by execution priority, loads `Configs/UnitTestConfig.xml`, and does a dry-run discovery (`Test.Discover`). The JSON test manifest is written only for `--test-discovery` (see `launching.md`). If several active mods each ship a `DevTools.dll`, the game uses the first one it finds and ignores the others, so a stale copy can win; `build.sh` keeps only one installed (see `results.md`, "What a test launch does").
- Exceptions from `assembly.GetTypes()` (e.g. `ReflectionTypeLoadException`) are not inside the per-type `try` in `DevHarmony.TryLoadDevTool`; a mod assembly with unloadable types would break discovery for that tool.


## Source map (DevTools repo)

- Discovery/entry: `DevTools/DevHarmony.cs`, `DevTools/Testing/Test/TestFixtureManager.cs`, `DevTools/Testing/TestExtensions.cs`
- Run loop: `DevTools/Testing/TestRunner.cs`, `DevTools/Testing/Test.cs`, `DevTools/Testing/Test/GuardedRoutine.cs`
- Assertions: `DevTools/Testing/Expect.cs`, `DevTools/Testing/MessageBuilder.cs`
- Logging/reports: `DevTools/DevLog.cs`, `DevTools/Testing/Logging/*.cs`, `DevTools/Testing/LogWatcher.cs`
- CLI: `DevTools/Testing/CommandRunner.cs`, `DevTools/DevMod.cs` (`--test-discovery`)
- TCP results / test adapter: `DevTools/Testing/Test/TcpBridge.cs`, `DevTools/Testing/TestMessage.cs`, `DevTools.TestAdapter/`
- Config: `DevTools/Testing/ITestConfig.cs`, `DevTools/Testing/TestConfig.cs`, `DevTools/Testing/Ext_TestManagers.cs`
- Filters: `DevTools/Testing/Test/TestFilter.cs`, `DevTools/Testing/Test/Expressions/*.cs`, `DevTools/Utils/ShuntingYard.cs`
- UI: `DevTools/Testing/Test/TestExplorer/*.cs`
