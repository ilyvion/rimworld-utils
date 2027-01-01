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
<!-- checked: 1.6, 1.7 -->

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

- Set `def` and `ID` yourself. Without `def`, `ReceiveLetter` throws a `NullReferenceException`. Without an `ID` of its own, a loaded game can have another letter in its place, since saves refer to letters by ID. `relatedFaction` is optional.
- Call `RemoveLetter(this)` in each action. `resolveTree` closes only the dialog.
- Save what the buttons need, such as an ID to look up on a click.

**Why:** `LetterMaker.MakeLetter(def)` creates an instance of `def.letterClass`, so it makes your class only if a `LetterDef` of your own names it.

## Set `vanishIfMouseDistant = false` on a FloatMenu opened away from the cursor
<!-- hint cs,search: \bvanishIfMouseDistant\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** a menu opened from code closes at once, without a click, or is drawn faded.

**Do:** set `floatMenu.vanishIfMouseDistant = false` before adding the menu to the `WindowStack`, or in a postfix on `FloatMenu.SetInitialSizeAndPosition` if you move it there. Leave it on for menus that open at the cursor.

**Why:** the default is `true`. `FloatMenu.UpdateBaseColor()` then fades the menu with the cursor's distance from it, starting at 5 px, and calls `Close(doCloseSound: false)` and `Cancel()` when that is more than 100 px.

## Convert a rect from a window to screen GUI space with `Verse.UI.GUIToScreenRect`, not `GUIUtility.GUIToScreenPoint`
<!-- hint cs: \bGUI\.matrix\b|\bGUIToScreenPoint\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** with a UI scale other than 1, outlines for the contents of windows are drawn in the wrong place.

**Do:** to record a rect in a patch on a `Widgets` method, and draw over it later:

```csharp
static Rect ToGlobal(Rect local) => UI.GUIToScreenRect(local);
```

The result is in the space of `Window.windowRect`, also from inside nested groups and scroll views. Don't add `windowRect` and `Margin` to the local rect instead: that is wrong in nested groups, for close buttons, which are drawn outside the inner group, and in windows with an `optionalTitle`, which moves that group down. To draw over windows, see "To draw over a window, use an `ImmediateWindow` in a higher layer".

**Why:** `Verse.UI.GUIToScreenPoint` divides the point by `Prefs.UIScale` before it calls `GUIUtility.GUIToScreenPoint`. On 1.7, that adds the unscaled offset of the open groups to the point multiplied by the scale, so without the division the units are mixed. Vanilla compares results of `UI.GUIToScreenPoint` with `windowRect` in `WindowStack.MouseObscuredNow`.

**Unverified:** what `GUIUtility.GUIToScreenPoint` returns by itself on 1.6, where it is native code. It needs a test in the game with a UI scale other than 1.

## `ChoiceLetter` is abstract: name a concrete class in a LetterDef's `<letterClass>`
<!-- hint defs: <letterClass> -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** creating the letter fails for a def that names `ChoiceLetter`.

**Do:** leave `<letterClass>` out for a letter without buttons of its own. The default is `StandardLetter`, which is a `ChoiceLetter`. Otherwise name a concrete class, such as `ChoiceLetter_RansomDemand`, `NewQuestLetter`, `DeathLetter` or your own. Yours needs its namespace: `MyMod.ChoiceLetter_MyEvent`.

**Why:** `LetterMaker.MakeLetter` creates an instance of the class. The name is resolved like in any field of type `Type`; see `defs.md`, "Write a mod's own types with their namespace in Def fields of type `Type` and in `Class`". `ChoiceLetter` is in `Verse`, so `RimWorld.ChoiceLetter` isn't found at all.

## A scroll view has a scroll bar when `viewRect.height > outRect.height`
<!-- checked: 1.6, 1.7 -->

**Do:** to scroll from code, patch `Widgets.BeginScrollView` with a prefix, compare the two heights, and change `ref scrollPosition`. The scroll bar follows the position. With `showScrollbars: false`, there is no bar at any height.

