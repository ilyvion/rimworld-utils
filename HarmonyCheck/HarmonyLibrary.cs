// HarmonyLibrary.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using System.Reflection;
using System.Reflection.Metadata;
using System.Reflection.PortableExecutable;

namespace HarmonyCheck;

/// <summary>The types and members in one <c>0Harmony.dll</c>.</summary>
/// <remarks>
/// It only sees what an assembly's metadata refers to. A member that is found by name at runtime, and an
/// enum value, which is compiled to a number, aren't in there.
/// </remarks>
internal sealed class HarmonyLibrary
{
    private const string AssemblyName = "0Harmony";

    private readonly Dictionary<string, HarmonyType> types = [];

    /// <param name="Accessible">Whether another assembly can use the type.</param>
    /// <param name="Base">The base type's name, if that is in the same assembly.</param>
    /// <param name="Members">Whether each member can be used from another assembly.</param>
    private sealed record HarmonyType(
        bool Accessible,
        string? Base,
        Dictionary<string, bool> Members
    );

    public HarmonyLibrary(string path)
    {
        using var file = new PEReader(File.OpenRead(path));
        var reader = file.GetMetadataReader();
        foreach (var handle in reader.TypeDefinitions)
        {
            var type = reader.GetTypeDefinition(handle);
            var members = new Dictionary<string, bool>();
            foreach (var field in type.GetFields().Select(reader.GetFieldDefinition))
            {
                members[
                    FieldText(
                        reader.GetString(field.Name),
                        field.DecodeSignature(SignatureNames.Instance, null)
                    )
                ] = IsAccessible(field.Attributes);
            }
            foreach (var method in type.GetMethods().Select(reader.GetMethodDefinition))
            {
                members[
                    MethodText(
                        reader.GetString(method.Name),
                        method.DecodeSignature(SignatureNames.Instance, null)
                    )
                ] = IsAccessible(method.Attributes);
            }
            types[SignatureNames.NameOf(reader, handle)] = new(
                IsAccessible(reader, type),
                !type.BaseType.IsNil && type.BaseType.Kind == HandleKind.TypeDefinition
                    ? SignatureNames.NameOf(reader, (TypeDefinitionHandle)type.BaseType)
                    : null,
                members
            );
        }
    }

    /// <summary>
    /// The Harmony types and members that an assembly refers to and this library doesn't have, or has
    /// only as non-public ones that the assembly may not use.
    /// </summary>
    public IReadOnlyList<string> MissingFor(string assembly)
    {
        using var file = new PEReader(File.OpenRead(assembly));
        if (!file.HasMetadata)
        {
            return [];
        }
        var reader = file.GetMetadataReader();
        var anyAccess = IgnoresHarmonyAccess(reader);
        var missing = new SortedSet<string>(StringComparer.Ordinal);

        foreach (var handle in reader.TypeReferences)
        {
            if (
                IsHarmonyType(reader, handle)
                && SignatureNames.NameOf(reader, handle) is var name
                && !HasType(name, anyAccess)
            )
            {
                _ = missing.Add(name);
            }
        }

        foreach (var member in reader.MemberReferences.Select(reader.GetMemberReference))
        {
            // The members of a missing type are left out, since the type is already listed.
            if (
                ParentType(reader, member.Parent) is not { } parent
                || !IsHarmonyType(reader, parent)
                || SignatureNames.NameOf(reader, parent) is not { } type
                || !HasType(type, anyAccess)
            )
            {
                continue;
            }
            var name = reader.GetString(member.Name);
            var text =
                member.GetKind() == MemberReferenceKind.Field
                    ? FieldText(name, member.DecodeFieldSignature(SignatureNames.Instance, null))
                    : MethodText(name, member.DecodeMethodSignature(SignatureNames.Instance, null));
            if (!HasMember(type, text, anyAccess))
            {
                _ = missing.Add($"{type}: {text}");
            }
        }
        return [.. missing];
    }

    private bool HasType(string name, bool anyAccess) =>
        types.TryGetValue(name, out var type) && (type.Accessible || anyAccess);

