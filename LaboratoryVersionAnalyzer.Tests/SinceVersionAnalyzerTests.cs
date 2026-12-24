using System.Collections.Immutable;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.Diagnostics;
using Microsoft.CodeAnalysis.Text;
using Xunit;

namespace LaboratoryVersionAnalyzer.Tests;

public class SinceVersionAnalyzerTests
{
    private const string Library = """
        using System;
        namespace ilyvion.Laboratory
        {
            [AttributeUsage(AttributeTargets.All, Inherited = false)]
            public sealed class SinceVersionAttribute(int major, int minor, int build) : Attribute
            {
                public Version Version { get; } = new Version(major, minor, build);
            }

            public class Old
            {
                public Old() { }
                [SinceVersion(0, 33, 0)] public Old(int x) { }
                public void Always() { }
                [SinceVersion(0, 27, 0)] public void Since27() { }
                [SinceVersion(0, 33, 0)] public void Since33() { }
                [SinceVersion(0, 33, 2)] public void Since332() { }
                [SinceVersion(0, 33, 0)] public bool Property { get; set; }
                [SinceVersion(0, 33, 0)] public int Field;
                [SinceVersion(0, 33, 0)] public event Action Event { add { } remove { } }
                [SinceVersion(0, 33, 0)] public int this[int i] => i;
                [SinceVersion(0, 33, 0)] public const string Constant = "c";
                [SinceVersion(0, 33, 0)] public virtual void Virtual() { }
                [SinceVersion(0, 33, 0)] public static Old operator +(Old a, Old b) => a;
                [SinceVersion(0, 33, 0)] public static implicit operator int(Old a) => 0;
                public void Overloaded() { }
                [SinceVersion(0, 33, 0)] public void Overloaded(int x) { }
            }

            [SinceVersion(0, 33, 0)]
            public static class NewStatic
            {
                public const string Constant = "c";
                public static void Run() { }
                public static void Extension(this string text) { }
                public class Nested { }
            }

            [SinceVersion(0, 33, 0)]
            public class NewGeneric<T> { public T Value; }

            [SinceVersion(0, 33, 0)]
            public class NewAttribute : Attribute { }

            public enum Mode { A, [SinceVersion(0, 33, 0)] B }
        }
        """;

    internal static readonly ImmutableArray<MetadataReference> PlatformReferences =
    [
        .. ((string)AppContext.GetData("TRUSTED_PLATFORM_ASSEMBLIES")!)
            .Split(Path.PathSeparator)
            .Select(path => MetadataReference.CreateFromFile(path)),
    ];

    private static readonly MetadataReference LibraryReference = CompileLibrary();

    [Theory]
    [InlineData("old.Since33();", "Since33")]
    [InlineData("old?.Since33();", "Since33")]
    [InlineData("System.Action a = old.Since33;", "Since33")]
    [InlineData("old.Property = true;", "Property")]
    [InlineData("_ = old is { Property: true };", "Property")]
    [InlineData("_ = new Old { Property = true };", "Property")]
    [InlineData("old.Field = 1;", "Field")]
    [InlineData("old.Event += null;", "Event")]
    [InlineData("_ = old[1];", "old[1]")]
    [InlineData("_ = new Old(1);", "new Old(1)")]
    [InlineData("Old made = new(1);", "new(1)")]
    [InlineData("_ = old + old;", "old + old")]
    [InlineData("int number = old;", "old")]
    [InlineData("old.Overloaded(1);", "Overloaded")]
    [InlineData("NewStatic.Run();", "NewStatic")]
    [InlineData("ilyvion.Laboratory.NewStatic.Run();", "NewStatic")]
    [InlineData("\"\".Extension();", "Extension")]
    [InlineData("_ = new NewStatic.Nested();", "NewStatic")]
    [InlineData("_ = typeof(NewGeneric<int>);", "NewGeneric<int>")]
    [InlineData("_ = Mode.B;", "B")]
    public async Task ReportsApiNewerThanTheDeclaredVersion(string statement, string reportedCode)
    {
        var diagnostics = await Analyze(InMethod(statement), Def("0", "32"));

        var reported = diagnostics.Select(TextAt).Distinct();
        Assert.Contains(reportedCode, reported);
        Assert.All(diagnostics, d => Assert.Equal("LAB0001", d.Id));
    }

