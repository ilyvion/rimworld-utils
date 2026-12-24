---
name: bump-check-rimbridge
disable-model-invocation: true
description: "Release check for a RimWorld mod: verify in a live game, through GABS/RimBridge, the changes since the last release that unit tests can't check (UI, defs, textures, translations, integrations), and write the .rimbridge_run marker that bump_version.sh requires. Use when asked to run /bump-check-rimbridge, the RimBridge or in-game release check, or to check unreleased changes in game before a release."
model: sonnet
effort: high
---

# Release check: in-game verification of unreleased changes

`bump_version.sh` refuses to release without a `.rimbridge_run` file in the mod's root. This skill earns it: each change since the last release that unit tests can't check, seen working in a live game. `rimbridge.sh` (next to this file, reachable from the mod as `.claude/skills/bump-check-rimbridge/rimbridge.sh`) gathers the changes and writes the marker. Run it from the mod's repository root.

The marker records a fingerprint of the mod's files (documentation excluded); `bump_version.sh` asks for confirmation if they changed after the check. **Don't fix what you find as part of this skill**; report it.

## 1. Work out what to check

1. `rimbridge.sh context` prints the last release tag, the CHANGELOG's Unreleased section, the commits since the tag, and the changed files grouped by whether they need an in-game check. Before launching the game, read the diff (`git diff <tag> -- <file>`) of every changed file it lists as needing an in-game check: the diff shows which controls, states and conditions a change has, which the changelog entry leaves out.
2. Write a checklist to a file in the session's scratchpad directory, one item per user-visible change, each with what to do in game and what should be seen. An item covers the whole change: a new button's click and any dialog it opens, not only that it's drawn. Update the file as items are checked, and work from it. Unreleased CHANGELOG entries are the backbone; commits and changed files catch what the changelog leaves out. An item needs an in-game check when its effect is something a player sees or does that a unit test doesn't assert:
   - Windows, tabs, gizmos, float menus, tooltips, alerts, letters, messages, mod settings: drawn correctly (position and margins that fit the surroundings, no overlap or clipping, translated text, no missing-key strings) and responding to input.
   - Defs, XML patches, textures, sounds, translations: loaded without errors, and showing as intended where the player meets them.
   - Integrations with other mods: whenever that mod is installed (find it with the `find-rimworld-mod` skill), enabled or not; section 2 covers enabling it.
3. Leave out what the test suite covers (find the test with `rg` in `Source/*.Tests`): list such items as covered by tests. Pure refactors, performance changes with no visible effect, and test-only changes need no check.
4. One item is always on the list: the game reaches the main menu and loads a colony with no errors or warnings from this mod in the log.

## 2. Check in game

**Keep going until every item on the checklist is checked or blocked** (section 3 defines blocked). Don't stop to report progress, offer to continue, or ask about the marker while an item that can be checked is left.

