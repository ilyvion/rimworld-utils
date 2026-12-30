// Ui.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

namespace LoreSamples.Ui.LetterWithButtons
{
    // sample: ui.md: For a letter with buttons of its own #1

    static class Sample
    {
        static void Run(Thing thing, int id)
        {
            // sample: ui.md: For a letter with buttons of its own #2
        }
    }
}

namespace LoreSamples.Ui.WindowToScreen
{
    static class Sample
    {
        // sample: ui.md: Convert a rect from a window to screen GUI space
    }
}

namespace LoreSamples.Ui.DialogOption
{
    // sample: ui.md: DiaOption's GUI method is `OptOnGUI`
}

namespace LoreSamples.Ui.SavedState
{
    public class MyDef : Def { }

    // sample: ui.md: Keep a mod's saved state in a `GameComponent`
}

namespace LoreSamples.Ui.CatchInPostfix
{
    class GameComponent_X
    {
        public static GameComponent_X? Instance => null;

        public void StartNextProject() { }
    }

    // sample: ui.md: Catch and log exceptions in a postfix
}

#if USE_LABORATORY
namespace LoreSamples.Ui.PanelContent
{
    using ilyvion.Laboratory.UI;

    static class Sample
    {
        static void Run(Rect body, float portraitSize, float nameHeight, float gap)
        {
            // sample: ui.md: For panel content of variable height
        }
    }
}
#endif

namespace LoreSamples.Ui.MenuOption
{
    using Verse.AI;
    using static StandIns;

    static class StandIns
    {
        public static bool AppliesTo(Thing thing) => true;
    }

    static class MyDefOf
    {
        public static JobDef MyJob = null!;
    }

    // sample: ui.md: add right-click options with a `FloatMenuOptionProvider`
}

namespace LoreSamples.Ui.MeasureTiny
{
    static class Sample
    {
        static void Run(string label)
        {
            // sample: ui.md: Measure the height of `GameFont.Tiny` text
        }
    }
}

namespace LoreSamples.Ui.LabelHeight
{
    static class Sample
    {
        static void Run(string label, float x, float y, float rectWidth)
        {
            // sample: ui.md: Size a label that can wrap with `Text.CalcHeight`
        }
    }
}

namespace LoreSamples.Ui.WorldToGui
{
    static class Sample
    {
        static void Run(Camera camera, Vector3 worldPosition)
        {
            // sample: ui.md: Convert `Camera.WorldToScreenPoint` to GUI space
        }
    }
}

namespace LoreSamples.Ui.Gradient
{
    static class Sample
    {
        static void Run(Texture2D texture, int height, float bottomAlpha, float topAlpha)
        {
            // sample: ui.md: In a texture drawn with IMGUI, row 0 is at the bottom
        }
    }
}

namespace LoreSamples.Ui.DrawOverWindow
{
    class MyTargetWindow : Window
    {
        public override void DoWindowContents(Rect inRect) { }
    }

    static class MyDrawer
    {
        public static Rect ScreenRect(MyTargetWindow window) => window.windowRect;

        public static void Draw(Rect rect) { }
    }

    // sample: ui.md: To draw over a window, use an `ImmediateWindow`
}

namespace LoreSamples.Ui.MalformedQuest
{
    static class Sample
    {
        // sample: ui.md: Skip quests whose text wasn't generated
    }
}

namespace LoreSamples.Ui.SliderRect
{
    static class Sample
    {
        // sample: ui.md: `Widgets.HorizontalSlider` moves its `rect` #1

        static void Vanilla(Rect rect, bool middleAlignment, string label)
        {
            // sample: ui.md: `Widgets.HorizontalSlider` moves its `rect` #2
        }
    }
}

namespace LoreSamples.Ui.WorkTagLabels
{
    static class Sample
    {
        static void Run(WorkTags disabled)
        {
            // sample: ui.md: `WorkTags.LabelTranslated()` takes a single flag
        }
    }
}

namespace LoreSamples.Ui.TimeAssignmentButton
{
    static class Sample
    {
        static void Prefix(Rect rect)
        {
            // sample: ui.md: `TimeAssignmentSelector` draws one row of buttons
        }
    }
}
