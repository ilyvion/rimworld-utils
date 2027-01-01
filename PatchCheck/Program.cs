// Program.cs
// Copyright (c) 2027 Alexander Krivács Schrøder

namespace PatchCheck;

/// <summary>
/// Checks that the methods, fields and properties which an assembly's Harmony patches and
/// <c>AccessTools</c> lookups name exist in its references, and that the patches fit their originals. <c>scripts/check_patches.sh</c> runs it on a
/// mod, and <c>scripts/check_lore_samples.py</c> on the samples in <c>lore/</c>.
/// </summary>
internal static class Program
{
    /// <returns>0 if everything was found, 1 if something wasn't, 2 if a file is missing, 4 for a usage error.</returns>
    public static int Main(string[] args)
    {
        if (args.Length is not (2 or 4))
        {
            Console.Error.WriteLine(
                "Usage: PatchCheck <assembly> <file with the paths of its references, one per line> [<RimWorld version> <source root>]\n"
                    + "With the version, lookups with a '// PatchCheck: missing on <versions>' comment that names it may find nothing."
            );
            return 4;
        }
        if (Array.Find(args[..2], file => !File.Exists(file)) is { } missing)
        {
            Console.Error.WriteLine($"Missing file: {missing}");
            return 2;
        }
        var references = File.ReadAllLines(args[1]);
        if (Array.Find(references, file => !File.Exists(file)) is { } gone)
        {
            Console.Error.WriteLine($"Missing reference, build again: {gone}");
            return 2;
        }

        using var assembly = new PatchedAssembly(args[0], references);
        var expected = args.Length == 4 ? new ExpectedMisses(args[2], args[3]) : null;
        return Report(assembly.FindTargets(), Console.WriteLine, expected) ? 0 : 1;
    }

    /// <summary>Prints the problems, and what couldn't be checked.</summary>
    /// <returns>Whether there are no problems.</returns>
    public static bool Report(
        IEnumerable<TargetUse> targets,
        Action<string> print,
        ExpectedMisses? expected = null
    )
    {
        var all = targets.ToList();
        var unknown = all.Where(use => use.Resolution.Unknown != null).ToList();
        print($"{all.Count - unknown.Count} patch targets and lookups checked");
        foreach (var use in unknown)
        {
            print(
                $"{use.Location}: not checked: {(use.Target == null ? "" : $"{use.Target}: ")}{use.Resolution.Unknown}"
            );
        }
        var passed = true;
        foreach (var use in all)
        {
            var isExpected =
                use.Resolution.Problem != null
                && use.Lookup is { } place
                && expected?.Covers(place) == true;
            foreach (var problem in use.Problems)
            {
                print($"{use.Location}: {(isExpected ? "expected" : "error")}: {problem}");
                passed &= isExpected;
            }
        }
        return passed;
    }
}
