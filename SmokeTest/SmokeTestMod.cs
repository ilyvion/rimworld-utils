using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using RimWorld;
using UnityEngine;
using UnityEngine.SceneManagement;
using Verse;

namespace SmokeTest;

/// <summary>
/// Takes the game to the main menu, then through a quick test map, and quits. Everything it finds
/// goes to SmokeTest.log in the save data folder, which scripts/smoke.sh reads.
/// </summary>
public sealed class SmokeTestMod : Mod
{
    public SmokeTestMod(ModContentPack content)
        : base(content)
    {
        ErrorLog.Start();
        LongEventHandler.ExecuteWhenFinished(() =>
        {
            GameObject runner = new("SmokeTest");
            UnityEngine.Object.DontDestroyOnLoad(runner);
            _ = runner.AddComponent<SmokeTestRunner>();
        });
    }
}

/// <summary>Writes SmokeTest.log: each distinct error once, and how far the run got.</summary>
internal static class ErrorLog
{
    // The game logs this as a warning, then goes on with only the official content.
    private const string ModsWereReset = "Caught exception while loading play data";

    private static readonly string[] LoggingClasses =
    [
        "UnityEngine.StackTraceUtility",
        "UnityEngine.Application",
        "UnityEngine.DebugLogHandler",
        "UnityEngine.Logger",
        "UnityEngine.Debug",
        "SmokeTest.ErrorLog",
        "Verse.Log",
    ];

    private static readonly object Lock = new();
    private static readonly HashSet<string> Seen = [];
    private static readonly string LogPath = Path.Combine(
        GenFilePaths.SaveDataFolderPath,
        "SmokeTest.log"
    );
    private static bool modsWereReset;

    public static void Start()
    {
        Application.logMessageReceivedThreaded += OnMessage;
        // What was logged before this mod was created, such as assemblies that didn't load.
        foreach (var message in Log.Messages.ToList())
        {
            if (message.type == LogMessageType.Error || IsModsReset(message.text))
            {
                Error(message.text, message.StackTrace);
            }
        }
    }

    public static void Error(string text, string? stackTrace = null)
    {
        // Errors about the About.xml of any installed mod, active or not. smoke.sh finds the ones
        // about the mod it tests in Player.log.
        if (stackTrace?.Contains("Verse.ModLister") == true)
        {
            return;
        }
        lock (Lock)
        {
            // Without its mods, the game logs errors about everything it had already loaded from them.
            if (!modsWereReset && Seen.Add(text))
            {
                var lines = text.TrimEnd().Split('\n').Concat(CallerFrames(stackTrace ?? ""));
                Write("Error: " + string.Join("\n    ", lines));
                modsWereReset = IsModsReset(text);
            }
        }
    }

    public static void Write(string line)
    {
        lock (Lock)
        {
            File.AppendAllText(LogPath, line + "\n");
        }
    }

    public static void Finish()
    {
        lock (Lock)
        {
            Write(
                Seen.Count == 0
                    ? "Smoke test finished. Result: Passed"
                    : $"Smoke test finished. Result: Failed ({Seen.Count} different errors)"
            );
        }
    }

    // The stack trace from the method that logged the error on, without the logging itself.
    private static IEnumerable<string> CallerFrames(string stackTrace) =>
        stackTrace
            .Split(['\n'], StringSplitOptions.RemoveEmptyEntries)
            .SkipWhile(frame =>
                LoggingClasses.Any(name => frame.StartsWith(name + ":", StringComparison.Ordinal))
            );

    private static bool IsModsReset(string text) =>
        text.StartsWith(ModsWereReset, StringComparison.Ordinal);

    private static void OnMessage(string text, string stackTrace, LogType type)
    {
        if (type is LogType.Error or LogType.Exception or LogType.Assert || IsModsReset(text))
        {
            // The game turns Unity's own stack traces off for some kinds of message.
            Error(
                text,
                string.IsNullOrEmpty(stackTrace)
                    ? StackTraceUtility.ExtractStackTrace()
                    : stackTrace
            );
        }
    }
}