**Why:** the bar is drawn inside the method, so its rect isn't known to a patch, and the mouse position says nothing about whether it is there.

## DiaOption's GUI method is `OptOnGUI`, not `DoGUI`, and its `text` has to be publicized
<!-- hint cs,search: \bOptOnGUI\b|\bDiaOption\b -->
<!-- checked: 1.6, 1.7 -->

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
<!-- checked: 1.6, 1.7 -->

**Symptom:** a position or counter drifts further each frame, such as a tooltip that ends up at the edge of the screen. The first frame looks right.

**Do:** change the state once per frame, or make the change repeatable:

- Do it in `GameComponent.GameComponentUpdate`, before OnGUI, and let the postfix only draw. This is the cleanest.
- Or compare `Time.frameCount` with the frame of the last change.
- Or compute the result from the unchanged source value each time, instead of adding to the last result.

**Why:** OnGUI code runs once for each event: `EventType.Repaint`, each mouse or key event, and an `EventType.Layout` before each of those.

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
<!-- checked: 1.6, 1.7 -->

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
<!-- checked: 1.6, 1.7 -->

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

**Why:** an exception in a postfix goes on to the code that called the patched method, which then skips the rest of its work. `FinishProject` calls itself for unfinished prerequisites, so an exception after one of those stops it before it applies the effects of the project itself.

