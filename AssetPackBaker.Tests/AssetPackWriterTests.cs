// AssetPackWriterTests.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

namespace AssetPackBaker.Tests;

public class AssetPackWriterTests
{
    [Fact]
    public void DuplicateContentIsCompressedOnce()
    {
        using TempDirectory folder = new();
        byte[] content = [1, 2, 3, 4];
        var compressions = 0;
        AssetPackWriter writer = new(bytes =>
        {
            if (bytes.AsSpan().SequenceEqual(content))
            {
                _ = Interlocked.Increment(ref compressions);
                // Long enough for the other threads to add the same content meanwhile.
                Thread.Sleep(50);
            }
            using ZstdSharp.Compressor compressor = new();
            return compressor.Wrap(bytes).ToArray();
        });

        _ = Parallel.For(
            0,
            16,
            i => writer.AddRaw($"Sounds/{15 - i:D2}.wav", [.. content], stored: false)
        );

        Assert.Equal(1, compressions);
        Assert.Equal((16, 15), (writer.Count, writer.Deduplicated));
        var path = Path.Combine(folder.Path, "Assets.zip");
        writer.Write(path);
        PackReader pack = new(path);
        Assert.Equal(["Sounds/00.wav", "bake.manifest", "textures.info"], pack.Entries.Keys);
        Assert.Equal(content, pack.Entries["Sounds/00.wav"].Content);
        Assert.Equal(16, pack.Manifest.Count);
    }

    [Fact]
    public void StoredAndCompressedEntriesWithTheSameContentAreBothKept()
    {
        using TempDirectory folder = new();
        AssetPackWriter writer = new();

        writer.AddRaw("Sounds/A.ogg", [1, 2, 3, 4], stored: true);
        writer.AddRaw("Sounds/B.wav", [1, 2, 3, 4], stored: false);

        var path = Path.Combine(folder.Path, "Assets.zip");
        writer.Write(path);
        PackReader pack = new(path);
        Assert.Equal(0, pack.Entries["Sounds/A.ogg"].Method);
        Assert.Equal(93, pack.Entries["Sounds/B.wav"].Method);
    }
}
