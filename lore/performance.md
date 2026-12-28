## 'Leak suspected in object pool for PawnPaths': dispose every path that you ask for
<!-- hint search: PawnPathPool -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** `Leak suspected in object pool for PawnPaths, created: 40, expected less than 39. Dispose them so they can be reused by the pool.`, logged once (`Log.ErrorOnce`). The game keeps working.

**Do:** look for code that asks for a path and doesn't dispose it on every way out, early returns included:

```csharp
using (PawnPath path = map.pathFinder.FindPathNow(pawn.Position, target, pawn))
{
    if (!path.Found)
        return null;
    // ...
}
```

Vanilla's `JobGiver_AISapper` does it this way.

**Why:** a path goes back to the map's `PawnPathPool` only when it is disposed. The error appears where the pool has to create more than `map.mapPawns.AllPawnsSpawnedCount * 2 + 5` paths (39 with 17 pawns), not where one was leaked. Spawning many pawns at once isn't a cause, since the limit grows with them. It also drops when pawns leave or die, while the number of created paths doesn't.

## To make pawns cheaper, patch the trackers that `Pawn.Tick` calls, not `Pawn.Tick`
<!-- checked: 1.6, 1.7 -->

**Do:** with 100 or more pawns, look at these first:

1. `Pawn_NeedsTracker.NeedsTrackerTickInterval`: every need, every 150 ticks.
2. The think tree (`Pawn_JobTracker`, `ThinkNode`).
3. `Pawn_PathFollower.PatherTick`, for pawns that move.
4. `Pawn_HealthTracker.HealthTick` and `HealthTickInterval`, for pawns with many hediffs.

If a kind of pawn can do without needs, as mechs or custom races with `<needsRest>false</needsRest>` in `<race>`, set `__result` to `false` in a postfix on `Pawn_NeedsTracker.ShouldHaveNeed` for its `Food`, `Rest`, `Joy`, `Beauty` or `Comfort`. The pawn then doesn't have the need, and it doesn't tick.

**Why:** `Pawn.Tick` itself mostly calls the trackers.

**Unverified:** the order of the list, and that skipping needs gains the most, were not measured. Profile a colony with 100 or more pawns before relying on them.

## `MapComponentTick` stops while the game is paused: use `MapComponentUpdate` for what the player waits for
<!-- hint cs: override void MapComponentTick\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** a loading indicator keeps turning, but the work behind it goes on only when the game is unpaused.

**Do:** override `MapComponentUpdate()`, which runs every frame, and limit how often it works with `Time.realtimeSinceStartup`, not `TicksGame`. Keep `MapComponentTick` for what depends on game time, such as moods, hediffs or growth.

**Why:** a player can start things while paused, from dev mode, the inspect pane or the mod options. No tick runs then, and `Find.TickManager.TicksGame` stands still.

## Cache an `AccessTools.TypeByName` that can be null with a separate 'searched' flag
<!-- hint cs: \bAccessTools\.TypeByName\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** the frame rate drops when an optional mod isn't active.

**Do:**

```csharp
static bool optionalTypeSearched;
static Type? optionalType;

static Type? GetOptionalType()
{
    if (!optionalTypeSearched)
    {
        optionalTypeSearched = true;
        optionalType = AccessTools.TypeByName("OptionalMod.SomeClass");
    }
    return optionalType;
}
```

**Why:** with only a null check, a missing type is searched again on every call, through all types of all loaded assemblies.

## In a patch on `Projectile.Tick` or similar, check a flag that is cached per map before any search
<!-- hint cs: \[HarmonyPatch\([^\n]*\b(Tick|TickInterval)\b -->
<!-- checked: 1.6, 1.7 -->

**Symptom:** the frame rate drops in large fights late in the game.

**Do:** keep a `bool` on a `MapComponent` that says whether the effect matters on that map, and refresh it in `MapComponentTick`. Read it first in the patch, and return if it is false. Only then look for pawns nearby. Go through `hediffSet.hediffs` with a `for` loop, not `OfType<T>().FirstOrDefault()`, which allocates on every call.

**Why:** the patch runs for every projectile on every tick. A loop over `map.mapPawns.AllPawnsSpawned` there multiplies the two numbers. A flag for the whole world isn't enough, since something far away would then cost every map.
