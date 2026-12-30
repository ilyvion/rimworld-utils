// WindowTour.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using System;
using System.Collections.Generic;
using System.Linq;

namespace SmokeTest;

/// <summary>
/// Opens windows one after another, and leaves each open for some frames. An exception from opening or
/// closing one is reported, and the rest still get their turn.
/// </summary>
/// <param name="stops">What to open: a name for the log, and what opens it.</param>
/// <param name="framesEach">How many frames each stays open.</param>
/// <param name="getOpenWindows">Gets the windows that are open now.</param>
/// <param name="close">Closes a window.</param>
/// <param name="write">Logs progress.</param>
/// <param name="error">Logs an error.</param>
internal sealed class WindowTour<TWindow>(
    IEnumerable<KeyValuePair<string, Action>> stops,
    int framesEach,
    Func<IEnumerable<TWindow>> getOpenWindows,
    Action<TWindow> close,
    Action<string> write,
    Action<string> error
)
    where TWindow : class
{
    private readonly Queue<KeyValuePair<string, Action>> stops = new(stops);
    private string? current;
    private List<TWindow> alreadyOpen = [];
    private int frames;

    /// <summary>Takes the next step. Call it once for each frame that is drawn.</summary>
    /// <returns>Whether there is more to do.</returns>
    public bool NextFrame()
    {
        if (current == null)
        {
            if (stops.Count == 0)
            {
                return false;
            }
            Open(stops.Dequeue());
        }
        else if (++frames >= framesEach)
        {
            Close(current);
            current = null;
        }
        return true;
    }

    private void Open(KeyValuePair<string, Action> stop)
    {
        current = stop.Key;
        frames = 0;
        alreadyOpen = [.. getOpenWindows()];
        if (Try("Opening", stop.Key, stop.Value))
        {
            write(NewWindows().Any() ? $"Opened {stop.Key}" : $"No window opened for {stop.Key}");
        }
    }

    private void Close(string name)
    {
        // Includes a window that a failed opening left behind, and any that the window itself opened.
        foreach (var window in NewWindows().ToList())
        {
            _ = Try("Closing", name, () => close(window));
        }
    }

    private IEnumerable<TWindow> NewWindows() => getOpenWindows().Except(alreadyOpen);

    private bool Try(string doing, string name, Action action)
    {
        try
        {
            action();
            return true;
        }
        catch (Exception e)
        {
            error($"{doing} {name} failed: {e}");
            return false;
        }
    }
}
