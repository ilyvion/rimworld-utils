// DroppedDefs.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using System;
using System.Collections.Generic;
using System.Linq;
using System.Xml;

namespace SmokeTest;

/// <summary>
/// Finds the defs that the game leaves out without logging anything: before 1.6, it does that when no
/// def class has the name of the def's element.
/// </summary>
internal static class DroppedDefs
{
    /// <summary>Describes each such def in a def file, skipping the defs that aren't meant to load.</summary>
    /// <param name="document">The def file.</param>
    /// <param name="isDefClass">Whether the game finds a def class by this name.</param>
    /// <param name="isActive">Whether the mod with this package ID, in any case, is active.</param>
    public static IEnumerable<string> Find(
        XmlDocument document,
        Func<string, bool> isDefClass,
        Func<string, bool> isActive
    ) =>
        from def in document.DocumentElement?.ChildNodes.OfType<XmlElement>() ?? []
        where !IsAbstract(def) && RequiredModsAreActive(def, isActive) && !isDefClass(def.Name)
        select $"{def.Name} {def["defName"]?.InnerText.Trim() ?? "without a defName"}";

    private static bool IsAbstract(XmlElement def) =>
        def.GetAttribute("Abstract").Equals("true", StringComparison.OrdinalIgnoreCase);

    // 1.3 doesn't know MayRequireAnyOf, but a def that has it isn't meant to load without those mods.
    private static bool RequiredModsAreActive(XmlElement def, Func<string, bool> isActive) =>
        (!def.HasAttribute("MayRequire") || PackageIds(def, "MayRequire").All(isActive))
        && (
            !def.HasAttribute("MayRequireAnyOf") || PackageIds(def, "MayRequireAnyOf").Any(isActive)
        );

    private static IEnumerable<string> PackageIds(XmlElement def, string attribute) =>
        def.GetAttribute(attribute).Split(',').Select(id => id.Trim());
}
