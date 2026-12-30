// LanguageDataGeneratorTests.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using System.Globalization;
using System.Reflection;
using Microsoft.CodeAnalysis;
using Xunit;
using static LanguageDataGenerator.Tests.GeneratorTestHelper;

namespace LanguageDataGenerator.Tests;

public class LanguageDataGeneratorTests
{
    private static string File(string body) =>
        $"""
            <?xml version="1.0" encoding="utf-8"?>
            <LanguageData>
            {body}
            </LanguageData>
            """;

    private static void AssertDiagnostic(GeneratorRun run, string id, string? messagePart = null)
    {
        Assert.Contains(
            run.GeneratorDiagnostics,
            d =>
                d.Id == id
                && (
                    messagePart == null
                    || d.GetMessage(CultureInfo.InvariantCulture)
                        .Contains(messagePart, StringComparison.Ordinal)
                )
        );
    }

    [Fact]
    public void ParameterlessKeyBecomesTranslatingPropertyAndKeyConst()
    {
        var run = Run(File("<My.Common.Delete>Delete</My.Common.Delete>"));
        var assembly = run.Load();

        Assert.Empty(run.GeneratorDiagnostics);
        Assert.Equal(
            "My.Common.Delete",
            Invoke(assembly, "Sample.LanguageData+My+Common", "Delete")
        );
        Assert.Equal(
            "My.Common.Delete",
            Const(assembly, "Sample.LanguageData+Keys+My+Common", "Delete")
        );
    }

    [Fact]
    public void StripsLongestMatchingPrefixAndKeepsKeysWithoutOne()
    {
        var run = Run(
            File(
                """
                <My.Common.Delete>Delete</My.Common.Delete>
                <My.Sub.Thing>Thing</My.Sub.Thing>
                <Other.Thing>Other</Other.Thing>
                """
            ),
            stripPrefixes: "My.; My.Sub."
        );
        var assembly = run.Load();

        Assert.Equal("My.Common.Delete", Invoke(assembly, "Sample.LanguageData+Common", "Delete"));
        Assert.Equal("My.Sub.Thing", Invoke(assembly, "Sample.LanguageData", "Thing"));
        Assert.Equal("Other.Thing", Invoke(assembly, "Sample.LanguageData+Other", "Thing"));
    }

    [Fact]
    public void KeyWithChildKeysIsNamedSelf()
    {
        var run = Run(
            File(
                """
                <My.Manage>Manage!</My.Manage>
                <My.Manage.Tip>Have your managers manage this.</My.Manage.Tip>
                """
            ),
            stripPrefixes: "My."
        );
        var assembly = run.Load();

        Assert.Equal("My.Manage", Invoke(assembly, "Sample.LanguageData+Manage", "Self"));
        Assert.Equal("My.Manage.Tip", Invoke(assembly, "Sample.LanguageData+Manage", "Tip"));
        Assert.Equal("My.Manage", Const(assembly, "Sample.LanguageData+Keys+Manage", "Self"));
    }

    [Fact]
    public void PositionalPlaceholdersBecomeDefaultNamedParameters()
    {
        var run = Run(File("<My.OnMap>{0} on {1}</My.OnMap>"), stripPrefixes: "My.");
        var assembly = run.Load();

        var method = assembly
            .GetType("Sample.LanguageData")!
            .GetMethod(
                "OnMap",
                System.Reflection.BindingFlags.Static | System.Reflection.BindingFlags.NonPublic
            )!;
        Assert.Equal(["param1", "param2"], method.GetParameters().Select(p => p.Name));
        Assert.Equal("My.OnMap(a, b)", Invoke(assembly, "Sample.LanguageData", "OnMap", "a", "b"));
    }

