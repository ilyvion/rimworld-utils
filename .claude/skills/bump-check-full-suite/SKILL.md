---
name: bump-check-full-suite
description: "Release check for a RimWorld mod: run its full test suite (unfiltered suite plus every DevTools test plan) on every supported test version (1.6, 1.7) under GABS, and write the .full_suite marker that bump_version.sh requires once all of it passes. Use when asked to run /bump-check-full-suite, the full-suite release check, or the full test suite before a release."
---

# Release check: full test suite

`bump_version.sh` refuses to release without a `.full_suite` file in the mod's root. This skill earns it: every test run the release needs, passed on the current code. `full_suite.sh` (next to this file, reachable from the mod as `.claude/skills/bump-check-full-suite/full_suite.sh`) lists the runs, waits for each, records its result and writes the marker. Run it from the mod's repository root.

Results are tied to a fingerprint of the mod's files (documentation excluded), so don't change code during the check: any change makes every recorded result count as not run. **Don't fix failures as part of this skill**; report them.

## 1. Prepare

1. Read rimworld-utils' `gabs.md` (`../rimworld-utils/gabs.md` from a mod) for the project's framework only (`grep -n '^## '`): DevTools projects read "Waiting for the run" and "Running the tests with DevTools"; RimTest Redux projects read "Waiting for the run", "Before launching" and "Running the tests".
2. `full_suite.sh plan` prints the framework, the versions, each run's `games_start` arguments and `wait` command, and results recorded so far. Runs already `passed` on the current code needn't be repeated. If it says the mod has no test project, stop: `bump_version.sh` doesn't require the marker then.
3. Find the project's GABS `gameId`: `games_list`, then `games_show` on the likely entry to confirm its `workingDir` is this repository. Don't assume it equals the directory name. If no entry matches, stop and tell the user.
4. `games_status`: if the game is running, ask the user before stopping it.

## 2. Run every run, one at a time

For each run `plan` lists, in order:

1. `games_start` with the printed `launchInputs` (replace `<game-id>`). An `exited during start` error can be a run that ended quickly; the wait tells.
2. `full_suite.sh wait <version> <run>` with the Bash tool in the foreground, `timeout: 600000`. It runs `.vscode/wait_for_test_runner.sh`, prints its output and records `passed` or `failed`. Its exit codes are wait_for_test_runner.sh's (gabs.md's table); on top of that:
   - **124** (timed out): check `games_status`, then run the same `wait` again. For a plan expected to take over 10 minutes, use `--timeout` and `run_in_background: true` as gabs.md describes.
   - **5** (DevTools didn't start): stop the game with `games_stop`. Usually a dependency mod isn't installed for that version; `OBJ_DIR=obj/agent .vscode/build_all.sh` in that mod installs every version. Fix that only if it is a missing install, not code, then rerun.
   - **RimTest Redux** leaves the game running after the run: stop it (the `run` skill's "Stopping" section) before the next `games_start`.
3. A failed run: read the failure, and continue with the remaining runs so the user gets the whole picture.

A test plan that can't run on a version (it loads a mod that doesn't support that version, or isn't installed for it) is not a failure for you to decide away: ask the user, and only with their agreement record it with `full_suite.sh skip <version> plan:<Name> "<reason>"`.

## 3. Finish

- `full_suite.sh status` shows the table. If every run passed (or was skipped with the user's agreement), `full_suite.sh finish` writes `.full_suite`.
- Otherwise don't write the marker. Report each failed run: version, run, the failing tests and their messages, and whether a failure looks like a real regression or environmental (missing mod install, launch problem).

Tell the user the result table, and that `.full_suite` is written or why not. Don't create or `touch` `.full_suite` by any other means.
