// DdsWriter.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using System.Buffers.Binary;
using AssetPackBaker.Waylith;

namespace AssetPackBaker;

internal enum TextureFormat
{
    Rgba32 = 4,
    Bc7 = 25,
    Bc4 = 26,
}

internal enum DdsAlphaMode : uint
{
    Straight = 1,
    Opaque = 3,
}

/// <summary>
/// Writes the DX10-header DDS files RimWorld reads from asset packs. The game keeps the
/// channel swizzle to sample a texture with in the first reserved header field.
/// </summary>
internal static class DdsWriter
{
    public const int HeaderLength = 148;

    private const uint Magic = 0x20534444; // "DDS "
    private const uint HeaderSize = 124;
    private const uint HeaderFlags = 0x000A1007; // caps, height, width, pixel format, mip count, linear size
    private const uint PixelFormatSize = 32;
    private const uint PixelFormatFourCc = 0x4;
    private const uint FourCcDx10 = 0x30315844; // "DX10"
    private const uint Caps = 0x00401008; // complex, texture, mip map
    private const uint ResourceDimensionTexture2D = 3;

    public static byte[] Write(
        int width,
        int height,
        TextureFormat format,
        byte[][] levels,
        DdsAlphaMode alphaMode,
        int swizzle
    )
    {
        var data = new byte[HeaderLength + levels.Sum(level => level.Length)];
        var header = data.AsSpan(0, HeaderLength);
        BinaryPrimitives.WriteUInt32LittleEndian(header, Magic);
        BinaryPrimitives.WriteUInt32LittleEndian(header[4..], HeaderSize);
        BinaryPrimitives.WriteUInt32LittleEndian(header[8..], HeaderFlags);
        BinaryPrimitives.WriteInt32LittleEndian(header[12..], height);
        BinaryPrimitives.WriteInt32LittleEndian(header[16..], width);
        BinaryPrimitives.WriteInt32LittleEndian(header[20..], LevelLength(width, height, format));
        BinaryPrimitives.WriteInt32LittleEndian(header[28..], levels.Length);
        BinaryPrimitives.WriteInt32LittleEndian(header[32..], swizzle);
        BinaryPrimitives.WriteUInt32LittleEndian(header[76..], PixelFormatSize);
        BinaryPrimitives.WriteUInt32LittleEndian(header[80..], PixelFormatFourCc);
        BinaryPrimitives.WriteUInt32LittleEndian(header[84..], FourCcDx10);
        BinaryPrimitives.WriteUInt32LittleEndian(header[108..], Caps);
        BinaryPrimitives.WriteUInt32LittleEndian(header[128..], DxgiFormat(format));
        BinaryPrimitives.WriteUInt32LittleEndian(header[132..], ResourceDimensionTexture2D);
        BinaryPrimitives.WriteUInt32LittleEndian(header[140..], 1); // array size
        BinaryPrimitives.WriteUInt32LittleEndian(header[144..], (uint)alphaMode);

        var offset = HeaderLength;
        foreach (var level in levels)
        {
            level.CopyTo(data, offset);
            offset += level.Length;
        }
        return data;
    }

    /// <summary>
    /// Rearranges a block-compressed DDS file so that Zstandard compresses it better: the header
    /// is followed by the blocks of all levels, taken apart into streams of similar fields. The
    /// game puts the blocks together again when it reads the entry.
    /// </summary>
    public static byte[] Split(ReadOnlySpan<byte> dds, TextureFormat format)
    {
        var blocks = dds[HeaderLength..];
        var split = new byte[
            HeaderLength
                + (format == TextureFormat.Bc7 ? Bc7StreamSplit.SplitLength(blocks) : blocks.Length)
        ];
        if (format == TextureFormat.Bc7)
        {
            Bc7StreamSplit.Split(blocks, split.AsSpan(HeaderLength));
        }
        else if (format == TextureFormat.Bc4)
        {
            SplitBc4(blocks, split.AsSpan(HeaderLength));
        }
        else
        {
            throw new ArgumentOutOfRangeException(nameof(format));
        }
        dds[..HeaderLength].CopyTo(split);
        return split;
    }

    /// <summary>Puts the endpoints of all blocks before the selectors of all blocks.</summary>
    private static void SplitBc4(ReadOnlySpan<byte> blocks, Span<byte> split)
    {
        const int BlockLength = 8;
        const int EndpointsLength = 2;
        const int SelectorsLength = BlockLength - EndpointsLength;
        var count = blocks.Length / BlockLength;
        var endpoints = split[..(count * EndpointsLength)];
        var selectors = split[(count * EndpointsLength)..];
        for (var i = 0; i < count; i++)
        {
            var block = blocks.Slice(i * BlockLength, BlockLength);
            block[..EndpointsLength].CopyTo(endpoints[(i * EndpointsLength)..]);
            block[EndpointsLength..].CopyTo(selectors[(i * SelectorsLength)..]);
        }
    }

    public static int LevelLength(int width, int height, TextureFormat format) =>
        format switch
        {
            TextureFormat.Rgba32 => width * height * 4,
            TextureFormat.Bc4 => (width + 3) / 4 * ((height + 3) / 4) * 8,
            TextureFormat.Bc7 => (width + 3) / 4 * ((height + 3) / 4) * 16,
            _ => throw new ArgumentOutOfRangeException(nameof(format)),
        };

    private static uint DxgiFormat(TextureFormat format) =>
        format switch
        {
            TextureFormat.Rgba32 => 28, // R8G8B8A8_UNORM
            TextureFormat.Bc4 => 80, // BC4_UNORM
            TextureFormat.Bc7 => 98, // BC7_UNORM
            _ => throw new ArgumentOutOfRangeException(nameof(format)),
        };
}
