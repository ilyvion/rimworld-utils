// HarmonyAttributes.cs
// Copyright (c) 2027 Alexander Krivács Schrøder

using Mono.Cecil;

namespace PatchCheck;

/// <summary>Reads Harmony's attributes.</summary>
internal static class HarmonyAttributes
{
    private const string Namespace = "HarmonyLib.";

    public static IEnumerable<CustomAttribute> Get(
        ICustomAttributeProvider provider,
        string name
    ) =>
        provider.CustomAttributes.Where(attribute =>
            attribute.AttributeType.FullName == Namespace + name
        );

    public static bool Has(ICustomAttributeProvider provider, string name) =>
        Get(provider, name).Any();

    public static bool HasAny(ICustomAttributeProvider provider) =>
        provider.CustomAttributes.Any(attribute =>
            attribute.AttributeType.FullName.StartsWith(Namespace, StringComparison.Ordinal)
        );

    /// <summary>
    /// The target that the <c>[HarmonyPatch]</c> attributes of a patch class and, if given, of one of its
    /// methods describe together. What the method's say replaces what the class's do.
    /// </summary>
    public static MethodTarget Target(
        TypeDefinition patchClass,
        MethodDefinition? patch,
        References references
    )
    {
        var target = new MethodTarget(null, null, "Normal", null);
        var attributes = Get(patchClass, "HarmonyPatch");
        if (patch != null)
        {
            attributes = attributes.Concat(Get(patch, "HarmonyPatch"));
        }
        foreach (var attribute in attributes)
        {
            target = Add(target, attribute, references);
        }
        return target;
    }

    private static MethodTarget Add(
        MethodTarget target,
        CustomAttribute attribute,
        References references
    )
    {
        // HarmonyPatch(string typeName, string methodName, MethodType methodType)
        var hasTypeName =
            attribute.ConstructorArguments
            is [{ Type.FullName: "System.String" }, { Type.FullName: "System.String" }, ..];
        List<TypeReference>? arguments = null;
        for (var i = 0; i < attribute.ConstructorArguments.Count; i++)
        {
            var argument = attribute.ConstructorArguments[i];
            switch (argument.Type.FullName)
            {
                case "System.Type":
                    target = target with { Type = argument.Value as TypeReference ?? target.Type };
                    break;
                case "System.String" when hasTypeName && i == 0:
                    var typeName = (string?)argument.Value ?? "";
                    var type = references.Find(typeName) ?? target.Type;
                    target = target with
                    {
                        Type = type,
                        MissingType = type == null ? typeName : null,
                    };
                    break;
                case "System.String":
                    target = target with { Name = (string?)argument.Value ?? target.Name };
                    break;
                case "HarmonyLib.MethodType":
                    target = target with { Kind = EnumName(argument) };
                    break;
                case "System.Type[]":
                    arguments = Elements(argument)
                        ?.ConvertAll(element => (TypeReference)element.Value);
                    break;
                case "HarmonyLib.ArgumentType[]" when arguments != null:
                    arguments =
                    [
                        .. arguments.Zip(
                            Elements(argument)?.ConvertAll(EnumName)
                                ?? Enumerable.Repeat("Normal", arguments.Count),
                            (type, variation) =>
                                variation switch
                                {
                                    "Ref" or "Out" => new ByReferenceType(type),
                                    "Pointer" => new PointerType(type),
                                    _ => type,
                                }
                        ),
                    ];
                    break;
                default:
                    break;
            }
        }
        return arguments == null ? target : target with { Arguments = arguments };
    }

    private static List<CustomAttributeArgument>? Elements(CustomAttributeArgument array) =>
        (array.Value as CustomAttributeArgument[])?.ToList();

    /// <summary>The name of an enum value, which differ in number between Harmony's versions.</summary>
    public static string EnumName(CustomAttributeArgument argument) =>
        References
            .Definition(argument.Type)
            ?.Fields.FirstOrDefault(field =>
                field.HasConstant && Equals(field.Constant, argument.Value)
            )
            ?.Name
        ?? $"{argument.Value}";
}
