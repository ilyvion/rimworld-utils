// MethodTarget.cs
// Copyright (c) 2027 Alexander Krivács Schrøder

using Mono.Cecil;

namespace PatchCheck;

/// <summary>A method, field or property as a patch or a lookup names it, before it is looked for.</summary>
/// <param name="Type">The type to look in, if it is known.</param>
/// <param name="Name">The method's, field's, property's or event's name.</param>
/// <param name="Kind">
/// The name of a member of Harmony's <c>MethodType</c>, <see cref="Field"/> or <see cref="Property"/>.
/// </param>
/// <param name="Arguments">The parameter types, or null if none are given.</param>
/// <param name="Inherited">Whether the type's base types are looked through too.</param>
/// <param name="MissingType">The type's name, if it is given as a string and no reference has the type.</param>
internal sealed record MethodTarget(
    TypeReference? Type,
    string? Name,
    string Kind,
    IReadOnlyList<TypeReference>? Arguments,
    bool Inherited = false,
    string? MissingType = null
)
{
    public const string Field = "Field";
    public const string Property = "Property";

    public override string ToString()
    {
        var type = Type == null ? MissingType ?? "?" : TypeNames.Of(Type);
        var arguments =
            Arguments == null
                ? ""
                : $"({string.Join(", ", Arguments.Select(argument => TypeNames.Of(argument)))})";
        return Kind switch
        {
            "Normal" => $"{type}.{Name}{arguments}",
            _ when Name == null => $"{type} [{Kind}]{arguments}",
            _ => $"{type}.{Name} [{Kind}]{arguments}",
        };
    }
}

/// <summary>What looking for a <see cref="MethodTarget"/> gave: one of the three values.</summary>
/// <param name="Member">The method, field or property.</param>
/// <param name="Problem">Why Harmony wouldn't find it.</param>
/// <param name="Unknown">Why it can't be told without running the code.</param>
internal sealed record Resolution(
    IMemberDefinition? Member = null,
    string? Problem = null,
    string? Unknown = null
)
{
    public MethodDefinition? Method => Member as MethodDefinition;
}
