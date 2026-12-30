// ScribeRoundTrip.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

namespace ilyvion.TestKit;

/// <summary>
/// Drives a real Scribe save/load cycle in memory, via ilyvion.Laboratory's CustomStream Scribe
/// helpers, so no on-disk save file is needed. Only compiled into projects that use
/// ilyvion.Laboratory.
/// </summary>
internal static class ScribeRoundTrip
{
    /// <summary>
    /// A <see cref="Stream"/> wrapper whose dispose is a no-op, so the wrapped stream survives
    /// Scribe closing the stream it was handed and can still be read afterwards.
    /// </summary>
    private sealed class NonClosingStream(Stream inner) : Stream
    {
        public override bool CanRead => inner.CanRead;
        public override bool CanSeek => inner.CanSeek;
        public override bool CanWrite => inner.CanWrite;
        public override long Length => inner.Length;

        public override long Position
        {
            get => inner.Position;
            set => inner.Position = value;
        }

        public override void Flush() => inner.Flush();

        public override int Read(byte[] buffer, int offset, int count) =>
            inner.Read(buffer, offset, count);

        public override long Seek(long offset, SeekOrigin origin) => inner.Seek(offset, origin);

        public override void SetLength(long value) => inner.SetLength(value);

        public override void Write(byte[] buffer, int offset, int count) =>
            inner.Write(buffer, offset, count);
    }

    /// <summary>
    /// Saves <paramref name="saveTarget"/> and loads the result into <paramref name="loadTarget"/>,
    /// running <paramref name="beforeLoad"/> in between.
    /// </summary>
    internal static void Run(
        IExposable saveTarget,
        IExposable loadTarget,
        Action? beforeLoad = null
    )
    {
        var xml = Save(saveTarget);
        beforeLoad?.Invoke();
        Load(xml, loadTarget);
    }

    /// <summary>Saves <paramref name="saveTarget"/> and returns the XML document.</summary>
    internal static string Save(IExposable saveTarget)
    {
        using var memory = new MemoryStream();
        using (var nonClosing = new NonClosingStream(memory))
        {
            CustomStreamScribeSaver.InitSaving(nonClosing, "root");
            try
            {
                saveTarget.ExposeData();
                Scribe.saver.FinalizeSaving();
            }
            finally
            {
                StopScribe();
            }
        }
        return System.Text.Encoding.UTF8.GetString(memory.ToArray());
    }

    /// <summary>
    /// Loads <paramref name="xml"/>, a whole document as returned by <see cref="Save"/> or written
    /// by hand, into <paramref name="loadTarget"/>. Like a deep-scribed object in a real save,
    /// <paramref name="loadTarget"/> is exposed again in the ResolvingCrossRefs and PostLoadInit
    /// passes.
    /// </summary>
    internal static void Load(string xml, IExposable loadTarget)
    {
        using (var memory = new MemoryStream(System.Text.Encoding.UTF8.GetBytes(xml)))
        using (var reader = new StreamReader(memory))
        {
            CustomStreamReaderScribeLoader.InitLoading(reader);
        }
        try
        {
            Scribe.loader.curParent = loadTarget;
            loadTarget.ExposeData();
            Scribe.loader.crossRefs.RegisterForCrossRefResolve(loadTarget);
            Scribe.loader.initer.RegisterForPostLoadInit(loadTarget);
            Scribe.loader.FinalizeLoading();
        }
        finally
        {
            StopScribe();
        }
    }

    private static void StopScribe()
    {
        if (Scribe.mode != LoadSaveMode.Inactive)
        {
            Scribe.ForceStop();
        }
    }
}
