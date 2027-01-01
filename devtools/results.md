# DevTools: retrieving test results

**DevTools does not write results to `Player.log`.** Results go to a separate file, `Test.log`, written by `DevLog`. A run ends with a `Tests finished in ...` summary line and, with `--exit`, a `Test runner finished. Result: ...` line after it (both below).

## Where results are written

- `scripts/run_tests.sh` and GABS test launches put `Test.log` in `.savedatafolder/<version>/`, next to `Player.log`, by writing the `<log><folder>` override below.
- Without the override: `Test.log` (`Logger.Config.LogFileName`) in `Logger.Config.folder`, default `Application.persistentDataPath` (under Flatpak Steam: `~/.var/app/com.valvesoftware.Steam/.config/unity3d/Ludeon Studios/RimWorld by Ludeon Studios/`), which `-savedatafolder` does not change. The folder is created if it doesn't exist. Override the folder via `Configs/UnitTestConfig.xml` in the mod root (`Ext_TestManagers.LoadConfig` reads `<mod.RootDir>/Configs/UnitTestConfig.xml`):

```xml
<TestConfig>
  <log>
    <folder>/absolute/path/writable/by/the/game</folder>   <!-- alias: filePath -->
    <verboseLogging>true</verboseLogging>                  <!-- default true: passing tests are logged too -->
    <maxFileSize>10485760</maxFileSize>                    <!-- bytes; further messages are dropped -->
    <writer>Full.Type.Name</writer>                        <!-- ILogWriter, default TextLogWriter -->
    <report>DevTools.Testing.MarkdownReport</report>       <!-- ITestReport, default none -->
  </log>
  <failOnWarnings>true</failOnWarnings>
  <failOnErrors>true</failOnErrors>
  <warningsAllowed><li>regex</li></warningsAllowed>
  <errorsAllowed><li>regex</li></errorsAllowed>
  <randSeed>12345</randSeed>
  <stopOnFailure>false</stopOnFailure>
  <retryOnFailure>false</retryOnFailure>
</TestConfig>
```
(Field names are the public fields of `TestConfig`/`Logger.Config`; the file is optional, defaults apply when absent. It is loaded with `DirectXmlLoader`. The `Type`-valued fields, `writer` and `report`, are _(unverified in a live run)_.)

- The first logger instance (mutex owner) truncates `Test.log` at the start of a launch's first run (`FileMode.Create`); its later runs and a second concurrent game instance append. A test plan's child process never takes ownership, so it always appends.
- Messages are dropped once the file exceeds `maxFileSize` (10 MB) and **`Logger.Write` also drops every message if the log file does not exist** (`Logging/Logger.cs`).
- `TextLogWriter` writes every line to the file immediately (`AutoFlush`). If the game crashes mid-run, completed fixtures are in the file but nothing marks the run as incomplete.

## Exact output format (`Test.LogResults`, `Test.StatusMessage`)

Header written when the log opens (`TextLogWriter.PostInit`, only if the file already exists at that point):
```
{DateTime.Now:"g" current culture}
<blank line>
Starting tests with seed: {seed}
<blank line>
```
Per fixture (written after the fixture finishes; blank line after each fixture):
```
[Passed]    {FixtureName} ({ms} ms)
--	[Passed]    {TestName} ({ms} ms)
--	[Passed]    {TestName(arg1,arg2)} ({ms} ms)
<blank>
```
Line = `{Status label}{padding} {Label} ({ms} ms)`, the duration rounded to whole milliseconds (a fixture's is the sum of its tests'); padding: `[Failed]` + 4 spaces total before the label, `[Passed]` 4, `[NotRun]` 4, `[Canceled]` 2, `[Skipped]` 3, `[Pending]` 3 (the label constants are `[Failed]`, `[Canceled]`, `[Skipped]`, `[Passed]`, `[Pending]`, `[NotRun]`). Function lines are prefixed by `--` + a TAB. Passing lines are written only when `verboseLogging` is true (default). **Failed lines are always written**, followed by a stack trace.

