# Bespoke GABS tools (RimBridgeServer companions)

A mod can add its own GABS tools: a **companion** assembly, `<Mod>.BridgeTools.dll`, whose `[Tool]` methods RimBridgeServer registers next to its built-in `rimworld/*` and `rimbridge/*` tools. One companion call can set up a scenario, run the mod's code and return the state to check, in place of dozens of `click_ui_target`, `get_ui_layout` and debug-action calls.

Upstream reference (source checkout in `../Third-Party/RimBridgeServer`): `skills/rimbridge-companion-tools/references/companion-dll-guide.md`, `../Third-Party/RimBridgeServer/docs/architecture.md` ("Extension Strategy"), `Source/RimBridgeServer.Sdk/` (the SDK's whole API, small enough to read). Its deploy instructions (`RIMWORLD_MOD_DIR`, a global `BridgeTools` folder) don't apply to these projects; follow "Project setup" below.

## When to write one

- Verifying a feature in a live game takes many manual tool calls, or the same sequence repeats across sessions (spawning things, setting mod state, ticking, reading the result).
- `rimbridge.sh usage` of the `bump-check-rimbridge` skill lists the steps as costly after an in-game release check.
- The check needs the mod's internal state, which no built-in tool shows.

The `bridge-tools-opportunities` skill looks through a mod for such checks ahead of time and proposes tools; `add-bridge-tools` builds them.

Not for:

- Unit tests: those belong in one of the mod's test projects (`tests.md`, which says which one).
- A short sequence of built-in tools with no mod internals: `rimbridge/run_lua` (start with `rimbridge/get_lua_reference`) runs it in one call, without a build. Pass `includeStepResults: false`, since its report otherwise repeats the result of every step. It takes only a small part of Lua, so a tool is better for anything that compares or measures.

## Shared tools

`../ilyvion.Laboratory/Source/ilyvion.Laboratory.BridgeTools` holds tools that are useful for every mod. They are available in any game that has `ilyvion.laboratory` enabled in its `ModsConfig.xml` and a Debug build of it installed for the RimWorld version, which the launch takes care of.

- **`laboratory/click_screen_point`** (1.6 and 1.7): clicks a point on the screen, given as `x` and `y` in the coordinates of `screenRect` in `rimworld/get_ui_layout`, with `button` `left` (default), `right` or `middle`. It works in windows, the main menu and the HUD. It returns the window at the point and the windows the click opened and closed. `success` only means that the click was sent, so check its effect. On a screenshot, divide pixel positions by the UI scale. It doesn't drag or scroll, and doesn't toggle checkboxes, which read the physical mouse: use `rimworld/click_ui_target` with the checkbox's target from `rimworld/get_ui_layout` (it toggles the checkbox even when its result says `changed: false`).

  Use it only for one-off clicks that no other tool can make, or to check that a control responds to a click. Every click needs a screenshot or layout to aim and usually another to see the effect, which costs many tokens. For anything that takes several clicks or is repeated, prefer the built-in tools that act on a target or call the game directly, or write a companion tool that does the specific thing.

- **`laboratory/capture_windows`** (1.6 and 1.7): for each type name in `windowTypes`, opens a new window, saves a picture with only that window and closes it. It returns per window the `file`, its size in pixels, the `errors` logged meanwhile and the windows that cover it (`coveredBy`). It works for windows with a public constructor that needs no arguments.
    - With `beforeWindow`, the type name of a window to draw before each, it takes a second picture and compares the two, which shows what a window takes over from the one before, such as a font. `withBefore.differentPixels` is 0 if they are equal, and no picture has to be read then. Otherwise `area` has the differences and `file` the second picture. Animations and blinking cursors count as differences, and so does the other window showing through a window without a background.
    - `name` starts the files' names (default `capture`). A later call with the same names replaces the files.
    - A call captures for about 40 seconds and lists the rest in `notCaptured`.
- **`laboratory/capture_at_scales`** (1.6 and 1.7): saves a picture with only the topmost open window or float menu at each of the UI `scales`, and restores the scale. Without `scales`, it takes one picture at the current scale, which suits any window that another tool opened. With `windowType`, it opens a new window of that type at each scale and closes it. `columnFromLeft` or `columnFromRight`, in pixels from that edge of the picture, also returns the runs of the same color in that column, such as `#2A2B2C x 12`, which shows a gap in a border without reading the picture.
    - On 1.7, a window's last column or row of pixels can be partly covered at a scale such as 1.25, and then also shows what is behind the window. `blendedEdges` names these edges (`right`, `bottom`), also in `laboratory/capture_windows`. If it has `right`, check the border with `columnFromRight: 1` or `columnFromLeft: 0`.

  A mod's own tool can take a picture of the window it opened with `ctx.Tools.CallAsync("laboratory/capture_at_scales", new { })`. Laboratory's tools that open a sample float menu, searchable menu, graph, tab view or widgets do it with `capture: true`.

- **`laboratory/type_text`** (1.6 and 1.7): types `text` into whatever has the keyboard focus, then presses `key`, a `UnityEngine.KeyCode` such as `Return`, `Backspace` or `Escape`, `times` times (default 1). All three are optional. Something must have the focus first: click a text field with `laboratory/click_screen_point`. A line break in `text` presses Return, which can also accept a dialog. It doesn't hold keys down or press them together with Ctrl or Shift. `success` only means that the keys were sent, so check the effect. With an unknown key it returns an error and types nothing.
- **`laboratory/move_pointer`** (1.6 and 1.7): moves the pointer that the game sees to `x` and `y` without a click, to show hover effects and tooltips.
- **`laboratory/press_slider`** (1.6 and 1.7): presses a point, given as `x` and `y`, of one of the game's horizontal sliders, which moves its handle there. `laboratory/click_screen_point` doesn't move sliders.
- **`laboratory/resize_window`** (1.6 and 1.7): sets the `width` and `height` of the topmost open window whose type name, without namespace, is `windowType`.
- **`laboratory/click_screen_point_later`** (1.6 and 1.7): left clicks a point, given as `x` and `y`, two seconds after the call has returned. Use it for a button that closes the game, such as 'Quit to OS': clicked with `laboratory/click_screen_point`, it can leave 1.6 hanging on exit.

The project also has tools for checking Laboratory's own features. `games_tool_names` with `query: "laboratory/"` lists all of them; some are:

- `laboratory/show_update_notification`: shows a given Markdown text in the main menu's update notifications.
- `laboratory/empty_update_history`: opens the window with all updates as it looks when no mod has any.
- `laboratory/open_tab_view`: opens a window with a `TabView`, with a given number of tabs, tabs per row and selected tab.
- `laboratory/open_sample_graph`: opens a window with a `GraphRenderer` of two series and their target lines, with a given highest value, or without data.
- `laboratory/check_sample_versions`: runs the startup version check again with sample requirements that don't match, which opens the version warning unless it was turned off.
- `laboratory/start_sample_coroutines`: starts coroutines in the current game that wait for ticks, another coroutine or a predicate, and a paused one.

## How RimBridgeServer loads companions

- After RimWorld has loaded the normal mod assemblies, RimBridgeServer loads DLLs from `BridgeTools` folders: the game root's `BridgeTools/`, then a `BridgeTools/` folder inside each **active load folder** of each active mod (`<Mod>/1.7/BridgeTools/`). A loose DLL or a first-level bundle folder (`BridgeTools/<Name>/<Name>.dll`) both work.
- RimWorld itself loads only `Assemblies/` folders, so a companion is never loaded by a game without RimBridgeServer.
- `RimBridgeServer.Sdk` resolves to the copy RimBridgeServer ships; the companion only compiles against it.
- A companion's other references (the mod's own assembly, `ilyvion.Laboratory`) resolve to the already loaded mod assemblies.
- Companions are loaded once, at startup. A rebuilt companion takes effect only after the game restarts (`games_stop`, `games_start`).
- Problems loading or registering a companion show in `rimbridge/get_bridge_status` (`version`, `sdk`, `companions.diagnostics`) and as `[RimBridge]` warnings in `Player.log`.

