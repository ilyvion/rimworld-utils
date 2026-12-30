// TickingTests.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using DevTools.Testing;
using static ilyvion.TestKit.TestScene;

namespace TestKit.Tests;

public sealed class TickingTests
{
    public TickingTests() => Reset();

    [Fact]
    public void TickUntilStopsOnTheTickThatMeetsTheCondition()
    {
        RunToEnd(TickUntil(() => Ticks >= 70, 1000, "70 ticks passed"));

        Assert.Equal(70, Ticks);
        Assert.Equal([60], Frames);
        Assert.Empty(Test.Failures);
    }

    [Fact]
    public void TickUntilDoesNotTickWhenTheConditionAlreadyHolds()
    {
        RunToEnd(TickUntil(() => true, 0, "it held"));

        Assert.Equal(0, Ticks);
        Assert.Empty(Test.Failures);
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public void TickUntilAcceptsAConditionMetOnTheLastAllowedTick(bool checkEveryTick)
    {
        RunToEnd(TickUntil(() => Ticks >= 90, 90, () => "in time", checkEveryTick: checkEveryTick));

        Assert.Equal(90, Ticks);
        Assert.Empty(Test.Failures);
    }

    [Fact]
    public void TickUntilFailsTheTestAfterExactlyTheAllowedTicks()
    {
        RunToEnd(TickUntil(() => false, 90, "pigs fly"));

        Assert.Equal(90, Ticks);
        Assert.Equal(["Timed out after 90 ticks waiting until pigs fly"], Test.Failures);
    }

    [Fact]
    public void TickUntilWithoutADescriptionTimesOutSilently()
    {
        RunToEnd(TickUntil(() => false, 90));

        Assert.Equal(90, Ticks);
        Assert.Empty(Test.Failures);
    }

    [Fact]
    public void TickUntilCanCheckTheConditionOnlyOnceAFrame()
    {
        var checks = 0;
        RunToEnd(
            TickUntil(
                () =>
                {
                    checks++;
                    return Ticks >= 70;
                },
                1000,
                checkEveryTick: false
            )
        );

        Assert.Equal(120, Ticks);
        Assert.Equal([60, 120], Frames);
        Assert.Equal(3, checks);
    }

    [Theory]
    [InlineData(0)]
    [InlineData(5)]
    public void TickUntilFailsTheTestOnceTheGamePauses(int pauseAtTick)
    {
        Reset(pauseAtTick);

        RunToEnd(TickUntil(() => false, 1000, "pigs fly", failIfPaused: true));

        Assert.Equal(pauseAtTick, Ticks);
        Assert.Equal(["The game paused while waiting until pigs fly"], Test.Failures);
    }

    [Fact]
    public void TickUntilAcceptsAConditionMetByTheTickThatPausesTheGame()
    {
        Reset(pauseAtTick: 5);

        RunToEnd(TickUntil(() => Ticks >= 5, 1000, "5 ticks passed", failIfPaused: true));

        Assert.Equal(5, Ticks);
        Assert.Empty(Test.Failures);
    }

    [Fact]
    public void TickUntilTicksAPausedGameUnlessToldOtherwise()
    {
        Reset(pauseAtTick: 0);

        RunToEnd(TickUntil(() => Ticks >= 5, 1000, "5 ticks passed"));

        Assert.Equal(5, Ticks);
        Assert.Empty(Test.Failures);
    }

    [Fact]
    public void TickForRunsThatManyTicksAndPassesAFrameEvery60()
    {
        RunToEnd(TickFor(150));

        Assert.Equal(150, Ticks);
        Assert.Equal([60, 120], Frames);
    }

    [Theory]
    [InlineData(true, 5)]
    [InlineData(false, 150)]
    public void TickForStopsAtAPauseOnlyWhenAskedTo(bool stopIfPaused, int expectedTicks)
    {
        Reset(pauseAtTick: 5);

        RunToEnd(TickFor(150, stopIfPaused));

        Assert.Equal(expectedTicks, Ticks);
    }
}
