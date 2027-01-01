// Other.cs
// Copyright (c) 2026–2027 Alexander Krivács Schrøder

namespace LoreSamples.Build.GraphicsInMapComponent
{
    class MyDataStructure { }

    class Sample(Map map) : MapComponent(map)
    {
        MyDataStructure? field;
        bool graphicsInitialized;

        static void InitGraphics() { }

        // sample: build.md: Don't call Unity graphics APIs in `MapComponent.FinalizeInit`
    }
}

namespace LoreSamples.Defs.NpcName
{
    static class Sample
    {
        // sample: defs.md: FactionDef has no `pawnNameMaker`
    }
}

namespace LoreSamples.Factions.HiddenFaction
{
    static class MyDefOf
    {
        public static FactionDef MyFaction = null!;
    }

    static class Sample
    {
        // sample: factions.md: Create a hidden faction when it is first needed
    }
}

// Before 1.7, the attribute is the Laboratory's.
#if v1_7_OR_GREATER || USE_LABORATORY
namespace LoreSamples.InjectedFields
{
    // sample: injected-fields.md: Add a field to a class you don't own

    class TradeShipData { }

    static class CreateOnFirstUse
    {
        static TradeShipData CreateData(TradeShip tradeShip) => new();

        // sample: injected-fields.md: An `Initializer` must give the same result
    }
}
#endif

namespace LoreSamples.Localization.TranslateVerbatim
{
    static class Sample
    {
        // sample: localization.md: `.Translate(args)` changes names and error messages
    }
}

namespace LoreSamples.Pawns.SendAway
{
    using RimWorld.Planet;

    static class Sample
    {
        static void Run(Pawn pawn, Map map)
        {
            // sample: pawns.md: To send a colonist away for a while
        }
    }
}

namespace LoreSamples.Performance.DisposePath
{
    using Verse.AI;

    static class Sample
    {
        static Job? TryGiveJob(Pawn pawn, Map map, LocalTargetInfo target)
        {
            // sample: performance.md: 'Leak suspected in object pool for PawnPaths'
            return null;
        }
    }
}

namespace LoreSamples.Performance.OptionalType
{
    static class Sample
    {
        // sample: performance.md: Cache an `AccessTools.TypeByName` that can be null
    }
}

#if v1_7_OR_GREATER
namespace LoreSamples.Performance.FrameProfilerScope
{
    using Waylith.Profiling;

    static class Sample
    {
        // sample: performance.md: On 1.7, measure with the debug action 'Frame profiler'
    }
}
#endif

namespace LoreSamples.Runtime17.Quitting
{
    static class Sample
    {
        // sample: runtime-17.md: On 1.7, `Application.quitting` doesn't come when the player closes the window
    }
}

namespace LoreSamples.Sounds.Loop
{
    using Verse.Sound;

    static class Sample
    {
        static void Run(SoundDef mySoundDef)
        {
            // sample: sounds.md: Start a looping sound with `MaintenanceType.None`
        }
    }
}

namespace LoreSamples.Sounds.CheckSustain
{
    using Verse.Sound;

    class Sample
    {
        bool triedToStart;
        Sustainer? sustainer;

        void Tick(Pawn pawn, SoundDef? sound)
        {
            // sample: sounds.md: Check `SoundDef.sustain` before `TrySpawnSustainer`
        }
    }
}

namespace LoreSamples.TestLoop.OncePerDay
{
    class Sample : GameComponent
    {
        int lastProcessedDay = -1;

        static void ProcessDay(int day) { }

        // sample: test-loop.md: Do once-per-day work in `GameComponentUpdate`
    }
}

namespace LoreSamples.Weather.SilenceMusic
{
    static class Sample
    {
        static void Run()
        {
            // sample: weather.md: Silence music from a GameCondition
        }
    }
}

namespace LoreSamples.Weather.ChangeAtOnce
{
    static class Sample
    {
        static void Run(Map map)
        {
            // sample: weather.md: Change the weather at once
        }
    }
}

namespace LoreSamples.WorldIncidents.StartCondition
{
    static class Sample
    {
        static void Run(Map map, int durationTicks)
        {
            // sample: world-incidents.md: Start a vanilla GameCondition
        }
    }
}

namespace LoreSamples.WorldIncidents.LeaderDeath
{
    // sample: world-incidents.md: Detect a faction leader's death
}