    private bool HasMember(string? type, string member, bool anyAccess)
    {
        while (type != null && types.TryGetValue(type, out var found))
        {
            if (found.Members.TryGetValue(member, out var accessible))
            {
                return accessible || anyAccess;
            }
            type = found.Base;
        }
        return false;
    }

    private static string FieldText(string name, string type) => $"{type} {name}";

    private static string MethodText(string name, MethodSignature<string> signature)
    {
        var prefix = signature.Header.IsInstance ? "" : "static ";
        var arity =
            signature.GenericParameterCount == 0 ? "" : $"`{signature.GenericParameterCount}";
        return $"{prefix}{signature.ReturnType} {name}{arity}({string.Join(", ", signature.ParameterTypes)})";
    }

    private static bool IsHarmonyType(MetadataReader reader, TypeReferenceHandle handle)
    {
        var scope = reader.GetTypeReference(handle).ResolutionScope;
        return scope.Kind == HandleKind.TypeReference
            ? IsHarmonyType(reader, (TypeReferenceHandle)scope)
            : scope.Kind == HandleKind.AssemblyReference
                && reader.StringComparer.Equals(
                    reader.GetAssemblyReference((AssemblyReferenceHandle)scope).Name,
                    AssemblyName
                );
    }

    /// <summary>The type a member belongs to, without type arguments, if it is another assembly's.</summary>
    private static TypeReferenceHandle? ParentType(MetadataReader reader, EntityHandle parent)
    {
        if (parent.Kind == HandleKind.TypeSpecification)
        {
            var blob = reader.GetBlobReader(
                reader.GetTypeSpecification((TypeSpecificationHandle)parent).Signature
            );
            if (blob.ReadSignatureTypeCode() != SignatureTypeCode.GenericTypeInstance)
            {
                return null;
            }
            // Whether the generic type is a class or a value type
            _ = blob.ReadCompressedInteger();
            parent = blob.ReadTypeHandle();
        }
        return parent.Kind == HandleKind.TypeReference ? (TypeReferenceHandle)parent : null;
    }

    /// <summary>Whether the assembly was built with Harmony publicized, so it may use non-public members.</summary>
    private static bool IgnoresHarmonyAccess(MetadataReader reader)
    {
        foreach (
            var attribute in reader
                .GetAssemblyDefinition()
                .GetCustomAttributes()
                .Select(reader.GetCustomAttribute)
        )
        {
            // Each assembly declares this attribute itself, since .NET only knows it by name.
            if (
                attribute.Constructor.Kind == HandleKind.MethodDefinition
                && SignatureNames.NameOf(
                    reader,
                    reader
                        .GetMethodDefinition((MethodDefinitionHandle)attribute.Constructor)
                        .GetDeclaringType()
                ) == "System.Runtime.CompilerServices.IgnoresAccessChecksToAttribute"
            )
            {
                var value = reader.GetBlobReader(attribute.Value);
                // The two bytes that every attribute value starts with
                _ = value.ReadUInt16();
                if (value.ReadSerializedString() == AssemblyName)
                {
                    return true;
                }
            }
        }
        return false;
    }

    private static bool IsAccessible(MetadataReader reader, TypeDefinition type)
    {
        var visibility = type.Attributes & TypeAttributes.VisibilityMask;
        return visibility == TypeAttributes.Public
            || (
                visibility
                    is TypeAttributes.NestedPublic
                        or TypeAttributes.NestedFamily
                        or TypeAttributes.NestedFamORAssem
                && IsAccessible(reader, reader.GetTypeDefinition(type.GetDeclaringType()))
            );
    }

    private static bool IsAccessible(MethodAttributes attributes) =>
        (attributes & MethodAttributes.MemberAccessMask)
            is MethodAttributes.Public
                or MethodAttributes.Family
                or MethodAttributes.FamORAssem;

    private static bool IsAccessible(FieldAttributes attributes) =>
        (attributes & FieldAttributes.FieldAccessMask)
            is FieldAttributes.Public
                or FieldAttributes.Family
                or FieldAttributes.FamORAssem;
}
