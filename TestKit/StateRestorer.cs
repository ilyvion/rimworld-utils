// StateRestorer.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

namespace ilyvion.TestKit;

/// <summary>
/// Records how to undo changes to shared state (mod settings, <see cref="Prefs"/>,
/// <see cref="DebugSettings"/>, def fields, ...) and undoes them, newest first, when disposed.
/// Replaces a <c>try</c>/<c>finally</c> that saves and puts back values by hand:
/// <code>
/// using var restorer = new StateRestorer();
/// restorer.Set(() => Settings.Foo, v => Settings.Foo = v, true);
/// </code>
/// </summary>
internal sealed class StateRestorer : IDisposable
{
    private readonly Stack<Action> restores = new();

    /// <summary>Sets a value through <paramref name="set"/>, putting back the current one on dispose.</summary>
    internal void Set<T>(Func<T> get, Action<T> set, T value)
    {
        var previous = get();
        restores.Push(() => set(previous));
        set(value);
    }

    /// <summary>Runs <paramref name="restore"/> on dispose.</summary>
    internal void OnDispose(Action restore) => restores.Push(restore);

    /// <summary>
    /// Runs every restore, newest first. A restore that throws is logged, which fails the test,
    /// and the rest still run.
    /// </summary>
    public void Dispose()
    {
        while (restores.Count > 0)
        {
            var restore = restores.Pop();
            try
            {
                restore();
            }
            catch (Exception exception)
            {
                Log.Error($"Restoring state after a test failed: {exception}");
            }
        }
    }
}
