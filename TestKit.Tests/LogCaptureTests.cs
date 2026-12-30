// LogCaptureTests.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using DevTools.Testing;

namespace TestKit.Tests;

public sealed class LogCaptureTests
{
    public LogCaptureTests() => Test.Failures.Clear();

    [Fact]
    public void RunReturnsWhatWasLoggedMeanwhileInOrder()
    {
        Log.Message("before");
        var messages = LogCapture.Run(() =>
        {
            Log.Message("one");
            Log.Warning("two");
        });
        Log.Message("after");

        Assert.Equal([("one", LogType.Log), ("two", LogType.Warning)], messages);
    }

    [Fact]
    public void RunStopsListeningWhenTheActionThrows()
    {
        _ = Assert.Throws<InvalidOperationException>(() =>
            LogCapture.Run(() => throw new InvalidOperationException())
        );

        Assert.False(Application.HasLogListener);
    }

    [Fact]
    public void ErrorsLeavesOutMessagesAndWarnings()
    {
        var errors = LogCapture.Errors(() =>
        {
            Log.Message("message");
            Log.Warning("warning");
            Log.Error("error");
            Application.Log("exception", LogType.Exception);
        });

        Assert.Equal(["error", "exception"], errors);
    }

    [Theory]
    [InlineData(true, false)]
    [InlineData(false, true)]
    public void RunAppliesTheLoggingPreferencesOnlyMeanwhile(bool logVerbose, bool devMode)
    {
        Prefs.data.logVerbose = !logVerbose;
        Prefs.data.devMode = !devMode;

        var log = LogCapture.Run(
            logVerbose,
            devMode,
            () => Log.Message($"{Prefs.LogVerbose} {Prefs.DevMode}")
        );

        Assert.Equal([$"{logVerbose} {devMode}"], log);
        Assert.Equal(!logVerbose, Prefs.LogVerbose);
        Assert.Equal(!devMode, Prefs.DevMode);
    }

    [Fact]
    public void ExpectTracedAsVerboseFailsForEachTraceWithoutAVerboseMessage()
    {
        LogCapture.ExpectTracedAsVerbose(
            ["[VERBOSE] opened the door", "closed the door"],
            ["opened", "closed", "locked"]
        );

        Assert.Equal(["Not logged: closed", "Not logged: locked"], Test.Failures);
    }

    [Fact]
    public void ExpectNotTracedFailsForEachTraceThatWasLogged()
    {
        LogCapture.ExpectNotTraced(["closed the door"], ["opened", "closed"]);

        Assert.Equal(["Logged: closed"], Test.Failures);
    }
}
