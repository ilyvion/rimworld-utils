// KeyGroupTests.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using System.Globalization;
using Microsoft.CodeAnalysis;
using Xunit;
using static LanguageDataGenerator.Tests.GeneratorTestHelper;

namespace LanguageDataGenerator.Tests;

public class KeyGroupTests
{
    private static string File(string body) =>
        $"""
            <?xml version="1.0" encoding="utf-8"?>
            <LanguageData>
            {body}
            </LanguageData>
            """;

    private static IEnumerable<string> Ids(GeneratorRun run) =>
        run.GeneratorDiagnostics.Select(d => d.Id);

    private static string Message(GeneratorRun run, string id) =>
        run.GeneratorDiagnostics.Single(d => d.Id == id).GetMessage(CultureInfo.InvariantCulture);

    /// <summary>A consumer that declares <paramref name="types"/> and returns each expression from a method <c>R{n}</c> of class <c>Sample.Use</c>.</summary>
    private static string Consumer(string types, params string[] expressions) =>
        $$"""
            namespace Sample
            {
                {{types}}
                public static class Use
                {
                    {{string.Join(
                "\n",
                expressions.Select((e, i) => $"public static string R{i}() => ({e}).ToString();")
            )}}
                }
            }
            """;

    private const string Mode = "public enum Mode { First, Second }";

    [Fact]
    public void EnumGroupBecomesOneMethodInPlaceOfItsKeys()
    {
        var run = Run(
            File(
                """
                <!-- group: My.Mode.{mode: Mode} -->
                <My.Mode.First>First</My.Mode.First>
                <My.Mode.Second>Second</My.Mode.Second>
                """
            ),
            stripPrefixes: "My.",
            consumer: Consumer(
                Mode,
                "LanguageData.Mode(Mode.First)",
                "LanguageData.Mode(Mode.Second)"
            )
        );
        var assembly = run.Load();

        Assert.Empty(run.GeneratorDiagnostics);
        Assert.Equal("My.Mode.First", Invoke(assembly, "Sample.Use", "R0"));
        Assert.Equal("My.Mode.Second", Invoke(assembly, "Sample.Use", "R1"));
        Assert.Null(assembly.GetType("Sample.LanguageData+Mode"));
        Assert.Equal("My.Mode.First", Const(assembly, "Sample.LanguageData+Keys+Mode", "First"));
    }

    [Fact]
    public void MemberWithoutKeyIsReportedUnlessExcepted()
    {
        const string Types = "public enum Mode { First, Second, Third }";
        var reported = Run(
            File(
                """
                <!-- group: My.Mode.{mode: Mode} -->
                <My.Mode.First>First</My.Mode.First>
                <My.Mode.Second>Second</My.Mode.Second>
                """
            ),
            consumer: Consumer(Types)
        );
        Assert.Contains(
            "'My.Mode.Third' for Mode.Third",
            Message(reported, "LD0008"),
            StringComparison.Ordinal
        );

        var excepted = Run(
            File(
                """
                <!-- group: My.Mode.{mode: Mode except Third} -->
                <My.Mode.First>First</My.Mode.First>
                <My.Mode.Second>Second</My.Mode.Second>
                """
            ),
            consumer: Consumer(Types, "LanguageData.My.Mode(Mode.Third)")
        );
        Assert.Empty(excepted.GeneratorDiagnostics);
        Assert.Equal("My.Mode.Third", Invoke(excepted.Load(), "Sample.Use", "R0"));
    }

    [Fact]
    public void ExceptNameThatIsNotAMemberIsReported()
    {
        var run = Run(
            File(
                """
                <!-- group: My.Mode.{mode: Mode except Second, Secnod, Gone} -->
                <My.Mode.First>First</My.Mode.First>
                """
            ),
            stripPrefixes: "My.",
            consumer: Consumer(Mode, "LanguageData.Mode(Mode.First)")
        );

        Assert.Equal(["LD0012", "LD0012"], Ids(run));
        var messages = run
            .GeneratorDiagnostics.Select(d => d.GetMessage(CultureInfo.InvariantCulture))
            .ToList();
        Assert.Contains(messages, m => m.Contains("'Secnod'", StringComparison.Ordinal));
        Assert.Contains(messages, m => m.Contains("'Gone'", StringComparison.Ordinal));
        Assert.Equal("My.Mode.First", Invoke(run.Load(), "Sample.Use", "R0"));
    }

