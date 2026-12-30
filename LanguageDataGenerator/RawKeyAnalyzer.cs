// RawKeyAnalyzer.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using System.Collections.Immutable;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.Diagnostics;
using Microsoft.CodeAnalysis.Operations;

namespace LanguageDataGenerator;

/// <summary>
/// Reports string literals that equal a key of the project's language files, which no compile error
/// catches when the key is renamed or removed.
/// </summary>
[DiagnosticAnalyzer(LanguageNames.CSharp)]
public sealed class RawKeyAnalyzer : DiagnosticAnalyzer
{
    public override ImmutableArray<DiagnosticDescriptor> SupportedDiagnostics { get; } =
    [Diagnostics.RawKey];

    public override void Initialize(AnalysisContext context)
    {
        // Generated code, such as T4 output, ships with the mod too.
        context.ConfigureGeneratedCodeAnalysis(
            GeneratedCodeAnalysisFlags.Analyze | GeneratedCodeAnalysisFlags.ReportDiagnostics
        );
        context.EnableConcurrentExecution();
        context.RegisterCompilationStartAction(static start =>
        {
            var keys = ReadKeys(start.Options, start.CancellationToken);
            if (keys.Count > 0)
            {
                start.RegisterOperationAction(
                    context => CheckLiteral(context, keys),
                    OperationKind.Literal
                );
            }
        });
    }

    private static HashSet<string> ReadKeys(AnalyzerOptions options, CancellationToken ct)
    {
        // The generator reports what is wrong with the files.
        var ignored = new List<Diagnostic>();
        var keys = new HashSet<string>(StringComparer.Ordinal);
        foreach (var file in options.AdditionalFiles)
        {
            if (
                LanguageDataSourceGenerator.IsLanguageFile(
                    options.AnalyzerConfigOptionsProvider.GetOptions(file)
                )
            )
            {
                var text = file.GetText(ct)?.ToString() ?? "";
                keys.UnionWith(
                    LanguageFileParser.Parse(file.Path, text, ignored).Entries.Select(e => e.Key)
                );
            }
        }
        return keys;
    }

    private static void CheckLiteral(OperationAnalysisContext context, HashSet<string> keys)
    {
        var literal = context.Operation;
        if (
            literal.ConstantValue is not { HasValue: true, Value: string text }
            || !keys.Contains(text)
            || IsPartOfLongerString(literal)
            // Without a dot, an unrelated string can equal a key by chance.
            || (text.IndexOf('.') < 0 && !IsPassedAsKey(literal))
            || Path.GetFileName(literal.Syntax.SyntaxTree.FilePath)
                == LanguageDataSourceGenerator.GeneratedFileName
        )
        {
            return;
        }
        context.ReportDiagnostic(
            Diagnostic.Create(Diagnostics.RawKey, literal.Syntax.GetLocation(), text)
        );
    }

    /// <summary>Whether the literal is one piece of a key built from several.</summary>
    private static bool IsPartOfLongerString(IOperation literal) =>
        literal.Parent switch
        {
            IBinaryOperation { OperatorKind: BinaryOperatorKind.Add } => true,
            IInterpolatedStringTextOperation
            {
                Parent: IInterpolatedStringOperation { Parts.Length: > 1 }
            } => true,
            _ => false,
        };

    /// <summary>Whether the literal is a key argument of the game's translation methods.</summary>
    private static bool IsPassedAsKey(IOperation literal)
    {
        var parent = literal.Parent;
        while (
            parent
                is IConversionOperation
                    or IInterpolatedStringTextOperation
                    or IInterpolatedStringOperation
        )
        {
            parent = parent.Parent;
        }
        return parent
            is IArgumentOperation
            {
                Parameter:
                {
                    Name: "key" or "backupKey",
                    ContainingSymbol.ContainingType:
                    {
                        Name: "Translator"
                            or "TranslatorFormattedStringExtensions"
                            or "TooltipHandler",
                        ContainingNamespace:
                        { Name: "Verse", ContainingNamespace.IsGlobalNamespace: true }
                    }
                }
            };
    }
}
