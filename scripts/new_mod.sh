#!/usr/bin/env bash
# Creates the files of a new RimWorld mod that uses rimworld-utils, in the current folder: an empty mod for
# 1.6 and 1.7 that builds, with an in-game test project, GitHub workflows and the links to the shared
# files. README.md, "What a mod consists of", describes them.
#
# Usage, from the mod's folder: ../rimworld-utils/scripts/new_mod.sh [--yes] <name>
#   --yes   don't ask whether this is the right folder
#   <name>  one of:
#           - the display name, as one argument with spaces, such as "Chain of Command". It is kept as it
#             is, and the mod is called ChainOfCommand in code and file names.
#           - the name in PascalCase, such as MyNewMod, which can have parts separated by dots, such as
#             PUAH.Unloading. The display name is made by splitting it at its capital letters and dots.
#
# The folder has to be a git repository next to rimworld-utils and ilyvion.Laboratory. The changelog's
# links use the URL of its origin remote, or a guess if it has none. Nothing is built or committed.
#
# Exit codes: 0 done; 1 the folder isn't suitable, has files that would be overwritten, or wasn't
# confirmed, and nothing was written; 4 usage error.
#
# Tests: scripts/new-mod-tests/test_new_mod.py

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

case "${1:-}" in
    -h | --help)
        sed -n '2,/^[^#]/{s/^# \{0,1\}//p}' "${BASH_SOURCE[0]}"
        exit 0
        ;;
esac
yes=false
if [[ "${1:-}" == --yes ]]; then
    yes=true
    shift