Failed line shape (fixture line and each failing test line):
```
[Failed]    {Label} ({ms} ms)  {TestContext}  {FailLabel}  {FailMessage}
{Exception.ToString()}                      <- only when an exception was thrown
{StackTrace}                                <- Exception.StackTrace, else the assertion-site StackTrace
Also failed in {method}:  {TestContext}  {FailLabel}  {FailMessage}   <- only when a tear-down failed after an earlier failure
{StackTrace}
```
- The `Also failed in` lines are below the test's line for a `[TearDown]` and below the fixture's for a `[OneTimeTearDown]`: one for each method that failed, with its first failure. They are only in `Test.log`, not in the result stream, the markdown report or the Test Explorer.
- `TestContext` is the assertion name (`AreEqual`, `IsTrue`, `Throws`, ...), `Test.Fail`'s context (`Test.Fail`, `Exception thrown!`, ...); `FailLabel` is your `message` argument; `FailMessage` from `MessageBuilder`, e.g.
  - `AreEqual(5, 4)`: `Assertion failure. Values are not equal.` + newline + `Expected: Expected 5 == 4`
  - `IsTrue(false)`: `Assertion failure. Value was False` + newline + `Expected: True`
  - `GreaterThan(1, 2)`: `Assertion failure. Value was not > 2` + newline + `Expected: 1 > 2`
  - `IsNull(x)`: `Assertion failure. Value was not Null` + newline + `Expected: Value was Null`
  - A value whose `ToString()` throws is shown as `<{type}: ToString threw {exception type}>`, also as a test or fixture argument in a name. `Expect` formats values only when the assertion fails.
  - An exception whose `ToString()` throws is shown as `{type}: {Message} <ToString threw {exception type}>`.
  - Logged warning/error: `TestContext` `Test.Fail`, `FailLabel` `Logged error not whitelisted for tests.` (or `warning`), `FailMessage` = `"{log text}"` + newline + Unity stack trace.
- Failure info propagates upward: the fixture's line shows the last failure recorded in its children; a failing test therefore appears twice (fixture line, test line). If the fixture failed before its tests, by what its scene change or `[OneTimeSetUp]` logged, its line shows that failure instead. A fixture that failed outside its tests is a `[Failed]` line without a failed test below it.
- Tests that a run left out because of `<stopOnFailure>` or `--fail-fast` are logged as `[NotRun]`, only at verbose level and only for the fixture that had the failure. These are all of its tests if the scene change or `[OneTimeSetUp]` logged an error or warning that isn't allowed. The fixtures after it aren't logged.
- Skips/cancels via `Test.Skip`/`Test.Cancel` are logged only at verbose level (`[Skipped]`, `[Canceled]`); they are not failures.
- With `--exit` (see `launching.md`) the last line written is `Test runner finished. Result: Passed` or `Test runner finished. Result: Failed` (`TestRunSequence`; `Failed` = any fixture status `Failed`, or the run was aborted). A test plan writes a distinct `Test plan finished. Result: Passed|Failed` line instead, for the plan's own overall result — see `test-plans.md`, "Test plans in agent sessions", for why a plan needs its own marker.
- An exception that escapes the runner aborts the run: `Exception thrown while running tests, the run was aborted.` and the exception are written to `Test.log` and `Player.log`, and the run's result is `Failed`. A run that can't leave a loaded game for the main menu at its start is aborted in the same way, with `Unable to leave the loaded game for the main menu.`, before any fixture runs; what `GenScene.GoToMainMenu` threw is only in `Player.log`, below `Exception thrown loading main menu.`

### Several runs in one launch

With more than one run on the command line (`launching.md`), each run's part of `Test.log` is what the run would write by itself, after a line that names it. One more line ends the launch:
```
{date}
<blank>
Test run 1 of 2: unit tests
<blank>
Starting tests with seed: {seed}
...
Test runner finished. Result: Passed
{date}
<blank>
Test run 2 of 2: test plan {Name}
<blank>
...
Test plan finished. Result: Failed
All test runs finished. Result: Failed
```
- The names are `unit tests`, `smoke tests` and `test plan <Name>`.
- `All test runs finished. Result:` is `Failed` if any run failed, else `Incomplete` if no test matched a run's filter, else `Passed`. That run has the line `No tests matched the selection.` and no end line.
- With `--fail-fast` (`launching.md`), the runs after the first failed one are left out. `Left out after a failure: test plan One, test plan Two` then names them, before the line that ends the launch.
- The end lines are only written with `--exit`.
- `maxFileSize` applies to the whole file.

