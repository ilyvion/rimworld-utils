// UnionModel.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using LanguageDataGenerator;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.Text;

namespace TaggedUnions;

// The generator's pipeline values. They hold no symbols, syntax or Location: those differ in every
// compilation, so nothing would be reused, and they keep their compilation in memory.

/// <summary>What the generator found out about one <c>[TaggedUnion]</c> type.</summary>
/// <param name="Union">What to generate, or null if an error prevents it.</param>
internal sealed record UnionResult(UnionModel? Union, EquatableArray<DiagnosticInfo> Diagnostics);

/// <summary>What the generated code of a union depends on. Names are escaped for source.</summary>
/// <param name="Name">The union's unescaped name, without type parameters.</param>
/// <param name="NameWithTypeParameters">The union's name as its operators return it.</param>
/// <param name="Namespace">The union's namespace, or null for the global one.</param>
/// <param name="PartialDeclarations">
/// The starts of another part of each containing type, outermost first, and of the union itself.
/// </param>
/// <param name="ResultTypeParameter">The name of the type parameter of <c>Match</c>.</param>
internal sealed record UnionModel(
    string HintName,
    string Name,
    string NameWithTypeParameters,
    string? Namespace,
    EquatableArray<string> PartialDeclarations,
    string ResultTypeParameter,
    EquatableArray<CaseModel> Cases
);

/// <summary>A case of a union. Names are escaped for source.</summary>
/// <param name="ParameterName">The case's parameter in <c>Match</c> and <c>Switch</c>.</param>
/// <param name="Parameters">The parameters of the case's constructor.</param>
/// <param name="HasImplicitOperator">Whether to generate a conversion operator.</param>
/// <param name="Properties">
/// The properties to generate, or null if the case has no primary constructor.
/// </param>
internal sealed record CaseModel(
    string Name,
    string ParameterName,
    EquatableArray<ParameterModel> Parameters,
    bool HasImplicitOperator,
    EquatableArray<PropertyModel>? Properties
);

/// <summary>A constructor parameter of a case.</summary>
internal sealed record ParameterModel(string Type, string Name);

/// <summary>A property to generate for a primary constructor's parameter.</summary>
internal sealed record PropertyModel(string Type, string Name, bool NeedsNullCheck);

/// <summary>A diagnostic, as values that are equal across compilations.</summary>
internal sealed record DiagnosticInfo(
    DiagnosticDescriptor Descriptor,
    string FilePath,
    TextSpan Span,
    EquatableArray<string> Arguments
)
{
    public static DiagnosticInfo Create(
        DiagnosticDescriptor descriptor,
        ISymbol symbol,
        params string[] arguments
    )
    {
        var location = symbol.Locations[0];
        return new(
            descriptor,
            location.SourceTree?.FilePath ?? "",
            location.SourceSpan,
            new(arguments)
        );
    }

    /// <summary>
    /// The diagnostic, located in the syntax tree of <paramref name="compilation"/> that it was
    /// found in. <c>#pragma warning</c> and <c>.editorconfig</c> only apply to such a location.
    /// </summary>
    public Diagnostic ToDiagnostic(Compilation compilation)
    {
        var tree = compilation.SyntaxTrees.FirstOrDefault(t =>
            t.FilePath == FilePath && Span.End <= t.Length
        );
        return Diagnostic.Create(
            Descriptor,
            tree?.GetLocation(Span) ?? Location.None,
            [.. Arguments.Items]
        );
    }
}
