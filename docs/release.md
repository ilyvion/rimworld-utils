# Releasing a mod

The steps of a release, in order. Run the commands from the mod's root. Agents only make or push a release when the user asks for it.

`/release-mod`, which only the user can start, does all of them: it has subagents do the release checks, asks for approval once, before step 5, and follows the release workflow to its end. The game's window stays hidden during its checks. Pushing `rimworld-utils` and fixing problems are left to the user. Its `release.sh` does the mechanical steps; `--help` lists its commands.

| # | Step | Who |
| --- | --- | --- |
| 1 | Commit everything the release should have, including `CHANGELOG.md` | user or agent |
| 2 | Push `rimworld-utils` if it has unpushed commits: the mods' workflows use its pushed `main` | user, or agent when asked |
| 3 | `/bump-check-full-suite`, then `/bump-check-rimbridge` | user types them, or `/release-mod` |
| 4 | `scripts/release_preflight.sh <version>` | user or agent |
| 5 | `scripts/bump_version.sh --next`, or with a version in place of `--next` | user, or agent when asked |
| 6 | `git push --follow-tags`, and the wiki's push | user, or agent when asked |
| 7 | The release workflow, which the tag's push starts | GitHub |

## 1. Prepare

- `scripts/doc_check.sh` checks that `About/About.xml` and `Directory.Build.props` have the same version, that `<modVersion>` is in the right place and form, and that `SteamDescription.txt` is within Steam's limit and names no RimWorld version.
- `scripts/changelog_lint.py` and `scripts/steam_changelog_check.sh` check the changelog. `bump_version.sh` runs both again.
- `scripts/blame_ignore.py check` lists commits that may belong in `.git-blame-ignore-revs`. `bump_version.sh` prints a reminder if there are any, which doesn't stop the release. Add or reject them before the next check, since `update_headers.py` leaves the listed commits out of the years, and before the release checks (step 3), since a change to the file makes their markers stale.
- `scripts/update_headers.py --check --if-used` checks the filename and copyright lines at the top of the `.cs` files, in a mod where most files have them. `bump_version.sh` runs it again. Correct them with `scripts/update_headers.py --apply --update-missing` before the release checks (step 3), since a change to a source file makes their markers stale.
- `scripts/check_harmony.sh` compares the Harmony API that the built assemblies use with the installed Harmony mod's, for each supported RimWorld version. `bump_version.sh` runs it again. Mods compile against the version that `Common.props` pins, which can be newer than the one players have.
- `scripts/check_patches.sh` checks that the methods, fields and properties which the built assemblies patch or look up with `AccessTools` exist, for each supported RimWorld version. `bump_version.sh` runs it again. Its `--help` says how to mark a lookup that is meant to find nothing on some versions.
- `scripts/bump_reminder.sh <text>` leaves a reminder for the next release at any time. `bump_version.sh` shows the reminders and refuses to run until their file is deleted; it prints the command for that.

## 3. Release checks

Each skill writes a marker file in the mod's root when everything passed, and `bump_version.sh` requires it:

| Marker | Skill | Not required when |
| --- | --- | --- |
| `.full_suite` | `/bump-check-full-suite` | the mod has no test project and supports no version before 1.6 |
| `.rimbridge_run` | `/bump-check-rimbridge` | always required |

- A marker records a fingerprint of the mod's files, except documentation, the companion tools in `Source/*.BridgeTools`, which players never get, and the tools' tests in `Source/*.BridgeTools.Tests` and `Source/*.BridgeTools.UnitTests`. The files outside these folders that a new project for tools or their tests changes do count, such as the solution and `.gitignore`. If they changed since, the marker is stale, and `bump_version.sh` asks whether to release anyway. Running `/bump-check-full-suite` again repeats only the runs that the change can affect.
- A marker made by hand (`touch .full_suite`) has no fingerprint, never becomes stale, and skips its check. Only the user decides to do that.
- `/bump-check-rimbridge` writes the problems it finds to `RR.md`, and `.rimbridge_run_partial` in place of the marker. Run it again once they are fixed. Until the release, a new round checks only what changed since the last one, also after one in which everything passed.
- `/bump-check-rimbridge` reports which of its steps took many calls or much data, and which tool would replace them. It can't record its result without that.
- `/bump-check-rimbridge` also checks the notes that agents left for it with `scripts/bump_check_note.sh`, which are kept inside the `.git` directory. `scripts/bump_check_note.sh list` shows them.
- `bump_version.sh` deletes the markers after a release, and after a regular release also the notes marked as checked. The other notes stay for the next release.

## 4. Rehearse

`scripts/release_preflight.sh <version>` prints the Discord announcement, and what the release would change in the Workshop item's version tags and description. A `SteamDescription.txt` over Steam's limit is a problem, and so are another version than the changelog calls for and a Laboratory version that players may not have yet (see step 5). It can't compare a hidden item, and skips a mod without an `About/PublishedFileId.txt`.

For a mod that supports 1.7, it is also a problem if the installed game is another build than the one `AssetPackBaker` was last compared with, since the release's textures may then differ from the game's own. Run `scripts/check_asset_pack_baker.sh`. If the packs are the same, change the build in `AssetPackBaker/Waylith/NOTICE.md` in `rimworld-utils`; if not, that file says how to bring `AssetPackBaker` up to date. [game-updates.md](game-updates.md) lists what else to check on a new build of the game. Push `rimworld-utils` before the release.

These parts can't be rehearsed: the logins to Steam, the upload, GitHub's check of the tag's signature, and posting to Discord.

## 5. `bump_version.sh`

It makes these checks, in this order, and then sets the version in `About/About.xml` and `Directory.Build.props`, gives the changelog's Unreleased section the version and date, commits, and creates the signed tag. It pushes nothing except the wiki, if the user agrees to that. If a step fails, such as signing the tag, it undoes its changes.

