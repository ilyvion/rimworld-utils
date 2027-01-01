// TargetResolver.cs
// Copyright (c) 2027 Alexander Krivács Schrøder

using Mono.Cecil;

namespace PatchCheck;

/// <summary>
/// Finds the methods, fields and properties that Harmony would, by the rules of its <c>AccessTools</c>.
/// </summary>
/// <remarks>
/// One rule is stricter: a number type that is only converted to the parameter's, such as <c>int</c> for
/// <c>float</c>, doesn't match.
/// </remarks>
internal static class TargetResolver
{
    public static Resolution Resolve(MethodTarget target, References references) =>
        target.Type switch
        {
            null when target.MissingType != null => new(
                Unknown: $"none of the references has the type '{target.MissingType}'"
            ),
            null => new(Problem: "the patch names no type"),
            GenericParameter => new(Unknown: "the type is a type parameter"),
            var type when !references.HasAssemblyOf(type) => new(
                Unknown: $"{type.GetElementType().Scope.Name} isn't one of the references"
            ),
            var type => References.Definition(type) is { } definition
                ? Find(target, definition)
                : new(Problem: $"there is no type {TypeNames.Of(type)}"),
        };

    private static Resolution Find(MethodTarget target, TypeDefinition type) =>
        target.Kind switch
        {
            "Normal" => FindMethod(target, target.Name),
            "Constructor" => FindMethod(
                target with
                {
                    Arguments = target.Arguments ?? [],
                },
                ".ctor"
            ),
            "StaticConstructor" => Found(type.Methods.FirstOrDefault(m => m.Name == ".cctor")),
            "Finalizer" => Found(type.Methods.FirstOrDefault(m => m.Name == "Finalize")),
            "Getter" => FindProperty(target, property => property.GetMethod),
            "Setter" => FindProperty(target, property => property.SetMethod),
            MethodTarget.Field => FindField(target),
            MethodTarget.Property => FindProperty(target, property => property),
            "EventAdd" => Found(type.Events.FirstOrDefault(e => e.Name == target.Name)?.AddMethod),
            "EventRemove" => Found(
                type.Events.FirstOrDefault(e => e.Name == target.Name)?.RemoveMethod
            ),
            "Enumerator" or "Async" => FindMoveNext(target),
            _ => target.Kind.StartsWith("Operator", StringComparison.Ordinal)
                ? FindMethod(target, $"op_{target.Kind["Operator".Length..]}")
                : new(Unknown: $"unknown kind of method {target.Kind}"),
        };

    private static Resolution Found(MethodDefinition? method) =>
        method == null ? new(Problem: "there is no such method") : new(method);

    /// <summary>The result for a member that none of the searched types has.</summary>
    private static Resolution Missing(string problem, IEnumerable<TypeReference> searched) =>
        searched
            .Where(type => type.FullName != "System.Object")
            .Select(References.ReferenceAssembly)
            .FirstOrDefault(name => name != null)
            is { } assembly
            ? new(Unknown: $"{assembly} is a reference assembly, which can lack private members")
            : new(Problem: problem);

    /// <summary>
    /// The result for a field or property that none of the searched types has. A lookup that leaves out the
    /// base types may have missed it there.
    /// </summary>
    private static Resolution MissingLookup(
        MethodTarget target,
        string problem,
        Func<TypeDefinition, bool> hasMember
    ) =>
        TypeNames
            .Hierarchy(target.Type!)
            .Skip(1)
            .FirstOrDefault(parent => References.Definition(parent) is { } type && hasMember(type))
            is { } declaring
            ? new(Problem: $"the type only inherits it: look it up on {TypeNames.Of(declaring)}")
            : Missing(problem, Levels(target));

    private static Resolution FindField(MethodTarget target) =>
        Levels(target)
            .Select(level =>
                References.Definition(level)?.Fields.FirstOrDefault(f => f.Name == target.Name)
            )
            .FirstOrDefault(field => field != null)
            is { } found
            ? new(found)
            : MissingLookup(
                target,
                "there is no such field",
                type => type.Fields.Any(field => field.Name == target.Name)
            );

