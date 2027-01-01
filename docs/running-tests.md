# Running a mod's tests

Details of the scripts that run tests. CLAUDE.md, "Running the test suite", has the rules for which tests to run and when. Run the scripts from the mod's root.

## In-game tests (`run_tests.sh`)

```
scripts/run_tests.sh [--filter '<expr>'] [[--suite] --plan <name>...] [--seed <n>] [--fail-fast] [--timeout SECONDS] [--hang-timeout SECONDS] [--wait SECONDS] [--keep-running] [<version>]
scripts/run_tests.sh --changed [--since <commit>] [--dry-run] [--filter '<expr>'] [<option>...] [<version>]
scripts/run_tests.sh --stop [<version>]
scripts/run_tests.sh --slowest [<version>]
scripts/run_tests.sh --flaky [<version>]
```

- `--filter`: a DevTools filter expression; full grammar in `devtools/launching.md`, "Filter expressions".
- `--changed`: chooses the fixtures for what has changed in the working tree since the last commit ("Tests for the changes" below), and runs them and those that `--filter` selects. `--since <commit>` compares with another commit. `--dry-run` only prints the choice, without starting a game.
- `--plan`: runs `TestPlans/<name>.xml` instead of the unit tests. Given several times, one launch runs the plans one after the other; naming the same plan twice, or two plans whose names differ only in case or in characters that a log's file name replaces with `_` (`two mods` and `two_mods`), is a usage error (exit code 4), and nothing is built or started. A plan uses neither `--filter` nor `--changed`, since a job's tests are chosen by the `--where` in its `commandLineArgs`.
- `--suite`: with `--plan`, runs the unit tests too, before the plans and in the same launch. `--filter` and `--changed` apply to them.
- `--seed`: repeats a failure that depends on random rolls, with the run seed printed below the failures (for scenes that call `UseOwnRand()`).
- `--fail-fast`: ends the launch at the first failed test or fixture, in the unit tests or in a test plan's job. The rest of its fixture, the fixtures and jobs after it and the runs after it are left out; the output names the runs. The exit code is 1. A run whose filter matches no test isn't a failure.
- `--slowest`: lists the 20 slowest tests of the recorded runs (below), without starting a game.
- `--flaky`: lists the recorded tests that both passed and failed with the same code, with the newest seeds they failed with, without starting a game.
- `<version>`: defaults to `RIMWORLD_VERSION` from `.vscode/build_config.sh`, else 1.7.

A run prints the passed and failed counts (and skipped, canceled or not run ones, if any), each failure's message and the final result line; for RimTest Redux, the `TESTING START`…`TESTING END` block. For a launch with several runs, it also prints each run's result, such as `test plan Integrations: Passed`; the exit code is 1 if any of them failed, else 2 if any didn't run a test. The timeout covers the whole call, so pass a longer `--timeout` with several plans. Stack frames are in `.savedatafolder/<version>/Test.log`.

If the game crashes or hangs in one of several runs, `run_tests.sh` launches it again for the runs that hadn't started, and doesn't repeat the one that was going, whose result is `Incomplete`. With `--fail-fast`, the crash or hang counts as the first failure: the runs that hadn't started are left out and named. The exit code is then 2, whatever the other runs' results are, and each launch's failures are printed when it ends. `.savedatafolder/<version>/earlier-launches/<number>/` has the logs of each launch before the last one. A game that crashes or hangs before its first run has started, also in a launch with a single run, is launched again for all of them, but only once; the exit code is 2 then too, so look at the runs' results. A launch with nothing to run, such as with a filter that doesn't parse, isn't repeated.

A DevTools game counts as hung, and is stopped, when neither `Test.log` nor any `Player*.log` has grown for `--hang-timeout` seconds (default 300; 0 turns this off), also while it loads and in a launch with a single run. The exit code is then 2. During a test plan, the time limit of the plan's longest job is added to that (its `<timeOut>`, or 600 without one), since DevTools itself ends a job that takes longer. DevTools writes the results of a fixture's tests to `Test.log` once all of them have ended, so pass a longer `--hang-timeout` for a fixture that takes about as long as the limit and logs nothing meanwhile.

After a timeout (exit code 124), or when `run_tests.sh` or a wait after it was killed, such as by the time limit of an agent's command, `scripts/wait_for_test_runner.sh <version>` goes on where it stopped: it looks for a hang too, launches the game again for the runs that hadn't started, and has the same exit codes. If the game and its launcher were killed too, such as by a restart of the computer, it goes on as after a crash of the game; a launch that was killed before its first run, such as during the build, is repeated for all of its runs, and doesn't count as the one repetition that a crash or hang before the first run gets. If another mod's game takes its turn before that launch, the runs that are left out are printed as `Not started:`, and need a command of their own. While `run_tests.sh` is still going, it only waits for that to end and prints the result again.

