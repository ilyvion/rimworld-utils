# DevTools: launching tests, command line and filter expressions

- **In-game UI**: enable dev mode, open the debug-windows row; the "DevTools" icon (`TexButton.OpenStatsReport`) opens a mod/tool menu, then "Test Explorer". The window (`onlyDrawInDevMode`) has Run All, and a dropdown: Run Failed / Not Run / Passed Tests, Run Until Failure, Clear All Test Results; right-click selection -> Run Selected. Selecting something shows its summary, with "Open Log", which opens `Test.log`. Runs work from the main menu or in-game (the runner leaves the current game for the main menu without saving it, before the first fixture, and returns to the main menu at the end).
- **Command line** (`Testing/CommandRunner.cs`, parsed from `Environment.GetCommandLineArgs()` at startup):

| Arg | Meaning |
|---|---|
| `--pid <packageId>` | **Required.** Must equal the target mod's `PackageIdPlayerFacing` (case-insensitive); with no match nothing runs and an error is logged. Checked per running mod; the first match wins. A match runs unit tests even without `--test` |
| `--test` / `-t` | Start a run of the unit tests (all fixtures of that mod) |
| `--smoke-test` / `-s` | Start a run of the smoke tests |
| `--test-plan <name>` / `-p <name>` | Start a run of a test plan (`<mod>/TestPlans/*.xml`, spawns child game processes). An unknown or missing name, a plan given more than once, or two plans whose child logs would have the same name, logs an error and runs nothing |
| `--test-file <file>` | Run only the fixtures and tests whose `FullName` is listed in `<file>`, one per line |
| `--where <expr>` / `-w <expr>` / `--filter <expr>` | Filter (below). Combined with `--test-file`, a test must pass both. With `--test-plan` it filters the plan's jobs, each one fixture of DevTools' `TestProcess`, and is not passed on to the child games, so it can't select tests inside a job; a job's tests are chosen by the `--where` in its `commandLineArgs` |
| `--exit` / `-e` | Quit after the last run with exit code 0 (all runs passed) or 1 (one failed), or 2 if none failed but one had nothing to run |
| `--fail-fast` | End the launch at the first failed test or fixture, with whatever runs it has ("Several runs in one launch" below). Its place on the command line makes no difference |
| `--no-audio` | Pauses audio output at startup, through Waylith's `AudioBackend` on 1.7 and `AudioListener.pause` on 1.6. Every `--pid` run also sets `AudioListener.volume` to 0 once DevTools has initialized (`MuteAudio`), without changing the saved volume preferences |
| `-NoWindow` | 1.7 engine flag. DevTools also treats it as `--exit` |
| `--port <port>` / `--session <id>` | Stream results over TCP (see `results.md`, "TCP result stream"); 1.7 only, 1.6 logs a warning |
| `--test-discovery=<packageId>` | Handled by `DevMod`, independent of `--pid`: once the game reaches the main menu, saves `ModsConfig` and writes the test manifest for that mod's unit tests. It shuts the game down only with `-QuitAfterBoot` |

Note: `Application.Quit` is only called by `--exit` (or `-NoWindow`); `--test` alone runs everything and leaves the Test Explorer open.

**Several runs in one launch** (`Testing/TestRunSequence.cs`): `--test`, `--smoke-test` and `--test-plan` can be combined and repeated, each plan at most once, and the runs go in the order they are given, for example `--exit --test --where "class == FooTests" --test-plan One --test-plan Two`.

- `--where`, `--filter` and `--test-file` belong to the run before them; those before the first run belong to that one.
- An argument error in any run (an unknown plan, a plan given more than once, two plans whose names differ only in case or in characters that a child log's name replaces with `_`, such as `two mods` and `two_mods`, a filter that doesn't parse, an unreadable `--test-file`, no tests of the requested kind) means that nothing runs. A run whose filter matches no test doesn't stop the others.
- A failed or aborted run doesn't stop the runs after it, unless `--fail-fast` is given. With it, the first failed test or fixture ends its run, as `<stopOnFailure>` in `UnitTestConfig.xml` does (`results.md`), and the runs after a failed or aborted run are left out. A run whose filter matches no test isn't a failure. A test plan stops after its first failed job, and passes `--fail-fast` on to its jobs' games.
- `results.md`, "Several runs in one launch", describes the log.
- Without `--exit`, only the last run that started opens its Test Explorer.

- **Filter expressions** (`Testing/Test/Expressions/ExpressionFilter.cs`, compatible with `dotnet test --filter`): `key op value`, joined with `&`/`&&` and `|`/`||`. `&` binds tighter than `|`, and parentheses group. Keys: `category`, `class`, `fullyqualifiedname`, `method`, `module`, `name`, `namespace`, `type` (`MainMenu`/`Playing`/`PostGameExit`), `status` (`Failed`, `NotRun`, ...), or any metadata key. Ops: `=`/`==`, `!=`, `~`/`=~` (contains), `!~`. Keys and values are case-insensitive. Double-quote a value containing spaces or operator characters, or escape those characters with `\`. A bare word with no operator is a substring match on the test's `FullName`. In `name` and `FullName`, a test's arguments are joined with `,` without a space, as in `Test.log`: `Copies(1,2)`. Examples: `--where "class == WithCountTests"`, `--where "namespace =~ MyMod.Tests && type == MainMenu"`, `--where "class == FooTests | class == BarTests"`, `--where "(class == A | class == B) & type == Playing"`.
  - **`and` and `or` are not operators.** `class == A or class == B` fails to parse. A filter that fails to parse logs `Unable to parse filter` in `Player.log` and runs nothing; with `--exit` the game quits with exit code 2, and without it the game stays open.
  - `class ==` matches the fixture's `Name`, `FullName` or assembly-qualified name; `method ==` matches `Method`, `Class.Method` or `Namespace.Class.Method`. `=~` is a substring match on the same strings.

- **`<log><folder>`** must be a directory the Flatpak sandbox can write (the launcher grants `--filesystem=$PROJECT_DIR`). The test mod must be enabled in `ModsConfig.xml` (it carries DevTools.dll, so DevTools needs no entry).
