// PatchParameters.cs
// Copyright (c) 2027 Alexander Krivács Schrøder

using System.Globalization;
using Mono.Cecil;

namespace PatchCheck;

/// <summary>
/// Compares the parameters of prefixes, postfixes and finalizers with their original's, by the rules of
/// Harmony's <c>EmitCallParameter</c>. It only looks at names, not at types.
/// </summary>
internal static class PatchParameters
{
    private static readonly HashSet<string> AlwaysAvailable =
    [
        "__instance",
        "__originalMethod",
        "__args",
        "__state",
        "__exception",
        "__runOriginal",
    ];

    public static IEnumerable<string> Problems(
        MethodDefinition patch,
        string role,
        MethodDefinition original
    )
    {
        var isPassthrough =
            role == "Postfix"
            && patch.Parameters.Count > 0
            && patch.ReturnType.FullName != "System.Void"
            && TypeNames.Of(patch.Parameters[0].ParameterType) == TypeNames.Of(patch.ReturnType);
        return patch
            .Parameters.Skip(isPassthrough ? 1 : 0)
            .Select(parameter => Problem(patch, parameter, original))
            .OfType<string>();
    }

    private static string? Problem(
        MethodDefinition patch,
        ParameterDefinition parameter,
        MethodDefinition original
    )
    {
        if (HarmonyAttributes.Get(parameter, "HarmonyArgument").FirstOrDefault() is { } attribute)
        {
            var value = attribute.ConstructorArguments[0].Value;
            return attribute
                .ConstructorArguments.Where(a => a.Type.FullName == "HarmonyLib.ArgumentMode")
                .Select(HarmonyAttributes.EnumName)
                .FirstOrDefault("Default") switch
            {
                "Default" => value is int index
                    ? InjectionProblem(
                        parameter.Name,
                        original,
                        () => IndexProblem(index, original)
                    )
                    : ArgumentProblem((string)value, parameter, original),
                "Original" => NameProblem((string)value, original),
                // A variable of the original's, or one that the patches share
                _ => null,
            };
        }
        var name =
            Renamed(patch, parameter.Name)
            ?? Renamed(patch.DeclaringType, parameter.Name)
            ?? parameter.Name;
        return ArgumentProblem(name, parameter, original);
    }

    private static string? ArgumentProblem(
        string name,
        ParameterDefinition parameter,
        MethodDefinition original
    ) =>
        InjectionProblem(
            name,
            original,
            () =>
                // Harmony passes the method that a delegate type with its attributes names.
                References.Definition(parameter.ParameterType)
                    is { } type
                && HarmonyAttributes.HasAny(type)
                    ? null
                    : NameProblem(name, original)
        );

    /// <summary>The problem with one of Harmony's special names, or else what another check gives.</summary>
    private static string? InjectionProblem(
        string name,
        MethodDefinition original,
        Func<string?> checkOther
    ) =>
        name switch
        {
            _ when AlwaysAvailable.Contains(name) => null,
            "__result" => original.ReturnType.FullName == "System.Void"
                ? "the original returns no value for __result"
                : null,
            "__resultRef" => original.ReturnType.IsByReference
                ? null
                : "the original returns no reference for __resultRef",
            ['_', '_', '_', .. var field] => HasField(original.DeclaringType, field)
                ? null
                : $"{TypeNames.Of(original.DeclaringType)} has no field for the parameter '{name}'",
            ['_', '_', .. var number] => int.TryParse(
                number,
                CultureInfo.InvariantCulture,
                out var index
            )
                ? IndexProblem(index, original)
                : NameProblem(name, original),
            _ => checkOther(),
        };

    private static string? NameProblem(string name, MethodDefinition original) =>
        original.Parameters.Any(parameter => parameter.Name == name)
            ? null
            : $"the original has no parameter '{name}', only ({string.Join(", ", original.Parameters.Select(parameter => parameter.Name))})";

    private static string? IndexProblem(int index, MethodDefinition original) =>
        index >= 0 && index < original.Parameters.Count
            ? null
            : $"the original has no parameter number {index}, only {original.Parameters.Count}, counted from 0";

    /// <summary>The name that <c>[HarmonyArgument("name", "originalName")]</c> on a method or class gives.</summary>
    private static string? Renamed(ICustomAttributeProvider provider, string name) =>
        HarmonyAttributes
            .Get(provider, "HarmonyArgument")
            .Where(attribute =>
                attribute.ConstructorArguments.Count == 2
                && Equals(attribute.ConstructorArguments[0].Value, name)
            )
            .Select(attribute => attribute.ConstructorArguments[1].Value as string)
            .FirstOrDefault(renamed => !string.IsNullOrEmpty(renamed));

    private static bool HasField(TypeDefinition type, string name) =>
        int.TryParse(name, CultureInfo.InvariantCulture, out var index)
            ? index < type.Fields.Count
            : TypeNames
                .Hierarchy(type)
                .Any(level =>
                    References.Definition(level)?.Fields.Any(field => field.Name == name) ?? false
                );
}
