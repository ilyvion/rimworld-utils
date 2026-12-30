// TestSceneStub.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using DevTools.Testing;

// The stubs hold static state, as the game does.
[assembly: CollectionBehavior(DisableTestParallelization = true)]

namespace ilyvion.TestKit;

/// <summary>The rest of <c>TestScene</c> for its tick loops: counts ticks and frames.</summary>
internal sealed partial class TestScene
{
    internal static int Ticks { get; private set; }

    /// <summary>How many ticks had run when each frame passed.</summary>
    internal static List<int> Frames { get; } = [];

    internal static bool IsPaused { get; private set; }

    internal static bool PlayerHasControl { get; private set; }

    /// <summary>The tick that pauses the game, if any; 0 starts it paused.</summary>
    internal static int? PauseAtTick { get; private set; }

    internal static void Reset(int? pauseAtTick = null)
    {
        Ticks = 0;
        Frames.Clear();
        PauseAtTick = pauseAtTick;
        IsPaused = pauseAtTick == 0;
        PlayerHasControl = false;
        Test.Failures.Clear();
    }

    internal static void DoTick()
    {
        Assert.True(PlayerHasControl, "Ticked before the player had control");
        Ticks++;
        IsPaused |= Ticks == PauseAtTick;
    }

    internal static IEnumerator NextFrame()
    {
        Frames.Add(Ticks);
        yield return null;
    }

    internal static IEnumerator WaitForPlayerControl()
    {
        PlayerHasControl = true;
        yield break;
    }

    /// <summary>Runs a test coroutine to its end, along with the ones it yields.</summary>
    internal static void RunToEnd(IEnumerator coroutine)
    {
        while (coroutine.MoveNext())
        {
            if (coroutine.Current is IEnumerator inner)
            {
                RunToEnd(inner);
            }
        }
    }
}