    [Fact]
    public void ExceptNameIsCheckedAgainstItsOwnHolesEnum()
    {
        var run = Run(
            File(
                """
                <!-- group: My.Pick.{a: Mode except Left}.Or.{b: Side except Left} -->
                <My.Pick.First.Or.Right>1</My.Pick.First.Or.Right>
                <My.Pick.Second.Or.Right>2</My.Pick.Second.Or.Right>
                """
            ),
            consumer: Consumer(Mode + " public enum Side { Left, Right }")
        );

        Assert.Equal(["LD0012"], Ids(run));
        Assert.Contains("not a member of 'Mode'", Message(run, "LD0012"), StringComparison.Ordinal);
    }

    [Fact]
    public void FlagsCombinationWithoutMemberTranslatesThePatternsKey()
    {
        var run = Run(
            File(
                """
                <!-- group: My.Mode.{mode: Mode} -->
                <My.Mode.None>None</My.Mode.None>
                <My.Mode.A>A</My.Mode.A>
                <My.Mode.B>B</My.Mode.B>
                """
            ),
            consumer: Consumer(
                "[System.Flags] public enum Mode { None = 0, A = 1, B = 2 }",
                "LanguageData.My.Mode(Mode.A | Mode.B)"
            )
        );

        Assert.Equal("My.Mode.A, B", Invoke(run.Load(), "Sample.Use", "R0"));
    }

    [Fact]
    public void AliasedMembersShareOneKey()
    {
        var run = Run(
            File(
                """
                <!-- group: My.Mode.{mode: Mode} -->
                <My.Mode.New>New</My.Mode.New>
                """
            ),
            consumer: Consumer(
                "public enum Mode { Old = 0, New = 0 }",
                "LanguageData.My.Mode(Mode.Old)"
            )
        );

        Assert.Empty(run.GeneratorDiagnostics);
        Assert.Equal("My.Mode.New", Invoke(run.Load(), "Sample.Use", "R0"));
    }

    [Fact]
    public void SuffixGroupNextToPlainGroupMakesTheClassAndSelf()
    {
        var run = Run(
            File(
                """
                <!-- group: My.Mode.{mode: Mode} -->
                <!-- group: My.Mode.{mode: Mode}.Tip -->
                <My.Mode.First>First</My.Mode.First>
                <My.Mode.First.Tip>First tip</My.Mode.First.Tip>
                <My.Mode.Second>Second</My.Mode.Second>
                <My.Mode.Second.Tip>Second tip</My.Mode.Second.Tip>
                """
            ),
            stripPrefixes: "My.",
            consumer: Consumer(
                Mode,
                "LanguageData.Mode.Self(Mode.Second)",
                "LanguageData.Mode.Tip(Mode.Second)"
            )
        );
        var assembly = run.Load();

        Assert.Empty(run.GeneratorDiagnostics);
        Assert.Equal("My.Mode.Second", Invoke(assembly, "Sample.Use", "R0"));
        Assert.Equal("My.Mode.Second.Tip", Invoke(assembly, "Sample.Use", "R1"));
    }

    [Fact]
    public void SeveralEnumsAreParametersInPatternOrderAndTheTextBetweenThemIsLeftOutOfTheName()
    {
        var run = Run(
            File(
                """
                <!-- group: My.Pick.{a: Mode}.Or.{b: Side}.Label -->
                <My.Pick.First.Or.Left.Label>1</My.Pick.First.Or.Left.Label>
                <My.Pick.First.Or.Right.Label>2</My.Pick.First.Or.Right.Label>
                <My.Pick.Second.Or.Left.Label>3</My.Pick.Second.Or.Left.Label>
                <My.Pick.Second.Or.Right.Label>4</My.Pick.Second.Or.Right.Label>
                """
            ),
            stripPrefixes: "My.",
            consumer: Consumer(
                Mode + " public enum Side { Left, Right }",
                "LanguageData.Pick.Label(Mode.Second, Side.Left)"
            )
        );

        Assert.Empty(run.GeneratorDiagnostics);
        Assert.Equal("My.Pick.Second.Or.Left.Label", Invoke(run.Load(), "Sample.Use", "R0"));
    }

    [Fact]
    public void HoleInsideASegmentKeepsTheSegmentsOtherText()
    {
        var run = Run(
            File(
                """
                <!-- group: My.Add{mode: Mode}.Tip -->
                <My.AddFirst.Tip>1</My.AddFirst.Tip>
                <My.AddSecond.Tip>2</My.AddSecond.Tip>
                """
            ),
            stripPrefixes: "My.",
            consumer: Consumer(Mode, "LanguageData.Add.Tip(Mode.First)")
        );

        Assert.Equal("My.AddFirst.Tip", Invoke(run.Load(), "Sample.Use", "R0"));
    }

