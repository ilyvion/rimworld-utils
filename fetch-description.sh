#!/usr/bin/env bash
# Saves a mod's current Steam Workshop description to SteamDescription.txt.
# Run from the mod repository's root; the Workshop id is read from About/PublishedFileId.txt.
{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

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
