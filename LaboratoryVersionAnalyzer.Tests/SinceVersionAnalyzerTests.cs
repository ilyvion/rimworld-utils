// SinceVersionAnalyzerTests.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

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

            public class VersionCheckDef
            {
                [SinceVersion(0, 33, 0)] public bool optional;
                public Mode mode;
                public Mode? nullableMode;
                public Item item;
                public System.Collections.Generic.List<Item> items;
                public Item[] array;
            }

            public class DerivedDef : VersionCheckDef { }

            [SinceVersion(0, 33, 0)]
            public class NewDef
            {
                [SinceVersion(0, 33, 0)] public bool field;
                [SinceVersion(0, 34, 0)] public bool newerField;
            }

            public class Item
            {
                public string old;
                [SinceVersion(0, 33, 0)] public string text;
            }

            [SinceVersion(0, 33, 0)] public class NewItem : Item { }

            public class Patch
            {
                private bool oldPrivate;
                [SinceVersion(0, 33, 0)] private readonly bool newPrivate;
                private Patch match;
            }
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

    [Theory]
    [InlineData("<ilyvion.Laboratory.NewDef />", "NewDef", "ilyvion.Laboratory.NewDef")]
    [InlineData("<X Class=\"ilyvion.Laboratory.NewDef\" />", "NewDef", "Class")]
    [InlineData("<X><li><Y Class=\"ilyvion.Laboratory.NewDef\" /></li></X>", "NewDef", "Class")]
    [InlineData(Start + "<optional>true</optional>" + End, Optional, "optional")]
    [InlineData(Start + "<Optional>true</Optional>" + End, Optional, "Optional")]
    [InlineData(
        "<ilyvion.Laboratory.DerivedDef><optional>true</optional></ilyvion.Laboratory.DerivedDef>",
        Optional,
        "optional"
    )]
    [InlineData(Start + "<item><text>a</text></item>" + End, "Item.text", "text")]
    [InlineData(Start + "<items><li><text>a</text></li></items>" + End, "Item.text", "text")]
    [InlineData(Start + "<array><li><text>a</text></li></array>" + End, "Item.text", "text")]
    [InlineData(
        Start + "<items><li Class=\"ilyvion.Laboratory.NewItem\" /></items>" + End,
        "NewItem",
        "Class"
    )]
    [InlineData(Start + "<mode>B</mode>" + End, "Mode.B", "mode")]
    [InlineData(Start + "<mode>A, B</mode>" + End, "Mode.B", "mode")]
    [InlineData(Start + "<mode><li>B</li></mode>" + End, "Mode.B", "li")]
    [InlineData(Start + "<nullableMode>B</nullableMode>" + End, "Mode.B", "nullableMode")]
    [InlineData(
        "<X Class=\"ilyvion.Laboratory.Patch\"><newPrivate>true</newPrivate></X>",
        "Patch.newPrivate",
        "newPrivate"
    )]
    [InlineData(
        "<X Class=\"ilyvion.Laboratory.Patch\"><match Class=\"Other\"><value><ilyvion.Laboratory.NewDef /></value></match></X>",
        "NewDef",
        "ilyvion.Laboratory.NewDef"
    )]
    public async Task ReportsXmlNewerThanTheDeclaredVersion(
        string xml,
        string symbol,
        string reportedText
    )
    {
        var text = $"<Defs>\r\n    {xml}\n</Defs>";

        var diagnostic = Assert.Single(await AnalyzeXml(text, "32"));

        Assert.Equal("LAB0004", diagnostic.Id);
        Assert.StartsWith(
            $"'{symbol}' was added in ilyvion's Laboratory 0.33.0, but the mod's VersionCheckDef only asks for 0.32.0;",
            diagnostic.GetMessage(System.Globalization.CultureInfo.InvariantCulture),
            StringComparison.Ordinal
        );
        var span = diagnostic.Location.SourceSpan;
        Assert.Equal(reportedText, text.Substring(span.Start, span.Length));
        var lines = diagnostic.Location.GetLineSpan();
        Assert.Equal(XmlPath, lines.Path);
        Assert.Equal(1, lines.StartLinePosition.Line);
        Assert.Equal(
            span.Start - text.IndexOf('\n', StringComparison.Ordinal) - 1,
            lines.StartLinePosition.Character
        );
        Assert.Empty(await AnalyzeXml(text, "33"));
    }

    [Theory]
    [InlineData(Start + "<mode>A</mode><item><old>a</old></item>" + End)]
    [InlineData(Start + "<unknown><text>a</text></unknown><mode>C</mode>" + End)]
    [InlineData(Start + "<optional IgnoreIfNoMatchingField=\"True\">true</optional>" + End)]
    [InlineData("<X Class=\"ilyvion.Laboratory.Patch\"><oldPrivate>true</oldPrivate></X>")]
    [InlineData("<X Class=\"ilyvion.Laboratory.Missing\"><optional>true</optional></X>")]
    [InlineData("<Other.NewDef /><!-- <ilyvion.Laboratory.NewDef /> -->")]
    [InlineData("<ilyvion.Laboratory.NewDef>")]
    public async Task AcceptsXmlTheDeclaredVersionHasOrThatDoesNotResolve(string xml)
    {
        Assert.Empty(await AnalyzeXml($"<Defs>{xml}</Defs>", "32"));
    }

    [Fact]
    public async Task ReportsWhatIsInAnXmlElementOnlyIfItNeedsAnEvenNewerVersion()
    {
        var diagnostics = await AnalyzeXml(
            "<Defs><ilyvion.Laboratory.NewDef><field>true</field><newerField>true</newerField></ilyvion.Laboratory.NewDef></Defs>",
            "32"
        );

        Assert.Equal(
            ["'NewDef'", "'NewDef.newerField'"],
            diagnostics.Select(d =>
                d.GetMessage(System.Globalization.CultureInfo.InvariantCulture).Split(' ')[0]
            )
        );
    }

    [Fact]
    public async Task ChecksTheVersionCheckDefItself()
    {
        var def = Def("0", "32", extra: "<optional>true</optional>");

        var diagnostic = Assert.Single(
            await Analyze(
                "class C { }",
                [new XmlFile(XmlPath, def, IsSearched: true, IsChecked: true)]
            )
        );

        Assert.Equal("LAB0004", diagnostic.Id);
    }

    [Fact]
    public async Task UsesFilesOnlyForWhatTheirMetadataSays()
    {
        const string NewDef = "<Defs><ilyvion.Laboratory.NewDef /></Defs>";

        Assert.Empty(
            await Analyze(
                "class C { }",
                [
                    new XmlFile(
                        "/mod/searched.xml",
                        Def("0", "32"),
                        IsSearched: true,
                        IsChecked: false
                    ),
                    new XmlFile("/mod/also.xml", NewDef, IsSearched: true, IsChecked: false),
                    new XmlFile("/mod/neither.xml", NewDef, IsSearched: false, IsChecked: false),
                ]
            )
        );
        Assert.Equal(
            "LAB0002",
            Assert
                .Single(
                    await Analyze(
                        "class C { }",
                        [new XmlFile(XmlPath, Def("0", "32"), IsSearched: false, IsChecked: true)]
                    )
                )
                .Id
        );
    }

    private const string XmlPath = "/mod/Common/Patches/Checked.xml";
    private const string Optional = "VersionCheckDef.optional";
    private const string Start = "<ilyvion.Laboratory.VersionCheckDef>";
    private const string End = "</ilyvion.Laboratory.VersionCheckDef>";

    private sealed record XmlFile(string Path, string Text, bool IsSearched, bool IsChecked);

    /// <summary>Checks a file of a mod that asks for version 0.<paramref name="minor"/>.</summary>
    private static Task<ImmutableArray<Diagnostic>> AnalyzeXml(string text, string minor) =>
        Analyze(
            "class C { }",
            [
                new XmlFile(
                    "/mod/Common/Defs/V.xml",
                    Def("0", minor),
                    IsSearched: true,
                    IsChecked: false
                ),
                new XmlFile(XmlPath, text, IsSearched: false, IsChecked: true),
            ]
        );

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

    private static Task<ImmutableArray<Diagnostic>> Analyze(
        string code,
        string[] defs,
        string usings
    ) =>
        Analyze(
            code,
            [
                .. defs.Select(
                    (text, i) =>
                        new XmlFile($"/mod/Defs/{i}.xml", text, IsSearched: true, IsChecked: false)
                ),
            ],
            usings
        );

    private static async Task<ImmutableArray<Diagnostic>> Analyze(
        string code,
        XmlFile[] xmlFiles,
        string usings = ""
    )
    {
        var compilation = Compile($"using ilyvion.Laboratory;\n{usings}\n{code}");
        Assert.Empty(
            compilation.GetDiagnostics().Where(d => d.Severity == DiagnosticSeverity.Error)
        );

        var files = xmlFiles
            .Select(file => (AdditionalText)new InMemoryAdditionalText(file.Path, file.Text))
            .ToImmutableArray();
        var diagnostics = await compilation
            .WithAnalyzers(
                [new SinceVersionAnalyzer()],
                new AnalyzerOptions(files, new FileMetadata(xmlFiles))
            )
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

    /// <summary>Gives the analyzer the metadata that Common.props sets on the files.</summary>
    private sealed class FileMetadata(XmlFile[] files) : AnalyzerConfigOptionsProvider
    {
        public override AnalyzerConfigOptions GlobalOptions { get; } = new Options([]);

        public override AnalyzerConfigOptions GetOptions(SyntaxTree tree) => GlobalOptions;

        public override AnalyzerConfigOptions GetOptions(AdditionalText textFile)
        {
            var file = files.Single(file => file.Path == textFile.Path);
            return new Options(
                new()
                {
                    ["build_metadata.AdditionalFiles.LaboratoryVersionCheck"] = file.IsSearched
                        ? "true"
                        : "",
                    ["build_metadata.AdditionalFiles.LaboratoryXml"] = file.IsChecked
                        ? "true"
                        : "false",
                }
            );
        }

        private sealed class Options(Dictionary<string, string> values) : AnalyzerConfigOptions
        {
            public override bool TryGetValue(
                string key,
                [System.Diagnostics.CodeAnalysis.NotNullWhen(true)] out string? value
            ) => values.TryGetValue(key, out value);
        }
    }

    private sealed class InMemoryAdditionalText(string path, string text) : AdditionalText
    {
        public override string Path { get; } = path;

        public override SourceText GetText(CancellationToken cancellationToken = default) =>
            SourceText.From(text);
    }
}
