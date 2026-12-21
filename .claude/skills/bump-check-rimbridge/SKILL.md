---
name: bump-check-rimbridge
description: "Release check for a RimWorld mod: verify in a live game, through GABS/RimBridge, the changes since the last release that unit tests can't check (UI, defs, textures, translations, integrations), and write the .rimbridge_run marker that bump_version.sh requires. Use when asked to run /bump-check-rimbridge, the RimBridge or in-game release check, or to check unreleased changes in game before a release."
model: sonnet
effort: medium
---

# Release check: in-game verification of unreleased changes

`bump_version.sh` refuses to release without a `.rimbridge_run` file in the mod's root. This skill earns it: each change since the last release that unit tests can't check, seen working in a live game. `rimbridge.sh` (next to this file, reachable from the mod as `.claude/skills/bump-check-rimbridge/rimbridge.sh`) gathers the changes and writes the marker. Run it from the mod's repository root.

The marker records a fingerprint of the mod's files (documentation excluded); `bump_version.sh` asks for confirmation if they changed after the check. **Don't fix what you find as part of this skill**; report it.

## 1. Work out what to check

1. `rimbridge.sh context` prints the last release tag, the CHANGELOG's Unreleased section, the commits since the tag, and the changed files grouped by whether they need an in-game check. Read the diffs you need with `git diff <tag> -- <file>`.
2. Build a checklist, one item per user-visible change. Unreleased CHANGELOG entries are the backbone; commits and changed files catch what the changelog leaves out. An item needs an in-game check when its effect is something a player sees or does that a unit test doesn't assert:
   - Windows, tabs, gizmos, float menus, tooltips, alerts, letters, messages, mod settings: drawn correctly (position and margins that fit the surroundings, no overlap or clipping, translated text, no missing-key strings) and responding to input.
   - Defs, XML patches, textures, sounds, translations: loaded without errors, and showing as intended where the player meets them.
   - Integrations with other mods: only if that mod is installed and enabled for the instance; otherwise list the item as not checkable.
3. Leave out what the test suite covers (find the test with `rg` in `Source/*.Tests`): list such items as covered by tests. Pure refactors, performance changes with no visible effect, and test-only changes need no check.
4. One item is always on the list: the game reaches the main menu and loads a colony with no errors or warnings from this mod in the log.

## 2. Check in game

1. Invoke the `run` skill with the Skill tool, then launch and connect by following its "Prerequisites", "Launching", "Waiting for the game to be ready" and "Attention items" sections. For the `gameId`, `games_list`, then `games_show` to confirm the entry's `workingDir` is this repository; don't assume it equals the directory name.
2. Version: check on the latest version in About.xml's `supportedVersions` that has a GABS launch (`rimworldVersion` launch input). Also check an older version when a change has code specific to it (`#if v1_6`, a version load folder).
3. Get a colony: load a save from `.savedatafolder/<version>/Saves/` if one suits, otherwise start a new game through the bridge's tools (`games_tool_names` with a `query` such as `game`, `debug` or `colony`). Don't delete or overwrite saves you didn't create.
4. For each item: drive the game to it (debug actions to spawn things or advance time, UI targets to open windows and click), take a screenshot (`rimworld/take_screenshot`) and look at it, and read the log (`rimbridge/list_logs`) for errors and warnings since the last check. Record for each item what you did and what you saw.
5. For each UI element that is new or moved since the last release, judge its placement, not just its presence. In a screenshot close enough to see the spacing (clip it to the window or tab):
   - Check the margin on all four sides, its alignment with neighbouring elements, and its size next to similar controls.
   - Compare it with the same or a similar element elsewhere in the mod, or in vanilla UI. An element shared by several tabs or windows is checked in each of them, since what surrounds it differs.
   - An element that touches its neighbour, is misaligned, or is spaced differently from its counterparts without an evident reason is a **problem**, even if it works.
6. Follow the run skill's UI advice: scope `rimworld/get_ui_layout` to one surface, re-capture it before each click after the UI changed, and check a tool's schema with `games_tool_detail` before guessing parameters.
7. Stop the game following the run skill's "Stopping" section, unless you are about to ask the user to look at something in it.

## 3. Finish

Every item is one of: **OK** (seen working), **problem** (seen not working or badly placed, or errors in the log), **covered by tests**, or **not checked** (with the reason).

- Any **problem**: don't write the marker. Report each problem: what you did, what you expected, what you saw (screenshot path), and log lines.
- Any **not checked** item and no problems: ask the user whether to write the marker anyway.
- Otherwise, or with the user's go-ahead, write the marker with the report on stdin:

  ```bash
  .claude/skills/bump-check-rimbridge/rimbridge.sh finish <<'EOF'
  Checked on 1.7, save <name>.
  - OK: <change>: <what you did and saw>
  - Covered by tests: <change> (<test class>)
  - Not checked: <change>: <reason>
  EOF
  ```

Tell the user the report, and that `.rimbridge_run` is written or why not. Don't create or `touch` `.rimbridge_run` by any other means.