    [Fact]
    public void PlaceholdersBecomeParametersAfterTheEnums()
    {
        var run = Run(
            File(
                """
                <!-- group: My.Mode.{mode: Mode} -->
                <!-- params: {0}: count -->
                <My.Mode.First>{0} first</My.Mode.First>
                <!-- params: {0}: count -->
                <My.Mode.Second>{0} second</My.Mode.Second>
                """
            ),
            stripPrefixes: "My.",
            consumer: Consumer(Mode, "LanguageData.Mode(Mode.Second, count: 3)")
        );

        Assert.Empty(run.GeneratorDiagnostics);
        Assert.Equal("My.Mode.Second(3)", Invoke(run.Load(), "Sample.Use", "R0"));
    }

    [Theory]
    [InlineData("<!-- params: {0}: count, {1}: total -->", "")]
    [InlineData("", "<!-- params: {0}: count, {1}: total -->")]
    [InlineData("<!-- params: {1}: total -->", "<!-- params: {0}: count -->")]
    [InlineData("<!-- params: {0}: count -->", "<!-- params: {0}: count, {1}: total -->")]
    public void ParamsCommentOfAnyKeyNamesTheGroupsParameters(string first, string second)
    {
        var run = Run(
            File(
                $$"""
                <!-- group: My.Mode.{mode: Mode} -->
                {{first}}
                <My.Mode.First>{0} of {1}</My.Mode.First>
                {{second}}
                <My.Mode.Second>{1}: {0}</My.Mode.Second>
                """
            ),
            stripPrefixes: "My.",
            consumer: Consumer(Mode, "LanguageData.Mode(Mode.Second, count: 3, total: 4)")
        );

        Assert.Empty(run.GeneratorDiagnostics);
        Assert.Equal("My.Mode.Second(3, 4)", Invoke(run.Load(), "Sample.Use", "R0"));
    }

    [Fact]
    public void NamedPlaceholdersCanComeInAnotherOrderInEachKey()
    {
        var run = Run(
            File(
                """
                <!-- group: My.Mode.{mode: Mode} -->
                <My.Mode.First>{PAWN_labelShort} has {ITEM_label}</My.Mode.First>
                <My.Mode.Second>{ITEM_label} of {PAWN_labelShort}</My.Mode.Second>
                """
            ),
            stripPrefixes: "My.",
            consumer: Consumer(Mode, "LanguageData.Mode(Mode.Second, pawn: 1, item: 2)")
        );

        Assert.Empty(run.GeneratorDiagnostics);
        Assert.Equal("My.Mode.Second(PAWN=1, ITEM=2)", Invoke(run.Load(), "Sample.Use", "R0"));
    }

    [Fact]
    public void ProblemsInTheParamsCommentOfAnyKeyAreReported()
    {
        var run = Run(
            File(
                """
                <!-- group: My.Mode.{mode: Mode} -->
                <My.Mode.First>{0} {1}</My.Mode.First>
                <!-- params: {0}: same, {1}: same, {7}: gone -->
                <My.Mode.Second>{0} {1}</My.Mode.Second>
                """
            ),
            stripPrefixes: "My.",
            consumer: Consumer(Mode, "LanguageData.Mode(Mode.First, same: 1, param2: 2)")
        );

        Assert.Equal(["LD0004", "LD0006"], Ids(run).Order());
        Assert.Contains("'My.Mode.Second'", Message(run, "LD0004"), StringComparison.Ordinal);
        Assert.Contains("'My.Mode.Second'", Message(run, "LD0006"), StringComparison.Ordinal);
        Assert.Equal("My.Mode.First(1, 2)", Invoke(run.Load(), "Sample.Use", "R0"));
    }

