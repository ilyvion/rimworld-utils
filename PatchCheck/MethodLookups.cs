// MethodLookups.cs
// Copyright (c) 2027 Alexander Krivács Schrøder

using Mono.Cecil;
using Mono.Cecil.Cil;

namespace PatchCheck;

/// <summary>A call of an <c>AccessTools</c> method that finds a method, field or property.</summary>
/// <param name="Call">The call.</param>
/// <param name="Target">What it looks for, or null if that is only known at runtime.</param>
internal sealed record MethodLookup(Instruction Call, MethodTarget? Target);

/// <summary>
/// Finds the <c>AccessTools</c> lookups in a method by following constants, types and arrays of types
/// through its code, without running it. Any other value is unknown.
/// </summary>
internal sealed class MethodLookups
{
    /// <summary>A value that isn't followed.</summary>
    private static readonly object Unknown = new();

    /// <summary>A null, which <c>object?[]</c> can't tell from an unset element.</summary>
    private static readonly object Null = new();

    private static readonly Dictionary<string, (string Kind, bool Inherited)> Methods = new()
    {
        ["Method"] = ("Normal", true),
        ["DeclaredMethod"] = ("Normal", false),
        ["Constructor"] = ("Constructor", true),
        ["DeclaredConstructor"] = ("Constructor", false),
        ["PropertyGetter"] = ("Getter", true),
        ["DeclaredPropertyGetter"] = ("Getter", false),
        ["PropertySetter"] = ("Setter", true),
        ["DeclaredPropertySetter"] = ("Setter", false),
        ["Field"] = (MethodTarget.Field, true),
        ["DeclaredField"] = (MethodTarget.Field, false),
        ["Property"] = (MethodTarget.Property, true),
        ["DeclaredProperty"] = (MethodTarget.Property, false),
    };

    private readonly MethodBody body;
    private readonly References references;
    private readonly Dictionary<Instruction, object[]> stacksAtTargets = [];
    private readonly Dictionary<int, object> locals = [];
    private readonly Stack<object> stack = new();
    private readonly List<object> returned = [];

    public List<MethodLookup> Found { get; } = [];

    /// <summary>The lookup whose result the method returns, if it can return no other value.</summary>
    public MethodLookup? Returned =>
        returned.Distinct().ToList() is [MethodLookup lookup] ? lookup : null;

    public MethodLookups(MethodBody body, References references)
    {
        this.body = body;
        this.references = references;
        foreach (var handler in body.ExceptionHandlers)
        {
            var caught = handler.HandlerType is ExceptionHandlerType.Catch ? 1 : 0;
            stacksAtTargets[handler.HandlerStart] = [.. Enumerable.Repeat(Unknown, caught)];
        }
        var reachable = true;
        foreach (var instruction in body.Instructions)
        {
            if (stacksAtTargets.TryGetValue(instruction, out var saved))
            {
                Restore(reachable ? Merge(saved, [.. stack]) : saved);
            }
            else if (!reachable)
            {
                stack.Clear();
            }
            Run(instruction);
            reachable =
                instruction.OpCode.FlowControl
                    is not (FlowControl.Branch or FlowControl.Return or FlowControl.Throw);
        }
    }

    private void Restore(object[] values)
    {
        stack.Clear();
        foreach (var value in values.Reverse())
        {
            stack.Push(value);
        }
    }

    /// <summary>The values that are the same on both ways to an instruction. The top one comes first.</summary>
    private static object[] Merge(object[] first, object[] second) =>
        [.. first.Zip(second, (a, b) => Equals(a, b) ? a : Unknown)];

    private object Pop() => stack.TryPop(out var value) ? value : Unknown;

    private void Run(Instruction instruction)
    {
        var code = instruction.OpCode.Code;
        if (Load(instruction) is { } loaded)
        {
            stack.Push(loaded);
        }
        else if (code == Code.Dup)
        {
            var top = Pop();
            stack.Push(top);
            stack.Push(top);
        }
        else if (code == Code.Newarr)
        {
            var length = Pop();
            stack.Push(
                instruction.Operand is TypeReference { FullName: "System.Type" }
                && length is int count
                    ? new object?[count]
                    : Unknown
            );
        }
        else if (code == Code.Stelem_Ref)
        {
            var element = Pop();
            var index = Pop();
            if (Pop() is object?[] array && index is int i && i < array.Length)
            {
                array[i] = element;
            }
        }
        else if (code is Code.Call or Code.Callvirt)
        {
            Call(instruction, (MethodReference)instruction.Operand);
        }
        else if (code == Code.Ret)
        {
            if (body.Method.ReturnType.FullName != "System.Void")
            {
                returned.Add(Pop());
            }
        }
        else if (LocalIndex(instruction, Code.Stloc_0, Code.Stloc_S, Code.Stloc) is { } local)
        {
            // A local that is set more than once isn't followed.
            var value = Pop();
            locals[local] = locals.ContainsKey(local) ? Unknown : value;
        }
        else
        {
            RunOther(instruction);
        }
    }

    /// <summary>The value that an instruction loads without using the stack, or null for other instructions.</summary>
    private object? Load(Instruction instruction)
    {
        var code = instruction.OpCode.Code;
        return code == Code.Ldnull ? Null
            : code == Code.Ldstr ? instruction.Operand
            : code == Code.Ldtoken ? instruction.Operand as TypeReference
            : code == Code.Ldc_I4 ? instruction.Operand
            : code == Code.Ldc_I4_S ? (int)(sbyte)instruction.Operand
            : code is >= Code.Ldc_I4_0 and <= Code.Ldc_I4_8 ? code - Code.Ldc_I4_0
            : code == Code.Ldsfld
            && instruction.Operand
                is FieldReference { FullName: "System.Type[] System.Type::EmptyTypes" }
                ? Array.Empty<object?>()
            : LocalIndex(instruction, Code.Ldloc_0, Code.Ldloc_S, Code.Ldloc) is { } local
                ? locals.GetValueOrDefault(local, Unknown)
            : null;
    }