The only per-run totals are the `Tests finished in <ms> ms with <F> Failed, <P> Passed[, <S> Skipped.]` line before the end line, counting the tests that ran (not those of a fixture whose constructor, game settings, scene change, pre-test actions or `[OneTimeSetUp]` failed). Other counts must be derived by grepping lines, or by a markdown report (below).

## Machine-friendly mechanisms that exist

| Mechanism | Detail |
|---|---|
| **Process exit code** | With `--exit` (or `-NoWindow`), the game quits once, after the last run: `Application.Quit(1)` if any fixture failed or a run was aborted, else `Application.Quit(0)` (`TestRunSequence.cs`), and `Application.Quit(2)` when there is nothing to run, or nothing in one of several runs (`CommandRunner.NothingToRun`): no loaded mod has the `--pid`, the mod has no tests of the requested kind, the plan name is missing or unknown, a plan is given more than once, two plans' child logs would have the same name, the filter doesn't parse, the test file can't be read, or no test matches. Exit code 2 writes no `Test runner finished` line; the reason is a `Log.Error` in `Player.log`. A crash writes no end line. |
| **Auto-run + auto-quit CLI** | `--pid <packageId> --test [--where "<expr>"] --exit` (details in `launching.md`). |
| **Custom log output** | `ILogWriter` (`PostInit`, `Flush`, `WriteLine(string)`, `Dispose`; public ctor taking `Logger`) chosen via `<log><writer>`; see custom output below. |
| **Custom report** | `ITestReport.Tabulate(string directoryPath, List<ITestGroup> modules)` via `<log><report>`; built-in `DevTools.Testing.MarkdownReport` writes `<folder>/test-report.md` (UTF-8 with BOM, overwritten each run, only for the unit-test manager, at run end before exit). |
| **In-process API** | `TestRunner.Active` / `TestRunner.Current` (public static), `event Action<bool> TestRunner.OnTestRunnerStateChange` (true at start, false at end), `Test.GetGroups(ITestManager)` (tree of `ITestGroup` with `Status`, `FailMessage`, `Exception`, `StackTrace`, `Duration`). Obtaining the manager instance requires `DevHarmony.GetDevTool<TestFixtureManager>(mod)` (internal class; needs Krafs.Publicizer or a bridge that can evaluate reflection). There is no built-in GABP/RimBridge endpoint. |
| **TCP result stream** | 1.7 only. With `--port <port> --session <id>`, `TcpBridge` connects to `127.0.0.1:<port>` and writes one JSON `TestMessage` per line: a `TestResult` (`MessageType` 1) per finished test with `SessionId`, `Name`, `FullName`, `Source`, `Status`, `Duration` (ms), `Message` (the `FailLabel` and `FailMessage`), `StackTrace` (tests skipped because their fixture failed before they could run are sent as `Skipped`, with the fixture's failure as `Message`; a fixture that failed without a failed test is sent as a `Failed` result of its own, after its tests, with the fixture's `FullName`), then, after the last run, a `SessionComplete` (2) with the total `Duration`. Used by `DevTools.TestAdapter`. |
| Files other than `Test.log` and `test-report.md` | Only the test manifest `LoadedTestCases-<Assembly>.json` (`DataWriter.cs`, under `Environment.SpecialFolder.ApplicationData` + `Ludeon Studios/RimWorld by Ludeon Studios/DevTools`), written by `--test-discovery`. No XML/JUnit output. |

`MarkdownReport` output includes the grep-able summary sentence
`{completed} tests were completed in {time} with {passed} passed, {failed} failed, and {skipped} skipped.` (durations `1.23s` or `12.34ms`) and a shields.io badge line `https://img.shields.io/badge/Tests-{passed}%20passed[%2c%20{failed}%20failed]-{success|red}`, plus per-fixture tables and `<pre>` failure blocks with HTML-encoded messages. Counts exclude `NotRun`.

## Custom output

In `Configs/UnitTestConfig.xml`, `<writer>` names the class that writes the output and `<report>` one that makes a report after the run. The format of the lines themselves (`Test.StatusMessage`) is fixed.

- **`ILogWriter`** receives each line already formatted. Its constructor has to create `Test.log` if it doesn't exist, because `Logger` calls neither `PostInit` nor `WriteLine` without that file. `Dispose` runs when the runner finishes, also when the run throws, but not when the game crashes.
- **`ITestReport`** receives the full `ITestGroup` tree after the run: modules, then their fixtures, then the fixtures' tests. Each fixture variant and each test case is an entry of its own.

