#!/usr/bin/env bash
# The mechanical steps of a mod's release, around bump_version.sh, for the release-mod skill. docs/release.md
# describes the whole process.
#
# Usage: release.sh [--mod <folder>] <command>
#
#   --mod <folder>    The mod. Only needed if the script isn't called through the mod's .claude/skills
#                     link, which otherwise decides it. The current folder never does.
#
#   prepare [<version>|--major] [bump_version.sh options]
#                     Check everything that doesn't need the release checks' markers: the state of the
#                     repository and of rimworld-utils on GitHub, bump_version.sh --dry-run, doc_check.sh
#                     and, for a regular release, release_preflight.sh. Without a version, it is the one
#                     that the changelog calls for (bump_version.sh --next). Prints PROBLEM for what
#                     stops the release and NOTE for what to decide or know about.
#   checks            Show the state of each release check's marker and, for one that isn't done, the
#                     skill that makes it, with its model and effort.
#   push <version>    Push the release that bump_version.sh made: the branch and the version's tag
#                     together, and no other tag. For a regular release, then push the wiki's unpushed commits.
#                     This publishes the release.
#   watch <version>   Wait for the release workflow that the tag's push started, and print its result.
#
# Exit codes:
#   0  done, without problems; for checks: every required marker is there and up to date
#   1  a problem, or a failed push or workflow; for checks: something is left to do
#   2  watch: the workflow hadn't finished after 9 minutes
#   3  prepare: the mod's current version is tagged but not pushed, so there is a release to finish first
#   4  usage error, or a missing program
#
# Tests: scripts/bump-version-tests/release_mod.sh

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

UTILS_DIR="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/../../.." && pwd)"
# shellcheck source=../../../scripts/bump_check_lib.sh
source "$UTILS_DIR/scripts/bump_check_lib.sh"

usage() { sed -n '2,/^[^#]/{s/^# \{0,1\}//p}' "${BASH_SOURCE[0]}"; }

mod="$(dirname "${BASH_SOURCE[0]}")/../../.."
if [[ "${1:-}" == --mod && $# -ge 2 ]]; then
    mod="$2"
    shift 2
fi
command="${1:-}"
case "$command" in
    -h|--help) usage; exit 0 ;;
    prepare|checks|push|watch) shift ;;
    *) usage >&2; exit 4 ;;
esac
enter_mod "$mod" "pass --mod <folder> before the command" .claude/skills/release-mod

problems=0
problem() { echo "PROBLEM: $*"; problems=1; }
note() { echo "NOTE: $*"; }

# Sets repo to the origin remote's owner/name. gh would otherwise ask, or choose a fork's parent.
find_repo() {
    repo="$(git remote get-url origin 2>/dev/null)" || {
        echo "The mod has no origin remote." >&2
        exit 1
    }
    repo="${repo#git@github.com:}"
    repo="${repo#https://github.com/}"
    repo="${repo%.git}"
}

require_gh() {
    command -v gh >/dev/null && return
    echo "gh (GitHub CLI) is not installed" >&2
    exit 4
}