`--next` releases the version that the changelog calls for, by the rule in the table. From 1.0.0 on, add `--major` when the release has breaking changes, which the changelog's sections don't show: 1.2.3 becomes 2.0.0. In 0.x.y, x is raised for both major and minor versions, and y for patches. `--dry-run` makes the same checks and stops before the first change. Pass a version for a mod's first release, for 1.0.0, for a pre-release, or to release as another version.

| Check | To pass it anyway |
| --- | --- |
| The version is valid and wasn't released before | |
| No reminders are left | delete their file |
| The files it edits have no uncommitted changes | |
| Nothing is staged | `--allow-staged`: the staged changes become part of the release commit |
| No unstaged changes or untracked files | `--allow-dirty`: they are left out of the release |
| There are commits since the last release | |
| No `[Obsolete]` message in the source says `Will be removed in X.Y.0.` with the new version or an earlier one | put removals on hold by adding `LAB0005` to `<NoWarn>` in the mod's `.csproj`, which only the user decides: the members are then listed in a note |
| The version is the one that the changelog's Unreleased section calls for: the next patch version if it only has `Changed` and `Fixed`, else the next minor version. Not checked for a pre-release or a mod's first release | answer the prompt, or `--allow-version-mismatch`, which an agent only passes when the user has confirmed the version |
| The tag doesn't exist yet | answer the prompt, which overwrites it |
| The changelog's repository URL is that of `origin` | |
| The changelog has entries, and passes `changelog_lint.py` and `steam_changelog_check.sh` | `--skip-changelog-check` |
| The `.cs` files have the right filename and copyright lines (`update_headers.py --check`), if most of them have the copyright line | `--skip-headers-check` |
| The Laboratory version that the mod requires was released at least 24 hours ago, so that Steam has given it to players (`check_laboratory_release.py`). Not checked for a pre-release | answer the prompt, or `--allow-recent-laboratory`, which an agent only passes when the user has agreed to it |
| The mod builds against the current versions of the mods it references (`check_refs.sh`, if it has `.deps/originals_config.sh`) | `--skip-refs-check` |
| The markers exist | `--skip-release-checks`, or `touch` one to skip only its check |
| The markers aren't stale | answer the prompt |
| The Harmony mod has all the Harmony API that the built assemblies use (`check_harmony.sh`), and isn't missing | `--skip-harmony-check` |
| The methods, fields and properties that the built assemblies patch or look up exist, and the patches fit their originals (`check_patches.sh`) | `--skip-patch-check` |

`--yes` answers the prompts: it overwrites an existing tag and accepts stale markers, but doesn't accept a version that the changelog doesn't call for or a Laboratory version that players may not have yet, and doesn't push the wiki.

**Pre-releases:** a version with a suffix, such as `1.2.0-beta.1`, is only published on GitHub, marked as a pre-release. It needs the same markers, but its changelog doesn't have to fit Steam's limit. A second commit moves its changes back to Unreleased.

## 6. Push

`git push --follow-tags` pushes the commit and the tag. `/release-mod` pushes the branch and the version's tag by name, in one step that GitHub accepts or rejects as a whole, so that no other local tag goes along. From then on the release is public. `bump_version.sh` offers to push the wiki (`../<mod>.wiki`) if it has unpushed commits.

## 7. What the tag's push starts

The mod's `release.yml` runs `build_mod.yml`, which builds every supported version, and then `release_mod.yml`, which does the following. For a pre-release, it leaves out everything about Steam and Discord.

1. Checks that the tag matches `<modVersion>`, and that GitHub can verify its signature.
2. Takes the notes from the version's section in `CHANGELOG.md`, converts them to Steam markup below a header with the tag, and checks that Steam accepts them as a change note. If `SteamDescription.txt` changed since the last regular release, checks that it is within Steam's limit.
3. Creates the GitHub release, with the mod as a zip.
4. Uploads the mod and the change note to the Workshop with SteamCMD, and `About/Preview.png` if it changed since the last regular release.
5. Makes the item's version tags match `<supportedVersions>`, and updates its description if `SteamDescription.txt` changed since the last regular release.
6. Posts the notes to Discord, if the repository has the `ANNOUNCEMENTS_WEBHOOK` secret.

A mod without an `About/PublishedFileId.txt` skips the Steam steps.

**If it fails:** once the cause is fixed, run the failed jobs again on GitHub; if the fix is in one of `rimworld-utils`' workflow files, run all jobs again, since running only the failed ones keeps the workflow's old version. An existing GitHub release keeps its notes and gets the new zip. A re-run uses the tag's files, so a mistake in those needs a new version.

**To withdraw a release:** start 'Withdraw Release' in the mod's repository with the tag of its newest release and the reason, first with `check_only`, which logs in to Steam, shows what would be done and changes nothing. Agents only start it when the user asks for it. Without `check_only`, it does the following, and can run again if it fails halfway:

1. Reverts the Workshop item to the upload that players had before that release, as 'Revert to this version' on the item's Change Notes page does, with the reason as the change note. If this fails, that button does the same by hand.
2. Makes the item's version tags match the previous release, and restores its description if the withdrawn release changed it. It doesn't restore the preview image, and warns if that differs.
3. Makes the GitHub release a draft. Running its release workflow again publishes it again.
4. With `post_to_discord`, posts the reason to Discord, without pinging a role.

The tag, the changelog and the version on `main` stay, so the fix is released as the next version. That release compares the description and the preview image with the last release that isn't a draft.

**To update only the description:** start 'Update Steam Description' in the mod's repository, without `check_only` if it has that input. A release leaves the description alone if the file didn't change since the last one, even if the item's differs.
