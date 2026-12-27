using DevTools;
using DevTools.Testing;
using RimWorld.Planet;

namespace ilyvion.TestKit;

/// <summary>
/// A disposable live-map scene for a DevTools <c>TestType.Playing</c> test, used directly or as a
/// mod's own scene's base: <c>using var scene = new MyScene(Find.CurrentMap);</c>. All <c>Playing</c> fixtures share one
/// world and map, so <see cref="Dispose"/> puts back everything the scene changed: it runs
/// <see cref="CleanUp"/>, ends and removes new quests, destroys tracked things and then every
/// other new thing on <see cref="Map"/>, removes new letters, clears the selection, undoes every
/// <see cref="Set{T}"/>/<see cref="OnDispose"/> newest first, and closes new windows. New zones,
/// areas and designations on <see cref="Map"/> that are still there then are removed and fail the
/// test. So are new maps and world objects, by a test's outermost scene, which also discards new
/// world pawns. A step that throws is logged, which fails the test, and the rest still run.
/// </summary>
/// <remarks>
/// The scene pauses the game; advance time with the <c>TickUntil</c> and <see cref="TickFor"/>
/// helpers, which tick the game directly so a run doesn't depend on game speed.
/// </remarks>
[System.Diagnostics.CodeAnalysis.SuppressMessage(
    "Performance",
    "CA1852:Seal internal types",
    Justification = "Shared source; other test assemblies derive their scenes from it."
)]
internal class TestScene : IDisposable
{
    internal const int TicksPerFrame = 60;

    private const int SweepPasses = 5;
    private const int MaxPawnGenerationAttempts = 1000;

    // Far enough out that no autosave happens during a test. Saving the shared test world logs
    // warnings about what earlier tests removed, which would fail whichever test it lands in.
    private const float NoAutosaveIntervalDays = 1000f;

    // Open scenes, outermost first. A test can open a scene inside another, e.g. one per map.
    private static readonly List<TestScene> open = [];

    private readonly ITestGroup? owner;
    private readonly HashSet<Thing> thingsBefore;
    private readonly HashSet<Letter> lettersBefore;
    private readonly HashSet<Quest> questsBefore;
    private readonly HashSet<Window> windowsBefore;
    private readonly HashSet<Zone> zonesBefore;
    private readonly HashSet<Area> areasBefore;
    private readonly HashSet<Designation> designationsBefore;

    // Null in a scene inside another: what it adds to the world can outlive it, up to the end of
    // the outermost scene.
    private readonly WorldSnapshot? worldBefore;
    private readonly List<Thing> tracked = [];
    private readonly StateRestorer restorer = new();
    private Dictionary<IntVec3, bool>? homeBefore;
    private bool randomEventsDisabled;
    private bool disposed;

    // The game draws from Rand every frame as well as every tick, and how many frames pass depends
    // on wall-clock time, so a scene with its own random state sets it aside while a frame passes.
    private bool ownRand;
    private uint runSeed;
    private ulong randStateOutsideScene;

    // The test whose scenes UseOwnRand() last seeded, and how many it seeded.
    private static ITestGroup? seededTest;
    private static int seededScenesInTest;
    private ulong sceneRandState;
    private bool sceneRandSetAside;

    internal Map Map { get; }

    /// <summary>Ticks this scene's tick helpers have run.</summary>
    internal int TicksElapsed { get; private set; }

    /// <summary>
    /// Whether the time speed is set to paused. <see cref="TickManager.Paused"/> is also true while
    /// an open window force-pauses the game.
    /// </summary>
    internal static bool IsPaused => Find.TickManager.CurTimeSpeed == TimeSpeed.Paused;

    internal TestScene(Map map)
    {
        // A scene whose constructor threw was never disposed; clean it up so its changes don't
        // leak into this test as well.
        owner = Test.Current;
        DisposeLeftoverScenes(scene => scene.owner != owner);

        Map = map;
        thingsBefore = [.. map.listerThings.AllThings];
        lettersBefore = [.. Find.LetterStack.LettersListForReading];
        questsBefore = [.. Find.QuestManager.QuestsListForReading];
        windowsBefore = [.. Find.WindowStack.Windows];
        zonesBefore = [.. map.zoneManager.AllZones];
        areasBefore = [.. map.areaManager.AllAreas];
        designationsBefore = [.. map.designationManager.AllDesignations];
        worldBefore = open.Count == 0 ? new WorldSnapshot() : null;

        // Only the test advances time, so the game's own ticking can't land between its ticks.
        Set(
            () => Find.TickManager.CurTimeSpeed,
            speed => Find.TickManager.CurTimeSpeed = speed,
            TimeSpeed.Paused
        );
        open.Add(this);
    }

