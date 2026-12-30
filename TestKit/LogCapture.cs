// LogCapture.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using DevTools.Testing;

namespace ilyvion.TestKit;

/// <summary>Records what the game logs while an action runs.</summary>
internal static class LogCapture
{
    /// <summary>Runs <paramref name="action"/> and returns every message logged meanwhile.</summary>
    internal static List<(string Message, LogType Type)> Run(Action action)
    {
        List<(string, LogType)> messages = [];
        void Record(string message, string stackTrace, LogType type)
        {
            messages.Add((message, type));
        }

        Application.logMessageReceived += Record;
        try
        {
            action();
        }
        finally
        {
            Application.logMessageReceived -= Record;
        }
        return messages;
    }

    /// <summary>
    /// Runs <paramref name="action"/> with these logging preferences and returns every message
    /// logged meanwhile. Sets the fields directly because turning <see cref="Prefs.DevMode"/> off
    /// also turns <see cref="Prefs.LogVerbose"/> off and resets other dev-only preferences.
    /// </summary>
    internal static List<string> Run(bool logVerbose, bool devMode, Action action)
    {
        using var restorer = new StateRestorer();
        restorer.Set(() => Prefs.data.logVerbose, v => Prefs.data.logVerbose = v, logVerbose);
        restorer.Set(() => Prefs.data.devMode, v => Prefs.data.devMode = v, devMode);
        return [.. Run(action).Select(m => m.Message)];
    }

    /// <summary>Runs <paramref name="action"/> and returns the errors and exceptions it logged.</summary>
    internal static List<string> Errors(Action action) =>
        [
            .. Run(action)
                .Where(m => m.Type is LogType.Error or LogType.Exception)
                .Select(m => m.Message),
        ];

    internal static void ExpectTracedAsVerbose(List<string> log, IEnumerable<string> traces)
    {
        foreach (var trace in traces)
        {
            Expect.IsTrue(
                log.Any(message =>
                    message.Contains("[VERBOSE]", StringComparison.Ordinal)
                    && message.Contains(trace, StringComparison.Ordinal)
                ),
                $"Not logged: {trace}"
            );
        }
    }

    internal static void ExpectNotTraced(List<string> log, IEnumerable<string> traces)
    {
        foreach (var trace in traces)
        {
            Expect.IsFalse(
                log.Any(message => message.Contains(trace, StringComparison.Ordinal)),
                $"Logged: {trace}"
            );
        }
    }
}
