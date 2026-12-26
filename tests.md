**Which framework?** If the `<ModName>.Tests` project references `RimTestRedux.csproj`, it uses RimTest Redux: follow this file's RimTest Redux text as written. If it references `DevTools.csproj`, it uses DevTools (SmashPhil): the project/`.sln` structure and testability guidance below still apply, but the test-writing mechanics (attributes, assertions, running, result retrieval) are in `devtools/` (CLAUDE.md, "DevTools reference", says which file to read) — the RimTest Redux-specific sentences below (`[TestSuite]`, `Assert.That`, `TESTING START/END`, the `../RimTest` repo) do not apply. Where a DevTools test project's layout differs (output goes to `<version>/Assemblies`, no `LoadFolders.xml` entry, `Configs/UnitTestConfig.xml` whitelist), [devtools/project-setup.md](devtools/project-setup.md) is authoritative.

**Which project?** If the mod has a `<ModName>.UnitTests` project (xunit), a test of code that uses no RimWorld or Unity type at run time goes there (CLAUDE.md, "Unit tests without the game"), and every other test in `<ModName>.Tests`. The steps below for extracting logic apply to both; the rest of this file is about in-game tests.

Tests for a mod live in a sibling `<ModName>.Tests` project (e.g. `Source/ColonyManagerRedux.Tests`) and run in-process, in-game, via the sibling **RimTest Redux** mod (`../RimTest`, project `RimTestRedux.csproj`). This project is dev-only:

To execute the suite, use `scripts/run_tests.sh` (CLAUDE.md, "Running the test suite"); this file only covers writing tests.

- It should be listed in the mod's `.sln` so it always builds locally (default `Debug` config), but the `.sln`'s `ProjectConfigurationPlatforms` section should deliberately omit a `Release|Any CPU.Build.0` line for its GUID, so a `Release` build (what CI/release always uses) skips it entirely and its output never ships. Don't "fix" this by adding the missing line.
- **Only after adding or moving projects/references**, verify the split still holds: delete the built `<ModName>.Tests.dll`, build `Release` and confirm it stays absent, then rebuild `Debug` to restore normal dev state.

**Test suite mechanics**: a suite is a `static class` marked `[TestSuite]`; each test is a `static void` parameterless method marked `[Test]`. Assertions use a fluent API with interchangeable no-op grammar links (`.Is`, `.Not`, `.Has`, `.Does`, etc.) — `Assert.That(IComparable)` for scalars, `Assert.ThatCollection(IEnumerable)` for collections (real methods include `Has.Count(int)`, `Does.Contain(object)`, `Is.Empty()` — don't guess at the API; search `RimTestRedux/Testing/Assert.cs` in the sibling repo with `rg` for the real surface before relying on an assertion you haven't seen used elsewhere in the mod).

To unit test logic that's entangled with game/presentation logic:

1. Extract the pure, side-effect-free branching/comparison logic out of the method into its own `internal static` method (generic over plain types/delegates instead of live game types where possible), leaving the original call site to call it. If the mod has a `<ModName>.UnitTests` project, keep the extracted method free of game types, which includes `Mathf` and static fields of game classes (a `const` is fine), so that its tests can run there. `.claude/skills/add-unit-tests/SKILL.md`, "Free pure code from the game", has the replacements and their pitfalls.
2. Grant the test project visibility: add `[assembly: InternalsVisibleTo("<ModName>.Tests")]` (or `.UnitTests`) to the project the logic lives in (see existing `Core/InternalsVisibleTo.cs`-style files for the pattern) and add that project as a `ProjectReference` in the `.Tests.csproj` if it isn't already there.
3. Before writing assertions against an actual RimWorld/Verse type's constructor or API shape, verify it rather than guessing — e.g. inspect `~/.nuget/packages/krafs.rimworld.ref/<version>/ref/net472/Assembly-CSharp.dll` via reflection metadata, or search the mod/siblings with `rg` for existing working usages.

Prefer test names and bodies that state the behavior being guarded (e.g. `FailedSwapRestoresOriginalContents`), and where a test exists specifically because of a past bug, say so in a comment so a future change doesn't silently regress it.

## Tests that need another mod

With DevTools, a test that needs another mod loaded is gated on that mod and runs through a test plan that loads it. How to set one up is in [devtools/test-plans.md](devtools/test-plans.md).

## Running DevTools tests: filter first

With DevTools, always run tests filtered (`scripts/run_tests.sh --filter`, see CLAUDE.md) while writing or fixing them, to save time. Don't run the full unfiltered suite as part of a task; it runs once per release (CLAUDE.md, "Running the test suite").
