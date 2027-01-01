// TypeNames.cs
// Copyright (c) 2027 Alexander Krivács Schrøder

using Mono.Cecil;

namespace PatchCheck;

/// <summary>
/// Compares types by name, without the assemblies they come from: an attribute, a patch and the game's
/// assembly can each refer to the same type through another assembly.
/// </summary>
internal static class TypeNames
{
    /// <summary>A type's full name, in which <c>in</c> parameters are plain <c>ref</c> ones, as at runtime.</summary>
    /// <param name="type">The type.</param>
    /// <param name="context">The closed generic type whose arguments replace its type parameters.</param>
    public static string Of(TypeReference type, GenericInstanceType? context = null) =>
        type switch
        {
            IModifierType modified => Of(modified.ElementType, context),
            PinnedType pinned => Of(pinned.ElementType, context),
            ByReferenceType reference => $"{Of(reference.ElementType, context)}&",
            PointerType pointer => $"{Of(pointer.ElementType, context)}*",
            ArrayType array =>
                $"{Of(array.ElementType, context)}[{new string(',', array.Rank - 1)}]",
            GenericInstanceType generic =>
                $"{generic.ElementType.FullName}<{string.Join(", ", generic.GenericArguments.Select(argument => Of(argument, context)))}>",
            GenericParameter { Type: GenericParameterType.Type } parameter
                when context != null && parameter.Position < context.GenericArguments.Count => Of(
                context.GenericArguments[parameter.Position]
            ),
            GenericParameter { Type: GenericParameterType.Method } parameter =>
                $"!!{parameter.Position}",
            GenericParameter parameter => $"!{parameter.Position}",
            _ => type.FullName,
        };

    /// <summary>A base type with the type arguments that its subclass gives it.</summary>
    public static TypeReference Close(TypeReference type, GenericInstanceType? context)
    {
        if (type is not GenericInstanceType generic || context == null)
        {
            return type;
        }
        var closed = new GenericInstanceType(generic.ElementType);
        foreach (var argument in generic.GenericArguments)
        {
            closed.GenericArguments.Add(
                argument is GenericParameter { Type: GenericParameterType.Type } parameter
                && parameter.Position < context.GenericArguments.Count
                    ? context.GenericArguments[parameter.Position]
                    : Close(argument, context)
            );
        }
        return closed;
    }

    /// <summary>A type and its base types, the type itself first.</summary>
    public static IEnumerable<TypeReference> Hierarchy(TypeReference type)
    {
        var current = type;
        while (current != null)
        {
            yield return current;
            current = References.Definition(current)?.BaseType is { } parent
                ? Close(parent, current as GenericInstanceType)
                : null;
        }
    }

    /// <summary>Whether a parameter of the named type accepts an argument of another type.</summary>
    public static bool Accepts(string parameter, TypeReference argument) =>
        Of(argument) == parameter
        || (
            argument is not (ByReferenceType or PointerType)
            && (
                parameter == "System.Object"
                || Hierarchy(argument)
                    .Any(type =>
                        Of(type) == parameter
                        || (
                            References
                                .Definition(type)
                                ?.Interfaces.Any(implemented =>
                                    Of(
                                        Close(
                                            implemented.InterfaceType,
                                            type as GenericInstanceType
                                        )
                                    ) == parameter
                                )
                            ?? false
                        )
                    )
            )
        );
}
