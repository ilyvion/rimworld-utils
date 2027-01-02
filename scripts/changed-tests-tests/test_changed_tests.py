#!/usr/bin/env python3
"""Tests which fixtures changed_tests.py chooses for the changes in a throwaway mod, and what it says it can't tell.

Usage: scripts/changed-tests-tests/test_changed_tests.py
"""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "changed_tests.py"

MODS_CONFIG = "<ModsConfigData><activeMods><li>test.mod</li><li>other.active</li></activeMods></ModsConfigData>"


def fixture(name, body, attributes=""):
    return f"namespace Mod.Tests;\n{attributes}[TestFixture(TestType.MainMenu)]\ninternal sealed class {name} {{ {body} }}\n"


FILES = {
    "About/About.xml": "<ModMetaData />",
    "Source/Mod/Diode.cs": """using Verse;
namespace Mod;
/// <summary>A diode.</summary>
public class Diode : ThingComp
{
    private int watts = 5;
    public int Flow(int a) { return Limit(a) + watts; }
    private static int Limit(int a) => a > 3 ? 3 : a;
    public override void ExposeData() { Scribe_Values.Look(ref watts, "watts"); }
    public string Describe() => $"{Flow(2)} W";
    public void Unnamed() { }
}
""",
    "Source/Mod/Grid.cs": "class Grid { int Total(Diode d) => d.Describe().Length; int Size() => 1; }",
    "Source/Mod/Hidden.cs": "class Hidden { void Nobody() { } }",
    "Source/Mod/Pure.cs": "static class Pure { public static int Twice(this int a) => a * 2; }",
    "Source/Mod/Patch.cs": """[HarmonyPatch(typeof(PowerNet), nameof(PowerNet.PowerNetTick))]
static class PowerNet_PowerNetTick { static void Postfix() { } }
""",
    "Source/Mod.Tests/FlowTests.cs": fixture("FlowTests", "void A() { new Diode().Flow(1); }"),
    "Source/Mod.Tests/SavingTests.cs": fixture("SavingTests", "void A() { ScribeRoundTrip.Run(new Diode()); }"),
    "Source/Mod.Tests/GridTests.cs": fixture("GridTests", "void A() { new Grid().Total(null); }"),
    "Source/Mod.Tests/SceneTests.cs": fixture("SceneTests", "void A() { using var s = new Scene(); s.Measure(); }"),
    "Source/Mod.Tests/OtherSceneTests.cs": fixture("OtherSceneTests", "void A() { using var s = new Scene(); }"),
    "Source/Mod.Tests/Scene.cs": """class Scene
{
    public Scene() { Grid.Size(); }
    public int Measure() => new Grid().Size();
}
""",
    "Source/Mod.Tests/NetTests.cs": fixture("NetTests", "void A() { PowerNet net = Make(); net.PowerNetTick(); }"),
    "Source/Mod.Tests/DefTests.cs": fixture("DefTests", 'void A() { Get("Mod_Diode"); Get("Mod.NewKey"); }'),
    "Source/Mod.Tests/PlainTests.cs": fixture("PlainTests", 'void A() { /* Flow of a Diode */ Log("a Diode and Flow"); }'),
    "Source/Mod.UnitTests/PureTests.cs": "public class PureTests { [Fact] public void A() => 1.Twice(); }",
    "Source/Mod/Text.cs": "class Text { string Ask() => LanguageData.Dialog.Question; }",
    "Source/Mod.Tests/TextTests.cs": fixture("TextTests", "void A() { new Text().Ask(); }"),
    "Common/Defs/Things.xml": "<Defs><ThingDef><defName>Mod_Diode</defName><label>diode</label></ThingDef>"
    "<ThingDef><defName>Mod_Wall</defName></ThingDef></Defs>",
    "Common/Languages/English/Keyed/Mod.xml": "<LanguageData><Mod.Key>Old text</Mod.Key></LanguageData>",
}


class ChangedTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="changed-tests.")
        self.addCleanup(temp.cleanup)
        self.mod = Path(temp.name) / "Mod"
        self.mods_config = Path(temp.name) / "ModsConfig.xml"
        self.mods_config.write_text(MODS_CONFIG, encoding="utf-8")
        self.add(FILES)
        self.git("init", "-q")
        self.commit()

    def add(self, files):
        for name, text in files.items():
            file = self.mod / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(text, encoding="utf-8")

    def git(self, *args):
        identity = ("-c", "user.name=Test", "-c", "user.email=test@example.com")
        subprocess.run(["git", "-C", str(self.mod), *identity, *args], check=True, capture_output=True)

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-q", "--no-gpg-sign", "-m", "Change")

    def replace(self, name, old, new):
        text = (self.mod / name).read_text(encoding="utf-8")
        self.assertIn(old, text)
        (self.mod / name).write_text(text.replace(old, new), encoding="utf-8")

    def choose(self, *args, code=0):
        """Returns the fixtures in the filter expression, and the whole output."""
        result = subprocess.run(
            [sys.executable, str(SCRIPT), str(self.mod), "--mods-config", str(self.mods_config), *args],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        expression = result.stdout.rpartition("Filter: ")[2].strip() if code == 0 else ""
        return [term.removeprefix("class == ") for term in expression.split(" || ") if term], (
            result.stdout + result.stderr
        )

    def test_a_changed_member_gets_the_fixtures_that_name_it(self):
        self.replace("Source/Mod/Diode.cs", "+ watts", "- watts")
        fixtures, output = self.choose()
        self.assertEqual(fixtures, ["FlowTests"])
        self.assertNotIn("Not sure", output)
        self.assertNotIn("NO TEST FOUND", output)

    def test_a_private_member_gets_the_fixtures_of_the_members_that_use_it(self):
        self.replace("Source/Mod/Diode.cs", "a > 3", "a > 4")
        self.assertEqual(self.choose()[0], ["FlowTests"])

    def test_a_member_that_no_fixture_names_gets_those_of_its_callers(self):
        self.replace("Source/Mod/Diode.cs", " W\"", " watts\"")
        fixtures, output = self.choose()
        self.assertEqual(fixtures, ["GridTests"])
        self.assertIn("Diode.Describe: no fixture names it", output)

    def test_a_member_that_nothing_uses_gets_the_fixtures_of_its_type(self):
        self.replace("Source/Mod/Diode.cs", "Unnamed() { }", "Unnamed() { Act(); }")
        fixtures, output = self.choose()
        self.assertEqual(fixtures, ["FlowTests", "SavingTests"])
        self.assertIn("only name its type", output)

    def test_a_member_whose_type_is_a_tuple_has_its_own_name(self):
        declarations = {
            "private static readonly ({0} Label, Action<int> Run)[] Steps = [];": "Steps",
            "internal required ({0} A, (int, int) B)? Steps {{ get; set; }}": "Steps",
            "private static partial ({0} A, int B) Steps() => default;": "Steps",
            "({0} A, int B) Steps;": "Steps",
            "private Table({0} a) {{ }}": None,
        }
        self.add({
            "Source/Mod.Tests/FillTests.cs": fixture("FillTests", "void A() { new Table().Fill(); }"),
            "Source/Mod.Tests/WordTests.cs": fixture(
                "WordTests", "private static readonly int a; internal required int B; static partial void C();"
            ),
        })
        for declaration, name in declarations.items():
            with self.subTest(declaration):
                text = f"class Table {{{{ {declaration} public void Fill() => Use(Steps); }}}}"
                self.add({"Source/Mod/Table.cs": text.format("int")})
                self.commit()
                self.add({"Source/Mod/Table.cs": text.format("string")})
                fixtures, output = self.choose()
                self.assertEqual(fixtures, ["FillTests"])
                self.assertIn(f"  Table.{name}\n" if name else "  Table\n", output)

    def test_each_field_of_a_declaration_with_several_is_a_member(self):
        declarations = {
            "private {0} First, Second;": ["First", "Second"],
            "private {0} First = 1, Second = 2;": ["First", "Second"],
            "private {0} First = Max(1, 2), Unused, Second;": ["First", "Unused", "Second"],
            "private {0} First = A < B, Second = C > D;": ["First", "Second"],
            "public event Action<{0}, int> First, Second;": ["First", "Second"],
            "private fixed {0} First[2], Second[3];": ["First", "Second"],
            # The commas in these initializers separate type arguments.
            "private {0} First = Make<(int, int), Second, Second[], int>(); int Second;": ["First"],
            "private {0} First = Make<List<int>, Second, int>(1, Second); int Second;": ["First"],
        }
        self.add({
            "Source/Mod.Tests/FirstTests.cs": fixture("FirstTests", "void A() { Use(new Table().First); }"),
            "Source/Mod.Tests/SecondTests.cs": fixture("SecondTests", "void A() { Use(new Table().Second); }"),
        })
        for declaration, names in declarations.items():
            with self.subTest(declaration):
                text = f"class Table {{{{ {declaration} }}}}"
                self.add({"Source/Mod/Table.cs": text.format("int")})
                self.commit()
                self.add({"Source/Mod/Table.cs": text.format("long")})
                fixtures, output = self.choose()
                self.assertEqual(fixtures, ["FirstTests", "SecondTests"] if "Second" in names else ["FirstTests"])
                for name in names:
                    self.assertIn(f"Table.{name}", output)

    def test_an_indexer_or_operator_counts_as_its_type(self):
        self.add({
            "Source/Mod.Tests/TableTests.cs": fixture("TableTests", "void A() { Use(new Table()[1]); }"),
            "Source/Mod.Tests/WordTests.cs": fixture("WordTests", "int a; Diode b; void A() { this.a = 1; }"),
        })
        for declaration in (
            "public int this[int i] => {0};",
            "public static implicit operator int(Table a) => {0};",
            "public static explicit operator Diode(Table a) => {0};",
            "public static bool operator <(Table a, Table b) => {0};",
        ):
            with self.subTest(declaration):
                text = f"class Table {{{{ {declaration} }}}}"
                self.add({"Source/Mod/Table.cs": text.format("x")})
                self.commit()
                self.add({"Source/Mod/Table.cs": text.format("y")})
                fixtures, output = self.choose()
                self.assertEqual(fixtures, ["TableTests"])
                self.assertIn("  Table\n", output)

    def test_saving_code_gets_the_fixtures_that_save_the_type(self):
        self.replace("Source/Mod/Diode.cs", '"watts"', '"power"')
        self.assertEqual(self.choose()[0], ["SavingTests"])

    def test_what_a_helper_does_for_a_fixture_counts_but_its_setup_does_not(self):
        self.replace("Source/Mod/Grid.cs", "Size() => 1", "Size() => 2")
        self.assertEqual(self.choose()[0], ["SceneTests"])

    def test_the_setup_of_a_helper_counts_when_nothing_else_names_the_change(self):
        self.add({"Source/Mod/Hidden.cs": "class Hidden { void Nobody() { Act(); } }"})
        self.replace("Source/Mod.Tests/Scene.cs", "Grid.Size();", "Hidden.Nobody();")
        self.commit()
        self.add({"Source/Mod/Hidden.cs": "class Hidden { void Nobody() { } }"})
        fixtures, output = self.choose()
        self.assertEqual(fixtures, ["OtherSceneTests", "SceneTests"])
        self.assertIn("setup or cleanup", output)

    def test_a_changed_helper_gets_the_fixtures_that_use_it(self):
        self.replace("Source/Mod.Tests/Scene.cs", "new Grid().Size();", "0;")
        self.assertEqual(self.choose()[0], ["SceneTests"])

    def test_a_changed_or_new_fixture_is_chosen(self):
        self.replace("Source/Mod.Tests/PlainTests.cs", "void A()", "void B()")
        self.add({"Source/Mod.Tests/NewTests.cs": fixture("NewTests", "")})
        self.assertEqual(self.choose()[0], ["NewTests", "PlainTests"])

    def test_comments_layout_and_moved_types_need_no_test(self):
        self.replace("Source/Mod/Diode.cs", "A diode.", "Another diode.")
        self.replace("Source/Mod/Diode.cs", "using Verse;", "using Verse;\nusing RimWorld;")
        self.replace("Source/Mod/Diode.cs", "=> a > 3", "=>\n        a > 3")
        (self.mod / "Source/Mod/Grid.cs").rename(self.mod / "Source/Mod/Moved.cs")
        (self.mod / "README.md").write_text("New", encoding="utf-8")
        _, output = self.choose(code=3)
        self.assertIn("0 of 9 fixtures", output)
        self.assertNotIn("NO TEST FOUND", output)

    def test_a_change_without_any_test_is_named(self):
        self.replace("Source/Mod/Hidden.cs", "{ } }", "{ Act(); } }")
        self.replace("Source/Mod/Diode.cs", "+ watts", "- watts")
        (self.mod / "Texture.png").write_bytes(b"\xff\x00")
        fixtures, output = self.choose()
        self.assertEqual(fixtures, ["FlowTests"])
        found = output.partition("NO TEST FOUND")[2]
        self.assertIn("Source/Mod/Hidden.cs: Hidden.Nobody", found)
        self.assertIn("Texture.png", found)
        self.assertNotIn("Diode", found)

    def test_an_assembly_attribute_is_named(self):
        self.replace("Source/Mod/Grid.cs", "class Grid", '[assembly: InternalsVisibleTo("X")]\nclass Grid')
        self.assertIn("Source/Mod/Grid.cs: code outside its types", self.choose(code=3)[1])

    def test_a_harmony_patch_gets_the_fixtures_that_name_its_target(self):
        self.replace("Source/Mod/Patch.cs", "Postfix() { }", "Postfix() { Act(); }")
        fixtures, output = self.choose()
        self.assertEqual(fixtures, ["NetTests"])
        self.assertIn("PowerNet_PowerNetTick: patches PowerNetTick, which the game can call", output)
        (self.mod / "Source/Mod/Patch.cs").unlink()
        self.assertEqual(self.choose()[0], ["NetTests"])

    def test_a_def_gets_the_fixtures_that_name_it(self):
        self.replace("Common/Defs/Things.xml", ">diode<", ">power diode<")
        fixtures, output = self.choose()
        self.assertEqual(fixtures, ["DefTests"])
        self.assertIn("without naming them", output)
        self.replace("Common/Defs/Things.xml", "Mod_Wall</defName>", "Mod_Wall</defName><label>wall</label>")
        self.assertIn("Common/Defs/Things.xml: Mod_Wall", self.choose()[1].partition("NO TEST FOUND")[2])

    def test_only_new_and_removed_translation_keys_count(self):
        keyed = "Common/Languages/English/Keyed/Mod.xml"
        self.replace(keyed, "Old text", "New text")
        self.assertNotIn("NO TEST FOUND", self.choose(code=3)[1])
        self.replace(keyed, "</LanguageData>", "<Mod.NewKey>Text</Mod.NewKey></LanguageData>")
        self.assertEqual(self.choose()[0], ["DefTests"])
        self.replace(keyed, "Mod.NewKey", "Mod.Dialog.Question")
        self.assertEqual(self.choose()[0], ["TextTests"])
        for language in ("German", "French"):
            self.add({f"Common/Languages/{language}/Keyed/Mod.xml": "<LanguageData><Mod.Unused>A</Mod.Unused></LanguageData>"})
        self.assertEqual(self.choose()[1].count("Mod.Unused"), 1)

    def test_a_broken_xml_file_is_named(self):
        (self.mod / "Common/Defs/Things.xml").write_text("<Defs>", encoding="utf-8")
        self.assertIn("Common/Defs/Things.xml: ", self.choose(code=3)[1].partition("NO TEST FOUND")[2])

    def test_unit_tests_are_named_but_not_in_the_filter(self):
        self.replace("Source/Mod/Pure.cs", "a * 2", "a + a")
        _, output = self.choose(code=3)
        self.assertIn("run scripts/run_unit_tests.sh:\n  PureTests", output)
        self.assertNotIn("NO TEST FOUND", output)

    def test_since_compares_with_another_commit(self):
        self.replace("Source/Mod/Diode.cs", "+ watts", "- watts")
        self.commit()
        self.choose(code=3)
        self.assertEqual(self.choose("--since", "HEAD~1")[0], ["FlowTests"])
        self.assertIn("Could not find out what changed since nowhere", self.choose("--since", "nowhere", code=2)[1])

    def test_a_given_filter_is_added_and_checked(self):
        self.replace("Source/Mod/Diode.cs", "+ watts", "- watts")
        given = "class == FlowTests || class == NetTests & method == A || class == Typo"
        _, output = self.choose("--filter", given)
        self.assertIn("nothing connects to the changes: NetTests\n", output)
        self.assertIn("aren't fixtures of this mod: Typo\n", output)
        self.assertTrue(output.endswith(f"Filter: ({given}) || class == FlowTests\n"), output)

    def test_a_given_filter_is_used_when_nothing_is_chosen(self):
        self.assertTrue(self.choose("--filter", "method == A")[1].endswith("\nFilter: method == A\n"))

    def test_fixtures_whose_mods_are_not_active_are_left_out(self):
        body = "void A() { new Diode().Flow(1); }"
        plan = (
            "<TestPlan><name>{0}</name><jobs><li><commandLineArgs>--test{1}</commandLineArgs>"
            "<loadWithMods><li>{2}</li></loadWithMods></li></jobs></TestPlan>"
        )
        self.add({
            "Source/Mod.Tests/ActiveTests.cs": fixture("ActiveTests", body, '[LoadIfModsActive("Other.Active")]\n'),
            "Source/Mod.Tests/GatedTests.cs": fixture("GatedTests", body, '[LoadIfModsActive("Other.Mod")]\n'),
            "Source/Mod.Tests/RoyalTests.cs": fixture("RoyalTests", body, "[LoadIfRoyaltyActive]\n"),
            "Source/Mod.Third.Tests/ThirdTests.cs": fixture("ThirdTests", body),
            "Source/Mod.Third.Tests/Mod.Third.Tests.csproj": "<Project><PropertyGroup><OutputPath>"
            "../../Integrations/Third/$(RimWorldVersion)/Assemblies</OutputPath></PropertyGroup></Project>",
            "LoadFolders.xml": '<loadFolders><v1.7><li IfModActive="third.mod">Integrations/Third/1.7</li></v1.7>'
            "</loadFolders>",
            "TestPlans/All.xml": plan.format("All", "", "other.mod"),
            "TestPlans/Else.xml": plan.format("Else", ' --where "class == ElseTests"', "other.mod"),
            "TestPlans/Third.xml": plan.format("Third", ' --where "class == ThirdTests"', "third.mod"),
        })
        self.commit()
        self.replace("Source/Mod/Diode.cs", "+ watts", "- watts")
        fixtures, output = self.choose()
        self.assertEqual(fixtures, ["ActiveTests", "FlowTests"])
        self.assertIn("  GatedTests: needs other.mod: --plan All\n", output)
        self.assertIn("  ThirdTests: needs third.mod: --plan Third\n", output)
        self.assertIn("  RoyalTests: needs ludeon.rimworld.royalty: no test plan runs it\n", output)


if __name__ == "__main__":
    unittest.main()
