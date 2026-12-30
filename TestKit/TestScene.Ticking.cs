// TestScene.Ticking.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using DevTools.Testing;

namespace ilyvion.TestKit;

// The loops of the tick helpers. TestKit.Tests compiles this file without the game, next to a
// TestScene of its own that counts ticks and frames, so it uses no game types.
internal partial class TestScene
{
    internal const int TicksPerFrame = 60;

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
}
