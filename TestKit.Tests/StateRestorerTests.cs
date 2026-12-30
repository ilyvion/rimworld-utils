// StateRestorerTests.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

namespace TestKit.Tests;

public sealed class StateRestorerTests
{
    [Fact]
    public void SetPutsBackTheValueFromBeforeOnDispose()
    {
        var value = 1;
        using (var restorer = new StateRestorer())
        {
            restorer.Set(() => value, v => value = v, 2);
            Assert.Equal(2, value);
        }
        Assert.Equal(1, value);
    }

    [Fact]
    public void SettingTheSameValueTwicePutsBackTheFirstOne()
    {
        var value = 1;
        using (var restorer = new StateRestorer())
        {
            restorer.Set(() => value, v => value = v, 2);
            restorer.Set(() => value, v => value = v, 3);
        }
        Assert.Equal(1, value);
    }

    [Fact]
    public void RestoresRunNewestFirst()
    {
        List<string> order = [];
        using (var restorer = new StateRestorer())
        {
            restorer.OnDispose(() => order.Add("first"));
            restorer.OnDispose(() => order.Add("second"));
            restorer.OnDispose(() => order.Add("third"));
        }
        Assert.Equal(["third", "second", "first"], order);
    }

    [Fact]
    public void AThrowingRestoreIsLoggedAndTheRestStillRun()
    {
        var restored = false;
        using var restorer = new StateRestorer();
        restorer.OnDispose(() => restored = true);
        restorer.OnDispose(() => throw new InvalidOperationException("broken restore"));

        var errors = LogCapture.Errors(restorer.Dispose);

        Assert.True(restored);
        Assert.Contains("broken restore", Assert.Single(errors), StringComparison.Ordinal);
    }

    [Fact]
    public void AValueWhoseSetterThrowsIsStillPutBack()
    {
        var value = 1;
        using var restorer = new StateRestorer();
        void SetOrThrow(int v)
        {
            value = v;
            if (v == 2)
            {
                throw new InvalidOperationException();
            }
        }

        _ = Assert.Throws<InvalidOperationException>(() =>
            restorer.Set(() => value, SetOrThrow, 2)
        );
        restorer.Dispose();

        Assert.Equal(1, value);
    }

    [Fact]
    public void DisposingAgainRestoresNothingMore()
    {
        var restores = 0;
        using var restorer = new StateRestorer();
        restorer.OnDispose(() => restores++);

        restorer.Dispose();
        restorer.Dispose();

        Assert.Equal(1, restores);
    }
}
