# Writing tests for a mod

This file covers where a test goes, the test project, and making logic testable. To run tests, see CLAUDE.md, "Running the test suite", and [running-tests.md](running-tests.md) for its details.

## Which project and framework

A mod can have both projects:

- **`<ModName>.UnitTests`** (xunit, runs without the game): tests of code that uses no RimWorld or Unity type at run time. Put a test here if it can run here: it runs in seconds, on every supported version, and in CI (`running-tests.md`, "Unit tests without the game"). If the mod has no such project, the user can add one with `/add-unit-tests`.
- **`<ModName>.Tests`** (runs in-process, in-game): every other test. If the mod has no such project (`scripts/run_tests.sh` says `No test project …`), ask the user to type `/add-devtools-tests`. Its project references say which framework it uses:
    - `DevTools.csproj` (`using DevTools.Testing;`, `[TestFixture]`): **DevTools** (SmashPhil). See "DevTools" below.
    - `RimTestRedux.csproj` (`[TestSuite]`): **RimTest Redux**. See "RimTest Redux" below. To convert the project to DevTools, ask the user to type `/rimtest-to-devtools`.

Tests of a mod's GABS tools go in `<ModName>.BridgeTools.UnitTests` and `<ModName>.BridgeTools.Tests` instead ([bridge-tools.md](bridge-tools.md), "Project setup").

## Mod settings

Tests must never depend on the current value of any mod setting (this mod's or another's), because the test instance's persisted config can hold anything. A test whose code path reads a setting sets it to the value it needs and restores the original: through its scene's `Set` in a DevTools scene test, otherwise with TestKit's `StateRestorer` or a `finally`.

## The in-game test project

The `<ModName>.Tests` project is a sibling of the mod's own (e.g. `Source/ColonyManagerRedux.Tests`). It is dev-only:

- It is listed in the mod's solution, so it always builds locally (default `Debug` config), but turned off for `Release`, so a `Release` build (what CI/release always uses) skips it entirely and its output never ships. Don't "fix" this.
    - In a `.slnx`, its `Project` element has a `Build` element for that. `dotnet sln add` doesn't write it, so add the project by hand:
      ```xml
      <Project Path="Source/<ModName>.Tests/<ModName>.Tests.csproj">
        <Build Solution="Release|*" Project="false" />
      </Project>
      ```
    - In a `.sln`, the project's GUID has `Debug|Any CPU.ActiveCfg`, `Debug|Any CPU.Build.0` and `Release|Any CPU.ActiveCfg` lines in `ProjectConfigurationPlatforms`, but **no** `Release|Any CPU.Build.0`, which `dotnet sln add` would write. A project added by hand also needs a `Project(...)`/`EndProject` pair, with the main project's type GUID and a new uppercase GUID from `uuidgen`.
- **Only after adding or moving projects/references**, verify the split still holds: delete the built `<ModName>.Tests.dll`, build `Release` and confirm it stays absent, then rebuild `Debug` to restore normal dev state.

The rest of a DevTools project's setup is in [devtools/project-setup.md](../devtools/project-setup.md).

## Testing logic entangled with game or presentation code

1. Extract the pure, side-effect-free branching/comparison logic out of the method into its own `internal static` method (generic over plain types/delegates instead of live game types where possible), leaving the original call site to call it. If the mod has a `<ModName>.UnitTests` project, keep the extracted method free of game types, which includes `Mathf` and static fields of game classes (a `const` is fine), so that its tests can run there. `.claude/skills/add-unit-tests/SKILL.md`, "Free pure code from the game", has the replacements and their pitfalls.
2. Grant the test project visibility: add `[assembly: InternalsVisibleTo("<ModName>.Tests")]` (or `.UnitTests`) to the project the logic lives in (see existing `Core/InternalsVisibleTo.cs`-style files for the pattern) and add that project as a `ProjectReference` in the test project's `.csproj` if it isn't already there.
3. Before writing assertions against a RimWorld/Verse type's constructor or API shape, look it up with the decompiler MCP, passing the version's alias (`rw13` to `rw17`) as `contextAlias`, or search the mod and its siblings with `rg` for existing working usages.

## Names and comments

Prefer test names and bodies that state the behavior being guarded (e.g. `FailedSwapRestoresOriginalContents`), and where a test exists specifically because of a past bug, say so in a comment so a future change doesn't silently regress it.

## DevTools

- **Tests that need another mod** are gated on that mod and run through a test plan that loads it. How to set one up is in [devtools/test-plans.md](../devtools/test-plans.md).
- **Shared scene and cleanup code** lives in `TestKit/` (see [devtools/scene-harness.md](../devtools/scene-harness.md)); extend it rather than writing another copy in a mod.

### DevTools reference (`devtools/`)

Before writing or changing DevTools tests or test projects, read the files below that match the work, not the whole directory. Paths in parentheses inside them are relative to the DevTools repo, `/home/alex/Documents/Projects/RimWorld/Third-Party/DevTools`.

| File | Read when |
| --- | --- |
| `devtools/writing-tests.md` | Writing any test: fixtures, attributes, test lifecycle, coroutine tests, creating maps/pawns/things, whitelisting expected log output |
| `devtools/assertions.md` | `Expect` methods and their gaps, `Test.Fail`/`Skip`, helper types (`WaitTicks`, `ScopedMethodHook`, `MockGameTicks`, …) |
| `devtools/scene-harness.md` | `TestType.Playing` tests with a live colony: TestKit's `TestScene`/`SceneFixture`, cleanup, ticking, settings |
| `devtools/test-plans.md` | Tests that need another mod loaded: `TestPlans/*.xml`, `run_tests.sh --plan` |
| `devtools/gotchas.md` | A test fails, hangs or isn't discovered for no obvious reason |
| `devtools/results.md` | Reading `Test.log` beyond what `run_tests.sh` prints: format, exit codes, reports, TCP stream |
| `devtools/launching.md` | DevTools command-line arguments, the in-game Test Explorer, filter expression grammar |
| `devtools/project-setup.md` | Creating or changing a `.Tests` csproj, DevTools `ProjectReference`, `UseTestKit`, integration test projects |
| `devtools/overview.md` | DevTools' subsystems and build, how it discovers fixtures, fetching it, source map of the DevTools repo |
| `devtools/rimtest-translation.md` | Converting RimTest Redux tests (the `rimtest-to-devtools` skill) |

## RimTest Redux

- The framework is the sibling mod **RimTest Redux** (`../RimTest`, project `Source/RimTestRedux/RimTestRedux.csproj`).
- A suite is a `static class` marked `[TestSuite]`; each test is a `static void` parameterless method marked `[Test]`.
- Assertions use a fluent API with interchangeable no-op grammar links (`.Is`, `.Not`, `.Has`, `.Does`, etc.): `Assert.That(IComparable)` for scalars, `Assert.ThatCollection(IEnumerable)` for collections (real methods include `Has.Count(int)`, `Does.Contain(object)`, `Is.Empty()`). Don't guess at the API: search `../RimTest/Source/RimTestRedux/Testing/Assert.cs` with `rg` before relying on an assertion you haven't seen used elsewhere in the mod.
- The test assembly is built to `Integrations/RimTestRedux/<version>/Assemblies`, which the mod's `LoadFolders.xml` loads only when RimTest Redux is active.
- Results are in `Player.log`, between `TESTING START` and `TESTING END`; `run_tests.sh` prints that block. It can't filter the tests.
