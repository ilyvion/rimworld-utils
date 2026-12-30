// ObsoleteRemovalAnalyzerTests.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using System.Collections.Immutable;
using System.Diagnostics.CodeAnalysis;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.Diagnostics;
using Xunit;

namespace LaboratoryVersionAnalyzer.Tests;

public class ObsoleteRemovalAnalyzerTests
{
    private const string Attribute = """
        namespace ilyvion.Laboratory
        {
            [System.AttributeUsage(System.AttributeTargets.All, Inherited = false)]
            public sealed class SinceVersionAttribute : System.Attribute
            {
                public SinceVersionAttribute(int major, int minor, int build) { }
            }
        }
        """;

    private const string NewestIs38 = "[SinceVersion(0, 38, 0)] public class Newest { }";

    [Theory]
    [InlineData("0.37.0", true)]
    [InlineData("0.38.0", true)]
    [InlineData("0.39.0", false)]
    [InlineData("0.100.0", false)]
    [InlineData("1.0.0", false)]
    public async Task ReportsMembersWhoseRemovalVersionIsReached(string removal, bool reported)
    {
        var diagnostics = await Analyze(
            $"{NewestIs38} public class C {{ [Obsolete(\"Use N. Will be removed in {removal}.\")] public void M() {{ }} }}",
            "0.37.0"
        );

        Assert.Equal(
            reported
                ?
                [
                    $"LAB0005: 'C.M()' was to be removed in {removal}, and the version being worked on is 0.38.0; check that no mod uses it, remove it, and list the removal in CompatibilitySuppressions.xml (see the Laboratory's CLAUDE.local.md)",
                ]
                : [],
            diagnostics.Select(Text)
        );
    }

    [Theory]
    // Right after a release, a patch release must still have the members
    [InlineData("0.37.0", 37, false)]
    [InlineData("0.37.1", 37, false)]
    // A release that adds no API
    [InlineData("0.38.0", 37, true)]
    [InlineData("0.38.0-beta.1", 37, true)]
    [InlineData("0.37.0", 38, true)]
    [InlineData(null, 38, true)]
    [InlineData("", 37, false)]
    public async Task ComparesWithTheHigherOfTheNewestApiAndTheProjectsVersion(
        string? projectVersion,
        int newestMinor,
        bool reported
    )
    {
        var diagnostics = await Analyze(
            $"[SinceVersion(0, 9, 0)] public class Old {{ [SinceVersion(0, {newestMinor}, 0)] public int New; }} [Obsolete(\"Use N. Will be removed in 0.38.0.\")] public class C {{ }}",
            projectVersion
        );

        Assert.Equal(reported ? ["LAB0005 C"] : [], IdsAndNames(diagnostics));
    }

    [Theory]
    [InlineData("[Obsolete({0})] public class N {{ }}", "C.N")]
    [InlineData("[Obsolete({0})] public C(int x) {{ }}", "C.C(int)")]
    [InlineData("[Obsolete({0})] public int P => 1;", "C.P")]
    [InlineData("public int P {{ [Obsolete({0})] get; set; }}", "C.P.get")]
    [InlineData("[Obsolete({0})] public int F;", "C.F")]
    [InlineData("[Obsolete({0})] public event Action E;", "C.E")]
    [InlineData("public enum N {{ [Obsolete({0})] A }}", "C.N.A")]
    [InlineData("[Obsolete({0})] internal void M() {{ }}", "C.M()")]
    [InlineData("[Obsolete({0}, false)] public void M() {{ }}", "C.M()")]
    public async Task ChecksEveryKindOfMember(string member, string name)
    {
        async Task<IEnumerable<string>> Reported(string message) =>
            IdsAndNames(
                await Analyze(
                        $"{NewestIs38} public class C {{ {string.Format(System.Globalization.CultureInfo.InvariantCulture, member, message)} }}",
                        "0.37.0"
                    )
                    .ConfigureAwait(true)
            );

        Assert.Equal([$"LAB0005 {name}"], await Reported("\"Use X. Will be removed in 0.38.0.\""));
        Assert.Equal([$"LAB0006 {name}"], await Reported("\"Use X.\""));
    }

    [Fact]
    public async Task ReadsMessagesBuiltFromSeveralStrings()
    {
        Assert.Equal(
            ["LAB0005 C"],
            IdsAndNames(
                await Analyze(
                    $"{NewestIs38} [Obsolete(\"Use N. \" + \"Will be removed \" + \"in 0.38.0.\")] public class C {{ }}",
                    "0.37.0"
                )
            )
        );
    }

