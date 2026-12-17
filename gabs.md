RimBridgeServer (the in-game GABP bridge) can be driven by an MCP client through **GABS** (`gabs` CLI/MCP server). This file covers launching the game specifically to run the mod's unit test suite (via RimTest Redux or DevTools). For driving/inspecting a live game session — screenshots, mod inspection, UI investigation, debug-action testing — use the `run` skill instead; it covers the general launch/connect/attention/stop mechanics this file builds on (project registration, `gameId`/`Working Directory` setup, the GABP reconnect quirk, attention items, safely stopping).

## Which framework?

The procedure below is for projects using **RimTest Redux** (the `<ModName>.Tests` project references `RimTestRedux.csproj`). For projects using **DevTools** (it references `DevTools.csproj`), skip to [Running the tests with DevTools](#running-the-tests-with-devtools).

## Never delete, truncate, move or rename `Player.log` or `Test.log`

**No log cleanup step exists in either procedure. Do not add one.** Launch the game with the old logs left exactly where they are; no `rm`, `> file`, `truncate`, `mv` or backup copy, before or after a run.

- `Player.log`: overwritten as the game starts, by RimWorld's `-logfile` on 1.6 and earlier and by `gabs-launch.sh`'s output redirect on 1.7. A connected GABP bridge means it is the new run's.
- `Test.log`: `gabs-launch.sh` deletes it after building, before launching the game.

Deleting a log yourself only races the game or the launcher.

## `launch-pending`: when the launch has got past the build

**`games_start` can return while `gabs-launch.sh` is still building**, with the previous run's logs still in place, end markers included. `gabs-launch.sh` creates `.savedatafolder/<version>/launch-pending` when it starts and removes it just before spawning the game, so every wait on a log's end marker must first require that file to be gone; the waits below do.

A `launch-pending` file that stays while `games_status` shows the game stopped means the launch failed before the game was spawned, usually in the build. The next launch replaces it.

## Waiting for a run in the foreground

Run the end-marker waits below with the Bash tool in the foreground, with `timeout: 600000`; the wait's own `timeout 590` ends it before the tool does. The result then arrives in the same tool call. Use `run_in_background: true` only for a test plan expected to take longer than 10 minutes, and then end the turn: don't read the output file or post status messages until the completion notification arrives.

## Before launching

**Confirm RimTest Redux is present and enabled in the target instance's `ModsConfig.xml`** (e.g. `.savedatafolder/<version>/Config/ModsConfig.xml`), alongside the mod under test itself. Launching with RimTest Redux missing from the active mod list means `[RimTest Redux] TESTING START`/`TESTING END` will never appear (nothing runs the tests), and has been observed to corrupt/reset `ModsConfig.xml` on that launch, losing the previously active mod list. Check the file (or ask the user) before starting the game rather than assuming the last-known mod list is still correct.

The launcher is `gabs-launch.sh`, which runs `OBJ_DIR=obj/agent .vscode/build.sh <version>` itself before launching, so the mod folder the game loads from is always up to date for the version being launched — no separate build step needed.

## Running the tests

1. Read the `run` skill's "Prerequisites"/"Launching" steps and follow them directly — do not invoke the `run` skill itself to do this.
2. RimTest Redux runs the test suite in-process and writes results to the log between two markers:
    ```
    [RimTest Redux] TESTING START
    ...
    [RimTest Redux] TESTING END
    ```
    Leave the old `Player.log` alone; see [Never delete, truncate, move or rename `Player.log` or `Test.log`](#never-delete-truncate-move-or-rename-playerlog-or-testlog).
3. **Wait for `TESTING END` with one blocking shell wait, not `ScheduleWakeup` or GABS log-tool polling** (adjust the version path as needed):
    ```
    timeout 590 bash -c 'until [ ! -e ".savedatafolder/<version>/launch-pending" ] && grep -q "TESTING END" ".savedatafolder/<version>/Player.log" 2>/dev/null; do sleep 2; done'
    ```
    Start this wait only once the GABP bridge from step 1 has connected, since `Player.log` is replaced as the game starts, after `launch-pending` is gone.
    [Run it in the foreground](#waiting-for-a-run-in-the-foreground).
4. Read the log between the markers to determine pass/fail. A fully successful run's `SUMMARY` line looks like:
    ```
    [RimTest Redux] TESTING START
    [RimTest Redux] SUMMARY
    [RimTest Redux] [✓] ColonyManagerRedux.Tests || Test Suites : 26 ✓ || Tests : 245 ✓
    [RimTest Redux] TESTING END
    ```
    A failing run shows detailed per-test error output in place of clean ✓ counts — read that output rather than just checking for the markers' presence.
5. Stop the game following the `run` skill's "Stopping" section (the game will have reached the main menu by then, so it's safe to stop) — **unless the response to the user is going to ask them to (re-)verify something in-game themselves, in which case leave the game running instead of stopping it.** Telling the user to go verify in-game after stopping the game the agent just launched forces them to redo the launch and wait for the game to load work the agent already did. Only stop the game if the task is fully done and nothing further needs eyes-on confirmation, or if the user has said not to leave it running.

## Running the tests with DevTools

**Filter runs.** While implementing, always run DevTools tests filtered (`testFilter`, e.g. `class == FooTests` or `method == Bar`) to save time. Run the full unfiltered suite only once, as the final regression run before considering an implementation done.

**`testFilter` syntax: join conditions with `|`/`||` or `&`/`&&`, never `or`/`and`.** For several fixtures, write `class == FooTests || class == BarTests`. `&` binds tighter than `|`, and parentheses group. A filter that fails to parse runs nothing: the game quits with exit code 2, no `Test runner finished` line is written, and the wait in step 3 never ends. The full grammar is in devtools.md ("Filter expressions").

Full detail (config, output format, gotchas) is in [devtools.md](devtools.md) ("Verified workflow"). Summary:

1. **Prerequisites.** The mod under test must be enabled in the instance's `ModsConfig.xml`; DevTools is not a mod and needs no entry (`DevTools.dll` loads from the mod's own `<version>/Assemblies`). The GABS game config must declare the `runTests` (and optionally `testFilter` and `rimworldVersion`) launch inputs, and GABS must be >= 1.1.0 (see devtools.md for the snippet). DevTools supports RimWorld 1.6 and 1.7; the version launched is the `rimworldVersion` input if given, else `RIMWORLD_VERSION` from `.vscode/build_config.sh`.
2. **Start the run.** Don't build first: the launch builds the mod. Call the GABS MCP `games_start` tool with `launchInputs`:
   ```
   games_start {"gameId": "<game-id>", "launchInputs": {"runTests": true}}
   games_start {"gameId": "<game-id>", "launchInputs": {"runTests": true, "testFilter": "class == WithCountTests"}}
   games_start {"gameId": "<game-id>", "launchInputs": {"rimworldVersion": "1.7", "runTests": true}}
   ```
   The result lists `appliedLaunchInputs`; if it doesn't include `runTests`, the input isn't declared in the GABS game config (check with `games_show`). The result code is `started_bridge_pending` when the test instance has no RimBridgeServer enabled, and `started_connected` when it does. `gameStillRunning: true` only means the newly launched game hadn't exited yet when `games_start` returned; with `processStarted: true` it is not an already-running session. `gabs-launch.sh` builds the mod, adds `--pid <packageId>`, writes `Configs/UnitTestConfig.xml`, and launches. The game **quits by itself** at the end of the run; there is nothing to stop afterwards.

   A run short enough to end before `games_start` returns makes it report an error instead: `exited during start (exit code 1)`, followed by the build output. That isn't a launch failure if `launch-pending` is gone and `Test.log` is new and has its end line; read the result from there as usual. A failed test gives exit code 1, and exit code 2 means there was nothing to run (reason in `Player.log`).
3. **Wait for the end line in `Test.log`.** DevTools writes to `.savedatafolder/<version>/Test.log`, not `Player.log`, and has no `TESTING START/END` markers; `--exit` makes its last line `Test runner finished. Result: Passed|Failed`. The previous run's `Test.log` stays in place until the launcher has finished building, so the wait must first see [`launch-pending`](#launch-pending-when-the-launch-has-got-past-the-build) gone; do not delete the log yourself (see [Never delete, truncate, move or rename `Player.log` or `Test.log`](#never-delete-truncate-move-or-rename-playerlog-or-testlog)). Wait with one blocking shell wait, [run in the foreground](#waiting-for-a-run-in-the-foreground):
   ```
   timeout 590 bash -c 'until [ ! -e ".savedatafolder/<version>/launch-pending" ] && grep -qE "Test runner finished\. Result:|No tests matched the selection" ".savedatafolder/<version>/Test.log" 2>/dev/null; do sleep 2; done'
   ```
   Exit code 124 means the run hasn't finished after almost 10 minutes; check `games_status` before waiting again.
   `No tests matched the selection.` is written instead of the end line when the filter matches no registered test. Check the filter's spelling, and whether the fixture is gated on a mod or DLC (`[LoadIfModsActive]` etc.) that isn't in the instance's `ModsConfig.xml`; gated fixtures run through a test plan that loads it.

   If the launch fails or the run crashes or aborts, the wait never ends; if it seems stuck, check `games_status` (game not running with `launch-pending` still there means the launch failed, usually in the build; game not running with neither line means the run aborted or had nothing to run for another reason, such as a filter that doesn't parse, see `Player.log`).
4. **Read the result** from `.savedatafolder/<version>/Test.log`: the last line is `Test runner finished. Result: Passed` or `Result: Failed`. Count tests with `grep -cP '^--\t\[Passed\]' Test.log` and `grep -cP '^--\t\[Failed\]' Test.log`; failure details follow each `[Failed]` line. A missing `Test.log`, or no `Test runner finished` line, means the run did not complete (check `Player.log` for `Unable to register` errors). A logged warning/error during a test fails it; see devtools.md's whitelisting section.
5. Tests run in the same game process as normal play, so do not use `runTests` when the game must stay running for interactive verification; start it normally (without the input) for that.

**Test plans**: declared the same way as `runTests`, via a `launchInputs` entry that maps to `--test-plan`/`-p`, e.g.:
```json
"testPlan": {
  "description": "Run a DevTools test plan (TestPlans/<name>.xml), then quit the game",
  "type": "string",
  "pattern": "[A-Za-z0-9_.-]+",
  "args": ["--test-plan", "${value}", "--exit"]
}
```
started with `games_start {"gameId": "<game-id>", "launchInputs": {"testPlan": "<plan-name>"}}`. A plan spawns a second child game process per job (`TestPlans/<name>.xml`'s `jobs`); see devtools.md's "Gotchas" `--test-plan` bullet for the child's launch args, per-child log naming (`Player-child<N>.log`), and why the parent and all its children safely append into one shared `Test.log` instead of clobbering it. **Wait on a different marker than step 3**: a job can itself run a nested `--test --exit` suite, so a multi-job plan's `Test.log` can contain more than one ordinary `Test runner finished. Result:` line, or a job's `No tests matched the selection.`, before the plan is actually done. The parent writes its own `Test plan finished. Result: Passed|Failed` line once, after every job has finished, so use `until [ ! -e ".savedatafolder/<version>/launch-pending" ] && grep -q "Test plan finished. Result:" ".savedatafolder/<version>/Test.log" 2>/dev/null; do sleep 2; done` for plans instead.
