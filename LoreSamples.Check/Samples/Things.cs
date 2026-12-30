// Things.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

namespace LoreSamples.Things.BlueprintStuff
{
    static class Sample
    {
        static void Run(ThingDef def, ThingDef? stuff)
        {
            // sample: things.md: Pass `stuff` to `PlaceBlueprintForBuild`
        }
    }
}

namespace LoreSamples.Things.ZoneCells
{
    static class Sample
    {
        // sample: things.md: Before `Zone.AddCell`
    }
}

namespace LoreSamples.Things.FrameWithoutWork
{
    // sample: things.md: A frame with a WorkToBuild of 0
}

namespace LoreSamples.Things.StrongerHediff
{
    static class Sample
    {
        static void Run(Pawn pawn, HediffDef def)
        {
            // sample: things.md: To make a hediff stronger with each event
        }
    }
}

namespace LoreSamples.Things.TravellingGroup
{
    using RimWorld.Planet;

    class YourArmy : Caravan { }

    class YourArrivalAction : CaravanArrivalAction
    {
        public override string Label => "";

        public override string ReportString => "";

        public override void Arrived(Caravan caravan) { }
    }

    static class MyDefOf
    {
        public static WorldObjectDef YourArmy = null!;
    }

    static class Sample
    {
        static void Run(
            PlanetTile startTile,
            PlanetTile targetTile,
            Faction faction,
            List<Pawn> pawns
        )
        {
            // sample: things.md: For an NPC group that travels the world map
        }
    }
}

namespace LoreSamples.Things.FloatingThing
{
    class Sample : ThingWithComps
    {
        float bobPhase;

        // sample: things.md: Move a floating thing on z, not y
    }
}
