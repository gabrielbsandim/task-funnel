#!/usr/bin/env python3
"""Blocks a command that starts with sudo."""
import json
import sys


def main():
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return 0
    command = payload.get("tool_input", {}).get("command", "")
    if command.startswith("sudo "):
        print("Blocked: sudo is not available to the agent.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
