## Don't render a pawn that was never spawned with `RenderPawnAt`: use a custom texture
<!-- hint cs,search: \bRenderPawnAt\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** `pawn.Drawer.renderer.RenderPawnAt(drawLoc)` throws a `NullReferenceException` for a pawn made with `ThingMaker.MakeThing(ThingDefOf.Human)`.

**Do:** for a visual effect that looks like a pawn (such as a shambler) at an arbitrary position, draw a custom texture (hand-drawn or composited offline) with `Graphics.DrawMesh` and a `MaterialPropertyBlock` for the alpha of each instance, or as a mote. Anomaly has motes for its shambler effects (`Mote_ShamblerAlert`, `Mote_ShamblerRaiseMist`). Spawning a real pawn also works, but is heavy and has side effects.

**Why:** the renderer depends on the state of a spawned pawn (`ParentHolder`, `CurrentBed`, blocks guarded by `Spawned`):

1. `ParallelGetPreRenderResults` → `GetBodyPos` → `pawn.ParentHolder.ParentHolder` throws, because a pawn off the map has a null `ParentHolder`, unless its posture is `Standing`.
2. With `pawn.jobs.posture = PawnPosture.Standing`, the exception moves to `ParallelPreDraw`, `GetDrawParms` or the lookup of the silhouette graphic.

`CompStatue` does draw a pawn that was never spawned, in a special rendering mode. Its `InitFakePawn` calls `PawnComponentsUtility.CreateInitialComponents(fakePawn)`, `renderer.SetStatue(stuff)`, `SetAllGraphicsDirty()` and `EnsureGraphicsInitialized()`, and it draws with `RenderPawnAt(drawPos, Rot4.South, neverAimWeapon: true)`.

**Unverified:** the exception with a standing pawn (step 2), and whether `CompStatue`'s setup calls without `SetStatue` avoid it. Both need a test in the game.

## Scale a pawn per frame through `ScaleFor`'s `.z`, with the time from a main-thread snapshot
<!-- hint cs,search: \bScaleFor\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** a postfix on `PawnRenderNodeWorker.ScaleFor` that changes `__result.y`, such as for a breathing animation, has no visible effect.

**Do:**

- **Scale `.z`, never `.y`.** `ScaleFor` returns a `Vector3` with `drawSize.x` in `.x` and `drawSize.y` in `.z`, the vertical axis on screen.
- **Scale only the root node** to scale the whole pawn: `PawnRenderTree.TryGetMatrix` composes the transforms of a node's ancestors. The root is `node.tree.rootNode` (both public). The head node is `PawnRenderNode_Head`; a check for 'Head' in the type name also matches the eyes, `PawnRenderNode_AttachmentHead`.
- **Read the time from a snapshot.** In a prefix on `DynamicDrawManager.DrawDynamicThings`, copy `Time.realtimeSinceStartup` and what you need of `Find.TickManager` into `static volatile` fields, and use only those in the postfix. That also gives both draw phases the same time.
- **To move the whole pawn** (sway, bob), patch `Pawn.DynamicDrawPhaseAt(ref Vector3 drawLoc)`, which passes `drawLoc` on to the renderer for the body and the shadow. A patch on the base `Thing.DynamicDrawPhaseAt` does nothing for the pawn's body: that path only calls `Pawn.DrawAt`, which draws comps.

**Why:** `PawnRenderNode.GetTransform` sets `scale.y = 1f` right after `ScaleFor` returns. `ScaleFor` runs on worker threads, since `DynamicDrawManager` runs `DrawPhase.ParallelPreDraw` as a parallel job (`PreDrawThings`), where the main thread's time and tick manager aren't safe to read.

Scaling stops for humanlikes zoomed out past `ZoomRootSize > 18f`, where `ParallelGetPreRenderResults` uses a cached frame from the texture atlas; offsets still apply, since they are part of `bodyPos`. Pawns that crawl, swim, carry something, are carried or have a current animation don't use the cached frame.

## Animate a single plant by skipping `Plant.Print` for it and drawing it yourself
<!-- hint cs,search: \bPlant\.Print\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** changing a plant's `DrawPos` or `TrueCenter` doesn't move it.

**Do:** to shake one tree, for example when an axe hits it:

1. While the plant is animating, return `false` from a prefix on `Plant.Print`, only for that plant, so that it isn't in the static mesh.
2. Call `map.mapDrawer.MapMeshDirty(cell, MapMeshFlagDefOf.Things)` once when the animation starts and once when it ends. The flag def converts implicitly to the `ulong` that the method takes.
3. Draw the plant every frame from `MapComponent.MapComponentUpdate()` with `Graphics.DrawMesh`, pivoting at the base of the trunk: `Translate(basePos) * Rotate(AngleAxis(angle, Vector3.up)) * Scale(size) * Translate(0, 0, 0.5)`, with
    - mesh `MeshPool.plane10` and material `plant.Graphic.MatSingleFor(plant)`
    - size `def.graphicData.drawSize.x * def.plant.visualSizeRange.LerpThroughRange(growth)`
    - base z `Position.z`, the south edge of the cell, which matches `Print`'s clamp at the bottom
    - y `def.Altitude`

This covers plants with a `maxMeshCount` of 1. For others, `Print` spreads several meshes over the cell, without the clamp.

**Why:** plants are printed into the static mesh of their map section (`Plant.Print` → `Printer_Plane.PrintPlane`), and stay as they are until the section is regenerated, which is too slow to do every frame. Wind sway is computed on the GPU from a value that `WindManager.WindManagerTick` sets on the plants' materials, which plants share, so it can't target one plant either.

A tree with `Graphic_Random` can show a different leaf variant while you draw it: `Print` picks it with `Rand` seeded from `Position.GetHashCode()`, and `MatSingleFor` by `OverrideGraphicIndex` or `thingIDNumber`.
