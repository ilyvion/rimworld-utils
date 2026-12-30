// ProgramTests.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

namespace AssetPackBaker.Tests;

public class ProgramTests
{
    private static readonly string[] PackFiles =
    [
        "Assets.zip",
        "Assets.zip.fingerprint",
        "Assets.zip.roles",
        "Assets.zip.stamps",
    ];

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void RemovesThePackOfALoadFolderWithoutTexturesAndSounds(bool otherFolderHasTextures)
    {
        using TempDirectory mod = new();
        foreach (var file in PackFiles)
        {
            _ = mod.File("1.7/" + file, "stale");
        }
        var assembly = mod.File("1.7/Assemblies/Mod.dll", "not a pack");
        _ = mod.Folder("Common");
        if (otherFolderHasTextures)
        {
            _ = mod.File("Common/Textures/A.png", Images.Png(8, 8, (_, _) => (1, 2, 3, 255)));
        }

        var exitCode = Program.Main([mod.Path]);

        Assert.Equal(0, exitCode);
        Assert.Equal([assembly], Files(Path.Combine(mod.Path, "1.7")));
        Assert.Equal(
            otherFolderHasTextures,
            File.Exists(Path.Combine(mod.Path, "Common", "Assets.zip"))
        );
    }

    [Fact]
    public void AcceptsALoadFolderThatDoesNotExist()
    {
        using TempDirectory mod = new();
        _ = mod.File(
            "LoadFolders.xml",
            "<loadFolders><v1.7><li>Common</li><li>Missing</li></v1.7></loadFolders>"
        );
        _ = mod.File("Common/Sounds/A.ogg", [1]);

        Assert.Equal(0, Program.Main([mod.Path]));
        Assert.True(File.Exists(Path.Combine(mod.Path, "Common", "Assets.zip")));
    }

    private static string[] Files(string folder) =>
        Directory.GetFiles(folder, "*", SearchOption.AllDirectories);
}
