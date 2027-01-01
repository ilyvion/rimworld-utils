#!/usr/bin/env python3
"""Converts the comments that steam_comment_extractor.py saved as JSON to Markdown.

Usage: scripts/json_to_md.py <comments.json>

Writes comments.md next to the file, replacing an existing one. On failure, it writes nothing and exits
with 1.

Tests: scripts/steam-tools-tests/test_json_to_md.py
"""

import json
import sys
from pathlib import Path


def to_markdown(comments):
    return "".join(
        f"[{c['author']}]({c['author_link']}) said @ {c['timestamp']}:  \n{c['text']}\n\n" for c in comments
    )


def main():
    if len(sys.argv) != 2:
        print(f"Usage: {sys.argv[0]} <comments.json>", file=sys.stderr)
        return 1

    json_path = Path(sys.argv[1])
    md_path = json_path.with_suffix(".md")
    if md_path == json_path:
        print(f"Error: {json_path} would be overwritten with its Markdown", file=sys.stderr)
        return 1

    try:
        comments = json.loads(json_path.read_text(encoding="utf-8"))
        if not isinstance(comments, list):
            raise TypeError("not a list")
        markdown = to_markdown(comments)
    except OSError as error:
        print(f"Error: {json_path}: {error.strerror}", file=sys.stderr)
        return 1
    except (ValueError, KeyError, TypeError) as error:
        print(
            f"Error: {json_path} isn't a list of comments from steam_comment_extractor.py"
            f" ({type(error).__name__}: {error})",
            file=sys.stderr,
        )
        return 1

    md_path.write_text(markdown, encoding="utf-8")
    print(f"Markdown written to {md_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
