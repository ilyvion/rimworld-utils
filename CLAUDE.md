# CLAUDE.md: rimworld-utils

> If this file was loaded as the `CLAUDE.md` of a mod, that mod's link has the wrong target. Read `/home/alex/Documents/Projects/RimWorld/rimworld-utils/CLAUDE.shared.md` instead of this file, and tell the user: `scripts/doctor.sh` lists such mods and how to correct them.

This directory is the shared source of the build tooling, scripts, workflows, skills and instructions that the sibling mod repositories use. It is not a mod: there is no mod here to build, test in the game or release, and no `CHANGELOG.md`.

## The instructions for mods

`CLAUDE.shared.md` has the instructions for working on a mod. Each mod's `CLAUDE.md` is a symlink to it or imports it, so skills and documents that agents use in a mod call it `CLAUDE.md`. It isn't loaded here. Read it, or the named section, before:

| Work | Read |
| --- | --- |
| Changing, building or testing a mod, including for a check below | All of `CLAUDE.shared.md`, and the mod's `CLAUDE.local.md` |
| Changing a skill, script or document that mods use | Its sections about the same subject |
| Reading the game's files, or using the decompiler MCP | `CLAUDE.shared.md`, "RimWorld game installation" |
| Relying on, adding or changing an entry in `lore/` | `CLAUDE.shared.md`, "RimWorld modding lore", and for a change also [lore-format.md](docs/lore-format.md) |
| Writing C# that runs in the game, such as in `TestKit/` or a lore sample | `CLAUDE.shared.md`, "Code conventions" |
| A task that calls for a skill which isn't in your skill list | `CLAUDE.shared.md`, "Skills only the user can start" |

## General rules

- Every code change needs tests where testable. For a bug, write the test that reproduces it first, and see it fail on its assertion before fixing the bug.
- Format changed C#, MSBuild and other XML files with `csharpier format <file>`.
- Only one RimWorld instance runs at a time on the whole computer. Never stop a game that you didn't start.
- Never read or print the contents of `Games/steamcmd/home`: it holds the Steam login.
- When a script fails because a program, game copy or checkout is missing, `scripts/doctor.sh` lists what is missing and how to get it. Tell the user what to install.

## Checking a change here

Run only what covers the change, and run independent checks at the same time. `scripts/test_tools.sh` runs every check below except the last row's, or only the groups named: `dotnet`, `scripts`, `lint`, `lore`, `testkit`. It also takes the name of a test project, such as `PatchCheck.Tests`. Use it instead of `dotnet test`, which builds without waiting for the builds of other sessions. `.github/workflows/ci.yml` runs them on every push to `main` and every pull request. A new test project goes in `rimworld-utils.slnx`; the script finds new test scripts in `scripts/*-tests/` and `.claude/skills/*/test_*.py` by itself.

