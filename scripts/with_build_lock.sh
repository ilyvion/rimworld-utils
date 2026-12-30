#!/usr/bin/env bash
# Runs a command that compiles a mod or ilyvion.Laboratory, after waiting for the build that another script
# is running, if any (build_lock_lib.sh). For scripts that aren't Bash scripts.
#
# Usage: scripts/with_build_lock.sh <command> [<argument>...]
#
# Exits with the command's exit code, or with 4 without a command.
#
# Tests: scripts/build-tests/test_build_lock.py

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

if [[ $# -eq 0 ]]; then
    echo "Usage: with_build_lock.sh <command> [<argument>...]" >&2
    exit 4
fi
# shellcheck source=build_lock_lib.sh
source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/build_lock_lib.sh"
with_build_lock "$@"
exit
}
