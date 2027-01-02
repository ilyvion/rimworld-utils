---
name: run
description: "Launch and drive this RimWorld mod project in a live game session via GABS/RimBridgeServer for AI-driven verification, screenshots, mod inspection, and debug-action testing. Use when asked to run, start, or screenshot the game, or to confirm a change works in the real game."
allowed-tools: mcp__gabs__games_connect
---

# Running a RimWorld mod project via GABS

**Stop — if the only goal here is running the unit test suite (not driving/inspecting a live game session), don't use this skill.** Follow `CLAUDE.md`'s "Running the test suite" section instead, which runs the tests with `scripts/run_tests.sh`. This skill is for launching and driving the game itself via GABS.

This project is driven through **GABS** (a local MCP server) bridging to **RimBridgeServer** (the in-game GABP bridge), not by launching the game directly. This is a separate path from the project's VS Code F5 debug launch configs (`.vscode/launch.json`). The GABS entry's launcher is `gabs-launch.sh`, which runs `scripts/build.sh <version>` itself before launching, so `games_start` always launches against a freshly built mod folder — no separate build step needed.

## Prerequisites

- The GABS tools (`mcp__gabs__*`) are deferred — load them first with `ToolSearch`, e.g. `select:mcp__gabs__games_list,mcp__gabs__games_status,mcp__gabs__games_start,mcp__gabs__games_connect,mcp__gabs__games_stop,mcp__gabs__games_get_attention,mcp__gabs__games_ack_attention,mcp__gabs__games_tool_names,mcp__gabs__games_tool_detail,mcp__gabs__games_call_tool`.
- Find the project's GABS `gameId` with `games_list`, then confirm it with `games_show`: its `target` must be this repository's `scripts/gabs-launch.sh`. A `gameId` is often the directory name but not always: a mod's `.vscode/gabs.json` can set another.
- If no entry has that `target`, or it lacks a launch input that you need, run `scripts/gabs_entry.py --apply` from the mod's root, which adds or updates the mod's entry, and tell the user. Don't use `gabs games add`, which is interactive, or edit the config by hand. A running GABS server uses a new entry at once, except in `games_tool_detail`, which answers that the game isn't found until the server is restarted.
- There's no guarantee `brrainz.rimbridgeserver` itself is enabled in the target instance. Since this skill is for driving an actual GABP bridge session (not just launching and quitting), first confirm that `.savedatafolder/<version>/Config/ModsConfig.xml` in the project root lists `brrainz.rimbridgeserver` under `<activeMods>`. With the game stopped, run `scripts/restore_config.sh <version>` before reading or editing that file: otherwise, the launch replaces a mod list that a killed test launch left there, with any edits to it. This applies to DevTools projects too, although they need no test-framework mod there.

## Launching