    /// <summary>
    /// Undoes what the subclass changed that the base doesn't know about. Runs first in
    /// <see cref="Dispose"/>, before anything is destroyed.
    /// </summary>
    protected virtual void CleanUp() { }

    /// <summary>
    /// Whether <paramref name="map"/>, made during the scene, stays after it along with its world
    /// object, because something else removes them.
    /// </summary>
    protected virtual bool OutlivesScene(Map map) => false;

    #region Shared state

    /// <summary>Sets a value through <paramref name="set"/>, putting back the current one on dispose.</summary>
    internal void Set<T>(Func<T> get, Action<T> set, T value) => restorer.Set(get, set, value);

    /// <summary>Runs <paramref name="restore"/> on dispose, after the map is cleaned up.</summary>
    internal void OnDispose(Action restore) => restorer.OnDispose(restore);

    /// <summary>
    /// Turns off the storyteller and random mental states, and drops queued incidents on every tick
    /// and on dispose. Random incidents put pawns and items on the map mid-test, and colonists in a
    /// mental break don't work.
    /// </summary>
    internal void DisableRandomEvents()
    {
        Set(() => DebugSettings.enableStoryteller, v => DebugSettings.enableStoryteller = v, false);
        Set(
            () => DebugSettings.enableRandomMentalStates,
            v => DebugSettings.enableRandomMentalStates = v,
            false
        );
        Find.Storyteller.incidentQueue.Clear();
        randomEventsDisabled = true;
    }

    /// <summary>Keeps autosave from running during the scene.</summary>
    internal void DisableAutosave()
    {
        // The ticks a scene runs count towards the next autosave, which would otherwise be due as
        // soon as the normal interval is back and land in the next test.
        OnDispose(() => Find.Autosaver.ticksSinceSave = 0);
        Set(
            () => Prefs.AutosaveIntervalDays,
            v => Prefs.AutosaveIntervalDays = v,
            NoAutosaveIntervalDays
        );
    }

    /// <summary>
    /// Gives the scene its own random state, starting from <paramref name="seed"/>, so every run of
    /// a test draws the same numbers. The tick helpers set it aside while a frame passes.
    /// </summary>
    internal void UseOwnRand(ulong seed)
    {
        if (!ownRand)
        {
            runSeed =
                open.FirstOrDefault(scene => scene != this && scene.ownRand)?.runSeed
                ?? RandBlockPersistent.CurrentSeed;
            randStateOutsideScene = Rand.StateCompressed;
        }
        Rand.StateCompressed = seed;
        ownRand = true;
    }

    /// <summary>
    /// Like <see cref="UseOwnRand(ulong)"/>, with a seed made from the run seed (logged at the top
    /// of <c>Test.log</c>), the test's full name and how many of the test's scenes called this
    /// before. Each run draws different numbers, and a run with the same run seed
    /// (<c>run_tests.sh --seed</c>) draws the same ones for this test whatever else runs.
    /// </summary>
    internal void UseOwnRand()
    {
        if (owner != seededTest)
        {
            seededTest = owner;
            seededScenesInTest = 0;
        }
        var runSeed = ownRand
            ? this.runSeed
            : open.FirstOrDefault(scene => scene != this && scene.ownRand)?.runSeed
                ?? RandBlockPersistent.CurrentSeed;
        UseOwnRand(
            OwnRandSeed(runSeed, owner?.TestCase.FullName ?? string.Empty, seededScenesInTest++)
        );
    }

    /// <summary>
    /// The seed <see cref="UseOwnRand()"/> gives the <paramref name="sceneIndex"/>th scene of the
    /// test named <paramref name="testName"/> in a run with <paramref name="runSeed"/>.
    /// </summary>
    internal static ulong OwnRandSeed(uint runSeed, string testName, int sceneIndex) =>
        unchecked(
            (uint)
                Gen.HashCombineInt(
                    Gen.HashCombineInt((int)runSeed, GenText.StableStringHash(testName)),
                    sceneIndex
                )
        );