## Project setup

The companion is one more project in the mod's solution, built like the test project: Debug builds only, output inside the version folder, so `build.sh` installs it with the mod and it never ships.

1. **`Source/<Mod>.BridgeTools/<Mod>.BridgeTools.csproj`**. `Directory.Build.props` gives it the same target framework, RimWorld references, global usings, Laboratory reference and analyzers as the mod:

    ```xml
    <Project Sdk="Microsoft.NET.Sdk">
        <PropertyGroup>
            <RootNamespace><Mod>.BridgeTools</RootNamespace>
            <AssemblyName><Mod>.BridgeTools</AssemblyName>
            <OutputPath>../../$(RimWorldVersion)/BridgeTools</OutputPath>
            <GenerateDependencyFile>false</GenerateDependencyFile>
            <!-- CA2007: continuations must resume on RimBridgeServer's main-thread context. CA1062: only RimBridgeServer calls the tools; it injects IRimBridgeContext, and an exception only fails the call. -->
            <NoWarn>$(NoWarn);CA2007;CA1062</NoWarn>
        </PropertyGroup>
        <ItemGroup>
            <ProjectReference Include="..\<Mod>\<Mod>.csproj">
                <Private>false</Private>
            </ProjectReference>
            <PackageReference Include="RimBridgeServer.Sdk" Version="2.0.0" PrivateAssets="all" ExcludeAssets="runtime" />
        </ItemGroup>
    </Project>
    ```

    `ExcludeAssets="runtime"` keeps `RimBridgeServer.Sdk.dll` out of the output. The output holds `<Mod>.BridgeTools.dll`, `.pdb` and `.xml`, and no copy of the mod's DLL.

