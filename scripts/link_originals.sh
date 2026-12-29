#!/usr/bin/env bash
# Reconciles .deps/originals/ symlinks and .deps/README.md against .deps/originals_config.sh. Run it
# as scripts/link_originals.sh, through the project's scripts symlink to rimworld-utils/scripts.
#
# Usage: scripts/link_originals.sh [--yes] [--dry-run]
#
# It adds and corrects symlinks without asking. It asks before it deletes a symlink, adds or removes a
# line in README.md, or runs scripts/generate_refs.sh after a symlink changed. A question that gets no
# answer, such as without a terminal, counts as "no" and is printed.
#
#   --yes      Does all of that without asking. A mod whose name can't be read from its About.xml is left
#              out of README.md, and the exit status is then 1.
#   --dry-run  Prints what --yes would do, and changes nothing.
#
# Configuration is loaded from .deps/originals_config.sh.
# The script expects the following variables to be set:
# - ORIGINALS: Array of Steam Workshop item IDs to symlink (required)
# - ORIGINALS_ROOT: Directory containing the Workshop items, keyed by ID (required)
#
# Exit status: 1 when the config is missing or wrong, or --yes left out a mod; 4 for an unknown option or
# when ripgrep is missing; generate_refs.sh's own when it fails; otherwise 0.

{ # Bash reads all of a { } group before running it, so editing this file doesn't affect a running copy.
set -euo pipefail
shopt -s nullglob

YES=false
DRY_RUN=false
for arg in "$@"; do
    case "$arg" in
        --yes) YES=true ;;
        --dry-run) DRY_RUN=true ;;
        -h | --help)
            sed -n '2,/^$/s/^# \{0,1\}//p' "${BASH_SOURCE[0]}"
            exit 0
            ;;
        *)
            echo "Unknown option: $arg" >&2
            exit 4
            ;;
    esac
done

LEFT_UNDONE=false

confirm() {
    if [[ "$YES" == true || "$DRY_RUN" == true ]]; then
        return 0
    fi
    local reply=""
    if ! read -r -p "$1 [y/N] " reply && [[ -z "$reply" ]]; then
        echo "No answer, so not done (--yes does it): $1" >&2
    fi
    if [[ "$reply" =~ ^[Yy] ]]; then
        return 0
    fi
    LEFT_UNDONE=true
    return 1
}

# Announces a change.
announce() {
    if [[ "$DRY_RUN" == true ]]; then
        echo "[dry run] $1"
    else
        echo "$1"
    fi
}

# Runs a command that changes something, except in a dry run.
change() {
    if [[ "$DRY_RUN" == false ]]; then
        "$@"
    fi
}

add_to_readme() {
    # Without a final newline, the new line would become part of the last one.
    if [[ -s "$README" && -n "$(tail -c1 "$README")" ]]; then
        echo >>"$README"
    fi
    echo "$1" >>"$README"
}

remove_from_readme() {
    # rg's status is 1 when no other line is left.
    rg -vxF -- "$1" "$README" >"$README.tmp" || [[ $? == 1 ]]
    mv "$README.tmp" "$README"
}

SCRIPTS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib.sh
source "$SCRIPTS_DIR/lib.sh"
require_rg
cd "$SCRIPTS_DIR/../.deps"

# Load configuration
CONFIG_FILE="./originals_config.sh"
if [[ ! -f "$CONFIG_FILE" ]]; then
    echo "Config file not found: $CONFIG_FILE" >&2
    exit 1
fi
ORIGINALS=()
VARS="$(config_vars "$CONFIG_FILE" ORIGINALS ORIGINALS_ROOT)"
eval "$VARS"