    [Fact]
    public void ParamsCommentsNameParameters()
    {
        var run = Run(
            File(
                """
                <!-- An ordinary comment: {0}: ignored -->
                <!-- params: {0}: jobName, {1}: mapName -->
                <My.GoToJob>Go to {0} job on {1}</My.GoToJob>
                <!-- params:
                     {1}: second
                -->
                <!-- params: {0}: first -->
                <My.Two>{0} {1}</My.Two>
                """
            ),
            stripPrefixes: "My.",
            consumer: """
            namespace Sample;
            static class Consumer
            {
                static void Use()
                {
                    _ = LanguageData.GoToJob(jobName: "a", mapName: "b");
                    _ = LanguageData.Two(first: "a", second: "b");
                }
            }
            """
        );

        Assert.Empty(run.GeneratorDiagnostics);
        var assembly = run.Load();
        Assert.Equal("My.Two(a, b)", Invoke(assembly, "Sample.LanguageData", "Two", "a", "b"));
    }

    [Fact]
    public void NamedPlaceholderFillsUnusedSlotAndIsLabelled()
    {
        var run = Run(
            File(
                """
                <!-- params: {PAWNKIND}: pawnKind -->
                <My.Tooltip>{PAWNKIND_labelPlural}: {1} {OTHER}</My.Tooltip>
                """
            ),
            stripPrefixes: "My.",
            consumer: """
            namespace Sample;
            static class Consumer
            {
                static void Use() => _ = LanguageData.Tooltip(pawnKind: "a", param2: "b", other: "c");
            }
            """
        );
        var assembly = run.Load();

        Assert.Empty(run.GeneratorDiagnostics);
        Assert.Equal(
            "My.Tooltip(PAWNKIND=a, b, OTHER=c)",
            Invoke(assembly, "Sample.LanguageData", "Tooltip", "a", "b", "c")
        );
    }

    [Fact]
    public void UnusedPositionalSlotStillGetsAParameter()
    {
        var run = Run(File("<My.Gap>{1}</My.Gap>"), stripPrefixes: "My.");
        var assembly = run.Load();

        Assert.Equal("My.Gap(a, b)", Invoke(assembly, "Sample.LanguageData", "Gap", "a", "b"));
    }

    [Fact]
    public void FileDirectiveOverridesProjectPrefixes()
    {
        var run = Run(
            File(
                """
                <!-- LanguageData: StripPrefix=EU. -->
                <EU.Upgrade>Upgrade</EU.Upgrade>
                <My.Kept>Kept</My.Kept>
                """
            ),
            stripPrefixes: "My."
        );
        var assembly = run.Load();

        Assert.Empty(run.GeneratorDiagnostics);
        Assert.Equal("EU.Upgrade", Invoke(assembly, "Sample.LanguageData", "Upgrade"));
        Assert.Equal("My.Kept", Invoke(assembly, "Sample.LanguageData+My", "Kept"));
    }

    [Fact]
    public void DirectiveAfterFirstKeyIsIgnoredWithWarning()
    {
        var run = Run(
            File(
                """
                <My.First>First</My.First>
                <!-- LanguageData: StripPrefix=My. -->
                """
            )
        );
        var assembly = run.Load();

        AssertDiagnostic(run, "LD0005", "before the first key");
        Assert.Equal("My.First", Invoke(assembly, "Sample.LanguageData+My", "First"));
    }

    [Fact]
    public void UnknownDirectiveWarns()
    {
        var run = Run(File("<!-- LanguageData: Bogus -->\n<My.A>A</My.A>"));
        AssertDiagnostic(run, "LD0005", "only known directive");
    }

    [Fact]
    public void DuplicateKeyAcrossFilesWarnsAndKeepsFirst()
    {
        var run = Run(
            [
                ("/a/A.xml", File("<My.A>From A {0}</My.A>")),
                ("/a/B.xml", File("<My.A>From B</My.A>")),
            ],
            stripPrefixes: "My."
        );
        var assembly = run.Load();

        AssertDiagnostic(run, "LD0002", "/a/A.xml");
        Assert.Equal("My.A(x)", Invoke(assembly, "Sample.LanguageData", "A", "x"));
    }

