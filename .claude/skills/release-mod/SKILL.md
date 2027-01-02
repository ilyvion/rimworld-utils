---
name: release-mod
disable-model-invocation: true
description: "Release a RimWorld mod: check that it is ready, run both release checks, make the version commit and signed tag after the user's approval, push them, and follow the release workflow until the mod is on GitHub and the Steam Workshop. Use when asked to run /release-mod."
argument-hint: "[<version>|--major] [ADDITIONAL-INSTRUCTIONS...]"
---

# Release a mod

The raw arguments, if any, are: $ARGUMENTS

A leading version, such as `1.0.0` or `1.2.0-beta.1`, is the one to release, and `--major` means that the release has breaking changes. Without either, the changelog decides the version. Anything else is additional instructions.

`docs/release.md` in rimworld-utils describes the process: what each check is for, how to pass it anyway, and what the release workflow does. Read it first. `${CLAUDE_SKILL_DIR}/release.sh`, `release.sh` below, does the mechanical steps. Run it by its full path, with the Bash tool's `timeout: 600000`. It works on the mod whose `.claude/skills` link it is called through. If it says that `rimworld-utils` isn't a mod, put `--mod <the mod's root>` before the command.

- The user approves the release once, in step 3. **Before that, don't commit, tag or push anything.** The approval covers exactly what the question names.
- **Don't fix problems in the mod as part of this skill.** Do the checks that are left, report all the problems together, and end. Once they are fixed, the user types `/release-mod` again, and only what isn't done is repeated.
- **The user has to be there for a push**: it needs a touch of their hardware key. Only push right after they have answered a question, with nothing slow in between.
- An option that skips or overrides a check (`--skip-…`, `--allow-…`, `--yes`), and a marker made by hand, need the user's decision about that check. Ask with AskUserQuestion, and say what the check found. The two options that step 4 adds are the exception.

## 1. Prepare

`release.sh prepare [<version>|--major]` runs every check that doesn't need the release checks' markers. Go through its whole output:

- **Exit code 3**: an earlier release is tagged but not pushed. Show the user the tag and its commits, ask whether to push it, and if they agree, continue with that version from the push in step 4.
- **PROBLEM**: stops the release. Report every problem with what fixes it, and end. For one that the user can decide to pass, such as a version that the changelog doesn't call for, a Laboratory version that players may not have yet, or untracked files that can stay out of the release (`--allow-dirty`), ask instead, and name the files. If they accept it, run `prepare` again with the option.
- **NOTE**: decide whether the user needs to answer it now, as with commits marked as breaking changes, or whether it belongs in the question in step 3.
- **Failures of the network**, such as "The item couldn't be compared.": run it again once before you report them.

Read the changelog's Unreleased section, which is what the announcement in the output is made of, next to the listed commits. Say so if a change that players notice is missing from it, or if an entry describes something that isn't there.

The output ends with the version and the release command, which step 3 and step 4 use.

## 2. Run the release checks

`release.sh checks` shows the state of each marker, and for one that is `missing` or `stale`, the skill that makes it, with its model and effort. If all are `done` or `not required`, go to step 3.

**When an earlier round is recorded**, ask the user before repeating a check: a small change often isn't worth it. That is so when a marker is `stale`, or `missing` with a line about an earlier check or earlier runs. Show the changed files, what the last round found, and what a new one would do (`full_suite.sh plan` in the skill's folder lists the runs that are left; the in-game check looks only at what changed since its last round). For each check, offer to repeat it or to go on without it. Going on without a `stale` one means adding `--yes` to the release command, and without a `missing` one, running `touch <marker>`; do that only for a check that the user named.

Do each one that isn't done in a subagent, in the order listed. **Never run two at the same time**: both launch the game. Start the next only when the one before has given its final report, and not merely ended its turn to wait for a command.

