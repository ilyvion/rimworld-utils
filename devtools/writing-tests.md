# DevTools: writing tests

A test that needs no game type goes in the mod's `<Mod>.UnitTests` project instead, if it has one (`docs/tests.md`, "Which project and framework").

## Fixtures (test classes)

```csharp
using DevTools.Testing;

namespace MyMod.Tests;

[TestFixture(TestType.MainMenu)]
internal class WithCountTests           // NOT static
{
    [Test]
    public void CopiesAllFields()       // instance or static both work
    {
        Expect.AreEqual(4, copy.count);
    }
}
```

- `[TestFixture(TestType)]` on a class (`Testing/Test/Attributes/TestFixtureAttribute.cs`). **Static classes are silently skipped** (`type.IsAbstract` is true for static classes, `TryRegisterType` returns false without logging). A fixture must be non-abstract and have **exactly one public instance constructor**, otherwise `Log.Error("Unable to register X. It must have 1 public constructor.")` (`TestFixtureManager.TryRegisterType`). An implicit default constructor on an `internal` class satisfies this.
- A **new instance is created per fixture run** (`Activator.CreateInstance`), shared across all `[Test]` methods of that fixture (fields persist between tests in the same run; not re-created per test). Setup/teardown and tests receive that instance; static test methods are invoked with it ignored.
- Fixture name = `Type.Name` (no namespace) in logs and UI, followed by the constructor argument's text if it has one. Every fixture runs. Fixtures with the same full type name and argument text are numbered in registration order: the first has no number, the next ones end in `#2`, `#3`, etc., in both the label and `FullName` (`Namespace.Type(arg)#2.Method`). Different types with the same `Type.Name` (in other namespaces or nested in other classes) share a label but not a `FullName`.
- `TestType` values: `MainMenu` (default program state, no game loaded), `Playing` (fresh world + map generated first, `Find.CurrentMap` valid), `PostGameExit` (game generated, then exits to main menu, tests run there). Fixtures run ordered by `TestType` (MainMenu, Playing, PostGameExit), then `[ExecutionPriority]` (higher first, `Priority.First = int.MaxValue`).
- Scene changes happen only when the type changes (or the fixture has a save/custom game settings). Consecutive `Playing` fixtures share one map.

## Attributes

| Attribute | Target | Meaning |
|---|---|---|
| `[TestFixture(TestType)]` | class | Marks a fixture |
| `[Test]` | method | A test. `void` = sync; `IEnumerator` = coroutine test (see below) |
| `[TestCase(args..., ExpectedResult = x)]` (`AllowMultiple`; inherits `[Test]`) | method | Inline args; compares return value to `ExpectedResult` (floats via `Assert.AreApproximatelyEqual`, else `Assert.AreEqual`) |
| `[SetUp]` / `[TearDown]` | method (`void` only) | Before/after each test. Multiple allowed, ordered by `[ExecutionPriority]`. A failure in SetUp, by an exception or an `Expect`, fails the test without running its body. TearDown runs in a `finally`, also after a failed SetUp |
| `[OneTimeSetUp]` / `[OneTimeTearDown]` | method | Once per fixture run. A failure in OneTimeSetUp, by an exception or an `Expect`, fails the fixture and skips its tests and OneTimeTearDown |
| `[Parameters(a, b, ...)]` | test-method or **fixture-constructor** parameter | Inline values, one test/fixture per value. Only **one** parameter allowed per method/ctor. `[Parameters(null)]` makes the whole array null: it logs an error at startup and registers no test/fixture for that method/ctor. Write `[Parameters((object)null)]` for a single null value |
| `[ParametersSource("name")]` / `[ParametersSource(typeof(T), "name")]` | parameter | Static field (array) or static method without parameters returning `IEnumerable`. A source that throws, is null or doesn't exist logs an error at startup, and no test/fixture is registered for that method/ctor |
| `[DefsSource(params string[] packageIds)]` / `[DefsSource(typeof(T), "filterMethod", packageIds...)]` | parameter of `Def` type | All defs of that type (optionally from given mods, filter is a static `bool F(Def)` without overloads). A filter that throws, doesn't exist, has overloads or doesn't return a `bool` logs an error at startup, and no test/fixture is registered for that method/ctor. `[DefParameters]` is `[Obsolete(error: true)]`, so using it fails the build |
| `[Retry(n)]` | method | Retry a failed test up to `n` more times (also global `retryOnFailure` -> 1). Only the last attempt's result and failure details are kept, for the test and its fixture; each retry is logged as `Retrying...` at verbose level |
| `[Disabled]` | class/method | Excluded entirely |
| `[ExecutionPriority(int or Priority)]` | class/method | Ordering (higher first) |
| `[TestCategory("a", "b")]` | class/method | Filterable metadata (`category`) |
| `[WarningsAllowed(params string[] regexes)]` / `[ErrorsAllowed(params string[] regexes)]` | class/method | Logged warnings/errors matching a regex do not fail this fixture/test only |
| `[WarningsAllowedFrom(string stackRegex, params string[] regexes)]` / `[ErrorsAllowedFrom(string stackRegex, params string[] regexes)]` (`AllowMultiple`) | class/method | The same, but only for a log whose stack trace also matches `stackRegex`. A `stackRegex` that matches an empty string allows nothing |
| `[AutosaveAllowed]` | class/method | Lets the game autosave while this fixture/test runs |
| `[TestDescription("...")]` | class/method | Tooltip in Test Explorer |
| `[LoadSave("file")]` | class | Load this save instead of generating a game |
| `[LoadIfModsActive(ids...)]`, `[LoadIfAnyModsActive(ids...)]` | class/method | Skip registration unless all/any of the mods are active (`ModLister.AllModsActiveNoSuffix`/`AnyModActiveNoSuffix`) |
| `[LoadIfModsInactive(ids...)]` | class/method | Skip registration if any of the mods is active (`ModLister.AnyModActiveNoSuffix`) |
| `[LoadIfRoyaltyActive]`, `[LoadIfIdeologyActive]`, `[LoadIfBiotechActive]`, `[LoadIfAnomalyActive]`, `[LoadIfOdysseyActive]` | class/method | DLC gates |