    [Theory]
    [InlineData("{0}: count", "{0}: amount")]
    [InlineData("{0}: count", "{1}: count")]
    public void GroupWhoseParamsCommentsDisagreeIsIgnored(string first, string second)
    {
        var run = Run(
            File(
                $$"""
                <!-- group: My.Mode.{mode: Mode} -->
                <!-- params: {{first}} -->
                <My.Mode.First>{0} {1}</My.Mode.First>
                <!-- params: {{second}} -->
                <My.Mode.Second>{0} {1}</My.Mode.Second>
                """
            ),
            stripPrefixes: "My.",
            consumer: Consumer(Mode, "LanguageData.Mode.Second(1, 2)")
        );

        Assert.Equal(["LD0009"], Ids(run));
        Assert.Contains(
            "params comments name the placeholders differently",
            Message(run, "LD0009"),
            StringComparison.Ordinal
        );
        Assert.Equal("My.Mode.Second(1, 2)", Invoke(run.Load(), "Sample.Use", "R0"));
    }

    [Fact]
    public void GroupWithDifferingPlaceholdersIsIgnored()
    {
        var run = Run(
            File(
                """
                <!-- group: My.Mode.{mode: Mode} -->
                <My.Mode.First>{0} first</My.Mode.First>
                <My.Mode.Second>second</My.Mode.Second>
                """
            ),
            stripPrefixes: "My.",
            consumer: Consumer(Mode, "LanguageData.Mode.Second")
        );

        Assert.Equal(["LD0009"], Ids(run));
        Assert.Equal("My.Mode.Second", Invoke(run.Load(), "Sample.Use", "R0"));
    }

    [Theory]
    [InlineData("Missing.Mode", "no type 'Missing.Mode' was found")]
    [InlineData("NotAnEnum", "'Sample.NotAnEnum' is not an enum")]
    [InlineData("Outer.Hidden", "'Sample.Outer.Hidden' is not accessible")]
    public void GroupWhoseEnumCannotBeUsedIsLeftOutWithAnInfoSayingWhy(string type, string reason)
    {
        var run = Run(
            File(
                $$"""
                <!-- group: My.Mode.{mode: {{type}}} -->
                <My.Mode.First>First</My.Mode.First>
                """
            ),
            stripPrefixes: "My.",
            consumer: Consumer(
                "public class NotAnEnum { } public class Outer { private enum Hidden { First } }",
                "LanguageData.Mode.First"
            )
        );

        Assert.Equal(["LD0015"], Ids(run));
        var diagnostic = run.GeneratorDiagnostics.Single();
        // A project that can't see the enum leaves the group out on purpose.
        Assert.Equal(DiagnosticSeverity.Info, diagnostic.Severity);
        Assert.Equal(2, diagnostic.Location.GetLineSpan().StartLinePosition.Line);
        Assert.Contains(
            $"'My.Mode.{{mode: {type}}}'",
            Message(run, "LD0015"),
            StringComparison.Ordinal
        );
        Assert.Contains(reason, Message(run, "LD0015"), StringComparison.Ordinal);
        Assert.Equal("My.Mode.First", Invoke(run.Load(), "Sample.Use", "R0"));
    }

    private const string SharedModeGroup = """
        <!-- group: My.Mode.{mode: Shared.Mode} -->
        <My.Mode.First>First</My.Mode.First>
        """;

    [Theory]
    [InlineData("public", "public", "'Shared.Mode' is ambiguous: it is in LibraryA and LibraryB")]
    [InlineData("internal", "internal", "'Shared.Mode' is not accessible")]
    public void GroupWhoseEnumIsInSeveralAssembliesIsLeftOutWithTheReason(
        string accessInA,
        string accessInB,
        string reason
    )
    {
        var run = Run(
            File(SharedModeGroup),
            stripPrefixes: "My.",
            consumer: Consumer("", "LanguageData.Mode.First"),
            libraries:
            [
                ("LibraryB", $"namespace Shared {{ {accessInB} enum Mode {{ First }} }}"),
                ("LibraryA", $"namespace Shared {{ {accessInA} enum Mode {{ First }} }}"),
            ]
        );

        Assert.Equal(["LD0015"], Ids(run));
        Assert.Contains(reason, Message(run, "LD0015"), StringComparison.Ordinal);
        Assert.Equal("My.Mode.First", Invoke(run.Load(), "Sample.Use", "R0"));
    }

    [Fact]
    public void EnumIsFoundWhenOnlyOneOfSeveralAssembliesMakesItAccessible()
    {
        var run = Run(
            File(SharedModeGroup),
            stripPrefixes: "My.",
            consumer: Consumer("", "LanguageData.Mode(Shared.Mode.First)"),
            libraries:
            [
                ("LibraryA", "namespace Shared { internal enum Mode { Other } }"),
                ("LibraryB", "namespace Shared { public enum Mode { First } }"),
            ]
        );

        Assert.Empty(run.GeneratorDiagnostics);
        Assert.Empty(run.CompileDiagnostics.Where(d => d.Severity == DiagnosticSeverity.Error));
    }

