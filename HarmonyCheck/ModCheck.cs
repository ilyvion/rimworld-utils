// ModCheck.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using System.Diagnostics;
using System.Text.RegularExpressions;
using System.Xml.Linq;

namespace HarmonyCheck;

/// <summary>Compares a mod's built assemblies with the Harmony that the Harmony mod loads.</summary>
internal static partial class ModCheck
{
    /// <summary>Checks one RimWorld version.</summary>
    /// <param name="mod">The mod's root folder.</param>
    /// <param name="harmonyMod">The Harmony mod's folder.</param>
    /// <param name="version">The RimWorld version, such as <c>1.7</c>.</param>
    /// <param name="pin">The Harmony version that <c>Common.props</c> pins for it.</param>
    /// <param name="print">Receives each line of the report.</param>
    /// <returns>Whether nothing is missing, or null if that can't be checked.</returns>
    public static bool? Run(
        string mod,
        string harmonyMod,
        string version,
        string pin,
        Action<string> print
    )
    {
        if (FindHarmony(harmonyMod, version) is not { } harmonyPath)
        {
            print($"{version}: can't check: {harmonyMod} has no 0Harmony.dll for this version");
            return null;
        }
        var assemblies = FindAssemblies(mod, version);
        if (assemblies.Count == 0)
        {
            print($"{version}: can't check: the mod has no built assemblies for this version");
            return null;
        }

        var shipped = FileVersionInfo.GetVersionInfo(harmonyPath).ProductVersion
            is { } productVersion
            ? PackageVersion(productVersion)
            : "an unknown version";
        print($"{version}: Common.props pins Harmony {pin}; the Harmony mod has {shipped}");

        var harmony = new HarmonyLibrary(harmonyPath);
        var complete = true;
        foreach (var assembly in assemblies)
        {
            foreach (var missing in harmony.MissingFor(assembly))
            {
                print($"  {Path.GetRelativePath(mod, assembly)} uses missing API: {missing}");
                complete = false;
            }
        }
        return complete;
    }

    /// <summary>
    /// The NuGet package's version for an assembly's product version: <c>3.0.0-rc.11</c> for
    /// <c>3.0.0.0-rc.11+dbf4b15</c>.
    /// </summary>
    public static string PackageVersion(string productVersion) =>
        FourthZero().Replace(productVersion.Split('+')[0], "$1");

    /// <summary>The <c>0Harmony.dll</c> that the Harmony mod loads for a RimWorld version.</summary>
    public static string? FindHarmony(string harmonyMod, string version)
    {
        var loadFolders = Path.Combine(harmonyMod, "LoadFolders.xml");
        var folders = File.Exists(loadFolders)
            ? XDocument
                .Load(loadFolders)
                .Root?.Element($"v{version}")
                ?.Elements("li")
                .Select(li => li.Value.Trim().Trim('/'))
            : null;
        // The game uses the files of the last folder that has them.
        return (folders ?? [version])
            .Reverse()
            .Select(folder => Path.Combine(harmonyMod, folder, "Assemblies", "0Harmony.dll"))
            .FirstOrDefault(File.Exists);
    }

    /// <summary>
    /// The assemblies that a release has for a RimWorld version, without those only tests use. Empty if
    /// none was built for that version, even if some are for every version.
    /// </summary>
    public static IReadOnlyList<string> FindAssemblies(string mod, string version)
    {
        var integrations = Path.Combine(mod, "Integrations");
        List<string> roots =
        [
            mod,
            .. Directory.Exists(integrations) ? Directory.GetDirectories(integrations) : [],
        ];
        var built = Assemblies(version);
        return built.Count == 0
            ? []
            : [.. built.Concat(Assemblies("Common")).Order(StringComparer.Ordinal)];

        List<string> Assemblies(string loadFolder)
        {
            return
            [
                .. roots
                    .Select(root => Path.Combine(root, loadFolder, "Assemblies"))
                    .Where(Directory.Exists)
                    .SelectMany(folder =>
                        Directory.EnumerateFiles(folder, "*.dll", SearchOption.AllDirectories)
                    )
                    .Where(file =>
                        !file.EndsWith(".Tests.dll", StringComparison.Ordinal)
                        && Path.GetFileName(file) != "DevTools.dll"
                    ),
            ];
        }
    }

    [GeneratedRegex(@"^(\d+\.\d+\.\d+)\.0(?=-|$)")]
    private static partial Regex FourthZero();
}
