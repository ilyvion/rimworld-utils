// Program.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using System.Reflection;

namespace AssetPackBaker.GameCheck;

/// <summary>
/// Bakes the same load folders with AssetPackBaker and the installed game, and compares the packs.
/// Run by <c>scripts/check_asset_pack_baker.sh</c>, which describes it.
/// </summary>
internal static class Program
{
    private const int MaxDifferencesShown = 20;

    /// <summary>
    /// File types whose bake is known to differ: PSD files are decoded differently, and only the
    /// game bakes meshes.
    /// </summary>
    private static readonly string[] LeftOutExtensions = [".psd", ".obj"];

    public static int Main(string[] args)
    {
        if (args.Length == 0)
        {
            Console.Error.WriteLine(
                "Usage: AssetPackBaker.GameCheck <game folder> [<mod folder>...]"
            );
            return 2;
        }

        var work = Directory.CreateTempSubdirectory("AssetPackBaker.GameCheck.").FullName;
        try
        {
            return Check(args[0], args[1..], work);
        }
        catch (Exception e)
        {
            var cause = e is TargetInvocationException { InnerException: { } inner } ? inner : e;
            Console.Error.WriteLine($"Can't compare with the game: {cause}");
            return 2;
        }
        finally
        {
            Directory.Delete(work, recursive: true);
        }
    }

    private static int Check(string gameFolder, string[] modRoots, string work)
    {
        GameBaker game = new(Path.GetFullPath(gameFolder));

        var samples = Path.Combine(work, "samples");
        SampleMod.Write(samples);
        List<(string Name, string Folder)> loadFolders = [("generated samples", samples)];
        foreach (var modRoot in modRoots.Select(Path.GetFullPath))
        {
            if (!Directory.Exists(modRoot))
            {
                throw new DirectoryNotFoundException($"mod folder not found: {modRoot}");
            }
            var found = LoadFolders.All(modRoot).Where(PackBaker.HasBakeableContent).ToList();
            if (found.Count == 0)
            {
                throw new DirectoryNotFoundException($"no textures or sounds in {modRoot}");
            }
            foreach (var loadFolder in found)
            {
                var copy = Path.Combine(work, $"{loadFolders.Count}");
                CopyLoadFolder(loadFolder, copy);
                loadFolders.Add((loadFolder, copy));
            }
        }

        var same = true;
        foreach (var (name, folder) in loadFolders)
        {
            same &= Compare(game, name, folder);
        }
        return same ? 0 : 1;
    }

    private static bool Compare(GameBaker game, string name, string folder)
    {
        var ours = Path.Combine(folder, PackBaker.PackFileName);
        var games = Path.Combine(folder, "Game.zip");
        List<string> problems =
        [
            .. PackBaker.Bake(folder).Errors.Select(error => $"AssetPackBaker: {error}"),
            .. game.Bake(folder, games).Select(error => $"the game: {error}"),
        ];
        var entries = 0;
        if (problems.Count == 0)
        {
            // AssetPackBaker writes no pack when there is nothing to bake; the game writes an empty one.
            var hasPack = File.Exists(ours);
            var contents = hasPack ? game.Read(ours) : PackContents.Empty;
            entries = contents.Entries.Count;
            problems = PackComparison.Differences(
                contents,
                hasPack ? game.Read(games) : game.ReadPossiblyEmpty(games)
            );
        }

        Console.WriteLine(
            problems.Count == 0
                ? $"{name}: the same (entries: {entries})"
                : $"{name}: not the same (differences and errors: {problems.Count})"
        );
        foreach (var problem in problems.Take(MaxDifferencesShown))
        {
            Console.WriteLine($"  {problem}");
        }
        if (problems.Count > MaxDifferencesShown)
        {
            Console.WriteLine($"  ... and {problems.Count - MaxDifferencesShown} more");
        }
        return problems.Count == 0;
    }

    /// <summary>
    /// Copies what a bake reads, so that no pack is written to the mod. Links are left out of
    /// Textures, where both bakers skip them, and followed elsewhere.
    /// </summary>
    private static void CopyLoadFolder(string source, string destination)
    {
        var leftOut = 0;
        foreach (var part in (string[])["Textures", "Sounds", "Defs"])
        {
            var root = Path.Combine(source, part);
            if (!Directory.Exists(root))
            {
                continue;
            }
            _ = Directory.CreateDirectory(Path.Combine(destination, part));
            EnumerationOptions options = new()
            {
                RecurseSubdirectories = true,
                AttributesToSkip = part == "Textures" ? FileAttributes.ReparsePoint : 0,
            };
            foreach (var file in Directory.EnumerateFiles(root, "*", options))
            {
                if (
                    part == "Textures"
                    && LeftOutExtensions.Contains(
                        Path.GetExtension(file),
                        StringComparer.OrdinalIgnoreCase
                    )
                )
                {
                    leftOut++;
                    continue;
                }
                var target = Path.Combine(destination, Path.GetRelativePath(source, file));
                _ = Directory.CreateDirectory(Path.GetDirectoryName(target)!);
                File.Copy(file, target);
            }
        }
        if (leftOut > 0)
        {
            Console.WriteLine($"{source}: left out {leftOut} .psd and .obj files");
        }
    }
}
