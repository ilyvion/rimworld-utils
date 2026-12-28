## PawnRenderer.RenderPawnAt NREs on off-map fake pawns — use a custom texture instead
<!-- hint cs,search: \bRenderPawnAt\b -->

Trying to render a real `Pawn` (e.g. a Shambler-mutant human) at an arbitrary world position for a custom visual effect by calling `pawn.Drawer.renderer.RenderPawnAt(drawLoc)` on a `ThingMaker.MakeThing(ThingDefOf.Human)` pawn that was never spawned does NOT work. The renderer cascades through:

1. `ParallelGetPreRenderResults` → `GetBodyPos` → `pawn.ParentHolder.ParentHolder` → **NRE** (off-map pawns have null `ParentHolder`), unless the pawn's posture is `Standing`.
2. Forcing `pawn.jobs.posture = PawnPosture.Standing` so `GetBodyPos` early-returns just moves the NRE deeper into `ParallelPreDraw` / `GetDrawParms` / silhouette graphic lookup.

`CompStatue` does draw a pawn that was never spawned, in a special rendering mode. Its `InitFakePawn` calls `PawnComponentsUtility.CreateInitialComponents(fakePawn)`, `renderer.SetStatue(stuff)`, `SetAllGraphicsDirty()` and `EnsureGraphicsInitialized()`, and it then draws with `RenderPawnAt(drawPos, Rot4.South, neverAimWeapon: true)`. For a general "render a shambler-looking thing at this position" use case, the alternatives are:

- Spawn an actual pawn on the map (heavy, side effects).
- Use a custom texture (hand-drawn or composited offline) and draw it via `Graphics.DrawMesh` with a `MaterialPropertyBlock` for per-instance alpha, or as a mote. Anomaly has motes for its shambler effects (`Mote_ShamblerAlert`, `Mote_ShamblerRaiseMist`).

*Why it's tricky:* `RenderPawnAt` looks like a clean public API and `CompStatue` looks like an existence proof that off-map rendering works, but the renderer has many implicit dependencies on spawned-pawn state (`ParentHolder`, `CurrentBed`, `Spawned`-guarded blocks) that aren't documented and only show up as NREs. Don't sink hours into making it work — use a texture.

> **Unverified:** The NRE with a standing pawn (step 2), and whether `CompStatue`'s setup calls without `SetStatue` are enough to avoid it, need a test in game.

## Procedural pawn breathing/scale must patch ScaleFor's .z (not .y) and feed time from a main-thread per-frame snapshot
<!-- hint cs,search: \bScaleFor\b -->

To make idle pawns visibly breathe/scale via Harmony on `PawnRenderNodeWorker.ScaleFor` (Verse), there are three non-obvious traps:

1. **Scale the `.z` axis, never `.y`.** `ScaleFor` returns a `Vector3` mapping `drawSize.x → .x` and `drawSize.y → .z`; `.z` is the on-screen vertical for a top-down pawn. `.y` is depth and is force-overwritten by `PawnRenderNode.GetTransform` (`scale.y = 1f;`) immediately after `ScaleFor` returns — so a postfix that does `__result.y *= factor` has **zero** visible effect. Use `__result.z`.

2. **Root scale propagates to children** via `PawnRenderTree.TryGetMatrix` (it composes the ancestor chain's transforms), so scaling only the root/body node breathes the whole pawn. The root is `node.tree.rootNode` (both fields are public); the head node is `PawnRenderNode_Head` (type-name "Head" also catches `PawnRenderNode_AttachmentHead` eyes — good for a blink squash).

3. **`ScaleFor` runs on Unity worker threads.** `DynamicDrawManager` runs the `DrawPhase.ParallelPreDraw` phase as a parallel job (`PreDrawThings`), so `Time.realtimeSinceStartup` and `Find.TickManager` (main-thread-only) are unsafe inside the postfix. Snapshot them once per frame on the main thread with a prefix on `DynamicDrawManager.DrawDynamicThings` into `static volatile float`/`bool`, and have all animation math read those. This also keeps the parallel-pre-draw and draw phases on one consistent timestamp.

**Bonus:** to move the whole pawn (sway/bob), patch `Pawn.DynamicDrawPhaseAt(ref Vector3 drawLoc)` — it forwards drawLoc to `Drawer.renderer.DynamicDrawPhaseAt` (body via cached `results.bodyPos`, shadow via the passed drawLoc, no double-offset). Patching base `Thing.DynamicDrawPhaseAt` does nothing for pawns: that path only calls `Pawn.DrawAt`, which renders comps only, while the override uses its own unmodified drawLoc copy for the renderer.

**Note:** scale effects freeze for humanlikes when zoomed out past `ZoomRootSize > 18f` because `ParallelGetPreRenderResults` short-circuits to a cached texture-atlas frame before running the node transforms; positional offsets still apply since they feed `bodyPos`. The cached frame isn't used for pawns that crawl, swim, carry something, are carried, or have a current animation.

## To animate/shake a single plant (tree) per-frame, skip it in Plant.Print and redraw it yourself
<!-- hint cs,search: \bPlant\.Print\b -->

Plants are **printed into the map's static section mesh** (`Plant.Print` → `Printer_Plane.PrintPlane`), not drawn each frame, so you cannot move one by nudging a DrawPos — the geometry is baked until the section is regenerated. Wind sway is GPU-side (per-vertex sway weights × a *global* wind uniform), so it can't target one plant either.

Recipe to shake/animate one tree on demand (e.g. on an axe hit):
1. Harmony **prefix on `Plant.Print` returning `false`** while that plant is "animating" — removes it from the static mesh.
2. `map.mapDrawer.MapMeshDirty(cell, MapMeshFlagDefOf.Things)` **once** at animation start (so the skip takes effect) and **once** at end (so it re-prints normally). `MapMeshFlagDefOf.Things` implicitly converts to the `ulong` the API wants.
3. Redraw the plant yourself every frame from a `MapComponent.MapComponentUpdate()` (auto-instantiated on every map; runs in the render path so `Graphics.DrawMesh` shows this frame). Pivot at the trunk base: `Translate(basePos) * Rotate(AngleAxis(angle, Vector3.up)) * Scale(size) * Translate(0,0,0.5)` with `MeshPool.plane10`. Size = `def.graphicData.drawSize.x * def.plant.visualSizeRange.LerpThroughRange(growth)`; material = `plant.Graphic.MatSingleFor(plant)`; base z = `Position.z` (cell south edge, matching Print's bottom-clamp); altitude Y = `def.Altitude`. This covers plants with `maxMeshCount` 1; for others, `Print` prints several meshes spread over the cell, without the bottom clamp.

*Why it's tricky:* the obvious "offset DrawPos / patch TrueCenter" does nothing because nothing reads it per-frame, and re-printing the whole section every frame to bake an offset is a perf trap. Skipping Print + self-drawing dirties the section only twice per event. Minor gotcha: `Graphic_Random` trees may show a different leaf variant while self-drawn (Print picks it with `Rand` seeded from `Position.GetHashCode()`, `MatSingleFor` by `OverrideGraphicIndex` or `thingIDNumber`).
