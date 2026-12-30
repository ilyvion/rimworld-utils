// LanguageFileParser.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using System.Text.RegularExpressions;
using System.Xml;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.Text;

namespace LanguageDataGenerator;

/// <summary>One <c>&lt;LanguageData&gt;</c> entry of a Keyed language file.</summary>
internal sealed class LanguageEntry(
    string key,
    string value,
    Location location,
    IReadOnlyList<KeyValuePair<string, string>> parameterNames
)
{
    public string Key { get; } = key;
    public string Value { get; } = value;
    public Location Location { get; } = location;

    /// <summary>Names from the entry's params comments, keyed by placeholder (<c>0</c>, <c>PAWN</c>).</summary>
    public IReadOnlyList<KeyValuePair<string, string>> ParameterNames { get; } = parameterNames;
}

/// <summary>One <c>{name: Type except A, B}</c> hole of a key group.</summary>
internal sealed class KeyGroupHole(string name, string typeName, IReadOnlyList<string> except)
{
    public string Name { get; } = name;

    /// <summary>The enum type as written, resolved like a C# name from the root namespace.</summary>
    public string TypeName { get; } = typeName;

    /// <summary>Enum members that have no key on purpose.</summary>
    public IReadOnlyList<string> Except { get; } = except;
}

/// <summary>
/// A <c>group:</c> comment: keys that differ only in enum member names, translated by one method
/// that takes the enums.
/// </summary>
internal sealed class KeyGroup(
    string pattern,
    IReadOnlyList<(string? Text, int Hole)> parts,
    IReadOnlyList<KeyGroupHole> holes,
    string? name,
    Location location
)
{
    /// <summary>The key pattern as written.</summary>
    public string Pattern { get; } = pattern;

    /// <summary>The pattern's literal text and holes in order; a hole has a null text.</summary>
    public IReadOnlyList<(string? Text, int Hole)> Parts { get; } = parts;

    public IReadOnlyList<KeyGroupHole> Holes { get; } = holes;

    /// <summary>The method's path inside <c>LanguageData</c> given with <c>as</c>, or null.</summary>
    public string? Name { get; } = name;

    public Location Location { get; } = location;
}

/// <summary>A parsed Keyed language file.</summary>
internal sealed class LanguageFile(
    string path,
    IReadOnlyList<string>? stripPrefixes,
    IReadOnlyList<LanguageEntry> entries,
    IReadOnlyList<KeyGroup> groups
)
{
    public string Path { get; } = path;

    /// <summary>The file's <c>StripPrefix</c> directive, or null when it has none.</summary>
    public IReadOnlyList<string>? StripPrefixes { get; } = stripPrefixes;

    public IReadOnlyList<LanguageEntry> Entries { get; } = entries;

    public IReadOnlyList<KeyGroup> Groups { get; } = groups;
}

internal static class LanguageFileParser
{
    public const string DirectiveMarker = "LanguageData:";
    public const string ParamsMarker = "params:";
    public const string GroupMarker = "group:";

    // Matched against the text after the pattern's last hole.
    private static readonly Regex GroupName = new(
        @"\s+as\s+(?<name>[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*)\s*$",
        RegexOptions.CultureInvariant
    );

    private static readonly Regex GroupHole = new(
        @"\{\s*(?<name>@?[A-Za-z_][A-Za-z0-9_]*)\s*:\s*(?<type>[A-Za-z_][A-Za-z0-9_.]*)\s*(?:except\s+(?<except>[A-Za-z0-9_]+(?:\s*,\s*[A-Za-z0-9_]+)*)\s*)?\}",
        RegexOptions.CultureInvariant
    );

    private static readonly Regex GroupText = new(@"^[^\s{}]*$", RegexOptions.CultureInvariant);

    private static readonly Regex ParamsEntry = new(
        @"\{\s*([A-Za-z0-9]+)\s*\}\s*:\s*(@?[A-Za-z_][A-Za-z0-9_]*)",
        RegexOptions.CultureInvariant
    );

    private static readonly Regex ParamsSeparators = new(
        @"^[\s,;]*$",
        RegexOptions.CultureInvariant
    );

    public static LanguageFile Parse(string path, string text, List<Diagnostic> diagnostics)
    {
        var entries = new List<LanguageEntry>();
        var groups = new List<KeyGroup>();
        List<string>? stripPrefixes = null;
        var pendingParams = new List<(string Body, Location Location)>();

        var settings = new XmlReaderSettings
        {
            DtdProcessing = DtdProcessing.Prohibit,
            IgnoreComments = false,
            IgnoreWhitespace = true,
            IgnoreProcessingInstructions = true,
        };

        try
        {
            using var reader = XmlReader.Create(new StringReader(text), settings);
            var lineInfo = (IXmlLineInfo)reader;
            var read = reader.Read();
            while (read)
            {
                if (reader.Depth == 1 && reader.NodeType == XmlNodeType.Comment)
                {
                    var location = LocationAt(path, lineInfo);
                    var comment = reader.Value.Trim();
                    if (comment.StartsWith(DirectiveMarker, StringComparison.Ordinal))
                    {
                        var directive = comment.Substring(DirectiveMarker.Length).Trim();
                        var prefixes = ParseDirective(
                            directive,
                            entries.Count > 0,
                            location,
                            diagnostics
                        );
                        if (prefixes != null)
                        {
                            stripPrefixes = prefixes;
                        }
                    }
                    else if (comment.StartsWith(ParamsMarker, StringComparison.Ordinal))
                    {
                        pendingParams.Add((comment.Substring(ParamsMarker.Length), location));
                    }
                    else if (comment.StartsWith(GroupMarker, StringComparison.Ordinal))
                    {
                        var group = ParseGroup(
                            comment.Substring(GroupMarker.Length).Trim(),
                            location,
                            diagnostics
                        );
                        if (group != null)
                        {
                            groups.Add(group);
                        }
                    }
                    read = reader.Read();
                }
                else if (reader.Depth == 1 && reader.NodeType == XmlNodeType.Element)
                {
                    var location = LocationAt(path, lineInfo);
                    var key = reader.Name;
                    var value = reader.ReadElementContentAsString();
                    var parameterNames = ParseParams(key, pendingParams, diagnostics);
                    pendingParams.Clear();
                    entries.Add(new LanguageEntry(key, value, location, parameterNames));
                    // ReadElementContentAsString leaves the reader on the node after the element.
                    read = !reader.EOF;
                }
                else
                {
                    read = reader.Read();
                }
            }
            foreach (var (body, location) in pendingParams)
            {
                diagnostics.Add(
                    Diagnostic.Create(
                        Diagnostics.ParamsCommentWithoutKey,
                        location,
                        Regex.Replace(body.Trim(), @"\s+", " ")
                    )
                );
            }
        }
        catch (XmlException e)
        {
            diagnostics.Add(
                Diagnostic.Create(
                    Diagnostics.MalformedFile,
                    LocationAt(path, e.LineNumber, e.LinePosition),
                    path,
                    e.Message
                )
            );
        }

        return new LanguageFile(path, stripPrefixes, entries, groups);
    }