    private void RunOther(Instruction instruction)
    {
        var (pops, pushes) = Effect(instruction);
        for (var n = 0; n < pops; n++)
        {
            _ = Pop();
        }
        for (var n = 0; n < pushes; n++)
        {
            stack.Push(Unknown);
        }
        if (instruction.OpCode.Code is Code.Leave or Code.Leave_S)
        {
            stack.Clear();
        }
        if (instruction.Operand is Instruction target)
        {
            SaveFor(target);
        }
        else if (instruction.Operand is Instruction[] targets)
        {
            Array.ForEach(targets, SaveFor);
        }
    }

    private void SaveFor(Instruction target) =>
        stacksAtTargets[target] = stacksAtTargets.TryGetValue(target, out var saved)
            ? Merge(saved, [.. stack])
            : [.. stack];

    private void Call(Instruction instruction, MethodReference method)
    {
        var arguments = new object[method.Parameters.Count + (method.HasThis ? 1 : 0)];
        for (var i = arguments.Length - 1; i >= 0; i--)
        {
            arguments[i] = Pop();
        }
        if (method.ReturnType.FullName == "System.Void")
        {
            return;
        }
        stack.Push(
            (method.DeclaringType.FullName, method.Name) switch
            {
                ("System.Type", "GetTypeFromHandle") => arguments[0],
                ("System.Type", "MakeByRefType") when arguments[0] is TypeReference type =>
                    new ByReferenceType(type),
                ("System.Type", "MakePointerType") when arguments[0] is TypeReference type =>
                    new PointerType(type),
                ("System.Array", "Empty")
                    when method is GenericInstanceMethod generic
                        && generic.GenericArguments[0].FullName == "System.Type" =>
                    Array.Empty<object?>(),
                ("HarmonyLib.AccessTools", var name) when Methods.TryGetValue(name, out var kind) =>
                    Add(instruction, method, kind, arguments),
                _ => Unknown,
            }
        );
    }

    private MethodLookup Add(
        Instruction instruction,
        MethodReference method,
        (string Kind, bool Inherited) kind,
        object[] arguments
    )
    {
        var lookup = new MethodLookup(instruction, Target(method, kind, arguments));
        Found.Add(lookup);
        return lookup;
    }

    private MethodTarget? Target(
        MethodReference method,
        (string Kind, bool Inherited) kind,
        object[] arguments
    )
    {
        var type = arguments[0] as TypeReference;
        string? name = null;
        if (method.Parameters[0].ParameterType.FullName == "System.String")
        {
            // The overloads with a "Namespace.Type:Method" parameter
            if ((arguments[0] as string)?.Split(':') is not [var typeName, var memberName])
            {
                return null;
            }
            type = references.Find(typeName);
            name = memberName;
        }
        else if (kind.Kind != "Constructor")
        {
            name = arguments[1] as string;
        }
        if (type == null || (name == null && kind.Kind != "Constructor"))
        {
            return null;
        }

        var typesIndex = method
            .Parameters.ToList()
            .FindIndex(parameter => parameter.ParameterType.FullName == "System.Type[]");
        var types = typesIndex < 0 ? Null : arguments[typesIndex];
        return types switch
        {
            _ when ReferenceEquals(types, Null) => new(type, name, kind.Kind, null, kind.Inherited),
            object?[] array when Array.TrueForAll(array, value => value is TypeReference) => new(
                type,
                name,
                kind.Kind,
                [.. array.Cast<TypeReference>()],
                kind.Inherited
            ),
            _ => null,
        };
    }

    /// <summary>The local that an instruction loads or stores, given the codes that do so.</summary>
    private static int? LocalIndex(Instruction instruction, Code first, Code shortForm, Code form)
    {
        var code = instruction.OpCode.Code;
        return code >= first && code <= first + 3 ? code - first
            : code == shortForm || code == form ? ((VariableDefinition)instruction.Operand).Index
            : null;
    }

    /// <summary>How many values an instruction takes from the stack, and how many it adds.</summary>
    private static (int Pops, int Pushes) Effect(Instruction instruction)
    {
        if (instruction.Operand is IMethodSignature signature)
        {
            // newobj and calli; ldftn, ldvirtftn and ldtoken name a method without calling it.
            if (instruction.OpCode.Code == Code.Newobj)
            {
                return (signature.Parameters.Count, 1);
            }
            if (instruction.OpCode.Code == Code.Calli)
            {
                return (
                    signature.Parameters.Count + (signature.HasThis ? 2 : 1),
                    signature.ReturnType.FullName == "System.Void" ? 0 : 1
                );
            }
        }
        // The names list what is taken or added, as in Popref_popi_popi.
        var pop = instruction.OpCode.StackBehaviourPop;
        var push = instruction.OpCode.StackBehaviourPush;
        return (
            pop is StackBehaviour.Pop0 or StackBehaviour.PopAll or StackBehaviour.Varpop
                ? 0
                : pop.ToString().Split('_').Length,
            push is StackBehaviour.Push0 ? 0 : push.ToString().Split('_').Length
        );
    }
}