1. `games_status` with the project's `gameId` first, to see if it's already running.
   - `stopped` → call `games_start`. The launch input `hiddenWindow: true` keeps the game's window from showing and the game from playing sound, which the log mentions as a missing audio device; screenshots, clicks and all other tools work the same. Use it when the user, or the skill or prompt that you follow, asks for a hidden window.
   - `running-disconnected` → call `games_connect` (don't restart the game).
   - `running` with tools available → already good to go.

   Only one game that agents started can run at a time, whichever mod it is for. If the game stops right after `games_start`, look at `.savedatafolder/<version>/launch-build.log`: if it says that another game is running, run `scripts/wait_for_game.sh`, which waits up to 4 minutes (`--wait SECONDS`) for that game to exit, then call `games_start` again. If it gives up (exit code 7), tell the user which mod's game is running; don't stop it.
2. The GABP connection sometimes drops once, early in startup, right after `games_start` reports success (`games_call_tool` fails with "GABP client connection closed"). This is expected — just call `games_connect` again once; no need to restart the game or treat it as a failure.

   `games_connect` is for this skill only: don't use it outside a session this skill drives. If it's unavailable (a `deny` rule in the user's settings removes it), check `games_status` again after a few seconds instead, since GABS keeps connecting in the background after `games_start`; if the bridge still isn't connected, tell the user.
3. Confirm the tool surface came through with `games_tool_names` (brief=true) — expect on the order of 100+ `rimbridge/*`/`rimworld/*` tools once connected.

## Waiting for the game to be ready

There is no dedicated "wait for main menu" tool. `rimbridge/wait_for_game_loaded`'s readiness targets (`gameData`, `mapData`, `currentMap`, `playable`, `visual`) all require an **actual loaded save/game** — they time out with `"blockingReason":"No current game is loaded."` if the game is only sitting at the main menu, which is a normal/expected ready state for most verification tasks.

Instead:
- Poll `rimbridge/get_bridge_status` until `state.longEventPending == false` and the log stream no longer advances across polls (`latestLogSequence` stable). Then `state.programState == "Entry"` means the main menu, and `state.hasCurrentGame == true` / `state.playable == true` a loaded colony.
- `programState` is `"Entry"` during startup loading too, so it doesn't show by itself that the game is at the main menu. This matters when the game was started with `--rimbridge-early-start` (1.7), which connects the bridge while the game loads. Most tools then answer with `loading: true` and refuse until loading ends.
- Optionally confirm visually with `rimworld/take_screenshot`.

## Attention items

`games_call_tool` may be blocked by a pending attention item (`games_get_attention`/`games_ack_attention`). A recurring **benign** one on startup: repeated `Cannot create FMOD::Sound instance for clip ""` errors (empty audio clip path) — safe to acknowledge without further investigation. Other items, including ones tagged `severity: "fatal"`, should be read and judged on their own merits each time — check the surrounding `rimbridge/list_logs` output for whether startup completed normally afterward before assuming it's safe to dismiss; don't blanket-acknowledge everything.

## Driving the game

Use `games_tool_names` (with a `query` filter, e.g. `"mod"`, `"screenshot"`, `"debug"`) to discover relevant tools, `games_tool_detail` to inspect a specific tool's schema, then `games_call_tool` to invoke it. The mod may have its own tools (`Source/<Mod>.BridgeTools`, listed under the mod's prefix); prefer them. Don't write a temporary helper mod for what no tool can do; add a companion tool that does that specific thing, as `docs/bridge-tools.md` describes. For a one-off click that no other tool can make, there is `laboratory/click_screen_point` (`docs/bridge-tools.md`, "Shared tools"). When a check takes many manual calls, tell the user the `add-bridge-tools` skill can turn it into one tool (`docs/bridge-tools.md`). Large results (e.g. `rimworld/list_mods` with hundreds of installed mods) can exceed the context budget — a saved-to-file overflow includes a `jq`-based extraction hint; use it rather than dumping the whole payload.

Leave out `outputDirectory` when calling `rimworld/take_screenshot`: the file then goes to `.savedatafolder/<version>/Screenshots`. The game runs in Flatpak with a `/tmp` of its own, which is `/run/user/1000/.flatpak/com.valvesoftware.Steam/tmp` on the host, so a file it writes to a `/tmp` path isn't at that path outside the game. The `clipX`/`clipY`/`clipWidth`/`clipHeight` arguments work on 1.7 only; on 1.6, crop the file with `magick`. On 1.6, give each screenshot a new `fileName`: with the name of an existing file, the tool can report success with the old picture.

RimBridgeServer's 1.6 build ships a library that loses tool calls with non-ASCII arguments. `gabs-launch.sh` replaces it with a fixed one (`scripts/fix_rimbridge.py`). Only if `launch-build.log` says "Could not fix RimBridgeServer's Lib.GAB", use only ASCII characters in a tool's arguments on 1.6.

## Investigating a UI/layout bug efficiently

- **Don't speculate from a screenshot for long before touching the live game.** Static analysis of GUI layout math (Rects, scrollview content-height caching, one-frame lag between `EventType.Layout`/`Repaint`) is a rabbit hole — RimWorld's IMGUI layout is stateful enough that many plausible-looking theories turn out not to reproduce. If GABS is available and the bug is visual, prefer reproducing it live over reasoning about it from code for more than a couple of minutes.
- **`rimworld/get_ui_layout` responses are large** (every element in the window, recursively) and get expensive fast across many calls. Scope `surfaceId` to the specific window/dialog/float-menu you need (e.g. `window:<id>:<Type>`), not a broad default, and avoid re-fetching the full window layout when only one element's rect or the scrollview's `scroll` block changed.
- **UI element target IDs from `get_ui_layout` go stale the moment ANY window opens/closes** (a float menu appearing, a dialog closing) — even though the ID _looks_ like it should still refer to the same on-screen row. Re-capture layout immediately before every `click_ui_target` call that follows an intervening UI change; reusing an older capture's target ID silently clicks whatever now occupies that coordinate instead of erroring, which can burn several calls before the mistake is visible (e.g. adding a modifier to the wrong task because a stale row index pointed at a different row after the task list re-sorted/re-rendered).
- **Check a tool's schema with `games_tool_detail` before guessing parameter names** (e.g. `rimworld/scroll_ui_target` takes `targetX`/`targetY`, not `offsetX`/`offsetY`) — a failed call plus the follow-up correct one costs more than one detail lookup.
- **Reproduce with the smallest change that can trigger the bug** before building out a full realistic scenario. For a scrollview-bottom-padding bug, the fix was verifiable by adding just enough tasks to overflow the default window height and scrolling to the bottom — there was no need to replicate the exact task set/values from the original screenshot.
- **A rebuild+restart cycle to verify a one-line fix is expensive** (`games_stop` → `games_start` → `games_connect` → `rimworld/load_game` → `wait_for_game_loaded`, then re-driving the UI back to the same test state, since in-memory task list edits aren't persisted unless you explicitly save). Before restarting, consider whether it is truly necessary; if a restart is unavoidable, keep the pre-fix repro steps minimal so replaying them post-fix is cheap.

## Checking for hard-coded texts and tight layouts

Run `scripts/lang_pseudo.sh on <version>` before `games_start`. The mod's translated texts then have accents, are about 40% longer and stand between « and »; the script's header says what other texts mean. Look for the mod's texts in plain English, and for texts that are cut off or overlap. After stopping the game, run `scripts/lang_pseudo.sh off <version>`.

## Clipboard

On 1.7, `gabs-launch.sh` starts the game with X11 instead of Wayland, so that buttons that copy to the clipboard also work when a tool clicks them. Wayland only lets a program write to the clipboard after real mouse or keyboard input. The clipboard is the user's own: a tool that reads it must only return text that the check itself put there.

The user's own launches (VS Code, Steam) use Wayland on a Wayland desktop. A problem that only they see can be specific to it.

## Stopping

Stop the game as soon as the session no longer needs it: other mods' test runs and live sessions wait until it has exited.

**Do not call `games_stop`/`games_kill` while RimWorld is still loading** (defs/mods still initializing) — it handles a stop signal badly mid-load and can hang or crash instead of exiting cleanly. Wait until the game has reached the main menu or a loaded game first (see "Waiting for the game to be ready" above).

GABS tracks only `gabs-launch.sh`'s process; on `games_stop`/`games_kill`, the script's signal trap kills the real game, which it finds by its unique `-savedatafolder=<repo>/.savedatafolder/<version>` argument. `games_stop` reporting `"stopped successfully"` doesn't prove the game exited (the executable is `RimWorldLinux` on 1.6 and earlier and `RimWorld` on 1.7). If in doubt, verify from the repository root (the `rg -v` drops the shell running the command, whose command line contains the pattern too):

```bash
pgrep -af -- "-savedatafolder=$PWD/.savedatafolder/" | rg -v pgrep
```

If the game is still running after `games_stop`/`games_kill`, escalate manually as a last resort: `pkill -f -- "-savedatafolder=$PWD/.savedatafolder/<version>"`, then with `-9` if it survives.
