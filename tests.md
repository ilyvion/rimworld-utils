# Writing tests for a mod

This file covers where a test goes, the test project, and making logic testable. To execute the suite, use `scripts/run_tests.sh` (CLAUDE.md, "Running the test suite").

## Which project and framework

- **`<ModName>.UnitTests`** (xunit, runs without the game), if the mod has one: tests of code that uses no RimWorld or Unity type at run time (CLAUDE.md, "Unit tests without the game").
- **`<ModName>.Tests`** (runs in-process, in-game): every other test. Its project references say which framework it uses:
    - `DevTools.csproj`: **DevTools** (SmashPhil). Attributes, assertions, scenes and results are described in `devtools/`; CLAUDE.md, "DevTools reference", says which file to read.
    - `RimTestRedux.csproj`: **RimTest Redux**. See "RimTest Redux" below.

## The in-game test project

The `<ModName>.Tests` project is a sibling of the mod's own (e.g. `Source/ColonyManagerRedux.Tests`). It is dev-only:

- It should be listed in the mod's `.sln` so it always builds locally (default `Debug` config), but the `.sln`'s `ProjectConfigurationPlatforms` section should deliberately omit a `Release|Any CPU.Build.0` line for its GUID, so a `Release` build (what CI/release always uses) skips it entirely and its output never ships. Don't "fix" this by adding the missing line.
- **Only after adding or moving projects/references**, verify the split still holds: delete the built `<ModName>.Tests.dll`, build `Release` and confirm it stays absent, then rebuild `Debug` to restore normal dev state.

The rest of a DevTools project's setup is in [devtools/project-setup.md](devtools/project-setup.md).

## Testing logic entangled with game or presentation code

1. Extract the pure, side-effect-free branching/comparison logic out of the method into its own `internal static` method (generic over plain types/delegates instead of live game types where possible), leaving the original call site to call it. If the mod has a `<ModName>.UnitTests` project, keep the extracted method free of game types, which includes `Mathf` and static fields of game classes (a `const` is fine), so that its tests can run there. `.claude/skills/add-unit-tests/SKILL.md`, "Free pure code from the game", has the replacements and their pitfalls.
2. Grant the test project visibility: add `[assembly: InternalsVisibleTo("<ModName>.Tests")]` (or `.UnitTests`) to the project the logic lives in (see existing `Core/InternalsVisibleTo.cs`-style files for the pattern) and add that project as a `ProjectReference` in the test project's `.csproj` if it isn't already there.
3. Before writing assertions against a RimWorld/Verse type's constructor or API shape, look it up with the decompiler MCP, passing the version's alias (`rw13` to `rw17`) as `contextAlias`, or search the mod and its siblings with `rg` for existing working usages.

## Names and comments

Prefer test names and bodies that state the behavior being guarded (e.g. `FailedSwapRestoresOriginalContents`), and where a test exists specifically because of a past bug, say so in a comment so a future change doesn't silently regress it.

## DevTools

- **Filter first.** Always run tests filtered (`scripts/run_tests.sh --filter`, see CLAUDE.md) while writing or fixing them, to save time. Don't run the full unfiltered suite as part of a task; it runs once per release (CLAUDE.md, "Running the test suite").
- **Tests that need another mod** are gated on that mod and run through a test plan that loads it. How to set one up is in [devtools/test-plans.md](devtools/test-plans.md).

## RimTest Redux

- The framework is the sibling mod **RimTest Redux** (`../RimTest`, project `Source/RimTestRedux/RimTestRedux.csproj`).
- A suite is a `static class` marked `[TestSuite]`; each test is a `static void` parameterless method marked `[Test]`.
- Assertions use a fluent API with interchangeable no-op grammar links (`.Is`, `.Not`, `.Has`, `.Does`, etc.): `Assert.That(IComparable)` for scalars, `Assert.ThatCollection(IEnumerable)` for collections (real methods include `Has.Count(int)`, `Does.Contain(object)`, `Is.Empty()`). Don't guess at the API: search `../RimTest/Source/RimTestRedux/Testing/Assert.cs` with `rg` before relying on an assertion you haven't seen used elsewhere in the mod.
- The test assembly is built to `Integrations/RimTestRedux/<version>/Assemblies`, which the mod's `LoadFolders.xml` loads only when RimTest Redux is active.
- Results are in `Player.log`, between `TESTING START` and `TESTING END`; `run_tests.sh` prints that block. It can't filter the tests.
