// Program.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

namespace HarmonyCheck;

/// <summary>
/// Lists the Harmony API that a mod's built assemblies use and the Harmony mod doesn't have.
/// <c>scripts/check_harmony.sh</c> runs it.
/// </summary>
internal static class Program
{
    /// <returns>
    /// 0 if nothing is missing, 1 if something is, 2 if a version can't be checked, 4 for a usage error.
    /// </returns>
    public static int Main(string[] args)
    {
        var versions = args.Skip(2).Select(arg => arg.Split('=')).ToList();
        if (versions.Count == 0 || versions.Any(pair => pair.Length != 2))
        {
            Console.Error.WriteLine(
                "Usage: HarmonyCheck <mod folder> <Harmony mod folder> <RimWorld version>=<Harmony version>..."
            );
            return 4;
        }

        var results = versions
            .Select(pair => ModCheck.Run(args[0], args[1], pair[0], pair[1], Console.WriteLine))
            .ToList();
        return results.Contains(false) ? 1
            : results.Contains(null) ? 2
            : 0;
    }
}