    /// <summary>Sets whether <paramref name="cell"/> is in the home area until dispose.</summary>
    internal void SetHome(IntVec3 cell, bool value)
    {
        var home = Map.areaManager.Home;
        if (homeBefore is not { } before)
        {
            before = homeBefore = [];
            OnDispose(() =>
            {
                foreach (var (homeCell, wasHome) in before)
                {
                    home[homeCell] = wasHome;
                }
            });
        }
        _ = before.TryAdd(cell, home[cell]);
        home[cell] = value;
    }

    /// <summary>Adds <paramref name="cells"/> to the home area until dispose.</summary>
    internal void AddToHome(IEnumerable<IntVec3> cells)
    {
        foreach (var cell in cells)
        {
            SetHome(cell, true);
        }
    }

    #endregion

    #region Things and pawns

    /// <summary>Destroys <paramref name="thing"/> on dispose, along with its corpse if it's a pawn.</summary>
    internal T Track<T>(T thing)
        where T : Thing
    {
        tracked.Add(thing);
        return thing;
    }

    /// <summary>
    /// Makes a thing of <paramref name="def"/>, of its default stuff unless
    /// <paramref name="stuff"/> is given, owned by <paramref name="faction"/> if it can have one.
    /// It isn't tracked until spawned with <c>Spawn</c> or passed to <see cref="Track{T}"/>.
    /// </summary>
    internal static Thing MakeThing(
        ThingDef def,
        ThingDef? stuff = null,
        int count = 1,
        Faction? faction = null
    )
    {
        var thing = ThingMaker.MakeThing(
            def,
            stuff ?? (def.MadeFromStuff ? GenStuff.DefaultStuffFor(def) : null)
        );
        thing.stackCount = count;
        if (faction != null && def.CanHaveFaction)
        {
            thing.SetFaction(faction);
        }
        return thing;
    }

    /// <summary>Spawns a new thing of <paramref name="def"/>; see <see cref="MakeThing"/>.</summary>
    internal Thing Spawn(
        ThingDef def,
        IntVec3 cell,
        ThingDef? stuff = null,
        int count = 1,
        Faction? faction = null,
        Rot4? rotation = null
    ) => Spawn(MakeThing(def, stuff, count, faction), cell, rotation);

    /// <summary>
    /// Spawns <paramref name="thing"/> and tracks it. Returns what was spawned, which for a stack
    /// absorbed into one already on the cell is that stack.
    /// </summary>
    internal T Spawn<T>(T thing, IntVec3 cell, Rot4? rotation = null)
        where T : Thing => Track((T)GenSpawn.Spawn(thing, cell, Map, rotation ?? Rot4.North));

    /// <summary>
    /// Spawns <paramref name="pawn"/> on <paramref name="cell"/>, or on a walkable cell within
    /// <paramref name="radius"/> of the map center, and tracks it.
    /// </summary>
    internal Pawn SpawnPawn(Pawn pawn, IntVec3? cell = null, int radius = 8) =>
        Spawn(pawn, cell ?? CellFinder.RandomClosewalkCellNear(Map.Center, Map, radius));

    /// <summary>Generates and spawns a player colonist; see <see cref="GeneratePawn"/>.</summary>
    internal Pawn SpawnColonist(IntVec3? cell = null, Predicate<Pawn>? accept = null) =>
        SpawnPawn(GeneratePawn(PawnKindDefOf.Colonist, Faction.OfPlayer, accept), cell);

    /// <summary>
    /// Generates pawns until one satisfies <paramref name="accept"/>. Random pawns can lack a work
    /// type, capacity or age a test needs, which would make it depend on luck. Rejected pawns are
    /// discarded, so <paramref name="accept"/> must not keep them for later use.
    /// </summary>
    internal static Pawn GeneratePawn(
        PawnKindDef kind,
        Faction? faction,
        Predicate<Pawn>? accept = null
    )
    {
        for (var attempt = 0; ; attempt++)
        {
            var pawn = PawnGenerator.GeneratePawn(kind, faction);
            if (accept == null || accept(pawn))
            {
                return pawn;
            }
            // Generation can give existing pawns relations to this one. Discarding it removes them;
            // otherwise they'd be saved without the pawn they point to, which fails loading.
            Find.WorldPawns.PassToWorld(pawn, PawnDiscardDecideMode.Discard);
            if (attempt >= MaxPawnGenerationAttempts)
            {
                throw new InvalidOperationException(
                    $"No acceptable {kind.defName} in {MaxPawnGenerationAttempts} attempts"
                );
            }
        }
    }

