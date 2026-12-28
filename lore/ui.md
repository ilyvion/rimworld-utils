## A gizmo's action runs once for each selected thing: act on one thing, and don't loop over the selection
<!-- hint cs: \bnew Command_(Action|Toggle)\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** with several things selected, the action runs too many times for each of them.

**Do:** give the same command from `GetGizmos()` of each thing, with an action that handles only that thing. For an action that should run once for the whole selection, such as opening a window, set `alsoClickIfOtherInGroupClicked = false` on the command, and go through `Find.Selector.SelectedObjects` in the action.

**Why:** `GizmoGridDrawer.DrawGizmoGrid` draws commands as one if they have the same `Label`, `icon`, `hotKey` and `groupKey`, or the same `groupKeyIgnoreContent` other than -1. On a click, it calls `ProcessInput` on the drawn one and on every other enabled one for which the drawn one's `InheritInteractionsFrom` returns true, which by default returns `alsoClickIfOtherInGroupClicked` (default `true`).

## To know where a gizmo is drawn, repeat `DrawGizmoGrid`'s steps: sort, group, skip
<!-- hint cs,search: \bGizmoGridDrawer\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** an overlay or hit test on the command bar is off by some gizmos, or lands in empty cells.

**Do:** apply the steps of `Verse.GizmoGridDrawer.DrawGizmoGrid` to the raw list (`DesignationCategoryDef.ResolvedAllowedDesignators`, or a thing's `GetGizmos()`):

1. Sort by `Gizmo.Order`.
2. Group with `Gizmo.GroupsWith`. The first enabled gizmo represents its group, or the first if none is enabled. For a `Command_Toggle`, `activateIfAmbiguous` can select another one.
3. Skip those that aren't `Visible`.
4. If they need more than two rows, commands with `shrinkable` set are drawn small after the others.

Layout for the architect menu, whose designators are all 75 px wide: `GizmoSpacing` is `(5, 14)`, the right edge is `UI.screenWidth - 147`, and x starts at 210. Rows go from the bottom up, from y `(UI.screenHeight - 35) - 14 - 75`. Other commands can have another width (`Command.GetWidth`).

**Why:** the drawer's list `firstGizmos` is private, and cleared at the end of each `DrawGizmoGrid` call, so a postfix sees it empty. Patching `GizmoOnGUI` to record the rects needs a patch for every override.

## For a letter with buttons of its own, subclass `ChoiceLetter` and pass it to `ReceiveLetter`
<!-- hint cs: :\s*ChoiceLetter\b -->
<!-- hint search: ChoiceLetter -->

**Do:**

```csharp
public class ChoiceLetter_MyEvent : ChoiceLetter
{
    public int myEntityId;

    public override IEnumerable<DiaOption> Choices
    {
        get
        {
            if (ArchivedOnly)
            {
                yield return Option_Close;
                yield break;
            }
            yield return new DiaOption("MyMod.DoThing".Translate())
            {
                resolveTree = true,
                action = () =>
                {
                    // ...
                    Find.LetterStack.RemoveLetter(this);
                },
            };
            if (lookTargets.IsValid())
                yield return Option_JumpToLocationAndPostpone;
            yield return Option_Postpone;
        }
    }

    public override void ExposeData()
    {
        base.ExposeData();
        Scribe_Values.Look(ref myEntityId, "myEntityId");
    }
}
```

To send it:

```csharp
var letter = new ChoiceLetter_MyEvent
{
    def = LetterDefOf.NeutralEvent,
    ID = Find.UniqueIDsManager.GetNextLetterID(),
    Label = "MyMod.LetterLabel".Translate(),
    Text = "MyMod.LetterText".Translate(),
    lookTargets = new LookTargets(thing),
    myEntityId = id,
};
Find.LetterStack.ReceiveLetter(letter);
```

- Set `def` and `ID` yourself, or the letter isn't drawn. `relatedFaction` is optional.
- Call `RemoveLetter(this)` in each action. `resolveTree` closes only the dialog.
- Save what the buttons need, such as an ID to look up on a click.

**Why:** `LetterMaker.MakeLetter(def)` creates an instance of `def.letterClass`, so it makes your class only if a `LetterDef` of your own names it.

## Set `vanishIfMouseDistant = false` on a FloatMenu opened away from the cursor
<!-- hint cs,search: \bvanishIfMouseDistant\b -->

**Symptom:** a menu opened from code fades and closes within about half a second, without a click.

**Do:** set `floatMenu.vanishIfMouseDistant = false` before adding the menu to the `WindowStack`, or in a postfix on `FloatMenu.SetInitialSizeAndPosition` if you move it there. Leave it on for menus that open at the cursor.

**Why:** the default is `true`. `FloatMenu.UpdateBaseColor()` then fades the menu when the cursor is more than 95 px away from it, and calls `Close(doCloseSound: false)` and `Cancel()`.

## Convert a rect from a window to screen GUI space with `windowRect` and `Margin`, not `GUIToScreenPoint`
<!-- hint cs: \bGUI\.matrix\b|\bGUIToScreenPoint\b -->

**Symptom:** with a UI scale other than 1, outlines for the contents of windows are drawn at about half their position, while those for the main button bar or colonist bar are right.

**Do:** to record a rect in a patch on a `Widgets` method, and draw over it later from a postfix on `WindowStack.WindowStackOnGUI`:

```csharp
// <Publicize Include="Assembly-CSharp:Verse.Window.Margin" />
static Rect ToGlobal(Rect local)
{
    if (Find.WindowStack?.currentlyDrawnWindow is not { } window)
        return local; // not in a window, so already global
    return new Rect(
        local.x + window.windowRect.x + window.Margin,
        local.y + window.windowRect.y + window.Margin,
        local.width, local.height);
}
```

Close buttons are drawn outside the inner group, so their rects come out about 15 px (`Margin`) too far down and to the right.

**Why:** `Window.WindowOnGUI` calls `GUI.Window`, which resets `GUI.matrix` to identity in the callback. `GUIUtility.GUIToScreenPoint` therefore returns coordinates before scaling inside windows and screen pixels outside, and no single divisor fits both. `windowRect` is in scaled GUI space at every scale, and `Window.InnerWindowOnGUI` starts a group at `(Margin, Margin)` before `DoWindowContents`.

## `ChoiceLetter` is abstract: name a concrete class in a LetterDef's `<letterClass>`
<!-- hint defs: <letterClass> -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** creating the letter fails for a def that names `ChoiceLetter`.

**Do:** leave `<letterClass>` out for a letter without buttons of its own. The default is `StandardLetter`, which is a `ChoiceLetter`. Otherwise name a concrete class, such as `ChoiceLetter_RansomDemand`, `NewQuestLetter`, `DeathLetter` or your own. Yours needs its namespace: `MyMod.ChoiceLetter_MyEvent`.

**Why:** `LetterMaker.MakeLetter` creates an instance of the class. The name is resolved like in any field of type `Type`; see `defs.md`, "Write a mod's own types with their namespace in Def fields of type `Type` and in `Class`". `ChoiceLetter` is in `Verse`, so `RimWorld.ChoiceLetter` isn't found at all.

## A scroll view has a scroll bar when `viewRect.height > outRect.height`

**Do:** to scroll from code, patch `Widgets.BeginScrollView` with a prefix, compare the two heights, and change `ref scrollPosition`. The scroll bar follows the position.

**Why:** the bar is drawn inside the method, so its rect isn't known to a patch, and the mouse position says nothing about whether it is there.

## DiaOption's GUI method is `OptOnGUI`, not `DoGUI`, and its `text` has to be publicized
<!-- hint cs,search: \bOptOnGUI\b|\bDiaOption\b -->

**Symptom:** `Undefined target method for patch method ...` for a patch on `DiaOption.DoGUI`.

**Do:**

```csharp
// <Publicize Include="Assembly-CSharp:Verse.DiaOption.text" />
[HarmonyPatch(typeof(DiaOption), nameof(DiaOption.OptOnGUI))]
static class Patch_DiaOption
{
    static void Postfix(DiaOption __instance, Rect rect)
    {
        string label = __instance.text;
        // ...
    }
}
```

**Why:** `DoGUI` is on `FloatMenuOption`. `DiaOption`, which `Dialog_NodeTree` uses for letters and confirmations, has `public float OptOnGUI(Rect rect, bool active = true)`, and `text` is `protected`.

## Don't change state in a postfix on `DoWindowContents`: it runs several times per frame
<!-- hint cs: \[HarmonyPatch\([^\n]*\bDoWindowContents\b -->

**Symptom:** a position or counter drifts further each frame, such as a tooltip that ends up at the edge of the screen. The first frame looks right.

**Do:** change the state once per frame, or make the change repeatable:

- Do it in `GameComponent.GameComponentUpdate`, before OnGUI, and let the postfix only draw. This is the cleanest.
- Or compare `Time.frameCount` with the frame of the last change.
- Or compute the result from the unchanged source value each time, instead of adding to the last result.

**Why:** Unity calls OnGUI code once each for `EventType.Layout` and `EventType.Repaint`, and once for each mouse or key event.

## To add a window to the bottom button bar, wrap it in a small `MainTabWindow`
<!-- hint cs: :\s*MainTabWindow\b -->
<!-- checked: 1.6, 1.7 -->

**Do:** keep the real window a plain `Window`, so that it can be dragged, closed with its X, and opened from elsewhere:

1. Add a `MainButtonDef` with `<iconPath>`, `<order>`, `<validWithoutMap>true</validWithoutMap>`, `<minimized>True</minimized>` and `<tabWindowClass>` with the wrapper. An `<order>` of 480 to 490 puts it just before the menu (500); Factions has 90.
2. Write the wrapper, `MainTabWindow_X : MainTabWindow`, with a constructor without parameters. It passes `DoWindowContents` on to the real window.
3. In its constructor, set `doCloseX = true` and `draggable = true`. The base constructor sets `doCloseX` to `false`.
4. Override `RequestedTabSize` to return the real window's `InitialSize`, and `SetInitialSizeAndPosition` to center the window above the bar. The default anchors put a wide window against the left or right edge of the screen.

The icon's path is relative to `Textures/`. Use a folder of your own, such as `UI/YourMod/MainButtons/X`; vanilla's are in `UI/Buttons/MainButtons/`. The game scales the image, for example a white 128×128 silhouette, to fit the button.

**Why:** `MainButtonDef.TabWindow` creates the wrapper with `Activator.CreateInstance` and sets its `def`. A real window that inherits from `MainTabWindow` is tied to its button being open or closed.

**Unverified:** how a 128×128 icon looks in the button was not checked in the game.

## Keep a mod's saved state in a `GameComponent`, and name its static accessor `Instance`, not `Current`
<!-- hint cs: :\s*GameComponent\b -->

**Symptom:** `error CS1061: 'GameComponent_X' does not contain a definition for 'Game'`.

**Do:**

```csharp
public class GameComponent_X : GameComponent
{
    private List<MyDef> items = [];

    public GameComponent_X(Game game) { } // the game needs this constructor

    public static GameComponent_X? Instance => Current.Game?.GetComponent<GameComponent_X>();

    public override void ExposeData()
    {
        base.ExposeData();
        Scribe_Collections.Look(ref items, "myItems", LookMode.Def);
        if (Scribe.mode == LoadSaveMode.PostLoadInit)
            items ??= [];
    }
}
```

**Why:** in a class with a member named `Current`, `Current.Game` means that member, not `Verse.Current`.

## Catch and log exceptions in a postfix that reacts to a vanilla event

**Do:** if a mod only reacts to a change in the game, such as finished research, keep its errors from stopping the original's caller:

```csharp
[HarmonyPatch(typeof(ResearchManager), nameof(ResearchManager.FinishProject))]
static class Patch_FinishProject
{
    static void Postfix()
    {
        try
        {
            GameComponent_X.Instance?.StartNextProject();
        }
        catch (Exception ex)
        {
            Log.Error($"[MyMod] Could not start the next project: {ex}");
        }
    }
}
```

**Why:** an exception in a postfix goes on to the code that called the patched method, so a bug in the reaction can block the player's research for good.

## For panel content of variable height, draw in a group and check the remaining height before each block

**Symptom:** text is drawn over the footer or outside the panel at some UI scales, resolutions or languages.

**Do:** open a group with the body's rect, so that whatever passes its edge is clipped, and draw in coordinates that start at 0. Draw each block, dividers and labels included, only if it fits, so that a panel that is too short loses its content from the bottom up:

```csharp
// With ilyvion's Laboratory; the overload without 'in' needs 0.35.0
using var group = GUIScope.WidgetGroup(body);
float y = 0f;
if (y + portraitSize <= body.height)
{
    // draw the portrait
    y += portraitSize + gap;
}
if (y + nameHeight <= body.height)
{
    // draw the name
    y += nameHeight + gap;
}
```

Without the Laboratory, use `Widgets.BeginGroup(body)`, and `Widgets.EndGroup()` in a `finally`.

**Why:** without the group, one forgotten check is enough to draw outside the body.

## From 1.6, add right-click options with a `FloatMenuOptionProvider`, not a patch on `AddHumanlikeOrders`
<!-- hint cs,search: \b(AddHumanlikeOrders|FloatMenuMakerMap|FloatMenuOptionProvider)\b -->

**Do:** subclass it. No registration is needed:

```csharp
public class FloatMenuOptionProvider_Foo : FloatMenuOptionProvider
{
    protected override bool Drafted => true;
    protected override bool Undrafted => true;
    protected override bool Multiselect => false;
    protected override bool RequiresManipulation => true;

    protected override FloatMenuOption? GetSingleOptionFor(Thing clickedThing, FloatMenuContext context)
    {
        if (!AppliesTo(clickedThing))
            return null;
        var pawn = context.FirstSelectedPawn;
        var option = new FloatMenuOption("MyMod.DoFoo".Translate(), () =>
            pawn.jobs.TryTakeOrderedJob(JobMaker.MakeJob(MyDefOf.MyJob, clickedThing), JobTag.Misc));
        return FloatMenuUtility.DecoratePrioritizedTask(option, pawn, clickedThing);
    }
}
```

`DecoratePrioritizedTask` adds what vanilla orders do, such as queueing with Shift.

**Why:** `FloatMenuMakerMap.Init()` creates an instance of every concrete subclass. The providers also handle the checks for reach, reservation and manipulation.

## Open, close and find inspect tabs with `InspectPaneUtility` and `IInspectPane`
<!-- hint cs,search: \bInspectPaneUtility\b|\bIInspectPane\b -->

**Do:**

- Open a tab of the selected thing: `InspectPaneUtility.OpenTab(typeof(ITab_Pawn_Needs))`.
- Close the open tab without deselecting: `(MainButtonDefOf.Inspect.TabWindow as IInspectPane)?.CloseOpenTab()`.
- Check whether one is open: `(MainButtonDefOf.Inspect.TabWindow as IInspectPane)?.OpenTabType != null`.
- List them: `pane.CurTabs` (`IEnumerable<InspectTabBase>`, sometimes also an `IList`).

The classes are `ITab_Pawn_Health`, `ITab_Pawn_Needs`, `ITab_Pawn_Social`, `ITab_Pawn_Gear`, `ITab_Pawn_Log`, and `ITab_Pawn_Character` for the tab labelled 'Bio'.

To mark a tab, publicize `RimWorld.InspectPaneUtility.DoTabs` and patch it with a postfix. There is no public hook for a single tab, so repeat its layout: y is `pane.PaneTopY - 30f`, and x starts at `InspectPaneUtility.PaneWidthFor(pane) - 72f` and goes down by 72 for each tab in `pane.CurTabs`. Skip those that aren't `IsVisible` and those that are `Hidden`, or the rects shift. Each is 72×30, in screen coordinates, since `ExtraOnGUI` calls `DoTabs` outside any group. The open tab has `tab.GetType() == pane.OpenTabType`.

## Don't call `Widgets`, `GUI` or `Event.current` in `GameComponentUpdate` or input handlers
<!-- hint cs: override void GameComponentUpdate\b -->

**Symptom:** `System.ArgumentException: You can only call GUI functions from inside OnGUI.`, every frame.

**Do:** only read input and change state there. Draw from a postfix on something that vanilla draws in OnGUI, such as a widget in `DoWindowContents`, and let it read the state.

**Why:** they run in Unity's Update phase. A check such as `Event.current?.type == EventType.Repaint` doesn't help: it is null there, while the next `Widgets.DrawBox` or `GUI.color` throws.

## Measure the height of `GameFont.Tiny` text: a player's setting changes it
<!-- hint cs: \bGameFont\.Tiny\b -->

**Symptom:** labels are clipped at the bottom or cut off ('HEALTH' becomes 'HEAL') for some players.

**Do:** measure after setting the font, at most once per frame, and use the results for every rect:

```csharp
Text.Font = GameFont.Tiny;
float lineHeight = Mathf.Ceil(Text.LineHeight) + 2f;
float columnWidth = Mathf.Ceil(Text.CalcSize(label).x) + 8f;
```

**Why:** when 'Use tiny text in some UIs' (Options > Accessibility) is off, `GameFont.Tiny` is about as tall as Small, so fixed heights such as 12 or 14 px are too small. Measuring also covers UI scales above 1.

## Don't write `y += Helper(ref y, ...)`: C# discards what the helper adds
<!-- hint cs: \+=\s*[\w.]+\(\s*ref \w -->

**Symptom:** sections, headers and labels of a panel are drawn on top of each other. It compiles without a warning.

**Do:** let a layout helper either advance `y` by `ref` and return nothing, or return the height for the caller to add. Not both.

**Why:** C# reads `y` before the call, and assigns that old value plus the returned one afterwards.

## A postfix on `InspectPaneUtility.InspectPaneOnGUI` draws in window coordinates, not screen coordinates
<!-- hint cs,search: \bInspectPaneOnGUI\b -->

**Symptom:** something drawn at, for example, `UI.screenHeight - 192` doesn't show, without an error.

**Do:** draw relative to the window's top left corner. For screen coordinates, use a postfix on `Window.WindowOnGUI`.

**Why:** `MainTabWindow_Inspect.DoWindowContents` calls it, inside `GUI.Window` and the group that `Window.InnerWindowOnGUI` opens. Unity clips what is outside that group. `WindowOnGUI`'s postfix runs after `GUI.Window` has returned.

## Size a label with `Text.CalcHeight`, not `Text.LineHeight`, or letters such as 'p' and 'y' are cut off
<!-- hint cs: \bText\.LineHeight\b -->

**Symptom:** the bottom 2 to 6 px of some letters are missing.

**Do:**

```csharp
Text.Font = GameFont.Tiny;
float height = Mathf.Ceil(Text.CalcHeight(label, rectWidth));
Widgets.Label(new Rect(x, y, rectWidth, height), label);
```

If you need a height before the text is known, use 22 for Tiny, 24 for Small and 30 for Medium. `LineHeight` is 18, 22 and 28.

**Why:** `Text.LineHeight` is `CalcHeight("W", 999f)`, the height of a letter without a descender.

## F10 and F11 are taken by vanilla (screenshots); F1 to F9 and F12 are free for mods
<!-- hint cs: \bKeyCode\.F\d -->
<!-- hint defs: <defaultKeyCodeA>F\d -->
<!-- checked: 1.6, 1.7 -->

**Do:** choose a default key among the free F keys. Most letters are taken. Put the binding in a KeyBindingCategoryDef of your own with `<category>`, and add `<checkForConflicts>` so that the keyboard settings show overlaps.

**Why:** `KeyBindings.xml` in `Core/Defs/Misc/KeyBindings/` binds F10 to TakeScreenshot and F11 to ToggleScreenshotMode. The DLCs bind no others. With the same key, both actions run, without an error.

## Make the `viewRect` of a scroll view at least as high as its content
<!-- hint cs: \bWidgets\.BeginScrollView\b -->

**Symptom:** the last widgets of a list are missing, for example a slider whose label is still there.

**Do:** measure the content, or add up its parts and round up: about 60 px for a header with its gap line, 28 for `CheckboxLabeled`, 24 for `Label`, 22 for `Slider`, plus your `Gap()` calls. A settings page with seven sections needs about 1100 to 1300 px. Update the height when you add a section. Empty space at the end does no harm.

**Why:** `Widgets.BeginScrollView(outRect, ref scrollPosition, viewRect)` clips what is drawn below `viewRect.height`, and you can't scroll to it.

## Convert `Camera.WorldToScreenPoint` to GUI space: flip y, then divide by the UI scale
<!-- hint cs: \bWorldToScreenPoint\b -->

**Symptom:** `Find.WindowStack.GetWindowAt` returns null for a point that a window covers.

**Do:**

```csharp
Vector3 screen = camera.WorldToScreenPoint(worldPosition);
var gui = new Vector2(screen.x, Screen.height - screen.y) / Prefs.UIScale;
if (Find.WindowStack.GetWindowAt(gui) != null)
{
    // a window covers this point
}
```

**Why:** `WorldToScreenPoint` counts y from the bottom, in pixels. `Window.windowRect` and `GetWindowAt` count it from the top, in GUI units. Despite its name, `UI.MousePositionOnUIInverted` is in the same space as `windowRect`, and so is `Event.current.mousePosition` in OnGUI, outside any group.

## In a texture drawn with IMGUI, row 0 is at the bottom of the rect
<!-- hint cs: \bnew Texture2D\( -->

**Symptom:** a generated vertical gradient is upside down.

**Do:** set the color for the bottom at y 0, and the one for the top at `height - 1`:

```csharp
for (int y = 0; y < height; y++)
{
    float t = height == 1 ? 0f : (float)y / (height - 1);
    texture.SetPixel(0, y, new Color(0, 0, 0, Mathf.Lerp(bottomAlpha, topAlpha, t)));
}
texture.Apply();
```

With `FilterMode.Bilinear` and `WrapMode.Clamp`, one `GUI.DrawTexture(rect, texture)` gives a smooth gradient at any height.

**Why:** IMGUI's coordinates go down from the top, but textures keep Unity's convention, up from the bottom.

## Get the text of `FloatMenuOption.tooltip` with `.Value.text`
<!-- hint cs: \bFloatMenuOption\b[^\n]*\.tooltip\b|\boption\.tooltip\b -->

**Symptom:** CS0029: `Cannot implicitly convert type 'Verse.TipSignal' to 'string'`.

**Do:** `string? text = option.tooltip?.text;`

**Why:** the field is a `TipSignal?`, which converts from `string` and `TaggedString`, but not back.

## To draw over a window in screen coordinates, use a postfix on `Window.WindowOnGUI`
<!-- hint cs,search: \bInnerWindowOnGUI\b|\bWindowOnGUI\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** something with screen coordinates, such as `GizmoGridDrawer.DrawGizmoGrid` (y is `UI.screenHeight - 124`), isn't visible when it is drawn in `DoWindowContents`, also not with `GUI.matrix` reset, and there is no error.

**Do:**

```csharp
[HarmonyPatch(typeof(Window), nameof(Window.WindowOnGUI))]
static class Patch_DrawOverMyWindow
{
    static void Postfix(Window __instance)
    {
        if (__instance is MyTargetWindow window)
            MyDrawer.Draw(window);
    }
}
```

It is drawn on top of the window's contents. To let the map show through the window, also set its `doWindowBackground` to `false`.

**Why:** `Window.InnerWindowOnGUI` draws the contents inside two groups: `GUI.Window`, which moves the origin to the window's corner, and `BeginGroup(windowRect.AtZero().ContractedBy(Margin))`, which moves it by the margin and clips. The postfix runs after `GUI.Window` has returned, outside both. `Find.WindowStack.ImmediateWindow` has the same limits, since it is another `GUI.Window`.

**Unverified:** that setting `GUI.matrix` inside the window leaves the clipping in place, which is behavior of the engine and needs a test in the game.

## To hide a gizmo's hotkey label, draw over it in a postfix; don't add the key to `drawnHotKeys`
<!-- hint cs,search: \bdrawnHotKeys\b -->

**Symptom:** the gizmo's hotkey stops working when its label is hidden.

**Do:**

1. In a prefix on `Command.GizmoOnGUIInt`, store in `__state` whether the label will be drawn: the key isn't `KeyCode.None`, and `drawnHotKeys` doesn't contain it yet.
2. Let the original run.
3. In a postfix, if it was drawn, cover the label's rect with that part of the button's background: open a group with the label's rect, call `GenUI.DrawTextureWithMaterial(new Rect(-offsetX, -offsetY, butRect.width, butRect.height), Command.BGTex, material)`, and close it. With the Laboratory, open the group with `GUIScope.WidgetGroup`.

**Why:** the original draws the label and handles the key press in the same block, `if (keyCode != KeyCode.None && !drawnHotKeys.Contains(keyCode))`.

## Faction info in different places comes from different methods: patch the one for the place you want
<!-- hint cs,search: \bGetInfoText\b|\bFactionUIUtility\b -->

**Symptom:** text that a patch adds to a faction's info shows only in the comms console, or not where the player looks.

**Do:** patch the method for each place that should show it (as of 1.6):

| Place | Method |
| --- | --- |
| Inspect pane of a settlement on the world map | `RimWorld.Planet.Settlement.GetInspectString()` |
| Header of the comms console dialog | `Faction.GetInfoText()`, called only from `Dialog_Negotiation` |
| Info card of a faction | the getter of `Faction.GetReportText`, for `StatsReportUtility` |
| Factions tab | `FactionUIUtility.DoWindowContents`, which has a layout of its own |

Check the callers with the decompiler MCP (`find_callers`) first.

## Pass `y` by `ref` to a helper that draws a header and then calls a lambda for the body

**Symptom:** a section's title is hidden behind its content, and the sections after it start at the wrong height.

**Do:** declare it as `static void DrawSection(Rect inner, ref float y, string title, Action body, float gap)`, and let the body advance the same variable.

**Why:** with `y` by value, the helper advances its own copy for the header, while the lambda still uses the caller's.

## Skip quests whose text wasn't generated when going through `QuestsListForReading`
<!-- hint cs,search: \bQuestsListForReading\b -->

**Symptom:** a quest's description starts with `ERR:` and has raw tokens such as `[settlement_label]`, or reading quests logs `Error while processing a quest signal: NullReferenceException` or `Error in QuestPart cleanup: NullReferenceException`.

**Do:**

```csharp
static bool IsMalformed(Quest? quest)
{
    if (quest == null)
        return true;
    string description;
    try
    {
        description = quest.description.Resolve();
    }
    catch (Exception)
    {
        return true; // a description that can't be resolved is what this looks for
    }
    return string.IsNullOrWhiteSpace(description) || description.StartsWith("ERR:", StringComparison.Ordinal);
}
```

**Why:** when a `QuestNode` throws while a quest is generated, the quest can stay in the list half finished, with null fields in its `QuestPart`s. It is common on maps from the dev mode quick test, for example with `QuestNode_TradeRequest_RandomOfferDuration` or `Grammar unresolvable. Root 'questDescription'` in the log.

## To restyle a vanilla menu, patch the method that draws the options, not the one that collects them
<!-- hint cs,search: \bOptionListingUtility\b|\bDoMainMenuControls\b -->

**Do:** for the main menu, `MainMenuDrawer.DoMainMenuControls` collects the options, and `OptionListingUtility.DrawOptionListing(rect, optList)` draws them:

1. Set a flag in a prefix on `DoMainMenuControls`, and clear it in a finalizer.
2. In a prefix on `DrawOptionListing`, return `true` unless the flag is set. If it is, draw the options yourself, set `__result` as vanilla does, and return `false`.

**Why:** vanilla still decides which options there are (save, load, quick test, permadeath), so options that a game update adds appear by themselves. It also covers both the title screen (`MainMenuDrawer.MainMenuOnGUI`) and the menu in the game (`MainTabWindow_Menu.DoWindowContents`).

## `Widgets.HorizontalSlider` moves its `rect` before drawing: read it in a prefix
<!-- hint cs: \[HarmonyPatch\([^\n]*\bHorizontalSlider\b -->

**Symptom:** a postfix that records the rects of widgets gets the slider's about 10 px too low. Checkboxes and buttons are right.

**Do:**

```csharp
static void Prefix(Rect rect, out Rect __state) => __state = rect;

static void Postfix(Rect __state) { ... }
```

**Why:** the method starts by changing its parameter, and `Listing_Standard.SliderLabeled` always passes `middleAlignment: true`:

```csharp
if (middleAlignment || !label.NullOrEmpty())
    rect.y += Mathf.Round((rect.height - 10f) / 2f);
```

## `WorkTags.LabelTranslated()` takes a single flag: split a combined value first
<!-- hint cs: \bLabelTranslated\( -->

**Symptom:** `Unknown or mixed worktags for naming: <number>`, every frame, for pawns with two or more disabled work tags.

**Do:**

```csharp
var labels = disabled.GetAllSelectedItems<WorkTags>()
    .Where(tag => tag != WorkTags.None)
    .Select(tag => tag.LabelTranslated());
string text = string.Join(", ", labels).CapitalizeFirst();
```

**Why:** the method is a `switch` over single values. A pawn's `CombinedDisabledWorkTags` usually has several.

## From 1.5, `TimeAssignmentSelector` draws one row of buttons, not a 2×2 grid
<!-- hint cs,search: \bTimeAssignmentSelector\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** a button that a patch for 1.4 adds covers the Sleep button.

**Do:** in a patch on `DrawTimeAssignmentSelectorGrid`, on 1.5 to 1.7, step past the vanilla buttons:

```csharp
rect.yMax -= 2f;
Rect button = rect;
button.xMax = button.center.x;
button.yMax = button.center.y;
// Anything is at 0, Work at 1, Joy at 2, Sleep at 3, and Meditate at 4 with Royalty
button.x += button.width * (ModsConfig.RoyaltyActive ? 5 : 4);
// DrawTimeAssignmentSelectorFor(button, MyAssignmentDef)
```

Don't limit the position to the rect.

**Why:** each button is half as wide as the rect that is passed in (191 px), so the row goes far past it, to x about 480 with Royalty. Vanilla does the same, and the window has room for it. On 1.4 the grid was Anything and Work above Joy and Sleep, with Meditate at (2, 0).

## `LongEventHandler.ExecuteWhenFinished` doesn't move work from a background thread to the main thread
<!-- hint cs: \bExecuteWhenFinished\b -->

**Symptom:** on 1.6 and earlier, a native crash with `UnityEngine.Texture2D:Internal_CreateImpl` near the top of the stack, after code on another thread used it for Unity work (`Texture2D`, `EncodeToPNG`). The log shows only `Type X probably needs a StaticConstructorOnStartup attribute … assets must be loaded in the main thread`.

**Do:** with ilyvion's Laboratory 0.35.0 or later, use its `MainThreadDispatcher`, which runs queued actions once per frame in the menu and in a game, but not during loading screens:

- `Enqueue(action)` drops the action if the current game (or the lack of one) has changed since it was queued.
- `Enqueue(action, game)` drops it unless `game` is the current game. Pass the `Current.Game` from when the background work started, if that work can outlast the game.
- `EnqueueAlways(action)` runs it whatever the current game is.

In a coroutine, wait for a `Task` with `ResumeWhenTaskCompleted`.

Without the Laboratory, put the actions in a `ConcurrentQueue<Action>` and run them in a postfix on `Root.Update`, which runs on the main thread every frame, in the menu and in a game. Don't do so while `LongEventHandler.AnyEventNowOrWaiting` is true: it also runs during loading screens, when a long event may be changing the game's state on another thread.

**Why:** `ExecuteWhenFinished` runs the action at once, on the calling thread, when no long event is in progress. While the game loads, one is, so the same call works there.

**Unverified:** creating textures on another thread wasn't tested on 1.7.

## Write labels of menus, gizmos and commands in sentence case, not Title Case
<!-- hint lang: <[\w.]*(Label|Command|Menu|Gizmo|Button)[\w.]*>[A-Z][a-z]+ [A-Z][a-z]+ -->

**Do:** capitalize only the first word and proper nouns: 'Set target fuel level', 'Copy settings', 'Draft'. It applies to the `defaultLabel` of commands and gizmos, `FloatMenuOption` texts, `Designator` labels, tabs, settings and buttons. Write the `<label>` of a def in lowercase ('wooden table').

**Why:** vanilla does so, and capitalizes def labels where it shows them, with `.CapitalizeFirst()`.

## With Laboratory, pair GUI state through `GUIScope`, not hand-written Begin/End calls
<!-- hint cs: \b(Widgets|GUI)\.Begin(Group|ScrollView)\b|\bGUI\.(color|enabled|matrix)\s*=[^=]|\bText\.(Anchor|Font)\s*= -->

**Symptom:** RS0030 for `Widgets.BeginGroup` or `Widgets.BeginScrollView`. Or every window that is drawn after yours, such as the debug log, is offset and clipped, without an error, because a group was left open.

**Do:** in a project with `<UseLaboratory>true</UseLaboratory>`, open groups and other paired GUI state with `ilyvion.Laboratory.UI.GUIScope` (`../ilyvion.Laboratory/Source/ilyvion.Laboratory/UI/GUIScope.cs`), such as `using var group = GUIScope.WidgetGroup(rect);`. Look there for a matching scope before writing any pair of Begin and End or of set and restore. `GUIScope.Enabled` and `GUIScope.Matrix` need Laboratory 0.37.0.

**Why:** a scope also closes when an exception or an early return leaves the block. The analyzer (`BannedSymbols.Laboratory.txt`, set up in `Common.targets`) reports only the Begin and End calls. It can't ban a property's setter alone, so it doesn't report `Text.Font`, `Text.Anchor`, `Text.WordWrap`, `GUI.color`, `GUI.enabled`, `GUI.matrix`, or `fontSize` and `fontStyle` of `Text.CurFontStyle`.

## With Laboratory, measure text that is drawn every frame with `TextCache`
<!-- hint cs: \bText\.Calc(Size|Height)\( -->

**Do:** in a project with `<UseLaboratory>true</UseLaboratory>` and Laboratory 0.37.0 or later, use `ilyvion.Laboratory.UI.TextCache.Size(text)` and `TextCache.Height(text, width)` instead of `Text.CalcSize` and `Text.CalcHeight` for text that is measured each time it is drawn. Measure text that is different on every draw, such as a running timer, directly.

**Why:** they return the same values and remember the 500 most recently used results of each, separately for each font, custom font, font size, font style, word wrap setting and UI scale. A cache of your own that is keyed only by text and width returns wrong sizes when one of those changes.
