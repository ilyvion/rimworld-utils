---
name: add-unit-tests
disable-model-invocation: true
description: "Give a RimWorld mod unit tests that run without the game, also in CI: add an xunit <Mod>.UnitTests project that runs on .NET for 1.7 and on Mono for 1.3-1.6, and move every DevTools test that doesn't need the game into it. Use when asked to run a mod's tests in CI or outside the game, or to split its engine-independent tests from the in-game ones."
---

# Moving a mod's game-independent tests out of the game

Tests in `<Mod>.UnitTests` run with `scripts/run_unit_tests.sh`: 1.7 on the game's own .NET runtime, where the game is installed, and on standard .NET with `dotnet test`, the only one in CI, and earlier versions on Mono in a container (podman or docker). rimworld-utils' `build_mod.yml` finds the project by itself and runs it after the Release build, so CI and releases fail on a failing test. The mod's workflows need no change.

**What can move:** only code that never touches a RimWorld or Unity type at run time. The game's assemblies can't be used in CI: the `Krafs.Rimworld.Ref` package has only reference assemblies, which can't be loaded for execution.

**Reference project:** `../ilyvion.Laboratory` (`Source/ilyvion.Laboratory.UnitTests`).

Don't commit unless told to. Never put issue codes in code or comments.

## 0. Preconditions

- `git status -s -uall` shows no unrelated changes to tracked files; otherwise ask the user how to proceed.
- `Directory.Build.props` imports `../rimworld-utils/Common.props`, and `scripts` is a tracked symlink to `../rimworld-utils/scripts`.
- `<Mod>.Tests` uses DevTools. For RimTest Redux, ask the user to type `/rimtest-to-devtools` first. A mod without tests can still get the project; skip step 2.
- podman or docker is installed, if the mod supports a version before 1.7.

Record the starting point, to compare with in step 5: the number of test methods and of `[TestCase]` lines in `<Mod>.Tests`.

## 1. Add the project

In the mod's root:

1. Copy `${CLAUDE_SKILL_DIR}/UnitTests.csproj.template` to `Source/<Mod>.UnitTests/<Mod>.UnitTests.csproj`. Replace `__MOD__` with the project's name and `__SLN__` with the solution's.
   - Keep the reasons in its comments; each setting there prevents a specific failure.
   - Delete the `ilyvion.Laboratory` reference `Update` if the mod doesn't set `UseLaboratory`.
2. Add `AssemblyInfo.cs` with `[assembly: CollectionBehavior(DisableTestParallelization = true)]`, and a comment saying why, if any test replaces static state. DevTools runs tests one at a time, so keep it unless you checked them all.
3. Add `[assembly: InternalsVisibleTo("<Mod>.UnitTests")]` next to the one for `<Mod>.Tests`.
4. Add `/Source/*.UnitTests/bin` to `.gitignore`.
5. Add the project to the `.sln` by hand, with a new GUID from `uuidgen`: `Debug|Any CPU.ActiveCfg`, `Debug|Any CPU.Build.0` and `Release|Any CPU.ActiveCfg`, but **no** `Release|Any CPU.Build.0`. Keep the file's line endings.

## 2. Find what can move

Let the compiler sort the tests; don't classify them by reading:

```bash
python3 ${CLAUDE_SKILL_DIR}/convert_tests.py Source/<Mod>.UnitTests $(rg --files Source/<Mod>.Tests -g '*Tests.cs' -g '!**/obj/**')
OBJ_DIR=obj/agent scripts/run_unit_tests.sh --standard-dotnet 1.7 2>&1 |
  sed 's/ \[.*//;s/.*UnitTests\///' | rg ': error' | sort -u
```