internal sealed class SmokeTestRunner : MonoBehaviour
{
    // Enough for the menu to be drawn and for whatever waits for its first frames.
    private const int MenuFrames = 60;

    // TickLong, the rarest regular tick, comes every 2000 ticks.
    private const int Ticks = 2000;
    private const int TicksPerFrame = 20;

    private Action step = () => { };
    private int frames;
    private int ticks;
    private bool leftMenu;

    public void Awake() => step = WaitForMenu;

    public void Update()
    {
        if (LongEventHandler.AnyEventNowOrWaiting || !PlayDataLoader.Loaded)
        {
            return;
        }
        try
        {
            step();
        }
        catch (Exception e)
        {
            ErrorLog.Error("The smoke test itself failed: " + e);
            Quit();
        }
    }

    private void WaitForMenu()
    {
        if (!GenScene.InEntryScene || ++frames < MenuFrames)
        {
            return;
        }
        ErrorLog.Write("Reached the main menu");
        var testedMod = FindTestedMod();
        if (testedMod == null)
        {
            ErrorLog.Error("The mod isn't running: the game turned it off or didn't find it");
            Quit();
            return;
        }
        ReportDroppedDefs(testedMod);
        step = WaitForMap;
        // Without a game, this scene makes the one that -quicktest gives.
        SceneManager.LoadScene(GenScene.PlaySceneName);
    }

    private void WaitForMap()
    {
        if (!GenScene.InEntryScene)
        {
            leftMenu = true;
            if (Current.ProgramState == ProgramState.Playing && Find.CurrentMap != null)
            {
                ErrorLog.Write("Made a map");
                Find.TickManager.CurTimeSpeed = TimeSpeed.Paused;
                step = RunTicks;
            }
        }
        else if (leftMenu)
        {
            ErrorLog.Error("The game returned to the main menu instead of making a map");
            Quit();
        }
    }

    private void RunTicks()
    {
        for (var i = 0; i < TicksPerFrame; i++)
        {
            Find.TickManager.DoSingleTick();
        }
        ticks += TicksPerFrame;
        if (ticks >= Ticks)
        {
            ErrorLog.Write($"Ran {ticks} ticks");
            Quit();
        }
    }

    // smoke.sh passes the mod's package ID as -smoketestmod=<id>.
    private static ModContentPack? FindTestedMod() =>
        GenCommandLine.TryGetCommandLineArg("smoketestmod", out var packageId)
            ? LoadedModManager.RunningMods.FirstOrDefault(mod =>
                string.Equals(mod.PackageId, packageId, StringComparison.OrdinalIgnoreCase)
            )
            : null;

    // Reads the mod's files as they are, without what XML patches add, remove or change.
    private static void ReportDroppedDefs(ModContentPack mod)
    {
        // From 1.6 on, the game logs an error for these defs itself.
        if (VersionControl.CurrentMinor >= 6)
        {
            return;
        }
        // Not mod.LoadDefs(), which logs an error when the mod's defs are already loaded.
        foreach (var file in DirectXmlLoader.XmlAssetsInModFolder(mod, "Defs/"))
        {
            // The game has already reported a file that isn't valid XML.
            if (file.xmlDoc == null)
            {
                continue;
            }
            foreach (var def in DroppedDefs.Find(file.xmlDoc, IsDefClass, IsActive))
            {
                ErrorLog.Error(
                    $"The game left out {def}, since no def class has that name: {file.FullFilePath}"
                );
            }
        }
    }

    // The game keeps the IDs of active mods in lower case.
    private static bool IsActive(string packageId) => ModsConfig.IsActive(packageId.ToLower());

    private static bool IsDefClass(string name) =>
        typeof(Def).IsAssignableFrom(GenTypes.GetTypeInAnyAssembly(name));

    private void Quit()
    {
        step = () => { };
        ErrorLog.Finish();
        Root.Shutdown();
    }
}
