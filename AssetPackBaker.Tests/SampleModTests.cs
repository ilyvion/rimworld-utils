// SampleModTests.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

namespace AssetPackBaker.Tests;

public class SampleModTests
{
    /// <summary>
    /// The comparison with the game only covers what the samples use, so they have to reach every
    /// format, swizzle and flag.
    /// </summary>
    [Fact]
    public void TheSamplesUseEveryKindOfTexture()
    {
        using TempDirectory folder = new();
        SampleMod.Write(folder.Path);

        var result = PackBaker.Bake(folder.Path);

        Assert.Empty(result.Errors);
        Assert.Equal(1, result.Deduplicated);
        var info = new PackReader(
            Path.Combine(folder.Path, PackBaker.PackFileName)
        ).TextureInfo.ToDictionary(
            pair => pair.Key["Textures/".Length..pair.Key.IndexOf('.', StringComparison.Ordinal)],
            pair => pair.Value.Split(' ')[3..]
        );
        var raw = $"{(int)TextureFormat.Rgba32}";
        var bc4 = $"{(int)TextureFormat.Bc4}";
        var bc7 = $"{(int)TextureFormat.Bc7}";
        foreach (var name in (string[])["Small", "Named_Uncompressed", "MarkedUncompressed"])
        {
            Assert.Equal(raw, info[name][0]);
        }
        foreach (var name in (string[])["AboveSmall", "Border", "Targa", "Deep", "InvalidChunk"])
        {
            Assert.Equal(bc7, info[name][0]);
        }
        Assert.Equal([bc7, "1"], info["OpaqueNoise"][..2]);
        Assert.Equal([bc7, "0"], info["Noise"][..2]);
        var singleChannel = info.Values.Where(value => value[0] == bc4).ToList();
        Assert.Equal(4, singleChannel.Select(value => value[2]).Distinct().Count());
        Assert.True(
            DefTextureFlags
                .For(folder.Path)
                .WantsBorderMipMaps(Path.Combine(folder.Path, "Textures/Border.png"))
        );
    }
}
