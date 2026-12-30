// DdsWriterTests.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using AssetPackBaker.Waylith;

namespace AssetPackBaker.Tests;

public class DdsWriterTests
{
    private static byte[] Dds(byte[] blocks) =>
        [.. Enumerable.Range(0, DdsWriter.HeaderLength).Select(i => (byte)i), .. blocks];

    [Fact]
    public void SplitBc4PutsAllEndpointsBeforeAllSelectors()
    {
        var split = DdsWriter.Split(
            Dds([1, 2, 11, 12, 13, 14, 15, 16, 3, 4, 21, 22, 23, 24, 25, 26]),
            TextureFormat.Bc4
        );

        Assert.Equal(Dds([1, 2, 3, 4, 11, 12, 13, 14, 15, 16, 21, 22, 23, 24, 25, 26]), split);
    }

    [Fact]
    public void SplitBc7CanBeJoinedAgain()
    {
        // The position of the lowest set bit in the first byte is a block's mode; none is the
        // reserved mode.
        var blocks = new byte[16 * 9 * 20];
        for (var i = 0; i < blocks.Length; i++)
        {
            blocks[i] = (byte)(((i * i * 31) + (i * 7)) >> 3);
        }
        for (var block = 0; block < blocks.Length / 16; block++)
        {
            var mode = block % 9;
            blocks[block * 16] = (byte)((blocks[block * 16] & (0xFE << mode)) | (1 << mode));
        }
        var dds = Dds(blocks);

        var split = DdsWriter.Split(dds, TextureFormat.Bc7);

        Assert.Equal(dds[..DdsWriter.HeaderLength], split[..DdsWriter.HeaderLength]);
        var joined = new byte[blocks.Length];
        Assert.True(Bc7StreamSplit.TryJoin(split.AsSpan(DdsWriter.HeaderLength), joined));
        Assert.Equal(blocks, joined);
    }
}