    /// <summary>Lets <paramref name="pawn"/> do anything at every hour of the day.</summary>
    internal static void SetTimetableToAnything(Pawn pawn)
    {
        for (var hour = 0; hour < GenDate.HoursPerDay; hour++)
        {
            pawn.timetable.SetAssignment(hour, TimeAssignmentDefOf.Anything);
        }
    }

    #endregion

    #region Time

    /// <summary>
    /// Ticks the game until <paramref name="condition"/> holds or <paramref name="maxTicks"/> have
    /// passed, letting a frame pass every <see cref="TicksPerFrame"/> ticks. With
    /// <paramref name="describe"/>, a timeout fails the test with "Timed out ... waiting until"
    /// and its text; without, it ends silently and the test's own assertions report it. With
    /// <paramref name="failIfPaused"/>, the test fails as soon as the game pauses. Without
    /// <paramref name="checkEveryTick"/>, the condition is only checked once per frame.
    /// </summary>
    internal static IEnumerator TickUntil(
        Func<bool> condition,
        int maxTicks,
        Func<string>? describe = null,
        bool failIfPaused = false,
        bool checkEveryTick = true
    )
    {
        yield return WaitForPlayerControl();
        var ticked = 0;
        while (!condition())
        {
            if (ticked >= maxTicks)
            {
                if (describe != null)
                {
                    Test.Fail($"Timed out after {ticked} ticks waiting until {describe()}");
                }
                yield break;
            }
            for (
                var i = 0;
                i < TicksPerFrame
                    && ticked < maxTicks
                    && !(failIfPaused && IsPaused)
                    && (!checkEveryTick || !condition());
                i++
            )
            {
                DoTick();
                ticked++;
            }
            if (checkEveryTick && condition())
            {
                yield break;
            }
            if (failIfPaused && IsPaused)
            {
                Test.Fail(
                    $"The game paused while waiting until {describe?.Invoke() ?? "the condition held"}"
                );
                yield break;
            }
            yield return NextFrame();
        }
    }

    /// <summary>
    /// Ticks the game until <paramref name="condition"/> holds, failing the test with
    /// <paramref name="description"/> after <paramref name="maxTicks"/> ticks.
    /// </summary>
    internal static IEnumerator TickUntil(
        Func<bool> condition,
        int maxTicks,
        string description,
        bool failIfPaused = false
    ) => TickUntil(condition, maxTicks, () => description, failIfPaused);

    /// <summary>
    /// Ticks the game <paramref name="ticks"/> times, letting a frame pass every
    /// <see cref="TicksPerFrame"/> ticks. With <paramref name="stopIfPaused"/>, stops early once the
    /// game pauses.
    /// </summary>
    internal static IEnumerator TickFor(int ticks, bool stopIfPaused = false)
    {
        yield return WaitForPlayerControl();
        for (var ticked = 0; ticked < ticks && !(stopIfPaused && IsPaused); ticked++)
        {
            DoTick();
            if (ticked % TicksPerFrame == TicksPerFrame - 1)
            {
                yield return NextFrame();
            }
        }
    }

    /// <summary>
    /// Runs one game tick, counted in every open scene's <see cref="TicksElapsed"/>. With
    /// <see cref="DisableRandomEvents"/> on any open scene, drops queued incidents first: they fire
    /// even with the storyteller off, and the game queues one when the colony's last able colonist
    /// dies or is downed.
    /// </summary>
    internal static void DoTick()
    {
        if (open.Any(scene => scene.randomEventsDisabled))
        {
            Find.Storyteller.incidentQueue.Clear();
        }
        Find.TickManager.DoSingleTick();
        foreach (var scene in open)
        {
            scene.TicksElapsed++;
        }
    }

    /// <summary>
    /// Lets a frame pass. With <see cref="UseOwnRand(ulong)"/> on any open scene, the game's per-frame work
    /// draws from the random state outside the outermost such scene. Tests let frames pass only
    /// through this or the tick helpers.
    /// </summary>
    internal static IEnumerator NextFrame()
    {
        var scene = open.FirstOrDefault(scene => scene.ownRand);
        if (scene == null)
        {
            yield return null;
            yield break;
        }
        scene.sceneRandState = Rand.StateCompressed;
        Rand.StateCompressed = scene.randStateOutsideScene;
        scene.sceneRandSetAside = true;
        yield return null;
        scene.randStateOutsideScene = Rand.StateCompressed;
        Rand.StateCompressed = scene.sceneRandState;
        scene.sceneRandSetAside = false;
    }

