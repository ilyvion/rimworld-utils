#!/usr/bin/env bash
# Runs rimworld-utils' own checks, the ones .github/workflows/ci.yml runs on every push. It always
# checks rimworld-utils itself, also when called through a mod's scripts symlink.
#
# Usage: scripts/test_tools.sh [dotnet|scripts|lint]...
#
#   dotnet   build rimworld-utils.slnx, with warnings as errors, and run its test projects
#   scripts  the tests in scripts/*-tests/ and the skills' test_*.py; needs PyYAML, and the steamdown
#            checkout that steam_markup.sh describes
#   lint     shellcheck (warnings and errors), ruff and actionlint, over tracked and new files, and
#            check_agent_docs.py
#
# Without arguments, all three groups run. The checks run at the same time; a failed one's output is
# printed. The linters are run by uvx in the versions below.
#
# Exit codes: 0 every check passed, 1 at least one failed, 2 usage error or a missing command.

set -uo pipefail

SHELLCHECK=shellcheck-py==0.12.0.1
ACTIONLINT=actionlint-py==1.7.12.25
RUFF=ruff@0.17.8

cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." || exit 2

groups=()
for arg in "$@"; do
    case "$arg" in
        dotnet | scripts | lint) groups+=("$arg") ;;
        -h | --help)
            sed -n '2,16s/^# \{0,1\}//p' "${BASH_SOURCE[0]}"
            exit 0
            ;;
        *)
            echo "Unknown argument: $arg (expected dotnet, scripts or lint)" >&2
            exit 2
            ;;
    esac
done
[[ ${#groups[@]} -gt 0 ]] || groups=(dotnet scripts lint)

selected() { [[ " ${groups[*]} " == *" $1 "* ]]; }

needed=()
selected dotnet && needed+=(dotnet)
selected scripts && needed+=(node python3 rg ssh-keygen)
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

if selected dotnet; then
    start "dotnet test" dotnet test rimworld-utils.slnx -warnaserror --nologo
fi
if selected scripts; then
    shopt -s nullglob
    for test in scripts/*-tests/*.{sh,py} .claude/skills/*/test_*.py; do
        # common.sh is sourced by the tests next to it.
        [[ "$test" == */common.sh ]] || start "$test" "$test"
    done
fi
if selected lint; then
    start shellcheck run_shellcheck
    start ruff uvx "$RUFF" check --no-cache .
    # actionlint checks the workflows' scripts with the shellcheck it finds on PATH.
    start actionlint uvx --with "$SHELLCHECK" --from "$ACTIONLINT" actionlint
    start "agent docs" scripts/check_agent_docs.py
fi

failed=0
for i in "${!names[@]}"; do
    if wait "${pids[$i]}"; then
        echo "ok    ${names[$i]}"
    else
        failed=1
        echo "FAIL  ${names[$i]}"
        sed 's/^/      /' "$logs/$i"
    fi
done
exit "$failed"