    private static Resolution FindMethod(MethodTarget target, string? name)
    {
        if (string.IsNullOrEmpty(name))
        {
            return new(Problem: "the patch names no method");
        }
        List<MethodDefinition> named = [];
        foreach (var level in Levels(target))
        {
            var candidates = Candidates(level, name, target.Inherited).ToList();
            named.AddRange(candidates.Select(candidate => candidate.Method).Except(named));
            if (target.Arguments == null)
            {
                switch (candidates.Count)
                {
                    case 0:
                        continue;
                    case 1:
                        return new(candidates[0].Method);
                    default:
                        // AccessTools.Method then looks for an overload without parameters.
                        return
                            target.Inherited
                            && FindMethod(target with { Arguments = [] }, name).Method is { } empty
                            ? new(empty)
                            : new(Problem: $"it is ambiguous{Overloads(named)}");
                }
            }

            var (exact, _) = candidates.Find(candidate =>
                candidate.Parameters.SequenceEqual(
                    target.Arguments.Select(argument => TypeNames.Of(argument))
                )
            );
            if (exact != null)
            {
                return new(exact);
            }
            var accepting = candidates.FindAll(candidate =>
                candidate.Parameters.Count == target.Arguments.Count
                && candidate
                    .Parameters.Zip(target.Arguments)
                    .All(pair => TypeNames.Accepts(pair.First, pair.Second))
            );
            if (accepting.Count > 0)
            {
                return accepting.Count == 1
                    ? new(accepting[0].Method)
                    : new(Problem: $"no overload has exactly these parameters{Overloads(named)}");
            }
        }

        if (named.Count > 0)
        {
            return Missing($"no overload has these parameters{Overloads(named)}", Levels(target));
        }
        var declaring =
            target.Inherited || name == ".ctor"
                ? null
                : TypeNames
                    .Hierarchy(target.Type!)
                    .Skip(1)
                    .FirstOrDefault(parent => Candidates(parent, name, inherited: false).Any());
        return declaring == null
            ? Missing("there is no such method", Levels(target))
            : new(Problem: $"the type only inherits it: patch it on {TypeNames.Of(declaring)}");
    }

    private static IEnumerable<TypeReference> Levels(MethodTarget target) =>
        TypeNames.Hierarchy(target.Type!).Take(target.Inherited ? int.MaxValue : 1);

    /// <summary>
    /// The methods with a name that reflection finds in a type, and the names of their parameter types.
    /// </summary>
    private static IEnumerable<(MethodDefinition Method, List<string> Parameters)> Candidates(
        TypeReference type,
        string name,
        bool inherited
    )
    {
        List<List<string>> seen = [];
        foreach (var level in TypeNames.Hierarchy(type).Take(inherited ? int.MaxValue : 1))
        {
            var isDeclaring = ReferenceEquals(level, type);
            foreach (
                var method in References.Definition(level)?.Methods.Where(m => m.Name == name) ?? []
            )
            {
                // Of the base types' methods, reflection leaves out private, static and overridden ones.
                if (!isDeclaring && (method.IsPrivate || method.IsStatic || method.IsConstructor))
                {
                    continue;
                }
                var parameters = method
                    .Parameters.Select(parameter =>
                        TypeNames.Of(parameter.ParameterType, level as GenericInstanceType)
                    )
                    .ToList();
                if (isDeclaring || !seen.Exists(parameters.SequenceEqual))
                {
                    seen.Add(parameters);
                    yield return (method, parameters);
                }
            }
        }
    }

    /// <summary>Finds a property, and returns it or one of its accessors.</summary>
    private static Resolution FindProperty(
        MethodTarget target,
        Func<PropertyDefinition, IMemberDefinition?> select
    )
    {
        foreach (var level in Levels(target))
        {
            var properties = References
                .Definition(level)!
                .Properties.Where(property =>
                    string.IsNullOrEmpty(target.Name)
                        ? property.HasParameters
                            && (
                                target.Arguments == null
                                || property
                                    .Parameters.Select(parameter =>
                                        TypeNames.Of(
                                            parameter.ParameterType,
                                            level as GenericInstanceType
                                        )
                                    )
                                    .SequenceEqual(
                                        target.Arguments.Select(argument => TypeNames.Of(argument))
                                    )
                            )
                        : property.Name == target.Name
                )
                .ToList();
            if (properties.Count > 1)
            {
                return new(Problem: "several properties match");
            }
            if (properties.Count == 1)
            {
                return select(properties[0]) is { } member
                    ? new(member)
                    : Missing(
                        $"the property has no {(target.Kind == "Getter" ? "getter" : "setter")}",
                        [level]
                    );
            }
        }
        const string Problem = "there is no such property";
        return target.Kind == MethodTarget.Property
            ? MissingLookup(
                target,
                Problem,
                type => type.Properties.Any(property => property.Name == target.Name)
            )
            : Missing(Problem, Levels(target));
    }

    /// <summary>Finds the compiler's <c>MoveNext</c> method for an iterator or an async method.</summary>
    private static Resolution FindMoveNext(MethodTarget target)
    {
        var resolution = FindMethod(target, target.Name);
        if (resolution.Method is not { } method)
        {
            return resolution;
        }
        var attribute = $"{(target.Kind == "Async" ? "Async" : "Iterator")}StateMachineAttribute";
        var machine =
            method
                .CustomAttributes.FirstOrDefault(a => a.AttributeType.Name == attribute)
                ?.ConstructorArguments[0]
                .Value as TypeReference;
        return
            References
                .Definition(machine)
                ?.Methods.FirstOrDefault(candidate => candidate.Name == "MoveNext")
                is { } moveNext
            ? new(moveNext)
            : new(Unknown: $"the method has no {attribute}");
    }

    private static string Overloads(IEnumerable<MethodDefinition> methods) =>
        string.Concat(
            methods.Select(method =>
                $"\n    {method.Name}({string.Join(", ", method.Parameters.Select(parameter => $"{TypeNames.Of(parameter.ParameterType)} {parameter.Name}"))})"
            )
        );
}