    [Theory]
    [InlineData("old.Always();")]
    [InlineData("old.Since27();")]
    [InlineData("old.Overloaded();")]
    [InlineData("_ = new Old();")]
    [InlineData("_ = Mode.A;")]
    [InlineData("_ = nameof(Old.Since33);")]
    [InlineData("_ = nameof(NewStatic);")]
    [InlineData("_ = Old.Constant;")]
    [InlineData("_ = NewStatic.Constant;")]
    [InlineData("_ = ilyvion.Laboratory.NewStatic.Constant;")]
    public async Task AcceptsApiTheDeclaredVersionHasOrTheModDoesNotNeed(string statement)
    {
        Assert.Empty(await Analyze(InMethod(statement), Def("0", "32")));
    }

    [Fact]
    public async Task ReportsEachUseOnce()
    {
        var diagnostics = await Analyze(
            InMethod("NewStatic.Run(); old.Since33(); _ = new Old(1);"),
            Def("0", "32")
        );

        Assert.Equal(["NewStatic", "Since33", "new Old(1)"], diagnostics.Select(TextAt));
    }

    [Theory]
    [InlineData("class C : Old { public override void Virtual() { } }", "Virtual")]
    [InlineData("class C : Old { public C() : base(1) { } }", ": base(1)")]
    [InlineData("[New] class C { }", "New")]
    [InlineData("class C : NewGeneric<int> { }", "NewGeneric<int>")]
    [InlineData("class C : Old { void M() => Since33(); }", "Since33")]
    public async Task ReportsUsesInDeclarations(string declaration, string reportedCode)
    {
        var diagnostics = await Analyze(declaration, Def("0", "32"));

        Assert.Contains(reportedCode, diagnostics.Select(TextAt));
    }

    [Fact]
    public async Task IgnoresDocumentationAndUsingDirectives()
    {
        Assert.Empty(
            await Analyze(
                "/// <summary><see cref=\"Old.Since33\"/></summary>\npublic class C { }",
                Def("0", "32"),
                usings: "using static ilyvion.Laboratory.NewStatic;"
            )
        );
    }

    [Fact]
    public async Task MessageNamesTheMemberAndBothVersions()
    {
        var diagnostic = Assert.Single(await Analyze(InMethod("old.Since33();"), Def("0", "32")));

        var message = diagnostic.GetMessage(System.Globalization.CultureInfo.InvariantCulture);
        Assert.StartsWith(
            "'Old.Since33()' was added in ilyvion's Laboratory 0.33.0, but the mod's VersionCheckDef only asks for 0.32.0;",
            message,
            StringComparison.Ordinal
        );
    }

    [Theory]
    [InlineData("0", "33", null, "Since33", false)]
    [InlineData("0", "33", null, "Since332", true)]
    [InlineData("0", "33", "1", "Since332", true)]
    [InlineData("0", "33", "2", "Since332", false)]
    [InlineData("1", "0", null, "Since332", false)]
    public async Task ComparesEveryPartOfTheDeclaredVersion(
        string major,
        string minor,
        string? build,
        string member,
        bool reported
    )
    {
        var diagnostics = await Analyze(InMethod($"old.{member}();"), Def(major, minor, build));

        Assert.Equal(reported, diagnostics.Length > 0);
    }

    [Fact]
    public async Task TheHighestOfSeveralDefsCounts()
    {
        Assert.Empty(
            await Analyze(
                InMethod("old.Since33();"),
                Def("0", "27"),
                Def("0", "33"),
                Def("0", "20")
            )
        );
    }

    [Theory]
    [InlineData("<modId>ilyvion.Laboratory</modId>", "LAB0001")]
    [InlineData("<modId>someone.else</modId>", "LAB0002")]
    public async Task OnlyDefsThatCheckTheLaboratoryCount(string modId, string reportedId)
    {
        var diagnostics = await Analyze(InMethod("old.Since33();"), Def("0", "32", extra: modId));

        Assert.Equal(reportedId, Assert.Single(diagnostics).Id);
    }

