// StartupHook.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using System.Reflection;

/// <summary>
/// Sets up Harmony as the Harmony mod does in the game, before the <c>Main</c> of a program that
/// <c>scripts/run_on_game_runtime.sh</c> runs. .NET finds the class and method by these names, through
/// <c>DOTNET_STARTUP_HOOKS</c>.
/// </summary>
internal static class StartupHook
{
    public static void Initialize()
    {
        // HarmonyMod.Main and HarmonyMod.RuntimeILRegistration do these two steps in the game.
        var harmony = Assembly.Load("0Harmony").GetType("HarmonyLib.Harmony", throwOnError: true)!;
        (
            harmony.GetProperty("ValidateStack")
            ?? throw new MissingMemberException("HarmonyLib.Harmony", "ValidateStack")
        ).SetValue(null, false);

        var provider = Assembly
            .LoadFrom(Path.Combine(AppContext.BaseDirectory, "HarmonyMod.RuntimeIL.dll"))
            .GetType("HarmonyMod.RuntimeILProvider", throwOnError: true)!;
        var register =
            provider.GetMethod("Register", [typeof(Action<string>)])
            ?? throw new MissingMethodException("HarmonyMod.RuntimeILProvider", "Register");
        register.CreateDelegate<Action<Action<string>>>()(Console.Error.WriteLine);
    }
}
