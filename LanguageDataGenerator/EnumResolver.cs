using System.Collections;
using System.Globalization;
using Microsoft.CodeAnalysis;

namespace LanguageDataGenerator;

/// <summary>An array compared by its elements, for incremental pipeline values.</summary>
internal readonly struct EquatableArray<T>(T[] items)
    : IEquatable<EquatableArray<T>>,
        IEnumerable<T>
    where T : IEquatable<T>
{
    private readonly T[]? _items = items;

    public T[] Items => _items ?? [];

    public bool Equals(EquatableArray<T> other) => Items.SequenceEqual(other.Items);

    public override bool Equals(object? obj) => obj is EquatableArray<T> other && Equals(other);

    public override int GetHashCode()
    {
        var hash = 17;
        foreach (var item in Items)
        {
            hash = (hash * 31) + item.GetHashCode();
        }
        return hash;
    }

    public IEnumerator<T> GetEnumerator() => ((IEnumerable<T>)Items).GetEnumerator();

    IEnumerator IEnumerable.GetEnumerator() => GetEnumerator();
}

/// <summary>An enum member, with its constant value as invariant text.</summary>
internal sealed record EnumMember(string Name, string Value);

/// <summary>An enum type a key group names.</summary>
/// <param name="RequestedName">The name as a group comment writes it.</param>
/// <param name="FullName">The fully qualified name, <c>global::</c> included.</param>
/// <param name="Members">The members in declaration order.</param>
internal sealed record EnumModel(
    string RequestedName,
    string FullName,
    EquatableArray<EnumMember> Members
);

internal static class EnumResolver
{
    /// <summary>
    /// Finds each named enum the way C# would from inside <paramref name="rootNamespace"/>; a name
    /// that isn't an enum the compilation can use is left out.
    /// </summary>
    public static EquatableArray<EnumModel> Resolve(
        IEnumerable<string> names,
        string rootNamespace,
        Compilation compilation
    )
    {
        var models = new List<EnumModel>();
        foreach (var name in names)
        {
            var type = Candidates(name, rootNamespace)
                .Select(candidate => FindType(compilation, candidate))
                .FirstOrDefault(t => t != null);
            if (
                type is not { TypeKind: TypeKind.Enum }
                || !compilation.IsSymbolAccessibleWithin(type, compilation.Assembly)
            )
            {
                continue;
            }
            var members = type.GetMembers()
                .OfType<IFieldSymbol>()
                .Where(f => f.HasConstantValue)
                .Select(f => new EnumMember(
                    f.Name,
                    Convert.ToString(f.ConstantValue, CultureInfo.InvariantCulture) ?? ""
                ))
                .ToArray();
            models.Add(
                new EnumModel(
                    name,
                    type.ToDisplayString(SymbolDisplayFormat.FullyQualifiedFormat),
                    new EquatableArray<EnumMember>(members)
                )
            );
        }
        return new EquatableArray<EnumModel>([.. models]);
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

    /// <summary>Looks a dotted name up, trying each split into namespace and nested types.</summary>
    private static INamedTypeSymbol? FindType(Compilation compilation, string dottedName)
    {
        var name = dottedName;
        while (true)
        {
            if (compilation.GetTypeByMetadataName(name) is { } type)
            {
                return type;
            }
            var dot = name.LastIndexOf('.');
            if (dot < 0)
            {
                return null;
            }
            name = name.Substring(0, dot) + "+" + name.Substring(dot + 1);
        }
    }
}