(For a mod without 1.7, build its newest version. There the game's types compile, so the sorting happens in the test run instead.)

The converter copies the files, rewritten for xunit, leaves the originals alone, and prints each line that still needs work by hand. The second command builds the project, prints the errors, and runs the tests only if there are none. In the build, a game type is a compile error, so a file with no errors is a candidate, and:

- **Most tests in a file need the game:** delete the copy.
- **A few tests need it:** split the file. Delete those tests from the copy, and the others from the original.
- **The error is in a helper or sample data** (a `Vector2` used as any struct, a helper in another test class): replace it with something of the test project's own.
- Attribute errors hide the others, so build again after each round until it is clean.

Then run `OBJ_DIR=obj/agent scripts/run_unit_tests.sh --standard-dotnet 1.7` without the filter, to see the tests' results. `--standard-dotnet` matters here: on the game's runtime, the game's assemblies can be loaded, which hides a use of a game type that fails in CI. `FileNotFoundException` or `TypeLoadException` for `Assembly-CSharp`, `UnityEngine.*`, `UnityStubs` or `Waylith` means the code under test uses a game type; see step 3.

## 3. Free pure code from the game

Where logic is pure except for a small use of the game, a small change to it can make a whole test class movable. Do this only where behavior stays the same. If the edge cases of the changed line (halves for a rounding, out-of-range values for a clamp) have no test, add them to the in-game tests and run those before the change.

- **`Mathf`** is the most common one. `Math.Min`, `Math.Max` and `Math.Abs` match for ordinary numbers. Take care with:
  - `NaN`: `Mathf.Clamp`, `Min` and `Max` treat it differently from `Math`'s methods.
  - `Math.Clamp`: it doesn't exist before 1.6, and throws if min > max. Use `Math.Min(Math.Max(…))` if either can matter.
  - `Mathf.RoundToInt(x)` is `(int)Math.Round(x)`; both round halves to even.
  - `double` results: cast to `float` where `Mathf` would have rounded, or results can differ in the last digit.
  - Leave public methods with documented behavior alone if odd inputs would give another result.
- **A game constant** that is a `const` is compiled into the mod and does no harm; a `static` field (`CompPower.WattsToWattDaysPerTick`) loads the game. Define it from the game's own `const`s (`1f / GenDate.TicksPerDay`) and keep one in-game test that it equals the original, or pass it in as a parameter from the caller.
- **A lambda that uses a game type**: Mono loads the types of all of a class's cached lambdas at once, so it breaks every other lambda in the class on 1.3-1.6. Write it as a loop or a named method.
- **`Log`, `Find`, `Scribe`, `GameComponent`**: leave the test in the game, unless the logic can be extracted as `docs/tests.md` describes. List larger candidates in the report instead of refactoring them.

## 4. Fix what differs

| Symptom | Cause and fix |
| --- | --- |
| Setup didn't run | xunit has no `[SetUp]`/`[TearDown]`: use the constructor and `IDisposable`. It doesn't construct the class for `static` tests, so make them instance methods. |
| `[OneTimeSetUp]` | A class fixture (`IClassFixture<T>`). |
| Harmony-patched method behaves as unpatched, only on Mono | Mono inlined the original into a test compiled before the patch. Apply patches in a class fixture. |
| `[Parameters(…)]` on a parameter, `ExpectedResult` | `[Theory]` with an `[InlineData(…)]` per case; make the expected result a parameter. |
| `ArgumentException: Undefined resource string` on internal members | `Krafs.Publicizer` is still referenced; the template removes it. |
| `Enum.GetValues<T>()` missing before 1.7 | `(T[])Enum.GetValues(typeof(T))`, with `CA2263` disabled around it. |
| `string.Contains(string, StringComparison)` missing before 1.6 | An extension method in the test project (`StringPolyfills.cs` in the reference project). |
| A type is ambiguous before 1.7 (`Lock`) | Unity's class library declares some newer .NET types; add a `<Using Include="…" Alias="…" />` for those versions. |
| `BadImageFormatException` or `TypeLoadException` in code that scans types, only on Mono | A type in the scanned assembly refers to a game type; see the lambda item in step 3. |
| A test of a Harmony patch, a string hash or assembly loading passes on only one of the runtimes for 1.7 | `lore/runtime-17.md` and `lore/harmony.md` say what differs. Let the test expect what the runtime it is on does; the assembly `HarmonyMod.RuntimeIL` is only loaded on the game's. `InlinedCallersTests.cs` in the reference project is an example. |
| `xUnit2013`, `xUnit2017` | `dotnet format analyzers <csproj> --diagnostics xUnit2013 xUnit2017` |
| A test of garbage collection fails on Mono | Its collector is conservative, so single objects can stay alive. Test many objects against a generous bound. |

If a test fails only on Mono for another reason, find the cause before changing the test: it may be a real bug on 1.3-1.6, whose code paths often never had a test. Fix it the way CLAUDE.md's "Writing tests" says. Never weaken or skip a test to get it to pass.

## 5. Verify

1. Delete the moved tests from `<Mod>.Tests`. Delete files that end up empty with `gio trash` and their full names; a hook can refuse `rm` with a variable in the path. Every test is in exactly one project: compare the names of the test methods and the number of cases with step 0. Account for each difference. Then search the mod's and rimworld-utils' Markdown files for paths to the moved files, and correct them.
2. `OBJ_DIR=obj/agent scripts/build_all.sh --format`: 0 warnings, 0 errors on every version.
3. `OBJ_DIR=obj/agent scripts/run_unit_tests.sh`: passes on every version, and for 1.7 on both runtimes.
4. `scripts/run_tests.sh --changed`, which chooses the in-game fixtures you split or whose code you changed. Look at its choice with `--dry-run` first, and add the fixtures it can't know of with `--filter '…'`. It finds no test for the `InternalsVisibleTo` line and the project files, which need none.
5. The release split, in a clone of the mod in the scratchpad next to clones of its sibling repositories, since it needs a Release build: run `scripts/build.sh --release <version>` there for each version, check that `<version>/Assemblies` has no `UnitTests` or `xunit` file, then run `scripts/run_unit_tests.sh --configuration Release --no-dependencies`, as CI does.

Mono 6.12 is close to Unity's fork but not the same, so a pass on 1.3-1.6 doesn't prove that every API used exists in the game. The build against `Krafs.Rimworld.Ref` checks that part.

## 6. Finish

- Describe the project in the mod's `CLAUDE.local.md` only where it differs from `docs/running-tests.md`, "Unit tests without the game".
- No changelog entry, unless the work fixed a bug that players can meet.
- Report: how many tests moved and how many stay, changes to the mod's own code, bugs found, and the largest groups that stay in the game with what keeps them there.