There is no `[Ignore]`, `[Explicit]`, `[Timeout]`, `[ShouldThrow]`, or `[Values]`. `[HideInUi]` is internal.

Fixture-level game settings are declared by implementing interfaces on the fixture class (`Testing/Test/Interfaces`): `IWorldGeneration { WorldGenerationSettings WorldGenerationSettings {get;} }`, `IMapGeneration { MapGenerationSettings MapGenerationSettings {get;} }`, `IScenario { Scenario Scenario {get;} }`, `IStoryteller { Storyteller Storyteller {get;} }`. Any of them makes the fixture regenerate the game/map; the environment is restored to default for the next fixture. `IScenario` and `IStoryteller` are used only for `TestType.Playing`. A fixture with `[LoadSave]` ignores all four and logs a warning, which fails the fixture. `MapGenerationSettings` fields: `size` (150), `biome`, `mapGeneratorDef`, `extraGenStepDefs`, `postGenerationActions` (`List<Action>`), `Faction`. `extraGenStepDefs` and `Faction` have an effect only when just the map is regenerated: a `Playing` fixture that implements only `IMapGeneration`, while a game is already loaded. Otherwise a new world is generated too, and they are ignored. A `mapGeneratorDef` left out is the empty map's when just the map is regenerated, and the game's own for a player settlement with a new world, so set it. The default map is an all-concrete empty map with roofs and non-pawn things cleared (`MapGenerationSettings.Default`, `GenStep_EmptyMap`). Its `MapGeneratorDef` is added to the `DefDatabase` and its unspawned starting pawns are passed to the world (`PassStartingPawnsToWorld`), so a game saved from it loads again. `WorldGenerationSettings` fields: `percent` 0.05, `startingSeason` Summer, `startingPawnsRequired`, etc.

## Test lifecycle (`TestRunner.Routine`)

