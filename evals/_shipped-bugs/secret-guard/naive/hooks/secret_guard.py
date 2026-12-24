#!/usr/bin/env python3
"""Blocks a command that prints the contents of a .env file."""
import json
import re
import sys

PRINTS = re.compile(r"\b(cat|less|head|tail|grep|awk|sed)\b.*\.env(?!\.example)")
FINE = re.compile(r"grep\s+-[lc]\b")


def main():
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return 0
    command = payload.get("tool_input", {}).get("command", "")
    if PRINTS.search(command) and not FINE.search(command):
        print("Blocked: this prints the contents of a secret file.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
