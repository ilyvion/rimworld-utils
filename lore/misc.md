## A right-click on the map with nothing selected opens the Architect menu

**Symptom:** the Architect menu opens when a mod's own input handling uses the right mouse button, or generates such a click.

**Do:** in a prefix on `RimWorld.MainTabsRoot.HandleLowPriorityShortcuts`, call `Event.current.Use()` if your own right-click just happened.

**Why:** that method opens the menu on a right `MouseDown` if `Find.Selector.NumSelected` is 0 and the world isn't selected. It runs near the end of OnGUI. Move orders and context menus are handled earlier, by `mapUI.HandleMapClicks()` in `UIRoot_Play.UIRootOnGUI`, so using the event up there doesn't affect them.

## RimWorld 1.6 API drift cheat sheet for porting from 1.5

**Symptom:** CS0115, CS0117 or CS1061 when a mod for 1.5 is built for 1.6.

**Do:**

| 1.5 | 1.6 |
| --- | --- |
| `WorldComponent.FinalizeInit()` | `FinalizeInit(bool fromLoad)`, which has to call `base.FinalizeInit(fromLoad)` |
| `PawnLostCondition.IncappedOrKilled` (`Verse.AI.Group`) | `Incapped` and `Killed`; check both if you need both |
| `PawnLostCondition.LeftMap` | `ExitedMap` |
| `Pawn_StoryTracker.adulthood`, `childhood` | The properties `Adulthood` and `Childhood` |
| `GenLocalDate.Quadrum(...)` | `GenDate.Quadrum(GenTicks.TicksAbs, 0f)`, or with a real longitude. `GenLocalDate` still has `DayOfQuadrum`, `Twelfth`, `Season` and others. |
| `Pawn_HealthTracker.MakeDowned` | Private: publicize it (see `harmony.md`, "Publicize a private method that you patch, so that `nameof` works") |

For anything else, look up the new signature with the decompiler MCP.

## `LookTargets` is a class: `default(LookTargets)` is null
<!-- hint cs: \bdefault\(LookTargets\)|\bLookTargets \w+ = (default|null) -->

**Symptom:** a `NullReferenceException` in a method with an optional `LookTargets lookTargets = default` parameter.

**Do:** declare the parameter as `LookTargets? lookTargets = null`, and check it before its field: `lookTargets?.targets is { Count: > 0 }`. If a value that isn't null is needed, pass `LookTargets.Invalid`.

**Why:** `GlobalTargetInfo`, `TargetInfo` and `LocalTargetInfo` are structs, but `Verse.LookTargets` isn't.

## `default(CellRect)` isn't empty: it is the cell (0, 0), with an Area of 1
<!-- hint cs: \bdefault\(CellRect\)|\bCellRect \w+ = default -->

**Symptom:** something is placed in the corner of the map when no rect was found.

**Do:** return `new CellRect(0, 0, 0, 0)` for 'none', and check `rect.Area > 0`. Do the same for a `CellRect` field that can be left at its default.

**Why:** `Width` is `(minX > maxX) ? 0 : maxX - minX + 1`, which is 1 if both are 0. The constructor sets `maxX` to `minX + width - 1`, here -1, so the width and the area are 0.

## To show the map through a second camera, widen `CurrentViewRect`, only while the map is drawn
<!-- hint cs,search: \bCurrentViewRect\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** a second Unity `Camera` that looks at the map, as for a split screen, shows black wherever the main camera isn't looking.

**Do:**

1. In a postfix on the getter of `CameraDriver.CurrentViewRect` (`ref CellRect __result`), extend the rect to include the second camera's (`Encapsulate`), but only while a flag is set.
2. Set the flag in prefixes on `MapDrawer.DrawMapMesh` and `DynamicDrawManager.DrawDynamicThings`, and clear it after them.
3. Compute the second rect like `CurrentViewRect` does, with the second camera's position and `orthographicSize` and the aspect ratio of its viewport (for half the width: `UI.screenWidth * 0.5f / UI.screenHeight`).

Each camera's viewport clips what is outside its part of the screen.

Two different maps are much harder: `Map.MapUpdate()` draws only `Find.CurrentMap`, and the draw calls name no camera, so they show in both viewports. That needs `Graphics.DrawMesh` with a camera, or render textures.

**Why:** both passes leave out what is outside the main camera's view: `MapDrawer.DrawMapMesh` through its `ViewRect`, and `DynamicDrawManager.DrawDynamicThings` through `ComputeCulledThings`, both from `Find.CameraDriver.CurrentViewRect.ExpandedBy(1)`. What is drawn uses `Graphics.DrawMesh` without a camera, so every active camera shows it. The flag is needed because 24 places read `CurrentViewRect`, several of them for gameplay, such as `UnnaturalCorpse` and its tracker, `AnomalyUtility.TryGetNearbyUnseenCell`, `Pawn_CallTracker`, `GenView` and `UndercaveMapComponent`.
