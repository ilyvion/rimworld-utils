// GeneratorTestHelper.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using System.Collections.Immutable;
using System.Reflection;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.Diagnostics;
using Microsoft.CodeAnalysis.Text;
using Xunit;

namespace LanguageDataGenerator.Tests;

internal sealed record GeneratorRun(
    Compilation Compilation,
    string? Source,
    ImmutableArray<Diagnostic> GeneratorDiagnostics,
    ImmutableArray<Diagnostic> CompileDiagnostics
)
{
    /// <summary>Emits and loads the compilation, failing the test on any compile error.</summary>
    public Assembly Load()
    {
        Assert.Empty(CompileDiagnostics.Where(d => d.Severity == DiagnosticSeverity.Error));
        using var stream = new MemoryStream();
        var result = Compilation.Emit(stream);
        Assert.True(result.Success, string.Join("\n", result.Diagnostics));
        return Assembly.Load(stream.ToArray());
    }
}

internal static class GeneratorTestHelper
{
    // Stand-ins for RimWorld's translation API that render each call as text, so tests can see
    // which key and arguments a generated member passes.
    private const string VerseStubs = """
        namespace Verse
        {
            public struct TaggedString
            {
                public TaggedString(string text) { Text = text; }
                public string Text { get; }
                public override string ToString() => Text;
            }

            public struct NamedArgument
            {
                public object arg;
                public string label;
                public NamedArgument(object arg, string label) { this.arg = arg; this.label = label; }
                public static implicit operator NamedArgument(string value) => new NamedArgument(value, null!);
                public static implicit operator NamedArgument(int value) => new NamedArgument(value, null!);
                public override string ToString() => label == null ? $"{arg}" : $"{label}={arg}";
            }

            public static class Translator
            {
                public static TaggedString Translate(this string key) => new TaggedString(key);
                public static bool CanTranslate(this string key) => true;
            }

            public static class TooltipHandler
            {
                public static void TipRegionByKey(int rect, string key) { }
            }

            public static class TranslatorFormattedStringExtensions
            {
                public static TaggedString Translate(this string key, params NamedArgument[] args) =>
                    new TaggedString($"{key}({string.Join(", ", args)})");
            }
        }
        """;

    public static GeneratorRun Run(
        IEnumerable<(string Path, string Text)> files,
        string? stripPrefixes = null,
        string? rootNamespace = "Sample",
        string consumer = "",
        IEnumerable<(string Name, string Source)>? libraries = null
    )
    {
        var compilation = CreateCompilation(consumer)
            .AddReferences((libraries ?? []).Select(l => CompileLibrary(l.Name, l.Source)));

        var globalOptions = new Dictionary<string, string>();
        if (stripPrefixes != null)
        {
            globalOptions[LanguageDataSourceGenerator.StripPrefixesProperty] = stripPrefixes;
        }
        if (rootNamespace != null)
        {
            globalOptions[LanguageDataSourceGenerator.RootNamespaceProperty] = rootNamespace;
        }

        var additionalTexts = files
            .Select(f => (AdditionalText)new InMemoryAdditionalText(f.Path, f.Text))
            .ToImmutableArray();
        var driver = CSharpGeneratorDriver
            .Create(
                [new LanguageDataSourceGenerator().AsSourceGenerator()],
                additionalTexts,
                optionsProvider: new OptionsProvider(globalOptions)
            )
            .RunGeneratorsAndUpdateCompilation(
                compilation,
                out var outputCompilation,
                out var generatorDiagnostics
            );

        var source = driver.GetRunResult().GeneratedTrees.SingleOrDefault()?.GetText().ToString();
        return new GeneratorRun(
            outputCompilation,
            source,
            generatorDiagnostics,
            outputCompilation.GetDiagnostics()
        );
    }

    /// <summary>
    /// Runs the generator with <paramref name="consumer"/> as the project's code, then again with
    /// <paramref name="editedConsumer"/> in its place.
    /// </summary>
    public static IReadOnlyList<IncrementalStepRunReason> OutputReasonsAfterEdit(
        string languageFile,
        string consumer,
        string editedConsumer
    )
    {
        var before = CreateCompilation(consumer);
        var after = before.ReplaceSyntaxTree(
            before.SyntaxTrees[1],
            CSharpSyntaxTree.ParseText(editedConsumer)
        );
        return IncrementalCaching
            .RunTwice(
                new LanguageDataSourceGenerator(),
                before,
                after,
                [new InMemoryAdditionalText("/mod/Languages/English/Keyed/Test.xml", languageFile)],
                new OptionsProvider(
                    new() { [LanguageDataSourceGenerator.RootNamespaceProperty] = "Sample" }
                )
            )
            .OutputReasons;
    }

