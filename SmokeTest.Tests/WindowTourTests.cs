// WindowTourTests.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

namespace SmokeTest.Tests;

public class WindowTourTests
{
    private const int FramesEach = 3;

    private readonly List<string> open = ["already open"];
    private readonly List<string> log = [];
    private readonly List<string> errors = [];

    private WindowTour<string> Tour(params (string Name, Action Open)[] stops) =>
        new(
            stops.Select(stop => KeyValuePair.Create(stop.Name, stop.Open)),
            FramesEach,
            () => open,
            window =>
            {
                _ = open.Remove(window);
                if (window == "fails to close")
                {
                    throw new InvalidOperationException("close problem");
                }
            },
            log.Add,
            errors.Add
        );

    // The windows that are open after each frame of the whole tour, without the one from before it.
    private List<string> Run(WindowTour<string> tour)
    {
        List<string> frames = [];
        while (tour.NextFrame())
        {
            Assert.True(frames.Count < 100, "The tour doesn't end");
            frames.Add(string.Join("+", open.Skip(1)));
        }
        return frames;
    }

    [Fact]
    public void ShowsEachWindowAloneForItsFrames()
    {
        var frames = Run(Tour(("a", () => open.Add("A")), ("b", () => open.Add("B"))));

        Assert.Equal(["A", "A", "A", "", "B", "B", "B", ""], frames);
        Assert.Equal(["Opened a", "Opened b"], log);
        Assert.Empty(errors);
        Assert.Equal(["already open"], open);
    }

    [Fact]
    public void AFailedOpeningIsReportedAndTheRestStillOpen()
    {
        var frames = Run(
            Tour(
                (
                    "bad",
                    () =>
                    {
                        open.Add("half open");
                        throw new InvalidOperationException("open problem");
                    }
                ),
                ("good", () => open.Add("G"))
            )
        );

        var error = Assert.Single(errors);
        Assert.StartsWith("Opening bad failed: ", error, StringComparison.Ordinal);
        Assert.Contains("open problem", error, StringComparison.Ordinal);
        Assert.Equal(["Opened good"], log);
        Assert.Equal("G", frames[^2]);
        Assert.Equal(["already open"], open);
    }

    [Fact]
    public void AFailedClosingIsReportedAndTheOtherWindowsStillClose()
    {
        _ = Run(Tour(("bad", () => open.AddRange(["fails to close", "opened by the first"]))));

        var error = Assert.Single(errors);
        Assert.StartsWith("Closing bad failed: ", error, StringComparison.Ordinal);
        Assert.Contains("close problem", error, StringComparison.Ordinal);
        Assert.Equal(["already open"], open);
    }

    [Fact]
    public void SaysWhenNoWindowOpened()
    {
        _ = Run(Tour(("nothing", () => { })));

        Assert.Equal(["No window opened for nothing"], log);
        Assert.Empty(errors);
    }

    [Fact]
    public void WithNothingToOpenItEndsAtOnce() => Assert.False(Tour().NextFrame());
}
