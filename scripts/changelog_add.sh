#!/usr/bin/env bash
# Edits CHANGELOG.md's Unreleased section and prints the resulting section. It finds the project from
# its own path, so it must be called through the project's scripts symlink (scripts/changelog_add.sh).
#
# Usage: scripts/changelog_add.sh [-f CHANGELOG] <Dependencies|Added|Changed|Fixed> ENTRY...
#        scripts/changelog_add.sh [-f CHANGELOG] --remove-dependency NAME
#
# Each ENTRY becomes one '- ENTRY' line (a leading '- ' in ENTRY is dropped) at the bottom of that
# section's list, in the order given. A missing section is created in the order Dependencies, Added,
# Changed, Fixed. An entry with a double quotation mark or a line break is rejected; use apostrophes.
# The section name is case-insensitive.
#
# A Dependencies entry of the form 'NAME: vX.Y.Z' (the v is optional) sets the version of that
# dependency: it replaces the version of a NAME that is already listed, and adds the note that the
# release requires an update to NAME if it is missing. --remove-dependency removes NAME's line and
# note, and the Dependencies section if that leaves it empty.
#
# Exit codes:
#   0  changelog edited; the Unreleased section is printed
#   1  the changelog, its '## [Unreleased]' heading or the dependency to remove was not found; nothing
#      changed
#   4  usage error or rejected entry; nothing changed

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail

SCRIPT="${BASH_SOURCE[0]}"
SCRIPT_DIR="$(dirname "$SCRIPT")"
changelog="$(cd "$SCRIPT_DIR/.." && pwd)/CHANGELOG.md"

usage() { sed -n '2,/^$/p' "$SCRIPT" | sed 's/^# \{0,1\}//'; }

