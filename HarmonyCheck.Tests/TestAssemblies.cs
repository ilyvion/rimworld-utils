// TestAssemblies.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;

namespace HarmonyCheck.Tests;

/// <summary>A temporary folder with assemblies compiled from source, deleted afterwards.</summary>
internal sealed class TestAssemblies : IDisposable
{
    private static readonly MetadataReference[] Framework =
    [
        .. ((string)AppContext.GetData("TRUSTED_PLATFORM_ASSEMBLIES")!)
            .Split(Path.PathSeparator)
            .Where(path => Path.GetFileName(path).StartsWith("System.", StringComparison.Ordinal))
            .Select(path => MetadataReference.CreateFromFile(path)),
    ];

    public string Root { get; } = Directory.CreateTempSubdirectory("harmony-check-tests").FullName;

    /// <summary>Compiles a library to a path below <see cref="Root"/>, and returns its full path.</summary>
    public string Compile(string path, string source, params string[] references)
    {
        var fullPath = Path.Combine(Root, path);
        _ = Directory.CreateDirectory(Path.GetDirectoryName(fullPath)!);
        var result = CSharpCompilation
            .Create(
                Path.GetFileNameWithoutExtension(path),
                [CSharpSyntaxTree.ParseText(source)],
                [
                    .. Framework,
                    .. references.Select(file => MetadataReference.CreateFromFile(file)),
                ],
                new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary)
            )
            .Emit(fullPath);
        Assert.Empty(result.Diagnostics.Where(d => d.Severity == DiagnosticSeverity.Error));
        return fullPath;
    }

    public void Write(string path, string text)
    {
        var fullPath = Path.Combine(Root, path);
        _ = Directory.CreateDirectory(Path.GetDirectoryName(fullPath)!);
        File.WriteAllText(fullPath, text);
    }

    public void Dispose() => Directory.Delete(Root, recursive: true);
}