    private static KeyGroup? ParseGroup(
        string body,
        Location location,
        List<Diagnostic> diagnostics
    )
    {
        KeyGroup? Malformed(string reason)
        {
            diagnostics.Add(
                Diagnostic.Create(Diagnostics.MalformedGroupComment, location, body, reason)
            );
            return null;
        }

        var lastHole = body.LastIndexOf('}');
        string? name = null;
        var pattern = body;
        if (lastHole >= 0 && GroupName.Match(body, lastHole + 1) is { Success: true } nameMatch)
        {
            name = nameMatch.Groups["name"].Value;
            pattern = body.Substring(0, nameMatch.Index);
        }

        var parts = new List<(string? Text, int Hole)>();
        var holes = new List<KeyGroupHole>();
        var position = 0;
        foreach (Match match in GroupHole.Matches(pattern))
        {
            var text = pattern.Substring(position, match.Index - position);
            if (!GroupText.IsMatch(text))
            {
                return Malformed($"'{text}' is not part of a key");
            }
            if (text.Length > 0)
            {
                parts.Add((text, -1));
            }
            var holeName = match.Groups["name"].Value;
            if (holes.Any(h => h.Name == holeName))
            {
                return Malformed($"two holes are named '{holeName}'");
            }
            var except = match.Groups["except"].Success
                ? match.Groups["except"].Value.Split(',').Select(m => m.Trim()).ToList()
                : [];
            parts.Add((null, holes.Count));
            holes.Add(new KeyGroupHole(holeName, match.Groups["type"].Value, except));
            position = match.Index + match.Length;
        }
        var rest = pattern.Substring(position);
        if (!GroupText.IsMatch(rest))
        {
            return Malformed($"'{rest}' is not part of a key");
        }
        if (rest.Length > 0)
        {
            parts.Add((rest, -1));
        }
        if (holes.Count == 0)
        {
            return Malformed("it has no '{name: EnumType}' hole");
        }
        return new KeyGroup(pattern, parts, holes, name, location);
    }

    private static List<string>? ParseDirective(
        string directive,
        bool afterFirstKey,
        Location location,
        List<Diagnostic> diagnostics
    )
    {
        const string StripPrefix = "StripPrefix=";
        if (afterFirstKey)
        {
            diagnostics.Add(
                Diagnostic.Create(
                    Diagnostics.MisplacedDirective,
                    location,
                    directive,
                    "directives must come before the first key"
                )
            );
            return null;
        }
        if (!directive.StartsWith(StripPrefix, StringComparison.Ordinal))
        {
            diagnostics.Add(
                Diagnostic.Create(
                    Diagnostics.MisplacedDirective,
                    location,
                    directive,
                    "the only known directive is 'StripPrefix=<prefix>;<prefix>...'"
                )
            );
            return null;
        }
        return SplitPrefixes(directive.Substring(StripPrefix.Length));
    }

    public static List<string> SplitPrefixes(string? prefixes) =>
        (prefixes ?? "").Split(';').Select(p => p.Trim()).Where(p => p.Length > 0).ToList();

    private static List<KeyValuePair<string, string>> ParseParams(
        string key,
        List<(string Body, Location Location)> comments,
        List<Diagnostic> diagnostics
    )
    {
        var names = new List<KeyValuePair<string, string>>();
        foreach (var (body, location) in comments)
        {
            foreach (Match match in ParamsEntry.Matches(body))
            {
                names.Add(
                    new KeyValuePair<string, string>(match.Groups[1].Value, match.Groups[2].Value)
                );
            }
            var leftover = ParamsEntry.Replace(body, " ");
            if (!ParamsSeparators.IsMatch(leftover))
            {
                diagnostics.Add(
                    Diagnostic.Create(
                        Diagnostics.MalformedParamsComment,
                        location,
                        Regex.Replace(leftover.Trim(), @"[\s,;]+", " "),
                        key
                    )
                );
            }
        }
        return names;
    }

    private static Location LocationAt(string path, IXmlLineInfo lineInfo) =>
        LocationAt(path, lineInfo.LineNumber, lineInfo.LinePosition);

    private static Location LocationAt(string path, int line, int column)
    {
        var position = new LinePosition(Math.Max(line - 1, 0), Math.Max(column - 1, 0));
        return Location.Create(path, default, new LinePositionSpan(position, position));
    }
}
