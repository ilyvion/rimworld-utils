#!/usr/bin/env bash
# Tests how bump_version.sh offers to push the mod's wiki after a regular release.
#
# Usage: scripts/bump-version-tests/wiki.sh
# shellcheck source=scripts/bump-version-tests/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

# Starts a scenario whose wiki has one commit that its remote doesn't have.
setup_wiki() {
    setup "$1"
    wiki=../$1.wiki
    git init -q --bare "../$1.remote"
    git clone -q "../$1.remote" "$wiki" 2>/dev/null
    git -C "$wiki" commit -q --allow-empty -m "test: pushed"
    git -C "$wiki" push -q -u origin HEAD 2>/dev/null
    git -C "$wiki" commit -q --allow-empty -m "test: unpushed"
}
# Releases version $2 with the answer $1 to the question.
answer() {
    # shellcheck disable=SC2016
    run bash -c 'echo "$1" | scripts/bump_version.sh "${@:2}" --skip-release-checks' _ "$@"
}
# Whether the wiki's remote, not just its remote-tracking branch, has all commits.
wiki_pushed() {
    [ "$(git -C "$wiki" ls-remote origin "$(git -C "$wiki" symbolic-ref HEAD)" | cut -f1)" = \
        "$(git -C "$wiki" rev-parse HEAD)" ]
}
push_command_shown() { logged "git -C $wiki push"; }

setup_wiki accepted
answer y 1.1.0
exited 0 && tagged 1.1.0 && logged "1 unpushed commit(s)" && wiki_pushed
check "answering yes pushes the wiki"

setup_wiki declined
answer n 1.1.0
exited 0 && tagged 1.1.0 && ! wiki_pushed && push_command_shown
check "answering no leaves the wiki unpushed and shows the command"

setup_wiki no_input
bump_to 1.1.0
exited 0 && tagged 1.1.0 && ! wiki_pushed && push_command_shown
check "without input, the release succeeds and the wiki isn't pushed"

setup_wiki yes_option
answer y 1.1.0 --yes
exited 0 && tagged 1.1.0 && ! wiki_pushed && push_command_shown
check "--yes doesn't push the wiki"

setup_wiki failed_push
rm -rf ../failed_push.remote
answer y 1.1.0
exited 0 && tagged 1.1.0 && logged "Pushing the wiki failed" && push_command_shown
check "a failed push is reported and doesn't fail the release"

setup_wiki up_to_date
git -C "$wiki" push -q 2>/dev/null
answer y 1.1.0
exited 0 && tagged 1.1.0 && ! logged "wiki"
check "a wiki without unpushed commits isn't mentioned"

setup_wiki prerelease
answer y 1.1.0-beta.1
exited 0 && tagged 1.1.0-beta.1 && ! wiki_pushed && ! logged "unpushed"
check "a pre-release doesn't offer to push the wiki"

finish
