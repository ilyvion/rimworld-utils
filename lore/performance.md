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

## On 1.7, measure with the debug action 'Frame profiler', and name parts of a method with `FrameProfiler.Scope`
<!-- hint cs: \bStopwatch\.(StartNew|GetTimestamp)\b -->
<!-- hint search: \bFrameProfiler\b -->
<!-- checked: 1.6, 1.7 -->

**Do:** open 'Frame profiler' in the debug actions menu, in a game or in the main menu. It has a call tree, a flame graph, the slowest frames and allocations. It records while the window is open.

- **Whole methods, without changing code:** in the window's settings, under 'INSTRUMENTATION', turn on 'Enabled', which is off by default, and add the mod to 'Filters', which only has the game's own code at first. A filter is `Assembly!Type.Full.Name::Method`, with `*` and `?` as wildcards, such as `MyMod!*`. 'Assemblies...' lists the assemblies of the running mods and each one's Harmony prefixes, postfixes and finalizers, but not its transpilers. Harmony's own assemblies are always left out.
- **Parts of a method, or a name of your own:** use a scope (namespace `Waylith.Profiling`, 1.7 only). Give it a constant text, and dispose it on the same thread, before any `yield return`:

```csharp
static void Postfix()
{
    using (FrameProfiler.Scope("MyMod: CanReserve patch"))
    {
        // ...
    }
}
```

- **On all versions:** `IlyvionMod.Profile("CanReserve patch")` of ilyvion's Laboratory 0.39.0 makes the same scope on 1.7, with the mod's name in front, and also shows average times in the Laboratory's mod health window. Without the Laboratory, put the scope in `#if v1_7_OR_GREATER`. 1.6 has no such profiler.
- **Threads:** only the main thread is recorded until 'Main thread only' is turned off in the settings.

**Why:** a scope does nothing but a few checks while the profiler isn't recording. Automatically timed calls under 5 µs that allocate nothing are dropped, and their time counts for the caller. With 'Auto-mute trivial scopes', a method with 2,000 or more dropped calls and few longer ones is no longer timed. Neither happens to scopes in code, however short they are.

## `ProfilerBlock` measures nothing, and on 1.7 neither do `ProfilerMarker` and `Profiler.BeginSample`
<!-- hint cs: \b(ProfilerBlock|ProfilerMarker|Profiler\.BeginSample)\b -->
<!-- hint search: \b(ProfilerBlock|ProfilerMarker)\b -->
<!-- checked: 1.6, 1.7 -->

**Do:** don't use them to measure a mod, and don't expect the scopes that the game makes with `ProfilerBlock` in a profiler. On 1.7, use `FrameProfiler.Scope`, as in "On 1.7, measure with the debug action 'Frame profiler', and name parts of a method with `FrameProfiler.Scope`".

**Why:** the constructor and `Dispose` of `Verse.ProfilerBlock` are empty on 1.6 and 1.7. On 1.7, so are Unity's `ProfilerMarker` and `Profiler.BeginSample`. On both versions, calls to `Profiler.BeginSample` are left out when the mod is compiled, unless it defines `ENABLE_PROFILER` (`[Conditional("ENABLE_PROFILER")]`).

**Unverified:** whether `ProfilerMarker.Auto()` records anything on 1.6. It calls Unity's native code, which the decompiler can't show; attaching Unity's profiler to the game would.

## Before 1.7, `GetType().Assembly` and returning structs over 16 bytes are slow in code that runs very often
<!-- hint cs: \bGetType\(\)\.Assembly\b -->
<!-- checked: 1.6, 1.7 -->

**Do:** in code that runs thousands of times per frame or tick, look `GetType().Assembly` up once and keep it in a field. Don't pass a larger struct back through several small methods there: keep it at 16 bytes or less, or return a class instance that already exists. Leave other code as it is, since the difference is only nanoseconds per call.

| Per call | 1.6 | 1.7 |
| --- | --- | --- |
| `GetType().Assembly` | 155 ns | 12 ns |
| Returning a struct of 24 bytes with references, for each method that it is returned through and that isn't inlined | 18 ns | 1 ns |
| The same with 16 bytes | 8 ns | 1 ns |

**Why:** the Mono runtime of 1.6 is slower at both than .NET on 1.7. The times were measured in the game on a single computer with Linux, in optimized code, with loops of 200,000 calls, so expect other numbers elsewhere.

**Unverified:** Windows, 1.3 to 1.5, and why returning the struct is slow on Mono. It may return up to 16 bytes in registers.