For test runs in a game that GABS started (`games_start`), `scripts/wait_for_test_runner.sh` looks for a hang with the same default limit, but neither stops the game nor launches it again: it exits with 8, and the game has to be stopped with `games_stop`. When the run has ended, it waits up to 60 s for the game to exit and the instance's own `ModsConfig.xml` to be back, and says so if that takes longer.

### Exit codes

| Code | Meaning |
|---|---|
| 0 | The tests ran and passed |
| 1 | At least one test failed |
| 2 | The game exited without finishing the run, or one of several (crash, hang, killed together with its launcher, a filter that doesn't parse; it prints the end of `Player.log`), or `--changed` found no test to run, or the filter matched no test (check its spelling, and whether the fixture is gated on a mod or DLC that isn't in `ModsConfig.xml`) |
| 3 | The build failed, or the game never started (e.g. Steam isn't running); it prints the errors |
| 4 | Usage error, or the mod has no `<ModName>.Tests` project, or the version's `ModsConfig.xml` doesn't exist or doesn't list the mod (also needed for a test plan, whose own lists are for its jobs) |
| 5 | DevTools failed to start; it prints the load errors (often a Workshop mod not installed for this version) and stops the game |
| 6 | A game for this project is already running; stop it with `scripts/run_tests.sh --stop <version>`, or `games_stop` for a live session the `run` skill started |
| 7 | Another mod's game was still running after `--wait`; it is named, and nothing was started |
| 124 | Timed out (default 590 s); the run may still be going: wait again with `scripts/wait_for_test_runner.sh <version>` (for RimTest Redux too) or stop it with `--stop` |

### Tests for the changes

`--changed` compares names in the source text (`scripts/changed_tests.py`, whose header has the rules), so it sees neither what a test reaches only through the running game nor the types of what it names. It prints what follows from that before the run:

- Each change with the fixtures chosen for it, and the filter expression in the last line.
- `Not sure that these are all the tests`: changes that no fixture names, Harmony patches, defs and XML patches. The fixtures chosen for them are the nearest ones: those that name code which uses the change, its type, or the patched method. Add the others that you know of with `--filter`.
- `NO TEST FOUND`: changes that the run doesn't cover. They don't change the exit code.
- `NOT IN THIS RUN`: fixtures that need a mod which isn't active in `ModsConfig.xml`, with the test plans that run them.
- The unit tests that cover a change, which `scripts/run_unit_tests.sh` runs.
- With `--filter`, which of the fixtures that it names with `class ==` nothing connects to the changes, and which don't exist.

A change to a type that most fixtures use can choose a large part of the suite: look at the choice with `--dry-run` first, and write a `--filter` of your own if it is too broad. Changes in other repositories, such as `TestKit/` or the Laboratory, aren't looked at.

### Test history

Every DevTools run adds a line per test to `.savedatafolder/test-history.jsonl`: when the run started, version, commit, whether the working tree had changes, a fingerprint of the code, the game, the mods and the settings, plan and job, seed, outcome and duration. `scripts/test_history.py --help` describes the fields.

- A failed run prints how many of the last 20 runs of each failed test failed, and with which seeds. The runs can be of different code, so a test that is being fixed has failures too. `flaky` after a test means that it both passed and failed with the same code: repeat the failure with one of the seeds before looking for the cause in your change.
- "The same code" is that of the mod and of the user's other mods that are installed with it, with the same build of the game, the same mod list, the same versions of the mods in it, and the same settings of the game and the mods. Values that change without anyone changing a setting don't count; `NOT_SETTINGS` in `scripts/test_history.py` lists them. If a mod saves other such values by itself, its runs can't be compared until they are added there.
- Only the newest 20 runs of each test stay in the history, for each version and job of a test plan, and any older run that a test of the same fixture still needs. A test that hasn't run in the 30 days before the version's newest run counts as renamed or deleted: `--slowest` and `--flaky` leave it out, and its runs are removed.
- A run that timed out is added once `scripts/wait_for_test_runner.sh` has seen it end. After a crash, the tests of the fixtures that finished are added.
- A fixture that fails outside its tests, such as in `[OneTimeSetUp]`, is recorded as a failure with `"test": null`, unless one of its tests failed in the same run.
- A test with `[Retry]` is recorded with its last attempt only.

### RimTest Redux

- RimTest Redux has to be enabled in `.savedatafolder/<version>/Config/ModsConfig.xml`, next to the mod under test: without it nothing runs the tests, and that launch has been seen to reset the mod list. Check the file (or ask the user) before the run.
- `--filter`, `--changed`, `--plan`, `--suite`, `--seed`, `--fail-fast` and the test history are DevTools only.
- The game is stopped after the run unless `--keep-running` is passed. Pass it when the reply asks the user to check something in that game.

## When another mod's game is running

The scripts allow one game at a time on the whole computer, across sessions: a test run, a smoke run and a live session each count as one. Games the user started don't count.

- `run_tests.sh` and `smoke.sh` wait up to `--wait` seconds (default 240) for another mod's game to exit, then give up with exit code 7. Do other work first and run them again later, or, with nothing else to do, run them with a longer `--wait` and `run_in_background: true`: a release check in a live game can take an hour.
- A live session doesn't wait: its launch fails, and `launch-build.log` names the mod whose game is running. `scripts/wait_for_game.sh [--wait SECONDS]` returns once that game has exited.
- The scripts that compile a mod, the Laboratory or a tool of rimworld-utils, such as `build.sh`, `run_unit_tests.sh` and `check_harmony.sh`, do so one at a time on the whole computer: one that waits prints `Waiting for another build to finish: <folder>`. A build waits to install its mod while another mod's game is starting or running a test plan, and its output (`launch-build.log` for a launch) names that mod.

## What gets installed

- A build also installs the sibling mods that the mod depends on, and a launch those in its `ModsConfig.xml` or test plans, for the same version. It builds only those whose source changed since they were installed. `Warning: Could not install <folder>` means that a listed mod doesn't build, and that the run used an old copy of it or none.
- Building one version keeps the mod's other installed versions if they match the current source, and deletes them otherwise.

## The save data folder

`.savedatafolder/<version>/` in the project root holds a launched game's config, saves and logs. It is a throwaway directory: only `Config/ModsConfig.xml` and `Config/Prefs.xml` in it are kept, so don't store anything else there that is needed later.

A test launch puts `ModsConfig.xml` and `Prefs.xml` back once its game exits. If it was killed before that, `restore-config` in the folder says so, and `scripts/restore_config.sh [<version>]`, `scripts/wait_for_test_runner.sh <version>` or the next launch puts them back. Before editing or copying `ModsConfig.xml`, run `restore_config.sh` with the game stopped: a mod list edited while `restore-config` is there is replaced, and only kept as `Config/ModsConfig.xml.replaced`. It exits with 0 when the file is the instance's own and can be edited, 1 when a game or launch of the instance is still running, and 4 for a usage error or a version without an instance.

`scripts/setup_savedata.sh [<version>...]` creates a default `Prefs.xml` for each supported version without one; without that file, 1.3 and 1.4 start in full screen.

`scripts/lang_pseudo.sh on|off [<version>]` switches the game's language in that `Prefs.xml` to a pseudo-language for a live session, which shows texts that can't be translated and layouts that are too tight. Test runs stay in English. Its header says what the texts in the game then mean.

## Smoke runs on 1.3 to 1.5

In-game tests don't run on versions before 1.6. `scripts/smoke.sh [--timeout SECONDS] [--wait SECONDS] [<version>...]` checks there that the mod loads: it builds and installs the mod, starts the game hidden with only the mod, its dependencies and the official content, goes to the main menu, opens the mod's settings windows, makes a small map, runs 2000 ticks, opens the mod's main tabs, and fails if the game logged an error. Without a version, it runs every supported version before 1.6; it also accepts 1.6.

- A version takes about 1.5 minutes: use `timeout: 600000`.
- Exit codes: 0 passed, 1 the game logged errors, 2 the game exited early, 3 the build failed, the game never started, or the game or a dependency isn't installed, 4 usage error, 6 a game for this project is already running, 7 another mod's game was still running after `--wait`, 124 timed out.
- Logs are in `.savedatafolder/smoke/<version>/`; `SmokeTest.log` has every error with its stack trace.
- On 1.3 the game logs errors about newer `About.xml` fields of every installed mod. Only errors about the mod's own `About.xml` count; `IgnoreIfNoMatchingField="True"` on the field prevents them.
- A def in the mod's files whose class doesn't exist in the version fails the run, although the game leaves it out without logging anything. The check doesn't see what XML patches add, remove or change.

## Unit tests without the game

```
OBJ_DIR=obj/agent scripts/run_unit_tests.sh [--filter <part of a test's full name>] [--standard-dotnet] [<version>...]
```

- It runs every supported version by default: 1.7 on .NET, earlier ones on Mono in a container, which needs podman or docker.
- The tests for 1.7 run twice: on the game's own, modified .NET runtime with the Harmony mod's Harmony, and on standard .NET. Where the game or the Harmony mod isn't installed, as in CI, they run only on standard .NET, and `--standard-dotnet` does the same anywhere. Harmony patches, string hashes and assembly loading differ between the two (`lore/runtime-17.md`, `lore/harmony.md`), and only the game's runtime can load the game's assemblies, so a test can fail on one of them only. It has to pass on both; the output names the one it failed on.
- Run them on every version: versions before 1.7 have code paths of their own that in-game runs on 1.7 don't cover.
- A failure to load `Assembly-CSharp`, `UnityEngine`, `UnityStubs` or `Waylith` means the code under test uses a game type (`Mathf` included).
- `.claude/skills/add-unit-tests/SKILL.md` lists what behaves differently in xunit and on Mono.
