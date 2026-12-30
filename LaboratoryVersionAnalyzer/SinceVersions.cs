// SinceVersions.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using Microsoft.CodeAnalysis;

namespace LaboratoryVersionAnalyzer;

/// <summary>Reads the versions that <c>[SinceVersion]</c> attributes give for symbols.</summary>
internal sealed class SinceVersions(INamedTypeSymbol attribute)
{
    /// <summary>The version that has the symbol and every type it is nested in.</summary>
    public Version? Required(ISymbol symbol)
    {
        Version? required = null;
        for (var current = Definition(symbol); current != null; current = current.ContainingType)
        {
            if (Own(current) is { } version && (required == null || version > required))
            {
                required = version;
            }
        }
        return required;
    }

    /// <summary>The version in the symbol's own attribute.</summary>
    public Version? Own(ISymbol symbol)
    {
        foreach (var data in Definition(symbol).GetAttributes())
        {
            if (
                SymbolEqualityComparer.Default.Equals(data.AttributeClass, attribute)
                && data.ConstructorArguments is { Length: 3 } arguments
                && arguments[0].Value is int major
                && arguments[1].Value is int minor
                && arguments[2].Value is int build
            )
            {
                return new Version(major, minor, build);
            }
        }
        return null;
    }

    private static ISymbol Definition(ISymbol symbol) =>
        symbol is IMethodSymbol { ReducedFrom: { } extension }
            ? extension
            : symbol.OriginalDefinition;
}
