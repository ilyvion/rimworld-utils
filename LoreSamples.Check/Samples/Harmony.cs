// Harmony.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

namespace LoreSamples.Harmony_.ReplaceCallSites
{
    // sample: harmony.md: Change specific call sites with a transpiler
}

namespace LoreSamples.Harmony_.CompOfThing
{
    static class Sample
    {
        static IEnumerable<Gizmo> Postfix(Thing __instance)
        {
            // sample: harmony.md: get a comp with `TryGetComp`
        }
    }
}

namespace LoreSamples.Harmony_.OverloadedMethods
{
    // sample: harmony.md: When patching an overloaded method #1
    static class ButtonText { }

    // sample: harmony.md: When patching an overloaded method #2
    static class ReceiveLetter { }
}

namespace LoreSamples.Harmony_.RefParameters
{
    // sample: harmony.md: To patch a method with `out` or `ref` parameters #1
    static class DoRecruit { }

    // sample: harmony.md: To patch a method with `out` or `ref` parameters #2
}

namespace LoreSamples.Harmony_.EveryOverride
{
    // sample: harmony.md: To patch every override of a method
}

namespace LoreSamples.Harmony_.UnpatchOwn
{
    static class Sample
    {
        static void Run(Harmony harmony)
        {
            // sample: harmony.md: `UnpatchAll(id)` also removes
        }
    }
}

namespace LoreSamples.Harmony_.OptionalMod
{
    static class Sample
    {
        // sample: harmony.md: Keep `typeof` of an optional mod's types out
    }
}

namespace LoreSamples.Harmony_.FilterSequence
{
    using static StandIns;

    static class StandIns
    {
        public static bool ShouldFilter() => true;

        public static bool ShouldKeep(Gizmo gizmo) => true;
    }

    // sample: harmony.md: Filter what a vanilla method iterates over
}

namespace LoreSamples.Harmony_.LimitReach
{
    using Verse.AI;
    using static StandIns;

    static class StandIns
    {
        public static bool ShouldConstrain => true;

        public static bool IsForbiddenZone(Map map, IntVec3 cell) => true;
    }

    // sample: harmony.md: To limit where AI pawns go
}

namespace LoreSamples.Harmony_.HidePawn
{
    using static StandIns;

    static class StandIns
    {
        public static bool ShouldHide(Pawn pawn) => true;
    }

    // sample: harmony.md: hide a pawn by patching
}
