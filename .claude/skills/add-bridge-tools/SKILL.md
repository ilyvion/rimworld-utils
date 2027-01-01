---
name: add-bridge-tools
disable-model-invocation: true
description: "Add bespoke GABS tools to a RimWorld mod: a Debug-only <Mod>.BridgeTools companion project whose [Tool] methods RimBridgeServer registers, so one games_call_tool call can set up a scenario, run the mod's code and report the state to check. Creates the project if it doesn't exist, then writes or extends the requested tools and checks them in a live game. Use when asked to add, write or extend custom/bespoke GABS or RimBridge tools or commands for a mod, to implement entries of a bridge-tools-opportunities report, or when verifying a feature in game would otherwise take many manual GABS calls."
argument-hint: "[<REPORT-FILE> <ENTRY-ID...>] [WHAT-THE-TOOLS-SHOULD-DO...]"
---

# Adding bespoke GABS tools to a mod

The tools to write: $ARGUMENTS

If the first argument names an existing file, it's a report from the `bridge-tools-opportunities` skill, and the next arguments are entry ids in it (`BT-3`). Read the report's opening lines and those entries only (`~/.claude/scripts/report/report.py show <file> BT-3 …` prints both), and build what they describe; the rest of the arguments are extra instructions. When an entry's tool works in game, mark it with `~/.claude/scripts/report/report.py mark <file> <ID> --done`.

Read `docs/bridge-tools.md` first, all of it. It sits in the shared directory that the top of `CLAUDE.md` names.

Ask the user (AskUserQuestion) when what a tool should do is unclear; don't guess. Do not commit unless told to.

## 1. Preconditions

- The mod uses the shared tooling: `Directory.Build.props` imports `../rimworld-utils/Common.props`.
- The mod supports 1.7 (`About/About.xml` `<supportedVersions>`). Without it, tell the user `/update-rimworld-version 1.7` comes first.
- If no tools were named, ask what they should check. Good tools replace a manual sequence: spawn or set up, run the mod's code, tick, report.

## 2. Project (skip if `Source/<Mod>.BridgeTools` exists)

Follow `docs/bridge-tools.md`, "Project setup": the `.csproj`, the `.sln` entry without `Release|Any CPU.Build.0`, `/*/BridgeTools/` in `.gitignore`, and `InternalsVisibleTo` if the tools need internals.

## 3. Tools

- One class, `<Mod>BridgeTools`, in `Source/<Mod>.BridgeTools/`; split into more files when it grows.
- Tool ids: `<modprefix>/<snake_case_name>`, the prefix lowercase and the same for every tool of the mod.
- Follow `docs/bridge-tools.md`, "Writing tools": threading, `ctx.Game` for time, plain-data results with `success` and `message`.
- Prefer calling the mod's and the game's code directly over calling built-in tools.

## 4. Build

`OBJ_DIR=obj/agent scripts/build.sh 1.7`: 0 warnings, 0 errors, and `1.7/BridgeTools/<Mod>.BridgeTools.dll` exists. Then run `scripts/update_headers.py --apply --update-missing --if-used`, which adds the filename and copyright lines to new `.cs` files if the mod uses them, and `csharpier format` the files you touched. The first can also correct old headers in other files; mention those in the report. Check the release split: delete `1.7/BridgeTools`, and `OBJ_DIR=obj/agent scripts/build.sh --release 1.7` must not recreate it. Rebuild without `--release` afterwards.

## 5. Check the tools in game

This skill's task includes a live game run; CLAUDE.md's rule to launch a live game only when asked to doesn't apply to it.

1. Invoke the `run` skill with the Skill tool, then launch as it says (`brrainz.rimbridgeserver` enabled in the instance's `ModsConfig.xml`).
2. `games_tool_names` with the mod prefix lists each new tool; `games_tool_detail` shows the expected parameters.
3. Call each tool in the situation it's for (a loaded colony from `rimworld/start_debug_game_ready`, or a save), and check its result against what the game shows.
4. Fix and relaunch (`games_stop`, `games_start`) until each tool does what it says. Stop the game when done, as the `run` skill says.

## 6. Report

List each tool with its id, parameters and what it returns, and anything that didn't work.