: "${ORIGINALS_ROOT:?ORIGINALS_ROOT is not set}"
if [[ ${#ORIGINALS[@]} -eq 0 ]]; then
    echo "ORIGINALS is not set or empty" >&2
    exit 1
fi
ORIGINALS_ROOT="${ORIGINALS_ROOT%/}"

declare -A WANTED
for id in "${ORIGINALS[@]}"; do
    WANTED[$id]=1
done

SYMLINKS_CHANGED=false
README_CHANGED=false
README="README.md"
STATUS=0

change mkdir -p originals

# Add missing / correct incorrect symlinks
for id in "${ORIGINALS[@]}"; do
    target="$ORIGINALS_ROOT/$id"
    link="originals/$id"

    if [[ -L "$link" ]]; then
        current="$(readlink "$link")"
        if [[ "$current" != "$target" ]]; then
            announce "Correcting symlink for $id (was '$current')"
            change ln -sfn "$target" "$link"
            SYMLINKS_CHANGED=true
        fi
    elif [[ -e "$link" ]]; then
        echo "Warning: originals/$id exists but is not a symlink; skipping." >&2
        LEFT_UNDONE=true
    else
        announce "Adding symlink for $id"
        change ln -s "$target" "$link"
        SYMLINKS_CHANGED=true
    fi
done

# Remove symlinks not listed in ORIGINALS
for link in originals/*; do
    [[ -L "$link" ]] || continue
    id="$(basename "$link")"
    if [[ -z "${WANTED[$id]:-}" ]]; then
        if confirm "Symlink 'originals/$id' is not listed in ORIGINALS. Delete it?"; then
            announce "Deleting originals/$id"
            change rm "$link"
            SYMLINKS_CHANGED=true
        fi
    fi
done

# Add mods missing from README.md
for id in "${ORIGINALS[@]}"; do
    if [[ -f "$README" ]] && rg -q "^-[[:space:]]+$id:" "$README"; then
        continue
    fi

    name=""
    about="$ORIGINALS_ROOT/$id/About/About.xml"
    if [[ -f "$about" ]]; then
        name="$(rg -m1 -oP '(?<=<name>).*?(?=</name>)' "$about" || true)"
        name="${name//&lt;/"<"}"
        name="${name//&gt;/">"}"
        name="${name//&amp;/"&"}"
    fi
    if [[ -z "$name" ]]; then
        problem="Could not determine the name for $id from its About.xml"
        if [[ "$YES" == true || "$DRY_RUN" == true ]]; then
            echo "$problem; add the line '- $id: <name>' to .deps/README.md by hand." >&2
            [[ "$DRY_RUN" == true ]] || STATUS=1
        elif ! read -r -p "$problem; enter a name for README.md (blank to skip): " name && [[ -z "$name" ]]; then
            echo "$problem, and no name was entered, so it is not in README.md." >&2
        fi
    fi

    if [[ -z "$name" ]]; then
        LEFT_UNDONE=true
    elif confirm "Add '$id: $name' to README.md?"; then
        announce "Adding '$id: $name' to README.md"
        change add_to_readme "- $id: $name"
        README_CHANGED=true
    fi
done

# Remove README.md entries not listed in ORIGINALS
if [[ -f "$README" ]]; then
    while IFS= read -r line <&3 || [[ -n "$line" ]]; do
        if [[ "$line" =~ ^-[[:space:]]+([0-9]+): ]]; then
            id="${BASH_REMATCH[1]}"
            if [[ -z "${WANTED[$id]:-}" ]]; then
                if confirm "README.md lists '$id', which is not in ORIGINALS. Remove that line?"; then
                    announce "Removing $id from README.md"
                    change remove_from_readme "$line"
                    README_CHANGED=true
                fi
            fi
        fi
    done 3<"$README"
fi

if [[ "$SYMLINKS_CHANGED" == true ]]; then
    if confirm "Symlinks changed. Run scripts/generate_refs.sh now?"; then
        announce "Running scripts/generate_refs.sh"
        change "$SCRIPTS_DIR/generate_refs.sh"
    fi
fi

if [[ "$SYMLINKS_CHANGED" == false && "$README_CHANGED" == false && "$LEFT_UNDONE" == false ]]; then
    echo "Everything is already in sync."
fi
exit "$STATUS"
}
