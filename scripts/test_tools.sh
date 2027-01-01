#!/usr/bin/env bash
# Runs rimworld-utils' own checks, the ones .github/workflows/ci.yml runs on every push. It always
# checks rimworld-utils itself, also when called through a mod's scripts symlink.
#
# Usage: scripts/test_tools.sh [dotnet|scripts|lint|lore|testkit]...
#
#   dotnet   build rimworld-utils.slnx, with warnings as errors, and run its test projects
#   scripts  the tests in scripts/*-tests/ and the skills' test_*.py; needs dotnet, PyYAML, uv
#            and the steamdown checkout that steam_markup.sh describes
#   lint     shellcheck (warnings and errors), ruff, actionlint and csharpier's format check, over
#            tracked and new files, check_agent_docs.py, and update_headers.py --check, which needs
#            the whole git history; needs dotnet. Also prints a note, which isn't a failure, when
#            check_devtools_docs.py finds that DevTools has changed or a name in devtools/ doesn't exist
#   lore     check_lore_samples.py, without the samples that need ilyvion.Laboratory
#   testkit  check_testkit.sh, which needs the DevTools and ilyvion.Laboratory checkouts it describes,
#            then check_lore_samples.py with the samples that need ilyvion.Laboratory
#
# Without arguments, all groups run. The checks run at the same time, except for test_relaunch.py, which
# runs after the others. A failed one's output is printed. The linters are run by uvx, and csharpier by
# dotnet, in the versions below.
#
# Exit codes: 0 every check passed, 1 at least one failed, 2 a command is missing, 4 usage error.

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -uo pipefail

SHELLCHECK=shellcheck-py==0.12.0.1
ACTIONLINT=actionlint-py==1.7.12.25
RUFF=ruff@0.17.8
# The version that build_mod.yml checks the mods with, and build_all.sh formats them with.
CSHARPIER=csharpier@1.3.0
# Runs many tests at a time itself, which slows the other checks down. Some of those give a script a fixed time
# to reach a state.
RUNS_LAST=scripts/launch-tests/test_relaunch.py

cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." || exit 2

groups=()
for arg in "$@"; do
    case "$arg" in
        dotnet | scripts | lint | lore | testkit) groups+=("$arg") ;;
        -h | --help)
            sed -n '2,22s/^# \{0,1\}//p' "${BASH_SOURCE[0]}"
            exit 0
            ;;
        *)
            echo "Unknown argument: $arg (expected dotnet, scripts, lint, lore or testkit)" >&2
            exit 4
            ;;
    esac
done
[[ ${#groups[@]} -gt 0 ]] || groups=(dotnet scripts lint lore testkit)

selected() { [[ " ${groups[*]} " == *" $1 "* ]]; }

needed=(dotnet) # Every group uses it.
selected scripts && needed+=(jq node python3 rg ssh-keygen uv)
{ selected lore || selected testkit; } && needed+=(python3)
selected lint && needed+=(python3 uvx)
missing=()
for command in "${needed[@]}"; do
    command -v "$command" >/dev/null || missing+=("$command")
done
if [[ ${#missing[@]} -gt 0 ]]; then
    echo "Missing commands: ${missing[*]}" >&2
    exit 2
fi

logs=$(mktemp -d -t test-tools.XXXXXX) || exit 2
trap 'rm -rf "$logs"' EXIT

names=()
pids=()
# Starts a check in the background: its name, then its command.
start() {
    "${@:2}" >"$logs/${#names[@]}" 2>&1 </dev/null &
    pids+=("$!")
    names+=("$1")
}

run_shellcheck() {
    local file files=()
    while IFS= read -r -d '' file; do
        [[ -f "$file" ]] && files+=("$file")
    done < <(git ls-files -z --cached --others --exclude-standard -- '*.sh')
    uvx --from "$SHELLCHECK" shellcheck --severity=warning "${files[@]}"
}

# One after the other: both build ilyvion.Laboratory, whose builds unpack its last release into the same
# folder.
check_with_laboratory() {
    local failed=0
    scripts/check_testkit.sh || failed=1
    scripts/check_lore_samples.py --with-laboratory || failed=1
    return "$failed"
}

if selected dotnet; then
    start "dotnet test" dotnet test rimworld-utils.slnx -warnaserror --nologo
fi
if selected scripts; then
    shopt -s nullglob
    for test in scripts/*-tests/*.{sh,py} .claude/skills/*/test_*.py; do
        # common.sh is sourced by the tests next to it.
        [[ "$test" == */common.sh || "$test" == "$RUNS_LAST" ]] || start "$test" "$test"
    done
fi
if selected lint; then
    start shellcheck run_shellcheck
    start ruff uvx "$RUFF" check --no-cache .
    # actionlint checks the workflows' scripts with the shellcheck it finds on PATH.
    start actionlint uvx --with "$SHELLCHECK" --from "$ACTIONLINT" actionlint
    start "csharpier (fix with: dotnet tool exec --yes $CSHARPIER -- format .)" \
        dotnet tool exec --yes "$CSHARPIER" -- check .
    start "agent docs" scripts/check_agent_docs.py
    start "source file headers" scripts/update_headers.py --check
fi
if selected lore; then
    start "lore samples" scripts/check_lore_samples.py
fi
if selected testkit; then
    start "TestKit, and lore samples with the Laboratory" check_with_laboratory
fi

failed=0
# Waits for the check with the number $1 and prints its result.
report() {
    if wait "${pids[$1]}"; then
        echo "ok    ${names[$1]}"
    else
        failed=1
        echo "FAIL  ${names[$1]}"
        sed 's/^/      /' "$logs/$1"
    fi
}
for i in "${!names[@]}"; do
    report "$i"
done
if selected scripts && [[ -e "$RUNS_LAST" ]]; then
    start "$RUNS_LAST" "$RUNS_LAST"
    report "$((${#names[@]} - 1))"
fi

# Only a notice: a change in DevTools' repository is no mistake in this one, and CI can't check it.
if selected lint && ! notice=$(scripts/check_devtools_docs.py 2>&1); then
    echo "note  devtools/ may be outdated (not a failure)"
    sed 's/^/      /' <<<"$notice"
fi
exit "$failed"
}
