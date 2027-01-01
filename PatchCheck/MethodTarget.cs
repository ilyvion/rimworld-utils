// MethodTarget.cs
// Copyright (c) 2027 Alexander Krivács Schrøder

using Mono.Cecil;

namespace PatchCheck;

/// <summary>A method as a patch or a lookup names it, before it is looked for.</summary>
/// <param name="Type">The type to look in, if it is known.</param>
/// <param name="Name">The method's, property's or event's name.</param>
/// <param name="Kind">The name of a member of Harmony's <c>MethodType</c>.</param>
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
/// <param name="Method">The method.</param>
/// <param name="Problem">Why Harmony wouldn't find it.</param>
/// <param name="Unknown">Why it can't be told without running the code.</param>
internal sealed record Resolution(
    MethodDefinition? Method = null,
    string? Problem = null,
    string? Unknown = null
);
