// LanguageDataSourceGenerator.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using System.Text;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.Diagnostics;
using Microsoft.CodeAnalysis.Text;

namespace LanguageDataGenerator;

/// <summary>
/// Generates a <c>LanguageData</c> class from the Keyed language files passed as
/// <c>AdditionalFiles</c> with <c>LanguageData="true"</c> metadata.
/// </summary>
[Generator(LanguageNames.CSharp)]
public sealed class LanguageDataSourceGenerator : IIncrementalGenerator
{
    public const string FileMetadata = "build_metadata.AdditionalFiles.LanguageData";
    public const string StripPrefixesProperty = "build_property.LanguageDataStripPrefixes";
    public const string RootNamespaceProperty = "build_property.RootNamespace";
    internal const string GeneratedFileName = $"{LanguageDataEmitter.ClassName}.g.cs";

    public void Initialize(IncrementalGeneratorInitializationContext context)
    {
        var files = context
            .AdditionalTextsProvider.Combine(context.AnalyzerConfigOptionsProvider)
            .Where(static pair => IsLanguageFile(pair.Right.GetOptions(pair.Left)))
            .Select(static (pair, ct) => (pair.Left.Path, Text: pair.Left.GetText(ct)?.ToString()))
            .Collect();

        var options = context.AnalyzerConfigOptionsProvider.Select(
            static (provider, _) =>
            {
                provider.GlobalOptions.TryGetValue(StripPrefixesProperty, out var prefixes);
                provider.GlobalOptions.TryGetValue(RootNamespaceProperty, out var rootNamespace);
                return (Prefixes: prefixes ?? "", Namespace: rootNamespace ?? "");
            }
        );

        var parsed = files.Select(
            static (files, _) =>
            {
                var diagnostics = new List<Diagnostic>();
                var parsed = files
                    .OrderBy(f => f.Path, StringComparer.Ordinal)
                    .Select(f => LanguageFileParser.Parse(f.Path, f.Text ?? "", diagnostics))
                    .ToList();
                return (Files: parsed, Diagnostics: diagnostics);
            }
        );

        // Only the enums the group comments name come from the compilation, so a code edit reruns
        // the emitter only when one of them changes.
        var enumNames = parsed.Select(
            static (parsed, _) =>
                new EquatableArray<string>(
                    parsed
                        .Files.SelectMany(f => f.Groups)
                        .SelectMany(g => g.Holes)
                        .Select(h => h.TypeName)
                        .Distinct(StringComparer.Ordinal)
                        .OrderBy(n => n, StringComparer.Ordinal)
                        .ToArray()
                )
        );
        var enums = enumNames
            .Combine(options)
            .Combine(context.CompilationProvider)
            .Select(
                static (input, _) =>
                    EnumResolver.Resolve(input.Left.Left, input.Left.Right.Namespace, input.Right)
            );

        context.RegisterSourceOutput(
            parsed.Combine(options).Combine(enums),
            static (spc, input) =>
            {
                var ((parsed, options), enums) = input;
                var diagnostics = new List<Diagnostic>(parsed.Diagnostics);
                var source = LanguageDataEmitter.Emit(
                    parsed.Files,
                    LanguageFileParser.SplitPrefixes(options.Prefixes),
                    options.Namespace,
                    enums.Items,
                    diagnostics
                );
                foreach (var diagnostic in diagnostics)
                {
                    spc.ReportDiagnostic(diagnostic);
                }
                spc.AddSource(GeneratedFileName, SourceText.From(source, Encoding.UTF8));
            }
        );
    }

    /// <summary>Whether an additional file with these options is a Keyed language file.</summary>
    internal static bool IsLanguageFile(AnalyzerConfigOptions options) =>
        options.TryGetValue(FileMetadata, out var value)
        && string.Equals(value, "true", StringComparison.OrdinalIgnoreCase);
}