    [Theory]
    [InlineData("<Defs />")]
    [InlineData("<Defs><ilyvion.Laboratory.VersionCheckDef>")]
    [InlineData(
        "<Defs><ilyvion.Laboratory.VersionCheckDef><majorVersion>0</majorVersion></ilyvion.Laboratory.VersionCheckDef></Defs>"
    )]
    public async Task ReportsAModWithoutADeclaredVersionOnce(string defs)
    {
        var diagnostic = Assert.Single(
            await Analyze(InMethod("old.Since33(); old.Always();"), defs)
        );

        Assert.Equal("LAB0002", diagnostic.Id);
    }

    [Fact]
    public async Task ReportsAModWithoutAnyDefsFiles()
    {
        var diagnostic = Assert.Single(await Analyze(InMethod("old.Always();")));

        Assert.Equal("LAB0002", diagnostic.Id);
    }

    [Fact]
    public async Task AcceptsACompleteDef()
    {
        Assert.Empty(await Analyze(InMethod("old.Always();"), Def("0", "1")));
    }

    private static string InMethod(string statement) =>
        $"class C {{ void M(Old old) {{ {statement} }} }}";

    private static string Def(
        string major,
        string minor,
        string? build = null,
        string extra = ""
    ) =>
        $"""
            <?xml version="1.0" encoding="utf-8"?>
            <Defs>
                <ilyvion.Laboratory.VersionCheckDef>
                    <defName>Test_VersionCheck</defName>
                    <modName>Test</modName>
                    <majorVersion>{major}</majorVersion>
                    <minorVersion>{minor}</minorVersion>
                    {(build == null ? "" : $"<buildVersion>{build}</buildVersion>")}
                    {extra}
                </ilyvion.Laboratory.VersionCheckDef>
            </Defs>
            """;

    private static string TextAt(Diagnostic diagnostic) =>
        diagnostic.Location.SourceTree!.GetText().ToString(diagnostic.Location.SourceSpan);

    private static Task<ImmutableArray<Diagnostic>> Analyze(string code, params string[] defs) =>
        Analyze(code, defs, "");

    private static Task<ImmutableArray<Diagnostic>> Analyze(
        string code,
        string def,
        string usings
    ) => Analyze(code, [def], usings);

    private static async Task<ImmutableArray<Diagnostic>> Analyze(
        string code,
        string[] defs,
        string usings
    )
    {
        var compilation = Compile($"using ilyvion.Laboratory;\n{usings}\n{code}");
        Assert.Empty(
            compilation.GetDiagnostics().Where(d => d.Severity == DiagnosticSeverity.Error)
        );

        var files = defs.Select(
                (text, i) => (AdditionalText)new InMemoryAdditionalText($"/mod/Defs/{i}.xml", text)
            )
            .ToImmutableArray();
        var diagnostics = await compilation
            .WithAnalyzers([new SinceVersionAnalyzer()], new AnalyzerOptions(files))
            .GetAllDiagnosticsAsync()
            .ConfigureAwait(true);
        Assert.DoesNotContain(diagnostics, d => d.Id == "AD0001");
        return
        [
            .. diagnostics
                .Where(d => d.Id.StartsWith("LAB", StringComparison.Ordinal))
                .OrderBy(d => d.Location.SourceSpan.Start),
        ];
    }

    private static CSharpCompilation Compile(string code) =>
        CSharpCompilation.Create(
            "Consumer",
            [
                CSharpSyntaxTree.ParseText(
                    code,
                    new CSharpParseOptions(documentationMode: DocumentationMode.Diagnose)
                ),
            ],
            [.. PlatformReferences, LibraryReference],
            new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary)
        );

    /// <summary>Compiles the library, so tests read its attributes from metadata as mods do.</summary>
    private static PortableExecutableReference CompileLibrary()
    {
        using var stream = new MemoryStream();
        var result = CSharpCompilation
            .Create(
                "ilyvion.Laboratory",
                [CSharpSyntaxTree.ParseText(Library)],
                PlatformReferences,
                new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary)
            )
            .Emit(stream);
        Assert.True(result.Success, string.Join("\n", result.Diagnostics));
        return MetadataReference.CreateFromImage(stream.ToArray());
    }

    private sealed class InMemoryAdditionalText(string path, string text) : AdditionalText
    {
        public override string Path { get; } = path;

        public override SourceText GetText(CancellationToken cancellationToken = default) =>
            SourceText.From(text);
    }
}
