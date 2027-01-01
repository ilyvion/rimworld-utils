// ExpectedMisses.cs
// Copyright (c) 2027 Alexander Krivács Schrøder

using System.Text.RegularExpressions;

namespace PatchCheck;

/// <summary>
/// Finds the comments that say on which RimWorld versions a lookup is meant to find nothing:
/// <c>// PatchCheck: missing on 1.4, 1.5</c>, on a line of its own above the statement with the lookup, or at
/// the end of the statement's first line.
/// </summary>
/// <param name="version">The RimWorld version that the assembly was built for.</param>
/// <param name="sourceRoot">The folder that <c>/_/</c> stands for in the paths of a Release build.</param>
internal sealed partial class ExpectedMisses(string version, string sourceRoot)
{
    private const string MappedRoot = "/_/";

    private readonly Dictionary<string, string[]> files = [];

    [GeneratedRegex(@"//\s*PatchCheck: missing on (\d+\.\d+(?:, *\d+\.\d+)*)")]
    private static partial Regex Comment();

    /// <summary>Whether a comment says that the lookup in a line finds nothing on this version.</summary>
    public bool Covers(SourceLine place)
    {
        var lines = Read(place.File);
        var index = place.Line - 1;
        if (index >= lines.Length)
        {
            return false;
        }
        if (NamesVersion(lines[index]))
        {
            return true;
        }
        while (--index >= 0 && lines[index].TrimStart().StartsWith("//", StringComparison.Ordinal))
        {
            if (NamesVersion(lines[index]))
            {
                return true;
            }
        }
        return false;
    }

    private bool NamesVersion(string line) =>
        Comment().Match(line) is { Success: true } match
        && match.Groups[1].Value.Split(',', StringSplitOptions.TrimEntries).Contains(version);

    private string[] Read(string file)
    {
        if (!files.TryGetValue(file, out var lines))
        {
            var path = file.StartsWith(MappedRoot, StringComparison.Ordinal)
                ? Path.Combine(sourceRoot, file[MappedRoot.Length..])
                : file;
            files[file] = lines = File.Exists(path) ? File.ReadAllLines(path) : [];
        }
        return lines;
    }
}