| Changed | Check |
| --- | --- |
| `AssetPackBaker/`, `HarmonyCheck/`, `LaboratoryVersionAnalyzer/`, `LanguageDataGenerator/`, `PatchCheck/`, `TaggedUnions/` | `scripts/test_tools.sh <Name>.Tests`; for `EquatableArray.cs` and `IsExternalInit.cs` in `LanguageDataGenerator/` and `IncrementalCaching.cs` in its tests, also `scripts/test_tools.sh TaggedUnions.Tests`, which compiles them too |
| `AssetPackBaker/`, `AssetPackBaker.GameCheck/`, or an update of the installed game | `scripts/check_asset_pack_baker.sh`, which compares AssetPackBaker's packs with the installed game's, and `scripts/test_tools.sh AssetPackBaker.Tests` |
| `scripts/check_asset_pack_baker.sh` | `scripts/asset-pack-baker-tests/test_check_asset_pack_baker.py`, `scripts/build-tests/test_build_lock.py`, and run it |
| `scripts/run_on_game_runtime.sh`, `GameRuntime/`, or an update of the installed game or Harmony mod | `scripts/game-runtime-tests/test_run_on_game_runtime.py`, on a computer with the game: without it, the test that uses the game's runtime is skipped. For a change to the script or `GameRuntime/`, also the row below, whose script uses them |
| `scripts/run_unit_tests.sh`, `UnitTestRunner/`, or the version of xunit in `UnitTests.csproj.template` | `scripts/unit-tests-tests/test_run_unit_tests.py` (the tests on the game's runtime are skipped without the game), `scripts/build-tests/test_build_lock.py`, `scripts/bump-version-tests/full_suite.sh`, and run `scripts/run_unit_tests.sh` in a mod with a `UnitTests` project, such as PowerDiode |
| `Directory.Build.props` (shared settings of the `*.Tests` projects) | `scripts/test_tools.sh <Name>.Tests` for all of them, which `scripts/test_tools.sh dotnet` runs |
| `TestKit/`, `TestKit.Check/`, or the `UseTestKit` items in `Common.props` | `scripts/check_testkit.sh`, which builds the kit for 1.6 and 1.7 with and without the Laboratory, and `scripts/test_tools.sh TestKit.Tests`, which runs the parts that need no game. For a change to what a scene does in the game, also a filtered test run of a mod that covers it, from its root (PowerDiode's `TestSceneDisposeTests`, the Laboratory's `SettingsInSceneTests`) |
| `scripts/bump_version.sh`, `scripts/bump_reminder.sh`, `scripts/bump_check_note.sh`, `scripts/bump_check_lib.sh`, `.claude/skills/bump-check-rimbridge/rimbridge.sh` | Every test script in `scripts/bump-version-tests/` except `common.sh`, which they source |
| `.claude/skills/bump-check-rimbridge/usage.py` | `test_usage.py` next to it, and `scripts/bump-version-tests/rimbridge.sh` |
| `.claude/skills/bump-check-full-suite/full_suite.sh` | `scripts/bump-version-tests/full_suite.sh`, and run its `plan`, which changes nothing, in one mod |
| `scripts/check_laboratory_release.py` | `scripts/bump-version-tests/laboratory.sh` |
| `.claude/skills/release-mod/release.sh` | `scripts/bump-version-tests/release_mod.sh`, and run its `prepare` and `checks`, which change nothing, in one mod |
| `scripts/check_harmony.sh`, or how `HarmonyCheck/` is run | `scripts/bump-version-tests/harmony.sh`, `scripts/build-tests/test_build_lock.py`, and run it in one mod |
| `scripts/check_patches.sh`, or how `PatchCheck/` is run on a mod | `scripts/bump-version-tests/patches.sh`, `scripts/build-tests/test_build_lock.py`, and run it in one mod |
| The `ListReferencesForPatchCheck` target in `Common.targets` | `scripts/build-tests/test_reference_list.py`, and the last row |
| `scripts/release_preflight.sh`, `scripts/discord_release_notes.sh`, the build that `AssetPackBaker/Waylith/NOTICE.md` names, or the `announcement_role_id` input in `.github/workflows/release_mod.yml` | `scripts/bump-version-tests/preflight.sh`, and for `scripts/discord_release_notes.sh` also `scripts/release-workflow-tests/test_discord_release_notes.py` |
| `scripts/steam_workshop_update.py`, `scripts/steam_guard.py` | `scripts/release-workflow-tests/test_steam_workshop_update.py`, which uses stand-ins for Steam and the script's packages; for the parts that read Steam's public API, also `uv run --script scripts/steam_workshop_update.py <item-id> --add 1.7 --dry-run` |
| A script that starts using `rg`, which has to call `require_rg` from `scripts/lib.sh` first, or a workflow that runs one, which has to install ripgrep | `scripts/launch-tests/test_defaults.sh` |
| `scripts/lib.sh` | `scripts/launch-tests/test_defaults.sh`, `scripts/refs-tests/link_originals.sh`, `scripts/bump-version-tests/markers.sh`, `scripts/new-mod-tests/test_new_mod.py`, `scripts/steam-tools-tests/test_fetch_description.py`, and the checks for `scripts/build.sh`, `scripts/bump_check_lib.sh`, `scripts/launch_lib.sh` and `scripts/wait_for_test_runner.sh`, which source it. A new release marker goes in its `BUMP_CHECK_MARKERS` |
| `scripts/build_lock_lib.sh`, `scripts/with_build_lock.sh` | `scripts/build-tests/test_build_lock.py`, and the checks for the scripts that use them: `scripts/build.sh`, `scripts/run_unit_tests.sh`, `scripts/run_on_game_runtime.sh`, `scripts/check_testkit.sh`, `scripts/check_patches.sh`, `scripts/check_harmony.sh`, `scripts/check_asset_pack_baker.sh`, `scripts/smoke.sh`, `scripts/debug-launch.sh`, `scripts/test_tools.sh`, `scripts/check_lore_samples.py` and `convert_langdata.py` |
| `scripts/build.sh`, `scripts/own_mods.py` (for its `plan_file`, also `scripts/launch-tests/test_relaunch.py`) | `test_about_files.sh`, `test_assembly_cleanup.sh`, `test_build_lock.py` and `test_install_state.py` in `scripts/build-tests/`, `scripts/launch-tests/test_install_lock.sh`, and build one mod from its root |
| `scripts/build_all.sh` | `test_build_all.py` and `test_install_state.py` in `scripts/build-tests/`, and run it in one mod |
| The version of csharpier, which `scripts/build_all.sh`, `scripts/test_tools.sh` and `.github/workflows/build_mod.yml` name | `scripts/test-tools-tests/test_tools.sh`, which checks that they agree, `scripts/doctor-tests/test_doctor.py` and `scripts/test_tools.sh lint` |
| `scripts/plan_time_limit.py` | `scripts/launch-tests/test_relaunch.py` |
| `scripts/run_tests.sh`, `scripts/wait_for_game.sh` | `scripts/launch-tests/test_game_lock.py`, and for `run_tests.sh` also `scripts/launch-tests/test_relaunch.py`, `scripts/launch-tests/test_defaults.sh` and a filtered test run of one mod from its root |
| `scripts/gabs-launch.sh`, `scripts/launch_lib.sh` | `scripts/launch-tests/test_launch_commands.py`, `scripts/launch-tests/test_install_lock.sh`, `scripts/launch-tests/test_game_lock.py`, `scripts/launch-tests/test_relaunch.py`, `scripts/smoke-tests/test_smoke.py`, and a filtered test run of one mod from its root, on 1.6 and 1.7. For how it hides the window, also a live session with `hiddenWindow` on both, with a screenshot and a click. For its sound, the same, in which `pactl list sink-inputs` lists no stream of the game, and none of the game's open files is in `/dev/snd` |
| `gabs-entry.json`, `scripts/gabs_entry.py`, or an option of `scripts/gabs-launch.sh` that GABS passes | `scripts/gabs-entry-tests/test_gabs_entry.py`, and run `scripts/gabs_entry.py --all`, which shows what would change in the entries of all mods. Ask the user before writing it with `--apply` |
| `scripts/fix_rimbridge.py`, or its call in `scripts/gabs-launch.sh` | `scripts/fix-rimbridge-tests/test_fix_rimbridge.py`. For another version of the library, also a live session on 1.6 that calls a tool with accented letters |
| `scripts/launch-game.sh`, `scripts/debug-launch.sh`, `scripts/hot-reload.sh`, `scripts/restore_config.sh` | `scripts/launch-tests/test_launch_commands.py`, and for `debug-launch.sh` also `scripts/build-tests/test_build_lock.py` |
| `scripts/smoke.sh`, `scripts/smoke_mods.py`, `SmokeTest/` | `scripts/smoke-tests/test_smoke.py`, for `smoke.sh` also `scripts/launch-tests/test_game_lock.py`, and for `SmokeTest/` also `scripts/test_tools.sh SmokeTest.Tests` and a `scripts/smoke.sh` run of one mod from its root |
| `scripts/wait_for_test_runner.sh` | `scripts/launch-tests/test_wait_summary.sh`, `scripts/launch-tests/test_relaunch.py`, `scripts/launch-tests/test_defaults.sh` and `scripts/test-history-tests/test_test_history.py` |
| `scripts/changed_tests.py` | `scripts/changed-tests-tests/test_changed_tests.py`, and run `scripts/run_tests.sh --changed --dry-run --since <commit>` in a mod, with a commit that changed code and its tests |
| `scripts/test_history.py`, or its calls in `gabs-launch.sh`, `run_tests.sh` and `wait_for_test_runner.sh` | `scripts/test-history-tests/test_test_history.py` |
| `scripts/html_to_steam.py`, `scripts/json_to_md.py`, `scripts/fetch-description.sh` | The test script of the same name in `scripts/steam-tools-tests/` |
| `scripts/generate_refs.sh`, `scripts/link_originals.sh`, `scripts/check_refs.sh` | The test script of the same name in `scripts/refs-tests/` |
| `scripts/check_all_refs.sh` | `scripts/refs-tests/check_refs.sh`, and run it with `--list` |
| `scripts/steam_session.sh` | `scripts/release-workflow-tests/test_steam_session.py` |
| `scripts/changelog_add.sh` | `scripts/changelog-add-tests/test_changelog_add.py` |
| `scripts/blame_ignore.py` | `scripts/blame-ignore-tests/test_blame_ignore.py` and `scripts/bump-version-tests/blame_ignore.sh` |
| `scripts/update_headers.py` | `scripts/update-headers-tests/test_update_headers.py`, `scripts/blame-ignore-tests/test_blame_ignore.py`, and for its options also `scripts/bump-version-tests/headers.sh`, `scripts/build-tests/test_build_all.py` and `scripts/build-workflow-tests/test_build_mod.py` |
| `scripts/changelog_lint.py` | `scripts/changelog-lint-tests/test_changelog_lint.py` |
| `.claude/skills/laboratory-opportunities/laboratory_features.py` | `test_laboratory_features.py` next to it |
| `convert_tests.py`, `convert_rimtest_asserts.py` or `convert_langdata.py` in `.claude/skills/*/` | The `test_*.py` of the same name next to it |
| `scripts/csharp_code.py` | The tests of all three scripts in the row above and `scripts/changed-tests-tests/test_changed_tests.py`, which use it |
| `.claude/skills/move-to-mods/move_entries.py`, or `~/.claude/scripts/report/` | `test_move_entries.py` next to it, which is skipped without `~/.claude/scripts/report/` |
| `scripts/check_agent_docs.py` | `scripts/agent-docs-tests/test_check_agent_docs.py` |
| Any `.md` file, or a script, option or skill that one names (`scripts/check_agent_docs.py` finds dead references and lore entries that don't have the format in `docs/lore-format.md`) | `scripts/test_tools.sh lint` |
| `scripts/check_devtools_docs.py` | `scripts/devtools-docs-tests/test_check_devtools_docs.py` |
| `scripts/test_tools.sh` | `scripts/test-tools-tests/test_tools.sh` |
| `scripts/test_folder_lib.sh` | `scripts/test-folder-tests/test_new_test_folder.py`, `scripts/test-tools-tests/test_tools.sh`, and `scripts/test_tools.sh scripts`, whose tests source it |
| A C# sample, a `Publicize` item or the heading of an entry with a sample in `lore/`, or `LoreSamples.Check/` | `scripts/check_lore_samples.py`, with `--with-laboratory` if the sample needs the Laboratory, which `scripts/test_tools.sh` runs in its `testkit` group |
| `scripts/check_lore_samples.py`, or how `PatchCheck/` is run on the samples | `scripts/lore-samples-tests/test_check_lore_samples.py`, and run it with and without `--with-laboratory` |
| `scripts/check_testkit.sh` | `scripts/check-testkit-tests/test_check_testkit.sh`, and run it |
| `scripts/run_devtools_tests.sh` | `scripts/devtools-tests-tests/test_run_devtools_tests.py`, and run it |
| `scripts/setup_games.py` | `scripts/setup-games-tests/test_setup_games.py` |
| `scripts/setup_savedata.sh` | `scripts/setup-savedata-tests/setup_savedata.sh` and `scripts/new-mod-tests/test_new_mod.py` |
| `scripts/new_mod.sh`, or a change to what a mod consists of, such as a new shared file or workflow, which `new_mod.sh` and `README.md` have to follow | `scripts/new-mod-tests/test_new_mod.py`. For a change to the files that take part in the build, also run it in a new folder next to this repository, with `TARGET` in the new `build_config.sh` outside the game's `Mods`, build it with `scripts/build_all.sh`, and delete the folder |
| `build_config.example.sh`, or a variable that a script reads from `build_config.sh`, which the example has to list | `scripts/build-tests/test_build_config_example.py` |
| `scripts/lang_pseudo.sh`, `scripts/pseudo_language.py`, or `SKIP_PSEUDO_LANGUAGE` in `scripts/build.sh` and `scripts/gabs-launch.sh` | `scripts/lang-pseudo-tests/test_lang_pseudo.py` |
| `tasks.json`, `launch.json` | `scripts/vscode-tests/test_vscode_configs.py`, and for `launch.json` also `scripts/launch-tests/test_launch_commands.py` |
| Any shell script, Python script, workflow, or file that `csharpier` formats (C#, MSBuild and other XML) | `scripts/test_tools.sh lint` |
| A new shell script, or the first or last lines of one | `scripts/build-tests/test_install_state.py`, which checks that the whole script is in a `{ }` group that ends with `exit` |
| A `uses:` line in any workflow (third-party actions are pinned as `<sha> # vX.Y.Z`, ilyvion's own aren't) | `scripts/workflow-tests/pinned_actions.sh` |
| Any step's script, `ABOUT_FILES` or the artifact's paths in `.github/workflows/build_mod.yml`, or `ABOUT_FILES` in `scripts/build.sh` | `scripts/build-workflow-tests/test_build_mod.py` |
| The "Create Release" step in `.github/workflows/release_mod.yml` | `scripts/release-workflow-tests/create_release.sh` |
| The "Generate Variables" step in `.github/workflows/release_mod.yml` | `scripts/release-workflow-tests/variables.sh` and `scripts/release-workflow-tests/test_mod_path.py` |
| The "Create Mod Folder", "Zip Mod", "Check for Published File ID" and "Get Mod Item ID" steps in `.github/workflows/release_mod.yml` | `scripts/release-workflow-tests/test_mod_path.py` |
| The "Check Tag Matches Mod Version" step in `.github/workflows/release_mod.yml` | `scripts/release-workflow-tests/mod_version.sh` |
| The "Upload to Steam Workshop" step in `.github/workflows/release_mod.yml` | `scripts/release-workflow-tests/test_steam_upload.py` |
| `.github/workflows/update_steam_description.yml`, the files that it or `release_mod.yml` checks out from this repository, or the imports of `scripts/steam_workshop_update.py` | `scripts/release-workflow-tests/test_steam_description.py` |
| `.github/workflows/withdraw_release.yml`, or the "Find Last Release" step in `.github/workflows/release_mod.yml` | `test_withdraw_release.py` and `test_steam_description.py` in `scripts/release-workflow-tests/` |
| `scripts/plan_withdrawal.py` | `scripts/release-workflow-tests/test_plan_withdrawal.py` |
| `scripts/doc_check.sh` | `scripts/doc-check-tests/test_doc_check.py` |
| `scripts/doctor.sh`, or a program, checkout or path that a script or skill starts or stops needing, which `doctor.sh` has to list | `scripts/doctor-tests/test_doctor.py`, and run it |
| `scripts/launch_lib.sh`'s `find_game`, `VERSIONS` or `LOADER` in `scripts/setup_games.py`, `CSHARPIER` in `scripts/build_all.sh`, or `.mcp.json` | `scripts/doctor-tests/test_doctor.py`, besides their own rows |
| `scripts/steam_change_note.py`, `scripts/steam_markup.sh`, `scripts/steam_changelog_check.sh`, or the change note and description size steps in `.github/workflows/release_mod.yml` | `scripts/release-workflow-tests/change_note.sh` and `scripts/bump-version-tests/changelog.sh`, and for `steam_change_note.py` also `scripts/doc-check-tests/test_doc_check.py` and `scripts/release-workflow-tests/test_steam_workshop_update.py` |
| The `CheckLaboratoryVersion` and `CheckLaboratoryXml` properties and the XML files of the Laboratory check in `Common.props` | `scripts/build-tests/test_laboratory_version_check.sh`, and the "Build Mod" step's check for `BuiltModPath` |
| `scripts/replay_warnings.py`, or the saved warnings in `Common.targets` | `scripts/build-tests/test_warning_replay.py`, and the last row |
| The `AddEditorConfigFilesAboveProject` target in `Common.targets`, or the `*AssemblyInfo.cs` section of `.editorconfig` | `scripts/build-tests/test_editorconfig.py`, and the last row |
| The RimWorld version choices, `RimWorldDirectory` or the `Krafs.Rimworld.Ref` packages in `Common.props` | `scripts/build-tests/test_rimworld_versions.sh`, and the last row |
| The T4 template parts of `Common.targets` | `scripts/build-tests/test_t4_tool.sh`, and the next row, with a mod that has a `.tt` file, such as LoadingProgress |
| `Common.props`, `Common.targets` and other files that mods compile or import | `scripts/check_testkit.sh` imports them, but uses only some of their options, so build one mod that uses the changed part, from that mod's root |

## After an update of RimWorld 1.7

[game-updates.md](docs/game-updates.md) lists what to check again on each new build of 1.7: scripts to run, and game bugs that may be fixed. Add a row there for anything that depends on a bug of the current build.

## Keeping `devtools/` up to date

`devtools/` describes DevTools, which is developed in its own repository, `../Third-Party/DevTools`. `scripts/check_devtools_docs.py` lists what has been committed there since the two were last compared, the names in code in `devtools/` that don't exist, and the methods of `Expect` that `assertions.md` lacks. A name from the game, a mod or an example goes in the script's `OTHER_NAMES`. `scripts/test_tools.sh lint` prints the same as a note. If the task isn't about `devtools/`, only tell the user about the note. Otherwise compare the listed changes with `devtools/`, correct it, and run the script with `--mark-checked`. The commit that it records in `overview.md` is the only DevTools commit or version that `devtools/` names.

## Naming a skill's own files

A `SKILL.md` names the scripts and templates in its folder as `${CLAUDE_SKILL_DIR}/<file>`, which Claude Code replaces with the folder's path when the skill starts. It does so only in `SKILL.md`, not in other files of the skill.

## Which folder a script works on

- A script for a mod works on the mod whose link it is called through, whatever the current folder. `enter_mod` in `scripts/lib.sh` changes to that mod's root, and stops the script if it isn't called through a mod. A skill's script takes `--mod <folder>` too, for calls by its path in this repository.
- A script that works on the current folder, since nothing else says which one is meant, asks first with `confirm_current_folder`, and takes `--yes` to skip the question. One that changes nothing doesn't need to.

## Temporary folders of tests

A test script deletes the temporary folders it makes. `scripts/test_tools.sh` fails a test that passes and leaves something in `TMPDIR`. A Bash test that keeps its folder after a failure, and prints the path, makes it with `new_test_folder` from `scripts/test_folder_lib.sh`, which deletes the folders of the script's earlier runs. Others delete theirs in a `trap … EXIT`.

## Exit codes of the scripts

A shell script exits with 4 for a usage error and, through `require_rg`, for missing ripgrep. 1 is for what it was asked to do or check having failed, and 2 for a check that couldn't be done, such as without a checkout that it needs. `${2:?}` exits with 1, so an option's value is checked with `require_value` from `scripts/lib.sh`. A Python script exits with 2 for a usage error, as `argparse` does, unless its docstring names 4. A script with other codes describes them at its top.

## Effect on the mods

The mods use this directory's working tree through symlinks and imports, so an edit takes effect in all of them at once, before it is committed. Another session may be running a script while you edit it: the `{ }` group around each script makes Bash read it whole first, so only runs that start later use the edit. Their GitHub workflows use the pushed `main`.

TestKit and some lore samples use ilyvion.Laboratory, and the Laboratory's workflows use this repository, so push this repository first and the Laboratory after it. `.github/workflows/check_testkit.yml` allows for that order: in this repository's CI, TestKit or the samples not building with the pushed Laboratory is only a warning, and the Laboratory's own CI calls the same workflow and fails on it.
