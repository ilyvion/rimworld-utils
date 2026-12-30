// EquatableArray.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using System.Collections;

namespace LanguageDataGenerator;

/// <summary>
/// An array compared by its elements, for incremental pipeline values. TaggedUnions compiles this
/// file too.
/// </summary>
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
