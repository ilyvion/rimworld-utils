// GeneratorTestHelper.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using System.Collections.Immutable;
using System.Reflection;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using TaggedUnions;
using Xunit;

namespace TaggedUnions.Tests;

internal static class GeneratorTestHelper
{
    public static (Compilation Compilation, ImmutableArray<Diagnostic> Diagnostics) RunGenerator(
        string source
    )
    {
        var compilation = CreateCompilation(source);

        var generator = new TaggedUnionGenerator();
        var driver = CSharpGeneratorDriver
            .Create(generator)
            .RunGeneratorsAndUpdateCompilation(
                compilation,
                out var outputCompilation,
                out var generatorDiagnostics
            );

        var compileDiagnostics = outputCompilation.GetDiagnostics();

        return (outputCompilation, generatorDiagnostics.AddRange(compileDiagnostics));
    }

    /// <summary>A compilation of <paramref name="sources"/>, in files called 0.cs, 1.cs, ….</summary>
    public static CSharpCompilation CreateCompilation(params string[] sources)
    {
        var references = AppDomain
            .CurrentDomain.GetAssemblies()
            // Declaring a 'dynamic' member needs this attribute's assembly.
            .Append(typeof(System.Runtime.CompilerServices.DynamicAttribute).Assembly)
            .Where(a => !a.IsDynamic && !string.IsNullOrEmpty(a.Location))
            .Distinct()
            .Select(a => (MetadataReference)MetadataReference.CreateFromFile(a.Location))
            .ToList();

        return CSharpCompilation.Create(
            assemblyName: "TaggedUnions.Tests.Generated_" + Guid.NewGuid().ToString("N"),
            syntaxTrees: sources.Select(
                (source, index) => CSharpSyntaxTree.ParseText(source, path: $"{index}.cs")
            ),
            references: references,
            options: new CSharpCompilationOptions(
                OutputKind.DynamicallyLinkedLibrary,
                nullableContextOptions: NullableContextOptions.Enable
            )
        );
    }

    /// <summary>
    /// Runs the generator, then emits and loads the compilation, failing the test on any error.
    /// </summary>
    public static Assembly Load(string source)
    {
        var (compilation, diagnostics) = RunGenerator(source);
        Assert.Empty(diagnostics.Where(d => d.Severity == DiagnosticSeverity.Error));
        using var stream = new MemoryStream();
        var result = compilation.Emit(stream);
        Assert.True(result.Success, string.Join("\n", result.Diagnostics));
        return Assembly.Load(stream.ToArray());
    }

    /// <summary>
    /// Calls a public static method. An exception it throws reaches the caller unwrapped.
    /// </summary>
    public static object? Invoke(
        Assembly assembly,
        string typeName,
        string methodName,
        params object?[] arguments
    )
    {
        var method = assembly.GetType(typeName)?.GetMethod(methodName);
        Assert.NotNull(method);
        return method!.Invoke(
            null,
            BindingFlags.DoNotWrapExceptions,
            binder: null,
            arguments,
            culture: null
        );
    }
}
