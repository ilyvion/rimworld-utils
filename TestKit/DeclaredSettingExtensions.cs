// DeclaredSettingExtensions.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

namespace ilyvion.TestKit;

/// <summary>
/// Sets ilyvion.Laboratory's declared settings for the duration of a test. Only compiled into
/// projects that use ilyvion.Laboratory.
/// </summary>
internal static class DeclaredSettingExtensions
{
    /// <summary>
    /// Sets <paramref name="setting"/> to <paramref name="value"/>, putting back all settings of its
    /// settings class on dispose, since its callbacks may change others. Its callbacks run both times.
    /// </summary>
    /// <exception cref="ArgumentException">
    /// The setting's validator refuses <paramref name="value"/>.
    /// </exception>
    internal static void Set<T>(this StateRestorer restorer, Setting<T> setting, T value)
        where T : notnull => Set(restorer.OnDispose, setting, value);

    /// <inheritdoc cref="Set{T}(StateRestorer, Setting{T}, T)"/>
    internal static void Set<T>(this TestScene scene, Setting<T> setting, T value)
        where T : notnull => Set(scene.OnDispose, setting, value);

    private static void Set<T>(Action<Action> onDispose, Setting<T> setting, T value)
        where T : notnull
    {
        // The setting would silently keep its value, and the test would run with that one.
        if (!setting.IsValid(value))
        {
            throw new ArgumentException(
                $"The setting '{setting.Name}' refuses the value {value}.",
                nameof(value)
            );
        }
        onDispose(setting.TakeSnapshot().Restore);
        setting.Value = value;
    }
}
