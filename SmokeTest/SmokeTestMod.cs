// SmokeTestMod.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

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
/// Takes the game to the main menu, then through a quick test map, and quits. On the way it opens the
/// tested mod's settings windows and main tabs. Everything it finds goes to SmokeTest.log in the save
/// data folder, which scripts/smoke.sh reads.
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

    // For what a window loads or works out over its first frames.
    private const int FramesPerWindow = 30;

    private Action step = () => { };
    private WindowTour<Window>? tour;
    private ModContentPack? testedMod;
    private int frames;
    private int ticks;
    private bool leftMenu;

    public void Awake() => step = WaitForMenu;

    public void Update()
    {
        if (tour == null)
        {
            Run(step);
        }
    }

    // Windows are opened here because what they do on opening, such as measuring text, can need Unity's
    // GUI functions, which only work inside OnGUI. A repaint is an event that draws the windows.
    public void OnGUI()
    {
        if (tour != null && Event.current.type == EventType.Repaint)
        {
            Run(() => tour = tour.NextFrame() ? tour : null);
        }
    }

    private void Run(Action action)
    {
        if (LongEventHandler.AnyEventNowOrWaiting || !PlayDataLoader.Loaded)
        {
            return;
        }
        try
        {
            action();
        }
        catch (Exception e)
        {
            ErrorLog.Error("The smoke test itself failed: " + e);
            Quit();
        }
    }

    // The next step runs after the last of these windows is closed.
    private void ShowWindows(IEnumerable<KeyValuePair<string, Action>> stops) =>
        tour = new(
            stops,
            FramesPerWindow,
            // The game itself adds and removes immediate windows as they are drawn.
            () => Find.WindowStack.Windows.Where(window => window is not ImmediateWindow),
            window => Find.WindowStack.TryRemove(window, doCloseSound: false),
            ErrorLog.Write,
            text => ErrorLog.Error(text)
        );

    private void WaitForMenu()
    {
        if (!GenScene.InEntryScene || ++frames < MenuFrames)
        {
            return;
        }
        ErrorLog.Write("Reached the main menu");
        testedMod = FindTestedMod();
        if (testedMod == null)
        {
            ErrorLog.Error("The mod isn't running: the game turned it off or didn't find it");
            Quit();
            return;
        }
        ReportDroppedDefs(testedMod);
        ShowWindows(SettingsWindows(testedMod));
        step = MakeMap;
    }

    private void MakeMap()
    {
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
            ShowWindows(MainTabs(testedMod!));
            step = Quit;
        }
    }

    private static IEnumerable<KeyValuePair<string, Action>> SettingsWindows(ModContentPack mod)
    {
        foreach (var handle in LoadedModManager.ModHandles.Where(handle => handle.Content == mod))
        {
            var name = $"the settings of {handle.GetType()}";
            if (Check(name, () => !handle.SettingsCategory().NullOrEmpty()) == true)
            {
                yield return new(name, () => Find.WindowStack.Add(SettingsWindow(handle)));
            }
        }
    }

    private static Dialog_ModSettings SettingsWindow(Mod mod) =>
#if v1_3
        new() { selMod = mod };
#else
        new(mod);
#endif

    private static IEnumerable<KeyValuePair<string, Action>> MainTabs(ModContentPack mod)
    {
        var defs = DefDatabase<MainButtonDef>.AllDefsListForReading;
        foreach (var def in defs.Where(def => def.modContentPack == mod).OrderBy(def => def.order))
        {
            var name = $"the main tab {def.defName}";
            // A hidden button's hotkey still works in the game.
            var canOpen = Check(
                name,
                () => !def.Worker.Disabled && (def.Worker.Visible || def.hotKey != null)
            );
            if (canOpen == true)
            {
                yield return new(name, def.Worker.InterfaceTryActivate);
            }
            else if (canOpen == false)
            {
                ErrorLog.Write($"Skipped {name}: its button is hidden or disabled");
            }
        }
    }

    // Whether a player can open the window; null, with the exception reported, if the mod's code fails.
    private static bool? Check(string name, Func<bool> canOpen)
    {
        try
        {
            return canOpen();
        }
        catch (Exception e)
        {
            ErrorLog.Error($"Checking for {name} failed: {e}");
            return null;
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
        tour = null;
        ErrorLog.Finish();
        Root.Shutdown();
    }
}