## Getting the results of a run

Run the tests with `scripts/run_tests.sh` (CLAUDE.md, "Running the test suite"), which launches the game, waits for the run and prints the result. Read the logs only for what it leaves out:

- **Stack traces**: the lines following each failing line in `Test.log`.
- **A fixture missing from the results**: discovery errors are `Log.Error` in `Player.log`. Run `rg 'Unable to register|must have 1 public constructor' .savedatafolder/<version>/Player.log`.

When the lines at the end of a run are missing from `Test.log`:

- Both the summary and the end line: the game crashed or hung, the log file is over `maxFileSize`, or there was nothing to run (exit code 2).
- Only the summary: an exception aborted the run; it is in `Test.log` before the end line.
- Only the end line: the run had no `--exit`. The runner then opens the Test Explorer window and the game keeps running.

## What a test launch does (`run_tests.sh`)

`scripts/run_tests.sh` (CLAUDE.md, "Running the test suite") runs `gabs-launch.sh --rimworld-version <version>` with `--exit`, `--fail-fast`, `--test`, `--where <filter>` and a `--test-plan <name>` for each plan, as its options ask for, and waits for the result. Without a version it uses `RIMWORLD_VERSION` from `.vscode/build_config.sh` (default `1.7`).
- `gabs-launch.sh` forwards those args to the game; when `--test` is present it adds `--pid <packageId from About/About.xml>`, writes `<installed mod folder>/Configs/UnitTestConfig.xml` (the project's own `Configs/UnitTestConfig.xml` if present, plus `<log><folder>.savedatafolder/<version></folder></log>`), and also `TestPlanConfig.xml` or `SmokeTestConfig.xml` for a launch with those runs, and deletes any old `Test.log`. On 1.7 it also adds `-NoWindow`, which DevTools treats as `--exit`. Results: `.savedatafolder/<version>/Test.log`, next to `Player.log`.
- `build.sh` (which `gabs-launch.sh` runs first) deletes every `DevTools.dll` and `*.Tests.dll` in the `Mods` folder (only in the mod's own folder when `TARGET`'s parent isn't named `Mods`) before installing the mod, and afterwards deletes the mod's own test assemblies for versions other than the one built (`Integrations` is copied with every version's folder). The only ones left are those of the mod and version just built:
    - The game uses the first `DevTools.dll` it finds in the active mods, so a stale copy from another mod would otherwise be able to handle the command line.
    - A `*.Tests.dll` without a `DevTools.dll` aborts game startup on 1.7: `DefOfHelper.RebindAllDefOfs` throws `TypeLoadException: Could not load type 'DevTools.Testing.TestFixtureAttribute'`, the game resets `ModsConfig.xml` to Core and the DLCs, and the main menu is a black window.
    - Installing waits for the lock `Mods/.install-lock`, printing `Waiting for <mod> on RimWorld <version> (<folder>), which is being installed or started`. `gabs-launch.sh` holds it from its build's install step until the game has loaded (at most 5 minutes), or, with a test plan, until all runs have finished, so another mod's build can't delete the test assemblies of a game that is still starting, or replace a mod it is about to load.
    - Only one mod's tests are installed at a time. Other mods, and other versions of the same mod, need a rebuild before their tests run again. This includes RimTest Redux test assemblies, which are also named `*.Tests.dll`.
- The old `Test.log` stays in place while `gabs-launch.sh` builds, and `run_tests.sh` ignores it; never delete a log yourself.
- Read the result: last line `Test runner finished. Result: Passed|Failed` (for several runs `All test runs finished. Result: Passed|Failed|Incomplete`), after the counts `run_tests.sh` prints: `Passed: <n>, Failed: <n>`, then `Skipped`, `Canceled`, `NotRun` and `Pending` when not zero (a plan's add up its jobs and their tests). Counts from the log via `rg -c --include-zero '<pattern>' .savedatafolder/<version>/Test.log` with the pattern `^--\t\[Passed\]` or `^--\t\[Failed\]` (tests) or `^\[Failed\]` (fixtures); failure detail follows each `[Failed]` line. With filters or `Test.Skip`, compare counts to the `[Test]` count in source.
- `warningsAllowed`/`errorsAllowed` entries are regexes matched against the logged text (a partial match is enough).