    /// <summary>Waits out the fade-in after a new game starts, during which pause requests are ignored.</summary>
    internal static IEnumerator WaitForPlayerControl()
    {
        while (!Current.Game.PlayerHasControl)
        {
            yield return NextFrame();
        }
    }

    #endregion

    #region Dispose

    /// <summary>
    /// Disposes the open scenes matching <paramref name="isLeftover"/> (all of them without it),
    /// innermost first, and fails the test if there were any.
    /// </summary>
    internal static void DisposeLeftoverScenes(Func<TestScene, bool>? isLeftover = null)
    {
        var leftovers = open.Where(isLeftover ?? (_ => true)).ToList();
        if (leftovers.Count == 0)
        {
            return;
        }
        for (var i = leftovers.Count - 1; i >= 0; i--)
        {
            leftovers[i].Dispose();
        }
        Test.Fail("An earlier test didn't dispose its scene");
    }

    public void Dispose()
    {
        if (disposed)
        {
            return;
        }
        disposed = true;
        _ = open.Remove(this);

        RunCleanupStep(CleanUp);
        RunCleanupStep(EndNewQuests);
        RunCleanupStep(DestroyTrackedThings);
        RunCleanupStep(DestroyNewThings);
        RunCleanupStep(RemoveNewLetters);
        RunCleanupStep(Find.Selector.ClearSelection);
        if (randomEventsDisabled)
        {
            // Removing pawns can queue an incident too.
            RunCleanupStep(Find.Storyteller.incidentQueue.Clear);
        }
        if (ownRand && !sceneRandSetAside)
        {
            Rand.StateCompressed = randStateOutsideScene;
        }
        restorer.Dispose();
        RunCleanupStep(CloseNewWindows);

        var leftovers = RemoveLeftovers();
        // Destroying a pawn makes it a dead world pawn, and so does removing the map it's on.
        RunCleanupStep(DiscardNewWorldPawns);
        if (leftovers.Count > 0)
        {
            Test.Fail($"The scene left behind: {string.Join(", ", leftovers)}");
        }
    }

    // The logged error fails the test.
    private static void RunCleanupStep(Action step)
    {
        try
        {
            step();
        }
        catch (Exception exception)
        {
            Log.Error($"Cleaning up after a test failed: {exception}");
        }
    }

    // Only ongoing quests are ended: ending a finished one logs "Tried to resolve a historical
    // quest", which fails the test.
    private void EndNewQuests()
    {
        foreach (var quest in Find.QuestManager.QuestsListForReading.ToList())
        {
            if (questsBefore.Contains(quest))
            {
                continue;
            }
            if (quest.State == QuestState.Ongoing)
            {
                quest.End(QuestEndOutcome.Unknown, sendLetter: false);
            }
            RemoveQuestAlerts(quest);
            Find.QuestManager.Remove(quest);
        }
    }

    /// <summary>
    /// Drops the quest's alerts from the alerts readout. The readout only drops a quest part's alert
    /// while it can still find the quest in the quest manager, so a quest removed first would leave
    /// its alert on screen for good.
    /// </summary>
    internal static void RemoveQuestAlerts(Quest quest)
    {
        if (Find.UIRoot is not UIRoot_Play root)
        {
            return;
        }
        foreach (var part in quest.PartsListForReading.OfType<QuestPartActivable>())
        {
            if (part.CachedAlert is { } alert)
            {
                _ = root.alerts.activeAlerts.Remove(alert);
            }
        }
    }

    private void DestroyTrackedThings()
    {
        foreach (var thing in tracked)
        {
            if (thing is Pawn { Corpse: { Destroyed: false } corpse })
            {
                corpse.Destroy();
            }
            if (!thing.Destroyed)
            {
                thing.Destroy();
            }
        }
        tracked.Clear();
    }