1. Enable the installed mods the checklist needs, without asking: with the game stopped, copy `.savedatafolder/<version>/Config/ModsConfig.xml` to the scratchpad, then add their package IDs in lowercase, dependencies first and before the mod under test. After the last launch, with the game stopped, restore the copy.
2. Invoke the `run` skill with the Skill tool, then launch and connect by following its "Prerequisites", "Launching", "Waiting for the game to be ready" and "Attention items" sections. For the `gameId`, `games_list`, then `games_show` to confirm the entry's `workingDir` is this repository; don't assume it equals the directory name.
3. Version: check on the latest version in About.xml's `supportedVersions` that has a GABS launch (`rimworldVersion` launch input). Also check an older version when a change has code specific to it (`#if v1_6`, a version load folder).
4. Get a colony: load a save from `.savedatafolder/<version>/Saves/` if one suits, otherwise start a new game through the bridge's tools (`games_tool_names` with a `query` such as `game`, `debug` or `colony`). Don't delete or overwrite saves you didn't create.
5. For each item: drive the game to it (debug actions to spawn things or advance time, UI targets to open windows and click), take a screenshot (`rimworld/take_screenshot`) and look at it, and read the log (`rimbridge/list_logs`) for errors and warnings since the last check. Record for each item what you did and what you saw. Judge the result by the thing itself (the setting's value, the control in the screenshot), not by an indirect sign such as a screenshot's file size.
   - An image you Read stays in the context for the rest of the session, and costs about as much as the largest tool replies. Read only the part the check needs: crop the screenshot to the window or region being checked (`magick <in> -crop WxH+X+Y <out>` into the scratchpad), and downscale it (`-resize 50%`) when only an element's presence or text is checked.
   - Read each crop on its own; don't combine screenshots into a montage. Don't read the same image twice: write down what you saw the first time.
6. When something expected doesn't show up, find out why before moving on. If the cause can't be found, the item is a **problem**, even if it works in another save.
7. For each UI element that is new or moved since the last release, judge its placement, not just its presence:
   - Check the margin on all four sides, its alignment with neighbouring elements, and its size next to similar controls. Measure these from the element rectangles in `rimworld/get_ui_layout`. Read a crop close enough to see the spacing only for what the rectangles can't show, such as clipped or overlapping text.
   - Compare it with the same or a similar element elsewhere in the mod, or in vanilla UI. An element shared by several tabs or windows is checked in each of them, since what surrounds it differs.
   - An element that touches its neighbour, is misaligned, or is spaced differently from its counterparts without an evident reason is a **problem**, even if it works.
8. Follow the run skill's UI advice: scope `rimworld/get_ui_layout` to one surface, re-capture it before each click after the UI changed, and check a tool's schema with `games_tool_detail` before guessing parameters.
9. When the built-in tools can't do or show what an item needs, use companion tools (`bridge-tools.md` in rimworld-utils):
   - Add a tool to the mod's own companion project, `Source/<Mod>.BridgeTools`, that does the specific thing the item needs (opens the window, sets the state, reports the result), creating the project if it doesn't exist. Read `bridge-tools.md` first and follow it; the `add-bridge-tools` skill can only be started by the user. If a tool would be useful to every mod, add it to Laboratory's companion project instead.
   - `laboratory/click_screen_point` ("Shared tools" in `bridge-tools.md`) is for a one-off click that no other tool can make, or when the click itself is what's being checked. Don't drive a check with a series of them: each needs a screenshot or layout to aim and another to see the effect, which costs many tokens.
   - Never write a temporary helper mod or patch the mod under test for a check.
   - Adding a companion tool isn't fixing a problem, so it's allowed in this skill. It does change the mod's files, which makes `.full_suite` outdated: say so in the report, with the tools you added. Don't commit them.
10. Stop the game following the run skill's "Stopping" section, unless you are about to ask the user to look at something in it.

## 3. Finish

Every item is one of: **OK** (seen working), **problem** (seen not working or badly placed, or errors in the log), **covered by tests** (name the test), or **blocked** (with what blocks it).

An item is **blocked** only when something you can't change prevents the check: a mod that isn't installed, a game version with no instance set up, or a state that neither the bridge's tools, debug actions nor a companion tool (section 2, item 9) can produce, after trying. Needing another launch, a disabled mod, more setup or more time doesn't block an item, and neither does it being minor. Go through the checklist file before finishing: if any item is neither done nor blocked, go back to section 2.

- Any **problem**: don't write the marker. Report each problem: what you did, what you expected, what you saw (screenshot path), and log lines.
- Any **blocked** item and no problems: ask the user whether to write the marker anyway, naming each blocked item and what blocks it, without recommending an answer.
- Otherwise, or with the user's go-ahead, write the marker with the report on stdin:

  ```bash
  .claude/skills/bump-check-rimbridge/rimbridge.sh finish <<'EOF'
  Checked on 1.7, save <name>.
  - OK: <change>: <what you did and saw>
  - Covered by tests: <change> (<test class>)
  - Blocked: <change>: <what blocks it>
  EOF
  ```

Tell the user the report, and that `.rimbridge_run` is written or why not. Don't create or `touch` `.rimbridge_run` by any other means.
