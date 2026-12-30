// ObsoleteRemovalAnalyzer.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using System.Collections.Concurrent;
using System.Collections.Immutable;
using System.Globalization;
using System.Text.RegularExpressions;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.Diagnostics;

namespace LaboratoryVersionAnalyzer;

/// <summary>
/// Reports obsolete members of ilyvion's Laboratory whose message gives a removal version that the
/// version being worked on has reached, or gives none. Only acts on the assembly that declares
/// <c>[SinceVersion]</c>.
/// </summary>
/// <remarks>
/// The version being worked on is the highest one in the source's <c>[SinceVersion]</c> attributes,
/// or the project's <c>VersionPrefix</c> if that is higher. <c>VersionPrefix</c> alone is not enough,
/// since it stays at the released version until the next release is made.
/// </remarks>
[DiagnosticAnalyzer(LanguageNames.CSharp)]
public sealed class ObsoleteRemovalAnalyzer : DiagnosticAnalyzer
{
    internal const string VersionProperty = "build_property.VersionPrefix";

    private static readonly Regex RemovalVersion = new(
        @" Will be removed in (\d+)\.(\d+)\.0\.$",
        RegexOptions.CultureInvariant
    );

    public static readonly DiagnosticDescriptor RemovalDue = new(
        id: "LAB0005",
        title: "Obsolete Laboratory member is due for removal",
        messageFormat: "'{0}' was to be removed in {1}, and the version being worked on is {2}; check that no mod uses it, remove it, and list the removal in CompatibilitySuppressions.xml (see the Laboratory's CLAUDE.local.md)",
        category: "Laboratory",
        defaultSeverity: DiagnosticSeverity.Warning,
        isEnabledByDefault: true,
        customTags: WellKnownDiagnosticTags.CompilationEnd
    );

    public static readonly DiagnosticDescriptor NoRemovalVersion = new(
        id: "LAB0006",
        title: "Obsolete Laboratory member doesn't say when it will be removed",
        messageFormat: "The [Obsolete] message of '{0}' gives no removal version; end it with ' Will be removed in 0.X.0.', five minor versions after the one that marks it obsolete",
        category: "Laboratory",
        defaultSeverity: DiagnosticSeverity.Warning,
        isEnabledByDefault: true
    );

    public override ImmutableArray<DiagnosticDescriptor> SupportedDiagnostics { get; } =
    [RemovalDue, NoRemovalVersion];

    public override void Initialize(AnalysisContext context)
    {
        context.ConfigureGeneratedCodeAnalysis(
            GeneratedCodeAnalysisFlags.Analyze | GeneratedCodeAnalysisFlags.ReportDiagnostics
        );
        context.EnableConcurrentExecution();
        context.RegisterCompilationStartAction(static start =>
        {
            if (
                start.Compilation.GetTypeByMetadataName(SinceVersionAnalyzer.SinceVersionAttribute)
                    is not { } sinceVersion
                || !SymbolEqualityComparer.Default.Equals(
                    sinceVersion.ContainingAssembly,
                    start.Compilation.Assembly
                )
                || start.Compilation.GetTypeByMetadataName("System.ObsoleteAttribute")
                    is not { } obsolete
            )
            {
                return;
            }

            var collector = new Collector(new SinceVersions(sinceVersion), obsolete);
            start.RegisterSymbolAction(
                collector.Collect,
                SymbolKind.NamedType,
                SymbolKind.Method,
                SymbolKind.Property,
                SymbolKind.Field,
                SymbolKind.Event
            );
            start.RegisterCompilationEndAction(collector.ReportDue);
        });
    }

    private sealed class Collector(SinceVersions versions, INamedTypeSymbol obsolete)
    {
        private readonly ConcurrentDictionary<Version, byte> _sinceVersions = new();
        private readonly ConcurrentBag<(ISymbol Symbol, Version Removal)> _obsoleteMembers = [];

        public void Collect(SymbolAnalysisContext context)
        {
            var symbol = context.Symbol;
            if (versions.Own(symbol) is { } since)
            {
                _ = _sinceVersions.TryAdd(since, 0);
            }

            var data = symbol
                .GetAttributes()
                .FirstOrDefault(data =>
                    SymbolEqualityComparer.Default.Equals(data.AttributeClass, obsolete)
                );
            if (data == null)
            {
                return;
            }

            var message = data.ConstructorArguments.FirstOrDefault().Value as string;
            if (ReadRemovalVersion(message) is { } removal)
            {
                _obsoleteMembers.Add((symbol, removal));
            }
            else
            {
                context.ReportDiagnostic(
                    Diagnostic.Create(NoRemovalVersion, symbol.Locations[0], Name(symbol))
                );
            }
        }

        public void ReportDue(CompilationAnalysisContext context)
        {
            var current = _sinceVersions
                .Keys.Append(ReadProjectVersion(context.Options) ?? new Version(0, 0, 0))
                .Max();
            foreach (var (symbol, removal) in _obsoleteMembers)
            {
                if (removal <= current)
                {
                    context.ReportDiagnostic(
                        Diagnostic.Create(
                            RemovalDue,
                            symbol.Locations[0],
                            Name(symbol),
                            removal,
                            current
                        )
                    );
                }
            }
        }

        private static string Name(ISymbol symbol) =>
            symbol.ToDisplayString(SymbolDisplayFormat.CSharpShortErrorMessageFormat);
    }

    private static Version? ReadRemovalVersion(string? message) =>
        message != null
        && RemovalVersion.Match(message) is { Success: true } match
        && int.TryParse(
            match.Groups[1].Value,
            NumberStyles.None,
            CultureInfo.InvariantCulture,
            out var major
        )
        && int.TryParse(
            match.Groups[2].Value,
            NumberStyles.None,
            CultureInfo.InvariantCulture,
            out var minor
        )
            ? new Version(major, minor, 0)
            : null;

    /// <summary>The project's version, without the suffix of a pre-release.</summary>
    private static Version? ReadProjectVersion(AnalyzerOptions options) =>
        options.AnalyzerConfigOptionsProvider.GlobalOptions.TryGetValue(
            VersionProperty,
            out var text
        ) && Version.TryParse(text.Split('-')[0], out var version)
            ? version
            : null;
}
