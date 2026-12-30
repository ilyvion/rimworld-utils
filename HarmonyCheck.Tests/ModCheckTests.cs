// ModCheckTests.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

namespace HarmonyCheck.Tests;

public sealed class ModCheckTests : IDisposable
{
    private const string OldApi =
        "[assembly: System.Reflection.AssemblyInformationalVersion(\"3.0.0.0-rc.11+dbf4b152\")]"
        + "namespace HarmonyLib { public static class Tools { public static void Old() { } } }";
    private const string NewApi =
        "namespace HarmonyLib { public static class Tools { public static void Old() { } public static void New() { } } }";
    private const string UsesOld = "class Patch { void Run() => HarmonyLib.Tools.Old(); }";
    private const string UsesNew = "class Patch { void Run() => HarmonyLib.Tools.New(); }";

    private readonly TestAssemblies files = new();
    private readonly List<string> output = [];
    private readonly string pinned;

    public ModCheckTests()
    {
        pinned = files.Compile("pinned/0Harmony.dll", NewApi);
        _ = files.Compile("harmony/1.7/Assemblies/0Harmony.dll", OldApi);
    }

    public void Dispose() => files.Dispose();

    private string Mod => Path.Combine(files.Root, "mod");
    private string HarmonyMod => Path.Combine(files.Root, "harmony");

    private bool? Run(string version = "1.7") =>
        ModCheck.Run(Mod, HarmonyMod, version, "3.0.0-rc.13", output.Add);

    [Theory]
    [InlineData("3.0.0.0-rc.11+dbf4b15272b8400feebcf5ec7809817489826bb2", "3.0.0-rc.11")]
    [InlineData("3.0.0-rc.11", "3.0.0-rc.11")]
    [InlineData("2.4.3.0+b79f2f1a", "2.4.3")]
    [InlineData("2.2.2.0", "2.2.2")]
    [InlineData("2.3.1.1", "2.3.1.1")]
    public void ProductVersionsAreWrittenLikePackageVersions(string product, string package) =>
        Assert.Equal(package, ModCheck.PackageVersion(product));

    [Fact]
    public void AModThatOnlyUsesShippedApiPasses()
    {
        _ = files.Compile("mod/1.7/Assemblies/Mod.dll", UsesOld, pinned);

        Assert.True(Run());
        Assert.Equal(
            ["1.7: Common.props pins Harmony 3.0.0-rc.13; the Harmony mod has 3.0.0-rc.11"],
            output
        );
    }

    [Theory]
    [InlineData("1.7/Assemblies/Mod.dll")]
    [InlineData("Integrations/Other/1.7/Assemblies/Mod.Other.dll")]
    [InlineData("Common/Assemblies/Shared.dll")]
    public void MissingApiIsReportedWithItsAssembly(string assembly)
    {
        _ = files.Compile("mod/1.7/Assemblies/Main.dll", UsesOld, pinned);
        _ = files.Compile($"mod/{assembly}", UsesNew, pinned);

        Assert.False(Run());
        Assert.Equal(
            $"  {assembly} uses missing API: HarmonyLib.Tools: static System.Void New()",
            Assert.Single(output.Skip(1))
        );
    }

    [Fact]
    public void TestAssembliesAndOtherVersionsAreLeftOut()
    {
        _ = files.Compile("mod/1.7/Assemblies/Mod.dll", UsesOld, pinned);
        _ = files.Compile("mod/1.7/Assemblies/Mod.Tests.dll", UsesNew, pinned);
        _ = files.Compile("mod/1.7/Assemblies/DevTools.dll", UsesNew, pinned);
        _ = files.Compile("mod/1.6/Assemblies/Mod.dll", UsesNew, pinned);

        Assert.True(Run());
    }

    [Fact]
    public void AVersionThatIsNotBuiltCannotBeChecked()
    {
        _ = files.Compile("mod/Common/Assemblies/Shared.dll", UsesOld, pinned);

        Assert.Null(Run());
        Assert.Contains("no built assemblies", Assert.Single(output), StringComparison.Ordinal);
    }

    [Fact]
    public void AVersionThatTheHarmonyModDoesNotHaveCannotBeChecked()
    {
        _ = files.Compile("mod/1.8/Assemblies/Mod.dll", UsesOld, pinned);

        Assert.Null(Run("1.8"));
        Assert.Contains("no 0Harmony.dll", Assert.Single(output), StringComparison.Ordinal);
    }

    [Fact]
    public void TheHarmonyModsLoadFoldersAreUsed()
    {
        _ = files.Compile("harmony/1.4/Assemblies/0Harmony.dll", OldApi);
        files.Write(
            "harmony/LoadFolders.xml",
            "<loadFolders><v1.3><li>/</li><li>1.4</li></v1.3><v1.7><li>/</li><li>1.7</li></v1.7></loadFolders>"
        );

        Assert.Equal(
            Path.Combine(HarmonyMod, "1.4", "Assemblies", "0Harmony.dll"),
            ModCheck.FindHarmony(HarmonyMod, "1.3")
        );
        Assert.Equal(
            Path.Combine(HarmonyMod, "1.7", "Assemblies", "0Harmony.dll"),
            ModCheck.FindHarmony(HarmonyMod, "1.7")
        );
    }
}
