// Stubs.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

// Stand-ins for the game, Unity and DevTools members that the linked TestKit files use.

namespace UnityEngine
{
    internal enum LogType
    {
        Error,
        Assert,
        Warning,
        Log,
        Exception,
    }

    internal static class Application
    {
        internal delegate void LogCallback(string condition, string stackTrace, LogType type);

        internal static event LogCallback? logMessageReceived;

        internal static bool HasLogListener => logMessageReceived != null;

        internal static void Log(string message, LogType type) =>
            logMessageReceived?.Invoke(message, string.Empty, type);
    }
}

namespace Verse
{
    internal static class Log
    {
        internal static void Message(string text) => Application.Log(text, LogType.Log);

        internal static void Warning(string text) => Application.Log(text, LogType.Warning);

        internal static void Error(string text) => Application.Log(text, LogType.Error);
    }

    internal sealed class PrefsData
    {
        internal bool logVerbose;
        internal bool devMode;
    }

    internal static class Prefs
    {
        internal static readonly PrefsData data = new();

        internal static bool DevMode => data.devMode;

        internal static bool LogVerbose => data.logVerbose;
    }

    // Only named by StateRestorer's documentation.
    internal static class DebugSettings;
}

namespace DevTools.Testing
{
    /// <summary>Like DevTools' own, records a failure and returns, so the calling code goes on.</summary>
    internal static class Test
    {
        internal static List<string> Failures { get; } = [];

        internal static void Fail(string message) => Failures.Add(message);
    }

    internal static class Expect
    {
        internal static void IsTrue(bool condition, string message)
        {
            if (!condition)
            {
                Test.Fail(message);
            }
        }

        internal static void IsFalse(bool condition, string message) => IsTrue(!condition, message);
    }
}
