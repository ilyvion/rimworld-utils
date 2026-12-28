// Decompiled from RimWorld 1.7's Waylith.dll (Waylith.Graphics.Textures.BlockCompression.Bc7StreamSplit) and modified.
// See NOTICE.md in this folder.

using System;
using System.Buffers.Binary;
using System.Numerics;
using System.Runtime.CompilerServices;

namespace AssetPackBaker.Waylith;

internal static class Bc7StreamSplit
{
    private const int Raw = 8;

    private const int Opaque6 = 9;

    private const int Opaque5 = 10;

    internal const int Commands = 11;

    private static ReadOnlySpan<byte> Order => new byte[11] { 9, 6, 10, 5, 1, 3, 4, 0, 2, 7, 8 };

    private static ReadOnlySpan<byte> EndpointBytes =>
        new byte[11] { 8, 8, 8, 8, 8, 9, 9, 8, 8, 6, 7 };

    private static ReadOnlySpan<byte> IndexBytes =>
        new byte[11] { 8, 8, 8, 8, 8, 8, 8, 8, 8, 8, 4 };

    public static int SplitLength(ReadOnlySpan<byte> blocks)
    {
        int num = 0;
        for (int i = 0; i < blocks.Length; i += 16)
        {
            int index = Command(
                BinaryPrimitives.ReadUInt64LittleEndian(blocks.Slice(i)),
                BinaryPrimitives.ReadUInt64LittleEndian(blocks.Slice(i + 8))
            );
            num += 1 + EndpointBytes[index] + IndexBytes[index];
        }
        return num;
    }

    public static void Split(ReadOnlySpan<byte> blocks, Span<byte> split)
    {
        int num = blocks.Length / 16;
        Span<byte> span = split.Slice(0, num);
        Span<int> span2 = stackalloc int[11];
        for (int i = 0; i < num; i++)
        {
            int num2 = Command(
                BinaryPrimitives.ReadUInt64LittleEndian(blocks.Slice(i * 16)),
                BinaryPrimitives.ReadUInt64LittleEndian(blocks.Slice(i * 16 + 8))
            );
            span[i] = (byte)num2;
            span2[num2]++;
        }
        Span<int> endpointAt = stackalloc int[11];
        Span<int> indexAt = stackalloc int[11];
        Layout(num, span2, endpointAt, indexAt);
        for (int j = 0; j < num; j++)
        {
            ulong low = BinaryPrimitives.ReadUInt64LittleEndian(blocks.Slice(j * 16));
            ulong high = BinaryPrimitives.ReadUInt64LittleEndian(blocks.Slice(j * 16 + 8));
            byte b = span[j];
            Span<byte> e = split.Slice(endpointAt[b], EndpointBytes[b]);
            Span<byte> x = split.Slice(indexAt[b], IndexBytes[b]);
            endpointAt[b] += e.Length;
            indexAt[b] += x.Length;
            WriteRecords(b, low, high, e, x);
        }
    }

    internal static int Records(
        ulong low,
        ulong high,
        Span<byte> endpoints,
        Span<byte> indices,
        out int endpointLength,
        out int indexLength
    )
    {
        int num = Command(low, high);
        endpointLength = EndpointBytes[num];
        indexLength = IndexBytes[num];
        WriteRecords(num, low, high, endpoints, indices);
        return num;
    }

    private static void WriteRecords(int command, ulong low, ulong high, Span<byte> e, Span<byte> x)
    {
        switch (command)
        {
            case 6:
                SplitRgb(low, 7, e);
                e[6] = (byte)((low >> 49) & 0x7F);
                e[7] = (byte)((low >> 56) & 0x7F);
                e[8] = (byte)(low >> 63);
                BinaryPrimitives.WriteUInt64LittleEndian(x, high);
                break;
            case 9:
                SplitRgb(low, 7, e);
                BinaryPrimitives.WriteUInt64LittleEndian(x, high);
                break;
            case 5:
                e[0] = (byte)((low >> 6) & 3);
                SplitRgb(low, 8, e.Slice(1));
                e[7] = (byte)(low >> 50);
                e[8] = (byte)((low >> 58) | (high << 6));
                BinaryPrimitives.WriteUInt32LittleEndian(
                    x,
                    Pad((uint)((int)(high >> 2) & 0x7FFFFFFF))
                );
                BinaryPrimitives.WriteUInt32LittleEndian(x.Slice(4), Pad((uint)(high >> 33)));
                break;
            case 10:
                SplitRgb(low, 8, e);
                e[6] = (byte)((low >> 58) | (high << 6));
                BinaryPrimitives.WriteUInt32LittleEndian(
                    x,
                    Pad((uint)((int)(high >> 2) & 0x7FFFFFFF))
                );
                break;
            default:
                BinaryPrimitives.WriteUInt64LittleEndian(e, low);
                BinaryPrimitives.WriteUInt64LittleEndian(x, high);
                break;
        }
    }

    private static int Layout(
        int count,
        ReadOnlySpan<int> perCommand,
        Span<int> endpointAt,
        Span<int> indexAt
    )
    {
        int num = count;
        ReadOnlySpan<byte> order = Order;
        for (int i = 0; i < order.Length; i++)
        {
            byte index = order[i];
            endpointAt[index] = num;
            num += perCommand[index] * EndpointBytes[index];
        }
        ReadOnlySpan<byte> order2 = Order;
        for (int i = 0; i < order2.Length; i++)
        {
            byte index2 = order2[i];
            indexAt[index2] = num;
            num += perCommand[index2] * IndexBytes[index2];
        }
        return num;
    }

