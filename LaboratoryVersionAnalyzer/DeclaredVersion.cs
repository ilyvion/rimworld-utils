// DeclaredVersion.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using System.Globalization;
using System.Xml;
using System.Xml.Linq;
using Microsoft.CodeAnalysis.Diagnostics;

namespace LaboratoryVersionAnalyzer;

/// <summary>Reads the oldest ilyvion's Laboratory version a mod's VersionCheckDefs accept.</summary>
internal static class DeclaredVersion
{
    /// <summary>Metadata that marks the AdditionalFiles to search for the defs.</summary>
    public const string FileMetadata = "build_metadata.AdditionalFiles.LaboratoryVersionCheck";

    private const string DefElement = "ilyvion.Laboratory.VersionCheckDef";
    private const string LaboratoryModId = "ilyvion.laboratory";

    /// <summary>
    /// The highest version any def asks for, as the game enforces all of them, or null when no
    /// def checks the Laboratory's version.
    /// </summary>
    public static Version? Read(AnalyzerOptions options, CancellationToken cancellationToken)
    {
        Version? highest = null;
        foreach (var file in options.AdditionalFiles)
        {
            if (
                !options
                    .AnalyzerConfigOptionsProvider.GetOptions(file)
                    .TryGetValue(FileMetadata, out var isSearched)
                || !string.Equals(isSearched, "true", StringComparison.OrdinalIgnoreCase)
            )
            {
                continue;
            }

            var text = file.GetText(cancellationToken)?.ToString();
            if (text?.Contains(DefElement) != true)
            {
                continue;
            }

            foreach (var version in ReadFile(text))
            {
                if (highest == null || version > highest)
                {
                    highest = version;
                }
            }
        }
        return highest;
    }

    private static IEnumerable<Version> ReadFile(string text)
    {
        XDocument document;
        try
        {
            document = XDocument.Parse(text);
        }
        catch (XmlException)
        {
            // The game reports malformed Defs files itself.
            return [];
        }

        return document
            .Descendants(DefElement)
            .Where(def => !IsAbstract(def) && ChecksLaboratory(def))
            .Select(ReadVersion)
            .OfType<Version>();
    }

    private static bool IsAbstract(XElement def) =>
        string.Equals(
            def.Attribute("Abstract")?.Value.Trim(),
            "true",
            StringComparison.OrdinalIgnoreCase
        );

    private static bool ChecksLaboratory(XElement def) =>
        def.Element("modId") is not { } modId
        || string.Equals(modId.Value.Trim(), LaboratoryModId, StringComparison.OrdinalIgnoreCase);

    private static Version? ReadVersion(XElement def)
    {
        if (
            ReadNumber(def, "majorVersion") is not { } major
            || ReadNumber(def, "minorVersion") is not { } minor
        )
        {
            return null;
        }

        // Version orders 0.33 before 0.33.0, so an unset build has to become 0.
        return ReadNumber(def, "buildVersion") is not { } build ? new Version(major, minor, 0)
            : ReadNumber(def, "revisionVersion") is { } revision
                ? new Version(major, minor, build, revision)
            : new Version(major, minor, build);
    }

    private static int? ReadNumber(XElement def, string name) =>
        int.TryParse(
            def.Element(name)?.Value.Trim(),
            NumberStyles.None,
            CultureInfo.InvariantCulture,
            out var number
        )
            ? number
            : null;
}
