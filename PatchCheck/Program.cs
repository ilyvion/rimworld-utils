// Program.cs
// Copyright (c) 2027 Alexander Krivács Schrøder

namespace PatchCheck;

/// <summary>
/// Checks that the methods which an assembly's Harmony patches and <c>AccessTools</c> lookups name exist in
/// its references, and that the patches' parameters fit them. <c>scripts/check_lore_samples.py</c> runs it.
/// </summary>
internal static class Program
{
    /// <returns>0 if everything was found, 1 if something wasn't, 2 if a file is missing, 4 for a usage error.</returns>
    public static int Main(string[] args)
    {
        if (args.Length != 2)
        {
            Console.Error.WriteLine(
                "Usage: PatchCheck <assembly> <file with the paths of its references, one per line>"
            );
            return 4;
        }
        if (args.FirstOrDefault(file => !File.Exists(file)) is { } missing)
        {
            Console.Error.WriteLine($"Missing file: {missing}");
            return 2;
        }

        using var assembly = new PatchedAssembly(args[0], File.ReadAllLines(args[1]));
        return Report(assembly.FindTargets(), Console.WriteLine) ? 0 : 1;
    }

    /// <summary>Prints the problems, and what couldn't be checked.</summary>
    /// <returns>Whether there are no problems.</returns>
    public static bool Report(IEnumerable<TargetUse> targets, Action<string> print)
    {
        var all = targets.ToList();
        var unknown = all.Where(use => use.Resolution.Unknown != null).ToList();
        print($"{all.Count - unknown.Count} patch targets and method lookups checked");
        foreach (var use in unknown)
        {
            print(
                $"{use.Location}: not checked: {(use.Target == null ? "" : $"{use.Target}: ")}{use.Resolution.Unknown}"
            );
        }
        var problems = all.SelectMany(use =>
                use.Problems.Select(problem => $"{use.Location}: error: {problem}")
            )
            .ToList();
        problems.ForEach(print);
        return problems.Count == 0;
    }
}