## For panel content of variable height, draw in a group and check the remaining height before each block
<!-- checked: 1.6, 1.7 -->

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
<!-- checked: 1.6, 1.7 -->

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
        if (!pawn.CanReach(clickedThing, PathEndMode.Touch, Danger.Deadly))
            return null;
        var option = new FloatMenuOption("MyMod.DoFoo".Translate(), () =>
            pawn.jobs.TryTakeOrderedJob(JobMaker.MakeJob(MyDefOf.MyJob, clickedThing), JobTag.Misc));
        return FloatMenuUtility.DecoratePrioritizedTask(option, pawn, clickedThing);
    }
}
```

`DecoratePrioritizedTask` adds to the label who has reserved the target. Queueing with Shift is part of `TryTakeOrderedJob`.

**Why:** `FloatMenuMakerMap.Init()` creates an instance of every concrete subclass. The base class checks what its properties say, such as drafted, multiselect and manipulation, but not whether the pawn can reach or reserve the thing.

## Open, close and find inspect tabs with `InspectPaneUtility` and `IInspectPane`
<!-- hint cs,search: \bInspectPaneUtility\b|\bIInspectPane\b -->
<!-- checked: 1.6, 1.7 -->

**Do:**

- Open a tab of the selected thing: `InspectPaneUtility.OpenTab(typeof(ITab_Pawn_Needs))`.
- Close the open tab without deselecting: `(MainButtonDefOf.Inspect.TabWindow as IInspectPane)?.CloseOpenTab()`.
- Check whether one is open: `(MainButtonDefOf.Inspect.TabWindow as IInspectPane)?.OpenTabType != null`.
- List them: `pane.CurTabs` (`IEnumerable<InspectTabBase>`, or null if the selection has no tabs).

The classes are `ITab_Pawn_Health`, `ITab_Pawn_Needs`, `ITab_Pawn_Social`, `ITab_Pawn_Gear`, `ITab_Pawn_Log`, and `ITab_Pawn_Character` for the tab labelled 'Bio'.

To mark a tab, publicize `RimWorld.InspectPaneUtility.DoTabs` and patch it with a postfix. There is no public hook for a single tab, so repeat its layout: y is `pane.PaneTopY - 30f`, and x starts at `InspectPaneUtility.PaneWidthFor(pane) - 72f` and goes down by 72 for each tab in `pane.CurTabs`. Skip those that aren't `IsVisible` and those that are `Hidden`, or the rects shift. Each is 72×30, in screen coordinates, since `ExtraOnGUI` calls `DoTabs` outside any group. The open tab has `tab.GetType() == pane.OpenTabType`.

## Don't call `Widgets`, `GUI` or `Event.current` in `GameComponentUpdate` or input handlers
<!-- hint cs: override void GameComponentUpdate\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** on 1.6, `System.ArgumentException: You can only call GUI functions from inside OnGUI.`, every frame. On 1.7, nothing is drawn, without an error.

**Do:** only read input and change state there. Draw from a postfix on something that vanilla draws in OnGUI, such as a widget in `DoWindowContents`, and let it read the state.

**Why:** they run in the Update phase. A check such as `Event.current?.type == EventType.Repaint` doesn't help: nothing clears `Event.current` after OnGUI, so it is still the last event there.

## Measure the height of `GameFont.Tiny` text: a player's setting changes it
<!-- hint cs: \bGameFont\.Tiny\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** labels are clipped at the bottom or cut off ('HEALTH' becomes 'HEAL') for some players.

**Do:** measure after setting the font, at most once per frame, and use the results for every rect:

```csharp
Text.Font = GameFont.Tiny;
float lineHeight = Mathf.Ceil(Text.LineHeight) + 2f;
float columnWidth = Mathf.Ceil(Text.CalcSize(label).x) + 8f;
```

**Why:** the setter of `Text.Font` turns `GameFont.Tiny` into `GameFont.Small` when 'Disable tiny font' (Options > Interface) is on, on a Steam Deck, and for languages whose `canBeTiny` is false. Fixed heights such as 12 or 14 px are then too small.

## Don't write `y += Helper(ref y, ...)`: C# discards what the helper adds
<!-- hint cs: \+=\s*[\w.]+\(\s*ref \w -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** sections, headers and labels of a panel are drawn on top of each other. It compiles without a warning.

**Do:** let a layout helper either advance `y` by `ref` and return nothing, or return the height for the caller to add. Not both.

**Why:** C# reads `y` before the call, and assigns that old value plus the returned one afterwards.

## A postfix on `InspectPaneUtility.InspectPaneOnGUI` draws in window coordinates, not screen coordinates
<!-- hint cs,search: \bInspectPaneOnGUI\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** something drawn at, for example, `UI.screenHeight - 192` doesn't show, without an error.

**Do:** draw relative to the window's top left corner. For screen coordinates, use a postfix on `MainTabWindow_Inspect.ExtraOnGUI`, where vanilla draws the tabs. What it draws is under all windows.

**Why:** `MainTabWindow_Inspect.DoWindowContents` calls it, inside `GUI.Window` and the group that `Window.InnerWindowOnGUI` opens, which clips what is outside.

## Size a label that can wrap with `Text.CalcHeight`: `Text.LineHeight` is the height of one line
<!-- hint cs: \bText\.LineHeight\b -->
<!-- checked: 1.7 -->

**Symptom:** all but the first line of a label is missing.

**Do:**

```csharp
Text.Font = GameFont.Tiny;
float height = Mathf.Ceil(Text.CalcHeight(label, rectWidth));
Widgets.Label(new Rect(x, y, rectWidth, height), label);
```

For text that stays on one line, `Text.LineHeight` is enough, also for letters such as 'p' and 'y'. It is 18 for Tiny, 22 for Small and 29 for Medium. A smaller fixed height cuts letters off.

**Why:** `Text.LineHeight` is `CalcHeight("W", 999f)`. The height of a line comes from the font's ascent and descent, not from its letters, plus the 3 px of padding above and below in the label style.

**Unverified:** on 1.6, the engine measures text in native code. Compare `Text.CalcHeight("W", 999f)` with `Text.CalcHeight("p", 999f)` in the game, and read `Text.LineHeight` for each font.

## F10 and F11 are taken by vanilla (screenshots); F1 to F9 and F12 are free for mods
<!-- hint cs: \bKeyCode\.F\d -->
<!-- hint defs: <defaultKeyCodeA>F\d -->
<!-- checked: 1.6, 1.7 -->

**Do:** choose a default key among the free F keys. Most letters are taken. Put the binding in a KeyBindingCategoryDef of your own with `<category>`, and add `<checkForConflicts>` so that the keyboard settings show overlaps.

**Why:** `KeyBindings.xml` in `Core/Defs/Misc/KeyBindings/` binds F10 to TakeScreenshot and F11 to ToggleScreenshotMode. The DLCs bind no others. With the same key, both actions run, without an error.

## Make the `viewRect` of a scroll view at least as high as its content
<!-- hint cs: \bWidgets\.BeginScrollView\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** the last widgets of a list are missing, for example a slider whose label is still there.

**Do:** store the height that the content had when it was last drawn, and use it for the next `viewRect`, as `FactionUIUtility.DoWindowContents` does. With a `Listing_Standard`, set `maxOneColumn = true`, and read `CurHeight` before `End()`.

**Why:** `Widgets.BeginScrollView(outRect, ref scrollPosition, viewRect)` clips what is drawn below `viewRect.height`, and you can't scroll to it. A `Listing_Standard` without `maxOneColumn` starts a new column to the right when a widget doesn't fit in the height of its rect, and sets `CurHeight` back to 0.

## Convert `Camera.WorldToScreenPoint` to GUI space: flip y, then divide by the UI scale
<!-- hint cs: \bWorldToScreenPoint\b -->
<!-- checked: 1.6, 1.7 -->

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

For the map's camera, `worldPosition.MapToUIPosition()` does the conversion.

**Why:** `WorldToScreenPoint` counts y from the bottom, in pixels. `Window.windowRect` and `GetWindowAt` count it from the top, in GUI units. Despite its name, `UI.MousePositionOnUIInverted` is in the same space as `windowRect`, and so is `Event.current.mousePosition` in OnGUI, outside any group.

## In a texture drawn with IMGUI, row 0 is at the bottom of the rect
<!-- hint cs: \bnew Texture2D\( -->
<!-- checked: 1.6, 1.7 -->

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

With `FilterMode.Bilinear` and `TextureWrapMode.Clamp`, one `GUI.DrawTexture(rect, texture)` gives a smooth gradient at any height.

**Why:** IMGUI's coordinates go down from the top, but textures keep Unity's convention, up from the bottom.

## Get the text of `FloatMenuOption.tooltip` with `?.text`
<!-- hint cs: \bFloatMenuOption\b[^\n]*\.tooltip\b|\boption\.tooltip\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** CS0029: `Cannot implicitly convert type 'Verse.TipSignal?' to 'string'`.

**Do:** `string? text = option.tooltip?.text;`. It is empty for a `TipSignal` made with a `textGetter`; call that instead.

**Why:** the field is a `TipSignal?`, which converts from `string` and `TaggedString`, but not back.

## To draw over a window, use an `ImmediateWindow` in a higher layer, not a postfix on `Window.WindowOnGUI`
<!-- hint cs,search: \bInnerWindowOnGUI\b|\bWindowOnGUI\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** something with screen coordinates, such as `GizmoGridDrawer.DrawGizmoGrid` (y is `UI.screenHeight - 124`), isn't visible when it is drawn in `DoWindowContents`, and there is no error. Drawn in a postfix on `WindowOnGUI` or `WindowStack.WindowStackOnGUI`, it is hidden behind the windows.

**Do:**

```csharp
[HarmonyPatch(typeof(Window), nameof(Window.WindowOnGUI))]
static class Patch_DrawOverMyWindow
{
    static void Postfix(Window __instance)
    {
        if (__instance is not MyTargetWindow window)
            return;
        Rect rect = MyDrawer.ScreenRect(window);
        Find.WindowStack.ImmediateWindow(7264183, rect, WindowLayer.Super,
            () => MyDrawer.Draw(rect.AtZero()), doBackground: false, shadowAlpha: 0f);
    }
}
```

- `rect` is in screen coordinates. The contents are drawn in coordinates that start at its corner, and clipped to it.
- The number is an ID of your own, other than 0.
- Keep `rect` small: it takes the mouse from the windows below it.

A postfix on `WindowOnGUI` can draw in screen coordinates by itself only where no window covers it, or behind a window with `doWindowBackground` set to `false`.

**Why:** `Window.InnerWindowOnGUI` draws the contents inside `GUI.Window`, which moves the origin to the window's corner, and a group that moves it by the margin. Both clip. `GUI.Window` doesn't draw at once: the contents of all windows are drawn after the rest of the interface, so on top of it.

## To hide a gizmo's hotkey label, draw over it in a postfix; don't add the key to `drawnHotKeys`
<!-- hint cs,search: \bdrawnHotKeys\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** the gizmo's hotkey stops working when its label is hidden.

**Do:**

1. In a prefix on `Command.GizmoOnGUIInt`, store in `__state` whether the label will be drawn: the key isn't `KeyCode.None`, and `drawnHotKeys` doesn't contain it yet.
2. Let the original run.
3. In a postfix, if it was drawn, cover the label's rect with that part of the button's background: open a group with the label's rect, call `GenUI.DrawTextureWithMaterial(new Rect(-offsetX, -offsetY, butRect.width, butRect.height), background, material)`, and close it. With the Laboratory, open the group with `GUIScope.WidgetGroup`.

For `background`, use `BGTexture`, or `BGTextureShrunk` if `parms.shrunk`. The label's rect starts at `butRect`'s corner plus (5, 3), or (3, 0) if shrunk, and is `Text.LineHeight` of `GameFont.Tiny` high. For the same look, set `GUI.color` as the original does for the background (`GenUI.MouseoverColor` under the cursor), and `material` to `TexUI.GrayscaleGUI` for a disabled or `lowLight` command, otherwise null. Keep the covered part as narrow as the label, since it also covers the icon.

**Why:** the original draws the label and handles the key press in the same block, `if (keyCode != KeyCode.None && !drawnHotKeys.Contains(keyCode))`.

## Faction info in different places comes from different methods: patch the one for the place you want
<!-- hint cs,search: \bGetInfoText\b|\bFactionUIUtility\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** text that a patch adds to a faction's info shows only in the comms console, or not where the player looks.

**Do:** patch the method for each place that should show it:

| Place | Method |
| --- | --- |
| Inspect pane of a settlement on the world map | `RimWorld.Planet.Settlement.GetInspectString()` |
| Header of the comms console dialog | `Faction.GetInfoText()`, called only from `Dialog_Negotiation`, through `ICommunicable` |
| Info card of a faction | the getter of `Faction.GetReportText`, for `StatsReportUtility` |
| Factions tab | `FactionUIUtility.DoWindowContents`, which has a layout of its own |

For other methods, check the callers with the decompiler MCP (`find_callers`) first, also those of the interface's method if it implements one.

## Pass `y` by `ref` to a helper that draws a header and then calls a lambda for the body
<!-- checked: 1.6, 1.7 -->

**Symptom:** a section's title is hidden behind its content, and the sections after it start at the wrong height.

**Do:** declare it as `static void DrawSection(Rect inner, ref float y, string title, Action body, float gap)`, and let the body advance the same variable.

**Why:** with `y` by value, the helper advances its own copy for the header, while the lambda still uses the caller's.

## Skip quests whose text wasn't generated when going through `QuestsListForReading`
<!-- hint cs,search: \bQuestsListForReading\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** a quest's description starts with `ERR:` and has raw tokens such as `[settlement_label]`. The log can also have `Exception running QuestNode_…` from when the quest was generated, and later `Error while processing a quest signal: …` or `Error in QuestPart cleanup: …`.

**Do:**

```csharp
static bool IsMalformed(Quest? quest)
{
    if (quest == null)
        return true;
    if (quest.hidden)
        return false; // hidden quests normally have no description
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

**Why:** `QuestNode.Run` catches and logs exceptions, so when a node throws, the quest is still added to the list, without what that node should have set. `GrammarResolver` returns `ERR:` and the first rule's text when it can't resolve the description, and `Grammar unresolvable. Root 'questDescription'` is in the log.

**Unverified:** that such quests are common on maps from the dev mode quick test, for example with `QuestNode_TradeRequest_RandomOfferDuration`. It needs a few quick tests in the game.

## To restyle a vanilla menu, patch the method that draws the options, not the one that collects them
<!-- hint cs,search: \bOptionListingUtility\b|\bDoMainMenuControls\b -->
<!-- checked: 1.6, 1.7 -->

**Do:** for the main menu, `MainMenuDrawer.DoMainMenuControls` collects the options, and `OptionListingUtility.DrawOptionListing(rect, optList)` draws them:

1. Set a flag in a prefix on `DoMainMenuControls`, and clear it in a finalizer.
2. In a prefix on `DrawOptionListing`, return `true` unless the flag is set. If it is, draw the options yourself, set `__result` to their total height, and return `false`. It is called twice: for the menu, and then for the web links, whose options are `ListableOption_WebLink`.

**Why:** vanilla still decides which options there are (save, load, quick test, permadeath), so options that a game update adds appear by themselves. It also covers both the title screen (`MainMenuDrawer.MainMenuOnGUI`) and the menu in the game (`MainTabWindow_Menu.DoWindowContents`).

## `Widgets.HorizontalSlider` moves its `rect` before drawing: read it in a prefix
<!-- hint cs: \[HarmonyPatch\([^\n]*\bHorizontalSlider\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** a postfix that records the rects of widgets gets the rect of a slider from `Listing_Standard.SliderLabeled` 10 px too low. Checkboxes and buttons are right.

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
<!-- checked: 1.6, 1.7 -->

**Symptom:** `Unknown or mixed worktags for naming: <number>`, every frame, for pawns with two or more disabled work tags.

**Do:**

```csharp
var labels = disabled.GetAllSelectedItems<WorkTags>()
    .Where(tag => tag != WorkTags.None)
    .Select(tag => tag.LabelTranslated());
string text = string.Join(", ", labels).CapitalizeFirst();
```

**Why:** the method is a `switch` over single values. A pawn's `CombinedDisabledWorkTags` joins those of its backstory, traits, genes, titles, role, hediffs and quests.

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
<!-- checked: 1.6, 1.7 -->

**Symptom:** on 1.6 and earlier, a native crash with `UnityEngine.Texture2D:Internal_CreateImpl` near the top of the stack, after code on another thread used it for Unity work (`Texture2D`, `EncodeToPNG`).

**Do:** with ilyvion's Laboratory 0.35.0 or later, use its `MainThreadDispatcher`, which runs queued actions once per frame in the menu and in a game, but not during loading screens:

- `Enqueue(action)` drops the action if the current game (or the lack of one) has changed since it was queued.
- `Enqueue(action, game)` drops it unless `game` is the current game. Pass the `Current.Game` from when the background work started, if that work can outlast the game.
- `EnqueueAlways(action)` runs it whatever the current game is.
- `RunAndWait(function)`, from 0.39.0, blocks the calling thread until the main thread has run the function, and returns its result. Use it when the work can't go on without something from the game. It throws `OperationCanceledException` if the current game has changed before the function's turn; `RunAndWaitAlways(function)` runs it anyway.

Don't call `RunAndWait` or `RunAndWaitAlways` on the main thread or in an asynchronous long event, where they throw `InvalidOperationException`. Don't call them on a thread that the main thread or such a long event waits for (`Task.Wait`, `Thread.Join`) either: the game then hangs.

In a coroutine, wait for a `Task` with `ResumeWhenTaskCompleted`.

Without the Laboratory, put the actions in a `ConcurrentQueue<Action>` and run them in a postfix on `Root.Update`, which runs on the main thread every frame, in the menu and in a game. Don't do so while `LongEventHandler.AnyEventNowOrWaiting` is true: it also runs during loading screens, when a long event may be changing the game's state on another thread.

**Why:** `ExecuteWhenFinished` runs the action at once, on the calling thread, when no long event is in progress. While the game loads, one is, so the same call works there.

**Unverified:** the crash, which is in native code, and what creating textures on another thread does on 1.7. Both need a test in the game.

## Before 1.7, set `focusWhenOpened = false` on a window that opens while the player types in another one
<!-- hint cs,search: \b(focusWhenOpened|FocusAfterInsertIfShould)\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** on 1.6, a text field stops getting the letters that the player types once another window opens above it, such as a submenu or a list of suggestions.

**Do:** set `focusWhenOpened = false` in the constructor of the window that opens, unless the player is meant to type in that one. It is harmless on 1.7. Enter and Esc still reach the new window.

**Why:** `focusWhenOpened` is on by default, and `WindowStack.Add` then gives the focus to a window that is inserted above the focused one. Before 1.7, Unity sends keys only to the focused window. On 1.7, `GUI.DispatchInputToWindows` sends them to the window of the focused control, and to the focused window only if there is none. For Enter and Esc, the window that gets the key calls `WindowStack.Notify_PressedAccept` or `Notify_PressedCancel`, which look for the window to handle it from the topmost down.

**Unverified:** 1.3 to 1.5 weren't tried. Typing in a text field there while a window opens would settle it.

## Write labels of menus, gizmos and commands in sentence case, not Title Case
<!-- hint lang: <[\w.]*(Label|Command|Menu|Gizmo|Button)[\w.]*>[A-Z][a-z]+ [A-Z][a-z]+ -->
<!-- checked: 1.6, 1.7 -->

**Do:** capitalize only the first word and proper nouns: 'Set target fuel level', 'Copy settings', 'Draft'. It applies to the `defaultLabel` of commands and gizmos, `FloatMenuOption` texts, `Designator` labels, tabs, settings and buttons. Write the `<label>` of a def in lowercase ('wooden table').

**Why:** vanilla does so, and capitalizes def labels where it shows them, with `.CapitalizeFirst()`.

## With Laboratory, pair GUI state through `GUIScope`, not hand-written Begin/End calls
<!-- hint cs: \b(Widgets|GUI)\.Begin(Group|ScrollView)\b|\bGUI\.(color|enabled|matrix)\s*=[^=]|\bText\.(Anchor|Font)\s*= -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** RS0030 for `Widgets.BeginGroup` or `Widgets.BeginScrollView`. Or every window that is drawn after yours, such as the debug log, is offset and clipped, because a group was left open.

**Do:** in a project with `<UseLaboratory>true</UseLaboratory>`, open groups and other paired GUI state with `ilyvion.Laboratory.UI.GUIScope` (`../ilyvion.Laboratory/Source/ilyvion.Laboratory/UI/GUIScope.cs`), such as `using var group = GUIScope.WidgetGroup(rect);`. Look there for a matching scope before writing any pair of Begin and End or of set and restore. `GUIScope.Enabled` and `GUIScope.Matrix` need Laboratory 0.37.0.

**Why:** a scope also closes when an exception or an early return leaves the block. The analyzer (`BannedSymbols.Laboratory.txt`, set up in `Common.targets`) reports only the Begin and End calls. It can't ban a property's setter alone, so it doesn't report `Text.Font`, `Text.Anchor`, `Text.WordWrap`, `GUI.color`, `GUI.enabled`, `GUI.matrix`, or `fontSize` and `fontStyle` of `Text.CurFontStyle`.

## With Laboratory, measure text that is drawn every frame with `TextCache`
<!-- hint cs: \bText\.Calc(Size|Height)\( -->
<!-- checked: 1.6, 1.7 -->

**Do:** in a project with `<UseLaboratory>true</UseLaboratory>` and Laboratory 0.37.0 or later, use `ilyvion.Laboratory.UI.TextCache.Size(text)` and `TextCache.Height(text, width)` instead of `Text.CalcSize` and `Text.CalcHeight` for text that is measured each time it is drawn. Measure text that is different on every draw, such as a running timer, directly.

**Why:** they return the same values and remember the 500 most recently used results of each, separately for each font, custom font, font size, font style, word wrap setting and UI scale. A cache of your own that is keyed only by text and width returns wrong sizes when one of those changes.