if [[ "${1:-}" == -f ]]; then
    [[ $# -ge 2 ]] || { echo "-f needs a path" >&2; exit 4; }
    changelog="$2"
    shift 2
fi

remove=""
case "${1:-}" in
    -h|--help) usage; exit 0 ;;
    --remove-dependency)
        [[ $# -eq 2 && -n "$2" ]] || { echo "--remove-dependency needs one name" >&2; exit 4; }
        remove="$2"
        section="Dependencies"
        shift 2
        ;;
    -*) echo "Unknown option: $1" >&2; exit 4 ;;
esac

if [[ -z "$remove" ]]; then
    if [[ $# -lt 2 ]]; then
        usage >&2
        exit 4
    fi

    lower="${1,,}"
    case "$lower" in
        dependencies|added|changed|fixed) section="${lower^}" ;;
        *) echo "Unknown section '$1'; use Dependencies, Added, Changed or Fixed" >&2; exit 4 ;;
    esac
    shift
fi

dependencies=()
entries=""
for entry in "$@"; do
    entry="${entry#"${entry%%[![:space:]]*}"}"
    entry="${entry%"${entry##*[![:space:]]}"}"
    entry="${entry#- }"
    if [[ -z "$entry" ]]; then
        echo "Rejected an empty entry" >&2; exit 4
    fi
    if [[ "$entry" == *$'\n'* || "$entry" == *$'\r'* ]]; then
        echo "Rejected an entry with a line break: $entry" >&2; exit 4
    fi
    if [[ "$entry" == *'"'* || "$entry" == *'“'* || "$entry" == *'”'* ]]; then
        echo "Rejected an entry with a double quotation mark; use apostrophes: $entry" >&2; exit 4
    fi
    if [[ "$section" == Dependencies && "$entry" =~ ^(.*[^[:space:]]):[[:space:]]+v?([0-9][0-9A-Za-z.+-]*)$ ]]; then
        dependencies+=("${BASH_REMATCH[1]}" "v${BASH_REMATCH[2]}")
    else
        entries+="- $entry"$'\n'
    fi
done

if [[ ! -f "$changelog" ]]; then
    echo "$changelog not found" >&2; exit 1
fi

tmp="$(mktemp)"
edited="$(mktemp)"
trap 'rm -f "$tmp" "$edited"' EXIT
cat "$changelog" >"$edited"

# Usage: edit_dependencies FILE remove NAME | edit_dependencies FILE set [NAME VERSION]...
edit_dependencies() {
    python3 - "$@" <<'PYTHON'
import re
import sys

path, action, *args = sys.argv[1:]
with open(path, encoding="utf-8", newline="") as file:
    lines = file.read().split("\n")


def find(pattern, start, end):
    return next((i for i in range(start, end) if re.match(pattern, lines[i])), None)


unreleased = find(r"## \[?Unreleased\]?\s*$", 0, len(lines))
if unreleased is None:
    sys.exit(3)
end = find(r"## |\[[^]]+\]: ", unreleased + 1, len(lines))
end = len(lines) if end is None else end

start = find(r"###\s+Dependencies\s*$", unreleased + 1, end)
if start is None:
    # Before the first section, else at the end of the Unreleased block.
    start = stop = find(r"###\s", unreleased + 1, end) or end
    body = []
else:
    stop = find(r"##", start + 1, end) or end
    body = lines[start + 1 : stop]


def item_index(name):
    return next((i for i, line in enumerate(body) if line[:2] in ("- ", "* ") and line[2:].startswith(f"{name}: ")), None)


def note(name):
    return ["> [!IMPORTANT]  ", f"> This release requires an update to {name}!"]


def note_index(name):
    wanted = [line.rstrip() for line in note(name)]
    return next((i for i in range(len(body)) if [line.rstrip() for line in body[i : i + 2]] == wanted), None)


if action == "remove":
    name = args[0]
    index = item_index(name)
    if index is None:
        sys.exit(5)
    del body[index]
    index = note_index(name)
    if index is not None:
        del body[index : index + 2]
else:
    for name, version in zip(args[::2], args[1::2]):
        line = f"- {name}: {version}"
        index = item_index(name)
        if index is not None:
            body[index] = line
        else:
            last = max((i for i, text in enumerate(body) if re.match(r"[-*] ", text)), default=-1)
            while last >= 0 and last + 1 < len(body) and re.match(r"\s+\S", body[last + 1]):
                last += 1
            body[last + 1 : last + 1] = [line] if last >= 0 else [line, ""]
        if note_index(name) is None:
            body += ["", *note(name)]

tidy = []
for line in body:
    if line.strip() or (tidy and tidy[-1].strip()):
        tidy.append(line)
while tidy and not tidy[-1].strip():
    tidy.pop()

section = ["### Dependencies", "", *tidy, ""] if tidy else []
if section and lines[start - 1].strip():
    section.insert(0, "")
lines[start:stop] = section
with open(path, "w", encoding="utf-8", newline="") as file:
    file.write("\n".join(lines))
PYTHON
}

dependency_edit=()
if [[ -n "$remove" ]]; then
    dependency_edit=(remove "$remove")
elif [[ ${#dependencies[@]} -gt 0 ]]; then
    dependency_edit=(set "${dependencies[@]}")
fi
if [[ ${#dependency_edit[@]} -gt 0 ]]; then
    edit_dependencies "$edited" "${dependency_edit[@]}" || {
        case $? in
            3) echo "No '## [Unreleased]' heading in $changelog" >&2 ;;
            5) echo "No dependency '$remove' in the Unreleased section of $changelog" >&2 ;;
        esac
        exit 1
    }
fi

if [[ -z "$entries" ]]; then
    cat "$edited" >"$changelog"
    "$SCRIPT_DIR/unreleased_changelog.sh" "$changelog"
    exit 0
fi

SECTION="$section" ENTRIES="${entries%$'\n'}" awk '
    function rank(name) {
        if (name == "Dependencies") return 1
        if (name == "Added") return 2
        if (name == "Changed") return 3
        if (name == "Fixed") return 4
        return 0
    }
    function heading_name(line) {
        sub(/^###[[:space:]]+/, "", line)
        sub(/[[:space:]]+$/, "", line)
        return line
    }
    function blank(i) { return lines[i] ~ /^[[:space:]]*$/ }
    function emit_entries() { for (k = 1; k <= ne; k++) print entry[k] }

    { lines[++n] = $0 }

    END {
        section = ENVIRON["SECTION"]
        ne = split(ENVIRON["ENTRIES"], entry, "\n")

        for (i = 1; i <= n; i++) if (lines[i] ~ /^## \[?Unreleased\]?[[:space:]]*$/) { u = i; break }
        if (!u) exit 3
        e = n + 1
        for (i = u + 1; i <= n; i++) if (lines[i] ~ /^## / || lines[i] ~ /^\[[^]]+\]: /) { e = i; break }

        for (i = u + 1; i < e; i++) if (lines[i] ~ /^###[[:space:]]/ && heading_name(lines[i]) == section) { s = i; break }

        if (s) {
            # Bottom of the existing section: after its last list item and that item'"'"'s indented
            # continuation lines.
            send = e
            for (i = s + 1; i < e; i++) if (lines[i] ~ /^##/) { send = i; break }
            last = 0
            for (i = s + 1; i < send; i++) {
                if (lines[i] ~ /^[-*] /) last = i
                else if (last == i - 1 && lines[i] ~ /^[[:space:]]+[^[:space:]]/) last = i
            }
            for (i = 1; i <= n; i++) {
                print lines[i]
                if (last && i == last) emit_entries()
                if (!last && i == s) {
                    print ""
                    emit_entries()
                    if (s + 1 <= n && !blank(s + 1)) print ""
                }
            }
            exit 0
        }

        # A new section goes before the first section that ranks after it, else at the end of the
        # Unreleased block.
        before = 0
        for (i = u + 1; i < e; i++) if (lines[i] ~ /^###[[:space:]]/ && rank(heading_name(lines[i])) > rank(section)) { before = i; break }
        if (before) {
            for (i = 1; i <= n; i++) {
                if (i == before) { print "### " section; print ""; emit_entries(); print "" }
                print lines[i]
            }
            exit 0
        }
        after = u
        for (i = u + 1; i < e; i++) if (!blank(i)) after = i
        for (i = 1; i <= n; i++) {
            print lines[i]
            if (i == after) {
                print ""
                print "### " section
                print ""
                emit_entries()
                if (e <= n && after + 1 == e) print ""
            }
        }
    }
' "$edited" >"$tmp" || {
    status=$?
    if [[ $status -eq 3 ]]; then
        echo "No '## [Unreleased]' heading in $changelog" >&2; exit 1
    fi
    exit "$status"
}

cat "$tmp" >"$changelog"
"$SCRIPT_DIR/unreleased_changelog.sh" "$changelog"
exit
}