    [Fact]
    public void EachEnumOfAGroupThatCannotBeUsedIsReportedOnce()
    {
        var run = Run(
            File(
                """
                <!-- group: My.{a: Gone}.{b: Mode}.{c: Lost}.{d: Gone} -->
                <My.A>A</My.A>
                """
            ),
            consumer: Consumer(Mode)
        );

        Assert.Equal(["LD0015", "LD0015"], Ids(run));
        var messages = run
            .GeneratorDiagnostics.Select(d => d.GetMessage(CultureInfo.InvariantCulture))
            .ToList();
        Assert.Contains(messages, m => m.Contains("no type 'Gone'", StringComparison.Ordinal));
        Assert.Contains(messages, m => m.Contains("no type 'Lost'", StringComparison.Ordinal));
    }

    [Fact]
    public void EnumIsFoundFromTheRootNamespaceOutwardsAndAsANestedType()
    {
        var run = Run(
            File(
                """
                <!-- group: My.Mode.{mode: Outer.Mode} -->
                <My.Mode.First>First</My.Mode.First>
                <My.Mode.Second>Second</My.Mode.Second>
                """
            ),
            stripPrefixes: "My.",
            consumer: Consumer(
                "public static class Outer { public enum Mode { First, Second } }",
                "LanguageData.Mode(Outer.Mode.First)"
            )
        );

        Assert.Equal("My.Mode.First", Invoke(run.Load(), "Sample.Use", "R0"));
    }

    [Fact]
    public void TakenNameIsReportedAndAsRenames()
    {
        const string Keys = """
            <My.Mode>Mode</My.Mode>
            <My.First>First</My.First>
            <My.Second>Second</My.Second>
            """;
        var taken = Run(
            File("<!-- group: My.{mode: Mode} -->" + Keys),
            stripPrefixes: "My.",
            consumer: Consumer(Mode, "LanguageData.First")
        );
        Assert.Contains("name 'Mode'", Message(taken, "LD0010"), StringComparison.Ordinal);
        Assert.Equal("My.First", Invoke(taken.Load(), "Sample.Use", "R0"));

        var renamed = Run(
            File("<!-- group: My.{mode: Mode} as Modes.Label -->" + Keys),
            stripPrefixes: "My.",
            consumer: Consumer(Mode, "LanguageData.Modes.Label(Mode.Second)")
        );
        Assert.Empty(renamed.GeneratorDiagnostics);
        Assert.Equal("My.Second", Invoke(renamed.Load(), "Sample.Use", "R0"));
    }

    [Theory]
    [InlineData("My.Mode")]
    [InlineData("My Mode.{mode: Mode}")]
    [InlineData("My.{a: Mode}.{a: Mode}")]
    public void MalformedGroupCommentIsReported(string body)
    {
        var run = Run(File($"<!-- group: {body} --><My.A>A</My.A>"), consumer: Consumer(Mode));

        Assert.Equal(["LD0007"], Ids(run));
    }

    [Fact]
    public void LeftOutGroupIsNamedOnOneLineForTheConversionScript()
    {
        var run = Run(
            File(
                """
                <!-- group: My.Mode.{mode:
                     Missing} -->
                <My.Mode.First>First</My.Mode.First>
                """
            ),
            consumer: Consumer(Mode)
        );

        Assert.Contains(
            "// LanguageData left out: Key group 'My.Mode.{mode: Missing}' is left out of this project: no type 'Missing' was found",
            run.Source!.Split('\n').Select(l => l.TrimEnd('\r'))
        );
        Assert.Empty(run.CompileDiagnostics.Where(d => d.Severity >= DiagnosticSeverity.Warning));
    }

    [Fact]
    public void GroupLineIsMarkedForTheConversionScript()
    {
        var run = Run(
            File(
                """
                <!-- group: My.Mode.{mode: Mode}.Tip -->
                <My.Mode.First.Tip>First</My.Mode.First.Tip>
                <My.Mode.Second.Tip>Second</My.Mode.Second.Tip>
                """
            ),
            consumer: Consumer(Mode)
        );

        Assert.Contains(
            "// LanguageData group: My.Mode.{}.Tip",
            run.Source,
            StringComparison.Ordinal
        );
        Assert.Empty(run.CompileDiagnostics.Where(d => d.Severity >= DiagnosticSeverity.Warning));
    }
}