2. **The solution**: add the project by hand and turned off for Release, as [tests.md](tests.md), "The in-game test project", describes for the test project. Release builds, which CI releases from, then skip it. Check with a Release build of the solution that `<version>/BridgeTools` isn't recreated.

3. **`.gitignore`**: add `/*/BridgeTools/`, so the built DLL is never committed.

4. **`InternalsVisibleTo`** (optional): to call the mod's `internal` members, add `[assembly: InternalsVisibleTo("<Mod>.BridgeTools")]` next to the mod's existing one for its test project.

5. **Tests of the tools' own code** (optional) go in projects of their own, which don't count for the release markers, so that adding or changing such a test doesn't make a release check outdated: `Source/<Mod>.BridgeTools.UnitTests` for what runs without the game, and `Source/<Mod>.BridgeTools.Tests` for the rest. They are set up like the mod's other test projects ([tests.md](tests.md)), and the same scripts run them. Test runs don't load the companion assembly, so they compile the tool files that they test through `<Compile Include="..\<Mod>.BridgeTools\<File>.cs" Link="<File>.cs" />`. Keep these files free of `RimBridgeServer.Sdk`. `../ilyvion.Laboratory` has both projects.

Nothing else changes: `LoadFolders.xml` already lists `<version>` (or the default folders apply), and `build.sh` copies the whole `<version>` folder.

The mod has a `<version>/BridgeTools` folder for each version it was built for. Which versions to check with GABS: CLAUDE.md, "Live game checks".

Verified: this layout builds with 0 warnings for 1.7 (`net10.0`) and 1.6 (`net481`) against `Common.props`, and RimBridgeServer discovers the companion in `<Mods folder>/<Mod>/1.7/BridgeTools/` in a live game.

## Writing tools

```csharp
using RimBridgeServer.Sdk;

namespace MyMod.BridgeTools;

/// <summary>GABS tools for testing MyMod.</summary>
public sealed class MyModBridgeTools
{
    /// <summary>Spawns a widget next to a colonist, ticks, and reports its state.</summary>
    [Tool(
        "mymod/widget_scenario",
        Description = "Spawn a widget next to a colonist. Step ticks. Report the widget state.",
        ResultDescription = "Returns success, the widget state before and after, and the tick result."
    )]
    public static async Task<object> WidgetScenario(
        IRimBridgeContext ctx,
        CancellationToken cancellationToken,
        [ToolParameter(Description = "Ticks to step after spawning.")] int ticks = 60
    )
    {
        var map = Find.CurrentMap;
        if (map == null)
        {
            return new { success = false, message = "No map is loaded." };
        }
        var pawn = map.mapPawns.FreeColonistsSpawned.FirstOrDefault();
        if (pawn == null)
        {
            return new { success = false, message = "The map has no spawned colonist." };
        }

        var widget = (Building_Widget)GenSpawn.Spawn(MyModDefOf.Widget, pawn.Position + IntVec3.East, map);
        var before = widget.Describe();

        var tick = await ctx.Game.StepTicksAsync(ticks, cancellationToken: cancellationToken);

        return new
        {
            success = tick.Success,
            widget = widget.ThingID,
            before,
            after = widget.Describe(),
            tick,
        };
    }
}
```

### Discovery

- The class is public, non-static and non-abstract (discovery skips static classes, even for static methods). Tool methods are public: static, or instance methods on a class with a public parameterless constructor.
- Tool ids are global: prefix them with the mod (`mymod/...`). A duplicate id is rejected at registration and reported in `companions.diagnostics`.
- Constructors and static initializers do nothing with RimBridgeServer: registration is still in progress when they run.
- `IRimBridgeContext` and `CancellationToken` parameters are injected and left out of the tool's schema. Every other parameter is a tool argument: primitives, strings, enums (passed as names, case-insensitive), and lists and dictionaries passed as JSON.
    - Declare a list as `List<object>` and a dictionary as `Dictionary<string, object>`, and convert the elements in the tool, such as with `Convert.ToString(item, CultureInfo.InvariantCulture)` or `Convert.ToSingle(…)`. RimBridgeServer 2.3.0, which runs on 1.6, converts no other list, array, dictionary or class: a call that passes one, such as a `string[]`, fails with "Object must implement IConvertible." `CaptureTools` in Laboratory is an example.
    - RimBridgeServer 2.8.0 on 1.7 converts them all, so a call that works there doesn't show that it works on 1.6. Only a tool for 1.7 alone can take arrays, typed lists and classes.