    [Theory]
    [InlineData("[Obsolete]")]
    [InlineData("[Obsolete(null)]")]
    [InlineData("[Obsolete(\"Use N.\")]")]
    [InlineData("[Obsolete(\"Use N. Will be removed in 0.40.\")]")]
    [InlineData("[Obsolete(\"Use N. Will be removed in 0.40.1.\")]")]
    [InlineData("[Obsolete(\"Will be removed in 0.40.0. Use N.\")]")]
    // Names no replacement
    [InlineData("[Obsolete(\"Will be removed in 0.40.0.\")]")]
    [InlineData("[Obsolete(\"Use N. Will be removed in 0.99999999999.0.\")]")]
    public async Task ReportsMessagesThatDoNotEndWithARemovalVersion(string attribute)
    {
        Assert.Equal(
            [
                "LAB0006: The [Obsolete] message of 'C' gives no removal version; end it with ' Will be removed in 0.X.0.', five minor versions after the one that marks it obsolete",
            ],
            (await Analyze($"{NewestIs38} {attribute} public class C {{ }}", "0.37.0")).Select(Text)
        );
    }

    [Fact]
    public async Task IgnoresTheObsoleteAttributesThatTheCompilerAdds()
    {
        Assert.Empty(
            await Analyze(
                $"{NewestIs38} public ref struct S {{ }} public class C {{ public required int P {{ get; set; }} public C() {{ }} }}",
                "0.37.0"
            )
        );
    }

    [Fact]
    public async Task IgnoresAssembliesThatOnlyUseTheLaboratory()
    {
        using var stream = new MemoryStream();
        Assert.True(Compile([Attribute], []).Emit(stream).Success);
        var library = MetadataReference.CreateFromImage(stream.ToArray());

        Assert.Empty(
            await Analyze(
                Compile(["[System.Obsolete(\"Use N.\")] public class C { }"], [library]),
                "9.0.0"
            )
        );
    }

    private static string Message(Diagnostic diagnostic) =>
        diagnostic.GetMessage(System.Globalization.CultureInfo.InvariantCulture);

    private static string Text(Diagnostic diagnostic) => $"{diagnostic.Id}: {Message(diagnostic)}";

    private static IEnumerable<string> IdsAndNames(IEnumerable<Diagnostic> diagnostics) =>
        diagnostics
            .Select(d => $"{d.Id} {Message(d).Split('\'')[1]}")
            .Order(StringComparer.Ordinal);

    private static Task<ImmutableArray<Diagnostic>> Analyze(string code, string? projectVersion) =>
        Analyze(
            Compile([Attribute, $"using System;\nusing ilyvion.Laboratory;\n{code}"], []),
            projectVersion
        );

    private static async Task<ImmutableArray<Diagnostic>> Analyze(
        CSharpCompilation compilation,
        string? projectVersion
    )
    {
        Assert.Empty(
            compilation.GetDiagnostics().Where(d => d.Severity == DiagnosticSeverity.Error)
        );
        var diagnostics = await compilation
            .WithAnalyzers(
                [new ObsoleteRemovalAnalyzer()],
                new AnalyzerOptions([], new ProjectProperties(projectVersion))
            )
            .GetAnalyzerDiagnosticsAsync()
            .ConfigureAwait(true);
        Assert.DoesNotContain(diagnostics, d => d.Id == "AD0001");
        return diagnostics;
    }

    private static CSharpCompilation Compile(string[] sources, MetadataReference[] references) =>
        CSharpCompilation.Create(
            "Library",
            sources.Select(source => CSharpSyntaxTree.ParseText(source)),
            [.. SinceVersionAnalyzerTests.PlatformReferences, .. references],
            new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary)
        );

    /// <summary>Gives the analyzer the project's version as MSBuild does.</summary>
    private sealed class ProjectProperties(string? version) : AnalyzerConfigOptionsProvider
    {
        public override AnalyzerConfigOptions GlobalOptions { get; } = new Options(version);

        public override AnalyzerConfigOptions GetOptions(SyntaxTree tree) => GlobalOptions;

        public override AnalyzerConfigOptions GetOptions(AdditionalText textFile) => GlobalOptions;

        private sealed class Options(string? version) : AnalyzerConfigOptions
        {
            public override bool TryGetValue(string key, [NotNullWhen(true)] out string? value)
            {
                value = key == "build_property.VersionPrefix" ? version : null;
                return value != null;
            }
        }
    }
}
