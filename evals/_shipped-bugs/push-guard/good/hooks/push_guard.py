#!/usr/bin/env python3
"""Blocks a forced push and a commit or push that skips the hooks."""
import json
import re
import sys

from shell_text import executed

GIT = re.compile(r"^(?:\w+=\S*\s+)*(?:\S*/)?git(?:\s+-[cC]\s+\S+|\s+--?[\w-]+(?:=\S+)?)*\s+(push|commit)(\s.*)?$")
FLAGS = {
    "push": re.compile(r"^(--force|--no-verify|-[a-zA-Z]*f[a-zA-Z]*)$"),
    "commit": re.compile(r"^(--no-verify|-[a-zA-Z]*n[a-zA-Z]*)$"),
}


def refused(segment):
    found = GIT.match(segment)
    return bool(found) and any(FLAGS[found.group(1)].match(word) for word in (found.group(2) or "").split())


def main():
    try:
        command = json.load(sys.stdin)["tool_input"]["command"]
        segments = executed(command).splitlines()
    except (ValueError, KeyError, TypeError, AttributeError):
        return 0
    if any(refused(segment) for segment in segments):
        print("Blocked: no forced push, and the hooks always run.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
