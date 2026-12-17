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

/// <summary>A parsed Keyed language file.</summary>
internal sealed class LanguageFile(
    string path,
    IReadOnlyList<string>? stripPrefixes,
    IReadOnlyList<LanguageEntry> entries
)
{
    public string Path { get; } = path;

    /// <summary>The file's <c>StripPrefix</c> directive, or null when it has none.</summary>
    public IReadOnlyList<string>? StripPrefixes { get; } = stripPrefixes;

    public IReadOnlyList<LanguageEntry> Entries { get; } = entries;
}

internal static class LanguageFileParser
{
    public const string DirectiveMarker = "LanguageData:";
    public const string ParamsMarker = "params:";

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

        return new LanguageFile(path, stripPrefixes, entries);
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
