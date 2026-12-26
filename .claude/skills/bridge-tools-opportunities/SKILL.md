---
name: bridge-tools-opportunities
disable-model-invocation: true
description: "Find where a RimWorld mod would benefit from its own GABS tools (RimBridgeServer companion tools), before anyone hits a slow manual check, and produce a report of proposed tools. Research only: writes no code. Use when asked to find, plan or propose bespoke/custom GABS or RimBridge tools for a mod, or invoked as /bridge-tools-opportunities [--file <filename>]."
argument-hint: "[--file <filename>] [FOCUS...]"
---

# Find opportunities for bespoke GABS tools

The raw arguments are: $ARGUMENTS

If `--file <filename>` is present, the filename after it is `OUTPUT_FILE`; otherwise the report is only shown to the user. Anything else is `FOCUS`: a feature, area or change to concentrate on. Without it, cover the whole mod.

**This is a research task. Write no code and change no project file.** The only file written is `OUTPUT_FILE`.

## Background

Read `bridge-tools.md` first, all of it: what a companion tool can do, and when a tool is the wrong answer. It sits in the shared directory next to `CLAUDE.md`; find that directory as described at the top of `CLAUDE.md`.

A tool earns its place when an agent checking the mod in a live game would otherwise spend many GABS calls or much game time getting there. It replaces the manual work with one call that sets up, acts and reports.

## 1. What exists

- The mod's projects under `Source/` (from the `.sln`), and the existing companion, `Source/<Mod>.BridgeTools`, if any: list its tools so you don't propose them again.
- The mod's tests (`Source/*.Tests`): what they assert needs no tool.
- The built-in tools: `../Third-Party/RimBridgeServer/docs/tool-reference.md` (headings: `rg -n '^### ' ...`). Don't propose what one built-in call already does.

## 2. What an in-game check of this mod involves

Walk through each player-facing feature: Defs and comps (`rg -l` under `Defs/`, `Common/Defs/`, `<version>/Defs/`), `ThingComp`/`MapComponent`/`GameComponent`/`WorldComponent` classes, Harmony patches, windows, tabs, gizmos, float menus, alerts, letters, mod settings, integrations with other mods. Use `CHANGELOG.md` for what the features are and which changed recently, and `git log --oneline` for bug fixes. For each, work out what an agent would have to do in a live game to see it work, using only built-in tools. Signs a tool would help:

- **Setup**: the feature needs a situation that takes many calls or isn't reachable with built-in tools: specific things or pawns spawned and configured, research done, a hediff, trait, skill level, faction relation, weather, season, a quest or an incident.
- **Time**: it shows only after many in-game hours or days, or on a rare random trigger the mod's code could fire directly.
- **Hidden state**: the result lives in the mod's own data (a comp's fields, a cache, a `MapComponent`'s lists) that no window shows, or shows only after many clicks.
- **Navigation**: reaching the window, tab or gizmo takes several clicks and layout lookups each time.
- **Repetition**: the same check is needed for each release (`bump-check-rimbridge`) or after each change in a feature that changes often.
- **Past bugs**: a feature fixed before, whose fix can only be seen in a live game.

## 3. Shape the proposals

- Prefer a few general tools that combine over one tool per feature: e.g. `<prefix>/describe_<thing>` (the mod's state for one thing or the map), `<prefix>/set_<state>` (put a thing, pawn or setting into a chosen state), `<prefix>/trigger_<event>` (run the mod's code path now), `<prefix>/open_<window>` (open it with chosen contents, ready for a screenshot).
- Read the code each proposal calls: the method, its signature, the fields it reports. Name them with file paths and line numbers. Don't guess from names.
- Name side effects that outlast the call: a changed mod setting is saved to the instance's config; spawned things stay in the game. Say how the tool restores or avoids them.
- Leave out what a unit or DevTools test could assert: list it at the end as a test candidate instead, in one line each.

## 4. Report

Show the report to the user. When `OUTPUT_FILE` is given, write it as a draft to the session's scratchpad directory with the Write tool, with the entries numbered `NEW-1`, `NEW-2`, … (`~/.claude/scripts/report/report.py format bridge-tools` prints the draft format), and run `~/.claude/scripts/report/report.py add OUTPUT_FILE <draft> --type bridge-tools`. It creates the report or adds to an existing one, and prints the final `BT-NNN` IDs. If it reports problems, it wrote nothing: fix the draft and run it again.

Open a new report with one line: implement an entry with `/add-bridge-tools <OUTPUT_FILE> <entry id>`. Put the entries under `## Proposed tools` in priority order, each titled with what the tool makes possible, with these fields:

- **Tool**: id (`<prefix>/<snake_case>`, one lowercase prefix for the mod), parameters with types and defaults, and the result's fields.
- **Replaces**: the manual sequence it replaces, as the built-in calls (and game time) it would take, with a rough count.
- **Serves**: the features, CHANGELOG entries or past fixes it checks.
- **Implementation**: the mod and game code it calls (file:line), the `ctx.Game` time step or built-in tools it needs, and any side effects and their handling.
- **Priority**: high (frequent or release checks, past bugs, large savings), medium, low.

Then, as plain lists, `## Test candidates` with those from step 3, and `## No tool needed` with the features that a built-in call or two already checks.

Be complete enough that an agent with no context can implement any one entry from it alone.