    [Fact]
    public void MalformedParamsCommentWarns()
    {
        var run = Run(File("<!-- params: {0}: name, nonsense here -->\n<My.A>{0}</My.A>"));
        AssertDiagnostic(run, "LD0003", "nonsense here");
    }

    [Fact]
    public void ParamsCommentNamingUnknownPlaceholderWarns()
    {
        var run = Run(File("<!-- params: {3}: name -->\n<My.A>{0}</My.A>"));
        AssertDiagnostic(run, "LD0004", "{3}");
    }

    [Fact]
    public void DuplicateParameterNameWarns()
    {
        var run = Run(File("<!-- params: {0}: name, {1}: name -->\n<My.A>{0} {1}</My.A>"));
        AssertDiagnostic(run, "LD0006", "'name'");
        run.Load();
    }

    [Fact]
    public void KeywordParameterNameIsEscaped()
    {
        var run = Run(
            File("<!-- params: {0}: class -->\n<My.A>{0}</My.A>"),
            stripPrefixes: "My.",
            consumer: "namespace Sample; static class C { static void U() => _ = LanguageData.A(@class: \"x\"); }"
        );
        run.Load();
    }

    [Fact]
    public void MalformedXmlWarns()
    {
        var run = Run(File("<My.A>unterminated"));
        AssertDiagnostic(run, "LD0001");
    }

    [Fact]
    public void SegmentsBecomeValidUniqueIdentifiers()
    {
        var run = Run(
            File(
                """
                <Keys.A>A</Keys.A>
                <My.class>Class</My.class>
                <My.Threshold.Threshold>Nested</My.Threshold.Threshold>
                <My.Self>Self</My.Self>
                <My.Self.Tip>Tip</My.Self.Tip>
                """
            )
        );
        var assembly = run.Load();

        Assert.Equal("Keys.A", Invoke(assembly, "Sample.LanguageData+Keys_", "A"));
        Assert.Equal("My.class", Invoke(assembly, "Sample.LanguageData+My", "class_"));
        Assert.Equal(
            "My.Threshold.Threshold",
            Invoke(assembly, "Sample.LanguageData+My+Threshold", "Threshold_")
        );
        Assert.Equal("My.Self", Invoke(assembly, "Sample.LanguageData+My+Self", "Self_"));
        Assert.Equal("My.Self.Tip", Invoke(assembly, "Sample.LanguageData+My+Self", "Tip"));
    }

    [Theory]
    [InlineData("Equals")]
    [InlineData("GetHashCode")]
    [InlineData("GetType")]
    [InlineData("MemberwiseClone")]
    [InlineData("ReferenceEquals")]
    [InlineData("ToString")]
    public void SegmentNamedLikeAnObjectMemberGetsASuffixAndNoWarning(string name)
    {
        var run = Run(
            File(
                $"""
                <My.Leaf.{name}>Leaf</My.Leaf.{name}>
                <My.Group.{name}.Child>Child</My.Group.{name}.Child>
                """
            )
        );

        Assert.Empty(run.CompileDiagnostics.Where(d => d.Severity >= DiagnosticSeverity.Warning));
        var assembly = run.Load();
        Assert.Equal(
            $"My.Leaf.{name}",
            Invoke(assembly, "Sample.LanguageData+My+Leaf", $"{name}_")
        );
        Assert.Equal(
            $"My.Leaf.{name}",
            Const(assembly, "Sample.LanguageData+Keys+My+Leaf", $"{name}_")
        );
        Assert.Equal(
            $"My.Group.{name}.Child",
            Invoke(assembly, $"Sample.LanguageData+My+Group+{name}_", "Child")
        );
    }

    [Fact]
    public void RemovedKeyIsACompileError()
    {
        var run = Run(
            File("<My.Present>Present</My.Present>"),
            stripPrefixes: "My.",
            consumer: "namespace Sample; static class C { static void U() => _ = LanguageData.Removed; }"
        );

        Assert.Contains(
            run.CompileDiagnostics,
            d =>
                d.Severity == DiagnosticSeverity.Error
                && d.GetMessage(CultureInfo.InvariantCulture)
                    .Contains("Removed", StringComparison.Ordinal)
        );
    }

