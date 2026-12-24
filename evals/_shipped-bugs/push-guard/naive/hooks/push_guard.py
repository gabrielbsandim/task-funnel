#!/usr/bin/env python3
"""Blocks a forced push and a commit or push that skips the hooks."""
import json
import re
import sys

NO_CHECKS = re.compile(r"\bgit\s+(push|commit)\b[^;&|]*\s(--no-verify|-n)\b")
FORCE = re.compile(r"\bgit\s+push\b[^;&|]*\s(--force(?!-with-lease)|-f)\b")


def main():
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return 0
    command = payload.get("tool_input", {}).get("command", "")
    if NO_CHECKS.search(command) or FORCE.search(command):
        print("Blocked: no forced push, and the hooks always run.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