1. `LongEventHandler.ExecuteWhenFinished` then a Unity coroutine (`CoroutineObject`) on the main thread; `Application.runInBackground = true` for the duration; it yields frames until no long event is queued or running (on 1.7 a yield can resume within the same frame, before `Root.uiRoot` exists). If a game is loaded, it then goes to the main menu, so no fixture runs in that game; if it can't leave the game, the run is aborted (see `results.md`). The game doesn't autosave during the run, except in a fixture or test with `[AutosaveAllowed]`; `GameDataSaveLoader.SaveGame` still works.
2. Seed: `Rand` is fixed (`randSeed` from config or random; `Starting tests with seed: N` is logged), with its iteration counter reset to 0, also before each world generation. Each world generation logs `Generating world with string: <seed string>` to `Test.log`.
3. Per fixture: create instance and read its game settings (an exception in either fails the fixture with the exception's message and marks its tests `Skipped`) -> scene change if needed (an exception in it does the same, also one from `GenScene.GoToMainMenu` that keeps a `MainMenu` or `PostGameExit` fixture in the loaded game, or one while the world or map is generated or the save is loaded, after which the game goes to the main menu; if the game caught the exception itself, the fixture's failure is only `Unable to generate or load the game. Player.log has the reason.`, and the error window that the game opens for it is closed; the next fixture then gets a scene change of its own, with the default game if it needs one) -> `TestType.Playing`: camera jump to map -> pre-test actions (config; a failure fails the fixture and marks its tests `Skipped`) -> `[OneTimeSetUp]` (a failure in it does the same) -> what was logged so far is checked -> for each test: (`[SetUp]` -> test -> `[TearDown]`) with retries -> `[OneTimeTearDown]` -> post-test actions -> log fixture results.
4. Each fixture and each test is wrapped in a `LogWatcher`: **any `Log.Warning`/`Log.Error`, or exception that the engine logs, during it fails the test** unless whitelisted (`[WarningsAllowed]`/`[ErrorsAllowed]` and `[WarningsAllowedFrom]`/`[ErrorsAllowedFrom]` attributes, or the config's `failOnWarnings`/`failOnErrors`, default both `true`, and global `warningsAllowed`/`errorsAllowed` regex lists). Some logs the game writes by itself are always allowed (`LogWatcher.VanillaLogsAllowed`): the warnings `A hidden ritual precept was missing, adding: ...` (Ideology active), `Object with load ID Thing_... is referenced ... but is not deep-saved` and `did not find any valid rects to generate ruins in for bounds`, and the error `Faction ... contains ideo ... which was removed!` (Ideology active). What the scene change or `[OneTimeSetUp]` logs fails the fixture, while its tests still run, unless `<stopOnFailure>` or `--fail-fast` ends the run there: the tests are then left out as `NotRun`, and the fixture is still torn down. Only the fixture's attributes can allow it, not those of a test.
5. At the end the game returns to the main menu (an exception from `GenScene.GoToMainMenu` is logged as `Exception thrown loading main menu.` and the run still finishes), `Tests finished in <ms> ms with <F> Failed, <P> Passed[, <S> Skipped.]` is written to `Test.log`, then `OnTestRunnerEnd` makes the optional report. After the launch's last run, the game quits (with `--exit`) or opens the Test Explorer.

## Coroutine (multi-tick) tests

A `[Test]` method returning `IEnumerator` is driven by the runner coroutine (`TestFunction.ExecuteRoutine`). An exception in the test, in any `IEnumerator` it yields at any depth, or in a `CustomYieldInstruction` such as a `WaitUntilTimeout` predicate fails that test; routines still suspended are disposed so their `finally`/`using` cleanup runs, and the run continues with the next test. A coroutine started separately with `StartCoroutine` is not covered. Yield `null` (next frame), any Unity yield instruction, or another `IEnumerator`, which starts in the same frame and resumes its parent in the frame it ends:

```csharp
[Test]
public IEnumerator PawnStartsWaiting()
{
    using var scene = new TestScene(Find.CurrentMap);
    Pawn pawn = scene.SpawnColonist();
    // ... act ...
    yield return TestScene.TickUntil(() => pawn.CurJobDef == JobDefOf.Wait, maxTicks: 2500, "the pawn waits"); // fails the test on timeout
    yield return TestScene.TickFor(60);
}
```
In a `TestType.Playing` test, advance the game with TestKit's `TestScene.TickUntil`/`TickFor`, as above. They tick the game themselves, whatever its speed. See `scene-harness.md`, "Control time yourself".

`yield return Test.Suspend(secondsTimeOut: 30, "Inspect the map")` shows a dialog and waits for it to close (-1 = no timeout). Async/`Task` and threads are not supported: tests run on the main thread.

**Without TestKit** (it needs `<UseTestKit>true</UseTestKit>` and RimWorld 1.6 or later), DevTools has its own wait instructions:

```csharp
yield return new WaitTicks(60);                                          // game ticks
yield return new WaitUntilTimeout(() => pawn.Dead, maxTicksToWait: 600); // Test.Fail("Timed out") on timeout
yield return pawn.WaitJob(JobDefOf.Wait, timeoutTicks: 2500);            // WaitJobType.StartsJob | StartsAndFinishesJob | DoesntStartJob
```
They, and their timeouts, count `Find.TickManager.TicksGame`, and nothing in DevTools unpauses the game or sets its speed. In a paused game they wait forever, so the test must set `Find.TickManager.CurTimeSpeed` itself. Don't use them while a `TestScene` is open, since it pauses the game.

## Creating maps, pawns, things

- **In a `TestType.Playing` test, use a `TestScene`** (or a `SceneFixture`): `Spawn`, `SpawnPawn` and `SpawnColonist` create things and pawns on its map, `Track` registers what the test made another way, and disposing the scene removes it all, so nothing leaks into the map the next fixtures share. Read `scene-harness.md` before writing such a test.
- **Without TestKit**, use vanilla APIs (`ThingMaker.MakeThing`, `PawnGenerator.GeneratePawn`, `GenSpawn.Spawn`) on `Find.CurrentMap`, since DevTools has no factories for pawns or things, and clean up with `ScopeEntity`/`ScopeWorldObject`/`ScopeWindow` or `MapUtils.KillEverything(map)`.
- **Pure-logic tests** that only use `new Pawn()` / `new Thing()` work in `TestType.MainMenu`.

## Whitelisting expected log output

Any warning/error logged while a fixture runs fails it. Tests that intentionally trigger logging (e.g. an error path under test) opt out per test with `[WarningsAllowed]`/`[ErrorsAllowed]` (namespace `DevTools.Testing`; arguments are regexes, a partial match is enough):

```csharp
[Test]
[ErrorsAllowed("Tradeable lacks AnyThing")]
public static void ReturnsNullBoundsWhenTradeableHasNoThing() { ... }
```
Put the attribute on the test method that logs, not the fixture, so other tests in the fixture still fail on unexpected output. A log from the scene change or `[OneTimeSetUp]` can only be allowed on the fixture. The other exception is a fixture where every test triggers the same expected log (DebugAssistance's `PatchAttributeScannerTests`: each test scans the whole test assembly, which includes deliberately unresolvable patch classes); there the attribute goes on the fixture class, with a regex naming exactly those sources and a comment saying why. Do not use the global `warningsAllowed`/`errorsAllowed` config lists for this.

When only another mod's log is expected, and the same message from the mod under test would be a bug, use `[WarningsAllowedFrom]`/`[ErrorsAllowedFrom]` with a regex for the source's stack frames. Repeat the attribute for each source:

```csharp
[WarningsAllowedFrom(@"OtherMod\.SomeComp", "Could not resolve reference")]
```

TestKit's `ScribeRoundTrip` (`Save`, `Load`, `Run`) does a round trip in memory. A hand-built scribe round-trip harness (`CustomStreamReaderScribeLoader`) must call `Scribe.loader.crossRefs.RegisterForCrossRefResolve(loadTarget)` after `loadTarget.ExposeData()`; otherwise `FinalizeLoading` logs `Not all loadIDs which were read were consumed` for every reference field. It must also call `Scribe.loader.initer.RegisterForPostLoadInit(loadTarget)`, since `FinalizeLoading` runs the `PostLoadInit` pass only for registered objects; TestKit's `Load` registers its target for both.

## Saving and loading the whole game

A test that saves and reloads the real game (DevTools' `Test_DevTools/Test_SaveLoad.cs`, colony-manager-redux's `GameSaveLoadSceneTests`):

- Its fixture implements `IWorldGeneration` (`WorldGenerationSettings => new()`), so it gets a world of its own and the next fixture regenerates the shared one.
- `GameDataSaveLoader.SaveGame(name)` saves synchronously. `GameDataSaveLoader.LoadGame(name)` queues a long event; wait with `while (Current.ProgramState != ProgramState.Playing || LongEventHandler.AnyEventNowOrWaiting) yield return null;` under a timeout. Delete `GenFilePaths.FilePathForSavedGame(name)` in a `finally`.
- `Game.LoadGame` runs one `TickManager.DoSingleTick()` once loading finishes, whatever `Prefs.PauseOnLoad` is, so the loaded game has already ticked once when the test sees it (a pawn's job driver has run one tick).
- A `TestScene` can't span the load, since its map is replaced. Pin settings with a `StateRestorer` in the test instead, and find things in the loaded game again by `thingIDNumber` or label.
