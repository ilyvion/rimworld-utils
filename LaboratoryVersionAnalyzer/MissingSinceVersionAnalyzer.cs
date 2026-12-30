// MissingSinceVersionAnalyzer.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using System.Collections.Immutable;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using Microsoft.CodeAnalysis.Diagnostics;

namespace LaboratoryVersionAnalyzer;

/// <summary>
/// Reports API of ilyvion's Laboratory without a <c>[SinceVersion]</c> attribute, which
/// <see cref="SinceVersionAnalyzer"/> needs to check the mods that use it: public members, and
/// the non-public fields of patch operations, which patches set. Only acts on the assembly that
/// declares the attribute.
/// </summary>
[DiagnosticAnalyzer(LanguageNames.CSharp)]
public sealed class MissingSinceVersionAnalyzer : DiagnosticAnalyzer
{
    public static readonly DiagnosticDescriptor MissingSinceVersion = new(
        id: "LAB0003",
        title: "Laboratory API has no [SinceVersion]",
        messageFormat: "'{0}' is {2} without a version; add [{1}SinceVersion(major, minor, build)] with the version that adds it",
        category: "Laboratory",
        defaultSeverity: DiagnosticSeverity.Warning,
        isEnabledByDefault: true
    );

    public override ImmutableArray<DiagnosticDescriptor> SupportedDiagnostics { get; } =
    [MissingSinceVersion];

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
                    is not { } attribute
                || !SymbolEqualityComparer.Default.Equals(
                    attribute.ContainingAssembly,
                    start.Compilation.Assembly
                )
            )
            {
                return;
            }

            start.RegisterSymbolAction(
                symbol => Check(symbol, attribute),
                SymbolKind.NamedType,
                SymbolKind.Method,
                SymbolKind.Property,
                SymbolKind.Field,
                SymbolKind.Event
            );
        });
    }

    private static void Check(SymbolAnalysisContext context, INamedTypeSymbol attribute)
    {
        var symbol = context.Symbol;
        var isPatchField = IsNonPublicPatchField(symbol);
        if (
            // Has no place for the attribute
            symbol.IsImplicitlyDeclared
            // An extension block, which can't have attributes; its members can
            || symbol is INamedTypeSymbol { CanBeReferencedByName: false }
            // Mods can call an override through the member it overrides, whatever the version
            || symbol.IsOverride
            || symbol
                is IMethodSymbol
                {
                    MethodKind: not (
                        MethodKind.Ordinary
                        or MethodKind.Constructor
                        or MethodKind.UserDefinedOperator
                        or MethodKind.Conversion
                    )
                }
            || !(IsVisibleToMods(symbol) || isPatchField)
            || symbol
                .GetAttributes()
                .Any(data => SymbolEqualityComparer.Default.Equals(data.AttributeClass, attribute))
        )
        {
            return;
        }

        context.ReportDiagnostic(
            Diagnostic.Create(
                MissingSinceVersion,
                symbol.Locations[0],
                symbol.ToDisplayString(SymbolDisplayFormat.CSharpShortErrorMessageFormat),
                AttributeTarget(symbol, context.CancellationToken),
                isPatchField ? "a field that patches can set" : "public API"
            )
        );
    }

    /// <summary>
    /// Whether the symbol is a non-public field that patch XML sets. Defs use public fields for XML
    /// and non-public ones for state, so theirs don't count.
    /// </summary>
    private static bool IsNonPublicPatchField(ISymbol symbol)
    {
        if (
            symbol is not IFieldSymbol { IsStatic: false, ContainingType: { } type }
            || IsVisibleToMods(symbol)
            || !IsVisibleToMods(type)
            || symbol
                .GetAttributes()
                .Any(data => data.AttributeClass?.ToDisplayString() == "Verse.UnsavedAttribute")
        )
        {
            return false;
        }

        for (var current = type.BaseType; current != null; current = current.BaseType)
        {
            if (current.ToDisplayString() == "Verse.PatchOperation")
            {
                return true;
            }
        }
        return false;
    }

    private static bool IsVisibleToMods(ISymbol symbol)
    {
        for (var current = symbol; current != null; current = current.ContainingType)
        {
            if (
                current.DeclaredAccessibility
                is not (
                    Accessibility.Public
                    or Accessibility.Protected
                    or Accessibility.ProtectedOrInternal
                )
            )
            {
                return false;
            }
        }
        return true;
    }

    /// <summary>
    /// The target the attribute needs where the member is declared by another declaration: a
    /// primary constructor by its type, and a record's property by a parameter.
    /// </summary>
    private static string AttributeTarget(ISymbol symbol, CancellationToken cancellationToken) =>
        symbol.DeclaringSyntaxReferences.FirstOrDefault()?.GetSyntax(cancellationToken) switch
        {
            TypeDeclarationSyntax when symbol is IMethodSymbol => "method: ",
            ParameterSyntax => "property: ",
            _ => "",
        };
}