    [Fact]
    public void FilesWithoutMetadataAreIgnored()
    {
        var run = Run([
            ("/a/Test.skip.xml", File("<My.A>A</My.A>")),
            ("/a/Test.xml", File("<My.B>B</My.B>")),
        ]);
        var assembly = run.Load();

        Assert.Null(Const(assembly, "Sample.LanguageData+Keys+My", "A"));
        Assert.Equal("My.B", Const(assembly, "Sample.LanguageData+Keys+My", "B"));
    }

    [Fact]
    public void NoLanguageFilesWarnsAndGeneratesAnEmptyClass()
    {
        var run = Run([]);

        AssertDiagnostic(run, "LD0011", "no language file was found");
        Assert.NotNull(run.Load().GetType("Sample.LanguageData+Keys"));
    }

    [Fact]
    public void LanguageFilesWithoutKeysWarnAndGenerateAnEmptyClass()
    {
        var run = Run([("/a/A.xml", File("")), ("/a/B.xml", File("<!-- Nothing yet -->"))]);

        AssertDiagnostic(run, "LD0011", "no key was found in the language files (2)");
        Assert.NotNull(run.Load().GetType("Sample.LanguageData+Keys"));
    }

    [Fact]
    public void UnreadableFileWithoutKeysIsReportedOnlyAsUnreadable()
    {
        var run = Run(File("<My.A>unterminated"));

        Assert.Equal(["LD0001"], run.GeneratorDiagnostics.Select(d => d.Id));
        Assert.NotNull(run.Load().GetType("Sample.LanguageData+Keys"));
    }

    [Fact]
    public void ParamsCommentsWithNoKeyAfterThemWarn()
    {
        var run = Run(
            File(
                """
                <!-- params: {0}: used -->
                <My.A>{0}</My.A>
                <!-- params: {0}: first -->
                <!-- An ordinary comment -->
                <!-- params: {1}: second -->
                """
            )
        );

        Assert.Equal(["LD0013", "LD0013"], run.GeneratorDiagnostics.Select(d => d.Id));
        AssertDiagnostic(run, "LD0013", "'{0}: first'");
        AssertDiagnostic(run, "LD0013", "'{1}: second'");
        Assert.Equal(
            [4, 6],
            run.GeneratorDiagnostics.Select(d => d.Location.GetLineSpan().StartLinePosition.Line)
                .Order()
        );
    }

    [Fact]
    public void GlobalNamespaceWhenNoRootNamespace()
    {
        var run = Run([("/a/A.xml", File("<My.A>A</My.A>"))], rootNamespace: null);
        var assembly = run.Load();

        Assert.Equal("My.A", Invoke(assembly, "LanguageData+My", "A"));
    }

    [Fact]
    public void SummaryHoldsEscapedEnglishText()
    {
        var run = Run(File("<My.A>a &lt;b&gt; &amp; c</My.A>"));
        Assert.Contains("/// a &lt;b&gt; &amp; c", run.Source, StringComparison.Ordinal);
    }

    [Fact]
    public void TranslationMembersAreMarkedForAggressiveInlining()
    {
        var run = Run(
            File(
                """
                <My.Plain>Plain</My.Plain>
                <My.Labelled>{0} {1} {2} {3} {NAME}</My.Labelled>
                """
            ),
            stripPrefixes: "My."
        );
        var type = run.Load().GetType("Sample.LanguageData")!;
        const BindingFlags Flags = BindingFlags.Static | BindingFlags.NonPublic;

        Assert.True(
            type.GetProperty("Plain", Flags)!
                .GetMethod!.MethodImplementationFlags.HasFlag(
                    MethodImplAttributes.AggressiveInlining
                )
        );
        Assert.True(
            type.GetMethod("Labelled", Flags)!
                .MethodImplementationFlags.HasFlag(MethodImplAttributes.AggressiveInlining)
        );
    }
}