# Sets version to the only argument.
read_version() {
    if [[ $# -ne 1 || ! "$1" =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.]+)?$ ]]; then
        echo "Expected the release's version, such as 1.2.3, got: $*" >&2
        exit 4
    fi
    version="$1"
}

# Prints the address to read the origin of the repository $1 from. For GitHub, it is the HTTPS one: the
# user's SSH key needs a touch for each connection. Only pushes use the key.
read_url() {
    local url
    url="$(git -C "$1" remote get-url origin)" || return 1
    echo "${url/#git@github.com:/https://github.com/}"
}

# Updates the remote-tracking branches of the repository $1's origin.
fetch_origin() {
    local url
    url="$(read_url "$1")" \
        && GIT_TERMINAL_PROMPT=0 git -C "$1" fetch -q "$url" '+refs/heads/*:refs/remotes/origin/*'
}

# Prints how many commits of the repository $1 aren't on its origin's main.
unpushed_commits() {
    fetch_origin "$1" && git -C "$1" rev-list --count origin/main..HEAD
}

# Waits for the workflow run $1 and shows its result. Fails if the run did, and exits if it goes on.
await_run() {
    local result
    echo "Waiting for https://github.com/$repo/actions/runs/$1"
    # Its exit code doesn't tell a failed run from a lost connection.
    timeout "${WATCH_TIMEOUT:-540}" gh run watch "$1" -R "$repo" --compact --interval 10 >/dev/null 2>&1 || true
    result="$(gh run view "$1" -R "$repo" --json status,conclusion --jq '.status + " " + .conclusion')"
    if [[ "$result" != completed\ * ]]; then
        echo "The workflow is still running."
        exit 2
    fi
    gh run view "$1" -R "$repo"
    [[ "$result" == "completed success" ]] && return
    echo
    echo "== The end of the failed steps' log"
    gh run view "$1" -R "$repo" --log-failed | tail -n 60
    return 1
}

prepare() {
    local target=() major=() options=() arg version branch status count wiki_dir breaking last_tag
    version=""
    for arg in "$@"; do
        case "$arg" in
            --major) major=(--major) ;;
            -*) options+=("$arg") ;;
            *)
                [[ -z "$version" ]] || { echo "Expected one version, got: $version $arg" >&2; exit 4; }
                version="$arg"
                ;;
        esac
    done
    if [[ -n "$version" ]]; then
        target=("$version" "${major[@]}")
    else
        target=(--next "${major[@]}")
        version="$(bump_check_next_version "${major[@]}")"
    fi
    find_repo

    echo "== Repository"
    if ! fetch_origin .; then
        problem "Fetching from origin failed."
    fi
    local current pushed_tag
    current="$(rg -oPm1 '(?<=<VersionPrefix>)[^<]+' Directory.Build.props || true)"
    if [[ -n "$current" ]] && git rev-parse -q --verify "refs/tags/v$current" >/dev/null; then
        if pushed_tag="$(GIT_TERMINAL_PROMPT=0 git ls-remote "$(read_url .)" "refs/tags/v$current")" && [[ -z "$pushed_tag" ]]; then
            echo "v$current is tagged but not pushed. Finish that release first: release.sh push $current, then release.sh watch $current."
            exit 3
        fi
    fi
    branch="$(git branch --show-current)"
    if [[ "$branch" != main && "$branch" != master ]]; then
        problem "The current branch is '${branch:-none}', not main or master."
    elif ! git rev-parse -q --verify "refs/remotes/origin/$branch" >/dev/null; then
        note "origin has no branch $branch yet, so the release publishes all commits."
    else
        count="$(git rev-list --count "HEAD..origin/$branch")"
        [[ "$count" == 0 ]] || problem "origin/$branch has $count commit(s) that the local branch lacks. Pull them first."
        echo "Unpushed commits, which the release publishes:"
        git log --format='  %h %s' "origin/$branch..HEAD"
    fi
    last_tag="$(bump_check_last_tag)"
    if [[ -n "$last_tag" && ${#major[@]} -eq 0 ]]; then
        breaking="$(git log --extended-regexp --grep='^[a-z]+(\([^)]*\))?!:' --grep='^BREAKING[ -]CHANGE' \
            --format='  %h %s' "$last_tag..HEAD")"
        if [[ -n "$breaking" ]]; then
            note "These commits are marked as breaking changes, which call for --major:"
            echo "$breaking"
        fi
    fi

    echo
    echo "== What the release workflow uses from other repositories"
    if ! count="$(unpushed_commits "$UTILS_DIR")"; then
        problem "Fetching rimworld-utils' origin failed."
    elif [[ "$count" != 0 ]]; then
        problem "rimworld-utils has $count unpushed commit(s). The mods' workflows use its pushed main."
    else
        echo "rimworld-utils has no unpushed commits."
    fi
    if [[ -n "$(git -C "$UTILS_DIR" status --porcelain --untracked-files=no)" ]]; then
        note "rimworld-utils has uncommitted changes, which the release workflow doesn't get."
    fi
    local laboratory="$UTILS_DIR/../ilyvion.Laboratory"
    if [[ -d "$laboratory" && -d Source && ! "$laboratory" -ef . ]] \
        && rg -q -g '*.csproj' '<UseLaboratory>true' Source; then
        if ! count="$(unpushed_commits "$laboratory")"; then
            note "Fetching the Laboratory's origin failed."
        elif [[ "$count" != 0 ]]; then
            note "The release is built with the Laboratory's pushed main, which lacks $count local commit(s)."
        fi
    fi

    echo
    echo "== bump_version.sh"
    # The Harmony check reads the assemblies as last built; the release checks build the current ones.
    scripts/bump_version.sh "${target[@]}" --dry-run --skip-release-checks --skip-harmony-check \
        "${options[@]}" </dev/null || problem "bump_version.sh would stop."

    echo
    echo "== doc_check.sh"
    scripts/doc_check.sh || problem "doc_check.sh found the problems above."

    wiki_dir="../$(basename "$PWD").wiki"
    if [[ "$version" != *-* ]]; then
        if [[ -d "$wiki_dir" && -n "$(git -C "$wiki_dir" status --porcelain)" ]]; then
            note "The wiki ($wiki_dir) has uncommitted changes, which the release doesn't publish."
        fi
        echo
        echo "== release_preflight.sh"
        # It takes any version other than the changelog's for a mistake, so it isn't told one chosen on purpose.
        status=0
        if [[ ${#major[@]} -gt 0 || " ${options[*]} " == *" --allow-version-mismatch "* || -z "$version" ]]; then
            scripts/release_preflight.sh || status=$?
        else
            scripts/release_preflight.sh "$version" || status=$?
        fi
        [[ "$status" == 0 ]] || problem "release_preflight.sh found the problems above."
        if [[ -f About/PublishedFileId.txt && -n "$last_tag" ]] \
            && ! git diff --quiet "$last_tag" -- About/Preview.png; then
            echo "About/Preview.png changed since $last_tag, so the release uploads it."
        fi
    fi

    echo
    echo "Version: ${version:-unknown}"
    echo "Release command: scripts/bump_version.sh ${target[*]}${options[*]:+ ${options[*]}}"
}

# Prints what the last in-game check's report says about steps that took many calls or much data.
print_costly_steps() {
    local record="$BUMP_CHECK_PARTIAL_RIMBRIDGE" costly
    [[ -f "$record" ]] || record=.rimbridge_run
    [[ -f "$record" ]] || return 0
    costly="$(awk '/^- /{costly = /^- Costly:/} costly' "$record")"
    [[ -n "$costly" ]] || return 0
    echo "  costly steps of the in-game check, and what would replace them:"
    sed 's/^/    /' <<<"$costly"
}

checks() {
    local fingerprint ignored marker markers state skill field tree changed left=0
    fingerprint="$(bump_check_fingerprint)"
    mapfile -t ignored < <(release_marker_names)
    mapfile -t markers < <(printf '%s\n' "${!BUMP_CHECK_MARKERS[@]}" | sort)
    for marker in "${markers[@]}"; do
        if ! bump_check_marker_required "$marker"; then
            echo "$marker: not required"
            continue
        fi
        state="$(bump_check_marker_state "$marker" "$fingerprint")"
        echo "$marker: $state"
        if [[ "$marker" == .rimbridge_run ]]; then
            print_costly_steps
        fi
        [[ "$state" != "done" ]] || continue
        left=1
        if [[ "$state" == stale ]]; then
            tree="$(sed -n '/^$/q; s/^tree: //p' "$marker")"
            if [[ -n "$tree" ]] && git cat-file -e "$tree^{tree}" 2>/dev/null; then
                # The files that bump_check_listing counts.
                changed="$(git diff --name-only --no-renames "$tree" "$(bump_check_tree)" -- . \
                    ':(exclude).savedatafolder' ':(exclude)*.md' ':(exclude)*SteamDescription.txt' \
                    ':(exclude,glob)Source/*.BridgeTools/**' \
                    ':(exclude,glob)Source/*.BridgeTools.Tests/**' \
                    ':(exclude,glob)Source/*.BridgeTools.UnitTests/**' \
                    "${ignored[@]/#/:(exclude)}")"
                echo "  changed since:"
                sed 's/^/    /' <<<"$changed"
            fi
        elif [[ "$marker" == .full_suite && -f .savedatafolder/bump-check-full-suite.state ]]; then
            echo "  earlier runs are recorded; the next check repeats only those that failed or that a change affects"
        elif [[ "$marker" == .rimbridge_run && -f "$BUMP_CHECK_PARTIAL_RIMBRIDGE" ]]; then
            echo "  an earlier check found problems (RR.md, $BUMP_CHECK_PARTIAL_RIMBRIDGE); the next one checks only what changed"
        fi
        # The path through the mod's link, if it has one, so that the skill's script finds the mod by it.
        skill="$PROJECT_DIR/.claude/skills/${BUMP_CHECK_MARKERS[$marker]}/SKILL.md"
        [[ -f "$skill" ]] || skill="$UTILS_DIR/.claude/skills/${BUMP_CHECK_MARKERS[$marker]}/SKILL.md"
        echo "  skill: $skill"
        for field in model effort; do
            sed -n "2,/^---\$/s/^$field: /  $field: /p" "$skill"
        done
    done
    return "$left"
}

push() {
    local wiki_dir unpushed
    read_version "$@"
    if ! git merge-base --is-ancestor "refs/tags/v$version" HEAD 2>/dev/null; then
        echo "There is no tag v$version in the current branch. bump_version.sh makes it." >&2
        exit 1
    fi
    git push --atomic origin HEAD "refs/tags/v$version" || exit 1
    echo "Pushed v$version."
    [[ "$version" != *-* ]] || return 0
    wiki_dir="../$(basename "$PWD").wiki"
    if unpushed="$(git -C "$wiki_dir" rev-list --count '@{u}..HEAD' 2>/dev/null)" && [[ "$unpushed" != 0 ]]; then
        if ! git -C "$wiki_dir" push; then
            echo "The release is pushed, but pushing the wiki failed: git -C $wiki_dir push"
            exit 1
        fi
        echo "Pushed the wiki."
    fi
}

watch() {
    local run=""
    read_version "$@"
    require_gh
    find_repo
    for _ in {1..30}; do
        run="$(gh run list -R "$repo" --workflow release.yml --branch "v$version" --limit 1 \
            --json databaseId --jq '.[0].databaseId // ""')"
        [[ -z "$run" ]] || break
        sleep "${POLL_SECONDS:-2}"
    done
    if [[ -z "$run" ]]; then
        echo "GitHub shows no run of release.yml for v$version."
        exit 1
    fi
    await_run "$run" || exit 1
    echo
    echo "GitHub release: $(gh release view "v$version" -R "$repo" --json url --jq .url)"
    if [[ "$version" != *-* && -f About/PublishedFileId.txt ]]; then
        echo "Workshop item: https://steamcommunity.com/sharedfiles/filedetails/?id=$(tr -d '[:space:]' <About/PublishedFileId.txt)"
    fi
}

"$command" "$@"
exit "$problems"
}