- Write `Description` in short sentences, one idea each; it's what an agent reads in `games_tool_detail`.

### Threading

The tool method runs on the main thread, and code after each `await` resumes on the main thread, through RimBridgeServer's synchronization context. So:

- Read and change game state directly; `ctx.MainThread.InvokeAsync` is only needed from a thread you started yourself.
- Never `ConfigureAwait(false)`: the code after it would run on a thread-pool thread (hence the `CA2007` suppression above).
- Don't block (`.Result`, `.Wait()`, `Thread.Sleep`): it stops the frame loop the awaited work needs. Wait with `ctx.Game`.

### Game time (`ctx.Game`)

- `StepTicksAsync(ticks)`: pauses, then advances exactly that many ticks. Deterministic; the usual choice.
- `RunForTicksAsync(ticks)`: runs the game at normal speed for that many ticks, then pauses.
- `RunUntilAsync(() => condition)`: runs until the predicate is true or the timeout passes.
- `NextFrameAsync()`, `FramesAsync(n)`: wait for frames without ticking, e.g. for a window to open and draw.

The first three take an options object (`RimBridgeTickOptions`, `RimBridgeRunTicksOptions`, `RimBridgeWaitOptions`) whose `TimeoutMs` defaults to 10 s: raise it for long runs. Check the result's `Success` and `Status`.

### Calling other tools (`ctx.Tools`)

Built-in tools are callable from a companion, with full (unpaged) results:

```csharp
var load = await ctx.Tools.CallAsync(
    "rimworld/start_debug_game_ready",
    new { },
    cancellationToken: cancellationToken
);
if (!load.Succeeded())
{
    return new { success = false, stage = "start", error = load.Error };
}
var shot = await ctx.Tools.CallAsync(
    "rimworld/screenshot_cell_rect",
    new { fileName = "mymod-widget", x = 100, z = 100, paddingCells = 2 },
    cancellationToken: cancellationToken
);
var path = shot.TryReadResult<string>(out var p, "path") ? p : null;
```

- Look up a tool's arguments with `games_tool_detail` or `../Third-Party/RimBridgeServer/docs/tool-reference.md` before calling it.
- `Succeeded()`, `PayloadSuccess()`, `ReadResult<T>(path...)` and `TryReadResult<T>(out value, path...)` read results without reflection.
- `rimworld/load_game_ready` (a save) and `rimworld/start_debug_game_ready` (a new dev colony) wait for the game to be ready themselves.
- `ctx.Tools.Get` throws for an unknown tool; `Exists` checks.

Calling the game's or the mod's code directly is usually shorter and faster than a built-in tool; use the built-in tools for what they do that code can't easily do: loading games, screenshots, UI input.

### Results

- Return plain data: anonymous objects, DTOs, strings, numbers, lists. Never a game object (`Pawn`, `Thing`, `Map`); return its `ThingID`, label, position or the fields the check needs.
- Include `success` and, on failure, a `message` saying which step failed and why. Keep results small: the result is the agent's context.
- For a suite of checks with screenshots, return an `RimBridgeEvidenceManifest` (`RimBridgeEvidence.CreateManifest`, `ToolSucceeded`, `Complete`; see the upstream guide) instead of a home-made format.
- A thrown exception fails the call with `capability.failed` and the exception's message.

### Timeouts

A companion tool call times out after 60 s (`capability.timed_out`), and the `CancellationToken` is cancelled; pass it on to every awaited call. Calls through `ctx.Tools.CallAsync` take `new RimBridgeToolCallOptions { TimeoutMs = ... }`. Keep a single tool under a minute; split longer work into several tools.

## Using the tools

1. Launch as in the `run` skill. The game must have `brrainz.rimbridgeserver` enabled in `.savedatafolder/<version>/Config/ModsConfig.xml`.
2. `games_tool_names` with `query: "<mod prefix>"` lists the companion's tools; `games_tool_detail` shows the schema built from the `[ToolParameter]` attributes.
3. Call it with `games_call_tool`.
4. If it's missing: `rimbridge/get_bridge_status`, `companions.diagnostics`; check that `<Mods folder>/<Mod>/1.7/BridgeTools/<Mod>.BridgeTools.dll` exists (a Release build or `SKIP_BUILD` leaves it out).
5. After changing the companion or the mod: `games_stop`, then `games_start` (which rebuilds).
