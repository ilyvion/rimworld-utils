// PatchedAssembly.cs
// Copyright (c) 2027 Alexander Krivács Schrøder

using Mono.Cecil;
using Mono.Cecil.Cil;

namespace PatchCheck;

/// <summary>A line of a source file, by the path in the debug symbols.</summary>
internal sealed record SourceLine(string File, int Line);

/// <summary>A place in an assembly that names a method to patch, or a member to look up.</summary>
/// <param name="Location">The source file and line, or the type's name if the line isn't known.</param>
/// <param name="Target">What it names, or null if that is only known at runtime.</param>
/// <param name="Resolution">What looking for the target gave.</param>
/// <param name="Patch">The patch method that Harmony would apply to the target, if there is one.</param>
/// <param name="Role">What kind of patch that is, such as <c>Prefix</c>.</param>
/// <param name="Lookup">The first line of the statement with an <c>AccessTools</c> lookup, if it is one and the line is known.</param>
internal sealed record TargetUse(
    string Location,
    MethodTarget? Target,
    Resolution Resolution,
    MethodDefinition? Patch = null,
    string? Role = null,
    SourceLine? Lookup = null
)
{
    /// <summary>What would fail when the patch is applied or the lookup runs.</summary>
    public IEnumerable<string> Problems =>
        Resolution.Problem is { } problem ? [$"{Target}: {problem}"]
        : Patch == null || Resolution.Method is not { } original ? []
        // Harmony applies a reverse patch of an abstract method without an error.
        : original.IsAbstract && Role != "ReversePatch"
            ? [$"{Role} of {Target}: the original is abstract, so it has no body to patch"]
        : Role is not ("Prefix" or "Postfix" or "Finalizer")
        // The parameters of an infix belong to a call inside the original.
        || HarmonyAttributes.Has(Patch, "HarmonyInfix")
            ? []
        : PatchParameters
            .Problems(Patch, Role, original)
            .Select(text => $"{Role} of {Target}: {text}");
}

/// <summary>
/// The Harmony patch targets and <c>AccessTools</c> lookups in a built assembly, resolved against its
/// references. Nothing in the assembly is run.
/// </summary>
internal sealed class PatchedAssembly : IDisposable
{
    private static readonly string[] Roles =
    [
        "Prefix",
        "Postfix",
        "Transpiler",
        "Finalizer",
        "ReversePatch",
    ];

    private readonly References references;
    private readonly ModuleDefinition module;

    public PatchedAssembly(string path, IEnumerable<string> references)
    {
        this.references = new(references);
        module = ModuleDefinition.ReadModule(
            path,
            new ReaderParameters
            {
                AssemblyResolver = this.references,
                ReadSymbols = true,
                SymbolReaderProvider = new DefaultSymbolReaderProvider(throwIfNoSymbol: false),
            }
        );
    }

    public void Dispose()
    {
        module.Dispose();
        references.Dispose();
    }

    public IEnumerable<TargetUse> FindTargets()
    {
        foreach (var type in module.GetTypes())
        {
            var lookups = type
                .Methods.Where(method => method.HasBody)
                .ToDictionary(
                    method => method,
                    method => new MethodLookups(method.Body, references)
                );
            foreach (var (method, found) in lookups)
            {
                foreach (var lookup in found.Found)
                {
                    yield return new(
                        Location(method, lookup.Call),
                        lookup.Target,
                        Resolve(lookup.Target),
                        Lookup: Line(method, lookup.Call)
                    );
                }
            }
            if (HarmonyAttributes.Has(type, "HarmonyPatch"))
            {
                foreach (var use in FindPatches(type, lookups))
                {
                    yield return use;
                }
            }
        }
    }

    private IEnumerable<TargetUse> FindPatches(
        TypeDefinition type,
        Dictionary<MethodDefinition, MethodLookups> lookups
    )
    {
        var patches = type
            .Methods.Select(method => (Method: method, Role: RoleOf(method)))
            .Where(patch => patch.Role != null)
            .ToList();
        var chooser = FindAuxiliary(type, "TargetMethods") ?? FindAuxiliary(type, "TargetMethod");
        if (chooser != null || HarmonyAttributes.Has(type, "HarmonyPatchAll"))
        {
            // The lookup itself is among the other lookups.
            var target =
                chooser != null && lookups.TryGetValue(chooser, out var found)
                    ? found.Returned?.Target
                    : null;
            var resolution = Resolve(target);
            foreach (var (method, role) in patches)
            {
                yield return new(
                    Location(method),
                    target,
                    resolution.Problem == null
                        ? resolution
                        : new(Unknown: "its TargetMethod finds no method"),
                    method,
                    role
                );
            }
            yield break;
        }

        foreach (var (method, role) in patches)
        {
            var target = HarmonyAttributes.Target(type, method, references);
            yield return new(Location(method), target, Resolve(target), method, role);
        }
        if (patches.Count == 0)
        {
            var target = HarmonyAttributes.Target(type, null, references);
            if (target.Name != null || target.Kind != "Normal")
            {
                yield return new(type.FullName, target, Resolve(target));
            }
        }
    }

    private Resolution Resolve(MethodTarget? target) =>
        target == null
            ? new(Unknown: "the target is only known at runtime")
            : TargetResolver.Resolve(target, references);

    private static string? RoleOf(MethodDefinition method) =>
        Array.Find(
            Roles,
            role => method.Name == role || HarmonyAttributes.Has(method, $"Harmony{role}")
        );

    private static MethodDefinition? FindAuxiliary(TypeDefinition type, string name) =>
        type.Methods.FirstOrDefault(method => HarmonyAttributes.Has(method, $"Harmony{name}"))
        ?? type.Methods.FirstOrDefault(method => method.Name == name);

    private static string Location(MethodDefinition method, Instruction? instruction = null) =>
        Line(method, instruction) is { } place
            ? $"{place.File}({place.Line})"
            : $"{method.DeclaringType.FullName}.{method.Name}";

    private static SourceLine? Line(MethodDefinition method, Instruction? instruction)
    {
        var points = method.DebugInformation.SequencePoints.Where(point => !point.IsHidden);
        var point =
            instruction == null
                ? points.FirstOrDefault()
                : points.LastOrDefault(point => point.Offset <= instruction.Offset);
        return point == null ? null : new(point.Document.Url, point.StartLine);
    }
}
