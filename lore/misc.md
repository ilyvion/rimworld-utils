## A right-click on the map with nothing selected opens the Architect menu
<!-- checked: 1.6, 1.7 -->

**Symptom:** the Architect menu opens when a mod's own input handling uses the right mouse button, or generates such a click.

**Do:** in a prefix on `RimWorld.MainTabsRoot.HandleLowPriorityShortcuts`, call `Event.current.Use()` if your own right-click just happened.

**Why:** that method opens the menu on a right `MouseDown` if `Find.Selector.NumSelected` is 0 and the world isn't selected. It runs near the end of OnGUI. Move orders and context menus are handled earlier, by `mapUI.HandleMapClicks()` in `UIRoot_Play.UIRootOnGUI`, so using the event up there doesn't affect them.

## API changes when porting: `WorldComponent.FinalizeInit` in 1.6, `PawnLostCondition` and backstories in 1.4
<!-- checked: 1.6, 1.7 -->

**Symptom:** CS0115, CS0117, CS0122 or CS1061 when a mod for an older version is built for a newer one.

**Do:**

| Changed in | Before | From then on |
| --- | --- | --- |
| 1.6 | `WorldComponent.FinalizeInit()` | `FinalizeInit(bool fromLoad)` |
| 1.6 | Tick helpers without `delta` | See `build.md`, "From 1.6, `GainComfortFromCellIfPossible`, `JoyTickCheckEnd` and other tick helpers take a `delta`" |
| 1.4 | `PawnLostCondition.IncappedOrKilled` (`Verse.AI.Group`) | `Incapped` and `Killed`; check both if you need both |
| 1.4 | `Pawn_StoryTracker.adulthood`, `childhood` | The properties `Adulthood` and `Childhood` |

`GenLocalDate` has no `Quadrum` on any version: use `GenDate.Quadrum(GenTicks.TicksAbs, longitude)`. For anything else, look up the new signature with the decompiler MCP.

## `LookTargets` is a class: `default(LookTargets)` and `LookTargets.Invalid` are null
<!-- hint cs: \bdefault\(LookTargets\)|\bLookTargets \w+ = (default|null)|\bLookTargets\.Invalid\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** a `NullReferenceException` in a method with an optional `LookTargets lookTargets = default` parameter.

**Do:** declare the parameter as `LookTargets? lookTargets = null`, and check it before its field: `lookTargets?.targets is { Count: > 0 }`. If a value that isn't null is needed, pass `new LookTargets()`, which has no targets and an `IsValid` of false.

**Why:** `GlobalTargetInfo`, `TargetInfo` and `LocalTargetInfo` are structs whose `Invalid` is a value, but `Verse.LookTargets` is a class, and its `Invalid` returns null.

## `default(CellRect)` isn't empty: it is the cell (0, 0), with an Area of 1
<!-- hint cs: \bdefault\(CellRect\)|\bCellRect \w+ = default -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** something is placed in the corner of the map when no rect was found.

**Do:** return `new CellRect(0, 0, 0, 0)` for 'none', and check `rect.Area > 0`. Do the same for a `CellRect` field that can be left at its default.

**Why:** `Width` is `(minX > maxX) ? 0 : maxX - minX + 1`, which is 1 if both are 0. The constructor sets `maxX` to `minX + width - 1`, here -1, so the width and the area are 0.

## To show the map through a second camera, widen `CurrentViewRect`, only while the map is drawn
<!-- hint cs,search: \bCurrentViewRect\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** a second Unity `Camera` that looks at the map, as for a split screen, shows black wherever the main camera isn't looking. On 1.7, one that draws to the screen doesn't show the map at all.

**Do:**

1. In a postfix on the getter of `CameraDriver.CurrentViewRect` (`ref CellRect __result`), extend the rect to include the second camera's (`Encapsulate`), but only while a flag is set.
2. Set the flag in prefixes on `MapDrawer.DrawMapMesh` and `DynamicDrawManager.DrawDynamicThings`, and clear it after them.
3. Compute the second rect like `CurrentViewRect` does, with the second camera's position and `orthographicSize` and the aspect ratio of its viewport (for half the width: `UI.screenWidth * 0.5f / UI.screenHeight`).
4. On 1.7, set the second camera's `targetTexture` to a `RenderTexture` with that aspect ratio, and draw the texture in OnGUI. The main camera always fills the whole screen, whatever its `rect` is, so the texture covers a part of its view.

Before 1.7, each camera's viewport clips what is outside its part of the screen.

Two different maps are much harder: `Map.MapUpdate()` draws only `Find.CurrentMap`, and the draw calls name no camera, so they show in both views. That needs `Graphics.DrawMesh` with a camera, or render textures. On 1.7, `Graphics.DrawMesh` ignores its `camera` argument, which leaves render textures.

**Why:** both passes leave out what is outside the main camera's view: `MapDrawer.DrawMapMesh` through its `ViewRect`, and `DynamicDrawManager.DrawDynamicThings` through `ComputeCulledThings`, both from `Find.CameraDriver.CurrentViewRect.ExpandedBy(1)`. What is drawn uses `Graphics.DrawMesh` without a camera. In Unity, every active camera shows that. The engine of 1.7 draws the map to the screen only for `CameraDriver.MyCamera` (`MapRenderFeature` in `RimWorld.dll`), and to a texture for each enabled camera that has a `targetTexture` (`CameraCaptureFeature`). The flag is needed because 24 places read `CurrentViewRect`, several of them for gameplay, such as `UnnaturalCorpse` and its tracker, `AnomalyUtility.TryGetNearbyUnseenCell`, `Pawn_CallTracker`, `GenView` and `UndercaveMapComponent`.

**Unverified:** step 4 follows from the decompiled engine, but wasn't tried in the game.