- **Start it** with the Agent tool, `subagent_type: general-purpose`, and the `model` and `effort` that `release.sh checks` printed. The user has agreed to this way of running these two skills, which agents otherwise can't start; it applies only within `/release-mod`. The prompt says:
    - the mod's root, and that all commands run from there
    - to Read the skill's `SKILL.md` by the printed path and follow it to the end, with `${CLAUDE_SKILL_DIR}` standing for the folder it is in
    - that it can't ask the user anything: where the skill says to ask, it leaves that undone and puts the question in its report, with the command to run for each answer
    - that it commits nothing and fixes nothing in the mod
    - for `bump-check-rimbridge`: to launch the game with the launch input `hiddenWindow: true` every time, so that no window appears
    - to report everything that the skill says to tell the user, and whether the marker is written
    - for `bump-check-rimbridge`: that its section 1c, on planning the calls, applies to this run, and that the report has to list the costly steps with what would replace them
- **Questions in its report**: ask the user with AskUserQuestion, then continue the same subagent with SendMessage.
- **Costly steps** of the in-game check: show them to the user whenever you report how the check went, also when it found problems. `release.sh checks` prints them from the last report.
- **Problems**: go on with the next check all the same, then report the problems of both, name `RR.md` if there are entries in it, and end.
- **Files that the in-game check added**, such as companion tools: show the user what they are and ask whether to commit them. The release needs a clean working tree.

Then run `release.sh checks` again, and repeat this step for whatever isn't done, such as a marker that added files made stale. If a check doesn't write its marker although it reports no problem, report that and end.

## 3. Ask for approval

Run the release command with `--dry-run` added. It makes all the checks again, now with the markers and the Harmony check, and changes nothing. If it stops, handle that as a problem in step 1. With `--allow-dirty`, also check that `git status -s` lists no file that the user hasn't agreed to leave out.

If all of it passes, show the user, in this order:

1. the mod, and the old and new version
2. the changelog's entries, as they will be announced
3. what changes on the Workshop item (version tags, description, preview image), or that a pre-release only goes to GitHub
4. how the release checks went: what they covered, what was blocked, accepted or not repeated, notes that stay for the next release, and the in-game check's costly steps with the tools that would replace them
5. everything that is open: the NOTEs, and options that skip a check

Then ask with AskUserQuestion whether to release it. Name what a yes does: the version commit and signed tag, pushing the branch with all its unpushed commits and the tag, and pushing the wiki's unpushed commits if it has any. Say that the pushes follow within a minute and need their key, once for the mod and once for the wiki, and that GitHub then publishes the mod on GitHub, the Workshop and Discord. On anything but a clear yes, change nothing and end.

## 4. Release

1. Run the release command with `--skip-refs-check --skip-harmony-check` added: the dry run just made these slow checks, and the user is waiting to touch their key. If a file of the mod changed since the dry run, go back to step 3 instead. If it fails, it undoes its changes. When signing failed because the key needs a passphrase, ask the user to type `! <release command>`, and continue once the tag exists.
2. Right after it, `release.sh push <version>` pushes the branch with the version's tag, and then the wiki. If the key wasn't touched in time, ask whether the user is ready, and run it again when they say so. If GitHub rejects the push, nothing was published: report why, and don't force it.
3. `release.sh watch <version>` waits for the release workflow and shows its result. On exit code 2, run it again.

If the workflow fails, read the log's end that it prints, and `docs/release.md`, "If it fails". Report which steps were done, so that the user knows whether the mod is already on GitHub or Steam, and what the cause seems to be. Ask before you run any job again: `gh run rerun <ID> --failed`, or without `--failed` after a fix in `rimworld-utils`' workflow files.

## 5. Report

Say that the version is released, with the links that `release.sh watch` printed, and list the warnings and notices in the workflow's annotations that need something done. Then list what is left: notes for the next release (`scripts/bump_check_note.sh list`), an `RR.md` that can be deleted, and anything the user put off. Name the tools that the in-game check proposed for its costly steps and that aren't recorded anywhere, and offer to add them to the `OPPORTUNITIES.md` of the mod they belong in, since the release deletes the check's report. For ilyvion's Laboratory, also say when the 24 hours are over that mods which require the new version should wait.
