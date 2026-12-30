// EnumResolver.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using System.Globalization;
using Microsoft.CodeAnalysis;

namespace LanguageDataGenerator;

/// <summary>An enum member, with its constant value as invariant text.</summary>
internal sealed record EnumMember(string Name, string Value);

/// <summary>An enum type a key group names.</summary>
/// <param name="FullName">The fully qualified name, <c>global::</c> included.</param>
/// <param name="Members">The members in declaration order.</param>
internal sealed record EnumModel(string FullName, EquatableArray<EnumMember> Members);

/// <summary>What a type name in a group comment stands for.</summary>
/// <param name="RequestedName">The name as a group comment writes it.</param>
/// <param name="Model">The enum, or null when the compilation can't use one by that name.</param>
/// <param name="Problem">Why <paramref name="Model"/> is null; otherwise empty.</param>
internal sealed record EnumResolution(string RequestedName, EnumModel? Model, string Problem);

internal static class EnumResolver
{
    /// <summary>
    /// Finds each named enum the way C# would from inside <paramref name="rootNamespace"/>.
    /// </summary>
    public static EquatableArray<EnumResolution> Resolve(
        IEnumerable<string> names,
        string rootNamespace,
        Compilation compilation
    ) => new([.. names.Select(name => Resolve(name, rootNamespace, compilation))]);

    private static EnumResolution Resolve(
        string name,
        string rootNamespace,
        Compilation compilation
    )
    {
        var types = Candidates(name, rootNamespace)
            .Select(candidate => FindTypes(compilation, candidate))
            .FirstOrDefault(t => t.Count > 0);
        if (types == null)
        {
            return new EnumResolution(name, null, $"no type '{name}' was found");
        }
        var accessible = types
            .Where(t => compilation.IsSymbolAccessibleWithin(t, compilation.Assembly))
            .ToList();
        if (accessible.Count > 1)
        {
            var assemblies = accessible
                .Select(t => t.ContainingAssembly.Name)
                .OrderBy(n => n, StringComparer.Ordinal);
            return new EnumResolution(
                name,
                null,
                $"'{accessible[0].ToDisplayString()}' is ambiguous: it is in {string.Join(" and ", assemblies)}"
            );
        }
        var type = accessible.FirstOrDefault() ?? types[0];
        if (type.TypeKind != TypeKind.Enum)
        {
            return new EnumResolution(name, null, $"'{type.ToDisplayString()}' is not an enum");
        }
        if (accessible.Count == 0)
        {
            return new EnumResolution(
                name,
                null,
                $"'{type.ToDisplayString()}' is not accessible from this project"
            );
        }
        var members = type.GetMembers()
            .OfType<IFieldSymbol>()
            .Where(f => f.HasConstantValue)
            .Select(f => new EnumMember(
                f.Name,
                Convert.ToString(f.ConstantValue, CultureInfo.InvariantCulture) ?? ""
            ))
            .ToArray();
        var model = new EnumModel(
            type.ToDisplayString(SymbolDisplayFormat.FullyQualifiedFormat),
            new EquatableArray<EnumMember>(members)
        );
        return new EnumResolution(name, model, "");
    }

    private static IEnumerable<string> Candidates(string name, string rootNamespace)
    {
        var ns = rootNamespace;
        while (ns.Length > 0)
        {
            yield return $"{ns}.{name}";
            var dot = ns.LastIndexOf('.');
            ns = dot < 0 ? "" : ns.Substring(0, dot);
        }
        yield return name;
    }

    /// <summary>
    /// Looks a dotted name up, trying each split into namespace and nested types. Returns several
    /// types when several referenced assemblies define the name and the project itself doesn't.
    /// </summary>
    private static IReadOnlyList<INamedTypeSymbol> FindTypes(
        Compilation compilation,
        string dottedName
    )
    {
        var name = dottedName;
        while (true)
        {
            // Prefers the project's own type, and is null when several references define the name.
            if (compilation.GetTypeByMetadataName(name) is { } type)
            {
                return [type];
            }
            var types = compilation.GetTypesByMetadataName(name);
            if (types.Length > 0)
            {
                return types;
            }
            var dot = name.LastIndexOf('.');
            if (dot < 0)
            {
                return [];
            }
            name = name.Substring(0, dot) + "+" + name.Substring(dot + 1);
        }
    }
}
