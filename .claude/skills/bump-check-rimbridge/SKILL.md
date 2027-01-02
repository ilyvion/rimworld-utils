---
name: bump-check-rimbridge
disable-model-invocation: true
description: "Release check for a RimWorld mod: verify in a live game, through GABS/RimBridge, the changes since the last release that unit tests can't check (UI, defs, textures, translations, integrations), and write the .rimbridge_run marker that bump_version.sh requires. Problems go to RR.md, and the next run rechecks only their fixes. Use when asked to run /bump-check-rimbridge, the RimBridge or in-game release check, or to check unreleased changes in game before a release."
model: sonnet
effort: high
---

# Release check: in-game verification of unreleased changes

`bump_version.sh` refuses to release without a `.rimbridge_run` file in the mod's root. This skill earns it: each change since the last release that unit tests can't check, seen working in a live game. `${CLAUDE_SKILL_DIR}/rimbridge.sh`, `rimbridge.sh` below, gathers the changes and writes the files below. Run it by its full path. It works on the mod whose `.claude/skills` link it is called through. If it says that `rimworld-utils` isn't a mod, put `--mod <the mod's root>` before the command. Run all other commands from the mod's root.

The marker records a fingerprint of the mod's files (except documentation, `Source/*.BridgeTools` and the tools' tests in `Source/*.BridgeTools.Tests` and `Source/*.BridgeTools.UnitTests`); `bump_version.sh` asks for confirmation if they changed after the check. **Don't fix what you find as part of this skill**; report it.

The check goes in rounds until everything passes:

| File in the mod's root | Written when | Content |
| --- | --- | --- |
| `.rimbridge_run` | everything passed | the final report, and which files it is about; satisfies `bump_version.sh` |
| `.rimbridge_run_partial` | only some things passed | the report so far, and which files it is about |
| `RR.md` | problems were found | one entry per problem, for the user to have fixed |

The user has the entries in `RR.md` fixed and starts this skill again. It then checks only the fixes, not everything that already passed. The same goes for changes made after everything passed: until the release, a new round checks only what changed since the last one.

**Start with `rimbridge.sh context`.** Its `Mode:` line says which round this is: with `full`, continue with section 1; with `recheck`, with section 1b. If the user asks for a complete check, run `rimbridge.sh context --full` and continue with section 1.

## 1. Work out what to check (full)

1. `rimbridge.sh context` has printed the last release tag, the CHANGELOG's Unreleased section, the commits since the tag, and the changed files grouped by whether they need an in-game check. Before launching the game, read the diff (`git diff <tag> -- <file>`) of every changed file it lists as needing an in-game check: the diff shows which controls, states and conditions a change has, which the changelog entry leaves out.
2. Write a checklist to a file in the session's scratchpad directory, one item per user-visible change, each with what to do in game and what should be seen. An item covers the whole change: a new button's click and any dialog it opens, not only that it's drawn. Update the file as items are checked, and work from it. Unreleased CHANGELOG entries are the backbone; commits and changed files catch what the changelog leaves out. An item needs an in-game check when its effect is something a player sees or does that a unit test doesn't assert:
   - Windows, tabs, gizmos, float menus, tooltips, alerts, letters, messages, mod settings: drawn correctly (position and margins that fit the surroundings, no overlap or clipping, translated text, no missing-key strings) and responding to input.
   - Defs, XML patches, textures, sounds, translations: loaded without errors, and showing as intended where the player meets them.
   - Integrations with other mods: whenever that mod is installed (find it with the `find-rimworld-mod` skill), enabled or not; section 2 covers enabling it.
3. Leave out what the test suite covers (find the test with `rg` in `Source/*Tests`): list such items as covered by tests. Pure refactors, performance changes with no visible effect, and test-only changes need no check.
4. Each note under "Notes for this check" is an item of its own, also if item 3 would leave it out: agents wrote these with `scripts/bump_check_note.sh` for what the changelog, commits and diff don't show, such as what a test can't tell. Never list one as covered by tests. A note marked `checked` was seen working in an earlier round; in a full check, check it again. If a note no longer applies, since what it is about was removed, say so in the report, and delete it with `scripts/bump_check_note.sh remove <ID>`.
5. One item is always on the list: the game reaches the main menu and loads a colony with no errors or warnings from this mod in the log.

## 1b. Work out what to check (recheck)

`context` has printed the report of the recorded check and the files changed since it. Read `RR.md`, if there is one, and the diffs of the changed files, and write a checklist to the scratchpad with only these items:

1. **Each entry in `RR.md` marked `✅`** (fixed): the steps that showed the problem, on every version it was seen on, and what the fix's diff affects around it (the other states, rows or inputs the changed code handles). An entry marked `❌` was declined by the user, and one marked `⌚` deferred: don't check it, and report it as accepted. An unmarked entry still counts as a problem, unless the diff shows a fix for it; then check it like a `✅` one.
2. **Each item the report lists as blocked**, if what blocked it may be gone.
3. **Changes that no `RR.md` entry explains**, such as a feature added since: whatever section 1, items 2 and 3, would put on the list for them. They have never been checked.
4. **Each note that `context` lists**, as in section 1, item 4: it was added since, or wasn't seen working. For one that the report lists as a problem or as blocked, items 1 and 2 say whether to check it.

Everything else the report lists as OK or covered by tests stays so; don't check it again. If nothing is marked, nothing changed and no note is new, tell the user that there is nothing to recheck, and stop. If `RR.md` is missing and the report lists problems, use the problems in the report.

The launch for these items also shows whether the game starts without errors or warnings from this mod in the log; loading a colony is needed only if an item is.

## 1c. Plan the calls

Everything a call returns stays in the context and is read again with every later request, so many small steps cost far more than one call that does them all. Do this before launching the game, in a recheck too:

1. Write below each item of the checklist which calls it takes, and how often: per window, menu, UI scale, state and version.
2. Look for a tool that does several of them at once: `rg -n -A6 '\[Tool\(' Source/*.BridgeTools` in this mod and in `../ilyvion.Laboratory`, and the "Shared tools" section of `docs/bridge-tools.md` in rimworld-utils.
3. Don't repeat a sequence by hand ten times or more, such as opening a window, taking a screenshot and closing it again. Replace it with the first of these that can do it:
   - **An existing tool** that does it in fewer calls, such as `laboratory/capture_windows` for pictures of several windows, or `laboratory/capture_at_scales` for one at several UI scales.
   - **`rimbridge/run_lua`** for a fixed sequence of built-in tools, with `includeStepResults: false`, since its report otherwise repeats the result of every step. It takes only a small part of Lua: try a short script with `rimbridge/compile_lua` before reading the long `rimbridge/get_lua_reference`.
   - **A companion tool** (section 2, item 9) for anything that compares, measures or has to find something out on the way. It takes all windows, scales or states as arguments, and returns only what the check needs, such as which ones differ.

## 2. Check in game

**Keep going until every item on the checklist is checked or blocked** (section 3 defines blocked). Don't stop to report progress, offer to continue, or ask about the marker while an item that can be checked is left.

1. Enable the installed mods the checklist needs, without asking: with the game stopped, run `scripts/restore_config.sh <version>`, which puts the instance's own mod list back if a killed test launch left another one. If it exits with 1, a game or launch of this mod is still running: change nothing until that has ended. Then copy `.savedatafolder/<version>/Config/ModsConfig.xml` to the scratchpad, and add their package IDs in lowercase, dependencies first and before the mod under test. After the last launch, with the game stopped, restore the copy.
2. Invoke the `run` skill with the Skill tool, then launch and connect as the `run` skill's "Prerequisites", "Launching", "Waiting for the game to be ready" and "Attention items" sections say. For the `gameId`, `games_list`, then `games_show` to confirm the entry's `target` is this repository's `scripts/gabs-launch.sh`; don't assume it equals the directory name.
3. Version: CLAUDE.md, "Live game checks", says which versions to check. Versions before 1.6 are never checked in game; problems there are fixed when players report them. Leave what only affects them off the checklist, and mention it in the report as 'Not checked (before 1.6)'; it isn't a blocked item, and needs no question to the user.
4. Get a colony: load a save from `.savedatafolder/<version>/Saves/` if one suits, otherwise start a new game through the bridge's tools (`games_tool_names` with a `query` such as `game`, `debug` or `colony`). Don't delete or overwrite saves you didn't create. Start the name of every save you make with `BumpCheck-`, including copies that you edit and commitment mode saves: section 3's commands delete saves with that prefix, and no others.
5. For each item: drive the game to it (debug actions to spawn things or advance time, UI targets to open windows and click), take a picture and look at it, and read the log (`rimbridge/list_logs`) for errors and warnings since the last check. Record for each item what you did and what you saw. Judge the result by the thing itself (the setting's value, the control in the screenshot), not by an indirect sign such as a screenshot's file size.
   - For a window or float menu, first choose one of these, which save a picture with only that window, so it needs no crop ("Shared tools" in `docs/bridge-tools.md` in rimworld-utils has their arguments):
     - `laboratory/capture_windows` opens, captures and closes each of several windows that can be made without arguments. It can also tell whether a window looks different when another one is drawn before it.
     - `laboratory/capture_at_scales` captures the window or float menu that is already open and on top, at the current UI scale or at each of several.
   - For everything else, such as the map, the HUD, or a window together with what surrounds it, use `rimworld/take_screenshot` and crop it.
   - An image you Read stays in the context for the rest of the session, and costs about as much as the largest tool replies. Read only the part the check needs: crop a screenshot to the region being checked (`magick <in> -crop WxH+X+Y <out>` into the scratchpad), and downscale it (`-resize 50%`) when only an element's presence or text is checked.
   - Read each crop on its own; don't combine screenshots into a montage. Don't read the same image twice: write down what you saw the first time.
6. When something expected doesn't show up, find out why before moving on. If the cause can't be found, the item is a **problem**, even if it works in another save.
7. For each UI element that is new or moved since the last release, judge its placement, not just its presence:
   - Check the margin on all four sides, its alignment with neighbouring elements, and its size next to similar controls. Measure these from the element rectangles in `rimworld/get_ui_layout`. Read a crop close enough to see the spacing only for what the rectangles can't show, such as clipped or overlapping text.
   - Compare it with the same or a similar element elsewhere in the mod, or in vanilla UI. An element shared by several tabs or windows is checked in each of them, since what surrounds it differs.
   - An element that touches its neighbour, is misaligned, or is spaced differently from its counterparts without an evident reason is a **problem**, even if it works.
8. Follow the run skill's UI advice: scope `rimworld/get_ui_layout` to one surface, re-capture it before each click after the UI changed, and check a tool's schema with `games_tool_detail` before guessing parameters.
9. When the built-in tools can't do or show what an item needs, or section 1c calls for it, use companion tools (`docs/bridge-tools.md` in rimworld-utils):
   - Add a tool to the mod's own companion project, `Source/<Mod>.BridgeTools`, that does the specific thing the item needs (opens the window, sets the state, reports the result), creating the project if it doesn't exist. Read `docs/bridge-tools.md` first and follow it; the `add-bridge-tools` skill can only be started by the user. If a tool would be useful to every mod, add it to Laboratory's companion project instead.
   - `laboratory/click_screen_point` ("Shared tools" in `docs/bridge-tools.md`) is for a one-off click that no other tool can make, or when the click itself is what's being checked. Don't drive a check with a series of them: each needs a screenshot or layout to aim and another to see the effect, which costs many tokens.
   - Never write a temporary helper mod or patch the mod under test for a check.
   - Adding a companion tool isn't fixing a problem, so it's allowed in this skill. Name the tools you added in the report, and don't commit them. Files in `Source/*.BridgeTools`, `Source/*.BridgeTools.Tests` and `Source/*.BridgeTools.UnitTests` don't count for the markers. Other files do, such as the solution for a new project: if you changed any, say in the report that this makes `.full_suite` outdated.
10. Stop the game following the `run` skill's "Stopping" section, unless you are about to ask the user to look at something in it.

11. Before you repeat something by hand that the plan didn't have, go back to section 1c, item 3. `rimbridge.sh usage` shows what the calls of this check have cost so far, also those from before the context was compacted. Look at it after each version.

## 3. Finish

Every item is one of: **OK** (seen working), **problem** (seen not working or badly placed, or errors in the log), **covered by tests** (name the test), or **blocked** (with what blocks it).

An item is **blocked** only when something you can't change prevents the check: a mod that isn't installed, 1.6 or 1.7 with no instance set up, or a state that neither the bridge's tools, debug actions nor a companion tool (section 2, item 9) can produce, after trying. Needing another launch, a disabled mod, more setup or more time doesn't block an item, and neither does it being minor. Go through the checklist file before finishing: if any item is neither done nor blocked, go back to section 2.

**Costly steps:** run `rimbridge.sh usage` before writing the report. For what it lists as costly, add one item for each sequence of steps that those calls were part of: `- Costly: <what you did, and how often>: <what would do it in one call>`. Name the tool, its arguments and what it returns, and whether it belongs in this mod's companion project or in the Laboratory's, for every mod. If nothing could replace a step, say why. Name a tool that you added for it as well. In a recheck, take over the recorded items whose tool doesn't exist yet. `finish` and `partial` refuse a report without such an item when there were costly steps.

**Notes:** name the note's ID in its report line (`- OK: note 3: …`). When a note is OK, or the user says that they checked it themselves and it works, run `scripts/bump_check_note.sh checked <ID>`. Leave the others unmarked, also when the user has the marker written anyway: they stay for the next release. A note that says that only the user can check it is blocked by that, unless it can be checked after all.

The report always covers the whole release: after a recheck, take over the lines of the recorded report for what you didn't check again, and replace those for what you did.

- Any **problem**: write it to `RR.md` (section 4), then record the round with `rimbridge.sh partial`. Report each problem to the user: what you did, what you expected, what you saw (screenshot path), and log lines.
- Any **blocked** item and no problems: ask the user whether to write the marker anyway, naming each blocked item and what blocks it, without recommending an answer. If they say no, use `rimbridge.sh partial`.
- Otherwise, or with the user's go-ahead, write the marker with `rimbridge.sh finish`.

Run them with the game stopped. Both also delete the `BumpCheck-` saves on every version, except those named in an open entry of `RR.md` or in a `- Problem:` or `- Blocked:` item of the report. So if the next round needs a save to see a problem or to check a blocked item, give its full name there.

Both commands read the report from stdin, and each removes the other's file:

```bash
${CLAUDE_SKILL_DIR}/rimbridge.sh partial <<'EOF'
Checked on 1.7, save <name>.
- OK: <change>: <what you did and saw>
- Covered by tests: <change> (<test class>)
- Problem: <RR id>: <change>: <versions it was seen on, and the steps that show it>
- Accepted: <RR id>: <problem the user declined to fix or deferred>
- Blocked: <change>: <what blocks it>
- Costly: <steps, and how often>: <the tool that would replace them, its arguments and its result>
EOF
```

The next round starts in a new session that knows only this report, `RR.md` and the diff, so give the steps for each problem, including the companion tools and their arguments.

Tell the user the report with its costly steps, which of the files is written, and, after `partial`, to start this skill again when the entries in `RR.md` are fixed. After `finish`, tell them that `RR.md` can be deleted if there is one; don't delete it yourself. Don't create or `touch` `.rimbridge_run` or `.rimbridge_run_partial` by any other means.

## 4. RR.md

One entry per problem, so that the `address-task` skill can work from it. `RR.md` is written with `~/.claude/scripts/report/report.py` (`REPORT` below), never with Write or Edit. Write the problems to a draft in the scratchpad:

```markdown
Problems found by the in-game release check (`bump-check-rimbridge`) of the unreleased <version> on <YYYY-MM-DD>.

## Findings

### NEW-1 [<category>] <the problem, as a player or modder meets it>

- **File:** [`<path>:<line>`](<path>#L<line>), `<member>`
- **Impact:** low, medium or high
- **Effort:** S, M or L
- **Changelog:** <see below>
- **Description:** <what happens, what should happen, the cause if known, and the versions it was seen on>
- **Evidence:** <the code or log lines>
- **Suggestion:** <how to fix it, what to test, and what to look at in game afterwards>
```

Then run `REPORT add RR.md <draft> --type release-check`. It gives the entries their `RR-NNN` IDs and prints them. If it reports problems, it wrote nothing: fix the draft and run it again. `[<category>]` is lowercase with hyphens, such as `ui-layout`, `wording` or `log`.

- **Changelog:** a problem in something that is itself new since the last release needs no entry of its own: say so, and quote the unreleased entry it belongs to. A problem that the last release also has needs one when its fix isn't already described there.
- In a recheck, add new problems the same way, with a draft that leaves out the line above `## Findings`. If a `✅` entry's problem is still there, remove its mark with `REPORT mark RR.md <ID> --open`, and add what you saw with `REPORT edit RR.md <ID> --field Description --append` (the text goes on stdin, in a `<<'EOF'` heredoc). Leave the other entries as they are.
- In a full check, start a new report when all entries of an existing `RR.md` are marked `✅` or `❌` (`REPORT list RR.md` lists the open ones and counts the deferred ones): delete the old file, then add. If some are open or deferred, keep the file, check the open ones too, and add to it.
