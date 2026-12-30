// DroppedDefsTests.cs
// Copyright (c) 2026 Alexander Krivács Schrøder

using System.Xml;

namespace SmokeTest.Tests;

public class DroppedDefsTests
{
    private static readonly string[] DefClasses = ["ThingDef", "My.KnownDef"];
    private static readonly string[] ActiveMods = ["ludeon.rimworld", "test.active"];

    private static string[] Find(string defs)
    {
        XmlDocument document = new();
        document.LoadXml($"<Defs>{defs}</Defs>");
        return
        [
            .. DroppedDefs.Find(
                document,
                DefClasses.Contains,
                id => ActiveMods.Contains(id, StringComparer.OrdinalIgnoreCase)
            ),
        ];
    }

    [Fact]
    public void ReportsEachDefWithoutAClass()
    {
        var found = Find(
            """
            <ThingDef><defName>Thing</defName></ThingDef>
            <My.MissingDef><defName> First </defName></My.MissingDef>
            <My.KnownDef><defName>Known</defName></My.KnownDef>
            <My.MissingDef><defName>Second</defName></My.MissingDef>
            <My.OtherDef><label>x</label></My.OtherDef>
            """
        );

        Assert.Equal(
            ["My.MissingDef First", "My.MissingDef Second", "My.OtherDef without a defName"],
            found
        );
    }

    [Fact]
    public void IgnoresCommentsAndElementsInsideDefs() =>
        Assert.Empty(Find("<!-- x --><ThingDef><My.MissingDef>1</My.MissingDef></ThingDef>"));

    [Theory]
    [InlineData("Abstract='True'", false)]
    [InlineData("Abstract='true'", false)]
    [InlineData("Abstract='False'", true)]
    [InlineData("MayRequire='Test.Active'", true)]
    [InlineData("MayRequire='test.other'", false)]
    [InlineData("MayRequire='Test.Active, Ludeon.RimWorld'", true)]
    [InlineData("MayRequire='test.active,test.other'", false)]
    [InlineData("MayRequireAnyOf='test.other,Test.Active'", true)]
    [InlineData("MayRequireAnyOf='test.other,test.another'", false)]
    [InlineData("MayRequire='test.other' MayRequireAnyOf='test.active'", false)]
    public void ReportsOnlyDefsThatAreMeantToLoad(string attributes, bool reported) =>
        Assert.Equal(reported, Find($"<My.MissingDef {attributes} />").Length == 1);

    [Fact]
    public void AFileWithoutContentHasNoDefs() =>
        Assert.Empty(DroppedDefs.Find(new XmlDocument(), _ => false, _ => true));
}