    public static bool TryJoin(ReadOnlySpan<byte> split, Span<byte> blocks)
    {
        int num = blocks.Length / 16;
        if (split.Length < num)
        {
            return false;
        }
        ReadOnlySpan<byte> readOnlySpan = split.Slice(0, num);
        Span<int> span = stackalloc int[11];
        ReadOnlySpan<byte> readOnlySpan2 = readOnlySpan;
        for (int i = 0; i < readOnlySpan2.Length; i++)
        {
            byte b = readOnlySpan2[i];
            if (b >= 11)
            {
                return false;
            }
            span[b]++;
        }
        Span<int> endpointAt = stackalloc int[11];
        Span<int> indexAt = stackalloc int[11];
        if (Layout(num, span, endpointAt, indexAt) != split.Length)
        {
            return false;
        }
        for (int j = 0; j < num; j++)
        {
            byte b2 = readOnlySpan[j];
            ReadOnlySpan<byte> readOnlySpan3 = split.Slice(endpointAt[b2], EndpointBytes[b2]);
            ReadOnlySpan<byte> source = split.Slice(indexAt[b2], IndexBytes[b2]);
            endpointAt[b2] += readOnlySpan3.Length;
            indexAt[b2] += source.Length;
            ulong value;
            ulong value2;
            switch (b2)
            {
                case 6:
                    value =
                        0x40
                        | JoinRgb(readOnlySpan3, 7)
                        | ((ulong)readOnlySpan3[6] << 49)
                        | ((ulong)readOnlySpan3[7] << 56)
                        | ((ulong)readOnlySpan3[8] << 63);
                    value2 = BinaryPrimitives.ReadUInt64LittleEndian(source);
                    break;
                case 9:
                    value = 0x40 | JoinRgb(readOnlySpan3, 7) | 0xFFFE000000000000uL;
                    value2 = BinaryPrimitives.ReadUInt64LittleEndian(source);
                    break;
                case 5:
                    value =
                        0x20
                        | ((ulong)readOnlySpan3[0] << 6)
                        | JoinRgb(readOnlySpan3.Slice(1), 8)
                        | ((ulong)readOnlySpan3[7] << 50)
                        | ((ulong)readOnlySpan3[8] << 58);
                    value2 =
                        ((ulong)readOnlySpan3[8] >> 6)
                        | ((ulong)Unpad(BinaryPrimitives.ReadUInt32LittleEndian(source)) << 2)
                        | (
                            (ulong)Unpad(BinaryPrimitives.ReadUInt32LittleEndian(source.Slice(4)))
                            << 33
                        );
                    break;
                case 10:
                    value =
                        0x20
                        | JoinRgb(readOnlySpan3, 8)
                        | 0x3FC000000000000L
                        | ((ulong)readOnlySpan3[6] << 58);
                    value2 =
                        ((ulong)readOnlySpan3[6] >> 6)
                        | ((ulong)Unpad(BinaryPrimitives.ReadUInt32LittleEndian(source)) << 2);
                    break;
                default:
                    value = BinaryPrimitives.ReadUInt64LittleEndian(readOnlySpan3);
                    value2 = BinaryPrimitives.ReadUInt64LittleEndian(source);
                    break;
            }
            BinaryPrimitives.WriteUInt64LittleEndian(blocks.Slice(j * 16), value);
            BinaryPrimitives.WriteUInt64LittleEndian(blocks.Slice(j * 16 + 8), value2);
        }
        return true;
    }

    private static int Command(ulong low, ulong high)
    {
        if ((low & 0xFF) == 0L)
        {
            return 8;
        }
        int num = BitOperations.TrailingZeroCount(low);
        if (num == 6 && low >> 49 == 32767)
        {
            return 9;
        }
        if (num == 5 && ((low >> 6) & 3) == 0L && ((low >> 50) & 0xFF) == 255 && high >> 33 == 0L)
        {
            return 10;
        }
        return num;
    }

    private static void SplitRgb(ulong low, int position, Span<byte> e)
    {
        ulong num = low >> position;
        int num2 = (int)(num & 0x7F);
        int num3 = (int)((num >> 7) & 0x7F);
        int num4 = (int)((num >> 14) & 0x7F);
        int num5 = (int)((num >> 21) & 0x7F);
        int num6 = (int)((num >> 28) & 0x7F);
        int num7 = (int)((num >> 35) & 0x7F);
        e[0] = (byte)((num2 - num4) & 0x7F);
        e[1] = (byte)((num3 - num5) & 0x7F);
        e[2] = (byte)num4;
        e[3] = (byte)((num5 - num4) & 0x7F);
        e[4] = (byte)((num6 - num4) & 0x7F);
        e[5] = (byte)((num7 - num5) & 0x7F);
    }

    private static ulong JoinRgb(ReadOnlySpan<byte> e, int position)
    {
        int num = e[2];
        int num2 = (e[3] + num) & 0x7F;
        InlineArray6<int> buffer = default;
        buffer[0] = (e[0] + num) & 0x7F;
        buffer[1] = (e[1] + num2) & 0x7F;
        buffer[2] = num;
        buffer[3] = num2;
        buffer[4] = (e[4] + num) & 0x7F;
        buffer[5] = (e[5] + num2) & 0x7F;
        ReadOnlySpan<int> readOnlySpan = buffer;
        ulong num3 = 0uL;
        for (int i = 0; i < 6; i++)
        {
            num3 |= (ulong)((long)readOnlySpan[i] << position + 7 * i);
        }
        return num3;
    }

    private static uint Pad(uint indices)
    {
        return (indices & 1) | ((indices & 0xFFFFFFFEu) << 1);
    }

    private static uint Unpad(uint padded)
    {
        return (padded & 1) | ((padded >> 1) & 0x7FFFFFFE);
    }
}