    // Destroying a pawn or a building drops whatever it holds onto the map, so new things are swept
    // in a few passes.
    private void DestroyNewThings()
    {
        for (var pass = 0; pass < SweepPasses; pass++)
        {
            var leftovers = NewThingsOnMap();
            if (leftovers.Count == 0)
            {
                return;
            }
            foreach (var thing in leftovers.Where(t => !t.Destroyed))
            {
                thing.Destroy();
            }
        }
        var remaining = NewThingsOnMap();
        Expect.IsEmpty(
            remaining,
            $"Could not clean up after the scene: {string.Join(", ", remaining.Take(10))}"
        );
    }

    private List<Thing> NewThingsOnMap() =>
        [
            .. Map.listerThings.AllThings.Where(thing =>
                !thing.Destroyed && thing.def.destroyable && !thingsBefore.Contains(thing)
            ),
        ];

    private void RemoveNewLetters()
    {
        foreach (var letter in Find.LetterStack.LettersListForReading.ToList())
        {
            if (!lettersBefore.Contains(letter))
            {
                Find.LetterStack.RemoveLetter(letter);
            }
        }
    }

    private void CloseNewWindows()
    {
        foreach (var window in Find.WindowStack.Windows.ToList())
        {
            if (!windowsBefore.Contains(window))
            {
                _ = Find.WindowStack.TryRemove(window, doCloseSound: false);
            }
        }
    }

    /// <summary>
    /// Removes the new zones, areas and designations on <see cref="Map"/> and, in the outermost
    /// scene, new maps and world objects. Returns a description of each.
    /// </summary>
    internal List<string> RemoveLeftovers()
    {
        List<string> removed = [];
        void Remove<T>(IEnumerable<T> leftovers, Func<T, string> describe, Action<T> remove)
        {
            foreach (var leftover in leftovers.ToList())
            {
                removed.Add(describe(leftover));
                RunCleanupStep(() => remove(leftover));
            }
        }

        Remove(
            Map.zoneManager.AllZones.Where(zone => !zonesBefore.Contains(zone)),
            zone => $"zone '{zone.label}'",
            zone => zone.Delete()
        );
        Remove(
            Map.areaManager.AllAreas.Where(area => area.Mutable && !areasBefore.Contains(area)),
            area => $"area '{area.Label}'",
            area => area.Delete()
        );
        Remove(
            Map.designationManager.AllDesignations.Where(designation =>
                !designationsBefore.Contains(designation)
            ),
            designation => $"designation {designation}",
            Map.designationManager.RemoveDesignation
        );
        if (worldBefore is { } before)
        {
            // Maps go first: a world object that still has its map removes it, notifying the player.
            Remove(
                Find.Maps.Where(map => !before.Maps.Contains(map) && !OutlivesScene(map)),
                map => $"map {map}",
                RemoveMap
            );
            Remove(
                Find.WorldObjects.AllWorldObjects.Where(worldObject =>
                    !before.WorldObjects.Contains(worldObject)
                    && !(worldObject is MapParent { Map: { } map } && OutlivesScene(map))
                ),
                worldObject => $"world object '{worldObject.Label}' ({worldObject.def.defName})",
                worldObject => worldObject.Destroy()
            );
        }
        return removed;
    }

    private static void RemoveMap(Map map)
    {
        if (map.IsPocketMap)
        {
            PocketMapUtility.DestroyPocketMap(map);
        }
        else
        {
            Current.Game.DeinitAndRemoveMap(map, notifyPlayer: false);
        }
    }

    // A pawn the game uses for something, like a faction's leader or an animal a settlement sells,
    // stays: its user would be left with a discarded pawn.
    private void DiscardNewWorldPawns()
    {
        if (worldBefore is not { } before)
        {
            return;
        }
        foreach (var pawn in Find.WorldPawns.AllPawnsAliveOrDead.ToList())
        {
            if (
                !before.WorldPawns.Contains(pawn)
                && !thingsBefore.Contains(pawn)
                && Find.WorldPawns.GetSituation(pawn)
                    is WorldPawnSituation.Free
                        or WorldPawnSituation.Dead
            )
            {
                Find.WorldPawns.RemoveAndDiscardPawnViaGC(pawn);
            }
        }
    }

    private sealed class WorldSnapshot
    {
        internal HashSet<Map> Maps { get; } = [.. Find.Maps];
        internal HashSet<WorldObject> WorldObjects { get; } =
        [.. Find.WorldObjects.AllWorldObjects];
        internal HashSet<Pawn> WorldPawns { get; } = [.. Find.WorldPawns.AllPawnsAliveOrDead];
    }

    #endregion
}