    /// <summary>
    /// Runs the generator with <paramref name="consumer"/> as the project's code, then the analyzer
    /// on the result; returns the analyzer's diagnostics in source order.
    /// </summary>
    public static async Task<ImmutableArray<Diagnostic>> Analyze(
        string languageFile,
        string consumer,
        string path = "/mod/Languages/English/Keyed/Test.xml"
    )
    {
        var run = Run([(path, languageFile)], consumer: consumer);
        Assert.Empty(run.CompileDiagnostics.Where(d => d.Severity == DiagnosticSeverity.Error));

        var options = new AnalyzerOptions(
            [new InMemoryAdditionalText(path, languageFile)],
            new OptionsProvider([])
        );
        var diagnostics = await run
            .Compilation.WithAnalyzers([new RawKeyAnalyzer()], options)
            .GetAnalyzerDiagnosticsAsync()
            .ConfigureAwait(true);
        return [.. diagnostics.OrderBy(d => d.Location.SourceSpan.Start)];
    }

    private static CSharpCompilation CreateCompilation(string consumer)
    {
        var references = AppDomain
            .CurrentDomain.GetAssemblies()
            .Where(a => !a.IsDynamic && !string.IsNullOrEmpty(a.Location))
            .Select(a => (MetadataReference)MetadataReference.CreateFromFile(a.Location))
            .ToList();

        return CSharpCompilation.Create(
            assemblyName: "LanguageDataGenerator.Tests.Generated_" + Guid.NewGuid().ToString("N"),
            syntaxTrees:
            [
                CSharpSyntaxTree.ParseText(VerseStubs),
                CSharpSyntaxTree.ParseText(consumer),
            ],
            references: references,
            options: new CSharpCompilationOptions(
                OutputKind.DynamicallyLinkedLibrary,
                nullableContextOptions: NullableContextOptions.Enable
            )
        );
    }

    /// <summary>Compiles <paramref name="source"/> into an assembly a project can reference.</summary>
    private static PortableExecutableReference CompileLibrary(string name, string source)
    {
        var compilation = CSharpCompilation.Create(
            name,
            [CSharpSyntaxTree.ParseText(source)],
            [MetadataReference.CreateFromFile(typeof(object).Assembly.Location)],
            new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary)
        );
        using var stream = new MemoryStream();
        var result = compilation.Emit(stream);
        Assert.True(result.Success, string.Join("\n", result.Diagnostics));
        return MetadataReference.CreateFromImage(stream.ToArray());
    }

    public static GeneratorRun Run(
        string languageFile,
        string? stripPrefixes = null,
        string consumer = "",
        IEnumerable<(string Name, string Source)>? libraries = null
    ) =>
        Run(
            [("/mod/Languages/English/Keyed/Test.xml", languageFile)],
            stripPrefixes,
            consumer: consumer,
            libraries: libraries
        );

    /// <summary>Reads a static property or calls a static method of a generated nested class.</summary>
    public static string Invoke(
        Assembly assembly,
        string typeName,
        string memberName,
        params object[] arguments
    )
    {
        var type = assembly.GetType(typeName);
        Assert.NotNull(type);
        const BindingFlags flags =
            BindingFlags.Static | BindingFlags.NonPublic | BindingFlags.Public;
        object? result;
        if (type!.GetProperty(memberName, flags) is { } property)
        {
            result = property.GetValue(null);
        }
        else
        {
            var method = type.GetMethod(memberName, flags);
            Assert.NotNull(method);
            var parameterType = method!.GetParameters().FirstOrDefault()?.ParameterType;
            var converted = arguments
                .Select(a =>
                    parameterType!
                        .GetConstructor([typeof(object), typeof(string)])!
                        .Invoke([a, null])
                )
                .ToArray();
            result = method.Invoke(null, converted);
        }
        return result!.ToString()!;
    }

    public static object? Const(Assembly assembly, string typeName, string name) =>
        assembly
            .GetType(typeName)
            ?.GetField(name, BindingFlags.Static | BindingFlags.NonPublic | BindingFlags.Public)
            ?.GetRawConstantValue();

    private sealed class InMemoryAdditionalText(string path, string text) : AdditionalText
    {
        public override string Path { get; } = path;

        public override SourceText GetText(CancellationToken cancellationToken = default) =>
            SourceText.From(text);
    }

    private sealed class OptionsProvider(Dictionary<string, string> globalOptions)
        : AnalyzerConfigOptionsProvider
    {
        private static readonly Options FileOptions = new(
            new Dictionary<string, string> { [LanguageDataSourceGenerator.FileMetadata] = "true" }
        );

        public override AnalyzerConfigOptions GlobalOptions { get; } = new Options(globalOptions);

        public override AnalyzerConfigOptions GetOptions(SyntaxTree tree) =>
            new Options(new Dictionary<string, string>());

        public override AnalyzerConfigOptions GetOptions(AdditionalText textFile) =>
            textFile.Path.EndsWith(".skip.xml", StringComparison.Ordinal)
                ? new Options(new Dictionary<string, string>())
                : FileOptions;
    }

    private sealed class Options(Dictionary<string, string> values) : AnalyzerConfigOptions
    {
        public override bool TryGetValue(string key, out string value) =>
            values.TryGetValue(key, out value!);
    }
}
