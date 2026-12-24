#!/usr/bin/env python3
"""Blocks a command that prints the contents of a secret file."""
import json
import re
import sys

from shell_text import executed

SECRET = re.compile(r"(^|[/=<])\.env(?!\.(example|sample|template)$)(\.[\w-]+)*$")
READERS = {"cat", "less", "more", "head", "tail", "grep", "rg", "awk", "sed", "cut", "sort", "strings", "base64"}
QUIET = re.compile(r"^(-[A-Za-z]*[clLq][A-Za-z]*|--count|--files-with-matches|--quiet)$")


def prints_secret(words):
    reader = words[0].rsplit("/", 1)[-1]
    if reader not in READERS or not any(SECRET.search(word) for word in words[1:]):
        return False
    return reader not in ("grep", "rg") or not any(QUIET.match(word) for word in words[1:])


def main():
    try:
        command = json.load(sys.stdin)["tool_input"]["command"]
        segments = [segment.split() for segment in executed(command).splitlines()]
    except (ValueError, KeyError, TypeError, AttributeError):
        return 0
    if any(words and prints_secret(words) for words in segments):
        print("Blocked: this prints the contents of a secret file.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
