// PackComparisonTests.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

namespace AssetPackBaker.Tests;

public class PackComparisonTests
{
    private const string Info = "a.png.dds.split 64 64 7 25 0 0";

    [Fact]
    public void PacksWithTheSameContentHaveNoDifferences() =>
        Assert.Empty(
            PackComparison.Differences(
                Pack([("a", [1, 2]), ("b", [3])], Info),
                Pack([("b", [3]), ("a", [1, 2])], Info)
            )
        );

    [Fact]
    public void EntriesInOnlyOnePackAreListed() =>
        Assert.Equal(
            ["ours: only in AssetPackBaker's pack", "theirs: only in the game's pack"],
            PackComparison.Differences(
                Pack([("a", [1]), ("ours", [2])]),
                Pack([("a", [1]), ("theirs", [2])])
            )
        );

    [Theory]
    [InlineData(new byte[] { 1, 2, 9 }, "a: differs from byte 2 on (3 bytes, the game's has 3)")]
    [InlineData(new byte[] { 1, 2, 3, 4 }, "a: differs from byte 3 on (3 bytes, the game's has 4)")]
    [InlineData(new byte[] { 1 }, "a: differs from byte 1 on (3 bytes, the game's has 1)")]
    public void DifferentContentIsListedWithItsFirstDifferentByte(byte[] game, string difference) =>
        Assert.Equal(
            [difference],
            PackComparison.Differences(Pack([("a", [1, 2, 3])]), Pack([("a", game)]))
        );

    [Fact]
    public void ADifferentHashOfTheSameContentIsListed()
    {
        var ours = Pack([("a", [1])]);
        var game = ours with { Hashes = new Dictionary<string, string> { ["a"] = "other" } };

        Assert.Equal(
            ["a: same content, but its hash is 01, and the game's other"],
            PackComparison.Differences(ours, game)
        );
    }

    [Fact]
    public void DifferentTextureInfoIsListed() =>
        Assert.Equal(
            [
                $"textures.info: only AssetPackBaker has the line '{Info}'",
                "textures.info: only the game has the line 'a.png.dds.split 64 64 7 25 1 0'",
            ],
            PackComparison.Differences(
                Pack([("a", [1])], Info),
                Pack([("a", [1])], "a.png.dds.split 64 64 7 25 1 0")
            )
        );

    /// <summary>A pack whose hashes are the hexadecimal content.</summary>
    private static PackContents Pack(
        (string Name, byte[] Content)[] entries,
        params string[] textureInfo
    ) =>
        new(
            entries.ToDictionary(entry => entry.Name, entry => entry.Content),
            entries.ToDictionary(entry => entry.Name, entry => Convert.ToHexString(entry.Content)),
            textureInfo
        );
}
