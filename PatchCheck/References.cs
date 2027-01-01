// References.cs
// Copyright (c) 2027 Alexander Krivács Schrøder

using Mono.Cecil;

namespace PatchCheck;

/// <summary>Finds referenced assemblies among the given files only.</summary>
internal sealed class References : IAssemblyResolver
{
    private readonly Dictionary<string, string> paths = [];
    private readonly Dictionary<string, AssemblyDefinition> loaded = [];

    public References(IEnumerable<string> files)
    {
        foreach (var file in files)
        {
            paths[Path.GetFileNameWithoutExtension(file)] = file;
        }
    }

    public AssemblyDefinition Resolve(AssemblyNameReference name) =>
        Resolve(name, new ReaderParameters());

    public AssemblyDefinition Resolve(AssemblyNameReference name, ReaderParameters parameters) =>
        Load(name.Name) ?? throw new AssemblyResolutionException(name);

    /// <summary>The definition of a type, or null if its assembly or the type itself is missing.</summary>
    public static TypeDefinition? Definition(TypeReference? type)
    {
        try
        {
            return type?.Resolve();
        }
        catch (AssemblyResolutionException)
        {
            return null;
        }
    }

    /// <summary>
    /// The name of the assembly that defines a type, if it is a reference assembly such as the framework's,
    /// which can lack private members. The game's assemblies have them.
    /// </summary>
    public static string? ReferenceAssembly(TypeReference type) =>
        Definition(type)?.Module.Assembly is { } assembly
        && assembly.CustomAttributes.Any(attribute =>
            attribute.AttributeType.Name == "ReferenceAssemblyAttribute"
        )
            ? assembly.Name.Name
            : null;

    /// <summary>Whether the assembly that a type should be in is among the files.</summary>
    public bool HasAssemblyOf(TypeReference type) =>
        type.GetElementType().Scope is not AssemblyNameReference name
        || paths.ContainsKey(name.Name);

    /// <summary>The type with a name as in <c>Namespace.Outer+Inner</c>.</summary>
    public TypeDefinition? Find(string name) =>
        paths
            .Keys.Select(assembly =>
                Load(assembly)?.MainModule.GetType(name, runtimeName: true) as TypeDefinition
            )
            .FirstOrDefault(type => type != null);

    private AssemblyDefinition? Load(string name)
    {
        if (!loaded.TryGetValue(name, out var assembly))
        {
            if (!paths.TryGetValue(name, out var path))
            {
                return null;
            }
            loaded[name] = assembly = AssemblyDefinition.ReadAssembly(
                path,
                new ReaderParameters { AssemblyResolver = this }
            );
        }
        return assembly;
    }

    public void Dispose()
    {
        foreach (var assembly in loaded.Values)
        {
            assembly.Dispose();
        }
    }
}
