---
name: bump-check-full-suite
disable-model-invocation: true
description: "Release check for a RimWorld mod: run its full test suite (the unit tests that need no game on every supported version, a smoke run on each supported version before 1.6, and the unfiltered in-game suite plus every DevTools test plan on 1.6 and 1.7), and write the .full_suite marker that bump_version.sh requires once all of it passes. Use when asked to run /bump-check-full-suite, the full-suite release check, or the full test suite before a release."
context: fork
model: haiku
effort: medium
---

# Release check: full test suite

`bump_version.sh` refuses to release without a `.full_suite` file in the mod's root. This skill earns it: every test run the release needs, passed on the current code. `${CLAUDE_SKILL_DIR}/full_suite.sh`, `full_suite.sh` below, lists the runs, runs each, records its result and writes the marker. Run it by its full path. It works on the mod whose `.claude/skills` link it is called through. If it says that `rimworld-utils` isn't a mod, put `--mod <the mod's root>` before the command.

Each result counts until a file that can affect that run changes: a changed in-game test repeats the suites and the test plans that can run it, but no unit tests or smoke runs, while a change to the mod itself repeats everything. The script decides this (its header has the rules). Don't change code during the check. **Don't fix failures as part of this skill**; report them.

When the skill is started again after a fix, `plan` lists only the runs that the fix made necessary. Don't repeat any others.

This skill runs in a subagent, which can't ask the user anything. Where a step needs the user's decision, leave that action undone and put the question in the final report (section 3). The answer comes as a message from the main agent; then continue from `plan`.

## 1. Prepare

1. `full_suite.sh plan` prints the framework, the versions, the commands for the runs still to do, and the results recorded so far. If it says the mod has no test project and supports no version before 1.6, stop: `bump_version.sh` doesn't require the marker then. If it says that two test plans have the same name, stop too, and report that one of them has to be renamed.
2. RimTest Redux projects: check that RimTest Redux is enabled in each version's `.savedatafolder/<version>/Config/ModsConfig.xml` (`docs/running-tests.md`, "RimTest Redux").

## 2. Run the listed commands, one at a time

For each command that `plan` lists, in order:

1. `full_suite.sh run <version> <run>...` does the version's in-game runs (`suite`, `plan:<Name>`) in one launch of the game. Test plans that can't share a launch, because their child logs would have the same name, are listed in separate commands. With one run, use the Bash tool in the foreground, `timeout: 600000`. With several, add `--timeout 3600` and use `run_in_background: true`, then end the turn until the completion notification arrives. The script runs `scripts/run_tests.sh`, prints its output and records `passed` or `failed` for each run. Its exit codes are run_tests.sh's (`docs/running-tests.md`, "Exit codes"); on top of that:
   - **124** (timed out): the launch may still be going. `full_suite.sh wait <version> <run>...`, with the same runs, waits for it again, launches the game again after a crash or hang as `run` does, and records them. For a plan expected to take over 10 minutes, pass a larger `--timeout` and use `run_in_background: true`, then end the turn until the completion notification arrives.
   - **5** (DevTools didn't start; the script stops the game): usually a dependency mod isn't installed for that version. The launch installs the user's own mods by itself, so it is one from the Workshop. Fix that only if it is a missing install, not code, then rerun.
   - **6** (a game for this project is already running): do no more runs, and go to section 3 with the question whether to stop that game. Only if the user agrees, stop it with `scripts/run_tests.sh --stop <version>`.
   - **7** (another mod's game was still running after 4 minutes; nothing was started or recorded): start the same run again with `--wait 3600` and `run_in_background: true`, then end the turn until the completion notification arrives. Don't stop the other game.
2. `full_suite.sh run all unit`, listed first if the mod has a `<ModName>.UnitTests` project, runs the tests that need no game, on every supported version, with `scripts/run_unit_tests.sh` (`docs/running-tests.md`, "Unit tests without the game"). Use the same `timeout: 600000`. The exit codes above don't apply to it: it exits with 0 if they passed and 1 if a build or test failed. It can't be waited for; if it times out, run it again.
3. `full_suite.sh run <version> smoke`, listed for each supported version before 1.6, checks with `scripts/smoke.sh` that the mod loads and a map runs without errors (`docs/running-tests.md`, "Smoke runs on 1.3 to 1.5"). Use the same `timeout: 600000`. The exit codes are those of `smoke.sh`: a run that times out (124) has ended and is recorded as failed, so it can't be waited for.
4. Each launch replaces the logs in `.savedatafolder/<version>/` (`.savedatafolder/smoke/<version>/` for a smoke run), so when a run that starts the game ends, the script copies them (`Test.log` or `SmokeTest.log`, `Player.log`, the child logs of a plan, the build and launcher logs) to `.savedatafolder/bump-check-full-suite-logs/<version>-<run>/<date and time>/` (`<version>-several` for a launch with several runs), and prints that folder as `Logs of this run:`. It keeps the newest 5 copies of each run. Read a failure's stack frames in the copy. If the game crashed or hung in one of several runs and was launched again, the logs of the launches before the last one are in `earlier-launches/<number>/` in that folder.
5. A failed run: read the failure, and continue with the remaining commands so the user gets the whole picture. If the game crashes or hangs in one of several runs, `run` and `wait` record that run as failed (`run didn't finish`), and launch the game again by themselves for the runs that hadn't started. Other runs with `run didn't finish` or without a result, such as those printed as `Not started:` because another mod's game took its turn: run `plan` again once and do those, leaving out the run that was going when the game exited.

A test plan that can't run on a version (it loads a mod that doesn't support that version, or isn't installed for it) is not a failure for you to decide away: continue with the remaining runs, and put the question whether to skip it in the report. Only with the user's agreement, record it with `full_suite.sh skip <version> plan:<Name> "<reason>"`.

## 3. Finish

- `full_suite.sh status` shows the table. If every run passed (or was skipped with the user's agreement), `full_suite.sh finish` writes `.full_suite`.
- Otherwise don't write the marker. Report each failed run: version, run, the failing tests and their messages, the folder with its logs, and whether a failure looks like a real regression or environmental (missing mod install, launch problem).

The final report goes to the main agent, which has seen none of the runs and passes it on to the user. It contains the result table, whether `.full_suite` is written or why not, the failed runs as described above, and each question for the user with the command to run if they agree. Don't create or `touch` `.full_suite` by any other means.