fi
words_pattern='^[A-Za-z][A-Za-z0-9]*( [A-Za-z0-9]+)+$'
if [[ $# -eq 1 && "$1" =~ $words_pattern ]]; then
    display_name="$1"
    mod=""
    for word in $1; do
        mod+="${word^}"
    done
elif [[ $# -eq 1 && "$1" =~ ^[A-Z][A-Za-z0-9]*(\.[A-Z][A-Za-z0-9]*)*$ ]]; then
    mod="$1"
    display_name="$(sed -E 's/([a-z0-9])([A-Z])/\1 \2/g; s/([A-Z])([A-Z][a-z])/\1 \2/g; s/\./ /g' <<<"$mod")"
else
    echo "Usage: new_mod.sh [--yes] <name>, such as \"Chain of Command\", MyNewMod or PUAH.Unloading" >&2
    exit 4
fi
utils="$(dirname "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")")"
# shellcheck source=lib.sh
source "$utils/scripts/lib.sh"

# --- Checks ---

fail() {
    echo "$*" >&2
    exit 1
}

[[ -e .git ]] || fail "$PWD isn't the root of a git repository; run 'git init' first"
[[ ../rimworld-utils -ef "$utils" ]] || fail "rimworld-utils isn't next to $PWD"
laboratory_about=../ilyvion.Laboratory/About/About.xml
[[ -f "$laboratory_about" ]] || fail "ilyvion.Laboratory isn't next to $PWD, and the mod needs it to build"
laboratory_version="$(sed -n 's:.*<modVersion[^>]*>\([0-9]*\.[0-9]*\)\..*:\1:p' "$laboratory_about")"
[[ -n "$laboratory_version" ]] || fail "$laboratory_about has no <modVersion>"

existing=()
for path in About Source Common 1.6 1.7 .vscode .github .claude .savedatafolder LoadFolders.xml \
    Directory.Build.props Directory.Build.targets README.md CHANGELOG.md LICENSE LICENSE.Apache-2.0 \
    LICENSE.MIT .gitignore .editorconfig .mcp.json CLAUDE.md scripts "$mod.sln" "$mod.code-workspace"; do
    if [[ -e "$path" || -L "$path" ]]; then
        existing+=("$path")
    fi
done
[[ ${#existing[@]} -eq 0 ]] || fail "These already exist, and nothing is overwritten: ${existing[*]}"
confirm_current_folder "create the files of the mod $mod" "$yes"

# --- Names ---

package_id="ilyvion.$mod"
kebab_name="${display_name// /-}"
kebab_name="${kebab_name,,}"
# For names that can't have a dot.
identifier="${mod//./}"

repository_url="https://github.com/ilyvion/$kebab_name"
if origin="$(git remote get-url origin 2>/dev/null)"; then
    origin="${origin%.git}"
    repository_url="${origin/#git@github.com:/https://github.com/}"
fi

mkdir -p About Common/Defs Common/Languages/English/Keyed Common/Patches "Source/$mod/Core" \
    "Source/$mod.Tests" .vscode .github/workflows .claude

# --- Links to the shared files ---

for file in .editorconfig .mcp.json scripts; do
    ln -s "../rimworld-utils/$file" "$file"
done
ln -s ../rimworld-utils/CLAUDE.shared.md CLAUDE.md
ln -s ../rimworld-utils/mod.code-workspace "$mod.code-workspace"
ln -s ../../rimworld-utils/launch.json .vscode/launch.json
ln -s ../../rimworld-utils/tasks.json .vscode/tasks.json
ln -s ../../rimworld-utils/.claude/skills .claude/skills

# --- Build settings ---

cat >.vscode/settings.json <<'EOF'
{
    "xml.format.maxLineWidth": 0
}
EOF

cat >.vscode/build_config.sh <<EOF
MOD_NAME="$mod"
EXTRA_FILES=(
    "LICENSE.Apache-2.0"
    "LICENSE.MIT"
)
EOF

cat >Directory.Build.props <<EOF
<Project>
    <PropertyGroup>
        <UseLaboratory>true</UseLaboratory>
    </PropertyGroup>
    <Import Project="..\\rimworld-utils\\Common.props" />
    <PropertyGroup>
        <VersionPrefix>0.1.0</VersionPrefix>
        <!-- Key prefix the generated LanguageData class leaves out (rimworld-utils/LanguageDataGenerator/GUIDE.md) -->
        <LanguageDataStripPrefixes>$mod.</LanguageDataStripPrefixes>
    </PropertyGroup>
</Project>
EOF

cat >Directory.Build.targets <<'EOF'
<Project>
    <Import Project="..\rimworld-utils\Common.targets" />
</Project>
EOF

# --- Projects and solution ---

cat >"Source/$mod/$mod.csproj" <<EOF
<Project Sdk="Microsoft.NET.Sdk">
    <PropertyGroup>
        <RootNamespace>$mod</RootNamespace>
        <AssemblyName>$mod</AssemblyName>
        <UseLanguageData>true</UseLanguageData>
    </PropertyGroup>
</Project>
EOF

cat >"Source/$mod.Tests/$mod.Tests.csproj" <<EOF
<Project Sdk="Microsoft.NET.Sdk">
    <PropertyGroup>
        <RootNamespace>$mod.Tests</RootNamespace>
        <AssemblyName>$mod.Tests</AssemblyName>
        <UseTestKit>true</UseTestKit>
    </PropertyGroup>
    <!--
        Dev-only test assembly, run in-game via DevTools
        (https://github.com/ilyvion/SmashPhil-DevTools). It builds into the same
        <version>/Assemblies folder as the mod assembly, next to the DevTools.dll that the
        DevTools reference below also builds into that folder.

        $mod.sln has no Release|Any CPU.Build.0 line for this project, so a Release build,
        which CI and releases use, skips it and DevTools, and neither DLL ships.
    -->
    <ItemGroup>
        <ProjectReference Include="..\\$mod\\$mod.csproj">
            <CopyLocal>False</CopyLocal>
            <Private>false</Private>
        </ProjectReference>
        <ProjectReference
            Include="\$(ProjectDependenciesBasePath)\\Third-Party\\DevTools\\DevTools\\DevTools.csproj"
            AdditionalProperties="RimWorldVersion=\$(RimWorldVersion);OutDir=\$([MSBuild]::NormalizeDirectory('\$(MSBuildThisFileDirectory)..\\..\\\$(RimWorldVersion)\\Assemblies'))"
        >
            <CopyLocal>False</CopyLocal>
            <Private>false</Private>
        </ProjectReference>
    </ItemGroup>
</Project>
EOF

new_guid() {
    local guid
    guid="$(</proc/sys/kernel/random/uuid)"
    echo "{${guid^^}}"
}
project_type="{9A19103F-16F7-4668-BE54-9A1E7A4F7556}"
main_guid="$(new_guid)"
tests_guid="$(new_guid)"

cat >"$mod.sln" <<EOF

Microsoft Visual Studio Solution File, Format Version 12.00
# Visual Studio Version 17
VisualStudioVersion = 17.5.002.0
MinimumVisualStudioVersion = 10.0.40219.1
Project("$project_type") = "$mod", "Source\\$mod\\$mod.csproj", "$main_guid"
EndProject
Project("$project_type") = "$mod.Tests", "Source\\$mod.Tests\\$mod.Tests.csproj", "$tests_guid"
EndProject
Global
	GlobalSection(SolutionConfigurationPlatforms) = preSolution
		Debug|Any CPU = Debug|Any CPU
		Release|Any CPU = Release|Any CPU
	EndGlobalSection
	GlobalSection(ProjectConfigurationPlatforms) = postSolution
		$main_guid.Debug|Any CPU.ActiveCfg = Debug|Any CPU
		$main_guid.Debug|Any CPU.Build.0 = Debug|Any CPU
		$main_guid.Release|Any CPU.ActiveCfg = Release|Any CPU
		$main_guid.Release|Any CPU.Build.0 = Release|Any CPU
		$tests_guid.Debug|Any CPU.ActiveCfg = Debug|Any CPU
		$tests_guid.Debug|Any CPU.Build.0 = Debug|Any CPU
		$tests_guid.Release|Any CPU.ActiveCfg = Release|Any CPU
	EndGlobalSection
	GlobalSection(SolutionProperties) = preSolution
		HideSolutionNode = FALSE
	EndGlobalSection
	GlobalSection(ExtensibilityGlobals) = postSolution
		SolutionGuid = $(new_guid)
	EndGlobalSection
EndGlobal
EOF

# --- C# ---

cat >"Source/$mod/Core/${identifier}ModSharedStatic.tt" <<EOF
<#@ template language="C#" #>
<#@ assembly name="System.Core" #>
<#@ output extension=".cs" #>
<#@ include file="../../../rimworld-utils/IlyvionLaboratoryModSharedStatic.ttinclude" #>
#nullable enable

<# IlyvionLaboratoryModSharedStatic("$mod", "${identifier}Mod"); #>
EOF

cat >"Source/$mod/Core/${identifier}Mod.cs" <<EOF
[assembly: InternalsVisibleTo("$mod.Tests")]

namespace $mod;

internal partial class ${identifier}Mod
{
    partial void Construct()
    {
        new Harmony(Constants.Id).PatchAll(Assembly.GetExecutingAssembly());
        _ = GetSettings<Settings>();
    }

    public override void DoSettingsWindowContents(Rect inRect)
    {
        base.DoSettingsWindowContents(inRect);
        Settings.DoSettingsWindowContents(inRect);
    }

    protected override bool HasSettings => true;
}
EOF

cat >"Source/$mod/Core/Settings.cs" <<EOF
namespace $mod;

internal class Settings : ModSettings
{
    public override void ExposeData() => base.ExposeData();

    public static void DoSettingsWindowContents(Rect inRect) =>
        Widgets.Label(inRect, LanguageData.NoSettings);
}
EOF

cat >"Source/$mod/Constants.cs" <<EOF
namespace $mod;

internal static class Constants
{
    internal const string Id = "$mod";
}
EOF

# --- The mod's XML ---

cat >About/About.xml <<EOF
<?xml version="1.0" encoding="utf-8"?>
<ModMetaData>
    <packageId>$package_id</packageId>
    <name>$display_name</name>
    <author>ilyvion</author>
    <description>TODO: describe the mod.</description>
    <supportedVersions>
        <li>1.6</li>
        <li>1.7</li>
    </supportedVersions>
    <modVersion>0.1.0</modVersion>
    <modDependencies>
        <li>
            <packageId>brrainz.harmony</packageId>
            <displayName>Harmony</displayName>
            <downloadUrl>https://steamcommunity.com/workshop/filedetails/?id=2009463077</downloadUrl>
            <steamWorkshopUrl>steam://url/CommunityFilePage/2009463077</steamWorkshopUrl>
        </li>
        <li>
            <packageId>ilyvion.laboratory</packageId>
            <displayName>ilyvion's Laboratory</displayName>
            <downloadUrl>https://github.com/ilyvion/ilyvion-laboratory/releases/latest</downloadUrl>
            <steamWorkshopUrl>steam://url/CommunityFilePage/3296362231</steamWorkshopUrl>
        </li>
    </modDependencies>
    <loadAfter>
        <li>brrainz.harmony</li>
        <li>ilyvion.laboratory</li>
    </loadAfter>
</ModMetaData>
EOF

cat >LoadFolders.xml <<'EOF'
<loadFolders>
    <v1.6>
        <li>Common</li>
        <li>1.6</li>
    </v1.6>
    <v1.7>
        <li>Common</li>
        <li>1.7</li>
    </v1.7>
</loadFolders>
EOF

cat >Common/Defs/VersionCheck.xml <<EOF
<?xml version="1.0" encoding="utf-8"?>
<Defs>
    <ilyvion.Laboratory.VersionCheckDef>
        <defName>${identifier}_VersionCheck</defName>
        <modName>$display_name</modName>
        <majorVersion>${laboratory_version%.*}</majorVersion>
        <minorVersion>${laboratory_version#*.}</minorVersion>
    </ilyvion.Laboratory.VersionCheckDef>
</Defs>
EOF

cat >Common/Patches/Patches.xml <<'EOF'
<?xml version="1.0" encoding="utf-8"?>
<Patch></Patch>
EOF

cat >Common/Languages/English/Data.xml <<'EOF'
<?xml version="1.0" encoding="utf-8"?>
<LanguageData></LanguageData>
EOF

# Without any key, LanguageDataGenerator warns.
cat >"Common/Languages/English/Keyed/$mod.xml" <<EOF
<?xml version="1.0" encoding="utf-8"?>
<LanguageData>
    <$mod.NoSettings>There are no settings yet.</$mod.NoSettings>
</LanguageData>
EOF

# --- The save folders of development games ---

scripts/setup_savedata.sh >/dev/null
for build in "1.6.4871 rev600" "1.7.4977 rev1248"; do
    transpiler_explorer="<li>ilyvion.transpilerexplorer</li>"
    # It has no 1.7 assembly, and its 1.6 one logs an error on every start there.
    if [[ $build == 1.7.* ]]; then
        transpiler_explorer="<!-- $transpiler_explorer -->"
    fi
    cat >".savedatafolder/${build%.*}/Config/ModsConfig.xml" <<EOF
<?xml version="1.0" encoding="utf-8"?>
<ModsConfigData>
  <version>$build</version>
  <activeMods>
    <li>brrainz.harmony</li>
    <li>ilyvion.laboratory</li>
    <li>ilyvion.debugassistance</li>
    <li>ilyvion.loadingprogress</li>
    <li>ludeon.rimworld</li>
    <li>ludeon.rimworld.royalty</li>
    <li>ludeon.rimworld.ideology</li>
    <li>ludeon.rimworld.biotech</li>
    <li>ludeon.rimworld.anomaly</li>
    <li>ludeon.rimworld.odyssey</li>
    <li>brrainz.rimbridgeserver</li>
    <li>${package_id,,}</li>
    $transpiler_explorer
  </activeMods>
  <knownExpansions>
    <li>ludeon.rimworld.royalty</li>
    <li>ludeon.rimworld.ideology</li>
    <li>ludeon.rimworld.biotech</li>
    <li>ludeon.rimworld.anomaly</li>
    <li>ludeon.rimworld.odyssey</li>
  </knownExpansions>
</ModsConfigData>
EOF
done

# --- Documents and licenses ---

cat >.gitignore <<'EOF'
/Source/*/obj

/**/Assemblies
EOF

cp "$utils/LICENSE" "$utils/LICENSE.Apache-2.0" "$utils/LICENSE.MIT" .

cat >README.md <<EOF
# $display_name

TODO: describe the mod.

## License

Licensed under either of

- Apache License, Version 2.0, ([LICENSE.Apache-2.0](LICENSE.Apache-2.0) or http://www.apache.org/licenses/LICENSE-2.0)
- MIT license ([LICENSE.MIT](LICENSE.MIT) or http://opensource.org/licenses/MIT)

at your option.

\`SPDX-License-Identifier: Apache-2.0 OR MIT\`

### Contribution

Unless you explicitly state otherwise, any contribution intentionally submitted
for inclusion in the work by you, as defined in the Apache-2.0 license, shall be
dual licensed as above, without any additional terms or conditions.
EOF

cat >CHANGELOG.md <<EOF
# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

[Unreleased]: $repository_url/compare/v0.1.0...HEAD
EOF

# --- GitHub workflows ---

cat >.github/workflows/ci.yml <<EOF
name: Continuous Integration

on:
    push:
        branches:
            - main
        paths-ignore:
            - "README.md"
            - "CHANGELOG.md"
            - ".gitignore"
        tags-ignore:
            # release.yml builds the tagged versions.
            - "v*"
    pull_request:
        paths-ignore:
            - "README.md"
            - "CHANGELOG.md"
            - ".gitignore"

jobs:
    build:
        uses: ilyvion/rimworld-utils/.github/workflows/build_mod.yml@main
        with:
            mod_name: "$mod"
            artifact_suffix: \${{ github.sha }}
            license_files: |-
                LICENSE
                LICENSE.Apache-2.0
                LICENSE.MIT
EOF

cat >.github/workflows/release.yml <<EOF
name: Release

on:
    push:
        tags:
            - "v*"

jobs:
    build:
        uses: ilyvion/rimworld-utils/.github/workflows/build_mod.yml@main
        with:
            mod_name: "$mod"
            artifact_suffix: Release
            license_files: |-
                LICENSE
                LICENSE.Apache-2.0
                LICENSE.MIT

    release:
        permissions:
            contents: write
        needs: build
        uses: ilyvion/rimworld-utils/.github/workflows/release_mod.yml@main
        secrets: inherit
        with:
            artifact_name: \${{ needs.build.outputs.artifact_name }}
            mod_name: "$mod"
EOF

cat >.github/workflows/steam-description.yml <<'EOF'
name: Update Steam Description

on:
    workflow_dispatch:
        inputs:
            check_only:
                type: boolean
                description: "Only check the Steam login and show what differs"
                default: false

jobs:
    update:
        uses: ilyvion/rimworld-utils/.github/workflows/update_steam_description.yml@main
        secrets: inherit
        with:
            check_only: ${{ inputs.check_only }}
EOF

cat >.github/workflows/withdraw-release.yml <<'EOF'
name: Withdraw Release

on:
    workflow_dispatch:
        inputs:
            version:
                type: string
                description: "Tag of the release to withdraw, such as v1.2.0"
                required: true
            reason:
                type: string
                description: "Why, for Steam's change note and Discord"
                required: true
            check_only:
                type: boolean
                description: "Only check the Steam login and show what would be done"
                default: true
            post_to_discord:
                type: boolean
                description: "Post it to Discord"
                default: false

jobs:
    withdraw:
        permissions:
            contents: write
        uses: ilyvion/rimworld-utils/.github/workflows/withdraw_release.yml@main
        secrets: inherit
        with:
            version: ${{ inputs.version }}
            reason: ${{ inputs.reason }}
            check_only: ${{ inputs.check_only }}
            post_to_discord: ${{ inputs.post_to_discord }}
EOF

# --- Filename and copyright lines of the C# files ---

# Builds and releases only look after these lines in a mod where most files have them.
if ! scripts/update_headers.py --apply --update-missing >/dev/null; then
    echo "The .cs files have no filename and copyright lines yet. Once the problem above is solved, add them with:" >&2
    echo "  scripts/update_headers.py --apply --update-missing" >&2
fi

echo "Created $mod (package ID $package_id, name '$display_name')."
echo "The changelog's links use $repository_url."
if [[ -z "${origin:-}" ]]; then
    echo "That URL is a guess, since there is no origin remote."
fi
exit
}
