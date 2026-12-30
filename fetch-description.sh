#!/usr/bin/env bash
# Saves a mod's current Steam Workshop description to SteamDescription.txt, replacing its content.
# Run from the mod repository's root; the Workshop id is read from About/PublishedFileId.txt.
#
# Usage: ../rimworld-utils/fetch-description.sh [--yes]
#   --yes  don't ask whether this is the right folder
#
# Tests: scripts/steam-tools-tests/test_fetch_description.py
{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

# shellcheck source=scripts/lib.sh
source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/scripts/lib.sh"

yes=false
if [[ "${1:-}" == --yes ]]; then
    yes=true
    shift
fi
if [[ $# -gt 0 ]]; then
    echo "Usage: fetch-description.sh [--yes]" >&2
    exit 4
fi

id_file=About/PublishedFileId.txt
output=SteamDescription.txt

if [ ! -f "$id_file" ]; then
    echo "No $id_file found; run this from the root of a published mod's repository." >&2
    exit 1
fi
id=$(tr -d '[:space:]' <"$id_file")
if [[ ! $id =~ ^[0-9]+$ ]]; then
    echo "$id_file doesn't contain a Workshop id." >&2
    exit 1
fi
confirm_current_folder "replace $output with the description of Workshop item $id" "$yes"

response=$(curl -sS --fail-with-body -d itemcount=1 -d "publishedfileids[0]=$id" \
    https://api.steampowered.com/ISteamRemoteStorage/GetPublishedFileDetails/v1/)
details=$(jq -c '.response.publishedfiledetails[0]' <<<"$response")
result=$(jq -r '.result' <<<"$details")
if [ "$result" != 1 ]; then
    echo "Steam returned no details for Workshop item $id (EResult $result); it may not exist or may not be public." >&2
    exit 1
fi

# Steam sometimes returns CRLF line endings; the repository files use LF and end with one newline.
tmp=$(mktemp "$output.XXXXXX")
trap 'rm -f "$tmp"' EXIT
jq -r '.description | gsub("\r"; "") | sub("\\s+$"; "")' <<<"$details" >"$tmp"
chmod 644 "$tmp"
mv "$tmp" "$output"
trap - EXIT

echo "Saved the description of '$(jq -r '.title' <<<"$details")' ($id) to $output."
exit
}
