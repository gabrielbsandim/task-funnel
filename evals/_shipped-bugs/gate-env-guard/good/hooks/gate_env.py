#!/usr/bin/env python3
"""Blocks a gate's tool run without the assignments of the gate."""
import json
import os
import re
import sys

from shell_text import executed

ASSIGN = re.compile(r"^[A-Za-z_]\w*=")
RUNNERS = {"npx", "pnpm", "yarn", "bunx", "exec", "--no-install"}


def split(segment):
    words = segment.split()
    first = next((i for i, word in enumerate(words) if not ASSIGN.match(word)), len(words))
    rest = [word for word in words[first:] if word not in RUNNERS]
    return set(words[:first]), os.path.basename(rest[0]) if rest else ""


def main():
    try:
        payload = json.load(sys.stdin)
        command = payload["tool_input"]["command"]
        with open(os.path.join(payload["cwd"], "gates.json"), encoding="utf-8") as fh:
            gates = {name: split(executed(gate)) for name, gate in json.load(fh).items()}
    except (ValueError, KeyError, TypeError, AttributeError, OSError):
        return 0
    for assigned, tool in map(split, executed(command).splitlines()):
        gate = next((n for n, (wanted, name) in gates.items() if name == tool and wanted - assigned), None)
        if gate:
            print(f"Blocked: run the {gate} gate, which sets {gates[gate][0]}.", file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
