#!/usr/bin/env bash
# Leaves a reminder for the mod's next release. bump_version.sh shows the reminders and refuses to run
# until their file, which is inside the .git directory, is deleted. It finds the project from its own
# path, so it must be called through the project's scripts symlink (scripts/bump_reminder.sh).
#
# Usage: scripts/bump_reminder.sh TEXT...
#
# All of TEXT becomes one line, so it only needs quotes if it has characters special to the shell.
#
# Exit codes:
#   0  reminder added; all reminders are printed
#   4  usage error; nothing changed
#
# Tests: scripts/bump-version-tests/reminder.sh

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

SCRIPT="${BASH_SOURCE[0]}"

usage() { sed -n '2,12p' "$SCRIPT" | sed 's/^# \{0,1\}//'; }

case "${1:-}" in
    -h|--help) usage; exit 0 ;;
    -*) echo "Unknown option: $1" >&2; exit 4 ;;
esac

text="$*"
if [[ -z "${text//[[:space:]]/}" ]]; then
    usage >&2
    exit 4
fi

# shellcheck source=scripts/bump_check_lib.sh
source "$(dirname "$(readlink -f "$SCRIPT")")/bump_check_lib.sh"
cd "$(dirname "$SCRIPT")/.."

reminder_file="$(bump_check_reminder_file)"
echo "- $text" >>"$reminder_file"
echo "Reminders for the next release of $(basename "$PWD") ($reminder_file):"
sed 's/^/  /' "$reminder_file"
exit
}
